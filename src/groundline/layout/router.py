"""Orthogonal A* routing on the cell grid (SPEC §5).

cost = length + bend_pen·bends + cross_pen·crossings; node blocks and other edges' port cells are
impassable. Process edges are routed longest first, signal edges last. After each route, its straight
non-end cells cast a halo of `min_gap` cells to each side: another route may not enter a halo cell
moving parallel to the run (it may cross it perpendicularly). Crossings are straight-through only,
never at a bend, never twice in one cell, and are always drawn as jumps on the horizontal edge.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterator
from dataclasses import dataclass, field

from groundline.core.errors import RouteFail
from groundline.core.schemas import Cell, Crossing, Edge, ProcessGraph, Route
from groundline.layout.grid import Placement

DIRS: dict[str, Cell] = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}
OPP = {"E": "W", "W": "E", "N": "S", "S": "N"}


def axis(d: str) -> str:
    return "H" if d in ("E", "W") else "V"


def step(c: Cell, d: str) -> Cell:
    return (c[0] + DIRS[d][0], c[1] + DIRS[d][1])


@dataclass(frozen=True)
class End:
    """A route terminal: `cell` is where the route starts/ends; `d` is the heading leaving the node
    (start) or the final heading into the node (goal); `port` names it in Placed.ports."""

    cell: Cell
    d: str
    port: str


@dataclass
class _State:
    blocked: set[Cell]
    reserved: dict[Cell, set[str]]
    occ: dict[Cell, str] = field(default_factory=dict)  # 'H' | 'V' | 'B' | 'X'
    owner: dict[Cell, str] = field(default_factory=dict)
    halo: dict[Cell, set[str]] = field(default_factory=dict)  # axes forbidden for entry
    crossings: list[Crossing] = field(default_factory=list)


def port_ends(g: ProcessGraph, pl: Placement, e: Edge, start: bool) -> list[End]:
    """Candidate terminals of edge e at its u (start) or v (goal) node."""
    n = e.u if start else e.v
    sp, (x, y) = pl.specs[n], pl.pos[n]
    if sp.point:
        return [End(step((x, y), d), d if start else OPP[d], d) for d in sorted(DIRS)]
    if e.kind == "signal":
        sig = sorted([s for s in g.signal_edges() if n in (s.u, s.v)], key=lambda s: (s.v != n, s.id))
        k = sig.index(e)
        return [End((x + sp.sig_cols[min(k, len(sp.sig_cols) - 1)], y - 1), "N" if start else "S", f"sig{k}")]
    if start:
        outs = sorted(g.out_edges(n), key=lambda o: (_port_y(pl, o.v), o.id))
        k = outs.index(e)
        return [End((x + sp.w, y + sp.out_rows[min(k, len(sp.out_rows) - 1)]), "E", f"out{k}")]
    ins = sorted(g.in_edges(n), key=lambda i: (_port_y(pl, i.u), i.id))
    k = ins.index(e)
    return [End((x - 1, y + sp.in_rows[min(k, len(sp.in_rows) - 1)]), "E", f"in{k}")]


def _port_y(pl: Placement, n: str) -> int:
    return pl.pos[n][1]


def _neighbours(
    st: _State, eid: str, cell: Cell, d: str, goals: dict[Cell, End]
) -> Iterator[tuple[Cell, str, int]]:
    """Legal moves (next cell, heading, extra cost beyond 1) from `cell` heading `d`."""
    for nd in sorted(DIRS):
        if nd == OPP[d] or (cell in st.occ and nd != d):
            continue
        nc = step(cell, nd)
        if nc in st.blocked or (nc in st.reserved and eid not in st.reserved[nc]):
            continue
        is_goal = nc in goals and nc not in st.occ
        if not is_goal and axis(nd) in st.halo.get(nc, ()):
            continue
        o = st.occ.get(nc)
        if o is not None and (o in ("B", "X") or o == axis(nd)):
            continue
        yield nc, nd, (1 if o is not None else 0)


def _astar(st: _State, eid: str, starts: list[End], goals: list[End], cols: int, rows: int,
           pens: tuple[int, int]) -> list[tuple[Cell, str]]:  # fmt: skip
    """Returns [(cell, heading_on_entry)] from a start terminal to a goal terminal."""
    bend_pen, cross_pen = pens
    gmap = {gl.cell: gl for gl in goals}
    pq: list[tuple[int, int, Cell, str]] = []
    best: dict[tuple[Cell, str], int] = {}
    parent: dict[tuple[Cell, str], tuple[Cell, str]] = {}
    for s in starts:
        free = s.cell not in st.blocked and s.cell not in st.occ
        if free and (s.cell not in st.reserved or eid in st.reserved[s.cell]):
            best[(s.cell, s.d)] = 0
            heapq.heappush(pq, (0, 0, s.cell, s.d))
    while pq:
        _, cost, cell, d = heapq.heappop(pq)
        if cost > best[(cell, d)]:
            continue
        gl = gmap.get(cell)
        if gl is not None and cell not in st.occ and d != OPP[gl.d]:
            out = [(cell, d)]
            while out[-1] in parent:
                out.append(parent[out[-1]])
            return out[::-1]
        for nc, nd, crossing in _neighbours(st, eid, cell, d, gmap):
            c2 = cost + 1 + (bend_pen if nd != d else 0) + cross_pen * crossing
            if c2 < best.get((nc, nd), 1 << 30):
                best[(nc, nd)], parent[(nc, nd)] = c2, (cell, d)
                h = min(abs(nc[0] - q.cell[0]) + abs(nc[1] - q.cell[1]) for q in goals)
                heapq.heappush(pq, (c2 + h, c2, nc, nd))
    raise RouteFail(eid)


def _commit(st: _State, eid: str, path: list[tuple[Cell, str]], goal: End, min_gap: int) -> None:
    heads = [d for _, d in path] + [goal.d]
    for i, (cell, din) in enumerate(path):
        straight = din == heads[i + 1]
        if cell in st.occ:
            other = st.owner[cell]
            hop, under = (eid, other) if axis(din) == "H" else (other, eid)
            st.crossings.append(Crossing(at=cell, edges=(hop, under), style="jump"))
            st.occ[cell] = "X"
        else:
            st.occ[cell] = axis(din) if straight else "B"
            st.owner[cell] = eid
        if straight and 0 < i < len(path) - 1:
            side = ("N", "S") if axis(din) == "H" else ("E", "W")
            for sd in side:
                c = cell
                for _ in range(min_gap):
                    c = step(c, sd)
                    st.halo.setdefault(c, set()).add(axis(din))


def route_all(
    g: ProcessGraph, pl: Placement, min_gap: int, bend_pen: int = 4, cross_pen: int = 20
) -> tuple[tuple[Route, ...], tuple[Crossing, ...]]:
    """Route every edge. Raises RouteFail(edge_id) if any edge has no legal route."""
    blocked = {(x + i, y + j) for n, (x, y) in pl.pos.items() for i in range(pl.specs[n].w)
               for j in range(pl.specs[n].h)}  # fmt: skip
    ends = {e.id: (port_ends(g, pl, e, True), port_ends(g, pl, e, False)) for e in g.edges}
    reserved: dict[Cell, set[str]] = {}
    for eid, (ss, gs) in ends.items():
        for t in ss + gs:
            reserved.setdefault(t.cell, set()).add(eid)
    st = _State(blocked=blocked, reserved=reserved)
    border = {(x, y) for x in range(-1, pl.cols + 1) for y in (-1, pl.rows)}
    st.blocked |= border | {(x, y) for y in range(pl.rows) for x in (-1, pl.cols)}

    def length(e: Edge) -> int:
        (x1, y1), (x2, y2) = pl.pos[e.u], pl.pos[e.v]
        return abs(x1 - x2) + abs(y1 - y2)

    order = sorted(g.process_edges(), key=lambda e: (-length(e), e.id)) + sorted(
        g.signal_edges(), key=lambda e: (-length(e), e.id))  # fmt: skip
    routes = []
    for e in order:
        ss, gs = ends[e.id]
        path = _astar(st, e.id, ss, gs, pl.cols, pl.rows, (bend_pen, cross_pen))
        start = next(s for s in ss if s.cell == path[0][0])
        goal = next(q for q in gs if q.cell == path[-1][0])
        _commit(st, e.id, path, goal, min_gap)
        for t in ss + gs:  # a tee side is used once; free the siblings' claim on the others
            if t.cell in (start.cell, goal.cell):
                st.reserved[t.cell] = {e.id}
        routes.append(Route(edge_id=e.id, points=tuple(c for c, _ in path), start_port=start.port,
                            end_port=goal.port))  # fmt: skip
    return tuple(sorted(routes, key=lambda r: r.edge_id)), tuple(st.crossings)
