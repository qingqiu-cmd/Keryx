"""Standalone single-file Verilog/SystemVerilog diagnosis.

This uses the real xvlog compiler for one file only.  It deliberately does not
elaborate the whole project, so a broken project cannot prevent a clean file
from being diagnosed independently.
"""

from __future__ import annotations

from pathlib import Path

from ..config import settings as default_settings
from .common import (
    display_path,
    resolve_xpr_path,
    windows_to_local,
)
from .plain import attach_plain
from .project import parse_xpr
from .tools import run_xvlog_file


def _prepare_context(file_path: Path, xpr_path: str, settings) -> tuple[Path, list[Path], list[str], dict, str]:
    project: dict = {}
    xpr_error = ""
    include_dirs: list[Path] = [file_path.parent]
    defines: list[str] = []
    project_root = file_path.parent
    if xpr_path:
        try:
            xpr = resolve_xpr_path(
                xpr_path,
                tuple(getattr(settings, "vivado_project_roots", ())),
                allow_unlisted=True,
            )
            project = parse_xpr(xpr)
            candidate_root = Path(project.get("scan_root") or xpr.parent)
            try:
                file_path.relative_to(candidate_root)
                project_root = candidate_root
            except ValueError:
                project_root = file_path.parent
            matching_set = None
            for file_set in project.get("file_sets", []):
                for item in file_set.get("files", []):
                    try:
                        if Path(item["path"]).resolve() == file_path.resolve():
                            matching_set = file_set
                            break
                    except Exception:
                        continue
                if matching_set:
                    break
            if matching_set:
                for value in matching_set.get("include_dirs", []):
                    path = Path(value)
                    if path.is_dir() and path not in include_dirs:
                        include_dirs.append(path)
                defines = list(matching_set.get("defines", []))
            else:
                for value in (
                    list(project.get("include_dirs", []))
                    + list(project.get("simulation_include_dirs", []))
                ):
                    path = Path(value)
                    if path.is_dir() and path not in include_dirs:
                        include_dirs.append(path)
                for value in list(project.get("defines", [])) + list(project.get("simulation_defines", [])):
                    if value not in defines:
                        defines.append(value)
        except Exception as exc:
            xpr_error = str(exc)
    return project_root, include_dirs, defines, project, xpr_error


def diagnose_file(
    file_path: str,
    *,
    xpr_path: str = "",
    settings=None,
    cancel_event=None,
) -> tuple[dict, list[dict]]:
    settings = settings or default_settings
    local = windows_to_local(file_path)
    try:
        local = local.resolve()
    except Exception:
        pass
    if not local.is_file():
        raise ValueError(f"找不到要诊断的文件：{file_path}")
    if local.suffix.lower() not in {".v", ".sv"}:
        raise ValueError("单文件诊断只接受 Verilog/SystemVerilog 的 .v 或 .sv 文件。")

    project_root, include_dirs, defines, project, xpr_error = _prepare_context(
        local, xpr_path, settings
    )
    tool, issues = run_xvlog_file(
        local,
        include_dirs=include_dirs,
        defines=defines,
        settings=settings,
        project_root=project_root,
        project_version=str(project.get("vivado_version") or ""),
        cancel_event=cancel_event,
    )
    for issue in issues:
        issue.setdefault("blocking", issue.get("category") == "tool")
        issue.setdefault("root", bool(issue.get("blocking")))
        issue.setdefault("phase", "xvlog")
    is_tool_error = bool(
        any(item.get("blocking") for item in issues) or tool.get("status") == "failed"
    )
    has_warning = any(item.get("severity") in {"medium", "low", "info"} for item in issues)
    if tool.get("status") in {"skipped", "not_run"}:
        status = "unavailable"
    elif is_tool_error:
        status = "error"
    elif has_warning:
        status = "warnings"
    else:
        status = "ok"
    source_name = display_path(local, project_root)
    if tool.get("status") == "passed" and status in {"ok", "warnings"}:
        summary = (
            f"{source_name} 通过 xvlog 单文件编译"
            + (f"，有 {len(issues)} 条警告" if issues else "")
            + "。单文件诊断不等同于整工程 elaboration。"
        )
    elif tool.get("status") == "skipped":
        summary = (
            f"{source_name} 的单文件诊断未运行："
            + str(tool.get("reason") or "真实 xvlog 不可用")
        )
    elif tool.get("status") == "failed":
        summary = (
            f"{source_name} 的单文件 xvlog 编译失败，"
            f"退出码 {tool.get('exit_code')}，捕获 {len(issues)} 条工具诊断。"
        )
    else:
        summary = f"{source_name} 的单文件诊断未得到可用结果。"
    notes = (
        "单文件诊断只运行 xvlog，不加载整个工程的其它文件，也不运行 xelab。"
        "错误码、行号、列号和原始输出来自真实工具；列号缺失时会尝试根据工具消息中的符号推导，并明确标注。"
        "模型不参与事实判定。"
    )
    if xpr_error:
        notes += f" 读取 .xpr 时遇到问题，已退回文件所在目录：{xpr_error}"
    next_steps = [
        "修复第一个阻塞错误后，重新运行单文件诊断。",
        "确认 xvlog 未报错后，再运行全项目 xvlog + xelab，检查跨文件端口/模块/参数问题。",
        "全项目通过后，再运行 report_methodology / check_timing；时序与 CDC 可留到下一阶段。",
    ]
    result = {
        "status": status,
        "summary": summary,
        "file": source_name,
        "file_path": str(local),
        "xpr_path": str(project.get("xpr_path") or xpr_path or ""),
        "xpr_error": xpr_error,
        "project": {
            "name": project.get("name", ""),
            "top_module": project.get("top_module", ""),
            "part": project.get("part", ""),
            "vivado_version": project.get("vivado_version", ""),
        },
        "tool_run": tool,
        "issues": issues,
        "blocking_count": sum(1 for item in issues if item.get("blocking")),
        "warning_count": sum(
            1 for item in issues if item.get("severity") in {"medium", "low", "info"}
        ),
        "include_dir_count": len(include_dirs),
        "define_count": len(defines),
        "next_steps": next_steps,
        "notes": notes,
    }
    attach_plain(result)
    return result, issues
