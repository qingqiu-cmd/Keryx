"""Hybrid project retrieval: lexical BM25 + structural graph + query intent.

The Vivado vertical already has a tree-sitter symbol index. This module uses
that index to retrieve *line-level* evidence instead of one module blob:

1. lexical candidates: BM25 over module/port/parameter/signal/instance,
   constraint, log and issue snippets;
2. structural candidates: graph distance in the module/instance graph plus
   symbol and intent signals;
3. reciprocal-rank fusion (RRF) of the two ranked lists;
4. syntax-aware expansion: a hit port/signal/instance brings its module
   declaration, an instance brings its target module, and constraints bring
   the top module.

No embedding service is required. The implementation is deliberately small
and inspectable; an embedding ranker can be added later as another RRF list.
"""

from __future__ import annotations

import math
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from ..knowledge import format_knowledge, retrieve_knowledge


_STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "from", "into", "onto",
    "please", "code", "file", "line", "module", "port", "signal", "parameter",
}


@dataclass
class Candidate:
    id: str
    kind: str
    name: str
    module: str
    file: str
    line: int
    text: str
    tokens: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


def _identifier_words(text: str) -> list[str]:
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text or "")
    expanded = re.sub(r"[_/\\.\-:]+", " ", expanded)
    return re.findall(r"[a-zA-Z][a-zA-Z0-9]*|[0-9]+", expanded.lower())


def _tokens(text: str) -> list[str]:
    words = _identifier_words(text or "")
    chinese = re.findall(r"[\u4e00-\u9fff]", text or "")
    words.extend(
        chinese[index] + chinese[index + 1]
        for index in range(len(chinese) - 1)
    )
    return [word for word in words if len(word) >= 2 and word not in _STOP_WORDS]


def _add(
    candidates: list[Candidate],
    *,
    kind: str,
    name: str,
    module: str = "",
    file: str = "",
    line: int = 0,
    text: str = "",
    meta: dict[str, Any] | None = None,
) -> None:
    candidates.append(
        Candidate(
            id=f"{kind}:{module}:{name}:{file}:{line}:{len(candidates)}",
            kind=kind,
            name=name,
            module=module,
            file=file,
            line=int(line or 0),
            text=" ".join((text or "").split()),
            tokens=_tokens(text),
            meta=dict(meta or {}),
        )
    )


def _report_modules(report: dict) -> list[dict]:
    """Use verified structure when present, otherwise the static project index."""
    return list(
        report.get("modules")
        or (report.get("project_index") or {}).get("modules")
        or []
    )


def _report_edges(report: dict) -> list[dict]:
    graph = report.get("module_graph") or {}
    edges = list(graph.get("edges") or [])
    if edges:
        return edges
    derived: list[dict] = []
    for module in _report_modules(report):
        source = str(module.get("name") or "")
        for instance in module.get("instances", []):
            target = str(instance.get("target") or "")
            if source and target:
                derived.append({"source": source, "target": target})
    return derived


def build_candidates(report: dict) -> list[Candidate]:
    candidates: list[Candidate] = []
    modules = _report_modules(report)
    top = str(report.get("top_module") or "")
    file_to_modules: dict[str, list[str]] = defaultdict(list)
    for module in modules:
        name = str(module.get("name") or "")
        file = str(module.get("file") or "")
        if file:
            file_to_modules[file].append(name)
        ports = module.get("ports") or []
        parameters = module.get("parameters") or []
        signals = module.get("signals") or []
        instances = module.get("instances") or []
        port_names = " ".join(str(port.get("name", "")) for port in ports)
        parameter_names = " ".join(str(param.get("name", "")) for param in parameters)
        signal_names = " ".join(str(signal.get("name", "")) for signal in signals)
        instance_names = " ".join(str(item.get("name", "")) for item in instances)
        _add(
            candidates,
            kind="module",
            name=name,
            module=name,
            file=file,
            line=int(module.get("line") or 0),
            text=(
                f"module {name} file {file} ports {port_names} "
                f"parameters {parameter_names} signals {signal_names} instances {instance_names}"
            ),
            meta={"port_count": len(ports), "signal_count": len(signals)},
        )
        for port in ports:
            _add(
                candidates,
                kind="port",
                name=str(port.get("name") or ""),
                module=name,
                file=file,
                line=int(port.get("line") or 0),
                text=(
                    f"port {port.get('name', '')} module {name} direction {port.get('direction', '')} "
                    f"width {port.get('width', '')} type {port.get('type', '')}"
                ),
                meta={"direction": port.get("direction", ""), "width": port.get("width", "")},
            )
        for param in parameters:
            _add(
                candidates,
                kind="parameter",
                name=str(param.get("name") or ""),
                module=name,
                file=file,
                line=int(param.get("line") or 0),
                text=(
                    f"parameter {param.get('name', '')} default {param.get('default', '')} "
                    f"module {name}"
                ),
                meta={"default": param.get("default", "")},
            )
        for signal in signals:
            _add(
                candidates,
                kind="signal",
                name=str(signal.get("name") or ""),
                module=name,
                file=file,
                line=int(signal.get("line") or 0),
                text=(
                    f"signal {signal.get('name', '')} module {name} kind {signal.get('kind', '')} "
                    f"type {signal.get('type', '')} width {signal.get('width', '')}"
                ),
                meta={"kind": signal.get("kind", ""), "width": signal.get("width", "")},
            )
        for instance in instances:
            target = str(instance.get("target") or "")
            _add(
                candidates,
                kind="instance",
                name=str(instance.get("name") or ""),
                module=name,
                file=file,
                line=int(instance.get("line") or 0),
                text=(
                    f"instance {instance.get('name', '')} target {target} "
                    f"module {name} parameter overrides {' '.join(instance.get('parameter_overrides') or [])}"
                ),
                meta={"target": target},
            )

    xdc = report.get("xdc") or {}
    for pin in xdc.get("pins") or []:
        _add(
            candidates,
            kind="pin",
            name=str(pin.get("port") or ""),
            module=top,
            file=str(pin.get("file") or ""),
            line=int(pin.get("line") or 0),
            text=(
                f"pin constraint port {pin.get('port', '')} package_pin {pin.get('pin', '')} "
                f"iostandard {pin.get('iostandard', '')}"
            ),
            meta={"port": pin.get("port", ""), "pin": pin.get("pin", ""), "iostandard": pin.get("iostandard", "")},
        )
    for clock in xdc.get("clocks") or []:
        _add(
            candidates,
            kind="clock",
            name=str(clock.get("port") or ""),
            module=top,
            file=str(clock.get("file") or ""),
            line=int(clock.get("line") or 0),
            text=(
                f"clock constraint port {clock.get('port', '')} name {clock.get('name', '')} "
                f"period {clock.get('period', '')} ns"
            ),
            meta={"port": clock.get("port", ""), "period": clock.get("period", "")},
        )
    for false_path in xdc.get("false_paths") or []:
        _add(
            candidates,
            kind="false_path",
            name="false_path",
            module=top,
            file=str(false_path.get("file") or ""),
            line=int(false_path.get("line") or 0),
            text=f"false_path constraint {false_path.get('text', '')}",
        )

    logs = report.get("logs") or {}
    for root in logs.get("root_causes") or []:
        plain = root.get("plain") or {}
        evidence = root.get("evidence") or []
        _add(
            candidates,
            kind="log_root",
            name=str(root.get("code") or ""),
            file=str(evidence[0].get("file") or "") if evidence else "",
            line=int(evidence[0].get("line") or 0) if evidence else 0,
            text=(
                f"log root cause {root.get('code', '')} {root.get('title', '')} "
                f"{root.get('message', '')} {plain.get('title', '')} {plain.get('what', '')}"
            ),
            meta={"root": root},
        )
        for item in evidence:
            file = str(item.get("file") or "")
            module = (file_to_modules.get(file) or [""])[0]
            _add(
                candidates,
                kind="log_line",
                name=str(item.get("file") or "log"),
                module=module,
                file=file,
                line=int(item.get("line") or 0),
                text=f"log evidence {item.get('text', '')}",
                meta={"root_code": root.get("code", "")},
            )

    for issue in report.get("issues") or []:
        file = str(issue.get("file") or "")
        module = (file_to_modules.get(file) or [""])[0]
        _add(
            candidates,
            kind="issue",
            name=str(issue.get("rule_id") or issue.get("title") or ""),
            module=module,
            file=file,
            line=int(issue.get("line") or 0),
            text=(
                f"issue {issue.get('severity', '')} {issue.get('title', '')} "
                f"{issue.get('message', '')} {issue.get('suggestion', '')}"
            ),
            meta={"issue": issue},
        )
    return candidates


def _intent(query: str) -> list[str]:
    lowered = (query or "").lower()
    intents: list[str] = []
    if any(word in lowered for word in ("error", "报错", "错误", "失败", "diagnos", "日志", "log", "gcc", "仿真")):
        intents.append("error")
    if any(word in lowered for word in ("pin", "引脚", "xdc", "clock", "时钟", "约束", "false_path", "i/o", "io")):
        intents.append("constraint")
    if any(word in lowered for word in ("port", "端口", "parameter", "参数", "module", "模块", "接口", "instance", "实例")):
        intents.append("interface")
    if any(word in lowered for word in ("top", "顶层", "调用", "层级", "hierarchy", "父子")):
        intents.append("hierarchy")
    if any(word in lowered for word in ("test", "测试", "sim", "测试平台")):
        intents.append("test")
    if any(word in lowered for word in ("doc", "文档", "api", "说明")):
        intents.append("docs")
    return intents or ["default"]


def _bm25(candidates: list[Candidate], query: str, top_k: int = 200) -> list[tuple[str, float]]:
    query_terms = list(dict.fromkeys(_tokens(query)))
    if not query_terms:
        return []
    documents = [candidate.tokens for candidate in candidates]
    n = len(documents)
    avgdl = sum(len(tokens) for tokens in documents) / max(1, n)
    df = Counter()
    for tokens in documents:
        df.update(set(tokens))
    idf = {
        term: math.log(1.0 + (n - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
        for term in query_terms
    }
    k1, b = 1.2, 0.75
    scored: list[tuple[str, float]] = []
    query_set = set(query_terms)
    for candidate, tokens in zip(candidates, documents):
        if not tokens:
            continue
        counts = Counter(tokens)
        score = 0.0
        for term in query_terms:
            tf = counts.get(term, 0)
            if not tf:
                continue
            score += idf[term] * (tf * (k1 + 1.0)) / (
                tf + k1 * (1.0 - b + b * len(tokens) / max(1.0, avgdl))
            )
        candidate_name_tokens = set(_tokens(candidate.name))
        if (
            candidate.kind == "module"
            and candidate_name_tokens
            and candidate_name_tokens <= query_set
        ):
            # Exact module-name hits should not be buried under a long
            # instance/argument description.
            score += 5.0
        if score > 0:
            scored.append((candidate.id, score))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored[:top_k]


def _structural(
    candidates: list[Candidate],
    query: str,
    intents: list[str],
    lexical_ids: list[str],
    report: dict,
) -> list[tuple[str, float]]:
    by_id = {candidate.id: candidate for candidate in candidates}
    top = str(report.get("top_module") or "")
    module_names = {str(module.get("name") or "").lower() for module in _report_modules(report)}
    query_terms = set(_tokens(query))
    anchors = set()
    for module in _report_modules(report):
        name = str(module.get("name") or "")
        name_tokens = set(_tokens(name))
        if name and name_tokens and name_tokens <= query_terms:
            anchors.add(name)
    for candidate_id in lexical_ids[:8]:
        candidate = by_id.get(candidate_id)
        if candidate and candidate.module:
            anchors.add(candidate.module)
    if not anchors and top:
        anchors.add(top)

    adjacency: dict[str, set[str]] = defaultdict(set)
    for edge in _report_edges(report):
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source and target:
            adjacency[source].add(target)
            adjacency[target].add(source)
    distance: dict[str, int] = {}
    frontier = set(anchors)
    for depth in range(2):
        next_frontier = set()
        for name in frontier:
            if name not in distance:
                distance[name] = depth
            for neighbor in adjacency.get(name, set()):
                if neighbor not in distance:
                    next_frontier.add(neighbor)
        frontier = next_frontier

    intent_weights = {
        "error": {"log_root": 4.0, "log_line": 3.0, "issue": 2.0, "module": 0.5},
        "constraint": {"pin": 4.0, "clock": 4.0, "false_path": 3.0, "port": 1.0, "module": 0.5},
        "interface": {"module": 2.0, "port": 3.0, "parameter": 2.0, "instance": 2.0, "signal": 1.0},
        "hierarchy": {"instance": 4.0, "module": 2.0, "port": 1.0},
        "test": {"module": 2.0, "issue": 1.0, "port": 1.0, "log_root": 1.0},
        "docs": {"module": 3.0, "port": 2.0, "parameter": 2.0, "signal": 1.0},
        "default": {"module": 1.0},
    }
    scored: list[tuple[str, float]] = []
    for candidate in candidates:
        score = 0.0
        for intent in intents:
            score += intent_weights.get(intent, {}).get(candidate.kind, 0.0)
        if candidate.module in anchors:
            score += 4.0
        candidate_name_tokens = set(_tokens(candidate.name))
        if candidate_name_tokens and candidate_name_tokens <= query_terms:
            score += 4.0
        if candidate.kind == "module" and candidate.name == top and (
            "docs" in intents or "hierarchy" in intents or "default" in intents
        ):
            score += 1.0
        if candidate.module:
            depth = distance.get(candidate.module)
            if depth == 1:
                score += 2.0
            elif depth == 2:
                score += 0.7
        if candidate.kind == "instance" and candidate.meta.get("target") in anchors:
            score += 3.0
        if candidate.kind in {"pin", "clock", "false_path"} and "constraint" in intents:
            score += 2.0
        if candidate.kind in {"log_root", "log_line"} and "error" in intents:
            score += 2.0
        if score > 0:
            scored.append((candidate.id, score))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored


def _rrf(
    lexical: list[tuple[str, float]],
    structural: list[tuple[str, float]],
    embedding: list[tuple[str, float]] | None = None,
    k: int = 60,
) -> list[tuple[str, float]]:
    lists = [lexical, structural]
    if embedding:
        lists.append(embedding)
    rank_maps = [
        {item: index + 1 for index, (item, _score) in enumerate(ranking)}
        for ranking in lists
    ]
    ids = set().union(*(set(ranking) for ranking in rank_maps))
    scores = {
        candidate_id: sum(
            1.0 / (k + rank_map[candidate_id]) if candidate_id in rank_map else 0.0
            for rank_map in rank_maps
        )
        for candidate_id in ids
    }
    return sorted(((candidate_id, score) for candidate_id, score in scores.items()), key=lambda item: (-item[1], item[0]))


def _format_candidate(candidate: Candidate, max_length: int = 260) -> str:
    text = candidate.text
    if len(text) > max_length:
        text = text[: max_length - 1] + "…"
    location = f"({candidate.file}:{candidate.line})" if candidate.file else ""
    return f"- [{candidate.kind}] {text} {location}".strip()


def hybrid_context(
    report: dict,
    query: str,
    max_chars: int = 6000,
    embedding_ranker=None,
    reranker=None,
    candidates: list[Candidate] | None = None,
) -> dict:
    started = time.perf_counter()
    if candidates is None:
        candidates = build_candidates(report)
    lexical = _bm25(candidates, query)
    intents = _intent(query)
    structural = _structural(
        candidates,
        query,
        intents,
        [candidate_id for candidate_id, _score in lexical],
        report,
    )
    embedding_ranking = []
    embedding_info = None
    if embedding_ranker is not None:
        candidate_ids = {
            candidate_id for candidate_id, _score in lexical[:80]
        } | {
            candidate_id for candidate_id, _score in structural[:80]
        }
        embedding_ranking = embedding_ranker.rank(
            candidates,
            query,
            candidate_ids=candidate_ids,
        )
        try:
            embedding_info = embedding_ranker.info()
        except Exception:
            embedding_info = None
    by_id = {candidate.id: candidate for candidate in candidates}
    top = str(report.get("top_module") or "")
    fused = _rrf(lexical, structural, embedding_ranking)
    rank_lex = {candidate_id: index + 1 for index, (candidate_id, _score) in enumerate(lexical)}
    rank_struct = {candidate_id: index + 1 for index, (candidate_id, _score) in enumerate(structural)}
    rank_embed = {candidate_id: index + 1 for index, (candidate_id, _score) in enumerate(embedding_ranking)}
    ranked: list[dict] = []
    for candidate_id, score in fused[:100]:
        candidate = by_id.get(candidate_id)
        if candidate is None:
            continue
        ranked.append(
            {
                "id": candidate.id,
                "kind": candidate.kind,
                "module": candidate.module,
                "name": candidate.name,
                "file": candidate.file,
                "line": candidate.line,
                "score": score,
                "base_score": score,
                "lexical_rank": rank_lex.get(candidate_id, 0),
                "structural_rank": rank_struct.get(candidate_id, 0),
                "embedding_rank": rank_embed.get(candidate_id, 0),
            }
        )
    reranker_info = None
    if reranker is not None:
        ranked = reranker.rerank(ranked, query, intents, top)
        fused = [(item["id"], item["score"]) for item in ranked]
        try:
            reranker_info = reranker.info()
        except Exception:
            reranker_info = None
    module_by_name = {
        str(module.get("name") or ""): module
        for module in _report_modules(report)
    }
    selected: list[str] = []
    seen: set[str] = set()

    def add(candidate_id: str | None) -> None:
        if candidate_id and candidate_id not in seen:
            seen.add(candidate_id)
            selected.append(candidate_id)

    for candidate_id, _score in fused[:48]:
        add(candidate_id)
        candidate = by_id.get(candidate_id)
        if candidate is None:
            continue
        # Syntax-aware expansion: keep the declaration/surrounding structure
        # close to a hit. The graph is still the source of truth.
        if candidate.module:
            module_id = next(
                (
                    item.id
                    for item in candidates
                    if item.kind == "module" and item.module == candidate.module
                ),
                None,
            )
            add(module_id)
        if candidate.kind == "instance" and candidate.meta.get("target"):
            target = candidate.meta["target"]
            module_id = next(
                (
                    item.id
                    for item in candidates
                    if item.kind == "module" and item.module == target
                ),
                None,
            )
            add(module_id)
        if candidate.kind in {"pin", "clock", "false_path"} and top:
            module_id = next(
                (
                    item.id
                    for item in candidates
                    if item.kind == "module" and item.module == top
                ),
                None,
            )
            add(module_id)

    parts: list[str] = ["# Vivado 项目上下文"]
    project = report.get("project") or {}
    parts.append(
        f"工程: {project.get('name', '')}；顶层: {top or '未配置'}；"
        f"器件: {project.get('part', '') or '未知'}；查询: {query or '（未提供）'}"
    )
    parts.append("检索意图: " + " / ".join(intents))
    if selected:
        parts.append("\n## 检索命中")
        for candidate_id in selected:
            candidate = by_id.get(candidate_id)
            if candidate is not None:
                parts.append(_format_candidate(candidate))

    # Preserve the high-signal sections the UI and AI already know how to read.
    selected_modules = []
    for candidate_id in selected:
        candidate = by_id.get(candidate_id)
        if candidate and candidate.kind == "module":
            module = module_by_name.get(candidate.module) or {}
            if all(item["name"] != candidate.module for item in selected_modules):
                selected_modules.append(
                    {
                        "name": candidate.module,
                        "file": candidate.file,
                        "line": candidate.line,
                        "port_count": len(module.get("ports") or []),
                        "signal_count": len(module.get("signals") or []),
                        "instance_count": len(module.get("instances") or []),
                        "score": next((score for item_id, score in fused if item_id == candidate_id), 0.0),
                    }
                )
    selected_modules.sort(key=lambda item: (-item.get("score", 0.0), item["name"]))
    if selected_modules:
        parts.append("\n## 相关模块")
        parts.append(
            "相关模块: " + "、".join(item["name"] for item in selected_modules)
        )
    pins = [
        by_id[candidate_id].meta
        for candidate_id in selected
        if candidate_id in by_id and by_id[candidate_id].kind == "pin"
    ]
    clocks = [
        by_id[candidate_id].meta
        for candidate_id in selected
        if candidate_id in by_id and by_id[candidate_id].kind == "clock"
    ]
    false_paths = [
        by_id[candidate_id].meta
        for candidate_id in selected
        if candidate_id in by_id and by_id[candidate_id].kind == "false_path"
    ]
    if pins:
        parts.append(
            "\n## 引脚约束\n"
            + "；".join(
                f"{pin.get('port', '')} -> {pin.get('pin', '')}"
                + (f" ({pin.get('iostandard', '')})" if pin.get("iostandard") else "")
                for pin in pins[:18]
            )
        )
    if clocks:
        parts.append(
            "\n## 时钟约束\n"
            + "；".join(
                f"{clock.get('port', '')} -> {clock.get('period', '')}ns"
                for clock in clocks[:10]
            )
        )
    if false_paths:
        parts.append("\n## false_path 约束")
        parts.extend(f"- {item.get('text', '')}" for item in false_paths[:6])

    roots = []
    for candidate_id in selected:
        candidate = by_id.get(candidate_id)
        if candidate and candidate.kind == "log_root":
            roots.append(candidate.meta.get("root") or {})
    if roots:
        parts.append("\n## 日志证据")
        for root in roots[:3]:
            parts.append(f"- {root.get('title', '')} ×{root.get('count', 0)}")
    issues = []
    for candidate_id in selected:
        candidate = by_id.get(candidate_id)
        if candidate and candidate.kind == "issue":
            issues.append(candidate.meta.get("issue") or {})
    if issues:
        parts.append("\n## 诊断问题")
        for issue in issues[:6]:
            parts.append(f"- [{issue.get('severity')}] {issue.get('title', '')}")
    knowledge = retrieve_knowledge(query, "verilog", top_k=2)
    if knowledge:
        parts.append("\n## 相关规则\n" + format_knowledge(knowledge))

    text = "\n".join(part for part in parts if part).strip()
    truncated = len(text) > max_chars
    if truncated:
        text = text[: max(0, max_chars - 2)].rstrip() + "\n…"
    latency_ms = int((time.perf_counter() - started) * 1000)
    return {
        "query": query,
        "max_chars": max_chars,
        "used_chars": len(text),
        "truncated": truncated,
        "top_module": top,
        "modules": selected_modules,
        "constraints": {"pins": pins[:18], "clocks": clocks[:10], "false_paths": false_paths[:6]},
        "root_causes": roots[:3],
        "issues": issues[:6],
        "text": text,
        "sources": [
            {
                "kind": by_id[candidate_id].kind,
                "name": by_id[candidate_id].name,
                "module": by_id[candidate_id].module,
                "file": by_id[candidate_id].file,
                "line": by_id[candidate_id].line,
            }
            for candidate_id in selected
            if candidate_id in by_id
        ],
        "retrieval": {
            "strategy": "lexical_bm25+structural_graph+intent+rrf",
            "intent": intents,
            "candidate_count": len(candidates),
            "lexical_top": [candidate_id for candidate_id, _score in lexical[:12]],
            "structural_top": [candidate_id for candidate_id, _score in structural[:12]],
            "rrf_top": [candidate_id for candidate_id, _score in fused[:12]],
            "final_top": [item["id"] for item in ranked[:12]],
            "ranked": ranked[:60],
            "reranker": reranker_info,
            "embedding_top": [candidate_id for candidate_id, _score in embedding_ranking[:12]],
            "embedding": embedding_info,
            "latency_ms": latency_ms,
        },
    }
