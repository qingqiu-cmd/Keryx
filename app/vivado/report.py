"""Compose the Vivado project diagnosis payload."""

from __future__ import annotations

from pathlib import Path

from ..config import settings as default_settings
from .common import (
    display_path,
    resolve_xpr_path,
    sort_issues,
    vivado_issue,
)
from .logs import parse_log
from .plain import attach_plain
from .project import find_project_log, list_projects, parse_xpr
from .reports import run_vivado_reports
from .rtl import analyze_rtl
from .tools import run_compile_evidence
from .xdc import analyze_xdc


def list_vivado_projects(settings=None) -> list[dict]:
    settings = settings or default_settings
    return list_projects(tuple(getattr(settings, "vivado_project_roots", ())))


def _summary(project: dict, log: dict | None, rtl_graph: dict, xdc: dict, tool: dict, report_run: dict, issues: list[dict]) -> str:
    parts: list[str] = [
        f"{project.get('name')} · {project.get('part') or '未知器件'} · 顶层 {project.get('top_module') or '未配置'}"
    ]
    parts.append(
        f"设计源 {project.get('source_count', 0)} 个，仿真 {project.get('simulation_count', 0)} 个，"
        f"约束 {project.get('constraint_count', 0)} 个，缺失必需文件 {len(project.get('missing_required', []))} 个"
    )
    if log:
        parts.append(str(log.get("summary") or "").rstrip("。"))
    else:
        parts.append("未找到 vivado.log，日志根因检查跳过。")
    module_count = len(rtl_graph.get("modules", []))
    edge_count = len(rtl_graph.get("module_graph", {}).get("edges", []))
    parts.append(f"RTL 解析到 {module_count} 个模块、{edge_count} 条实例关系")
    if xdc:
        parts.append(
            f"XDC 解析到 {len(xdc.get('pins', []))} 条引脚约束、"
            f"{len(xdc.get('clocks', []))} 条时钟约束"
        )
    parts.append(
        f"真实工具 xvlog/xelab：{tool.get('status', 'not_run')}"
        + (f"（exit={tool.get('exit_code')}）" if tool.get("exit_code") is not None else "")
    )
    if report_run and report_run.get("status") not in {"not_run", None}:
        parts.append(
            f"方法学/时序报告：{report_run.get('status')}"
            + (f"（{report_run.get('summary')}）" if report_run.get("summary") else "")
        )
    virtual = project.get("virtual_board", {})
    if virtual:
        if virtual.get("standard_ready"):
            parts.append("EGO1 虚拟板标准模式所需 .bit + .hex 已齐备")
        else:
            missing = [name for name in ("bit", "hex") if not virtual.get(f"has_{name}")]
            parts.append("EGO1 虚拟板标准模式缺少：" + "、".join(missing))
    parts.append(f"共 {len(issues)} 个诊断项")
    return "；".join(parts) + "。"


class VivadoCancelled(Exception):
    """Raised when an interactive project check is cancelled."""


def _compose_result(
    *,
    project: dict,
    xpr: Path,
    log: dict | None,
    log_file: Path | None,
    root: Path,
    rtl_graph: dict,
    rtl_metrics: dict,
    xdc_data: dict,
    xdc_metrics: dict,
    tool: dict,
    report_run: dict,
    issues: list[dict],
) -> dict:
    issues = sort_issues(issues)
    status = "ok"
    if any(item.get("severity") in {"critical", "high"} for item in issues):
        status = "error"
    elif any(item.get("severity") in {"medium", "low"} for item in issues):
        status = "warn"
    metrics = {
        "source_count": project.get("source_count", 0),
        "simulation_count": project.get("simulation_count", 0),
        "constraint_count": project.get("constraint_count", 0),
        "missing_required_count": len(project.get("missing_required", [])),
        **rtl_metrics,
        **xdc_metrics,
        **({"log_error_count": log.get("error_count", 0), "log_root_cause_count": len(log.get("root_causes", []))} if log else {}),
        "tool_exit_code": tool.get("exit_code"),
        "report_status": report_run.get("status"),
        "report_issue_count": len(report_run.get("issues", [])),
        "issue_count": len(issues),
    }
    notes = (
        "日志根因分类基于已知模式，结论必须结合日志原行、RTL/约束和真实工具输出确认。"
        "RTL 解析优先使用 tree-sitter，解析失败时回退到轻量正则；"
        "xvlog/xelab 只验证编译/elaborate，不运行综合、实现和时序分析。"
        "本次默认不把 .bit 伪装成程序镜像；虚拟板导出是后续适配器。"
    )
    result = {
        "status": status,
        "summary": _summary(project, log, rtl_graph, xdc_data, tool, report_run, issues),
        "xpr_path": str(xpr),
        "log_path": str(log_file) if log_file else "",
        "project": project,
        "issues": issues,
        "metrics": metrics,
        "modules": rtl_graph.get("modules", []),
        "module_graph": rtl_graph.get("module_graph", {}),
        "project_index": rtl_graph.get("index", {}),
        "top_module": project.get("top_module", ""),
        "logs": log,
        "xdc": xdc_data,
        "tool_run": tool,
        "report_run": report_run,
        "artifacts": project.get("artifacts", []),
        "virtual_board": project.get("virtual_board", {}),
        "notes": notes,
    }
    return attach_plain(result)


def analyze_vivado_project(
    xpr_path: str,
    log_path: str = "",
    *,
    run_tool: bool = False,
    run_reports: bool = False,
    settings=None,
    progress=None,
    cancel_event=None,
) -> dict:
    settings = settings or default_settings
    emit = progress or (lambda _event, _payload: None)
    check_cancel = getattr(cancel_event, "is_set", lambda: False)

    def stopped() -> bool:
        return bool(check_cancel())

    def guard() -> None:
        if stopped():
            raise VivadoCancelled("检查已取消。")

    guard()
    xpr = resolve_xpr_path(
        xpr_path,
        tuple(getattr(settings, "vivado_project_roots", ())),
        allow_unlisted=True,
    )
    project = parse_xpr(xpr)
    root = Path(project["scan_root"])
    emit("progress", {
        "phase": "project",
        "name": project.get("name", ""),
        "source_count": project.get("source_count", 0),
        "constraint_count": project.get("constraint_count", 0),
    })

    log_file = find_project_log(xpr, log_path) if log_path else find_project_log(xpr)
    log = parse_log(log_file, root) if log_file and log_file.is_file() else None
    emit("progress", {
        "phase": "log",
        "error_count": log.get("error_count", 0) if log else 0,
        "root_cause_count": len(log.get("root_causes", [])) if log else 0,
        "warning_count": log.get("warning_count", 0) if log else 0,
    })
    guard()

    rtl_graph, rtl_issues, rtl_metrics = analyze_rtl(project)
    emit("progress", {
        "phase": "rtl",
        "module_count": len(rtl_graph.get("modules", [])),
        "signal_count": rtl_metrics.get("signal_count", 0),
        "issue_count": len(rtl_issues),
        "parser": "tree-sitter" if rtl_metrics.get("tree_sitter_available") else "regex",
    })
    guard()
    xdc_data, xdc_issues, xdc_metrics = analyze_xdc(project, rtl_graph)
    emit("progress", {
        "phase": "xdc",
        "pin_count": len(xdc_data.get("pins", [])),
        "clock_count": len(xdc_data.get("clocks", [])),
        "issue_count": len(xdc_issues),
    })
    guard()

    issues: list[dict] = []
    for item in project.get("missing_required", []):
        issues.append(
            vivado_issue(
                file=display_path(Path(item["path"]), root),
                severity="high",
                category="project",
                rule_id="vivado.project.missing-file",
                title=f"工程文件缺失：{item['relative_path']}",
                message="xpr 文件集中引用的必需源文件/仿真文件/约束文件不存在。",
                suggestion="恢复文件、修正文件路径，或在 Vivado 中重新添加文件。",
                scope="project",
            )
        )
    if log is None:
        issues.append(
            vivado_issue(
                file=display_path(xpr, root),
                severity="low",
                category="log",
                rule_id="vivado.log.missing",
                title="未找到 vivado.log",
                message="没有可用于根因分析的日志；只能提供 RTL/XDC 静态检查。",
                suggestion="在 Vivado 中复现一次失败流程，或通过 log_path 指定 .log 文件。",
                scope="log",
            )
        )
    else:
        issues.extend(log.get("issues", []))
    issues.extend(rtl_issues)
    issues.extend(xdc_issues)
    issues = sort_issues(issues)
    partial_tool = {
        "status": "not_run",
        "tool": "xvlog/xelab",
        "reason": "检查仍在运行。",
        "issues": [],
    }
    partial_report = {
        "status": "not_run",
        "tool": "report_methodology / check_timing",
        "reason": "检查仍在运行。",
        "issues": [],
    }
    emit("partial", _compose_result(
        project=project,
        xpr=xpr,
        log=log,
        log_file=log_file,
        root=root,
        rtl_graph=rtl_graph,
        rtl_metrics=rtl_metrics,
        xdc_data=xdc_data,
        xdc_metrics=xdc_metrics,
        tool=partial_tool,
        report_run=partial_report,
        issues=issues,
    ))
    guard()

    if run_tool and settings.vivado_run_enabled:
        tool, tool_issues = run_compile_evidence(project, settings, cancel_event=cancel_event)
        issues.extend(tool_issues)
        emit("progress", {"phase": "tool", "status": tool.get("status", "unknown")})
        guard()
    else:
        tool = {
            "status": "not_run",
            "tool": "xvlog/xelab",
            "reason": "请求未启用真实工具运行。",
            "issues": [],
        }
    if run_reports and settings.vivado_run_enabled:
        report_run, report_issues = run_vivado_reports(project, settings, cancel_event=cancel_event)
        issues.extend(report_issues)
        emit("progress", {"phase": "reports", "status": report_run.get("status", "unknown")})
        guard()
    else:
        report_run = {
            "status": "not_run",
            "tool": "report_methodology / check_timing",
            "reason": "请求未启用方法学/时序报告。",
            "issues": [],
        }
    result = _compose_result(
        project=project,
        xpr=xpr,
        log=log,
        log_file=log_file,
        root=root,
        rtl_graph=rtl_graph,
        rtl_metrics=rtl_metrics,
        xdc_data=xdc_data,
        xdc_metrics=xdc_metrics,
        tool=tool,
        report_run=report_run,
        issues=issues,
    )
    emit("progress", {"phase": "done", "status": result.get("status")})
    return result
