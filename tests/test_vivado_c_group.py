from __future__ import annotations

import json
import re
import shutil
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from app.config import Settings
from app.vivado.common import to_windows_path
from app.vivado.drawio import render_drawio
from app.vivado.project import parse_xpr
from app.vivado.rtl import analyze_rtl
from app.vivado.structure import build_structure
from app.vivado.tool_errors import parse_tool_output
from app.vivado.tools import run_compile_evidence
from app.vivado.version import version_info

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "vivado"
REAL_XPR = Path(
    "/mnt/d/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"
)
EXAMPLE_STUDENT_TB = ROOT / "examples" / "vivado_student_tb"


@pytest.fixture
def windows_tmp():
    base = ROOT / "data" / "vivado_test_tmp"
    path = base / uuid.uuid4().hex[:10]
    path.mkdir(parents=True, exist_ok=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
        try:
            base.rmdir()
        except OSError:
            pass


def _vivado_settings() -> Settings | None:
    settings = Settings()
    if not (Path(settings.vivado_home) / "settings64.bat").is_file():
        return None
    return settings


def _write_xpr(
    root: Path,
    *,
    files: list[tuple[str, Path]],
    top: str,
    name: str = "demo",
    include_dirs: list[str] | None = None,
    defines: list[str] | None = None,
) -> Path:
    xpr_dir = root / "vivado_project"
    xpr_dir.mkdir(parents=True, exist_ok=True)
    xpr = xpr_dir / f"{name}.xpr"
    file_xml = "\n".join(
        f'      <File Path="$PPRDIR/../{relative}"/>' for relative, _path in files
    )
    option_xml = "".join(
        f'        <Option Name="VerilogDir" Val="$PPRDIR/../{value}"/>'
        for value in (include_dirs or [])
    )
    define_xml = "".join(
        f'        <Verilog_Define Name="{value}"/>' for value in (defines or [])
    )
    xpr.write_text(
        f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- Product Version: Vivado v2024.2 (64-bit) -->
<Project Product="Vivado" Version="7" Minor="68" Path="{xpr.as_posix()}">
  <Configuration><Option Name="Part" Val="xc7a35tcsg324-1"/></Configuration>
  <FileSets>
    <FileSet Name="sources_1" Type="DesignSrcs">
{file_xml}
      <Config>
        <Option Name="TopModule" Val="{top}"/>
{option_xml}
{define_xml}
      </Config>
    </FileSet>
  </FileSets>
</Project>
''',
        encoding="utf-8",
    )
    return xpr


def _basic_project(root: Path, *, rtl: str, top: str = "top") -> Path:
    (root / "rtl").mkdir(parents=True, exist_ok=True)
    (root / "rtl" / "top.v").write_text(rtl, encoding="utf-8")
    return _write_xpr(root, files=[("rtl/top.v", root / "rtl" / "top.v")], top=top)


def test_recorded_xvlog_error_has_code_file_line_and_raw_evidence() -> None:
    text = (FIXTURES / "xvlog_syntax.txt").read_text(encoding="utf-8")
    issues = parse_tool_output(text, evidence_file="syntax_top.v", tool="xvlog")
    first = next(item for item in issues if item.get("code") == "VRFC 10-4982")
    assert first["line"] == 7
    assert first["file"].endswith("syntax_top.v")
    assert first["blocking"] is True
    assert first["root"] is True
    assert "syntax error near 'endmodule'" in first["raw"]
    assert first["evidence"][0]["source"] == "tool-output"


def test_recorded_xelab_missing_module_is_linked_to_cascade() -> None:
    text = (FIXTURES / "xelab_missing_module.txt").read_text(encoding="utf-8")
    issues = parse_tool_output(text, tool="xvlog/xelab")
    module = next(item for item in issues if item.get("code") == "VRFC 10-2063")
    failed = next(item for item in issues if item.get("code") == "XSIM 43-3322")
    assert module["phase"] == "xelab"
    assert module["line"] == 2
    assert module["file"].endswith("missing_child.v")
    assert module["blocking"] is True
    assert failed["root"] is False
    assert failed["cascade_of"] == "VRFC 10-2063"
    assert failed["blocking"] is True
    assert module["next_steps"]


def test_recorded_bad_port_derives_column_only_from_tool_token(windows_tmp: Path) -> None:
    file_path = windows_tmp / "bad_port.v"
    file_path.write_text(
        "module bad_port_top(input wire a, output wire y);\n"
        "  child_x u0 (.a(a), .bogus(a), .y(y));\n"
        "endmodule\n",
        encoding="utf-8",
    )
    text = (FIXTURES / "xelab_bad_port.txt").read_text(encoding="utf-8").replace(
        "D:/probe/bad_port.v", to_windows_path(file_path)
    )
    issues = parse_tool_output(text, tool="xvlog/xelab")
    issue = next(item for item in issues if item.get("code") == "VRFC 10-3180")
    assert issue["line"] == 2
    assert issue["column"] == 23
    assert issue["column_source"] == "derived-from-tool-token"
    assert issue["file"].endswith("bad_port.v")


def test_xpr_reads_include_dirs_defines_and_header_files(tmp_path: Path) -> None:
    (tmp_path / "rtl").mkdir()
    (tmp_path / "rtl" / "top.v").write_text(
        '`include "defs.vh"\nmodule top(input wire a, output wire y); assign y = a; endmodule\n',
        encoding="utf-8",
    )
    (tmp_path / "rtl" / "defs.vh").write_text("`define DEMO 1\n", encoding="utf-8")
    xpr = _write_xpr(
        tmp_path,
        files=[("rtl/top.v", tmp_path / "rtl" / "top.v")],
        top="top",
        include_dirs=["rtl"],
        defines=["DEMO_DEFINE"],
    )
    project = parse_xpr(xpr)
    assert project["defines"] == ["DEMO_DEFINE"]
    assert any(
        Path(item).resolve() == (tmp_path / "rtl").resolve()
        for item in project["include_dirs"]
    )
    assert project["include_files"]
    graph, issues, _metrics = analyze_rtl(project)
    assert graph["modules"]
    assert not any(item["rule_id"] == "vivado.rtl.missing-include" for item in issues)


def test_structure_is_unverified_and_hidden_without_real_tool(tmp_path: Path) -> None:
    from app.vivado.report import analyze_vivado_project

    xpr = _basic_project(
        tmp_path,
        rtl="module top(input wire a, output wire y); assign y = a; endmodule\n",
    )
    report = analyze_vivado_project(str(xpr), settings=Settings())
    structure = report["structure"]
    assert structure["status"] == "unverified"
    assert structure["available"] is False
    assert report["modules"] == []
    assert report["module_graph"] == {}
    assert "diagram" not in structure
    # The static index remains available for retrieval/context, but is not the
    # verified structure output above.
    assert report["project_index"]["modules"]


def test_static_blocking_issue_keeps_structure_gate_closed(tmp_path: Path) -> None:
    xpr = _basic_project(
        tmp_path,
        rtl=(
            "module top(input wire a, input wire b, output wire y);\n"
            "  assign y = a;\n"
            "  assign y = b;\n"
            "endmodule\n"
        ),
    )
    project = parse_xpr(xpr)
    graph, issues, _metrics = analyze_rtl(project)
    structure = build_structure(
        project=project,
        rtl_graph=graph,
        issues=issues,
        tool={
            "status": "passed",
            "exit_code": 0,
            "xvlog_ran": True,
            "xelab_ran": True,
            "vivado_version": {"installed_version": "2024.2"},
        },
        version=version_info("2024.2", "/mnt/e/Xilinx/Vivado/Vivado/2024.2"),
    )
    assert any(item["rule_id"] == "vivado.rtl.multiple-driver" for item in issues)
    assert structure["status"] == "blocked"
    assert structure["available"] is False
    assert structure["modules"] == []
    assert any(
        item.get("rule_id") == "vivado.rtl.multiple-driver"
        for item in structure["blocking_issues"]
    )


def test_version_adaptation_marks_other_versions_unverified() -> None:
    verified = version_info("2024.2", "/mnt/e/Xilinx/Vivado/Vivado/2024.2")
    other = version_info("2023.2", "/mnt/e/Xilinx/Vivado/Vivado/2023.2")
    assert verified["verified"] is True
    assert other["verified"] is False
    assert "未经过本项目真实回归" in other["message"]


@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_real_cpu_drawio_is_valid_two_view_offline_mxfile() -> None:
    project = parse_xpr(REAL_XPR)
    graph, issues, _metrics = analyze_rtl(project)
    structure = build_structure(
        project=project,
        rtl_graph=graph,
        issues=issues,
        tool={
            "status": "passed",
            "exit_code": 0,
            "xvlog_ran": True,
            "xelab_ran": True,
            "vivado_version": {"installed_version": "2024.2"},
        },
        version=version_info("2024.2", "/mnt/e/Xilinx/Vivado/Vivado/2024.2"),
    )
    assert structure["available"] is True
    assert len(structure["modules"]) == 17
    assert structure["data_path"]["edge_count"] > 0
    first_xml, stats = render_drawio(structure, project)
    second_xml, _stats = render_drawio(structure, project)
    assert first_xml == second_xml
    root = ET.fromstring(first_xml)
    assert root.tag == "mxfile"
    diagrams = root.findall("diagram")
    assert [item.get("name") for item in diagrams] == ["项目模块结构", "数据通路"]
    assert stats["diagram_count"] == 2
    assert len(root.findall(".//mxGraphModel")) == 2
    assert "http://" not in first_xml and "https://" not in first_xml
    # The data-path view is now a clean left-to-right flow, not a text report:
    # no verification sentence or method paragraph above the drawing.
    assert "datapath-note" not in first_xml
    assert "验证：真实 xvlog/xelab 通过" not in first_xml
    assert "同名简单信号连接" not in first_xml
    assert "font-size:16.5px" in first_xml
    assert 'as="points"' in first_xml
    # Parallel signals are bundled, so the drawing has fewer connector edges
    # than the 74 raw data-path edges in the API payload.
    data_diagram = diagrams[1]
    data_edges = [
        cell for cell in data_diagram.findall(".//mxCell") if cell.get("edge") == "1"
    ]
    assert len(data_edges) < structure["data_path"]["edge_count"]
    # The top module is centered over its two displayed module children.
    module_diagram = diagrams[0]
    module_geometry: dict[str, tuple[int, int]] = {}
    for cell in module_diagram.findall(".//mxCell"):
        if cell.get("vertex") != "1":
            continue
        geometry = cell.find("mxGeometry")
        if geometry is not None and cell.get("id", "").startswith("module:"):
            module_geometry[cell.get("id") or ""] = (
                int(float(geometry.get("x") or 0)),
                int(float(geometry.get("width") or 0)),
            )
    top = module_geometry["module:fpga_top"]
    top_center = top[0] + top[1] / 2
    centers = [left + width / 2 for left, width in module_geometry.values()]
    diagram_center = (min(centers) + max(centers)) / 2
    assert abs(top_center - diagram_center) <= 1


def test_redundant_explanatory_notes_are_removed_from_tool_output() -> None:
    app_js = Path("app/static/app.js").read_text(encoding="utf-8")
    plain_py = Path("app/vivado/plain.py").read_text(encoding="utf-8")
    drawio_py = Path("app/vivado/drawio.py").read_text(encoding="utf-8")
    assert "检查由本地工程和 Vivado 工具生成" not in app_js
    assert "下载后可用 draw.io Desktop" not in app_js
    assert "open_hint" not in app_js
    assert "friendly_note" not in plain_py
    assert "下载 .drawio 后可用" not in drawio_py


def test_real_single_file_diagnosis_api_reports_clickable_location(windows_tmp: Path) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    if _vivado_settings() is None:
        pytest.skip("Vivado settings64.bat is unavailable")
    file_path = windows_tmp / "syntax_top.v"
    file_path.write_text(
        "module syntax_top(input wire a, output wire y);\n"
        "  assign y = a\n"
        "endmodule\n",
        encoding="utf-8",
    )
    response = TestClient(app).post(
        "/api/vivado/file",
        json={"file_path": str(file_path), "xpr_path": ""},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "error"
    issue = next(item for item in data["issues"] if item["code"] == "VRFC 10-4982")
    assert issue["line"] == 3
    assert issue["blocking"] is True
    assert issue["file_path"] == str(file_path.resolve())
    assert issue["next_steps"]


def test_real_xelab_evidence_is_not_mistaken_for_xvlog_success(windows_tmp: Path) -> None:
    if _vivado_settings() is None:
        pytest.skip("Vivado settings64.bat is unavailable")
    (windows_tmp / "rtl").mkdir()
    (windows_tmp / "rtl" / "top.v").write_text(
        "module top(input wire a, output wire y);\n"
        "  no_such_module u0 (.a(a), .y(y));\n"
        "endmodule\n",
        encoding="utf-8",
    )
    xpr = _write_xpr(
        windows_tmp,
        files=[("rtl/top.v", windows_tmp / "rtl" / "top.v")],
        top="top",
        name="missing_child",
    )
    project = parse_xpr(xpr)
    result, issues = run_compile_evidence(project, _vivado_settings())
    assert result["status"] == "failed"
    assert result["xvlog_ran"] is True
    assert result["xelab_ran"] is True
    module = next(item for item in issues if item.get("code") == "VRFC 10-2063")
    assert module["line"] == 2
    assert module["file"].endswith("top.v")
    assert any(item.get("code") == "XSIM 43-3322" for item in issues)


@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_real_cpu_project_gate_and_diagram() -> None:
    from app.vivado.report import analyze_vivado_project

    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado settings64.bat is unavailable")
    report = analyze_vivado_project(str(REAL_XPR), run_tool=True, settings=settings)
    assert report["tool_run"]["status"] == "passed"
    assert report["tool_run"]["xelab_ran"] is True
    structure = report["structure"]
    assert structure["status"] == "verified"
    assert structure["available"] is True
    assert len(structure["modules"]) == 17
    assert structure["data_path"]["node_count"] > 0
    diagram = structure["diagram"]
    assert Path(diagram["file_path"]).is_file()
    assert diagram["diagram_count"] == 2
    assert diagram["download_url"].startswith("/api/vivado/diagrams/")
    root = ET.fromstring(Path(diagram["file_path"]).read_text(encoding="utf-8"))
    assert len(root.findall("diagram")) == 2


def test_source_preview_api_only_allows_readable_source_extensions(windows_tmp: Path) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    file_path = windows_tmp / "preview.v"
    file_path.write_text("module preview;\n  wire a;\nendmodule\n", encoding="utf-8")
    client = TestClient(app)
    response = client.post(
        "/api/vivado/source",
        json={"file": str(file_path), "line": 2},
    )
    assert response.status_code == 200
    assert "wire a" in response.json()["data"]["content"]
    assert response.json()["data"]["line"] == 2
    secret = windows_tmp / "secret.env"
    secret.write_text("KERYX_LLM_API_KEY=do-not-print\n", encoding="utf-8")
    denied = client.post("/api/vivado/source", json={"file": str(secret)})
    assert denied.status_code == 400


def test_tool_10_1280_gets_specific_fix_and_clear_beginner_steps(windows_tmp: Path) -> None:
    from app.vivado.common import sort_issues
    from app.vivado.plain import attach_plain
    from app.vivado.tool_errors import parse_tool_output

    file_path = windows_tmp / "led_counter.v"
    file_path.write_text(
        '`timescale 1ns / 1ps\n'
        'module led_counter(\n'
        '    input wire clk,\n'
        '    input wire rst,\n'
        '    input wire tick,\n'
        '    output wire [7:0] led\n'
        ');\n\n'
        'always @(posedge clk) begin\n'
        '    if (rst) led <= 8\'h01;\n'
        '    else if (tick) led <= {led[6:0], led[7]};\n'
        'end\n'
        'endmodule\n',
        encoding="utf-8",
    )
    text = (FIXTURES / "xvlog_10_1280_wire.txt").read_text(encoding="utf-8").replace(
        "D:/probe/led_counter.v", to_windows_path(file_path)
    )
    issues = parse_tool_output(text, project_root=windows_tmp, tool="xvlog/xelab")
    assert [item["code"] for item in issues] == [
        "VRFC 10-1280",
        "VRFC 10-1280",
        "VRFC 10-8530",
    ]
    # This fixture is in raw tool order; root-before-cascade must also survive
    # sorting by file and line, because the cascade points at the module line.
    sorted_issues = sort_issues(list(reversed(issues)))
    assert sorted_issues[0]["code"] == "VRFC 10-1280"
    assert sorted_issues[-1]["code"] == "VRFC 10-8530"
    data = {"issues": sorted_issues, "logs": None, "tool_run": {"status": "failed"}, "report_run": {}}
    attach_plain(data)
    root = sorted_issues[0]
    assert root["plain"]["title"] == "输出信号被当成了变量赋值"
    assert "wire 表示一根连线" in root["plain"]["what"]
    assert root["plain"]["before"]
    assert root["plain"]["after"]
    fix = root["fix"]
    assert fix["location"]["line"] == 6
    assert fix["before"] == "output wire [7:0] led"
    assert fix["after"] == "output reg [7:0] led"
    assert any("output wire" in step and "output reg" in step for step in fix["steps"])

    cascade = sorted_issues[-1]
    assert cascade["plain"]["title"].startswith("级联提示")
    assert cascade["plain"]["steps"][0].startswith("不要从这条级联开始改")
    cascade_fix = cascade["fix"]
    assert cascade_fix["kind"] == "cascade"
    assert cascade_fix["before"] == "output wire [7:0] led"
    assert cascade_fix["after"] == "output reg [7:0] led"
    assert {root["line"] for root in cascade_fix["related_roots"]} == {13, 15}



def test_10_1280_fix_targets_only_the_named_output_in_a_compact_port_list(windows_tmp: Path) -> None:
    from app.vivado.tool_errors import parse_tool_output

    file_path = windows_tmp / "wire_top.v"
    file_path.write_text(
        "module wire_top(input wire clk, input wire rst, output wire led);\n"
        "  always @(posedge clk) led <= rst;\n"
        "endmodule\n",
        encoding="utf-8",
    )
    text = (
        "ERROR: [VRFC 10-1280] procedural assignment to a non-register led is not permitted, "
        "left-hand side should be reg/integer/time/genvar "
        f"[{to_windows_path(file_path)}:2]\n"
    )
    issues = parse_tool_output(text, project_root=windows_tmp, tool="xvlog")
    fix = issues[0]["fix"]
    assert fix["location"]["line"] == 1
    assert fix["before"] == "module wire_top(input wire clk, input wire rst, output wire led);"
    assert fix["after"] == "module wire_top(input wire clk, input wire rst, output reg led);"
    assert "input reg" not in fix["after"]


def test_english_vivado_plain_and_fix_fields_contain_no_chinese(windows_tmp: Path) -> None:
    from app.offline_i18n import localize_offline
    from app.ui_language import ui_language
    from app.vivado.plain import attach_plain
    from app.vivado.tool_errors import parse_tool_output

    file_path = windows_tmp / "wire_top.v"
    file_path.write_text(
        "module wire_top(input wire clk, input wire rst, output wire led);\n"
        "  always @(posedge clk) led <= rst;\n"
        "endmodule\n",
        encoding="utf-8",
    )
    text = (
        "ERROR: [VRFC 10-1280] procedural assignment to a non-register led is not permitted, "
        "left-hand side should be reg/integer/time/genvar "
        f"[{to_windows_path(file_path)}:2]\n"
        "ERROR: [VRFC 10-8530] module 'wire_top' is ignored due to previous errors "
        f"[{to_windows_path(file_path)}:1]\n"
    )
    issues = parse_tool_output(text, project_root=windows_tmp, tool="xvlog")
    data = {
        "issues": issues,
        "logs": None,
        "tool_run": {"status": "failed"},
        "report_run": {},
        "status": "error",
    }
    attach_plain(data)
    token = ui_language.set("en")
    try:
        result = localize_offline(data)
    finally:
        ui_language.reset(token)
    cjk = re.compile(r"[\u4e00-\u9fff]")
    checked = []
    for issue in result["issues"]:
        plain = issue.get("plain") or {}
        fix = issue.get("fix") or {}
        checked.extend(
            [
                plain.get("title", ""),
                plain.get("what", ""),
                plain.get("ignore", ""),
                plain.get("why", ""),
                plain.get("before", ""),
                plain.get("after", ""),
                *plain.get("steps", []),
                fix.get("title", ""),
                fix.get("why", ""),
                fix.get("verify", ""),
                fix.get("ignore", ""),
                *fix.get("steps", []),
                *(issue.get("next_steps") or []),
                issue.get("title", ""),
                issue.get("suggestion", ""),
            ]
        )
    remaining = [item for item in checked if cjk.search(str(item))]
    assert remaining == []
    # The code diff itself is intentionally not translated.
    root_fix = next(item["fix"] for item in result["issues"] if item.get("root"))
    assert root_fix["before"].startswith("module wire_top(")
    assert root_fix["after"].endswith("output reg led);")



def test_xpr_reads_sim_1_top_and_simulation_files() -> None:
    project = parse_xpr(EXAMPLE_STUDENT_TB / "vivado_project" / "counter_tb.xpr")
    assert project["top_module"] == "counter"
    assert project["simulation_top_module"] == "counter_tb"
    assert len(project["source_files"]) == 1
    assert [Path(item["path"]).name for item in project["simulation_files"]] == ["counter_tb.v"]


def test_error_catalog_is_bilingual_and_powers_beginner_cards() -> None:
    from app.vivado.error_catalog import ERROR_CATALOG, RULE_CATALOG, VERIFIED_FIXES, all_code_metadata
    from app.vivado.i18n_en import VIVADO_EN
    from app.vivado.logs import RULES
    from app.vivado.plain import ISSUE_PLAIN, attach_plain

    cjk = re.compile(r"[一-鿿]")
    for code, entry in ERROR_CATALOG.items():
        for field in ("title", "what", "ignore"):
            assert entry[field]
            assert entry[f"{field}_en"]
            assert not cjk.search(entry[f"{field}_en"])
        assert entry["steps"]
        assert len(entry["steps"]) == len(entry["steps_en"])
        assert all(step and not cjk.search(en) for step, en in zip(entry["steps"], entry["steps_en"]))
        assert entry["docs"], f"{code} must cite a document"
        assert entry["difficulty"] in {"beginner", "intermediate", "advanced"}
        assert entry["tags"]
        assert entry["source"]
        assert entry["applicable_versions"]
        assert entry["signature_template"]
        if entry["fix_verified"]:
            assert code in VERIFIED_FIXES
        assert code in RULES
        assert VIVADO_EN.get(entry["title"]) == entry["title_en"]
        issues = parse_tool_output(
            f"ERROR: [{code}] synthetic message\n",
            tool="xvlog/xelab",
        )
        assert issues, code
        data = {
            "issues": issues,
            "logs": None,
            "tool_run": {"status": "failed"},
            "simulation_run": {"status": "failed"},
            "report_run": {},
        }
        attach_plain(data)
        assert issues[0]["plain"]["title"] == entry["title"]
        assert issues[0]["plain"]["steps"] == entry["steps"]
        assert issues[0]["signature"].startswith(code + "|")
    for rule_id, entry in RULE_CATALOG.items():
        assert rule_id in ISSUE_PLAIN
        assert entry["title"] and entry["title_en"]
        assert not cjk.search(entry["title_en"])
    metadata = all_code_metadata()
    assert len(metadata) == 39
    for code, meta in metadata.items():
        assert meta["difficulty"] in {"beginner", "intermediate", "advanced"}
        assert meta["tags"]
        assert meta["source"]
        assert meta["signature_template"]
        if meta["fix_verified"]:
            assert code in VERIFIED_FIXES
    for code in VERIFIED_FIXES:
        assert metadata[code]["fix_verified"] is True


def test_all_rtl_rule_ids_have_beginner_guides() -> None:
    from app.vivado.plain import ISSUE_PLAIN

    text = (ROOT / "app" / "vivado" / "rtl.py").read_text(encoding="utf-8")
    ids = set(re.findall(r'rule_id="(vivado\.rtl\.[^"]+)"', text))
    assert ids
    assert ids <= set(ISSUE_PLAIN)


def test_frontend_i18n_covers_backend_vivado_english() -> None:
    from app.vivado.i18n_en import VIVADO_EN

    frontend = (ROOT / "app" / "static" / "i18n.js").read_text(encoding="utf-8")
    missing = [
        key
        for key in VIVADO_EN
        if "{" not in key and json.dumps(key, ensure_ascii=False) not in frontend
    ]
    assert missing == []


def test_student_testbench_flow_finds_interface_error_and_recovers(windows_tmp: Path) -> None:
    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    from app.vivado.report import analyze_vivado_project

    project_root = windows_tmp / "student_tb"
    shutil.copytree(EXAMPLE_STUDENT_TB, project_root)
    xpr = project_root / "vivado_project" / "counter_tb.xpr"
    tb = project_root / "sim" / "counter_tb.v"
    fixed_tb = tb.read_text(encoding="utf-8")
    tb.write_text((project_root / "sim" / "counter_tb_broken.v").read_text(encoding="utf-8"), encoding="utf-8")

    broken = analyze_vivado_project(
        str(xpr), run_tool=True, run_simulation=True, settings=settings
    )
    assert broken["simulation_run"]["status"] == "failed"
    assert broken["simulation_run"]["top_module"] == "counter_tb"
    sim_issues = [item for item in broken["issues"] if item.get("scope") == "simulation"]
    port = next(item for item in sim_issues if item.get("code") == "VRFC 10-3180")
    assert port["line"] == 9
    assert port["plain"]["title"] == "模块上没有这个端口"
    assert any(item.get("code") == "XSIM 43-3322" for item in sim_issues)
    assert broken["structure"]["status"] == "blocked"

    tb.write_text(fixed_tb, encoding="utf-8")
    fixed = analyze_vivado_project(
        str(xpr), run_tool=True, run_simulation=True, settings=settings
    )
    assert fixed["simulation_run"]["status"] == "passed"
    assert fixed["status"] == "ok"
    assert fixed["issues"] == []
    assert fixed["structure"]["status"] == "verified"


def test_missing_timescale_is_located_and_explained(windows_tmp: Path) -> None:
    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    from app.vivado.report import analyze_vivado_project

    project_root = windows_tmp / "student_timescale"
    shutil.copytree(EXAMPLE_STUDENT_TB, project_root)
    xpr = project_root / "vivado_project" / "counter_tb.xpr"
    (project_root / "rtl" / "counter.v").write_text(
        (project_root / "rtl" / "counter_no_timescale.v").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    report = analyze_vivado_project(
        str(xpr), run_tool=True, run_simulation=True, settings=settings
    )
    assert report["simulation_run"]["status"] == "failed"
    issue = next(item for item in report["issues"] if item.get("code") == "XSIM 43-4099")
    assert issue["line"] == 2
    assert issue["file"].endswith("counter.v")
    assert issue["plain"]["title"] == "模块缺少 timescale"
    assert report["structure"]["status"] == "blocked"



def test_top_level_cascade_without_source_line_does_not_say_line_zero() -> None:
    text = (
        "ERROR: [XSIM 43-3225] Cannot find design unit worklib.missing_tb in library work.\n"
        "ERROR: [XSIM 43-3322] Static elaboration of top level Verilog design unit(s) in library work failed.\n"
    )
    issues = parse_tool_output(text, tool="xvlog/xelab (simulation)")
    cascade = next(item for item in issues if item.get("code") == "XSIM 43-3322")
    assert cascade["cascade_of"] == "XSIM 43-3225"
    step_text = " ".join(cascade["fix"]["steps"])
    assert "第 0 行" not in step_text
    assert "没有具体源码行" in step_text



def test_runtime_parser_handles_uvm_fatal_and_assertion_without_claiming_compiler_codes() -> None:
    from app.vivado.tool_errors import parse_simulator_runtime

    text = (
        "Error: Assertion failed: count must be one-hot\n"
        "Time: 20 ns  Iteration: 0  Process: /tb/u0  Scope: tb  File: D:/work/tb.v Line: 33\n"
        "Fatal: simulation cannot continue\n"
        "Time: 30 ns  Iteration: 0  Process: /tb/u0  Scope: tb  File: D:/work/tb.v Line: 40\n"
        "UVM_ERROR top.sv(27) @ 10: uvm_test_top [BAD] value mismatch\n"
        "UVM_FATAL top.sv(31) @ 11: uvm_test_top [STOP] catastrophic\n"
    )
    issues = parse_simulator_runtime(text, project_root=Path("/mnt/d/work"))
    by_code = {item["code"]: item for item in issues}
    assert set(by_code) == {"SIM.ASSERTION", "SIM.FATAL", "UVM_ERROR", "UVM_FATAL"}
    assert by_code["SIM.ASSERTION"]["line"] == 33
    assert by_code["SIM.FATAL"]["line"] == 40
    assert by_code["UVM_ERROR"]["line"] == 27
    assert by_code["UVM_FATAL"]["line"] == 31
    assert all(item["scope"] == "simulation-runtime" for item in issues)


def test_unknown_tool_code_is_explicitly_unclassified() -> None:
    from app.vivado.plain import attach_plain

    text = "ERROR: [NEW 1-999] something the catalog has never seen [D:/work/top.v:3]\n"
    issues = parse_tool_output(text, tool="xvlog/xelab")
    assert issues
    issue = issues[0]
    assert issue["title"] == "未分类工具错误"
    assert issue["confidence"] == "low"
    assert issue["unclassified"] is True
    data = {"issues": issues, "logs": None, "tool_run": {"status": "failed"}, "report_run": {}}
    attach_plain(data)
    assert issue["plain"]["title"] == "未分类工具错误"
    assert "人工确认" in issue["plain"]["suggestion"] if issue["plain"].get("suggestion") else True


def test_runtime_error_requires_xsim_and_recovers(windows_tmp: Path) -> None:
    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    from app.vivado.report import analyze_vivado_project

    project_root = windows_tmp / "runtime_flow"
    shutil.copytree(EXAMPLE_STUDENT_TB, project_root)
    xpr = project_root / "vivado_project" / "counter_tb.xpr"
    tb = project_root / "sim" / "counter_tb.v"
    good = tb.read_text(encoding="utf-8")
    broken = good.replace(
        "        #100 $finish;",
        '        #10 $error("RUNTIME_BOOM: deliberate runtime failure");\n        #100 $finish;',
    )
    assert broken != good
    tb.write_text(broken, encoding="utf-8")
    report = analyze_vivado_project(
        str(xpr),
        run_tool=True,
        run_simulation=True,
        run_simulation_runtime=True,
        settings=settings,
    )
    assert report["simulation_run"]["status"] == "failed"
    assert report["simulation_run"]["runtime"]["status"] == "failed"
    assert report["simulation_run"]["runtime"]["xsim_ran"] is True
    runtime_issue = next(
        item for item in report["issues"] if item["scope"] == "simulation-runtime"
    )
    assert runtime_issue["code"] == "SIM.ERROR"
    assert runtime_issue["line"] > 0
    assert runtime_issue["file"].endswith("counter_tb.v")
    assert "RUNTIME_BOOM" in runtime_issue["message"]
    assert report["structure"]["status"] == "blocked"

    tb.write_text(good, encoding="utf-8")
    fixed = analyze_vivado_project(
        str(xpr),
        run_tool=True,
        run_simulation=True,
        run_simulation_runtime=True,
        settings=settings,
    )
    assert fixed["simulation_run"]["runtime"]["status"] == "passed"
    assert fixed["status"] == "ok"
    assert fixed["issues"] == []



@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_holdout_clean_cpu_project_has_no_code_false_positives(windows_tmp: Path) -> None:
    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    from app.vivado.report import analyze_vivado_project

    empty_log = windows_tmp / "empty-vivado.log"
    empty_log.write_text("INFO: no tool errors in this clean holdout run.\n", encoding="utf-8")
    report = analyze_vivado_project(
        str(REAL_XPR),
        str(empty_log),
        run_tool=True,
        run_simulation=True,
        run_simulation_runtime=True,
        settings=settings,
    )
    assert report["simulation_run"]["status"] == "passed"
    assert report["simulation_run"]["runtime"]["status"] == "passed"
    assert report["simulation_run"]["runtime"]["xsim_ran"] is True
    assert report["status"] == "ok"
    assert report["structure"]["status"] == "verified"
    assert report["issues"] == []


@pytest.mark.skipif(not REAL_XPR.exists(), reason="real CPU Vivado project is unavailable")
def test_holdout_mutated_cpu_tb_port_error_recovers(windows_tmp: Path) -> None:
    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    from app.vivado.report import analyze_vivado_project

    project_source = Path(REAL_XPR).parent.parent
    project_root = windows_tmp / "cpu_holdout"
    shutil.copytree(project_source, project_root)
    xpr = project_root / "vivado_project" / Path(REAL_XPR).name
    tb = project_root / "sim" / "tb_perf_mul16_noopt_compare.v"
    text = tb.read_text(encoding="utf-8")
    broken = text.replace(".clk(clk), .rst(rst),", ".clock(clk), .rst(rst),", 1)
    assert broken != text
    tb.write_text(broken, encoding="utf-8")
    empty_log = windows_tmp / "empty-holdout.log"
    empty_log.write_text("INFO: no tool errors in this holdout run.\n", encoding="utf-8")

    report = analyze_vivado_project(
        str(xpr),
        str(empty_log),
        run_tool=True,
        run_simulation=True,
        settings=settings,
    )
    assert report["simulation_run"]["status"] == "failed"
    issue = next(item for item in report["issues"] if item.get("code") == "VRFC 10-3180")
    assert issue["line"] > 0
    assert issue["file"].endswith("tb_perf_mul16_noopt_compare.v")
    assert report["structure"]["status"] == "blocked"

    tb.write_text(text, encoding="utf-8")
    fixed = analyze_vivado_project(
        str(xpr),
        str(empty_log),
        run_tool=True,
        run_simulation=True,
        settings=settings,
    )
    assert fixed["simulation_run"]["status"] == "passed"
    assert fixed["status"] == "ok"


def test_implementation_summary_is_composed_from_localized_components() -> None:
    from app.vivado.implementation import compose_implementation_summary

    run = {
        "synth_status": "synth_design Complete!",
        "impl_status": "write_bitstream Complete!",
        "write_bitstream_complete": True,
        "drc": {"summary": "report_drc: Checks found 0, 0 violated rule classes."},
        "timing": {"summary": "WNS=7.9ns; timing met."},
        "methodology": {"summary": "report_methodology: Checks found 0, 0 violated rule classes."},
        "check_timing": {"summary": "check_timing: no checks with count > 0."},
    }
    summary = compose_implementation_summary(run, "en")
    assert "Synthesis: synth_design Complete!" in summary
    assert "Implementation: write_bitstream Complete!" in summary
    assert "report_drc: Checks found 0" in summary
    assert "timing met" in summary
    assert not re.search(r"[\u4e00-\u9fff]", summary)


@pytest.mark.skipif(not (EXAMPLE_STUDENT_TB / "vivado_project" / "counter_tb.xpr").is_file(), reason="student implementation example is unavailable")
def test_real_synthesis_implementation_sample_passes_without_modifying_source() -> None:
    from app.vivado.implementation import run_vivado_implementation

    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    project_root = EXAMPLE_STUDENT_TB
    before = {
        str(path.relative_to(project_root)): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in project_root.rglob("*")
        if path.is_file()
    }
    project = parse_xpr(project_root / "vivado_project" / "counter_tb.xpr")
    result, issues = run_vivado_implementation(project, settings)
    after = {
        str(path.relative_to(project_root)): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in project_root.rglob("*")
        if path.is_file()
    }
    assert before == after
    assert result["status"] == "passed"
    assert result["write_bitstream_complete"] is True
    assert result["reports_ok"] is True
    assert result["drc"]["checks_found"] == 0
    assert result["timing"]["found"] is True
    assert result["timing"]["met"] is True
    assert result["methodology"]["checks_found"] >= 0
    assert result["copy_cleaned"] is True
    assert not Path(result["project_copy"]).exists()
    assert not any(issue.get("blocking") for issue in issues)


@pytest.mark.skipif(not (EXAMPLE_STUDENT_TB / "vivado_project" / "counter_tb.xpr").is_file(), reason="student implementation example is unavailable")
def test_real_drc_timing_failure_holdout_recovers(windows_tmp: Path) -> None:
    from app.vivado.implementation import run_vivado_implementation

    settings = _vivado_settings()
    if settings is None:
        pytest.skip("Vivado is unavailable")
    project_root = windows_tmp / "failure_project"
    shutil.copytree(EXAMPLE_STUDENT_TB, project_root)
    xdc = project_root / "board" / "counter.xdc"
    good_xdc = xdc.read_text(encoding="utf-8")
    bad_xdc = good_xdc.replace("create_clock -period 10.000", "create_clock -period 1.500")
    bad_xdc = "\n".join(line for line in bad_xdc.splitlines() if "PACKAGE_PIN" not in line) + "\n"
    xdc.write_text(bad_xdc, encoding="utf-8")
    before_sample = {
        str(path.relative_to(EXAMPLE_STUDENT_TB)): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in EXAMPLE_STUDENT_TB.rglob("*")
        if path.is_file()
    }

    project = parse_xpr(project_root / "vivado_project" / "counter_tb.xpr")
    result, issues = run_vivado_implementation(project, settings)
    codes = {issue.get("code") for issue in issues}
    assert result["status"] == "failed"
    assert result["write_bitstream_complete"] is False
    assert result["reports_ok"] is False
    assert result["drc"]["generated"] is False
    assert result["timing"]["generated"] is False
    assert result["impl_status"] == "write_bitstream failed"
    assert "DRC NSTD-1" in codes
    assert "DRC UCIO-1" in codes
    assert "Timing 38-282" in codes
    assert any(issue.get("blocking") for issue in issues)

    xdc.write_text(good_xdc, encoding="utf-8")
    fixed_project = parse_xpr(project_root / "vivado_project" / "counter_tb.xpr")
    fixed, fixed_issues = run_vivado_implementation(fixed_project, settings)
    assert fixed["status"] == "passed"
    assert fixed["write_bitstream_complete"] is True
    assert fixed["reports_ok"] is True
    assert fixed["drc"]["checks_found"] == 0
    assert fixed["timing"]["met"] is True
    assert not any(issue.get("blocking") for issue in fixed_issues)
    after_sample = {
        str(path.relative_to(EXAMPLE_STUDENT_TB)): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in EXAMPLE_STUDENT_TB.rglob("*")
        if path.is_file()
    }
    assert before_sample == after_sample


def test_generic_syntax_card_mentions_keyword_typos() -> None:
    from app.vivado.plain import ISSUE_PLAIN

    card = ISSUE_PLAIN["vivado.tool.vrfc-10-4982"]
    assert "关键字拼写" in card["title"]
    assert "alway" in card["what"]
    assert any("always" in step for step in card["steps"])
    assert "不能确定唯一原因" in card["why"]


def test_issue_source_button_is_visibly_labelled_and_styled() -> None:
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "app" / "static" / "app.css").read_text(encoding="utf-8")
    assert "issue-location-prominent" in js
    assert "查看源码" in js
    assert "issue-location-prominent" in css
    assert "background: var(--accent-soft)" in css
    assert "background: var(--accent)" in css


def test_undeclared_card_names_the_symbol_and_a_nearby_declaration(tmp_path: Path) -> None:
    from app.vivado.plain import plain_issue

    source = tmp_path / "led_counter.v"
    source.write_text(
        "module led_counter(input wire tick, output reg [7:0] led);\n"
        "    always @(posedge tick) begin\n"
        "        if (ticky) led <= led;\n"
        "    end\n"
        "endmodule\n",
        encoding="utf-8",
    )
    card = plain_issue(
        {
            "rule_id": "vivado.tool.vrfc-10-2989",
            "code": "VRFC 10-2989",
            "message": "'ticky' is not declared",
            "file_path": str(source),
            "file": "rtl/led_counter.v",
            "line": 3,
        }
    )
    assert "ticky" in card["title"]
    assert "'ticky' is not declared" in card["what"]
    assert "tick" in card["what"]
    assert any("tick" in step and "ticky" in step for step in card["steps"])


def test_cascade_root_chips_focus_error_card_from_main_and_source_preview() -> None:
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert js.count('closest("[data-vivado-root-target]")') >= 2
    assert '$("#vivado-source-preview")?.addEventListener("click"' in js
    assert "focusVivadoCompileIssue(" in js
    assert "hideVivadoSourcePreview()" in js


def test_undeclared_card_english_localizes_combined_dynamic_description(tmp_path: Path) -> None:
    from app.offline_i18n import localize_offline
    from app.ui_language import ui_language
    from app.vivado.plain import plain_issue

    source = tmp_path / "led_counter.v"
    source.write_text(
        "module led_counter(input wire tick, output reg [7:0] led);\n"
        "    always @(posedge tick) if (ticky) led <= led;\n"
        "endmodule\n",
        encoding="utf-8",
    )
    card = plain_issue(
        {
            "rule_id": "vivado.tool.vrfc-10-2989",
            "code": "VRFC 10-2989",
            "message": "'ticky' is not declared",
            "file_path": str(source),
            "file": "rtl/led_counter.v",
            "line": 2,
        }
    )
    token = ui_language.set("en")
    try:
        localized = localize_offline({"issues": [{"plain": card}]})["issues"][0]["plain"]
    finally:
        ui_language.reset(token)
    assert localized["what"].startswith("Vivado says: 'ticky' is not declared.")
    assert "similar declared name tick" in localized["what"]
    for field in ("title", "what", "why", "before", "ignore", "after"):
        assert not re.search(r"[\u4e00-\u9fff]", localized[field]), field
    assert all(not re.search(r"[\u4e00-\u9fff]", step) for step in localized["steps"])
