"""C/C++ local include and multiple-definition checks."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from .workspace_common import workspace_issue


_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.M)
_CPP_DEF_RE = re.compile(
    r"^(?P<prefix>[A-Za-z_][\w:<>,\s*&~]*?\s+)"
    r"(?P<name>(?:\w+::)*\w+)\s*\((?P<params>[^;{}]*)\)\s*"
    r"(?P<const>const\s*)?(?:noexcept\s*)?(?:\s*override\s*)?\{",
    re.M | re.S,
)
_CONTROL_NAMES = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "else",
    "do",
    "return",
    "sizeof",
    "alignof",
    "decltype",
    "static_assert",
}
_CPP_SOURCE_EXT = {".c", ".cc", ".cpp", ".cxx"}


def _resolve_include(
    source: str,
    requested: str,
    cpp_paths: set[str],
) -> str | None:
    raw = requested.replace("\\", "/")
    source_parent = PurePosixPath(source).parent
    candidates: list[str] = [str(source_parent / raw)]
    parent = source_parent
    while str(parent) not in {"", "."}:
        candidates.append(str(parent / raw))
        parent = parent.parent
    candidates.append(raw)
    for candidate in candidates:
        if candidate in cpp_paths:
            return candidate
    suffix = "/" + raw.lstrip("/")
    matches = sorted(path for path in cpp_paths if path.endswith(suffix) or path == raw)
    return matches[0] if matches else None


def _function_definitions(path: str, content: str) -> list[dict]:
    found: list[dict] = []
    for match in _CPP_DEF_RE.finditer(content):
        prefix = match.group("prefix") or ""
        name = match.group("name") or ""
        if name.split("::")[-1] in _CONTROL_NAMES:
            continue
        if re.search(r"\b(?:inline|static|constexpr)\b", prefix):
            continue
        params = re.sub(r"\s+", "", match.group("params") or "")
        if name == "main":
            params = ""
        key = f"{name}({params})"
        found.append(
            {
                "key": key,
                "name": name,
                "line": content.count("\n", 0, match.start()) + 1,
                "path": path,
            }
        )
    return found


def analyze_cpp(files: list[dict]) -> tuple[list[dict], dict]:
    cpp_files = [
        item
        for item in files
        if item.get("language") == "cpp" and item["role"] == "source"
    ]
    cpp_paths = {item["path"] for item in cpp_files}
    issues: list[dict] = []
    graph: dict[str, set[str]] = {item["path"]: set() for item in cpp_files}
    edge_lines: dict[tuple[str, str], int] = {}
    include_count = 0

    for item in cpp_files:
        source = item["path"]
        for match in _INCLUDE_RE.finditer(item.get("content", "")):
            include_count += 1
            line = item["content"].count("\n", 0, match.start()) + 1
            requested = match.group(1)
            target = _resolve_include(source, requested, cpp_paths)
            if target:
                graph[source].add(target)
                edge_lines.setdefault((source, target), line)
            else:
                issues.append(
                    workspace_issue(
                        file=source,
                        line=line,
                        severity="high",
                        category="includes",
                        rule_id="cpp.missing-local-header",
                        title=f'找不到本地头文件 "{requested}"',
                        message=(
                            "带引号的 include 在已载入的 C/C++ 文件和常见相对路径下"
                            "都没有解析到目标文件。"
                        ),
                        suggestion="检查头文件路径、名称大小写，或确认该头文件已一起载入。",
                        related_files=[source],
                    )
                )

    cycles: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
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
                if key not in seen:
                    seen.add(key)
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
                category="includes",
                rule_id="cpp.include-cycle",
                title="检测到头文件循环包含：" + " → ".join(unique),
                message="头文件互相 include 可能导致宏/类型在某一侧不可见或无限包含。",
                suggestion="用前置声明、拆分公共头文件或加入 include guard/#pragma once，并重新编译验证。",
                related_files=unique + ([cycle[0]] if cycle else []),
            )
        )

    definitions: dict[str, list[dict]] = {}
    for item in cpp_files:
        suffix = PurePosixPath(item["path"]).suffix.lower()
        if suffix not in _CPP_SOURCE_EXT:
            continue
        for definition in _function_definitions(item["path"], item.get("content", "")):
            definitions.setdefault(definition["key"], []).append(definition)

    for key, group in definitions.items():
        if len(group) < 2:
            continue
        paths = sorted({item["path"] for item in group})
        if len(paths) < 2 and len(group) < 2:
            continue
        issues.append(
            workspace_issue(
                file=group[0]["path"],
                line=group[0]["line"],
                severity="high",
                category="symbols",
                rule_id="cpp.duplicate-definition",
                title=f"全局函数 {group[0]['name']} 在多个位置重复定义",
                message=(
                    f"{key} 出现了 {len(group)} 次定义，链接时可能报 multiple definition。"
                ),
                suggestion="保留一处非 inline 定义，其余改为声明或 inline；或把函数放入匿名命名空间。",
                related_files=paths,
            )
        )

    metrics = {
        "cpp_files": len(cpp_files),
        "cpp_local_includes": include_count,
        "cpp_include_edges": sum(len(targets) for targets in graph.values()),
        "cpp_include_cycles": len(cycles),
        "cpp_global_definitions": sum(len(group) for group in definitions.values()),
    }
    return issues, metrics
