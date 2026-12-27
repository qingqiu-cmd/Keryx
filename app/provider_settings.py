"""Local provider credential settings.

Keryx is a local-first tool.  Provider API keys are kept out of the browser,
out of ``.env`` and out of SQLite.  The vault is a JSON document encrypted
with Windows DPAPI for the current Windows user and saved as a ciphertext file
under ``data/``.  Only a short masked form is ever returned to the UI.

The PowerShell call receives the secret on stdin (never in the process command
line).  On platforms where Windows DPAPI is unavailable the settings page is
read-only and environment variables remain the supported source of keys.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import PROJECT_ROOT, Settings
from .llm_providers import PROVIDERS, LLMProvider, get_provider


class ProviderSettingsError(RuntimeError):
    """Base error for provider settings and local credential storage."""


class SecureStorageUnavailable(ProviderSettingsError):
    """The current runtime cannot reach Windows DPAPI for credential storage."""


class ProviderVaultError(ProviderSettingsError):
    """The encrypted vault exists but could not be read or decrypted."""


_VAULT_ENV = "KERYX_PROVIDER_VAULT"
_POWERSHELL_ENV = "KERYX_POWERSHELL"


def _vault_path() -> Path:
    override = (os.environ.get(_VAULT_ENV) or "").strip()
    if override:
        return Path(override).expanduser()
    return PROJECT_ROOT / "data" / "provider_credentials.dpapi"


def _powershell_path() -> str:
    configured = (os.environ.get(_POWERSHELL_ENV) or "").strip()
    if configured:
        return configured
    return shutil.which("powershell.exe") or shutil.which("powershell") or ""


def secure_storage_available() -> bool:
    """True when a Windows DPAPI helper can be invoked."""

    return bool(_powershell_path())


def _run_powershell(script: str, value_b64: str) -> str:
    executable = _powershell_path()
    if not executable:
        raise SecureStorageUnavailable("当前环境无法访问 Windows DPAPI。")
    try:
        completed = subprocess.run(
            [
                executable,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            input=value_b64,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SecureStorageUnavailable("当前环境无法访问 Windows DPAPI。") from exc
    output = (completed.stdout or "").strip()
    if completed.returncode != 0 or not output:
        raise SecureStorageUnavailable("Windows DPAPI 调用失败。")
    return output


_PROTECT_SCRIPT = (
    "$ErrorActionPreference='Stop'; "
    "Add-Type -AssemblyName System.Security; "
    "$b=[Convert]::FromBase64String([Console]::In.ReadToEnd().Trim()); "
    "$c=[Security.Cryptography.ProtectedData]::Protect("
    "$b,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); "
    "[Convert]::ToBase64String($c)"
)
_UNPROTECT_SCRIPT = (
    "$ErrorActionPreference='Stop'; "
    "Add-Type -AssemblyName System.Security; "
    "$c=[Convert]::FromBase64String([Console]::In.ReadToEnd().Trim()); "
    "$b=[Security.Cryptography.ProtectedData]::Unprotect("
    "$c,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); "
    "[Convert]::ToBase64String($b)"
)


def _protect_text(text: str) -> str:
    return _run_powershell(
        _PROTECT_SCRIPT,
        base64.b64encode(text.encode("utf-8")).decode("ascii"),
    )


def _unprotect_text(ciphertext: str) -> str:
    raw = _run_powershell(_UNPROTECT_SCRIPT, ciphertext)
    try:
        return base64.b64decode(raw).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProviderVaultError("本机凭据库内容无法解密。") from exc


def _blank_vault() -> dict:
    return {"version": 1, "active": "", "providers": {}}


def _normalise_vault(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ProviderVaultError("本机凭据库格式不正确。")
    providers = raw.get("providers")
    if not isinstance(providers, dict):
        providers = {}
    entries: dict[str, dict] = {}
    for provider_id, entry in providers.items():
        if provider_id not in PROVIDERS or not isinstance(entry, dict):
            continue
        api_key = str(entry.get("api_key") or "").strip()
        entries[str(provider_id)] = {
            "api_key": api_key,
            "model": str(entry.get("model") or "").strip(),
            "base_url": str(entry.get("base_url") or "").strip(),
            "api_style": str(entry.get("api_style") or "").strip(),
        }
    active = str(raw.get("active") or "").strip().lower()
    if active not in PROVIDERS:
        active = ""
    return {"version": 1, "active": active, "providers": entries}


def load_provider_vault(path: Path | None = None) -> dict:
    target = path or _vault_path()
    if not target.exists():
        return _blank_vault()
    if not secure_storage_available():
        raise SecureStorageUnavailable("当前环境无法访问 Windows DPAPI。")
    try:
        ciphertext = target.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ProviderVaultError("本机凭据库无法读取。") from exc
    if not ciphertext:
        return _blank_vault()
    try:
        decrypted = _unprotect_text(ciphertext)
        data = json.loads(decrypted)
    except ProviderVaultError:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        raise ProviderVaultError("本机凭据库内容无法解析。") from exc
    return _normalise_vault(data)


def save_provider_vault(vault: dict, path: Path | None = None) -> None:
    target = path or _vault_path()
    if not secure_storage_available():
        raise SecureStorageUnavailable("当前环境无法访问 Windows DPAPI。")
    normalised = _normalise_vault(vault)
    ciphertext = _protect_text(
        json.dumps(normalised, ensure_ascii=False, separators=(",", ":"))
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.tmp")
    try:
        temp.write_text(ciphertext + "\n", encoding="utf-8")
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, target)
    except OSError as exc:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise ProviderVaultError("本机凭据库无法写入。") from exc


def mask_secret(value: str) -> str:
    """Return a short, non-reversible-looking hint for UI display."""

    secret = str(value or "").strip()
    if not secret:
        return ""
    if len(secret) <= 12:
        return "••••••••"
    prefix = "sk-" if secret.startswith("sk-") else secret[:2]
    return f"{prefix}••••••••{secret[-4:]}"


def _same_host(left: str, right: str) -> bool:
    try:
        return (urlparse(left).hostname or "").lower() == (urlparse(right).hostname or "").lower()
    except Exception:
        return False


def env_key_for(settings: Settings, provider: LLMProvider) -> str:
    """Resolve a provider key from the environment-backed Settings."""

    key = str(settings.llm_provider_keys.get(provider.id) or "").strip()
    if not key and provider.local_api_key:
        key = provider.local_api_key
    if (
        not key
        and provider.base_url
        and _same_host(provider.base_url, settings.llm_base_url)
    ):
        key = str(settings.llm_api_key or "").strip()
    return key


def _saved_entry(vault: dict, provider: LLMProvider) -> dict:
    providers = vault.get("providers") if isinstance(vault.get("providers"), dict) else {}
    entry = providers.get(provider.id)
    return entry if isinstance(entry, dict) else {}


def _provider_source(
    vault: dict, base_settings: Settings, provider: LLMProvider
) -> tuple[bool, str, str]:
    """Return ``(configured, source, masked_key)`` without revealing a key."""

    saved = _saved_entry(vault, provider)
    saved_key = str(saved.get("api_key") or "").strip()
    if saved_key:
        return True, "vault", mask_secret(saved_key)
    if provider.local_api_key:
        return True, "local", ""
    env_key = env_key_for(base_settings, provider)
    if env_key:
        return True, "env", mask_secret(env_key)
    return False, "none", ""


def provider_settings_payload(
    current: Settings,
    base_settings: Settings,
    vault: dict,
    *,
    secure_storage: bool | None = None,
    storage_error: str = "",
) -> dict:
    """Build the safe API/UI representation of provider settings.

    Full keys are deliberately absent from this structure.
    """

    active = str(vault.get("active") or "") if isinstance(vault, dict) else ""
    if not active:
        active = (
            current._infer_provider_id(current.llm_base_url)
            or base_settings._infer_provider_id(base_settings.llm_base_url)
            or ""
        )
    providers: list[dict] = []
    for preset in PROVIDERS.values():
        saved = _saved_entry(vault, preset)
        configured, source, masked = _provider_source(vault, base_settings, preset)
        providers.append(
            {
                "id": preset.id,
                "label": preset.label,
                "base_url": str(saved.get("base_url") or preset.base_url),
                "model": str(saved.get("model") or preset.default_model),
                "default_model": preset.default_model,
                "api_style": str(saved.get("api_style") or preset.api_style),
                "configured": configured,
                "saved": bool(saved),
                "source": source,
                "masked_key": masked,
                "active": preset.id == active,
                "local": bool(preset.local_api_key),
                "notes": preset.notes,
                "notes_zh": preset.notes_zh,
                "docs_url": preset.docs_url,
                "api_key_envs": list(preset.api_key_envs),
            }
        )
    active_provider = next((item for item in providers if item["active"]), None)
    if active_provider is None:
        active_provider = next(
            (item for item in providers if item["id"] == active),
            providers[0] if providers else None,
        )
    if active_provider is None:
        active_provider = {
            "id": "",
            "label": "",
            "base_url": "",
            "default_model": "",
            "api_style": "openai",
            "configured": False,
            "source": "none",
            "masked_key": "",
            "local": False,
            "notes": "",
            "docs_url": "",
            "api_key_envs": [],
        }
    active_entry = _saved_entry(vault, get_provider(active)) if active else {}
    active_id = str(active_provider.get("id") or active or "")
    active_model = (
        str(active_entry.get("model") or "")
        if active_id == active and active_entry
        else ""
    ) or (
        current.llm_model
        if active_id and active_id == current._infer_provider_id(current.llm_base_url)
        else ""
    ) or str(active_provider.get("default_model") or "") or current.llm_model
    storage_available = bool(secure_storage) if secure_storage is not None else secure_storage_available()
    return {
        "secure_storage": storage_available,
        "storage_backend": "windows-dpapi" if storage_available else "unavailable",
        "storage_error": storage_error,
        "active_provider": active_id,
        "model": active_model,
        "base_url": str(active_provider.get("base_url") or current.llm_base_url),
        "api_style": str(active_provider.get("api_style") or current.llm_api_style),
        "source": str(active_provider.get("source") or "none"),
        "masked_key": str(active_provider.get("masked_key") or ""),
        "connection": {
            "provider": current.active_provider,
            "model": current.llm_model,
            "ready": current.any_llm_ready,
            "note": current.provider_note,
        },
        "providers": providers,
        "removed": False,
    }


def settings_with_saved_provider(
    base_settings: Settings, vault: dict
) -> Settings:
    """Apply the active saved provider on top of the environment settings."""

    active = str(vault.get("active") or "").strip().lower()
    preset = get_provider(active)
    if not preset:
        return base_settings
    entry = _saved_entry(vault, preset)
    key = str(entry.get("api_key") or "").strip() or env_key_for(base_settings, preset)
    if not key:
        return base_settings
    provider_keys = dict(base_settings.llm_provider_keys or {})
    for provider_id, value in (vault.get("providers") or {}).items():
        if isinstance(value, dict) and str(value.get("api_key") or "").strip():
            provider_keys[provider_id] = str(value["api_key"]).strip()
    provider_keys[preset.id] = key
    base_url = str(entry.get("base_url") or preset.base_url).rstrip("/")
    model = str(entry.get("model") or preset.default_model or base_settings.llm_model)
    api_style = str(entry.get("api_style") or preset.api_style or "openai").lower()
    return replace(
        base_settings,
        provider_requested="llm",
        llm_api_key=key,
        llm_base_url=base_url,
        llm_model=model,
        llm_provider_keys=provider_keys,
        llm_api_style=api_style if api_style in {"openai", "anthropic"} else "openai",
    )


def apply_saved_provider_settings(service, base_settings: Settings) -> Settings:
    """Load the vault and update the live service settings when possible.

    Failure to decrypt or reach DPAPI leaves the environment-based settings
    untouched; startup must not fail because a local credential store is
    unavailable.
    """

    try:
        vault = load_provider_vault()
    except ProviderSettingsError:
        return service.settings
    new_settings = settings_with_saved_provider(base_settings, vault)
    service.settings = new_settings
    if getattr(service, "llm", None) is not None:
        service.llm.settings = new_settings
    return new_settings


def validate_provider_fields(
    provider: LLMProvider,
    *,
    model: str = "",
    base_url: str = "",
    api_style: str = "",
) -> dict:
    chosen_model = str(model or provider.default_model or "").strip()
    chosen_base = str(base_url or provider.base_url or "").strip().rstrip("/")
    chosen_style = str(api_style or provider.api_style or "openai").strip().lower()
    if chosen_style not in {"openai", "anthropic"}:
        raise ProviderSettingsError("API 协议只支持 openai 或 anthropic。")
    parsed = urlparse(chosen_base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ProviderSettingsError("Base URL 必须是 http 或 https 地址。")
    if not chosen_model:
        raise ProviderSettingsError("模型名称不能为空。")
    return {
        "model": chosen_model,
        "base_url": chosen_base,
        "api_style": chosen_style,
    }


def save_provider_settings(
    provider_id: str,
    *,
    api_key: str = "",
    model: str = "",
    base_url: str = "",
    api_style: str = "",
) -> dict:
    """Persist a provider entry and make it the active provider."""

    provider = get_provider(provider_id)
    if provider is None:
        raise ProviderSettingsError("未知的模型提供商。")
    chosen = validate_provider_fields(
        provider, model=model, base_url=base_url, api_style=api_style
    )
    vault = load_provider_vault()
    existing = _saved_entry(vault, provider)
    submitted_key = str(api_key or "").strip()
    existing_key = str(existing.get("api_key") or "").strip()
    env_key = env_key_for(Settings.from_env(), provider)
    if submitted_key:
        saved_key = submitted_key
    elif existing_key:
        saved_key = existing_key
    elif env_key or provider.local_api_key:
        # Keep the environment key where it is; the vault stores only the
        # selected provider profile, not a copy of an environment secret.
        saved_key = ""
    else:
        raise ProviderSettingsError("请填写 API Key。")
    entry = {
        "model": chosen["model"],
        "base_url": chosen["base_url"],
        "api_style": chosen["api_style"],
    }
    if saved_key:
        entry["api_key"] = saved_key
    else:
        entry["api_key"] = ""
    providers = dict(vault.get("providers") or {})
    providers[provider.id] = entry
    vault = {"version": 1, "active": provider.id, "providers": providers}
    save_provider_vault(vault)
    return vault


def delete_provider_settings(provider_id: str) -> dict:
    provider = get_provider(provider_id)
    if provider is None:
        raise ProviderSettingsError("未知的模型提供商。")
    vault = load_provider_vault()
    providers = dict(vault.get("providers") or {})
    providers.pop(provider.id, None)
    active = str(vault.get("active") or "")
    if active == provider.id:
        active = ""
    vault = {"version": 1, "active": active, "providers": providers}
    save_provider_vault(vault)
    return vault


def resolve_test_provider(
    provider_id: str,
    *,
    api_key: str = "",
    model: str = "",
    base_url: str = "",
    api_style: str = "",
) -> dict:
    """Resolve an unsaved test request; never persists the supplied key."""

    provider = get_provider(provider_id)
    if provider is None:
        raise ProviderSettingsError("未知的模型提供商。")
    chosen = validate_provider_fields(
        provider, model=model, base_url=base_url, api_style=api_style
    )
    vault = load_provider_vault()
    saved = _saved_entry(vault, provider)
    key = (
        str(api_key or "").strip()
        or str(saved.get("api_key") or "").strip()
        or env_key_for(Settings.from_env(), provider)
    )
    if not key:
        raise ProviderSettingsError("请填写该提供商的 API Key。")
    return {
        "provider": provider,
        "api_key": key,
        "model": chosen["model"],
        "base_url": chosen["base_url"],
        "api_style": chosen["api_style"],
    }
