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

    def fake_post(payload, base_url=None, api_key=None, proxy=None):
        captured.update({"payload": payload, "base_url": base_url, "api_key": api_key, "proxy": proxy})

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


def test_provider_route_uses_preset_model_endpoint_and_key() -> None:
    settings = Settings(
        provider_requested="llm",
        llm_provider_keys={"openrouter": "or-key"},
        llm_routes={"review": {"provider": "openrouter"}},
    )
    route = settings.route_for("review")
    assert route["provider"] == "openrouter"
    assert route["base_url"] == "https://openrouter.ai/api/v1"
    assert route["model"] == "openrouter/free"
    assert route["api_style"] == "openai"
    assert route["api_key"] == "or-key"
    assert settings.any_llm_ready is True


def test_provider_route_does_not_leak_global_key_to_another_host() -> None:
    settings = Settings(
        provider_requested="llm",
        llm_api_key="deepseek-key",
        llm_base_url="https://api.deepseek.com/v1",
        llm_routes={
            "review": {"provider": "openrouter", "model": "openrouter/free"},
            "tests": {"provider": "deepseek", "model": "deepseek-chat"},
        },
    )
    assert settings.route_for("review")["api_key"] == ""
    assert settings.route_for("tests")["api_key"] == "deepseek-key"


def test_provider_route_explicit_overrides_and_proxy() -> None:
    settings = Settings(
        provider_requested="llm",
        llm_provider_keys={"anthropic": "anthropic-key"},
        llm_proxy="http://172.23.64.1:7890",
        llm_routes={
            "diagnose": {
                "provider": "anthropic",
                "model": "claude-sonnet-4-5",
                "base_url": "http://localhost:9000/v1",
                "api_key": "route-key",
            }
        },
    )
    route = settings.route_for("diagnose")
    assert route["provider"] == "anthropic"
    assert route["api_style"] == "anthropic"
    assert route["base_url"] == "http://localhost:9000/v1"
    assert route["api_key"] == "route-key"
    assert route["proxy"] == "http://172.23.64.1:7890"


def test_anthropic_client_uses_messages_api(monkeypatch) -> None:
    from app.llm import LLMClient

    settings = Settings(
        provider_requested="llm",
        llm_api_key="anthropic-key",
        llm_api_style="anthropic",
    )
    client = LLMClient(settings)
    captured = {}

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {
                "model": "claude-sonnet-4-5",
                "content": [{"type": "text", "text": '{"ok": true}'}],
                "usage": {"input_tokens": 10, "output_tokens": 2},
            }

    class FakeHttpClient:
        def __init__(self, timeout=None, proxy=None):
            captured["timeout"] = timeout
            captured["proxy"] = proxy

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            captured.update({"url": url, "headers": headers, "payload": json})
            return FakeResponse()

    monkeypatch.setattr("app.llm.httpx.Client", FakeHttpClient)
    result = client.chat(
        system="Return JSON.",
        user="hello",
        model="claude-sonnet-4-5",
        base_url="https://api.anthropic.com/v1",
        api_key="anthropic-key",
        api_style="anthropic",
    )
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "anthropic-key"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    assert captured["payload"]["system"].startswith("Return JSON.")
    assert "one valid JSON object" in captured["payload"]["system"]
    assert captured["payload"]["messages"][0]["content"] == "hello"
    assert result.content == '{"ok": true}'
    assert result.prompt_tokens == 10
    assert result.completion_tokens == 2


def test_proxy_is_skipped_for_local_and_private_model_hosts() -> None:
    from app.llm import LLMClient

    settings = Settings(llm_proxy="http://172.23.64.1:7890", llm_api_key="x")
    client = LLMClient(settings)
    assert client._proxy_for("https://api.openai.com/v1", None) == "http://172.23.64.1:7890"
    assert client._proxy_for("http://127.0.0.1:11434/v1", None) is None
    assert client._proxy_for("http://172.23.64.1:11434/v1", None) is None
    assert client._proxy_for("https://api.openai.com/v1", "http://route-proxy:8080") == "http://route-proxy:8080"


def test_from_env_reads_provider_key_route_and_proxy(monkeypatch) -> None:
    monkeypatch.setenv("KERYX_OPENROUTER_API_KEY", "or-key")
    monkeypatch.setenv("KERYX_LLM_PROXY", "http://127.0.0.1:7890")
    monkeypatch.setenv(
        "KERYX_LLM_ROUTES",
        '{"review":{"provider":"openrouter","model":"openrouter/free"}}',
    )
    settings = Settings.from_env()
    assert settings.llm_provider_keys["openrouter"] == "or-key"
    route = settings.route_for("review")
    assert route["base_url"] == "https://openrouter.ai/api/v1"
    assert route["api_key"] == "or-key"
    assert route["proxy"] == "http://127.0.0.1:7890"


def test_from_env_reads_openrouter_provider_extra_body(monkeypatch) -> None:
    monkeypatch.setenv(
        "KERYX_LLM_ROUTES",
        '{"review":{"provider":"openrouter","model":"anthropic/claude-sonnet-5.6",'
        '"extra_body":{"provider":{"only":["anthropic"],"allow_fallbacks":false}}}}',
    )
    settings = Settings.from_env()
    route = settings.route_for("review")
    assert route["provider"] == "openrouter"
    assert route["base_url"] == "https://openrouter.ai/api/v1"
    assert route["extra_body"]["provider"]["only"] == ["anthropic"]
    assert route["extra_body"]["provider"]["allow_fallbacks"] is False


def test_llm_client_merges_extra_body_and_records_served_provider(monkeypatch) -> None:
    settings = Settings(provider_requested="llm", llm_api_key="or-key")
    client = LLMClient(settings)
    captured = {}

    def fake_post(payload, base_url=None, api_key=None, proxy=None):
        captured.update({"payload": payload, "base_url": base_url, "api_key": api_key})

        class Response:
            status_code = 200

            def json(self):
                return {
                    "provider": "Anthropic",
                    "model": "anthropic/claude-sonnet-5.6",
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                }

        return Response()

    monkeypatch.setattr(client, "_post", fake_post)
    result = client.chat(
        system="s",
        user="u",
        model="anthropic/claude-sonnet-5.6",
        base_url="https://openrouter.ai/api/v1",
        api_key="or-key",
        extra_body={"provider": {"only": ["anthropic"], "allow_fallbacks": False}},
    )
    assert captured["payload"]["provider"] == {
        "only": ["anthropic"],
        "allow_fallbacks": False,
    }
    assert result.provider == "Anthropic"


def test_anthropic_route_rejects_extra_body() -> None:
    import pytest

    from app.llm import LLMError

    settings = Settings(provider_requested="llm", llm_api_key="anthropic-key")
    client = LLMClient(settings)
    with pytest.raises(LLMError, match="extra_body"):
        client.chat(
            system="s",
            user="u",
            model="claude-sonnet-4-5",
            base_url="https://api.anthropic.com/v1",
            api_key="anthropic-key",
            api_style="anthropic",
            extra_body={"provider": {"only": ["anthropic"]}},
        )


def test_service_llm_json_passes_openrouter_extra_body(monkeypatch) -> None:
    from app.main import service

    captured = {}

    def fake_chat(**kwargs):
        captured.update(kwargs)
        return ChatResult(content='{"ok": true}', model=kwargs.get("model") or "test")

    monkeypatch.setitem(
        service.settings.llm_routes,
        "review",
        {
            "provider": "openrouter",
            "model": "anthropic/claude-sonnet-5.6",
            "api_key": "or-key",
            "extra_body": {
                "provider": {"only": ["anthropic"], "allow_fallbacks": False}
            },
        },
    )
    monkeypatch.setattr(service.llm, "chat", fake_chat)
    payload, result = service._llm_json("system", "user", task="review")
    assert payload["ok"] is True
    assert captured["base_url"] == "https://openrouter.ai/api/v1"
    assert captured["api_style"] == "openai"
    assert captured["extra_body"] == {
        "provider": {"only": ["anthropic"], "allow_fallbacks": False}
    }
