"""Chat client for OpenAI-compatible providers and Anthropic Messages.

Most providers (OpenAI, DeepSeek, OpenRouter, Qwen, local vLLM/Ollama, ...)
use the OpenAI Chat Completions protocol.  Anthropic uses a different
Messages payload, implemented here so a route can opt into it with
``provider: anthropic``.
"""

from __future__ import annotations

from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx

from .config import Settings


class LLMError(RuntimeError):
    """A friendly error raised for any failed model call."""


@dataclass
class ChatResult:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    provider: str = ""


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def chat(
        self,
        *,
        system: str,
        user: str,
        json_mode: bool = True,
        max_tokens: int | None = None,
        temperature: float | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        api_style: str | None = None,
        proxy: str | None = None,
        extra_body: dict | None = None,
    ) -> ChatResult:
        key = (api_key if api_key is not None else self.settings.llm_api_key).strip()
        if not key:
            raise LLMError("未配置模型 API Key（或对应的任务路由/平台 Key），无法调用大模型。")
        style = str(api_style or self.settings.llm_api_style or "openai").strip().lower()
        if style == "anthropic":
            if extra_body:
                raise LLMError(
                    "extra_body 目前只支持 OpenAI 兼容协议；Anthropic Messages 路由请去掉该字段。"
                )
            return self._anthropic_chat(
                system=system,
                user=user,
                json_mode=json_mode,
                max_tokens=max_tokens,
                temperature=temperature,
                model=model,
                base_url=base_url,
                api_key=key,
                proxy=proxy,
            )

        payload: dict = {
            "model": model or self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": (
                self.settings.llm_temperature if temperature is None else temperature
            ),
            "max_tokens": max_tokens or self.settings.llm_max_tokens,
            "stream": False,
        }
        use_json_mode = bool(json_mode and self.settings.llm_json_mode)
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}
        if isinstance(extra_body, dict):
            # Provider-specific request extensions (for example OpenRouter's
            # {"provider": {"only": ["anthropic"], "allow_fallbacks": false}}).
            # Core request fields are controlled by the route and are not
            # overridden by arbitrary JSON from .env.
            blocked = {"model", "messages", "system", "stream", "temperature", "max_tokens"}
            for key, value in extra_body.items():
                if key not in blocked:
                    payload[key] = value

        try:
            response = self._post(payload, base_url=base_url, api_key=key, proxy=proxy)
            if response.status_code in {400, 422} and use_json_mode:
                # Some OpenAI-compatible servers do not implement
                # response_format. Retry once in plain chat mode.
                payload.pop("response_format", None)
                response = self._post(payload, base_url=base_url, api_key=key, proxy=proxy)
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"模型请求超时（{self.settings.llm_timeout:g} 秒），"
                "请检查网络、服务地址或调大超时时间。"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务：{exc}") from exc

        if response.status_code >= 400:
            detail = self._error_detail(response)
            raise LLMError(f"模型服务返回 HTTP {response.status_code}：{detail}")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("模型服务返回了非 JSON 响应。") from exc

        try:
            message = data["choices"][0]["message"]
            content = message.get("content", "")
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("模型响应缺少 choices[0].message.content。") from exc

        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise LLMError("模型返回了空内容。")

        usage = data.get("usage") or {}
        return ChatResult(
            content=content.strip(),
            model=str(data.get("model") or model or self.settings.llm_model),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            provider=str(data.get("provider") or ""),
        )

    def _proxy_for(self, base_url: str, proxy: str | None) -> str | None:
        """Use the configured proxy for remote hosts, never for local services."""
        value = str(proxy if proxy is not None else self.settings.llm_proxy or "").strip()
        if not value:
            return None
        host = (urlparse(base_url).hostname or "").lower()
        if host == "localhost" or host.endswith(".local"):
            return None
        try:
            address = ip_address(host)
            if address.is_private or address.is_loopback or address.is_link_local:
                return None
        except ValueError:
            pass
        return value

    def _post(
        self,
        payload: dict,
        base_url: str | None = None,
        api_key: str | None = None,
        proxy: str | None = None,
    ) -> httpx.Response:
        target = base_url or self.settings.llm_base_url
        url = f"{target.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key or self.settings.llm_api_key}",
            "Content-Type": "application/json",
            "User-Agent": f"Keryx/{self.settings.version}",
        }
        with httpx.Client(
            timeout=self.settings.llm_timeout,
            proxy=self._proxy_for(target, proxy),
        ) as client:
            return client.post(url, headers=headers, json=payload)

    def _anthropic_chat(
        self,
        *,
        system: str,
        user: str,
        json_mode: bool,
        max_tokens: int | None,
        temperature: float | None,
        model: str | None,
        base_url: str | None,
        api_key: str,
        proxy: str | None,
    ) -> ChatResult:
        target = (base_url or "https://api.anthropic.com/v1").rstrip("/")
        if target.endswith("/messages"):
            url = target
        elif target.endswith("/v1"):
            url = f"{target}/messages"
        else:
            url = f"{target}/v1/messages"
        system_prompt = system
        if json_mode:
            system_prompt += (
                "\n\nResponse format: return only one valid JSON object. "
                "Do not wrap it in Markdown or add prose."
            )
        payload = {
            "model": model or self.settings.llm_model,
            "max_tokens": max_tokens or self.settings.llm_max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user}],
            "temperature": (
                self.settings.llm_temperature if temperature is None else temperature
            ),
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "User-Agent": f"Keryx/{self.settings.version}",
        }
        try:
            with httpx.Client(
                timeout=self.settings.llm_timeout,
                proxy=self._proxy_for(target, proxy),
            ) as client:
                response = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"模型请求超时（{self.settings.llm_timeout:g} 秒），"
                "请检查网络、代理或调大超时时间。"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务：{exc}") from exc
        if response.status_code >= 400:
            detail = self._error_detail(response)
            raise LLMError(f"模型服务返回 HTTP {response.status_code}：{detail}")
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("模型服务返回了非 JSON 响应。") from exc
        blocks = data.get("content") or []
        content = "".join(
            str(block.get("text") or "")
            for block in blocks
            if isinstance(block, dict) and block.get("type", "text") == "text"
        )
        if not content.strip():
            raise LLMError("模型返回了空内容。")
        usage = data.get("usage") or {}
        return ChatResult(
            content=content.strip(),
            model=str(data.get("model") or model or self.settings.llm_model),
            prompt_tokens=int(usage.get("input_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
        )

    @staticmethod
    def _error_detail(response: httpx.Response, limit: int = 360) -> str:
        try:
            body = response.json()
            error = body.get("error")
            if isinstance(error, dict):
                text = str(error.get("message") or error)
            else:
                text = str(error or body)
        except ValueError:
            text = response.text
        text = " ".join(text.split())
        return text[:limit] + ("…" if len(text) > limit else "")
