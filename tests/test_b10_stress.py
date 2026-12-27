from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from app.completion_cache import CompletionCache
from app.config import Settings
from app.db import HistoryStore
from app.fim import FimClient, FimError
from app.llm import LLMClient, LLMError
from app.schemas import IndexFile, IndexRequest
from app.service import KeryxService


class NonStreamResponse:
    status_code = 200

    def __init__(self, content: str):
        self.content = content

    def json(self):
        return {
            "choices": [{"message": {"content": self.content}, "finish_reason": "stop"}],
            "usage": {},
        }


class StreamResponse:
    def __init__(self, lines):
        self.lines = lines
        self.status_code = 200
        self.headers = {"content-type": "text/event-stream"}
        self.text = "\n".join(lines)

    def iter_lines(self):
        yield from self.lines

    def read(self) -> bytes:
        return b""


class StreamContext:
    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self.response

    def __exit__(self, *args):
        return False


class FakeHTTPClient:
    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, *args, **kwargs):
        return StreamContext(self.response)


def test_index_request_rejects_oversized_total() -> None:
    files = [IndexFile(path=f"f{i}.py", content="x" * 500_000) for i in range(9)]
    with pytest.raises(ValidationError) as exc:
        IndexRequest(files=files)
    assert "4000000" in str(exc.value)


def test_llm_chat_rejects_overlong_response(monkeypatch) -> None:
    monkeypatch.setattr("app.llm.MAX_RESPONSE_CHARS", 5)
    settings = Settings(
        llm_api_key="test",
        llm_base_url="https://example.com/v1",
        llm_model="fake",
    )
    client = LLMClient(settings)
    client._post = lambda *args, **kwargs: NonStreamResponse("abcdef")
    with pytest.raises(LLMError) as exc:
        client.chat(system="s", user="u")
    assert exc.value.kind == "bad_response"


def test_llm_stream_rejects_overlong_response(monkeypatch) -> None:
    monkeypatch.setattr("app.llm.MAX_RESPONSE_CHARS", 5)
    response = StreamResponse(
        [
            'data: {"model":"fake","choices":[{"delta":{"content":"abc"}}]}',
            'data: {"model":"fake","choices":[{"delta":{"content":"def"}}]}',
        ]
    )
    monkeypatch.setattr(
        "app.llm.httpx.Client", lambda *args, **kwargs: FakeHTTPClient(response)
    )
    settings = Settings(
        llm_api_key="test",
        llm_base_url="https://example.com/v1",
        llm_model="fake",
    )
    with pytest.raises(LLMError) as exc:
        list(
            LLMClient(settings).stream_chat(
                system="s",
                user="u",
                api_key="test",
                base_url="https://example.com/v1",
            )
        )
    assert exc.value.kind == "bad_response"


def test_fim_stream_rejects_overlong_response(monkeypatch) -> None:
    monkeypatch.setattr("app.fim.MAX_FIM_CHARS", 5)
    response = StreamResponse(['{"response":"abc"}', '{"response":"def"}'])
    monkeypatch.setattr(
        "app.fim.httpx.Client", lambda *args, **kwargs: FakeHTTPClient(response)
    )
    settings = Settings(fim_enabled=True, fim_model="fake")
    with pytest.raises(FimError):
        list(FimClient(settings).stream_complete("def f():\n    ", ""))


def test_sqlite_concurrent_writers(tmp_path) -> None:
    path = tmp_path / "concurrent.db"
    store = HistoryStore(path)
    cache = CompletionCache(path)
    errors: list[str] = []

    def worker(tid: int) -> None:
        try:
            for index in range(25):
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
        except Exception as exc:  # noqa: BLE001 - collect the stress failure
            errors.append(f"{type(exc).__name__}: {exc}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(worker, range(4)))
    assert not errors
    summary = store.llm_usage_summary(1)
    assert summary["requests"] == 100
    assert summary["total_tokens"] == 1500
    assert cache.info()["items"] <= 64


def test_large_workspace_index_keeps_memory_and_stats(tmp_path) -> None:
    files = []
    for file_index in range(120):
        functions = []
        for fn_index in range(3):
            functions.append(
                f"def fn_{file_index}_{fn_index}(value):\n"
                "    total = 0\n"
                "    for item in range(value):\n"
                "        total += item\n"
                "    return total\n"
            )
        files.append(
            {
                "path": f"pkg/module_{file_index}.py",
                "content": "\n".join(functions),
                "language": "python",
            }
        )
    settings = Settings(
        provider_requested="offline",
        embedding_enabled=False,
        fim_enabled=False,
        database_path=tmp_path / "large.db",
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    data, _meta = service.index_workspace("large", files, replace=True)
    assert data["files"] == 120
    assert data["chunks"] == 360
    assert data["call_edges_name_only"] == 0
    assert data["call_edges_ambiguous"] == 0
    context = service.workspace_context("large", "", "fn_60_1 total", max_chars=2000)
    assert "fn_60_1" in context


def test_llm_usage_summary_over_many_rows(tmp_path) -> None:
    path = tmp_path / "usage.db"
    store = HistoryStore(path)
    for index in range(800):
        store.record_llm_usage(
            task=f"task{index % 4}",
            provider="deepseek",
            model=f"m{index % 3}",
            prompt_tokens=100,
            completion_tokens=50,
            elapsed_ms=10,
            ok=True,
            cost=0.001,
        )
    summary = store.llm_usage_summary(7)
    assert summary["requests"] == 800
    assert summary["total_tokens"] == 120_000
    assert len(summary["by_task"]) == 4
    assert len(summary["by_model"]) == 3
    assert store.llm_usage_today()["requests"] == 800


def test_workspace_index_caps_embedding_candidates(tmp_path) -> None:
    from app.indexer.symbol_store import WorkspaceIndex

    class FakeRanker:
        _model = object()
        enabled = True

        def __init__(self) -> None:
            self.calls: list[int] = []

        def rank(self, candidates, query, top_k=200, candidate_ids=None):
            self.calls.append(len(candidates))
            return []

        def info(self) -> dict:
            return {"enabled": True}

    settings = Settings(
        provider_requested="offline",
        embedding_enabled=True,
        embedding_candidate_limit=16,
        fim_enabled=False,
        database_path=tmp_path / "embedding.db",
    )
    ranker = FakeRanker()
    index = WorkspaceIndex(settings, ranker)
    content = "\n".join(
        f"def fn_{index}(value):\n    return value + {index}\n" for index in range(40)
    )
    index.update(
        [{"path": "module.py", "content": content, "language": "python"}],
        replace=True,
    )
    index.retrieve("fn_0 helper", "", file_path="module.py")
    assert ranker.calls
    assert ranker.calls[0] <= 16
