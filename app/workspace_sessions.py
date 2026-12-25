"""Short-lived in-memory sessions for VS Code -> web workspace handoff.

The VS Code extension runs the analysis, then opens the web workbench with
only a session id in the URL. The result (including source text) is kept in
this process's memory for a short TTL so the browser can load it; it is
never written to SQLite and disappears on expiry or process restart.
"""

from __future__ import annotations

import copy
import secrets
import threading
import time
from collections import OrderedDict


class WorkspaceSessionStore:
    def __init__(self, ttl_seconds: float = 1800, max_items: int = 24) -> None:
        self.ttl_seconds = max(30.0, float(ttl_seconds))
        self.max_items = max(1, int(max_items))
        self._items: OrderedDict[str, tuple[float, dict, dict]] = OrderedDict()
        self._lock = threading.Lock()

    def _purge_locked(self, now: float) -> None:
        expired = [
            key
            for key, (expires_at, _data, _meta) in self._items.items()
            if expires_at <= now
        ]
        for key in expired:
            self._items.pop(key, None)
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)

    def put(self, data: dict, meta: dict) -> str:
        now = time.monotonic()
        session_id = secrets.token_urlsafe(12)
        with self._lock:
            self._purge_locked(now)
            self._items[session_id] = (
                now + self.ttl_seconds,
                copy.deepcopy(data),
                copy.deepcopy(meta),
            )
            self._items.move_to_end(session_id)
            self._purge_locked(now)
        return session_id

    def get(self, session_id: str) -> tuple[dict, dict] | None:
        now = time.monotonic()
        with self._lock:
            self._purge_locked(now)
            item = self._items.get(session_id)
            if not item:
                return None
            _expires_at, data, meta = item
            self._items.move_to_end(session_id)
            return copy.deepcopy(data), copy.deepcopy(meta)

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._items.pop(session_id, None) is not None

    def count(self) -> int:
        now = time.monotonic()
        with self._lock:
            self._purge_locked(now)
            return len(self._items)
