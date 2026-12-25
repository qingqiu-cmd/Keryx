"""Real Vivado/XSim evidence collection.

The first toolchain action deliberately stays small and non-destructive:
compile the design sources with xvlog and elaborate the top module with
xelab in a temporary work directory. It does not run synthesis or write into
the user's Vivado project.
"""

from __future__ import annotations

import shutil
import subprocess
import time
import uuid
from pathlib import Path

from ..config import PROJECT_ROOT
from .common import to_windows_path, vivado_issue
from .process import run_command


def _quote(value: str) -> str:
    return '"' + value.replace('"', '\\"') + '"'


def _error_issues(
    log_path: str,
    text: str,
    *,
    tool: str,
) -> list[dict]:
    issues: list[dict] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not (line.startswith("ERROR:") or line.startswith("CRITICAL WARNING:")):
            continue
        evidence = [{"file": log_path, "line": number, "text": line.strip()}]
        issues.append(
            vivado_issue(
                file=log_path,
                line=number,
                severity="high" if line.startswith("ERROR:") else "medium",
                category="tool",
                rule_id=f"vivado.tool.{tool}",
                title=f"{tool} 报告真实编译/elaborate 错误",
                message=line.strip()[:1000],
                suggestion="根据工具原文定位 RTL/端口/库/参数问题；修复后重新运行真实工具检查。",
                evidence=evidence,
                scope="tool",
            )
        )
        if len(issues) >= 20:
            break
    return issues


def run_compile_evidence(project: dict, settings, cancel_event=None) -> tuple[dict, list[dict]]:
    if not getattr(settings, "vivado_run_enabled", True):
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": "KERYX_VIVADO_RUN_ENABLED=false",
            "issues": [],
        }, []

    source_files = [
        item
        for item in project.get("source_files", [])
        if item.get("exists")
        and Path(item["path"]).suffix.lower() in {".v", ".sv"}
    ]
    top = project.get("top_module") or ""
    if not source_files:
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": "工程没有可用的 Verilog/SystemVerilog 设计源文件。",
            "issues": [],
        }, []
    if not top:
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": "xpr 未提供顶层模块（TopModule），无法执行 xelab。",
            "issues": [],
        }, []

    vivado_home = Path(str(getattr(settings, "vivado_home", "")))
    if str(getattr(settings, "vivado_home", "")).lower().startswith(("c:", "d:", "e:")):
        from .common import windows_to_local

        vivado_home = windows_to_local(str(settings.vivado_home))
    settings_bat = vivado_home / "settings64.bat"
    if not settings_bat.is_file():
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": f"找不到 Vivado settings64.bat：{settings_bat}",
            "issues": [],
        }, []
    try:
        settings_bat_windows = to_windows_path(settings_bat)
        source_windows = [to_windows_path(item["path"]) for item in source_files]
    except Exception as exc:
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": f"路径无法映射到 Windows：{exc}",
            "issues": [],
        }, []

    include_dirs: list[Path] = []
    for item in source_files:
        parent = Path(item["path"]).parent
        if parent not in include_dirs:
            include_dirs.append(parent)
    for item in project.get("files", []):
        if item.get("exists") and Path(item["path"]).suffix.lower() in {".vh", ".svh"}:
            parent = Path(item["path"]).parent
            if parent not in include_dirs:
                include_dirs.append(parent)

    run_root = PROJECT_ROOT / "data" / "vivado_runs"
    run_root.mkdir(parents=True, exist_ok=True)
    workdir = run_root / f"check-{uuid.uuid4().hex[:10]}"
    workdir.mkdir(parents=True, exist_ok=False)
    batch = workdir / "run.bat"
    try:
        workdir_windows = to_windows_path(workdir)
    except Exception:
        workdir_windows = str(workdir)
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": "临时工作目录不在 Windows 可访问的 /mnt/<drive> 下。",
            "issues": [],
        }, []

    lines = [
        "@echo off",
        f"call {_quote(settings_bat_windows)} >nul",
        f"cd /d {_quote(workdir_windows)}",
        "xvlog --sv --work worklib "
        + " ".join(f"-i {_quote(to_windows_path(path))}" for path in include_dirs)
        + " "
        + " ".join(_quote(path) for path in source_windows),
        "if errorlevel 1 exit /b 1",
        f"xelab worklib.{top} -s keryx_check -L unisims_ver -L secureip -L xpm --debug typical",
    ]
    try:
        batch.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    except Exception as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "failed",
            "tool": "xvlog/xelab",
            "reason": f"无法写入临时批处理：{exc}",
            "issues": [],
        }, []

    try:
        batch_windows = to_windows_path(batch)
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "failed",
            "tool": "xvlog/xelab",
            "reason": "临时批处理路径无法映射到 Windows。",
            "issues": [],
        }, []

    try:
        result = run_command(
            [str(getattr(settings, "vivado_cmd", "cmd.exe")), "/c", batch_windows],
            timeout=float(getattr(settings, "vivado_timeout_seconds", 180.0)),
            cancel_event=cancel_event,
        )
        stdout = result["stdout"]
        stderr = result["stderr"]
        exit_code = int(result["exit_code"])
        timed_out = bool(result["timed_out"])
        cancelled = bool(result["cancelled"])
    except FileNotFoundError as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "skipped",
            "tool": "xvlog/xelab",
            "reason": f"无法启动 Windows 命令：{exc}",
            "issues": [],
        }, []
    except Exception as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "failed",
            "tool": "xvlog/xelab",
            "reason": str(exc),
            "issues": [],
        }, []

    elapsed_ms = result["elapsed_ms"]
    if cancelled:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "canceled",
            "tool": "xvlog/xelab",
            "reason": "用户取消了本次检查。",
            "issues": [],
            "cancelled": True,
        }, []
    combined = stdout + ("\n" + stderr if stderr else "")
    status = "passed" if exit_code == 0 and not timed_out else "failed"
    issues = _error_issues(project.get("xpr_path", "vivado.log"), combined, tool="xvlog-xelab")
    if status == "failed" and not issues:
        issues.append(
            vivado_issue(
                file=project.get("xpr_path", ""),
                severity="high",
                category="tool",
                rule_id="vivado.tool.failed",
                title="Vivado xvlog/xelab 执行失败",
                message=(stderr or stdout)[-800:].strip()
                or f"进程退出码 {exit_code}，未捕获到明确的 ERROR 行。",
                suggestion="查看工具输出摘要和本机 Vivado 环境，修复后重新运行。",
                scope="tool",
            )
        )
    if timed_out:
        issues.append(
            vivado_issue(
                file=project.get("xpr_path", ""),
                severity="medium",
                category="tool",
                rule_id="vivado.tool.timeout",
                title="Vivado xvlog/xelab 执行超时",
                message=f"超过 {getattr(settings, 'vivado_timeout_seconds', 180.0)} 秒仍未结束。",
                suggestion="确认是否有大型工程/许可/环境问题；本工具不会在超时后继续等待。",
                scope="tool",
            )
        )
    shutil.rmtree(workdir, ignore_errors=True)
    return {
        "status": status,
        "tool": "Vivado XSim v2024.2 (xvlog/xelab)",
        "command": "xvlog --sv --work worklib ... ; xelab worklib.<top> -s keryx_check",
        "exit_code": exit_code,
        "elapsed_ms": elapsed_ms,
        "timed_out": timed_out,
        "top_module": top,
        "source_count": len(source_files),
        "stdout_tail": stdout[-12000:],
        "stderr_tail": stderr[-4000:],
        "issues": issues,
        "workdir_cleaned": True,
    }, issues
