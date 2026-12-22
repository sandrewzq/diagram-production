"""Size lanes and align semantic columns and main paths."""
from __future__ import annotations

from collections import defaultdict

from .geometry import center
from .model import text_width, wrap
from .sequence import prepare_sequence


def node_height(node: dict, width: float) -> tuple[float, dict[str, list[str]]]:
    kind = node.get("kind", "process")
    fixed_geometry = "height" in node or "h" in node
    legacy = bool(node.get("_legacy_compat"))
    title_limit = 100000 if fixed_geometry else width - (16 if legacy else 24)
    sub_limit = 100000 if fixed_geometry else width - (12 if legacy else 24)
    footer_limit = 100000 if fixed_geometry else width - (8 if legacy else 20)
    if kind == "decision" and not (fixed_geometry or legacy):
        title_limit = sub_limit = width * 0.58
    title = wrap(node.get("title", node.get("id", "")), 15 if kind != "decision" else 13, title_limit, True)
    sub = wrap(node.get("sub", ""), 10.5, sub_limit)
    meta = wrap(node.get("meta", ""), 8 if legacy else 9, footer_limit, legacy)
    tag = wrap(node.get("tag", ""), 9, footer_limit, True)
    if "height" in node:
        return float(node["height"]), {"title": title, "sub": sub, "meta": meta, "tag": tag}
    if kind == "decision":
        # The diamond narrows above and below the centre of the text block.
        h = max(94.0, 2.5 * (18 * len(title) + 14 * len(sub) + 5))
    else:
        h = max(78.0, 22 + 19 * max(1, len(title)) + 14 * len(sub) + 12 * len(meta) + 14 * len(tag))
    return h, {"title": title, "sub": sub, "meta": meta, "tag": tag}


def prepare(spec: dict) -> tuple[dict, list[str]]:
    if spec.get("type") == "sequence":
        return prepare_sequence(spec)
    errors: list[str] = []
    lanes = spec.get("lanes", [])
    lane_ids = [lane.get("id") for lane in lanes]
    if len(lane_ids) != len(set(lane_ids)):
        errors.append("lane ids must be unique")
    lane_index = {lane_id: i for i, lane_id in enumerate(lane_ids)}
    nodes = spec.get("nodes", [])
    ids = [node.get("id") for node in nodes]
    if any(not node_id for node_id in ids):
        errors.append("node id is required")
    if len(ids) != len(set(ids)):
        errors.append("node ids must be unique")
    by_id = {node.get("id"): node for node in nodes}
    for node in nodes:
        lane = node.get("lane")
        if lanes and lane and lane not in lane_index:
            errors.append(f"node {node.get('id')} references unknown lane {lane}")
    edges = spec.get("edges", [])
    for edge in edges:
        if edge.get("from") not in by_id or edge.get("to") not in by_id:
            errors.append(f"edge {edge.get('from')} -> {edge.get('to')} references unknown node")

    max_column = max((int(node.get("column", i)) for i, node in enumerate(nodes)), default=0)
    fixed = bool(nodes) and all("x" in node and "y" in node for node in nodes)
    legacy_auto = bool(spec.get("_legacy_swimlane") and not fixed)
    positioned_edges = any(edge.get("route") or edge.get("label_at") for edge in edges)
    left, top, right, lane_top, lane_bottom = ((72.0, 12.0, 72.0, 50.0, 34.0) if legacy_auto else (94.0, 82.0, 70.0, 62.0, 40.0))
    col_gap, lane_gap, default_w = ((79.2, 16.0, 150.0) if legacy_auto else (58.0, 20.0, 190.0))
    node_gap = 20.0 if legacy_auto else 18.0
    prepared: dict[str, dict] = {}
    col_widths = [default_w for _ in range(max_column + 1)]
    for index, node in enumerate(nodes):
        col = max(0, int(node.get("column", index)))
        width = float(node.get("width", default_w))
        height, lines = node_height(node, width)
        if spec.get("_legacy_swimlane") and "height" not in node and "h" not in node:
            height = max(96.0, 16 + 22 + 19 * max(len(lines["title"]) - 1, 0) +
                         19 * len(lines["sub"]) + 13 * len(lines["meta"]) + 16)
        prepared[node["id"]] = dict(node, column=col, lane=node.get("lane"), width=width,
                                     height=height, lines=lines, kind=node.get("kind", "process"),
                                     fixed_geometry=fixed)
        while len(col_widths) <= col:
            col_widths.append(default_w)
        col_widths[col] = max(col_widths[col], width)
    if not legacy_auto:
        # Leave room for a label beside the turn of an adjacent connector.
        label_gap = max((text_width(str(edge.get("label", "")), 11) + 40 for edge in spec.get("edges", []) if edge.get("label")), default=0.0)
        col_gap = max(col_gap, label_gap)

    lane_specs = lanes or [{"id": "__default__", "name": "", "sub": ""}]
    lane_ids = [lane["id"] for lane in lane_specs]
    lane_index = {lane_id: i for i, lane_id in enumerate(lane_ids)}
    for node in prepared.values():
        if node["lane"] not in lane_index:
            node["lane"] = lane_ids[0]
    automatic_spacing = not fixed and not legacy_auto and not positioned_edges
    if automatic_spacing and not any(lane.get("_h_fixed") or lane.get("height") for lane in lanes):
        columns = defaultdict(list)
        for node in prepared.values():
            columns[node["lane"], node["column"]].append(node)
        if any(len(group) > 1 and any(node["kind"] == "decision" for node in group) for group in columns.values()):
            # A vertical tip needs room to leave the diamond and clear the next node.
            node_gap = 36
    lane_heights: dict[str, float] = {}
    for lane_id in lane_ids:
        largest = 0.0
        for col in range(len(col_widths)):
            group = [n for n in prepared.values() if n["lane"] == lane_id and n["column"] == col]
            if group:
                largest = max(largest, sum(n["height"] for n in group) + node_gap * (len(group) - 1))
        configured = next(lane for lane in lane_specs if lane["id"] == lane_id)
        pad_top = float(configured.get("pad_top", lane_top))
        pad_bottom = float(configured.get("pad_bottom", lane_bottom))
        minimum_lane = 0.0 if legacy_auto else 154.0
        lane_heights[lane_id] = float(configured.get("_h_fixed", configured.get("height", 0))) or max(minimum_lane, pad_top + largest + pad_bottom)

    if legacy_auto:
        width = max(float(spec.get("_viewbox", [1440, 0])[0] or 1440), left + right + sum(col_widths) + col_gap * max(0, len(col_widths) - 1))
        col_gap = (width - left - right - sum(col_widths)) / max(1, len(col_widths) - 1)
        automatic_width = width
    else:
        automatic_width = max(1180.0, left + right + sum(col_widths) + col_gap * max(0, len(col_widths) - 1))
    width = automatic_width
    height = top + sum(lane_heights.values()) + lane_gap * max(0, len(lane_ids) - 1) + 34
    if fixed:
        # When the source specified no canvas, include all pinned boxes.
        view_w, view_h = spec.get("_viewbox", (0, 0))
        width = float(view_w or max(width, max(n["x"] + n["width"] + right for n in prepared.values())))
        height = float(view_h or max(height, max(n["y"] + n["height"] + 34 for n in prepared.values())))
    lane_boxes: dict[str, tuple[float, float]] = {}
    cursor = top
    for lane_id in lane_ids:
        configured = next(lane for lane in lane_specs if lane["id"] == lane_id)
        lane_y = configured.get("y", configured.get("_y", cursor)) if fixed else cursor
        lane_boxes[lane_id] = (float(lane_y), lane_heights[lane_id])
        cursor += lane_heights[lane_id] + lane_gap
    col_x: list[float] = []
    cursor = left
    for col_width in col_widths:
        col_x.append(cursor)
        cursor += col_width + col_gap
    for lane_id in lane_ids:
        by, bh = lane_boxes[lane_id]
        configured = next(lane for lane in lane_specs if lane["id"] == lane_id)
        pad_top = float(configured.get("pad_top", lane_top))
        pad_bottom = float(configured.get("pad_bottom", lane_bottom))
        for col in range(len(col_widths)):
            group = [n for n in prepared.values() if n["lane"] == lane_id and n["column"] == col]
            if not group:
                continue
            total = sum(n["height"] for n in group) + node_gap * (len(group) - 1)
            y = by + pad_top + max(0.0, (bh - pad_top - pad_bottom - total) / 2)
            for node in sorted(group, key=lambda item: item["id"]):
                if not fixed:
                    node["x"], node["y"] = col_x[col], y
                y += node["height"] + node_gap
    aligned_edges = align_forward_paths(prepared, edges, lane_boxes, node_gap) if automatic_spacing else set()
    captions = []
    for lane in lane_specs:
        y, h = lane_boxes[lane["id"]]
        x = 30 if spec.get("_legacy_swimlane") else 34
        for field, baseline, size in (("name", y + 28, 15), ("sub", y + 48, 11), ("stage", y + h - 12, 11)):
            if lane.get(field):
                w = text_width(str(lane[field]), size, field == "name")
                captions.append((x - 4, baseline - size, x + w + 4, baseline + 5))
    layout = {"width": width, "height": height, "positions": prepared, "lanes": lane_specs,
              "captions": captions,
              "lane_boxes": lane_boxes, "lane_index": lane_index, "col_x": col_x,
              "col_widths": col_widths, "top": top, "lane_gap": lane_gap, "aligned_edges": aligned_edges,
              "fixed": fixed, "spec": spec}
    return layout, errors


def align_forward_paths(positions: dict, edges: list[dict], lane_boxes: dict, gap: float) -> set[int]:
    """Fit main paths and independent one-to-one chains onto common rows."""
    columns = defaultdict(list)
    for node in positions.values():
        columns[node["lane"], node["column"]].append(node)
    for nodes in columns.values():
        nodes.sort(key=lambda node: node["y"])

    outgoing, sources = defaultdict(list), defaultdict(set)
    for edge in edges:
        source, target = positions.get(edge.get("from")), positions.get(edge.get("to"))
        if source is None or target is None or edge.get("kind", "flow") != "flow" or edge.get("dash") or edge.get("ext"):
            continue
        if source["lane"] == target["lane"] != "ext" and target["column"] == source["column"] + 1:
            outgoing[source["id"]].append(edge)
            sources[target["id"]].add(source["id"])

    selected, forks = {}, set()
    for source_id in sorted(outgoing, key=lambda key: (*center(positions[key]), key)):
        choices = outgoing[source_id]
        source = positions[source_id]
        if len(choices) == 1:
            selected[source_id] = choices[0]
            continue
        targets = {edge["to"] for edge in choices}
        if source["kind"] == "decision" and len(targets) > 1:
            forks.add(source_id)
            stacked = len(columns[source["lane"], source["column"]]) > 1
            source_y = center(source)[1]
            if len(choices) > 2:
                rows = sorted(center(positions[edge["to"]])[1] for edge in choices)
                source_y = (rows[(len(rows) - 1) // 2] + rows[len(rows) // 2]) / 2

            def preference(edge: dict) -> tuple:
                target = positions[edge["to"]]
                use_row = stacked or len(choices) > 2
                return (not edge.get("primary"), target["kind"] != "decision",
                        abs(center(target)[1] - source_y) if use_row else 0, target["id"] if use_row else "")

            selected[source_id] = min(choices, key=preference)
            main = positions[selected[source_id]["to"]]
            column = columns[main["lane"], main["column"]]
            if (len(targets) > 2 and targets == {node["id"] for node in column}
                    and all(sources[key] == {source_id} for key in targets)
                    and main in (column[0], column[-1])):
                # Give an exclusive fan-out space on either side of the main row.
                y = column[0]["y"]
                column.remove(main)
                column.insert(len(column) // 2, main)
                for node in column:
                    node["y"] = y
                    y += node["height"] + gap

    neighbors = {}
    for nodes in columns.values():
        for i, node in enumerate(nodes):
            neighbors[node["id"]] = (list(reversed(nodes[:i])), nodes[i + 1:])

    # A merge may be reached from multiple rows. Keep its approach to the router.
    selected = {key: edge for key, edge in selected.items() if len(sources[edge["to"]]) == 1}
    successors = {edge["to"] for edge in selected.values()}
    paths = []
    for first in sorted(selected.keys() - successors, key=lambda key: (*center(positions[key]), key)):
        path = [first]
        while path[-1] in selected:
            path.append(selected[path[-1]]["to"])
        paths.append(path)

    aligned_edges, pinned = set(), set()
    for path in sorted(paths, key=lambda path: forks.isdisjoint(path[:-1])):
        first = path[0]
        lane_top, lane_height = lane_boxes[positions[first]["lane"]]
        lower, upper = lane_top, lane_top + lane_height
        for key in path:
            node = positions[key]
            above, below = neighbors[key]
            half = node["height"] / 2
            top_limit, bottom_limit = lane_top, lane_top + lane_height
            above_room, below_room = 0.0, 0.0
            for other in above:
                if other["id"] in pinned:
                    top_limit = other["y"] + other["height"] + gap
                    break
                above_room += other["height"] + gap
            for other in below:
                if other["id"] in pinned:
                    bottom_limit = other["y"] - gap
                    break
                below_room += other["height"] + gap
            lower = max(lower, top_limit + above_room + half)
            upper = min(upper, bottom_limit - below_room - half)
        if lower <= upper:
            row = min(max(center(positions[path[-1]])[1], lower), upper)
            for key in path:
                node = positions[key]
                node["y"] = row - node["height"] / 2
                above, below = neighbors[key]
                top, bottom = node["y"], node["y"] + node["height"]
                for other in above:
                    if other["id"] in pinned:
                        break
                    other["y"] = min(other["y"], top - gap - other["height"])
                    top = other["y"]
                for other in below:
                    if other["id"] in pinned:
                        break
                    other["y"] = max(other["y"], bottom + gap)
                    bottom = other["y"] + other["height"]
            pinned.update(path)
            aligned_edges.update(id(selected[key]) for key in path[:-1])
    return aligned_edges
