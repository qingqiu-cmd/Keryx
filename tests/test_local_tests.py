from __future__ import annotations

from pathlib import Path

import pytest

from app.cli import main
from app.local_tests import (
    LocalTestError,
    junit_jar,
    jest_path,
    local_tool_status,
    run_generated_tests,
)
from app.offline_templates import TEMPLATES
from app.testgen import generate_tests_offline


PY_SOLUTION = "def add(a, b):\n    return a + b\n"
PY_TEST = "from solution import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"
JS_SOLUTION = "module.exports = { add(a, b) { return a + b; } };\n"
JS_TEST = 'const { add } = require("./solution");\ntest("adds", () => { expect(add(1, 2)).toBe(3); });\n'
JAVA_SOLUTION = (
    "public class BinarySearch { public static int add(int a, int b) { return a + b; } }\n"
)
JAVA_TEST = (
    "import org.junit.jupiter.api.Test;\n"
    "import static org.junit.jupiter.api.Assertions.assertEquals;\n"
    "class BinarySearchTest { @Test void adds() { assertEquals(3, BinarySearch.add(1, 2)); } }\n"
)
CPP_SOLUTION = "int add(int a, int b) { return a + b; }\n"
CPP_TEST = (
    '#include "solution.cpp"\n'
    "#include <cassert>\n"
    "int main() { assert(add(1, 2) == 3); return 0; }\n"
)


def test_local_runner_requires_confirmation() -> None:
    with pytest.raises(LocalTestError):
        run_generated_tests(PY_SOLUTION, PY_TEST, "python", confirm=False)


def test_local_tool_status_has_expected_keys() -> None:
    status = local_tool_status()
    assert {"python", "pytest", "node", "jest", "javac", "java", "junit", "gpp"} <= set(status)
    assert all(isinstance(value, bool) for value in status.values())


def test_python_generated_test_runs_and_passes() -> None:
    result = run_generated_tests(PY_SOLUTION, PY_TEST, "python", confirm=True, timeout=30)
    assert result["status"] == "passed", result
    assert result["exit_code"] == 0
    assert result["framework"] == "pytest"


def test_python_generated_test_reports_failure() -> None:
    test = PY_TEST.replace("== 3", "== 4")
    result = run_generated_tests(PY_SOLUTION, test, "python", confirm=True, timeout=30)
    assert result["status"] == "failed"
    assert result["exit_code"] != 0
    assert "assert" in (result["stdout"] + result["stderr"])


def test_timeout_is_reported() -> None:
    test = "import time\n\ndef test_slow():\n    time.sleep(5)\n"
    result = run_generated_tests(PY_SOLUTION, test, "python", confirm=True, timeout=1)
    assert result["status"] == "timeout"


def test_javascript_generated_test_runs() -> None:
    if not local_tool_status()["node"] or not jest_path():
        pytest.skip("Node/Jest is not installed")
    result = run_generated_tests(JS_SOLUTION, JS_TEST, "javascript", confirm=True, timeout=60)
    assert result["status"] == "passed", result
    assert result["framework"] == "Jest"


def test_java_generated_test_runs() -> None:
    status = local_tool_status()
    if not (status["javac"] and status["java"] and status["junit"] and junit_jar()):
        pytest.skip("JDK/JUnit is not installed")
    result = run_generated_tests(JAVA_SOLUTION, JAVA_TEST, "java", confirm=True, timeout=60)
    assert result["status"] == "passed", result
    assert result["framework"] == "JUnit 5"


def test_cpp_generated_test_runs() -> None:
    if not local_tool_status()["gpp"]:
        pytest.skip("g++ is not installed")
    result = run_generated_tests(CPP_SOLUTION, CPP_TEST, "cpp", confirm=True, timeout=30)
    assert result["status"] == "passed", result
    assert result["framework"].startswith("C++")


def test_cli_run_tests_requires_confirmation(tmp_path, monkeypatch, capsys) -> None:
    solution = tmp_path / "solution.py"
    test = tmp_path / "test_solution.py"
    solution.write_text(PY_SOLUTION, encoding="utf-8")
    test.write_text(PY_TEST, encoding="utf-8")
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    code = main(
        ["run-tests", "--solution", str(solution), "--test", str(test), "--json"]
    )
    captured = capsys.readouterr()
    assert code == 2
    assert "--confirm" in captured.err


def test_cli_run_tests_runs_and_keeps_source_unchanged(tmp_path, capsys) -> None:
    solution = tmp_path / "solution.py"
    test = tmp_path / "test_solution.py"
    solution.write_text(PY_SOLUTION, encoding="utf-8")
    test.write_text(PY_TEST, encoding="utf-8")
    code = main(
        [
            "run-tests",
            "--solution",
            str(solution),
            "--test",
            str(test),
            "--confirm",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert '"status": "passed"' in captured.out
    assert solution.read_text(encoding="utf-8") == PY_SOLUTION
    assert test.read_text(encoding="utf-8") == PY_TEST
    assert not (tmp_path / "test_generated.py").exists()


def test_server_modules_do_not_import_local_test_executor() -> None:
    root = Path(__file__).resolve().parents[1] / "app"
    for name in ("main.py", "service.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert "local_tests" not in text
        assert "run_generated_tests" not in text


@pytest.mark.parametrize("language", ["python", "javascript", "java", "cpp"])
def test_generated_template_tests_run(language: str) -> None:
    status = local_tool_status()
    needed = {
        "python": status["pytest"],
        "javascript": status["node"] and status["jest"],
        "java": status["javac"] and status["java"] and status["junit"],
        "cpp": status["gpp"],
    }
    if not needed[language]:
        pytest.skip(f"required local test tool for {language} is not installed")
    solution = TEMPLATES["binary_search"][language]
    generated = generate_tests_offline(solution, language, "binary_search")
    assert generated["from_template"] is True
    result = run_generated_tests(
        solution,
        generated["test_code"],
        language,
        framework=generated["framework"],
        confirm=True,
        timeout=60,
    )
    assert result["status"] == "passed", result
