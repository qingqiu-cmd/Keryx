"""Opt-in real synthesis, implementation, bitstream, DRC and timing evidence.

The run happens on a temporary copy of the project.  The source project is
only read to create that copy and is never opened by Vivado for this stage.
This is intentionally separate from the fast xvlog/xelab project check: a
student compile check should stay fast, while a design-stage check is allowed
to take minutes.
"""

from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path

from ..config import PROJECT_ROOT
from .common import to_windows_path, windows_to_local, vivado_issue
from .error_catalog import get_catalog_entry
from .process import run_command
from .reports import _report_issues, parse_check_timing, parse_methodology

from .tool_errors import parse_tool_output


def _quote(value: str) -> str:
    return '"' + value.replace('"', '\\"') + '"'


_DRC_CHECK_FOUND_RE = re.compile(r"Checks found:\s*(\d+)")
_TIMING_SECTION_RE = re.compile(
    r"WNS\(ns\)\s+TNS\(ns\).*?\n\s*-+\s+-+.*?\n\s*([-\d.]+)\s+([-\d.]+)\s+\d+\s+\d+\s+([-\d.]+)\s+([-\d.]+)",
    re.S,
)


def parse_drc(text: str) -> dict:
    checks_match = _DRC_CHECK_FOUND_RE.search(text)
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
        "summary": f"report_drc：Checks found {checks_found}，违规规则 {len(violations)} 类。",
    }


def parse_timing_summary(text: str) -> dict:
    section = ""
    marker = "| Design Timing Summary"
    if marker in text:
        section = text.split(marker, 1)[1]
        section = section.split("All user specified timing constraints", 1)[0]
    match = _TIMING_SECTION_RE.search(section)
    if not match:
        return {
            "found": False,
            "met": False,
            "wns": None,
            "tns": None,
            "whs": None,
            "ths": None,
            "summary": "没有解析到设计时序汇总（Design Timing Summary）。",
        }
    wns, tns, whs, ths = (float(match.group(index)) for index in range(1, 5))
    met = all(value >= 0 for value in (wns, tns, whs, ths))
    return {
        "found": True,
        "met": met,
        "wns": wns,
        "tns": tns,
        "whs": whs,
        "ths": ths,
        "summary": (
            f"WNS={wns}ns，TNS={tns}ns，WHS={whs}ns，THS={ths}ns"
            + ("，时序满足" if met else "，存在时序违例")
        ),
    }


def compose_implementation_summary(run: dict, language: str = "zh") -> str:
    """Build a short summary from already-localized component summaries.

    Concatenating raw report summaries before localization produces awkward
    mixed-language text.  This helper composes the fields after localization.
    """
    english = language == "en"
    labels = ("Synthesis", "Implementation", "Write bitstream") if english else ("综合", "实现", "写 bitstream")
    unknown = "unknown" if english else "未知"
    done = "complete" if english else "完成"
    pending = "not confirmed" if english else "未确认"
    parts = [
        f"{labels[0]}: {run.get('synth_status') or run.get('synth_progress') or unknown}",
        f"{labels[1]}: {run.get('impl_status') or run.get('impl_progress') or unknown}",
        f"{labels[2]}: {done if run.get('write_bitstream_complete') else pending}",
        (run.get("drc") or {}).get("summary", ""),
        (run.get("timing") or {}).get("summary", ""),
        (run.get("methodology") or {}).get("summary", ""),
        (run.get("check_timing") or {}).get("summary", ""),
    ]
    return " · ".join(part for part in parts if part)


def _map_temporary_paths(issues: list[dict], copy_root: Path, scan_root: Path) -> None:
    """Point issue links and evidence back to the original source project."""
    def map_one(value: str) -> str:
        if not value:
            return value
        try:
            candidate = Path(value)
            if candidate.is_absolute():
                relative = candidate.resolve().relative_to(copy_root.resolve())
                return str((scan_root / relative).resolve())
        except Exception:
            pass
        return value

    for issue in issues:
        issue["file_path"] = map_one(str(issue.get("file_path") or ""))
        fixed = issue.get("fix") or {}
        location = fixed.get("location") or {}
        if location.get("file_path"):
            location["file_path"] = map_one(str(location["file_path"]))
        for evidence in issue.get("evidence") or []:
            if evidence.get("file_path"):
                evidence["file_path"] = map_one(str(evidence["file_path"]))
        issue["related_files"] = [
            map_one(str(value)) for value in (issue.get("related_files") or [])
        ]


def _implementation_issues(
    *,
    project: dict,
    stdout: str,
    copy_root: Path,
    drc: dict,
    timing: dict,
    methodology: dict,
    check_timing: dict,
) -> list[dict]:
    issues = parse_tool_output(
        stdout,
        project_root=copy_root,
        tool="Vivado synthesis/implementation",
        evidence_file=str(project.get("xpr_path") or ""),
    )
    for issue in issues:
        issue["scope"] = "implementation"
        issue["tool"] = "Vivado synthesis/implementation"
        # A DRC critical warning can block write_bitstream even though the
        # generic parser sees CRITICAL WARNING.  The catalog knows which codes
        # are blocking.
        entry = get_catalog_entry(issue.get("code"))
        if (
            (issue.get("code", "").startswith("DRC") or issue.get("code") == "Timing 38-282")
            and entry
            and entry.get("severity") == "high"
        ):
            issue["severity"] = "high"
            issue["blocking"] = True
            issue["root"] = True
            issue["confidence"] = "high"

    for item in drc.get("violations", []):
        code = f"DRC {item.get('rule', '')}".strip()
        entry = get_catalog_entry(code)
        severity = "high" if str(item.get("severity", "")).lower() in {"critical warning", "error"} else "medium"
        issues.append(
            vivado_issue(
                file="Vivado report_drc",
                severity=severity,
                category="drc",
                rule_id=f"vivado.drc.{item.get('rule', 'rule')}",
                title=(entry or {}).get("title") or f"DRC {item.get('rule', '')}：{item.get('description', '')}",
                message=f"{item.get('description', '')}（检查数 {item.get('checks', 0)}）",
                suggestion=(entry or {}).get("suggestion") or "查看 report_drc 详情，按规则修复或明确设计意图。",
                evidence=[
                    {
                        "file": "report_drc",
                        "line": 0,
                        "text": f"{item.get('rule')} | {item.get('severity')} | {item.get('description')} | {item.get('checks')}",
                    }
                ],
                scope="implementation",
                confidence="high",
            )
        )
        issues[-1]["code"] = code
        issues[-1]["blocking"] = severity == "high"
        issues[-1]["root"] = severity == "high"
        issues[-1]["plain"] = {}

    for issue in _report_issues(project, methodology, check_timing):
        issue["scope"] = "implementation"
        issue["tool"] = "Vivado synthesis/implementation"
        issues.append(issue)
    if timing.get("found") and not timing.get("met"):
        entry = get_catalog_entry("Timing 38-282") or {}
        issues.append(
            vivado_issue(
                file="Vivado timing summary",
                severity="high",
                category="timing",
                rule_id="vivado.timing.38-282",
                title=entry.get("title") or "设计未满足时序要求",
                message=timing.get("summary", ""),
                suggestion=entry.get("suggestion") or "检查关键路径、流水线和时钟约束。",
                evidence=[{"file": "report_timing_summary", "line": 0, "text": timing.get("summary", "")}],
                scope="implementation",
                confidence="high",
            )
        )
        issues[-1]["code"] = "Timing 38-282"
        issues[-1]["blocking"] = True
        issues[-1]["root"] = True
    return issues


def run_vivado_implementation(project: dict, settings, cancel_event=None) -> tuple[dict, list[dict]]:
    """Run real synth/impl/write_bitstream on a temporary project copy."""
    if not getattr(settings, "vivado_run_enabled", True):
        return {
            "status": "skipped",
            "tool": "Vivado synthesis/implementation",
            "reason": "KERYX_VIVADO_RUN_ENABLED=false",
            "issues": [],
        }, []
    scan_root = Path(project.get("scan_root") or "").resolve()
    xpr_path = Path(project.get("xpr_path") or "").resolve()
    if not scan_root.is_dir() or not xpr_path.is_file():
        return {
            "status": "skipped",
            "tool": "Vivado synthesis/implementation",
            "reason": "工程目录或 .xpr 不存在。",
            "issues": [],
        }, []
    try:
        xpr_relative = xpr_path.relative_to(scan_root)
    except ValueError:
        return {
            "status": "skipped",
            "tool": "Vivado synthesis/implementation",
            "reason": ".xpr 不在工程扫描目录内，无法安全复制。",
            "issues": [],
        }, []
    vivado_home = str(getattr(settings, "vivado_home", ""))
    try:
        if vivado_home.lower().startswith(("c:", "d:", "e:")):
            vivado_home = str(windows_to_local(vivado_home))
        settings_bat = Path(vivado_home) / "settings64.bat"
        if not settings_bat.is_file():
            return {
                "status": "skipped",
                "tool": "Vivado synthesis/implementation",
                "reason": f"找不到 Vivado settings64.bat：{settings_bat}",
                "issues": [],
            }, []
        run_root = PROJECT_ROOT / "data" / "vivado_runs"
        run_root.mkdir(parents=True, exist_ok=True)
        workdir = run_root / f"implementation-{uuid.uuid4().hex[:10]}"
        workdir.mkdir(parents=True, exist_ok=False)
        copy_root = workdir / "project"
        shutil.copytree(scan_root, copy_root)
        copy_xpr = copy_root / xpr_relative
        copy_windows = to_windows_path(copy_root)
        xpr_windows = to_windows_path(copy_xpr)
        settings_windows = to_windows_path(settings_bat)
        workdir_windows = to_windows_path(workdir)
    except Exception as exc:
        return {
            "status": "skipped",
            "tool": "Vivado synthesis/implementation",
            "reason": f"临时工程副本准备失败：{exc}",
            "issues": [],
        }, []

    synth_run = str(project.get("synth_run") or "synth_1")
    impl_run = str(project.get("impl_run") or "impl_1")
    tcl_path = workdir / "implement.tcl"
    tcl = f"""
set xpr {{{xpr_windows}}}
set out {{{workdir_windows}}}
set copy {{{copy_windows}}}
set synth {{{synth_run}}}
set impl {{{impl_run}}}
set ok 0
puts "KERYX_COPY=$copy"
if {{[catch {{open_project $xpr}} project_err]}} {{
  puts "KERYX_IMPL_ERROR: $project_err"
}} else {{
  catch {{set_property source_mgmt_mode None [current_project]}}
  if {{[llength [get_runs -quiet $synth]] == 0}} {{
    create_run -name $synth -flow "Vivado Synthesis 2024" -strategy "Vivado Synthesis Defaults" -constrset constrs_1 -srcset sources_1
  }}
  if {{[llength [get_runs -quiet $impl]] == 0}} {{
    create_run -name $impl -flow "Vivado Implementation 2024" -strategy "Vivado Implementation Defaults" -constrset constrs_1 -srcset sources_1
  }}
  reset_run $synth
  reset_run $impl
  launch_runs $synth -jobs 4
  wait_on_run $synth
  puts "KERYX_SYNTH_STATUS=[get_property STATUS [get_runs $synth]]"
  puts "KERYX_SYNTH_PROGRESS=[get_property PROGRESS [get_runs $synth]]"
  launch_runs $impl -to_step write_bitstream -jobs 4
  wait_on_run $impl
  puts "KERYX_IMPL_STATUS=[get_property STATUS [get_runs $impl]]"
  puts "KERYX_IMPL_PROGRESS=[get_property PROGRESS [get_runs $impl]]"
  if {{[get_property PROGRESS [get_runs $impl]] == "100%"}} {{
    if {{[catch {{open_run $impl; report_drc -file "$out/drc.rpt"; report_timing_summary -file "$out/timing_summary.rpt"; report_methodology -file "$out/methodology.rpt"; check_timing -verbose -file "$out/check_timing.rpt"; set ok 1}} report_err]}} {{
      puts "KERYX_IMPL_REPORT_ERROR: $report_err"
    }}
  }}
  catch {{close_project}}
}}
puts "KERYX_IMPL_OK=$ok"
"""
    tcl_path.write_text(tcl, encoding="utf-8")
    batch = workdir / "run_implementation.bat"
    batch.write_text(
        "\r\n".join(
            [
                "@echo off",
                f"call {_quote(settings_windows)} >nul",
                f"cd /d {_quote(workdir_windows)}",
                f"vivado -mode batch -nolog -nojournal -source {_quote(to_windows_path(tcl_path))}",
            ]
        )
        + "\r\n",
        encoding="utf-8",
    )
    try:
        result = run_command(
            [str(getattr(settings, "vivado_cmd", "cmd.exe")), "/c", to_windows_path(batch)],
            timeout=float(getattr(settings, "vivado_implementation_timeout_seconds", 900.0)),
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
            "tool": "Vivado synthesis/implementation",
            "reason": f"无法启动 Windows 命令：{exc}",
            "issues": [],
        }, []
    elapsed_ms = result["elapsed_ms"]
    if cancelled:
        shutil.rmtree(workdir, ignore_errors=True)
        return {
            "status": "canceled",
            "tool": "Vivado synthesis/implementation",
            "reason": "用户取消了综合/实现检查。",
            "issues": [],
            "cancelled": True,
            "elapsed_ms": elapsed_ms,
        }, []

    def field(name: str) -> str:
        match = re.search(rf"(?m)^{name}=(.*)$", stdout)
        return match.group(1).strip() if match else ""

    synth_status = field("KERYX_SYNTH_STATUS")
    synth_progress = field("KERYX_SYNTH_PROGRESS")
    impl_status = field("KERYX_IMPL_STATUS")
    impl_progress = field("KERYX_IMPL_PROGRESS")
    impl_ok = field("KERYX_IMPL_OK") == "1"
    reports_ok = bool(impl_ok) and not re.search(r"(?m)^KERYX_IMPL_REPORT_ERROR:", stdout)
    drc_text = ""
    timing_text = ""
    methodology_text = ""
    check_text = ""
    for attribute, path in (
        ("drc_text", workdir / "drc.rpt"),
        ("timing_text", workdir / "timing_summary.rpt"),
        ("methodology_text", workdir / "methodology.rpt"),
        ("check_text", workdir / "check_timing.rpt"),
    ):
        if path.is_file():
            value = path.read_text(encoding="utf-8", errors="replace")
            if attribute == "drc_text":
                drc_text = value
            elif attribute == "timing_text":
                timing_text = value
            elif attribute == "methodology_text":
                methodology_text = value
            else:
                check_text = value
    drc_generated = bool(drc_text)
    timing_generated = bool(timing_text)
    methodology_generated = bool(methodology_text)
    check_timing_generated = bool(check_text)
    drc = parse_drc(drc_text) if drc_generated else {
        "checks_found": 0,
        "violations": [],
        "generated": False,
        "summary": "report_drc 未生成；write_bitstream 或实现未完成，DRC 问题见原始输出和错误卡片。",
    }
    timing = parse_timing_summary(timing_text) if timing_generated else {
        "found": False,
        "met": False,
        "generated": False,
        "summary": "report_timing_summary 未生成；实现未完成。",
    }
    methodology = parse_methodology(methodology_text) if methodology_generated else {
        "checks_found": 0,
        "violations": [],
        "generated": False,
        "summary": "report_methodology 未生成；实现未完成。",
    }
    check_timing = parse_check_timing(check_text) if check_timing_generated else {
        "checks": [],
        "total": 0,
        "generated": False,
        "summary": "check_timing 未生成；实现未完成。",
    }
    drc["generated"] = drc_generated
    timing["generated"] = timing_generated
    methodology["generated"] = methodology_generated
    check_timing["generated"] = check_timing_generated
    reports_ok = reports_ok and all(
        (drc_generated, timing_generated, methodology_generated, check_timing_generated)
    )
    issues = _implementation_issues(
        project=project,
        stdout=stdout,
        copy_root=copy_root,
        drc=drc,
        timing=timing,
        methodology=methodology,
        check_timing=check_timing,
    )
    write_complete = "write_bitstream Complete!" in impl_status
    if not impl_status and not write_complete:
        impl_status = "write_bitstream failed"
    passed = (
        exit_code == 0
        and not timed_out
        and impl_ok
        and write_complete
        and impl_progress == "100%"
        and not any(item.get("blocking") for item in issues)
    )
    _map_temporary_paths(issues, copy_root, scan_root)
    if not passed and not issues:
        issues.append(
            vivado_issue(
                file=str(project.get("xpr_path") or ""),
                severity="high",
                category="implementation",
                rule_id="vivado.implementation.failed",
                title="综合/实现未完成",
                message=(
                    f"synth={synth_status or synth_progress or 'unknown'}；"
                    f"impl={impl_status or impl_progress or 'unknown'}。"
                ),
                suggestion="查看原始输出和 Vivado run 日志，先修复最早的 Synth/Place/Route/DRC 错误。",
                scope="implementation",
            )
        )
        issues[-1]["blocking"] = True
        issues[-1]["root"] = True
    status = "passed" if passed else ("failed" if not timed_out else "failed")
    result = {
        "status": status,
        "tool": "Vivado synthesis + implementation + write_bitstream",
        "project_copy": str(copy_root),
        "copy_cleaned": True,
        "synth_run": synth_run,
        "impl_run": impl_run,
        "synth_status": synth_status,
        "synth_progress": synth_progress,
        "impl_status": impl_status,
        "impl_progress": impl_progress,
        "write_bitstream_complete": write_complete,
        "reports_ok": reports_ok,
        "exit_code": exit_code,
        "elapsed_ms": elapsed_ms,
        "timed_out": timed_out,
        "drc": drc,
        "timing": timing,
        "methodology": methodology,
        "check_timing": check_timing,
        "issues": issues,
        "summary": (
            f"synth={synth_status or synth_progress or 'unknown'}；"
            f"impl={impl_status or impl_progress or 'unknown'}；"
            f"{drc.get('summary', '')} {timing.get('summary', '')} "
            f"{methodology.get('summary', '')} {check_timing.get('summary', '')}"
        ).strip(),
        "stdout_tail": stdout[-16000:],
        "stderr_tail": stderr[-4000:],
    }
    shutil.rmtree(workdir, ignore_errors=True)
    return result, issues
