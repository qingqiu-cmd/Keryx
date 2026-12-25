"""Real Vivado methodology and timing-constraint checks.

These reports require a synthesized design. The runner opens the project
read-only, opens the existing synth run, writes both reports to a temporary
directory, and does not start synthesis or implementation.
"""

from __future__ import annotations

import re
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


def parse_methodology(text: str) -> dict:
    checks_match = re.search(r"Checks found:\s*(\d+)", text)
    checks_found = int(checks_match.group(1)) if checks_match else 0
    violations: list[dict] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) != 4:
            continue
        rule, severity, description, checks_text = cells
        if not rule or rule.lower() == "rule" or rule.startswith("-"):
            continue
        if not checks_text.isdigit():
            continue
        violations.append(
            {
                "rule": rule,
                "severity": severity,
                "description": description,
                "checks": int(checks_text),
            }
        )
    return {
        "checks_found": checks_found,
        "violations": violations,
        "summary": (
            f"report_methodology：Checks found {checks_found}，"
            f"违规规则 {len(violations)} 类。"
        ),
    }


def _timing_severity(name: str, text: str) -> str:
    if "(HIGH)" in text:
        return "high"
    if "(MEDIUM)" in text:
        return "medium"
    if "(LOW)" in text:
        return "low"
    return {
        "no_clock": "high",
        "constant_clock": "high",
        "loops": "high",
        "latch_loops": "high",
        "multiple_clock": "high",
        "generated_clocks": "high",
        "unconstrained_internal_endpoints": "high",
    }.get(name, "medium")


def parse_check_timing(text: str) -> dict:
    headers = list(
        re.finditer(
            r"^\s*(\d+)\.\s+checking\s+(\w+)\s+\((\d+)\)\s*\n\s*-+\s*$",
            text,
            re.M,
        )
    )
    checks: list[dict] = []
    for index, match in enumerate(headers):
        name = match.group(2)
        count = int(match.group(3))
        start = match.end()
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        section = text[start:end]
        if count <= 0:
            continue
        summary_lines = [
            line.strip()
            for line in section.splitlines()
            if line.strip().startswith("There are")
        ]
        summary_line = next(
            (
                line
                for line in summary_lines
                if re.search(r"\((HIGH|MEDIUM|LOW)\)", line)
            ),
            summary_lines[0] if summary_lines else "",
        )
        ports: list[str] = []
        for line in section.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("There are"):
                continue
            if re.fullmatch(r"[A-Za-z_][\w.\[\]/]*", stripped):
                ports.append(stripped)
        checks.append(
            {
                "name": name,
                "count": count,
                "severity": _timing_severity(name, section),
                "message": summary_line or f"{name}: {count}",
                "ports": ports[:80],
            }
        )
    total = sum(item["count"] for item in checks)
    return {
        "checks": checks,
        "total": total,
        "summary": (
            "check_timing：未发现计数 > 0 的检查项。"
            if not checks
            else "check_timing："
            + "，".join(f"{item['name']}={item['count']}" for item in checks)
        ),
    }


def _report_issues(project: dict, methodology: dict, timing: dict) -> list[dict]:
    issues: list[dict] = []
    xpr = project.get("xpr_path", "")
    for item in methodology.get("violations", []):
        severity = "high" if item.get("severity", "").upper() in {"ERROR", "CRITICAL WARNING"} else "medium"
        issues.append(
            vivado_issue(
                file="Vivado report_methodology",
                severity=severity,
                category="methodology",
                rule_id=f"vivado.methodology.{item.get('rule', 'rule')}",
                title=f"方法学违规：{item.get('description') or item.get('rule')}",
                message=(
                    f"规则 {item.get('rule')}，严重级别 {item.get('severity')}，"
                    f"检查数 {item.get('checks')}。"
                ),
                suggestion=(
                    "这是 Vivado 方法学检查（UG906）的真实结果。"
                    "请根据违规规则、关联 cell/net/port 和实现阶段报告逐项修复或创建 waiver。"
                ),
                evidence=[
                    {
                        "file": "report_methodology",
                        "line": 0,
                        "text": f"{item.get('rule')} | {item.get('severity')} | {item.get('description')} | {item.get('checks')}",
                    }
                ],
                related_files=[xpr],
                scope="report",
            )
        )
    suggestions = {
        "no_clock": "检查哪些寄存器没有时钟；补齐 create_clock 或修正时钟网络。",
        "constant_clock": "检查时钟是否被常量/错误连接。",
        "loops": "检查组合逻辑环路。",
        "latch_loops": "检查 latch 组合环路。",
        "multiple_clock": "检查寄存器时钟脚是否有多时钟到达，必要时用 set_case_analysis。",
        "no_input_delay": "确认这些输入是否真的需要输入延迟；若已用 set_false_path 标明异步输入，报告中的 MEDIUM 提示可能是预期行为。",
        "no_output_delay": "确认这些输出是否真的需要输出延迟；若已用 set_false_path 标明观察类输出，报告中的 MEDIUM 提示可能是预期行为。",
        "partial_input_delay": "补齐 input delay 的 max/min 约束。",
        "partial_output_delay": "补齐 output delay 的 max/min 约束。",
        "generated_clocks": "检查生成时钟的源和环路定义。",
    }
    for item in timing.get("checks", []):
        message = item.get("message") or f"{item.get('name')}: {item.get('count')}"
        issues.append(
            vivado_issue(
                file="Vivado check_timing",
                severity=item.get("severity") or "medium",
                category="timing",
                rule_id=f"vivado.timing.{item.get('name')}",
                title=f"时序检查：{item.get('name')}（{item.get('count')}）",
                message=message,
                suggestion=suggestions.get(
                    item.get("name", ""),
                    "检查 check_timing 详细报告并确认约束覆盖范围。",
                ),
                evidence=[
                    {
                        "file": "check_timing",
                        "line": 0,
                        "text": message,
                    },
                    *[
                        {"file": "check_timing", "line": 0, "text": port}
                        for port in item.get("ports", [])[:8]
                    ],
                ],
                related_files=[xpr],
                scope="report",
            )
        )
    return issues


def run_vivado_reports(project: dict, settings, cancel_event=None) -> tuple[dict, list[dict]]:
    if not getattr(settings, "vivado_run_enabled", True):
        return {
            "status": "skipped",
            "tool": "report_methodology / check_timing",
            "reason": "KERYX_VIVADO_RUN_ENABLED=false",
            "issues": [],
        }, []
    vivado_home = str(getattr(settings, "vivado_home", ""))
    try:
        from .common import windows_to_local

        if vivado_home.lower().startswith(("c:", "d:", "e:")):
            vivado_home = str(windows_to_local(vivado_home))
        settings_bat = Path(vivado_home) / "settings64.bat"
        if not settings_bat.is_file():
            return {
                "status": "skipped",
                "tool": "report_methodology / check_timing",
                "reason": f"找不到 Vivado settings64.bat：{settings_bat}",
                "issues": [],
            }, []
        synth_run = project.get("synth_run") or "synth_1"
        xpr_windows = to_windows_path(project["xpr_path"])
        settings_windows = to_windows_path(settings_bat)
        run_root = PROJECT_ROOT / "data" / "vivado_runs"
        run_root.mkdir(parents=True, exist_ok=True)
        workdir = run_root / f"reports-{uuid.uuid4().hex[:10]}"
        workdir.mkdir(parents=True, exist_ok=False)
        workdir_windows = to_windows_path(workdir)
    except Exception as exc:
        return {
            "status": "skipped",
            "tool": "report_methodology / check_timing",
            "reason": f"路径/环境准备失败：{exc}",
            "issues": [],
        }, []

    tcl_path = workdir / "reports.tcl"
    methodology_path = workdir / "methodology.rpt"
    timing_path = workdir / "check_timing.rpt"
    tcl = f"""
set xpr {{{xpr_windows}}}
set out {{{workdir_windows}}}
set synth {{{synth_run}}}
set report_ok 0
if {{[catch {{open_project -read_only $xpr}} project_err]}} {{
  puts "KERYX_REPORT_ERROR: $project_err"
}} else {{
  if {{[catch {{open_run $synth}} run_err]}} {{
    puts "KERYX_REPORT_SKIP: $run_err"
  }} else {{
    report_methodology -file "$out/methodology.rpt"
    check_timing -verbose -file "$out/check_timing.rpt"
    set report_ok 1
  }}
  catch {{close_project}}
}}
puts "KERYX_REPORT_OK=$report_ok"
"""
    tcl_path.write_text(tcl, encoding="utf-8")
    batch = workdir / "run_reports.bat"
    batch_windows = to_windows_path(batch)
    tcl_windows = to_windows_path(tcl_path)
    batch.write_text(
        "\r\n".join(
            [
                "@echo off",
                f"call {_quote(settings_windows)} >nul",
                f"cd /d {_quote(workdir_windows)}",
                f"vivado -mode batch -nolog -nojournal -source {_quote(tcl_windows)}",
            ]
        )
        + "\r\n",
        encoding="utf-8",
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
        return {
            "status": "skipped",
            "tool": "report_methodology / check_timing",
            "reason": f"无法启动 Windows 命令：{exc}",
            "issues": [],
        }, []
    elapsed_ms = result["elapsed_ms"]
    if cancelled:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "canceled",
            "tool": "report_methodology / check_timing",
            "reason": "用户取消了本次检查。",
            "issues": [],
            "cancelled": True,
            "elapsed_ms": elapsed_ms,
        }, []
    methodology_text = ""
    timing_text = ""
    try:
        if methodology_path.is_file():
            methodology_text = methodology_path.read_text(encoding="utf-8", errors="replace")
        if timing_path.is_file():
            timing_text = timing_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        pass
    skipped = bool(re.search(r"(?m)^KERYX_REPORT_SKIP:", stdout))
    errored = bool(re.search(r"(?m)^KERYX_REPORT_ERROR:", stdout))
    if skipped or errored or not methodology_text or not timing_text:
        reason = "没有可用的综合结果（需要已有的 synth run），未运行方法学/时序报告。"
        if errored:
            reason = "Vivado 报告命令执行失败，请查看工具输出。"
        if timed_out:
            reason = "report_methodology/check_timing 执行超时。"
        shutil.rmtree(workdir, ignore_errors=True)
        issues: list[dict] = []
        if not timed_out and not skipped:
            issues.append(
                vivado_issue(
                    file="Vivado report_methodology",
                    severity="medium",
                    category="tool",
                    rule_id="vivado.report.skipped",
                    title="方法学/时序报告未生成",
                    message=reason,
                    suggestion="在 Vivado 中完成一次综合，或在 GUI 中确认已有 synth run。",
                    scope="tool",
                )
            )
        return {
            "status": "skipped" if not timed_out else "failed",
            "tool": "report_methodology / check_timing",
            "reason": reason,
            "synth_run": synth_run,
            "exit_code": exit_code,
            "elapsed_ms": elapsed_ms,
            "stdout_tail": stdout[-12000:],
            "stderr_tail": stderr[-4000:],
            "issues": issues,
            "timed_out": timed_out,
        }, issues
    methodology = parse_methodology(methodology_text)
    timing = parse_check_timing(timing_text)
    issues = _report_issues(project, methodology, timing)
    shutil.rmtree(workdir, ignore_errors=True)
    status = "passed" if exit_code == 0 and not timed_out else "failed"
    return {
        "status": status,
        "tool": "Vivado report_methodology + check_timing",
        "synth_run": synth_run,
        "methodology": methodology,
        "check_timing": timing,
        "summary": (
            f"{methodology.get('summary', '')} "
            f"{timing.get('summary', '')}"
        ).strip(),
        "exit_code": exit_code,
        "elapsed_ms": elapsed_ms,
        "stdout_tail": stdout[-12000:],
        "stderr_tail": stderr[-4000:],
        "issues": issues,
        "timed_out": timed_out,
    }, issues
