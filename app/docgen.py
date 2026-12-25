"""Generate API documentation from source structure.

Python uses the AST. Other languages use conservative regular expressions to
extract public declarations. The output is deliberately honest about missing
description text and is intended to be edited by a human.
"""

from __future__ import annotations

import ast
import re

from .utils import language_label


def _clean_doc(doc: str | None) -> str:
    if not doc:
        return "暂无说明。"
    text = " ".join(part.strip() for part in doc.strip().splitlines() if part.strip())
    return text or "暂无说明。"


def _escape_table(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip() or "—"


def _python_param_rows(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict]:
    rows: list[dict] = []
    positional = list(node.args.posonlyargs) + list(node.args.args)
    defaults = list(node.args.defaults)
    offset = len(positional) - len(defaults)
    param_docs = _extract_param_docs(ast.get_docstring(node) or "")

    for index, arg in enumerate(positional):
        default = "—"
        if index >= offset:
            default = ast.unparse(defaults[index - offset])
        annotation = ast.unparse(arg.annotation) if arg.annotation else "—"
        rows.append(
            {
                "name": arg.arg,
                "type": annotation,
                "default": default,
                "description": param_docs.get(arg.arg, "—"),
            }
        )
    for index, arg in enumerate(node.args.kwonlyargs):
        default_node = node.args.kw_defaults[index] if index < len(node.args.kw_defaults) else None
        rows.append(
            {
                "name": arg.arg,
                "type": ast.unparse(arg.annotation) if arg.annotation else "—",
                "default": ast.unparse(default_node) if default_node is not None else "—",
                "description": param_docs.get(arg.arg, "—"),
            }
        )
    if node.args.vararg:
        rows.append(
            {
                "name": "*" + node.args.vararg.arg,
                "type": "可变参数",
                "default": "—",
                "description": param_docs.get(node.args.vararg.arg, "—"),
            }
        )
    if node.args.kwarg:
        rows.append(
            {
                "name": "**" + node.args.kwarg.arg,
                "type": "关键字参数",
                "default": "—",
                "description": param_docs.get(node.args.kwarg.arg, "—"),
            }
        )
    return rows


def _extract_param_docs(doc: str) -> dict[str, str]:
    """Extract lightweight ``:param name:`` or Google-style Args entries."""
    result: dict[str, str] = {}
    in_args = False
    for raw_line in doc.splitlines():
        line = raw_line.strip()
        if re.match(r"(?i)^(args|arguments|parameters)\s*:?$", line):
            in_args = True
            continue
        if in_args and re.match(r"(?i)^(returns?|raises?|yields?|examples?)\s*:?$", line):
            break
        if in_args:
            match = re.match(r"([A-Za-z_]\w*)\s*(?:\([^)]*\))?\s*:\s*(.+)", line)
            if match:
                result[match.group(1)] = match.group(2).strip()
        match = re.match(r":param\s+([A-Za-z_]\w*)\s*:\s*(.+)", line)
        if match:
            result[match.group(1)] = match.group(2).strip()
    return result


def _python_main_example(tree: ast.Module, code: str) -> str:
    for node in tree.body:
        if isinstance(node, ast.If) and "__name__" in ast.unparse(node.test):
            segment = ast.get_source_segment(code, node)
            if segment:
                return segment.strip()
    return ""


def _python_docs(code: str) -> tuple[str, int, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return (
            f"# Python API 文档\n\n> 代码无法解析：第 {exc.lineno or 1} 行，{exc.msg}\n",
            0,
            "",
        )

    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.name.startswith("_")
    ]
    classes = [
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
    ]

    lines: list[str] = [
        "# Python API 文档",
        "",
        "> 由 Keryx 离线解析器生成。标为“暂无说明”的部分建议由作者补充。",
        "",
        "## 概述",
        "",
    ]
    module_doc = ast.get_docstring(tree)
    lines.append(_clean_doc(module_doc) if module_doc else "该模块提供以下公开 API。")
    public_names = [node.name for node in functions] + [node.name for node in classes]
    if public_names:
        import_line = "from solution import " + ", ".join(public_names)
    else:
        import_line = "from solution import *"
    lines.extend(["", "**导入方式**", "", "```python", import_line, "```", ""])

    if functions:
        lines.extend(["## 函数", ""])
        for node in functions:
            signature = ast.unparse(node.args)
            return_annotation = (
                ast.unparse(node.returns) if node.returns else "未标注"
            )
            doc = ast.get_docstring(node) or ""
            lines.extend(
                [
                    f"### `{node.name}({signature})`",
                    "",
                    _clean_doc(doc),
                    "",
                    "**参数**",
                    "",
                    "| 参数 | 类型 | 默认值 | 说明 |",
                    "| --- | --- | --- | --- |",
                ]
            )
            for row in _python_param_rows(node):
                lines.append(
                    "| `{}` | `{}` | `{}` | {} |".format(
                        row["name"],
                        _escape_table(row["type"]),
                        _escape_table(row["default"]),
                        _escape_table(row["description"]),
                    )
                )
            lines.extend(
                [
                    "",
                    f"**返回值**：`{_escape_table(return_annotation)}`",
                    "",
                ]
            )

    if classes:
        lines.extend(["## 类", ""])
        for cls in classes:
            lines.extend(
                [
                    f"### `class {cls.name}`",
                    "",
                    _clean_doc(ast.get_docstring(cls)),
                    "",
                ]
            )
            methods = [
                item
                for item in cls.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and not item.name.startswith("_")
            ]
            if methods:
                lines.extend(
                    [
                        "| 方法 | 参数 | 返回类型 | 说明 |",
                        "| --- | --- | --- | --- |",
                    ]
                )
                for method in methods:
                    return_annotation = (
                        ast.unparse(method.returns) if method.returns else "未标注"
                    )
                    lines.append(
                        "| `{}` | `{}` | `{}` | {} |".format(
                            method.name,
                            _escape_table(ast.unparse(method.args)),
                            _escape_table(return_annotation),
                            _escape_table(_clean_doc(ast.get_docstring(method))),
                        )
                    )
                lines.append("")

    example = _python_main_example(tree, code)
    if example:
        lines.extend(
            [
                "## 运行示例",
                "",
                "```python",
                example,
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## 运行方式",
            "",
            "```bash",
            "python solution.py",
            "```",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n", len(functions) + len(classes), "\n".join(lines)


def _jsdoc_summary(block: str | None) -> str:
    if not block:
        return "暂无说明。"
    cleaned = re.sub(r"^/\*\*", "", block.strip())
    cleaned = re.sub(r"\*/$", "", cleaned)
    descriptions: list[str] = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip().lstrip("*").strip()
        if not line or line.startswith("@"):
            continue
        descriptions.append(line)
    return " ".join(descriptions) or "暂无说明。"


def _brace_block(code: str, opening: int) -> str:
    depth = 0
    for index in range(opening, len(code)):
        if code[index] == "{":
            depth += 1
        elif code[index] == "}":
            depth -= 1
            if depth == 0:
                return code[opening + 1 : index]
    return code[opening + 1 :]


def _js_exported_names(code: str) -> set[str]:
    brace = re.search(r"module\.exports\s*=\s*\{([^}]*)\}", code, re.S)
    if brace:
        return set(re.findall(r"[A-Za-z_$][\w$]*", brace.group(1)))
    direct = re.search(r"module\.exports\s*=\s*([A-Za-z_$][\w$]*)", code)
    if direct:
        return {direct.group(1)}
    return set()


def _javascript_docs(code: str) -> tuple[str, int, str]:
    exported = _js_exported_names(code)
    functions = list(
        re.finditer(
            r"(?P<doc>/\*\*.*?\*/\s*)?(?:export\s+)?(?:async\s+)?function\s+"
            r"(?P<name>[A-Za-z_$][\w$]*)\s*\((?P<args>[^)]*)\)",
            code,
            re.S,
        )
    )
    classes = list(
        re.finditer(
            r"(?P<doc>/\*\*.*?\*/\s*)?(?:export\s+)?class\s+(?P<name>[A-Za-z_$][\w$]*)",
            code,
            re.S,
        )
    )
    if exported:
        functions = [match for match in functions if match.group("name") in exported]
        classes = [match for match in classes if match.group("name") in exported]

    lines = [
        "# JavaScript API 文档",
        "",
        "> 由 Keryx 离线解析器生成；JSDoc 中的 @param/@returns 请在源文件中维护。",
        "",
        "## 概述",
        "",
        "该模块提供以下公开函数/类。",
        "",
    ]
    if functions:
        lines.extend(["## 函数", "", "| 函数 | 参数 | 说明 |", "| --- | --- | --- |"])
        for match in functions:
            lines.append(
                "| `{}` | `{}` | {} |".format(
                    match.group("name"),
                    _escape_table(match.group("args") or "—"),
                    _escape_table(_jsdoc_summary(match.group("doc"))),
                )
            )
        lines.append("")
    if classes:
        lines.extend(["## 类", ""])
        for match in classes:
            name = match.group("name")
            brace = code.find("{", match.end())
            body = _brace_block(code, brace) if brace != -1 else ""
            methods = re.findall(
                r"(?m)^\s*(?!if\b|for\b|while\b|switch\b|catch\b|return\b)"
                r"(?:async\s+)?(?:get\s+|set\s+)?([A-Za-z_$][\w$]*)\s*\(([^)]*)\)\s*\{",
                body,
            )
            lines.extend(
                [
                    f"### `class {name}`",
                    "",
                    _jsdoc_summary(match.group("doc")),
                    "",
                ]
            )
            if methods:
                lines.extend(
                    [
                        "| 方法 | 参数 |",
                        "| --- | --- |",
                    ]
                )
                for method_name, method_args in methods:
                    lines.append(
                        f"| `{method_name}` | `{_escape_table(method_args or '—')}` |"
                    )
                lines.append("")

    first_function = functions[0].group("name") if functions else None
    first_class = classes[0].group("name") if classes else None
    if first_function:
        usage_line = f"const result = {first_function}(/* 参数 */);"
        import_line = f"const {{ {first_function} }} = require(\"./solution\");"
    elif first_class:
        usage_line = f"const instance = new {first_class}(/* 参数 */);"
        import_line = f"const {{ {first_class} }} = require(\"./solution\");"
    else:
        usage_line = "const result = require(\"./solution\");"
        import_line = "// 请根据实际导出调整"
    lines.extend(
        [
            "## 使用示例",
            "",
            "```javascript",
            import_line,
            usage_line,
            "```",
            "",
            "如果需要运行 Jest 测试，请在 solution.js 末尾保留 `module.exports`。",
            "",
            "## 运行方式",
            "",
            "```bash",
            "node solution.js",
            "```",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n", len(functions) + len(classes), "\n".join(lines)


def _java_docs(code: str) -> tuple[str, int, str]:
    class_match = re.search(r"(?:public\s+)?class\s+([A-Za-z_]\w*)", code)
    class_name = class_match.group(1) if class_match else "Solution"
    methods = list(
        re.finditer(
            r"(?m)^\s*(public|protected)\s+(?:static\s+)?([\w<>\[\], ?]+)\s+"
            r"([A-Za-z_]\w*)\s*\(([^)]*)\)",
            code,
        )
    )
    methods = [m for m in methods if m.group(3) not in {class_name, "main"}]
    lines = [
        "# Java API 文档",
        "",
        "> 由 Keryx 离线解析器生成；请补充 Javadoc 的业务语义说明。",
        "",
        "## 概述",
        "",
        f"公开类：`{class_name}`。",
        "",
    ]
    if methods:
        lines.extend(
            [
                "## 公开方法",
                "",
                "| 方法 | 参数 | 返回类型 | 修饰符 |",
                "| --- | --- | --- | --- |",
            ]
        )
        for match in methods:
            lines.append(
                "| `{}` | `{}` | `{}` | `{}` |".format(
                    match.group(3),
                    _escape_table(match.group(4) or "—"),
                    _escape_table(match.group(2).strip()),
                    match.group(1),
                )
            )
        lines.append("")
    lines.extend(
        [
            "## 运行方式",
            "",
            "```bash",
            f"javac {class_name}.java",
            f"java {class_name}",
            "```",
            "",
            "## 使用说明",
            "",
            "在项目中导入该类后，通过 `类名.方法名(...)` 调用公开静态方法，或按类注释创建实例。",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n", len(methods) + 1, "\n".join(lines)


def _cpp_docs(code: str) -> tuple[str, int, str]:
    functions = list(
        re.finditer(
            r"(?m)^[ \t]*(?!if\b|for\b|while\b|switch\b|catch\b|return\b|else\b)"
            r"([A-Za-z_][\w:<>,*& \t]*?)[ \t]+([A-Za-z_]\w*)[ \t]*"
            r"\(([^)]*)\)[ \t]*\{",
            code,
        )
    )
    classes = re.findall(r"(?m)^[ \t]*class\s+([A-Za-z_]\w*)\s*\{", code)
    control_words = {"if", "for", "while", "switch", "catch", "return", "else"}
    functions = [
        m for m in functions if m.group(2) not in control_words and m.group(2) != "main"
    ]

    lines = [
        "# C++ API 文档",
        "",
        "> 由 Keryx 离线解析器生成；模板和泛型的语义请补充注释说明。",
        "",
        "## 概述",
        "",
        "该文件提供以下公开函数" + ("和类" if classes else "") + "。",
        "",
    ]
    if classes:
        lines.extend(["## 类", ""])
        lines.extend(f"- `{name}`" for name in classes)
        lines.append("")
    if functions:
        lines.extend(
            [
                "## 函数",
                "",
                "| 函数 | 参数 | 返回类型 |",
                "| --- | --- | --- |",
            ]
        )
        for match in functions:
            lines.append(
                "| `{}` | `{}` | `{}` |".format(
                    match.group(2),
                    _escape_table(match.group(3) or "—"),
                    _escape_table(" ".join(match.group(1).split())),
                )
            )
        lines.append("")
    lines.extend(
        [
            "## 运行方式",
            "",
            "```bash",
            "g++ -std=c++17 solution.cpp -o solution",
            "./solution",
            "```",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n", len(functions) + len(classes), "\n".join(lines)


def generate_docs_offline(code: str, language: str) -> dict:
    if language == "python":
        markdown, api_count, _ = _python_docs(code)
    elif language == "javascript":
        markdown, api_count, _ = _javascript_docs(code)
    elif language == "java":
        markdown, api_count, _ = _java_docs(code)
    else:
        markdown, api_count, _ = _cpp_docs(code)

    return {
        "title": f"{language_label(language)} API 文档",
        "doc_markdown": markdown,
        "format": "markdown",
        "api_count": api_count,
        "language": language,
        "notes": "离线模式使用 AST/正则提取声明；业务语义和异常说明建议由作者补充。",
    }
