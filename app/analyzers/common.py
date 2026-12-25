"""Shared review issue helpers."""

from __future__ import annotations

SEVERITY_ORDER = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
    "info": 0,
}
SEVERITY_WEIGHT = {
    "critical": 26,
    "high": 15,
    "medium": 8,
    "low": 3,
    "info": 1,
}
SEVERITY_LABELS = {
    "critical": "严重",
    "high": "高",
    "medium": "中",
    "low": "低",
    "info": "提示",
}


def make_issue(
    *,
    severity: str,
    line: int,
    category: str,
    title: str,
    message: str,
    suggestion: str,
    source: str = "static",
) -> dict:
    if severity not in SEVERITY_ORDER:
        severity = "info"
    return {
        "severity": severity,
        "line": max(0, int(line or 0)),
        "category": category,
        "title": title,
        "message": message,
        "suggestion": suggestion,
        "source": source,
    }


def issue_sort_key(issue: dict) -> tuple:
    return (-SEVERITY_ORDER.get(issue.get("severity", "info"), 0), issue.get("line", 0))


def sort_issues(issues: list[dict]) -> list[dict]:
    return sorted(issues, key=issue_sort_key)


def dedupe_issues(issues: list[dict]) -> list[dict]:
    seen: set[tuple] = set()
    result: list[dict] = []
    for item in issues:
        key = (
            str(item.get("line", "")),
            str(item.get("category", "")).lower(),
            str(item.get("title", "")).lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def count_by_severity(issues: list[dict]) -> dict[str, int]:
    counts = {severity: 0 for severity in SEVERITY_ORDER}
    for item in issues:
        severity = str(item.get("severity", "info")).lower()
        if severity in counts:
            counts[severity] += 1
    return counts


def calculate_score(issues: list[dict]) -> int:
    """A transparent, heuristic score. It is not a formal security grade."""
    penalty = sum(
        SEVERITY_WEIGHT.get(str(item.get("severity", "info")).lower(), 1)
        for item in issues
    )
    return max(0, 100 - penalty)


def build_static_summary(issues: list[dict]) -> str:
    counts = count_by_severity(issues)
    total = len(issues)
    if total == 0:
        return "静态规则检查未发现问题。语义级问题仍需结合测试和人工审查。"
    parts = [
        f"{SEVERITY_LABELS[severity]} {counts[severity]} 个"
        for severity in ("critical", "high", "medium", "low", "info")
        if counts[severity]
    ]
    return f"静态规则共发现 {total} 个问题：" + "、".join(parts) + "。"
