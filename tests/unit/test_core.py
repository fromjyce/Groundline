import numpy as np
import pytest
from pydantic import ValidationError

from groundline.core.errors import GroundlineError, NoCandidate, NonUnique, RouteFail
from groundline.core.hashing import canonical_json, config_hash, item_hash, sha256_hex
from groundline.core.rng import make_rng, pick
from groundline.core.schemas import Circle, Edge, Element, Node, ProcessGraph, Scene


def _g() -> ProcessGraph:
    return ProcessGraph(
        nodes=(
            Node(id="a", kind="source", tag="IN-401"),
            Node(id="b", kind="tee", tag="b"),
            Node(id="c", kind="valve_gate", tag="XV-301", state="closed"),
        ),
        edges=(
            Edge(id="e0", u="a", v="b", kind="process"),
            Edge(id="e1", u="b", v="c", kind="process"),
            Edge(id="s0", u="a", v="c", kind="signal"),
        ),
    )


def test_graph_helpers_and_cached_props_do_not_affect_equality() -> None:
    g, h = _g(), _g()
    assert g.by_id["c"].state == "closed"
    assert set(g.by_tag) == {"IN-401", "XV-301"}  # tees carry no visible tag
    assert g.edge_by_id["e1"].v == "c"
    assert [e.id for e in g.out_edges("a")] == ["e0"]
    assert [e.id for e in g.out_edges("a", "signal")] == ["s0"]
    assert [e.id for e in g.in_edges("c")] == ["e1"]
    assert len(g.process_edges()) == 2 and len(g.signal_edges()) == 1
    assert g.tags() == ("IN-401", "XV-301")
    assert g == h


def test_models_are_frozen_and_roundtrip() -> None:
    g = _g()
    with pytest.raises(ValidationError):
        g.nodes[0].tag = "x"  # type: ignore[misc]
    assert ProcessGraph.model_validate_json(g.model_dump_json()) == g
    s = Scene(
        width_px=4,
        height_px=4,
        elements=(Element(id=1, ref="a", role="node"),),
        geometry={1: (Circle(cx=1, cy=1, r=1, fill="ink", width=1),)},
    )
    assert Scene.model_validate_json(s.model_dump_json()) == s


def test_rng_is_deterministic_and_stream_separated() -> None:
    a = make_rng(1, "pid", 3).integers(0, 1 << 30, 5)
    b = make_rng(1, "pid", 3).integers(0, 1 << 30, 5)
    c = make_rng(1, "pid", 4).integers(0, 1 << 30, 5)
    assert np.array_equal(a, b) and not np.array_equal(a, c)
    assert pick(make_rng(0), ["x"]) == "x"
    with pytest.raises(ValueError):
        pick(make_rng(0), [])


def test_hashing() -> None:
    assert canonical_json({"b": 1, "a": [1, 2]}) == '{"a":[1,2],"b":1}'
    assert canonical_json(_g()) == canonical_json(_g())
    assert config_hash({"a": 1}) == config_hash({"a": 1}) != config_hash({"a": 2})
    assert sha256_hex("x") == sha256_hex(b"x")
    h = item_hash("0.1", {"a": 1}, 3, b"png")
    assert h == item_hash("0.1", {"a": 1}, 3, b"png")
    assert h != item_hash("0.1", {"a": 1}, 4, b"png")
    assert item_hash("0.1", {}, 12, b"3") != item_hash("0.1", {}, 1, b"23")  # length-prefixed


def test_errors_carry_codes() -> None:
    assert RouteFail("e1").code == "ROUTE_FAIL"
    assert NonUnique().code == "NONUNIQUE"
    assert NoCandidate("q").code == "NO_CANDIDATE"
    assert str(GroundlineError("SEP_FAIL", "d")) == "SEP_FAIL: d"
