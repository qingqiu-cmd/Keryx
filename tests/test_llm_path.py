import json

from app.config import Settings
from app.db import HistoryStore
from app.llm import ChatResult
from app.service import KeryxService


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, *, system, user, json_mode=True, max_tokens=None, temperature=None, model=None, base_url=None, api_key=None, api_style=None, proxy=None):
        self.calls.append(user)
        content = self.responses.pop(0) if self.responses else "{}"
        return ChatResult(content=content, model="fake-model")


def make_service(tmp_path, responses):
    settings = Settings(
        provider_requested="llm",
        llm_api_key="test-key",
        llm_base_url="http://example.invalid/v1",
        llm_model="fake-model",
        database_path=tmp_path / "history.db",
    )
    service = KeryxService(settings, HistoryStore(settings.database_path))
    fake = FakeLLM(responses)
    service.llm = fake
    return service, fake


def generation_payload(code, title="生成结果"):
    return json.dumps(
        {
            "title": title,
            "code": code,
            "explanation": "这是解释。",
            "follow_ups": ["一", "二", "三"],
        },
        ensure_ascii=False,
    )


def test_generation_runs_one_repair_after_security_finding(tmp_path):
    bad = "def run(user):\n    return eval(user)\n"
    good = "def run(user):\n    return str(user)\n"
    service, fake = make_service(
        tmp_path,
        [generation_payload(bad), generation_payload(good, "修复后")],
    )

    data, meta = service.generate("写一个处理用户输入的函数", "python", "")

    assert len(fake.calls) == 2
    assert meta["provider"] == "llm"
    assert meta["fallback"] is False
    assert data["title"] == "修复后"
    assert "eval" not in data["code"]
    assert any(step["title"] == "自动修复" for step in data["steps"])


def test_generation_falls_back_when_model_returns_invalid_json(tmp_path):
    service, _fake = make_service(tmp_path, ["this is not json"])

    data, meta = service.generate("用 Python 实现二分查找", "python", "")

    assert meta["provider"] == "offline"
    assert meta["fallback"] is True
    assert data["task"] == "binary_search"
    assert "def binary_search" in data["code"]


def test_review_merges_model_findings_with_static_findings(tmp_path):
    review_json = json.dumps(
        {
            "summary": "整体可用，但边界处理不足。",
            "extra_issues": [
                {
                    "severity": "medium",
                    "line": 2,
                    "category": "correctness",
                    "title": "未处理除零",
                    "message": "x 为 0 时会抛异常。",
                    "suggestion": "先判断 x == 0。",
                }
            ],
            "optimizations": ["把校验提取成独立函数"],
            "refactor_note": "先补参数校验。",
        },
        ensure_ascii=False,
    )
    service, _fake = make_service(tmp_path, [review_json])

    data, meta = service.review("def reciprocal(x):\n    return 1 / x\n", "python")

    assert meta["provider"] == "llm"
    assert any(issue["source"] == "llm" for issue in data["issues"])
    assert data["refactor_note"] == "先补参数校验。"
    assert data["score"] < 100


def test_completion_preserves_leading_indentation(tmp_path):
    completion_json = json.dumps(
        {
            "suggestions": [
                {"label": "函数体", "text": "    pass\n", "detail": "演示"}
            ],
            "naming_tips": ["使用表达用途的名字"],
        },
        ensure_ascii=False,
    )
    service, _fake = make_service(tmp_path, [completion_json])

    data, meta = service.complete("def add(a, b):\n", "python")

    assert meta["provider"] == "llm"
    assert data["completion"] == "    pass\n"


def test_invalid_python_test_code_falls_back(tmp_path):
    tests_json = json.dumps(
        {
            "title": "坏测试",
            "test_code": "def broken(:\n",
            "framework": "pytest",
            "cases": [],
            "how_to_run": "pytest",
            "notes": "",
        },
        ensure_ascii=False,
    )
    service, _fake = make_service(tmp_path, [tests_json])

    data, meta = service.tests("def add(a, b):\n    return a + b\n", "python", "加法")

    assert meta["provider"] == "offline"
    assert meta["fallback"] is True
    assert data["test_code"]


def test_example_placeholder_key_is_not_treated_as_configured() -> None:
    settings = Settings(provider_requested="auto", llm_api_key="sk-your-key-here")
    assert settings.llm_ready is False
    assert settings.active_provider == "offline"


def test_fast_model_routing_is_opt_in() -> None:
    settings = Settings(
        provider_requested="auto",
        llm_model="base-model",
        llm_model_fast="fast-model",
    )
    assert settings.model_for("complete") == "fast-model"
    assert settings.model_for("review") == "base-model"
    assert Settings(provider_requested="auto", llm_model="base-model").model_for("complete") == "base-model"


def test_verilog_language_support() -> None:
    from app.offline import generate_offline
    from app.testgen import generate_tests_offline
    from app.utils import detect_language, detect_language_from_code, normalize_language

    assert normalize_language("verilog") == "verilog"
    assert normalize_language("sv") == "verilog"
    assert normalize_language("systemverilog") == "verilog"
    assert detect_language("写一个 Verilog LED 计数器") == "verilog"
    assert detect_language_from_code("module foo; endmodule") == "verilog"

    generated = generate_offline("写一个 LED 计数器", "verilog")
    assert "module" in generated["code"]
    tests = generate_tests_offline("module foo; endmodule", "verilog")
    assert "testbench" in tests["framework"]


def test_test_generation_prompt_forbids_invented_runtime_type_checks() -> None:
    from app.prompts import build_tests_messages

    _, user = build_tests_messages(
        "def multiply(a: int, b: int) -> int:\n    return a * b\n",
        "python",
        "覆盖正常输入",
    )
    assert "不代表运行时会做类型校验" in user
    assert "Java/C++ 的类型错误通常是编译期错误" in user
    assert "不要声称已经执行或通过" in user
    assert "每个异常断言都要在 notes 里指出对应实现依据" in user


def test_diagnose_prompt_and_llm_payload_keep_error_path(tmp_path):
    import app.prompts as prompts

    _, user = prompts.build_diagnose_messages(
        "NameError: name 'total' is not defined",
        "print(total)",
        "python",
        "规则命中：py-nameerror",
    )
    assert "error_path" in user
    assert "example.files" in user
    assert "面向基础程序员" in user
    assert "beginner_tip" in user
    assert "verification" in user

    payload = {
        "summary": "变量 total 在输出前还没有赋值。",
        "likely_causes": [
            {
                "cause": "变量未初始化",
                "confidence": 0.93,
                "explanation": "代码直接读取了 total。",
            }
        ],
        "error_path": [
            {
                "title": "解释器执行到 print(total)",
                "detail": "当前作用域没有 total。",
                "evidence": "第 1 行 print(total)",
            },
            {
                "title": "于是抛出 NameError",
                "detail": "读取未定义变量会失败。",
                "evidence": "NameError: name 'total' is not defined",
            },
        ],
        "fixes": ["在读取前先写 total = 0。"],
        "example": {"before": "print(total)", "after": "total = 0\nprint(total)"},
        "beginner_tip": "变量必须先赋值再使用。",
        "verification": ["重新运行，确认 NameError 消失。"],
        "checklist": ["检查是否有拼写错误。"],
        "focus_line": 1,
    }
    service, _fake = make_service(tmp_path, [json.dumps(payload)])
    data, meta = service.diagnose(
        "NameError: name 'total' is not defined",
        "print(total)",
        "python",
    )
    assert meta["provider"] == "llm"
    assert data["error_path"][0]["title"] == "解释器执行到 print(total)"
    assert data["error_path"][0]["evidence"] == "第 1 行 print(total)"
    assert data["beginner_tip"] == "变量必须先赋值再使用。"
    assert data["verification"] == ["重新运行，确认 NameError 消失。"]
    assert data["focus_line"] == 1


def test_all_llm_prompts_share_python_tutorial_style_guide() -> None:
    import app.prompts as prompts

    base = prompts.SYSTEM_BASE
    for needle in ("Python 官方中文教程", "专业术语", "不照抄", "JSON 结构"):
        assert needle in base

    # Each builder is a factory so the same coverage check can run in both UI
    # languages.  A new build_*_messages function must be added here; the set
    # comparison below then keeps the style audit from silently missing it.
    samples = {
        "build_generation_messages": lambda: prompts.build_generation_messages(
            "写一个加法函数", "python", "", ""
        ),
        "build_repair_messages": lambda: prompts.build_repair_messages(
            "修复", "python", "", "def f(): pass", [], ""
        ),
        "build_workspace_messages": lambda: prompts.build_workspace_messages(
            [
                {
                    "path": "a.py",
                    "content": "x = 1",
                    "language": "python",
                    "role": "source",
                    "issue_count": 0,
                }
            ],
            [],
        ),
        "build_contextual_completion_messages": lambda: prompts.build_contextual_completion_messages(
            "x = ", "", "", "a.py", "python"
        ),
        "build_review_messages": lambda: prompts.build_review_messages(
            "def f(): pass", "python", [], ""
        ),
        "build_tests_messages": lambda: prompts.build_tests_messages(
            "def add(a, b): return a + b", "python", ""
        ),
        "build_docs_messages": lambda: prompts.build_docs_messages("def f(): pass", "python"),
        "build_explain_messages": lambda: prompts.build_explain_messages("def f(): pass", "python"),
        "build_ask_messages": lambda: prompts.build_ask_messages(
            "这段代码做什么？", "x = 1", "python"
        ),
        "build_diagnose_messages": lambda: prompts.build_diagnose_messages(
            "ValueError", "x = int('a')", "python", ""
        ),
        "build_symbol_insight_messages": lambda: prompts.build_symbol_insight_messages(
            {"path": "a.py", "name": "f", "kind": "function"},
            "def f(): pass",
            "python",
        ),
        "build_completion_messages": lambda: prompts.build_completion_messages(
            "def f():", "python"
        ),
    }
    builders = {
        name
        for name, value in vars(prompts).items()
        if name.startswith("build_")
        and name.endswith("_messages")
        and callable(value)
    }
    assert builders == set(samples)

    for name, factory in samples.items():
        system, _user = factory()
        assert system == base, name
        assert "Python 官方中文教程" in system, name

    from app.ui_language import ui_language

    token = ui_language.set("en")
    try:
        english_base = prompts.system_base()
        assert "official Python tutorial" in english_base
        for name, factory in samples.items():
            system, _user = factory()
            assert system == english_base, name
            assert "The UI language is English" in system, name
    finally:
        ui_language.reset(token)


def test_no_model_call_bypasses_the_unified_prompt_gateway() -> None:
    from pathlib import Path

    app_dir = Path(__file__).resolve().parents[1] / "app"
    call_sites = {}
    for path in app_dir.rglob("*.py"):
        if path.name == "llm.py":
            continue
        text = path.read_text(encoding="utf-8")
        if ".chat(" in text:
            call_sites[path.name] = text.count(".chat(")
    # JSON model calls must go through service._llm_json; the plain-text
    # streaming gateway is service.ask_stream and must be the only stream_chat
    # caller outside llm.py.
    assert call_sites == {"service.py": 2}

    service_text = (app_dir / "service.py").read_text(encoding="utf-8")
    start = service_text.index("def _llm_json")
    end = service_text.find("\n    def ", start + 1)
    first = service_text.index(".chat(", start)
    second = service_text.index(".chat(", first + 1)
    assert start < first < end
    assert start < second < end

    assert service_text.count(".stream_chat(") == 1
    stream_start = service_text.index("def ask_stream")
    stream_end = service_text.find("\n    def ", stream_start + 1)
    assert stream_start < service_text.index(".stream_chat(", stream_start) < stream_end


def test_ask_prompt_and_llm_payload(tmp_path):
    import app.prompts as prompts

    system, user = prompts.build_ask_messages(
        "为什么这里会报错？", "print(total)", "python", ""
    )
    assert "Python 官方中文教程" in system
    assert "<question>" in user
    assert "<code>" in user
    assert "不要声称" in user

    payload = json.dumps(
        {
            "answer": "total 在 print 之前还没有赋值，因此会抛出 NameError。",
            "points": ["Python 按顺序执行赋值语句。", "print(total) 在赋值前读取了变量。"],
        }
    )
    service, _fake = make_service(tmp_path, [payload])
    data, meta = service.ask("为什么这里会报错？", "python", "print(total)", "")
    assert meta["provider"] == "llm"
    assert data["answer"].startswith("total 在 print")
    assert data["points"][0] == "Python 按顺序执行赋值语句。"
    assert data["language"] == "python"


def test_english_system_prompt():
    from app.prompts import build_explain_messages
    from app.ui_language import ui_language

    token = ui_language.set("en")
    try:
        system, _user = build_explain_messages("def add(a, b):\n    return a + b\n", "python")
        assert system.startswith("You are Keryx's senior software engineer")
        assert "The UI language is English" in system
    finally:
        ui_language.reset(token)
