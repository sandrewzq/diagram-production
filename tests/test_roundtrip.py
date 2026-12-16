#!/usr/bin/env python3
"""Dependency-free regression test for render -> extract -> render."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from random import Random


ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
CLASSLESS_SVG = """<html><body><h1>Unclassified figure</h1>
<svg viewBox="0 0 400 200"><rect x="10" y="10" width="90" height="40"/><text x="20" y="40">A</text></svg>
</body></html>
"""


def run(*args: str) -> str:
    result = subprocess.run(args, check=True, text=True, capture_output=True)
    return result.stdout


def roundtrip(work: Path, example: str) -> None:
    source = work / f"{Path(example).stem}-source.html"
    spec = work / f"{Path(example).stem}-extracted.json"
    rebuilt = work / f"{Path(example).stem}-rebuilt.html"
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(ROOT / "examples" / example), "-o", str(source), "--check")
    run(PYTHON, str(ROOT / "scripts/extract_svg.py"), str(source), "-o", str(spec))
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(rebuilt), "--check")
    result = run(PYTHON, str(ROOT / "scripts/verify_render.py"), str(source), str(rebuilt))
    if "result: MATCH" not in result:
        raise SystemExit(f"{example}: {result}")


def unrecognized(work: Path) -> None:
    source = work / "classless.html"
    spec = work / "classless.json"
    source.write_text(CLASSLESS_SVG, encoding="utf-8")
    result = subprocess.run([PYTHON, str(ROOT / "scripts/extract_svg.py"), str(source), "-o", str(spec)],
                            text=True, capture_output=True)
    if result.returncode != 2:
        raise SystemExit(f"classless extraction should exit 2, got {result.returncode}")
    if "incomplete" not in result.stdout:
        raise SystemExit(f"classless extraction should warn, got {result.stdout!r}")
    extracted = json.loads(spec.read_text(encoding="utf-8"))
    if extracted.get("type") != "unknown":
        raise SystemExit(f"classless extraction should record type unknown, got {extracted.get('type')!r}")
    if not extracted.get("_extraction_warnings"):
        raise SystemExit("classless extraction should record _extraction_warnings")


LEGACY_EXPECTATION = {"legacy-swimlane.json": True, "data-flow.json": False, "system-map.json": False}


def empty_spec(work: Path) -> None:
    spec = work / "empty.json"
    spec.write_text('{}', encoding="utf-8")
    result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(work / "empty.html"), "--check"],
                            text=True, capture_output=True)
    if result.returncode != 2:
        raise SystemExit(f"empty spec should exit 2, got {result.returncode}")
    if "defines no diagram elements" not in result.stdout:
        raise SystemExit(f"empty spec should warn, got {result.stdout!r}")


def adjacent_blocks(work: Path) -> None:
    """A decision without its own sub text must not inherit the next node's sub text."""
    spec = work / "adjacent.json"
    spec.write_text(json.dumps({
        "type": "swimlane", "title": "Adjacent blocks",
        "lanes": [{"id": "people", "name": "People"}],
        "nodes": [
            {"id": "ask", "column": 0, "lane": "people", "kind": "decision", "title": "Ready?"},
            {"id": "next", "column": 1, "lane": "people", "kind": "process", "title": "Carry on", "sub": "Borrowed wording"},
        ],
        "edges": [{"from": "ask", "to": "next", "label": "yes"}],
    }), encoding="utf-8")
    source = work / "adjacent-source.html"
    extracted = work / "adjacent-extracted.json"
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(source), "--check")
    run(PYTHON, str(ROOT / "scripts/extract_svg.py"), str(source), "-o", str(extracted))
    nodes = {node.get("title"): node for column in json.loads(extracted.read_text(encoding="utf-8")).get("columns", [])
             for node in column.get("nodes", [])}
    if nodes.get("Ready?", {}).get("sub"):
        raise SystemExit(f"decision without sub inherited {nodes['Ready?']['sub']!r} from a later node")
    if nodes.get("Carry on", {}).get("sub") != "Borrowed wording":
        raise SystemExit(f"next node lost its own sub, got {nodes.get('Carry on', {}).get('sub')!r}")


def unnamed_lane(work: Path) -> None:
    """A lane with no visible name must not adopt the next lane's title."""
    spec = work / "lanes.json"
    spec.write_text(json.dumps({
        "type": "swimlane", "title": "Lane names",
        "lanes": [{"id": "a", "name": ""}, {"id": "b", "name": "Second lane", "sub": "with sub"}],
        "nodes": [{"id": "n1", "column": 0, "lane": "a", "title": "One"},
                  {"id": "n2", "column": 1, "lane": "b", "title": "Two"}],
        "edges": [{"from": "n1", "to": "n2"}],
    }), encoding="utf-8")
    source = work / "lanes-source.html"
    extracted = work / "lanes-extracted.json"
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(source), "--check")
    run(PYTHON, str(ROOT / "scripts/extract_svg.py"), str(source), "-o", str(extracted))
    lanes = json.loads(extracted.read_text(encoding="utf-8"))["lanes"]
    if lanes[0].get("name"):
        raise SystemExit(f"unnamed lane inherited {lanes[0]['name']!r} from the next lane")
    if lanes[1].get("name") != "Second lane":
        raise SystemExit(f"second lane lost its title, got {lanes[1].get('name')!r}")


def upward_edge_clears_boxes(work: Path) -> None:
    """A return edge between two stacked nodes must not be drawn through either box."""
    import re
    spec = work / "upward.json"
    spec.write_text(json.dumps({
        "type": "swimlane", "title": "Upward edge",
        "lanes": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}],
        "columns": [
            {"lane": "a", "nodes": [{"id": "back", "title": "Return factor", "column": 1}]},
            {"lane": "b", "nodes": [{"id": "verify", "title": "Verify", "column": 1}]},
        ],
        "edges": [{"from": "verify", "to": "back", "label": "return", "kind": "return", "dash": True}],
    }), encoding="utf-8")
    html = work / "upward.html"
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(html), "--check")
    markup = html.read_text(encoding="utf-8")
    boxes = [(float(m[1]), float(m[2]), float(m[1]) + float(m[3]), float(m[2]) + float(m[4]))
             for m in re.finditer(r'class="node [^"]*" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', markup)]
    path = re.search(r'<path class="edge"[^>]*\sd="([^"]+)"', markup)
    if not path or len(boxes) < 2:
        raise SystemExit("upward edge case did not render a node-to-node edge")
    points: list[tuple[float, float]] = []
    cursor = (0.0, 0.0)
    for command, raw in re.findall(r'([MLHVZmlhvz])([^MLHVZmlhvz]*)', path.group(1)):
        values = [float(value) for value in re.findall(r'-?\d+\.?\d*', raw)]
        if command in "Mm":
            for i in range(0, len(values) - 1, 2):
                cursor = (values[i], values[i + 1])
                points.append(cursor)
        elif command in "Ll":
            for i in range(0, len(values) - 1, 2):
                cursor = (values[i], values[i + 1])
                points.append(cursor)
        elif command in "Hh":
            for value in values:
                cursor = (value, cursor[1])
                points.append(cursor)
        elif command in "Vv":
            for value in values:
                cursor = (cursor[0], value)
                points.append(cursor)
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        for x0, y0, x1, y1 in boxes:
            if abs(ay - by) < 0.5 and y0 + 2 < ay < y1 - 2 and min(ax, bx) < x1 - 2 and max(ax, bx) > x0 + 2:
                raise SystemExit(f"upward edge runs through a node box at y={ay}")
            if abs(ax - bx) < 0.5 and x0 + 2 < ax < x1 - 2 and min(ay, by) < y1 - 2 and max(ay, by) > y0 + 2:
                raise SystemExit(f"upward edge runs through a node box at x={ax}")


def clipping_edge_is_reported(work: Path) -> None:
    """A route that cuts through an endpoint box must be reported by --check."""
    spec = work / "clipping.json"
    spec.write_text(json.dumps({
        "type": "swimlane", "title": "Clipping route",
        "lanes": [{"id": "a", "name": "A", "y": 0, "height": 700}],
        "nodes": [
            {"id": "top", "column": 0, "lane": "a", "title": "Top", "x": 100, "y": 100},
            {"id": "low", "column": 0, "lane": "a", "title": "Low", "x": 100, "y": 400},
        ],
        "edges": [{"from": "low", "to": "top", "route": [[220, 400], [220, 130], [220, 100]]}],
    }), encoding="utf-8")
    result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(work / "clipping.html"), "--check"],
                            text=True, capture_output=True)
    if "edge-through-node" not in result.stdout:
        raise SystemExit(f"a route through an endpoint box should be reported, got {result.stdout!r}")


def decision_outcomes_use_separate_tips(work: Path) -> None:
    """The first forward outcome stays on the main row and the other uses its own tip."""
    import xml.etree.ElementTree as ET

    spec = work / "decision-outcomes.json"
    output = spec.with_suffix(".html")
    fixture = {
        "type": "process",
        "nodes": [
            {"id": "input", "column": 0, "width": 214},
            {"id": "check", "column": 1, "kind": "decision", "width": 218, "height": 108},
            {"id": "record", "column": 2, "kind": "state", "width": 216},
            {"id": "review", "column": 2, "width": 216},
        ],
        "edges": [
            {"from": "input", "to": "check"},
            {"from": "check", "to": "record", "label": "Missing items"},
            {"from": "check", "to": "review", "label": "Complete"},
        ],
    }
    for main_is_lower in (False, True):
        if main_is_lower:
            fixture["edges"][1:] = reversed(fixture["edges"][1:])
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
        markup = output.read_text(encoding="utf-8")
        diagram = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
        diamond = diagram.find("./polygon[@class='node decision']")
        top, right, bottom, left = [point.split(",") for point in diamond.attrib["points"].split()]
        incoming, main, branch = [element.attrib["d"].split() for element in diagram.findall("./path[@class='edge']")]
        if incoming[3:] != ["H", left[0]] or incoming[2] != left[1] or main[1:4] != [*right, "H"] or len(main) != 5:
            raise SystemExit(f"decision and its main flow should align: {incoming}, {main}")
        branch_tip = top if main_is_lower else bottom
        if branch[3::2] != ["V", "H"] or branch[1:3] != branch_tip:
            raise SystemExit(f"the secondary outcome should leave through a separate tip: {branch}")


def clipping_decision_edge_is_reported(work: Path) -> None:
    """An explicit route through either endpoint diamond fails validation."""
    spec = work / "clipping-decision.json"
    route = [[400, 250], [380, 250], [380, 352], [500, 352]]
    fixture = {
        "type": "process",
        "lanes": [{"id": "main", "name": "Main", "height": 360}],
        "nodes": [
            {"id": "check", "kind": "decision", "x": 200, "y": 200, "width": 200, "height": 100},
            {"id": "review", "x": 500, "y": 313},
        ],
        "edges": [],
    }
    for source, target, path in (("check", "review", route), ("review", "check", route[::-1])):
        fixture["edges"] = [{"from": source, "to": target, "route": path, "label": "Review"}]
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "--check"],
                                text=True, capture_output=True)
        if result.returncode != 1 or f"edge-through-node: {source} -> {target} clips check" not in result.stdout:
            raise SystemExit(f"expected a clipping diagnostic for the diamond, got {result.stdout!r}")


def parallel_forward_paths_align(work: Path) -> None:
    """A branch with a one-to-one follow-up shares a row even outside the main path."""
    import xml.etree.ElementTree as ET

    spec = work / "parallel-paths.json"
    output = spec.with_suffix(".html")
    fixture = {
        "type": "process",
        "nodes": [
            {"id": "choose", "column": 0, "kind": "decision", "height": 96},
            {"id": "a_lookup", "column": 1, "height": 90},
            {"id": "b_verify", "column": 1, "height": 90},
            {"id": "c_unknown", "column": 1, "height": 78},
            {"id": "a_lookup_result", "column": 2, "height": 106},
            {"id": "b_verify_result", "column": 2, "height": 106},
        ],
        "edges": [
            {"from": "choose", "to": "a_lookup", "label": "Lookup"},
            {"from": "choose", "to": "b_verify", "label": "Verify", "primary": True},
            {"from": "choose", "to": "c_unknown", "label": "Unknown"},
            {"from": "a_lookup", "to": "a_lookup_result"},
            {"from": "b_verify", "to": "b_verify_result"},
        ],
    }
    spec.write_text(json.dumps(fixture), encoding="utf-8")
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
    markup = output.read_text(encoding="utf-8")
    svg = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
    paths = [edge.attrib["d"].split() for edge in svg.findall("./path[@class='edge']")]
    lookup, verify = paths[-2:]
    if lookup[3::2] != ["H"] or verify[3::2] != ["H"] or float(lookup[2]) >= float(verify[2]):
        raise SystemExit(f"expected two straight paths on separate rows: {lookup}, {verify}")


def converging_edges_keep_straight_arrivals(work: Path) -> None:
    """Distinct ports at a merge can still line up with one or both source rows."""
    import xml.etree.ElementTree as ET

    spec = work / "straight-merge-arrivals.json"
    output = spec.with_suffix(".html")
    fixture = {
        "type": "process",
        "nodes": [
            {"id": "a_prepare", "column": 0, "height": 92},
            {"id": "b_review", "column": 0, "height": 92},
            {"id": "c_pending", "column": 0, "height": 76},
            {"id": "outcome", "column": 1, "kind": "state", "height": 111},
        ],
        "edges": [
            {"from": "a_prepare", "to": "outcome"},
            {"from": "b_review", "to": "outcome"},
        ],
    }
    for height, expected in ((111, (False, True)), (240, (True, True))):
        fixture["nodes"][-1]["height"] = height
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
        markup = output.read_text(encoding="utf-8")
        svg = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
        first, second = [edge.attrib["d"].split() for edge in svg.findall("./path[@class='edge']")]
        if tuple(path[3::2] == ["H"] for path in (first, second)) != expected:
            raise SystemExit(f"expected straight arrivals {expected} at height {height}: {first}, {second}")
        first_y = float(first[2] if len(first) == 5 else first[-3])
        if float(second[2]) - first_y < 22:
            raise SystemExit(f"the two arrivals should still have separate ports: {first}, {second}")


def chained_decisions_keep_their_primary_row(work: Path) -> None:
    """Stacked decisions and varying outcome sizes leave room for perpendicular routes."""
    import xml.etree.ElementTree as ET

    spec = work / "decision-chain.json"
    output = spec.with_suffix(".html")
    nodes = [
        ("verify", 0, "decision"), ("a_stop", 1, "state"), ("b_active", 1, "decision"),
        ("a_review", 2, "process"), ("b_deadline", 2, "decision"),
        ("a_extend", 3, "state"), ("b_keep", 3, "state"),
    ]
    main = {("verify", "b_active"), ("b_active", "b_deadline"), ("b_deadline", "b_keep")}
    edges = [
        ("verify", "a_stop", "Stop"), ("verify", "b_active", "Continue"),
        ("b_active", "a_review", "Review"), ("b_active", "b_deadline", "Proceed"),
        ("b_deadline", "a_extend", "Extend"), ("b_deadline", "b_keep", "Keep"),
    ]
    rng = Random(41)
    for case in range(24):
        fixture_nodes, fixture_edges = nodes[:], edges[:]
        primary = main
        mode = case % 4
        if mode in (1, 3):
            fixture_nodes.append(("c_escalate", 3, "state"))
            fixture_edges.append(("b_deadline", "c_escalate", "Escalate"))
        if mode == 1:
            fixture_nodes.extend((("aa_hold", 1, "state"), ("aa_pause", 2, "state")))
            fixture_edges.extend((("verify", "aa_hold", "Hold"), ("b_active", "aa_pause", "Pause")))
        if mode == 2:
            primary = {("verify", "a_stop"), ("b_active", "b_deadline"), ("b_deadline", "b_keep")}
        rng.shuffle(fixture_nodes)
        rng.shuffle(fixture_edges)
        fixture = {
            "type": "process",
            "nodes": [{"id": key, "column": column, "kind": kind,
                       "width": rng.randrange(150, 250), "height": rng.randrange(78, 125)}
                      for key, column, kind in fixture_nodes],
            "edges": [{"from": source, "to": target, "label": label,
                       **({"primary": True} if mode == 2 and (source, target) == ("verify", "a_stop") else {})}
                      for source, target, label in fixture_edges],
        }
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
        markup = output.read_text(encoding="utf-8")
        diagram = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
        paths = [element.attrib["d"].split() for element in diagram.findall("./path[@class='edge']")]
        primary_paths = [path for (source, target, _), path in zip(fixture_edges, paths)
                         if (source, target) in primary]
        if any(path[3::2] != ["H"] for path in primary_paths) or (mode != 2 and len({p[2] for p in primary_paths}) != 1):
            raise SystemExit(f"case {case} must keep the main path straight: {primary_paths}")


def tangent_decision_routes_are_reported(work: Path) -> None:
    """An edge can touch the right tip's outline without crossing its centerline."""
    spec = work / "tangent-decision.json"
    fixture = {
        "type": "process",
        "nodes": [
            {"id": "check", "kind": "decision", "x": 200, "y": 130, "width": 206, "height": 84},
            {"id": "upper", "x": 485, "y": 82, "height": 36},
            {"id": "lower", "x": 485, "y": 139},
        ],
        "edges": [
            {"from": "check", "to": "upper", "label": "Upper", "route": [[406, 172], [457, 172], [457, 100], [485, 100]]},
            {"from": "check", "to": "lower", "label": "Lower"},
        ],
    }
    bottom, corner, end = [303, 214], [394, 178], [485, 178]
    for tangent, departure in ((True, [[394, 214]]), (False, [[303, 230], [394, 230]])):
        fixture["edges"][1]["route"] = [bottom, *departure, corner, end]
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "--check"],
                                text=True, capture_output=True)
        if (result.returncode != 1 or "decision-port-clearance:" not in result.stdout
                or "decision-branches-too-close:" not in result.stdout
                or ("decision-port-direction:" in result.stdout) != tangent):
            raise SystemExit(f"expected diagnostics for a tight decision route, got {result.stdout!r}")


def shared_port_is_avoided(work: Path) -> None:
    """An out-edge must not leave from the port another edge enters, or the heads overlap."""
    import re
    spec = work / "shared-port.json"
    spec.write_text(json.dumps({
        "type": "swimlane", "title": "Shared port",
        "lanes": [{"id": "lanes", "name": "Upper", "y": 0, "height": 900},
                  {"id": "low", "name": "Lower", "y": 900, "height": 300}],
        "columns": [{"nodes": [
            {"id": "relay", "lane": "lanes", "title": "Relay", "x": 901, "y": 760, "width": 190, "height": 78},
            {"id": "factor", "lane": "low", "title": "Return factor", "x": 901, "y": 960, "width": 190, "height": 78},
            {"id": "gen", "lane": "lanes", "title": "Generate", "x": 1265, "y": 352, "width": 190, "height": 78},
        ]}],
        "edges": [
            {"from": "relay", "to": "factor", "label": "return"},
            {"from": "factor", "to": "gen", "label": "factor", "dash": True},
        ],
    }), encoding="utf-8")
    html = work / "shared-port.html"
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(html), "--check")
    markup = html.read_text(encoding="utf-8")
    starts = []
    for path_data in re.findall(r'<path class="edge"[^>]*\sd="([^"]+)"', markup):
        first = re.match(r"M ([\d.]+) ([\d.]+)", path_data)
        last = re.findall(r"(-?\d+\.?\d*) (-?\d+\.?\d*)", path_data)[-1]
        starts.append(((float(first.group(1)), float(first.group(2))), (float(last[0]), float(last[1]))))
    if len(starts) < 2:
        raise SystemExit("shared port case did not render two edges")
    (in_start, in_end), (out_start, out_end) = starts
    if in_end == out_start:
        raise SystemExit(f"the out-edge still departs from the port the in-edge enters: {out_start}")
    if out_start[0] < 1090.5 or out_start[1] < 998.5 or out_start[1] > 999.5:
        raise SystemExit(f"the out-edge should take the right port (1091, 999), got {out_start}")


def outgoing_branches_share_a_fork(work: Path) -> None:
    """Choose a clear common turn when independent routing splits a fan-out."""
    import re
    spec = work / "fan-out.json"
    spec.write_text(json.dumps({
        "type": "architecture", "title": "Nested items",
        "nodes": [
            {"id": node_id, "column": column, "width": 285, "height": 56}
            for node_id, column in [
                ("parent-a", 0), ("parent-b", 0), ("item-a", 1), ("item-b", 1), ("item-c", 1)
            ]
        ],
        "edges": [
            {"from": "parent-a", "to": "item-a"},
            {"from": "parent-b", "to": "item-b"},
            {"from": "parent-b", "to": "item-c"},
        ],
    }), encoding="utf-8")
    output = work / "fan-out.html"
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
    paths = re.findall(r'<path class="edge" d="([^"]+)"', output.read_text(encoding="utf-8"))
    if len(paths) != 3:
        raise SystemExit(f"expected three edges, got {paths}")
    forks = [re.fullmatch(r"M ([\d.]+) ([\d.]+) H ([\d.]+) V ([\d.]+) H ([\d.]+)", path)
             for path in paths[1:]]
    if any(fork is None for fork in forks) or forks[0].groups()[:3] != forks[1].groups()[:3]:
        raise SystemExit(f"the two branches must share the same turn: {paths[1:]}")


def mixed_connector_layout(work: Path) -> None:
    """Independent relations get separate ports while equivalent labeled branches can share a trunk."""
    import xml.etree.ElementTree as ET

    spec = work / "mixed-connectors.json"
    output = spec.with_suffix(".html")
    spec.write_text(json.dumps({
        "type": "architecture",
        "nodes": [{"id": node, "column": column} for column, nodes in enumerate(
            (("author", "installer"), ("source",), ("copy-a", "direct", "copy-z"))) for node in nodes],
        "edges": [
            {"from": "author", "to": "source", "label": "write"},
            {"from": "installer", "to": "source", "label": "install", "kind": "external"},
            {"from": "source", "to": "copy-a", "label": "mirror"},
            {"from": "source", "to": "copy-z", "label": "mirror"},
            {"from": "source", "to": "direct", "label": "read"},
        ],
    }), encoding="utf-8")
    result = run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
    if "warning" in result:
        raise SystemExit(f"mixed connectors should pass without warnings: {result}")
    markup = output.read_text(encoding="utf-8")
    diagram = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
    paths = [element.attrib["d"].split() for element in diagram.findall("./path[@class='edge']")]
    author, installer, first_copy, second_copy, direct = paths
    if author[-3:] == installer[-3:]:
        raise SystemExit(f"incoming connectors share an arrowhead: {paths}")
    if first_copy[:5] != second_copy[:5] or first_copy[:3] == direct[:3]:
        raise SystemExit(f"mirror connectors should share a trunk separate from direct reading: {paths}")


def connector_collisions_are_reported(work: Path) -> None:
    """Explicit overlapping routes and labels remain visible to the checker."""
    spec = work / "connector-collisions.json"
    fixture = {
        "type": "architecture",
        "lanes": [{"id": "fixed", "name": "Fixed geometry", "y": 0, "height": 400}],
        "nodes": [
            {"id": "upper", "x": 100, "y": 100},
            {"id": "lower", "x": 100, "y": 250},
            {"id": "target", "x": 500, "y": 175},
        ],
        "edges": [
            {"from": "upper", "to": "target", "label": "write", "label_at": [450, 219],
             "route": [[290, 139], [390, 139], [390, 214], [500, 214]]},
            {"from": "lower", "to": "target", "label": "install", "label_at": [450, 219], "kind": "external",
             "route": [[290, 289], [390, 289], [390, 214], [500, 214]]},
        ],
    }
    for legacy in (False, True):
        fixture["_legacy_extracted"] = legacy
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "--check"],
                                text=True, capture_output=True)
        expected = "warning: " if legacy else "  - "
        if result.returncode != (0 if legacy else 1) or any(
            expected + name not in result.stdout for name in ("edge-overlap", "label-over-edge", "label-overlap")
        ):
            raise SystemExit(f"connector collision checks failed for legacy={legacy}: {result.stdout}")


def connector_crossings_are_reported(work: Path) -> None:
    """Independent orthogonal connectors must not pass through one another."""
    spec = work / "connector-crossing.json"
    fixture = {
        "type": "process",
        "lanes": [{"id": "fixed", "name": "Fixed geometry", "height": 400}],
        "nodes": [
            {"id": "left", "x": 94, "y": 200},
            {"id": "right", "x": 700, "y": 200},
            {"id": "top", "x": 425, "y": 120},
            {"id": "bottom", "x": 425, "y": 360},
        ],
        "edges": [
            {"from": "left", "to": "right", "route": [[284, 239], [700, 239]]},
            {"from": "top", "to": "bottom", "route": [[520, 198], [520, 360]]},
        ],
    }
    for legacy in (False, True):
        fixture["_legacy_extracted"] = legacy
        spec.write_text(json.dumps(fixture), encoding="utf-8")
        result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "--check"],
                                text=True, capture_output=True)
        prefix = "warning: " if legacy else "  - "
        if result.returncode != (0 if legacy else 1) or prefix + "edge-crossing:" not in result.stdout:
            raise SystemExit(f"expected a connector crossing diagnostic for legacy={legacy}: {result.stdout}")


def cross_column_flows_use_side_ports(work: Path) -> None:
    """Cross-lane sequential edges attach to facing side ports and center the gap channel."""
    import xml.etree.ElementTree as ET

    spec = work / "cross-column-sides.json"
    output = spec.with_suffix(".html")
    spec.write_text(json.dumps({
        "type": "swimlane",
        "lanes": [{"id": "upper", "name": "Upper"}, {"id": "lower", "name": "Lower"}],
        "nodes": [
            {"id": "start", "lane": "upper", "column": 0, "title": "Start"},
            {"id": "down", "lane": "lower", "column": 1, "title": "Lower step"},
            {"id": "up", "lane": "upper", "column": 2, "title": "Upper step"},
        ],
        "edges": [
            {"from": "start", "to": "down", "kind": "flow"},
            {"from": "down", "to": "up", "kind": "response"},
        ],
    }), encoding="utf-8")
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
    markup = output.read_text(encoding="utf-8")
    svg = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
    boxes = [element.attrib for element in svg.findall("./rect")
             if "node" in element.attrib.get("class", "").split()]
    paths = [element.attrib["d"].split() for element in svg.findall("./path[@class='edge']")]
    if len(boxes) != 3 or len(paths) != 2:
        raise SystemExit(f"expected 3 nodes and 2 edges, got {len(boxes)} / {len(paths)}")
    for edge_index, (source, target) in enumerate(((boxes[0], boxes[1]), (boxes[1], boxes[2]))):
        start_x = float(source["x"]) + float(source["width"])
        start_y = float(source["y"]) + float(source["height"]) / 2
        end_x = float(target["x"])
        end_y = float(target["y"]) + float(target["height"]) / 2
        path = paths[edge_index]
        if (path[:3] != ["M", f"{start_x:.1f}", f"{start_y:.1f}"]
                or path[3] != "H" or path[5] != "V" or path[7] != "H"
                or path[8] != f"{end_x:.1f}" or path[6] != f"{end_y:.1f}"):
            raise SystemExit(f"edge {edge_index} should use right-to-left side ports: {path}")
        channel = float(path[4])
        before, after = channel - start_x, end_x - channel
        if min(before, after) < 20 or abs(before - after) > 1:
            raise SystemExit(f"edge {edge_index} should center its vertical channel: {path}")


def rectangle_ports_are_perpendicular(work: Path) -> None:
    """A side port must leave horizontally along its normal, even when the target is a decision tip."""
    import xml.etree.ElementTree as ET

    spec = work / "perpendicular-ports.json"
    output = spec.with_suffix(".html")
    spec.write_text(json.dumps({
        "type": "swimlane",
        "lanes": [{"id": "requester", "name": "Requester"}, {"id": "service", "name": "Service"}],
        "nodes": [
            {"id": "prepare", "lane": "requester", "column": 0, "kind": "actor", "title": "Prepare"},
            {"id": "validate", "lane": "service", "column": 1, "kind": "decision", "title": "Valid?"},
            {"id": "done", "lane": "service", "column": 2, "kind": "state", "title": "Done"},
        ],
        "edges": [
            {"from": "prepare", "to": "validate"},
            {"from": "validate", "to": "done", "label": "yes"},
        ],
    }), encoding="utf-8")
    run(PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "-o", str(output), "--check")
    markup = output.read_text(encoding="utf-8")
    svg = ET.fromstring(markup[markup.index("<svg"):markup.index("</svg>") + len("</svg>")])
    path = svg.findall("./path[@class='edge']")[0].attrib["d"].split()
    if path[3:8:2] != ["H", "V", "H"] or float(path[4]) <= float(path[1]):
        raise SystemExit(f"a rectangle side port should leave along its normal: {path}")


def sideways_port_route_is_reported(work: Path) -> None:
    """A manual route that slides along a rectangle border fails validation."""
    spec = work / "sideways-port.json"
    spec.write_text(json.dumps({
        "type": "process",
        "lanes": [{"id": "fixed", "name": "Fixed", "height": 400}],
        "nodes": [{"id": "a", "x": 100, "y": 100}, {"id": "b", "x": 500, "y": 100}],
        "edges": [{"from": "a", "to": "b", "route": [[290, 139], [290, 250], [500, 250], [500, 139]]}],
    }), encoding="utf-8")
    result = subprocess.run([PYTHON, str(ROOT / "scripts/diagram.py"), str(spec), "--check"],
                            text=True, capture_output=True)
    if result.returncode != 1 or "port-direction: a -> b near a" not in result.stdout:
        raise SystemExit(f"expected a port-direction diagnostic, got {result.stdout!r}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="diagram-roundtrip-") as directory:
        work = Path(directory)
        for example in sorted(path.name for path in (ROOT / "examples").glob("*.json")):
            roundtrip(work, example)
            extracted = json.loads((work / f"{Path(example).stem}-extracted.json").read_text(encoding="utf-8"))
            expected = LEGACY_EXPECTATION.get(example)
            if expected is not None and bool(extracted.get("_legacy_swimlane")) is not expected:
                raise SystemExit(f"{example}: _legacy_swimlane should be {expected}, got {extracted.get('_legacy_swimlane')}")
        unrecognized(work)
        empty_spec(work)
        adjacent_blocks(work)
        unnamed_lane(work)
        upward_edge_clears_boxes(work)
        clipping_edge_is_reported(work)
        decision_outcomes_use_separate_tips(work)
        clipping_decision_edge_is_reported(work)
        parallel_forward_paths_align(work)
        converging_edges_keep_straight_arrivals(work)
        chained_decisions_keep_their_primary_row(work)
        tangent_decision_routes_are_reported(work)
        shared_port_is_avoided(work)
        outgoing_branches_share_a_fork(work)
        mixed_connector_layout(work)
        connector_collisions_are_reported(work)
        connector_crossings_are_reported(work)
        cross_column_flows_use_side_ports(work)
        rectangle_ports_are_perpendicular(work)
        sideways_port_route_is_reported(work)
    print("roundtrip: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
