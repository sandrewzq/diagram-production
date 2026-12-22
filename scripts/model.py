"""Normalize source specs and measure diagram text."""
from __future__ import annotations

import html
import json
from pathlib import Path


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def data_attrs(**fields: object) -> str:
    """Only copy public diagram semantics to SVG, never the entire project spec."""
    return "".join(f' data-{key.replace("_", "-")}="{esc(str(value))}"'
                   for key, value in fields.items() if value is not None)


def text_width(value: str, size: float, bold: bool = False) -> float:
    width = sum(1.0 if ord(ch) > 0x2E80 else 0.52 for ch in value)
    return width * size * (1.04 if bold else 1.0)


def wrap(value: object, size: float, max_width: float, bold: bool = False) -> list[str]:
    raw = str(value or "")
    if not raw:
        return []
    result: list[str] = []
    for part in raw.splitlines() or [""]:
        current = ""
        for char in part:
            if current and text_width(current + char, size, bold) > max_width:
                result.append(current)
                current = char
            else:
                current += char
        result.append(current)
    return result


def normalize(spec: dict) -> dict:
    """Accept both node-based specs and the compact columns form."""
    spec = dict(spec)
    if not spec.get("nodes") and spec.get("columns"):
        nodes = []
        for column, group in enumerate(spec.get("columns", [])):
            for item in group.get("nodes", []):
                node = dict(item)
                node.setdefault("column", column)
                if "lane" in group:
                    node.setdefault("lane", group["lane"])
                nodes.append(node)
        spec["nodes"] = nodes
    # Input syntax and caption metadata must not change layout or validation.
    spec["_legacy_swimlane"] = bool(spec.get("_legacy_swimlane"))
    spec["nodes"] = [dict(item) for item in spec.get("nodes", [])]
    for node in spec["nodes"]:
        node["_legacy_compat"] = bool(spec.get("_legacy_swimlane"))
        if "width" not in node and "w" in node:
            node["width"] = node["w"]
        if "height" not in node and "h" in node:
            node["height"] = node["h"]
        if node.get("shape") == "decision" and "kind" not in node:
            node["kind"] = "decision"
        if node.get("cls") == "external" and "kind" not in node:
            node["kind"] = "external"
    spec.setdefault("type", "process")
    if spec.get("type") == "sequence" or spec.get("participants") or spec.get("messages"):
        spec["type"] = "sequence"
        spec.setdefault("participants", spec.pop("actors", []))
        spec.setdefault("messages", [])
        spec.setdefault("annotations", spec.pop("notes", []))
        return spec
    spec.setdefault("nodes", [])
    spec.setdefault("edges", [])
    spec.setdefault("lanes", [])
    if not spec["lanes"]:
        inferred = []
        for node in spec["nodes"]:
            lane = node.get("lane")
            if lane and lane not in {item["id"] for item in inferred}:
                inferred.append({"id": lane, "name": lane, "sub": ""})
        spec["lanes"] = inferred
    return spec


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("spec root must be an object")
    return normalize(data)


def element_count(spec: dict) -> int:
    """Diagram-bearing elements a spec asks for; zero means the figure would be blank."""
    if spec.get("type") == "sequence":
        return len(spec.get("participants", [])) + len(spec.get("messages", []))
    nodes = len(spec.get("nodes", [])) or sum(len(column.get("nodes", [])) for column in spec.get("columns", []))
    return nodes + len(spec.get("edges", []))
