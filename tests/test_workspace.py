from __future__ import annotations


def review(client, files):
    response = client.post("/api/workspace/review", json={"files": files})
    return response


def rules(payload):
    return {item["rule_id"] for item in payload["data"]["issues"]}


def test_python_cross_file_missing_symbol_and_duplicate_requirement(client):
    client.delete("/api/history")
    response = review(
        client,
        [
            {
                "path": "pkg/main.py",
                "content": "from .utils import missing_name\n",
                "language": "auto",
            },
            {
                "path": "pkg/utils.py",
                "content": "def real_name():\n    return 1\n",
                "language": "auto",
            },
            {
                "path": "requirements.txt",
                "content": "requests==2.0\nrequests>=3.0\n",
                "language": "auto",
            },
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["ok"] is True
    assert "py.missing-local-symbol" in rules(payload)
    assert "dep.conflicting-version" in rules(payload)
    assert payload["data"]["metrics"]["file_count"] == 3
    assert payload["data"]["session_id"]


def test_python_missing_relative_module_and_cycle(client):
    response = review(
        client,
        [
            {"path": "pkg/a.py", "content": "from .b import value\n", "language": "auto"},
            {"path": "pkg/b.py", "content": "from .a import thing\nvalue = 1\nthing = 2\n", "language": "auto"},
            {"path": "pkg/missing.py", "content": "x = 1\n", "language": "auto"},
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "py.import-cycle" in rules(payload)


def test_javascript_missing_export_and_missing_module(client):
    response = review(
        client,
        [
            {
                "path": "src/main.js",
                "content": "import { missing } from './utils';\nimport './nope';\n",
                "language": "auto",
            },
            {
                "path": "src/utils.js",
                "content": "export function real() { return 1; }\n",
                "language": "auto",
            },
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "js.missing-export" in rules(payload)
    assert "js.missing-local-module" in rules(payload)


def test_java_duplicate_class_and_missing_import(client):
    response = review(
        client,
        [
            {
                "path": "src/main/java/com/example/User.java",
                "content": "package com.example;\nimport com.example.service.Missing;\npublic class User {}\n",
                "language": "auto",
            },
            {
                "path": "src/main/java/com/example/sub/User.java",
                "content": "package com.example;\npublic class User {}\n",
                "language": "auto",
            },
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "java.duplicate-class" in rules(payload)
    assert "java.missing-local-import" in rules(payload)
    assert "java.package-path" in rules(payload)


def test_cpp_missing_header_and_duplicate_definition(client):
    response = review(
        client,
        [
            {
                "path": "src/a.cpp",
                "content": '#include "missing.h"\nint add(int a, int b) { return a + b; }\nint main() { return 0; }\n',
                "language": "auto",
            },
            {
                "path": "src/b.cpp",
                "content": "int add(int a, int b) { return a - b; }\nint main() { return 1; }\n",
                "language": "auto",
            },
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "cpp.missing-local-header" in rules(payload)
    assert "cpp.duplicate-definition" in rules(payload)


def test_dependency_conflicts_in_package_json(client):
    response = review(
        client,
        [
            {
                "path": "package.json",
                "content": (
                    '{\n'
                    '  "dependencies": {"react": "^18.0.0"},\n'
                    '  "devDependencies": {"react": "^17.0.0"}\n'
                    '}\n'
                ),
                "language": "auto",
            }
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "dep.conflicting-version" in rules(payload)


def test_workspace_session_and_history_have_no_code_bodies(client):
    client.delete("/api/history")
    response = review(
        client,
        [
            {
                "path": "main.py",
                "content": "from utils import missing\n",
                "language": "auto",
            },
            {"path": "utils.py", "content": "x = 1\n", "language": "auto"},
        ],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    session_id = payload["data"]["session_id"]
    assert session_id
    loaded = client.get(f"/api/workspace/sessions/{session_id}")
    assert loaded.status_code == 200, loaded.text
    loaded_data = loaded.json()["data"]
    assert loaded_data["session_id"] == session_id
    assert loaded_data["files"][0]["content"] == payload["data"]["files"][0]["content"]

    history = client.get("/api/history").json()["data"]["items"]
    assert history
    assert history[0]["action"] == "workspace"
    serialized = str(history[0])
    assert "from utils import missing" not in serialized
    assert "content" not in history[0]


def test_missing_session_returns_404(client):
    response = client.get("/api/workspace/sessions/not-a-real-session")
    assert response.status_code == 404


def test_workspace_validation_rejects_bad_paths_and_limits(client):
    absolute = review(
        client,
        [{"path": "/etc/passwd", "content": "x", "language": "auto"}],
    )
    assert absolute.status_code == 422
    traversal = review(
        client,
        [{"path": "pkg/../main.py", "content": "x", "language": "auto"}],
    )
    assert traversal.status_code == 422
    duplicate = review(
        client,
        [
            {"path": "a.py", "content": "x", "language": "auto"},
            {"path": "a.py", "content": "y", "language": "auto"},
        ],
    )
    assert duplicate.status_code == 422

    too_many = review(
        client,
        [
            {"path": f"f{index}.py", "content": "x", "language": "auto"}
            for index in range(81)
        ],
    )
    assert too_many.status_code == 422

    too_large = review(
        client,
        [{"path": "a.py", "content": "x" * 200001, "language": "auto"}],
    )
    assert too_large.status_code == 422


def test_workspace_llm_issues_are_merged_and_validated(tmp_path):
    import json

    from app.config import Settings
    from app.db import HistoryStore
    from app.llm import ChatResult
    from app.service import KeryxService

    class FakeLLM:
        def chat(self, *, system, user, json_mode=True, max_tokens=None, temperature=None, model=None, base_url=None, api_key=None, api_style=None, proxy=None):
            return ChatResult(
                content=json.dumps(
                    {
                        "summary": "模型发现跨文件契约不一致。",
                        "extra_issues": [
                            {
                                "severity": "high",
                                "file": "pkg/utils.py",
                                "line": 1,
                                "category": "imports",
                                "title": "调用方依赖了不存在的参数",
                                "message": "main.py 与 utils.py 的函数签名不一致。",
                                "suggestion": "统一参数名称并更新调用方。",
                                "related_files": ["pkg/main.py", "not-loaded.py"],
                            },
                            {
                                "severity": "high",
                                "file": "not-loaded.py",
                                "line": 1,
                                "title": "无效文件",
                                "message": "不应被采用。",
                                "suggestion": "",
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                model="fake-workspace-model",
            )

    settings = Settings(
        provider_requested="llm",
        llm_api_key="test-key",
        llm_base_url="http://example.invalid/v1",
        llm_model="fake-workspace-model",
        database_path=tmp_path / "history.db",
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    service.llm = FakeLLM()
    data, meta = service.workspace_review(
        [
            {
                "path": "pkg/main.py",
                "content": "from .utils import real_name\n",
                "language": "auto",
            },
            {
                "path": "pkg/utils.py",
                "content": "def real_name():\n    return 1\n",
                "language": "auto",
            },
        ]
    )
    assert meta["provider"] == "llm"
    assert any(issue["source"] == "llm" for issue in data["issues"])
    llm_issue = next(issue for issue in data["issues"] if issue["source"] == "llm")
    assert llm_issue["file"] == "pkg/utils.py"
    assert llm_issue["related_files"] == ["pkg/main.py"]
    assert "语义级跨文件问题由模型补充" in data["notes"]


def test_cpp_file_scope_statement_is_flagged(client):
    response = review(
        client,
        [
            {
                "path": "native/export.cpp",
                "content": (
                    "#include <cstdio>\n"
                    "int main() { return 0; }\n"
                    "printf(\"exported %d\\n\", 0);\n"
                ),
                "language": "auto",
            }
        ],
    )
    assert response.status_code == 200
    payload = response.json()
    assert "cpp.file-scope-statement" in rules(payload)


def test_workspace_runs_ruff_external_checks(client):
    import pytest

    from app.static_tools import tool_status

    if not tool_status()["ruff"]:
        pytest.skip("ruff is not installed in this environment")
    response = review(
        client,
        [
            {
                "path": "lint_target.py",
                "content": "def f():\n    unused = 1\n    return 2\n",
                "language": "auto",
            }
        ],
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["metrics"]["external_tool_issues"] >= 1
    assert any(
        issue.get("source") == "ruff"
        and "F841" in str(issue.get("title") or "")
        for issue in data["issues"]
    )


def test_workspace_runs_node_syntax_checks(client):
    import pytest

    from app.static_tools import tool_status

    if not tool_status()["node"]:
        pytest.skip("node is not installed in this environment")
    response = review(
        client,
        [
            {
                "path": "broken.js",
                "content": "function broken( { return 1;\n",
                "language": "auto",
            }
        ],
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert any(
        issue.get("source") == "node"
        and issue.get("category") == "syntax"
        for issue in data["issues"]
    )


def test_workspace_english_with_header(client):
    import re

    response = client.post(
        "/api/workspace/review",
        json={
            "files": [
                {"path": "pkg/main.py", "content": "from .utils import missing_name\n", "language": "auto"},
                {"path": "pkg/utils.py", "content": "def real_name():\n    return 1\n", "language": "auto"},
            ]
        },
        headers={"X-Keryx-UI-Language": "en"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    data = payload["data"]
    assert data["summary"]
    assert not re.search(r"[\u4e00-\u9fff]", data["summary"])
    for item in data["issues"]:
        for key in ("message", "detail", "suggestion", "evidence", "fix"):
            value = item.get(key)
            if isinstance(value, str):
                assert not re.search(r"[\u4e00-\u9fff]", value), (key, value)
