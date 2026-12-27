"""Tree-sitter based Verilog/SystemVerilog indexing.

The project still keeps a small regex fallback for environments where the
native grammar is unavailable. The tree-sitter path is used for module,
parameter, port, signal and instance extraction; the fallback stays
conservative and is documented as such.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

try:  # Optional at import time; the compiler/toolchain remains usable.
    from tree_sitter import Language, Parser

    import tree_sitter_verilog

    _LANGUAGE = Language(tree_sitter_verilog.language())
except Exception:  # pragma: no cover - exercised when native wheels are absent
    _LANGUAGE = None


@dataclass
class TsModule:
    name: str
    file: Path
    line: int
    end_line: int
    ports: list[dict] = field(default_factory=list)
    parameters: list[dict] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)
    instances: list[dict] = field(default_factory=list)
    parse_errors: bool = False


def available() -> bool:
    return _LANGUAGE is not None


def _parser() -> Parser:
    if _LANGUAGE is None:
        raise RuntimeError("tree-sitter Verilog grammar is unavailable")
    return Parser(_LANGUAGE)


def _text(node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _descendants(node, types: set[str]):
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in types:
            yield current
        children = current.children
        for child in reversed(children):
            stack.append(child)


def _first(node, types: set[str]):
    return next(_descendants(node, types), None)


def _first_text(node, types: set[str], source: bytes, fallback: str = "") -> str:
    found = _first(node, types)
    return _text(found, source).strip() if found is not None else fallback


def _direction(node, source: bytes) -> str:
    text = _first_text(node, {"port_direction", "input", "output", "inout"}, source).lower()
    for name in ("inout", "output", "input"):
        if name in text:
            return name
    return "input"


def _packed_width(node, source: bytes) -> str:
    return _first_text(node, {"packed_dimension"}, source)


def _port_name(node, source: bytes) -> str:
    return _first_text(node, {"port_identifier"}, source)


def _extract_ports(node, header, source: bytes) -> list[dict]:
    ansi = list(_descendants(header, {"ansi_port_declaration", "interface_port_declaration"})) if header is not None else []
    if ansi:
        ports: list[dict] = []
        for port in ansi:
            name = _port_name(port, source)
            if not name:
                continue
            ports.append(
                {
                    "name": name,
                    "direction": _direction(port, source),
                    "width": _packed_width(port, source),
                    "type": _first_text(port, {"data_type"}, source),
                    "line": port.start_point[0] + 1,
                }
            )
        return ports

    # Non-ANSI: header gives the order, body port_declaration gives direction.
    order: list[str] = []
    if header is not None:
        for port in _descendants(header, {"port"}):
            ref = _first(port, {"port_reference"})
            if ref is not None:
                name = _first_text(ref, {"simple_identifier", "port_identifier"}, source)
                if name and name not in order:
                    order.append(name)
    declared: dict[str, dict] = {}
    for declaration in _descendants(node, {"port_declaration"}):
        direction = _direction(declaration, source)
        names = [
            _text(identifier, source).strip()
            for identifier in _descendants(declaration, {"port_identifier"})
        ]
        names = [item for item in names if item]
        for name in names:
            declared.setdefault(name, {
                "name": name,
                "direction": direction,
                "width": _packed_width(declaration, source),
                "type": _first_text(declaration, {"data_type"}, source),
                "line": declaration.start_point[0] + 1,
            })
    ports = []
    for name in order:
        if name in declared:
            ports.append(declared[name])
        else:
            ports.append({"name": name, "direction": "input", "width": "", "type": "", "line": 0})
    for name, port in declared.items():
        if name not in order:
            ports.append(port)
    return ports


def _extract_parameters(node, source: bytes) -> list[dict]:
    parameters: list[dict] = []
    seen: set[str] = set()
    for assignment in _descendants(node, {"param_assignment"}):
        name = _first_text(assignment, {"parameter_identifier"}, source)
        if not name or name in seen:
            continue
        seen.add(name)
        text = _text(assignment, source).strip()
        default = text.split("=", 1)[1].strip() if "=" in text else ""
        parameters.append(
            {
                "name": name,
                "default": default,
                "line": assignment.start_point[0] + 1,
            }
        )
    return parameters


def _extract_signals(node, source: bytes) -> list[dict]:
    signals: list[dict] = []
    seen: set[tuple[str, int]] = set()
    for declaration in _descendants(node, {"data_declaration", "net_declaration"}):
        kind = "net" if declaration.type == "net_declaration" else "signal"
        type_text = _first_text(declaration, {"data_type", "net_type", "data_type_or_implicit1"}, source)
        width = _packed_width(declaration, source)
        names = []
        for assignment in _descendants(
            declaration, {"variable_decl_assignment", "net_decl_assignment"}
        ):
            name = _first_text(assignment, {"simple_identifier"}, source)
            if name:
                names.append((name, assignment.start_point[0] + 1))
        for name, line in names:
            key = (name, line)
            if key in seen:
                continue
            seen.add(key)
            signals.append(
                {
                    "name": name,
                    "kind": kind,
                    "type": type_text,
                    "width": width,
                    "line": line,
                }
            )
    return signals


def _extract_instances(node, source: bytes) -> list[dict]:
    instances: list[dict] = []
    for instantiation in _descendants(node, {"module_instantiation"}):
        target = next(
            (child for child in instantiation.children if child.type == "simple_identifier"),
            None,
        )
        if target is None:
            continue
        target_name = _text(target, source).strip()
        parameter_names = [
            _first_text(item, {"parameter_identifier"}, source)
            for item in _descendants(instantiation, {"named_parameter_assignment"})
        ]
        parameter_details = []
        for item in _descendants(instantiation, {"named_parameter_assignment"}):
            parameter_name = _first_text(item, {"parameter_identifier"}, source)
            if not parameter_name:
                continue
            expression = _first(item, {"expression"})
            parameter_details.append(
                {
                    "name": parameter_name,
                    "value": _text(expression, source).strip() if expression is not None else "",
                    "line": item.start_point[0] + 1,
                }
            )
        for declaration in _descendants(instantiation, {"hierarchical_instance"}):
            name = _first_text(
                next(_descendants(declaration, {"name_of_instance"}), declaration),
                {"simple_identifier"},
                source,
            )
            if not name:
                continue
            named = []
            for port in _descendants(declaration, {"named_port_connection"}):
                port_name = _first_text(port, {"port_identifier"}, source)
                if not port_name:
                    continue
                expression = _first(port, {"expression"})
                named.append(
                    {
                        "name": port_name,
                        "expression": _text(expression, source).strip() if expression is not None else "",
                        "line": port.start_point[0] + 1,
                    }
                )
            ordered = []
            for connection in _descendants(
                declaration, {"ordered_port_connection", "empty_port_connection"}
            ):
                expression = _first(connection, {"expression"})
                ordered.append(
                    _text(expression, source).strip()
                    if expression is not None
                    else ""
                )
            positional = sum(
                1
                for _ in _descendants(
                    declaration, {"ordered_port_connection", "empty_port_connection"}
                )
            )
            instances.append(
                {
                    "target": target_name,
                    "name": name,
                    "named_ports": named,
                    "positional_connections": ordered,
                    "positional_count": positional,
                    "parameter_overrides": [item for item in parameter_names if item],
                    "parameter_values": parameter_details,
                    "line": declaration.start_point[0] + 1,
                }
            )
    return instances


def parse_modules(path: Path, content: str) -> list[TsModule]:
    """Return modules with a stable, JSON-friendly shape, or [] on parse errors."""
    if _LANGUAGE is None:
        return []
    source = content.encode("utf-8", errors="replace")
    tree = _parser().parse(source)
    root = tree.root_node
    modules: list[TsModule] = []
    for node in _descendants(root, {"module_declaration"}):
        header = next(
            (child for child in node.children if child.type == "module_header"),
            None,
        )
        name = _first_text(header, {"simple_identifier"}, source) if header is not None else ""
        if not name:
            continue
        ansi_header = next(
            (child for child in node.children if child.type == "module_ansi_header"),
            None,
        )
        nonansi_header = next(
            (child for child in node.children if child.type == "module_nonansi_header"),
            None,
        )
        port_header = ansi_header if ansi_header is not None else nonansi_header
        modules.append(
            TsModule(
                name=name,
                file=path,
                line=node.start_point[0] + 1,
                end_line=node.end_point[0] + 1,
                ports=_extract_ports(node, port_header, source),
                parameters=_extract_parameters(node, source),
                signals=_extract_signals(node, source),
                instances=_extract_instances(node, source),
                parse_errors=bool(root.has_error),
            )
        )
    return modules


def parse_drivers(path: Path, content: str) -> list[dict]:
    """Extract procedural and continuous drivers for conservative multi-driver checks.

    The result is intentionally structural: it records the module, driver block,
    raw lvalue and line.  Whether two bit-slices actually overlap is decided by
    the caller, which keeps this helper independent from diagnostic wording.
    """
    if _LANGUAGE is None:
        return []
    source = content.encode("utf-8", errors="replace")
    tree = _parser().parse(source)
    root = tree.root_node
    drivers: list[dict] = []
    for module in _descendants(root, {"module_declaration"}):
        header = next(
            (child for child in module.children if child.type == "module_header"),
            None,
        )
        module_name = _first_text(header, {"simple_identifier"}, source) if header is not None else ""
        if not module_name:
            continue
        for always in _descendants(
            module,
            {
                "always_construct",
                "always_ff_construct",
                "always_comb_construct",
                "always_latch_construct",
            },
        ):
            block_id = f"always:{always.start_point[0] + 1}"
            for assignment in _descendants(
                always, {"blocking_assignment", "nonblocking_assignment"}
            ):
                lvalue_node = _first(
                    assignment,
                    {"variable_lvalue", "net_lvalue", "operator_assignment"},
                )
                if lvalue_node is None:
                    continue
                if lvalue_node.type == "operator_assignment":
                    lvalue_node = _first(
                        lvalue_node, {"variable_lvalue", "net_lvalue"}
                    )
                lvalue = _text(lvalue_node, source).strip() if lvalue_node is not None else ""
                if lvalue:
                    drivers.append(
                        {
                            "module": module_name,
                            "kind": "always",
                            "block": block_id,
                            "lvalue": lvalue,
                            "line": assignment.start_point[0] + 1,
                            "text": _text(assignment, source).strip(),
                        }
                    )
        for continuous in _descendants(module, {"continuous_assign"}):
            for assignment in _descendants(continuous, {"net_assignment"}):
                lvalue_node = _first(assignment, {"net_lvalue"})
                lvalue = _text(lvalue_node, source).strip() if lvalue_node is not None else ""
                if not lvalue:
                    continue
                drivers.append(
                    {
                        "module": module_name,
                        "kind": "assign",
                        "block": f"assign:{assignment.start_point[0] + 1}",
                        "lvalue": lvalue,
                        "line": assignment.start_point[0] + 1,
                        "text": _text(assignment, source).strip(),
                    }
                )
    return drivers
