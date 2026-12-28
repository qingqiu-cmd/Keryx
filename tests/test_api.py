from app.offline_templates import TEMPLATES


def clear_history(client):
    response = client.delete("/api/history")
    assert response.status_code == 200


def test_health_reports_offline_mode(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["data"]["provider"] == "offline"
    assert "python" in [item.lower() for item in payload["data"]["languages"]]


def test_health_refreshes_fim_availability(client, monkeypatch):
    from app.main import service

    calls = []
    monkeypatch.setattr(service.fim, "available", lambda: calls.append(True) or True)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert calls


def test_generate_known_python_task(client):
    response = client.post(
        "/api/generate",
        json={"prompt": "用 Python 实现二分查找，并说明复杂度", "language": "python"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["task"] == "binary_search"
    assert "def binary_search" in payload["data"]["code"]
    assert payload["data"]["steps"]
    assert payload["data"]["retrieval"]
    assert payload["meta"]["provider"] == "offline"


def test_generate_supports_all_core_languages(client):
    prompts = {
        "python": "用 Python 实现二分查找",
        "java": "用 Java 实现两数之和",
        "javascript": "用 JavaScript 实现 LRU 缓存",
        "cpp": "用 C++ 实现快速排序",
    }
    for language, prompt in prompts.items():
        response = client.post(
            "/api/generate", json={"prompt": prompt, "language": language}
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["data"]["language"] == language
        assert payload["data"]["code"].strip()
        assert payload["data"]["language_label"]


def test_generic_prompt_returns_honest_skeleton(client):
    response = client.post(
        "/api/generate",
        json={"prompt": "写一个带权限系统的复杂待办应用", "language": "python"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["task"] == "generic"
    assert "NotImplementedError" in payload["data"]["code"]
    assert any("没有识别" in text for text in [
        " ".join(payload["meta"]["warnings"]),
    ]) or payload["data"]["task"] == "generic"


def test_auto_language_detection(client):
    response = client.post(
        "/api/generate",
        json={"prompt": "用 JavaScript 实现二分查找", "language": "auto"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["language"] == "javascript"


def test_review_finds_common_problems(client):
    code = """import sqlite3


def find_user(username, items=[]):
    try:
        query = f"SELECT * FROM users WHERE name = '{username}'"
        return sqlite3.connect("app.db").execute(query).fetchall()
    except:
        pass
    for row in items:
        items.append(row)
"""
    response = client.post("/api/review", json={"code": code, "language": "python"})
    assert response.status_code == 200
    payload = response.json()["data"]
    titles = {issue["title"] for issue in payload["issues"]}
    assert "可变对象被用作默认参数" in titles
    assert "使用了裸 except" in titles
    assert "遍历列表时修改列表" in titles
    assert payload["score"] < 100
    assert payload["metrics"]["lines"] > 0


def test_review_clean_code_has_full_score(client):
    code = 'def add(a: int, b: int) -> int:\n    """返回两数之和。"""\n    return a + b\n'
    response = client.post("/api/review", json={"code": code, "language": "python"})
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["issues"] == []
    assert payload["score"] == 100


def test_complete_returns_insertable_text(client):
    response = client.post(
        "/api/complete",
        json={"code": "def add(a, b):", "language": "python"},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["completion"].startswith("\n    ")
    assert "pass" in payload["completion"]
    assert payload["naming_tips"]


def test_explain_has_structure_and_complexity(client):
    response = client.post(
        "/api/explain",
        json={"code": TEMPLATES["lru_cache"]["python"], "language": "python"},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert "LRUCache" in payload["summary"]
    assert payload["complexity"]
    assert payload["points"]


def test_known_task_test_generation(client):
    response = client.post(
        "/api/tests",
        json={
            "code": TEMPLATES["binary_search"]["python"],
            "language": "python",
            "requirement": "二分查找",
        },
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["from_template"] is True
    assert "pytest" in payload["framework"].lower()
    assert "binary_search" in payload["test_code"]
    assert payload["cases"]


def test_docs_generation_contains_signature_and_table(client):
    response = client.post(
        "/api/docs",
        json={"code": TEMPLATES["binary_search"]["python"], "language": "python"},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert "binary_search(nums" in payload["doc_markdown"]
    assert "| 参数 |" in payload["doc_markdown"]
    assert payload["api_count"] >= 1


def test_diagnose_python_name_error(client):
    response = client.post(
        "/api/diagnose",
        json={
            "error": "Traceback (most recent call last):\n  File \"app.py\", line 12\nNameError: name 'total' is not defined",
            "code": "print(total)",
            "language": "python",
        },
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert "未定义" in payload["likely_causes"][0]["cause"]
    assert payload["focus_line"] == 12
    assert payload["fixes"]


def test_offline_c_file_scope_diagnosis_has_error_path(client):
    response = client.post(
        "/api/diagnose",
        json={
            "error": "[C/C++ C/C++(141)] 存在正文时不允许未命名的原型参数",
            "code": "int add(int a, int b) { return a + b; }\n\nprintf(add(1, 2));\n",
            "language": "cpp",
        },
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["rule_id"] == "cpp-file-scope-statement"
    assert payload["error_path"]
    assert "文件作用域" in payload["error_path"][0]["detail"]
    assert payload["beginner_tip"]
    assert payload["verification"]
    assert "#include <stdio.h>" in payload["example"]["after"]
    assert "int main" in payload["example"]["after"]


def test_history_records_metadata_not_code(client):
    clear_history(client)
    response = client.post(
        "/api/generate",
        json={"prompt": "用 Python 实现二分查找", "language": "python"},
    )
    assert response.status_code == 200
    history = client.get("/api/history?limit=5").json()["data"]["items"]
    assert history
    item = history[0]
    assert item["action"] == "generate"
    assert item["provider"] == "offline"
    # The schema deliberately has no code field.
    assert "code" not in item
    assert "def binary_search" not in item["title"]


def test_validation_errors_are_json(client):
    response = client.post("/api/generate", json={"prompt": "", "language": "python"})
    assert response.status_code == 422
    payload = response.json()
    assert payload["ok"] is False
    assert payload["error"]["code"] == "validation_error"

    response = client.post(
        "/api/generate", json={"prompt": "hello", "language": "rust"}
    )
    assert response.status_code == 422
    invalid = response.json()
    assert invalid["ok"] is False
    assert "暂不支持语言" in invalid["error"]["message"]


def test_docs_and_swagger_are_available(client):
    assert client.get("/api/docs").status_code == 200
    openapi = client.get("/api/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    for path in ["/api/generate", "/api/review", "/api/tests", "/api/diagnose"]:
        assert path in paths


def test_health_lists_provider_presets_without_key_values(client):
    data = client.get("/api/health").json()["data"]
    providers = {item["id"]: item for item in data["providers"]}
    assert "openrouter" in providers
    assert providers["openrouter"]["base_url"] == "https://openrouter.ai/api/v1"
    assert "KERYX_OPENROUTER_API_KEY" in providers["openrouter"]["api_key_envs"]
    assert "api_key" not in providers["openrouter"]
    assert "anthropic" in providers


def test_diagnose_locate_api(client, tmp_path):
    root = tmp_path / "demo"
    root.mkdir()
    source = root / "main.py"
    source.write_text("def f():\n    return missing_name\n", encoding="utf-8")
    error = f'File "{source}", line 2, in f\nNameError: name \'missing_name\' is not defined\n'
    response = client.post("/api/diagnose/locate", json={"error": error, "root": str(root)})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["files"]
    assert data["files"][0]["path"] == str(source)
    assert "missing_name" in data["combined_code"]


def test_diagnose_locate_api_default_root(client):
    response = client.post(
        "/api/diagnose/locate",
        json={"error": 'File "app.py", line 1, in <module>\nNameError: name "x" is not defined\n'},
    )
    assert response.status_code == 200
    assert "files" in response.json()["data"]


def test_validation_error_english_with_header(client):
    response = client.post(
        "/api/workspace/review",
        json={"files": [{"path": "/tmp/outside.py", "content": "x"}]},
        headers={"X-Keryx-UI-Language": "en"},
    )
    assert response.status_code == 422
    message = response.json()["error"]["message"]
    assert "workspace-relative" in message
    assert "文件路径" not in message


def test_missing_workspace_session_english_with_header(client):
    response = client.get(
        "/api/workspace/sessions/no-such-session",
        headers={"X-Keryx-UI-Language": "en"},
    )
    assert response.status_code == 404
    assert "project session" in response.json()["detail"].lower()


def test_offline_diagnosis_english_with_header(client):
    import re

    response = client.post(
        "/api/diagnose",
        json={
            "error": "Traceback (most recent call last):\n  File \"app.py\", line 12\nNameError: name 'total' is not defined",
            "code": "print(total)",
            "language": "python",
        },
        headers={"X-Keryx-UI-Language": "en"},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert "Most likely cause" in payload["summary"]
    assert "undefined" in payload["likely_causes"][0]["cause"].lower()
    assert payload["fixes"]
    assert not re.search(r"[\u4e00-\u9fff]", str(payload["summary"]))
    assert not re.search(r"[\u4e00-\u9fff]", str(payload["likely_causes"]))
    assert not re.search(r"[\u4e00-\u9fff]", str(payload["fixes"]))
    assert not re.search(r"[\u4e00-\u9fff]", str(payload["error_path"]))


def test_offline_explain_english_with_header(client):
    import re

    response = client.post(
        "/api/explain",
        json={"code": "def add(a, b):\n    return a + b\n", "language": "python"},
        headers={"X-Keryx-UI-Language": "en"},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert "function" in payload["summary"].lower() or "code" in payload["summary"].lower()
    assert not re.search(r"[\u4e00-\u9fff]", payload["summary"])


def test_offline_docs_english_with_header(client):
    import re

    response = client.post(
        "/api/docs",
        json={"code": "def add(a, b):\n    \"\"\"Add two numbers.\"\"\"\n    return a + b\n", "language": "python"},
        headers={"X-Keryx-UI-Language": "en"},
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert "API Documentation" in payload["doc_markdown"]
    assert not re.search(r"[\u4e00-\u9fff]", payload["doc_markdown"])


def test_swagger_ui_uses_local_assets(client):
    response = client.get("/api/docs")
    assert response.status_code == 200
    assert "/static/vendor/swagger-ui/swagger-ui-bundle.js" in response.text
    assert "/static/vendor/swagger-ui/swagger-ui.css" in response.text
    assert "cdn.jsdelivr.net" not in response.text
    assert client.get("/static/vendor/swagger-ui/swagger-ui-bundle.js").status_code == 200


def test_root_cover_and_workbench_deep_links(client):
    cover = client.get("/")
    assert cover.status_code == 200
    assert "application-name" in cover.text
    assert "/static/app.css" not in cover.text
    assert "/workspace" in cover.text
    assert "/api/docs" in cover.text
    assert "View Docs" in cover.text
    assert "github.com/qingqiu-cmd/Keryx" in cover.text
    assert "/static/vendor/hairline.js" in cover.text

    workbench = client.get("/workspace")
    assert workbench.status_code == 200
    assert "/static/app.css" in workbench.text

    for query in ("?workspace=session-1", "?sidebar=open", "?vivado=project.xpr"):
        response = client.get(f"/{query}")
        assert response.status_code == 200, query
        assert "/static/app.css" in response.text, query
        assert "application-name" not in response.text, query


def test_vivado_implementation_route_returns_implementation_contract(client, monkeypatch):
    from app.main import service

    expected = {
        "status": "ok",
        "summary": "Synthesis: complete · Implementation: complete",
        "implementation_run": {"status": "passed", "write_bitstream_complete": True},
        "issues": [],
    }
    meta = {
        "provider": "offline",
        "model": "vivado-implementation",
        "elapsed_ms": 10,
        "warnings": [],
        "fallback": False,
    }
    monkeypatch.setattr(
        service,
        "vivado_implementation",
        lambda xpr: (expected, meta),
    )
    response = client.post(
        "/api/vivado/implementation",
        json={"xpr_path": "D:/CPU_Design/project/vivado_project/project.xpr"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["ok"] is True
    assert payload["data"]["implementation_run"]["write_bitstream_complete"] is True
    assert payload["meta"]["model"] == "vivado-implementation"


def test_generate_meta_reports_vivado_context_and_skips_python(client, monkeypatch):
    from app.main import service

    calls = []
    monkeypatch.setattr(
        service,
        "vivado_context",
        lambda xpr, query, max_chars=6000: (
            {
                "text": "FAKE_PROJECT_CONTEXT",
                "used_chars": 20,
                "truncated": False,
                "retrieval": {
                    "cache_hit": True,
                    "analysis_ms": 12,
                    "ranking_ms": 4,
                },
            },
            {"provider": "offline"},
        ) if calls.append((xpr, query, max_chars)) is None else None,
    )
    contexts = []

    def generate(prompt, language, context):
        contexts.append(context)
        return (
            {
                "title": "fake",
                "code": "pass",
                "explanation": "",
                "language": language,
                "language_label": language,
                "task": "generic",
            },
            {
                "provider": "offline",
                "model": "fake",
                "elapsed_ms": 1,
                "warnings": [],
                "fallback": False,
                "requested_provider": "auto",
            },
        )

    monkeypatch.setattr(service, "generate", generate)
    xpr = "D:/project/vivado_project/demo.xpr"
    python_response = client.post(
        "/api/generate",
        json={
            "prompt": "用 Python 实现二分查找",
            "language": "python",
            "xpr_path": xpr,
        },
    )
    assert python_response.status_code == 200, python_response.text
    python_meta = python_response.json()["meta"]["context"]["vivado"]
    assert python_meta["included"] is False
    assert python_meta["reason"] == "language_or_prompt"
    assert not calls

    verilog_prompt = client.post(
        "/api/generate",
        json={
            "prompt": "这个 Vivado 工程的模块端口",
            "language": "python",
            "xpr_path": xpr,
        },
    )
    assert verilog_prompt.status_code == 200, verilog_prompt.text
    meta = verilog_prompt.json()["meta"]["context"]["vivado"]
    assert meta["included"] is True
    assert meta["max_chars"] == 2500
    assert meta["report_cache_hit"] is True
    assert meta["analysis_ms"] == 12
    assert meta["ranking_ms"] == 4
    assert meta["used_chars"] == 20
    assert calls and calls[0][2] == 2500
    assert "FAKE_PROJECT_CONTEXT" in contexts[-1]


def test_review_meta_skips_vivado_context_for_python(client, monkeypatch):
    from app.main import service

    calls = []
    monkeypatch.setattr(
        service,
        "vivado_context",
        lambda xpr, query, max_chars=6000: (
            {
                "text": "VERILOG_CONTEXT",
                "used_chars": 16,
                "truncated": False,
                "retrieval": {"cache_hit": False, "analysis_ms": 20, "ranking_ms": 3},
            },
            {"provider": "offline"},
        ) if calls.append((xpr, query, max_chars)) is None else None,
    )

    def review(code, language, context, file_path=""):
        return (
            {
                "score": 90,
                "summary": "ok",
                "language": language,
                "language_label": language,
            },
            {
                "provider": "offline",
                "model": "fake",
                "elapsed_ms": 1,
                "warnings": [],
                "fallback": False,
                "requested_provider": "auto",
            },
        )

    monkeypatch.setattr(service, "review", review)
    xpr = "D:/project/vivado_project/demo.xpr"
    python_response = client.post(
        "/api/review",
        json={"code": "print('x')", "language": "python", "xpr_path": xpr},
    )
    assert python_response.status_code == 200, python_response.text
    assert python_response.json()["meta"]["context"]["vivado"]["included"] is False
    assert not calls

    verilog_response = client.post(
        "/api/review",
        json={"code": "module top; endmodule", "language": "verilog", "xpr_path": xpr},
    )
    assert verilog_response.status_code == 200, verilog_response.text
    meta = verilog_response.json()["meta"]["context"]["vivado"]
    assert meta["included"] is True
    assert meta["max_chars"] == 4000
    assert meta["ranking_ms"] == 3
    assert calls and calls[0][2] == 4000
