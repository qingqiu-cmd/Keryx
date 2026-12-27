"""Bounded project context retrieval for AI prompts.

This is a small, inspectable RAG layer for the Vivado vertical. It retrieves
relevant modules, ports, XDC constraints, diagnostics and log evidence, then
fits them into a character budget. It does not send the whole repository to a
model.
"""

from __future__ import annotations

import re

from pathlib import Path

from ..knowledge import format_knowledge, retrieve_knowledge
from .common import resolve_xpr_path
from .project import find_project_log, parse_xpr


def _terms(text: str) -> list[str]:
    lowered = (text or "").lower()
    terms = set(re.findall(r"[a-z0-9_+#]{2,}", lowered))
    chinese = re.findall(r"[\u4e00-\u9fff]", lowered)
    terms.update(
        chinese[index] + chinese[index + 1]
        for index in range(len(chinese) - 1)
    )
    return sorted(terms)


def _module_haystack(module: dict) -> str:
    parts = [
        str(module.get("name", "")),
        str(module.get("file", "")),
        " ".join(str(p.get("name", "")) for p in module.get("ports", [])),
        " ".join(str(p.get("name", "")) for p in module.get("parameters", [])),
        " ".join(str(s.get("name", "")) for s in module.get("signals", [])),
        " ".join(str(i.get("target", "")) + " " + str(i.get("name", "")) for i in module.get("instances", [])),
    ]
    return " ".join(parts).lower()


def _module_score(module: dict, terms: list[str], query: str) -> float:
    haystack = _module_haystack(module)
    score = sum(3.0 for term in terms if term in haystack)
    name = str(module.get("name", "")).lower()
    if name and name in (query or "").lower():
        score += 8.0
    return score


def _snippet_module(module: dict) -> str:
    lines = [
        f"- 模块 {module.get('name', '')}  ({module.get('file', '')}:{module.get('line', 0)})"
    ]
    ports = module.get("ports", [])
    if ports:
        rendered = []
        for port in ports[:14]:
            width = f" {port.get('width')}" if port.get("width") else ""
            rendered.append(f"{port.get('name')}:{port.get('direction', 'input')}{width}")
        suffix = f"；其余 {len(ports) - 14} 个" if len(ports) > 14 else ""
        lines.append("  端口: " + ", ".join(rendered) + suffix)
    parameters = module.get("parameters", [])
    if parameters:
        rendered = [
            f"{p.get('name')}={p.get('default', '')}".rstrip("=")
            for p in parameters[:10]
        ]
        suffix = f"；其余 {len(parameters) - 10} 个" if len(parameters) > 10 else ""
        lines.append("  参数: " + ", ".join(rendered) + suffix)
    signals = module.get("signals", [])
    if signals:
        rendered = [f"{s.get('name')}({s.get('kind', 'signal')})" for s in signals[:18]]
        suffix = f"；其余 {len(signals) - 18} 个" if len(signals) > 18 else ""
        lines.append("  信号: " + ", ".join(rendered) + suffix)
    instances = module.get("instances", [])
    if instances:
        rendered = [f"{i.get('target')} {i.get('name')}" for i in instances[:10]]
        suffix = f"；其余 {len(instances) - 10} 个" if len(instances) > 10 else ""
        lines.append("  实例: " + ", ".join(rendered) + suffix)
    return "\n".join(lines)


def _fit(parts: list[str], max_chars: int) -> tuple[str, bool]:
    text = "\n".join(part for part in parts if part).strip()
    if len(text) <= max_chars:
        return text, False
    cut = text[: max(0, max_chars - 2)]
    newline = cut.rfind("\n")
    if newline > max_chars * 0.6:
        cut = cut[:newline]
    return cut.rstrip() + "\n…", True


def build_context_lexical(report: dict, query: str, max_chars: int = 6000) -> dict:
    """Select a small, relevant set of project evidence for an AI prompt."""
    max_chars = max(500, min(int(max_chars or 6000), 20000))
    terms = _terms(query)
    modules = list(
        report.get("modules")
        or (report.get("project_index") or {}).get("modules")
        or []
    )
    top = str(report.get("top_module") or "")

    ranked = sorted(
        modules,
        key=lambda module: (
            -_module_score(module, terms, query),
            str(module.get("name", "")),
        ),
    )
    top_module = next((module for module in modules if module.get("name") == top), None)
    if query and terms:
        selected = [
            module
            for module in ranked
            if _module_score(module, terms, query) > 0
        ][:4]
        if not selected and top_module is not None:
            selected = [top_module]
    else:
        selected = ranked[:4]
        if top_module is not None and all(module.get("name") != top for module in selected):
            selected.insert(0, top_module)
    if not selected:
        selected = ranked[:4]

    parts: list[str] = []
    project = report.get("project") or {}
    parts.append("# Vivado 项目上下文")
    parts.append(
        f"工程: {project.get('name', '')}；顶层: {top or '未配置'}；"
        f"器件: {project.get('part', '') or '未知'}；查询: {query or '（未提供）'}"
    )
    if selected:
        parts.append("\n## 相关模块")
        parts.extend(_snippet_module(module) for module in selected)

    selected_ports = {
        str(port.get("name", ""))
        for module in selected
        for port in module.get("ports", [])
    }
    xdc = report.get("xdc") or {}
    pins = [
        pin for pin in (xdc.get("pins") or [])
        if not selected_ports or pin.get("port") in selected_ports
    ]
    if pins:
        rendered = [
            f"{pin.get('port')} -> {pin.get('pin')}"
            + (f" ({pin.get('iostandard')})" if pin.get("iostandard") else "")
            for pin in pins[:18]
        ]
        parts.append("\n## 引脚约束\n" + "；".join(rendered))
    clocks = xdc.get("clocks") or []
    if clocks:
        rendered = [
            f"{clock.get('port')} -> {clock.get('name') or 'clock'} "
            f"{clock.get('period') or '?'}ns"
            for clock in clocks[:10]
        ]
        parts.append("\n## 时钟约束\n" + "；".join(rendered))
    false_paths = xdc.get("false_paths") or []
    if false_paths:
        parts.append(
            "\n## false_path 约束\n"
            + "\n".join(f"- {item.get('text', '')}" for item in false_paths[:6])
        )

    logs = report.get("logs") or {}
    roots = logs.get("root_causes") or []
    if roots:
        lines = []
        for item in roots[:3]:
            plain = item.get("plain") or {}
            lines.append(
                f"- {plain.get('title') or item.get('code') or '根因'} "
                f"×{item.get('count', 0)}：{item.get('title', '')}"
            )
            for evidence in (item.get("evidence") or [])[:2]:
                lines.append(f"  - {evidence.get('text', '')}")
        parts.append("\n## 日志证据\n" + "\n".join(lines))

    issues = sorted(
        report.get("issues") or [],
        key=lambda item: {
            "critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4
        }.get(item.get("severity", "info"), 5),
    )
    if issues:
        lines = []
        for item in issues[:6]:
            lines.append(
                f"- [{item.get('severity')}] {item.get('title', '')} "
                f"({item.get('file', '')}:{item.get('line', 0)})"
            )
            if item.get("suggestion"):
                lines.append(f"  建议: {item['suggestion']}")
        parts.append("\n## 诊断问题\n" + "\n".join(lines))

    knowledge = retrieve_knowledge(query, "verilog", top_k=2)
    if knowledge:
        parts.append("\n## 相关规则\n" + format_knowledge(knowledge))

    text, truncated = _fit(parts, max_chars)
    return {
        "query": query,
        "max_chars": max_chars,
        "used_chars": len(text),
        "truncated": truncated,
        "top_module": top,
        "modules": [
            {
                "name": module.get("name", ""),
                "file": module.get("file", ""),
                "line": module.get("line", 0),
                "port_count": module.get("port_count", 0),
                "signal_count": len(module.get("signals", [])),
                "instance_count": len(module.get("instances", [])),
                "score": _module_score(module, terms, query),
            }
            for module in selected
        ],
        "constraints": {
            "pins": pins[:18],
            "clocks": clocks[:10],
            "false_paths": false_paths[:6],
        },
        "root_causes": roots[:3],
        "issues": issues[:6],
        "text": text,
        "sources": [
            {"type": "module", "file": module.get("file", ""), "line": module.get("line", 0)}
            for module in selected
        ],
    }


# Public entry point: hybrid lexical + structural + intent retrieval.
from .retrieval import hybrid_context  # noqa: E402


def build_context(
    report: dict,
    query: str,
    max_chars: int = 6000,
    embedding_ranker=None,
    reranker=None,
    candidates=None,
) -> dict:
    return hybrid_context(
        report,
        query,
        max_chars,
        embedding_ranker=embedding_ranker,
        reranker=reranker,
        candidates=candidates,
    )


_VIVADO_PROMPT_RE = re.compile(
    r"(vivado|verilog|systemverilog|\bxpr\b|\brtl\b|\bfpga\b|\bxdc\b|"
    r"\bmodule\b|\bport\b|\bsignal\b|\bclock\b|\bproject\b|\btop\b|"
    r"工程|项目|模块|端口|信号|顶层|约束|时序|时钟|引脚)",
    re.I,
)


def should_attach_vivado_context(language: str, prompt: str) -> bool:
    """Only attach Vivado project context when the task plausibly needs it.

    Verilog/SystemVerilog targets always benefit.  Other languages only get the
    context when the prompt explicitly names hardware project concepts.
    """
    if (language or "").lower() in {"verilog", "systemverilog", "sv"}:
        return True
    return bool(_VIVADO_PROMPT_RE.search(prompt or ""))


def report_signature(xpr_path: str, log_path: str = "", settings=None) -> tuple:
    """Cheap file-stat signature used to invalidate the warm context cache."""
    roots = tuple(getattr(settings, "vivado_project_roots", ()))
    xpr = resolve_xpr_path(xpr_path, roots, allow_unlisted=True)
    project = parse_xpr(xpr, include_artifacts=False)
    paths = [xpr]
    paths.extend(Path(item["path"]) for item in project.get("files", []))
    log_file = find_project_log(xpr, log_path) if log_path else find_project_log(xpr)
    if log_file is not None:
        paths.append(log_file)
    entries = []
    for path in paths:
        try:
            stat = path.stat()
            entries.append((str(path), stat.st_mtime_ns, stat.st_size))
        except OSError:
            entries.append((str(path), 0, 0))
    return (str(xpr), str(log_file) if log_file else "", tuple(entries))
