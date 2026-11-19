"""Solvers vs brute force on random graphs ≤ 10 nodes (CLAUDE.md property-test requirement)."""

import itertools

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from groundline.core.errors import NonUnique
from groundline.core.schemas import CLOSABLE_KINDS, Edge, Node, ProcessGraph
from groundline.graph import solvers as S
from tests.property.strategies import small_graphs

SET = settings(max_examples=150, deadline=None)


def closure(n: list[str], step: set[tuple[str, str]]) -> set[tuple[str, str]]:
    """Floyd–Warshall reflexive-transitive closure."""
    r = {(a, a) for a in n} | set(step)
    for k in n:
        for i in n:
            for j in n:
                if (i, k) in r and (k, j) in r:
                    r.add((i, j))
    return r


def flow_steps(g: ProcessGraph, blocked: set[str]) -> set[tuple[str, str]]:
    steps = set()
    for e in g.process_edges():
        kinds = (g.by_id[e.u].kind, g.by_id[e.v].kind)
        if e.v not in blocked:
            steps.add((e.u, e.v))
        if e.u not in blocked and "valve_check" not in kinds:
            steps.add((e.v, e.u))
    return steps


@SET
@given(small_graphs())
def test_reach_matches_closure(g: ProcessGraph) -> None:
    ids = [n.id for n in g.nodes]
    closed = {n.id for n in g.nodes if n.state == "closed"}
    r = closure(ids, flow_steps(g, closed))
    for a, b in itertools.product(ids, ids):
        if a in closed:
            continue
        assert S.reach(g, a, b) == ((a, b) in r and (b not in closed or a == b))


@SET
@given(small_graphs())
def test_reach_path_is_open_walk(g: ProcessGraph) -> None:
    ids = [n.id for n in g.nodes]
    for a, b in itertools.product(ids, ids):
        p = S.reach_path(g, a, b)
        if S.reach(g, a, b) and g.by_id[a].state != "closed":
            assert p[0] == a and p[-1] == b
            assert all(g.by_id[x].state != "closed" for x in p[1:])


def fed_brute(g: ProcessGraph, x: str, cut: set[str]) -> bool:
    ids = [n.id for n in g.nodes]
    steps = {(e.u, e.v) for e in g.process_edges() if e.v not in cut}
    r = closure(ids, steps)
    return any((s.id, x) in r for s in g.nodes if s.kind == "source" and s.id not in cut)


@SET
@given(small_graphs())
def test_min_cuts_match_subset_search(g: ProcessGraph) -> None:
    valves = sorted(n.id for n in g.nodes if n.kind in CLOSABLE_KINDS)
    for x in (n.id for n in g.nodes if n.kind != "source"):
        if not fed_brute(g, x, set()):
            assert S.min_cut_size(g, x) is None and S.min_cuts(g, x) == []
            continue
        cand = [v for v in valves if v != x]
        best: list[tuple[str, ...]] = []
        for k in range(1, len(cand) + 1):
            best = [c for c in itertools.combinations(cand, k) if not fed_brute(g, x, set(c))]
            if best:
                break
        size = S.min_cut_size(g, x)
        if not best:
            assert size is None
            continue
        assert size == len(best[0])
        if size <= 4:
            assert S.min_cuts(g, x) == best
            if len(best) == 1:
                assert S.isolate(g, x) == best[0]
            else:
                with pytest.raises(NonUnique):
                    S.isolate(g, x)


def reverse_paths(g: ProcessGraph, x: str) -> list[list[str]]:
    out: list[list[str]] = []

    def go(p: list[str]) -> None:
        out.append(p)
        for e in g.in_edges(p[-1]):
            if e.u not in p:
                go([*p, e.u])

    go([x])
    return out


@SET
@given(small_graphs(), st.sampled_from("PT"))
def test_first_upstream_matches_path_enumeration(g: ProcessGraph, letter: str) -> None:
    for x in (n.id for n in g.nodes):

        def cand(n: str, x: str = x) -> bool:
            return g.by_id[n].kind == "instrument" and g.by_id[n].tag.startswith(letter) and n != x

        firsts = {next(n for n in p if cand(n)) for p in reverse_paths(g, x) if any(cand(n) for n in p)}
        if not firsts:
            assert S.first_upstream(g, x, letter) is None
        elif len(firsts) == 1:
            assert S.first_upstream(g, x, letter) == firsts.pop()
        else:
            with pytest.raises(NonUnique):
                S.first_upstream(g, x, letter)


@SET
@given(small_graphs(max_nodes=7))
def test_unique_path_matches_permutations(g: ProcessGraph) -> None:
    ids = [n.id for n in g.nodes]
    arcs = {(e.u, e.v) for e in g.process_edges()}
    for a, b in itertools.permutations(ids, 2):
        mids = [i for i in ids if i not in (a, b)]
        paths = [
            (a, *m, b)
            for k in range(len(mids) + 1)
            for m in itertools.permutations(mids, k)
            if all(p in arcs for p in itertools.pairwise((a, *m, b)))
        ]
        if len(paths) > 1:
            with pytest.raises(NonUnique):
                S.unique_path(g, a, b)
        else:
            assert S.unique_path(g, a, b) == (paths[0] if paths else None)


def _tee_graph() -> ProcessGraph:
    k = {"a": "pump", "t1": "tee", "t2": "tee", "b": "vessel", "c": "vessel", "d": "pump"}
    nodes = tuple(Node.model_validate({"id": i, "kind": v, "tag": i.upper()}) for i, v in k.items())
    es = [("a", "t1"), ("t1", "t2"), ("t2", "b"), ("t1", "c"), ("d", "c")]
    return ProcessGraph(
        nodes=nodes, edges=tuple(Edge(id=f"e{i}", u=u, v=v, kind="process") for i, (u, v) in enumerate(es))
    )


def test_tee_connected_count_in_actuates() -> None:
    g = _tee_graph()
    e = g.edge_by_id
    assert S.tee_connected(g, e["e0"], e["e2"])  # a→t1→t2→b through two tees
    assert S.tee_connected(g, e["e0"], e["e3"])
    assert not S.tee_connected(g, e["e4"], e["e0"])  # d→c touches no tee
    assert not S.tee_connected(g, e["e3"], e["e4"])  # share c, which is not a tee
    assert S.count_in(g, "c") == 2 and S.count_in(g, "a") == 0
    sig = ProcessGraph(
        nodes=(*g.nodes, Node(id="k", kind="controller", tag="FIC-1")),
        edges=(*g.edges, Edge(id="s0", u="k", v="a", kind="signal")),
    )
    assert S.actuates(sig, "k") == "a" and S.actuates(sig, "a") is None


@SET
@given(small_graphs())
def test_tee_connected_symmetric_on_shared_tee(g: ProcessGraph) -> None:
    for e1, e2 in itertools.product(g.process_edges(), repeat=2):
        shared = {e1.u, e1.v} & {e2.u, e2.v}
        if e1.id != e2.id and any(g.by_id[s].kind == "tee" for s in shared):
            assert S.tee_connected(g, e1, e2) and S.tee_connected(g, e2, e1)
