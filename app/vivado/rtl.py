"""Lightweight, conservative Verilog/SystemVerilog project checks.

This is not a full parser. It extracts module declarations, ANSI ports and
named instantiations, then looks for cross-file port mismatches that are
useful before running a full compiler. Xvlog/XElab evidence remains the
authority for syntax and elaboration.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .common import display_path, vivado_issue, windows_to_local
from .ts_rtl import available as tree_sitter_available
from .ts_rtl import parse_drivers as parse_drivers_ts
from .ts_rtl import parse_modules as parse_modules_ts


_IDENT = r"[A-Za-z_]\w*"
_MODULE_RE = re.compile(rf"\bmodule\s+({_IDENT})")
_DIRECTION_RE = re.compile(r"\b(input|output|inout)\b")
_NAMED_PORT_RE = re.compile(rf"\.({_IDENT})\s*\(")
_CONTROL_NAMES = {
    "if",
    "else",
    "for",
    "while",
    "repeat",
    "case",
    "casez",
    "casex",
    "function",
    "task",
    "always",
    "always_ff",
    "always_comb",
    "generate",
    "initial",
    "assign",
    "module",
    "endmodule",
}

# Vendor primitives are resolved through Vivado simulation libraries, not the
# project's source set.  They must not be reported as unresolved project
# modules when xelab has not run yet.
_VENDOR_PRIMITIVE_PREFIXES = (
    "BUF",
    "IBUF",
    "OBUF",
    "IOBUF",
    "LUT",
    "FD",
    "RAMB",
    "DSP",
    "MMCM",
    "PLL",
    "CARRY",
    "SRL",
    "MUXF",
    "XORCY",
    "MUXCY",
    "IDELAY",
    "ODELAY",
    "DCM",
)

_STATIC_BLOCKING_RULES = {
    "vivado.rtl.duplicate-module",
    "vivado.rtl.missing-top",
    "vivado.rtl.missing-include",
    "vivado.rtl.multiple-driver",
}


@dataclass
class _ModuleDef:
    name: str
    file: Path
    line: int
    body_start: int
    end: int
    ports: list[dict] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    parameter_details: list[dict] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)
    instances: list[dict] = field(default_factory=list)
    parse_errors: bool = False
    parser: str = "regex"


def _strip_comments(content: str) -> str:
    def block(match: re.Match) -> str:
        text = match.group(0)
        return "".join("\n" if char == "\n" else " " for char in text)

    content = re.sub(r"/\*.*?\*/", block, content, flags=re.S)
    return re.sub(r"//[^\n]*", "", content)


def _find_matching(text: str, open_pos: int, open_char: str = "(", close_char: str = ")") -> int:
    depth = 0
    in_string = False
    escaped = False
    for index in range(open_pos, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == open_char:
            depth += 1
        elif char == close_char:
            depth -= 1
            if depth == 0:
                return index
    return -1


def _split_top_level(value: str) -> list[str]:
    parts: list[str] = []
    start = 0
    paren = bracket = brace = 0
    for index, char in enumerate(value):
        if char == "(":
            paren += 1
        elif char == ")":
            paren -= 1
        elif char == "[":
            bracket += 1
        elif char == "]":
            bracket -= 1
        elif char == "{":
            brace += 1
        elif char == "}":
            brace -= 1
        elif char == "," and paren == 0 and bracket == 0 and brace == 0:
            parts.append(value[start:index])
            start = index + 1
    parts.append(value[start:])
    return [part for part in parts if part.strip()]


def _line_of(text: str, position: int) -> int:
    return text.count("\n", 0, max(0, position)) + 1


def _normalise_port(segment: str) -> tuple[str | None, str | None]:
    raw = re.sub(r"\(\*.*?\*\)", " ", segment, flags=re.S)
    direction_match = _DIRECTION_RE.search(raw)
    direction = direction_match.group(1) if direction_match else None
    if direction_match:
        raw = raw[direction_match.end() :]
    raw = raw.split("=", 1)[0]
    raw = re.sub(r"\[[^\]]*\]", " ", raw)
    tokens = re.findall(rf"{_IDENT}", raw)
    cleaned = [
        token
        for token in tokens
        if token not in {"wire", "reg", "logic", "signed", "unsigned", "var", "tri"}
    ]
    name = cleaned[-1] if cleaned else None
    return direction, name


def _parse_ports(port_text: str) -> list[dict]:
    ports: list[dict] = []
    direction: str | None = None
    for segment in _split_top_level(port_text):
        found_direction, name = _normalise_port(segment)
        if found_direction:
            direction = found_direction
        if not name:
            continue
        ports.append({"name": name, "direction": direction or "input"})
    return ports


def _parse_non_ansi_ports(body: str) -> list[dict]:
    ports: list[dict] = []
    for match in re.finditer(
        rf"\b(input|output|inout)\b\s*(?:wire|reg|logic)?\s*(?:\[[^\]]*\])?\s*([^;]+);",
        body,
    ):
        direction = match.group(1)
        for name in re.findall(rf"{_IDENT}", match.group(2)):
            ports.append({"name": name, "direction": direction})
    return ports


def _parse_modules_regex(path: Path, content: str, root: Path | None) -> list[_ModuleDef]:
    clean = _strip_comments(content)
    modules: list[_ModuleDef] = []
    for match in _MODULE_RE.finditer(clean):
        name = match.group(1)
        pos = match.end()
        while pos < len(clean) and clean[pos].isspace():
            pos += 1
        parameter_text = ""
        if pos < len(clean) and clean[pos] == "#":
            pos += 1
            while pos < len(clean) and clean[pos].isspace():
                pos += 1
            if pos < len(clean) and clean[pos] == "(":
                end = _find_matching(clean, pos)
                if end < 0:
                    continue
                parameter_text = clean[pos + 1 : end]
                pos = end + 1
                while pos < len(clean) and clean[pos].isspace():
                    pos += 1
        port_text = ""
        if pos < len(clean) and clean[pos] == "(":
            end = _find_matching(clean, pos)
            if end < 0:
                continue
            port_text = clean[pos + 1 : end]
            pos = end + 1
        while pos < len(clean) and clean[pos].isspace():
            pos += 1
        if pos >= len(clean) or clean[pos] != ";":
            continue
        body_start = pos + 1
        end_module = clean.find("endmodule", body_start)
        if end_module < 0:
            end_module = len(clean)
        ports = _parse_ports(port_text) if _DIRECTION_RE.search(port_text) else []
        if not ports:
            ports = _parse_non_ansi_ports(clean[body_start:end_module])
        parameters = re.findall(rf"parameter\s+(?:\[[^\]]*\]\s*)?({_IDENT})", parameter_text)
        modules.append(
            _ModuleDef(
                name=name,
                file=path,
                line=_line_of(clean, match.start()),
                body_start=body_start,
                end=end_module,
                ports=ports,
                parameters=parameters,
            )
        )
    return modules


def _parse_modules(path: Path, content: str, root: Path | None) -> list[_ModuleDef]:
    """Prefer tree-sitter, then keep the regex parser as a compatibility fallback."""
    try:
        parsed = parse_modules_ts(path, content)
    except Exception:
        parsed = []
    if not parsed:
        return _parse_modules_regex(path, content, root)
    return [
        _ModuleDef(
            name=item.name,
            file=item.file,
            line=item.line,
            body_start=0,
            end=len(content),
            ports=item.ports,
            parameters=[parameter["name"] for parameter in item.parameters],
            parameter_details=item.parameters,
            signals=item.signals,
            instances=item.instances,
            parse_errors=item.parse_errors,
            parser="tree-sitter",
        )
        for item in parsed
    ]


def _find_instances(
    content: str,
    containing: _ModuleDef,
    target: str,
    line_base: int = 0,
) -> list[dict]:
    body = content[containing.body_start : containing.end]
    instances: list[dict] = []
    for match in re.finditer(rf"\b{re.escape(target)}\b", body):
        pos = match.end()
        while pos < len(body) and body[pos].isspace():
            pos += 1
        if pos < len(body) and body[pos] == "#":
            pos += 1
            while pos < len(body) and body[pos].isspace():
                pos += 1
            if pos >= len(body) or body[pos] != "(":
                continue
            end = _find_matching(body, pos)
            if end < 0:
                continue
            pos = end + 1
            while pos < len(body) and body[pos].isspace():
                pos += 1
        ident_match = re.match(rf"({_IDENT})", body[pos:])
        if not ident_match:
            continue
        instance_name = ident_match.group(1)
        if instance_name in _CONTROL_NAMES:
            continue
        pos += ident_match.end()
        while pos < len(body) and body[pos].isspace():
            pos += 1
        if pos >= len(body) or body[pos] != "(":
            continue
        end = _find_matching(body, pos)
        if end < 0:
            continue
        port_text = body[pos + 1 : end]
        named = [
            {"name": name}
            for name in _NAMED_PORT_RE.findall(port_text)
        ]
        positional_count = 0
        if not named and port_text.strip():
            positional_count = len(_split_top_level(port_text))
        instances.append(
            {
                "target": target,
                "name": instance_name,
                "named_ports": named,
                "positional_count": positional_count,
                "line": _line_of(content, containing.body_start + match.start()),
            }
        )
    return instances


def _primitive_like(name: str) -> bool:
    return str(name or "").upper().startswith(_VENDOR_PRIMITIVE_PREFIXES)


def _lvalue_base(value: str) -> str:
    match = re.match(rf"\s*({_IDENT})", value or "")
    return match.group(1) if match else ""


def _lvalue_range(value: str) -> tuple[str, int, int] | None:
    match = re.fullmatch(
        rf"\s*({_IDENT})\s*(?:\[\s*(\d+)\s*(?::\s*(\d+))?\s*\])?\s*",
        value or "",
    )
    if not match:
        return None
    base = match.group(1)
    if match.group(2) is None:
        return base, 0, -1
    left = int(match.group(2))
    right = int(match.group(3)) if match.group(3) is not None else left
    return base, min(left, right), max(left, right)


def _lvalues_overlap(first: str, second: str) -> bool:
    a = _lvalue_range(first)
    b = _lvalue_range(second)
    if a is None or b is None:
        return _lvalue_base(first) == _lvalue_base(second)
    if a[0] != b[0]:
        return False
    # A whole-vector assignment (no bracket) overlaps every bit slice.
    if a[2] < a[1] or b[2] < b[1]:
        return True
    return not (a[2] < b[1] or b[2] < a[1])


def _packed_width(value: str) -> int:
    width = str(value or "").strip()
    match = re.fullmatch(r"\[\s*(\d+)\s*:\s*(\d+)\s*\]", width)
    if not match:
        return 0
    return abs(int(match.group(1)) - int(match.group(2))) + 1


def _literal_width(expression: str) -> int:
    expression = str(expression or "").strip()
    sized = re.fullmatch(r"(\d+)\s*'[bBoOdDhH][0-9a-fA-FxXzZ_]+", expression)
    if sized:
        return int(sized.group(1))
    if re.fullmatch(r"'\s*[01xXzZ]", expression):
        return 1
    if re.fullmatch(r"\d+", expression):
        return 32
    return 0


def _find_include_issues(project: dict, root: Path, contents: dict[Path, str]) -> list[dict]:
    include_dirs = [Path(item) for item in project.get("include_dirs", [])]
    for item in project.get("source_files", []):
        include_dirs.append(Path(item["path"]).parent)
    for item in project.get("include_files", []):
        include_dirs.append(Path(item["path"]).parent)
    include_dirs = list(dict.fromkeys(include_dirs))
    issues: list[dict] = []
    seen: set[tuple[str, int, str]] = set()
    pattern = re.compile(r'`include\s+"([^"\r\n]+)"')
    for path, content in contents.items():
        if path.suffix.lower() not in {".v", ".sv"}:
            continue
        for match in pattern.finditer(content):
            name = match.group(1).strip()
            if not name or "`" in name or "$" in name:
                continue
            candidates = [Path(name)] if Path(name).is_absolute() else []
            candidates.append(path.parent / name)
            candidates.extend(directory / name for directory in include_dirs)
            exists = False
            for candidate in candidates:
                try:
                    local = candidate
                    if re.match(r"^[A-Za-z]:[\\/]", str(candidate)):
                        local = windows_to_local(str(candidate))
                    if local.is_file():
                        exists = True
                        break
                except Exception:
                    continue
            if exists:
                continue
            line = content.count("\n", 0, match.start()) + 1
            key = (str(path), line, name)
            if key in seen:
                continue
            seen.add(key)
            issues.append(
                vivado_issue(
                    file=display_path(path, root),
                    line=line,
                    severity="high",
                    category="rtl",
                    rule_id="vivado.rtl.missing-include",
                    title=f"找不到 include 文件：{name}",
                    message=(
                        f"在源文件同目录和 .xpr 可用的 include 目录中都没有找到 {name}。"
                        "xvlog 会报 VRFC 10-3195。"
                    ),
                    suggestion="检查 include 文件名和相对路径，并在 .xpr 的 VerilogDir 或源文件目录中补充 include 搜索路径。",
                    related_files=[display_path(path, root)],
                    scope="rtl",
                    confidence="high",
                )
            )
    return issues


def _add_source_location(issues: list[dict], root: Path) -> None:
    for issue in issues:
        if issue.get("file_path"):
            continue
        value = str(issue.get("file") or "")
        if not value:
            continue
        path = Path(value)
        if not path.is_absolute():
            path = root / path
        try:
            if path.exists():
                issue["file_path"] = str(path.resolve())
        except Exception:
            continue


def _driver_issues(modules: list[_ModuleDef], contents: dict[Path, str], root: Path) -> list[dict]:
    issues: list[dict] = []
    by_name = {module.name: module for module in modules}
    drivers_by_module: dict[str, list[dict]] = {}
    if tree_sitter_available():
        for file_path in dict.fromkeys(module.file for module in modules):
            content = contents.get(file_path, "")
            for driver in parse_drivers_ts(file_path, content):
                drivers_by_module.setdefault(str(driver.get("module") or ""), []).append(driver)
    else:
        # Lightweight fallback for environments without the native grammar.
        for module in modules:
            content = contents.get(module.file, "")
            drivers = []
            for match in re.finditer(r"\bassign\s+([^=;]+)=", content):
                lvalue = match.group(1).strip()
                drivers.append(
                    {
                        "module": module.name,
                        "kind": "assign",
                        "block": f"assign:{content.count(chr(10), 0, match.start()) + 1}",
                        "lvalue": lvalue,
                        "line": content.count("\n", 0, match.start()) + 1,
                        "text": match.group(0).strip(),
                    }
                )
            drivers_by_module[module.name] = drivers
    for module_name, drivers in drivers_by_module.items():
        module = by_name.get(module_name)
        if module is None:
            continue
        grouped: dict[str, list[dict]] = {}
        for driver in drivers:
            base = _lvalue_base(driver.get("lvalue", ""))
            if base:
                grouped.setdefault(base, []).append(driver)
        for base, items in grouped.items():
            blocks: dict[str, list[dict]] = {}
            for item in items:
                blocks.setdefault(str(item.get("block", "")), []).append(item)
            if len(blocks) < 2:
                continue
            conflict = None
            block_values = list(blocks.values())
            for left_index, left in enumerate(block_values):
                for right in block_values[left_index + 1 :]:
                    if any(
                        _lvalues_overlap(a.get("lvalue", ""), b.get("lvalue", ""))
                        for a in left
                        for b in right
                    ):
                        conflict = (left, right)
                        break
                if conflict:
                    break
            if not conflict:
                continue
            all_items = conflict[0] + conflict[1]
            first = min(all_items, key=lambda item: int(item.get("line", 0) or 0))
            evidence = [
                {
                    "file": display_path(module.file, root),
                    "line": int(item.get("line", 0) or 0),
                    "text": str(item.get("text", "")),
                }
                for item in all_items[:8]
            ]
            issues.append(
                vivado_issue(
                    file=display_path(module.file, root),
                    line=int(first.get("line", 0) or 0),
                    severity="high",
                    category="rtl",
                    rule_id="vivado.rtl.multiple-driver",
                    title=f"信号 {base} 存在多驱动",
                    message=(
                        f"在模块 {module_name} 中，多处赋值语句可能同时驱动 {base}。"
                        "这可能是有意的三态/分摊位驱动，也可能是重复赋值；xvlog/xelab 通常不会把它当作错误。"
                    ),
                    suggestion=(
                        "确认每处驱动是否命中同一位；若是有意的分位/三态结构，请显式说明；"
                        "否则删除重复驱动。此条来自静态补充检查，真实综合/实现可能会给出进一步证据。"
                    ),
                    evidence=evidence,
                    related_files=[display_path(module.file, root)],
                    scope="rtl",
                    confidence="medium",
                )
            )
    return issues


def analyze_rtl(project: dict) -> tuple[dict, list[dict], dict]:
    root = Path(project["scan_root"])
    modules: list[_ModuleDef] = []
    for item in project.get("source_files", []):
        path = Path(item["path"])
        if not item.get("exists") or path.suffix.lower() not in {".v", ".sv"}:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        modules.extend(_parse_modules(path, content, root))

    by_name: dict[str, list[_ModuleDef]] = {}
    for module in modules:
        by_name.setdefault(module.name, []).append(module)

    issues: list[dict] = []
    for name, group in by_name.items():
        if len(group) > 1:
            issues.append(
                vivado_issue(
                    file=display_path(group[0].file, root),
                    line=group[0].line,
                    severity="high",
                    category="rtl",
                    rule_id="vivado.rtl.duplicate-module",
                    title=f"模块 {name} 被重复定义",
                    message="同一个模块名在多个源文件中定义，Vivado 只能选用其中一个，容易造成综合与仿真不一致。",
                    suggestion="确认哪一个文件是权威实现，删除重复定义或改名。",
                    related_files=[display_path(item.file, root) for item in group],
                    scope="rtl",
                )
            )

    top = project.get("top_module") or ""
    if top and top not in by_name:
        issues.append(
            vivado_issue(
                file=display_path(Path(project["xpr_path"]), root),
                severity="high",
                category="rtl",
                rule_id="vivado.rtl.missing-top",
                title=f"顶层模块 {top} 未在工程源文件中找到",
                message="xpr 指定的顶层模块不在已加载的 RTL 中。",
                suggestion="检查顶层设置、模块名大小写和 sources_1 文件集。",
                scope="rtl",
            )
        )

    contents: dict[Path, str] = {}
    for module in modules:
        if module.file not in contents:
            try:
                contents[module.file] = _strip_comments(
                    module.file.read_text(encoding="utf-8", errors="replace")
                )
            except Exception:
                contents[module.file] = ""
    issues.extend(_find_include_issues(project, root, contents))
    issues.extend(_driver_issues(modules, contents, root))

    graph_edges: set[tuple[str, str]] = set()
    for containing in modules:
        content = contents.get(containing.file, "")
        instance_lists: dict[str, list[dict]] = {}
        if containing.parser == "tree-sitter":
            for instance in containing.instances:
                instance_lists.setdefault(instance.get("target", ""), []).append(instance)
        else:
            for target_name in by_name:
                instance_lists[target_name] = _find_instances(content, containing, target_name)
        for target in instance_lists:
            if target not in by_name:
                if target and not _primitive_like(target):
                    for instance in instance_lists[target]:
                        issues.append(
                            vivado_issue(
                                file=display_path(containing.file, root),
                                line=instance["line"],
                                severity="high",
                                category="rtl",
                                rule_id="vivado.rtl.unresolved-module-candidate",
                                title=f"未在当前源文件集中找到模块 {target}",
                                message=(
                                    f"实例 {instance['name']} 引用了 {target}，但设计源文件集中没有这个模块。"
                                    "若它不是 Vivado 库原语或 IP，xelab 会报 VRFC 10-2063。"
                                ),
                                suggestion=(
                                    "确认模块文件已加入 sources_1、模块名拼写正确；"
                                    "如果是 IP，确认 .xci 已生成且已加入工程。"
                                ),
                                related_files=[display_path(containing.file, root)],
                                scope="rtl",
                                confidence="medium",
                            )
                        )
                continue
            for instance in instance_lists[target]:
                target_module = by_name[target][0]
                graph_edges.add((containing.name, target))
                target_parameter_names = {
                    str(parameter.get("name") or "")
                    for parameter in (target_module.parameter_details or [])
                }
                for parameter in instance.get("parameter_values", []):
                    parameter_name = str(parameter.get("name") or "")
                    if parameter_name and parameter_name not in target_parameter_names:
                        issues.append(
                            vivado_issue(
                                file=display_path(containing.file, root),
                                line=instance["line"],
                                severity="medium",
                                category="rtl",
                                rule_id="vivado.rtl.unknown-parameter",
                                title=f"实例 {instance['name']} 覆盖了不存在的参数 {parameter_name}",
                                message=(
                                    f"模块 {target} 没有参数 {parameter_name}；"
                                    "elaboration 可能报参数未找到。"
                                ),
                                suggestion="对照模块参数列表检查大小写和参数名。",
                                related_files=[
                                    display_path(containing.file, root),
                                    display_path(target_module.file, root),
                                ],
                                scope="rtl",
                                confidence="medium",
                            )
                        )
                valid_ports = {port["name"] for port in target_module.ports}
                if not valid_ports:
                    continue
                port_definitions = {
                    str(port.get("name") or ""): port for port in target_module.ports
                }
                source_widths: dict[str, int] = {}
                for source_port in containing.ports:
                    source_widths[str(source_port.get("name") or "")] = _packed_width(
                        source_port.get("width", "")
                    )
                for signal in containing.signals:
                    source_widths[str(signal.get("name") or "")] = _packed_width(
                        signal.get("width", "")
                    )
                seen: set[str] = set()
                for port in instance["named_ports"]:
                    name = port["name"]
                    if name in seen:
                        issues.append(
                            vivado_issue(
                                file=display_path(containing.file, root),
                                line=instance["line"],
                                severity="medium",
                                category="rtl",
                                rule_id="vivado.rtl.duplicate-port-connection",
                                title=f"实例 {instance['name']} 重复连接端口 {name}",
                                message="同一个端口被命名连接了多次，后一次连接可能覆盖前一次。",
                                suggestion="删除重复的 .port(...) 连接。",
                                related_files=[display_path(containing.file, root), display_path(target_module.file, root)],
                                scope="rtl",
                            )
                        )
                    seen.add(name)
                    if name not in valid_ports:
                        issues.append(
                            vivado_issue(
                                file=display_path(containing.file, root),
                                line=instance["line"],
                                severity="high",
                                category="rtl",
                                rule_id="vivado.rtl.unknown-port",
                                title=f"实例 {instance['name']} 连接了模块 {target} 不存在的端口 {name}",
                                message=f"模块 {target} 的端口列表中没有 {name}，综合或仿真会报端口不匹配。",
                                suggestion="对照模块定义检查端口名大小写、版本是否一致。",
                                related_files=[display_path(containing.file, root), display_path(target_module.file, root)],
                                scope="rtl",
                            )
                        )
                    else:
                        target_width = _packed_width(
                            port_definitions.get(name, {}).get("width", "")
                        )
                        expression = str(port.get("expression") or "").strip()
                        source_width = 0
                        if expression == "":
                            source_width = 0
                        elif re.fullmatch(rf"{_IDENT}", expression):
                            source_width = source_widths.get(expression, 0)
                        else:
                            source_width = _literal_width(expression)
                        if target_width and source_width and target_width != source_width:
                            issues.append(
                                vivado_issue(
                                    file=display_path(containing.file, root),
                                    line=int(port.get("line") or instance["line"]),
                                    severity="medium",
                                    category="rtl",
                                    rule_id="vivado.rtl.port-width-mismatch",
                                    title=(
                                        f"实例 {instance['name']} 端口 {name} 位宽可能不一致"
                                    ),
                                    message=(
                                        f"{target} 的端口 {name} 宽度为 {target_width} 位，"
                                        f"连接表达式 {expression} 的推断宽度为 {source_width} 位。"
                                        "xvlog/xelab 可能只给警告或忽略，需人工确认。"
                                    ),
                                    suggestion="核对两端位宽；必要时显式扩展/截断，或修改端口声明。",
                                    evidence=[
                                        {
                                            "file": display_path(containing.file, root),
                                            "line": int(port.get("line") or instance["line"]),
                                            "text": f".{name}({expression})",
                                        }
                                    ],
                                    related_files=[
                                        display_path(containing.file, root),
                                        display_path(target_module.file, root),
                                    ],
                                    scope="rtl",
                                    confidence="medium",
                                )
                            )
                if instance["named_ports"]:
                    input_ports = [
                        port["name"]
                        for port in target_module.ports
                        if (port.get("direction") or "input") == "input"
                    ]
                    missing = [name for name in input_ports if name not in seen]
                    if missing:
                        issues.append(
                            vivado_issue(
                                file=display_path(containing.file, root),
                                line=instance["line"],
                                severity="low",
                                category="rtl",
                                rule_id="vivado.rtl.unconnected-input",
                                title=f"实例 {instance['name']} 可能遗漏输入端口",
                                message=f"模块 {target} 的输入端口未连接：{', '.join(missing[:8])}。",
                                suggestion="确认这些输入是否应该连接；如果不使用，请显式留空并说明。",
                                related_files=[display_path(containing.file, root), display_path(target_module.file, root)],
                                scope="rtl",
                            )
                        )
                    output_ports = [
                        port["name"]
                        for port in target_module.ports
                        if (port.get("direction") or "input") in {"output", "inout"}
                    ]
                    unused_outputs = [name for name in output_ports if name not in seen]
                    if unused_outputs:
                        issues.append(
                            vivado_issue(
                                file=display_path(containing.file, root),
                                line=instance["line"],
                                severity="low",
                                category="rtl",
                                rule_id="vivado.rtl.unconnected-port",
                                title=f"实例 {instance['name']} 的输出端口可能未连接",
                                message=(
                                    f"模块 {target} 的输出/双向端口未连接：{', '.join(unused_outputs[:8])}。"
                                    "如果这是有意的调试观察或未用输出，可以保留。"
                                ),
                                suggestion="确认这些输出是否确实不需要；需要时补上连线。",
                                related_files=[display_path(containing.file, root), display_path(target_module.file, root)],
                                scope="rtl",
                            )
                        )
                elif instance["positional_count"] > len(target_module.ports):
                    issues.append(
                        vivado_issue(
                            file=display_path(containing.file, root),
                            line=instance["line"],
                            severity="high",
                            category="rtl",
                            rule_id="vivado.rtl.too-many-positional-ports",
                            title=f"实例 {instance['name']} 的位置端口数量多于 {target}",
                            message="位置连接数量超过了目标模块的端口数量。",
                            suggestion="改用命名端口连接，或检查实例语句。",
                            related_files=[display_path(containing.file, root), display_path(target_module.file, root)],
                            scope="rtl",
                        )
                    )

    _add_source_location(issues, root)
    for issue in issues:
        rule_id = str(issue.get("rule_id") or "")
        blocking = rule_id in _STATIC_BLOCKING_RULES
        issue["blocking"] = blocking
        issue.setdefault("root", True)
        issue.setdefault("phase", "rtl-static")
        if rule_id == "vivado.rtl.multiple-driver":
            steps = [
                "确认这些赋值是否命中同一位，或是否为有意的三态/分位驱动。",
                "重新运行全项目检查；结构门禁会先暂停。",
                "xelab 通常不会报告多驱动，需结合综合/实现日志或人工确认后再放行。",
            ]
        elif rule_id == "vivado.rtl.port-width-mismatch":
            steps = [
                "核对连接两端的位宽，确认是否需要显式扩展或截断。",
                "重新运行 xvlog/xelab；位宽警告可能仍不会阻止 elaboration。",
                "用仿真或综合确认数据没有意外截断。",
            ]
        elif rule_id == "vivado.rtl.unresolved-module-candidate":
            steps = [
                "确认模块文件已加入 sources_1，或它是 Vivado 库原语/IP。",
                "运行全项目 xvlog/xelab；若出现 VRFC 10-2063，再按真实原文定位。",
                "修复后重新检查工程。",
            ]
        else:
            steps = [
                "按证据修改对应文件与行。",
                "重新运行全项目 xvlog/xelab，确认退出码为 0 且该错误消失。",
                "通过后可继续 report_methodology / check_timing，或后续时序/CDC 检查。",
            ]
        issue["next_steps"] = steps

    module_rows = []
    for name, group in sorted(by_name.items()):
        first = group[0]
        if first.parser == "tree-sitter":
            module_instances = first.instances
        else:
            module_instances = [
                instance
                for target in by_name
                for instance in _find_instances(contents.get(first.file, ""), first, target)
            ]
        module_rows.append(
            {
                "name": name,
                "file": display_path(first.file, root),
                "file_path": str(first.file.resolve()) if first.file.exists() else str(first.file),
                "line": first.line,
                "ports": [
                    {
                        "name": p["name"],
                        "direction": p.get("direction") or "input",
                        "width": p.get("width") or "",
                        "type": p.get("type") or "",
                    }
                    for p in first.ports
                ],
                "port_count": len(first.ports),
                "parameter_count": len(first.parameters),
                "parameters": first.parameter_details,
                "signals": first.signals,
                "instances": [
                    {
                        "name": instance["name"],
                        "target": instance["target"],
                        "line": instance["line"],
                        "named_ports": instance.get("named_ports", []),
                        "positional_connections": instance.get("positional_connections", []),
                        "positional_count": instance.get("positional_count", 0),
                        "parameter_overrides": instance.get("parameter_overrides", []),
                        "parameter_values": instance.get("parameter_values", []),
                    }
                    for instance in module_instances
                ],
                "parse_errors": first.parse_errors,
            }
        )

    hierarchy_nodes = sorted(by_name)
    hierarchy_edges = [
        {"source": source, "target": target} for source, target in sorted(graph_edges)
    ]
    metrics = {
        "module_count": len(by_name),
        "module_definitions": len(modules),
        "instance_edge_count": len(graph_edges),
        "signal_count": sum(len(item.get("signals", [])) for item in module_rows),
        "parameter_count": sum(len(item.get("parameters", [])) for item in module_rows),
        "parse_error_module_count": sum(1 for item in module_rows if item.get("parse_errors")),
        "tree_sitter_available": tree_sitter_available(),
        "top_module": top,
    }
    index_files: dict[str, int] = {}
    for item in module_rows:
        index_files[item["file"]] = index_files.get(item["file"], 0) + 1
    symbols: list[dict] = []
    for item in module_rows:
        symbols.append(
            {
                "name": item["name"],
                "kind": "module",
                "module": item["name"],
                "file": item["file"],
                "line": item["line"],
            }
        )
        for signal in item.get("signals", []):
            symbols.append(
                {
                    "name": signal.get("name", ""),
                    "kind": signal.get("kind", "signal"),
                    "module": item["name"],
                    "file": item["file"],
                    "line": signal.get("line", 0),
                    "type": signal.get("type", ""),
                    "width": signal.get("width", ""),
                }
            )
    index = {
        "schema": 1,
        "top_module": top,
        "files": [
            {"file": file_name, "module_count": count}
            for file_name, count in sorted(index_files.items())
        ],
        "modules": module_rows,
        "symbols": symbols,
        "parse_error_modules": [item["name"] for item in module_rows if item.get("parse_errors")],
    }
    return {
        "modules": module_rows,
        "module_graph": {"nodes": hierarchy_nodes, "edges": hierarchy_edges},
        "top_module": top,
        "index": index,
    }, issues, metrics
