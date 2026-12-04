from collections import Counter, deque

from hypothesis import given, settings
from hypothesis import strategies as st

from groundline.core.rng import make_rng
from groundline.core.schemas import ProcessGraph
from groundline.families.pid.grammar import Hints, sample
from groundline.io.config import load_bins

BINS = load_bins()


def _weakly_connected(g: ProcessGraph) -> bool:
    adj: dict[str, set[str]] = {n.id: set() for n in g.nodes}
    for e in g.edges:
        adj[e.u].add(e.v)
        adj[e.v].add(e.u)
    start = g.nodes[0].id
    seen, q = {start}, deque([start])
    while q:
        for y in adj[q.popleft()] - seen:
            seen.add(y)
            q.append(y)
    return len(seen) == len(g.nodes)


def check_invariants(g: ProcessGraph) -> None:
    assert _weakly_connected(g)
    for n in g.nodes:
        if n.kind not in ("source", "controller"):
            assert g.in_edges(n.id), f"{n.id} {n.kind} has no upstream process edge"
        if n.kind == "controller":
            assert len(g.in_edges(n.id, "signal")) == 1 and len(g.out_edges(n.id, "signal")) == 1
            assert not g.in_edges(n.id) and not g.out_edges(n.id)
        if n.kind in ("valve_gate", "valve_globe", "valve_control"):
            assert n.state in ("open", "closed")
        else:
            assert n.state is None
    tags = [n.tag for n in g.nodes if n.kind != "tee"]
    assert len(tags) == len(set(tags))
    assert [n.id for n in g.nodes] == sorted(n.id for n in g.nodes)
    assert [e.id for e in g.edges] == sorted(e.id for e in g.edges)
    assert len({e.id for e in g.edges}) == len(g.edges)
    for e in g.signal_edges():
        assert g.by_id[e.u].kind in ("instrument", "controller")
        assert g.by_id[e.v].kind in ("controller", "valve_control")


@settings(max_examples=60, deadline=None)
@given(seed=st.integers(0, 2**32 - 1), b=st.sampled_from(sorted(BINS)), k=st.none() | st.integers(1, 5))
def test_grammar_invariants(seed: int, b: int, k: int | None) -> None:
    g = sample(make_rng(seed), BINS[b], Hints(inlets=k))
    check_invariants(g)
    if k is not None:
        counts = [len(g.in_edges(n.id)) for n in g.nodes if n.kind in ("vessel", "tank")]
        assert k in counts or min(counts) > k


def test_deterministic() -> None:
    assert sample(make_rng(5), BINS[4]) == sample(make_rng(5), BINS[4])


def test_difficulty_grows_with_bin() -> None:
    sizes = [sum(len(sample(make_rng(s), BINS[b]).nodes) for s in range(20)) for b in sorted(BINS)]
    assert sizes == sorted(sizes)


def test_tag_conventions() -> None:
    g = sample(make_rng(3), BINS[4])
    prefix = {
        "tank": "T-1",
        "pump": "P-1",
        "heat_exchanger": "E-2",
        "vessel": "V-2",
        "valve_gate": "XV-3",
        "valve_globe": "XV-3",
        "valve_control": "CV-3",
        "valve_check": "NRV-3",
    }
    for n in g.nodes:
        if n.kind in prefix:
            assert n.tag.startswith(prefix[n.kind])
        if n.kind == "instrument":
            assert n.tag[1:3] == "T-" and n.tag[0] in "PFTL"
    kinds = Counter(n.kind for n in g.nodes)
    assert kinds["controller"] == BINS[4].n_loops
    assert kinds["instrument"] == BINS[4].n_instruments
