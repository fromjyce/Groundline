"""M0 spike: naive left-to-right layout and orthogonal A* routing on a cell grid. Throwaway."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field

import numpy as np

from sampler import Graph

DIRS = {"E": (0, 1), "W": (0, -1), "S": (1, 0), "N": (-1, 0)}
OPP = {"E": "W", "W": "E", "N": "S", "S": "N"}


class RouteFail(Exception):
    pass


def block_size(g: Graph, n: str) -> tuple[int, int]:
    """(w, h) in cells. Labels live inside the block so routes cannot run over them."""
    k = g.nodes[n].kind
    ports = max(len(g.pred(n)), len(g.succ(n)), 1)
    return {
        "source": (5, 1), "sink": (5, 1), "tee": (1, 1),
        "valve": (3, 2), "check": (3, 2), "instrument": (3, 4),
        "pump": (4, 4), "heat_exchanger": (4, 4),
        "vessel": (4, 2 + 2 * max(ports, 2)), "tank": (4, 2 + 2 * max(ports, 2)),
    }[k]


def port_rows(g: Graph, n: str, count: int) -> list[int]:
    k = g.nodes[n].kind
    if k in ("source", "sink", "tee"):
        return [0] * count
    if k in ("valve", "check"):
        return [1] * count
    if k == "instrument":
        return [3] * count
    if k in ("pump", "heat_exchanger"):
        return [2] * count
    return [2 + 2 * i for i in range(count)]  # vessel / tank


@dataclass
class Layout:
    cols: int
    rows: int
    pos: dict[str, tuple[int, int]]  # node -> (row, col) of block top-left
    size: dict[str, tuple[int, int]]
    routes: dict[str, list[tuple[int, int]]] = field(default_factory=dict)  # eid -> cells
    anchors: dict[str, tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=dict)
    crossings: list[tuple[tuple[int, int], str, str]] = field(default_factory=list)  # cell, h_eid, v_eid


def _back_edges(g: Graph) -> set[str]:
    color: dict[str, int] = {}
    back: set[str] = set()
    roots = [n for n in g.nodes if not g.pred(n)] + list(g.nodes)
    for r in roots:
        if r in color:
            continue
        stack = [(r, iter([e for e in g.edges if e[1] == r]))]
        color[r] = 1
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = 2
                stack.pop()
                continue
            eid, _, v = nxt
            if color.get(v) == 1:
                back.add(eid)
            elif v not in color:
                color[v] = 1
                stack.append((v, iter([e for e in g.edges if e[1] == v])))
    return back


def layers(g: Graph) -> dict[str, int]:
    back = _back_edges(g)
    dag = [(u, v) for eid, u, v in g.edges if eid not in back]
    lay = {n: 0 for n in g.nodes}
    for _ in range(len(g.nodes)):
        changed = False
        for u, v in dag:
            if lay[v] < lay[u] + 1:
                lay[v] = lay[u] + 1
                changed = True
        if not changed:
            break
    for _ in range(len(g.nodes)):  # ALAP: pull nodes right, next to their consumers
        changed = False
        for n in g.nodes:
            succ = [v for u, v in dag if u == n]
            if succ and min(lay[v] for v in succ) - 1 > lay[n]:
                lay[n] = min(lay[v] for v in succ) - 1
                changed = True
        if not changed:
            break
    return lay


def place(g: Graph, rng: np.random.Generator, sweeps: int) -> Layout:
    lay = layers(g)
    nl = max(lay.values()) + 1
    cols_of = [[n for n in g.nodes if lay[n] == i] for i in range(nl)]
    for c in cols_of:
        rng.shuffle(c)
    for _ in range(sweeps):
        for i in range(1, nl):
            idx = {n: k for k, n in enumerate(cols_of[i - 1])}
            def bary(n):
                ps = [idx[p] for p in g.pred(n) if p in idx]
                return sum(ps) / len(ps) if ps else len(idx) / 2
            cols_of[i].sort(key=bary)
    size = {n: block_size(g, n) for n in g.nodes}
    gap_x, gap_y, margin, band_gap = 4, 3, 4, 7
    heights = [sum(size[n][1] for n in c) + gap_y * (len(c) - 1) for c in cols_of]
    widths = [max(size[n][0] for n in c) + gap_x for c in cols_of]

    def bands(nb: int) -> list[range]:
        cuts = np.linspace(0, nl, nb + 1).round().astype(int)
        return [range(int(a), int(b)) for a, b in zip(cuts, cuts[1:]) if b > a]

    def extent(bs: list[range]) -> tuple[int, int]:
        w = max(sum(widths[i] for i in b) for b in bs) - gap_x + 2 * margin
        h = sum(max(heights[i] for i in b) for b in bs) + band_gap * (len(bs) - 1) + 2 * margin
        return w, h

    # serpentine-free wrap: each band reads left to right; pick band count giving aspect ~1.5
    best = min(range(1, 7), key=lambda nb: abs(np.log(extent(bands(nb))[0] / (extent(bands(nb))[1] + 14) / 1.5)))
    bs = bands(best)
    pos: dict[str, tuple[int, int]] = {}
    y0 = margin
    for b in bs:
        hmax = max(heights[i] for i in b)
        x = margin
        for i in b:
            wcol = widths[i] - gap_x
            y = y0 + (hmax - heights[i]) // 2
            for n in cols_of[i]:
                w, hh = size[n]
                pos[n] = (y, x + (wcol - w) // 2)
                y += hh + gap_y
            x += widths[i]
        y0 += hmax + band_gap
    cols, rows = extent(bs)
    return Layout(cols=cols, rows=rows, pos=pos, size=size)


def _astar(free, occ, starts, goals, cross_pen, bend_pen, rows, cols):
    """starts: [(cell, heading)]. goals: {cell: final_dir}. occ: cell -> 'H'|'V'|'B'|'X'.
    Crossing = entering an 'H'/'V' cell perpendicularly and leaving it straight."""
    pq, best, parent = [], {}, {}
    for cell, d in starts:
        if free(cell) and cell not in occ:
            st = (cell, d)
            best[st] = 0
            heapq.heappush(pq, (0, 0, st))
    tie = 0
    while pq:
        _, cost, st = heapq.heappop(pq)
        if cost > best.get(st, 1e18):
            continue
        cell, d = st
        if cell in goals and cell not in occ and d != OPP[goals[cell]]:
            path = [st]
            while path[-1] in parent:
                path.append(parent[path[-1]])
            return [c for c, _ in reversed(path)], [c for c in reversed(path)]
        for nd, (dr, dc) in DIRS.items():
            if nd == OPP[d] or (cell in occ and nd != d):
                continue
            nc = (cell[0] + dr, cell[1] + dc)
            if not (0 <= nc[0] < rows and 0 <= nc[1] < cols) or not free(nc):
                continue
            step = 1 + (bend_pen if nd != d else 0)
            o = occ.get(nc)
            if o is not None:
                if o in ("B", "X") or (o == "H") == (nd in ("E", "W")):
                    continue
                step += cross_pen
            nst = (nc, nd)
            ncost = cost + step
            if ncost < best.get(nst, 1e18):
                best[nst] = ncost
                parent[nst] = st
                tie += 1
                h = min(abs(nc[0] - g[0]) + abs(nc[1] - g[1]) for g in goals)
                heapq.heappush(pq, (ncost + h, ncost, nst))
    raise RouteFail


def route(g: Graph, L: Layout, cross_pen: int, bend_pen: int) -> None:
    blocked: set[tuple[int, int]] = set()
    for n, (r, c) in L.pos.items():
        w, h = L.size[n]
        blocked |= {(r + i, c + j) for i in range(h) for j in range(w)}
    # assign ports: in-ports sorted by source row, out-ports by target row
    out_port, in_port = {}, {}
    for n in g.nodes:
        outs = sorted([e for e in g.edges if e[1] == n], key=lambda e: L.pos[e[2]][0])
        ins = sorted([e for e in g.edges if e[2] == n], key=lambda e: L.pos[e[1]][0])
        r, c = L.pos[n]
        w, _ = L.size[n]
        for e, pr in zip(outs, port_rows(g, n, len(outs))):
            out_port[e[0]] = (r + pr, c + w)
        for e, pr in zip(ins, port_rows(g, n, len(ins))):
            in_port[e[0]] = (r + pr, c - 1)
    reserved: dict[tuple[int, int], set[str]] = {}
    for eid, u, v in g.edges:
        if g.nodes[u].kind != "tee":
            reserved.setdefault(out_port[eid], set()).add(eid)
        if g.nodes[v].kind != "tee":
            reserved.setdefault(in_port[eid], set()).add(eid)
    tee_used: dict[str, set[str]] = {n: set() for n in g.nodes if g.nodes[n].kind == "tee"}
    occ: dict[tuple[int, int], str] = {}
    owner: dict[tuple[int, int], str] = {}
    order = sorted(g.edges, key=lambda e: -_dist(L, e))
    for eid, u, v in order:
        def free(cell, eid=eid):
            return cell not in blocked and (cell not in reserved or eid in reserved[cell])
        starts = _ends(g, L, u, out_port[eid], tee_used, outgoing=True)
        goals = dict(_ends(g, L, v, in_port[eid], tee_used, outgoing=False))
        cells, states = _astar(free, occ, starts, goals, cross_pen, bend_pen, L.rows, L.cols)
        _commit(g, L, eid, u, v, cells, states, goals, occ, owner, tee_used)


def _dist(L, e):
    (r1, c1), (r2, c2) = L.pos[e[1]], L.pos[e[2]]
    return abs(r1 - r2) + abs(c1 - c2)


def _ends(g, L, n, port, tee_used, outgoing):
    """Start (outgoing) or goal (incoming) options: [(cell, heading_or_final_dir)]."""
    if g.nodes[n].kind != "tee":
        return [(port, "E")]
    r, c = L.pos[n]
    opts = []
    for d, (dr, dc) in sorted(DIRS.items()):
        if d in tee_used[n]:
            continue
        # outgoing: leave tee heading d; incoming: final step from neighbour into tee is OPP[d]
        opts.append(((r + dr, c + dc), d if outgoing else OPP[d]))
    return opts


def _commit(g, L, eid, u, v, cells, states, goals, occ, owner, tee_used):
    heads = [d for _, d in states]
    heads.append(goals[cells[-1]])
    for i, cell in enumerate(cells):
        din, dout = heads[i], heads[i + 1]
        if cell in occ:
            other = owner[cell]
            h, vv = (eid, other) if din in ("E", "W") else (other, eid)
            L.crossings.append((cell, h, vv))
            occ[cell] = "X"
        else:
            occ[cell] = ("H" if din in ("E", "W") else "V") if din == dout else "B"
            owner[cell] = eid
    if g.nodes[u].kind == "tee":
        r, c = L.pos[u]
        tee_used[u].add(next(d for d, (dr, dc) in DIRS.items() if (r + dr, c + dc) == cells[0]))
    if g.nodes[v].kind == "tee":
        r, c = L.pos[v]
        tee_used[v].add(next(d for d, (dr, dc) in DIRS.items() if (r + dr, c + dc) == cells[-1]))
    L.routes[eid] = cells
