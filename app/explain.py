"""Deterministic code explanation.

The offline mode explains structure, entry points and important statements
rather than pretending to infer business intent. Model mode produces a
richer, language-aware explanation.
"""

from __future__ import annotations

import ast
import re

from .analyzers.python_analyzer import analyze_python
from .utils import language_label


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _python_explanation(code: str) -> dict:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {
            "summary": f"代码存在语法错误，无法进行结构解释：第 {exc.lineno or 1} 行 {exc.msg}。",
            "points": [
                {
                    "line": exc.lineno or 1,
                    "text": "先修复语法错误，再重新解释；注意检查这一行及上一行的括号、引号和冒号。",
                }
            ],
            "complexity": "无法分析（语法错误）。",
            "language": "python",
            "language_label": "Python",
        }

    lines = len(code.splitlines())
    imports: list[str] = []
    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    loops = sum(
        isinstance(node, (ast.For, ast.AsyncFor, ast.While)) for node in ast.walk(tree)
    )
    branches = sum(isinstance(node, ast.If) for node in ast.walk(tree))
    try_blocks = sum(isinstance(node, ast.Try) for node in ast.walk(tree))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.extend(alias.name for alias in node.names)

    module_doc = _clean(ast.get_docstring(tree))
    function_names = "、".join(f"`{node.name}`" for node in functions[:6])
    class_names = "、".join(f"`{node.name}`" for node in classes[:6])

    summary_parts = [f"这段 Python 代码约 {lines} 行"]
    declarations: list[str] = []
    if functions:
        declarations.append(f"{len(functions)} 个函数")
    if classes:
        declarations.append(f"{len(classes)} 个类")
    if declarations:
        summary_parts.append("定义了 " + "和".join(declarations))
    summary_parts.append(f"包含 {loops} 个循环、{branches} 个条件分支")
    summary = "，".join(summary_parts) + "。"
    if module_doc:
        summary += f" 模块说明：“{module_doc}”"
    else:
        summary += " 没有找到模块级 docstring，业务意图需要结合函数体和调用方判断。"
    if function_names:
        summary += f" 主要函数：{function_names}。"
    if class_names:
        summary += f" 主要类：{class_names}。"

    points: list[dict] = []
    if imports:
        unique_imports = list(dict.fromkeys(imports))
        points.append(
            {
                "line": 1,
                "text": "引入依赖：" + "、".join(f"`{name}`" for name in unique_imports[:8])
                + (" 等。" if len(unique_imports) > 8 else "。"),
            }
        )
    for node in functions:
        args = ast.unparse(node.args)
        doc = _clean(ast.get_docstring(node)) or "没有 docstring。"
        points.append(
            {
                "line": node.lineno,
                "text": f"定义函数 `{node.name}({args})`。{doc}",
            }
        )
    for node in classes:
        methods = [
            item.name
            for item in node.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not item.name.startswith("_")
        ]
        method_text = "、".join(f"`{name}`" for name in methods[:8])
        doc = _clean(ast.get_docstring(node)) or "没有类说明。"
        points.append(
            {
                "line": node.lineno,
                "text": f"定义类 `{node.name}`"
                + (f"，公开方法有 {method_text}" if method_text else "")
                + f"。{doc}",
            }
        )
    if loops or branches or try_blocks:
        points.append(
            {
                "line": 0,
                "text": f"控制流：{loops} 个循环、{branches} 个条件分支、{try_blocks} 个 try 块。",
            }
        )
    has_main = any(
        isinstance(node, ast.If) and "__name__" in ast.unparse(node.test)
        for node in tree.body
    )
    if has_main:
        points.append(
            {
                "line": 0,
                "text": "包含 `if __name__ == \"__main__\"` 示例入口，可直接运行验证。",
            }
        )
    if re.search(r"\b(select|insert|update|delete)\b", code, re.I):
        points.append(
            {
                "line": 0,
                "text": "代码中出现 SQL 关键字；请检查是否使用参数化查询，避免拼接用户输入。",
            }
        )

    _, metrics = analyze_python(code)
    max_complexity = metrics.get("max_complexity", 0)
    complexity = (
        f"由 AST 估算的最大函数/方法圈复杂度约为 {max_complexity}；"
        "这是结构性提示，不是性能测试。"
        if metrics.get("functions")
        else "没有函数或方法，无法估算圈复杂度。"
    )
    return {
        "summary": summary,
        "points": points,
        "complexity": complexity,
        "language": "python",
        "language_label": "Python",
    }


def _generic_explanation(code: str, language: str) -> dict:
    lines = len(code.splitlines())
    functions = []
    classes = []
    if language == "javascript":
        functions = re.findall(r"\bfunction\s+([A-Za-z_$][\w$]*)", code)
        classes = re.findall(r"\bclass\s+([A-Za-z_$][\w$]*)", code)
        extra = []
        if "async " in code or "await " in code:
            extra.append("使用了 async/await 异步流程")
        if "try" in code and "catch" in code:
            extra.append("包含 try/catch 错误处理")
    elif language == "java":
        classes = re.findall(r"\b(?:public\s+)?class\s+([A-Za-z_]\w*)", code)
        functions = re.findall(
            r"(?:public|protected|private)\s+(?:static\s+)?[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\(",
            code,
        )
        extra = []
        if "@Override" in code:
            extra.append("包含重写方法")
        if "import " in code:
            extra.append("依赖其他 Java 类型")
    else:
        classes = re.findall(r"\bclass\s+([A-Za-z_]\w*)", code)
        functions = re.findall(
            r"(?m)^[ \t]*(?!if|for|while|switch|catch|return|else)[A-Za-z_][\w:<>,*& \t]*?[ \t]+"
            r"([A-Za-z_]\w*)[ \t]*\([^)]*\)[ \t]*\{",
            code,
        )
        extra = []
        if "#include" in code:
            extra.append("通过 #include 引入头文件")
    functions = [name for name in functions if name not in {"if", "for", "while"}]
    loops = len(
        re.findall(r"\b(for|while|do)\b", code)
    )
    branches = code.count("if ")

    summary = f"这是一个 {language_label(language)} 文件，约 {lines} 行"
    if classes:
        summary += "，定义了类 " + "、".join(f"`{name}`" for name in classes[:6])
    if functions:
        summary += "，包含函数 " + "、".join(f"`{name}`" for name in functions[:8])
    summary += f"，大致有 {loops} 个循环和 {branches} 个条件判断。"
    if extra:
        summary += " 补充特征：" + "；".join(extra) + "。"

    points: list[dict] = []
    for name in classes[:6]:
        points.append({"line": 0, "text": f"定义类 `{name}`。"})
    for name in functions[:8]:
        points.append({"line": 0, "text": f"包含函数/方法 `{name}`。"})
    if loops:
        points.append(
            {
                "line": 0,
                "text": "存在循环结构；请结合数据规模判断时间复杂度，并关注边界条件。",
            }
        )
    if extra:
        points.append({"line": 0, "text": "；".join(extra) + "。"})

    return {
        "summary": summary,
        "points": points,
        "complexity": "离线模式只做结构统计；精确复杂度需要结合算法语义人工分析，或使用大模型模式。",
        "language": language,
        "language_label": language_label(language),
    }


def explain_offline(code: str, language: str) -> dict:
    if language == "python":
        return _python_explanation(code)
    return _generic_explanation(code, language)
