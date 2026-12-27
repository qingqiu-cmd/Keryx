"""Combine language-specific analyzers into one review result."""

from __future__ import annotations

from .common import (
    build_static_summary,
    calculate_score,
    dedupe_issues,
    sort_issues,
)
from .generic_analyzer import analyze_generic
from .python_analyzer import analyze_python


def review_code(code: str, language: str) -> dict:
    issues: list[dict] = []
    generic_issues, generic_metrics = analyze_generic(code, language)
    issues.extend(generic_issues)

    metrics = dict(generic_metrics)
    if language == "python":
        python_issues, python_metrics = analyze_python(code)
        issues.extend(python_issues)
        metrics.update(python_metrics)
        note = "Python 使用 AST 做语法与部分语义规则检查；未发现的问题仍可能需要类型检查、测试或人工审查。"
    else:
        note = (
            "当前对 Java/JavaScript/TypeScript/C++/Verilog 使用轻量模式规则，"
            "语法或类型错误请以 IDE、编译器（tsc/javac/g++）或 Vivado xvlog/xelab 的诊断为准；"
            "语义问题建议结合单元测试、Vivado 分析和人工审查。"
        )
    metrics["lines"] = len((code or "").splitlines())

    issues = sort_issues(dedupe_issues(issues))
    optimizations: list[str] = []
    for item in issues:
        if item["category"] in {"performance", "complexity", "maintainability"}:
            suggestion = item["suggestion"]
            if suggestion not in optimizations:
                optimizations.append(suggestion)

    return {
        "issues": issues,
        "score": calculate_score(issues),
        "summary": build_static_summary(issues),
        "optimizations": optimizations,
        "metrics": metrics,
        "notes": note,
    }
