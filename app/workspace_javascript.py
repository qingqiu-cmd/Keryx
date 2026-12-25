"""JavaScript / TypeScript multi-file import and export checks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .workspace_common import workspace_issue


_IMPORT_RE = re.compile(
    r"""import\s+(?:type\s+)?(?P<clause>[^;]*?)\s+from\s+["'](?P<path>[^"']+)["']""",
    re.S,
)
_SIDE_EFFECT_RE = re.compile(r"""import\s+["'](?P<path>[^"']+)["']""")
_REQUIRE_RE = re.compile(
    r"""(?:const|let|var)\s+(?P<target>\{[^}]*\}|[A-Za-z_$][\w$]*)\s*=\s*require\(\s*["'](?P<path>[^"']+)["']\s*\)"""
)
_DYNAMIC_IMPORT_RE = re.compile(r"""import\(\s*["'](?P<path>[^"']+)["']\s*\)""")

_EXPORT_DECL_RE = re.compile(
    r"""\bexport\s+(?:declare\s+)?(?:async\s+)?(?:abstract\s+)?(?:function\*?|class|const|let|var|interface|type|enum|namespace)\s+(?P<name>[A-Za-z_$][\w$]*)"""
)
_EXPORT_LIST_RE = re.compile(r"""\bexport\s*\{(?P<body>[^}]*)\}""", re.S)
_EXPORT_STAR_RE = re.compile(r"""\bexport\s*\*\s*(?:as\s+(?P<alias>[A-Za-z_$][\w$]*)\s*)?from\s+["'](?P<path>[^"']+)["']""")
_EXPORT_STAR_AS_RE = re.compile(r"""\bexport\s*\*\s*as\s+(?P<alias>[A-Za-z_$][\w$]*)\s+from\s+["'](?P<path>[^"']+)["']""")
_EXPORT_DEFAULT_RE = re.compile(r"""\bexport\s+default\b""")
_EXPORT_DESTRUCTURE_RE = re.compile(r"""\bexport\s+(?:const|let|var)\s*\{(?P<body>[^}]*)\}""", re.S)
_CJS_OBJECT_RE = re.compile(r"""\bmodule\.exports\s*=\s*\{(?P<body>.*?)\}\s*;?""", re.S)
_CJS_NAMED_RE = re.compile(r"""(?:\bmodule\.exports\.|\bexports\.)(?P<name>[A-Za-z_$][\w$]*)\s*=""")
_CJS_ASSIGN_RE = re.compile(r"""\bmodule\.exports\s*=""")
_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".json")
_TYPE_EXTENSIONS = (".ts", ".tsx", ".mts", ".cts")
_EXPORT_EXT = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")


@dataclass
class _JsModule:
    path: str
    exports: set[str] = field(default_factory=set)
    has_default: bool = False
    has_star_reexport: bool = False


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, max(0, offset)) + 1


def _clean_name(value: str) -> str:
    value = re.sub(r"\btype\s+", "", value or "").strip()
    value = re.split(r"\s+as\s+", value)[0].strip()
    return value


def _strip_type(raw: str) -> str:
    return re.sub(r"^type\s+", "", (raw or "").strip())


def _parse_import_names(body: str) -> list[str]:
    names: list[str] = []
    for part in (body or "").split(","):
        raw = _strip_type(part)
        if not raw:
            continue
        if ":" in raw:
            name = raw.split(":", 1)[0].strip()
        else:
            name = re.split(r"\s+as\s+", raw)[0].strip()
        if name:
            names.append(name)
    return names


def _parse_export_names(body: str) -> list[str]:
    names: list[str] = []
    for part in (body or "").split(","):
        raw = _strip_type(part)
        if not raw:
            continue
        name = re.split(r"\s+as\s+", raw)[-1].strip()
        if name:
            names.append(name)
    return names


def _parse_binding_names(body: str) -> list[str]:
    names: list[str] = []
    for part in (body or "").split(","):
        raw = _strip_type(part)
        if not raw:
            continue
        if ":" in raw:
            name = raw.split(":", 1)[1].strip()
        else:
            name = raw
        name = name.split("=", 1)[0].strip()
        if name:
            names.append(name)
    return names


def _parse_cjs_object(body: str) -> list[str]:
    names: list[str] = []
    for part in (body or "").split(","):
        raw = part.strip()
        if not raw:
            continue
        key = raw.split(":", 1)[0].strip().strip("'\"")
        if re.match(r"^[A-Za-z_$][\w$]*$", key):
            names.append(key)
    return names


def _module_info(path: str, content: str) -> _JsModule:
    module = _JsModule(path=path)
    for match in _EXPORT_DECL_RE.finditer(content):
        module.exports.add(match.group("name"))
    for match in _EXPORT_DESTRUCTURE_RE.finditer(content):
        module.exports.update(_parse_binding_names(match.group("body")))
    for match in _EXPORT_LIST_RE.finditer(content):
        for name in _parse_export_names(match.group("body")):
            module.exports.add(name)
            if name == "default":
                module.has_default = True
    if _EXPORT_DEFAULT_RE.search(content):
        module.has_default = True
    for match in _EXPORT_STAR_RE.finditer(content):
        module.has_star_reexport = True
        alias = match.groupdict().get("alias")
        if alias:
            module.exports.add(alias)
    if _CJS_ASSIGN_RE.search(content):
        module.has_default = True
        for match in _CJS_OBJECT_RE.finditer(content):
            module.exports.update(_parse_cjs_object(match.group("body")))
    for match in _CJS_NAMED_RE.finditer(content):
        name = match.group("name")
        module.exports.add(name)
        if name == "default":
            module.has_default = True
    return module


def _import_records(path: str, content: str) -> list[dict]:
    records: list[dict] = []

    def add(path_value: str, *, names=(), default=False, namespace=False, line=0, kind="import"):
        records.append(
            {
                "path": path_value,
                "names": list(names),
                "default": bool(default),
                "namespace": bool(namespace),
                "line": line,
                "kind": kind,
            }
        )

    for match in _IMPORT_RE.finditer(content):
        clause = match.group("clause") or ""
        line = _line_of(content, match.start())
        named: list[str] = []
        brace = re.search(r"\{(.*?)\}", clause, re.S)
        if brace:
            named = _parse_import_names(brace.group(1))
        before = clause[: brace.start()] if brace else clause
        namespace = bool(re.search(r"\*\s+as\s+[A-Za-z_$][\w$]*", before))
        has_default = bool(
            re.match(r"\s*(?:[A-Za-z_$][\w$]*|type\s+[A-Za-z_$][\w$]*)", before)
        )
        if brace:
            has_default = bool(
                re.match(r"\s*(?:[A-Za-z_$][\w$]*|type\s+[A-Za-z_$][\w$]*)\s*,", before)
            )
        add(
            match.group("path"),
            names=named,
            default=has_default,
            namespace=namespace,
            line=line,
        )

    for match in _SIDE_EFFECT_RE.finditer(content):
        add(match.group("path"), line=_line_of(content, match.start()))

    for match in _REQUIRE_RE.finditer(content):
        target = match.group("target").strip()
        if target.startswith("{"):
            names = _parse_import_names(target[1:-1])
            add(
                match.group("path"),
                names=names,
                line=_line_of(content, match.start()),
                kind="require",
            )
        else:
            add(
                match.group("path"),
                line=_line_of(content, match.start()),
                kind="require",
            )

    for match in _DYNAMIC_IMPORT_RE.finditer(content):
        add(
            match.group("path"),
            line=_line_of(content, match.start()),
            kind="dynamic",
        )
    return records


def _relative(path: str) -> bool:
    return path.startswith(".") or path.startswith("/") or path.startswith("\\")


def _resolve_local(
    source: str,
    requested: str,
    js_paths: set[str],
    lower_paths: dict[str, str],
) -> tuple[str | None, bool]:
    raw = requested.split("?", 1)[0].split("#", 1)[0]
    if not _relative(raw):
        return None, False
    current_parent = PurePosixPath(source).parent
    if raw.startswith(("/", "\\")):
        base = PurePosixPath(raw.lstrip("/\\"))
    else:
        base = current_parent / raw.replace("\\", "/")
    base_text = str(base)
    candidates: list[str] = []
    if PurePosixPath(base_text).suffix in _EXTENSIONS:
        candidates.append(base_text)
        if base_text.endswith(".js"):
            candidates.extend(base_text[:-3] + ext for ext in _TYPE_EXTENSIONS)
        elif base_text.endswith(".mjs"):
            candidates.append(base_text[:-4] + ".mts")
        elif base_text.endswith(".cjs"):
            candidates.append(base_text[:-4] + ".cts")
    else:
        candidates.extend(base_text + ext for ext in _EXTENSIONS)
        candidates.extend(
            str(PurePosixPath(base_text) / f"index{ext}") for ext in _EXPORT_EXT
        )
    for candidate in candidates:
        if candidate in js_paths:
            return candidate, False
    lowered = base_text.lower()
    # Case-only mismatch is a common Windows/macOS/Linux portability bug.
    candidates_lower = [item.lower() for item in candidates]
    for candidate in candidates_lower:
        if candidate in lower_paths:
            return lower_paths[candidate], True
    return None, False


def analyze_javascript(files: list[dict]) -> tuple[list[dict], dict]:
    js_files = [
        item
        for item in files
        if item.get("language") == "javascript" and item["role"] == "source"
    ]
    modules = {item["path"]: _module_info(item["path"], item.get("content", "")) for item in js_files}
    records_by_file = {
        item["path"]: _import_records(item["path"], item.get("content", ""))
        for item in js_files
    }
    js_paths = set(modules)
    lower_paths = {path.lower(): path for path in js_paths}
    issues: list[dict] = []
    graph: dict[str, set[str]] = {path: set() for path in js_paths}
    edge_lines: dict[tuple[str, str], int] = {}

    for source in js_paths:
        for record in records_by_file[source]:
            target, case_only = _resolve_local(source, record["path"], js_paths, lower_paths)
            if not target:
                if _relative(record["path"]):
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            severity="high",
                            category="imports",
                            rule_id="js.missing-local-module",
                            title=f"找不到相对模块 {record['path']}",
                            message="该相对路径解析不到已载入的 JavaScript/TypeScript 文件。",
                            suggestion="检查文件扩展名、目录层级、大小写和是否忘记载入该文件。",
                            related_files=[source],
                        )
                    )
                continue
            if case_only:
                issues.append(
                    workspace_issue(
                        file=source,
                        line=record["line"],
                        severity="medium",
                        category="imports",
                        rule_id="js.case-mismatch",
                        title=f"模块路径大小写不一致：{record['path']}",
                        message=f"工作区中实际存在的路径是 {target}，在 Windows 能过、Linux 可能失败。",
                        suggestion="统一 import 路径和文件大小写。",
                        related_files=[source, target],
                    )
                )
            graph[source].add(target)
            edge_lines.setdefault((source, target), record["line"])
            if target.endswith(".json"):
                continue
            imported_module = modules.get(target)
            if not imported_module:
                continue
            if record["default"] and not imported_module.has_default:
                if not imported_module.has_star_reexport:
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            severity="high",
                            category="imports",
                            rule_id="js.missing-default-export",
                            title=f"{target} 没有默认导出",
                            message="源文件使用了 default import，但目标模块没有 export default 或 CommonJS module.exports。",
                            suggestion="改为具名导入，或在目标模块中补上默认导出。",
                            related_files=[source, target],
                        )
                    )
            if record["names"]:
                for name in record["names"]:
                    if name in imported_module.exports or name == "default" and imported_module.has_default:
                        continue
                    if imported_module.has_star_reexport:
                        continue
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            severity="high",
                            category="imports",
                            rule_id="js.missing-export",
                            title=f"{target} 没有导出 {name}",
                            message="导入的名称在目标模块的 export 声明中不存在。",
                            suggestion="检查名称拼写、是否漏写 export，或目标文件是否是最新版本。",
                            related_files=[source, target],
                        )
                    )

    cycles: list[list[str]] = []
    seen_cycle_sets: set[tuple[str, ...]] = set()
    visited: set[str] = set()
    stack: list[str] = []
    in_stack: set[str] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for target in sorted(graph.get(node, set())):
            if target not in visited:
                dfs(target)
            elif target in in_stack:
                start = stack.index(target)
                cycle = stack[start:] + [target]
                key = tuple(sorted(set(cycle)))
                if key not in seen_cycle_sets:
                    seen_cycle_sets.add(key)
                    cycles.append(cycle)
        stack.pop()
        in_stack.discard(node)

    for node in sorted(graph):
        if node not in visited:
            dfs(node)

    for cycle in cycles:
        unique = list(dict.fromkeys(cycle))
        line = edge_lines.get((cycle[0], cycle[1]), 0) if len(cycle) > 1 else 0
        issues.append(
            workspace_issue(
                file=cycle[0],
                line=line,
                severity="medium",
                category="imports",
                rule_id="js.import-cycle",
                title="检测到循环导入：" + " → ".join(unique),
                message="模块之间存在循环依赖，初始化顺序可能导致 undefined 或运行时错误。",
                suggestion="提取共享类型/工具到独立模块，或把一侧改为按需动态导入。",
                related_files=unique + ([cycle[0]] if cycle else []),
            )
        )

    metrics = {
        "javascript_files": len(js_files),
        "javascript_module_edges": sum(len(targets) for targets in graph.values()),
        "javascript_import_cycles": len(cycles),
    }
    return issues, metrics
