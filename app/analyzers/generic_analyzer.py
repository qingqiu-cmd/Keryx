"""Lightweight pattern checks shared by JavaScript, Java and C++.

These checks are intentionally phrase-level and conservative. The output is
used as review hints, never as a compile-time guarantee.
"""

from __future__ import annotations

import re

from .common import make_issue

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|secret|password|passwd|token|access[_-]?key)\b"
    r"\s*[:=]\s*[\"']([^\"']{4,})[\"']"
)
_PLACEHOLDER_VALUES = {
    "your_api_key",
    "your-api-key",
    "your_key",
    "example",
    "placeholder",
    "changeme",
    "***",
    "xxxx",
}


def _is_comment_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith(("#", "//", "/*", "*", "<!--"))


def _looks_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    return (
        lowered in _PLACEHOLDER_VALUES
        or lowered.startswith(("your_", "your-", "<", "${", "{{"))
        or "example" in lowered
        or "placeholder" in lowered
    )


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def analyze_generic(code: str, language: str) -> tuple[list[dict], dict]:
    issues: list[dict] = []
    text = code or ""
    lines = text.splitlines()
    metrics = {
        "lines": len(lines),
        "functions": 0,
        "classes": 0,
        "imports": 0,
        "max_complexity": 0,
    }

    for number, line in enumerate(lines, start=1):
        if _is_comment_line(line):
            continue

        if re.search(r"\b(TODO|FIXME|HACK)\b", line, re.I):
            issues.append(
                make_issue(
                    severity="info",
                    line=number,
                    category="maintainability",
                    title="待办标记",
                    message=f"代码中仍有 {re.search(r'(TODO|FIXME|HACK)', line, re.I).group(1).upper()} 标记。",
                    suggestion="在提交前处理待办，或把它转成带负责人和条件的任务。",
                )
            )

        secret_match = _SECRET_ASSIGNMENT.search(line)
        if secret_match and not _looks_placeholder(secret_match.group(2)):
            issues.append(
                make_issue(
                    severity="high",
                    line=number,
                    category="security",
                    title="疑似硬编码凭据",
                    message=f"`{secret_match.group(1)}` 被直接写成了字符串字面量。",
                    suggestion="从环境变量或密钥管理服务读取，并在提交前检查 .gitignore 和 git 历史。",
                )
            )

    if language == "javascript":
        for number, line in enumerate(lines, start=1):
            if _is_comment_line(line):
                continue
            if re.search(r"\bvar\s+[A-Za-z_$]", line):
                issues.append(
                    make_issue(
                        severity="low",
                        line=number,
                        category="style",
                        title="使用了 var",
                        message="var 存在函数作用域提升和重复声明问题。",
                        suggestion="优先使用 const；确实需要重新赋值时使用 let。",
                    )
                )
            if re.search(r"(?<![=!])==(?!=)|(?<![!])!=(?!=)", line):
                issues.append(
                    make_issue(
                        severity="low",
                        line=number,
                        category="correctness",
                        title="使用了非严格相等",
                        message="==/!= 会进行隐式类型转换，例如 0 == '' 为 true。",
                        suggestion="使用 ===/!==，需要类型转换时显式调用 Number() 或 String()。",
                    )
                )
            if re.search(r"\beval\s*\(", line):
                issues.append(
                    make_issue(
                        severity="high",
                        line=number,
                        category="security",
                        title="使用了 eval",
                        message="eval 可以执行任意 JavaScript；来自用户或网络的内容会形成代码注入。",
                        suggestion="改用 JSON.parse、结构化配置或显式分支，不要执行不可信字符串。",
                    )
                )
            if re.search(r"\bdocument\.write(?:ln)?\s*\(", line):
                issues.append(
                    make_issue(
                        severity="high",
                        line=number,
                        category="security",
                        title="使用了 document.write",
                        message="document.write 会重写文档，若拼入用户输入还可能导致 XSS。",
                        suggestion="使用 DOM API（textContent、createElement）并通过框架做输出转义。",
                    )
                )
            if re.search(r"\.innerHTML\s*=", line):
                issues.append(
                    make_issue(
                        severity="medium",
                        line=number,
                        category="security",
                        title="直接写入 innerHTML",
                        message="如果 innerHTML 包含用户输入，浏览器会把它当作 HTML 解析，可能造成 XSS。",
                        suggestion="优先使用 textContent；必须渲染 HTML 时做严格的白名单净化。",
                    )
                )
            if re.search(r"catch\s*\([^)]*\)\s*\{\s*\}", line):
                issues.append(
                    make_issue(
                        severity="medium",
                        line=number,
                        category="correctness",
                        title="空的 catch 块",
                        message="空的 catch 会静默吞掉异常，调用方无法知道失败。",
                        suggestion="记录错误、重新抛出，或返回可检查的错误对象。",
                    )
                )

        for match in re.finditer(
            r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*fetch\s*\(",
            text,
        ):
            variable = match.group(1)
            window = text[match.end() : match.end() + 500]
            if re.search(r"\bawait\s+" + re.escape(variable) + r"\.json\s*\(", window):
                issues.append(
                    make_issue(
                        severity="high",
                        line=_line_of(text, match.start()),
                        category="correctness",
                        title="fetch 返回值没有 await",
                        message=(
                            f"`{variable}` 保存的是 fetch 返回的 Promise，不是 Response；"
                            f"后面直接 `await {variable}.json()` 会得到 undefined 方法或运行时错误。"
                        ),
                        suggestion=(
                            f"改为 `const {variable} = await fetch(...);`，"
                            "并在 async 函数内用 try/catch 处理网络错误。"
                        ),
                    )
                )

    elif language == "java":
        for number, line in enumerate(lines, start=1):
            if _is_comment_line(line):
                continue
            if re.search(r"catch\s*\([^)]*\)\s*\{\s*\}", line):
                issues.append(
                    make_issue(
                        severity="medium",
                        line=number,
                        category="correctness",
                        title="空的 catch 块",
                        message="空的 catch 会静默吞掉异常，调用方无法知道失败。",
                        suggestion="至少记录日志或转换为业务异常；不要静默返回。",
                    )
                )
            if re.search(r"\bprintStackTrace\s*\(", line):
                issues.append(
                    make_issue(
                        severity="info",
                        line=number,
                        category="maintainability",
                        title="使用 printStackTrace",
                        message="printStackTrace 只打印到标准错误，缺少结构化上下文和日志级别。",
                        suggestion="改用 SLF4J/Log4j 等日志框架记录异常，并保留堆栈。",
                    )
                )
            if re.search(r"System\.exit\s*\(", line):
                issues.append(
                    make_issue(
                        severity="low",
                        line=number,
                        category="maintainability",
                        title="直接调用 System.exit",
                        message="在业务代码中用 System.exit 会终止整个 JVM，难以测试和复用。",
                        suggestion="让异常向上传播，由应用入口决定是否退出。",
                    )
                )

    elif language == "cpp":
        for number, line in enumerate(lines, start=1):
            if _is_comment_line(line):
                continue
            if re.search(r"\b(gets|strcpy|strcat|sprintf)\s*\(", line):
                issues.append(
                    make_issue(
                        severity="high",
                        line=number,
                        category="security",
                        title="使用了不安全的 C 字符串函数",
                        message="gets/strcpy/strcat/sprintf 不检查目标缓冲区容量，可能造成缓冲区溢出。",
                        suggestion="改用 std::string、std::getline 或带长度限制的 snprintf。",
                    )
                )
            if re.search(r"\busing\s+namespace\s+std\s*;", line):
                issues.append(
                    make_issue(
                        severity="info",
                        line=number,
                        category="style",
                        title="在文件作用域 using namespace std",
                        message="在头文件或大范围代码中展开 std 命名空间可能造成名称冲突。",
                        suggestion="使用 std:: 前缀，或只在很窄的作用域内展开。",
                    )
                )
            if re.search(r"\b(std::)?system\s*\(", line):
                issues.append(
                    make_issue(
                        severity="high",
                        line=number,
                        category="security",
                        title="调用了 system",
                        message="system() 会通过 shell 执行命令，拼接用户输入时容易造成命令注入。",
                        suggestion="使用带参数数组的进程 API，并对命令白名单校验，避免 shell 解释。",
                    )
                )

    # SQL string concatenation in C-like languages. Python is handled by AST.
    if language in {"javascript", "java", "cpp"}:
        for match in re.finditer(
            r"(?i)([\"'])[^\"']*\b(select|insert|update|delete)\b[^\"']*\1\s*\+",
            text,
        ):
            issues.append(
                make_issue(
                    severity="high",
                    line=_line_of(text, match.start()),
                    category="security",
                    title="可能通过字符串拼接 SQL",
                    message="查询字符串与变量直接相加，用户输入可能改变 SQL 语句结构。",
                    suggestion="使用 PreparedStatement（Java）、参数化查询库（JavaScript）或数据库 API，不要拼 SQL。",
                )
            )
        if language == "javascript":
            for match in re.finditer(r"(?s)`[^`]*\b(SELECT|INSERT|UPDATE|DELETE)\b[^`]*\$\{[^}]+\}[^`]*`", text, re.I):
                issues.append(
                    make_issue(
                        severity="high",
                        line=_line_of(text, match.start()),
                        category="security",
                        title="可能通过模板字符串拼接 SQL",
                        message="模板字符串会把变量直接插进 SQL 文本。",
                        suggestion="使用参数化查询；表名/列名只能来自代码常量或严格白名单。",
                    )
                )

    return issues, metrics
