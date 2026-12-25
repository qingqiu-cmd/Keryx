from __future__ import annotations

from app.config import Settings
from app.llm import ChatResult, LLMClient


def test_task_route_overrides_model_base_url_and_key() -> None:
    settings = Settings(
        provider_requested="auto",
        llm_api_key="",
        llm_routes={
            "review": {
                "model": "qwen2.5-coder:32b",
                "base_url": "http://127.0.0.1:11434/v1",
                "api_key": "ollama",
            }
        },
    )
    assert settings.active_provider == "llm"
    assert settings.any_llm_ready is True
    route = settings.route_for("review")
    assert route["model"] == "qwen2.5-coder:32b"
    assert route["base_url"] == "http://127.0.0.1:11434/v1"
    assert route["api_key"] == "ollama"
    other = settings.route_for("tests")
    assert other["model"] == settings.llm_model
    assert other["base_url"] == settings.llm_base_url


def test_llm_client_uses_task_route_url_and_key(monkeypatch) -> None:
    settings = Settings(provider_requested="llm", llm_api_key="default-key")
    client = LLMClient(settings)
    captured = {}

    def fake_post(payload, base_url=None, api_key=None):
        captured.update({"payload": payload, "base_url": base_url, "api_key": api_key})

        class Response:
            status_code = 200

            def json(self):
                return {
                    "model": "qwen2.5-coder:32b",
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                }

        return Response()

    monkeypatch.setattr(client, "_post", fake_post)
    result = client.chat(
        system="s",
        user="u",
        model="qwen2.5-coder:32b",
        base_url="http://127.0.0.1:11434/v1",
        api_key="ollama",
    )
    assert result.content == '{"ok": true}'
    assert captured["base_url"] == "http://127.0.0.1:11434/v1"
    assert captured["api_key"] == "ollama"


def test_service_llm_json_passes_task_route(monkeypatch) -> None:
    from app.main import service

    captured = {}

    def fake_chat(**kwargs):
        captured.update(kwargs)
        return ChatResult(content='{"ok": true}', model=kwargs.get("model") or "test")

    monkeypatch.setitem(
        service.settings.llm_routes,
        "review",
        {
            "model": "qwen2.5-coder:32b",
            "base_url": "http://127.0.0.1:11434/v1",
            "api_key": "ollama",
        },
    )
    monkeypatch.setattr(service.llm, "chat", fake_chat)
    payload, result = service._llm_json("system", "user", task="review")
    assert payload["ok"] is True
    assert captured["base_url"] == "http://127.0.0.1:11434/v1"
    assert captured["api_key"] == "ollama"
    assert captured["model"] == "qwen2.5-coder:32b"


def test_legacy_moto_env_variables_still_work(monkeypatch) -> None:
    from app.config import _env, _env_bool

    monkeypatch.delenv("KERYX_TEST_LEGACY", raising=False)
    monkeypatch.setenv("MOTO_TEST_LEGACY", "yes")
    assert _env("KERYX_TEST_LEGACY") == "yes"
    assert _env_bool("KERYX_TEST_LEGACY", False) is True
