"""In-memory Keep Rate metrics for inline completions.

Keeper: shown completions / accepted completions. The VS Code extension sends
an acceptance callback when an InlineCompletionItem is accepted.
"""
from __future__ import annotations

import threading


class CompletionStats:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._shown = 0
        self._accepted = 0
        self._by_mode: dict[str, dict[str, int]] = {}

    @staticmethod
    def _bucket(by_mode: dict[str, dict[str, int]], mode: str) -> dict[str, int]:
        return by_mode.setdefault(mode or "unknown", {"shown": 0, "accepted": 0})

    def shown(self, mode: str) -> None:
        with self._lock:
            self._shown += 1
            self._bucket(self._by_mode, mode)["shown"] += 1

    def accepted(self, mode: str) -> None:
        with self._lock:
            self._accepted += 1
            self._bucket(self._by_mode, mode)["accepted"] += 1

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
