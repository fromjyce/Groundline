"""P&ID layout: grid placement + routing assembled into the Layout schema."""

from __future__ import annotations

import numpy as np

from groundline.core.schemas import DifficultyVector, Layout, Placed, ProcessGraph
from groundline.families.pid.symbols import block_spec
from groundline.layout.grid import place
from groundline.layout.router import port_ends, route_all

LEGEND_ROWS = 10  # cells reserved under the drawing for the legend when choosing band count


def layout(g: ProcessGraph, rng: np.random.Generator, d: DifficultyVector) -> Layout:
    """Raises RouteFail if any edge cannot be routed (caller retries with a new seed offset)."""
    pl = place(g, lambda n: block_spec(g, n), rng, d.sweeps, legend_rows=LEGEND_ROWS)
    routes, crossings = route_all(g, pl, d.min_gap_cells)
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
