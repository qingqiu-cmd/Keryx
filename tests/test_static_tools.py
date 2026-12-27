from __future__ import annotations

from app.llm import LLMError
from app.static_tools import (
    parse_compiler_output,
    parse_ruff_json,
    parse_tsc_output,
    run_static_tools,
    tool_status,
)


def test_ruff_json_maps_to_review_issue() -> None:
    issues = parse_ruff_json(
        '[{"code":"F401","message":"`os` imported but unused","location":{"row":3,"column":8},"fix":{"message":"Remove unused import"}}]'
    )
    assert len(issues) == 1
    assert issues[0]["source"] == "ruff"
    assert issues[0]["line"] == 3
    assert issues[0]["title"].startswith("ruff F401")
    assert issues[0]["severity"] == "low"


def test_deterministic_tools_do_not_execute_code() -> None:
    status = tool_status()
    if status["node"]:
        issues = run_static_tools("function broken( {", "javascript")
        assert issues and issues[0]["source"] == "node"
        assert issues[0]["category"] == "syntax"
        # A top-level side effect must not have run; the snippet only has a syntax error.
        assert "SyntaxError" in issues[0]["message"]


def test_review_merges_ruff_issues(monkeypatch) -> None:
    from app.main import service

    monkeypatch.setattr(type(service.settings), "active_provider", property(lambda self: "llm"))

    def fail(*args, **kwargs):
        raise LLMError("offline test")

    monkeypatch.setattr(service, "_llm_json", fail)
    data, _meta = service.review("import os\n\ndef f():\n    return 1\n", "python")
    if tool_status()["ruff"]:
        assert any(issue.get("source") == "ruff" for issue in data["issues"])


def test_ruff_severity_calibration() -> None:
    import json

    codes = ["F401", "F841", "F632", "F821", "B006", "S110", "S105", "BLE001"]
    payload = json.dumps(
        [{"code": code, "message": "test", "location": {"row": 1}} for code in codes]
    )
    by_code = {
        item["title"].split(":")[0].replace("ruff ", ""): item["severity"]
        for item in parse_ruff_json(payload)
    }
    assert by_code["F401"] == "low"
    assert by_code["F841"] == "low"
    assert by_code["F632"] == "medium"
    assert by_code["F821"] == "high"
    assert by_code["B006"] == "medium"
    assert by_code["S110"] == "medium"
    assert by_code["S105"] == "high"
    assert by_code["BLE001"] == "low"


def test_tool_status_exposes_optional_compilers_and_type_checkers() -> None:
    status = tool_status()
    assert {"ruff", "node", "tsc", "gpp", "javac", "java", "mypy"} <= set(status)
    assert all(isinstance(value, bool) for value in status.values())


def test_parse_tsc_output_maps_type_error_and_skips_missing_module() -> None:
    raw = "\n".join(
        [
            "snippet.ts(1,7): error TS2322: Type 'number' is not assignable to type 'string'.",
            "snippet.ts(2,1): error TS2307: Cannot find module 'missing'.",
            "snippet.ts(3,1): warning TS7006: Parameter 'x' implicitly has an 'any' type.",
        ]
    )
    issues = parse_tsc_output(raw)
    assert [item["source"] for item in issues] == ["tsc", "tsc"]
    assert issues[0]["severity"] == "high"
    assert issues[0]["category"] == "type"
    assert issues[0]["line"] == 1
    assert "TS2322" in issues[0]["title"]
    assert issues[1]["severity"] == "low"


def test_parse_compiler_output_maps_errors_warnings_and_skips_notes() -> None:
    raw = "\n".join(
        [
            "snippet.cpp:2:5: error: invalid conversion from 'const char*' to 'int'",
            "snippet.cpp:3:1: warning: unused variable 'x'",
            "snippet.cpp:4:1: note: declared here",
            "snippet.java:2: error: incompatible types",
            "snippet.java:3:1: fatal error: missing header",
        ]
    )
    issues = parse_compiler_output(raw, "g++")
    assert [item["severity"] for item in issues] == ["high", "low", "high", "high"]
    assert all(item["source"] == "g++" for item in issues)
    assert issues[0]["line"] == 2


def test_typecheckers_report_real_type_errors_when_available() -> None:
    status = tool_status()
    if status["tsc"]:
        issues = run_static_tools("const value: string = 1;\n", "typescript")
        assert any(
            item["source"] == "tsc" and "TS2322" in item["title"] for item in issues
        )
    if status["gpp"]:
        issues = run_static_tools('int f() { return "not-int"; }\n', "cpp")
        assert any(item["source"] == "g++" for item in issues)
    if status["javac"]:
        issues = run_static_tools(
            'class Snippet { int f() { return "not-int"; } }\n', "java"
        )
        assert any(item["source"] == "javac" for item in issues)
    if status["mypy"]:
        issues = run_static_tools(
            "def f(value: int) -> str:\n    return value\n", "python"
        )
        assert any(item["source"] == "mypy" for item in issues)


def test_compilers_do_not_execute_top_level_code(tmp_path) -> None:
    status = tool_status()
    if status["gpp"]:
        marker = tmp_path / "must-not-exist.txt"
        code = (
            "#include <fstream>\n"
            "int main() {\n"
            f'    std::ofstream("{marker.as_posix()}") << "ran";\n'
            "    return 0;\n"
            "}\n"
        )
        run_static_tools(code, "cpp")
        assert not marker.exists()
    if status["tsc"]:
        marker = tmp_path / "must-not-exist-ts.txt"
        code = (
            'import * as fs from "fs";\n'
            + f'fs.writeFileSync("{marker.as_posix()}", "ran");\n'
            + "const value: string = 1;\n"
        )
        run_static_tools(code, "typescript")
        assert not marker.exists()
    if status["javac"]:
        marker = tmp_path / "must-not-exist-java.txt"
        code = (
            "import java.nio.file.*;\n"
            "class Snippet {\n"
            "  static {\n"
            "    try {\n"
            f'      Files.writeString(Path.of("{marker.as_posix()}"), "ran");\n'
            "    } catch (Exception ignored) {}\n"
            "  }\n"
            "  public static void main(String[] args) {}\n"
            "}\n"
        )
        run_static_tools(code, "java")
        assert not marker.exists()
    if status["mypy"]:
        marker = tmp_path / "must-not-exist-py.txt"
        code = (
            "from pathlib import Path\n"
            f'Path("{marker.as_posix()}").write_text("ran")\n'
            "def f(value: int) -> str:\n"
            "    return value\n"
        )
        run_static_tools(code, "python")
        assert not marker.exists()


def test_java_and_mypy_are_skipped_without_tools(monkeypatch) -> None:
    import app.static_tools as static_tools

    monkeypatch.setattr(static_tools, "_mypy_path", lambda: None)
    monkeypatch.setattr(static_tools, "_javac_path", lambda: None)
    monkeypatch.setattr(static_tools.shutil, "which", lambda name: None)
    assert static_tools._run_mypy("def f(x: int) -> str:\n    return x\n") == []
    assert static_tools._run_javac("class A { int f() { return 1; } }\n") == []


def test_python_typecheck_only_runs_when_annotations_exist(monkeypatch) -> None:
    import app.static_tools as static_tools

    calls = []
    monkeypatch.setattr(static_tools, "_run_ruff", lambda code: [])
    monkeypatch.setattr(
        static_tools, "_run_mypy", lambda code: calls.append(code) or []
    )
    static_tools.run_static_tools("def f(value):\n    return value\n", "python")
    assert calls == []
    static_tools.run_static_tools(
        "def f(value: int) -> str:\n    return value\n", "python"
    )
    assert len(calls) == 1
