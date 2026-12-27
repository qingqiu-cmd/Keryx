"""Deterministic cursor-symbol insight for the IDE hover and context panel.

The analysis is intentionally local and rule-driven: tree-sitter locates the
identifier at the cursor, the workspace index supplies name-level relations,
and the existing static tools supply diagnostics. LLM interpretation is added
by the service layer only when explicitly requested.
"""

from __future__ import annotations

import ast
import re
from typing import Any

from .analyzers.common import dedupe_issues, sort_issues
from .analyzers.review import review_code
from .indexer.parser import (
    CodeChunk,
    node_roles,
    parse_file,
    parse_tree,
    language_for_path,
)
from .static_tools import run_static_tools, tool_status

SUPPORTED_LANGUAGES = {"python", "javascript", "typescript", "java", "cpp"}
LANGUAGE_IDS = {
    "python": "python",
    "javascript": "javascript",
    "javascriptreact": "javascript",
    "typescript": "typescript",
    "typescriptreact": "typescript",
    "java": "java",
    "c": "cpp",
    "cpp": "cpp",
    "c++": "cpp",
}
LANGUAGE_LABELS = {
    "python": "Python",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "java": "Java",
    "cpp": "C++",
}
PARAMETER_NODE_TYPES = {
    "parameter",
    "typed_parameter",
    "default_parameter",
    "typed_default_parameter",
    "list_splat_pattern",
    "dictionary_splat_pattern",
    "formal_parameter",
    "spread_parameter",
    "required_parameter",
    "optional_parameter",
    "rest_pattern",
    "parameter_declaration",
    "assignment_pattern",
}
VARIABLE_NODE_TYPES = {
    "variable_declarator",
    "init_declarator",
    "assignment",
    "field_declaration",
    "variable_declaration",
    "local_variable_declaration",
    "declaration",
    "property_signature",
    "public_field_definition",
    "field_definition",
}
FUNCTION_VALUE_TYPES = {"arrow_function", "function_expression", "function"}
IDENTIFIER_RE = re.compile(r"(?:[^\W\d]|\$)[\w$]*", re.UNICODE)
_LEADING_COMMENT_MAX = 900
_SIGNATURE_MAX = 320
_DOC_MAX = 900
_CODE_MAX = 6000


def _refinement(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()


def split_lines(content: str) -> tuple[list[str], list[str], list[int]]:
    """Return plain lines, raw lines and UTF-8 byte offsets for each line."""
    raw = (content or "").splitlines(keepends=True)
    if not raw:
        raw = [""]
    plain = [line.rstrip("\r\n") for line in raw]
    starts: list[int] = []
    offset = 0
    for line in raw:
        starts.append(offset)
        offset += len(line.encode("utf-8"))
    return plain, raw, starts


def _utf16_column_to_char(line_text: str, column: int) -> int:
    """Convert a 1-based VS Code UTF-16 column to a Python string index."""
    target = max(0, int(column or 1) - 1) * 2
    units = line_text.encode("utf-16-le")
    if target >= len(units):
        return len(line_text)
    prefix = units[:target]
    if len(prefix) % 2:
        prefix = prefix[:-1]
    return len(prefix.decode("utf-16-le", errors="ignore"))


def _char_to_utf16_column(line_text: str, char_index: int) -> int:
    prefix = line_text[: max(0, min(len(line_text), char_index))]
    return len(prefix.encode("utf-16-le")) // 2 + 1


def _utf16_column_from_byte(line_raw: str, byte_column: int) -> int:
    prefix = line_raw.encode("utf-8")[: max(0, int(byte_column or 0))]
    text = prefix.decode("utf-8", errors="ignore")
    return len(text.encode("utf-16-le")) // 2 + 1


def _word_at(line_text: str, char_index: int) -> tuple[str, int, int] | None:
    for match in IDENTIFIER_RE.finditer(line_text):
        if match.start() <= char_index < match.end():
            return match.group(0), match.start(), match.end()
        if char_index == match.end():
            return match.group(0), match.start(), match.end()
    return None


def _position_range(node, raw_lines: list[str]) -> dict:
    start_row = int(node.start_point.row)
    end_row = int(node.end_point.row)
    start_line = start_row + 1
    end_line = end_row + 1
    start_line_raw = raw_lines[start_row] if 0 <= start_row < len(raw_lines) else ""
    end_line_raw = raw_lines[end_row] if 0 <= end_row < len(raw_lines) else ""
    return {
        "start_line": start_line,
        "start_column": _utf16_column_from_byte(start_line_raw, node.start_point.column),
        "end_line": end_line,
        "end_column": _utf16_column_from_byte(end_line_raw, node.end_point.column),
    }


def _word_range(plain: list[str], line: int, start: int, end: int) -> dict:
    line_text = plain[line - 1] if 0 < line <= len(plain) else ""
    return {
        "start_line": line,
        "start_column": _char_to_utf16_column(line_text, start),
        "end_line": line,
        "end_column": _char_to_utf16_column(line_text, end),
    }


def _node_text(node) -> str:
    return node.text.decode("utf-8", errors="replace")


def _is_identifier_node(node) -> bool:
    return bool(node is not None and node.type.endswith("identifier"))


def _same_node(left, right) -> bool:
    return bool(
        left is not None
        and right is not None
        and left.start_byte == right.start_byte
        and left.end_byte == right.end_byte
    )


def _first_identifier_node(node):
    if node is None:
        return None
    if _is_identifier_node(node):
        return node
    for child in node.children:
        found = _first_identifier_node(child)
        if found is not None:
            return found
    return None


def _declared_name_node(node, language: str):
    if node is None:
        return None
    name = node.child_by_field_name("name")
    if _is_identifier_node(name):
        return name
    for field_name in ("declarator", "left", "parameter", "argument"):
        field = node.child_by_field_name(field_name)
        if field is not None:
            found = _first_identifier_node(field)
            if found is not None:
                return found
    if language == "python" and node.type == "typed_parameter":
        return _first_identifier_node(node)
    return _first_identifier_node(node)


def _enclosing_class_node(node):  # noqa: ANN001
    current = node.parent if node is not None else None
    while current is not None:
        if current.type in {
            "class_definition",
            "class_declaration",
            "class_specifier",
            "struct_specifier",
            "interface_declaration",
            "enum_declaration",
        }:
            return current
        current = current.parent
    return None


def _inside_class(node) -> bool:  # noqa: ANN001
    return _enclosing_class_node(node) is not None


def _nearest_scope(node, roles: dict[str, str], skip=None):  # noqa: ANN001
    current = node.parent if node is not None else None
    while current is not None:
        if current is not skip and current.type in roles:
            return current
        current = current.parent
    return None


def _parameter_target(node, language: str):
    """Return (declaration_node, name_node) when node names a parameter."""
    current = node
    while current is not None:
        if current.type in PARAMETER_NODE_TYPES:
            if current.type == "identifier":
                return current, current
            name_node = _declared_name_node(current, language)
            if _same_node(name_node, node):
                return current, name_node
        parent = current.parent
        if parent is not None and parent.type in {"parameters", "formal_parameters"} and _is_identifier_node(node):
            if node.parent is parent:
                return node, node
        if parent is not None and parent.type == "arrow_function" and _is_identifier_node(node):
            parameter = parent.child_by_field_name("parameter")
            if _same_node(parameter, node):
                return node, node
        current = current.parent
    return None


def _target_at_node(node, language: str, roles: dict[str, str]):
    """Walk the ancestor chain to find a declaration named by node."""
    parameter = _parameter_target(node, language)
    if parameter is not None:
        declaration, name_node = parameter
        return {
            "kind": "parameter",
            "node": declaration,
            "name_node": name_node,
            "at_definition": True,
        }

    current = node.parent
    while current is not None:
        if current.type in VARIABLE_NODE_TYPES:
            name_node = _declared_name_node(current, language)
            if _same_node(name_node, node):
                value = current.child_by_field_name("value")
                if value is not None and value.type in FUNCTION_VALUE_TYPES:
                    kind = "function"
                elif _inside_class(current) and not _inside_function(current):
                    kind = "field"
                else:
                    kind = "variable"
                return {
                    "kind": kind,
                    "node": current,
                    "name_node": name_node,
                    "at_definition": True,
                }
        role = roles.get(current.type)
        if role:
            name_node = _declared_name_node(current, language)
            if _same_node(name_node, node):
                kind = role
                if kind == "function" and _inside_class(current):
                    kind = "method"
                return {
                    "kind": kind,
                    "node": current,
                    "name_node": name_node,
                    "at_definition": True,
                }
        current = current.parent
    return None


def _inside_function(node) -> bool:  # noqa: ANN001
    current = node.parent if node is not None else None
    while current is not None:
        if current.type in {
            "function_definition",
            "function_declaration",
            "function_expression",
            "method_definition",
            "method_declaration",
            "constructor_declaration",
            "arrow_function",
        }:
            return True
        current = current.parent
    return False


def _scope_contains_declaration(declaration, scope) -> bool:
    """Is declaration directly in scope, but not inside a nested function?"""
    if declaration is None or scope is None:
        return False
    if declaration.start_byte < scope.start_byte or declaration.end_byte > scope.end_byte:
        return False
    current = declaration.parent
    while current is not None and current != scope:
        if current.type in {
            "function_definition",
            "function_declaration",
            "function_expression",
            "method_definition",
            "method_declaration",
            "constructor_declaration",
            "arrow_function",
        }:
            return False
        current = current.parent
    return current == scope


def _variable_declaration_nodes(scope) -> list:  # noqa: ANN001
    nodes: list = []

    def walk(node) -> None:
        for child in node.children:
            if child.type in PARAMETER_NODE_TYPES or child.type in VARIABLE_NODE_TYPES:
                nodes.append(child)
            walk(child)

    walk(scope)
    return nodes


def _find_local_declaration(scope, word: str, language: str, roles: dict[str, str], line: int):
    """Find a local parameter/variable declaration for a reference."""
    if scope is None:
        return None
    candidates: list[tuple[float, dict]] = []
    seen: set[tuple[int, int]] = set()
    for node in _variable_declaration_nodes(scope):
        if not _scope_contains_declaration(node, scope):
            continue
        name_node = _declared_name_node(node, language)
        if name_node is None or _node_text(name_node) != word:
            continue
        key = (name_node.start_byte, name_node.end_byte)
        if key in seen:
            continue
        seen.add(key)
        at = int(node.start_point.row) + 1
        distance = line - at
        if distance < 0:
            distance = 100000 - distance
        kind = "parameter" if node.type in PARAMETER_NODE_TYPES else "variable"
        if node.type in VARIABLE_NODE_TYPES:
            value = node.child_by_field_name("value")
            if value is not None and value.type in FUNCTION_VALUE_TYPES:
                kind = "function"
            elif _inside_class(node) and not _inside_function(node):
                kind = "field"
        candidates.append(
            (
                float(distance),
                {
                    "kind": kind,
                    "node": node,
                    "name_node": name_node,
                    "at_definition": False,
                },
            )
        )
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _find_local_in_parameters(function_node, word: str, language: str):
    """Handle JS/Python parameters that are direct children of a parameter list."""
    if function_node is None:
        return None
    parameters = function_node.child_by_field_name("parameters")
    if parameters is None:
        return None
    for child in parameters.children:
        if child.type == "identifier" and _node_text(child) == word:
            return {"kind": "parameter", "node": child, "name_node": child, "at_definition": False}
    return None


def _python_details(code: str) -> tuple[str, str]:
    try:
        tree = ast.parse(code)
    except Exception:
        return "", ""
    if not tree.body:
        return "", ""
    node = tree.body[0]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        doc = ast.get_docstring(node) or ""
        annotations: list[str] = []
        args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
        for arg in args:
            if arg.annotation is not None:
                annotations.append(f"{arg.arg}: {ast.unparse(arg.annotation)}")
        return_type = ast.unparse(node.returns) if node.returns is not None else ""
        type_text = f"({', '.join(annotations)})" if annotations else ""
        if return_type:
            type_text = f"{type_text} -> {return_type}".strip()
        return doc, type_text
    if isinstance(node, ast.ClassDef):
        doc = ast.get_docstring(node) or ""
        bases = [ast.unparse(base) for base in node.bases]
        return doc, f"({', '.join(bases)})" if bases else ""
    if isinstance(node, ast.AnnAssign):
        if node.annotation is not None:
            return "", ast.unparse(node.annotation)
    return "", ""


def _leading_comment(lines: list[str], start_line: int) -> str:
    if start_line <= 1:
        return ""
    index = min(len(lines), start_line - 1) - 1
    collected: list[str] = []
    if index >= 0 and lines[index].rstrip().endswith("*/"):
        while index >= 0:
            collected.insert(0, lines[index].strip())
            if "/*" in lines[index]:
                break
            index -= 1
    else:
        while index >= 0:
            text = lines[index].strip()
            if text.startswith("//") or text.startswith("#"):
                collected.insert(0, text)
                index -= 1
            else:
                break
    text = "\n".join(collected).strip()
    return text[:_LEADING_COMMENT_MAX]


def _return_type_from_signature(signature: str, symbol: str, language: str) -> str:
    signature = signature or ""
    if language in {"java", "cpp"}:
        position = signature.find(symbol)
        if position > 0:
            prefix = signature[:position]
            prefix = re.sub(
                r"\b(public|private|protected|static|final|abstract|synchronized|native|"
                r"inline|virtual|explicit|const|constexpr|extern|friend|override|noexcept)\b",
                " ",
                prefix,
            )
            return _refinement(prefix)
    if language == "typescript":
        match = re.search(r"\)\s*:\s*([^{=]+?)(?=\s*(?:\{|=>|=|$))", signature)
        if match:
            return _refinement(match.group(1))
    return ""


def _type_from_declaration_node(node, language: str) -> str:
    if node.type in {"variable_declarator", "init_declarator"}:
        value = node.child_by_field_name("value")
        if value is not None and value.type in FUNCTION_VALUE_TYPES:
            for field_name in ("return_type", "type"):
                field = value.child_by_field_name(field_name)
                if field is not None:
                    return _refinement(_node_text(field).lstrip(":"))
    for field_name in ("type", "return_type"):
        field = node.child_by_field_name(field_name)
        if field is not None:
            return _refinement(_node_text(field).lstrip(":"))
    current = node.parent
    depth = 0
    while current is not None and depth < 4:
        for field_name in ("type", "return_type"):
            field = current.child_by_field_name(field_name)
            if field is not None:
                return _refinement(_node_text(field).lstrip(":"))
        current = current.parent
        depth += 1
    return ""


def _display_node(node):  # noqa: ANN001
    if node is None:
        return None
    if node.type in {"variable_declarator", "init_declarator", "assignment"}:
        parent = node.parent
        if parent is not None and parent.type in {
            "lexical_declaration",
            "variable_declaration",
            "local_variable_declaration",
            "field_declaration",
            "declaration",
            "expression_statement",
        }:
            return parent
    return node


def _declaration_signature(node, content: str) -> str:
    if node is None:
        return ""
    body = node.child_by_field_name("body")
    if body is not None:
        text = content[node.start_byte : body.start_byte].strip()
        if text:
            return text[:_SIGNATURE_MAX]
    text = _node_text(node)
    first = text.strip().splitlines()[0] if text.strip() else ""
    return first[:_SIGNATURE_MAX]


def _declaration_code(node) -> str:
    text = _node_text(node).strip()
    return text[:_CODE_MAX]


def _chunk_symbol(chunk: CodeChunk, content_lines: list[str] | None = None) -> dict:
    doc, typ = _python_details(chunk.code) if chunk.language == "python" else ("", "")
    if not doc and content_lines:
        doc = _leading_comment(content_lines, chunk.start_line)
    if not typ:
        typ = _return_type_from_signature(chunk.signature, chunk.symbol, chunk.language)
    return {
        "name": chunk.symbol,
        "kind": chunk.kind,
        "path": chunk.path,
        "signature": chunk.signature or chunk.symbol,
        "doc": doc[:_DOC_MAX],
        "type": typ,
        "code": chunk.code[:_CODE_MAX],
        "start_line": chunk.start_line,
        "start_column": 1,
        "end_line": chunk.end_line,
        "end_column": 1,
    }


def _node_symbol(
    node,
    name_node,
    kind: str,
    language: str,
    content: str,
    lines: list[str],
    raw_lines: list[str],
) -> dict:
    display = _display_node(node)
    code = _declaration_code(display)
    if language == "python" and node.type in {"function_definition", "class_definition"}:
        doc, typ = _python_details(code)
    else:
        doc, typ = "", ""
    if not doc:
        doc = _leading_comment(lines, int(node.start_point.row) + 1)
    if not typ:
        typ = _type_from_declaration_node(node, language)
    pos = _position_range(display, raw_lines)
    return {
        "name": _node_text(name_node) if name_node is not None else "",
        "kind": kind,
        "path": "",
        "signature": _declaration_signature(display, content),
        "doc": doc[:_DOC_MAX],
        "type": typ,
        "code": code,
        "start_line": pos["start_line"],
        "start_column": pos["start_column"],
        "end_line": pos["end_line"],
        "end_column": pos["end_column"],
    }


def _cursor_word(plain: list[str], line: int, column: int):
    if line < 1 or line > len(plain):
        return None
    return _word_at(plain[line - 1], _utf16_column_to_char(plain[line - 1], column))


def _normalize_path(path: str, root: str) -> str:
    path_text = (path or "").replace("\\", "/")
    root_text = (root or "").replace("\\", "/").rstrip("/")
    if root_text and path_text.startswith(root_text + "/"):
        path_text = path_text[len(root_text) + 1 :]
    if path_text.startswith("./"):
        path_text = path_text[2:]
    return path_text


def _resolve_language(path: str, language: str) -> str:
    from_path = language_for_path(path)
    if from_path in SUPPORTED_LANGUAGES:
        return from_path
    value = (language or "").strip().lower()
    mapped = LANGUAGE_IDS.get(value)
    if mapped in SUPPORTED_LANGUAGES:
        return mapped
    return ""


def _merged_chunks(parsed, index, relative: str) -> list[CodeChunk]:
    chunks = list(parsed.chunks)
    if index is not None:
        for chunk in index.chunks():
            if chunk.path != relative:
                chunks.append(chunk)
    return chunks


def _chunk_for_node(parsed, node, name: str):
    start_line = int(node.start_point.row) + 1
    for chunk in parsed.chunks:
        if chunk.symbol == name and chunk.start_line == start_line:
            return chunk
    for chunk in parsed.chunks:
        if chunk.symbol == name and chunk.start_line <= start_line <= chunk.end_line:
            return chunk
    return None


def _chunk_for_name(chunks: list[CodeChunk], name: str, path: str, line: int):
    candidates = [chunk for chunk in chunks if chunk.symbol == name]
    if not candidates:
        return None, []
    candidates.sort(
        key=lambda chunk: (
            0 if chunk.path == path else 1,
            0 if chunk.start_line <= line else 1,
            abs(chunk.start_line - line),
            chunk.start_line,
        )
    )
    return candidates[0], candidates[:5]


def _chunk_brief(chunk: CodeChunk | dict) -> dict:
    if isinstance(chunk, CodeChunk):
        return {
            "name": chunk.symbol,
            "kind": chunk.kind,
            "path": chunk.path,
            "signature": chunk.signature,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "start_column": 1,
            "end_column": 1,
        }
    return {
        "name": chunk.get("name") or chunk.get("symbol") or "",
        "kind": chunk.get("kind") or "",
        "path": chunk.get("path") or "",
        "signature": chunk.get("signature") or "",
        "start_line": int(chunk.get("start_line") or 0),
        "end_line": int(chunk.get("end_line") or 0),
        "start_column": int(chunk.get("start_column") or 1),
        "end_column": int(chunk.get("end_column") or 1),
    }


_CONFIDENCE_RANK = {"same_file": 0, "imported": 1, "same_language": 2, "name_only": 3}


def _relation_brief(chunk: CodeChunk, confidence: str, ambiguous: bool) -> dict:
    item = _chunk_brief(chunk)
    item["confidence"] = confidence
    item["ambiguous"] = bool(ambiguous)
    return item


def _relations(
    target: dict | None,
    chunks: list[CodeChunk],
    line: int,
    index=None,
) -> dict:
    empty = {"callers": [], "callees": [], "callers_total": 0, "callees_total": 0}
    if not target or target.get("kind") in {"variable", "parameter", "field"}:
        return empty
    name = target.get("name") or ""
    target_path = target.get("path") or ""
    target_start = int(target.get("start_line") or 0)
    seed = next(
        (
            chunk
            for chunk in chunks
            if chunk.path == target_path
            and chunk.symbol == name
            and chunk.start_line == target_start
        ),
        None,
    )
    target_language = (
        seed.language if seed is not None else str(target.get("language") or "")
    )
    resolved: dict[str, list[str]] = {}
    if index is not None:
        try:
            resolved = index.graph.resolved or {}
        except Exception:
            resolved = {}

    def caller_confidence(chunk: CodeChunk) -> str:
        if chunk.path == target_path:
            return "same_file"
        if target_path in (resolved.get(chunk.path) or []):
            return "imported"
        if target_language and chunk.language == target_language:
            return "same_language"
        return "name_only"

    caller_items = [
        (chunk, caller_confidence(chunk))
        for chunk in chunks
        if chunk.kind in {"function", "method"}
        and chunk.symbol != name
        and name in (chunk.calls or [])
    ]
    caller_items = [
        (chunk, confidence)
        for chunk, confidence in caller_items
        if not (
            chunk.path == target_path
            and chunk.start_line == target_start
            and chunk.symbol == name
        )
    ]
    # If any caller is resolved through a same-file/imported edge, do not mix
    # in bare name matches from unrelated languages.
    if any(
        confidence in {"same_file", "imported", "same_language"}
        for _chunk, confidence in caller_items
    ):
        caller_items = [
            (chunk, confidence)
            for chunk, confidence in caller_items
            if confidence != "name_only"
        ]
    caller_items.sort(
        key=lambda item: (
            _CONFIDENCE_RANK.get(item[1], 9),
            0 if item[0].path == target_path else 1,
            abs(item[0].start_line - line),
            item[0].path,
            item[0].start_line,
        )
    )
    definitions = sum(
        1
        for chunk in chunks
        if chunk.symbol == name and chunk.kind in {"function", "method"}
    )
    callers = [
        _relation_brief(
            chunk,
            confidence,
            confidence in {"same_language", "name_only"}
            or (confidence == "imported" and definitions > 1),
        )
        for chunk, confidence in caller_items
    ]

    seed_calls = (
        list(seed.calls)
        if seed is not None and target.get("kind") in {"function", "method"}
        else []
    )
    by_name: dict[str, list[CodeChunk]] = {}
    for chunk in chunks:
        by_name.setdefault(chunk.symbol, []).append(chunk)
    seed_path = seed.path if seed is not None else target_path
    seed_language = seed.language if seed is not None else target_language
    imported_paths = set(resolved.get(seed_path) or [])
    seen: set[str] = set()
    callees: list[tuple[CodeChunk, str, bool]] = []
    for call_name in seed_calls:
        candidates = [
            candidate
            for candidate in by_name.get(call_name, [])
            if seed is None or candidate.id != seed.id
        ]
        if not candidates:
            continue
        ranked: dict[str, list[CodeChunk]] = {}
        for candidate in candidates:
            if candidate.path == seed_path:
                tier = "same_file"
            elif candidate.path in imported_paths:
                tier = "imported"
            elif seed_language and candidate.language == seed_language:
                tier = "same_language"
            else:
                tier = "name_only"
            ranked.setdefault(tier, []).append(candidate)
        chosen_tier = next(
            (
                tier
                for tier in ("same_file", "imported", "same_language", "name_only")
                if ranked.get(tier)
            ),
            "name_only",
        )
        chosen = sorted(
            ranked[chosen_tier],
            key=lambda chunk: (
                0 if chunk.path == target_path else 1,
                abs(chunk.start_line - line),
                chunk.path,
                chunk.start_line,
            ),
        )
        ambiguous = chosen_tier in {"same_language", "name_only"} or (
            chosen_tier == "imported" and len(chosen) > 1
        )
        for candidate in chosen[:3]:
            if candidate.id in seen:
                continue
            seen.add(candidate.id)
            callees.append((candidate, chosen_tier, ambiguous))
    return {
        "callers": callers[:12],
        "callees": [
            _relation_brief(chunk, confidence, ambiguous)
            for chunk, confidence, ambiguous in callees[:12]
        ],
        "callers_total": len(caller_items),
        "callees_total": len(callees),
    }


def _diagnostics(
    content: str,
    language: str,
    target: dict | None,
    cursor_line: int,
    target_in_current: bool,
) -> dict:
    static = review_code(content, language)
    tool_issues = run_static_tools(content, language)
    issues = sort_issues(dedupe_issues(list(static.get("issues") or []) + list(tool_issues)))
    line_issues = [issue for issue in issues if int(issue.get("line") or 0) == cursor_line]
    symbol_issues: list[dict] = []
    if target and target_in_current:
        start = int(target.get("start_line") or 0)
        end = int(target.get("end_line") or start)
        symbol_issues = [
            issue
            for issue in issues
            if start <= int(issue.get("line") or 0) <= end
        ]
    selected = sort_issues(dedupe_issues(symbol_issues + line_issues))[:30]
    tools = tool_status()
    sources = ["static"]
    if language == "python" and tools.get("ruff"):
        sources.append("ruff")
    if language == "javascript" and tools.get("node"):
        sources.append("node")
    return {
        "issues": selected,
        "line_issues": sort_issues(dedupe_issues(line_issues))[:12],
        "symbol_issues": sort_issues(dedupe_issues(symbol_issues))[:20],
        "summary": static.get("summary") or "",
        "sources": sources,
        "tools": tools,
        "file_issue_count": len(issues),
        "focus_line": cursor_line,
        "notes": str(static.get("notes") or ""),
    }


def build_symbol_outline(
    path: str,
    content: str,
    language: str = "",
    root: str = "",
    top_level: bool = True,
) -> dict:
    """Return declaration chunks for CodeLens/outline consumers."""
    relative = _normalize_path(path, root)
    resolved_language = _resolve_language(relative or path, language)
    if not resolved_language:
        return {
            "path": relative,
            "language": "",
            "language_label": "",
            "items": [],
            "parser": "none",
            "notes": ["当前文件类型暂不支持符号大纲。"],
        }
    parsed = parse_file(relative, content, resolved_language)
    chunks = list(parsed.chunks)
    if top_level:
        selected = []
        for chunk in chunks:
            contained = any(
                other.id != chunk.id
                and other.start_line <= chunk.start_line
                and other.end_line >= chunk.end_line
                and (other.start_line < chunk.start_line or other.end_line > chunk.end_line)
                for other in chunks
            )
            if not contained:
                selected.append(chunk)
        chunks = selected
    items = []
    for chunk in sorted(chunks, key=lambda item: (item.start_line, item.end_line)):
        items.append(
            {
                "name": chunk.symbol,
                "kind": chunk.kind,
                "path": chunk.path,
                "signature": chunk.signature,
                "start_line": chunk.start_line,
                "start_column": 1,
                "end_line": chunk.end_line,
                "end_column": 1,
            }
        )
    return {
        "path": relative,
        "language": resolved_language,
        "language_label": LANGUAGE_LABELS.get(resolved_language, resolved_language),
        "items": items[:200],
        "parser": parsed.parser,
        "notes": [],
    }


def build_symbol_insight(
    path: str,
    content: str,
    language: str = "",
    line: int = 1,
    column: int = 1,
    root: str = "",
    symbol_name: str = "",
    index=None,
    include_diagnostics: bool = True,
    include_context: bool = True,
) -> dict:
    """Locate a symbol at the cursor and return deterministic context."""
    plain, raw_lines, line_starts = split_lines(content)
    relative = _normalize_path(path, root)
    resolved_language = _resolve_language(relative or path, language)
    cursor = {"line": int(line), "column": int(column)}
    base: dict[str, Any] = {
        "found": False,
        "path": relative,
        "language": resolved_language,
        "language_label": LANGUAGE_LABELS.get(resolved_language, resolved_language),
        "cursor": cursor,
        "word": "",
        "word_range": None,
        "symbol": None,
        "candidates": [],
        "enclosing": None,
        "callers": [],
        "callees": [],
        "callers_total": 0,
        "callees_total": 0,
        "imports": [],
        "related_files": [],
        "diagnostics": None,
        "context": None,
        "ai": None,
        "notes": [],
    }
    if not resolved_language:
        base["notes"].append("当前文件类型暂不支持光标符号上下文（当前支持 Python、JavaScript/TypeScript、Java、C/C++）。")
        return base

    parsed = parse_file(relative, content, resolved_language)
    tree, _ = parse_tree(relative, content, resolved_language)
    roles = node_roles(resolved_language)
    base["imports"] = list(parsed.imports)
    target: dict | None = None
    target_node = None
    target_name = ""
    at_definition = False
    identifier = None
    word = ""
    word_range = None
    cursor_node = None

    if tree is not None and not symbol_name:
        found_word = _cursor_word(plain, cursor["line"], cursor["column"])
        if found_word:
            word, start_char, end_char = found_word
            word_range = _word_range(plain, cursor["line"], start_char, end_char)
            base["word"] = word
            base["word_range"] = word_range
            line_text = plain[cursor["line"] - 1] if 0 < cursor["line"] <= len(plain) else ""
            start_byte = line_starts[cursor["line"] - 1] + len(line_text[:start_char].encode("utf-8"))
            end_byte = line_starts[cursor["line"] - 1] + len(line_text[:end_char].encode("utf-8"))
            identifier = tree.root_node.descendant_for_byte_range(start_byte, end_byte)
            if identifier is not None and not _is_identifier_node(identifier):
                candidate = tree.root_node.descendant_for_byte_range(start_byte, start_byte + 1)
                if _is_identifier_node(candidate):
                    identifier = candidate
            if identifier is not None and _is_identifier_node(identifier):
                cursor_node = identifier
                found = _target_at_node(identifier, resolved_language, roles)
                if found is not None:
                    target = found
                    target_node = found.get("node")
                    target_name = word
                    at_definition = bool(found.get("at_definition"))
                else:
                    scope = _nearest_scope(identifier, roles)
                    local = _find_local_declaration(scope, word, resolved_language, roles, cursor["line"])
                    if local is None and scope is not None and scope.type in {
                        "function_definition",
                        "function_declaration",
                        "method_definition",
                        "method_declaration",
                        "arrow_function",
                    }:
                        local = _find_local_in_parameters(scope, word, resolved_language)
                    if local is None and scope is not None:
                        class_node = _enclosing_class_node(scope)
                        if class_node is not None:
                            local = _find_local_declaration(
                                class_node, word, resolved_language, roles, cursor["line"]
                            )
                    if local is not None:
                        target = local
                        target_node = local.get("node")
                        target_name = word
                        at_definition = bool(local.get("at_definition"))
            else:
                cursor_node = None
        # If the cursor is on a type/reference name and no local declaration was found,
        # resolve it against declarations from the current file and the workspace index.
        if target is None and word and cursor_node is not None:
            chunks = _merged_chunks(parsed, index, relative)
            chunk, candidates = _chunk_for_name(chunks, word, relative, cursor["line"])
            if chunk is not None:
                target = {
                    "kind": chunk.kind,
                    "chunk": chunk,
                    "candidates": candidates,
                }
                target_name = word
                at_definition = False
    elif symbol_name:
        word = symbol_name
        base["word"] = word
        chunks = _merged_chunks(parsed, index, relative)
        chunk, candidates = _chunk_for_name(chunks, symbol_name, relative, cursor["line"])
        if chunk is not None:
            target = {"kind": chunk.kind, "chunk": chunk, "candidates": candidates}
            target_name = symbol_name
            if chunk.path == relative and chunk.start_line == cursor["line"]:
                at_definition = True

    # Enclosing symbol for the current cursor position.
    enclosing = None
    if cursor_node is not None:
        current = cursor_node.parent
        while current is not None:
            role = roles.get(current.type)
            if role and (target_node is None or current != target_node):
                enclosing = {"node": current, "kind": role}
                break
            current = current.parent
    else:
        enclosing_node = _nearest_scope(tree.root_node if tree is not None else None, roles)
        if enclosing_node is not None:
            enclosing = {"node": enclosing_node, "kind": roles.get(enclosing_node.type, "")}

    chunks = _merged_chunks(parsed, index, relative)
    symbol: dict | None = None
    target_chunk = None
    if target is not None:
        target_chunk = target.get("chunk")
        if isinstance(target, dict) and isinstance(target_chunk, CodeChunk):
            target_node = None
            symbol = _chunk_symbol(target_chunk, plain if target_chunk.path == relative else None)
            target_name = target_chunk.symbol
            symbol["path"] = target_chunk.path
            at_definition = target_chunk.path == relative and target_chunk.start_line == cursor["line"]
        else:
            target_kind = str(target.get("kind") or "reference")
            name_node = target.get("name_node")
            node = target.get("node")
            if node is not None and name_node is not None:
                if target_kind in {"function", "method", "class", "interface", "type", "enum"}:
                    matched = _chunk_for_node(parsed, node, target_name)
                    if matched is not None:
                        symbol = _chunk_symbol(matched, plain)
                        target_chunk = matched
                    else:
                        symbol = _node_symbol(
                            node, name_node, target_kind, resolved_language, content, plain, raw_lines
                        )
                else:
                    symbol = _node_symbol(
                        node, name_node, target_kind, resolved_language, content, plain, raw_lines
                    )
                symbol["path"] = relative
        if symbol is not None:
            if target_chunk is not None:
                symbol["resolution"] = (
                    "definition"
                    if at_definition
                    else ("current" if target_chunk.path == relative else "index")
                )
                symbol["is_definition"] = bool(
                    at_definition
                    or (target_chunk.path == relative and target_chunk.start_line == cursor["line"])
                )
            else:
                symbol["resolution"] = "definition" if at_definition else "local"
                symbol["is_definition"] = bool(at_definition)
            if target.get("candidates"):
                base["candidates"] = [_chunk_brief(item) for item in target["candidates"][:5]]
            base["symbol"] = symbol
            base["found"] = True

    if enclosing is not None:
        node = enclosing["node"]
        name_node = _declared_name_node(node, resolved_language)
        chunk = _chunk_for_node(parsed, node, _node_text(name_node) if name_node is not None else "")
        if chunk is not None:
            brief = _chunk_symbol(chunk, plain)
            brief["kind"] = chunk.kind
            brief["path"] = chunk.path
        else:
            kind = enclosing["kind"]
            if kind == "function" and _inside_class(node):
                kind = "method"
            brief = _node_symbol(node, name_node, kind, resolved_language, content, plain, raw_lines)
            brief["path"] = relative
        base["enclosing"] = brief

    if symbol is not None:
        rel = _relations(
            {
                **symbol,
                "path": symbol.get("path") or relative,
            },
            chunks,
            cursor["line"],
            index=index,
        )
        base.update(rel)
        related: list[str] = []
        related.extend(item.get("path") or "" for item in rel["callers"])
        related.extend(item.get("path") or "" for item in rel["callees"])
        related.extend(_resolved_imports(index, relative))
        if index is not None:
            try:
                related.extend(index.graph.neighbors(relative))
            except Exception:
                pass
        if symbol.get("path") and symbol.get("path") != relative:
            related.insert(0, str(symbol["path"]))
        base["related_files"] = [
            path for path in dict.fromkeys(related) if path and path != relative
        ][:24]
        if include_diagnostics:
            base["diagnostics"] = _diagnostics(
                content,
                resolved_language,
                symbol,
                cursor["line"],
                symbol.get("path") == relative,
            )
        if include_context and index is not None:
            query = " ".join(
                part
                for part in [
                    symbol.get("name") or "",
                    symbol.get("signature") or "",
                    symbol.get("doc") or "",
                    symbol.get("code") or "",
                ]
                if part
            )
            blocks = index.retrieve(
                query[:6000],
                "",
                file_path=relative,
                language=resolved_language,
                top_k=6,
            )
            blocks = [
                block
                for block in blocks
                if not (
                    block.get("path") == symbol.get("path")
                    and block.get("symbol") == symbol.get("name")
                    and int(block.get("start_line") or 0) == int(symbol.get("start_line") or 0)
                )
            ]
            for block in blocks:
                block["code"] = str(block.get("code") or "")[:2500]
            base["context"] = {
                "blocks": blocks[:5],
                "text": index.format_context(blocks[:5], max_chars=3500),
                "chars": len(index.format_context(blocks[:5], max_chars=3500)),
                "indexed": True,
            }
        else:
            base["context"] = {"blocks": [], "text": "", "chars": 0, "indexed": index is not None}
        base["notes"].append("调用关系基于名称级静态解析，动态派发、重载与反射可能遗漏；关系带 confidence（same_file/imported/same_language/name_only），name_only 与 ambiguous 的结果需人工确认。")
        if index is None:
            base["notes"].append("当前工作区尚未建立索引，调用关系和相关上下文为空。")
    elif include_diagnostics:
        base["diagnostics"] = _diagnostics(
            content,
            resolved_language,
            None,
            cursor["line"],
            False,
        )
    return base


def _resolved_imports(index, relative: str) -> list[str]:
    if index is None:
        return []
    graph = getattr(index, "graph", None)
    if graph is None:
        return []
    return list(graph.resolved.get(relative, []))
