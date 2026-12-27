from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.vivado.bundle import VivadoBundleError, create_ego1_bundle
from app.vivado.logs import parse_log
from app.vivado.project import parse_xpr
from app.vivado.report import analyze_vivado_project
from app.vivado.reports import parse_check_timing, parse_methodology, run_vivado_reports
from app.vivado.rtl import analyze_rtl
from app.vivado.tools import run_compile_evidence
from app.vivado.xdc import analyze_xdc


REAL_XPR = Path(
    "/mnt/d/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"
)


def _make_artifacts(project: Path, *, with_hwh: bool = False) -> tuple[Path, Path]:
    (project / "bitstreams").mkdir(exist_ok=True)
    (project / "program").mkdir(exist_ok=True)
    bit = project / "bitstreams" / "top.bit"
    bit.write_bytes(
        b"\x00\x09"
        + b"top;UserID=0XFFFFFFFF;Version=2024.2\x00"
        + b"b\x00\x0c7a35tcsg324\x00"
    )
    hex_path = project / "program" / "top.hex"
    hex_path.write_text("0000000100000002\n", encoding="utf-8")
    if with_hwh:
        (project / "bitstreams" / "top.hwh").write_text("<HWH><MODULE/></HWH>", encoding="utf-8")
    return bit, hex_path


def _make_project(tmp_path: Path) -> Path:
    project = tmp_path / "demo"
    (project / "rtl").mkdir(parents=True)
    (project / "board").mkdir()
    (project / "vivado_project").mkdir()
    (project / "rtl" / "top.v").write_text(
        """module top(input wire clk, input wire a, input wire b, output wire y);
  child u0 (.a(a), .missing(a), .y(y));
endmodule
""",
        encoding="utf-8",
    )
    (project / "rtl" / "child.v").write_text(
        """module child(input wire a, input wire b, output wire y);
  assign y = a & b;
endmodule
""",
        encoding="utf-8",
    )
    (project / "board" / "top.xdc").write_text(
        """create_clock -period 10.000 -name sys_clk [get_ports clk]
set_property PACKAGE_PIN P1 [get_ports a]
set_property PACKAGE_PIN P2 [get_ports a]
set_property PACKAGE_PIN P2 [get_ports b]
set_property PACKAGE_PIN P3 [get_ports y]
""",
        encoding="utf-8",
    )
    (project / "vivado.log").write_text(
        "\n".join(
            [
                "WARNING: [Vivado 12-13340] Unable to auto find GCC executables from simulator install path! (path not set)",
                "ERROR: [Common 17-180] Spawn failed: No error",
                "ERROR: [USF-XSim-62] 'compile' step failed with error(s)",
                "ERROR: [Vivado 12-4473] Detected error while running simulation.",
                "WARNING: [filemgmt 56-199] Attempt to get parsing info during refresh.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    xpr = project / "vivado_project" / "demo.xpr"
    xpr.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<!-- Product Version: Vivado v2024.2 (64-bit) -->
<Project Product="Vivado" Version="7" Minor="68" Path="D:/demo/vivado_project/demo.xpr">
  <Configuration><Option Name="Part" Val="xc7a35tcsg324-1"/></Configuration>
  <FileSets>
    <FileSet Name="sources_1" Type="DesignSrcs">
      <File Path="$PPRDIR/../rtl/top.v"/>
      <File Path="$PPRDIR/../rtl/child.v"/>
      <Config><Option Name="TopModule" Val="top"/></Config>
    </FileSet>
    <FileSet Name="constrs_1" Type="Constrs">
      <File Path="$PPRDIR/../board/top.xdc"/>
    </FileSet>
  </FileSets>
</Project>
""",
        encoding="utf-8",
    )
    return xpr


def test_xpr_project_model_resolves_pprdir(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    project = parse_xpr(xpr)
    assert project["name"] == "demo"
    assert project["part"] == "xc7a35tcsg324-1"
    assert project["top_module"] == "top"
    assert project["source_count"] == 2
    assert project["constraint_count"] == 1
    assert project["missing_required"] == []
    assert project["vivado_version"] == "2024.2"


def test_log_triage_finds_gcc_root_and_suppresses_cascade(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    log_path = xpr.parent.parent / "vivado.log"
    log = parse_log(log_path, xpr.parent.parent)
    assert log["error_count"] == 3
    assert [item["code"] for item in log["root_causes"]] == ["Vivado 12-13340"]
    assert {item["code"] for item in log["cascades"]} == {
        "Common 17-180",
        "USF-XSim-62",
        "Vivado 12-4473",
    }
    assert log["noise_count"] == 1
    assert log["issues"][0]["rule_id"] == "vivado.log.Vivado-12-13340"


def test_rtl_parser_finds_unknown_port_and_missing_input(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    project = parse_xpr(xpr)
    graph, issues, metrics = analyze_rtl(project)
    assert metrics["module_count"] == 2
    assert graph["top_module"] == "top"
    assert any(issue["rule_id"] == "vivado.rtl.unknown-port" for issue in issues)
    assert any(issue["rule_id"] == "vivado.rtl.unconnected-input" for issue in issues)
    child = next(module for module in graph["modules"] if module["name"] == "child")
    assert [port["name"] for port in child["ports"]] == ["a", "b", "y"]


def test_xdc_parser_finds_pin_conflicts(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    project = parse_xpr(xpr)
    rtl, _, _ = analyze_rtl(project)
    xdc, issues, metrics = analyze_xdc(project, rtl)
    assert metrics["pin_count"] == 4
    assert metrics["clock_count"] == 1
    rule_ids = {issue["rule_id"] for issue in issues}
    assert "vivado.xdc.port-pin-conflict" in rule_ids
    assert "vivado.xdc.pin-conflict" in rule_ids


def test_project_report_combines_evidence(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    report = analyze_vivado_project(str(xpr))
    assert report["status"] == "error"
    assert report["project"]["name"] == "demo"
    assert report["logs"]["root_causes"][0]["code"] == "Vivado 12-13340"
    assert any(issue["scope"] == "rtl" for issue in report["issues"])
    assert any(issue["scope"] == "xdc" for issue in report["issues"])
    assert report["tool_run"]["status"] == "not_run"


def test_tool_runner_skips_when_vivado_missing(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    project = parse_xpr(xpr)

    class FakeSettings:
        vivado_home = "/definitely/not/vivado"
        vivado_cmd = "cmd.exe"
        vivado_timeout_seconds = 1.0
        vivado_run_enabled = True

    result, issues = run_compile_evidence(project, FakeSettings())
    assert result["status"] == "skipped"
    assert "settings64.bat" in result["reason"]
    assert issues == []


def test_vivado_projects_api_lists_configured_root(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from app.main import app

    response = TestClient(app).get("/api/vivado/projects")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert "projects" in payload["data"]
    assert "roots" in payload["data"]


@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_real_vivado_toolchain_if_available() -> None:
    from app.config import Settings

    settings = Settings()
    settings_bat = Path(settings.vivado_home) / "settings64.bat"
    if not settings_bat.exists():
        pytest.skip("Vivado settings64.bat is unavailable")
    project = parse_xpr(REAL_XPR)
    result, issues = run_compile_evidence(project, settings)
    assert result["status"] == "passed", result.get("reason") or result.get("stdout_tail", "")[-1200:]
    assert result["exit_code"] == 0
    assert issues == []


@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_real_cpu_project_log_root_cause() -> None:
    report = analyze_vivado_project(str(REAL_XPR))
    assert report["project"]["top_module"] == "fpga_top"
    assert report["logs"]["root_causes"][0]["code"] == "Vivado 12-13340"
    assert report["logs"]["noise"][0]["code"] == "filemgmt 56-199"
    assert report["metrics"]["pin_count"] == 50
    assert report["virtual_board"]["standard_ready"] is True
    assert report["virtual_board"]["configured_ready"] is False


def test_methodology_parser_reads_summary_table() -> None:
    report = """
Checks found: 2
+------+----------+-------------+--------+
| Rule | Severity | Description | Checks |
+------+----------+-------------+--------+
| TIMING-1 | WARNING | Clock not found | 2 |
+------+----------+-------------+--------+
"""
    parsed = parse_methodology(report)
    assert parsed["checks_found"] == 2
    assert parsed["violations"][0]["rule"] == "TIMING-1"
    assert parsed["violations"][0]["checks"] == 2


def test_check_timing_parser_skips_toc_and_uses_section_summary() -> None:
    report = """
Table of Contents
-----------------
1. checking no_clock (1)
2. checking no_input_delay (1)

1. checking no_clock (1)
------------------------
 There are 1 register/latch pins with no clock.
slow_reg/C

2. checking no_input_delay (1)
------------------------------
 There are 0 input ports with no input delay specified.
 There are 1 input ports with no input delay but user has a false path constraint. (MEDIUM)
sw_pin[0]
"""
    parsed = parse_check_timing(report)
    assert parsed["total"] == 2
    assert [item["name"] for item in parsed["checks"]] == [
        "no_clock",
        "no_input_delay",
    ]
    assert parsed["checks"][1]["message"].startswith("There are 1 input ports")
    assert parsed["checks"][1]["ports"] == ["sw_pin[0]"]


def test_bundle_requires_explicit_confirmation(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    bit, hex_path = _make_artifacts(xpr.parent.parent)
    with pytest.raises(VivadoBundleError):
        create_ego1_bundle(str(xpr), str(bit), str(hex_path), confirm=False)


def test_bundle_packages_confirmed_files_with_manifest(tmp_path: Path) -> None:
    import zipfile

    xpr = _make_project(tmp_path)
    project = xpr.parent.parent
    bit, hex_path = _make_artifacts(project)
    data, _ = create_ego1_bundle(
        str(xpr), str(bit), str(hex_path), confirm=True, note="unit test"
    )
    archive = Path(data["file_path"])
    try:
        assert data["mode"] == "standard"
        assert data["manifest"]["confirmed_by_user"] is True
        assert data["manifest"]["checks"]["bit_header"]["part_string_found"] is True
        assert data["manifest"]["checks"]["bit_header"]["design_string_found"] is True
        assert data["sha256"]
        with zipfile.ZipFile(archive) as bundle:
            names = set(bundle.namelist())
            assert {"manifest.json", "README.txt", "artifacts/top.bit", "artifacts/top.hex"} <= names
    finally:
        archive.unlink(missing_ok=True)


def test_bundle_supports_configured_mode(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    project = xpr.parent.parent
    bit, hex_path = _make_artifacts(project, with_hwh=True)
    data, _ = create_ego1_bundle(
        str(xpr),
        str(bit),
        str(hex_path),
        hwh_path=str(project / "bitstreams" / "top.hwh"),
        confirm=True,
    )
    try:
        assert data["mode"] == "configured"
        assert any(item["role"] == "hwh" for item in data["manifest"]["files"])
    finally:
        Path(data["file_path"]).unlink(missing_ok=True)


@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_real_report_methodology_and_check_timing() -> None:
    from app.config import Settings

    settings_bat = Path(Settings().vivado_home) / "settings64.bat"
    if not settings_bat.exists():
        pytest.skip("Vivado settings64.bat is unavailable")
    result, issues = run_vivado_reports(parse_xpr(REAL_XPR), Settings())
    assert result["status"] == "passed", result.get("reason") or result.get("stdout_tail", "")[-1200:]
    assert result["methodology"]["checks_found"] == 0
    assert result["check_timing"]["total"] == 47
    assert {item["rule_id"] for item in issues} == {
        "vivado.timing.no_input_delay",
        "vivado.timing.no_output_delay",
    }


def test_beginner_layer_has_plain_verdict_and_next_steps(tmp_path: Path) -> None:
    xpr = _make_project(tmp_path)
    report = analyze_vivado_project(str(xpr))
    assert report["plain"]["verdict"]
    root = report["logs"]["root_causes"][0]
    assert root["plain"]["title"] == "未找到 GCC"
    assert root["plain"]["steps"]
    assert root["plain"]["before"]
    assert root["plain"]["after"]
    issue = next(item for item in report["issues"] if item["scope"] == "rtl")
    assert issue["plain"]["what"]
    assert issue["plain"]["steps"]


def test_tree_sitter_extracts_ports_parameters_signals_and_instances(tmp_path: Path) -> None:
    from app.vivado.ts_rtl import parse_modules

    path = tmp_path / "sample.sv"
    path.write_text(
        """module top #(parameter WIDTH=8) (input logic clk, input logic rst_n, output logic [WIDTH-1:0] q);
  logic [WIDTH-1:0] next_q;
  wire en;
  child #(.W(WIDTH)) u_child (.clk(clk), .q(next_q));
endmodule
""",
        encoding="utf-8",
    )
    modules = parse_modules(path, path.read_text(encoding="utf-8"))
    assert len(modules) == 1
    top = modules[0]
    assert top.name == "top"
    assert [port["name"] for port in top.ports] == ["clk", "rst_n", "q"]
    assert top.ports[2]["direction"] == "output"
    assert any(parameter["name"] == "WIDTH" for parameter in top.parameters)
    assert {"next_q", "en"} <= {signal["name"] for signal in top.signals}
    assert top.instances[0]["target"] == "child"
    assert top.instances[0]["name"] == "u_child"


def test_report_has_project_index_and_context_retrieval(tmp_path: Path) -> None:
    from app.vivado.context import build_context

    xpr = _make_project(tmp_path)
    report = analyze_vivado_project(str(xpr))
    assert report["project_index"]["top_module"] == "top"
    assert report["project_index"]["modules"]
    context = build_context(report, "child", max_chars=3000)
    assert "child" in context["text"]
    assert context["text"].startswith("# Vivado 项目上下文")
    assert context["used_chars"] <= 3000
    assert context["retrieval"]["strategy"] == "lexical_bm25+structural_graph+intent+rrf"
    assert "interface" in context["retrieval"]["intent"] or "default" in context["retrieval"]["intent"]


def test_hybrid_retrieval_prefers_exact_module_and_intent(tmp_path: Path) -> None:
    from app.vivado.context import build_context

    xpr = _make_project(tmp_path)
    report = analyze_vivado_project(str(xpr))
    module_context = build_context(report, "child 端口", max_chars=3000)
    assert module_context["modules"]
    assert module_context["modules"][0]["name"] == "child"
    log_context = build_context(report, "为什么仿真找不到 GCC", max_chars=3000)
    assert "error" in log_context["retrieval"]["intent"]
    assert "log_root" in log_context["text"] or "日志证据" in log_context["text"]


def test_analysis_emits_partial_result_and_can_be_cancelled(tmp_path: Path) -> None:
    import threading

    from app.vivado.report import VivadoCancelled

    xpr = _make_project(tmp_path)
    events: list[tuple[str, dict]] = []
    analyze_vivado_project(
        str(xpr),
        progress=lambda event, payload: events.append((event, payload)),
    )
    names = [name for name, _ in events]
    phases = [payload.get("phase") for name, payload in events if name == "progress"]
    assert "partial" in names
    assert "project" in phases
    assert "rtl" in phases
    partial = next(payload for name, payload in events if name == "partial")
    assert partial["tool_run"]["status"] == "not_run"
    assert partial["plain"]["verdict"]

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(VivadoCancelled):
        analyze_vivado_project(str(xpr), cancel_event=cancel)


def test_vivado_context_api_returns_bounded_context(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from app.main import app

    xpr = _make_project(tmp_path)
    response = TestClient(app).post(
        "/api/vivado/context",
        json={"xpr_path": str(xpr), "query": "child", "max_chars": 2500},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert "child" in payload["data"]["text"]
    assert payload["data"]["used_chars"] <= 2500
    assert payload["data"]["retrieval"]["cache_hit"] is False
    again = TestClient(app).post(
        "/api/vivado/context",
        json={"xpr_path": str(xpr), "query": "child", "max_chars": 2500},
    )
    assert again.status_code == 200
    assert again.json()["data"]["retrieval"]["cache_hit"] is True


def test_vivado_stream_emits_partial_and_result(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from app.main import app

    xpr = _make_project(tmp_path)
    client = TestClient(app)
    with client.stream(
        "POST",
        "/api/vivado/review/stream",
        json={"xpr_path": str(xpr), "run_tool": False, "run_reports": False},
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert "event: partial" in body
    assert "event: result" in body
    assert "Vivado 项目上下文" not in body


def test_review_prompt_includes_retrieved_project_context() -> None:
    from app.prompts import build_review_messages

    _system, user = build_review_messages(
        "def f():\n    return 1\n",
        "python",
        [],
        "规则：保持简单",
        "# Vivado 项目上下文\n模块 alu 的端口 a/b",
    )
    assert "<project_context>" in user
    assert "模块 alu 的端口 a/b" in user


def test_context_cache_reuses_analysis_and_reranks_per_query(tmp_path: Path, monkeypatch) -> None:
    from app import service as service_module
    from app.main import service

    xpr = _make_project(tmp_path)
    service._vivado_context_cache.clear()
    analysis_calls = []
    candidate_calls = []
    original_analyze = service_module.analyze_vivado_project

    def analyze(*args, **kwargs):
        analysis_calls.append(args)
        return original_analyze(*args, **kwargs)

    from app.vivado import retrieval

    original_build = retrieval.build_candidates

    def candidates(report):
        candidate_calls.append(True)
        return original_build(report)

    monkeypatch.setattr("app.service.analyze_vivado_project", analyze)
    monkeypatch.setattr("app.vivado.retrieval.build_candidates", candidates)
    try:
        first, _ = service.vivado_context(str(xpr), "child", max_chars=2500)
        second, _ = service.vivado_context(
            str(xpr), "为什么仿真找不到 GCC", max_chars=1800
        )
        assert len(analysis_calls) == 1
        assert len(candidate_calls) == 1
        assert first["retrieval"]["cache_hit"] is False
        assert second["retrieval"]["cache_hit"] is True
        assert second["retrieval"]["analysis_cache_hit"] is True
        assert first["query"] != second["query"]
        assert first["text"] != second["text"]
        assert second["max_chars"] == 1800
        assert second["retrieval"]["analysis_ms"] == 0
        assert second["retrieval"]["ranking_ms"] >= 0

        # Change a source file: the signature must invalidate report/candidate cache.
        (tmp_path / "demo" / "rtl" / "top.v").write_text(
            "module top(input wire clk, input wire a, input wire b, output wire y);\n"
            "  assign y = a;\n"
            "endmodule\n",
            encoding="utf-8",
        )
        third, _ = service.vivado_context(str(xpr), "child", max_chars=2500)
        assert len(analysis_calls) == 2
        assert len(candidate_calls) == 2
        assert third["retrieval"]["cache_hit"] is False
    finally:
        service._vivado_context_cache.clear()


def test_should_attach_vivado_context_only_when_relevant() -> None:
    from app.vivado.context import should_attach_vivado_context

    assert should_attach_vivado_context("verilog", "写一个计数器")
    assert not should_attach_vivado_context("python", "用 Python 实现二分查找")
    assert should_attach_vivado_context("python", "这个 Vivado 工程的模块端口")
    assert should_attach_vivado_context("python", "看看这个 FPGA signal")
    assert not should_attach_vivado_context("python", "实现一个排序")
