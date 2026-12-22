---
name: diagram-production
description: Create, revise or diagnose business and technical diagrams from source material, JSON specs or HTML/SVG. Inspect layout problems and validate editable diagrams. Use for process flows, swimlanes, system maps, architecture views, data flows, lifecycles, sequences, and overview diagrams.
metadata:
  short-description: Generate validated diagrams from structured specs
---

# Diagram production

Use the scripts relative to this skill directory. Keep specs and deliverables in the user's project.

## Choose the operation

- **Diagnose** when asked to inspect, review or explain a drawing. Use `python3 scripts/diagram.py source.html --diagnose --svg-index 0` or `python3 scripts/diagram.py spec.json --diagnose`. Report the affected nodes, ports, bends and likely cause. Compare the saved SVG with a proposed layout in memory when helpful. Do not write back, regenerate deliverables or change the skill in a diagnosis-only task. A screenshot alone supports visual findings, not exact SVG coordinates. Stop after reporting.
- **Revise** from the editable JSON whenever available. For HTML/SVG alone follow [legacy extraction](references/legacy-svg.md) first. Compare changed relations against the request and preserve all unrelated semantics.
- **Create** from source evidence using [spec format](references/spec-format.md) and the workflow below. Keep project-specific assumptions outside this skill.

## Check for updates once per session

Before the first render of a session, run:

~~~bash
python3 scripts/check_update.py
~~~

The script prints a short notice when the installed commit is behind the repository's default branch. Relay it and continue the drawing task. Updates are manual. Run the check at most once per session. Results are cached for 24 hours, and failures are silent. Set `DIAGRAM_PRODUCTION_NO_UPDATE_CHECK=1` to disable the check.

## Source of truth

Keep diagram meaning in a JSON spec. Do not hand-edit generated SVG coordinates or the final HTML. A spec contains:

- type: process, swimlane, system-map, architecture, data-flow, lifecycle, or sequence;
- title and optional subtitle;
- lanes when the diagram has responsibility bands;
- nodes with stable id, visible text, semantic kind, and optional lane and column;
- edges with explicit from, to, optional label, and a meaning such as flow, request, response, return, or dependency;
- optional theme overrides that remain generic and accessible.

If the source material is ambiguous, mark the node or edge as uncertain in the visible note or spec metadata. Do not invent systems, statuses, roles, or integrations.

For type selection and density decisions, read [references/diagram-types.md](references/diagram-types.md) and [references/layout-rules.md](references/layout-rules.md). For a legacy HTML/SVG starting point, read [references/legacy-svg.md](references/legacy-svg.md).

## Workflow

1. Identify the reader's primary question and choose one diagram type.
2. Extract the semantic inventory before drawing: actors, systems, states, actions, data objects, boundaries, outcomes, and unresolved assumptions.
3. Present the proposed lanes, nodes, and edges as a short text list before rendering when the user is still deciding the business meaning.
4. Write or update the JSON spec. Start with semantic IDs and columns. Leave coordinates to the renderer.
5. Render and validate together using `python3 scripts/diagram.py spec.json -o diagram.html --check`. Review warnings and [quality gates](references/quality-gates.md).
6. For conflicts, inspect both routes with `--diagnose`. Keep the business inventory intact. Check lane assignments, columns, primary outcomes and branch order. Let the router retry ports and channels. If necessary pin just the affected orthogonal `route` in JSON and recheck. Split dense views only when that preserves the requested scope. Never drop edges, merge steps, change outcomes or enable legacy warnings just to pass validation.
7. Inspect the rendered HTML at the target viewport. Trace each branch from start to finish, including distinct relations that meet at the same node. Compare the rendered relationships with the source inventory after layout revisions. Keep any screenshots used for inspection outside the deliverable directory.
8. Deliver the HTML with its editable JSON spec. Export a PNG when the user explicitly requests a screenshot or PNG.

## Existing HTML or SVG

When the starting point is a hand-authored or legacy diagram, extract it before changing it:

~~~bash
python3 scripts/extract_svg.py source.html --svg-index 0 -o extracted.json
python3 scripts/diagram.py extracted.json -o rebuilt.html --check
python3 scripts/verify_render.py source.html rebuilt.html --svg-index 0
# legacy selectors are accepted too:
python3 scripts/extract_svg.py source.html --fig 10 -o fig10.json
python3 scripts/extract_svg.py source.html --all -d specs/
~~~

Current SVG exports carry node IDs, lane membership and edge semantics. Extraction preserves wrapped lines, label coordinates and orthogonal geometry. Older exports rely on visible evidence. Verify the baseline rebuild before making intentional changes. It cannot recover business meaning that is not present in the artwork, so review the extracted node and edge list before editing. Extracted specs carry `_legacy_extracted: true`; historical ambiguities such as an unlabeled decision are reported as warnings during `--check`. Use `--svg-index` when a document contains more than one SVG.

## Layout rules

- Use one primary reading direction per diagram.
- Use lanes only when responsibility or system boundary is part of the explanation.
- Keep a main path visually distinct from return, dependency, or external edges.
- Route branches through dedicated channels; never draw a return edge through a decision or another node.
- Split diagrams when the primary path is no longer readable. Prefer several focused diagrams over a dense poster.
- Use labels for the meaning of an edge, not for implementation commentary.
- Keep styles semantic: decisions use diamonds, systems use system styling, external boundaries use a distinct treatment, and notes stay outside the main path.

## Output

Keep the self-contained HTML and editable JSON together as the default deliverables. The HTML includes inline SVG and CSS for browser preview or embedding.

Run:

~~~bash
python3 scripts/diagram.py examples/swimlane.json -o build/swimlane.html --check
python3 scripts/diagram.py examples/system-map.json -o build/system-map.html --check
~~~

When the user explicitly requests a screenshot or PNG, add `--png build/swimlane.png` to the render command. PNG export uses a headless Chromium-family browser and checks `CHROME_BIN`, `PATH`, and standard install paths. Ordinary rendering and validation use Python 3.9+ and the standard library.

## Compatibility with legacy swimlane specs

The renderer accepts the former swimlane fields: `columns`, `w`/`h`, `x`/`y`, `shape`, `cls`, `meta_cls`, `tag_cls`, `meta_y`, `tag_y`, `pad_top`, `pad_bottom`, `_h_fixed`, `_viewbox`, `_rhythm`, `palette`, `labels`, `ext`, `dash`, `route`, and `label_at`. Only `_legacy_swimlane: true` selects historical spacing. Compact `columns` and caption metadata use normal validation. Existing fixed-coordinate specs retain their coordinates.

The CLI also accepts the former aliases `--out`, `--png`, and `-q`. The verification helper accepts both `source.html rendered.html` and the legacy `source.html --spec spec.json --html rendered.html` form.

## Boundaries

This skill does not provide company-specific process knowledge, logos, internal paths, private API names, or proprietary templates. Keep those in the user's project, outside the public skill. Do not copy private examples into examples/. Do not treat an extracted diagram as verified business truth; extraction is a starting point for review.

## Sequence diagrams

For interactions over time, use `type: sequence` with `participants`, `messages`, and optional `annotations`. Participants become top actor boxes with vertical lifelines. Messages are ordered by their list position, carry `from`, `to`, `label`, and an optional `kind` (`flow`, `request`, `response`, or `return`), and may preserve a reviewed legacy `label_at`.

Run `--check` to catch overlapping participants, invalid message references, non-monotonic rows, endpoint drift, out-of-viewBox geometry, and annotation overflow. Existing actor/lifeline/message SVGs can be extracted with the same `extract_svg.py` workflow; malformed historical arrow polygons are reported as warnings rather than silently treated as business semantics.

A spec that defines no diagram elements is reported as a warning and exits with code 2 instead of passing silently. An annotation without coordinates is placed after its associated message row. Notes after the same message stack vertically. The checker rejects overlapping annotations and boxes that cover participants or message lines. When extraction recognizes no diagram elements, it writes `type: unknown`, records and prints an incomplete-extraction warning, and exits with code 2, so a source that uses only unclassified inline SVG is not mistaken for a successful reverse engineering result.
