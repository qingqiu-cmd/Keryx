from __future__ import annotations

from dataclasses import replace

from app.config import Settings, settings
from app.security import SlidingWindowRateLimiter


def test_sliding_window_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    assert limiter.allow("a", 2, now=0) is True
    assert limiter.allow("a", 2, now=1) is True
    assert limiter.allow("a", 2, now=2) is False
    assert limiter.allow("b", 2, now=2) is True
    limiter.reset()
    assert limiter.allow("a", 2, now=3) is True


def test_security_settings_from_env(monkeypatch) -> None:
    monkeypatch.setenv("KERYX_API_TOKEN", "test-token")
    monkeypatch.setenv("KERYX_HTTP_RATE_LIMIT_PER_MINUTE", "30")
    monkeypatch.setenv("KERYX_AUDIT_ENABLED", "false")
    monkeypatch.setenv("KERYX_CORS_ORIGINS", "http://a.test, http://b.test")
    monkeypatch.setenv("KERYX_CORS_ORIGIN_REGEX", r"^vscode-webview://example$")
    current = Settings.from_env()
    assert current.api_token == "test-token"
    assert current.http_rate_limit_per_minute == 30
    assert current.audit_enabled is False
    assert current.cors_origins == ("http://a.test", "http://b.test")
    assert current.cors_origin_regex == r"^vscode-webview://example$"


def test_optional_token_auth_allows_bearer_and_header(client, monkeypatch) -> None:
    import app.main as main_module

    token_settings = replace(
        settings, api_token="secret-token", http_rate_limit_per_minute=0
    )
    monkeypatch.setattr(main_module, "settings", token_settings)
    # health remains usable as a liveness probe
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/history?limit=1").status_code == 401
    bearer = client.get(
        "/api/history?limit=1", headers={"Authorization": "Bearer secret-token"}
    )
    assert bearer.status_code == 200
    header = client.get(
        "/api/history?limit=1", headers={"X-Keryx-Token": "secret-token"}
    )
    assert header.status_code == 200
    # The token is never written to audit detail.
    audit = client.get(
        "/api/audit?limit=20",
        headers={"Authorization": "Bearer secret-token"},
    )
    assert audit.status_code == 200
    text = audit.text
    assert "secret-token" not in text
    assert any(item["event"] == "auth_failure" for item in audit.json()["data"]["items"])


def test_http_rate_limit_returns_429(client, monkeypatch) -> None:
    import app.main as main_module

    limited = replace(
        settings,
        api_token="",
        http_rate_limit_per_minute=2,
        audit_enabled=True,
    )
    monkeypatch.setattr(main_module, "settings", limited)
    main_module.rate_limiter.reset()
    first = client.get("/api/history?limit=1")
    second = client.get("/api/history?limit=1")
    third = client.get("/api/history?limit=1")
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.headers.get("retry-after") == "60"
    assert third.json()["error"]["code"] == "rate_limited"
    # /api/health is intentionally exempt from the HTTP limiter.
    assert client.get("/api/health").status_code == 200


def test_audit_records_api_requests_and_does_not_store_body(client, monkeypatch) -> None:
    import app.main as main_module

    audit_settings = replace(settings, api_token="", audit_enabled=True)
    monkeypatch.setattr(main_module, "settings", audit_settings)
    marker = "SENSITIVE-REQUEST-BODY-MARKER"
    response = client.post(
        "/api/review",
        json={"code": f"def f():\n    return 1  # {marker}\n", "language": "python"},
    )
    assert response.status_code == 200
    audit = client.get("/api/audit?limit=30")
    assert audit.status_code == 200
    items = audit.json()["data"]["items"]
    assert any(item["path"] == "/api/review" and item["method"] == "POST" for item in items)
    assert all(marker not in str(item) for item in items)


def test_cors_tightened_to_configured_and_vscode_origins(client) -> None:
    allowed = client.get(
        "/api/health", headers={"Origin": "http://127.0.0.1:8000"}
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"
    blocked = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert blocked.headers.get("access-control-allow-origin") is None
    other_local = client.get(
        "/api/health", headers={"Origin": "http://127.0.0.1:3000"}
    )
    assert other_local.headers.get("access-control-allow-origin") is None
    preflight = client.options(
        "/api/history",
        headers={
            "Origin": "vscode-webview://test",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "vscode-webview://test"
