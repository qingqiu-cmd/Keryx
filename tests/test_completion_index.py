from __future__ import annotations

import pytest

from app.fim import (
    FimError,
    FimResult,
    build_fim_prompt,
    clean_completion,
    looks_like_explanation,
)
from app.indexer.parser import parse_file
from app.indexer.symbol_store import WorkspaceIndex


def test_tree_sitter_extracts_functions_and_imports() -> None:
    parsed = parse_file(
        "main.py",
        "from helpers import normalize\n\ndef run():\n    return normalize(' x ')\n",
    )
    assert parsed.parser.startswith("tree-sitter")
    assert [chunk.symbol for chunk in parsed.chunks] == ["run"]
    assert parsed.imports == ["helpers"]


def test_workspace_index_fuses_symbol_and_import_context() -> None:
    from app.config import Settings

    index = WorkspaceIndex(Settings(embedding_enabled=False, fim_enabled=False))
    stats = index.update(
        [
            {"path": "helpers.py", "content": "def normalize(value):\n    return value.strip()\n"},
            {"path": "main.py", "content": "from helpers import normalize\n\ndef run():\n    return normalize('x')\n"},
        ],
        replace=True,
    )
    assert stats["files"] == 2
    assert stats["import_edges"] == 1
    blocks = index.retrieve(
        "from helpers import normalize\n\ndef run():\n    return norm",
        "",
        file_path="main.py",
        language="python",
        top_k=3,
    )
    assert blocks[0]["symbol"] == "normalize"
    assert "symbol" in blocks[0]["sources"]
    assert "graph" in blocks[0]["sources"]


def test_fim_prompt_uses_qwen_fim_tokens() -> None:
    prompt = build_fim_prompt("def add(a, b):\n    ", "    return total\n", "# context")
    assert prompt.startswith("<|fim_prefix|>")
    assert "<|fim_suffix|>" in prompt
    assert prompt.endswith("<|fim_middle|>")
    assert "<|fim_middle|>return a + b" not in prompt
    assert clean_completion("<|fim_middle|>return a + b\n\n<|endoftext|>") == "return a + b"


def test_index_and_completion_api_use_workspace_context(client, monkeypatch) -> None:
    from app.main import service

    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    captured = {}

    def fake_complete(prefix, suffix, context, file_path="", language="", max_tokens=None):
        captured.update({"prefix": prefix, "suffix": suffix, "context": context, "file_path": file_path})
        return FimResult(text="return normalize(value)", model="qwen2.5-coder:3b")

    monkeypatch.setattr(service.fim, "complete", fake_complete)
    root = "test-workspace"
    index_response = client.post(
        "/api/index",
        json={
            "root": root,
            "replace": True,
            "files": [
                {"path": "helpers.py", "content": "def normalize(value):\n    return value.strip()\n"},
                {"path": "main.py", "content": "from helpers import normalize\n\ndef run(value):\n    return\n"},
            ],
        },
    )
    assert index_response.status_code == 200
    assert index_response.json()["data"]["files"] == 2
    response = client.post(
        "/api/completion",
        json={
            "prefix": "from helpers import normalize\n\ndef run(value):\n    return ",
            "suffix": "\n",
            "language": "python",
            "file_path": "main.py",
            "root": root,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["mode"] == "fim"
    assert data["completion"] == "return normalize(value)"
    assert data["context_used"]
    assert any(block["symbol"] == "normalize" for block in data["context_used"])
    assert "normalize" in captured["context"]
    assert captured["file_path"] == "main.py"


def test_completion_api_preserves_fim_boundaries(client, monkeypatch) -> None:
    from app.main import service

    service.completion_cache.clear()
    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    captured = {}

    def fake_complete(prefix, suffix, context, file_path="", language="", max_tokens=None):
        captured.update({"prefix": prefix, "suffix": suffix})
        return FimResult(text="return value", model="qwen2.5-coder:3b")

    monkeypatch.setattr(service.fim, "complete", fake_complete)
    response = client.post(
        "/api/completion",
        json={
            "prefix": "def probe():\n    return ",
            "suffix": "\n# tail\n",
            "language": "python",
            "root": "fim-boundaries",
        },
    )
    assert response.status_code == 200
    assert response.json()["data"]["mode"] == "fim"
    assert captured["prefix"] == "def probe():\n    return "
    assert captured["suffix"] == "\n# tail\n"


def test_clean_completion_extracts_fenced_code_and_rejects_prose() -> None:
    fenced = (
        "Here is the fix:\n\n"
        "```javascript\n"
        "  return normalize(value);\n"
        "```\n\n"
        "This trims and lowercases the value."
    )
    assert clean_completion(fenced) == "  return normalize(value);"
    assert looks_like_explanation("Here is the fix:\n  return normalize(value);")
    assert looks_like_explanation("以下是实现：\n  return normalize(value);")
    assert not looks_like_explanation("  return normalize(value);")
    assert not looks_like_explanation("// This function returns the normalized value.")


def test_fim_client_rejects_explanatory_output(monkeypatch) -> None:
    from app.config import Settings
    from app.fim import FimClient

    settings = Settings(
        fim_enabled=True,
        fim_model="qwen2.5-coder:3b",
        fim_base_url="http://localhost:11434",
    )
    client = FimClient(settings)

    class Response:
        status_code = 200
        text = ""

        def json(self):
            return {"response": "Here is the fix:\nreturn value;", "model": "qwen2.5-coder:3b"}

    monkeypatch.setattr("app.fim.httpx.post", lambda *args, **kwargs: Response())
    with pytest.raises(FimError, match="说明文字"):
        client.complete("def value():\n    return ", "\n")


def test_fim_client_sends_raw_prompt_and_detects_configured_model(monkeypatch) -> None:
    from app.config import Settings
    from app.fim import FimClient

    settings = Settings(fim_enabled=True, fim_model="qwen2.5-coder:3b", fim_base_url="http://localhost:11434")
    client = FimClient(settings)
    captured = {}

    class TagsResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {"models": [{"name": "qwen2.5-coder:3b"}]}

    monkeypatch.setattr("app.fim.httpx.get", lambda *args, **kwargs: TagsResponse())
    assert client.available(force=True) is True

    class GenerateResponse:
        status_code = 200
        text = ""

        def json(self):
            return {"response": "<|fim_middle|>return a + b<|endoftext|>", "model": "qwen2.5-coder:3b"}

    def fake_post(url, json, timeout):
        captured.update({"url": url, "payload": json, "timeout": timeout})
        return GenerateResponse()

    monkeypatch.setattr("app.fim.httpx.post", fake_post)
    result = client.complete("def add(a, b):\n    ", "\n", context="# helpers")
    assert result.text == "return a + b"
    assert captured["payload"]["raw"] is True
    assert captured["payload"]["model"] == "qwen2.5-coder:3b"
    assert "<|fim_prefix|>" in captured["payload"]["prompt"]
    assert "# helpers" in captured["payload"]["prompt"]


def test_review_receives_workspace_context(client, monkeypatch) -> None:
    from types import SimpleNamespace
    from app.main import service

    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(type(service.settings), "active_provider", property(lambda self: "llm"))
    root = "review-context-workspace"
    client.post(
        "/api/index",
        json={
            "root": root,
            "replace": True,
            "files": [
                {"path": "helpers.py", "content": "def normalize(value):\n    return value.strip()\n"},
                {"path": "main.py", "content": "from helpers import normalize\n\ndef run(value):\n    return normalize(value)\n"},
            ],
        },
    )
    captured = {}

    def fake_llm_json(
        system,
        user,
        max_tokens=None,
        model=None,
        task=None,
        validate=None,
        warnings=None,
    ):
        captured["system"] = system
        captured["user"] = user
        payload = {
            "extra_issues": [],
            "summary": "审查完成",
            "optimizations": [],
            "complexity": "O(n)",
        }
        if validate is not None:
            payload = validate(payload)
        return payload, SimpleNamespace(
            model="fake",
            provider="fake",
            attempts=[],
            fallback_used=False,
        )

    monkeypatch.setattr(service, "_llm_json", fake_llm_json)
    response = client.post(
        "/api/review",
        json={
            "code": "from helpers import normalize\n\ndef run(value):\n    return normalize(value)\n",
            "language": "python",
            "root": root,
            "file_path": "main.py",
        },
    )
    assert response.status_code == 200
    assert "helpers.py :: normalize" in captured["user"]


def test_keep_rate_records_shown_and_accepted_completion(client, monkeypatch) -> None:
    from app.fim import FimResult
    from app.main import service

    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    monkeypatch.setattr(
        service.fim,
        "complete",
        lambda *args, **kwargs: FimResult(text="return 1", model="qwen2.5-coder:3b"),
    )
    before = client.get("/api/completion/stats").json()["data"]
    shown = client.post(
        "/api/completion",
        json={"prefix": "def f():\n    return ", "language": "python", "root": "keep-rate"},
    )
    assert shown.status_code == 200
    after_show = client.get("/api/completion/stats").json()["data"]
    assert after_show["shown"] == before["shown"] + 1
    client.post(
        "/api/completion/feedback",
        json={"accepted": True, "mode": "fim", "model": "qwen2.5-coder:3b"},
    )
    after_accept = client.get("/api/completion/stats").json()["data"]
    assert after_accept["accepted"] == after_show["accepted"] + 1
    assert after_accept["by_mode"]["fim"]["accepted"] >= 1


def test_completion_cache_avoids_duplicate_fim_calls(client, monkeypatch) -> None:
    from app.fim import FimResult
    from app.main import service

    service.completion_cache.clear()
    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    calls = {"count": 0}

    def fake_complete(*args, **kwargs):
        calls["count"] += 1
        return FimResult(text="return cached_value", model="qwen2.5-coder:3b")

    monkeypatch.setattr(service.fim, "complete", fake_complete)
    body = {
        "prefix": "def cached():\n    return ",
        "suffix": "\n",
        "language": "python",
        "root": "cache-workspace",
    }
    first = client.post("/api/completion", json=body).json()["data"]
    second = client.post("/api/completion", json=body).json()["data"]
    assert calls["count"] == 1
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True
    assert second["completion"] == "return cached_value"


def test_call_graph_pulls_callers_and_callees() -> None:
    from app.config import Settings

    index = WorkspaceIndex(Settings(embedding_enabled=False, fim_enabled=False))
    index.update(
        [
            {
                "path": "chain.py",
                "content": "def leaf():\n    return 1\n\ndef mid():\n    return leaf()\n\ndef top():\n    return mid()\n",
            }
        ],
        replace=True,
    )
    stats = index.stats()
    assert stats["call_edges"] >= 2
    blocks = index.retrieve("def top():\n    return mid()", "", "chain.py", "python", top_k=6)
    assert any("call" in block["sources"] for block in blocks)


def test_workspace_index_retrieves_javascript_helper() -> None:
    from app.config import Settings

    index = WorkspaceIndex(Settings(embedding_enabled=False, fim_enabled=False))
    index.update(
        [
            {"path": "helpers.js", "content": "export function normalize(value) { return value.trim(); }\n"},
            {
                "path": "main.js",
                "content": "import { normalize } from './helpers';\nfunction run(value) { return normalize(value); }\n",
            },
        ],
        replace=True,
    )
    blocks = index.retrieve("import { normalize } from './helpers';\nfunction run(value) { return norm", "", "main.js", "javascript", top_k=4)
    assert any(block["symbol"] == "normalize" for block in blocks)


def test_workspace_index_retrieves_java_helper() -> None:
    from app.config import Settings

    index = WorkspaceIndex(Settings(embedding_enabled=False, fim_enabled=False))
    index.update(
        [
            {"path": "Helper.java", "content": "public class Helper { public static int add(int a, int b) { return a + b; } }\n"},
            {"path": "Main.java", "content": "public class Main { public int run() { return Helper.add(1, 2); } }\n"},
        ],
        replace=True,
    )
    blocks = index.retrieve("public class Main { public int run() { return Helper.add(", "", "Main.java", "java", top_k=4)
    assert any(block["symbol"] == "add" for block in blocks)


def test_workspace_index_retrieves_cpp_helper() -> None:
    from app.config import Settings

    index = WorkspaceIndex(Settings(embedding_enabled=False, fim_enabled=False))
    index.update(
        [
            {"path": "math.hpp", "content": "#pragma once\ninline int square(int x) { return x * x; }\n"},
            {"path": "main.cpp", "content": '#include "math.hpp"\nint use(int x) { return square(x); }\n'},
        ],
        replace=True,
    )
    blocks = index.retrieve('#include "math.hpp"\nint use(int x) { return squ', "", "main.cpp", "cpp", top_k=4)
    assert any(block["symbol"] == "square" for block in blocks)


def test_completion_cache_can_be_cleared(client, monkeypatch) -> None:
    from app.fim import FimResult
    from app.main import service

    service.completion_cache.clear()
    monkeypatch.setattr(service.fim, "available", lambda: True)
    monkeypatch.setattr(
        service.fim,
        "complete",
        lambda *args, **kwargs: FimResult(text="return 1", model="qwen2.5-coder:3b"),
    )
    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    client.post(
        "/api/completion",
        json={"prefix": "def cache_clear():\n    return ", "language": "python", "root": "cache-clear"},
    )
    cleared = client.post("/api/completion/cache/clear").json()["data"]
    assert cleared["cleared"] is True
    assert cleared["items"] == 0


def test_fim_failure_fallback_is_not_cached(client, monkeypatch) -> None:
    from app.fim import FimError
    from app.main import service

    service.completion_cache.clear()
    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    calls = {"count": 0}

    def fail(*args, **kwargs):
        calls["count"] += 1
        raise FimError("temporary model failure")

    def fallback(*args, **kwargs):
        return (
            {
                "completion": "return fallback_value",
                "language": "python",
                "language_label": "Python",
                "suggestions": [],
                "naming_tips": [],
            },
            "llm",
            "fake-chat",
            [],
            False,
        )

    monkeypatch.setattr(service.fim, "complete", fail)
    monkeypatch.setattr(service, "_contextual_chat_completion", fallback)
    body = {
        "prefix": "def fallback_case():\n    return ",
        "suffix": "\n",
        "language": "python",
        "root": "fallback-cache",
    }
    first = client.post("/api/completion", json=body).json()["data"]
    second = client.post("/api/completion", json=body).json()["data"]
    assert first["mode"] == "chat-fallback"
    assert second["mode"] == "chat-fallback"
    assert calls["count"] == 2


def test_fim_cleanup_trims_repeated_suffix() -> None:
    from app.fim import clean_completion

    text = " normalize(value);\n}\n```\nExplanation text"
    assert clean_completion(text, "\n}\n") == " normalize(value);"


def test_embedding_ranker_batches_candidates_and_bounds_cache(monkeypatch) -> None:
    from app.config import Settings
    from app.indexer.vector_store import _VectorCandidate
    from app.vivado.embedding import EmbeddingRanker

    ranker = EmbeddingRanker(Settings(embedding_enabled=True, embedding_model="fake"))
    monkeypatch.setattr(ranker, "_load", lambda: object())
    batches: list[int] = []

    def fake_embed(texts):
        batches.append(len(texts))
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(ranker, "_embed", fake_embed)
    ranker._batch_size = 4
    ranker._cache_limit = 7
    candidates = [_VectorCandidate(id=f"c{index}", text=f"text {index}") for index in range(10)]
    result = ranker.rank(candidates, "query", top_k=3)
    assert batches
    assert all(size <= 4 for size in batches)
    assert "query" in ranker._cache
    assert len(ranker._cache) <= 7
    assert result


def test_completion_stats_persist_across_store_instances(tmp_path) -> None:
    from app.completion_stats import CompletionStats
    from app.db import HistoryStore

    path = tmp_path / "metrics.db"
    stats = CompletionStats(HistoryStore(path))
    stats.shown("fim")
    stats.accepted("fim")
    stats.shown("chat-fallback")

    restarted = CompletionStats(HistoryStore(path))
    snapshot = restarted.snapshot()
    assert snapshot["shown"] == 2
    assert snapshot["accepted"] == 1
    assert snapshot["by_mode"]["fim"]["shown"] == 1
    assert snapshot["by_mode"]["fim"]["accepted"] == 1
    assert snapshot["by_mode"]["chat-fallback"]["shown"] == 1


def test_service_keep_rate_survives_restart(tmp_path) -> None:
    from app.config import Settings
    from app.db import HistoryStore
    from app.service import KeryxService

    settings = Settings(
        provider_requested="offline",
        database_path=tmp_path / "keryx.db",
    )
    first = KeryxService(settings, HistoryStore(settings.database_path))
    first.completion_stats.shown("fim")
    first.completion_feedback(accepted=True, mode="fim")

    restarted = KeryxService(settings, HistoryStore(settings.database_path))
    snapshot = restarted.completion_stats.snapshot()
    assert snapshot["shown"] == 1
    assert snapshot["accepted"] == 1
    assert snapshot["keep_rate"] == 1.0


def test_completion_cache_reuses_typed_prefix_patch(client, monkeypatch) -> None:
    from app.fim import FimResult
    from app.main import service

    service.completion_cache.clear()
    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    calls = {"count": 0}

    def fake_complete(*args, **kwargs):
        calls["count"] += 1
        return FimResult(text="cached_value", model="qwen2.5-coder:3b")

    monkeypatch.setattr(service.fim, "complete", fake_complete)
    first = client.post(
        "/api/completion",
        json={
            "prefix": "def patch():\n    return ",
            "suffix": "\n# tail\n",
            "language": "python",
            "root": "patch-workspace",
        },
    ).json()["data"]
    second = client.post(
        "/api/completion",
        json={
            "prefix": "def patch():\n    return c",
            "suffix": "\n# tail\n",
            "language": "python",
            "root": "patch-workspace",
        },
    ).json()["data"]
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True
    assert second["patch_cache"] is True
    assert second["completion"] == "ached_value"
    assert calls["count"] == 1
    assert service.completion_cache.info()["patch_hits"] == 1


def test_completion_cache_patch_rejects_unrelated_typed_text(client, monkeypatch) -> None:
    from app.fim import FimResult
    from app.main import service

    service.completion_cache.clear()
    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    monkeypatch.setattr(service.fim, "available", lambda: True)
    calls = {"count": 0}

    def fake_complete(*args, **kwargs):
        calls["count"] += 1
        return FimResult(text="cached_value", model="qwen2.5-coder:3b")

    monkeypatch.setattr(service.fim, "complete", fake_complete)
    base = {
        "suffix": "\n",
        "language": "python",
        "root": "patch-reject",
    }
    client.post("/api/completion", json={**base, "prefix": "value = "})
    second = client.post(
        "/api/completion", json={**base, "prefix": "value = x"}
    ).json()["data"]
    assert calls["count"] == 2
    assert second.get("patch_cache") is not True
    assert second["cache_hit"] is False


def test_persistent_completion_cache_is_shared_across_instances(tmp_path) -> None:
    from app.completion_cache import CompletionCache

    path = tmp_path / "cache.db"
    first = CompletionCache(path)
    second = CompletionCache(path)
    first.set(
        "cache-key",
        {"completion": "return 1", "mode": "fim"},
        prefix="def f():\n    return ",
        suffix="\n",
        context="ctx",
    )
    assert second.get("cache-key")["completion"] == "return 1"
    patch = second.get_patch("def f():\n    return r", "\n", "ctx", max_typed=8)
    assert patch["completion"] == "eturn 1"
    assert patch["patch_cache"] is True
    second.clear()
    assert first.get("cache-key") is None
