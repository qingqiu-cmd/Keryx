"""AST-based static checks for Python.

The rules target common correctness and security mistakes that are useful in
a teaching review. They are deliberately conservative and never presented as
a replacement for tests, type checking, or a dedicated SAST tool.
"""

from __future__ import annotations

import ast
import re

from .common import make_issue

_SQL_RE = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|FROM|WHERE)\b", re.I)
_MUTATING_METHODS = {"append", "extend", "insert", "remove", "pop", "clear"}


def _is_pass_body(body: list[ast.stmt]) -> bool:
    return bool(body) and all(isinstance(stmt, ast.Pass) for stmt in body)


def _is_mutable_default(node: ast.AST) -> bool:
    if isinstance(
        node,
        (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp),
    ):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in {"list", "dict", "set"}
    return False


def _cyclomatic_complexity(node: ast.AST) -> int:
    """Approximate cyclomatic complexity inside one function."""
    complexity = 1

    def visit(current: ast.AST) -> None:
        nonlocal complexity
        if current is not node and isinstance(
            current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        ):
            return
        if isinstance(current, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            complexity += 1
        elif isinstance(current, ast.ExceptHandler):
            complexity += 1
        elif isinstance(current, ast.IfExp):
            complexity += 1
        elif isinstance(current, ast.BoolOp):
            complexity += max(1, len(current.values) - 1)
        elif isinstance(current, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            complexity += len(current.generators)
        for child in ast.iter_child_nodes(current):
            visit(child)

    visit(node)
    return complexity


def _contains_return_without_functions(nodes: list[ast.stmt]) -> bool:
    stack: list[ast.AST] = list(nodes)
    while stack:
        current = stack.pop()
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(current, ast.Return):
            return True
        stack.extend(ast.iter_child_nodes(current))
    return False


def _parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def analyze_python(code: str) -> tuple[list[dict], dict]:
    issues: list[dict] = []
    metrics = {
        "lines": len((code or "").splitlines()),
        "functions": 0,
        "classes": 0,
        "imports": 0,
        "max_complexity": 0,
    }

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        issues.append(
            make_issue(
                severity="critical",
                line=exc.lineno or 1,
                category="syntax",
                title="Python 语法错误",
                message=f"第 {exc.lineno or 1} 行无法解析：{exc.msg}",
                suggestion="先修复语法错误，再重新运行审查；注意缩进、冒号、括号和引号是否成对。",
            )
        )
        return issues, metrics

    parents = _parent_map(tree)
    used_names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    has_dunder_all = any(
        isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets)
        for node in ast.walk(tree)
    )

    # ---- imports -------------------------------------------------------
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            metrics["imports"] += len(node.names)
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                if (
                    local
                    and local != "*"
                    and local not in used_names
                    and not has_dunder_all
                ):
                    issues.append(
                        make_issue(
                            severity="low",
                            line=node.lineno,
                            category="style",
                            title="可能未使用的导入",
                            message=f"导入的 `{local}` 在文件中没有被引用。",
                            suggestion="删除未使用的导入；如果用于对外重新导出，请补充 __all__ 或注释说明。",
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            metrics["imports"] += len(node.names)
            for alias in node.names:
                local = alias.asname or alias.name
                if (
                    local != "*"
                    and local not in used_names
                    and not has_dunder_all
                ):
                    issues.append(
                        make_issue(
                            severity="low",
                            line=node.lineno,
                            category="style",
                            title="可能未使用的导入",
                            message=f"导入的 `{local}` 在文件中没有被引用。",
                            suggestion="删除未使用的导入；如果用于对外重新导出，请补充 __all__ 或注释说明。",
                        )
                    )

    # ---- function-level checks ----------------------------------------
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            metrics["classes"] += 1
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        metrics["functions"] += 1
        complexity = _cyclomatic_complexity(node)
        metrics["max_complexity"] = max(metrics["max_complexity"], complexity)
        length = (getattr(node, "end_lineno", None) or node.lineno) - node.lineno + 1

        if complexity > 10:
            issues.append(
                make_issue(
                    severity="medium",
                    line=node.lineno,
                    category="complexity",
                    title="函数圈复杂度偏高",
                    message=f"函数 `{node.name}` 的圈复杂度约为 {complexity}，分支较多，测试和维护成本会上升。",
                    suggestion="考虑按职责拆分函数，或提取条件判断，并用参数化测试覆盖主要分支。",
                )
            )
        if length > 60:
            issues.append(
                make_issue(
                    severity="low",
                    line=node.lineno,
                    category="maintainability",
                    title="函数过长",
                    message=f"函数 `{node.name}` 约 {length} 行。",
                    suggestion="尝试按“输入校验—核心计算—输出转换”拆分，并给每段起清晰的名字。",
                )
            )
        total_args = (
            len(node.args.posonlyargs)
            + len(node.args.args)
            + len(node.args.kwonlyargs)
        )
        if total_args > 6:
            issues.append(
                make_issue(
                    severity="low",
                    line=node.lineno,
                    category="maintainability",
                    title="参数数量较多",
                    message=f"函数 `{node.name}` 有 {total_args} 个参数。",
                    suggestion="考虑用 dataclass/配置对象聚合相关参数，或拆分职责。",
                )
            )

        defaults = list(node.args.defaults) + [
            value for value in node.args.kw_defaults if value is not None
        ]
        for default in defaults:
            if _is_mutable_default(default):
                issues.append(
                    make_issue(
                        severity="medium",
                        line=node.lineno,
                        category="correctness",
                        title="可变对象被用作默认参数",
                        message=(
                            f"函数 `{node.name}` 的默认参数包含列表/字典/集合等可变对象；"
                            "Python 只在定义函数时求值一次，多次调用会共享同一个对象。"
                        ),
                        suggestion="把默认值改为 None，并在函数体内执行 `if value is None: value = []`。",
                    )
                )

    # ---- generic AST checks -------------------------------------------
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                issues.append(
                    make_issue(
                        severity="high",
                        line=node.lineno,
                        category="correctness",
                        title="使用了裸 except",
                        message="`except:` 会捕获 KeyboardInterrupt、SystemExit 等 BaseException，容易掩盖真正的错误。",
                        suggestion="改为捕获具体异常，例如 `except ValueError as exc:`；确实需要捕获宽泛异常时至少记录日志。",
                    )
                )
            elif _is_pass_body(node.body):
                issues.append(
                    make_issue(
                        severity="medium",
                        line=node.lineno,
                        category="correctness",
                        title="异常被静默忽略",
                        message="异常处理分支只有 pass，错误会被吞掉，调用方无法感知失败。",
                        suggestion="记录日志、转换为明确的业务异常，或返回可检查的错误结果。",
                    )
                )

        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in {"eval", "exec"}:
                issues.append(
                    make_issue(
                        severity="high",
                        line=node.lineno,
                        category="security",
                        title=f"使用了 {func.id}",
                        message=f"`{func.id}` 可以执行任意代码；如果输入来自用户或网络，会形成代码注入风险。",
                        suggestion="改用 ast.literal_eval 解析字面量，或其他结构化解析方式；不要直接把用户输入交给 eval/exec。",
                    )
                )
            if isinstance(func, ast.Attribute):
                if func.attr == "system" and isinstance(func.value, ast.Name) and func.value.id == "os":
                    issues.append(
                        make_issue(
                            severity="high",
                            line=node.lineno,
                            category="security",
                            title="调用了 os.system",
                            message="os.system 会经过 shell 解释参数，拼接用户输入时容易造成命令注入。",
                            suggestion="改用 subprocess.run([...], check=True) 并传参数列表，避免 shell=True。",
                        )
                    )
                if func.attr in {"run", "Popen", "call", "check_call", "check_output"}:
                    for keyword in node.keywords:
                        if (
                            keyword.arg == "shell"
                            and isinstance(keyword.value, ast.Constant)
                            and keyword.value.value is True
                        ):
                            issues.append(
                                make_issue(
                                    severity="high",
                                    line=node.lineno,
                                    category="security",
                                    title="subprocess 使用了 shell=True",
                                    message="shell=True 会带来命令注入风险，尤其是命令中包含用户输入时。",
                                    suggestion="改为参数列表形式 subprocess.run(['git', 'status'], check=True)。",
                                )
                            )
                if func.attr in {"load", "loads"} and isinstance(func.value, ast.Name):
                    if func.value.id in {"pickle", "cPickle", "marshal", "dill"}:
                        issues.append(
                            make_issue(
                                severity="high",
                                line=node.lineno,
                                category="security",
                                title="反序列化了不可信数据",
                                message="pickle/marshal 反序列化可以执行任意代码；如果数据来自网络或用户，攻击者可构造恶意对象。",
                                suggestion="改用 JSON 等数据格式；确实需要 pickle 时，只加载可信来源并考虑签名校验。",
                            )
                        )

        if isinstance(node, ast.Compare):
            for op, comparator in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(
                    comparator, ast.Constant
                ) and comparator.value is None:
                    issues.append(
                        make_issue(
                            severity="low",
                            line=node.lineno,
                            category="style",
                            title="使用 == None 比较",
                            message="与 None 比较应使用身份运算符 is/is not，避免自定义 __eq__ 干扰。",
                            suggestion="改为 `value is None` 或 `value is not None`。",
                        )
                    )
                if (
                    isinstance(op, (ast.Is, ast.IsNot))
                    and isinstance(comparator, ast.Constant)
                    and not (
                        comparator.value is None
                        or comparator.value is True
                        or comparator.value is False
                        or comparator.value is Ellipsis
                    )
                ):
                    issues.append(
                        make_issue(
                            severity="medium",
                            line=node.lineno,
                            category="correctness",
                            title="用 is 比较字面量",
                            message=(
                                "is/is not 比较的是对象身份，不是值。字符串、数字等字面量"
                                "不保证来自同一个对象，结果可能依赖解释器缓存，升级版本后行为也会变。"
                            ),
                            suggestion="改用 ==/!= 比较值；只有 None、True、False 等单例才用 is/is not。",
                        )
                    )

        if isinstance(node, ast.JoinedStr):
            has_format = any(isinstance(value, ast.FormattedValue) for value in node.values)
            source = ast.get_source_segment(code, node) or ""
            if has_format and _SQL_RE.search(source):
                issues.append(
                    make_issue(
                        severity="high",
                        line=node.lineno,
                        category="security",
                        title="可能通过 f-string 拼接 SQL",
                        message="把变量插入 SQL 字符串会改变语句结构，用户输入可能形成 SQL 注入。",
                        suggestion="使用数据库驱动的参数占位符，例如 cursor.execute('... WHERE name = ?', (name,))。",
                    )
                )
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
                if _SQL_RE.search(node.left.value):
                    issues.append(
                        make_issue(
                            severity="high",
                            line=node.lineno,
                            category="security",
                            title="可能通过 % 格式化拼接 SQL",
                            message="% 字符串格式化会把参数直接嵌入 SQL，带来注入风险。",
                            suggestion="改用参数化查询，把参数作为独立参数传给数据库驱动。",
                        )
                    )
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
                if _SQL_RE.search(node.left.value):
                    issues.append(
                        make_issue(
                            severity="high",
                            line=node.lineno,
                            category="security",
                            title="可能通过字符串相加拼接 SQL",
                            message="字符串拼接会把用户输入当作 SQL 的一部分。",
                            suggestion="使用参数化查询或白名单校验表名/列名。",
                        )
                    )
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if (
                node.func.attr == "format"
                and isinstance(node.func.value, ast.Constant)
                and isinstance(node.func.value.value, str)
                and _SQL_RE.search(node.func.value.value)
            ):
                issues.append(
                    make_issue(
                        severity="high",
                        line=node.lineno,
                        category="security",
                        title="可能通过 str.format 拼接 SQL",
                        message="在 SQL 字符串上调用 format 仍然会把输入嵌入语句。",
                        suggestion="参数化查询，不要把格式化后的字符串交给数据库执行。",
                    )
                )

    # ---- nested loops (performance hint) -----------------------------
    for node in ast.walk(tree):
        # Only flag loop-inside-loop for for-loops. A nested while loop is
        # often a two-pointer scan (for example in palindrome checking), so
        # flagging every syntactic nesting would create many false positives.
        if not isinstance(node, (ast.For, ast.AsyncFor)):
            continue
        current = parents.get(node)
        nested = False
        while current is not None and not isinstance(
            current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        ):
            if isinstance(current, (ast.For, ast.AsyncFor)):
                nested = True
                break
            current = parents.get(current)
        if nested:
            issues.append(
                make_issue(
                    severity="low",
                    line=node.lineno,
                    category="performance",
                    title="检测到嵌套循环",
                    message="嵌套循环可能带来 O(n²) 或更差的复杂度，请确认数据规模是否可接受。",
                    suggestion="考虑用哈希表、排序后双指针、前缀和或缓存来消除一层循环；用真实数据做基准测试。",
                )
            )

    # ---- return inside finally ---------------------------------------
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and _contains_return_without_functions(node.finalbody):
            issues.append(
                make_issue(
                    severity="medium",
                    line=node.lineno,
                    category="correctness",
                    title="在 finally 中 return",
                    message="finally 中的 return 会覆盖 try/except 中尚未返回的结果，也可能吞掉异常。",
                    suggestion="把 return 移到 finally 外面，finally 只负责清理资源。",
                )
            )

    # ---- mutate a list while iterating it ----------------------------
    for node in ast.walk(tree):
        if not isinstance(node, (ast.For, ast.AsyncFor)):
            continue
        if not isinstance(node.iter, ast.Name):
            continue
        iterated = node.iter.id
        for child in ast.walk(node):
            if not isinstance(child, ast.Call) or not isinstance(child.func, ast.Attribute):
                continue
            if (
                child.func.attr in _MUTATING_METHODS
                and isinstance(child.func.value, ast.Name)
                and child.func.value.id == iterated
            ):
                issues.append(
                    make_issue(
                        severity="medium",
                        line=child.lineno,
                        category="correctness",
                        title="遍历列表时修改列表",
                        message=f"正在遍历 `{iterated}` 的同时调用 `{child.func.attr}`，可能跳过元素或造成难以复现的错误。",
                        suggestion="改为遍历副本（如 `for item in list(items):`），或先收集结果再统一修改。",
                    )
                )
                break

    return issues, metrics
