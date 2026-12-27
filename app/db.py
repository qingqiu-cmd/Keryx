"""Small SQLite history store.

Only lightweight metadata is persisted. Full source code and prompts are
never written to the history table, which reduces the chance of leaking
secrets that a user pasted into the editor.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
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
CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    ok INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL DEFAULT '',
    cost REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_llm_usage_created_at ON llm_usage(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_llm_usage_task ON llm_usage(task, created_at DESC);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL DEFAULT 'request',
    method TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL DEFAULT '',
    status INTEGER NOT NULL DEFAULT 0,
    client TEXT NOT NULL DEFAULT '',
    duration_ms INTEGER NOT NULL DEFAULT 0,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_log(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_event ON audit_log(event, created_at DESC);
"""


class HistoryStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _init_schema(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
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

    def record_llm_usage(
        self,
        *,
        task: str = "",
        provider: str = "",
        model: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        elapsed_ms: int = 0,
        ok: bool = True,
        kind: str = "",
        cost: float = 0.0,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO llm_usage
                    (task, provider, model, prompt_tokens, completion_tokens,
                     elapsed_ms, ok, kind, cost, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    " ".join(str(task or "").split())[:80],
                    " ".join(str(provider or "").split())[:80],
                    " ".join(str(model or "").split())[:160],
                    max(0, int(prompt_tokens or 0)),
                    max(0, int(completion_tokens or 0)),
                    max(0, int(elapsed_ms or 0)),
                    1 if ok else 0,
                    " ".join(str(kind or "").split())[:80],
                    max(0.0, float(cost or 0.0)),
                    now_iso(),
                ),
            )

    def llm_usage_summary(self, days: int = 7) -> dict:
        safe_days = max(1, min(int(days or 7), 90))
        since = (
            datetime.now(timezone.utc) - timedelta(days=safe_days)
        ).isoformat(timespec="seconds")
        with self._connect() as connection:
            totals = connection.execute(
                """
                SELECT COUNT(*) AS requests,
                       COALESCE(SUM(ok), 0) AS ok,
                       COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                       COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                       COALESCE(SUM(cost), 0.0) AS cost,
                       COALESCE(AVG(elapsed_ms), 0.0) AS avg_elapsed_ms
                FROM llm_usage
                WHERE created_at >= ?
                """,
                (since,),
            ).fetchone()
            by_task = connection.execute(
                """
                SELECT task, COUNT(*) AS requests,
                       COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                       COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                       COALESCE(SUM(cost), 0.0) AS cost,
                       COALESCE(AVG(elapsed_ms), 0.0) AS avg_elapsed_ms
                FROM llm_usage
                WHERE created_at >= ?
                GROUP BY task
                ORDER BY requests DESC, task ASC
                """,
                (since,),
            ).fetchall()
            by_model = connection.execute(
                """
                SELECT provider, model, COUNT(*) AS requests,
                       COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                       COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                       COALESCE(SUM(cost), 0.0) AS cost,
                       COALESCE(AVG(elapsed_ms), 0.0) AS avg_elapsed_ms
                FROM llm_usage
                WHERE created_at >= ?
                GROUP BY provider, model
                ORDER BY requests DESC, provider ASC, model ASC
                """,
                (since,),
            ).fetchall()
            recent = connection.execute(
                """
                SELECT task, provider, model, prompt_tokens, completion_tokens,
                       elapsed_ms, ok, kind, cost, created_at
                FROM llm_usage
                ORDER BY id DESC
                LIMIT 20
                """
            ).fetchall()
        requests = int(totals["requests"] or 0)
        failed = requests - int(totals["ok"] or 0)
        return {
            "days": safe_days,
            "requests": requests,
            "ok": int(totals["ok"] or 0),
            "failed": failed,
            "prompt_tokens": int(totals["prompt_tokens"] or 0),
            "completion_tokens": int(totals["completion_tokens"] or 0),
            "total_tokens": int(totals["prompt_tokens"] or 0)
            + int(totals["completion_tokens"] or 0),
            "cost": round(float(totals["cost"] or 0.0), 6),
            "avg_elapsed_ms": round(float(totals["avg_elapsed_ms"] or 0.0), 1),
            "by_task": [dict(row) for row in by_task],
            "by_model": [dict(row) for row in by_model],
            "recent": [dict(row) for row in recent],
        }

    def llm_usage_today(self) -> dict:
        start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        since = start.isoformat(timespec="seconds")
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS requests,
                       COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                       COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                       COALESCE(SUM(cost), 0.0) AS cost
                FROM llm_usage
                WHERE created_at >= ?
                """,
                (since,),
            ).fetchone()
        prompt_tokens = int(row["prompt_tokens"] or 0)
        completion_tokens = int(row["completion_tokens"] or 0)
        return {
            "requests": int(row["requests"] or 0),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cost": round(float(row["cost"] or 0.0), 6),
        }

    def llm_usage_recent_count(self, seconds: int = 60) -> int:
        since = (
            datetime.now(timezone.utc) - timedelta(seconds=max(1, int(seconds)))
        ).isoformat(timespec="seconds")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS requests FROM llm_usage WHERE created_at >= ?",
                (since,),
            ).fetchone()
        return int(row["requests"] or 0)

    def audit_add(
        self,
        *,
        event: str,
        method: str,
        path: str,
        status: int,
        client: str = "",
        duration_ms: int = 0,
        detail: str = "",
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO audit_log
                    (event, method, path, status, client, duration_ms, detail, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    " ".join(str(event or "request").split())[:40],
                    " ".join(str(method or "").split())[:16],
                    " ".join(str(path or "").split())[:500],
                    max(0, int(status or 0)),
                    " ".join(str(client or "").split())[:80],
                    max(0, int(duration_ms or 0)),
                    " ".join(str(detail or "").split())[:300],
                    now_iso(),
                ),
            )

    def audit_list(self, limit: int = 100) -> list[dict]:
        safe_limit = max(1, min(int(limit or 100), 500))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, event, method, path, status, client, duration_ms, detail, created_at "
                "FROM audit_log ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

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
