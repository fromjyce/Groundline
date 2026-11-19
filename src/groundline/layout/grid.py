"""Layered left→right placement on a cell grid (SPEC §5, Sugiyama-lite).

Family-agnostic: the family supplies a BlockSpec per node. Layers by longest path from sources over
process edges (back edges found by DFS are ignored), then ALAP compaction, barycentre ordering
(`sweeps` passes), and wrapping into horizontal bands so the sheet aspect stays near 3:2.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from groundline.core.schemas import Cell, ProcessGraph

GAP_X, GAP_Y, MARGIN, BAND_GAP = 4, 3, 4, 7


@dataclass(frozen=True)
class BlockSpec:
    """w, h in cells. in_rows/out_rows: rows on the left/right face for process ports, in order.
    sig_cols: columns on the top face for signal ports. point: a junction (tee) with 4 side ports."""

    w: int
    h: int
    in_rows: tuple[int, ...] = ()
    out_rows: tuple[int, ...] = ()
    sig_cols: tuple[int, ...] = ()
    point: bool = False


@dataclass(frozen=True)
class Placement:
    cols: int
    rows: int
    pos: dict[str, Cell]  # node -> top-left cell (x, y)
    specs: dict[str, BlockSpec]


def back_edges(g: ProcessGraph) -> set[str]:
    """Process edges closing a cycle under DFS from sources (then any unvisited node), in id order."""
    out = {n.id: [e for e in g.out_edges(n.id)] for n in g.nodes}
    color: dict[str, int] = {}
    back: set[str] = set()
    roots = [n.id for n in g.nodes if n.kind == "source"] + [n.id for n in g.nodes]
    for r in roots:
        if r in color:
            continue
        color[r] = 1
        stack = [(r, iter(out[r]))]
        while stack:
            node, it = stack[-1]
            e = next(it, None)
            if e is None:
                color[node] = 2
                stack.pop()
            elif color.get(e.v) == 1:
                back.add(e.id)
            elif e.v not in color:
                color[e.v] = 1
                stack.append((e.v, iter(out[e.v])))
    return back


def layers(g: ProcessGraph) -> dict[str, int]:
    """Longest-path layering then ALAP pull-right. Controllers sit in the layer of the valve they drive."""
    back = back_edges(g)
    dag = [(e.u, e.v) for e in g.process_edges() if e.id not in back]
    lay = {n.id: 0 for n in g.nodes}
    for _ in range(len(g.nodes)):
        moved = False
        for u, v in dag:
            if lay[v] < lay[u] + 1:
                lay[v], moved = lay[u] + 1, True
        if not moved:
            break
    succ: dict[str, list[str]] = {n.id: [] for n in g.nodes}
    for u, v in dag:
        succ[u].append(v)
    for _ in range(len(g.nodes)):
        moved = False
        for n in g.nodes:
            if succ[n.id] and min(lay[v] for v in succ[n.id]) - 1 > lay[n.id]:
                lay[n.id], moved = min(lay[v] for v in succ[n.id]) - 1, True
        if not moved:
            break
    for e in g.signal_edges():
        if g.by_id[e.u].kind == "controller":
            lay[e.u] = lay[e.v]
    return lay


def _order(g: ProcessGraph, lay: dict[str, int], rng: np.random.Generator, sweeps: int) -> list[list[str]]:
    nl = max(lay.values()) + 1
    cols = [[n.id for n in g.nodes if lay[n.id] == i] for i in range(nl)]
    for c in cols:
        rng.shuffle(c)
    for _ in range(sweeps):
        for i in range(1, nl):
            idx = {n: k for k, n in enumerate(cols[i - 1])}

            def bary(n: str, idx: dict[str, int] = idx) -> float:
                ps = [idx[e.u] for e in g.in_edges(n) if e.u in idx]
                return sum(ps) / len(ps) if ps else len(idx) / 2

            cols[i].sort(key=bary)
    for c in cols:  # controllers go on top of their column, above the process line
        c.sort(key=lambda n: g.by_id[n].kind != "controller")
    return cols


def place(
    g: ProcessGraph, spec_of: Callable[[str], BlockSpec], rng: np.random.Generator, sweeps: int,
    legend_rows: int = 0, aspect: float = 1.5,
) -> Placement:  # fmt: skip
    specs = {n.id: spec_of(n.id) for n in g.nodes}
    cols = _order(g, layers(g), rng, sweeps)
    heights = [sum(specs[n].h for n in c) + GAP_Y * (len(c) - 1) for c in cols]
    widths = [max(specs[n].w for n in c) + GAP_X for c in cols]

    def bands(nb: int) -> list[range]:
        cuts = np.linspace(0, len(cols), nb + 1).round().astype(int)
        return [range(int(a), int(b)) for a, b in itertools.pairwise(cuts) if b > a]

    def extent(bs: list[range]) -> tuple[int, int]:
        w = max(sum(widths[i] for i in b) for b in bs) - GAP_X + 2 * MARGIN
        h = sum(max(heights[i] for i in b) for b in bs) + BAND_GAP * (len(bs) - 1) + 2 * MARGIN
        return w, h

    def badness(nb: int) -> float:
        w, h = extent(bands(nb))
        return float(abs(np.log(w / (h + legend_rows) / aspect)))

    chosen = bands(min(range(1, 7), key=badness))
    pos: dict[str, Cell] = {}
    y0 = MARGIN
    for b in chosen:
        hmax = max(heights[i] for i in b)
        x = MARGIN
        for i in b:
            y = y0 + (hmax - heights[i]) // 2
            for n in cols[i]:
                pos[n] = (x + (widths[i] - GAP_X - specs[n].w) // 2, y)
                y += specs[n].h + GAP_Y
            x += widths[i]
        y0 += hmax + BAND_GAP
    w, h = extent(chosen)
    return Placement(cols=w, rows=h, pos=pos, specs=specs)
