"""Compile/run the verified offline templates.

These tests are skipped when a language toolchain is not installed. The
demo itself does not require any compiler; these tests just keep
the bundled examples honest.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.offline_templates import TEMPLATES

JAVA_CLASS_NAMES = {
    "binary_search": "BinarySearch",
    "quick_sort": "QuickSort",
    "fibonacci": "Fibonacci",
    "palindrome": "Palindrome",
    "two_sum": "TwoSum",
    "lru_cache": "LRUCache",
}


def _run(command: list[str], cwd: Path, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


@pytest.mark.parametrize("task", sorted(TEMPLATES))
def test_python_template_runs(task: str, tmp_path: Path) -> None:
    source = tmp_path / f"{task}.py"
    source.write_text(TEMPLATES[task]["python"], encoding="utf-8")
    result = _run([sys.executable, str(source)], tmp_path)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("task", sorted(TEMPLATES))
def test_javascript_template_runs(task: str, tmp_path: Path) -> None:
    if shutil.which("node") is None:
        pytest.skip("Node.js is not installed")
    source = tmp_path / f"{task}.js"
    source.write_text(TEMPLATES[task]["javascript"], encoding="utf-8")
    check = _run(["node", "--check", str(source)], tmp_path)
    assert check.returncode == 0, check.stderr
    result = _run(["node", str(source)], tmp_path)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("task", sorted(TEMPLATES))
def test_cpp_template_compiles_and_runs(task: str, tmp_path: Path) -> None:
    if shutil.which("g++") is None:
        pytest.skip("g++ is not installed")
    source = tmp_path / f"{task}.cpp"
    binary = tmp_path / f"{task}.out"
    source.write_text(TEMPLATES[task]["cpp"], encoding="utf-8")
    compile_result = _run(
        ["g++", "-std=c++17", "-Wall", "-Wextra", str(source), "-o", str(binary)],
        tmp_path,
        timeout=60,
    )
    assert compile_result.returncode == 0, compile_result.stderr
    run_result = _run([str(binary)], tmp_path)
    assert run_result.returncode == 0, run_result.stderr


@pytest.mark.parametrize("task", sorted(TEMPLATES))
def test_java_template_compiles_and_runs(task: str, tmp_path: Path) -> None:
    from app.static_tools import java_path, javac_path

    javac = javac_path()
    java = java_path()
    if not javac or not java:
        pytest.skip("JDK 17+ is not installed")
    class_name = JAVA_CLASS_NAMES[task]
    source = tmp_path / f"{class_name}.java"
    source.write_text(TEMPLATES[task]["java"], encoding="utf-8")
    compile_result = _run([javac, str(source)], tmp_path, timeout=60)
    assert compile_result.returncode == 0, compile_result.stderr
    run_result = _run([java, "-cp", str(tmp_path), class_name], tmp_path)
    assert run_result.returncode == 0, run_result.stderr
