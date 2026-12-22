#!/usr/bin/env python3
"""Compare the visible structure of an original diagram and a render.

Both the public CLI and the legacy swimlane CLI are accepted:

  verify_render.py source.html rendered.html
  verify_render.py source.html --spec spec.json --html rendered.html
"""
from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from .extract_svg import NUMBER, attr, points_from_path
else:
    from extract_svg import NUMBER, attr, points_from_path


def text_value(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", value))).strip()


def category(tag: str, classes: str) -> str:
    tokens = set(classes.split())
    if tag == "rect" and ("lane" in tokens or "lane-band" in tokens or "band" in tokens):
        return "band"
    if tag == "rect" and "node" in tokens:
        return "node"
    if tag == "rect" and "actor" in tokens:
        return "actor"
    if tag == "rect" and "tag" in tokens:
        return "tag"
    if tag == "polygon" and "decision" in tokens:
        return "decision"
    if tag == "polygon" and ("msg-arrow" in tokens or not tokens):
        return "ignore"
    if tag == "line" and "lifeline" in tokens:
        return "lifeline"
    if tag == "line" and "msg" in tokens:
        return "msg"
    if tag == "path" and ("edge" in tokens or "arrow" in tokens):
        return "edge"
    return tag


def text_category(classes: str) -> str:
    tokens = set(classes.split())
    if "actor-t" in tokens:
        return "actor-t"
    if "lbl" in tokens:
        return "lbl"
    if "tag-t" in tokens:
        return "tag-t"
    if "lane-title" in tokens or "lane-label" in tokens:
        return "lane-title"
    if "lane-sub" in tokens:
        return "lane-sub"
    if "nd-title" in tokens or "node-title" in tokens or "decision-title" in tokens:
        return "node-title"
    if "nd-sub" in tokens or "node-sub" in tokens or "decision-sub" in tokens:
        return "node-sub"
    if "nd-meta" in tokens or "nd-tag" in tokens or "node-footer" in tokens:
        return "node-footer"
    if "flow-label" in tokens or "edge-label" in tokens:
        return "edge-label"
    return "text"


def shape_geometry(tag: str, attrs: str) -> tuple[float, ...]:
    if tag == "polygon":
        return tuple(map(float, re.findall(NUMBER, attr(attrs, "points"))))
    if tag == "path":
        return tuple(n for point in points_from_path(attr(attrs, "d")) for n in point)
    fields = {"line": ("x1", "y1", "x2", "y2"), "rect": ("x", "y", "width", "height")}
    return tuple(float(attr(attrs, key, "0")) for key in fields.get(tag, ("x", "y")))


def fingerprint(svg: str, semantic: bool = True) -> tuple[Counter, dict]:
    """Match comparable shapes by identity and style before measuring geometric drift."""
    counts: Counter = Counter()
    coords = defaultdict(list)
    elements = r'<(rect|polygon|path|line)\b([^>]*)>|<text\b([^>]*)>(.*?)</text>'
    for match in re.finditer(elements, svg, re.I | re.S):
        tag, attrs, body = (match[1] or "text").lower(), match[2] or match[3] or "", match[4]
        classes = attr(attrs, "class")
        kind = category(tag, classes)
        if kind in {"path", "ignore"}:
            continue
        if tag == "text":
            key = ("text", text_category(classes), text_value(body or ""))
        else:
            key = (kind,)
            if kind in {"edge", "msg", "lifeline"}:
                key += tuple(attr(attrs, field) for field in
                             ("stroke", "stroke-dasharray", "marker-start", "marker-end"))
            elif kind in {"actor", "node", "decision", "band", "tag"}:
                key += (attr(attrs, "fill"), attr(attrs, "stroke"))
        if semantic:
            key += tuple(attr(attrs, "data-" + field) for field in
                         ("id", "kind", "lane", "from", "to", "edge-index", "primary"))
        geometry = shape_geometry(tag, attrs)
        # A removed bend or vertex is a structural change regardless of tolerance.
        key += (len(geometry),)
        counts[key] += 1
        coords[key].append(geometry)
    return counts, coords


def pick_svg(text: str, index: int = 0, number: str | None = None) -> str:
    if number is not None:
        for section in re.findall(r"<section\b.*?</section>", text, re.S | re.I):
            hit = re.search(r'<(?:span|div)\b[^>]*class="[^"]*(?:num|figure-number)[^"]*"[^>]*>\s*0*([0-9]+)', section, re.I)
            if hit and str(int(hit.group(1))) == str(int(number)):
                svg = re.search(r"<svg\b.*?</svg>", section, re.S | re.I)
                if svg:
                    return svg.group(0)
    svgs = re.findall(r"<svg\b.*?</svg>", text, re.S | re.I)
    if index < 0 or index >= len(svgs):
        raise ValueError(f"svg index out of range: {index} (found {len(svgs)})")
    return svgs[index]


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare original and rendered diagram structure")
    parser.add_argument("source", type=Path)
    parser.add_argument("rendered", type=Path, nargs="?")
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--html", type=Path)
    parser.add_argument("--svg-index", type=int, default=0, help="source SVG index")
    parser.add_argument("--rendered-svg-index", type=int, default=None, help="rendered SVG index; defaults to source index or 0 when only one exists")
    parser.add_argument("--tolerance", type=float, default=1.0)
    args = parser.parse_args()
    rendered_path = args.rendered or args.html
    if rendered_path is None:
        parser.error("rendered path or --html is required")
    number = None
    if args.spec:
        raw_number = json.loads(args.spec.read_text(encoding="utf-8")).get("number")
        number = str(raw_number) if raw_number is not None else None
    source_svg = pick_svg(args.source.read_text(encoding="utf-8"), args.svg_index, number)
    rendered_text = rendered_path.read_text(encoding="utf-8")
    rendered_svgs = re.findall(r"<svg\b.*?</svg>", rendered_text, re.S | re.I)
    rendered_index = args.rendered_svg_index if args.rendered_svg_index is not None else (args.svg_index if len(rendered_svgs) > args.svg_index else 0)
    rendered_svg = pick_svg(rendered_text, rendered_index)
    semantic = bool(re.search(r'\bdata-(?:from|id|kind)="', source_svg))
    source_counts, source_coords = fingerprint(source_svg, semantic)
    rendered_counts, rendered_coords = fingerprint(rendered_svg, semantic)
    missing = [f"{key}: {count}" for key, count in (source_counts - rendered_counts).items()]
    extra = [f"{key}: {count}" for key, count in (rendered_counts - source_counts).items()]
    worst = 0.0
    shifts = []
    for key in set(source_coords) & set(rendered_coords):
        for before, after in zip(sorted(source_coords[key]), sorted(rendered_coords[key])):
            delta = max((abs(a - b) for a, b in zip(before, after)), default=0.0)
            worst = max(worst, delta)
            if delta > args.tolerance:
                shifts.append(f"{key}: {delta:.1f}px")
    print(f"elements: source {sum(source_counts.values())} / rendered {sum(rendered_counts.values())}")
    print(f"maximum coordinate drift: {worst:.2f}px")
    if missing:
        print("missing:"); print("\n".join(f"  - {item}" for item in missing[:20]))
    if extra:
        print("extra:"); print("\n".join(f"  + {item}" for item in extra[:20]))
    if shifts:
        print(f"coordinate drift > tolerance ({len(shifts)} items):"); print("\n".join(f"  ~ {item}" for item in shifts[:20]))
    ok = bool(source_counts) and not missing and not extra and worst <= args.tolerance
    print("result: " + ("MATCH" if ok else "DIFFERENT"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
