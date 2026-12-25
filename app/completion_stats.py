"""Keep Rate metrics for inline completions.

When a SQLite ``HistoryStore`` is supplied, shown/accepted counters are written
through to the local database and restored on the next service start.  The
in-memory copy remains the fast path for snapshots; database errors are
best-effort and never block code completion.
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .db import HistoryStore


class CompletionStats:
    def __init__(self, store: "HistoryStore | None" = None) -> None:
        self._store = store
        self._lock = threading.Lock()
        self._shown = 0
        self._accepted = 0
        self._by_mode: dict[str, dict[str, int]] = {}
        if store is not None:
            try:
                for mode, counts in store.completion_snapshot().items():
                    self._by_mode[mode] = {
                        "shown": int(counts.get("shown") or 0),
                        "accepted": int(counts.get("accepted") or 0),
                    }
                self._shown = sum(item["shown"] for item in self._by_mode.values())
                self._accepted = sum(item["accepted"] for item in self._by_mode.values())
            except Exception:
                # Metrics are best-effort; completion itself must still work.
                self._shown = 0
                self._accepted = 0
                self._by_mode = {}

    @staticmethod
    def _bucket(by_mode: dict[str, dict[str, int]], mode: str) -> dict[str, int]:
        return by_mode.setdefault(mode or "unknown", {"shown": 0, "accepted": 0})

    def _record(self, event: str, mode: str) -> None:
        if self._store is None:
            return
        try:
            self._store.record_completion(event, mode)
        except Exception:
            # A read-only or busy metrics DB must not break completion.
            pass

    def shown(self, mode: str) -> None:
        with self._lock:
            self._shown += 1
            self._bucket(self._by_mode, mode)["shown"] += 1
        self._record("shown", mode)

    def accepted(self, mode: str) -> None:
        with self._lock:
            self._accepted += 1
            self._bucket(self._by_mode, mode)["accepted"] += 1
        self._record("accepted", mode)

    @staticmethod
    def _rate(accepted: int, shown: int) -> float:
        return round(accepted / shown, 4) if shown else 0.0

    def snapshot(self) -> dict:
        with self._lock:
            by_mode = {
                mode: {
                    **counts,
                    "keep_rate": self._rate(counts["accepted"], counts["shown"]),
                }
                for mode, counts in self._by_mode.items()
            }
            return {
                "shown": self._shown,
                "accepted": self._accepted,
                "keep_rate": self._rate(self._accepted, self._shown),
                "by_mode": by_mode,
            }
