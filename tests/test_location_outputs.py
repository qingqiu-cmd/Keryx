from __future__ import annotations

import json

from app.config import Settings
from app.db import HistoryStore
from app.llm import ChatResult
from app.service import KeryxService
from app.utils import language_label


class FakeLLM:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        return ChatResult(content=json.dumps(self.payload, ensure_ascii=False), model="fake-model")


def make_service(tmp_path, payload: dict):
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
    service.llm = FakeLLM(payload)
    return service


def diagnose_payload() -> dict:
    return {
        "summary": "测试失败来自三个边界判断。",
        "likely_causes": [
            {
                "cause": "weekly_minutes 的窗口计算错误",
                "confidence": 0.99,
                "explanation": "第七天没有计入。",
            },
            {
                "cause": "normalize_priority 没有校验合法值",
                "confidence": 0.98,
                "explanation": "无效优先级没有抛错。",
            },
            {
                "cause": "validate_minutes 的下界错误",
                "confidence": 0.97,
                "explanation": "0 分钟被接受。",
            },
        ],
        "error_path": [
            {
                "title": "测试调用 validate_minutes",
                "detail": "测试期望 0 分钟抛出 ValueError。",
                "evidence": "tests/test_planner.py:24",
            }
        ],
        "fixes": [
            "把 weekly_minutes 的结束日期改为 start + timedelta(days=6)。",
            "在 normalize_priority 中检查 VALID_PRIORITIES。",
        ],
        "example": {"before": "if minutes < 0:", "after": "if minutes < 1:"},
        "beginner_tip": "边界值要单独测试。",
        "verification": ["重新运行测试。"],
        "checklist": ["检查其他边界。"],
        "focus_line": 5,
        "focus_file": "",
        "focus_function": "",
    }


def test_diagnose_attaches_workspace_index_locations(tmp_path) -> None:
    files = [
        {
            "path": "study_planner/reporting.py",
            "content": "def weekly_minutes(tasks):\n    return 30\n",
        },
        {
            "path": "study_planner/validation.py",
            "content": (
                "def normalize_priority(value):\n    return value\n\n"
                "def validate_minutes(value):\n    return int(value)\n"
            ),
        },
        {
            "path": "tests/test_planner.py",
            "content": (
                "import unittest\n\nclass ValidationTests(unittest.TestCase):\n"
                "    def test_invalid_priority(self):\n        pass\n"
            ),
        },
    ]
    service = make_service(tmp_path, diagnose_payload())
    service.index_workspace(str(tmp_path), files, replace=True)

    data, meta = service.diagnose(
        "FAIL: test_invalid_priority\nAssertionError: ValueError not raised",
        "def validate_minutes(value):\n    return int(value)\n",
        "python",
        root=str(tmp_path),
        file_path="tests/test_planner.py",
    )

    assert meta["provider"] == "llm"
    assert data["file_path"] == "tests/test_planner.py"
    causes = data["likely_causes"]
    assert causes[0]["locations"][0]["file"] == "study_planner/reporting.py"
    assert causes[1]["locations"][0]["name"] == "normalize_priority"
    assert causes[2]["locations"][0]["name"] == "validate_minutes"
    assert data["fix_locations"][0][0]["name"] == "weekly_minutes"
    assert data["fix_locations"][1][0]["file"] == "study_planner/validation.py"
    assert data["error_path"][0]["locations"][0]["name"] == "validate_minutes"
    names = {item["name"] for item in data["locations"]}
    assert {"weekly_minutes", "normalize_priority", "validate_minutes"} <= names
    assert data["focus_file"] == "tests/test_planner.py"
    assert data["focus_function"] == "test_invalid_priority"


def test_diagnose_resolves_combined_code_without_index(tmp_path) -> None:
    reporting = tmp_path / "study_planner" / "reporting.py"
    validation = tmp_path / "study_planner" / "validation.py"
    test_file = tmp_path / "tests" / "test_planner.py"
    code = (
        f"# --- {reporting} ---\n"
        "def weekly_minutes(tasks):\n    return 30\n\n"
        f"# --- {validation} ---\n"
        "def normalize_priority(value):\n    return value\n\n"
        f"# --- {test_file} ---\n"
        "def test_invalid_priority():\n    pass\n"
    )
    service = make_service(tmp_path, diagnose_payload())
    data, _meta = service.diagnose(
        "ValueError not raised",
        code,
        "python",
        file_path="study_planner/models.py",
    )

    assert data["likely_causes"][0]["locations"][0]["file"] == "study_planner/reporting.py"
    assert data["likely_causes"][1]["locations"][0]["file"] == "study_planner/validation.py"
    assert data["fix_locations"][0][0]["name"] == "weekly_minutes"


def test_review_explain_tests_docs_carry_source_file(tmp_path) -> None:
    settings = Settings(
        provider_requested="offline",
        database_path=tmp_path / "history.db",
        embedding_enabled=False,
        fim_enabled=False,
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))

    review, _ = service.review(
        "def add(a, b):\n    return a + b\n",
        "python",
        file_path="study_planner/math_utils.py",
    )
    assert review["file_path"] == "study_planner/math_utils.py"
    assert all(issue["file"] == "study_planner/math_utils.py" for issue in review["issues"])

    explain, _ = service.explain(
        "def add(a, b):\n    return a + b\n",
        "python",
        file_path="study_planner/math_utils.py",
    )
    assert explain["file_path"] == "study_planner/math_utils.py"
    assert all(point["file"] == "study_planner/math_utils.py" for point in explain["points"])

    tests, _ = service.tests(
        "def add(a, b):\n    return a + b\n",
        "python",
        file_path="study_planner/math_utils.py",
    )
    assert tests["file_path"] == "study_planner/math_utils.py"

    docs, _ = service.docs(
        "def add(a, b):\n    return a + b\n",
        "python",
        file_path="study_planner/math_utils.py",
    )
    assert docs["file_path"] == "study_planner/math_utils.py"


def test_diagnose_splits_examples_by_file(tmp_path) -> None:
    files = [
        {
            "path": "study_planner/reporting.py",
            "content": "def weekly_minutes(tasks):\n    return 30\n",
        },
        {
            "path": "study_planner/validation.py",
            "content": "def normalize_priority(value):\n    return value\n",
        },
    ]
    payload = diagnose_payload()
    payload["example"] = {
        "files": [
            {
                "file": "reporting.py",
                "function": "weekly_minutes",
                "line": 0,
                "before": "end = start + timedelta(days=5)",
                "after": "end = start + timedelta(days=6)",
            },
            {
                "file": "validation.py",
                "function": "normalize_priority",
                "line": 0,
                "before": "return clean",
                "after": 'if clean not in VALID_PRIORITIES:\n    raise ValueError("bad")',
            },
        ]
    }
    service = make_service(tmp_path, payload)
    service.index_workspace(str(tmp_path), files, replace=True)
    data, _meta = service.diagnose(
        "ValueError not raised",
        "def validate_minutes(value):\n    return int(value)\n",
        "python",
        root=str(tmp_path),
        file_path="study_planner/validation.py",
    )

    entries = data["example_files"]
    assert [item["file"] for item in entries] == [
        "study_planner/reporting.py",
        "study_planner/validation.py",
    ]
    assert [item["function"] for item in entries] == [
        "weekly_minutes",
        "normalize_priority",
    ]
    assert entries[0]["line"] == 1
    assert "timedelta(days=6)" in entries[0]["after"]
    assert entries[1]["line"] == 1
    assert data["example"] is None
