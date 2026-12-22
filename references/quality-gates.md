# Quality gates

Before delivering a diagram:

1. Every edge references an existing node.
2. Node IDs are unique and semantic.
3. Nodes do not overlap.
4. Nodes stay inside their lane.
5. Connectors clear unrelated nodes. Each independent connector remains visible where paths converge. Only branches of the same relation share an initial trunk.
6. Every decision has a visible outcome label and a path for each meaningful outcome. The checker flags unlabeled or pathless decisions; the author still confirms that the outcomes are semantically complete.
7. Return, response, dependency, and external edges use a distinct style and are explained in a legend or note.
8. Text fits its node. Edge labels clear nodes, connectors, and other labels. Move long explanations to notes.
9. The primary path is readable in one direction.
10. The rendered artifact is inspected at the target viewport for clipping and ambiguous endpoints.

The `arrow-short-dogleg` check flags a sideways jog of up to 20 SVG units between parallel legs traveling in the same direction when the final leg is at most 30 units. It checks explicit routes as well as automatically routed edges. Legacy imports report it as a visual warning for review.

At a diamond tip, `decision-port-direction` checks the direction and length of the connecting segment. `decision-port-clearance` checks the remaining segments for clearance from that diamond, and `decision-branches-too-close` checks parallel segments from the same decision. `port-direction` checks that rectangle side ports are left and entered along their outward normal instead of sliding along the box border. These checks fail new layouts and report warnings on legacy imports.

`edge-crossing` flags a connector passing through the interior of another connector's segment. Overlapping segments, connector crossings, labels on connectors, and colliding labels fail automatic layouts. For legacy imports, these checks report visual warnings while retaining the original coordinates.

The bundled checker is intentionally conservative. A clean check is necessary but does not prove business semantics; review the source-grounded node and edge list as well. For a legacy diagram, use `extract_svg.py` followed by `verify_render.py` to catch structural drift.

The validator rejects non-orthogonal segments and geometry outside the viewBox. Keep routes and labels clear of lane names and subtitles. In sequence diagrams, check annotation stacking and participant bounds. Only extracted artwork uses warning-level checks for ambiguous decisions and historical visual issues.

Use `diagram.py source.html --diagnose --svg-index 0` for a read-only trace. For a baseline rebuild, `verify_render.py` compares box dimensions, diamond vertices, ordered path points, line endpoints, connector style and markers, text positions and available semantic IDs. A match does not compare computed browser CSS or prove the business meaning.
