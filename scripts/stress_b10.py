#!/usr/bin/env python3
"""B10 stress harness: SQLite concurrency, large workspace, long-term metrics.

No model API is called.  The default run uses offline provider, no FIM and no
embedding model.  Pass ``--embedding`` to additionally exercise the local
embedding ranker with the configured cache.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sqlite3
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.completion_cache import CompletionCache
from app.config import Settings
from app.db import HistoryStore
from app.service import KeryxService


def rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    return 0.0


def sqlite_process_worker(db: str, tid: int, writes: int, queue) -> None:
    try:
        store = HistoryStore(Path(db))
        cache = CompletionCache(Path(db))
        for index in range(writes):
            store.add(
                action="tests",
                language="python",
                title=f"mp-{tid}-{index}",
                provider="llm",
            )
            store.record_llm_usage(
                task="tests",
                provider="deepseek",
                model="deepseek-chat",
                prompt_tokens=20,
                completion_tokens=10,
                elapsed_ms=2,
                ok=True,
            )
            cache.set(
                f"mp-{tid}-{index}",
                {"completion": f"x{tid}-{index}"},
                prefix="p",
                suffix="s",
                context="c",
            )
        queue.put((tid, "ok"))
    except Exception as exc:  # noqa: BLE001 - report the worker failure
        queue.put((tid, f"{type(exc).__name__}: {exc}"))


def run_thread_stress(db: Path, threads: int, writes: int) -> dict:
    store = HistoryStore(db)
    cache = CompletionCache(db)
    errors: list[str] = []

    def worker(tid: int) -> None:
        try:
            for index in range(writes):
                store.add(
                    action="review",
                    language="python",
                    title=f"t{tid}-{index}",
                    provider="llm",
                )
                store.record_llm_usage(
                    task="review",
                    provider="deepseek",
                    model="deepseek-chat",
                    prompt_tokens=10,
                    completion_tokens=5,
                    elapsed_ms=1,
                    ok=True,
                )
                cache.set(
                    f"k-{tid}-{index}",
                    {"completion": f"v{tid}-{index}"},
                    prefix="p",
                    suffix="s",
                    context="c",
                )
                store.llm_usage_summary(7)
                store.llm_usage_today()
                store.llm_usage_recent_count(60)
        except Exception as exc:  # noqa: BLE001 - collect the stress failure
            errors.append(f"thread {tid}: {type(exc).__name__}: {exc}")

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=threads) as pool:
        list(pool.map(worker, range(threads)))
    elapsed = int((time.perf_counter() - started) * 1000)
    summary = store.llm_usage_summary(1)
    return {
        "threads": threads,
        "writes_per_thread": writes,
        "elapsed_ms": elapsed,
        "errors": errors,
        "usage_requests": summary["requests"],
        "cache_items": cache.info()["items"],
    }


def run_process_stress(db: Path, processes: int, writes: int) -> dict:
    HistoryStore(db)
    CompletionCache(db)
    context = mp.get_context("fork")
    queue = context.Queue()
    started = time.perf_counter()
    workers = [
        context.Process(
            target=sqlite_process_worker,
            args=(str(db), tid, writes, queue),
        )
        for tid in range(processes)
    ]
    for worker in workers:
        worker.start()
    results = [queue.get(timeout=120) for _ in workers]
    for worker in workers:
        worker.join(timeout=60)
    elapsed = int((time.perf_counter() - started) * 1000)
    summary = HistoryStore(db).llm_usage_summary(1)
    return {
        "processes": processes,
        "writes_per_process": writes,
        "elapsed_ms": elapsed,
        "results": results,
        "usage_requests": summary["requests"],
    }


def make_workspace_files(count: int, functions_per_file: int) -> list[dict]:
    files: list[dict] = []
    for file_index in range(count):
        blocks: list[str] = []
        for fn_index in range(functions_per_file):
            blocks.append(
                f"def helper_{file_index}_{fn_index}(value):\n"
                f"    return value + {fn_index}\n"
                f"def fn_{file_index}_{fn_index}(value):\n"
                "    total = 0\n"
                f"    for item in range(value):\n"
                f"        total += helper_{file_index}_{fn_index}(item)\n"
                "    return total\n"
            )
        files.append(
            {
                "path": f"pkg/module_{file_index}.py",
                "content": "\n".join(blocks),
                "language": "python",
            }
        )
    return files


def run_workspace_stress(
    *,
    files: int,
    functions_per_file: int,
    embedding: bool,
    embedding_wait_seconds: float,
) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="keryx-workspace-stress-"))
    if embedding:
        settings = replace(
            Settings.from_env(),
            provider_requested="offline",
            fim_enabled=False,
            embedding_enabled=True,
            database_path=tmp / "workspace.db",
        )
    else:
        settings = Settings(
            provider_requested="offline",
            embedding_enabled=False,
            fim_enabled=False,
            database_path=tmp / "workspace.db",
        )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    generated = make_workspace_files(files, functions_per_file)
    before = rss_mb()
    started = time.perf_counter()
    data, _meta = service.index_workspace("b10-stress", generated, replace=True)
    elapsed = round(time.perf_counter() - started, 2)
    after_index = rss_mb()
    embedding_loaded = False
    context_ms = 0
    if embedding and service.embedding_ranker.enabled:
        deadline = time.time() + embedding_wait_seconds
        while time.time() < deadline and getattr(service.embedding_ranker, "_model", None) is None:
            time.sleep(0.25)
        embedding_loaded = getattr(service.embedding_ranker, "_model", None) is not None
    started = time.perf_counter()
    context = service.workspace_context("b10-stress", "", "fn_0_0 helper_0_0 total", max_chars=4000)
    context_ms = round((time.perf_counter() - started) * 1000, 1)
    after_context = rss_mb()
    return {
        "files": files,
        "functions_per_file": functions_per_file,
        "total_chars": sum(len(item["content"]) for item in generated),
        "index_elapsed_s": elapsed,
        "chunks": data["chunks"],
        "symbols": data["symbols"],
        "call_edges": data["call_edges"],
        "call_edges_name_only": data.get("call_edges_name_only", 0),
        "call_edges_ambiguous": data.get("call_edges_ambiguous", 0),
        "rss_mb_before": before,
        "rss_mb_after_index": after_index,
        "rss_mb_after_context": after_context,
        "embedding_requested": embedding,
        "embedding_loaded": embedding_loaded,
        "context_ms": context_ms,
        "context_chars": len(context),
    }


def run_metrics_stress(rows: int) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="keryx-metrics-stress-"))
    path = tmp / "metrics.db"
    store = HistoryStore(path)
    now = datetime.now(timezone.utc)
    started = time.perf_counter()
    with sqlite3.connect(path) as connection:
        batch: list[tuple] = []
        for index in range(rows):
            spread = (index * (90 * 86400)) // max(1, rows)
            created = (now - timedelta(seconds=spread)).isoformat(
                timespec="seconds"
            )
            batch.append(
                (
                    f"task{index % 8}",
                    "deepseek",
                    f"model{index % 4}",
                    100,
                    50,
                    10,
                    1,
                    "",
                    0.001,
                    created,
                )
            )
            if len(batch) >= 5000:
                connection.executemany(
                    "INSERT INTO llm_usage (task,provider,model,prompt_tokens," \
                    "completion_tokens,elapsed_ms,ok,kind,cost,created_at) " \
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    batch,
                )
                batch.clear()
        if batch:
            connection.executemany(
                "INSERT INTO llm_usage (task,provider,model,prompt_tokens," \
                "completion_tokens,elapsed_ms,ok,kind,cost,created_at) " \
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                batch,
            )
        connection.commit()
    insert_ms = round((time.perf_counter() - started) * 1000, 1)
    timings = {}
    for days in (1, 7, 90):
        started = time.perf_counter()
        summary = store.llm_usage_summary(days)
        timings[f"days_{days}_ms"] = round((time.perf_counter() - started) * 1000, 1)
        timings[f"days_{days}_requests"] = summary["requests"]
    started = time.perf_counter()
    today = store.llm_usage_today()
    timings["today_ms"] = round((time.perf_counter() - started) * 1000, 1)
    timings["today_requests"] = today["requests"]
    started = time.perf_counter()
    recent = store.llm_usage_recent_count(60)
    timings["recent_ms"] = round((time.perf_counter() - started) * 1000, 1)
    timings["recent_requests"] = recent
    return {
        "rows": rows,
        "insert_ms": insert_ms,
        "db_bytes": path.stat().st_size,
        **timings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--thread-writes", type=int, default=200)
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--process-writes", type=int, default=150)
    parser.add_argument("--workspace-files", type=int, default=300)
    parser.add_argument("--functions-per-file", type=int, default=8)
    parser.add_argument("--usage-rows", type=int, default=100_000)
    parser.add_argument("--embedding", action="store_true")
    parser.add_argument("--embedding-wait", type=float, default=180.0)
    parser.add_argument("--output", help="write the JSON result to this path")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="keryx-b10-") as tmp:
        root = Path(tmp)
        sqlite_thread = run_thread_stress(
            root / "threads.db", args.threads, args.thread_writes
        )
        sqlite_process = run_process_stress(
            root / "processes.db", args.processes, args.process_writes
        )
    workspace = run_workspace_stress(
        files=args.workspace_files,
        functions_per_file=args.functions_per_file,
        embedding=args.embedding,
        embedding_wait_seconds=args.embedding_wait,
    )
    metrics = run_metrics_stress(args.usage_rows)
    errors = list(sqlite_thread.get("errors") or [])
    errors.extend(
        f"process {tid}: {message}"
        for tid, message in sqlite_process["results"]
        if message != "ok"
    )
    result = {
        "sqlite_threads": sqlite_thread,
        "sqlite_processes": sqlite_process,
        "workspace": workspace,
        "metrics": metrics,
        "errors": errors,
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
