from __future__ import annotations

import threading

import pytest

from app.config import Settings
from app.db import HistoryStore
from app.fim import FimError, FimStreamChunk
from app.service import KeryxService


class FakeFim:
    def __init__(self, *, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def stream_complete(
        self,
        prefix,
        suffix,
        context="",
        file_path="",
        language="",
        max_tokens=None,
        cancel_event=None,
    ):
        self.calls += 1
        if self.fail:
            raise FimError("offline FIM")
        yield FimStreamChunk(text="a + ", model="fake-fim")
        yield FimStreamChunk(text="b", model="fake-fim")
        yield FimStreamChunk(
            done=True,
            model="fake-fim",
            prompt_tokens=9,
            completion_tokens=3,
        )


def make_service(tmp_path, fim, **overrides) -> KeryxService:
    settings = Settings(
        provider_requested="offline",
        database_path=tmp_path / "history.db",
        embedding_enabled=False,
        fim_enabled=True,
        fim_model="fake-fim",
        **overrides,
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    service.fim = fim
    return service


class FakeResponse:
    def __init__(self, lines, *, status: int = 200, content_type: str = "application/x-ndjson"):
        self.lines = lines
        self.status_code = status
        self.headers = {"content-type": content_type}
        self.text = "\n".join(lines)

    def iter_lines(self):
        yield from self.lines

    def read(self) -> bytes:
        return b""


class FakeStreamContext:
    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self.response

    def __exit__(self, *args):
        return False


class FakeHTTPClient:
    def __init__(self, response):
        self.response = response
        self.last_payload = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url, json=None, **kwargs):
        self.last_payload = json
        return FakeStreamContext(self.response)


def test_fim_stream_parses_ollama_ndjson_and_keep_alive(monkeypatch) -> None:
    from app.fim import FimClient

    response = FakeResponse(
        [
            '{"response":"return ","model":"qwen2.5-coder:3b"}',
            '{"response":"a + b","model":"qwen2.5-coder:3b"}',
            '{"response":"","done":true,"model":"qwen2.5-coder:3b","prompt_eval_count":6,"eval_count":3}',
        ]
    )
    holder = {}

    def make_client(*args, **kwargs):
        client = FakeHTTPClient(response)
        holder["client"] = client
        return client

    monkeypatch.setattr("app.fim.httpx.Client", make_client)
    settings = Settings(
        fim_enabled=True,
        fim_model="qwen2.5-coder:3b",
        fim_base_url="http://127.0.0.1:11434",
        fim_keep_alive="42m",
    )
    client = FimClient(settings)
    chunks = list(client.stream_complete("def add(a, b):\n    return ", "\n", language="python"))
    assert "".join(chunk.text for chunk in chunks) == "return a + b"
    final = [chunk for chunk in chunks if chunk.done][-1]
    assert final.prompt_tokens == 6
    assert final.completion_tokens == 3
    assert holder["client"].last_payload["stream"] is True
    assert holder["client"].last_payload["keep_alive"] == "42m"


def test_fim_stream_cancel(monkeypatch) -> None:
    from app.fim import FimClient

    response = FakeResponse(['{"response":"partial"}'])
    monkeypatch.setattr(
        "app.fim.httpx.Client",
        lambda *args, **kwargs: FakeHTTPClient(response),
    )
    settings = Settings(fim_enabled=True, fim_model="qwen2.5-coder:3b")
    event = threading.Event()
    event.set()
    with pytest.raises(FimError) as exc:
        list(FimClient(settings).stream_complete("def f():\n    ", "", cancel_event=event))
    assert exc.value.cancelled is True


def test_completion_stream_emits_deltas_and_caches(tmp_path) -> None:
    fake = FakeFim()
    service = make_service(tmp_path, fake)
    events: list[tuple[str, str]] = []
    data, meta = service.completion(
        "def add(a, b):\n    return ",
        "\n",
        "python",
        stream_callback=lambda event, text: events.append((event, text)),
    )
    assert data["completion"] == "a + b"
    assert data["mode"] == "fim"
    assert data["model"] == "fake-fim"
    assert meta["provider"] == "llm"
    assert "".join(text for event, text in events if event == "delta") == "a + b"
    assert fake.calls == 1

    second_events: list[tuple[str, str]] = []
    cached, _meta = service.completion(
        "def add(a, b):\n    return ",
        "\n",
        "python",
        stream_callback=lambda event, text: second_events.append((event, text)),
    )
    assert cached["cache_hit"] is True
    assert second_events == [("replace", "a + b")]
    assert fake.calls == 1


def test_completion_stream_falls_back_after_fim_error(tmp_path, monkeypatch) -> None:
    fake = FakeFim(fail=True)
    service = make_service(tmp_path, fake)
    events: list[tuple[str, str]] = []

    def fallback(*args, **kwargs):
        return (
            {"completion": "fallback", "candidates": []},
            "offline",
            "offline-model",
            [],
            True,
        )

    monkeypatch.setattr(service, "_contextual_chat_completion", fallback)
    data, meta = service.completion(
        "def add(a, b):\n    return ",
        "\n",
        "python",
        stream_callback=lambda event, text: events.append((event, text)),
    )
    assert data["completion"] == "fallback"
    assert data["mode"] == "offline"
    assert meta["fallback"] is True
    assert ("replace", "fallback") in events


def test_completion_stream_endpoint_emits_sse(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.main import app, service

    def fake_completion(
        prefix,
        suffix="",
        language="python",
        file_path="",
        root="",
        max_tokens=0,
        stream_callback=None,
        cancel_event=None,
    ):
        if stream_callback is not None:
            stream_callback("delta", "return ")
            stream_callback("delta", "1")
        return (
            {"completion": "return 1", "mode": "fim", "model": "fake-fim"},
            {
                "provider": "llm",
                "model": "fake-fim",
                "elapsed_ms": 1,
                "warnings": [],
                "fallback": False,
                "requested_provider": "offline",
                "attempts": [],
                "fallback_used": False,
                "provider_id": "",
            },
        )

    monkeypatch.setattr(service, "completion", fake_completion)
    client = TestClient(app)
    with client.stream(
        "POST",
        "/api/completion/stream",
        json={
            "prefix": "def add(a, b):\n    return ",
            "suffix": "\n",
            "language": "python",
        },
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert "event: delta" in body
    assert "event: result" in body
    assert "return" in body
    assert "fake-fim" in body
