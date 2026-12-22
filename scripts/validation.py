"""Check geometry, references and diagram semantics."""
from __future__ import annotations

import math

from .geometry import (
    Box, Point, boxes_overlap, edge_segments, expanded_box, has_short_approach_dogleg, on_border,
    port_issues, port_side_of, route_crossings, runs_along_border, segment_hits_box, segment_hits_node,
    segment_rect_distance,
)
from .labels import arrowhead_box, edge_label_positions, label_box
from .model import text_width
from .routing import decision_branches_too_close, routes_overlap, visible_edge_paths
from .sequence import sequence_check


def check(layout: dict) -> list[str]:
    if layout.get("mode") == "sequence":
        return sequence_check(layout)
    spec, positions = layout["spec"], layout["positions"]
    issues: list[str] = []
    quality_warnings: list[str] = []
    legacy = bool(spec.get("_legacy_extracted"))

    def report(message: str, visual: bool = False) -> None:
        if visual and legacy:
            quality_warnings.append(message)
        else:
            issues.append(message)

    for lane in spec.get("lanes") or []:
        if lane.get("id") != "__default__" and not str(lane.get("name") or "").strip():
            quality_warnings.append(f"lane-unnamed: {lane.get('id')}")

    ids = list(positions)
    for i, left_id in enumerate(ids):
        left = positions[left_id]
        for right_id in ids[i + 1:]:
            right = positions[right_id]
            if (left["x"] < right["x"] + right["width"] - 1 and right["x"] < left["x"] + left["width"] - 1 and
                    left["y"] < right["y"] + right["height"] - 1 and right["y"] < left["y"] + left["height"] - 1):
                issues.append(f"node-overlap: {left_id} / {right_id}")
    for node_id, node in positions.items():
        by, bh = layout["lane_boxes"][node["lane"]]
        if node["y"] < by or node["y"] + node["height"] > by + bh:
            issues.append(f"lane-overflow: {node_id}")
        x0, y0, x1, y1 = expanded_box(node)
        if not (0 <= x0 < x1 <= layout["width"] and 0 <= y0 < y1 <= layout["height"]):
            report(f"node-out-of-viewbox: {node_id}")
        fixed_geometry = bool(node.get("fixed_geometry"))
        legacy_text = bool(node.get("_legacy_compat"))
        for field, size, bold, limit in (("title", 15, True, 3), ("sub", 10.5, False, 2 if legacy_text else 3),
                                         ("meta", 8 if legacy_text else 9, legacy_text, 2), ("tag", 9, True, 2)):
            lines = node["lines"][field]
            if not fixed_geometry and len(lines) > limit:
                issues.append(f"text-too-dense: {node_id}.{field} has {len(lines)} lines")
            for line in lines:
                inner = node["width"] - (8 if node.get("_legacy_compat") and field in {"meta", "tag"} else 12 if node.get("_legacy_compat") and field == "sub" else 16 if node.get("_legacy_compat") and field == "title" else 18)
                if not fixed_geometry and text_width(line, size, bold) > inner:
                    issues.append(f"text-overflow: {node_id}.{field}")
    paths = visible_edge_paths(layout)
    label_positions = edge_label_positions(layout, paths)
    labels: list[tuple[str, Box]] = []
    port_claims: dict[tuple[str, Point], str] = {}
    for index, (edge, points) in enumerate(paths):
        if any(not (0 <= x <= layout["width"] and 0 <= y <= layout["height"]) for x, y in points):
            report(f"edge-out-of-viewbox: {edge['from']} -> {edge['to']}")
        if any(abs(x1 - x2) > 1e-6 and abs(y1 - y2) > 1e-6
               for (x1, y1), (x2, y2) in zip(points, points[1:])):
            report(f"non-orthogonal: {edge['from']} -> {edge['to']}")
        if any(segment_rect_distance(p, q, box) < 2 for box in layout["captions"] for p, q in edge_segments(points)):
            report(f"edge-over-lane-text: {edge['from']} -> {edge['to']}", visual=True)
        for other, other_points in paths[:index]:
            if routes_overlap(layout, edge, points, other, other_points):
                report(f"edge-overlap: {other['from']} -> {other['to']} / {edge['from']} -> {edge['to']}", visual=True)
            if route_crossings(points, other_points):
                report(f"edge-crossing: {other['from']} -> {other['to']} / {edge['from']} -> {edge['to']}", visual=True)
            if decision_branches_too_close(layout, edge, points, other, other_points):
                report(f"decision-branches-too-close: {edge['from']} -> {other['to']} / {edge['to']}", visual=True)
        source, target = positions[edge["from"]], positions[edge["to"]]
        if len(points) < 2 or not on_border(source, points[0]):
            report(f"arrow-off-border: {edge.get('from')} start")
        if len(points) < 2 or not on_border(target, points[-1]):
            report(f"arrow-off-border: {edge.get('to')} end")
        for issue, node_id in port_issues(layout, edge, points):
            report(f"{issue}: {edge['from']} -> {edge['to']} near {node_id}", visual=True)
        if len(points) >= 2:
            p, q = points[-2], points[-1]
            approach = math.hypot(q[0] - p[0], q[1] - p[1])
            if approach < 12:
                report(f"arrow-short-approach: {edge['from']} -> {edge['to']}", visual=True)
            if has_short_approach_dogleg(points):
                report(f"arrow-short-dogleg: {edge['from']} -> {edge['to']}", visual=True)
            # An arrow that travels along the target border reads as if it is pressing into the box.
            if runs_along_border(target, p, q):
                report(f"arrow-runs-along-target-border: {edge['from']} -> {edge['to']}", visual=True)
        for endpoint in (edge["from"], edge["to"]):
            node = positions[endpoint]
            if any(segment_hits_node(p, q, node, inset=2) for p, q in zip(points, points[1:])):
                report(f"edge-through-node: {edge['from']} -> {edge['to']} clips {endpoint}")
        for node_id, node in positions.items():
            if node_id in (edge["from"], edge["to"]):
                continue
            box = (node["x"] + 2, node["y"] + 2, node["x"] + node["width"] - 2, node["y"] + node["height"] - 2)
            if any(segment_hits_box(points[i], points[i + 1], box) for i in range(len(points) - 1)):
                report(f"edge-cross: {edge['from']} -> {edge['to']} crosses {node_id}")
            clearance = min((segment_rect_distance(points[i], points[i + 1], expanded_box(node, 0)) for i in range(len(points) - 1)), default=float("inf"))
            if clearance < 10:
                report(f"edge-too-close: {edge['from']} -> {edge['to']} near {node_id}", visual=True)
        # An arrow leaving from the exact point another arrow enters overlaps for its first
        # segment, so the later line looks like it starts in mid-air.
        for node_id, point, direction in ((edge["from"], points[0], "out"), (edge["to"], points[-1], "in")):
            other = port_claims.get((node_id, point))
            if other and other != direction:
                side = port_side_of(positions[node_id], point) or "border"
                report(f"port-shared: {node_id}.{side} takes both an in and an out arrow", visual=True)
            port_claims[(node_id, point)] = direction
        if edge.get("label"):
            lx, ly = label_positions[id(edge)]
            label_rect = label_box(str(edge["label"]), lx, ly)
            labels.append((f"{edge['label']} ({edge['from']} -> {edge['to']})", label_rect))
            for node_id, node in positions.items():
                if boxes_overlap(label_rect, (node["x"], node["y"], node["x"] + node["width"], node["y"] + node["height"]), 1):
                    report(f"label-overlap: {edge.get('label')} / {node_id}", visual=True)
            for lane in layout["lanes"]:
                lane_y, lane_h = layout["lane_boxes"][lane["id"]]
                lane_left, lane_right = 12.0, layout["width"] - 12.0
                if label_rect[2] >= lane_left and label_rect[0] <= lane_right and (abs(label_rect[3] - lane_y) < 3 or abs(label_rect[1] - (lane_y + lane_h)) < 3):
                    report(f"label-lane-boundary: {edge.get('label')} / {lane['id']}", visual=True)
    for label in spec.get("labels", []):
        text = str(label.get("text", ""))
        if not text:
            continue
        rect = label_box(text, float(label.get("x", 0)), float(label.get("y", 0)))
        labels.append((text, rect))
        for node_id, node in positions.items():
            if boxes_overlap(rect, (node["x"], node["y"], node["x"] + node["width"], node["y"] + node["height"]), 1):
                report(f"label-overlap: {text} / {node_id}", visual=True)
        for lane in layout["lanes"]:
            lane_y, lane_h = layout["lane_boxes"][lane["id"]]
            if abs(rect[3] - lane_y) < 3 or abs(rect[1] - (lane_y + lane_h)) < 3:
                report(f"label-lane-boundary: {text} / {lane['id']}", visual=True)
    connectors = [(edge, edge_segments(path)) for edge, path in paths]
    for index, (label, rect) in enumerate(labels):
        if any(boxes_overlap(rect, box) for box in layout["captions"]):
            report(f"label-over-lane-text: {label}", visual=True)
        if rect[0] < 0 or rect[1] < 0 or rect[2] > layout["width"] or rect[3] > layout["height"]:
            report(f"label-out-of-viewbox: {label}", visual=True)
        for other_label, other_rect in labels[:index]:
            if boxes_overlap(rect, other_rect):
                report(f"label-overlap: {other_label} / {label}", visual=True)
        for edge, segments in connectors:
            marker = arrowhead_box(segments)
            if ((marker and boxes_overlap(rect, marker))
                    or any(segment_rect_distance(*segment, rect) < 1.1 for segment in segments)):
                report(f"label-over-edge: {label} / {edge['from']} -> {edge['to']}", visual=True)
    for node in positions.values():
        if node["kind"] == "decision":
            outgoing = [edge for edge in spec.get("edges", []) if edge.get("from") == node["id"]]
            if not outgoing:
                report(f"decision-without-path: {node['id']}", visual=True)
            elif any(not str(edge.get("label") or "").strip() for edge in outgoing):
                report(f"decision-outcome-unlabeled: {node['id']}", visual=True)
    layout["quality_warnings"] = sorted(set(quality_warnings))
    return sorted(set(issues))
