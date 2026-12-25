"""Tree-sitter code chunking and import extraction.

Stage 1 supports Python, JavaScript/TypeScript, Java and C/C++. The grammar
packages are optional at import time so a missing language never blocks the
whole indexer; the Python AST fallback keeps Python usable.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from tree_sitter import Language, Parser

LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".c": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
}

_NODE_TYPES = {
    "python": {
        "function_definition": "function",
        "class_definition": "class",
    },
    "javascript": {
        "function_declaration": "function",
        "function_expression": "function",
        "method_definition": "method",
        "class_declaration": "class",
    },
    "typescript": {
        "function_declaration": "function",
        "function_expression": "function",
        "method_definition": "method",
        "class_declaration": "class",
        "interface_declaration": "interface",
        "type_alias_declaration": "type",
        "enum_declaration": "enum",
    },
    "java": {
        "method_declaration": "method",
        "constructor_declaration": "method",
        "class_declaration": "class",
        "interface_declaration": "class",
        "enum_declaration": "class",
    },
    "cpp": {
        "function_definition": "function",
        "class_specifier": "class",
        "struct_specifier": "class",
    },
}

_MODULES = {
    "python": "tree_sitter_python",
    "javascript": "tree_sitter_javascript",
    "typescript": "tree_sitter_typescript",
    "java": "tree_sitter_java",
    "cpp": "tree_sitter_cpp",
}

_CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_KEYWORDS = {
    "if", "for", "while", "switch", "catch", "return", "function", "def",
    "class", "print", "super", "sizeof", "typeof", "new", "else", "elif",
    "with", "assert", "raise", "yield", "match", "case",
}


@dataclass
class CodeChunk:
    id: str
    path: str
    symbol: str
    kind: str
    language: str
    start_line: int
    end_line: int
    code: str
    signature: str = ""
    calls: list[str] = field(default_factory=list)


@dataclass
class ParsedFile:
    path: str
    language: str
    chunks: list[CodeChunk] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    parse_errors: int = 0
    parser: str = ""


def language_for_path(path: str) -> str:
    return LANGUAGE_BY_SUFFIX.get(PurePosixPath(path).suffix.lower(), "")


def _parser_for(language: str, tsx: bool = False) -> Parser | None:
    module_name = _MODULES.get(language)
    if not module_name:
        return None
    try:
        module = __import__(module_name)
        if module_name == "tree_sitter_typescript":
            grammar = module.language_tsx() if tsx else module.language_typescript()
        else:
            grammar = module.language()
        return Parser(Language(grammar))
    except Exception:
        return None


def _text(node) -> str:  # noqa: ANN001
    return node.text.decode("utf-8", errors="replace")


def _name(node) -> str:
    field = node.child_by_field_name("name")
    if field is not None:
        return _text(field)
    if node.type == "function_definition":
        declarator = node.child_by_field_name("declarator")
        if declarator is not None:
            return _first_identifier(declarator)
    return ""


def _first_identifier(node) -> str:  # noqa: ANN001
    if node.type.endswith("identifier"):
        return _text(node)
    for child in node.children:
        found = _first_identifier(child)
        if found:
            return found
    return ""


def _inside_class(node) -> bool:  # noqa: ANN001
    current = node.parent
    while current is not None:
        if current.type in {"class_definition", "class_declaration", "class_specifier", "struct_specifier"}:
            return True
        current = current.parent
    return False


def _calls(code: str) -> list[str]:
    found = []
    for name in _CALL_RE.findall(code):
        if name not in _KEYWORDS and name not in found:
            found.append(name)
    return found[:40]


def _signature(code: str) -> str:
    first = code.strip().splitlines()[0] if code.strip() else ""
    return first.strip()[:240]


def _chunks_from_tree(path: str, language: str, content: str, parser: Parser) -> tuple[list[CodeChunk], int]:
    tree = parser.parse(content.encode("utf-8"))
    root = tree.root_node
    chunks: list[CodeChunk] = []
    errors = 0

    def visit(node) -> None:  # noqa: ANN001
        nonlocal errors
        if node.type == "ERROR":
            errors += 1
        role = _NODE_TYPES.get(language, {}).get(node.type)
        if role:
            name = _name(node)
            if name:
                code = _text(node)
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1
                kind = role
                if role == "function" and _inside_class(node):
                    kind = "method"
                chunks.append(
                    CodeChunk(
                        id=f"{path}::{name}:{start_line}",
                        path=path,
                        symbol=name,
                        kind=kind,
                        language=language,
                        start_line=start_line,
                        end_line=end_line,
                        code=code[:12000],
                        signature=_signature(code),
                        calls=_calls(code),
                    )
                )
        for child in node.children:
            visit(child)

    visit(root)
    return chunks, errors


def _python_fallback(path: str, content: str) -> list[CodeChunk]:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []
    chunks: list[CodeChunk] = []

    def visit(node, inside_class: bool = False) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if isinstance(node, ast.ClassDef):
                kind = "class"
            else:
                kind = "method" if inside_class else "function"
            code = ast.get_source_segment(content, node) or ""
            chunks.append(
                CodeChunk(
                    id=f"{path}::{node.name}:{node.lineno}",
                    path=path,
                    symbol=node.name,
                    kind=kind,
                    language="python",
                    start_line=node.lineno,
                    end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
                    code=code[:12000],
                    signature=code.strip().splitlines()[0][:240] if code.strip() else "",
                    calls=_calls(code),
                )
            )
            for child in getattr(node, "body", []):
                visit(child, inside_class=isinstance(node, ast.ClassDef))
        else:
            for child in ast.iter_child_nodes(node):
                visit(child, inside_class=inside_class)

    visit(tree)
    return chunks


def _extract_imports(language: str, content: str) -> list[str]:
    if language == "python":
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return []
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                prefix = "." * (node.level or 0)
                module = f"{prefix}{node.module or ''}"
                imports.append(module)
        return imports
    if language in {"javascript", "typescript"}:
        found = re.findall(r"""(?:from|require\s*\()\s*['"]([^'"]+)['"]""", content)
        found += re.findall(r"""import\s*['"]([^'"]+)['"]""", content)
        return list(dict.fromkeys(found))
    if language == "java":
        return re.findall(r"^\s*import\s+(?:static\s+)?([\w.*]+)\s*;", content, re.M)
    if language == "cpp":
        return re.findall(r'^\s*#include\s*[<"]([^>"]+)[>"]', content, re.M)
    return []


def parse_tree(path: str, content: str, language: str | None = None):
    """Return (tree, language) for the current document, or (None, language)."""
    language = (language or language_for_path(path) or "").lower()
    language = _LANGUAGE_ID_ALIASES.get(language, language)
    if not language:
        return None, ""
    parser = _parser_for(language, tsx=path.lower().endswith(".tsx"))
    if parser is None:
        return None, language
    return parser.parse(content.encode("utf-8")), language


def node_roles(language: str) -> dict[str, str]:
    """Public read-only view of the declaration node roles for a language."""
    return dict(_NODE_TYPES.get(language, {}))


_LANGUAGE_ID_ALIASES = {
    "javascriptreact": "javascript",
    "typescriptreact": "typescript",
    "c": "cpp",
    "c++": "cpp",
    "cxx": "cpp",
}


def parse_file(path: str, content: str, language: str | None = None) -> ParsedFile:
    language = (language or language_for_path(path) or "").lower()
    language = _LANGUAGE_ID_ALIASES.get(language, language)
    imports = _extract_imports(language, content)
    if not language:
        return ParsedFile(path=path, language="", imports=imports)
    parser = _parser_for(language, tsx=path.lower().endswith(".tsx"))
    if parser is not None:
        chunks, errors = _chunks_from_tree(path, language, content, parser)
        if chunks or language != "python":
            return ParsedFile(
                path=path,
                language=language,
                chunks=chunks,
                imports=imports,
                parse_errors=errors,
                parser=f"tree-sitter:{language}",
            )
    if language == "python":
        fallback = _python_fallback(path, content)
        if fallback:
            return ParsedFile(
                path=path,
                language="python",
                chunks=fallback,
                imports=imports,
                parser="python-ast",
            )
    return ParsedFile(path=path, language=language, imports=imports, parser="none")
