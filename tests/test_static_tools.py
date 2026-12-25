from __future__ import annotations

from app.llm import LLMError
from app.static_tools import parse_ruff_json, run_static_tools, tool_status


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
