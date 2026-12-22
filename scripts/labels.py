"""Position labels around connectors and arrowheads."""
from __future__ import annotations

import math

from .geometry import (
    Box, Point, Segment, boxes_overlap, edge_segments, expanded_box, segment_rect_distance,
)
from .model import text_width
from .routing import shared_trunk


def label_box(text: str, x: float, y: float) -> tuple[float, float, float, float]:
    width = max(12.0, text_width(text, 11) + 4)
    return x - width / 2, y - 12, x + width / 2, y + 3


def label_candidates(text: str, path: list[Point], prefer_tip: bool):
    half_width = label_box(text, 0, 0)[2]
    segments = edge_segments(path)
    ordered = sorted(segments, key=lambda pair: (abs(pair[0][1] - pair[1][1]) >= 0.5,
                                                  pair != segments[-1] if prefer_tip else False,
                                                  -math.dist(*pair)))
    for (x0, y0), (x1, y1) in ordered:
        for fraction in (.5, .35, .65, .2, .8):
            x = x0 + fraction * (x1 - x0)
            y = y0 + fraction * (y1 - y0)
            if abs(y1 - y0) < 0.5:
                yield x, y - 8
                yield x, y + 17
                yield x, y - 12
                yield x, y + 21
            else:
                yield x + half_width + 6, y + 4
                yield x - half_width - 6, y + 4


def arrowhead_box(segments: list[Segment]) -> Box | None:
    if not segments:
        return None
    p, tip = segments[-1]
    # The SVG marker is 7 stroke widths across, with its tip at x=8 and refX=7.
    scale = 7 * 2.2 / 8
    axis = int(abs(p[1] - tip[1]) >= 0.5)
    direction = 1 if tip[axis] > p[axis] else -1
    low, high = sorted((tip[axis] - 7 * scale * direction, tip[axis] + scale * direction))
    other = tip[1 - axis]
    half = 4 * scale
    return (other - half, low, other + half, high) if axis else (low, other - half, high, other + half)


def edge_label_positions(layout: dict, paths: list[tuple[dict, list[Point]]]) -> dict[int, Point]:
    cached = layout.get("_edge_label_positions")
    if cached is not None:
        return cached
    edge_lines = [edge_segments(path) for _, path in paths]
    segments = [segment for line in edge_lines for segment in line]
    markers = [marker for line in edge_lines if (marker := arrowhead_box(line)) is not None]
    nodes = [expanded_box(node) for node in layout["positions"].values()]
    nodes.extend(layout["captions"])
    placed = [label_box(str(label["text"]), float(label.get("x", 0)), float(label.get("y", 0)))
              for label in layout["spec"].get("labels", []) if label.get("text")]
    positions = {}
    for edge, _ in paths:
        if edge.get("label") and edge.get("label_at"):
            point = tuple(map(float, edge["label_at"]))
            positions[id(edge)] = point
            placed.append(label_box(str(edge["label"]), *point))

    for edge, path in paths:
        if not edge.get("label") or id(edge) in positions:
            continue
        text = str(edge["label"])
        prefer_tip = any(shared_trunk(layout, edge, other) for other, _ in paths)

        def score(point: Point) -> tuple:
            box = label_box(text, *point)
            outside = box[0] < 0 or box[1] < 0 or box[2] > layout["width"] or box[3] > layout["height"]
            node_hits = sum(boxes_overlap(box, node, 2) for node in nodes)
            line_hits = sum(segment_rect_distance(*segment, box) < 2 for segment in segments)
            marker_hits = sum(boxes_overlap(box, marker, 1) for marker in markers)
            label_hits = sum(boxes_overlap(box, previous, 2) for previous in placed)
            lane_hits = sum(box[1] - 2 < y < box[3] + 2 for top, height in layout["lane_boxes"].values()
                            for y in (top, top + height))
            return outside, node_hits, line_hits + marker_hits + label_hits, lane_hits

        point = min(label_candidates(text, path, prefer_tip), key=score, default=path[0])
        positions[id(edge)] = point
        placed.append(label_box(text, *point))
    layout["_edge_label_positions"] = positions
    return positions
