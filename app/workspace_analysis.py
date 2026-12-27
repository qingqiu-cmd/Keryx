"""Orchestration for multi-file project checks.

The analyzer combines a fast per-file static review with project-level
rules that need more than one file: local module resolution, missing
exports, cycles, package/class structure and dependency conflicts.
"""

from __future__ import annotations

import copy
import hashlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from .analyzers.review import review_code
from .static_tools import run_static_tools
from .file_identity import detect_mismatch
from .workspace_common import (
    classify_workspace_path,
    dedupe_workspace_issues,
    display_language,
    sort_workspace_issues,
    workspace_summary,
)
from .workspace_cpp import analyze_cpp
from .workspace_dependencies import analyze_dependencies
from .workspace_java import analyze_java
from .workspace_javascript import analyze_javascript
from .workspace_python import analyze_python


# Per-file results depend only on content and language.  Keep the small cache
# in-process so refreshing a project or running the model check after a local
# check does not re-spawn ruff/mypy for unchanged files.
_FILE_CACHE: "OrderedDict[str, tuple[list[dict], int]]" = OrderedDict()
_FILE_CACHE_LOCK = Lock()
_FILE_CACHE_LIMIT = 128


def _file_cache_key(content: str, language: str) -> str:
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return f"{digest}:{language}"


def _source_issues(content: str, language: str) -> tuple[list[dict], int]:
    key = _file_cache_key(content, language)
    with _FILE_CACHE_LOCK:
        cached = _FILE_CACHE.get(key)
        if cached is not None:
            _FILE_CACHE.move_to_end(key)
            cached_issues, external_count = cached
            return copy.deepcopy(cached_issues), external_count
    try:
        result = review_code(content, language)
    except Exception:
        return [], 0
    review_issues = [dict(issue) for issue in result.get("issues", [])]
    tool_issues = run_static_tools(content, language)
    cached_issues = review_issues + [dict(issue) for issue in tool_issues]
    external_count = len(tool_issues)
    with _FILE_CACHE_LOCK:
        _FILE_CACHE[key] = (copy.deepcopy(cached_issues), external_count)
        _FILE_CACHE.move_to_end(key)
        while len(_FILE_CACHE) > _FILE_CACHE_LIMIT:
            _FILE_CACHE.popitem(last=False)
    return cached_issues, external_count


def _file_issue(item: dict, issue: dict) -> dict:
    result = dict(issue)
    result["file"] = item["path"]
    result["column"] = int(result.get("column", 0) or 0)
    result["scope"] = "file"
    result["rule_id"] = f"file.{result.get('category', 'general')}"
    result["related_files"] = []
    return result


def analyze_workspace(files: list[dict]) -> dict:
    """Analyze normalised {path, content, language} file dictionaries."""
    items: list[dict] = []
    for file in files:
        path = file["path"]
        role = classify_workspace_path(path)
        language, label = display_language(role, path, file.get("language", "auto"))
        content = file.get("content", "")
        items.append(
            {
                "path": path,
                "content": content,
                "language": language,
                "language_label": label,
                "role": role,
                "lines": len(content.splitlines()),
                "bytes": len(content.encode("utf-8")),
            }
        )

    issues: list[dict] = []
    external_tool_issues = 0
    for item in items:
        identity = detect_mismatch(item["path"], item["content"])
        if identity["mismatch"]:
            expected = identity.get("detected_language") or "?"
            current = identity.get("extension_language") or "?"
            suggested = identity.get("suggested_extension") or ""
            issues.append(
                {
                    "severity": "high",
                    "file": item["path"],
                    "line": 1,
                    "column": 0,
                    "category": "format",
                    "rule_id": "file.format-mismatch",
                    "title": f"文件格式与扩展名不一致：内容像 {expected}，当前按 {current} 解析",
                    "message": (
                        f"{item['path']} 的扩展名是 {current}，但内容更像 {expected}；"
                        "这会让语言服务、语法检查和 AI 从错误的语言开始，产生大量派生错误。"
                    ),
                    "suggestion": (
                        f"建议重命名为 *{suggested}；如果暂时不能改文件名，"
                        "可在 VS Code 中用对应语言模式重新打开。"
                    ),
                    "source": "static",
                    "scope": "project",
                    "related_files": [],
                }
            )
    source_items = [
        item
        for item in items
        if item["role"] == "source"
        and item["language"]
        in {"python", "java", "javascript", "typescript", "cpp", "verilog"}
    ]

    def analyze_source(item: dict) -> tuple[list[dict], int]:
        """Review one file; run independent tool processes outside the GIL."""
        raw_issues, external_count = _source_issues(item["content"], item["language"])
        return [_file_issue(item, issue) for issue in raw_issues], external_count

    if source_items:
        # Ruff/mypy and compiler subprocesses dominate large-project latency.
        # Keep results deterministic (map preserves input order), but run up
        # to four independent file checks at once.
        with ThreadPoolExecutor(max_workers=min(4, len(source_items))) as pool:
            for file_issues, external_count in pool.map(analyze_source, source_items):
                issues.extend(file_issues)
                external_tool_issues += external_count

    dep_issues, dep_metrics = analyze_dependencies(items)
    py_issues, py_metrics = analyze_python(items)
    js_issues, js_metrics = analyze_javascript(items)
    java_issues, java_metrics = analyze_java(items)
    cpp_issues, cpp_metrics = analyze_cpp(items)
    issues.extend(dep_issues)
    issues.extend(py_issues)
    issues.extend(js_issues)
    issues.extend(java_issues)
    issues.extend(cpp_issues)

    issues = sort_workspace_issues(dedupe_workspace_issues(issues))
    summary, score = workspace_summary(issues)

    counts_by_file: dict[str, int] = {}
    for issue in issues:
        file_path = issue.get("file", "")
        if file_path:
            counts_by_file[file_path] = counts_by_file.get(file_path, 0) + 1

    file_rows = []
    for item in items:
        file_rows.append(
            {
                "path": item["path"],
                "language": item["language"],
                "language_label": item["language_label"],
                "role": item["role"],
                "lines": item["lines"],
                "bytes": item["bytes"],
                "content": item["content"],
                "issue_count": counts_by_file.get(item["path"], 0),
            }
        )

    metrics = {
        "file_count": len(items),
        "source_file_count": sum(1 for item in items if item["role"] == "source"),
        "manifest_file_count": sum(
            1 for item in items if item["role"] not in {"source", "other"}
        ),
        "line_count": sum(item["lines"] for item in items),
        "languages": sorted(
            {
                item["language"]
                for item in items
                if item["role"] == "source" and item["language"]
            }
        ),
        "project_issue_count": sum(1 for issue in issues if issue.get("scope") != "file"),
        "file_issue_count": sum(1 for issue in issues if issue.get("scope") == "file"),
        "external_tool_issues": external_tool_issues,
        **dep_metrics,
        **py_metrics,
        **js_metrics,
        **java_metrics,
        **cpp_metrics,
    }

    notes = (
        "项目检查只分析本次载入的文件，不下载依赖、不执行代码，也不替代编译器/类型检查器；"
        "已运行可用的 ruff / Node 语法检查。"
        "循环依赖、包解析、C++ 全局定义和 Java 类解析是启发式规则；"
        "不是所有动态导入、反射、生成代码或宏展开都能被识别。"
    )
    return {
        "summary": summary,
        "score": score,
        "issues": issues,
        "root_causes": workspace_root_causes(issues),
        "metrics": metrics,
        "files": file_rows,
        "notes": notes,
        "languages": metrics["languages"],
    }


_ROOT_CAUSE_RULES = {
    "file.format-mismatch",
    "java.public-class-name",
    "js.case-mismatch",
    "workspace.missing-import",
    "workspace.missing-header",
    "workspace.missing-module",
    "cpp.missing-local-header",
}


def workspace_root_causes(issues: list[dict], limit: int = 5) -> list[dict]:
    """Prefer structural/format root causes over individual derived findings."""
    candidates = [
        issue
        for issue in issues
        if issue.get("rule_id") in _ROOT_CAUSE_RULES
        or issue.get("severity") in {"critical", "high"}
    ]
    return [
        {
            "rule_id": issue.get("rule_id"),
            "file": issue.get("file"),
            "line": issue.get("line", 0),
            "severity": issue.get("severity"),
            "title": issue.get("title"),
            "suggestion": issue.get("suggestion"),
        }
        for issue in candidates[:limit]
    ]
