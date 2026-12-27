"""Fill-in-the-middle completion through a local Ollama server.

The completion model is expected to be Qwen2.5-Coder (3B/7B), which uses the
``<|fim_prefix|>``, ``<|fim_suffix|>`` and ``<|fim_middle|>`` special tokens.
The prompt is deliberately raw: Ollama must not apply a chat template to FIM
special tokens.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

from .config import Settings


class FimError(RuntimeError):
    """Raised when the local FIM model cannot return a completion."""

    def __init__(self, message: str, *, cancelled: bool = False) -> None:
        super().__init__(message)
        self.cancelled = cancelled


@dataclass
class FimResult:
    text: str
    model: str


@dataclass
class FimStreamChunk:
    text: str = ""
    done: bool = False
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0


def build_fim_prompt(
    prefix: str,
    suffix: str,
    context: str = "",
    file_path: str = "",
    language: str = "",
) -> str:
    header = []
    if file_path:
        header.append(f"# file: {file_path}")
    if language:
        header.append(f"# language: {language}")
    head = "\n".join(header)
    if head:
        head += "\n"
    if context:
        head += "# retrieved project context\n" + context + "\n# end of retrieved context\n"
    return f"<|fim_prefix|>{head}{prefix}<|fim_suffix|>{suffix}<|fim_middle|>"


_FENCED_BLOCK = re.compile(r"```[^\n]*\r?\n(.*?)```", re.S)
_EXPLANATION_PREFIX = re.compile(
    r"^\s*(?:here(?:'s| is)|sure!?|certainly!?|below is|the (?:function|method|code|completion)|"
    r"this (?:function|method|code|completion|is)|to (?:complete|implement|finish)|"
    r"i (?:can|would|have)|explanation|note:|以下是|这是|这段|这里|下面的|解释)",
    re.I,
)
MAX_FIM_CHARS = 200_000

_CODE_RE = re.compile(
    r"[;{}=()\[\]]|=>|\b(?:def|class|function|return|if|for|while|import|from|const|let|var|"
    r"public|private|static|#include|module|always|assign)\b|\n[ \t]{2,}"
)


def clean_completion(text: str, suffix: str = "") -> str:
    text = (text or "").replace("<|fim_prefix|>", "")
    text = text.replace("<|fim_suffix|>", "").replace("<|fim_middle|>", "")
    text = text.replace("<|endoftext|>", "").replace("<|im_end|>", "")
    # Some checkpoints wrap the inserted code in a Markdown fence. Extract the
    # block instead of returning the explanation before the opening fence.
    fenced = _FENCED_BLOCK.search(text)
    if fenced:
        text = fenced.group(1)
    elif "```" in text:
        # A stray closing fence is common when the model finished a block.
        text = text.split("```", 1)[0]
    if suffix and suffix in text:
        text = text.split(suffix, 1)[0]
    # Keep indentation; only drop trailing blank lines.
    return text.rstrip()


def looks_like_explanation(text: str) -> bool:
    """Return True for prose that must not be inserted into the editor.

    The 3B FIM checkpoint occasionally ignores the raw FIM format and starts
    explaining the solution.  Checking only for English is not enough: the
    same failure appears in Chinese.  Comments are deliberately allowed.
    """
    stripped = (text or "").strip()
    if not stripped:
        return False
    first = stripped.splitlines()[0].lstrip()
    if first.startswith(("#", "//", "/*", "*", "--", ";")):
        return False
    if _EXPLANATION_PREFIX.match(stripped):
        return True
    if _CODE_RE.search(stripped):
        return False
    return len(re.findall(r"[.!?。！？]", stripped)) >= 2


class FimClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._checked_at = 0.0
        self._available = False
        self._last_error = ""
        self._models: list[str] = []
        self._warmed_at = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.settings.fim_enabled and self.settings.fim_model)

    def available(self, force: bool = False) -> bool:
        if not self.enabled:
            return False
        now = time.monotonic()
        if not force and now - self._checked_at < 30.0:
            return self._available
        self._checked_at = now
        try:
            response = httpx.get(
                f"{self.settings.fim_base_url}/api/tags",
                timeout=min(1.5, self.settings.fim_timeout),
            )
            response.raise_for_status()
            payload = response.json()
            self._models = [
                str(item.get("name") or "") for item in payload.get("models", [])
            ]
            configured = self.settings.fim_model.lower()
            self._available = any(
                name.lower() == configured
                or name.lower().split(":")[0] == configured.split(":")[0]
                for name in self._models
            )
            self._last_error = "" if self._available else f"Ollama 没有模型 {self.settings.fim_model}。"
        except Exception as exc:
            self._available = False
            self._last_error = f"{type(exc).__name__}: {exc}"
        return self._available

    def info(self) -> dict:
        return {
            "enabled": self.enabled,
            "base_url": self.settings.fim_base_url,
            "model": self.settings.fim_model,
            "timeout": self.settings.fim_timeout,
            "keep_alive": self.settings.fim_keep_alive,
            "warm_on_start": self.settings.fim_warm_on_start,
            "available": self._available,
            "models": self._models,
            "error": self._last_error,
        }

    def warm(self) -> None:
        """Ask Ollama to load the FIM model before the first interactive edit."""
        now = time.monotonic()
        if now - self._warmed_at < 60.0:
            return
        self._warmed_at = now
        if not self.enabled:
            return
        try:
            response = httpx.post(
                f"{self.settings.fim_base_url}/api/generate",
                json={
                    "model": self.settings.fim_model,
                    "prompt": "<|fim_prefix|><|fim_suffix|><|fim_middle|>",
                    "raw": True,
                    "stream": False,
                    "keep_alive": self.settings.fim_keep_alive,
                    "options": {"num_predict": 1, "temperature": 0},
                },
                timeout=self.settings.fim_timeout,
            )
            if response.status_code < 400:
                self._available = True
                self._checked_at = time.monotonic()
        except Exception:
            pass

    def stream_complete(
        self,
        prefix: str,
        suffix: str,
        context: str = "",
        file_path: str = "",
        language: str = "",
        max_tokens: int | None = None,
        cancel_event=None,
    ) -> Iterator[FimStreamChunk]:
        """Yield raw Ollama FIM tokens; the service cleans and caches them."""
        if not self.enabled:
            raise FimError("FIM 补全已关闭。")
        prompt = build_fim_prompt(prefix, suffix, context, file_path, language)
        payload = {
            "model": self.settings.fim_model,
            "prompt": prompt,
            "raw": True,
            "stream": True,
            "keep_alive": self.settings.fim_keep_alive,
            "options": {
                "temperature": self.settings.fim_temperature,
                "num_predict": max_tokens or self.settings.fim_max_tokens,
                "stop": [
                    "<|fim_prefix|>",
                    "<|fim_suffix|>",
                    "<|fim_middle|>",
                    "<|endoftext|>",
                    "<|im_end|>",
                ],
            },
        }
        content_parts: list[str] = []
        content_chars = 0
        model = self.settings.fim_model
        done_seen = False
        try:
            with httpx.Client(timeout=self.settings.fim_timeout) as client:
                with client.stream(
                    "POST",
                    f"{self.settings.fim_base_url}/api/generate",
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        response.read()
                        raise FimError(
                            f"FIM 模型返回 HTTP {response.status_code}：{response.text[:300]}"
                        )
                    for line in response.iter_lines():
                        if cancel_event is not None and cancel_event.is_set():
                            raise FimError("FIM 补全已取消。", cancelled=True)
                        line = (line or "").strip()
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except ValueError:
                            continue
                        if not isinstance(data, dict):
                            continue
                        if data.get("error"):
                            raise FimError(f"FIM 模型返回错误：{str(data['error'])[:300]}")
                        text = data.get("response")
                        if text:
                            content_chars += len(str(text))
                            if content_chars > MAX_FIM_CHARS:
                                raise FimError(
                                    f"FIM 补全超过 {MAX_FIM_CHARS} 字符，已中止。"
                                )
                            content_parts.append(str(text))
                            yield FimStreamChunk(
                                text=str(text),
                                model=str(data.get("model") or model),
                            )
                        if data.get("done"):
                            done_seen = True
                            model = str(data.get("model") or model)
                            yield FimStreamChunk(
                                done=True,
                                model=model,
                                prompt_tokens=int(data.get("prompt_eval_count") or 0),
                                completion_tokens=int(data.get("eval_count") or 0),
                            )
                            break
            if not content_parts:
                raise FimError("FIM 模型返回空补全。")
            if not done_seen:
                yield FimStreamChunk(done=True, model=model)
        except FimError:
            raise
        except httpx.TimeoutException as exc:
            raise FimError("FIM 模型请求超时。") from exc
        except httpx.HTTPError as exc:
            raise FimError(f"无法连接 FIM 模型：{exc}") from exc
        self._available = True
        self._checked_at = time.monotonic()

    def complete(
        self,
        prefix: str,
        suffix: str,
        context: str = "",
        file_path: str = "",
        language: str = "",
        max_tokens: int | None = None,
    ) -> FimResult:
        if not self.enabled:
            raise FimError("FIM 补全已关闭。")
        prompt = build_fim_prompt(prefix, suffix, context, file_path, language)
        payload = {
            "model": self.settings.fim_model,
            "prompt": prompt,
            "raw": True,
            "stream": False,
            "keep_alive": self.settings.fim_keep_alive,
            "options": {
                "temperature": self.settings.fim_temperature,
                "num_predict": max_tokens or self.settings.fim_max_tokens,
                "stop": [
                    "<|fim_prefix|>",
                    "<|fim_suffix|>",
                    "<|fim_middle|>",
                    "<|endoftext|>",
                    "<|im_end|>",
                ],
            },
        }
        try:
            response = httpx.post(
                f"{self.settings.fim_base_url}/api/generate",
                json=payload,
                timeout=self.settings.fim_timeout,
            )
        except httpx.TimeoutException as exc:
            raise FimError("FIM 模型请求超时。") from exc
        except httpx.HTTPError as exc:
            raise FimError(f"无法连接 FIM 模型：{exc}") from exc
        if response.status_code >= 400:
            detail = response.text[:300]
            raise FimError(f"FIM 模型返回 HTTP {response.status_code}：{detail}")
        try:
            payload = response.json()
        except Exception as exc:
            raise FimError("FIM 模型返回的不是 JSON。") from exc
        text = clean_completion(str(payload.get("response") or ""), suffix)
        if looks_like_explanation(text):
            raise FimError("FIM 模型返回了说明文字，而不是可插入代码。")
        if not text.strip():
            raise FimError("FIM 模型返回空补全。")
        if len(text) > MAX_FIM_CHARS:
            raise FimError(f"FIM 补全超过 {MAX_FIM_CHARS} 字符，已拒绝。")
        self._available = True
        return FimResult(text=text, model=str(payload.get("model") or self.settings.fim_model))
