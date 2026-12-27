"""Parse real Vivado tool output into source-located issues.

Evidence stays textual: the parser extracts the error code, source reference,
line and (when the tool or its quoted token makes it available) column.  It
does not infer a cause for errors that have no evidence and does not treat
warnings as elaboration blockers.
"""

from __future__ import annotations

import re
from pathlib import Path

from .common import display_path, vivado_issue, windows_to_local
from .error_catalog import catalog_cascade_codes, catalog_hints, issue_signature

_MESSAGE_RE = re.compile(r"^(ERROR|CRITICAL WARNING|WARNING):\s*\[([^\]]+)\]\s*(.*)$")
_REF_RE = re.compile(r'\s+\[("?)(.+?)\1:(\d+)(?::(\d+))?\]$')
_TOKEN_RE = re.compile(r"['\"]([^'\"]+)['\"]")
_XSIM_REF_RE = re.compile(r'^"([^"]+)"\s+[Ll]ine\s+(\d+)(?:\.)?\s*')
_VERSION_RE = re.compile(r"Vivado Simulator v([0-9][0-9.]*)")
_NON_REGISTER_RE = re.compile(
    r"non-register\s+['\"]?([A-Za-z_]\w*)['\"]?\s+is not permitted",
    re.I,
)

# Codes that describe the consequence of an earlier tool diagnostic.  They are
# still kept as raw evidence, but marked as cascades instead of pretending to
# be independent root causes.
_CASCADE_CODES = {
    "VRFC 10-8530",  # module ignored due to previous errors
    "XSIM 43-3322",  # static elaboration of the top-level design failed
    *catalog_cascade_codes(),
}

_CODE_HINTS: dict[str, tuple[str, str]] = {
    "VRFC 10-4982": (
        "语法错误",
        "查看该行及上一行，先检查关键字拼写，再检查分号、括号、begin/end 和语句是否完整。",
    ),
    "VRFC 10-8549": (
        "关键字位置错误",
        "检查关键字是否出现在合法位置，常见原因是前一语句没有闭合。",
    ),
    "VRFC 10-2989": (
        "标识符未声明",
        "声明该信号，或检查拼写、作用域、宏/include 和连线名称。",
    ),
    "VRFC 10-3195": (
        "include 文件缺失",
        "检查文件名和相对路径，并在 .xpr 的源文件/VerilogDir 中加入 include 目录。",
    ),
    "VRFC 10-3609": (
        "模块重复定义",
        "确认哪个文件是权威实现；移除重复文件或给其中一个模块改名。",
    ),
    "VRFC 10-2063": (
        "模块未找到",
        "确认模块文件已加入工程源文件集、模块名拼写正确，并检查库与参数化实例。",
    ),
    "VRFC 10-3180": (
        "端口不存在",
        "对照模块声明核对端口名；确认实例使用的是当前版本的子模块。",
    ),
    "VRFC 10-1280": (
        "wire 不能在 always 中赋值",
        "如果该信号在 always 块中被赋值，把声明从 wire 改成 reg；如果它应由 assign 或子模块驱动，则删除 always 中的赋值。",
    ),
    "VRFC 10-8530": (
        "模块因前面的错误被忽略",
        "先修复同一工具输出中更早的根因，再重新运行；不要单独修改这条指向的 module 声明。",
    ),
    "XSIM 43-3322": (
        "静态 elaboration 失败",
        "先修复上面的模块未找到、端口或参数错误，再重新运行 xelab。",
    ),
}


# The hand-written guides for the original ten codes remain authoritative.  New
# codes come from the structured catalog so the parser and the knowledge base
# cannot drift apart.
_CODE_HINTS = {**catalog_hints(), **_CODE_HINTS}

def _phase_at(lines: list[str]) -> list[str]:
    """Return xvlog/xelab phase for each output line."""
    phases: list[str] = []
    phase = "xvlog"
    for raw in lines:
        lower = raw.lower()
        if (
            "vivado simulator" in lower
            or "xelab.exe" in lower
            or "starting static elaboration" in lower
        ):
            phase = "xelab"
        phases.append(phase)
    return phases


def _column_from_token(message: str, file_path: Path, line: int) -> tuple[int, str]:
    """Find a quoted tool token on the referenced source line.

    This is only a display convenience.  The column is explicitly marked as
    derived rather than claiming xvlog printed it.
    """
    if line <= 0 or not file_path.is_file():
        return 0, ""
    try:
        lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return 0, ""
    if line > len(lines):
        return 0, ""
    source_line = lines[line - 1]
    for token in _TOKEN_RE.findall(message or ""):
        token = token.strip()
        if not token or len(token) > 200:
            continue
        # A quoted token can include punctuation; search the literal token
        # first, then a word-boundary form for identifiers.
        index = source_line.find(token)
        if index < 0:
            match = re.search(rf"\b{re.escape(token)}\b", source_line)
            index = match.start() if match else -1
        if index >= 0:
            return index + 1, "derived-from-tool-token"
    return 0, ""


def _next_steps(code: str, phase: str, blocking: bool) -> list[str]:
    if code == "VRFC 10-1280":
        return [
            "保存修改后的源文件。",
            "重新运行 Keryx 检查；先确认 VRFC 10-1280 不再出现。",
            "如果 VRFC 10-8530 还在，先确认前面是否还有没修完的根因。",
            "真实 xvlog/xelab 通过后，再查看结构门禁和 .drawio。",
        ]
    if code == "VRFC 10-8530":
        return [
            "不要单独修改这条级联；先按上面的修改方法修复根因。",
            "保存后重新运行 Keryx 检查。",
            "确认级联项消失，并且真实 xvlog/xelab 退出码为 0。",
            "通过后再查看结构门禁。",
        ]
    steps = [
        f"修改 {phase} 报错指向的文件和位置。",
        f"重新运行 {phase}（全项目检查使用 xvlog + xelab）。",
    ]
    if blocking:
        steps.append("确认本次 xvlog/xelab 退出码为 0，且 ERROR 不再出现。")
    steps.append("通过后可继续运行 report_methodology / check_timing；需要时再检查后续时序或 CDC。")
    return steps


def _source_lines(file_path: Path) -> list[str]:
    if not file_path.is_file():
        return []
    try:
        return file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []


def _wire_declaration(
    file_path: Path,
    token: str,
    error_line: int,
) -> tuple[int, str, str] | None:
    """Find a conservative wire declaration for the named procedural target.

    The target can sit in a compact module port list such as
    ``module m(input wire a, output wire led);``.  In that case only the
    ``wire`` word belonging to ``led`` may change; replacing the first wire on
    the line would silently make an unrelated input a reg.

    We only propose a mechanical reg change for a visible output port or an
    internal wire declaration.  Inputs and inout ports are left to the general
    explanation because ``reg`` is not the right fix for them.
    """
    name = str(token or "").strip()
    if not re.fullmatch(r"[A-Za-z_]\w*", name):
        return None
    lines = _source_lines(file_path)
    candidates: list[tuple[int, str, str]] = []
    name_token = re.compile(rf"\b{re.escape(name)}\b")
    direction_re = re.compile(r"\b(input|output|inout)\b")
    wire_re = re.compile(r"\bwire\b")
    reg_re = re.compile(r"\breg\b")
    for index, raw in enumerate(lines, start=1):
        comment_index = raw.find("//")
        if comment_index >= 0:
            code = raw[:comment_index]
            comment = raw[comment_index:]
        else:
            code = raw
            comment = ""
        match = name_token.search(code)
        if not match:
            continue
        if "<=" in code or re.search(r"(?<![<>=!])=(?!=)", code):
            continue
        token_start, token_end = match.start(), match.end()
        statement_start = code.rfind(";", 0, token_start) + 1
        prefix = code[statement_start:token_end]
        directions = list(direction_re.finditer(prefix))
        transformed = None
        if directions:
            direction = directions[-1]
            if direction.group(1) != "output":
                continue
            direction_end = statement_start + direction.end()
            segment = code[direction_end:token_end]
            if reg_re.search(segment):
                continue
            if wire_re.search(segment):
                transformed = (
                    code[:direction_end]
                    + wire_re.sub("reg", segment, count=1)
                    + code[token_end:]
                )
            else:
                transformed = code[:direction_end] + " reg" + code[direction_end:]
        else:
            segment = code[statement_start:token_end]
            if reg_re.search(segment):
                continue
            wires = list(wire_re.finditer(segment))
            if not wires:
                continue
            wire_start = statement_start + wires[-1].start()
            wire_end = statement_start + wires[-1].end()
            transformed = code[:wire_start] + "reg" + code[wire_end:]
        before = raw.strip()
        if transformed is None:
            continue
        after = (transformed + comment).strip()
        if after == before:
            continue
        candidates.append((index, before, after))
    if not candidates:
        return None
    before_error = [item for item in candidates if item[0] < error_line]
    return (before_error[-1] if before_error else candidates[0])


def _wire_fix(
    *,
    code: str,
    message: str,
    file_abs: Path,
    display: str,
    error_line: int,
) -> dict | None:
    if code != "VRFC 10-1280":
        return None
    match = _NON_REGISTER_RE.search(message or "")
    if not match:
        return None
    token = match.group(1)
    declaration = _wire_declaration(file_abs, token, error_line)
    title = f"把 {token} 的声明从 wire 改成 reg"
    if declaration:
        line, before, after = declaration
        steps = [
            f"打开 {display} 第 {line} 行。",
            f"把 `{before}` 改成 `{after}`。",
            "保存文件。",
            "回到 Keryx，重新运行 Check current project。",
        ]
        location = {
            "file": display,
            "file_path": str(file_abs),
            "line": line,
            "column": 0,
            "label": display,
        }
    else:
        steps = [
            "在报错文件中找到被赋值的信号声明。",
            "如果它由 always 块用 <= 赋值，把 wire 改成 reg；如果它应由 assign 或子模块驱动，则不要把它放进 always。",
            "保存文件后重新运行 Keryx 检查。",
        ]
        location = {
            "file": display,
            "file_path": str(file_abs),
            "line": error_line,
            "column": 0,
            "label": display,
        }
    return {
        "kind": "code_change",
        "title": title,
        "why": (
            "always 里的 <= 是过程赋值，左侧必须是 reg、integer、time 这类变量；"
            "wire 是连线，不能保存过程赋值的结果。"
        ),
        "steps": steps,
        "before": declaration[1] if declaration else "",
        "after": declaration[2] if declaration else "",
        "location": location,
        "verify": "重新运行后，两条 VRFC 10-1280 应消失；级联 VRFC 10-8530 通常也会一起消失。",
        "ignore": "如果该信号本来就应由 assign 或子模块输出驱动，则不要改声明，应该删除 always 中的这次赋值。",
        "confidence": "high" if declaration else "medium",
    }


def _root_summary(issue: dict) -> dict:
    return {
        "code": str(issue.get("code") or ""),
        "rule_id": str(issue.get("rule_id") or ""),
        "file": str(issue.get("file") or ""),
        "file_path": str(issue.get("file_path") or ""),
        "line": int(issue.get("line") or 0),
        "column": int(issue.get("column") or 0),
        "title": str(issue.get("title") or ""),
    }


def _cascade_fix(issue: dict, related: list[dict]) -> dict:
    roots = [_root_summary(item) for item in related]
    root_fix = next((item.get("fix") for item in related if item.get("fix")), None)
    root_codes = list(dict.fromkeys(item["code"] for item in roots if item.get("code")))
    root_label = "、".join(root_codes[:2]) or "前面的错误"
    issue_line = int(issue.get("line") or 0)
    if issue_line > 0:
        steps = [
            f"不要单独修改这条级联指向的第 {issue_line} 行；那通常是模块声明，不是根因。",
            f"请先处理前面的根因 {root_label}。",
        ]
    else:
        steps = [
            "这条级联没有具体源码行；它表示整个 elaboration 没有通过，不要单独修改顶层声明。",
            f"请先处理前面的根因 {root_label}。",
        ]
    if root_fix and root_fix.get("steps"):
        steps.append("按根因卡片的修改方法处理：" + str(root_fix.get("title") or "按提示修正") + "。")
    else:
        steps.append("打开前面的根因卡片，按它提供的文件、行号和修改建议处理。")
    steps.extend([
        "保存后重新运行 Keryx 检查。",
        "这条级联应自动消失；如果仍然存在，说明前面的根因还没有修完。",
    ])
    location = (
        dict(root_fix.get("location") or {})
        if root_fix and root_fix.get("location")
        else dict(roots[0]) if roots else {}
    )
    return {
        "kind": "cascade",
        "title": f"先修前面的根因 {root_label}，这条通常会一起消失",
        "why": "编译器在同一个模块里发现更早的错误后，会暂时跳过这个模块，因此才会出现“模块被忽略”的连带消息。",
        "steps": steps,
        "before": str(root_fix.get("before") or "") if root_fix else "",
        "after": str(root_fix.get("after") or "") if root_fix else "",
        "location": location,
        "related_roots": roots,
        "verify": "根因修复后，级联项会自动消失；不要通过修改 module 声明行来掩盖它。",
        "ignore": "不要忽略它背后的根因；这条级联本身不需要单独修复。",
        "confidence": "high" if root_fix else "medium",
    }


def parse_tool_output(
    text: str,
    *,
    project_root: Path | None = None,
    tool: str = "xvlog/xelab",
    evidence_file: str = "",
    phases: list[str] | None = None,
) -> list[dict]:
    """Return structured issues for real tool errors/warnings.

    Warnings are retained (they can carry useful duplicate-definition evidence)
    but never become blocking by themselves.
    """
    text = text or ""
    lines = text.splitlines()
    phase_rows = _phase_at(lines) if phases is None else phases
    issues: list[dict] = []
    prior_root_code = ""
    prior_by_location: dict[tuple[str, int], str] = {}
    for output_line, raw_line in enumerate(lines, start=1):
        match = _MESSAGE_RE.match(raw_line.strip())
        if not match:
            continue
        level, code, message = match.group(1), match.group(2), match.group(3).strip()
        phase = phase_rows[output_line - 1] if output_line - 1 < len(phase_rows) else "xvlog"
        location = None
        ref = _REF_RE.search(message)
        if ref:
            location = (
                ref.group(2),
                int(ref.group(3) or 0),
                int(ref.group(4) or 0),
            )
            message = message[: ref.start()].strip()
        else:
            quoted_ref = _XSIM_REF_RE.search(message)
            if quoted_ref:
                location = (quoted_ref.group(1), int(quoted_ref.group(2) or 0), 0)
                message = (message[: quoted_ref.start()] + message[quoted_ref.end():]).strip()
        file_abs = Path("")
        display = evidence_file or ""
        line = 0
        column = 0
        column_source = "tool" if location and location[2] else ""
        if location:
            raw_path, line, column = location
            try:
                file_abs = windows_to_local(raw_path).resolve()
                display = display_path(file_abs, project_root) if project_root else str(file_abs)
            except Exception:
                file_abs = Path(raw_path)
                display = raw_path
            if not column:
                detected, source = _column_from_token(message, file_abs, line)
                column, column_source = detected, source
        if not display:
            display = evidence_file
        blocking = level == "ERROR"
        location_key = (display, line) if location and line and display else None
        if code in _CASCADE_CODES and prior_root_code:
            cascade_of = prior_root_code
        elif blocking and location_key and location_key in prior_by_location:
            # Several compiler messages on the same source line can describe
            # one syntax problem.  Keep all raw evidence but avoid presenting
            # each follow-up message as an independent root cause.
            cascade_of = prior_by_location[location_key]
        else:
            cascade_of = ""
        if blocking and not cascade_of:
            prior_root_code = code
            if location_key:
                prior_by_location[location_key] = code
        known_code = code in _CODE_HINTS
        hint_title, hint_suggestion = _CODE_HINTS.get(
            code,
            (
                "未分类工具错误" if level == "ERROR" else "未分类编译器警告",
                "保留错误码和原始上下文；需要人工确认，Keryx 不会强行推断根因。",
            ),
        )
        if cascade_of:
            title = f"级联：{hint_title}"
        elif level == "WARNING":
            title = f"警告：{hint_title}"
        else:
            title = hint_title
        severity = "high" if level == "ERROR" else "medium" if level == "CRITICAL WARNING" else "low"
        evidence = [
            {
                "file": display,
                "file_path": str(file_abs) if location else "",
                "line": line,
                "text": raw_line.strip(),
                "output_line": output_line,
                "source": "tool-output",
            }
        ]
        issue = vivado_issue(
            file=display,
            line=line,
            column=column,
            severity=severity,
            category="tool",
            rule_id=f"vivado.tool.{code.replace(' ', '-').lower()}",
            title=title,
            message=message[:1200] or code,
            suggestion=hint_suggestion,
            evidence=evidence,
            scope="tool",
            confidence="high" if known_code else "low",
        )
        issue.update(
            {
                "code": code,
                "raw": raw_line.strip(),
                "phase": phase,
                "file_path": str(file_abs) if location else "",
                "column_source": column_source,
                "blocking": bool(blocking),
                "root": bool(blocking and not cascade_of),
                "cascade_of": cascade_of,
                "signature": issue_signature(code, phase, message),
                "next_steps": _next_steps(code, phase, blocking),
                "tool": tool,
                "evidence_file": evidence_file,
                "unclassified": not known_code,
            }
        )
        if code == "VRFC 10-1280" and location:
            fix = _wire_fix(
                code=code,
                message=message,
                file_abs=file_abs,
                display=display,
                error_line=line,
            )
            if fix:
                issue["fix"] = fix
        issues.append(issue)

    # Link cascade cards to their earlier roots.  Root cards come first after
    # sorting, but a cascade must still explain that its module-declaration
    # line is not the place to edit.
    all_roots = [item for item in issues if item.get("root")]
    for item in issues:
        if not item.get("cascade_of"):
            continue
        same_file = [
            root for root in all_roots
            if root.get("file_path") and item.get("file_path")
            and Path(str(root["file_path"])) == Path(str(item["file_path"]))
        ]
        related = same_file or all_roots
        if related:
            item["related_roots"] = [_root_summary(root) for root in related]
            item["fix"] = _cascade_fix(item, related)
    return issues


def simulator_version(text: str) -> str:
    match = _VERSION_RE.search(text or "")
    return match.group(1) if match else ""


_SIM_RUNTIME_RE = re.compile(r"^(Error|Fatal):\s*(.+)$")
_SIM_LOCATION_RE = re.compile(r"\bFile:\s*(.+?)\s+Line:\s*(\d+)")
_UVM_RUNTIME_RE = re.compile(r"^(UVM_ERROR|UVM_FATAL)\b(.*)$")
_UVM_LOCATION_RE = re.compile(r"^\s*([^\s(]+)\((\d+)\)")


def _runtime_accounting(settings) -> float:
    return float(getattr(settings, "vivado_simulation_timeout_seconds", 60.0))


def parse_simulator_runtime(
    text: str,
    *,
    project_root: Path | None = None,
    tool: str = "xvlog/xelab (simulation runtime)",
    evidence_file: str = "",
) -> list[dict]:
    """Parse xsim run-time reports without pretending they are compiler codes.

    xsim can exit 0 after ``$error`` and UVM errors.  The output therefore has
    to be inspected.  The resulting pseudo-codes are explicitly separated from
    the xvlog/xelab compiler layer.
    """
    lines = (text or "").splitlines()
    issues: list[dict] = []
    index = 0
    while index < len(lines):
        raw_line = lines[index]
        line = raw_line.strip()
        level = ""
        code = ""
        message = ""
        file_text = ""
        ref_line = 0
        raw = [raw_line]
        if line.startswith("UVM_ERROR") or line.startswith("UVM_FATAL"):
            match = _UVM_RUNTIME_RE.match(line)
            if not match:
                index += 1
                continue
            level = match.group(1)
            code = level
            message = match.group(2).strip()
            location = _UVM_LOCATION_RE.match(message)
            if location:
                file_text = location.group(1)
                ref_line = int(location.group(2))
        elif _SIM_RUNTIME_RE.match(line):
            match = _SIM_RUNTIME_RE.match(line)
            assert match
            level = match.group(1)
            message = match.group(2).strip()
            lower = message.lower()
            if "assert" in lower:
                code = "SIM.ASSERTION"
            elif level == "Fatal":
                code = "SIM.FATAL"
            else:
                code = "SIM.ERROR"
            for offset in range(1, 3):
                if index + offset >= len(lines):
                    break
                candidate = lines[index + offset].strip()
                located = _SIM_LOCATION_RE.search(candidate)
                if located:
                    file_text = located.group(1)
                    ref_line = int(located.group(2))
                    raw.append(lines[index + offset])
                    break
        else:
            index += 1
            continue
        if not code:
            index += 1
            continue
        file_abs = Path("")
        display = evidence_file
        if file_text:
            try:
                candidate = windows_to_local(file_text)
                if not candidate.is_absolute() and project_root is not None:
                    candidate = Path(project_root) / candidate
                file_abs = candidate.resolve()
                display = display_path(file_abs, project_root) if project_root else str(file_abs)
            except Exception:
                file_abs = Path(file_text)
                display = file_text
        title, suggestion = _CODE_HINTS.get(
            code,
            ("仿真运行期错误", "查看仿真输出和波形，定位第一条运行期错误。"),
        )
        issue = vivado_issue(
            file=display,
            line=ref_line,
            severity="high",
            category="simulation",
            rule_id=f"vivado.sim.{code.lower().replace('.', '-').replace('_', '-')}",
            title=title,
            message=message[:1200] or line,
            suggestion=suggestion,
            evidence=[
                {
                    "file": display,
                    "file_path": str(file_abs) if file_text else "",
                    "line": ref_line,
                    "text": "\n".join(raw).strip(),
                    "output_line": index + 1,
                    "source": "simulator-runtime",
                }
            ],
            scope="simulation-runtime",
            confidence="high",
        )
        issue.update(
            {
                "code": code,
                "raw": "\n".join(raw).strip(),
                "phase": "simulation",
                "file_path": str(file_abs) if file_text else "",
                "blocking": True,
                "root": True,
                "cascade_of": "",
                "signature": issue_signature(code, "simulation", message, "simulation-runtime"),
                "next_steps": [
                    "在仿真输出中定位第一条运行期错误，结合波形确认发生时间。",
                    "修正 Testbench 激励、断言条件或被测设计逻辑。",
                    "重新运行仿真，确认该错误消失且没有新的 $error/$fatal/UVM_ERROR/断言失败。",
                ],
                "tool": tool,
                "evidence_file": evidence_file,
                "runtime": True,
            }
        )
        issues.append(issue)
        index += 1
    return issues
