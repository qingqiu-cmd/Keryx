"""Chat client for OpenAI-compatible providers and Anthropic Messages.

Most providers (OpenAI, DeepSeek, OpenRouter, Qwen, local vLLM/Ollama, ...)
use the OpenAI Chat Completions protocol.  Anthropic uses a different
Messages payload, implemented here so a route can opt into it with
``provider: anthropic``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx

from .config import Settings


RETRYABLE_ERROR_KINDS = {
    "timeout",
    "network",
    "auth",
    "rate_limit",
    "server",
    "empty",
    "non_json",
    "json_parse",
    "schema",
    "missing_key",
    "bad_response",
}
NON_RETRYABLE_ERROR_KINDS = {"content_policy", "cancelled"}
MAX_RESPONSE_CHARS = 2_000_000
_CONTENT_POLICY_MARKERS = (
    "content policy",
    "content_policy",
    "content filter",
    "content_filter",
    "content moderation",
    "safety system",
    "policy violation",
    "usage polic",
    "violates our",
)


def _is_content_policy_refusal(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in _CONTENT_POLICY_MARKERS)


class LLMError(RuntimeError):
    """A friendly error raised for any failed model call.

    ``kind`` lets the service decide whether another route may be attempted.
    Missing configuration, timeouts, network errors, authentication failures,
    rate limits and malformed responses are retryable; cancellation and a
    provider's content-policy refusal are not.  A structured kind is also used
    by JSON/schema validation in the service.
    """

    def __init__(self, message: str, *, kind: str = "unknown", status_code: int | None = None):
        super().__init__(message)
        self.kind = kind
        self.status_code = status_code

    @property
    def retryable(self) -> bool:
        if self.kind in NON_RETRYABLE_ERROR_KINDS:
            return False
        if self.status_code is not None:
            return self.status_code in {401, 403, 429} or self.status_code >= 500
        return self.kind in RETRYABLE_ERROR_KINDS


@dataclass
class ChatResult:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    provider: str = ""


@dataclass
class StreamChunk:
    """A text delta or the final usage metadata of a streaming chat call."""

    text: str = ""
    done: bool = False
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    provider: str = ""
    stop_reason: str = ""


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
            raise LLMError(
                "未配置模型 API Key（或对应的任务路由/平台 Key），无法调用大模型。",
                kind="missing_key",
            )
        style = str(api_style or self.settings.llm_api_style or "openai").strip().lower()
        if style == "anthropic":
            if extra_body:
                raise LLMError(
                    "extra_body 目前只支持 OpenAI 兼容协议；Anthropic Messages 路由请去掉该字段。",
                    kind="configuration",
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
                "请检查网络、服务地址或调大超时时间。",
                kind="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务：{exc}", kind="network") from exc

        if response.status_code >= 400:
            detail = self._error_detail(response)
            raise self._status_error(response.status_code, detail)

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("模型服务返回了非 JSON 响应。", kind="non_json") from exc

        try:
            choice = data["choices"][0]
            message = choice["message"]
            content = message.get("content", "")
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(
                "模型响应缺少 choices[0].message.content。", kind="bad_response"
            ) from exc

        if str(choice.get("finish_reason") or "").lower() == "content_filter":
            raise LLMError(
                "模型因内容策略拒绝回答，未自动切换到其他模型。",
                kind="content_policy",
            )

        if isinstance(content, list):
            content = "".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise LLMError("模型返回了空内容。", kind="empty")
        if len(content) > MAX_RESPONSE_CHARS:
            raise LLMError(
                f"模型响应超过 {MAX_RESPONSE_CHARS} 字符，已拒绝继续处理。",
                kind="bad_response",
            )

        usage = data.get("usage") or {}
        return ChatResult(
            content=content.strip(),
            model=str(data.get("model") or model or self.settings.llm_model),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            provider=str(data.get("provider") or ""),
        )

    def probe(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        api_style: str = "openai",
    ) -> ChatResult:
        """Make one minimal request to validate a provider configuration.

        The settings page calls this instead of sending a free-form chat from
        an API route.  It still uses the same protocol/key handling as normal
        requests but is intentionally tiny and is never used for product
        generation.
        """

        return self.chat(
            system="You are a connectivity check. Reply with OK.",
            user="Reply with OK.",
            json_mode=False,
            max_tokens=4,
            temperature=0,
            model=model,
            base_url=base_url,
            api_key=api_key,
            api_style=api_style,
        )

    def stream_chat(
        self,
        *,
        system: str,
        user: str,
        json_mode: bool = False,
        max_tokens: int | None = None,
        temperature: float | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        api_style: str | None = None,
        proxy: str | None = None,
        extra_body: dict | None = None,
        include_usage: bool = True,
        cancel_event=None,
    ) -> Iterator[StreamChunk]:
        """Stream a chat completion.

        This is used by the optional plain-text chat stream.  It shares route
        and credential handling with :meth:`chat`; callers that need a JSON
        object continue to use :meth:`chat` and the service's schema gateway.
        """
        key = (api_key if api_key is not None else self.settings.llm_api_key).strip()
        if not key:
            raise LLMError(
                "未配置模型 API Key（或对应的任务路由/平台 Key），无法调用大模型。",
                kind="missing_key",
            )
        style = str(api_style or self.settings.llm_api_style or "openai").strip().lower()
        if style == "anthropic":
            if extra_body:
                raise LLMError(
                    "extra_body 目前只支持 OpenAI 兼容协议；Anthropic Messages 路由请去掉该字段。",
                    kind="configuration",
                )
            yield from self._anthropic_stream(
                system=system,
                user=user,
                json_mode=json_mode,
                max_tokens=max_tokens,
                temperature=temperature,
                model=model,
                base_url=base_url,
                api_key=key,
                proxy=proxy,
                cancel_event=cancel_event,
            )
            return
        yield from self._openai_stream(
            system=system,
            user=user,
            json_mode=json_mode,
            max_tokens=max_tokens,
            temperature=temperature,
            model=model,
            base_url=base_url,
            api_key=key,
            proxy=proxy,
            extra_body=extra_body,
            include_usage=include_usage,
            cancel_event=cancel_event,
        )

    def _openai_stream(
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
        extra_body: dict | None,
        include_usage: bool,
        cancel_event,
    ) -> Iterator[StreamChunk]:
        target = base_url or self.settings.llm_base_url
        url = f"{target.rstrip('/')}/chat/completions"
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
            "stream": True,
        }
        if include_usage:
            payload["stream_options"] = {"include_usage": True}
        if json_mode and self.settings.llm_json_mode:
            payload["response_format"] = {"type": "json_object"}
        if isinstance(extra_body, dict):
            blocked = {
                "model", "messages", "system", "stream", "temperature", "max_tokens",
                "stream_options",
            }
            for key, value in extra_body.items():
                if key not in blocked:
                    payload[key] = value
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": f"Keryx/{self.settings.version}",
        }
        content_parts: list[str] = []
        content_chars = 0
        model_name = model or self.settings.llm_model
        provider = ""
        prompt_tokens = 0
        completion_tokens = 0
        try:
            with httpx.Client(
                timeout=self.settings.llm_timeout,
                proxy=self._proxy_for(target, proxy),
            ) as client:
                with client.stream(
                    "POST", url, headers=headers, json=payload
                ) as response:
                    if response.status_code >= 400:
                        response.read()
                        detail = self._error_detail(response)
                        raise self._status_error(response.status_code, detail)
                    content_type = (response.headers.get("content-type") or "").lower()
                    if "application/json" in content_type:
                        data = response.json()
                        payload_data = data if isinstance(data, dict) else {}
                        model_name = str(payload_data.get("model") or model_name)
                        provider = str(payload_data.get("provider") or provider)
                        usage = payload_data.get("usage") or {}
                        prompt_tokens = int(usage.get("prompt_tokens") or 0)
                        completion_tokens = int(usage.get("completion_tokens") or 0)
                        choices = payload_data.get("choices") or []
                        content = ""
                        for choice in choices:
                            if not isinstance(choice, dict):
                                continue
                            if str(choice.get("finish_reason") or "").lower() == "content_filter":
                                raise LLMError(
                                    "模型因内容策略拒绝回答，未自动切换到其他模型。",
                                    kind="content_policy",
                                )
                            message = choice.get("message") or {}
                            part = message.get("content", "")
                            if isinstance(part, list):
                                part = "".join(
                                    str(item.get("text") or "")
                                    for item in part
                                    if isinstance(item, dict)
                                )
                            content += str(part or "")
                        if content:
                            content_chars += len(content)
                            if content_chars > MAX_RESPONSE_CHARS:
                                raise LLMError(
                                    f"模型流式响应超过 {MAX_RESPONSE_CHARS} 字符，已中止。",
                                    kind="bad_response",
                                )
                            content_parts.append(content)
                            yield StreamChunk(text=content, model=model_name, provider=provider)
                        if not content:
                            raise LLMError("模型返回了空内容。", kind="empty")
                        yield StreamChunk(
                            done=True,
                            model=model_name,
                            provider=provider,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                        )
                        return
                    for line in response.iter_lines():
                        if cancel_event is not None and cancel_event.is_set():
                            raise LLMError("请求已取消。", kind="cancelled")
                        line = (line or "").strip()
                        if not line or not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        try:
                            data = json.loads(raw)
                        except ValueError:
                            continue
                        if not isinstance(data, dict):
                            continue
                        if data.get("error"):
                            error = data.get("error")
                            detail = (
                                error.get("message") if isinstance(error, dict) else str(error)
                            )
                            raise LLMError(
                                f"模型流式响应报错：{str(detail)[:300]}", kind="bad_response"
                            )
                        model_name = str(data.get("model") or model_name)
                        provider = str(data.get("provider") or provider)
                        usage = data.get("usage") or {}
                        if isinstance(usage, dict):
                            if usage.get("prompt_tokens") is not None:
                                prompt_tokens = int(usage.get("prompt_tokens") or 0)
                            if usage.get("completion_tokens") is not None:
                                completion_tokens = int(usage.get("completion_tokens") or 0)
                        for choice in data.get("choices") or []:
                            if not isinstance(choice, dict):
                                continue
                            if str(choice.get("finish_reason") or "").lower() == "content_filter":
                                raise LLMError(
                                    "模型因内容策略拒绝回答，未自动切换到其他模型。",
                                    kind="content_policy",
                                )
                            delta = choice.get("delta") or {}
                            content = delta.get("content")
                            if isinstance(content, list):
                                content = "".join(
                                    str(item.get("text") or "")
                                    for item in content
                                    if isinstance(item, dict)
                                )
                            if content:
                                text = str(content)
                                content_chars += len(text)
                                if content_chars > MAX_RESPONSE_CHARS:
                                    raise LLMError(
                                        f"模型流式响应超过 {MAX_RESPONSE_CHARS} 字符，已中止。",
                                        kind="bad_response",
                                    )
                                content_parts.append(text)
                                yield StreamChunk(
                                    text=text,
                                    model=model_name,
                                    provider=provider,
                                )
            if not content_parts:
                raise LLMError("模型返回了空内容。", kind="empty")
            yield StreamChunk(
                done=True,
                model=model_name,
                provider=provider,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        except LLMError:
            raise
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"模型请求超时（{self.settings.llm_timeout:g} 秒），"
                "请检查网络、服务地址或调大超时时间。",
                kind="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务：{exc}", kind="network") from exc

    def _anthropic_stream(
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
        cancel_event,
    ) -> Iterator[StreamChunk]:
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
            "stream": True,
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "User-Agent": f"Keryx/{self.settings.version}",
        }
        content_parts: list[str] = []
        content_chars = 0
        model_name = model or self.settings.llm_model
        prompt_tokens = 0
        completion_tokens = 0
        stop_reason = ""
        try:
            with httpx.Client(
                timeout=self.settings.llm_timeout,
                proxy=self._proxy_for(target, proxy),
            ) as client:
                with client.stream(
                    "POST", url, headers=headers, json=payload
                ) as response:
                    if response.status_code >= 400:
                        response.read()
                        detail = self._error_detail(response)
                        raise self._status_error(response.status_code, detail)
                    content_type = (response.headers.get("content-type") or "").lower()
                    if "application/json" in content_type:
                        data = response.json()
                        data = data if isinstance(data, dict) else {}
                        model_name = str(data.get("model") or model_name)
                        usage = data.get("usage") or {}
                        prompt_tokens = int(usage.get("input_tokens") or 0)
                        completion_tokens = int(usage.get("output_tokens") or 0)
                        stop_reason = str(data.get("stop_reason") or "")
                        if stop_reason.lower() in {"refusal", "content_filter"}:
                            raise LLMError(
                                "模型因内容策略拒绝回答，未自动切换到其他模型。",
                                kind="content_policy",
                            )
                        content = "".join(
                            str(block.get("text") or "")
                            for block in data.get("content") or []
                            if isinstance(block, dict) and block.get("type", "text") == "text"
                        )
                        if not content:
                            raise LLMError("模型返回了空内容。", kind="empty")
                        if len(content) > MAX_RESPONSE_CHARS:
                            raise LLMError(
                                f"模型流式响应超过 {MAX_RESPONSE_CHARS} 字符，已中止。",
                                kind="bad_response",
                            )
                        yield StreamChunk(text=content, model=model_name)
                        yield StreamChunk(
                            done=True,
                            model=model_name,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            stop_reason=stop_reason,
                        )
                        return
                    for line in response.iter_lines():
                        if cancel_event is not None and cancel_event.is_set():
                            raise LLMError("请求已取消。", kind="cancelled")
                        line = (line or "").strip()
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw or raw == "[DONE]":
                            continue
                        try:
                            data = json.loads(raw)
                        except ValueError:
                            continue
                        if not isinstance(data, dict):
                            continue
                        event_type = str(data.get("type") or "")
                        if event_type == "message_start":
                            message = data.get("message") or {}
                            model_name = str(message.get("model") or model_name)
                            usage = message.get("usage") or {}
                            prompt_tokens = int(usage.get("input_tokens") or prompt_tokens or 0)
                        elif event_type == "content_block_delta":
                            delta = data.get("delta") or {}
                            text = delta.get("text")
                            if text:
                                content_chars += len(str(text))
                                if content_chars > MAX_RESPONSE_CHARS:
                                    raise LLMError(
                                        f"模型流式响应超过 {MAX_RESPONSE_CHARS} 字符，已中止。",
                                        kind="bad_response",
                                    )
                                content_parts.append(str(text))
                                yield StreamChunk(text=str(text), model=model_name)
                        elif event_type == "content_block_start":
                            block = data.get("content_block") or {}
                            text = block.get("text")
                            if text:
                                content_chars += len(str(text))
                                if content_chars > MAX_RESPONSE_CHARS:
                                    raise LLMError(
                                        f"模型流式响应超过 {MAX_RESPONSE_CHARS} 字符，已中止。",
                                        kind="bad_response",
                                    )
                                content_parts.append(str(text))
                                yield StreamChunk(text=str(text), model=model_name)
                        elif event_type == "message_delta":
                            delta = data.get("delta") or {}
                            stop_reason = str(delta.get("stop_reason") or stop_reason)
                            if stop_reason.lower() in {"refusal", "content_filter"}:
                                raise LLMError(
                                    "模型因内容策略拒绝回答，未自动切换到其他模型。",
                                    kind="content_policy",
                                )
                            usage = data.get("usage") or {}
                            if usage.get("output_tokens") is not None:
                                completion_tokens = int(usage.get("output_tokens") or 0)
                        elif event_type == "error":
                            error = data.get("error") or data
                            detail = (
                                error.get("message") if isinstance(error, dict) else str(error)
                            )
                            raise LLMError(
                                f"模型流式响应报错：{str(detail)[:300]}", kind="bad_response"
                            )
                        elif event_type == "message_stop":
                            break
            if not content_parts:
                raise LLMError("模型返回了空内容。", kind="empty")
            yield StreamChunk(
                done=True,
                model=model_name,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                stop_reason=stop_reason,
            )
        except LLMError:
            raise
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"模型请求超时（{self.settings.llm_timeout:g} 秒），"
                "请检查网络、代理或调大超时时间。",
                kind="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务：{exc}", kind="network") from exc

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
                "请检查网络、代理或调大超时时间。",
                kind="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"无法连接模型服务：{exc}", kind="network") from exc
        if response.status_code >= 400:
            detail = self._error_detail(response)
            raise self._status_error(response.status_code, detail)
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("模型服务返回了非 JSON 响应。", kind="non_json") from exc
        if str(data.get("stop_reason") or "").lower() in {"refusal", "content_filter"}:
            raise LLMError(
                "模型因内容策略拒绝回答，未自动切换到其他模型。",
                kind="content_policy",
            )
        blocks = data.get("content") or []
        content = "".join(
            str(block.get("text") or "")
            for block in blocks
            if isinstance(block, dict) and block.get("type", "text") == "text"
        )
        if not content.strip():
            raise LLMError("模型返回了空内容。", kind="empty")
        if len(content) > MAX_RESPONSE_CHARS:
            raise LLMError(
                f"模型响应超过 {MAX_RESPONSE_CHARS} 字符，已拒绝继续处理。",
                kind="bad_response",
            )
        usage = data.get("usage") or {}
        return ChatResult(
            content=content.strip(),
            model=str(data.get("model") or model or self.settings.llm_model),
            prompt_tokens=int(usage.get("input_tokens") or 0),
            completion_tokens=int(usage.get("output_tokens") or 0),
        )

    @staticmethod
    def _status_error(status_code: int, detail: str) -> LLMError:
        if _is_content_policy_refusal(detail):
            kind = "content_policy"
        elif status_code in {401, 403}:
            kind = "auth"
        elif status_code == 429:
            kind = "rate_limit"
        elif status_code >= 500:
            kind = "server"
        else:
            kind = "http"
        return LLMError(
            f"模型服务返回 HTTP {status_code}：{detail}",
            kind=kind,
            status_code=status_code,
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
