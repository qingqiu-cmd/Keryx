"""OpenAI-compatible chat client.

The client only needs one endpoint (``/chat/completions``), which means the
same code works with OpenAI, DeepSeek, Qwen, a local vLLM/Ollama server and
most other providers that expose a compatible API.
"""

from __future__ import annotations

from dataclasses import dataclass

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
    ) -> ChatResult:
        key = (api_key if api_key is not None else self.settings.llm_api_key).strip()
        if not key:
            raise LLMError("未配置模型 API Key（或对应的任务路由 Key），无法调用大模型。")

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

        try:
            response = self._post(payload, base_url=base_url, api_key=key)
            if response.status_code in {400, 422} and use_json_mode:
                # Some OpenAI-compatible servers do not implement
                # response_format. Retry once in plain chat mode.
                payload.pop("response_format", None)
                response = self._post(payload, base_url=base_url, api_key=key)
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
        )

    def _post(
        self, payload: dict, base_url: str | None = None, api_key: str | None = None
    ) -> httpx.Response:
        url = f"{(base_url or self.settings.llm_base_url).rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key or self.settings.llm_api_key}",
            "Content-Type": "application/json",
            "User-Agent": f"Keryx/{self.settings.version}",
        }
        with httpx.Client(timeout=self.settings.llm_timeout) as client:
            return client.post(url, headers=headers, json=payload)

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
