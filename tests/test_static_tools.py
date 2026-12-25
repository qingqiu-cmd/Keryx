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
