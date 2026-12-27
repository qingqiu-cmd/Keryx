"""Localize project-check issue text for the current Keryx UI language.

Static project analysis is intentionally bilingual in its raw form:
Keryx-authored rules emit Chinese, while raw ruff/mypy diagnostics emit
English.  Sessions keep that canonical form; this module renders a copy for
the requested language so switching the UI language does not require
re-running the analysis.
"""

from __future__ import annotations

import copy
import re

from .offline_i18n import localize_offline
from .ui_language import ui_language


_RUFF_EXACT_ZH = {
    "I001": "导入块未排序或格式不正确",
    "BLE001": "不要捕获宽泛异常：`Exception`",
    "B006": "不要用可变数据结构作为参数默认值",
    "SIM115": "使用上下文管理器打开文件",
    "RUF012": "类属性使用了可变默认值",
}


def _ruff_message_zh(code: str, message: str) -> str:
    text = str(message or "")
    if not text:
        return text
    if code in _RUFF_EXACT_ZH:
        return _RUFF_EXACT_ZH[code]
    match = re.match(r"^`?(.+?)`? imported but unused$", text)
    if match and code == "F401":
        return f"`{match.group(1)}` 已导入但未使用"
    match = re.match(r"^Undefined name `(.+?)`$", text)
    if match and code == "F821":
        return f"未定义名称 `{match.group(1)}`"
    match = re.match(
        r"^Redefinition of unused `(.+?)` from line (\d+): `(.+?)` redefined here$",
        text,
    )
    if match and code == "F811":
        return (
            f"未使用的 `{match.group(1)}` 在第 {match.group(2)} 行被重新定义："
            f"`{match.group(3)}` 此处再次定义"
        )
    match = re.match(r"^Local variable `(.+?)` is assigned to but never used$", text)
    if match and code == "F841":
        return f"局部变量 `{match.group(1)}` 赋值后未使用"
    return text


def _ruff_suggestion_zh(text: str) -> str:
    result = str(text or "")
    replacements = (
        ("Organize imports", "整理导入"),
        ("Remove unused import: ", "删除未使用的导入："),
        ("Remove unused import ", "删除未使用的导入 "),
        ("Remove definition: ", "删除定义："),
        ("Remove unused variable: ", "删除未使用的变量："),
        ("Remove unused variable ", "删除未使用的变量 "),
        ("Use `None` as default and initialize inside the function", "使用 `None` 作为默认值，并在函数内初始化"),
        ("Use a context manager for opening files", "使用上下文管理器打开文件"),
        ("Annotate mutable class attributes with `ClassVar` or use a `dataclass` field", "为可变类属性添加 `ClassVar` 注解，或改为 `dataclass` 字段"),
        ("Remove assignment to unused variable", "删除对未使用变量的赋值"),
    )
    for english, chinese in replacements:
        result = result.replace(english, chinese)
    return result


def _tool_message_zh(source: str, message: str) -> str:
    text = str(message or "")
    if source == "mypy":
        result = text.replace(
            "No parent module -- cannot perform relative import",
            "没有父模块——无法执行相对导入",
        )
        result = re.sub(
            r'Name (["\'])(.+?)\1 is not defined',
            lambda match: f'名称 "{match.group(2)}" 未定义',
            result,
        )
        result = re.sub(
            r'Library stubs not installed for (["\'])(.+?)\1',
            lambda match: f'库 "{match.group(2)}" 缺少类型存根',
            result,
        )
        result = re.sub(
            r'Incompatible types in assignment \(expression has type (["\'])(.+?)\1, variable has type (["\'])(.+?)\3\)',
            lambda match: f'赋值类型不兼容（表达式类型为 "{match.group(2)}"，变量类型为 "{match.group(4)}"）',
            result,
        )
        result = re.sub(
            r'Argument (\d+) to (["\'])(.+?)\2 has incompatible type (["\'])(.+?)\4; expected (["\'])(.+?)\6',
            lambda match: f'第 {match.group(1)} 个参数（{match.group(3)}）类型不兼容：实际为 "{match.group(5)}"，期望 "{match.group(7)}"',
            result,
        )
        result = result.replace("Missing return statement", "缺少 return 语句")
        result = re.sub(
            r'(["\'])(.+?)\1 has no attribute (["\'])(.+?)\3',
            lambda match: f'{match.group(2)} 没有属性 "{match.group(4)}"',
            result,
        )
        return result
    return text


def _localize_issue_zh(issue: dict) -> None:
    source = str(issue.get("source") or "").lower()
    code = ""
    if source == "ruff":
        title = str(issue.get("title") or "")
        match = re.match(r"^ruff\s+([A-Z]+\d+):\s*(.*)$", title)
        if match:
            code = match.group(1)
            title_message = match.group(2)
            issue["title"] = f"ruff {code}：{_ruff_message_zh(code, title_message)}"
        issue["message"] = _ruff_message_zh(code, str(issue.get("message") or ""))
        issue["suggestion"] = _ruff_suggestion_zh(str(issue.get("suggestion") or ""))
        return
    if source in {"mypy", "tsc", "node", "g++", "gcc", "javac"}:
        title = str(issue.get("title") or "")
        prefix = f"{source}: "
        if title.startswith(prefix):
            issue["title"] = f"{source}：{_tool_message_zh(source, title[len(prefix):])}"
        issue["message"] = _tool_message_zh(source, str(issue.get("message") or ""))


def localize_workspace_data(data: dict, language: str) -> dict:
    """Return a language-localized copy without mutating canonical session data."""
    language = "en" if language == "en" else "zh"
    token = ui_language.set(language)
    try:
        if language == "en":
            return localize_offline(data)
        result = copy.deepcopy(data)
        for issue in result.get("issues", []) or []:
            if isinstance(issue, dict):
                _localize_issue_zh(issue)
        return result
    finally:
        ui_language.reset(token)
