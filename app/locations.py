"""Resolve function/class names to source file and starting line.

Keryx diagnoses often run on a concatenated context built by the traceback
locator.  The files use headers such as ``# --- path ---``.  This module turns
those sections and the workspace symbol index into a name -> location map, then
attaches the map to structured diagnosis items.  Locations come from parser
facts, never from the model's free-form guesses.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict

from .indexer.parser import CodeChunk, parse_file

_COMBINED_HEADER = re.compile(r"^# ---\s+(.+?)(?:\s+\(line \d+\))?\s+---$")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_WINDOWS_PATH = re.compile(r"^([A-Za-z]):/(.*)$")


def canonical_path(value: str) -> str:
    text = str(value or "").replace("\\", "/").rstrip("/")
    match = _WINDOWS_PATH.match(text)
    if match:
        return f"/mnt/{match.group(1).lower()}/{match.group(2)}"
    return text


def relative_location_path(path: str, root: str) -> str:
    """Return a readable path, relative to the workspace when possible."""
    raw = str(path or "").replace("\\", "/").strip()
    if not raw:
        return ""
    root_canonical = canonical_path(root)
    if not root_canonical:
        return raw
    canonical = canonical_path(raw)
    prefix = root_canonical + "/"
    if canonical.lower().startswith(prefix.lower()):
        return canonical[len(prefix) :]
    # A relative path is already the form the workspace index stores.
    if not raw.startswith("/") and not _WINDOWS_PATH.match(raw):
        return raw
    return raw


def split_combined_code(code: str) -> list[tuple[str, str]]:
    """Split locator-produced context into ``(path, code)`` sections."""
    sections: list[tuple[str, str]] = []
    current: str | None = None
    buffer: list[str] = []
    for line in str(code or "").splitlines():
        match = _COMBINED_HEADER.match(line)
        if match:
            if current is not None:
                sections.append((current, "\n".join(buffer)))
            current = match.group(1).strip()
            buffer = []
        else:
            buffer.append(line)
    if current is not None:
        sections.append((current, "\n".join(buffer)))
    return sections


def _location(chunk: CodeChunk, root: str) -> dict:
    return {
        "name": chunk.symbol,
        "file": relative_location_path(chunk.path, root),
        "line": int(chunk.start_line or 0),
        "end_line": int(chunk.end_line or chunk.start_line or 0),
        "kind": chunk.kind,
    }


def _add_chunk_locations(chunks: list[CodeChunk], root: str, destination: dict[str, list[dict]]) -> None:
    for chunk in chunks:
        if not chunk.symbol or chunk.start_line <= 0:
            continue
        destination[chunk.symbol].append(_location(chunk, root))


def symbol_location_map_from_chunks(
    chunks: list[CodeChunk], root: str = ""
) -> dict[str, list[dict]]:
    locations: dict[str, list[dict]] = defaultdict(list)
    _add_chunk_locations(list(chunks), root, locations)
    return dict(locations)


def symbol_location_map_from_code(
    code: str, language: str = "", root: str = "", fallback_path: str = ""
) -> dict[str, list[dict]]:
    locations: dict[str, list[dict]] = defaultdict(list)
    sections = split_combined_code(code)
    if sections:
        effective_root = root
        if not effective_root:
            paths = [canonical_path(path) for path, _content in sections]
            if paths:
                try:
                    common = os.path.commonpath(paths)
                except ValueError:
                    common = ""
                if common:
                    # commonpath of one file is the file itself; otherwise it is
                    # the directory shared by the locator's files.
                    effective_root = (
                        os.path.dirname(common) if common in paths else common
                    )
        for path, content in sections:
            parsed = parse_file(path, content, None)
            _add_chunk_locations(parsed.chunks, effective_root, locations)
    elif str(code or "").strip():
        parsed = parse_file(fallback_path or "current", str(code), language or None)
        _add_chunk_locations(parsed.chunks, root, locations)
    return dict(locations)


def merge_location_maps(*maps: dict[str, list[dict]]) -> dict[str, list[dict]]:
    merged: dict[str, list[dict]] = defaultdict(list)
    seen: set[tuple] = set()
    for mapping in maps:
        for name, items in (mapping or {}).items():
            for item in items or []:
                key = (
                    name,
                    str(item.get("file") or ""),
                    int(item.get("line") or 0),
                    str(item.get("kind") or ""),
                )
                if key in seen:
                    continue
                seen.add(key)
                merged[name].append(item)
    return dict(merged)


def resolve_text_locations(
    text: str, locations: dict[str, list[dict]], max_results: int = 4
) -> list[dict]:
    """Find known symbol names mentioned in text and return their locations."""
    if not text or not locations:
        return []
    result: list[dict] = []
    seen: set[tuple] = set()
    seen_names: set[str] = set()
    for match in _NAME.finditer(str(text)):
        name = match.group(0)
        if name in seen_names:
            continue
        seen_names.add(name)
        for item in locations.get(name, []):
            key = (
                item.get("name"),
                item.get("file"),
                int(item.get("line") or 0),
            )
            if key in seen:
                continue
            seen.add(key)
            result.append(item)
            if len(result) >= max(1, max_results):
                return result
    return result


def unique_locations(items: list[dict], limit: int = 12) -> list[dict]:
    result: list[dict] = []
    seen: set[tuple] = set()
    for item in items:
        key = (item.get("name"), item.get("file"), int(item.get("line") or 0))
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
        if len(result) >= max(1, limit):
            break
    return result
