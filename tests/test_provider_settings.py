from __future__ import annotations

import json

import pytest

from app.config import Settings
from app.provider_settings import (
    delete_provider_settings,
    load_provider_vault,
    mask_secret,
    provider_settings_payload,
    save_provider_vault,
    secure_storage_available,
    settings_with_saved_provider,
)


SECRET = "sk-provider-test-1234567890"


def _vault():
    return {
        "version": 1,
        "active": "deepseek",
        "providers": {
            "deepseek": {
                "api_key": SECRET,
                "model": "deepseek-chat",
                "base_url": "https://api.deepseek.com/v1",
                "api_style": "openai",
            }
        },
    }


def test_mask_secret_keeps_only_prefix_and_suffix() -> None:
    masked = mask_secret(SECRET)
    assert masked == "sk-••••••••7890"
    assert SECRET not in masked
    assert mask_secret("short") == "••••••••"


def test_saved_provider_becomes_the_live_provider() -> None:
    base = Settings()
    current = settings_with_saved_provider(base, _vault())
    assert current.provider_requested == "llm"
    assert current.llm_api_key == SECRET
    assert current.llm_base_url == "https://api.deepseek.com/v1"
    assert current.llm_model == "deepseek-chat"
    assert current.llm_provider_keys["deepseek"] == SECRET


def test_provider_payload_never_contains_the_full_key() -> None:
    base = Settings()
    current = settings_with_saved_provider(base, _vault())
    payload = provider_settings_payload(current, base, _vault())
    encoded = json.dumps(payload, ensure_ascii=False)
    assert SECRET not in encoded
    assert payload["active_provider"] == "deepseek"
    assert payload["source"] == "vault"
    assert payload["masked_key"] == "sk-••••••••7890"
    assert payload["connection"]["ready"] is True
    assert "api_key" not in payload["providers"][0]


@pytest.mark.skipif(not secure_storage_available(), reason="Windows DPAPI is unavailable")
def test_dpapi_vault_roundtrip_hides_plaintext(monkeypatch, tmp_path) -> None:
    vault_path = tmp_path / "provider_credentials.dpapi"
    monkeypatch.setenv("KERYX_PROVIDER_VAULT", str(vault_path))
    save_provider_vault(_vault())
    raw = vault_path.read_text(encoding="utf-8")
    assert SECRET not in raw
    assert load_provider_vault() == _vault()
    if hasattr(vault_path, "stat"):
        assert vault_path.stat().st_mode & 0o777 == 0o600
    deleted = delete_provider_settings("deepseek")
    assert deleted["active"] == ""
    assert load_provider_vault() == {"version": 1, "active": "", "providers": {}}


def test_provider_settings_endpoint_returns_only_masks(client, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("KERYX_PROVIDER_VAULT", str(tmp_path / "provider_credentials.dpapi"))
    response = client.get("/api/settings/providers")
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["providers"]
    assert "api_key" not in payload["providers"][0]
    for provider in payload["providers"]:
        if provider["configured"] and not provider["local"]:
            assert "••••••••" in provider["masked_key"]
    assert response.headers.get("cache-control") == "no-store"


def test_connection_test_uses_request_key_without_persisting(
    client, monkeypatch, tmp_path
) -> None:
    from app.main import LLMClient

    monkeypatch.setenv("KERYX_PROVIDER_VAULT", str(tmp_path / "provider_credentials.dpapi"))
    seen: list[dict] = []

    def fake_chat(self, **kwargs):
        seen.append(kwargs)
        return object()

    monkeypatch.setattr(LLMClient, "chat", fake_chat)
    response = client.post(
        "/api/settings/providers/test",
        json={
            "provider_id": "openai",
            "api_key": SECRET,
            "model": "gpt-4o-mini",
            "base_url": "https://api.openai.com/v1",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert SECRET not in json.dumps(body)
    assert body["data"]["connected"] is True
    assert seen and seen[0]["api_key"] == SECRET
    assert not (tmp_path / "provider_credentials.dpapi").exists()
