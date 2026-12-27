"""Real Vivado/XSim evidence collection.

The first toolchain action deliberately stays small and non-destructive:
compile design sources with xvlog and elaborate the top module with xelab in a
temporary work directory.  It does not run synthesis or write into the user's
Vivado project.

Vivado's Windows wrapper .bat files terminate the invoking cmd.exe after some
commands.  The batch therefore invokes xvlog/xelab through a nested ``cmd /c``;
otherwise xelab would never run and a failed elaboration could look like a
pass.
"""

from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path

from ..config import PROJECT_ROOT
from .common import to_windows_path, vivado_issue
from .process import run_command
from .tool_errors import parse_simulator_runtime, parse_tool_output, simulator_version
from .version import version_info


def _quote(value: str) -> str:
    # Paths and macro values are embedded in a generated batch file.  Doubling
    # percent signs prevents cmd.exe from expanding a literal '%' in a path.
    text = str(value).replace("\r", " ").replace("\n", " ").replace("%", "%%")
    return '"' + text.replace('"', '\\"') + '"'


_DEFINE_SAFE_RE = re.compile(r"^[A-Za-z_]\w*(?:=(?:[A-Za-z0-9_./\\:+\-']+|\"[^\"\r\n]*\"))?$")


def _safe_defines(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values or []:
        text = str(value or "").strip()
        if text and _DEFINE_SAFE_RE.fullmatch(text) and text not in result:
            result.append(text)
    return result


def _prepare_workdir(label: str) -> Path:
    run_root = PROJECT_ROOT / "data" / "vivado_runs"
    run_root.mkdir(parents=True, exist_ok=True)
    workdir = run_root / f"{label}-{uuid.uuid4().hex[:10]}"
    workdir.mkdir(parents=True, exist_ok=False)
    return workdir


def _configuration_error(
    *,
    tool: str,
    reason: str,
    status: str = "skipped",
) -> tuple[dict, list[dict]]:
    return {
        "status": status,
        "tool": tool,
        "reason": reason,
        "issues": [],
        "xelab_ran": False,
        "xvlog_ran": False,
    }, []


def _run_vivado_batch(
    source_paths: list[Path],
    *,
    top: str,
    include_dirs: list[Path],
    defines: list[str],
    settings,
    tool: str,
    project_root: Path,
    project_version: str = "",
    cancel_event=None,
    label: str = "check",
    fallback_file: str = "",
    run_xsim: bool = False,
) -> tuple[dict, list[dict]]:
    vivado_home = Path(str(getattr(settings, "vivado_home", "")))
    if str(getattr(settings, "vivado_home", "")).lower().startswith(("c:", "d:", "e:")):
        from .common import windows_to_local

        vivado_home = windows_to_local(str(settings.vivado_home))
    settings_bat = vivado_home / "settings64.bat"
    if not settings_bat.is_file():
        return _configuration_error(
            tool=tool,
            reason=f"找不到 Vivado settings64.bat：{settings_bat}",
        )
    if not source_paths:
        return _configuration_error(
            tool=tool,
            reason="没有可用的 Verilog/SystemVerilog 源文件。",
        )
    try:
        settings_bat_windows = to_windows_path(settings_bat)
        source_windows = [to_windows_path(path) for path in source_paths]
        include_windows = [
            to_windows_path(path)
            for path in include_dirs
            if path and path.is_dir()
        ]
    except Exception as exc:
        return _configuration_error(
            tool=tool,
            reason=f"路径无法映射到 Windows：{exc}",
        )

    workdir = _prepare_workdir(label)
    try:
        workdir_windows = to_windows_path(workdir)
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        return _configuration_error(
            tool=tool,
            reason="临时工作目录不在 Windows 可访问的 /mnt/<drive> 下。",
        )

    xvlog_args = ["--sv", "--work", "worklib"]
    for path in include_windows:
        xvlog_args.extend(["-i", _quote(path)])
    for define in _safe_defines(defines):
        xvlog_args.extend(["-d", _quote(define)])
    xvlog_args.extend(_quote(path) for path in source_windows)
    xvlog_line = "cmd /c xvlog " + " ".join(xvlog_args)
    lines = [
        "@echo off",
        "setlocal EnableExtensions DisableDelayedExpansion",
        f"call {_quote(settings_bat_windows)} >nul",
        f"cd /d {_quote(workdir_windows)}",
        xvlog_line,
        "if errorlevel 1 exit /b 1",
    ]
    if top:
        lines.extend(
            [
                "cmd /c xelab worklib."
                + top
                + " -s keryx_check -L unisims_ver -L secureip -L xpm --debug typical",
                "if errorlevel 1 exit /b 1",
            ]
        )
    if top and run_xsim:
        lines.extend(
            [
                "cmd /c xsim keryx_check -R",
                "if errorlevel 1 exit /b 3",
            ]
        )
    batch = workdir / "run.bat"
    try:
        batch.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    except Exception as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "failed",
            "tool": tool,
            "reason": f"无法写入临时批处理：{exc}",
            "issues": [],
            "xelab_ran": False,
            "xvlog_ran": False,
        }, []

    try:
        batch_windows = to_windows_path(batch)
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        return _configuration_error(
            tool=tool,
            reason="临时批处理路径无法映射到 Windows。",
        )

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
        return _configuration_error(
            tool=tool,
            reason=f"无法启动 Windows 命令：{exc}",
        )
    except Exception as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "failed",
            "tool": tool,
            "reason": str(exc),
            "issues": [],
            "xelab_ran": False,
            "xvlog_ran": False,
        }, []

    elapsed_ms = result["elapsed_ms"]
    if cancelled:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "canceled",
            "tool": tool,
            "reason": "用户取消了本次检查。",
            "issues": [],
            "cancelled": True,
            "xelab_ran": False,
            "xvlog_ran": False,
        }, []

    combined = stdout + ("\n" + stderr if stderr else "")
    xvlog_ran = bool(re.search(r"Analyzing (?:SystemVerilog|Verilog)", combined))
    xelab_ran = bool(
        top
        and (
            "Built simulation snapshot" in combined
            or "Starting static elaboration" in combined
            or "xelab.exe" in combined
        )
    )
    xsim_ran = bool(
        run_xsim
        and (
            "****** xsim" in combined
            or "xsim.dir/keryx_check" in combined
            or "source xsim.dir" in combined
        )
    )
    status = "passed" if exit_code == 0 and not timed_out else "failed"
    if top and status == "passed" and not xelab_ran:
        status = "failed"
    issues = parse_tool_output(
        combined,
        project_root=project_root,
        tool=tool,
        evidence_file=fallback_file,
    )
    runtime_issues: list[dict] = []
    if run_xsim:
        runtime_issues = parse_simulator_runtime(
            combined,
            project_root=project_root,
            tool=tool,
            evidence_file=fallback_file,
        )
        issues.extend(runtime_issues)
        if xsim_ran and (runtime_issues or any(
            item.get("code") in {"SIM.ERROR", "SIM.FATAL", "SIM.ASSERTION", "UVM_ERROR", "UVM_FATAL"}
            for item in runtime_issues
        )):
            status = "failed"
        if run_xsim and not xsim_ran:
            status = "failed"
    if status == "failed" and not issues:
        issues.append(
            vivado_issue(
                file=fallback_file,
                severity="high",
                category="tool",
                rule_id="vivado.tool.failed",
                title=f"Vivado {tool} 执行失败",
                message=(stderr or stdout)[-800:].strip()
                or f"进程退出码 {exit_code}，未捕获到明确的 ERROR 行。",
                suggestion="查看工具输出摘要和本机 Vivado 环境，修复后重新运行。",
                scope="tool",
            )
        )
        issue = issues[-1]
        issue.update(
            {
                "blocking": True,
                "root": True,
                "phase": "xelab" if top and xelab_ran else "xvlog",
                "next_steps": [
                    "查看原始输出，确认 Vivado 可执行文件和 settings64.bat。",
                    "确认 xvlog/xelab 没有被许可证、环境或批处理调用方式中断。",
                    "修复后重新运行；结构门禁会保持暂停，直到真实工具验证通过。",
                ],
            }
        )
    xvlog_failed = any(
        item.get("phase") == "xvlog" and item.get("blocking") for item in issues
    )
    if (
        top
        and xvlog_ran
        and not xvlog_failed
        and not xelab_ran
        and status == "failed"
        and not any(item.get("code") == "XSIM 43-3322" for item in issues)
    ):
        # No silent pass: a missing xelab run is itself evidence of failure.
        issue = vivado_issue(
            file=fallback_file,
            severity="high",
            category="tool",
            rule_id="vivado.tool.xelab-not-run",
            title="xelab 没有实际执行",
            message=(
                "批处理已经结束，但输出中没有 xelab 启动/elaboration 证据。"
                "不能把当前结果当作 elaboration 通过。"
            ),
            suggestion="检查 Vivado 批处理调用方式和原始输出，确认 xelab 被真正启动。",
            scope="tool",
        )
        issue.update(
            {
                "blocking": True,
                "root": True,
                "phase": "xelab",
                "next_steps": [
                    "查看原始输出和批处理文件。",
                    "重新运行，确认出现 Starting static elaboration 或 Built simulation snapshot。",
                ],
            }
        )
        issues.append(issue)
    if timed_out:
        issues.append(
            vivado_issue(
                file=fallback_file,
                severity="medium",
                category="tool",
                rule_id="vivado.tool.timeout",
                title=f"Vivado {tool} 执行超时",
                message=f"超过 {getattr(settings, 'vivado_timeout_seconds', 180.0)} 秒仍未结束。",
                suggestion="确认是否有大型工程/许可/环境问题；本工具不会在超时后继续等待。",
                scope="tool",
            )
        )
        issues[-1].update({"blocking": True, "root": True, "phase": "xelab" if top else "xvlog"})
    shutil.rmtree(workdir, ignore_errors=True)
    version = version_info(project_version, str(getattr(settings, "vivado_home", "")))
    return {
        "status": status,
        "tool": (
            f"Vivado XSim v{version.get('effective_version') or '未知'} (xvlog/xelab)"
            if top
            else f"Vivado XSim v{version.get('effective_version') or '未知'} (xvlog)"
        ),
        "command": (
            "cmd /c xvlog --sv --work worklib ... ; "
            + (f"cmd /c xelab worklib.{top} -s keryx_check" if top else "只做 xvlog 编译")
        ),
        "exit_code": exit_code,
        "elapsed_ms": elapsed_ms,
        "timed_out": timed_out,
        "top_module": top,
        "source_count": len(source_paths),
        "include_count": len(include_windows),
        "define_count": len(_safe_defines(defines)),
        "xvlog_ran": xvlog_ran,
        "xelab_ran": xelab_ran,
        "xsim_ran": xsim_ran,
        "simulator_version": simulator_version(combined),
        "vivado_version": version,
        "stdout_tail": stdout[-12000:],
        "stderr_tail": stderr[-4000:],
        "issues": issues,
        "runtime_issues": runtime_issues,
        "workdir_cleaned": True,
    }, issues


def run_compile_evidence(project: dict, settings, cancel_event=None) -> tuple[dict, list[dict]]:
    if not getattr(settings, "vivado_run_enabled", True):
        return _configuration_error(
            tool="xvlog/xelab",
            reason="KERYX_VIVADO_RUN_ENABLED=false",
        )

    source_files = [
        item
        for item in project.get("source_files", [])
        if item.get("exists")
        and Path(item["path"]).suffix.lower() in {".v", ".sv"}
    ]
    top = project.get("top_module") or ""
    if not source_files:
        return _configuration_error(
            tool="xvlog/xelab",
            reason="工程没有可用的 Verilog/SystemVerilog 设计源文件。",
        )
    if not top:
        return _configuration_error(
            tool="xvlog/xelab",
            reason="xpr 未提供顶层模块（TopModule），无法执行 xelab。",
        )

    include_dirs: list[Path] = []
    for item in project.get("source_files", []):
        parent = Path(item["path"]).parent
        if parent not in include_dirs:
            include_dirs.append(parent)
    for item in project.get("files", []):
        if item.get("exists") and Path(item["path"]).suffix.lower() in {".vh", ".svh"}:
            parent = Path(item["path"]).parent
            if parent not in include_dirs:
                include_dirs.append(parent)
    for value in project.get("include_dirs", []):
        path = Path(value)
        if path.is_dir() and path not in include_dirs:
            include_dirs.append(path)
    root = Path(project.get("scan_root") or Path(project["xpr_path"]).parent)
    return _run_vivado_batch(
        [Path(item["path"]) for item in source_files],
        top=top,
        include_dirs=include_dirs,
        defines=list(project.get("defines", [])),
        settings=settings,
        tool="xvlog/xelab",
        project_root=root,
        project_version=str(project.get("vivado_version") or ""),
        cancel_event=cancel_event,
        fallback_file=str(project.get("xpr_path") or ""),
    )


def run_simulation_evidence(project: dict, settings, cancel_event=None, *, run_xsim: bool = False) -> tuple[dict, list[dict]]:
    """Compile design + simulation files and elaborate the sim_1 top.

    This is deliberately separate from the design compile.  A testbench can
    fail while the synthesizable design still passes, and the design structure
    must not be conflated with a testbench interface error.
    """
    if not getattr(settings, "vivado_run_enabled", True):
        return _configuration_error(
            tool="xvlog/xelab (simulation)",
            reason="KERYX_VIVADO_RUN_ENABLED=false",
        )
    simulation_top = str(project.get("simulation_top_module") or "")
    simulation_files = [
        item
        for item in project.get("simulation_files", [])
        if item.get("exists")
        and Path(item["path"]).suffix.lower() in {".v", ".sv"}
    ]
    if not simulation_files:
        result, issues = _configuration_error(
            tool="xvlog/xelab (simulation)",
            reason="工程没有可用的 Verilog/SystemVerilog 仿真文件。",
        )
        result["top_module"] = simulation_top
        result["simulation_top_module"] = simulation_top
        return result, issues
    if not simulation_top:
        result, issues = _configuration_error(
            tool="xvlog/xelab (simulation)",
            reason="xpr 的任意仿真 FileSet 都没有提供 TopModule，无法运行 TB elaboration。",
        )
        result["top_module"] = simulation_top
        result["simulation_top_module"] = simulation_top
        return result, issues

    source_files = [
        item
        for item in project.get("source_files", [])
        if item.get("exists")
        and Path(item["path"]).suffix.lower() in {".v", ".sv"}
    ]
    seen: set[str] = set()
    compile_files: list[Path] = []
    for item in source_files + simulation_files:
        resolved = str(Path(item["path"]).resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        compile_files.append(Path(item["path"]))

    include_dirs: list[Path] = []
    for item in project.get("source_files", []) + project.get("simulation_files", []):
        parent = Path(item["path"]).parent
        if parent not in include_dirs:
            include_dirs.append(parent)
    for item in project.get("files", []):
        if item.get("exists") and Path(item["path"]).suffix.lower() in {".vh", ".svh"}:
            parent = Path(item["path"]).parent
            if parent not in include_dirs:
                include_dirs.append(parent)
    for value in list(project.get("include_dirs", [])) + list(project.get("simulation_include_dirs", [])):
        path = Path(value)
        if path.is_dir() and path not in include_dirs:
            include_dirs.append(path)
    defines = list(project.get("defines", []))
    for value in project.get("simulation_defines", []):
        if value not in defines:
            defines.append(value)
    root = Path(project.get("scan_root") or Path(project["xpr_path"]).parent)
    result, issues = _run_vivado_batch(
        compile_files,
        top=simulation_top,
        include_dirs=include_dirs,
        defines=defines,
        settings=settings,
        tool="xvlog/xelab (simulation)",
        project_root=root,
        project_version=str(project.get("vivado_version") or ""),
        cancel_event=cancel_event,
        label="simulation",
        fallback_file=str(project.get("xpr_path") or ""),
        run_xsim=run_xsim,
    )
    runtime_issues = [item for item in issues if item.get("scope") == "simulation-runtime"]
    for issue in issues:
        if issue.get("scope") != "simulation-runtime":
            issue["scope"] = "simulation"
        issue["tool"] = "xvlog/xelab (simulation)"
        issue["simulation_top_module"] = simulation_top
    result["scope"] = "simulation"
    result["top_module"] = simulation_top
    result["simulation_top_module"] = simulation_top
    result["issues"] = issues
    result["runtime"] = {
        "status": ("failed" if runtime_issues else ("passed" if run_xsim and result.get("xsim_ran") else "not_run")),
        "xsim_ran": bool(result.get("xsim_ran")),
        "issues": runtime_issues,
    }
    return result, issues


def run_xvlog_file(
    file_path: Path,
    *,
    include_dirs: list[Path],
    defines: list[str],
    settings,
    project_root: Path,
    project_version: str = "",
    cancel_event=None,
) -> tuple[dict, list[dict]]:
    """Compile one file with xvlog.  xelab is intentionally not attempted."""
    if not getattr(settings, "vivado_run_enabled", True):
        return _configuration_error(
            tool="xvlog",
            reason="KERYX_VIVADO_RUN_ENABLED=false",
        )
    return _run_vivado_batch(
        [file_path],
        top="",
        include_dirs=include_dirs,
        defines=defines,
        settings=settings,
        tool="xvlog",
        project_root=project_root,
        project_version=project_version,
        cancel_event=cancel_event,
        label="file-check",
        fallback_file=str(file_path),
    )
