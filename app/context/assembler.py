"""Assemble structural and semantic context for inline completion."""
from __future__ import annotations


def build_completion_context(
    index,
    prefix: str,
    suffix: str,
    file_path: str = "",
    language: str = "",
    top_k: int = 5,
    max_chars: int = 6000,
) -> dict:
    if index is None:
        return {"blocks": [], "text": "", "chars": 0}
    blocks = index.retrieve(
        prefix, suffix, file_path=file_path, language=language, top_k=top_k
    )
    text = index.format_context(blocks, max_chars=max_chars)
    return {"blocks": blocks, "text": text, "chars": len(text)}
