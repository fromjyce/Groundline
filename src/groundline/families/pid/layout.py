"""P&ID layout: grid placement + routing assembled into the Layout schema."""

from __future__ import annotations

import numpy as np

from groundline.core.errors import RouteFail
from groundline.core.schemas import DifficultyVector, Layout, Placed, ProcessGraph, Route
from groundline.families.pid.symbols import block_spec
from groundline.layout.grid import Placement, place
from groundline.layout.router import DIRS, port_ends, route_all, step

LEGEND_ROWS = 10  # cells reserved under the drawing for the legend when choosing band count


def layout(g: ProcessGraph, rng: np.random.Generator, d: DifficultyVector) -> Layout:
    """Raises RouteFail if any edge cannot be routed (caller retries with a new seed offset)."""
    pl = place(g, lambda n: block_spec(g, n), rng, d.sweeps, legend_rows=LEGEND_ROWS)
    return _assemble(g, pl, d.min_gap_cells)


def same_topology(a: ProcessGraph, b: ProcessGraph) -> bool:
    """True when a and b differ at most in node state (valve open/closed); layout ignores state."""

    def key(g: ProcessGraph) -> tuple[tuple[str, ...], ...]:
        return tuple((n.id, n.kind, n.tag) for n in g.nodes) + tuple((e.id, e.u, e.v, e.kind) for e in g.edges)

    return key(a) == key(b)


def twin_layout(
    base_graph: ProcessGraph,
    base: Layout,
    twin: ProcessGraph,
    d: DifficultyVector,
    new_tees: dict[str, tuple[int, int]] | None = None,
) -> Layout:
    """Layout for a minimal-pair twin that keeps every base placement fixed (SPEC §7.4).

    State-only mutations reuse the base layout unchanged, so the only pixel difference is the edited
    glyph. Topology mutations keep every node block where it was and re-route edges only. Raises
    RouteFail when the twin cannot be drawn on the base placement (e.g. a block must grow, or a node
    is new); the caller must then reject the twin rather than re-layout the whole sheet."""
    if same_topology(base_graph, twin) and not new_tees:
        return base
    base_pos = {p.node_id: (p.x, p.y) for p in base.placed} | dict(new_tees or {})
    twin_ids = {n.id for n in twin.nodes}
    if not twin_ids <= set(base_pos):
        raise RouteFail("twin adds nodes; base placement cannot be kept")
    pos = {n: base_pos[n] for n in sorted(twin_ids)}
    base_specs = {n.id: block_spec(base_graph, n.id) for n in base_graph.nodes}
    base_specs |= {n: block_spec(twin, n) for n in new_tees or {}}
    specs = {}
    for n in sorted(twin_ids):
        spec, old = block_spec(twin, n), base_specs[n]
        if (spec.w, spec.h) == (old.w, old.h):
            specs[n] = spec
        elif spec.w <= old.w and spec.h <= old.h and spec.point == old.point:
            specs[n] = old  # keep the larger drawn block (e.g. a vessel that lost an inlet)
        else:
            raise RouteFail(f"twin needs a larger block for {n}")
    twin_l = _assemble(twin, Placement(cols=base.cols, rows=base.rows, pos=pos, specs=specs), d.min_gap_cells)
    twin_l = twin_l.model_copy(update={"mirrored": base.mirrored, "style": base.style})
    kept = route_overlap(base, twin_l)
    if kept < MIN_ROUTE_OVERLAP:
        raise RouteFail(f"twin re-routes too much of the sheet ({kept:.0%} of route cells kept)")
    return twin_l


MIN_ROUTE_OVERLAP = 0.90


def route_overlap(base: Layout, twin: Layout) -> float:
    """Share of the base's route cells (for edges present in both) that the twin draws identically."""
    shared = set(base.route_by_id) & set(twin.route_by_id)
    total = sum(len(base.route_by_id[e].points) for e in shared)
    same = sum(len(set(base.route_by_id[e].points) & set(twin.route_by_id[e].points)) for e in shared)
    return same / total if total else 1.0


def _assemble(g: ProcessGraph, pl: Placement, min_gap: int) -> Layout:
    routes, crossings = route_all(g, pl, min_gap)
    ports: dict[str, dict[str, tuple[int, int]]] = {n.id: {} for n in g.nodes}
    for e in g.edges:
        r = next(r for r in routes if r.edge_id == e.id)
        for start, cell in ((True, r.points[0]), (False, r.points[-1])):
            end = next(t for t in port_ends(g, pl, e, start) if t.cell == cell)
            ports[e.u if start else e.v][end.port] = cell
    placed = tuple(
        Placed(node_id=n, x=x, y=y, w=pl.specs[n].w, h=pl.specs[n].h, ports=dict(sorted(ports[n].items())))
        for n, (x, y) in sorted(pl.pos.items())
    )
    return Layout(cols=pl.cols, rows=pl.rows, placed=placed, routes=routes, crossings=crossings)


def join_layout(base: Layout, tee: str, cell: tuple[int, int], splits: dict[str, tuple[str, str]]) -> Layout:
    """Q4 twin layout: put a junction at a crossing cell and split the two crossing routes there.

    Every route keeps its exact cells, so in the drawing the only change is jump arc → junction dot
    (plus flow arrows re-spaced on the now-shorter pipes). `splits` maps each crossing edge id to the
    ids of its (into-junction, out-of-junction) halves. Raises RouteFail if the cell is not a crossing
    of exactly those routes."""
    if not any(x.at == cell and set(x.edges) == set(splits) for x in base.crossings):
        raise RouteFail(f"{cell} is not a crossing of {sorted(splits)}")
    routes = {r.edge_id: r for r in base.routes if r.edge_id not in splits}
    for edge_id, (first_id, second_id) in splits.items():
        r = base.route_by_id[edge_id]
        k = r.points.index(cell)
        first, second = r.points[:k], r.points[k + 1 :]
        if not first or not second:
            raise RouteFail(f"crossing at a route end of {edge_id}")
        routes[first_id] = Route(edge_id=first_id, points=first, start_port=r.start_port,
                                 end_port=_heading(cell, first[-1]))  # fmt: skip
        routes[second_id] = Route(edge_id=second_id, points=second, start_port=_heading(cell, second[0]),
                                  end_port=r.end_port)  # fmt: skip
    ports = {d: step(cell, d) for d in sorted(DIRS)}
    placed = sorted([*base.placed, Placed(node_id=tee, x=cell[0], y=cell[1], w=1, h=1, ports=ports)],
                    key=lambda p: p.node_id)  # fmt: skip
    return base.model_copy(update={
        "placed": tuple(placed),
        "routes": tuple(sorted(routes.values(), key=lambda r: r.edge_id)),
        "crossings": tuple(x for x in base.crossings if x.at != cell),
    })  # fmt: skip


def _heading(origin: tuple[int, int], neighbour: tuple[int, int]) -> str:
    return next(d for d in DIRS if step(origin, d) == neighbour)
