"""XDC pin, clock and constraint checks."""

from __future__ import annotations

import re
from pathlib import Path

from .common import display_path, vivado_issue


_DICT_PIN_RE = re.compile(
    r"set_property\s+-dict\s*\{(?P<body>[^}]*)\}[^\n]*?\[get_ports\s+(?:\{(?P<braced>[^}]+)\}|(?P<bare>[^\]\s]+))\]",
    re.I,
)
_SINGLE_PIN_RE = re.compile(
    r"set_property\s+(?P<key>PACKAGE_PIN|IOSTANDARD)\s+(?P<value>[^\s\]]+)[^\n]*?\[get_ports\s+(?:\{(?P<braced>[^}]+)\}|(?P<bare>[^\]\s]+))\]",
    re.I,
)
_CLOCK_RE = re.compile(
    r"create_clock\s+(?P<args>[^\n]*?)\[get_ports\s+(?:\{(?P<braced>[^}]+)\}|(?P<bare>[^\]\s]+))\]",
    re.I,
)
_FALSE_PATH_RE = re.compile(r"set_false_path\s+(?P<args>[^\n]+)", re.I)


def _port_base(name: str) -> str:
    value = name.strip().strip("{}")
    value = value.split("/", 1)[0]
    return re.sub(r"\[.*$", "", value).strip()


def _ports_from_target(target: str) -> list[str]:
    value = target.strip().strip("{}")
    return [item for item in re.split(r"\s+", value.strip()) if item]


def _extract_props(body: str) -> dict[str, str]:
    props: dict[str, str] = {}
    for match in re.finditer(r"(PACKAGE_PIN|IOSTANDARD)\s+([^\s}]+)", body, re.I):
        props[match.group(1).upper()] = match.group(2).strip('"')
    return props


def _parse_xdc(path: Path, content: str) -> dict:
    pins: list[dict] = []
    clocks: list[dict] = []
    false_paths: list[dict] = []
    for number, raw in enumerate(content.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        for match in _DICT_PIN_RE.finditer(line):
            target = match.group("braced") or match.group("bare") or ""
            props = _extract_props(match.group("body") or "")
            for port in _ports_from_target(target):
                pins.append(
                    {
                        "port": port,
                        "pin": props.get("PACKAGE_PIN", ""),
                        "iostandard": props.get("IOSTANDARD", ""),
                        "line": number,
                    }
                )
        for match in _SINGLE_PIN_RE.finditer(line):
            target = match.group("braced") or match.group("bare") or ""
            for port in _ports_from_target(target):
                pins.append(
                    {
                        "port": port,
                        "pin": match.group("value") if match.group("key").upper() == "PACKAGE_PIN" else "",
                        "iostandard": match.group("value") if match.group("key").upper() == "IOSTANDARD" else "",
                        "line": number,
                    }
                )
        for match in _CLOCK_RE.finditer(line):
            target = match.group("braced") or match.group("bare") or ""
            period_match = re.search(r"-period\s+([0-9.]+)", match.group("args") or "")
            name_match = re.search(r"-name\s+([^\s]+)", match.group("args") or "")
            for port in _ports_from_target(target):
                clocks.append(
                    {
                        "port": port,
                        "period": float(period_match.group(1)) if period_match else 0.0,
                        "name": name_match.group(1) if name_match else "",
                        "line": number,
                    }
                )
        if _FALSE_PATH_RE.search(line):
            false_paths.append({"line": number, "text": line})
    return {"pins": pins, "clocks": clocks, "false_paths": false_paths}


def analyze_xdc(
    project: dict,
    rtl: dict,
) -> tuple[dict, list[dict], dict]:
    root = Path(project["scan_root"])
    all_pins: list[dict] = []
    all_clocks: list[dict] = []
    all_false_paths: list[dict] = []
    issues: list[dict] = []

    for item in project.get("constraint_files", []):
        path = Path(item["path"])
        if not item.get("exists"):
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        parsed = _parse_xdc(path, content)
        all_pins.extend([{**pin, "file": str(path)} for pin in parsed["pins"]])
        all_clocks.extend([{**clock, "file": str(path)} for clock in parsed["clocks"]])
        all_false_paths.extend([{**item, "file": str(path)} for item in parsed["false_paths"]])

    top_module = next(
        (module for module in rtl.get("modules", []) if module["name"] == project.get("top_module")),
        None,
    )
    top_ports = {port["name"] for port in (top_module or {}).get("ports", [])}
    port_map: dict[str, list[dict]] = {}
    pin_map: dict[str, list[dict]] = {}
    for pin in all_pins:
        if pin["pin"]:
            port_map.setdefault(pin["port"], []).append(pin)
            pin_map.setdefault(pin["pin"], []).append(pin)

    for port, group in port_map.items():
        pins = {item["pin"] for item in group if item["pin"]}
        if len(pins) > 1:
            issues.append(
                vivado_issue(
                    file=display_path(Path(group[0]["file"]), root),
                    line=group[0]["line"],
                    severity="high",
                    category="xdc",
                    rule_id="vivado.xdc.port-pin-conflict",
                    title=f"端口 {port} 被分配到多个 PACKAGE_PIN",
                    message="同一端口/端口位被约束到了不同物理引脚，布局布线会出现冲突。",
                    suggestion="保留一个 PACKAGE_PIN，删除重复或错误的约束。",
                    related_files=[display_path(Path(group[0]["file"]), root)],
                    scope="xdc",
                )
            )
    for pin, group in pin_map.items():
        ports = {item["port"] for item in group}
        if len(ports) > 1:
            issues.append(
                vivado_issue(
                    file=display_path(Path(group[0]["file"]), root),
                    line=group[0]["line"],
                    severity="high",
                    category="xdc",
                    rule_id="vivado.xdc.pin-conflict",
                    title=f"同一个 PACKAGE_PIN {pin} 被多个端口占用",
                    message="多个顶层端口/端口位被绑定到同一个物理引脚。",
                    suggestion="检查约束文件，确保一个物理引脚只对应一个端口。",
                    related_files=[display_path(Path(item["file"]), root) for item in group],
                    scope="xdc",
                )
            )
    by_port_base: dict[str, set[str]] = {}
    for pin in all_pins:
        if pin.get("iostandard"):
            by_port_base.setdefault(_port_base(pin["port"]), set()).add(pin["iostandard"])
    for base, standards in by_port_base.items():
        if len(standards) > 1:
            first = next(
                item for item in all_pins if _port_base(item["port"]) == base
            )
            issues.append(
                vivado_issue(
                    file=display_path(Path(first["file"]), root),
                    line=first["line"],
                    severity="medium",
                    category="xdc",
                    rule_id="vivado.xdc.iostandard-conflict",
                    title=f"端口组 {base} 使用了多个 IOSTANDARD",
                    message=f"同一端口组出现了 {', '.join(sorted(standards))}。",
                    suggestion="同一 bank/接口通常应使用一致的 IOSTANDARD。",
                    related_files=[display_path(Path(item["file"]), root) for item in all_pins if _port_base(item["port"]) == base],
                    scope="xdc",
                )
            )
    if top_ports:
        for port in sorted(top_ports):
            if not any(_port_base(pin["port"]) == port for pin in all_pins):
                line = (top_module or {}).get("line", 0)
                issues.append(
                    vivado_issue(
                        file=display_path(Path(project["xpr_path"]), root),
                        line=line,
                        severity="low",
                        category="xdc",
                        rule_id="vivado.xdc.unconstrained-top-port",
                        title=f"顶层端口 {port} 没有 PACKAGE_PIN 约束",
                        message="该顶层端口未在 XDC 中找到 PACKAGE_PIN 绑定，综合/实现可能产生引脚约束错误。",
                        suggestion="确认该端口是否需要连接物理引脚；不需要的端口应在设计中说明。",
                        related_files=[display_path(Path(item["path"]), root) for item in project.get("constraint_files", []) if item.get("exists")],
                        scope="xdc",
                    )
                )
        for pin in all_pins:
            base = _port_base(pin["port"])
            if base and base not in top_ports:
                issues.append(
                    vivado_issue(
                        file=display_path(Path(pin["file"]), root),
                        line=pin["line"],
                        severity="medium",
                        category="xdc",
                        rule_id="vivado.xdc.unknown-port",
                        title=f"约束引用了顶层不存在的端口 {pin['port']}",
                        message="XDC 中的 get_ports 名称与当前顶层模块端口不一致。",
                        suggestion="核对 get_ports 名称和顶层模块端口。",
                        related_files=[display_path(Path(pin["file"]), root)],
                        scope="xdc",
                    )
                )

    if top_ports:
        for clock in all_clocks:
            target = _port_base(clock["port"])
            if target and target not in top_ports:
                issues.append(
                    vivado_issue(
                        file=display_path(Path(clock["file"]), root),
                        line=clock["line"],
                        severity="high",
                        category="xdc",
                        rule_id="vivado.xdc.clock-target-missing",
                        title=f"create_clock 目标 {clock['port']} 不在顶层端口中",
                        message="时钟约束指向了不存在的顶层端口。",
                        suggestion="确认时钟端口名称和 create_clock 目标。",
                        related_files=[display_path(Path(clock["file"]), root)],
                        scope="xdc",
                    )
                )
        clock_ports = {_port_base(item["port"]) for item in all_clocks}
        for port in sorted(top_ports):
            if re.search(r"(?:clk|clock)", port, re.I) and port not in clock_ports:
                issues.append(
                    vivado_issue(
                        file=display_path(Path(project["xpr_path"]), root),
                        line=(top_module or {}).get("line", 0),
                        severity="medium",
                        category="xdc",
                        rule_id="vivado.xdc.missing-clock",
                        title=f"时钟端口 {port} 没有 create_clock 约束",
                        message="顶层存在时钟类输入，但 XDC 中没有对应的 create_clock。",
                        suggestion="添加正确的 create_clock，并确认生成的时钟约束。",
                        related_files=[display_path(Path(item["path"]), root) for item in project.get("constraint_files", []) if item.get("exists")],
                        scope="xdc",
                    )
                )
    if not project.get("constraint_files"):
        issues.append(
            vivado_issue(
                file=display_path(Path(project["xpr_path"]), root),
                severity="medium",
                category="xdc",
                rule_id="vivado.xdc.no-constraints",
                title="工程没有 XDC 约束文件",
                message="没有约束文件时，顶层引脚、时钟和时序检查都无法被正确绑定。",
                suggestion="在 constrs_1 文件集中加入 XDC。",
                scope="xdc",
            )
        )

    return (
        {
            "pins": all_pins[:200],
            "clocks": all_clocks,
            "false_paths": all_false_paths,
            "top_ports": sorted(top_ports),
            "port_pin_map": {key: [item["pin"] for item in value] for key, value in port_map.items()},
            "pin_port_map": {key: [item["port"] for item in value] for key, value in pin_map.items()},
        },
        issues,
        {
            "pin_count": len(all_pins),
            "clock_count": len(all_clocks),
            "false_path_count": len(all_false_paths),
            "constraint_issues": len(issues),
            "top_port_count": len(top_ports),
        },
    )
