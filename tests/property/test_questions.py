"""Question programs: answer = solver on the tags named in the program; types and balance rules hold."""

import re
from collections import defaultdict

import pytest

from groundline.core.errors import GroundlineError, NoCandidate
from groundline.core.rng import make_rng
from groundline.core.schemas import Edge, Layout, Node, ProcessGraph, Question
from groundline.families.pid.grammar import sample
from groundline.families.pid.layout import layout
from groundline.families.pid.questions import PROGRAMS, q2_isolate
from groundline.graph import solvers as S
from groundline.io.config import load_bins

BINS = load_bins()


def generate(qtype: str, n: int) -> list[tuple[ProcessGraph, Layout, Question]]:
    out = []
    P = PROGRAMS[qtype]  # type: ignore[index]
    for i in range(n):
        b = i % len(BINS)
        w = P.want_for(i)
        for attempt in range(12):  # = generator retry budget (cli.ATTEMPTS)
            g = sample(make_rng(i, qtype, attempt), BINS[b], P.hints(w))
            try:
                L = layout(g, make_rng(i, "l", attempt), BINS[b])
                out.append((g, L, P.compile(g, L, make_rng(i, "q", attempt), w)))
                break
            except GroundlineError:
                continue
    return out


@pytest.fixture(scope="module")
def items() -> dict[str, list[tuple[ProcessGraph, Layout, Question]]]:
    return {q: generate(q, 15) for q in PROGRAMS}


def args(q: Question) -> list[str]:
    inner = re.fullmatch(r"\w+\((.*)\)", q.program)
    assert inner
    return re.findall(r"[A-Z]+-\d+", inner.group(1))


def resolve(g: ProcessGraph, L: Layout, q: Question) -> object:
    """Recompute the answer from the program's named tags only."""
    n = {t: g.by_tag[t].id for t in args(q)}
    a = [n[t] for t in args(q)]
    if q.qtype == "Q1_REACH":
        return S.reach(g, a[0], a[1])
    if q.qtype == "Q2_ISOLATE":
        cut = S.isolate(g, a[0])
        return tuple(sorted(g.by_id[v].tag for v in cut or ()))
    if q.qtype == "Q3_UPSTREAM_INSTR":
        letter = q.program.split(",")[1][0]
        return g.by_id[S.first_upstream(g, a[0], letter) or ""].tag
    if q.qtype == "Q4_CONNECTED_AT":
        e1 = next(e for e in g.process_edges() if e.u == a[0])
        e2 = next(e for e in g.process_edges() if e.v == a[1])
        return S.tee_connected(g, e1, e2)
    if q.qtype == "Q5_COUNT_INLETS":
        return S.count_in(g, a[0])
    p = S.unique_path(g, a[0], a[1]) or ()
    return tuple(g.by_id[x].tag for x in p if g.by_id[x].kind != "tee")


@pytest.mark.parametrize("qtype", sorted(PROGRAMS))
def test_answers_match_solver_and_types(qtype: str, items: dict) -> None:  # type: ignore[type-arg]
    got = items[qtype]
    assert len(got) >= 10, f"{qtype}: only {len(got)}/15 compiled within 12 attempts"
    for g, L, q in got:
        assert q.qtype == qtype and q.answer_type == PROGRAMS[qtype].answer_type  # type: ignore[index]
        assert resolve(g, L, q) == q.answer
        for t in args(q):
            assert t in q.text, (t, q.text)
        assert set(q.evidence) <= {n.id for n in g.nodes} | {e.id for e in g.edges}
        assert q.evidence == tuple(sorted(q.evidence))
        tags = set(g.tags())
        match q.answer_type:
            case "bool":
                assert isinstance(q.answer, bool)
            case "int":
                assert isinstance(q.answer, int) and 1 <= q.answer <= 5
            case "tag":
                assert q.answer in tags
            case "tag_set":
                assert isinstance(q.answer, tuple) and 1 <= len(q.answer) <= 4
                assert list(q.answer) == sorted(q.answer) and set(q.answer) <= tags
            case "tag_seq":
                assert isinstance(q.answer, tuple) and 3 <= len(q.answer) <= 12
                assert (q.answer[0], q.answer[-1]) == tuple(args(q))


def test_balance_rules_satisfiable(items: dict) -> None:  # type: ignore[type-arg]
    seen = defaultdict(set)
    for qtype, got in items.items():
        for _, _, q in got:
            seen[qtype].add(len(q.answer) if q.answer_type == "tag_set" else q.answer)
    assert seen["Q1_REACH"] == {True, False}
    assert seen["Q4_CONNECTED_AT"] == {True, False}
    assert seen["Q5_COUNT_INLETS"] == {1, 2, 3, 4, 5}
    assert {1, 2} <= seen["Q2_ISOLATE"]


def test_q4_no_pairs_really_cross(items: dict) -> None:  # type: ignore[type-arg]
    for g, L, q in items["Q4_CONNECTED_AT"]:
        if not q.answer:
            a, b = args(q)
            e1 = next(e for e in g.process_edges() if e.u == g.by_tag[a].id)
            e2 = next(e for e in g.process_edges() if e.v == g.by_tag[b].id)
            assert any(set(x.edges) == {e1.id, e2.id} for x in L.crossings)


def test_q2_skips_nonunique_targets() -> None:
    nodes = (
        Node(id="s", kind="source", tag="IN-401"),
        Node(id="a", kind="valve_gate", tag="XV-301", state="open"),
        Node(id="b", kind="valve_gate", tag="XV-302", state="open"),
        Node(id="x", kind="vessel", tag="V-201"),
    )
    g = ProcessGraph(
        nodes=nodes,
        edges=tuple(
            Edge(id=f"e{i}", u=u, v=v, kind="process") for i, (u, v) in enumerate([("s", "a"), ("a", "b"), ("b", "x")])
        ),
    )
    L = Layout(cols=1, rows=1, placed=(), routes=(), crossings=())
    with pytest.raises(NoCandidate):
        q2_isolate(g, L, make_rng(0), 1)  # XV-301 or XV-302 alone both isolate V-201
