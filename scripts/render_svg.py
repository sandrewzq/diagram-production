"""Produce browser-ready SVG and HTML from a prepared layout."""
from __future__ import annotations

from .labels import edge_label_positions
from .model import data_attrs, esc
from .routing import edge_style, visible_edge_paths
from .sequence import sequence_svg


PALETTE = {
    "actor": ("#eff6ff", "#2563eb"), "process": ("#effcf8", "#0f766e"),
    "decision": ("#fffbeb", "#b45309"), "system": ("#f5f3ff", "#7c3aed"),
    "external": ("#faf5ff", "#9333ea"), "state": ("#ecfeff", "#0e7490"),
    "data": ("#f0fdf4", "#15803d"), "note": ("#f8fafc", "#64748b"),
    "yc": ("#eff6ff", "#2563eb"), "pf": ("#effcf8", "#0f766e"), "ext": ("#faf5ff", "#7c3aed"),
}
LANE_PALETTE = {"people": ("#fbfcff", "#c7d2fe"), "platform": ("#f7fdfb", "#b7e4d8"), "external": ("#faf8ff", "#ddd6fe"),
                "yc": ("#fbfcff", "#c7d2fe"), "pf": ("#f7fdfb", "#b7e4d8"), "ext": ("#faf8ff", "#ddd6fe")}


def svg(layout: dict) -> str:
    if layout.get("mode") == "sequence":
        return sequence_svg(layout)
    spec, positions = layout["spec"], layout["positions"]
    width, height = layout["width"], layout["height"]
    rhythm = spec.get("_rhythm") or {}
    title_step = float(rhythm.get("title", 24 if spec.get("_legacy_swimlane") else 18))
    sub_step = float(rhythm.get("sub", 19 if spec.get("_legacy_swimlane") else 21))
    tag_bottom = float(rhythm.get("tag_bottom", 6))
    meta_bottom = float(rhythm.get("meta_bottom", 21))
    out = [f'<svg viewBox="0 0 {width:.1f} {height:.1f}" role="img" data-generation="diagram-production" data-diagram-type="{esc(spec["type"])}"{data_attrs(step_title=title_step, step_sub=sub_step)} aria-label="{esc(spec.get("title", "Diagram"))}">']
    out.append('<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#64748b"/></marker><marker id="arrowBlue" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#2563eb"/></marker><marker id="arrowAmber" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#b45309"/></marker><marker id="arrowPurple" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#7c3aed"/></marker></defs>')
    for lane in layout["lanes"]:
        y, lane_h = layout["lane_boxes"][lane["id"]]
        lane_style = lane.get("style") or lane.get("id")
        lane_custom = (spec.get("palette") or {}).get(lane_style, {})
        fill, stroke = LANE_PALETTE.get(lane_style, ("#f8fafc", "#dfe6ef"))
        fill = lane.get("fill", lane_custom.get("band_fill", fill))
        stroke = lane.get("stroke", lane_custom.get("band_stroke", stroke))
        band_x, band_width, title_x = (12.0, width - 24.0, 30.0) if spec.get("_legacy_swimlane") else (16.0, width - 32.0, 34.0)
        out.append(f'<rect class="lane {esc(lane_style)}" x="{band_x:.1f}" y="{y:.1f}" width="{band_width:.1f}" height="{lane_h:.1f}" rx="12" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.4"{data_attrs(lane=lane["id"])}/>')
        if lane.get("name"):
            out.append(f'<text class="lane-title" x="{title_x:.1f}" y="{y + 28:.1f}">{esc(lane["name"])}</text>')
        if lane.get("sub"):
            out.append(f'<text class="lane-sub" x="{title_x:.1f}" y="{y + 48:.1f}">{esc(lane["sub"])}</text>')
        if lane.get("stage"):
            out.append(f'<text class="lane-stage" x="34" y="{y + lane_h - 12:.1f}">{esc(lane["stage"])}</text>')
    paths = visible_edge_paths(layout)
    label_positions = edge_label_positions(layout, paths)
    for index, (edge, points) in enumerate(paths):
        attrs = data_attrs(edge_index=index, **{"from": edge["from"]}, to=edge["to"],
                           kind=edge.get("kind", "flow"), primary="true" if edge.get("primary") else None)
        color, dash, marker = edge_style(layout, edge)
        path = f'M {points[0][0]:.1f} {points[0][1]:.1f}'
        for p, q in zip(points, points[1:]):
            if abs(p[1] - q[1]) <= 1e-6:
                path += f' H {q[0]:.1f}'
            elif abs(p[0] - q[0]) <= 1e-6:
                path += f' V {q[1]:.1f}'
            else:
                # Preserve even an invalid diagonal in a diagnostic preview.
                path += f' L {q[0]:.1f} {q[1]:.1f}'
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<path class="edge" d="{path}" fill="none" stroke="{esc(color)}" stroke-width="2.2"{dash_attr} marker-end="url(#{marker})"{attrs}/>')
    for index, (edge, _) in enumerate(paths):
        if edge.get("label"):
            lx, ly = label_positions[id(edge)]
            color, _, _ = edge_style(layout, edge)
            out.append(f'<text class="edge-label" x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" style="fill:{esc(color)}" data-edge-index="{index}">{esc(edge["label"])}</text>')
    for node in positions.values():
        x, y, w, h, kind = node["x"], node["y"], node["width"], node["height"], node["kind"]
        attrs = data_attrs(id=node["id"], kind=kind, lane=node["lane"], column=node["column"])
        legacy_lane_visual = node.get("lane") if spec.get("_legacy_swimlane") and node.get("lane") in {"yc", "pf", "ext"} else None
        visual = node.get("cls") or legacy_lane_visual or ("external" if node.get("lane") == "ext" else kind)
        if kind == "decision":
            fill, stroke = PALETTE["decision"]
        elif visual == "bpm":
            fill, stroke = "#fff7ed", "#ea580c"
        else:
            fill, stroke = PALETTE.get(visual, PALETTE.get(kind, PALETTE["process"]))
        custom = (spec.get("palette") or {}).get(visual, {})
        fill, stroke = custom.get("fill", node.get("fill", fill)), custom.get("stroke", node.get("stroke", stroke))
        if kind == "decision":
            points = f'{x + w / 2:.1f},{y:.1f} {x + w:.1f},{y + h / 2:.1f} {x + w / 2:.1f},{y + h:.1f} {x:.1f},{y + h / 2:.1f}'
            out.append(f'<polygon class="node decision" points="{points}" fill="{esc(node.get("fill", fill))}" stroke="{esc(node.get("stroke", stroke))}" stroke-width="2"{attrs}/>')
        else:
            radius = 16 if kind == "state" else 9
            dash = ' stroke-dasharray="7 5"' if visual in {"external", "ext"} or custom.get("dash") else ''
            if custom.get("dash"):
                dash = f' stroke-dasharray="{esc(custom["dash"])}"'
            out.append(f'<rect class="node {esc(visual)}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="2"{dash}{attrs}/>')
        cx = x + w / 2
        title_lines = node["lines"]["title"][:3]
        if kind == "decision" and spec.get("_legacy_swimlane"):
            title_y = float(node.get("title_y", y + h / 2 - 4))
            title_step_local = 15.0
        elif spec.get("_legacy_swimlane"):
            title_y = y + title_step
            title_step_local = title_step
        else:
            title_step_local = title_step
            span = title_step * max(0, len(title_lines) - 1)
            if node["lines"]["sub"]:
                span += sub_step + 13 * (len(node["lines"]["sub"]) - 1)
            footer_count = len(node["lines"]["meta"]) + len(node["lines"]["tag"])
            centered = y + (h - span - 12 * footer_count) / 2 + 5
            title_y = float(node.get("title_y", centered)) if layout["fixed"] else centered
        for i, line in enumerate(title_lines):
            cls = "decision-title" if kind == "decision" else "node-title"
            text_color = custom.get("text", "#92400e" if kind == "decision" else "#172033")
            out.append(f'<text class="{cls}" x="{cx:.1f}" y="{title_y + i * title_step_local:.1f}" text-anchor="middle" fill="{esc(text_color)}">{esc(line)}</text>')
        if node["lines"]["sub"]:
            if kind == "decision" and spec.get("_legacy_swimlane"):
                sub_y = float(node.get("sub_y", y + h / 2 + 15))
                sub_step_local = 11.0
            elif spec.get("_legacy_swimlane"):
                sub_y = y + title_step + title_step * (max(len(title_lines), 1) - 1) + sub_step
                sub_step_local = 13.0
            else:
                sub_y = title_y + title_step * max(len(title_lines) - 1, 0) + sub_step
                if layout["fixed"]:
                    sub_y = float(node.get("sub_y", sub_y))
                sub_step_local = 13.0
            for i, line in enumerate(node["lines"]["sub"][:2 if spec.get("_legacy_swimlane") else 3]):
                sub_cls = "decision-sub" if kind == "decision" else "node-sub"
                out.append(f'<text class="{sub_cls}" x="{cx:.1f}" y="{sub_y + i * sub_step_local:.1f}" text-anchor="middle">{esc(line)}</text>')
        if spec.get("_legacy_swimlane"):
            meta_y = float(node.get("meta_y", y + h - meta_bottom))
            tag_y = float(node.get("tag_y", y + h - tag_bottom))
            for i, line in enumerate(node["lines"]["meta"]):
                meta_cls = node.get("meta_cls") or visual
                meta_color = (spec.get("palette") or {}).get(meta_cls, {}).get("text", custom.get("text", "#64748b"))
                out.append(f'<text class="node-footer {esc(meta_cls)}" data-field="meta" x="{cx:.1f}" y="{meta_y - (len(node["lines"]["meta"]) - i - 1) * 10:.1f}" text-anchor="middle" fill="{esc(meta_color)}">{esc(line)}</text>')
            for i, line in enumerate(node["lines"]["tag"]):
                tag_cls = node.get("tag_cls") or visual
                tag_color = (spec.get("palette") or {}).get(tag_cls, {}).get("text", custom.get("text", "#64748b"))
                out.append(f'<text class="node-footer {esc(tag_cls)}" data-field="tag" x="{cx:.1f}" y="{tag_y - (len(node["lines"]["tag"]) - i - 1) * 11:.1f}" text-anchor="middle" fill="{esc(tag_color)}">{esc(line)}</text>')
        else:
            footer = node["lines"]["meta"] + node["lines"]["tag"]
            for i, line in enumerate(footer):
                field = "meta" if i < len(node["lines"]["meta"]) else "tag"
                footer_color = custom.get("text", "#64748b")
                out.append(f'<text class="node-footer" data-field="{field}" x="{cx:.1f}" y="{y + h - 12 - (len(footer) - i - 1) * 11:.1f}" text-anchor="middle" fill="{esc(footer_color)}">{esc(line)}</text>')
    for label in spec.get("labels", []):
        label_class = "edge-label" + (" external" if label.get("ext") else "")
        out.append(f'<text class="{label_class}" data-free-label="true" x="{float(label.get("x", 0)):.1f}" y="{float(label.get("y", 0)):.1f}">{esc(label.get("text", ""))}</text>')
    out.append("</svg>")
    return "".join(out)


def render(layout: dict) -> str:
    spec = layout["spec"]
    title, subtitle = esc(spec.get("title", "Diagram")), esc(spec.get("subtitle", ""))
    legend = spec.get("legend") or []
    legend_html = "".join(f'<span class="legend-item"><i style="background:{esc(item.get("color", "#64748b"))}"></i>{esc(item.get("label", ""))}</span>' for item in legend)
    number = f'<span class="figure-number">{esc(spec.get("number"))}</span>' if spec.get("number") else ""
    figure_meta = f'<p class="figure-meta"><b>泳道：</b>{esc(spec.get("figure_meta"))}</p>' if spec.get("figure_meta") else ""
    legacy_css = '.figure-number{display:inline-flex;width:36px;height:36px;border-radius:10px;background:#0f172a;color:#fff;align-items:center;justify-content:center;font-size:14px;font-weight:800;margin-right:12px}.figure-head{display:flex;align-items:flex-start}.figure-meta{font-size:11.5px;color:#64748b;margin:0 0 9px}' if spec.get("_legacy_swimlane") or number or figure_meta else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>
body{{margin:0;padding:28px;background:#f4f7fb;color:#172033;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",sans-serif}}main{{max-width:1600px;margin:auto;background:#fff;border:1px solid #dfe6ef;border-radius:18px;padding:24px;box-shadow:0 10px 28px #182b4512}}h1{{margin:0;color:#10233f;font-size:26px}}.subtitle{{margin:6px 0 18px;color:#64748b}}.scroll{{overflow:auto;border:1px solid #e2e8f0;border-radius:12px;padding:8px;background:#fbfdff}}.actor-t{{font-size:13px;font-weight:700;fill:#172033}}.lifeline{{stroke:#94a3b8;stroke-width:1.4;stroke-dasharray:5 5}}.msg{{fill:none}}.lbl{{font-size:11px;fill:#475569}}.tag{{fill:#fff7ed;stroke:#fed7aa}}.tag-t{{font-size:10px;fill:#92400e}}.lane-title{{font-size:15px;font-weight:700;fill:#334155}}.lane-sub,.lane-stage,.edge-label{{font-size:11px;fill:#64748b}}.node-title{{font-size:14px;font-weight:700;fill:#172033}}.decision-title{{font-size:13px;font-weight:700;fill:#92400e}}.node-sub{{font-size:10px;fill:#475569}}.decision-sub{{font-size:10px;fill:#92400e}}.node-footer{{font-size:9px;fill:#64748b}}.legend{{display:flex;gap:16px;flex-wrap:wrap;margin:0 0 16px;color:#475569;font-size:12px}}.legend-item{{display:inline-flex;align-items:center;gap:6px}}.legend-item i{{width:10px;height:10px;border-radius:50%;display:inline-block}}{legacy_css}</style></head><body><main><div class="figure-head">{number}<div><h1>{title}</h1><p class="subtitle">{subtitle}</p></div></div>{figure_meta}{f'<div class="legend">{legend_html}</div>' if legend_html else ''}<div class="scroll">{svg(layout)}</div></main></body></html>'''
