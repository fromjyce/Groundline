"""Hand-built cases for every solver branch (complements the brute-force property tests)."""

import pytest

from groundline.core.errors import NonUnique
from groundline.core.schemas import Edge, Node, NodeKind, ProcessGraph
from groundline.graph import solvers as S


def mk(kinds: dict[str, NodeKind], es: list[tuple[str, str]], closed: tuple[str, ...] = ()) -> ProcessGraph:
    nodes = []
    for i, k in kinds.items():
        state = (
            ("closed" if i in closed else "open") if k.startswith("valve_") and k != "valve_check" else None
        )
        tag = i.upper() if k != "instrument" else f"{i[0].upper()}T-{len(nodes) + 100}"
        nodes.append(Node.model_validate({"id": i, "kind": k, "tag": tag, "state": state}))
    return ProcessGraph(
        nodes=tuple(nodes),
        edges=tuple(Edge(id=f"e{j:02d}", u=u, v=v, kind="process") for j, (u, v) in enumerate(es)),
    )


def test_isolate_unique_nonunique_none() -> None:
    # s → v1 → t → x   and   t also fed by bypass s → v2 → t: cut {v1, v2} is the only min cut
    g = mk(
        {"s": "source", "v1": "valve_gate", "v2": "valve_gate", "t": "tee", "x": "vessel"},
        [("s", "v1"), ("v1", "t"), ("s", "v2"), ("v2", "t"), ("t", "x")],
    )
    assert S.isolate(g, "x") == ("v1", "v2")
    # two valves in series: either one alone is a minimum cut → NONUNIQUE
    g2 = mk(
        {"s": "source", "a": "valve_gate", "b": "valve_gate", "x": "vessel"},
        [("s", "a"), ("a", "b"), ("b", "x")],
    )
    with pytest.raises(NonUnique):
        S.isolate(g2, "x")
    # valve-free path: cannot isolate
    g3 = mk({"s": "source", "x": "vessel"}, [("s", "x")])
    assert S.min_cut_size(g3, "x") is None and S.isolate(g3, "x") is None
    assert S.min_cut_size(g3, "s") is None
    # min cut larger than max_size is not enumerated
    k = {"s": "source", "x": "vessel"} | {f"v{i}": "valve_gate" for i in range(5)}
    g4 = mk(k, [e for i in range(5) for e in (("s", f"v{i}"), (f"v{i}", "x"))])  # type: ignore[arg-type]
    assert S.min_cut_size(g4, "x") == 5 and S.min_cuts(g4, "x") == []


def test_first_upstream_branches() -> None:
    # x ← p1 ← t ← p2 ← s  and  t ← p3 (another PT on a second inlet of t)
    g = mk(
        {
            "s": "source",
            "p2": "instrument",
            "t": "tee",
            "p1": "instrument",
            "x": "vessel",
            "q": "source",
            "p3": "instrument",
        },
        [("s", "p2"), ("p2", "t"), ("t", "p1"), ("p1", "x"), ("q", "p3"), ("p3", "t")],
    )
    assert S.first_upstream(g, "x", "P") == "p1"  # p1 shields p2 and p3
    with pytest.raises(NonUnique):
        S.first_upstream(g, "t", "P")  # p2 and p3 on different inlets
    assert S.first_upstream(g, "x", "T") is None


def test_reach_with_check_valve_and_evidence() -> None:
    g = mk(
        {"a": "pump", "c": "valve_check", "b": "vessel", "v": "valve_gate", "d": "vessel"},
        [("a", "c"), ("c", "b"), ("b", "v"), ("v", "d")],
        closed=("v",),
    )
    assert S.reach(g, "a", "b") and not S.reach(g, "b", "a")  # check valve blocks reverse
    assert not S.reach(g, "a", "d")  # closed valve
    assert S.reach_path(g, "a", "b") == ("a", "c", "b")
    assert "v" in S.reach_path(g, "a", "d")  # blocked: evidence includes the closed valve
