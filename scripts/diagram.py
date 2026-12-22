#!/usr/bin/env python3
"""Render and validate domain-neutral diagram specs.

The input is semantic JSON. Coordinates are calculated here so a diagram can
be revised by changing nodes, lanes, columns, and edges instead of drawing
SVG by hand. The output is a self-contained HTML document with inline SVG.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "scripts"

from .geometry import port_side_of
from .layout import prepare
from .model import element_count, load, normalize
from .render_svg import render, svg
from .routing import route, visible_edge_paths
from .validation import check

__all__ = ["prepare", "normalize", "load", "check", "route", "visible_edge_paths", "render", "svg"]


BROWSER_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                 "chrome", "msedge", "microsoft-edge", "microsoft-edge-stable", "brave-browser")
BROWSER_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/snap/bin/chromium",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)


def find_browser() -> str | None:
    """Locate a Chromium-family browser for --png, on macOS, Linux, and Windows."""
    import shutil
    explicit = os.environ.get("CHROME_BIN") or os.environ.get("BROWSER_BIN")
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for guess in BROWSER_PATHS:
        if Path(guess).exists():
            return guess
    return None


def diagnosis(layout: dict):
    """Describe the actual source routes, including pinned legacy geometry."""
    yield f"viewBox: {layout['width']:g} x {layout['height']:g}"
    if layout.get("mode") == "sequence":
        for msg in layout["messages"]:
            yield (f"row {msg['index'] + 1}: {msg['from']} -> {msg['to']} "
                   f"({msg['x1']:g}, {msg['y']:g}) -> ({msg['x2']:g}, {msg['y']:g}) {msg['label']}")
        return
    for edge, path in visible_edge_paths(layout):
        source, target = edge["from"], edge["to"]
        start = port_side_of(layout["positions"][source], path[0]) or "border?"
        end = port_side_of(layout["positions"][target], path[-1]) or "border?"
        points = " -> ".join(f"({x:g}, {y:g})" for x, y in path)
        yield f"{source}.{start} -> {target}.{end} [{edge.get('kind', 'flow')}] {edge.get('label', '')} {points}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Render and validate a semantic diagram JSON spec")
    parser.add_argument("spec", type=Path)
    parser.add_argument("-o", "--output", "--out", dest="output", type=Path)
    parser.add_argument("--png", type=Path, help="also write a PNG using headless Chrome")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--diagnose", action="store_true", help="inspect JSON, SVG or HTML without writing files")
    parser.add_argument("--svg-index", type=int, default=0, help="source figure for --diagnose (zero-based)")
    parser.add_argument("-q", "--quiet", action="store_true")
    args = parser.parse_args()
    if args.diagnose and (args.output or args.png):
        parser.error("--diagnose is read-only and cannot be used with --output or --png")
    try:
        if args.diagnose and args.spec.suffix.lower() in {".html", ".htm", ".svg"}:
            from .extract_svg import extract_svg
            from .verify_render import pick_svg
            original = pick_svg(args.spec.read_text(encoding="utf-8"), args.svg_index)
            spec = normalize(extract_svg(original))
        else:
            spec = load(args.spec)
        layout, errors = prepare(spec)
        issues = errors + check(layout)
        warnings = list(layout.get("quality_warnings", []))
        if spec.get("_legacy_extracted"):
            for warning in spec.get("_extraction_warnings", []):
                warnings.append(warning)
        empty = element_count(spec) == 0
        if empty:
            warnings.append("spec defines no diagram elements; the rendered figure is empty")
        if not args.quiet:
            if issues:
                print("validation: FAIL")
                print("\n".join(f"  - {issue}" for issue in sorted(set(issues))))
            else:
                tail = f" with {len(warnings)} quality warning{'s' if len(warnings) != 1 else ''}" if warnings else ""
                print(f"validation: PASS{tail} ({len(spec.get('participants', []))} participants, {len(spec.get('messages', []))} messages)" if spec.get("type") == "sequence" else f"validation: PASS{tail} ({len(spec.get('nodes', []))} nodes, {len(spec.get('edges', []))} edges)")
            for warning in warnings:
                print(f"warning: {warning}")
            if args.diagnose:
                for line in diagnosis(layout):
                    print(line)
        output = args.output or (args.png.with_suffix(".html") if args.png else None)
        if output:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(render(layout), encoding="utf-8")
            if not args.quiet:
                print(f"written: {output}")
        if args.png:
            if not output:
                raise ValueError("--png requires an output HTML path or an internally derived path")
            import subprocess
            chrome = find_browser()
            if not chrome:
                raise RuntimeError(
                    "no Chrome, Chromium, or Edge found for --png; "
                    "install one or set CHROME_BIN to the browser executable")
            args.png.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
                            f"--screenshot={args.png}", f"--window-size={int(layout['width']) + 80},{int(layout['height']) + 200}",
                            output.resolve().as_uri()], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if not args.quiet:
                print(f"written: {args.png}")
        if empty:
            return 2
        return 1 if issues and (args.check or args.diagnose) else 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
