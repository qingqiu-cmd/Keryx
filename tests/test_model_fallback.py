"""Tests for task-level professional model routes and their fallback chain."""

from __future__ import annotations

import json

import pytest

from app.config import Settings
from app.db import HistoryStore
from app.llm import LLMClient, LLMError, ChatResult
from app.service import KeryxService

REVIEW_JSON = json.dumps(
    {
        "summary": "未发现严重问题。",
        "extra_issues": [],
        "optimizations": [],
        "refactor_note": "",
    },
    ensure_ascii=False,
)

DIAGNOSE_JSON = json.dumps(
    {
        "summary": "变量 total 在输出前还没有赋值。",
        "likely_causes": [
            {
                "cause": "变量未初始化",
                "confidence": 0.93,
                "explanation": "代码直接读取了 total。",
            }
        ],
        "error_path": [
            {
                "title": "解释器执行到 print(total)",
                "detail": "当前作用域没有 total。",
                "evidence": "第 1 行 print(total)",
            }
        ],
        "fixes": ["在读取前先写 total = 0。"],
        "beginner_tip": "变量必须先赋值再使用。",
        "verification": ["重新运行，确认 NameError 消失。"],
        "checklist": ["检查拼写。"],
    },
    ensure_ascii=False,
)


class ScriptedLLM:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if not self.script:
            raise AssertionError("unexpected extra model call")
        action = self.script.pop(0)
        if isinstance(action, Exception):
            raise action
        return ChatResult(content=action, model=str(kwargs.get("model") or "fake"))


def make_service(tmp_path, routes, script):
    settings = Settings(
        provider_requested="llm",
        llm_api_key="deepseek-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="deepseek-chat",
        llm_routes=routes,
        database_path=tmp_path / "history.db",
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    service.llm = ScriptedLLM(script)
    return service


REVIEW_ROUTE = {
    "review": {
        "provider": "deepseek",
        "model": "deepseek-reasoner",
        "fallbacks": [{"provider": "deepseek", "model": "deepseek-chat"}],
    }
}


def test_review_falls_back_on_timeout_and_records_attempts(tmp_path) -> None:
    service = make_service(
        tmp_path,
        REVIEW_ROUTE,
        [LLMError("模型请求超时。", kind="timeout"), REVIEW_JSON],
    )

    data, meta = service.review("def add(a, b):\n    return a + b\n", "python")

    assert len(service.llm.calls) == 2
    assert service.llm.calls[0]["model"] == "deepseek-reasoner"
    assert service.llm.calls[1]["model"] == "deepseek-chat"
    # The professional model and the fallback share one system_base() prompt.
    assert service.llm.calls[0]["system"] == service.llm.calls[1]["system"]
    assert "Python 官方中文教程" in service.llm.calls[0]["system"]
    assert meta["provider"] == "llm"
    assert meta["model"] == "deepseek-chat"
    assert meta["provider_id"] == "deepseek"
    assert meta["fallback"] is False
    assert meta["fallback_used"] is True
    assert [item["ok"] for item in meta["attempts"]] == [False, True]
    assert meta["attempts"][0]["kind"] == "timeout"
    assert any("调用失败" in warning for warning in meta["warnings"])
    assert data["summary"] == "未发现严重问题。"


def test_review_falls_back_on_schema_validation_failure(tmp_path) -> None:
    service = make_service(
        tmp_path,
        REVIEW_ROUTE,
        ['{"extra_issues": []}', REVIEW_JSON],
    )

    _data, meta = service.review("def f():\n    return 1\n", "python")

    assert len(service.llm.calls) == 2
    assert meta["fallback_used"] is True
    assert meta["attempts"][0]["kind"] == "schema"


def test_review_falls_back_on_invalid_json(tmp_path) -> None:
    service = make_service(tmp_path, REVIEW_ROUTE, ["this is not json", REVIEW_JSON])

    _data, meta = service.review("def f():\n    return 1\n", "python")

    assert len(service.llm.calls) == 2
    assert meta["fallback_used"] is True
    assert meta["attempts"][0]["kind"] == "json_parse"


def test_review_does_not_fall_back_on_content_policy_refusal(tmp_path) -> None:
    service = make_service(
        tmp_path,
        REVIEW_ROUTE,
        [LLMError("内容策略拒绝", kind="content_policy")],
    )

    _data, meta = service.review("def f():\n    return 1\n", "python")

    assert len(service.llm.calls) == 1
    assert meta["provider"] == "offline"
    assert meta["fallback"] is True
    assert meta["fallback_used"] is False
    assert len(meta["attempts"]) == 1


def test_review_does_not_fall_back_on_non_retryable_http_400(tmp_path) -> None:
    service = make_service(
        tmp_path,
        REVIEW_ROUTE,
        [LLMError("请求参数错误", kind="http", status_code=400)],
    )

    _data, meta = service.review("def f():\n    return 1\n", "python")

    assert len(service.llm.calls) == 1
    assert meta["attempts"][0]["kind"] == "http"


def test_diagnose_falls_back_and_records_attempts(tmp_path) -> None:
    routes = {
        "diagnose": {
            "provider": "deepseek",
            "model": "deepseek-v4-pro",
            "fallbacks": [{"provider": "deepseek", "model": "deepseek-chat"}],
        }
    }
    service = make_service(
        tmp_path,
        routes,
        [LLMError("模型请求超时。", kind="timeout"), DIAGNOSE_JSON],
    )

    data, meta = service.diagnose(
        "NameError: name 'total' is not defined", "print(total)", "python"
    )

    assert len(service.llm.calls) == 2
    assert service.llm.calls[0]["system"] == service.llm.calls[1]["system"]
    assert meta["fallback_used"] is True
    assert meta["provider_id"] == "deepseek"
    assert meta["model"] == "deepseek-chat"
    assert [item["ok"] for item in meta["attempts"]] == [False, True]
    assert data["beginner_tip"] == "变量必须先赋值再使用。"


def test_diagnose_falls_back_on_schema_validation_failure(tmp_path) -> None:
    routes = {
        "diagnose": {
            "provider": "deepseek",
            "model": "deepseek-v4-pro",
            "fallbacks": [{"provider": "deepseek", "model": "deepseek-chat"}],
        }
    }
    service = make_service(
        tmp_path,
        routes,
        [json.dumps({"summary": "只有摘要"}), DIAGNOSE_JSON],
    )

    _data, meta = service.diagnose(
        "NameError: name 'total' is not defined", "print(total)", "python"
    )

    assert len(service.llm.calls) == 2
    assert meta["attempts"][0]["kind"] == "schema"
    assert meta["fallback_used"] is True


def test_route_chain_uses_explicit_fallbacks_in_order(tmp_path) -> None:
    settings = Settings(
        provider_requested="llm",
        llm_api_key="deepseek-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="deepseek-chat",
        llm_routes={
            "review": {
                "provider": "deepseek",
                "model": "primary",
                "fallbacks": [
                    {"provider": "deepseek", "model": "fallback-1"},
                    {"provider": "deepseek", "model": "fallback-2"},
                    {"provider": "deepseek", "model": "fallback-3"},
                ],
            }
        },
    )

    chain = settings.route_chain("review")

    assert [route["model"] for route in chain] == ["primary", "fallback-1", "fallback-2"]


def test_task_route_implicitly_falls_back_to_default_model() -> None:
    settings = Settings(
        provider_requested="llm",
        llm_api_key="deepseek-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="deepseek-chat",
        llm_routes={
            "review": {"provider": "deepseek", "model": "deepseek-reasoner"}
        },
    )

    chain = settings.route_chain("review")

    assert [route["model"] for route in chain] == [
        "deepseek-reasoner",
        "deepseek-chat",
    ]


def test_local_route_does_not_fall_back_to_cloud_without_opt_in() -> None:
    local = {
        "provider": "ollama",
        "base_url": "http://172.23.64.1:11434/v1",
        "model": "qwen2.5-coder:7b",
    }
    blocked = Settings(
        provider_requested="llm",
        llm_api_key="deepseek-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="deepseek-chat",
        llm_routes={"review": local},
    )
    allowed = Settings(
        provider_requested="llm",
        llm_api_key="deepseek-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="deepseek-chat",
        llm_routes={"review": {**local, "allow_remote_fallback": True}},
    )

    assert len(blocked.route_chain("review")) == 1
    assert [route["provider_id"] for route in allowed.route_chain("review")] == [
        "ollama",
        "deepseek",
    ]


def test_from_env_parses_fallback_and_fallbacks(monkeypatch) -> None:
    monkeypatch.setenv(
        "KERYX_LLM_ROUTES",
        json.dumps(
            {
                "review": {
                    "provider": "deepseek",
                    "model": "deepseek-reasoner",
                    "fallback": {"provider": "deepseek", "model": "deepseek-chat"},
                    "allow_remote_fallback": "true",
                },
                "tests": {
                    "provider": "deepseek",
                    "model": "deepseek-reasoner",
                    "fallbacks": [
                        {"provider": "deepseek", "model": "fallback-1"},
                        {"provider": "deepseek", "model": "fallback-2"},
                        {"provider": "deepseek", "model": "fallback-3"},
                    ],
                },
            }
        ),
    )
    monkeypatch.setenv("KERYX_LLM_API_KEY", "deepseek-key")
    monkeypatch.setenv("KERYX_LLM_BASE_URL", "https://api.deepseek.com/v1")
    monkeypatch.setenv("KERYX_LLM_MODEL", "deepseek-chat")

    settings = Settings.from_env()

    assert [route["model"] for route in settings.route_chain("review")] == [
        "deepseek-reasoner",
        "deepseek-chat",
    ]
    assert settings.llm_routes["review"]["allow_remote_fallback"] is True
    assert [route["model"] for route in settings.route_chain("tests")] == [
        "deepseek-reasoner",
        "fallback-1",
        "fallback-2",
    ]


def test_health_lists_routes_and_fallbacks_without_keys(tmp_path, monkeypatch) -> None:
    routes = {
        **REVIEW_ROUTE,
        "tests": {"provider": "ollama", "model": "qwen2.5-coder:7b"},
    }
    service = make_service(tmp_path, routes, [])
    monkeypatch.setattr(service.fim, "available", lambda: False)

    data, _meta = service.health()

    by_task = {item["task"]: item for item in data["routes"]}
    route = by_task["review"]
    assert route["provider_id"] == "deepseek"
    assert route["model"] == "deepseek-reasoner"
    assert route["fallbacks"][0]["model"] == "deepseek-chat"
    assert "api_key" not in route
    assert "api_key" not in route["fallbacks"][0]
    # A local provider route must state its base_url explicitly; omitting it
    # produces a health warning instead of silently pointing at 127.0.0.1.
    assert by_task["tests"]["warnings"]


def test_llm_client_classifies_retryable_and_policy_errors(monkeypatch) -> None:
    client = LLMClient(Settings(provider_requested="llm", llm_api_key="k"))

    class FakeResponse:
        def __init__(self, status_code: int, message: str):
            self.status_code = status_code
            self.text = message

        def json(self):
            return {"error": {"message": self.text}}

    def fake_post_factory(status_code: int, message: str):
        def fake_post(payload, base_url=None, api_key=None, proxy=None):
            return FakeResponse(status_code, message)

        return fake_post

    monkeypatch.setattr(client, "_post", fake_post_factory(429, "rate limit"))
    with pytest.raises(LLMError) as rate:
        client.chat(system="s", user="u")
    assert rate.value.kind == "rate_limit"
    assert rate.value.retryable is True

    monkeypatch.setattr(
        client,
        "_post",
        fake_post_factory(400, "This request violates our content policy."),
    )
    with pytest.raises(LLMError) as policy:
        client.chat(system="s", user="u")
    assert policy.value.kind == "content_policy"
    assert policy.value.retryable is False

    monkeypatch.setattr(client, "_post", fake_post_factory(400, "bad request"))
    with pytest.raises(LLMError) as bad_request:
        client.chat(system="s", user="u")
    assert bad_request.value.kind == "http"
    assert bad_request.value.retryable is False


def test_llm_error_retryable_covers_required_triggers() -> None:
    assert LLMError("x", kind="timeout").retryable is True
    assert LLMError("x", kind="network").retryable is True
    assert LLMError("x", kind="auth").retryable is True
    assert LLMError("x", kind="empty").retryable is True
    assert LLMError("x", kind="non_json").retryable is True
    assert LLMError("x", kind="json_parse").retryable is True
    assert LLMError("x", kind="schema").retryable is True
    assert LLMError("x", kind="cancelled").retryable is False
    assert LLMError("x", kind="content_policy").retryable is False
    assert LLMError("x", kind="http", status_code=500).retryable is True
    assert LLMError("x", kind="http", status_code=404).retryable is False
