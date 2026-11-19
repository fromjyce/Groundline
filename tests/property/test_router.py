"""Router properties (SPEC §5): no shared cells except declared crossings; orthogonal routes that
connect their declared ports; halo respected; routes never enter node blocks."""

from collections import defaultdict

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from groundline.core.errors import RouteFail
from groundline.core.rng import make_rng
from groundline.core.schemas import Layout, ProcessGraph
from groundline.families.pid.grammar import sample
from groundline.families.pid.layout import layout
from groundline.io.config import load_bins
from groundline.layout.router import DIRS, OPP, step

BINS = load_bins()


def build(seed: int, b: int) -> tuple[ProcessGraph, Layout]:
    g = sample(make_rng(seed, "g"), BINS[b])
    try:
        return g, layout(g, make_rng(seed, "l"), BINS[b])
    except RouteFail:
        assume(False)
        raise


def _dir(a: tuple[int, int], b: tuple[int, int]) -> str:
    return next(d for d, (dx, dy) in DIRS.items() if (a[0] + dx, a[1] + dy) == b)


def straight_cells(L: Layout) -> dict[str, dict[tuple[int, int], str]]:
    """edge -> {cell: axis} for straight, non-end cells."""
    out: dict[str, dict[tuple[int, int], str]] = {}
    for r in L.routes:
        pts = r.points
        out[r.edge_id] = {}
        for i in range(1, len(pts) - 1):
            d1, d2 = _dir(pts[i - 1], pts[i]), _dir(pts[i], pts[i + 1])
            if d1 == d2:
                out[r.edge_id][pts[i]] = "H" if d1 in "EW" else "V"
    return out


CASES = settings(max_examples=20, deadline=None)
GEN = dict(seed=st.integers(0, 2**31), b=st.sampled_from(sorted(BINS)))


@CASES
@given(**GEN)
def test_no_shared_cells_except_crossings(seed: int, b: int) -> None:
    _, L = build(seed, b)
    users: dict[tuple[int, int], list[str]] = defaultdict(list)
    for r in L.routes:
        assert len(set(r.points)) == len(r.points), "route revisits a cell"
        for c in r.points:
            users[c].append(r.edge_id)
    declared = {(c.at, frozenset(c.edges)) for c in L.crossings}
    for c, es in users.items():
        if len(es) > 1:
            assert len(es) == 2 and (c, frozenset(es)) in declared
    for x in L.crossings:
        assert x.style == "jump" and x.edges[0] != x.edges[1]
        hs = straight_cells(L)
        assert hs[x.edges[0]][x.at] == "H" and hs[x.edges[1]][x.at] == "V"  # hop edge is horizontal


@CASES
@given(**GEN)
def test_routes_orthogonal_and_connect_ports(seed: int, b: int) -> None:
    g, L = build(seed, b)
    blocks = {(p.x + i, p.y + j) for p in L.placed for i in range(p.w) for j in range(p.h)}
    for r in L.routes:
        e = g.edge_by_id[r.edge_id]
        for a, c in zip(r.points, r.points[1:], strict=False):
            assert abs(a[0] - c[0]) + abs(a[1] - c[1]) == 1
        assert not (set(r.points) & blocks)
        pu, pv = L.placed_by_id[e.u], L.placed_by_id[e.v]
        assert pu.ports[r.start_port] == r.points[0] and pv.ports[r.end_port] == r.points[-1]
        for p, cell in ((pu, r.points[0]), (pv, r.points[-1])):  # terminal touches its block
            assert any(
                step(cell, d) in {(p.x + i, p.y + j) for i in range(p.w) for j in range(p.h)} for d in DIRS
            )
    assert len(L.routes) == len(g.edges)


@CASES
@given(**GEN)
def test_halo_respected(seed: int, b: int) -> None:
    _, L = build(seed, b)
    gap = BINS[b].min_gap_cells
    sc = straight_cells(L)
    for e1, cells1 in sc.items():
        for (x, y), ax in cells1.items():
            for k in range(1, gap + 1):
                near = [(x, y - k), (x, y + k)] if ax == "H" else [(x - k, y), (x + k, y)]
                for e2, cells2 in sc.items():
                    if e2 != e1:
                        assert all(cells2.get(c) != ax for c in near), (e1, e2, (x, y), ax)


def test_opp_is_involution() -> None:
    assert all(OPP[OPP[d]] == d for d in DIRS)


def test_layout_deterministic() -> None:
    assert build(11, 4) == build(11, 4)
