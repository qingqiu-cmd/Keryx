"""Tests for the diagnose A/B harness (no real model calls)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module():
    spec = importlib.util.spec_from_file_location(
        "keryx_diagnose_ab", ROOT / "scripts" / "diagnose_ab.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_diagnose_ab_cases_cover_club_manager_and_tracebacks() -> None:
    module = load_module()
    cases = module.load_cases(module.DEFAULT_CASES)
    assert len(cases) == 10
    assert len({case["id"] for case in cases}) == 10
    sources = {case.get("source") for case in cases}
    assert sources == {"club_manager", "traceback_locate"}
    assert all(case["expected"] for case in cases)


def test_diagnose_ab_resolves_real_club_manager_code() -> None:
    module = load_module()
    cases = {case["id"]: case for case in module.load_cases(module.DEFAULT_CASES)}
    code = module.resolve_code(cases["club-attendance-zero-capacity"])
    assert "def attendance_rate" in code
    assert "capacity" in code
    assert "events.json" in code


def test_diagnose_ab_dry_run_does_not_call_models(capsys) -> None:
    module = load_module()
    code = module.main(
        [
            "--a",
            '{"provider":"deepseek","model":"deepseek-v4-pro"}',
            "--dry-run",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "样例：10 个，共 20 次 diagnose 调用" in output
    assert "dry-run" in output
