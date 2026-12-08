"""Question programs Q1–Q6 for the P&ID family (SPEC §6). Answers come only from graph solvers.

Each program: answer type, balance rule (`want_for(i)`: the answer the generator requests for the
i-th item of a cell), grammar hints, and `compile(g, layout, rng, want) -> Question`. Programs raise
NoCandidate when the graph has no target meeting the balance rule; the caller resamples.
Question text names tags exactly as drawn. The answer-format line is added by the eval prompt (§10.1).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from groundline.core.errors import NoCandidate, NonUnique
from groundline.core.rng import pick
from groundline.core.schemas import (
    EQUIPMENT_KINDS,
    AnswerType,
    AnswerValue,
    Edge,
    Layout,
    ProcessGraph,
    QType,
    Question,
)  # fmt: skip
from groundline.families.pid.grammar import Hints
from groundline.graph import solvers as S

MIN_STUB_CELLS = 3  # Q4: each half of a split pipe keeps at least this many cells (TINY_ELEMENT otherwise)
IKIND = {"P": "pressure transmitter (PT)", "F": "flow transmitter (FT)", "T": "temperature transmitter (TT)",
         "L": "level transmitter (LT)"}  # fmt: skip
Q1_RULE = ("Pipes can carry flow in either direction, except that a check valve passes flow only in its "
           "marked direction and a closed valve blocks flow.")  # fmt: skip


def _equipment(g: ProcessGraph) -> list[str]:
    return [n.id for n in g.nodes if n.kind in EQUIPMENT_KINDS]


def _evidence(g: ProcessGraph, nodes: set[str], extra_edges: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Node ids plus every process edge with both ends in `nodes`, sorted."""
    edges = {e.id for e in g.process_edges() if e.u in nodes and e.v in nodes} | set(extra_edges)
    return tuple(sorted(nodes | edges))


def _tag(g: ProcessGraph, n: str) -> str:
    return g.by_id[n].tag


def q1_reach(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    """yes/no balanced by the caller; 'no' only where a closed valve is what blocks the route."""
    eq = _equipment(g)
    cands = []
    for a in eq:
        for b in eq:
            if a == b or any(e.v == b for e in g.out_edges(a)) or not S.reach(g, a, b, frozenset()):
                continue
            if S.reach(g, a, b) == bool(want):
                cands.append((a, b))
    if not cands:
        raise NoCandidate(f"Q1 want={want}")
    a, b = pick(rng, cands)
    text = pick(rng, [
        f"With the valves in the positions shown, can fluid get from {_tag(g, a)} to {_tag(g, b)} through the "
        f"piping? {Q1_RULE}",
        f"Is there an open flow route between {_tag(g, a)} and {_tag(g, b)}, starting at {_tag(g, a)}, with the "
        f"valves as drawn? {Q1_RULE}",
    ])  # fmt: skip
    return Question(qtype="Q1_REACH", text=text, answer_type="bool", answer=bool(want),
                    evidence=_evidence(g, set(S.reach_path(g, a, b))),
                    program=f"reach({_tag(g, a)},{_tag(g, b)})")  # fmt: skip


def q2_isolate(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    """Unique minimum valve set; want = requested set size 1–4."""
    cands = []
    for x in _equipment(g):
        if g.by_id[x].kind == "source":
            continue
        try:
            cut = S.isolate(g, x)
        except NonUnique:
            continue
        if cut is not None and len(cut) == want:
            cands.append((x, cut))
    if not cands:
        raise NoCandidate(f"Q2 size={want}")
    x, cut = pick(rng, cands)
    t = _tag(g, x)
    text = pick(rng, [
        f"Which valves must be closed to isolate {t} from every feed (IN) line, using as few valves as "
        f"possible? {Q1_RULE} Check valves cannot be closed.",
        f"To cut {t} off from all feed (IN) lines by closing the smallest number of valves, which valves "
        f"would you close? {Q1_RULE} Check valves cannot be closed.",
    ])  # fmt: skip
    region = {n for n in S.cut_candidates(g, x)} | set(cut) | {x}
    return Question(qtype="Q2_ISOLATE", text=text, answer_type="tag_set",
                    answer=tuple(sorted(_tag(g, v) for v in cut)), evidence=_evidence(g, region),
                    program=f"isolate({t})")  # fmt: skip


def q3_upstream(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    cands = []
    for x in _equipment(g):
        if g.by_id[x].kind == "source":
            continue
        for letter in sorted(IKIND):
            if sum(n.tag.startswith(f"{letter}T-") for n in g.nodes if n.kind == "instrument") < 2:
                continue
            try:
                ans = S.first_upstream(g, x, letter)
            except NonUnique:
                continue
            if ans is not None:
                cands.append((x, letter, ans))
    if not cands:
        raise NoCandidate("Q3")
    x, letter, ans = pick(rng, cands)
    t, kind = _tag(g, x), IKIND[letter]
    text = pick(rng, [
        f"Tracing the line upstream from {t} (against the flow arrows), which {kind} is reached first?",
        f"Which {kind} is the first one met when following the piping upstream from {t}, against the flow arrows?",
    ])  # fmt: skip
    path = S.between(g, ans, x)
    return Question(qtype="Q3_UPSTREAM_INSTR", text=text, answer_type="tag", answer=_tag(g, ans),
                    evidence=_evidence(g, set(path)), program=f"first_upstream({t},{letter}T)")  # fmt: skip


def q4_connected(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    """yes: the line out of A and the line into B meet at a junction dot. no: their routes cross with a
    jump. A has exactly one outgoing line and B one incoming line, neither is a tee."""

    def from_ok(e: Edge) -> bool:
        return g.by_id[e.u].kind != "tee" and len(g.out_edges(e.u)) == 1

    def into_ok(e: Edge) -> bool:
        return g.by_id[e.v].kind != "tee" and len(g.in_edges(e.v)) == 1

    E = g.edge_by_id
    pairs: set[tuple[str, str]] = set()
    if want:
        for t in (n.id for n in g.nodes if n.kind == "tee"):
            ins = [e for e in g.in_edges(t) if from_ok(e)]
            outs = [e for e in g.out_edges(t) if into_ok(e)]
            pairs |= {(i.id, o.id) for i in ins for o in outs}
    else:
        for x in L.crossings:
            if not all(_clear_of_ends(L.route_by_id[e].points, x.at) for e in x.edges):
                continue  # the junction twin would leave a one-cell stub too short to read
            for a, b in (x.edges, x.edges[::-1]):
                e1, e2 = E[a], E[b]
                if e1.kind == e2.kind == "process" and from_ok(e1) and into_ok(e2) and e1.u != e2.v \
                        and not S.tee_connected(g, e1, e2):  # fmt: skip
                    pairs.add((a, b))
    if not pairs:
        raise NoCandidate(f"Q4 want={want}")
    a, b = pick(rng, sorted(pairs))
    ta, tb = _tag(g, E[a].u), _tag(g, E[b].v)
    text = pick(
        rng,
        [
            f"Is the line leaving {ta} connected to the line entering {tb}?",
            f"Are the pipe coming out of {ta} and the pipe going into {tb} joined to each other?",
        ],
    )
    nodes = {E[a].u, E[a].v, E[b].u, E[b].v}
    return Question(qtype="Q4_CONNECTED_AT", text=text, answer_type="bool", answer=bool(want),
                    evidence=_evidence(g, nodes, (a, b)), program=f"connected(out({ta}),in({tb}))")  # fmt: skip


def _clear_of_ends(points: tuple[tuple[int, int], ...], cell: tuple[int, int]) -> bool:
    k = points.index(cell)
    return k >= MIN_STUB_CELLS and len(points) - k - 1 >= MIN_STUB_CELLS


def q5_inlets(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    cands = [n.id for n in g.nodes if n.kind in ("vessel", "tank") and S.count_in(g, n.id) == want]
    if not cands:
        raise NoCandidate(f"Q5 want={want}")
    v = pick(rng, cands)
    t = _tag(g, v)
    text = pick(
        rng,
        [
            f"How many separate process lines enter {t}? Signal lines do not count.",
            f"Count the incoming process pipes connected to {t} (not signal lines). How many are there?",
        ],
    )
    ins = g.in_edges(v)
    return Question(qtype="Q5_COUNT_INLETS", text=text, answer_type="int", answer=S.count_in(g, v),
                    evidence=_evidence(g, {v, *(e.u for e in ins)}), program=f"count_in({t})")  # fmt: skip


def q6_path(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    cands = []
    eq = _equipment(g)
    for a in eq:
        for b in eq:
            if a == b:
                continue
            try:
                p = S.unique_path(g, a, b)
            except NonUnique:
                continue
            tags = [n for n in p or () if g.by_id[n].kind != "tee"]
            if p is not None and 3 <= len(tags) <= 12:
                cands.append((a, b, p, tuple(_tag(g, n) for n in tags)))
    if not cands:
        raise NoCandidate("Q6")
    a, b, p, seq = pick(rng, cands)
    ta, tb = _tag(g, a), _tag(g, b)
    text = pick(rng, [
        f"Following the flow arrows from {ta} to {tb}, list in order every tagged item on the way, "
        f"starting with {ta} and ending with {tb}.",
        f"Give the sequence of tagged items passed when following the flow arrows from {ta} to {tb} "
        f"(include {ta} and {tb}).",
    ])  # fmt: skip
    return Question(qtype="Q6_PATH", text=text, answer_type="tag_seq", answer=seq,
                    evidence=_evidence(g, set(p)), program=f"path({ta},{tb})")  # fmt: skip


def q7_actuates(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    controllers = [n for n in g.nodes if n.kind == "controller"]
    cands: list[tuple[str, str]] = []
    for controller in controllers:
        valve_id = S.actuates(g, controller.id)
        if valve_id is not None:
            cands.append((controller.id, valve_id))
    if len([n for n in g.nodes if n.kind == "valve_control"]) < 2 or not cands:
        raise NoCandidate("Q7")
    controller_id, valve_id = pick(rng, cands)
    controller_tag = _tag(g, controller_id)
    valve_tag = _tag(g, valve_id)
    text = pick(
        rng,
        [
            f"Which control valve is actuated by controller {controller_tag}?",
            f"Following the dashed signal line from {controller_tag}, which control valve does it operate?",
        ],
    )
    return Question(
        qtype="Q7_ACTUATES",
        text=text,
        answer_type="tag",
        answer=valve_tag,
        evidence=_evidence(g, {controller_id, valve_id}, tuple(e.id for e in g.out_edges(controller_id, "signal"))),
        program=f"actuates({controller_tag})",
    )


def q8_convention(g: ProcessGraph, L: Layout, rng: np.random.Generator, want: AnswerValue | None) -> Question:
    """Convention twin: preserve the graph and answer, but reverse the rendered convention."""
    cands: list[tuple[str, str, tuple[str, ...]]] = []
    for a in _equipment(g):
        for b in _equipment(g):
            if a == b:
                continue
            try:
                path = S.unique_path(g, a, b)
            except NonUnique:
                continue
            if path is not None:
                seq = tuple(_tag(g, n) for n in path if g.by_id[n].kind != "tee")
                if 3 <= len(seq) <= 12:
                    cands.append((a, b, seq))
    if not cands:
        raise NoCandidate("Q8")
    a, b, seq = pick(rng, cands)
    ta, tb = _tag(g, a), _tag(g, b)
    text = (
        f"Following the flow arrows from {ta} to {tb}, list in order every tagged item on the way, "
        f"starting with {ta} and ending with {tb}."
    )
    return Question(
        qtype="Q8_CONVENTION",
        text=text,
        answer_type="tag_seq",
        answer=seq,
        evidence=_evidence(g, set(S.unique_path(g, a, b) or ())),
        program=f"path({ta},{tb})",
    )


Compile = Callable[[ProcessGraph, Layout, np.random.Generator, AnswerValue | None], Question]


@dataclass(frozen=True)
class Program:
    qtype: QType
    answer_type: AnswerType
    compile: Compile
    want_for: Callable[[int], AnswerValue | None]
    hints: Callable[[AnswerValue | None], Hints] = lambda w: Hints()
    mirrored: bool = False  # render right→left; the pair partner is the standard render (Q8)


PROGRAMS: dict[QType, Program] = {
    p.qtype: p
    for p in (
        Program("Q1_REACH", "bool", q1_reach, lambda i: i % 2 == 0),
        Program("Q2_ISOLATE", "tag_set", q2_isolate, lambda i: i % 4 + 1,
                lambda w: Hints(inlets=int(w) if isinstance(w, int) else None)),
        Program("Q3_UPSTREAM_INSTR", "tag", q3_upstream, lambda i: None),
        # Base is always a crossing ("no"); its twin joins the lines with a dot ("yes"). Every pair holds
        # both answers, so the scored set stays 50/50 while each pair differs by a single glyph.
        Program("Q4_CONNECTED_AT", "bool", q4_connected, lambda i: False),
        # 2–5 so the drop-one-feed twin (answer − 1) exists; base + twin together cover 1–5.
        Program("Q5_COUNT_INLETS", "int", q5_inlets, lambda i: i % 4 + 2,
                lambda w: Hints(inlets=int(w) if isinstance(w, int) else None)),
        Program("Q6_PATH", "tag_seq", q6_path, lambda i: None),
        Program("Q7_ACTUATES", "tag", q7_actuates, lambda i: None),
        Program("Q8_CONVENTION", "tag_seq", q8_convention, lambda i: None, mirrored=True),
    )
}  # fmt: skip
