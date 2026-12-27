"""Deterministic offline draw.io (mxfile) generation.

Two views are emitted into one .drawio file: a tidy top-down project module
hierarchy and a left-to-right data-path view derived from verified
instance/port connectivity.  No CDN, remote renderer or paid service is
involved.
"""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone

from ..config import PROJECT_ROOT


def _safe_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.:-]", "_", str(value or "")) or "node"


def _graph_model(root: ET.Element, width: int, height: int) -> ET.Element:
    attribute = {
        "dx": "1200",
        "dy": "900",
        "grid": "0",
        "gridSize": "10",
        "guides": "1",
        "tooltips": "1",
        "connect": "1",
        "arrows": "1",
        "fold": "1",
        "page": "1",
        "pageScale": "1",
        "pageWidth": str(max(1600, width)),
        "pageHeight": str(max(900, height)),
        "math": "0",
        "shadow": "0",
        "background": "#ffffff",
    }
    root.attrib.update(attribute)
    cells = ET.SubElement(root, "root")
    ET.SubElement(cells, "mxCell", {"id": "0"})
    ET.SubElement(cells, "mxCell", {"id": "1", "parent": "0"})
    return cells


def _vertex(
    cells: ET.Element,
    *,
    cell_id: str,
    value: str,
    x: int,
    y: int,
    width: int,
    height: int,
    style: str,
    parent: str = "1",
) -> None:
    if parent == "1":
        parent_id = "1"
    else:
        parent_id = _safe_id(parent)
    cell = ET.SubElement(
        cells,
        "mxCell",
        {
            "id": _safe_id(cell_id),
            "value": value,
            "style": style,
            "vertex": "1",
            "parent": parent_id,
        },
    )
    ET.SubElement(
        cell,
        "mxGeometry",
        {
            "x": str(x),
            "y": str(y),
            "width": str(width),
            "height": str(height),
            "as": "geometry",
        },
    )


def _edge(
    cells: ET.Element,
    *,
    cell_id: str,
    value: str,
    source: str,
    target: str,
    style: str,
    parent: str = "1",
    points: list[tuple[int, int]] | None = None,
) -> None:
    parent_id = "1" if parent == "1" else _safe_id(parent)
    cell = ET.SubElement(
        cells,
        "mxCell",
        {
            "id": _safe_id(cell_id),
            "value": value,
            "style": style,
            "edge": "1",
            "parent": parent_id,
            "source": _safe_id(source),
            "target": _safe_id(target),
        },
    )
    geometry = ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
    if points:
        array = ET.SubElement(geometry, "Array", {"as": "points"})
        for x, y in points:
            ET.SubElement(array, "mxPoint", {"x": str(int(x)), "y": str(int(y))})


def _module_label(module: dict, *, top: bool) -> str:
    name = html.escape(str(module.get("name") or ""))
    file_line = html.escape(
        f"{module.get('file', '')}:{int(module.get('line') or 0)}"
    )
    ports = len(module.get("ports") or [])
    instances = len(module.get("instances") or [])
    top_badge = (
        '<span style="font-size:11px;font-weight:600;color:#157347;"> · TOP</span>'
        if top
        else ""
    )
    return (
        '<div style="line-height:1.45;text-align:left;">'
        f'<span style="font-size:16.5px;font-weight:700;color:#0f172a;">{name}</span>'
        f"{top_badge}<br>"
        f'<span style="font-size:12.5px;color:#475569;">{file_line}</span><br>'
        f'<span style="font-size:12px;color:#64748b;">端口 {ports} · 实例 {instances}</span>'
        "</div>"
    )


def _tree_roots(
    modules: list[dict], top: str
) -> tuple[list[str], dict[str, list[str]]]:
    names = [str(module.get("name") or "") for module in modules]
    known = set(names)
    children_all: dict[str, set[str]] = {name: set() for name in names}
    for module in modules:
        source = str(module.get("name") or "")
        for instance in module.get("instances", []):
            target = str(instance.get("target") or "")
            if target in known:
                children_all[source].add(target)

    parent: dict[str, str | None] = {}
    roots: list[str] = []

    def visit(root: str) -> None:
        parent[root] = None
        roots.append(root)
        queue: deque[str] = deque([root])
        while queue:
            name = queue.popleft()
            for child in sorted(children_all[name]):
                if child not in parent:
                    parent[child] = name
                    queue.append(child)

    if top and top in known:
        visit(top)
    for name in sorted(names):
        if name not in parent:
            visit(name)

    tree: dict[str, list[str]] = {name: [] for name in names}
    for child, par in parent.items():
        if par is not None:
            tree[par].append(child)
    for name in tree:
        tree[name].sort()
    return roots, tree


def _subtree_widths(
    tree: dict[str, list[str]], node_width: int, gap_x: int
) -> dict[str, int]:
    memo: dict[str, int] = {}

    def width(name: str) -> int:
        if name in memo:
            return memo[name]
        kids = tree.get(name, [])
        if not kids:
            memo[name] = node_width
        else:
            total = sum(width(child) for child in kids) + gap_x * (len(kids) - 1)
            memo[name] = max(node_width, total)
        return memo[name]

    for name in tree:
        width(name)
    return memo


def _tree_positions(
    roots: list[str],
    tree: dict[str, list[str]],
    widths: dict[str, int],
    *,
    node_width: int,
    node_height: int,
    gap_x: int,
    gap_y: int,
    margin_x: int,
    margin_y: int,
    root_gap: int,
) -> tuple[dict[str, tuple[int, int]], int, int]:
    positions: dict[str, tuple[int, int]] = {}

    def place(name: str, left: int, y: int) -> None:
        subtree = widths[name]
        x = left + (subtree - node_width) // 2
        positions[name] = (x, y)
        kids = tree.get(name, [])
        if not kids:
            return
        children_width = sum(widths[child] for child in kids) + gap_x * (len(kids) - 1)
        cursor = left + (subtree - children_width) // 2
        next_y = y + node_height + gap_y
        for child in kids:
            place(child, cursor, next_y)
            cursor += widths[child] + gap_x

    cursor = margin_x
    for root in roots:
        place(root, cursor, margin_y)
        cursor += widths[root] + root_gap

    max_x = max((x + node_width for x, _y in positions.values()), default=margin_x)
    max_y = max((y + node_height for _x, y in positions.values()), default=margin_y)
    return positions, max_x, max_y


def _module_view(structure: dict, project: dict, width: int) -> tuple[ET.Element, int, int]:
    graph = ET.Element("mxGraphModel")
    cells = _graph_model(graph, width, 900)
    modules = list(structure.get("modules") or [])
    top = str(project.get("top_module") or structure.get("module_graph", {}).get("top_module") or "")
    roots, tree = _tree_roots(modules, top)
    node_width, node_height = 250, 104
    gap_x, gap_y = 55, 95
    margin_x, margin_y, root_gap = 60, 60, 110
    widths = _subtree_widths(tree, node_width, gap_x)
    positions, max_x, max_y = _tree_positions(
        roots,
        tree,
        widths,
        node_width=node_width,
        node_height=node_height,
        gap_x=gap_x,
        gap_y=gap_y,
        margin_x=margin_x,
        margin_y=margin_y,
        root_gap=root_gap,
    )

    for module in modules:
        name = str(module.get("name") or "")
        if name not in positions:
            continue
        x, y = positions[name]
        is_top = name == top
        fill = "#e8f6ee" if is_top else "#f2f8ff"
        stroke = "#1f7a4d" if is_top else "#4b7fb9"
        _vertex(
            cells,
            cell_id=f"module:{name}",
            value=_module_label(module, top=is_top),
            x=x,
            y=y,
            width=node_width,
            height=node_height,
            style=(
                "rounded=1;arcSize=10;whiteSpace=wrap;html=1;"
                f"fillColor={fill};strokeColor={stroke};strokeWidth={'2' if is_top else '1.3'};"
                "fontFamily=Helvetica;fontSize=14;fontColor=#0f172a;"
                "align=left;verticalAlign=middle;spacing=12;shadow=0;"
            ),
        )

    edge_labels: dict[tuple[str, str], list[str]] = {}
    for module in modules:
        source = str(module.get("name") or "")
        for instance in module.get("instances", []):
            target = str(instance.get("target") or "")
            if target in positions and source in positions:
                edge_labels.setdefault((source, target), []).append(
                    str(instance.get("name") or "")
                )

    for index, ((source, target), instances) in enumerate(
        sorted(edge_labels.items()), start=1
    ):
        names = [html.escape(name) for name in instances[:6]]
        if len(instances) > 6:
            names.append(f"… +{len(instances) - 6}")
        _edge(
            cells,
            cell_id=f"hierarchy:{index}",
            value="<br>".join(names),
            source=f"module:{source}",
            target=f"module:{target}",
            style=(
                "edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;"
                "jettySize=auto;html=1;endArrow=blockThin;endFill=1;"
                "strokeColor=#7c8b9d;strokeWidth=1.4;"
                "fontFamily=Helvetica;fontSize=12;fontColor=#475569;"
                "labelBackgroundColor=#ffffff;jumpStyle=arc;jumpSize=6;"
                "exitX=0.5;exitY=1;entryX=0.5;entryY=0;"
            ),
        )

    if not modules:
        _vertex(
            cells,
            cell_id="empty",
            value="没有可用的模块结构",
            x=160,
            y=120,
            width=360,
            height=80,
            style="text;html=1;align=center;fontSize=16;fontColor=#475569;",
        )
    graph.set("pageWidth", str(max(1000, max_x + margin_x)))
    graph.set("pageHeight", str(max(480, max_y + margin_y + 60)))
    return graph, max_x + margin_x, max_y + margin_y + 60


def _port_direction(node: dict) -> str:
    value = str(node.get("direction") or "").strip().lower()
    if value in {"input", "output", "inout"}:
        return value
    match = re.search(r"\((input|output|inout)\)", str(node.get("label") or ""))
    return match.group(1) if match else ""


def _datapath_label(node: dict) -> str:
    name = html.escape(str(node.get("name") or node.get("label") or ""))
    kind = str(node.get("kind") or "")
    if kind == "port":
        direction = _port_direction(node)
        subtitle = {
            "input": "输入端口",
            "output": "输出端口",
            "inout": "双向端口",
        }.get(direction, "端口")
        subtitle_color = "#8a5a00"
    elif kind == "instance":
        subtitle = f"实例 · {node.get('module', '')}"
        subtitle_color = "#475569"
    else:
        subtitle = str(node.get("module") or "")
        subtitle_color = "#64748b"
    return (
        '<div style="line-height:1.4;text-align:left;">'
        f'<span style="font-size:15px;font-weight:700;color:#0f172a;">{name}</span><br>'
        f'<span style="font-size:12px;color:{subtitle_color};">{html.escape(subtitle)}</span>'
        "</div>"
    )


def _rank_nodes(
    node_ids: list[str], pairs: list[tuple[str, str]]
) -> tuple[dict[str, int], set[tuple[str, str]]]:
    nodes = sorted(node_ids)
    adjacency: dict[str, list[str]] = {node: [] for node in nodes}
    for source, target in sorted(pairs):
        adjacency.setdefault(source, []).append(target)
        adjacency.setdefault(target, [])
    for node in adjacency:
        adjacency[node].sort()

    color: dict[str, int] = {node: 0 for node in nodes}
    back_edges: set[tuple[str, str]] = set()

    def dfs(node: str) -> None:
        color[node] = 1
        for target in adjacency.get(node, []):
            if color.get(target, 0) == 1:
                back_edges.add((node, target))
            elif color.get(target, 0) == 0:
                dfs(target)
        color[node] = 2

    for node in nodes:
        if color[node] == 0:
            dfs(node)

    forward = [pair for pair in pairs if pair not in back_edges]
    indegree: dict[str, int] = {node: 0 for node in nodes}
    outgoing: dict[str, list[str]] = {node: [] for node in nodes}
    for source, target in forward:
        if source in indegree and target in indegree:
            outgoing[source].append(target)
            indegree[target] += 1
    for node in outgoing:
        outgoing[node].sort()

    rank: dict[str, int] = {node: 0 for node in nodes}
    queue: deque[str] = deque(sorted(node for node in nodes if indegree[node] == 0))
    processed = 0
    while queue:
        node = queue.popleft()
        processed += 1
        for target in outgoing.get(node, []):
            if rank[target] < rank[node] + 1:
                rank[target] = rank[node] + 1
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    if processed < len(nodes):
        # Defensive fallback for an unexpected residual cycle: keep the
        # deterministic source order rather than creating an invalid layout.
        for node in nodes:
            rank.setdefault(node, 0)
    return rank, back_edges


def _order_ranks(
    node_ids: list[str],
    node_map: dict[str, dict],
    pairs: list[tuple[str, str]],
    rank: dict[str, int],
    back_edges: set[tuple[str, str]],
) -> dict[int, list[str]]:
    buckets: dict[int, list[str]] = defaultdict(list)
    for node in node_ids:
        buckets[rank.get(node, 0)].append(node)

    adjacent_pairs = [
        (source, target)
        for source, target in sorted(pairs)
        if (source, target) not in back_edges
        and rank.get(source, 0) < rank.get(target, 0)
    ]
    incoming: dict[str, set[str]] = defaultdict(set)
    outgoing: dict[str, set[str]] = defaultdict(set)
    for source, target in adjacent_pairs:
        incoming[target].add(source)
        outgoing[source].add(target)

    for bucket in buckets.values():
        bucket.sort(
            key=lambda node: (
                0 if str(node_map.get(node, {}).get("kind") or "") == "port" else 1,
                -len(outgoing.get(node, set())),
                node,
            )
        )

    positions: dict[str, int] = {}
    for bucket in buckets.values():
        for index, node in enumerate(bucket):
            positions[node] = index

    def average(values: list[int], fallback: int) -> float:
        return (sum(values) / len(values)) if values else float(fallback)

    for _ in range(3):
        for current in sorted(buckets):
            if current == 0:
                continue
            bucket = buckets[current]
            score = {
                node: average(
                    [positions[source] for source in incoming.get(node, set()) if source in positions],
                    positions.get(node, 0),
                )
                for node in bucket
            }
            bucket.sort(key=lambda node: (score[node], positions.get(node, 0), node))
            for index, node in enumerate(bucket):
                positions[node] = index
        for current in reversed(sorted(buckets)):
            if current == max(buckets):
                continue
            bucket = buckets[current]
            score = {
                node: average(
                    [positions[target] for target in outgoing.get(node, set()) if target in positions],
                    positions.get(node, 0),
                )
                for node in bucket
            }
            bucket.sort(key=lambda node: (score[node], positions.get(node, 0), node))
            for index, node in enumerate(bucket):
                positions[node] = index
    return dict(buckets)


def _bundle_edges(
    edges: list[dict], nodes: dict[str, dict]
) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source in nodes and target in nodes:
            grouped[(source, target)].append(edge)

    bundles: list[dict] = []
    for (source, target), items in sorted(grouped.items()):
        signals = sorted(
            {
                str(item.get("signal") or "")
                for item in items
                if str(item.get("signal") or "")
            }
        )
        source_node = nodes.get(source) or {}
        target_node = nodes.get(target) or {}
        if not signals:
            label = ""
        elif len(signals) == 1:
            signal = signals[0]
            if (
                str(source_node.get("kind") or "") == "port"
                and str(source_node.get("name") or "") == signal
            ) or (
                str(target_node.get("kind") or "") == "port"
                and str(target_node.get("name") or "") == signal
            ):
                label = ""
            else:
                label = signal
        elif len(signals) <= 2:
            label = " / ".join(signals)
        else:
            label = f"{len(signals)} 条信号"
        bundles.append(
            {
                "source": source,
                "target": target,
                "signals": signals,
                "label": label,
                "edges": items,
            }
        )
    return bundles


def _data_path_view(structure: dict, project: dict, width: int) -> tuple[ET.Element, int, int]:
    graph = ET.Element("mxGraphModel")
    cells = _graph_model(graph, width, 900)
    data_path = structure.get("data_path") or {}
    nodes = {str(node.get("id") or ""): node for node in data_path.get("nodes") or []}
    edges = list(data_path.get("edges") or [])
    groups = list(data_path.get("groups") or [])
    node_width, node_height = 220, 76
    gap_x, gap_y = 68, 36
    header_height = 40
    padding = 28
    lane_gap = 22
    group_gap = 48
    group_x = 40
    current_y = 40
    max_width = 1000

    for group in groups:
        group_id = str(group.get("id") or "")
        group_node_ids = [
            str(node_id)
            for node_id in group.get("node_ids", [])
            if str(node_id) in nodes
        ]
        if not group_node_ids:
            continue
        group_node_set = set(group_node_ids)
        group_nodes = [nodes[node_id] for node_id in group_node_ids]
        pairs = sorted(
            {
                (str(edge.get("source") or ""), str(edge.get("target") or ""))
                for edge in edges
                if str(edge.get("source") or "") in group_node_set
                and str(edge.get("target") or "") in group_node_set
                and str(edge.get("source") or "") in nodes
                and str(edge.get("target") or "") in nodes
            }
        )
        rank, back_edges = _rank_nodes(group_node_ids, pairs)
        ordered = _order_ranks(group_node_ids, nodes, pairs, rank, back_edges)
        if not ordered:
            continue
        bundles = _bundle_edges(
            [
                edge
                for edge in edges
                if str(edge.get("source") or "") in group_node_set
                and str(edge.get("target") or "") in group_node_set
            ],
            nodes,
        )
        long_bundles = [
            bundle
            for bundle in bundles
            if rank.get(bundle["target"], 0) > rank.get(bundle["source"], 0) + 1
        ]
        back_bundles = [
            bundle
            for bundle in bundles
            if rank.get(bundle["target"], 0) <= rank.get(bundle["source"], 0)
        ]
        top_counts = Counter(str(bundle["source"]) for bundle in long_bundles)
        top_sources = sorted(
            top_counts,
            key=lambda source: (-top_counts[source], rank.get(source, 0), source),
        )
        top_lane = {source: index for index, source in enumerate(top_sources)}
        bottom_counts = Counter(str(bundle["source"]) for bundle in back_bundles)
        bottom_sources = sorted(
            bottom_counts,
            key=lambda source: (-bottom_counts[source], rank.get(source, 0), source),
        )
        bottom_lane = {source: index for index, source in enumerate(bottom_sources)}
        top_count = len(top_sources)
        bottom_count = len(bottom_sources)
        top_padding = padding + top_count * lane_gap
        bottom_padding = padding + bottom_count * lane_gap

        columns = max(ordered) + 1
        max_rows = max(len(bucket) for bucket in ordered.values())
        column_width = node_width + gap_x
        flow_height = max_rows * node_height + max(0, max_rows - 1) * gap_y
        group_width = padding * 2 + columns * node_width + max(0, columns - 1) * gap_x
        group_height = header_height + top_padding + flow_height + bottom_padding
        group_style = (
            "swimlane;html=1;startSize=40;collapsible=0;container=1;recursiveResize=0;"
            "whiteSpace=wrap;fillColor=#eef4fa;swimlaneFillColor=#ffffff;"
            "strokeColor=#cbd5e1;strokeWidth=1.2;fontFamily=Helvetica;fontSize=15;"
            "fontStyle=1;fontColor=#0f172a;align=left;spacingLeft=14;rounded=1;arcSize=8;"
        )
        _vertex(
            cells,
            cell_id=group_id,
            value=html.escape(str(group.get("module") or "")),
            x=group_x,
            y=current_y,
            width=group_width,
            height=group_height,
            style=group_style,
        )

        node_layout: dict[str, tuple[int, int]] = {}
        nodes_top = header_height + top_padding
        for node_id, node in zip(group_node_ids, group_nodes):
            current_rank = rank.get(node_id, 0)
            bucket = ordered.get(current_rank, [])
            if node_id not in bucket:
                continue
            row = bucket.index(node_id)
            column = current_rank
            bucket_height = len(bucket) * node_height + max(0, len(bucket) - 1) * gap_y
            vertical_offset = nodes_top + (flow_height - bucket_height) // 2
            child_x = padding + column * column_width
            child_y = vertical_offset + row * (node_height + gap_y)
            node_layout[node_id] = (child_x, child_y)
            is_port = str(node.get("kind") or "") == "port"
            fill = "#fff7e8" if is_port else "#f2f8ff"
            stroke = "#c27a1a" if is_port else "#4f7fb8"
            _vertex(
                cells,
                cell_id=node_id,
                value=_datapath_label(node),
                x=child_x,
                y=child_y,
                width=node_width,
                height=node_height,
                style=(
                    "rounded=1;whiteSpace=wrap;html=1;"
                    + ("arcSize=50;" if is_port else "arcSize=12;")
                    + f"fillColor={fill};strokeColor={stroke};strokeWidth=1.25;"
                    "fontFamily=Helvetica;fontSize=14;fontColor=#0f172a;"
                    "align=left;verticalAlign=middle;spacing=10;shadow=0;"
                ),
                parent=group_id,
            )

        nodes_bottom = nodes_top + flow_height
        base_style = (
            "edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;"
            "jettySize=auto;html=1;endArrow=blockThin;endFill=1;"
            "strokeColor=#5b7a99;strokeWidth=1.15;"
            "fontFamily=Helvetica;fontSize=12;fontColor=#334155;"
            "labelBackgroundColor=#ffffff;jumpStyle=arc;jumpSize=6;"
        )
        for index, bundle in enumerate(bundles, start=1):
            source = str(bundle["source"])
            target = str(bundle["target"])
            if source not in node_layout or target not in node_layout:
                continue
            source_x = node_layout[source][0] + node_width // 2
            target_x = node_layout[target][0] + node_width // 2
            source_rank = rank.get(source, 0)
            target_rank = rank.get(target, 0)
            points: list[tuple[int, int]] | None = None
            edge_style = base_style + "exitX=1;exitY=0.5;entryX=0;entryY=0.5;"
            if target_rank > source_rank + 1 and source in top_lane:
                lane_index = top_lane[source]
                lane_y = header_height + padding + (top_count - 1 - lane_index) * lane_gap
                points = [(source_x, lane_y), (target_x, lane_y)]
                edge_style = base_style + "exitX=0.5;exitY=0;entryX=0.5;entryY=0;"
            elif target_rank <= source_rank and source in bottom_lane:
                lane_index = bottom_lane[source]
                lane_y = nodes_bottom + padding + lane_index * lane_gap
                points = [(source_x, lane_y), (target_x, lane_y)]
                edge_style = base_style + "exitX=0.5;exitY=1;entryX=0.5;entryY=1;"
            _edge(
                cells,
                cell_id=f"datapath-edge:{group_id}:{index}",
                value=html.escape(str(bundle.get("label") or "")),
                source=source,
                target=target,
                style=edge_style,
                parent=group_id,
                points=points,
            )

        current_y += group_height + group_gap
        max_width = max(max_width, group_x + group_width + 40)

    if not nodes:
        _vertex(
            cells,
            cell_id="datapath-empty",
            value="没有可用的数据通路结构",
            x=160,
            y=140,
            width=360,
            height=80,
            style="text;html=1;align=center;fontSize=16;fontColor=#475569;",
        )
    graph.set("pageWidth", str(max(1000, max_width)))
    graph.set("pageHeight", str(max(480, current_y + 40)))
    return graph, max_width, max(480, current_y + 40)


def render_drawio(structure: dict, project: dict) -> tuple[str, dict]:
    width = 1600
    module_graph, _module_width, module_height = _module_view(structure, project, width)
    data_graph, _data_width, data_height = _data_path_view(structure, project, width)
    mxfile = ET.Element(
        "mxfile",
        {
            "host": "app.diagrams.net",
            "agent": "Keryx",
            "version": "24.7.17",
            "type": "device",
            "compressed": "false",
        },
    )
    for diagram_id, name, graph, height in (
        ("keryx-module-structure", "项目模块结构", module_graph, module_height),
        ("keryx-data-path", "数据通路", data_graph, data_height),
    ):
        diagram = ET.SubElement(mxfile, "diagram", {"id": diagram_id, "name": name})
        diagram.append(graph)
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        mxfile, encoding="unicode", short_empty_elements=True
    )
    data_path = structure.get("data_path") or {}
    stats = {
        "diagram_count": 2,
        "views": ["项目模块结构", "数据通路"],
        "module_count": len(structure.get("modules") or []),
        "module_edge_count": len(
            (structure.get("module_graph") or {}).get("edges") or []
        ),
        "data_path_node_count": int(data_path.get("node_count") or 0),
        "data_path_edge_count": int(data_path.get("edge_count") or 0),
        "uncertain_connection_count": int(data_path.get("uncertain_count") or 0),
        "xml_bytes": len(xml.encode("utf-8")),
    }
    return xml, stats


def write_drawio(xml: str, project: dict) -> dict:
    """Write the generated file under data/vivado_diagrams, never in the project."""
    digest = hashlib.sha256(xml.encode("utf-8")).hexdigest()[:12]
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", str(project.get("name") or "project")).strip("_") or "project"
    diagram_id = f"{name}_{digest}"
    out_dir = PROJECT_ROOT / "data" / "vivado_diagrams"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{diagram_id}.drawio"
    path.write_text(xml, encoding="utf-8")
    return {
        "id": diagram_id,
        "file_name": f"{name}-structure.drawio",
        "file_path": str(path),
        "download_url": f"/api/vivado/diagrams/{diagram_id}",
        "generated_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
    }
