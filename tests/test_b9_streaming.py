from __future__ import annotations

import json
import threading

import pytest

from app.config import Settings
from app.db import HistoryStore
from app.llm import ChatResult, LLMClient, LLMError, StreamChunk
from app.prompts import build_ask_messages
from app.service import KeryxService

ASK_JSON = json.dumps(
    {
        "answer": "非流式回答",
        "points": ["保留 JSON 回退", "仍写入历史"],
    },
    ensure_ascii=False,
)


class FakeStreamLLM:
    def __init__(self, *, fail_stream: bool = False, cancel_event=None):
        self.fail_stream = fail_stream
        self.cancel_event = cancel_event
        self.streamed = 0
        self.calls: list[dict] = []

    def stream_chat(self, **kwargs):
        self.streamed += 1
        self.calls.append(kwargs)
        if self.fail_stream:
            raise LLMError("stream unsupported", kind="http", status_code=400)
        yield StreamChunk(text="你好", model="fake-stream-model")
        if self.cancel_event is not None:
            self.cancel_event.set()
        yield StreamChunk(text="，世界", model="fake-stream-model")
        yield StreamChunk(
            done=True,
            model="fake-stream-model",
            prompt_tokens=12,
            completion_tokens=4,
        )

    def chat(self, **kwargs):
        return ChatResult(
            content=ASK_JSON,
            model="fake-chat-model",
            prompt_tokens=7,
            completion_tokens=3,
        )


def make_service(tmp_path, fake) -> KeryxService:
    settings = Settings(
        provider_requested="llm",
        llm_api_key="test-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="fake-model",
        database_path=tmp_path / "history.db",
        embedding_enabled=False,
        fim_enabled=False,
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    service.llm = fake
    return service


class FakeResponse:
    def __init__(self, lines, *, status: int = 200, content_type: str = "text/event-stream"):
        self.lines = lines
        self.status_code = status
        self.headers = {"content-type": content_type}
        self.text = "\n".join(lines)

    def iter_lines(self):
        yield from self.lines

    def read(self) -> bytes:
        return b""

    def json(self):
        return {}


class FakeStreamContext:
    def __init__(self, response: FakeResponse):
        self.response = response

    def __enter__(self):
        return self.response

    def __exit__(self, *args):
        return False


class FakeHTTPClient:
    def __init__(self, response: FakeResponse):
        self.response = response
        self.last_payload = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url, headers=None, json=None):
        self.last_payload = json
        return FakeStreamContext(self.response)


def test_plain_text_ask_prompt_removes_json_schema() -> None:
    system, user = build_ask_messages(
        "这段代码做什么？", "print(total)", "python", "", plain_text=True
    )
    assert "直接输出自然语言回答" in system
    assert "输出 JSON，结构必须严格符合" not in user
    assert "<question>" in user
    assert "Python 官方中文教程" in system
    assert "直接输出自然语言回答" not in build_ask_messages(
        "这段代码做什么？", "print(total)", "python", ""
    )[0]

    from app.ui_language import ui_language

    token = ui_language.set("en")
    try:
        en_system, _en_user = build_ask_messages(
            "What does this code do?", "print(total)", "python", "", plain_text=True
        )
        assert "Answer directly in natural language" in en_system
        assert "The UI language is English" in en_system
        assert "Output exactly one valid JSON object" not in en_system
    finally:
        ui_language.reset(token)


def test_openai_stream_parses_deltas_usage_and_done(monkeypatch) -> None:
    response = FakeResponse(
        [
            'data: {"model":"fake-stream-model","choices":[{"delta":{"content":"你"}}]}',
            'data: {"model":"fake-stream-model","choices":[{"delta":{"content":"好"}}]}',
            'data: {"model":"fake-stream-model","choices":[],"usage":{"prompt_tokens":5,"completion_tokens":2}}',
            "data: [DONE]",
        ]
    )
    holder = {}

    def make_client(*args, **kwargs):
        client = FakeHTTPClient(response)
        holder["client"] = client
        return client

    monkeypatch.setattr("app.llm.httpx.Client", make_client)
    settings = Settings(
        llm_api_key="test-key",
        llm_base_url="https://example.com/v1",
        llm_model="fake-model",
    )
    client = LLMClient(settings)
    chunks = list(
        client.stream_chat(
            system="sys",
            user="user",
            model="fake-model",
            base_url="https://example.com/v1",
            api_key="test-key",
        )
    )
    assert [chunk.text for chunk in chunks if chunk.text] == ["你", "好"]
    final = [chunk for chunk in chunks if chunk.done][-1]
    assert final.model == "fake-stream-model"
    assert final.prompt_tokens == 5
    assert final.completion_tokens == 2
    assert holder["client"].last_payload["stream"] is True
    assert holder["client"].last_payload["stream_options"] == {"include_usage": True}


def test_openai_stream_cancel_and_content_filter(monkeypatch) -> None:
    response = FakeResponse(
        [
            'data: {"model":"fake","choices":[{"delta":{"content":"x"}}]}',
            'data: {"model":"fake","choices":[{"delta":{"content":"y"},"finish_reason":"content_filter"}]}',
        ]
    )
    monkeypatch.setattr(
        "app.llm.httpx.Client", lambda *args, **kwargs: FakeHTTPClient(response)
    )
    settings = Settings(llm_api_key="test-key", llm_base_url="https://example.com/v1")
    client = LLMClient(settings)
    event = threading.Event()
    event.set()
    with pytest.raises(LLMError) as exc:
        list(
            client.stream_chat(
                system="s",
                user="u",
                api_key="test-key",
                base_url="https://example.com/v1",
                cancel_event=event,
            )
        )
    assert exc.value.kind == "cancelled"

    event.clear()
    with pytest.raises(LLMError) as exc2:
        list(
            client.stream_chat(
                system="s",
                user="u",
                api_key="test-key",
                base_url="https://example.com/v1",
            )
        )
    assert exc2.value.kind == "content_policy"


def test_anthropic_stream_parses_text_and_usage(monkeypatch) -> None:
    response = FakeResponse(
        [
            "event: message_start",
            'data: {"type":"message_start","message":{"model":"claude-test","usage":{"input_tokens":7}}}',
            "event: content_block_delta",
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hi"}}',
            "event: message_delta",
            'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":3}}',
            "event: message_stop",
            'data: {"type":"message_stop"}',
        ]
    )
    monkeypatch.setattr(
        "app.llm.httpx.Client", lambda *args, **kwargs: FakeHTTPClient(response)
    )
    settings = Settings(
        llm_api_key="test-key",
        llm_base_url="https://api.anthropic.com/v1",
        llm_api_style="anthropic",
    )
    client = LLMClient(settings)
    chunks = list(
        client.stream_chat(
            system="s",
            user="u",
            api_key="test-key",
            base_url="https://api.anthropic.com/v1",
            api_style="anthropic",
        )
    )
    assert [chunk.text for chunk in chunks if chunk.text] == ["Hi"]
    final = [chunk for chunk in chunks if chunk.done][-1]
    assert final.model == "claude-test"
    assert final.prompt_tokens == 7
    assert final.completion_tokens == 3


def test_service_ask_stream_returns_deltas_result_and_metrics(tmp_path) -> None:
    fake = FakeStreamLLM()
    service = make_service(tmp_path, fake)
    events = list(service.ask_stream("你好", "python", "print(1)", ""))
    deltas = [item["text"] for item in events if item["event"] == "delta"]
    result = [item for item in events if item["event"] == "result"][-1]
    assert deltas == ["你好", "，世界"]
    assert result["data"]["answer"] == "你好，世界"
    assert result["data"]["points"] == []
    assert result["meta"]["provider"] == "llm"
    assert result["meta"]["attempts"]
    assert fake.calls[0]["json_mode"] is False
    assert "直接输出自然语言回答" in fake.calls[0]["system"]
    data, _meta = service.llm_metrics(7)
    assert data["requests"] == 1
    assert data["prompt_tokens"] == 12
    assert data["completion_tokens"] == 4
    assert service.store.list(1)[0]["action"] == "ask"


def test_service_ask_stream_cancel_stops_without_fallback(tmp_path) -> None:
    event = threading.Event()
    fake = FakeStreamLLM(cancel_event=event)
    service = make_service(tmp_path, fake)
    events = list(
        service.ask_stream("你好", "python", "print(1)", "", cancel_event=event)
    )
    assert [item["event"] for item in events] == ["delta"]
    assert fake.streamed == 1
    # No fallback non-streaming call was made after cancellation.
    assert fake.calls


def test_service_ask_stream_falls_back_to_json_ask_before_text(tmp_path) -> None:
    fake = FakeStreamLLM(fail_stream=True)
    service = make_service(tmp_path, fake)
    events = list(service.ask_stream("你好", "python", "print(1)", ""))
    result = [item for item in events if item["event"] == "result"][-1]
    assert result["data"]["answer"] == "非流式回答"
    assert result["data"]["points"] == ["保留 JSON 回退", "仍写入历史"]
    assert any("流式回答不可用" in item for item in result["meta"]["warnings"])
    assert result["meta"]["attempts"]
    assert fake.streamed == 1


def test_ask_stream_endpoint_emits_offline_delta_and_result() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    with client.stream(
        "POST",
        "/api/ask/stream",
        json={"question": "这段代码做什么？", "code": "print(1)", "language": "python"},
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert "event: delta" in body
    assert "event: result" in body
    assert "这段 Python 代码" in body
