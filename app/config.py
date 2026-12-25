"""Application configuration.

The project deliberately keeps configuration dependency-free: a tiny
``.env`` loader is enough for a local project and avoids one more
package for beginners to install.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from .llm_providers import PROVIDERS, get_provider, provider_catalog

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    """Load simple KEY=VALUE pairs without overriding real environment vars."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_env_file(PROJECT_ROOT / ".env")


def _env_value(name: str) -> str | None:
    """Read KERYX_* and preserve MOTO_* as a legacy alias."""
    candidates = [name]
    if name.startswith("KERYX_"):
        candidates.append("MOTO_" + name[len("KERYX_"):])
    for candidate in candidates:
        value = os.environ.get(candidate)
        if value not in (None, ""):
            return value
    return None


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = _env_value(name)
        if value not in (None, ""):
            return value
    return default


def _env_bool(name: str, default: bool) -> bool:
    value = _env_value(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env_value(name) or "")
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env_value(name) or "")
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "Keryx"
    version: str = "2.12.2"
    provider_requested: str = "auto"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_model_fast: str = ""
    llm_routes: dict = field(default_factory=dict)
    llm_provider_keys: dict = field(default_factory=dict)
    llm_api_style: str = "openai"
    llm_proxy: str = ""
    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    embedding_enabled: bool = True
    embedding_model_path: str = ""
    embedding_tokenizer_path: str = ""
    reranker_enabled: bool = False
    fim_enabled: bool = True
    fim_base_url: str = "http://127.0.0.1:11434"
    fim_model: str = "qwen2.5-coder:3b"
    fim_timeout: float = 12.0
    fim_max_tokens: int = 128
    fim_temperature: float = 0.2
    fim_context_chars: int = 6000
    llm_timeout: float = 60.0
    llm_max_tokens: int = 8192
    llm_temperature: float = 0.2
    llm_json_mode: bool = True
    database_path: Path = PROJECT_ROOT / "data" / "keryx.db"
    static_dir: Path = PROJECT_ROOT / "app" / "static"
    vivado_home: str = "/mnt/e/Xilinx/Vivado/Vivado/2024.2"
    vivado_project_roots: tuple[str, ...] = ("/mnt/d/CPU_Design",)
    vivado_cmd: str = "cmd.exe"
    vivado_timeout_seconds: float = 180.0
    vivado_run_enabled: bool = True

    @property
    def llm_ready(self) -> bool:
        key = self.llm_api_key.strip()
        if not key:
            return False
        # The example file uses a visible placeholder. Treat it as "not
        # configured" so copying .env.example does not look like a live key.
        if key.lower() in {"sk-your-key-here", "your-api-key", "your_api_key", "replace-me", "changeme"}:
            return False
        return True

    def model_for(self, task: str) -> str:
        """Choose the model for a task; a route may name a provider preset."""
        route = self.llm_routes.get(task) if isinstance(self.llm_routes, dict) else None
        if isinstance(route, dict):
            if str(route.get("model") or "").strip():
                return str(route["model"]).strip()
            provider = get_provider(route.get("provider"))
            if provider and provider.default_model:
                return provider.default_model
        if task in {"complete", "completion"} and self.llm_model_fast:
            return self.llm_model_fast
        return self.llm_model

    @staticmethod
    def _same_host(left: str, right: str) -> bool:
        try:
            return (urlparse(left).hostname or "").lower() == (urlparse(right).hostname or "").lower()
        except Exception:
            return False

    def route_for(self, task: str) -> dict:
        route = self.llm_routes.get(task) if isinstance(self.llm_routes, dict) else None
        route = route if isinstance(route, dict) else {}
        provider = get_provider(route.get("provider"))
        base_url = str(
            route.get("base_url")
            or (provider.base_url if provider else "")
            or self.llm_base_url
        ).rstrip("/")
        api_style = str(
            route.get("api_style")
            or (provider.api_style if provider else "")
            or self.llm_api_style
        ).strip().lower()
        if api_style not in {"openai", "anthropic"}:
            api_style = "openai"
        api_key = str(route.get("api_key") or "")
        if not api_key and provider:
            api_key = str(self.llm_provider_keys.get(provider.id) or provider.local_api_key or "")
            # A route to the same host as the global default may reuse the
            # global key.  A route to a different provider never receives a
            # key that was configured for another host.
            if not api_key and self._same_host(provider.base_url, self.llm_base_url):
                api_key = self.llm_api_key
        if not api_key and not provider:
            api_key = self.llm_api_key
        extra_body = route.get("extra_body")
        return {
            "model": self.model_for(task),
            "base_url": base_url,
            "api_key": api_key,
            "api_style": api_style,
            "provider": provider.id if provider else "",
            "proxy": str(route.get("proxy") or self.llm_proxy or ""),
            "extra_body": extra_body if isinstance(extra_body, dict) else {},
        }

    @property
    def any_llm_ready(self) -> bool:
        if self.llm_ready:
            return True
        if not isinstance(self.llm_routes, dict):
            return False
        for route in self.llm_routes.values():
            if not isinstance(route, dict):
                continue
            if str(route.get("api_key") or "").strip():
                return True
            provider = get_provider(route.get("provider"))
            if provider:
                if str(self.llm_provider_keys.get(provider.id) or provider.local_api_key or "").strip():
                    return True
                if self._same_host(provider.base_url, self.llm_base_url) and self.llm_ready:
                    return True
        return False

    def provider_catalog(self) -> list[dict]:
        """Safe provider metadata for the health endpoint (no key values)."""
        return provider_catalog(self)

    @property
    def active_provider(self) -> str:
        """The provider that will actually be used for the next request."""
        if self.provider_requested == "offline":
            return "offline"
        if self.provider_requested in {"llm", "auto"} and self.any_llm_ready:
            return "llm"
        return "offline"

    @property
    def provider_note(self) -> str:
        if self.active_provider == "llm":
            return f"已连接大模型服务：{self.llm_model}"
        if self.provider_requested == "llm" and not self.llm_ready:
            return "请求使用大模型，但未配置 API Key，已自动使用离线演示引擎。"
        return "离线演示模式：无需 API Key，使用内置模板与静态规则。"

    @classmethod
    def from_env(cls) -> "Settings":
        provider = _env("KERYX_PROVIDER", default="auto").strip().lower()
        if provider not in {"auto", "llm", "offline"}:
            provider = "auto"

        base_url = _env(
            "KERYX_LLM_BASE_URL",
            "OPENAI_BASE_URL",
            default="https://api.openai.com/v1",
        )
        api_style = _env("KERYX_LLM_API_STYLE", default="openai").strip().lower()
        if api_style not in {"openai", "anthropic"}:
            api_style = "openai"
        proxy = _env("KERYX_LLM_PROXY", default="").strip()
        model = _env("KERYX_LLM_MODEL", "OPENAI_MODEL", default="gpt-4o-mini")
        model_fast = _env("KERYX_LLM_MODEL_FAST", "OPENAI_MODEL_FAST", default="")
        embedding_model = _env("KERYX_EMBEDDING_MODEL", default="BAAI/bge-small-zh-v1.5")
        embedding_enabled = _env_bool("KERYX_EMBEDDING_ENABLED", True)
        embedding_model_path = _env("KERYX_EMBEDDING_MODEL_PATH", default="")
        embedding_tokenizer_path = _env("KERYX_EMBEDDING_TOKENIZER_PATH", default="")
        reranker_enabled = _env_bool("KERYX_RERANKER_ENABLED", False)
        api_key = _env("KERYX_LLM_API_KEY", "OPENAI_API_KEY", default="")
        db_raw = _env("KERYX_DB_PATH", default="data/keryx.db")
        db_path = Path(db_raw)
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path
        vivado_roots_raw = _env("KERYX_VIVADO_ROOTS", default="/mnt/d/CPU_Design")
        vivado_roots = tuple(
            item.strip()
            for item in vivado_roots_raw.replace(";", ",").split(",")
            if item.strip()
        ) or ("/mnt/d/CPU_Design",)
        vivado_home = _env(
            "KERYX_VIVADO_HOME",
            default="/mnt/e/Xilinx/Vivado/Vivado/2024.2",
        )
        provider_keys: dict[str, str] = {}
        for preset in PROVIDERS.values():
            if not preset.api_key_envs:
                continue
            value = _env(*preset.api_key_envs, default="").strip()
            if value:
                provider_keys[preset.id] = value
        routes_raw = _env("KERYX_LLM_ROUTES", default="")
        llm_routes: dict = {}
        if routes_raw:
            try:
                parsed = json.loads(routes_raw)
                if isinstance(parsed, dict):
                    for task_name, value in parsed.items():
                        if not isinstance(value, dict):
                            continue
                        route = {
                            key: str(value.get(key) or "").strip()
                            for key in (
                                "model",
                                "base_url",
                                "api_key",
                                "provider",
                                "api_style",
                                "proxy",
                            )
                        }
                        if not route.get("api_style") and value.get("style"):
                            route["api_style"] = str(value.get("style") or "").strip()
                        extra_body = value.get("extra_body")
                        if isinstance(extra_body, dict) and extra_body:
                            route["extra_body"] = extra_body
                        if any(route.values()):
                            llm_routes[str(task_name)] = route
            except Exception:
                llm_routes = {}

        return cls(
            provider_requested=provider,
            llm_api_key=api_key.strip(),
            llm_base_url=base_url.rstrip("/"),
            llm_model=model.strip(),
            llm_model_fast=model_fast.strip(),
            llm_routes=llm_routes,
            llm_provider_keys=provider_keys,
            llm_api_style=api_style,
            llm_proxy=proxy,
            embedding_model=embedding_model.strip(),
            embedding_enabled=embedding_enabled,
            embedding_model_path=embedding_model_path.strip(),
            embedding_tokenizer_path=embedding_tokenizer_path.strip(),
            reranker_enabled=reranker_enabled,
            fim_enabled=_env_bool("KERYX_FIM_ENABLED", True),
            fim_base_url=_env("KERYX_FIM_BASE_URL", "OLLAMA_BASE_URL", default="http://127.0.0.1:11434").rstrip("/"),
            fim_model=_env("KERYX_FIM_MODEL", "OLLAMA_MODEL", default="qwen2.5-coder:3b").strip(),
            fim_timeout=_env_float("KERYX_FIM_TIMEOUT", 12.0),
            fim_max_tokens=_env_int("KERYX_FIM_MAX_TOKENS", 128),
            fim_temperature=_env_float("KERYX_FIM_TEMPERATURE", 0.2),
            fim_context_chars=_env_int("KERYX_FIM_CONTEXT_CHARS", 6000),
            llm_timeout=_env_float("KERYX_LLM_TIMEOUT", 60.0),
            llm_max_tokens=_env_int("KERYX_LLM_MAX_TOKENS", 8192),
            llm_temperature=_env_float("KERYX_LLM_TEMPERATURE", 0.2),
            llm_json_mode=_env_bool("KERYX_LLM_JSON_MODE", True),
            database_path=db_path,
            static_dir=PROJECT_ROOT / "app" / "static",
            vivado_home=vivado_home,
            vivado_project_roots=vivado_roots,
            vivado_cmd=_env("KERYX_VIVADO_CMD", default="cmd.exe"),
            vivado_timeout_seconds=_env_float("KERYX_VIVADO_TIMEOUT", 180.0),
            vivado_run_enabled=_env_bool("KERYX_VIVADO_RUN_ENABLED", True),
        )


settings = Settings.from_env()
