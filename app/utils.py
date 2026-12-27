"""Shared helpers for parsing, language detection and safe display."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

LANGUAGE_LABELS = {
    "python": "Python",
    "java": "Java",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "cpp": "C++",
    "verilog": "Verilog/SystemVerilog",
}
# TypeScript is supported for static/indexed analysis but not as a generation
# or completion language yet; keep the generation contract unchanged.
SUPPORTED_LANGUAGES = ("python", "java", "javascript", "cpp", "verilog")

_LANGUAGE_ALIASES = {
    "py": "python",
    "python3": "python",
    "java": "java",
    "javascript": "javascript",
    "js": "javascript",
    "node": "javascript",
    "nodejs": "javascript",
    "c++": "cpp",
    "cpp": "cpp",
    "cxx": "cpp",
    "cc": "cpp",
    "verilog": "verilog",
    "v": "verilog",
    "sv": "verilog",
    "systemverilog": "verilog",
    "system-verilog": "verilog",
    "vlog": "verilog",
}


class JsonExtractError(ValueError):
    """Raised when a model response cannot be parsed as a JSON object."""


def extract_json_object(text: str) -> dict:
    """Extract the first JSON object from a model response.

    Models are instructed to output JSON only, but many compatible providers
    still wrap it in Markdown fences or add one sentence of preamble. A docs
    response may also contain Markdown code fences *inside* its JSON string
    (for example ``doc_markdown``). We therefore only strip an outer fence
    when the whole response is fenced; an inner ```python block must never
    replace the JSON document.
    """
    if not text or not text.strip():
        raise JsonExtractError("模型返回了空内容。")

    raw = text.strip()
    decoder = json.JSONDecoder()
    candidates = [raw]

    # Only when the entire response is one fenced block. Do not use
    # re.search here: that would pick the first inner code sample in a docs
    # JSON string and discard the actual JSON object.
    outer = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, re.S | re.I)
    if outer:
        candidates.append(outer.group(1).strip())

    start = raw.find("{")
    if start > 0:
        candidates.append(raw[start:])
    if start >= 0:
        end = raw.rfind("}")
        if end > start:
            candidates.append(raw[start : end + 1])

    for candidate in candidates:
        if not candidate:
            continue
        try:
            value, _ = decoder.raw_decode(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value

    raise JsonExtractError("模型没有返回合法的 JSON 对象。")


def strip_code_fence(text: str) -> str:
    """Return the inside of the first fenced code block, if present."""
    fenced = re.search(r"```[a-zA-Z0-9_+#-]*\s*(.*?)```", text, re.S)
    if fenced:
        return fenced.group(1).strip()
    return (text or "").strip()


def normalize_language(language: str | None, allow_auto: bool = True) -> str:
    """Normalise common language aliases, or raise a friendly error."""
    value = (language or "python").strip().lower()
    if value == "auto" and allow_auto:
        return "auto"
    value = _LANGUAGE_ALIASES.get(value, value)
    if value not in SUPPORTED_LANGUAGES:
        supported = "、".join(LANGUAGE_LABELS.get(item, item) for item in SUPPORTED_LANGUAGES)
        raise ValueError(f"暂不支持语言 {language!r}。当前支持：{supported}。")
    return value


def detect_language(text: str) -> str | None:
    """Detect a requested language from a natural-language prompt."""
    lowered = (text or "").lower()
    if any(token in lowered for token in ("javascript", "node.js", "nodejs", "js ")):
        return "javascript"
    if "python" in lowered or "python3" in lowered:
        return "python"
    if "c++" in lowered or "cpp" in lowered or "cxx" in lowered:
        return "cpp"
    if "verilog" in lowered or "systemverilog" in lowered or "system verilog" in lowered:
        return "verilog"
    if "java" in lowered and "javascript" not in lowered:
        return "java"
    return None


def detect_language_from_code(code: str) -> str:
    """Best-effort language guess for API calls that set language=auto."""
    text = code or ""
    if re.search(r"\b(module|endmodule|always_ff|always_comb)\b", text) or "always @" in text:
        return "verilog"
    if "#include" in text or re.search(r"\bstd::", text):
        return "cpp"
    if re.search(r"\b(public|private)\s+(static\s+)?(class|void|int|String)\b", text):
        return "java"
    if re.search(r"\b(function|const|let|=>)\b", text) and "def " not in text:
        return "javascript"
    return "python"


def language_label(language: str) -> str:
    return LANGUAGE_LABELS.get(language, language)


def snippet_title(text: str, limit: int = 46) -> str:
    """Make a compact, single-line title for history cards."""
    line = " ".join((text or "").split()).strip()
    if not line:
        return "未命名任务"
    return line if len(line) <= limit else line[: limit - 1] + "…"


_SECRET_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}\b"), "sk-***"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{8,}\b"), "gh-p***"),
    (re.compile(r"(?i)(authorization:\s*bearer\s+)[^\s\"']+"), r"\1***"),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|password|passwd|secret|token)\b"
            r"(\s*[:=]\s*[\"']?)([^\s\"',;]{4,})"
        ),
        r"\1\2***",
    ),
    (
        re.compile(
            r"(?i)\b([A-Z0-9_]*(?:API[_-]?KEY|TOKEN|SECRET|PASSWORD|PASSWD)[A-Z0-9_]*)"
            r"(\s*[:=]\s*[\"']?)([^\s\"',;]{4,})"
        ),
        r"\1\2***",
    ),
]


def redact_secrets(text: str) -> str:
    """Mask the most common credential shapes before storing a short preview."""
    value = text or ""
    for pattern, replacement in _SECRET_PATTERNS:
        value = pattern.sub(replacement, value)
    return value


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clamp_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n…（内容已截断）"
