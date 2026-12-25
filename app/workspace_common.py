"""Shared helpers for multi-file workspace checks."""

from __future__ import annotations

from pathlib import PurePosixPath

from .analyzers.common import (
    SEVERITY_LABELS,
    SEVERITY_ORDER,
    build_static_summary,
    calculate_score,
    count_by_severity,
    make_issue,
)
from .utils import LANGUAGE_LABELS, language_label


CODE_EXTENSIONS = {
    ".py": "python",
    ".java": "java",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "javascript",
    ".tsx": "javascript",
    ".c": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
    ".v": "verilog",
    ".sv": "verilog",
    ".vh": "verilog",
    ".svh": "verilog",
}

ROLE_LABELS = {
    "source": "源文件",
    "requirements": "Python 依赖清单",
    "pyproject": "Python 项目清单",
    "package-json": "JavaScript 依赖清单",
    "pom": "Maven 构建清单",
    "gradle": "Gradle 构建清单",
    "other": "其他文件",
}


def classify_workspace_path(path: str) -> str:
    """Return the role used by the workspace analyzer."""
    normalized = str(PurePosixPath((path or "").replace("\\", "/")))
    name = PurePosixPath(normalized).name.lower()
    suffix = PurePosixPath(name).suffix.lower()
    if suffix == ".txt" and (
        name.startswith("requirements") or "requirements" in PurePosixPath(normalized).parts
    ):
        return "requirements"
    if name == "pyproject.toml":
        return "pyproject"
    if name == "package.json":
        return "package-json"
    if name == "pom.xml":
        return "pom"
    if name in {"build.gradle", "build.gradle.kts"}:
        return "gradle"
    if suffix in CODE_EXTENSIONS:
        return "source"
    return "other"


def language_from_path(path: str) -> str:
    suffix = PurePosixPath((path or "").replace("\\", "/")).suffix.lower()
    return CODE_EXTENSIONS.get(suffix, "")


def display_language(role: str, path: str, requested: str = "auto") -> tuple[str, str]:
    """Return a display language and label for a workspace file."""
    if role in {"requirements", "pyproject"}:
        return "python", ROLE_LABELS[role]
    if role == "package-json":
        return "javascript", ROLE_LABELS[role]
    if role in {"pom", "gradle"}:
        return "java", ROLE_LABELS[role]
    detected = language_from_path(path)
    if role == "source" and detected:
        return detected, language_label(detected)
    if requested and requested != "auto":
        return requested, language_label(requested)
    if detected:
        return detected, language_label(detected)
    return "text", ROLE_LABELS["other"]


def workspace_issue(
    *,
    file: str,
    line: int = 0,
    column: int = 0,
    severity: str = "medium",
    category: str = "project",
    rule_id: str = "project.rule",
    title: str,
    message: str,
    suggestion: str,
    related_files: list[str] | None = None,
    scope: str = "project",
    source: str = "static",
) -> dict:
    item = make_issue(
        severity=severity,
        line=line,
        category=category,
        title=title,
        message=message,
        suggestion=suggestion,
        source=source,
    )
    item.update(
        {
            "file": file,
            "column": max(0, int(column or 0)),
            "rule_id": rule_id,
            "scope": scope,
            "related_files": related_files or [],
        }
    )
    return item


def dedupe_workspace_issues(issues: list[dict]) -> list[dict]:
    seen: set[tuple] = set()
    result: list[dict] = []
    for item in issues:
        key = (
            item.get("file", ""),
            item.get("line", 0),
            item.get("column", 0),
            item.get("category", ""),
            item.get("rule_id", ""),
            item.get("title", ""),
            item.get("scope", ""),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def sort_workspace_issues(issues: list[dict]) -> list[dict]:
    return sorted(
        issues,
        key=lambda item: (
            -SEVERITY_ORDER.get(str(item.get("severity", "info")), 0),
            item.get("file", ""),
            int(item.get("line", 0) or 0),
            item.get("title", ""),
        ),
    )


def workspace_summary(issues: list[dict]) -> tuple[str, int]:
    project_issues = [item for item in issues if item.get("scope") != "file"]
    file_issues = [item for item in issues if item.get("scope") == "file"]
    if not issues:
        return (
            "项目级规则未发现跨文件问题；单文件规则也未发现明显问题。"
            "未载入的文件、第三方包 API 和运行时行为仍需单独验证。",
            calculate_score(issues),
        )

    parts: list[str] = []
    if project_issues:
        counts = count_by_severity(project_issues)
        detail = "、".join(
            f"{SEVERITY_LABELS[severity]} {counts[severity]} 个"
            for severity in ("critical", "high", "medium", "low", "info")
            if counts[severity]
        )
        parts.append(f"项目级规则发现 {len(project_issues)} 个跨文件问题（{detail}）")
    else:
        parts.append("项目级规则未发现跨文件问题")
    if file_issues:
        parts.append(f"单文件规则发现 {len(file_issues)} 个问题")
    else:
        parts.append("单文件规则未发现明显问题")
    return "；".join(parts) + "。结果基于已载入文件，未执行代码。", calculate_score(issues)
