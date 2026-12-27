from __future__ import annotations

import json

from app.config import Settings
from app.db import HistoryStore
from app.indexer.parser import parse_file
from app.llm import ChatResult
from app.service import KeryxService


def _cursor(content: str, needle: str, line: int) -> tuple[int, int]:
    text = content.splitlines()[line - 1]
    column = text.find(needle)
    assert column >= 0, (needle, line, text)
    return line, column + 1


MAIN = (
    "from pkg.helpers import helper\n"
    "\n"
    "def run(user: str) -> str:\n"
    '    """Run the pipeline."""\n'
    "    return helper(len(user))\n"
)
HELPERS = (
    "def helper(value: int) -> str:\n"
    '    """Convert a value."""\n'
    "    return str(value)\n"
)


def test_symbol_insight_locates_indexed_helper_and_relations(client, monkeypatch) -> None:
    from app.main import service

    monkeypatch.setattr(service.embedding_ranker, "enabled", False)
    root = "symbol-insight-workspace"
    index = client.post(
        "/api/index",
        json={
            "root": root,
            "replace": True,
            "files": [
                {"path": "pkg/helpers.py", "content": HELPERS},
                {"path": "pkg/main.py", "content": MAIN},
            ],
        },
    )
    assert index.status_code == 200
    line, column = _cursor(MAIN, "helper(len", 5)
    response = client.post(
        "/api/symbol/insight",
        json={
            "path": "pkg/main.py",
            "content": MAIN,
            "language": "python",
            "line": line,
            "column": column,
            "root": root,
            "include_diagnostics": True,
            "include_context": True,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    data = payload["data"]
    assert payload["meta"]["provider"] == "offline"
    assert data["found"] is True
    assert data["word"] == "helper"
    assert data["word_range"]["start_line"] == line
    symbol = data["symbol"]
    assert symbol["name"] == "helper"
    assert symbol["kind"] == "function"
    assert symbol["path"] == "pkg/helpers.py"
    assert symbol["resolution"] == "index"
    assert "value: int" in symbol["type"]
    assert symbol["doc"] == "Convert a value."
    assert [item["name"] for item in data["callers"]] == ["run"]
    assert data["callers"][0]["confidence"] == "imported"
    assert data["callers"][0]["ambiguous"] is False
    assert data["callers_total"] == 1
    assert data["callees"] == []
    assert data["context"]["blocks"]
    assert data["diagnostics"]["sources"] == ["static", "ruff"]
    assert data["diagnostics"]["focus_line"] == line
    assert any("名称级" in note for note in data["notes"])


def test_symbol_insight_resolves_parameters_variables_and_class_fields(client) -> None:
    content = (
        "class Counter:\n"
        "    count = 0\n"
        "\n"
        "    def bump(self, value: int) -> int:\n"
        "        total: int = value + self.count\n"
        "        return total\n"
    )
    cases = [
        ("value", 5, "parameter"),
        ("total", 6, "variable"),
        ("count", 5, "field"),
    ]
    for word, target_line, kind in cases:
        line, column = _cursor(content, word, target_line)
        response = client.post(
            "/api/symbol/insight",
            json={
                "path": "counter.py",
                "content": content,
                "language": "python",
                "line": line,
                "column": column,
                "include_diagnostics": False,
                "include_context": False,
            },
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["found"] is True, word
        assert data["word"] == word
        assert data["symbol"]["kind"] == kind
        assert data["symbol"]["name"] == word
        assert data["symbol"]["resolution"] == "local"
    # A declaration itself is marked as a definition.
    line, column = _cursor(content, "bump", 4)
    response = client.post(
        "/api/symbol/insight",
        json={
            "path": "counter.py",
            "content": content,
            "language": "python",
            "line": line,
            "column": column,
            "include_diagnostics": False,
            "include_context": False,
        },
    )
    data = response.json()["data"]
    assert data["symbol"]["name"] == "bump"
    assert data["symbol"]["kind"] == "method"
    assert data["symbol"]["is_definition"] is True
    assert data["symbol"]["type"] == "(value: int) -> int"
    assert data["enclosing"]["name"] == "Counter"


def test_symbol_insight_ignores_names_inside_comments_and_strings(client) -> None:
    content = '# helper mention\nvalue = "helper"\n'
    for line in (1, 2):
        cursor_line, column = _cursor(content, "helper", line)
        response = client.post(
            "/api/symbol/insight",
            json={
                "path": "notes.py",
                "content": content,
                "language": "python",
                "line": cursor_line,
                "column": column,
                "include_diagnostics": False,
                "include_context": False,
            },
        )
        data = response.json()["data"]
        assert data["found"] is False
        assert data["symbol"] is None


def test_symbol_insight_supports_typescript_and_reports_interface(client) -> None:
    content = (
        "interface User { name: string }\n"
        "function greet(user: User): string {\n"
        "  const label: string = user.name;\n"
        "  return label;\n"
        "}\n"
        "const fn = (v: number): number => v + 1;\n"
    )
    line, column = _cursor(content, "User", 1)
    response = client.post(
        "/api/symbol/insight",
        json={
            "path": "app.ts",
            "content": content,
            "language": "typescript",
            "line": line,
            "column": column,
            "include_diagnostics": False,
            "include_context": False,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["found"] is True
    assert data["language"] == "typescript"
    assert data["symbol"]["name"] == "User"
    assert data["symbol"]["kind"] == "interface"
    line, column = _cursor(content, "greet", 2)
    data = client.post(
        "/api/symbol/insight",
        json={
            "path": "app.ts",
            "content": content,
            "language": "typescript",
            "line": line,
            "column": column,
            "include_diagnostics": False,
            "include_context": False,
        },
    ).json()["data"]
    assert data["symbol"]["name"] == "greet"
    assert data["symbol"]["type"] == "string"
    line, column = _cursor(content, "label", 3)
    data = client.post(
        "/api/symbol/insight",
        json={
            "path": "app.ts",
            "content": content,
            "language": "typescript",
            "line": line,
            "column": column,
            "include_diagnostics": False,
            "include_context": False,
        },
    ).json()["data"]
    assert data["found"] is True
    assert data["symbol"]["kind"] == "variable"
    assert data["symbol"]["type"] == "string"


def test_index_parser_uses_typescript_grammar_and_cpp_method_names() -> None:
    typescript = parse_file(
        "app.ts",
        "interface User { name: string }\nfunction greet(user: User): string { return user.name; }\n",
    )
    assert typescript.parser == "tree-sitter:typescript"
    assert typescript.parse_errors == 0
    assert {chunk.symbol for chunk in typescript.chunks} >= {"User", "greet"}
    cpp = parse_file(
        "counter.cpp",
        "struct A {\n  int bar(int x) { return x; }\n  int helper(int v) { return v; }\n};\n",
    )
    assert {chunk.symbol for chunk in cpp.chunks} == {"A", "bar", "helper"}
    assert {chunk.kind for chunk in cpp.chunks} == {"class", "method"}


def test_symbol_outline_returns_top_level_declarations(client) -> None:
    content = (
        "class Worker:\n"
        "    def run(self):\n"
        "        return 1\n"
        "\n"
        "def top_level():\n"
        "    def nested():\n"
        "        return 2\n"
        "    return nested()\n"
    )
    response = client.post(
        "/api/symbol/outline",
        json={"path": "worker.py", "content": content, "language": "python"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert [item["name"] for item in data["items"]] == ["Worker", "top_level"]
    response = client.post(
        "/api/symbol/outline",
        json={"path": "worker.py", "content": content, "language": "python", "top_level": False},
    )
    all_names = [item["name"] for item in response.json()["data"]["items"]]
    assert {"Worker", "run", "top_level", "nested"} <= set(all_names)


class _FakeLLM:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[str] = []

    def chat(self, *, system, user, json_mode=True, max_tokens=None, temperature=None, model=None, base_url=None, api_key=None, api_style=None, proxy=None):
        self.calls.append(user)
        return ChatResult(content=self.content, model="fake-symbol-model")


def test_symbol_insight_api_preserves_leading_blank_lines(client) -> None:
    content = "\n\n" + MAIN
    response = client.post(
        "/api/symbol/insight",
        json={
            "path": "pkg/main.py",
            "content": content,
            "language": "python",
            "line": 5,
            "column": 5,
            "include_diagnostics": False,
            "include_context": False,
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["found"] is True
    assert data["word"] == "run"
    assert data["word_range"]["start_line"] == 5


def test_symbol_insight_ai_is_explicit_and_uses_model_payload(tmp_path) -> None:
    settings = Settings(
        provider_requested="llm",
        llm_api_key="test-key",
        llm_base_url="http://example.invalid/v1",
        llm_model="fake-model",
        database_path=tmp_path / "history.db",
        embedding_enabled=False,
        fim_enabled=False,
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    fake = _FakeLLM(
        json.dumps(
            {
                "summary": "这个函数把输入长度交给 helper。",
                "risks": [
                    {"severity": "medium", "title": "空输入", "detail": "需要确认空字符串的语义。"}
                ],
                "suggestions": ["补充空字符串用例"],
                "test_ideas": ["空字符串", "普通字符串"],
            },
            ensure_ascii=False,
        )
    )
    service.llm = fake
    content = (
        "def helper(v):\n"
        "    return str(v)\n"
        "\n"
        "def run(user: str) -> str:\n"
        "    return helper(len(user))\n"
    )
    data, meta = service.symbol_insight(
        path="run.py",
        content=content,
        language="python",
        line=5,
        column=12,
        include_diagnostics=False,
        include_context=False,
        include_ai=True,
    )
    assert data["found"] is True
    assert data["ai"]["summary"] == "这个函数把输入长度交给 helper。"
    assert data["ai"]["risks"][0]["severity"] == "medium"
    assert data["ai"]["test_ideas"] == ["空字符串", "普通字符串"]
    assert meta["provider"] == "llm"
    assert meta["model"] == "fake-symbol-model"
    assert len(fake.calls) == 1
    assert "当前符号" in fake.calls[0]
