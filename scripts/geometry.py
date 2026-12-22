"""Geometry shared by the router, validation and label placement."""
from __future__ import annotations

import math


def center(box: dict) -> tuple[float, float]:
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


PORT_SIDES = ("top", "right", "bottom", "left")
PORT_NORMALS = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}
DECISION_PORT_CLEARANCE = 12
DECISION_CLEARANCE = 8
Point = tuple[float, float]
Segment = tuple[Point, Point]
Box = tuple[float, float, float, float]


def port_points(box: dict) -> dict[str, tuple[float, float]]:
    """The four mid-edge ports of a box; a decision diamond has its vertices at the same spots."""
    cx, cy = center(box)
    return {
        "top": (cx, box["y"]),
        "right": (box["x"] + box["width"], cy),
        "bottom": (cx, box["y"] + box["height"]),
        "left": (box["x"], cy),
    }


def anchor_side(box: dict, target: tuple[float, float]) -> str:
    cx, cy = center(box)
    tx, ty = target
    if abs(tx - cx) >= abs(ty - cy):
        return "right" if tx >= cx else "left"
    return "bottom" if ty >= cy else "top"


def anchor(box: dict, target: tuple[float, float]) -> tuple[float, float]:
    return port_points(box)[anchor_side(box, target)]


def anchor_candidates(box: dict, target: tuple[float, float]) -> list[tuple[str, tuple[float, float]]]:
    """The preferred port first, then the rest ordered by how well they face the target."""
    points = port_points(box)
    preferred = anchor_side(box, target)
    cx, cy = center(box)
    dx, dy = target[0] - cx, target[1] - cy
    facing = {"right": dx, "left": -dx, "bottom": dy, "top": -dy}
    rest = sorted((side for side in PORT_SIDES if side != preferred), key=lambda side: -facing[side])
    return [(side, points[side]) for side in [preferred] + rest]


def port_side_of(box: dict, point: tuple[float, float]) -> str | None:
    """Identify a border side, including explicit endpoints away from its midpoint."""
    for side, midpoint in port_points(box).items():
        axis = int(side in ("left", "right"))
        if abs(point[1 - axis] - midpoint[1 - axis]) > 1:
            continue
        span = 2 if box["kind"] == "decision" else box["height" if axis else "width"]
        if abs(point[axis] - midpoint[axis]) <= span / 2:
            return side
    if box["kind"] == "decision":
        cx, cy = center(box)
        if (abs(abs(point[0] - cx) - box["width"] / 4) < 0.5 and
                abs(abs(point[1] - cy) - box["height"] / 4) < 0.5):
            return "top" if point[1] < cy else "bottom"
    return None


def simplify_route(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    result: list[tuple[float, float]] = []
    for point in points:
        point = (float(point[0]), float(point[1]))
        if result and point == result[-1]:
            continue
        if len(result) >= 2:
            a, b = result[-2], result[-1]
            if (abs(a[0] - b[0]) <= 1e-6 and abs(b[0] - point[0]) <= 1e-6) or (abs(a[1] - b[1]) <= 1e-6 and abs(b[1] - point[1]) <= 1e-6):
                result[-1] = point
                continue
        result.append(point)
    return result


def has_short_approach_dogleg(points: list[tuple[float, float]], *, max_offset: float = 20) -> bool:
    """Detect a small sideways jog between parallel legs just before the arrow."""
    if len(points) < 4:
        return False
    start, bend, turn, tip = points[-4:]
    if math.dist(bend, turn) > max_offset or math.dist(turn, tip) > 30:
        return False
    for axis in (0, 1):
        sideways = 1 - axis
        if (abs(start[sideways] - bend[sideways]) < 0.5
                and abs(bend[axis] - turn[axis]) < 0.5
                and abs(bend[sideways] - turn[sideways]) >= 0.5
                and abs(turn[sideways] - tip[sideways]) < 0.5
                and (bend[axis] - start[axis]) * (tip[axis] - turn[axis]) > 0):
            return True
    return False


def segment_rect_distance(p: tuple[float, float], q: tuple[float, float], box: tuple[float, float, float, float]) -> float:
    """Distance for the axis-aligned segments emitted by the renderer."""
    x0, y0, x1, y1 = box
    ax, ay = p
    bx, by = q
    if abs(ay - by) < 0.5:
        left, right = min(ax, bx), max(ax, bx)
        dx = 0.0 if right >= x0 and left <= x1 else min(abs(left - x1), abs(x0 - right))
        dy = 0.0 if y0 <= ay <= y1 else min(abs(ay - y0), abs(ay - y1))
        return math.hypot(dx, dy)
    if abs(ax - bx) < 0.5:
        top, bottom = min(ay, by), max(ay, by)
        dy = 0.0 if bottom >= y0 and top <= y1 else min(abs(top - y1), abs(y0 - bottom))
        dx = 0.0 if x0 <= ax <= x1 else min(abs(ax - x0), abs(ax - x1))
        return math.hypot(dx, dy)
    return float("inf")


def expanded_box(node: dict, margin: float = 0.0) -> tuple[float, float, float, float]:
    return (node["x"] - margin, node["y"] - margin,
            node["x"] + node["width"] + margin, node["y"] + node["height"] + margin)


def runs_along_border(node: dict, p: Point, q: Point) -> bool:
    x, y, right, bottom = expanded_box(node)
    return ((abs(p[1] - q[1]) < 0.5 and min(abs(q[1] - y), abs(q[1] - bottom)) < 1.5)
            or (abs(p[0] - q[0]) < 0.5 and min(abs(q[0] - x), abs(q[0] - right)) < 1.5))


def edge_segments(points: list[Point]) -> list[Segment]:
    return [(p, q) for p, q in zip(points, points[1:]) if p != q]


def segment_overlap(first: Segment, second: Segment) -> float:
    for axis in (0, 1):
        other = 1 - axis
        p, q = first
        r, s = second
        if max(p[other], q[other], r[other], s[other]) - min(p[other], q[other], r[other], s[other]) < 0.5:
            return min(max(p[axis], q[axis]), max(r[axis], s[axis])) - max(min(p[axis], q[axis]), min(r[axis], s[axis]))
    return 0


def segments_cross(first: Segment, second: Segment) -> bool:
    # Only count an intersection inside both segments. Forks join at a bend.
    (ax, ay), (bx, by) = first
    (cx, cy), (dx, dy) = second
    if abs(ay - by) >= 0.5:
        ax, ay, bx, by, cx, cy, dx, dy = cx, cy, dx, dy, ax, ay, bx, by
    return (abs(ay - by) < 0.5 and abs(cx - dx) < 0.5
            and min(ax, bx) < cx < max(ax, bx) and min(cy, dy) < ay < max(cy, dy))


def route_crossings(points: list[Point], other_points: list[Point]) -> int:
    other_segments = edge_segments(other_points)
    return sum(segments_cross(a, b) for a in edge_segments(points) for b in other_segments)


def segment_hits_box(p: tuple[float, float], q: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = box
    ax, ay = p
    bx, by = q
    if abs(ay - by) < 0.5:
        return y0 < ay < y1 and min(ax, bx) < x1 and max(ax, bx) > x0
    if abs(ax - bx) < 0.5:
        return x0 < ax < x1 and min(ay, by) < y1 and max(ay, by) > y0
    return False


def segment_hits_node(p: Point, q: Point, node: dict, *, inset: float) -> bool:
    if node["kind"] != "decision":
        return segment_hits_box(p, q, expanded_box(node, -inset))
    cx, cy = center(node)
    # Normalized distance to the diamond's center is piecewise linear along the
    # segment, with turns only where it crosses the center's horizontal or vertical axis.
    dx, dy = q[0] - p[0], q[1] - p[1]
    samples = [0.0, 1.0]
    for origin, delta, middle in ((p[0], dx, cx), (p[1], dy, cy)):
        if delta:
            fraction = (middle - origin) / delta
            if 0 < fraction < 1:
                samples.append(fraction)
    half_width, half_height = node["width"] / 2, node["height"] / 2
    # Express the same pixel inset as for rectangles in the diamond's normalized coordinates.
    inner_limit = 1 - inset * math.hypot(1 / half_width, 1 / half_height)
    return any(abs(p[0] + t * dx - cx) / half_width + abs(p[1] + t * dy - cy) / half_height < inner_limit
               for t in samples)


def port_issues(layout: dict, edge: dict, points: list[Point]):
    """Apply direction and clearance rules to diamond tips and rectangle side ports."""
    if len(points) < 2:
        return
    for end, sign in (("from", 1), ("to", -1)):
        node = layout["positions"][edge[end]]
        path = points[::sign]
        tip, neighbor = path[:2]
        side = port_side_of(node, tip)
        if side is None:
            continue
        nx, ny = PORT_NORMALS[side]
        dx, dy = neighbor[0] - tip[0], neighbor[1] - tip[1]
        along, cross = dx * nx + dy * ny, abs(dx * ny - dy * nx)
        if node["kind"] == "decision":
            if along < DECISION_PORT_CLEARANCE - 0.05 or cross >= 0.5:
                yield "decision-port-direction", edge[end]
            if any(segment_hits_node(p, q, node, inset=-DECISION_CLEARANCE)
                   for p, q in zip(path[1:], path[2:])):
                yield "decision-port-clearance", edge[end]
        elif along <= 0.5 or cross >= 0.5:
            # Never leave or enter a rectangle sideways along its border.
            yield "port-direction", edge[end]


def on_border(box: dict, point: tuple[float, float]) -> bool:
    x, y = point
    if box["kind"] == "decision":
        cx, cy = center(box)
        return abs(abs(x - cx) / (box["width"] / 2) + abs(y - cy) / (box["height"] / 2) - 1) < 0.14
    return (abs(x - box["x"]) < 1.0 and box["y"] - 1 <= y <= box["y"] + box["height"] + 1 or
            abs(x - box["x"] - box["width"]) < 1.0 and box["y"] - 1 <= y <= box["y"] + box["height"] + 1 or
            abs(y - box["y"]) < 1.0 and box["x"] - 1 <= x <= box["x"] + box["width"] + 1 or
            abs(y - box["y"] - box["height"]) < 1.0 and box["x"] - 1 <= x <= box["x"] + box["width"] + 1)


def boxes_overlap(left: tuple[float, float, float, float], right: tuple[float, float, float, float], margin: float = 0.0) -> bool:
    return left[0] < right[2] + margin and right[0] < left[2] + margin and left[1] < right[3] + margin and right[1] < left[3] + margin
