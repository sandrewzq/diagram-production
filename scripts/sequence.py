"""Sequence layout, validation and SVG output."""
from __future__ import annotations

from .geometry import boxes_overlap, expanded_box
from .model import data_attrs, esc, text_width


def prepare_sequence(spec: dict) -> tuple[dict, list[str]]:
    """Lay out participants, lifelines, ordered messages, and annotations."""
    errors: list[str] = []
    participants = spec.get("participants", [])
    ids = [item.get("id") for item in participants]
    if any(not item_id for item_id in ids):
        errors.append("participant id is required")
    if len(ids) != len(set(ids)):
        errors.append("participant ids must be unique")
    by_id = {item.get("id"): item for item in participants}
    messages = spec.get("messages", [])
    for message in messages:
        if message.get("from") not in by_id or message.get("to") not in by_id:
            errors.append(f"message {message.get('from')} -> {message.get('to')} references unknown participant")

    fixed = bool(participants) and all("x" in item and "y" in item for item in participants)
    left, top, default_w, gap = 60.0, 18.0, 180.0, 42.0
    prepared: dict[str, dict] = {}
    for index, participant in enumerate(participants):
        width = float(participant.get("width", participant.get("w", default_w)))
        height = float(participant.get("height", participant.get("h", 46)))
        x = float(participant.get("x", left + index * (default_w + gap)))
        y = float(participant.get("y", top))
        prepared[participant["id"]] = dict(participant, x=x, y=y, width=width, height=height,
                                            title=participant.get("title", participant["id"]))
    if not fixed:
        available_width = float(spec.get("_viewbox", [0, 0])[0] or 0)
        if available_width and len(participants) > 1:
            gap = max(28.0, (available_width - 2 * left - len(participants) * default_w) / (len(participants) - 1))
        for index, participant in enumerate(participants):
            prepared[participant["id"]]["x"] = left + index * (default_w + gap)

    participant_bottom = max((item["y"] + item["height"] for item in prepared.values()), default=top + 46)
    row_h = float(spec.get("row_height", 54))
    lifeline_top = float(spec.get("lifeline_top", participant_bottom + 18))
    # Group unpinned notes by message and reserve space before placing the next row.
    annotations = []
    after_row = {}
    for index, annotation in enumerate(spec.get("annotations", [])):
        item = dict(annotation)
        item.setdefault("x", left)
        item.setdefault("width", max(180.0, min(520.0, text_width(str(item.get("text", "")), 12) + 28)))
        item.setdefault("height", 28.0)
        annotations.append(item)
        if "y" not in item:
            try:
                row = int(item.get("after", index + 1)) - 1
            except (TypeError, ValueError):
                row = index
            row = min(max(row, 0), max(0, len(messages) - 1))
            after_row.setdefault(row, []).append(item)

    prepared_messages = []
    next_y = lifeline_top + 24
    lifeline_bottom = float(spec.get("lifeline_bottom", next_y + 26))
    for index in range(max(1, len(messages))):
        y = lifeline_top
        if messages:
            message = messages[index]
            source = prepared.get(message.get("from"))
            target = prepared.get(message.get("to"))
            y = float(message.get("y", next_y))
            x1 = float(message.get("x1", source["x"] + source["width"] / 2 if source else 0))
            x2 = float(message.get("x2", target["x"] + target["width"] / 2 if target else 0))
            prepared_messages.append(dict(message, index=index, y=y, x1=x1, x2=x2,
                                          label=message.get("label", "")))
            lifeline_bottom = max(lifeline_bottom, y + 26)
        next_y = y + row_h
        cursor = y + 12
        for note in after_row.get(index, []):
            note["y"] = cursor
            cursor += float(note["height"]) + 8
            next_y = max(next_y, cursor + 16)

    right = max((item["x"] + item["width"] for item in prepared.values()), default=left)
    bottom = lifeline_bottom + 34
    for item in annotations:
        right = max(right, float(item["x"]) + float(item["width"]))
        bottom = max(bottom, float(item["y"]) + float(item["height"]) + 12)
    width = float(spec.get("_viewbox", [0, 0])[0] or right + left)
    height = float(spec.get("_viewbox", [0, 0])[1] or bottom)
    layout = {"mode": "sequence", "width": width, "height": height, "participants": prepared,
              "messages": prepared_messages, "annotations": annotations, "lifeline_top": lifeline_top,
              "lifeline_bottom": lifeline_bottom, "fixed": fixed, "spec": spec}
    return layout, errors


def sequence_check(layout: dict) -> list[str]:
    """Validate a sequence layout without treating historical SVG quirks as meaning."""
    issues: list[str] = []
    legacy = bool(layout.get("spec", {}).get("_legacy_extracted"))
    participants = list(layout.get("participants", {}).values())
    by_id = layout.get("participants", {})
    width, height = layout["width"], layout["height"]
    for i, left in enumerate(participants):
        x0, y0, x1, y1 = expanded_box(left)
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            issues.append(f"participant-out-of-viewbox: {left['id']}")
        for right in participants[i + 1:]:
            if (left["x"] < right["x"] + right["width"] - 1 and right["x"] < left["x"] + left["width"] - 1 and
                    left["y"] < right["y"] + right["height"] - 1 and right["y"] < left["y"] + left["height"] - 1):
                issues.append(f"participant-overlap: {left['id']} / {right['id']}")
    if layout["lifeline_top"] < 0 or layout["lifeline_bottom"] > height:
        if not legacy:
            issues.append("lifeline-out-of-viewbox")
    previous_y = None
    for message in layout.get("messages", []):
        y, x1, x2 = message["y"], message["x1"], message["x2"]
        if previous_y is not None and y <= previous_y:
            issues.append(f"message-order: row {message['index'] + 1} is not below the previous row")
        previous_y = y
        if message.get("from") not in by_id or message.get("to") not in by_id:
            continue
        if abs(x1 - x2) < 0.5:
            issues.append(f"message-zero-length: row {message['index'] + 1}")
        if not (0 <= x1 <= width and 0 <= x2 <= width and 0 <= y <= height):
            issues.append(f"message-out-of-viewbox: row {message['index'] + 1}")
        def endpoint_ok(value: float, participant: dict) -> bool:
            center = participant["x"] + participant["width"] / 2
            edges = (participant["x"], participant["x"] + participant["width"])
            return min(abs(value - center), *(abs(value - edge) for edge in edges)) <= 6.0
        if not endpoint_ok(x1, by_id[message["from"]]) or not endpoint_ok(x2, by_id[message["to"]]):
            issues.append(f"message-endpoint-misaligned: row {message['index'] + 1}")
        if y < layout["lifeline_top"] or y > layout["lifeline_bottom"]:
            if not legacy:
                issues.append(f"message-outside-lifelines: row {message['index'] + 1}")
        if message.get("label"):
            lx, ly = message.get("label_at", ((x1 + x2) / 2, y - 7))
            if not (0 <= float(lx) <= width and 0 <= float(ly) <= height):
                issues.append(f"label-out-of-viewbox: row {message['index'] + 1}")
    note_boxes = []
    for index, annotation in enumerate(layout.get("annotations", []), 1):
        x, y = float(annotation.get("x", 0)), float(annotation.get("y", 0))
        w, h = float(annotation.get("width", 0)), float(annotation.get("height", 0))
        box = (x, y, x + w, y + h)
        for other, previous in enumerate(note_boxes, 1):
            if boxes_overlap(box, previous):
                issues.append(f"annotation-overlap: {other} / {index}")
        note_boxes.append(box)
        for message in layout["messages"]:
            x1, x2 = sorted((message["x1"], message["x2"]))
            if x < x2 and x1 < x + w and y <= message["y"] <= y + h:
                issues.append(f"annotation-over-message: {index} / row {message['index'] + 1}")
        if x < 0 or y < 0 or x + w > width or y + h > height:
            issues.append(f"annotation-out-of-viewbox: {index}")
        if text_width(str(annotation.get("text", "")), 11, True) > max(0, w - 20):
            issues.append(f"annotation-text-overflow: {index}")
        for participant in participants:
            if (x < participant["x"] + participant["width"] and participant["x"] < x + w and
                    y < participant["y"] + participant["height"] and participant["y"] < y + h):
                issues.append(f"annotation-overlap: {index} / {participant['id']}")
    return sorted(set(issues))


def sequence_svg(layout: dict) -> str:
    spec = layout["spec"]
    width, height = layout["width"], layout["height"]
    participants = layout["participants"]
    colors = {"actor": ("#eff6ff", "#2563eb"), "pf": ("#ecfdf5", "#0f766e"),
              "ext": ("#faf5ff", "#7c3aed"), "hm": ("#fff7ed", "#c2410c")}
    out = [f'<svg viewBox="0 0 {width:.1f} {height:.1f}" role="img" data-generation="diagram-production" data-diagram-type="sequence" aria-label="{esc(spec.get("title", "Sequence diagram"))}">']
    out.append('<defs><marker id="seq-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#475569"/></marker><marker id="seq-arrow-return" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#64748b"/></marker><marker id="seq-arrow-alert" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#9a3412"/></marker></defs>')
    for participant in participants.values():
        x, y, w, h = participant["x"], participant["y"], participant["width"], participant["height"]
        visual = participant.get("cls") or participant.get("class") or "actor"
        fill, stroke = colors.get(visual, colors["actor"])
        fill, stroke = participant.get("fill", fill), participant.get("stroke", stroke)
        out.append(f'<rect class="actor {esc(visual)}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{float(participant.get("rx", 11)):.1f}" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.8"{data_attrs(id=participant["id"])}/>')
        out.append(f'<text class="actor-t" x="{x + w / 2:.1f}" y="{y + h / 2 + 5:.1f}" text-anchor="middle">{esc(participant.get("title", participant["id"]))}</text>')
    for participant in participants.values():
        cx = participant["x"] + participant["width"] / 2
        out.append(f'<line class="lifeline" x1="{cx:.1f}" y1="{layout["lifeline_top"]:.1f}" x2="{cx:.1f}" y2="{layout["lifeline_bottom"]:.1f}" stroke="#94a3b8" stroke-width="1.4" stroke-dasharray="5 5"/>')
    for message in layout.get("messages", []):
        x1, x2, y = message["x1"], message["x2"], message["y"]
        kind = message.get("kind", "flow")
        response = kind in {"response", "return"} or message.get("ret")
        alert = message.get("alert") or message.get("color") == "#9a3412"
        color = message.get("color") or ("#9a3412" if alert else "#64748b" if response else "#475569")
        marker = "seq-arrow-alert" if alert else "seq-arrow-return" if response else "seq-arrow"
        dash = ' stroke-dasharray="7 5"' if response else ""
        attrs = data_attrs(**{"from": message["from"]}, to=message["to"], kind=kind,
                           edge_index=message["index"])
        out.append(f'<line class="msg{" ret" if response else ""}" x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" stroke="{esc(color)}" stroke-width="1.8"{dash} marker-end="url(#{marker})"{attrs}/>')
        # Keep the arrowhead in the DOM as a semantic artifact, while relying on the marker for robust rendering.
        if message.get("legacy_polygon"):
            points = message["legacy_polygon"]
            out.append(f'<polygon class="msg-arrow" points="{esc(points)}" fill="{esc(color)}"/>')
        if message.get("label"):
            lx, ly = message.get("label_at", ((x1 + x2) / 2, y - 7))
            out.append(f'<text class="lbl" data-edge-index="{message["index"]}" x="{float(lx):.1f}" y="{float(ly):.1f}" fill="{esc(color)}">{esc(message["label"])}</text>')
    for annotation in layout.get("annotations", []):
        x, y, w, h = float(annotation.get("x", 0)), float(annotation.get("y", 0)), float(annotation.get("width", 180)), float(annotation.get("height", 28))
        fill, stroke = annotation.get("fill", "#fff7ed"), annotation.get("stroke", "#fed7aa")
        out.append(f'<rect class="tag" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="7" fill="{esc(fill)}" stroke="{esc(stroke)}" stroke-width="1.2"/>')
        out.append(f'<text class="tag-t" x="{x + 10:.1f}" y="{y + h - 7:.1f}">{esc(annotation.get("text", ""))}</text>')
    out.append("</svg>")
    return "".join(out)
