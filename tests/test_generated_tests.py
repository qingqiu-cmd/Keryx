from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app.offline_templates import TASK_INFO, TEMPLATES
from app.testgen import generate_tests_offline


@pytest.mark.parametrize("task", sorted(TEMPLATES))
def test_generated_python_tests_pass(task: str, tmp_path: Path) -> None:
    code = TEMPLATES[task]["python"]
    generated = generate_tests_offline(code, "python", TASK_INFO[task]["title"])
    (tmp_path / "solution.py").write_text(code, encoding="utf-8")
    (tmp_path / "test_solution.py").write_text(
        generated["test_code"], encoding="utf-8"
    )

    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "test_solution.py"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
