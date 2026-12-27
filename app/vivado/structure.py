"""Verified project structure and deterministic data-path model.

Structure is only exposed when the real xvlog/xelab run passed for a verified
Vivado version.  Blocking diagnostics (or an unverified toolchain) remove the
structure result entirely; callers must show the error flow instead.
"""

from __future__ import annotations

import re

from .version import version_info


def _issue_summary(issue: dict) -> dict:
    return {
        "rule_id": str(issue.get("rule_id") or ""),
        "code": str(issue.get("code") or ""),
        "severity": str(issue.get("severity") or ""),
        "title": str(issue.get("title") or ""),
        "message": str(issue.get("message") or "")[:600],
        "file": str(issue.get("file") or ""),
        "file_path": str(issue.get("file_path") or ""),
        "line": int(issue.get("line") or 0),
        "column": int(issue.get("column") or 0),
        "blocking": bool(issue.get("blocking")),
    }


def _signal_expression(value: str) -> str:
    """Return a simple signal name, or an empty string for non-trivial expressions."""
    expression = str(value or "").strip()
    match = re.fullmatch(r"([A-Za-z_]\w*)", expression)
    return match.group(1) if match else ""


def _partial_signal_expression(value: str) -> str:
    expression = str(value or "").strip()
    match = re.fullmatch(r"([A-Za-z_]\w*)\s*\[[^\]]+\]", expression)
    return match.group(1) if match else ""


def _direction_for_instance(target_module: dict | None, port_name: str) -> tuple[str, str]:
    if not target_module:
        return "unknown", ""
    for port in target_module.get("ports", []):
        if str(port.get("name") or "") != port_name:
            continue
        direction = str(port.get("direction") or "input")
        return {
            "input": "sink",
            "output": "source",
            "inout": "both",
        }.get(direction, "unknown"), str(port.get("width") or "")
    return "unknown", ""


def _direction_for_parent_port(direction: str) -> str:
    return {"input": "source", "output": "sink", "inout": "both"}.get(str(direction or ""), "unknown")


def build_data_path(modules: list[dict], top: str = "") -> dict:
    """Build a deterministic instance/port connectivity view.

    Only simple signal identifiers become edges.  Complex expressions,
    positional connections that cannot be mapped, bit-selects and unresolved
    target modules are listed under ``uncertain`` instead of being invented.
    """
    by_name = {str(module.get("name") or ""): module for module in modules}
    nodes: list[dict] = []
    edges: list[dict] = []
    edge_keys: set[tuple[str, str, str]] = set()
    uncertain: list[dict] = []
    groups: list[dict] = []
    parent_rows = sorted(
        modules,
        key=lambda module: (
            bool(top) and str(module.get("name") or "") != top,
            str(module.get("name") or ""),
        ),
    )
    for module in parent_rows:
        parent_name = str(module.get("name") or "")
        parent_file = str(module.get("file") or "")
        parent_line = int(module.get("line") or 0)
        group_id = f"group:{parent_name}"
        group_node_ids: list[str] = []
        endpoints_by_signal: dict[str, list[dict]] = {}
        parent_ports = {str(port.get("name") or ""): port for port in module.get("ports", [])}
        # Parent boundary endpoints are added lazily when an instance uses the
        # same signal name.  This keeps the diagram focused on real paths.
        for instance in module.get("instances", []):
            instance_name = str(instance.get("name") or "")
            target_name = str(instance.get("target") or "")
            target_module = by_name.get(target_name)
            node_id = f"inst:{parent_name}:{instance_name}"
            node_file = str(target_module.get("file") if target_module else parent_file)
            node_line = int(
                (target_module or {}).get("line")
                if target_module
                else instance.get("line") or parent_line
            )
            nodes.append(
                {
                    "id": node_id,
                    "kind": "instance",
                    "label": f"{instance_name} ({target_name})",
                    "name": instance_name,
                    "module": target_name,
                    "parent": parent_name,
                    "file": node_file,
                    "file_path": str((target_module or {}).get("file_path") or module.get("file_path") or ""),
                    "line": node_line,
                    "instance_line": int(instance.get("line") or 0),
                    "group": group_id,
                }
            )
            group_node_ids.append(node_id)
            port_rows = list(instance.get("named_ports") or [])
            # Positional connections can be mapped deterministically only when
            # the target module port order is known.
            if not port_rows and target_module:
                for index, expression in enumerate(instance.get("positional_connections") or []):
                    if index >= len(target_module.get("ports", [])):
                        break
                    port_rows.append(
                        {
                            "name": target_module["ports"][index].get("name", ""),
                            "expression": expression,
                            "line": instance.get("line", 0),
                            "positional": True,
                        }
                    )
            for port in port_rows:
                port_name = str(port.get("name") or "")
                expression = str(port.get("expression") or "")
                signal = _signal_expression(expression)
                if not signal:
                    if expression.strip():
                        uncertain.append(
                            {
                                "parent": parent_name,
                                "instance": instance_name,
                                "target": target_name,
                                "port": port_name,
                                "expression": expression,
                                "reason": "复杂表达式未推断连接",
                                "line": int(port.get("line") or instance.get("line") or 0),
                            }
                        )
                    continue
                direction, port_width = _direction_for_instance(target_module, port_name)
                endpoints_by_signal.setdefault(signal, []).append(
                    {
                        "id": node_id,
                        "kind": "instance",
                        "port": port_name,
                        "direction": direction,
                        "width": port_width,
                        "target": target_name,
                        "instance": instance_name,
                        "line": int(port.get("line") or instance.get("line") or 0),
                    }
                )
        # Add parent ports that share a simple signal name with an instance
        # connection.  An input port is a source for internal logic; an output
        # port is a sink.
        for signal, endpoints in endpoints_by_signal.items():
            parent_port = parent_ports.get(signal)
            if not parent_port:
                continue
            port_id = f"port:{parent_name}:{signal}"
            if not any(node["id"] == port_id for node in nodes):
                nodes.append(
                    {
                        "id": port_id,
                        "kind": "port",
                        "label": f"{signal} ({parent_port.get('direction', 'input')})",
                        "name": signal,
                        "module": parent_name,
                        "parent": parent_name,
                        "direction": str(parent_port.get("direction") or "input"),
                        "file": parent_file,
                        "file_path": str(module.get("file_path") or ""),
                        "line": parent_line,
                        "port_line": int(parent_port.get("line") or 0),
                        "group": group_id,
                    }
                )
            group_node_ids.append(port_id)
            endpoints.append(
                {
                    "id": port_id,
                    "kind": "port",
                    "port": signal,
                    "direction": _direction_for_parent_port(parent_port.get("direction", "input")),
                    "width": str(parent_port.get("width") or ""),
                    "target": parent_name,
                    "instance": signal,
                    "line": int(parent_port.get("line") or parent_line),
                }
            )
        for signal, endpoints in endpoints_by_signal.items():
            if not endpoints:
                continue
            sources = [item for item in endpoints if item["direction"] in {"source", "both"}]
            sinks = [item for item in endpoints if item["direction"] in {"sink", "both"}]
            if not sources or not sinks:
                uncertain.append(
                    {
                        "parent": parent_name,
                        "signal": signal,
                        "endpoints": [
                            {
                                "id": item["id"],
                                "port": item["port"],
                                "direction": item["direction"],
                            }
                            for item in endpoints
                        ],
                        "reason": "端口方向不完整，无法确定数据流方向",
                    }
                )
                continue
            for source in sources:
                for sink in sinks:
                    if (source["id"] == sink["id"] and source["port"] == sink["port"]):
                        continue
                    key = (source["id"], sink["id"], signal)
                    if key in edge_keys:
                        continue
                    edge_keys.add(key)
                    edges.append(
                        {
                            "id": f"edge:{len(edges) + 1}",
                            "source": source["id"],
                            "target": sink["id"],
                            "signal": signal,
                            "parent": parent_name,
                            "source_port": source["port"],
                            "target_port": sink["port"],
                            "direction": "source-to-sink",
                            "confidence": "deterministic",
                            "label": f"{signal}",
                        }
                    )
        if module.get("instances"):
            groups.append(
                {
                    "id": group_id,
                    "module": parent_name,
                    "file": parent_file,
                    "file_path": str(module.get("file_path") or ""),
                    "line": parent_line,
                    "node_ids": list(dict.fromkeys(group_node_ids)),
                    "instance_count": len(module.get("instances") or []),
                }
            )
    # Any edge endpoints must exist as nodes.  Keep this invariant explicit so
    # a malformed parser result cannot produce dangling draw.io references.
    node_ids = {str(node.get("id") or "") for node in nodes}
    edges = [edge for edge in edges if edge["source"] in node_ids and edge["target"] in node_ids]
    return {
        "method": "同名简单信号连接；只连接确定的方向（source→sink），复杂表达式不推断。",
        "verified": True,
        "nodes": nodes,
        "edges": edges,
        "groups": groups,
        "uncertain": uncertain[:100],
        "node_count": len(nodes),
        "edge_count": len(edges),
        "uncertain_count": len(uncertain),
    }


def build_structure(
    *,
    project: dict,
    rtl_graph: dict,
    issues: list[dict],
    tool: dict,
    version: dict | None = None,
) -> dict:
    version = version or version_info(
        str(project.get("vivado_version") or ""),
        str(tool.get("vivado_version", {}).get("installed_version") or ""),
    )
    blockers = [item for item in issues if item.get("blocking")]
    blocking_summaries = [_issue_summary(item) for item in blockers[:30]]
    tool_status = str(tool.get("status") or "not_run")
    gating = {
        "tool_status": tool_status,
        "tool_exit_code": tool.get("exit_code"),
        "xelab_ran": bool(tool.get("xelab_ran")),
        "xvlog_ran": bool(tool.get("xvlog_ran")),
        "vivado_version": version,
    }
    if tool_status == "failed":
        return {
            "available": False,
            "verified": False,
            "status": "blocked",
            "gate": "blocked",
            "reason": "真实 xvlog/xelab 未通过；结构结果已隐藏，必须先修复错误。",
            "blocking_issue_count": len(blockers),
            "blocking_issues": blocking_summaries,
            "warnings": [],
            "modules": [],
            "module_graph": {},
            "data_path": {},
            "gating": gating,
        }
    if tool_status != "passed":
        return {
            "available": False,
            "verified": False,
            "status": "unverified",
            "gate": "unverified",
            "reason": (
                "没有完成真实 xvlog/xelab 验证，结构未验证；"
                "请勾选真实工具检查并确保 xvlog + xelab 实际执行。"
            ),
            "blocking_issue_count": len(blockers),
            "blocking_issues": blocking_summaries,
            "warnings": [],
            "modules": [],
            "module_graph": {},
            "data_path": {},
            "gating": gating,
        }
    if not tool.get("xelab_ran"):
        return {
            "available": False,
            "verified": False,
            "status": "unverified",
            "gate": "unverified",
            "reason": "xvlog 有输出，但没有发现 xelab 实际执行的证据，结构未验证。",
            "blocking_issue_count": len(blockers),
            "blocking_issues": blocking_summaries,
            "warnings": [],
            "modules": [],
            "module_graph": {},
            "data_path": {},
            "gating": gating,
        }
    if not version.get("verified"):
        return {
            "available": False,
            "verified": False,
            "status": "unverified",
            "gate": "unverified",
            "reason": (
                str(version.get("message") or "Vivado 版本未验证。")
                + " 为避免把未验证版本的结果当成已验证结构，结构已隐藏。"
            ),
            "blocking_issue_count": len(blockers),
            "blocking_issues": blocking_summaries,
            "warnings": [],
            "modules": [],
            "module_graph": {},
            "data_path": {},
            "gating": gating,
        }
    if blockers:
        return {
            "available": False,
            "verified": False,
            "status": "blocked",
            "gate": "blocked",
            "reason": (
                f"真实工具已运行，但仍有 {len(blockers)} 个阻塞性错误；"
                "结构结果已隐藏，请先修复错误。"
            ),
            "blocking_issue_count": len(blockers),
            "blocking_issues": blocking_summaries,
            "warnings": [],
            "modules": [],
            "module_graph": {},
            "data_path": {},
            "gating": gating,
        }
    warnings = [
        _issue_summary(item)
        for item in issues
        if not item.get("blocking")
        and item.get("scope") in {"rtl", "tool", "project"}
        and item.get("severity") in {"critical", "high", "medium", "low", "info"}
    ][:30]
    modules = list(rtl_graph.get("modules") or [])
    graph = dict(rtl_graph.get("module_graph") or {})
    return {
        "available": True,
        "verified": True,
        "status": "verified",
        "gate": "passed",
        "reason": "真实 xvlog/xelab 已通过，且未发现阻塞性错误。",
        "blocking_issue_count": 0,
        "blocking_issues": [],
        "warnings": warnings,
        "modules": modules,
        "module_graph": graph,
        "data_path": build_data_path(modules, top=str(project.get("top_module") or "")),
        "gating": gating,
    }
