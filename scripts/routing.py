"""Assign ports and route orthogonal connectors."""
from __future__ import annotations

import math

from .geometry import (
    DECISION_CLEARANCE, DECISION_PORT_CLEARANCE, PORT_NORMALS, Point, anchor, anchor_candidates,
    anchor_side, center, edge_segments, expanded_box, has_short_approach_dogleg, port_issues,
    port_points, port_side_of, route_crossings, runs_along_border, segment_hits_node, segment_overlap,
    segment_rect_distance, simplify_route,
)


EDGE_STYLE = {
    "flow": ("#64748b", "", "arrow"), "request": ("#2563eb", "", "arrowBlue"),
    "response": ("#2563eb", "7 5", "arrowBlue"), "return": ("#64748b", "7 5", "arrow"),
    "dependency": ("#b45309", "7 5", "arrowAmber"), "external": ("#7c3aed", "7 5", "arrowPurple"),
}


def preferred_port_side(source: dict, target: dict, direction: str, automatic: bool) -> str | None:
    """Keep cross-column connections on facing left/right sides in automatic layouts."""
    if not automatic or source["kind"] == "decision" or target["kind"] == "decision":
        return None
    if source["column"] == target["column"]:
        return None
    forward = target["column"] > source["column"]
    if direction == "out":
        return "right" if forward else "left"
    return "left" if forward else "right"


def pick_port(box: dict, target: tuple[float, float], used: dict[str, set[str]], direction: str,
              preferred: str | None = None) -> str:
    """Prefer the port that faces the target, but keep in-edges and out-edges apart.

    Prefer separate tips for decision outcomes while free tips remain.
    """
    opposite = "out" if direction == "in" else "in"
    candidates = anchor_candidates(box, target)
    if preferred:
        candidates = [c for c in candidates if c[0] == preferred] + [c for c in candidates if c[0] != preferred]
    if box["kind"] == "decision" and direction == "out":
        candidates.sort(key=lambda candidate: bool(used.get(candidate[0])))
    for side, _ in candidates:
        if opposite not in used.setdefault(side, set()):
            used[side].add(direction)
            return side
    preferred = preferred or anchor_side(box, target)
    used.setdefault(preferred, set()).add(direction)
    return preferred


def port_plan(layout: dict, pairs: dict | None = None) -> dict[int, tuple[str, str]]:
    """Choose sides for automatic edges while respecting explicit routes."""
    cached = None if pairs else layout.get("_port_plan")
    if cached is not None:
        return cached
    positions = layout["positions"]
    edges = layout["spec"].get("edges", [])
    automatic = not layout.get("fixed") and not layout["spec"].get("_legacy_swimlane")
    used: dict[str, dict[str, set[str]]] = {}
    plan: dict[int, tuple[str, str]] = {}
    for edge in edges:
        points = edge.get("route")
        if not points:
            continue
        source = positions.get(edge.get("from"))
        target = positions.get(edge.get("to"))
        if source and len(points) >= 1:
            side = port_side_of(source, (float(points[0][0]), float(points[0][1])))
            if side:
                used.setdefault(edge["from"], {}).setdefault(side, set()).add("out")
        if target and len(points) >= 2:
            side = port_side_of(target, (float(points[-1][0]), float(points[-1][1])))
            if side:
                used.setdefault(edge["to"], {}).setdefault(side, set()).add("in")

    def priority(edge: dict) -> tuple:
        if id(edge) in layout.get("aligned_edges", ()):
            return 0, 0
        source, target = positions.get(edge.get("from")), positions.get(edge.get("to"))
        if pairs and id(edge) in pairs:
            return 1, -1
        if source and target and source["kind"] == "decision":
            return 1, abs(center(target)[1] - center(source)[1])
        return 2, 0

    for edge in sorted(edges, key=priority):
        if edge.get("route"):
            continue
        source = positions.get(edge.get("from"))
        target = positions.get(edge.get("to"))
        if not source or not target:
            continue
        start, end = pairs[id(edge)] if pairs and id(edge) in pairs else (
            preferred_port_side(source, target, "out", automatic),
            preferred_port_side(source, target, "in", automatic))
        start_side = pick_port(source, center(target), used.setdefault(edge["from"], {}), "out", start)
        end_side = pick_port(target, center(source), used.setdefault(edge["to"], {}), "in", end)
        plan[id(edge)] = (start_side, end_side)
    if not pairs:
        layout["_port_plan"] = plan
    return plan


def route_score(layout: dict, edge: dict, points: list[Point]) -> tuple[float, int]:
    positions = layout["positions"]
    segments = list(zip(points, points[1:]))
    score = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in segments) + max(0, len(points) - 2) * 7
    # A tiny stub in front of a port reads as a kink; prefer a balanced turn between the boxes.
    terminal = segments if len(segments) <= 2 else (segments[0], segments[-1])
    for p, q in terminal:
        length = math.hypot(q[0] - p[0], q[1] - p[1])
        if 0 < length < 24:
            score += (24 - length) * 6
    collisions = sum(any(segment_rect_distance(p, q, caption) < 2 for p, q in segments)
                     for caption in layout["captions"])
    for p, q in segments:
        if p[1] == q[1] and any(min(abs(p[1] - y), abs(p[1] - y - h)) < 6
                                 for y, h in layout["lane_boxes"].values()):
            score += 60
    for node_id in {edge.get("from"), edge.get("to")}:
        node = positions.get(node_id)
        if not node:
            continue
        if any(segment_hits_node(p, q, node, inset=3) for p, q in zip(points, points[1:])):
            collisions += 1
    for node_id, node in positions.items():
        if node_id in {edge.get("from"), edge.get("to")}:
            continue
        near = expanded_box(node, 10)
        for p, q in zip(points, points[1:]):
            distance = segment_rect_distance(p, q, near)
            if distance < 0.5:
                collisions += 1
                break
            if distance < 12:
                score += (12 - distance) * 45
    return score, collisions


def straight_clear(a: dict, b: dict, start: tuple[float, float], end: tuple[float, float]) -> bool:
    """True when a single orthogonal segment connects the two borders without entering a box."""
    if abs(start[0] - end[0]) > 1e-6 and abs(start[1] - end[1]) > 1e-6:
        return False
    return not any(segment_hits_node(start, end, node, inset=2) for node in (a, b))


def x_route_channels(layout: dict, start_x: float, end_x: float) -> list[float]:
    channels = {24.0, (start_x + end_x) / 2, start_x - 18, start_x + 18, end_x - 18, end_x + 18}
    for node in layout["positions"].values():
        channels.update((node["x"] - 18, node["x"] + node["width"] + 18))
    return sorted(x for x in channels if 12 <= x <= layout["width"] - 12)


def outside_port(node: dict, point: Point) -> Point:
    """Provide space for a turn in front of a port along the port normal."""
    side = port_side_of(node, point)
    x, y = point
    dx, dy = PORT_NORMALS.get(side, (0, 0))
    return x + 32 * dx, y + 32 * dy


def route_detours(layout: dict, start: Point, end: Point) -> list[list[Point]]:
    # The endpoint coordinates themselves are not channels: a channel that equals
    # start or end collapses the detour into a straight line through the endpoint box.
    y_channels = {(start[1] + end[1]) / 2, start[1] - 18, start[1] + 18, end[1] - 18, end[1] + 18}
    for y, h in layout["lane_boxes"].values():
        y_channels.add(y + h + layout["lane_gap"] / 2)
    for node in layout["positions"].values():
        y_channels.update((node["y"] - 18, node["y"] + node["height"] + 18))
    return [
        [start, (channel, start[1]), (channel, end[1]), end]
        for channel in x_route_channels(layout, start[0], end[0])
    ] + [
        [start, (start[0], channel), (end[0], channel), end]
        for channel in sorted(y_channels) if 12 <= channel <= layout["height"] - 12
    ]


def route_candidates(layout: dict, edge: dict, start: Point, end: Point, detour: bool):
    """Direct, elbow and channel paths, optionally with a protected turn at each port."""
    a, b = layout["positions"][edge["from"]], layout["positions"][edge["to"]]
    if straight_clear(a, b, start, end):
        yield [start, end]
    for corner in ((start[0], end[1]), (end[0], start[1])):
        yield simplify_route([start, corner, end])
    for path in route_detours(layout, start, end):
        yield simplify_route(path)
    if not detour:
        return
    departure, approach = outside_port(a, start), outside_port(b, end)
    if not all(0 <= x <= layout["width"] and 0 <= y <= layout["height"] for x, y in (departure, approach)):
        return
    for corner in ((departure[0], approach[1]), (approach[0], departure[1])):
        yield simplify_route([start, departure, corner, approach, end])
    # Include balanced outer channels for U-turns as well as the tighter
    # 18-unit channels needed between nearby obstacles.
    for axis in (0, 1):
        if departure[axis] == approach[axis]:
            continue
        for channel in (departure[axis], approach[axis]):
            p, q = list(start), list(end)
            p[axis] = q[axis] = channel
            yield simplify_route([start, p, q, end])
    for path in route_detours(layout, departure, approach):
        yield simplify_route([start, *path, end])


def auto_route(layout: dict, edge: dict, start: Point, end: Point, occupied: list[tuple[dict, list[Point]]]) -> list[Point]:
    has_decision = any(layout["positions"][edge[key]]["kind"] == "decision" for key in ("from", "to"))
    candidates = route_candidates(layout, edge, start, end, has_decision)
    return min((points for points in candidates if len(points) >= 2),
               key=lambda points: occupied_route_score(layout, edge, points, occupied),
               default=[start, end])


def edge_style(layout: dict, edge: dict) -> tuple[str, str, str]:
    kind = edge.get("kind", "flow")
    positions = layout["positions"]
    if edge.get("ext") or any(positions[edge[end]].get("lane") == "ext" for end in ("from", "to")):
        kind = "external"
    elif edge.get("dash"):
        kind = "return"
    color, dash, marker = EDGE_STYLE.get(kind, EDGE_STYLE["flow"])
    return edge.get("color", color), dash, marker


def shared_trunk(layout: dict, edge: dict, other: dict) -> bool:
    return (edge["from"] == other["from"] and edge["to"] != other["to"]
            and layout["positions"][edge["from"]]["kind"] != "decision"
            and edge.get("kind", "flow") == other.get("kind", "flow")
            and (edge.get("label") or "") == (other.get("label") or "")
            and not edge_style(layout, edge)[1] and edge_style(layout, edge) == edge_style(layout, other))


def routes_overlap(layout: dict, edge: dict, points: list[Point], other: dict, other_points: list[Point]) -> bool:
    first, second = edge_segments(points), edge_segments(other_points)
    # A fork may share a prefix. Once either route turns away, they must stay distinct.
    prefix = 0
    if shared_trunk(layout, edge, other):
        for a, b in zip(first, second):
            if a[0] != b[0] or segment_overlap(a, b) <= 0.5:
                break
            prefix += 1
            if a[1] != b[1]:
                break
    return any(segment_overlap(a, b) > 0.5 for i, a in enumerate(first) for j, b in enumerate(second)
               if i != j or i >= prefix)


def decision_branches_too_close(layout: dict, edge: dict, points: list[Point],
                                other: dict, other_points: list[Point]) -> bool:
    if edge["from"] != other["from"] or layout["positions"][edge["from"]]["kind"] != "decision":
        return False
    for (p, q) in edge_segments(points):
        for (r, s) in edge_segments(other_points):
            for axis in (0, 1):
                cross_axis = 1 - axis
                offset = abs(p[cross_axis] - r[cross_axis])
                if not 0.5 <= offset < DECISION_CLEARANCE:
                    continue
                if abs(p[cross_axis] - q[cross_axis]) >= 0.5 or abs(r[cross_axis] - s[cross_axis]) >= 0.5:
                    continue
                overlap = min(max(p[axis], q[axis]), max(r[axis], s[axis])) - max(min(p[axis], q[axis]), min(r[axis], s[axis]))
                if overlap >= DECISION_PORT_CLEARANCE:
                    return True
    return False


def occupied_route_score(layout: dict, edge: dict, points: list[Point],
                         occupied: list[tuple[dict, list[Point]]]) -> tuple[int, int, int, bool, int, float]:
    score, collisions = route_score(layout, edge, points)
    p, q = points[-2:]
    port_problem_count = sum(1 for _ in port_issues(layout, edge, points))
    port_problem_count += int(runs_along_border(layout["positions"][edge["to"]], p, q))
    short = math.dist(p, q) < 12 or has_short_approach_dogleg(points)
    overlap = sum(routes_overlap(layout, edge, points, other, path)
                  or decision_branches_too_close(layout, edge, points, other, path)
                  for other, path in occupied)
    crossings = sum(route_crossings(points, path) for _, path in occupied)
    return collisions, port_problem_count, overlap, short, crossings, score


def branch_groups(layout: dict, ports: dict[int, tuple[str, str]]) -> dict[int, list[dict]]:
    """Group solid branches that can intentionally share a source port and trunk."""
    positions = layout["positions"]
    groups = {}
    for edge in layout["spec"].get("edges", []):
        sides = ports.get(id(edge))
        if sides not in (("right", "left"), ("left", "right")):
            continue
        source, target = positions[edge["from"]], positions[edge["to"]]
        color, dash, marker = edge_style(layout, edge)
        if dash or source["lane"] != target["lane"] or source["kind"] == "decision":
            continue
        group = (edge["from"], sides[0], target["column"], edge.get("kind", "flow"), str(color), marker, str(edge.get("label") or ""))
        groups.setdefault(group, []).append(edge)
    return {id(edge): group for group in groups.values()
            if len(group) > 1 and len({edge["to"] for edge in group}) == len(group) for edge in group}


def align_incoming_ports(layout: dict, ports: dict, endpoints: dict, edges: list[dict]) -> None:
    """Keep straight arrivals at their source coordinate where the border has room."""
    positions = layout["positions"]
    target = positions[edges[0]["to"]]
    side = ports[id(edges[0])][1]
    axis = int(side in ("left", "right"))
    x, y = port_points(target)[side]
    midpoint = (x, y)[axis]
    nx, ny = PORT_NORMALS[side]
    span = (target["height"] if axis else target["width"]) - 28
    lower, upper = midpoint - span / 2, midpoint + span / 2
    nominal = [endpoints[id(edge)][1][axis] for edge in edges]
    gap = nominal[1] - nominal[0]
    desired = [endpoints[id(edge)][0][axis] for edge in edges]
    assigned = {}

    def limits(index: int) -> tuple[float, float]:
        low = max([lower + index * gap]
                  + [slot + (index - i) * gap for i, slot in assigned.items() if i < index])
        high = min([upper - (len(edges) - 1 - index) * gap]
                   + [slot - (i - index) * gap for i, slot in assigned.items() if i > index])
        return low, high

    def point_at(slot: float) -> Point:
        return (x, slot) if axis else (slot, y)

    # Preserve existing straight arrivals first, then try the smallest changes.
    for index in sorted(range(len(edges)), key=lambda i: abs(desired[i] - nominal[i])):
        edge, slot = edges[index], desired[index]
        start_side, _ = ports[id(edge)]
        low, high = limits(index)
        if PORT_NORMALS[start_side] != (-nx, -ny) or not low <= slot <= high:
            continue
        start, end = endpoints[id(edge)][0], point_at(slot)
        if straight_clear(positions[edge["from"]], target, start, end) and route_score(layout, edge, [start, end])[1] == 0:
            assigned[index] = slot

    if assigned:
        for index, edge in enumerate(edges):
            if index not in assigned:
                low, high = limits(index)
                assigned[index] = min(max(nominal[index], low), high)
            endpoints[id(edge)][1] = point_at(assigned[index])


def automatic_endpoints(layout: dict, edges: list[dict], ports: dict, branches: dict, explicit: list) -> dict[int, list[Point]]:
    positions = layout["positions"]
    claims, reserved, endpoints = {}, {}, {}
    incoming = []
    for edge, path in explicit:
        for key, point in zip(("from", "to"), (path[0], path[-1])):
            side = port_side_of(positions[edge[key]], point)
            if side:
                reserved.setdefault((edge[key], side), []).append(point)
    for edge in edges:
        if id(edge) not in ports:
            continue
        endpoints[id(edge)] = [None, None]
        for end, (key, side) in enumerate(zip(("from", "to"), ports[id(edge)])):
            group = branches.get(id(edge)) if end == 0 else None
            claims.setdefault((edge[key], side), {}).setdefault(id(group or edge), []).append((edge, end))
    for (node_id, side), groups in claims.items():
        node = positions[node_id]
        midpoint = port_points(node)[side]
        axis = int(side in ("left", "right"))
        ordered = sorted(groups.values(), key=lambda group: sum(
            center(positions[edge["from" if end else "to"]])[axis] for edge, end in group) / len(group))
        span = max(0, node["height" if axis else "width"] - 28)
        count = len(ordered)
        step = min(22, span / max(count - 1, 1))
        taken = [point[axis] for point in reserved.get((node_id, side), [])]
        slots = [midpoint[axis] + (i - (count - 1) / 2) * step for i in range(count)]
        if taken and span:
            # Keep as much clearance as the side allows around fixed endpoints.
            pool = [midpoint[axis] + span * (i / 100 - .5) for i in range(101)]
            allocated = []
            for slot in slots:
                value = min(pool, key=lambda candidate: (
                    max(0, 14 - min(abs(candidate - used) for used in taken)), abs(candidate - slot)))
                allocated.append(value)
                taken.append(value)
            slots = sorted(allocated)
        for group, value in zip(ordered, slots):
            point = midpoint
            if node["kind"] != "decision":
                point = (midpoint[0], value) if axis else (value, midpoint[1])
            for edge, end in group:
                endpoints[id(edge)][end] = point
        if node["kind"] != "decision" and count > 1 and span and not taken and all(group[0][1] for group in ordered):
            incoming.append([group[0][0] for group in ordered])
    for incoming_edges in incoming:
        align_incoming_ports(layout, ports, endpoints, incoming_edges)
    return endpoints


def alternative_ports(layout: dict, node_id: str, current: Point, occupied: list, *, incoming=False):
    """Keep the original slot or use an unclaimed side. Never displace a pinned endpoint."""
    node = layout["positions"][node_id]
    yield current
    taken = []
    claimed = {port_side_of(node, current)}
    for other, path in occupied:
        for key, tip in (("from", path[0]), ("to", path[-1])):
            if other[key] == node_id:
                taken.append(tip)
                claimed.add(port_side_of(node, tip))
    for side, point in port_points(node).items():
        if side not in claimed:
            yield point
    if (incoming and node["kind"] == "decision" and len(taken) >= 4
            and all(tip in taken for tip in port_points(node).values())):
        # A fifth relation cannot use a distinct vertex. Reserve the four tips
        # for existing connections and land vertically halfway along a slope.
        cx, cy = center(node)
        for dx in (-1, 1):
            for dy in (-1, 1):
                point = (cx + dx * node["width"] / 4, cy + dy * node["height"] / 4)
                if all(math.dist(tip, point) >= 16 for tip in taken):
                    yield point


def round_trip_ports(layout: dict, edges: list[dict]) -> dict[int, tuple[str, str]]:
    """Reserve complementary elbows before unrelated edges claim the facing ports."""
    directed = {(e["from"], e["to"]) for e in edges if not e.get("route")}
    pairs = {}
    for edge in edges:
        if edge.get("route") or (edge["to"], edge["from"]) not in directed:
            continue
        a, b = layout["positions"][edge["from"]], layout["positions"][edge["to"]]
        ax, ay = center(a)
        bx, by = center(b)
        if (abs(ax - bx) >= (a["width"] + b["width"]) / 2 + 12 and
                abs(ay - by) >= (a["height"] + b["height"]) / 2 + 12):
            pairs[id(edge)] = ("right" if ax < bx else "left", "top" if ay < by else "bottom")
    return pairs


def repair_routes(layout: dict, paths: list[tuple[dict, list[Point]]]) -> None:
    """Revisit conflicts against the whole drawing, including later and pinned routes.

    Each replacement changes only one path, so its score against all others
    gives the exact change in collision, overlap and crossing counts. Keep
    successful initial routes intact. Try secondary paths before main paths.
    """
    order = sorted(range(len(paths)), key=lambda i: (
        paths[i][0].get("kind") not in {"return", "response", "dependency"},
        id(paths[i][0]) in layout["aligned_edges"], -i))
    for _ in range(3):
        changed = False
        for index in order:
            edge, current = paths[index]
            if edge.get("route"):
                continue
            others = paths[:index] + paths[index + 1:]
            score = occupied_route_score(layout, edge, current, others)
            if not any(score[:5]):
                continue
            best, best_score = current, score
            seen = {tuple(current)}
            for start in alternative_ports(layout, edge["from"], current[0], others):
                for end in alternative_ports(layout, edge["to"], current[-1], others, incoming=True):
                    penalty = 36 * ((start != current[0]) + (end != current[-1]))
                    for path in route_candidates(layout, edge, start, end, True):
                        if len(path) < 2 or tuple(path) in seen:
                            continue
                        seen.add(tuple(path))
                        if any(port_issues(layout, edge, path)):
                            continue
                        candidate = occupied_route_score(layout, edge, path, others)
                        candidate = (*candidate[:5], candidate[-1] + penalty)
                        if candidate < best_score:
                            best, best_score = path, candidate
            if best_score[:5] < score[:5]:
                paths[index] = edge, best
                changed = True
        if not changed:
            break


def automatic_routes(layout: dict) -> dict[int, list[Point]]:
    cached = layout.get("_automatic_routes")
    if cached is not None:
        return cached
    positions = layout["positions"]
    edges = [edge for edge in layout["spec"]["edges"] if edge.get("from") in positions and edge.get("to") in positions]
    plans = [port_plan(layout)]
    pairs = round_trip_ports(layout, edges)
    if pairs:
        alternative = port_plan(layout, pairs)
        if alternative != plans[0]:
            plans.append(alternative)

    def total_score(paths):
        scores = [occupied_route_score(layout, edge, path, paths[:i])
                  for i, (edge, path) in enumerate(paths) if not edge.get("route")]
        return tuple(sum(values) for values in zip(*scores))

    # Rebuilding all routes lets a forward path move to free a shorter return.
    def scored_routes(order, ports):
        paths = route_plan(layout, order, ports)
        return total_score(paths), paths

    score, best = min((scored_routes(edges, ports) for ports in plans), key=lambda item: item[0])
    if any(score[:5]):
        # Equal-height fan-outs and merges have ambiguous slot order. Try the
        # other tie-break and routing order without reordering the source spec.
        reverse = edges[::-1]
        for ports in plans:
            alternative_score, alternative = scored_routes(reverse, ports)
            if alternative_score < score:
                score, best = alternative_score, alternative
    routes = {id(edge): path for edge, path in best if not edge.get("route")}
    layout["_automatic_routes"] = routes
    return routes


def route_plan(layout: dict, edges: list[dict], ports: dict) -> list[tuple[dict, list[Point]]]:
    groups = branch_groups(layout, ports)
    occupied = [(edge, [tuple(map(float, point)) for point in edge["route"]]) for edge in edges if edge.get("route")]
    endpoints = automatic_endpoints(layout, edges, ports, groups, occupied)
    routes = {}
    for edge in sorted(edges, key=lambda edge: id(edge) not in layout.get("aligned_edges", ())):
        if id(edge) not in endpoints or id(edge) in routes:
            continue
        group = groups.get(id(edge))
        if group:
            start_x = endpoints[id(edge)][0][0]
            nearest_end_x = min((endpoints[id(branch)][1][0] for branch in group), key=lambda x: abs(x - start_x))
            left, right = sorted((start_x, nearest_end_x))
            candidates = []
            for channel in x_route_channels(layout, start_x, nearest_end_x):
                if not left + 12 <= channel <= right - 12:
                    continue
                paths = []
                crossings = 0
                for branch in group:
                    start, end = endpoints[id(branch)]
                    path = simplify_route([start, (channel, start[1]), (channel, end[1]), end])
                    score = occupied_route_score(layout, branch, path, occupied)
                    if any(score[:4]):
                        break
                    crossings += score[4]
                    paths.append((branch, path))
                else:
                    candidates.append((crossings, paths))
            if candidates:
                _, paths = min(candidates, key=lambda candidate: candidate[0])
                routes.update((id(branch), path) for branch, path in paths)
                occupied.extend(paths)
        if id(edge) not in routes:
            path = auto_route(layout, edge, *endpoints[id(edge)], occupied)
            routes[id(edge)] = path
            occupied.append((edge, path))
    repair_routes(layout, occupied)
    return occupied


def route(layout: dict, edge: dict) -> list[tuple[float, float]]:
    if edge.get("route"):
        return [tuple(map(float, point)) for point in edge["route"]]
    if not layout.get("fixed") and not layout["spec"].get("_legacy_swimlane"):
        return automatic_routes(layout)[id(edge)]
    a, b = layout["positions"][edge["from"]], layout["positions"][edge["to"]]
    ac, bc = center(a), center(b)
    sides = port_plan(layout).get(id(edge))
    if sides:
        start, end = port_points(a)[sides[0]], port_points(b)[sides[1]]
    else:
        start, end = anchor(a, bc), anchor(b, ac)
    if a["kind"] == "decision" or b["kind"] == "decision":
        return auto_route(layout, edge, start, end, [])
    if straight_clear(a, b, start, end):
        return [start, end]
    start_side, end_side = sides if sides else (anchor_side(a, bc), anchor_side(b, ac))
    vertical_start = start_side in ("top", "bottom")
    vertical_end = end_side in ("top", "bottom")
    if vertical_start and vertical_end:
        mid = (start[1] + end[1]) / 2
        return [start, (start[0], mid), (end[0], mid), end]
    if not vertical_start and not vertical_end:
        if b["x"] < a["x"] - 2:
            gap_left, gap_right = b["x"] + b["width"], a["x"]
            channel = (gap_left + gap_right) / 2 if gap_left < gap_right else max(a["x"] + a["width"], b["x"] + b["width"]) + 34
        else:
            channel = (start[0] + end[0]) / 2
        return [start, (channel, start[1]), (channel, end[1]), end]
    # One port is horizontal and the other vertical: turn once, and arrive perpendicular
    # to the port border so the last segment never runs along the target outline.
    if vertical_end:
        corner = (end[0], start[1])
    else:
        corner = (start[0], end[1])
    return [start, corner, end]


def visible_edge_paths(layout: dict) -> list[tuple[dict, list[Point]]]:
    positions = layout["positions"]
    return [(edge, route(layout, edge)) for edge in layout["spec"]["edges"]
            if edge.get("from") in positions and edge.get("to") in positions]
