"""Graph + Layout → Scene (pixel geometry at the exact size sent to the model).

Z-order: process pipes, signal lines, nodes, arrows, jumps, dots, labels, legend. Element ids are
assigned 1.. in that order, deterministically (sorted by ref within each layer).
"""

from __future__ import annotations

from groundline.core.schemas import (
    Crossing,
    Element,
    Layout,
    Placed,
    Point,
    Polyline,
    Primitive,
    ProcessGraph,
    Role,
    Scene,
    Text,
)  # fmt: skip
from groundline.families.pid import symbols as S
from groundline.families.pid.legend import legend
from groundline.render.geometry import (
    MIRRORED_HEADING,
    arrow_spot,
    arrowhead,
    dashes,
    gap_pieces,
    hop_pieces,
    mirror_x,
    restyle,
    scale,
    simplify,
)

C = S.C
HOP_R, UNDER_GAP = 6.0, 4.5
LONG_SIDE = 1536
MIN_WIDTH_UNITS = 1100.0  # legend needs room even on tiny sheets

Draft = tuple[Role, str, str | None, list[Primitive]]


def _center(cell: tuple[int, int]) -> Point:
    return ((cell[0] + 0.5) * C, (cell[1] + 0.5) * C)


def _anchor(port: str, cell: tuple[int, int]) -> Point:
    """Point where a pipe meets its node: block face for block ports, tee centre for tee sides."""
    x, y = _center(cell)
    toward = {
        "out": (-0.5, 0),
        "in": (0.5, 0),
        "sig": (0, 0.5),
        "E": (-1, 0),
        "W": (1, 0),
        "N": (0, 1),
        "S": (0, -1),
    }
    dx, dy = toward[port.rstrip("0123456789")]
    return (x + dx * C, y + dy * C)


def pipe_points(L: Layout, eid: str) -> list[Point]:
    r = L.route_by_id[eid]
    pts = [_anchor(r.start_port, r.points[0]), *map(_center, r.points), _anchor(r.end_port, r.points[-1])]
    return simplify(pts)


def _pipes(g: ProcessGraph, L: Layout) -> tuple[list[Draft], list[Draft]]:
    hops: dict[str, list[Point]] = {}
    gaps: dict[str, list[tuple[Point, float]]] = {}
    for x in L.crossings:
        cx, cy = _center(x.at)
        hops.setdefault(x.edges[0], []).append((cx, cy))
        gaps.setdefault(x.edges[1], []).append(((cx, cy - HOP_R), UNDER_GAP))
    pipes: list[Draft] = []
    jumps: list[Draft] = []
    for e in g.edges:
        pts = pipe_points(L, e.id)
        pieces, arcs = hop_pieces(pts, hops.get(e.id, []), HOP_R, S.LW)
        pieces = [q for p in pieces for q in gap_pieces(p, gaps.get(e.id, []))]
        if e.kind == "signal":
            dashed = dashes(pieces, 5, 3.5)
            if pieces and pieces[-1][-1] == pts[-1] and dashed and dashed[-1][-1] != pts[-1]:
                dashed.append([dashed[-1][-1], pts[-1]])
            pipes.append(
                (
                    "signal",
                    e.id,
                    None,
                    [Polyline(points=tuple(p), width=1.3) for p in dashed],
                )
            )
        else:
            pipes.append(("pipe", e.id, None, [Polyline(points=tuple(p), width=S.LW) for p in pieces if len(p) > 1]))
        jumps += [("jump", e.id, f"{int(a.cx // C)},{int(a.cy // C)}", [a]) for a in arcs]
    return pipes, jumps


def _arrows(g: ProcessGraph, L: Layout, crossings: tuple[Crossing, ...]) -> list[Draft]:
    avoid = [_center(x.at) for x in crossings]
    out: list[Draft] = []
    for e in g.process_edges():
        pts = pipe_points(L, e.id)
        spot = arrow_spot(pts, [*avoid, pts[0], pts[-1]], 1.5 * C, 1.1 * C)
        if spot is not None:
            (x, y), d = spot
            out.append(("arrow", e.id, d, [arrowhead(x, y, d, 5.5)]))
    return out


def _line(x1: float, y1: float, x2: float, y2: float, w: float = S.LW) -> Primitive:
    return Polyline(points=((x1, y1), (x2, y2)), width=w)


def _node(g: ProcessGraph, p: Placed) -> tuple[list[Primitive], list[Primitive]]:
    """(glyph primitives incl. internal pipe stubs, label primitives) in units."""
    nd = g.by_id[p.node_id]
    x0, y0, w, h = p.x * C, p.y * C, p.w * C, p.h * C
    cx, k = x0 + w / 2, nd.kind
    if k in ("source", "sink"):
        # Flag is 14 units tall (1 unit beyond its 12-unit cell each side, inside the routing clearance)
        # so the tag text has a margin instead of sitting on the border.
        return S.g_pentagon(x0, y0 - 1, w, h + 2), [Text(x=x0 + (w - 8) / 2 + 1, y=y0 + h / 2 - 0.5, size=9,
                                                         text=nd.tag)]  # fmt: skip
    if k in ("valve_gate", "valve_globe", "valve_check"):
        y = y0 + 1.5 * C
        glyph = S.g_check(cx, y) if k == "valve_check" else S.g_valve(cx, y, nd.state == "closed", k == "valve_globe")
        return [_line(x0, y, x0 + w, y), *glyph], [Text(x=cx, y=y0 + 0.5 * C, size=S.FONT, text=nd.tag)]
    if k == "valve_control":
        y = y0 + 1.5 * C
        body = [
            _line(x0, y, x0 + w, y),
            *S.g_valve(cx, y, nd.state == "closed"),
            _line(cx, y0, cx, y0 + 4, 1.3),
        ]
        return body + S.g_actuator(cx, y0 + 2, y), [Text(x=cx, y=y0 + 2.5 * C, size=S.FONT, text=nd.tag)]
    if k == "instrument":
        y, by = y0 + 3.5 * C, y0 + 1.3 * C
        body = [_line(x0, y, x0 + w, y), _line(cx, y, cx, by + 15, 1.2), *S.g_bubble(cx, by)]
        if any(n.startswith("sig") for n in p.ports):
            body.append(_line(cx, y0, cx, by - 15, 1.3))
        return body, S.two_line_tag(cx, by, nd.tag)
    if k == "controller":
        by = y0 + 1.6 * C
        stubs = [_line(x0 + (0.5 + 2 * i) * C, y0, x0 + (0.5 + 2 * i) * C, by - 17, 1.3)
                 for i in range(2) if f"sig{i}" in p.ports]  # fmt: skip
        return [*stubs, *S.g_controller(cx, by)], S.two_line_tag(cx, by, nd.tag, 8)
    if k in ("pump", "heat_exchanger"):
        y = y0 + 2.5 * C
        glyph = S.g_pump(cx, y) if k == "pump" else S.g_hx(cx, y)
        return [_line(x0, y, x0 + w, y), *glyph], [Text(x=cx, y=y0 + 0.5 * C, size=S.FONT, text=nd.tag)]
    return _vessel(g, p), [Text(x=cx, y=y0 + 0.5 * C, size=S.FONT, text=nd.tag)]


def _vessel(g: ProcessGraph, p: Placed) -> list[Primitive]:
    x0, y0, w, h = p.x * C, p.y * C, p.w * C, p.h * C
    bx0, bw = x0 + 0.5 * C, w - C
    out: list[Primitive] = []
    for name, (_, cy) in sorted(p.ports.items()):
        y = (cy + 0.5) * C
        out.append(_line(x0, y, bx0 + 2, y) if name.startswith("in") else _line(bx0 + bw - 2, y, x0 + w, y))
    body = S.g_vessel if g.by_id[p.node_id].kind == "vessel" else S.g_tank
    return out + body(bx0, y0 + C, bw, h - C)


def drafts(g: ProcessGraph, L: Layout) -> tuple[list[Draft], float, float]:
    """All elements in z-order (units) plus the sheet size in units."""
    pipes, jumps = _pipes(g, L)
    nodes: list[Draft] = []
    dots: list[Draft] = []
    labels: list[Draft] = []
    for p in L.placed:
        nd = g.by_id[p.node_id]
        glyph, label = _node(g, p) if nd.kind != "tee" else ([], [])
        if nd.kind == "tee":
            dots.append(("dot", nd.id, "tee", S.g_dot(*_center((p.x, p.y)))))
            continue
        variant = nd.kind + (f":{nd.state}" if nd.state else "")
        nodes.append(("node", nd.id, variant, glyph))
        labels.append(("label", nd.id, None, label))
    w_units = max(L.cols * C, MIN_WIDTH_UNITS)
    leg, leg_h = legend(0.0, L.rows * C, w_units)
    legend_drafts: list[Draft] = [("legend", ref, None, prims) for ref, prims in leg]
    pipes.sort(key=lambda d: d[0] == "signal")
    order = [*pipes, *nodes, *_arrows(g, L, L.crossings), *jumps, *dots, *labels]
    if L.mirrored:
        order = [_mirror(d, L.cols * C) for d in order]
    return [*order, *legend_drafts], w_units, L.rows * C + leg_h + 6


def _mirror(d: Draft, axis: float) -> Draft:
    """Reflect one drawing element; arrow headings swap E↔W so pixel reconstruction reads flow correctly."""
    role, ref, variant, prims = d
    if role == "arrow" and variant is not None:
        variant = MIRRORED_HEADING[variant]
    return (role, ref, variant, [mirror_x(p, axis) for p in prims])


def build_scene(g: ProcessGraph, L: Layout, long_side: int = LONG_SIDE) -> Scene:
    ds, w, h = drafts(g, L)
    s = long_side / max(w, h)
    elements, geometry = [], {}
    for i, (role, ref, variant, prims) in enumerate(ds, start=1):
        tag = g.by_id[ref].tag if role == "node" else None
        elements.append(Element(id=i, ref=ref, role=role, variant=variant, tag=tag))
        scaled = tuple(scale(p, s) for p in prims)
        geometry[i] = tuple(restyle(p, L.style) for p in scaled) if L.style is not None else scaled
    return Scene(width_px=round(w * s), height_px=round(h * s), elements=tuple(elements), geometry=geometry,
                 style=L.style)  # fmt: skip
