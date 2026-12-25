"""Offline completion and naming hints.

Completion quality is inherently limited without a language model. These
heuristics still make the editor useful for block skeletons and naming
conventions, and they document exactly what the LLM prompt must return.
"""

from __future__ import annotations

import re

from .utils import language_label

_GENERIC_NAMES = {
    "tmp": "例如 remaining_time、temporary_total",
    "temp": "例如 normalized_value、pending_user",
    "foo": "例如 retry_count、max_retries",
    "bar": "例如 batch_size、request_id",
    "data1": "例如 active_users、daily_sales",
    "data2": "例如 expired_items、backup_rows",
    "var1": "例如 threshold、attempt",
    "var2": "例如 fallback_value、retry_delay",
}


def _leading_indent(line: str) -> str:
    match = re.match(r"^[ \t]*", line)
    return match.group(0) if match else ""


def _last_nonempty_line(code: str) -> str:
    for line in reversed((code or "").splitlines()):
        if line.strip():
            return line
    return ""


def _newline_prefix(code: str) -> str:
    return "" if (code or "").endswith("\n") else "\n"


def _block_suggestions(code: str, language: str) -> list[dict]:
    header = _last_nonempty_line(code)
    if not header:
        return []
    indent = _leading_indent(header)
    newline = _newline_prefix(code)
    content_indent = indent + ("\t" if "\t" in indent and " " not in indent else "    ")

    if language == "python":
        if re.match(
            r"^\s*(?:async\s+)?def\s+[A-Za-z_]\w*\s*\(.*\)\s*(?:->\s*[^:]+)?:\s*$",
            header,
        ):
            text = (
                f"{newline}{content_indent}\"\"\"TODO: 说明函数功能、参数和返回值。\"\"\"\n"
                f"{content_indent}pass"
            )
            return [
                {
                    "label": "补全函数体",
                    "text": text,
                    "detail": "离线演示：生成 docstring 与 pass，请替换为真实逻辑。",
                }
            ]
        if re.match(
            r"^\s*(?:if|elif|else|for|while|try|except|finally|with)\b.*:\s*$",
            header,
        ):
            text = f"{newline}{content_indent}pass  # TODO: 补充该代码块"
            return [
                {
                    "label": "补全代码块",
                    "text": text,
                    "detail": "离线演示：在冒号后补一个占位代码块。",
                }
            ]
        if re.match(r"^\s*(?:async\s+)?def\s*$", header):
            text = (
                f"{newline}{content_indent}new_function():\n"
                f'{content_indent}    """TODO: 说明函数功能。"""\n'
                f"{content_indent}    pass"
            )
            return [
                {
                    "label": "补全函数定义",
                    "text": text,
                    "detail": "请把 new_function 改成能表达意图的函数名。",
                }
            ]

    if code.rstrip().endswith("{"):
        close_indent = indent
        label = "补全代码块"
        if re.search(r"\b(function|class|if|for|while|switch|try|catch)\b", header):
            label = "补全代码块"
        text = (
            f"{newline}{content_indent}// TODO: 补充实现\n"
            f"{content_indent}...\n"
            f"{close_indent}}}"
        )
        if language in {"java", "cpp"}:
            text = (
                f"{newline}{content_indent}// TODO: 补充实现\n"
                f"{close_indent}}}"
            )
        return [
            {
                "label": label,
                "text": text,
                "detail": "离线演示：根据左花括号补全块结构与结束括号。",
            }
        ]
    return []


def _naming_tips(code: str, language: str) -> list[str]:
    tips: list[str] = []
    lines = (code or "").splitlines()
    for number, line in enumerate(lines, start=1):
        for name in re.findall(r"\b[A-Za-z_]\w*\b", line):
            if name in _GENERIC_NAMES:
                tips.append(
                    f"第 {number} 行的 `{name}` 语义较泛，建议按用途改名，{_GENERIC_NAMES[name]}。"
                )
                if len(tips) >= 2:
                    break
        if len(tips) >= 2:
            break

    convention = {
        "python": "Python 约定：函数/变量用 snake_case，类用 PascalCase，常量用 UPPER_SNAKE_CASE。",
        "javascript": "JavaScript 约定：变量/函数用 camelCase，类用 PascalCase，常量可用 UPPER_SNAKE_CASE。",
        "java": "Java 约定：类用 PascalCase，方法与变量用 camelCase，常量用 UPPER_SNAKE_CASE。",
        "cpp": "C++ 约定：类型用 PascalCase，函数/变量用 camelCase 或 snake_case（项目内保持一致），常量用 kPascalCase 或全大写。",
    }[language]
    tips.append(convention)
    return tips


def complete_offline(code: str, language: str) -> dict:
    suggestions = _block_suggestions(code, language)
    return {
        "completion": suggestions[0]["text"] if suggestions else "",
        "suggestions": suggestions,
        "naming_tips": _naming_tips(code, language),
        "language": language,
        "language_label": language_label(language),
        "from_template": False,
    }
