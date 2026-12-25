"""Small SQLite history store.

Only lightweight metadata is persisted. Full source code and prompts are
never written to the history table, which reduces the chance of leaking
secrets that a user pasted into the editor.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .utils import now_iso

_SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'offline',
    status TEXT NOT NULL DEFAULT 'ok',
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_created_at ON history(created_at DESC);
CREATE TABLE IF NOT EXISTS completion_metrics (
    mode TEXT PRIMARY KEY,
    shown INTEGER NOT NULL DEFAULT 0,
    accepted INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
"""


class HistoryStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_schema(self) -> None:
        with self._connect() as connection:
            connection.executescript(_SCHEMA)

    def add(
        self,
        *,
        action: str,
        language: str,
        title: str,
        provider: str,
        status: str = "ok",
        elapsed_ms: int = 0,
    ) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO history
                    (action, language, title, provider, status, elapsed_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    action,
                    language,
                    title,
                    provider,
                    status,
                    int(elapsed_ms),
                    now_iso(),
                ),
            )
            return int(cursor.lastrowid)

    def list(self, limit: int = 20) -> list[dict]:
        safe_limit = max(1, min(int(limit), 100))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, action, language, title, provider, status,
                       elapsed_ms, created_at
                FROM history
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear(self) -> int:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM history")
            return int(cursor.rowcount or 0)

    def record_completion(self, event: str, mode: str = "") -> None:
        """Atomically increment a persistent Keep Rate counter."""
        if event not in {"shown", "accepted"}:
            raise ValueError(f"unsupported completion metric event: {event}")
        safe_mode = " ".join(str(mode or "unknown").split())[:80] or "unknown"
        with self._connect() as connection:
            if event == "shown":
                connection.execute(
                    """
                    INSERT INTO completion_metrics (mode, shown, accepted, updated_at)
                    VALUES (?, 1, 0, ?)
                    ON CONFLICT(mode) DO UPDATE SET
                        shown = completion_metrics.shown + 1,
                        updated_at = excluded.updated_at
                    """,
                    (safe_mode, now_iso()),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO completion_metrics (mode, shown, accepted, updated_at)
                    VALUES (?, 0, 1, ?)
                    ON CONFLICT(mode) DO UPDATE SET
                        accepted = completion_metrics.accepted + 1,
                        updated_at = excluded.updated_at
                    """,
                    (safe_mode, now_iso()),
                )

    def completion_snapshot(self) -> dict[str, dict[str, int]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT mode, shown, accepted FROM completion_metrics ORDER BY mode"
            ).fetchall()
        return {
            str(row["mode"]): {
                "shown": int(row["shown"]),
                "accepted": int(row["accepted"]),
            }
            for row in rows
        }
