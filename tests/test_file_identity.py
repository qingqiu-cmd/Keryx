from __future__ import annotations

from pathlib import Path

from app.file_identity import detect_mismatch, evaluate
from app.workspace_analysis import analyze_workspace

ROOT = Path(__file__).resolve().parents[1]


def test_readme_is_treated_as_markdown_not_xdc() -> None:
    content = (ROOT / "README.md").read_text(encoding="utf-8")
    result = evaluate("README.md", content, "markdown")
    assert result["detected_language"] == "markdown"
    assert result["mismatch"] is False
    assert result["language_id_matches"] is True


def test_javascript_with_python_example_is_not_verilog() -> None:
    content = (
        "const demo = `\n"
        "def add(a, b):\n"
        "  return a + b\n"
        "`;\n"
        "export default demo;\n"
    )
    result = detect_mismatch("demo.js", content)
    assert result["detected_language"] == "javascript"
    assert result["mismatch"] is False


def test_plain_text_container_is_not_flagged() -> None:
    result = detect_mismatch("requirements.txt", "# runtime\nfastapi>=0.115\nuvicorn>=0.30\n")
    assert result["detected_language"] == "text"
    assert result["mismatch"] is False
    assert evaluate("requirements.txt", "notes\n", "plaintext")["language_id_matches"] is True


def test_file_identity_does_not_flag_markdown_that_quotes_xdc() -> None:
    content = (
        "# Keryx 约束说明\n\n"
        "下面的 XDC 片段只是文档示例：\n\n"
        "```tcl\n"
        "set_property -dict {PACKAGE_PIN F6 IOSTANDARD LVCMOS33} [get_ports led0]\n"
        "create_clock -period 10.000 [get_ports clk]\n"
        "```\n"
    )
    result = evaluate("README.md", content, "markdown")
    assert result["detected_language"] == "markdown"
    assert result["mismatch"] is False


def test_file_identity_trusts_python_that_contains_constraint_keywords() -> None:
    content = (
        'CONSTRAINT_PATTERNS = "set_property create_clock set_false_path"\n\n'
        "def patterns():\n"
        "    return CONSTRAINT_PATTERNS\n"
    )
    result = detect_mismatch("patterns.py", content)
    assert result["detected_language"] == "python"
    assert result["mismatch"] is False


def test_file_identity_trusts_typescript_with_html_string() -> None:
    content = (
        'const page = "<html><body>hello</body></html>";\n'
        "export default page;\n"
    )
    result = detect_mismatch("page.ts", content)
    assert result["detected_language"] == "typescript"
    assert result["mismatch"] is False


def test_workspace_does_not_flag_markdown_that_quotes_code() -> None:
    result = analyze_workspace(
        [
            {
                "path": "README.md",
                "content": "# Demo\n\n```tcl\ncreate_clock -period 10.000 [get_ports clk]\n```\n",
                "language": "auto",
            }
        ]
    )
    assert not [issue for issue in result["issues"] if issue["rule_id"] == "file.format-mismatch"]


def test_file_identity_endpoint_flags_html_saved_as_json(client) -> None:
    content = "<!DOCTYPE html><html><body>cat</body></html>"
    response = client.post(
        "/api/file/identity",
        json={"path": "cat.json", "content": content, "language_id": "json"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["extension_language"] == "json"
    assert data["detected_language"] == "html"
    assert data["mismatch"] is True
    assert data["active_mismatch"] is True
    assert data["suggested_extension"] == ".html"
    assert data["suggested_language_id"] == "html"


def test_file_identity_accepts_manual_language_override(client) -> None:
    content = "<!DOCTYPE html><html><body>cat</body></html>"
    response = client.post(
        "/api/file/identity",
        json={"path": "cat.json", "content": content, "language_id": "html"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["mismatch"] is True
    assert data["language_id_matches"] is True
    assert data["active_mismatch"] is False


def test_workspace_analysis_adds_format_root_cause() -> None:
    result = analyze_workspace(
        [
            {"path": "cat.json", "content": "<!DOCTYPE html><html><body>cat</body></html>", "language": "auto"},
        ]
    )
    issues = [issue for issue in result["issues"] if issue["rule_id"] == "file.format-mismatch"]
    assert issues
    assert issues[0]["scope"] == "project"
    assert result["root_causes"]
    assert result["root_causes"][0]["rule_id"] == "file.format-mismatch"


def test_workspace_does_not_flag_html_string_inside_json() -> None:
    result = analyze_workspace(
        [
            {
                "path": "valid.json",
                "content": '{"html": "<!DOCTYPE html><html><body>cat</body></html>"}',
                "language": "auto",
            },
        ]
    )
    assert not [issue for issue in result["issues"] if issue["rule_id"] == "file.format-mismatch"]
