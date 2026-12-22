# Layout rules

The renderer uses semantic columns and optional lanes. Keep the data model stable and let the renderer calculate coordinates.

- Assign a column to each step in the primary reading direction.
- Keep one primary path moving left to right. Use `return`, `response`, `dependency`, or `external` edge kinds for secondary relationships.
- Put nodes in the lane that owns the action. A system receiving a request belongs in its own lane when that boundary matters.
- Keep labels short enough to scan. Move rationale, source citations, and uncertainty to `meta`, `tag`, or a note outside the main path.
- Use a decision only when the outgoing alternatives matter. Label every outgoing decision edge.
- Automatic layouts align a path through decisions in adjacent columns of the same lane when the nodes can share a row. Mark the main outcome with `"primary": true` when the business path is known. Otherwise, continuing decisions take precedence. Stacked decisions favor the nearest outcome, and a fork with three or more outcomes favors a middle row. An isolated binary decision uses edge order to break ties.
- After reserving the main rows, align independent one-to-one chains in adjacent columns of the same lane wherever there is room. Give each parallel continuation its own row where possible.
- Use an explicit `route` only for a deliberate exception or a legacy reconstruction. New diagrams should rely on automatic routing.
- Distinct incoming edges use separate points on the target border. Independent outgoing edges use separate points on the source border. Decision outcomes use distinct diamond tips while free tips remain. When all four tips are occupied, an additional incoming edge may enter vertically at the midpoint of a slope.
- In automatic layouts, rectangles in different columns connect through their facing left/right sides: right to left when moving forward, left to right when returning. Use top/bottom ports for same-column connections, occupied sides or conflicts. Diagonal round trips can use complementary elbows. The router retries conflicting paths against the full drawing, including already routed edges. Pinned routes remain fixed. Leave and enter every port along its outward normal, and center the vertical channel in the gap between columns instead of leaving a short stub beside a port.
- When several connections enter the same side of a rectangle, keep an arrival on its source row or column wherever it has a clear run and the ports can stay separated.
- Enter and leave a diamond tip along its outward axis. Leave at least 12 SVG units before turning and keep later segments clear of the diamond and the other outcomes.
- Solid edges with the same meaning, style, and label can share an initial trunk when they leave the same port for nodes in the same column and lane. The renderer checks for a clear common turn. Place branch labels along the individual branches and check that the fork reads clearly at the target viewport.
- Where the facing sides share a clear path, align their ports and enter the target perpendicularly on one line. Keep decision ports at the diamond's tips. For an obstructed path, give the last turn enough room to read clearly.
- If a diagram has too many crossings or more than one dominant direction, split it into focused views.

For remaining conflicts use `--diagnose` to inspect endpoints and bends before changing the spec. The checker catches common geometric failures, but it cannot determine whether the business meaning is correct. Review the semantic inventory before treating a diagram as complete.
