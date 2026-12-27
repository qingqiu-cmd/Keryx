from __future__ import annotations

import json

from app.config import Settings, _parse_price_map
from app.db import HistoryStore
from app.llm import ChatResult
from app.service import KeryxService

REVIEW_JSON = json.dumps(
    {
        "summary": "审查完成。",
        "extra_issues": [],
        "optimizations": [],
        "refactor_note": "",
    },
    ensure_ascii=False,
)


class FakeLLM:
    def __init__(self, prompt_tokens: int = 0, completion_tokens: int = 0):
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.calls = 0

    def chat(self, **kwargs):
        self.calls += 1
        return ChatResult(
            content=REVIEW_JSON,
            model=str(kwargs.get("model") or "fake-model"),
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
        )


def make_service(tmp_path, **overrides):
    settings = Settings(
        provider_requested="llm",
        llm_api_key="test-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="fake-model",
        database_path=tmp_path / "history.db",
        embedding_enabled=False,
        fim_enabled=False,
        **overrides,
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    fake = FakeLLM()
    service.llm = fake
    return service, fake


def test_llm_usage_metrics_records_tokens_and_latency(tmp_path) -> None:
    service, _fake = make_service(tmp_path)
    fake = FakeLLM(prompt_tokens=1000, completion_tokens=500)
    service.llm = fake
    service.review("def f():\n    return 1\n", "python")
    data, meta = service.llm_metrics(7)
    assert meta["provider"] == "offline"
    assert data["requests"] == 1
    assert data["ok"] == 1
    assert data["prompt_tokens"] == 1000
    assert data["completion_tokens"] == 500
    assert data["total_tokens"] == 1500
    assert data["by_task"][0]["task"] == "review"
    assert data["by_model"][0]["model"] == "fake-model"
    assert data["today"]["total_tokens"] == 1500
    assert fake.calls == 1


def test_llm_usage_survives_service_restart(tmp_path) -> None:
    first, _fake = make_service(tmp_path)
    first.llm = FakeLLM(prompt_tokens=10, completion_tokens=20)
    first.review("def f():\n    return 1\n", "python")
    second = KeryxService(
        Settings(
            provider_requested="llm",
            llm_api_key="test-key",
            llm_base_url="https://api.deepseek.com/v1",
            llm_model="fake-model",
            database_path=tmp_path / "history.db",
            embedding_enabled=False,
            fim_enabled=False,
        ),
        HistoryStore(tmp_path / "history.db"),
    )
    data, _meta = second.llm_metrics(7)
    assert data["requests"] == 1
    assert data["total_tokens"] == 30


def test_daily_token_limit_blocks_further_model_calls(tmp_path) -> None:
    service, _fake = make_service(tmp_path, llm_daily_token_limit=100)
    fake = FakeLLM(prompt_tokens=1000, completion_tokens=500)
    service.llm = fake
    first, meta = service.review("def f():\n    return 1\n", "python")
    assert meta["provider"] == "llm"
    second, meta2 = service.review("def f():\n    return 1\n", "python")
    assert meta2["provider"] == "offline"
    assert meta2["fallback"] is True
    assert any("每日 token 预算" in item for item in meta2["warnings"])
    assert fake.calls == 1


def test_rate_limit_blocks_second_model_call(tmp_path) -> None:
    service, _fake = make_service(tmp_path, llm_rate_limit_per_minute=1)
    fake = FakeLLM(prompt_tokens=10, completion_tokens=10)
    service.llm = fake
    _first, meta = service.review("def f():\n    return 1\n", "python")
    _second, meta2 = service.review("def f():\n    return 1\n", "python")
    assert meta["provider"] == "llm"
    assert meta2["provider"] == "offline"
    assert any("调用频率超过限制" in item for item in meta2["warnings"])
    assert fake.calls == 1


def test_price_map_estimates_attempt_cost(tmp_path) -> None:
    service, _fake = make_service(
        tmp_path,
        llm_price_map={"fake-model": {"input": 1.0, "output": 2.0}},
    )
    service.llm = FakeLLM(prompt_tokens=1_000_000, completion_tokens=1_000_000)
    service.review("def f():\n    return 1\n", "python")
    data, _meta = service.llm_metrics(7)
    assert data["cost"] == 3.0
    assert data["limits"]["price_map_configured"] is True


def test_parse_price_map_validates_entries() -> None:
    parsed = _parse_price_map(
        '{"deepseek/deepseek-chat":{"input":1,"output":4},"bad":1,"also":[1,2]}'
    )
    assert parsed == {"deepseek/deepseek-chat": {"input": 1.0, "output": 4.0}}
    assert _parse_price_map("not json") == {}


def test_fim_keep_alive_is_sent(monkeypatch) -> None:
    from app.fim import FimClient

    settings = Settings(
        fim_enabled=True,
        fim_model="qwen2.5-coder:3b",
        fim_base_url="http://localhost:11434",
        fim_keep_alive="42m",
    )
    client = FimClient(settings)
    captured = {}

    class Response:
        status_code = 200
        text = ""

        def json(self):
            return {"response": "return value", "model": "qwen2.5-coder:3b"}

    def fake_post(url, json, timeout):
        captured["payload"] = json
        return Response()

    monkeypatch.setattr("app.fim.httpx.post", fake_post)
    client.complete("def f():\n    return ", "\n")
    assert captured["payload"]["keep_alive"] == "42m"


def test_llm_metrics_api(client) -> None:
    response = client.get("/api/metrics/llm?days=7")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    data = payload["data"]
    assert data["days"] == 7
    assert "requests" in data
    assert "limits" in data
    assert "by_task" in data
