"""Python multi-file module resolution and import checks."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .workspace_common import workspace_issue


@dataclass
class _PyModule:
    path: str
    is_package: bool
    names: set[str] = field(default_factory=set)
    has_star_import: bool = False
    has_getattr: bool = False
    syntax_error: bool = False


@dataclass
class _Target:
    kind: str  # module | package
    file: str | None = None
    directory: str | None = None


def _module_level_nodes(statements):
    for node in statements:
        yield node
        if isinstance(node, ast.If):
            yield from _module_level_nodes(node.body)
            yield from _module_level_nodes(node.orelse)
        elif isinstance(node, ast.Try):
            yield from _module_level_nodes(node.body)
            for handler in node.handlers:
                yield from _module_level_nodes(handler.body)
            yield from _module_level_nodes(node.orelse)
            yield from _module_level_nodes(node.finalbody)
        elif isinstance(node, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
            yield from _module_level_nodes(node.body)
            if hasattr(node, "orelse"):
                yield from _module_level_nodes(node.orelse)
        elif isinstance(node, ast.Match):
            for case in node.cases:
                yield from _module_level_nodes(case.body)


def _target_names(node: ast.AST) -> list[str]:
    names: list[str] = []
    if isinstance(node, ast.Name):
        names.append(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for element in node.elts:
            names.extend(_target_names(element))
    elif isinstance(node, ast.Starred):
        names.extend(_target_names(node.value))
    return names


def _module_info(path: str, content: str) -> tuple[_PyModule, list[dict]]:
    is_package = PurePosixPath(path).name == "__init__.py"
    module = _PyModule(path=path, is_package=is_package)
    try:
        tree = ast.parse(content)
    except SyntaxError:
        module.syntax_error = True
        return module, []

    top_level_nodes = list(_module_level_nodes(tree.body))
    top_level_ids = {id(node) for node in top_level_nodes}
    imports: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(
                    {
                        "kind": "import",
                        "module": alias.name,
                        "level": 0,
                        "names": [],
                        "line": getattr(node, "lineno", 0),
                        "column": getattr(node, "col_offset", 0) + 1,
                        "top_level": id(node) in top_level_ids,
                    }
                )
        elif isinstance(node, ast.ImportFrom):
            imports.append(
                {
                    "kind": "from",
                    "module": node.module or "",
                    "level": int(node.level or 0),
                    "names": [
                        (alias.name, alias.asname or alias.name)
                        for alias in node.names
                    ],
                    "line": getattr(node, "lineno", 0),
                    "column": getattr(node, "col_offset", 0) + 1,
                    "top_level": id(node) in top_level_ids,
                }
            )

    for node in top_level_nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                module.names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                module.has_star_import = True
            for alias in node.names:
                if alias.name != "*":
                    module.names.add(alias.asname or alias.name)

    for node in top_level_nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module.names.add(node.name)
            if node.name in {"__getattr__", "__getattribute__"}:
                module.has_getattr = True
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                module.names.update(_target_names(target))
        elif isinstance(node, ast.AnnAssign):
            module.names.update(_target_names(node.target))
        elif isinstance(node, ast.AugAssign):
            module.names.update(_target_names(node.target))

    # The list includes imports inside functions; the top_level flag is used
    # to keep cycle detection focused on module initialisation edges.
    return module, imports


def _join(base: str, *parts: str) -> str:
    value = PurePosixPath(base) if base and base != "." else PurePosixPath()
    for part in parts:
        if part:
            value = value / part
    return str(value) if str(value) else "."


def _resolve_parts(
    base: str,
    parts: list[str],
    py_paths: set[str],
    package_dirs: set[str],
) -> _Target | None:
    if not parts:
        if base in package_dirs:
            init = _join(base, "__init__.py") if base != "." else "__init__.py"
            return _Target(
                kind="package",
                file=init if init in py_paths else None,
                directory=base,
            )
        return None

    module_file = _join(base, *parts[:-1], parts[-1] + ".py") if len(parts) > 1 else _join(base, parts[0] + ".py")
    if module_file in py_paths:
        return _Target(kind="module", file=module_file)

    package_dir = _join(base, *parts) if base != "." else _join("", *parts)
    init = _join(package_dir, "__init__.py") if package_dir != "." else "__init__.py"
    if init in py_paths:
        return _Target(kind="package", file=init, directory=package_dir)
    if package_dir in package_dirs:
        return _Target(kind="package", file=None, directory=package_dir)
    return None


def _ancestors(path: str) -> list[str]:
    parent = PurePosixPath(path).parent
    values: list[str] = []
    while True:
        values.append(str(parent) if str(parent) else ".")
        if str(parent) in {"", ".", "/"}:
            break
        parent = parent.parent
    return values


def _top_level_exists(top: str, ancestors: list[str], py_paths: set[str], package_dirs: set[str]) -> bool:
    for ancestor in ancestors:
        prefix = "" if ancestor in {"", "."} else ancestor.rstrip("/") + "/"
        if prefix + top + ".py" in py_paths:
            return True
        candidate = prefix + top
        if candidate in package_dirs:
            return True
    return False


def _submodule_exists(
    package_dir: str,
    name: str,
    py_paths: set[str],
    package_dirs: set[str],
) -> bool:
    if not package_dir or package_dir == ".":
        candidate = name
        file_path = candidate + ".py"
        package_path = candidate
    else:
        file_path = _join(package_dir, name + ".py")
        package_path = _join(package_dir, name)
    if file_path in py_paths:
        return True
    if _join(package_path, "__init__.py") in py_paths:
        return True
    return package_path in package_dirs


def analyze_python(files: list[dict]) -> tuple[list[dict], dict]:
    py_files = [item for item in files if item.get("language") == "python" and item["role"] == "source"]
    modules: dict[str, _PyModule] = {}
    imports_by_file: dict[str, list[dict]] = {}
    py_paths: set[str] = set()

    for item in py_files:
        path = item["path"]
        py_paths.add(path)
        module, imports = _module_info(path, item.get("content", ""))
        modules[path] = module
        imports_by_file[path] = imports

    package_dirs: set[str] = set()
    for path in py_paths:
        parent = PurePosixPath(path).parent
        while str(parent) not in {"", ".", "/"}:
            package_dirs.add(str(parent))
            parent = parent.parent

    issues: list[dict] = []
    graph: dict[str, set[str]] = {path: set() for path in py_paths}
    edge_lines: dict[tuple[str, str], int] = {}

    def add_edge(source: str, target: _Target | None, line: int, top_level: bool = False) -> None:
        if top_level and target and target.file and target.file in modules:
            graph[source].add(target.file)
            edge_lines.setdefault((source, target.file), line)

    def missing_import(
        source: str,
        record: dict,
        module_name: str,
        *,
        relative: bool,
        reason: str = "",
    ) -> None:
        issues.append(
            workspace_issue(
                file=source,
                line=record["line"],
                column=record["column"],
                severity="high",
                category="imports",
                rule_id="py.missing-local-module",
                title=f"找不到本地模块 {module_name}",
                message=(
                    f"文件 {source} 导入了 {module_name}，但载入的工作区文件中没有对应的 Python 模块或包。"
                    + (" " + reason if reason else "")
                ),
                suggestion="检查文件路径、大小写、相对导入层级，或把缺失的文件一起载入项目检查。",
                related_files=[source],
            )
        )

    for source, module in modules.items():
        if module.syntax_error:
            continue
        for record in imports_by_file.get(source, []):
            if record["kind"] == "import":
                name = record["module"]
                parts = [part for part in name.split(".") if part]
                target = None
                for ancestor in _ancestors(source):
                    target = _resolve_parts(ancestor, parts, py_paths, package_dirs)
                    if target:
                        break
                if not target:
                    if _top_level_exists(parts[0], _ancestors(source), py_paths, package_dirs):
                        missing_import(source, record, name, relative=False)
                    continue
                add_edge(source, target, record["line"], record.get("top_level", False))
                continue

            level = record["level"]
            module_name = record["module"] or ""
            if level > 0:
                parent = PurePosixPath(source).parent
                if str(parent) in {"", "."}:
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            column=record["column"],
                            severity="high",
                            category="imports",
                            rule_id="py.relative-import-outside-package",
                            title="相对导入超出顶层包",
                            message=f"{source} 使用了相对导入，但当前文件不在一个包目录中。",
                            suggestion="改为绝对导入，或从包含 __init__.py 的包根目录开始运行。",
                        )
                    )
                    continue
                base = parent
                for _ in range(max(0, level - 1)):
                    if str(base) in {"", "."}:
                        break
                    base = base.parent
                if str(base) in {"", "."} and level > 1:
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            column=record["column"],
                            severity="high",
                            category="imports",
                            rule_id="py.relative-import-too-high",
                            title="相对导入超出了项目顶层",
                            message=f"{source} 的相对导入层级超过了可用的父目录。",
                            suggestion="减少点号数量，或把项目根目录作为包根。",
                        )
                    )
                    continue
                parts = [part for part in module_name.split(".") if part]
                target = _resolve_parts(str(base), parts, py_paths, package_dirs)
                if not target:
                    missing_import(
                        source,
                        record,
                        ("." * level) + module_name,
                        relative=True,
                    )
                    continue
                add_edge(source, target, record["line"], record.get("top_level", False))
            else:
                if not module_name:
                    continue
                parts = [part for part in module_name.split(".") if part]
                target = None
                for ancestor in _ancestors(source):
                    target = _resolve_parts(ancestor, parts, py_paths, package_dirs)
                    if target:
                        break
                if not target:
                    if _top_level_exists(parts[0], _ancestors(source), py_paths, package_dirs):
                        missing_import(source, record, module_name, relative=False)
                    continue
                add_edge(source, target, record["line"], record.get("top_level", False))

            for imported, _alias in record["names"]:
                if imported == "*":
                    continue
                if target.kind == "package":
                    init = modules.get(target.file or "")
                    if init and not init.syntax_error and (imported in init.names):
                        continue
                    if _submodule_exists(target.directory or "", imported, py_paths, package_dirs):
                        continue
                    if init and (init.has_star_import or init.has_getattr or init.syntax_error):
                        continue
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            column=record["column"],
                            severity="high",
                            category="imports",
                            rule_id="py.missing-local-symbol",
                            title=f"从 {module_name or target.directory} 导入的名称 {imported} 不存在",
                            message=(
                                f"本地包 {target.directory} 没有导出 {imported}，"
                                "也没有对应的子模块。运行时会触发 ImportError。"
                            ),
                            suggestion="检查名称拼写、是否忘记在 __init__.py 中导入，或把定义所在文件一起载入。",
                            related_files=[source, target.file or target.directory or ""],
                        )
                    )
                else:
                    init = modules.get(target.file or "")
                    if not init or init.syntax_error:
                        continue
                    if imported in init.names:
                        continue
                    if init.has_star_import or init.has_getattr:
                        continue
                    issues.append(
                        workspace_issue(
                            file=source,
                            line=record["line"],
                            column=record["column"],
                            severity="high",
                            category="imports",
                            rule_id="py.missing-local-symbol",
                            title=f"从 {module_name or target.file} 导入的名称 {imported} 不存在",
                            message=(
                                f"本地模块 {target.file} 没有定义或导出 {imported}。"
                                "这通常是改名、漏导出或文件版本不一致导致的。"
                            ),
                            suggestion="检查定义和 __all__，或重新载入最新版本的文件。",
                            related_files=[source, target.file or ""],
                        )
                    )

    cycles: list[list[str]] = []
    seen_cycle_sets: set[tuple[str, ...]] = set()
    visited: set[str] = set()
    stack: list[str] = []
    in_stack: set[str] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for target in sorted(graph.get(node, set())):
            if target not in visited:
                dfs(target)
            elif target in in_stack:
                start = stack.index(target)
                cycle = stack[start:] + [target]
                key = tuple(sorted(set(cycle)))
                if key not in seen_cycle_sets:
                    seen_cycle_sets.add(key)
                    cycles.append(cycle)
        stack.pop()
        in_stack.discard(node)

    for node in sorted(graph):
        if node not in visited:
            dfs(node)

    for cycle in cycles:
        unique = list(dict.fromkeys(cycle))
        line = edge_lines.get((cycle[0], cycle[1]), 0) if len(cycle) > 1 else 0
        issues.append(
            workspace_issue(
                file=cycle[0],
                line=line,
                severity="medium",
                category="imports",
                rule_id="py.import-cycle",
                title="检测到循环导入：" + " → ".join(unique),
                message="模块在顶层互相导入，可能导致初始化顺序相关错误或部分导入失败。",
                suggestion="把共享类型/函数移到独立模块，或把一侧导入延迟到函数内部，但需用测试确认。",
                related_files=unique + ([cycle[0]] if cycle else []),
            )
        )

    metrics = {
        "python_files": len(py_files),
        "python_modules": len(modules),
        "python_import_records": sum(len(records) for records in imports_by_file.values()),
        "python_local_edges": sum(len(targets) for targets in graph.values()),
        "python_import_cycles": len(cycles),
    }
    return issues, metrics
