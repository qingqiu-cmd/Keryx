"""Tests for the review A/B harness itself (no real model calls)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module():
    spec = importlib.util.spec_from_file_location(
        "keryx_review_ab", ROOT / "scripts" / "review_ab.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_review_ab_cases_cover_ten_distinct_defects() -> None:
    module = load_module()
    cases = module.load_cases(module.DEFAULT_CASES)
    assert len(cases) == 10
    assert len({case["id"] for case in cases}) == 10
    assert {case["language"] for case in cases} == {"python", "javascript", "cpp"}
    assert all(case["expected"] for case in cases)


def test_review_ab_scoring_matches_case_insensitive_keywords() -> None:
    module = load_module()
    issues = [
        {
            "title": "Mutable default argument",
            "message": "默认参数会在调用之间共享。",
            "suggestion": "使用 None 作为默认值。",
        }
    ]
    text = module.issue_text(issues)
    assert module.matches(text, ["shared", "共享"])
    assert not module.matches(text, ["use-after-free"])


def test_review_ab_aggregate_reports_rates_tokens_and_cost() -> None:
    module = load_module()
    results = [
        {
            "id": "a",
            "hit_all": True,
            "hit_llm": True,
            "provider": "llm",
            "fallback_used": False,
            "elapsed_ms": 100,
            "prompt_tokens": 1000,
            "completion_tokens": 500,
            "attempts": [],
        },
        {
            "id": "b",
            "hit_all": False,
            "hit_llm": False,
            "provider": "offline",
            "fallback_used": True,
            "elapsed_ms": 300,
            "prompt_tokens": 2000,
            "completion_tokens": 0,
            "attempts": [{"kind": "timeout"}],
        },
    ]

    agg = module.aggregate(results, 1.0, 2.0)

    assert agg["cases"] == 2
    assert agg["hit_all_rate"] == 0.5
    assert agg["hit_llm_rate"] == 0.5
    assert agg["final_json_ok_rate"] == 0.5
    assert agg["fallback_rate"] == 0.5
    assert agg["prompt_tokens"] == 3000
    assert agg["completion_tokens"] == 500
    assert agg["estimated_cost"] == 0.004
    assert agg["attempt_failure_kinds"] == {"timeout": 1}


def test_review_ab_price_map_charges_only_cloud_attempts() -> None:
    module = load_module()
    results = [
        {
            "id": "a",
            "hit_all": True,
            "hit_llm": True,
            "provider": "llm",
            "fallback_used": True,
            "elapsed_ms": 100,
            "prompt_tokens": 1001000,
            "completion_tokens": 501000,
            "attempts": [
                {"provider": "ollama", "prompt_tokens": 1000, "completion_tokens": 1000},
                {
                    "provider": "deepseek",
                    "prompt_tokens": 1_000_000,
                    "completion_tokens": 500_000,
                },
            ],
        }
    ]

    agg = module.aggregate(
        results,
        None,
        None,
        {
            "ollama": {"input": 0, "output": 0},
            "deepseek": {"input": 1.0, "output": 2.0},
        },
    )

    assert agg["estimated_cost"] == 2.0


def test_review_ab_dry_run_does_not_call_models(capsys) -> None:
    module = load_module()
    code = module.main(
        [
            "--a",
            '{"provider":"deepseek","model":"deepseek-reasoner"}',
            "--dry-run",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "样例：10 个，共 20 次 review 调用" in output
    assert "dry-run" in output
