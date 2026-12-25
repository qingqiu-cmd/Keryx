"""Deterministic offline generation used when no model is configured.

The goal is not to pretend that rules understand arbitrary requirements. It
is to keep the whole product usable for a demo, provide a safe
fallback when a model call fails, and make the boundary between "verified
template" and "LLM generation" explicit in the UI.
"""

from __future__ import annotations

import re

from .offline_templates import GENERIC_TEMPLATES, TASK_INFO, TEMPLATES
from .utils import language_label, snippet_title

_TASK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "lru_cache",
        re.compile(
            r"lru|最近最少使用|最近最久未使用|"
            r"(缓存.*(淘汰|容量|get|put)|(?:淘汰|容量).*缓存)",
            re.I,
        ),
    ),
    ("two_sum", re.compile(r"两数之和|two[\s_-]*sum", re.I)),
    ("binary_search", re.compile(r"二分查找|二分搜索|binary[\s_-]*search|二分", re.I)),
    (
        "quick_sort",
        re.compile(r"快速排序|快排|quick[\s_-]*sort|quicksort|(?:实现|写).*排序", re.I),
    ),
    ("fibonacci", re.compile(r"斐波那契|fibonacci|fib\s*数列", re.I)),
    ("palindrome", re.compile(r"回文|palindrome", re.I)),
]


def detect_task(prompt: str) -> str | None:
    """Map a natural-language requirement to one of the verified demos."""
    text = (prompt or "").strip()
    for task, pattern in _TASK_PATTERNS:
        if pattern.search(text):
            return task
    return None


def _safe_prompt(prompt: str, limit: int = 150) -> str:
    value = " ".join((prompt or "").split())
    value = value.replace("`", "'")
    if len(value) > limit:
        value = value[: limit - 1] + "…"
    return value


def _build_explanation(task: str, language: str) -> str:
    info = TASK_INFO[task]
    parts = [info["summary"]]
    note = info.get("notes", {}).get(language)
    if note:
        parts.append(note)
    parts.append(f"复杂度：{info['complexity']}")
    parts.append("当前由离线演示引擎使用经过验证的模板生成。")
    return "\n\n".join(parts)


def generate_offline(prompt: str, language: str, fallback: bool = False) -> dict:
    """Generate a verified sample or an honest fallback skeleton."""
    task = detect_task(prompt)
    if task is not None and language in TEMPLATES[task]:
        info = TASK_INFO[task]
        code = TEMPLATES[task][language]
        title = info["title"]
        explanation = _build_explanation(task, language)
        follow_ups = list(info.get("follow_ups", []))
        steps = [
            {
                "title": "解析需求",
                "detail": f"识别为内置示例任务「{title}」，目标语言为 {language_label(language)}。",
            },
            {
                "title": "选择模板",
                "detail": "离线引擎使用经过语法检查和示例运行验证的模板，不调用外部模型。",
            },
        ]
    else:
        safe = _safe_prompt(prompt)
        code = GENERIC_TEMPLATES[language].replace("__PROMPT__", safe)
        available = "、".join(TASK_INFO[item]["title"] for item in TASK_INFO)
        title = f"「{snippet_title(prompt, 24)}」实现骨架"
        if fallback:
            explanation = (
                "本次大模型调用失败，已回退到离线演示模式。下面只是函数骨架，"
                "不是模型生成结果；请查看 warnings 中的失败原因，修复后重试。\n\n"
                f"当前离线模式内置示例包括：{available}。"
            )
        else:
            explanation = (
                "离线演示引擎没有识别出内置示例任务，因此只生成了一个可扩展的函数骨架。"
                "它不会假装理解复杂业务需求，也不会编造没有依据的实现。\n\n"
                f"当前内置示例包括：{available}。\n\n"
                "要获得真正的自然语言到代码能力，请在 .env 中配置任意 OpenAI 兼容服务："
                "设置 KERYX_PROVIDER=llm、KERYX_LLM_API_KEY，并按服务商修改 "
                "KERYX_LLM_BASE_URL 和 KERYX_LLM_MODEL。"
            )
        follow_ups = [
            "配置大模型后重新生成",
            "先根据骨架手动补充实现",
            "生成这个骨架的测试接入示例",
        ]
        steps = [
            {
                "title": "解析需求",
                "detail": "未命中内置示例任务；离线模式不会伪装理解开放式需求。",
            },
            {
                "title": "生成骨架",
                "detail": "保留函数入口、参数边界和返回位置，核心逻辑用 TODO 标注。",
            },
        ]
        task = "generic"

    return {
        "title": title,
        "code": code,
        "explanation": explanation,
        "language": language,
        "language_label": language_label(language),
        "task": task,
        "from_template": task != "generic",
        "steps": steps,
        "follow_ups": follow_ups,
    }


def offline_trace_note(task: str) -> str:
    if task == "generic":
        return "已生成骨架；配置大模型后可获得完整实现。"
    return "已使用内置模板生成，并通过项目测试集的语法与示例验证。"
