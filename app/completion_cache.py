"""Small TTL/LRU cache for inline completions.

Besides the exact prefix/suffix cache, this module keeps enough context to
reuse a previous completion when the user types through the predicted prefix.
That patch reuse avoids a new FIM request for every keystroke while the user is
still typing text the model already predicted.  It is deliberately limited to
short, matching prefix extensions in the same file/suffix/model/index context.

When a database path is supplied, entries live in a local SQLite table and are
shared by multiple backend processes.  The cache stores short completion text
locally for its TTL; use ``/api/completion/cache/clear`` to remove it, or set
``KERYX_COMPLETION_CACHE_PERSIST=false`` to keep it in memory only.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CachedCompletion:
    prefix: str
    suffix: str
    context: str
    created: float
    value: dict


class CompletionCache:
    def __init__(
        self,
        path: str | Path | None = None,
        ttl_seconds: float = 120.0,
        max_items: int = 64,
    ) -> None:
        self.path = Path(path) if path else None
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: OrderedDict[str, CachedCompletion] = OrderedDict()
        self._lock = threading.Lock()
        self._patch_hits = 0
        if self.path is not None:
            self._init_db()

    # ------------------------------------------------------------------
    # SQLite backend (shared across processes)
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _init_db(self) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS completion_cache (
                    key TEXT PRIMARY KEY,
                    prefix TEXT NOT NULL DEFAULT '',
                    suffix TEXT NOT NULL DEFAULT '',
                    context TEXT NOT NULL DEFAULT '',
                    created REAL NOT NULL,
                    value_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_completion_cache_lookup "
                "ON completion_cache(context, suffix, created)"
            )

    def _db_get(self, key: str) -> dict | None:
        now = time.time()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT created, value_json FROM completion_cache WHERE key = ?",
                (key,),
            ).fetchone()
            if row is None:
                return None
            if now - float(row["created"]) > self.ttl_seconds:
                connection.execute("DELETE FROM completion_cache WHERE key = ?", (key,))
                return None
        try:
            value = json.loads(row["value_json"])
        except (TypeError, ValueError):
            return None
        return value if isinstance(value, dict) else None

    def _db_set(
        self,
        key: str,
        value: dict,
        *,
        prefix: str,
        suffix: str,
        context: str,
    ) -> None:
        now = time.time()
        payload = json.dumps(value, ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO completion_cache
                    (key, prefix, suffix, context, created, value_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    prefix = excluded.prefix,
                    suffix = excluded.suffix,
                    context = excluded.context,
                    created = excluded.created,
                    value_json = excluded.value_json
                """,
                (key, prefix, suffix, context, now, payload),
            )
            connection.execute(
                "DELETE FROM completion_cache WHERE created < ?",
                (now - self.ttl_seconds,),
            )
            stale = connection.execute(
                "SELECT key FROM completion_cache ORDER BY created DESC LIMIT -1 OFFSET ?",
                (max(1, self.max_items),),
            ).fetchall()
            for row in stale:
                connection.execute(
                    "DELETE FROM completion_cache WHERE key = ?", (row["key"],)
                )

    def _db_get_patch(
        self,
        prefix: str,
        suffix: str,
        context: str,
        max_typed: int,
    ) -> dict | None:
        cutoff = time.time() - self.ttl_seconds
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT prefix, value_json FROM completion_cache "
                "WHERE context = ? AND suffix = ? AND created >= ?",
                (context, suffix, cutoff),
            ).fetchall()
        best_prefix = ""
        best_value: dict | None = None
        typed = ""
        for row in rows:
            base = str(row["prefix"] or "")
            if not prefix.startswith(base):
                continue
            candidate = prefix[len(base) :]
            if not candidate or len(candidate) > max_typed or "\n" in candidate or "\r" in candidate:
                continue
            try:
                value = json.loads(row["value_json"])
            except (TypeError, ValueError):
                continue
            if not isinstance(value, dict):
                continue
            completion = str(value.get("completion") or "")
            if not completion.startswith(candidate):
                continue
            if len(base) > len(best_prefix):
                best_prefix = base
                best_value = value
                typed = candidate
        if best_value is None:
            return None
        result = deepcopy(best_value)
        result["completion"] = str(result.get("completion") or "")[len(typed) :]
        result["cache_hit"] = True
        result["patch_cache"] = True
        return result

    def _db_clear(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM completion_cache")

    def _db_info(self) -> dict:
        with self._connect() as connection:
            count = int(
                connection.execute("SELECT COUNT(*) FROM completion_cache").fetchone()[0]
            )
        return {
            "items": count,
            "ttl_seconds": self.ttl_seconds,
            "max_items": self.max_items,
            "patch_hits": self._patch_hits,
            "persistent": True,
        }

    # ------------------------------------------------------------------
    # Public cache API
    # ------------------------------------------------------------------
    def get(self, key: str) -> dict | None:
        if self.path is not None:
            return self._db_get(key)
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if not item:
                return None
            if now - item.created > self.ttl_seconds:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return deepcopy(item.value)

    def set(
        self,
        key: str,
        value: dict,
        *,
        prefix: str = "",
        suffix: str = "",
        context: str = "",
    ) -> None:
        if self.path is not None:
            self._db_set(
                key, value, prefix=prefix, suffix=suffix, context=context
            )
            return
        with self._lock:
            self._items[key] = CachedCompletion(
                prefix=prefix,
                suffix=suffix,
                context=context,
                created=time.monotonic(),
                value=deepcopy(value),
            )
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)

    def get_patch(
        self,
        prefix: str,
        suffix: str,
        context: str,
        max_typed: int = 8,
    ) -> dict | None:
        """Reuse a completion when the new prefix extends it by typed text.

        The user must have typed a short prefix of the cached completion.  We
        return only the untyped remainder.  The suffix, file/model/index context
        and TTL must still match.  If several entries match, the closest base
        prefix wins.
        """
        if self.path is not None:
            result = self._db_get_patch(prefix, suffix, context, max_typed)
            if result is not None:
                with self._lock:
                    self._patch_hits += 1
            return result
        now = time.monotonic()
        with self._lock:
            best: CachedCompletion | None = None
            typed = ""
            for item in self._items.values():
                if item.context != context or item.suffix != suffix:
                    continue
                if now - item.created > self.ttl_seconds:
                    continue
                if not prefix.startswith(item.prefix):
                    continue
                candidate = prefix[len(item.prefix) :]
                if not candidate or len(candidate) > max_typed or "\n" in candidate or "\r" in candidate:
                    continue
                completion = str(item.value.get("completion") or "")
                if not completion.startswith(candidate):
                    continue
                if best is None or len(item.prefix) > len(best.prefix):
                    best = item
                    typed = candidate
            if best is None:
                return None
            result = deepcopy(best.value)
            result["completion"] = str(result.get("completion") or "")[len(typed) :]
            result["cache_hit"] = True
            result["patch_cache"] = True
            self._patch_hits += 1
            return result

    def clear(self) -> None:
        if self.path is not None:
            self._db_clear()
            with self._lock:
                self._patch_hits = 0
            return
        with self._lock:
            self._items.clear()
            self._patch_hits = 0

    def info(self) -> dict:
        if self.path is not None:
            return self._db_info()
        with self._lock:
            return {
                "items": len(self._items),
                "ttl_seconds": self.ttl_seconds,
                "max_items": self.max_items,
                "patch_hits": self._patch_hits,
                "persistent": False,
            }
