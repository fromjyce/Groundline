"""Pure P&ID twin mutations (SPEC §8)."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from groundline.core.errors import GroundlineError
from groundline.core.schemas import VALVE_KINDS, Cell, Edge, Layout, Node, ProcessGraph, QType, Question
from groundline.families.pid.answers import answer_question

Mutation = Callable[[ProcessGraph, Question], ProcessGraph]


def _replace(
    graph: ProcessGraph,
    nodes: Sequence[Node] | None = None,
    edges: Sequence[Edge] | None = None,
) -> ProcessGraph:
    return ProcessGraph(
        nodes=tuple(sorted(nodes if nodes is not None else graph.nodes, key=lambda n: n.id)),
        edges=tuple(sorted(edges if edges is not None else graph.edges, key=lambda e: e.id)),
        meta=graph.meta,
    )


def q1_toggle(graph: ProcessGraph, question: Question) -> ProcessGraph:
    valves = [n for n in graph.nodes if n.kind in ("valve_gate", "valve_globe", "valve_control")]
    for valve in sorted(valves, key=lambda n: n.id):
        state = "closed" if valve.state != "closed" else "open"
        nodes = [n if n.id != valve.id else Node(id=n.id, kind=n.kind, tag=n.tag, state=state) for n in graph.nodes]
        twin = _replace(graph, nodes)
        if answer_question(twin, question) != question.answer:
            return twin
    return graph


def q5_drop_feed(graph: ProcessGraph, question: Question) -> ProcessGraph:
    """Remove one dead-end feed line (source → valve → target) into the counted vessel.

    The vessel keeps its drawn size and every other block stays where it was, so the twin differs by one
    erased inlet line. The bottom-most removable inlet is chosen so the remaining inlets keep their ports."""
    target = graph.by_tag.get(question.program.removeprefix("count_in(").removesuffix(")"))
    if target is None or target.kind not in ("tank", "vessel"):
        return graph
    for edge in sorted(graph.in_edges(target.id), key=lambda e: e.id, reverse=True):
        chain = _feed_chain(graph, edge)
        if chain is None:
            continue
        drop_nodes = set(chain)
        nodes = [n for n in graph.nodes if n.id not in drop_nodes]
        edges = [e for e in graph.edges if e.u not in drop_nodes and e.v not in drop_nodes]
        twin = _replace(graph, nodes, edges)
        if answer_question(twin, question) != question.answer:
            return twin
    return graph


def _feed_chain(graph: ProcessGraph, edge: Edge) -> tuple[str, ...] | None:
    """Nodes of an isolated feed ending in `edge` (source, then inline valves), or None if the line is
    shared with anything else (removing it would change more than one line)."""
    chain: list[str] = []
    node = edge.u
    while True:
        n = graph.by_id[node]
        touching = [e for e in graph.edges if node in (e.u, e.v)]
        # only a source and its inline valves form a removable feed: never a pump, exchanger or vessel
        if len(touching) > 2 or not (n.kind == "source" or n.kind in VALVE_KINDS) or len(chain) > 3:
            return None
        chain.append(node)
        if n.kind == "source":
            return tuple(chain) if len(touching) == 1 else None
        ins = graph.in_edges(node)
        if len(ins) != 1 or len(graph.out_edges(node)) != 1:
            return None
        node = ins[0].u


def q2_make_check_valve(graph: ProcessGraph, question: Question) -> ProcessGraph:
    """Replace one valve of the unique minimum cut with a check valve (same footprint, cannot be closed).

    Isolation must then use other valves, so the answer set changes. The tag is renumbered into the
    check-valve series (NRV-3xx) to match the legend convention."""
    used = {n.tag for n in graph.nodes}
    for tag in sorted(question.answer if isinstance(question.answer, tuple) else ()):
        valve = graph.by_tag.get(tag)
        if valve is None or valve.kind not in ("valve_gate", "valve_globe"):
            continue
        new_tag = "NRV-" + tag.split("-", 1)[1]
        if new_tag in used:
            continue
        node = Node(id=valve.id, kind="valve_check", tag=new_tag, state=None)
        twin = _replace(graph, [node if n.id == valve.id else n for n in graph.nodes])
        try:
            answer = answer_question(twin, question)
        except (GroundlineError, ValueError):
            continue
        if answer and answer != question.answer:
            return twin
    return graph


def q3_retype_instrument(graph: ProcessGraph, question: Question) -> ProcessGraph:
    """Change the answer instrument's measured variable (e.g. PT-142 → TT-142): one bubble label.

    The first upstream instrument of the asked kind is then a different one further up the line."""
    if not isinstance(question.answer, str):
        return graph
    instrument = graph.by_tag.get(question.answer)
    if instrument is None or instrument.kind != "instrument":
        return graph
    if any(e.kind == "signal" and instrument.id in (e.u, e.v) for e in graph.edges):
        return graph  # a controller's letter must keep matching its sensor (PIC reads PT)
    used = {n.tag for n in graph.nodes}
    letter, number = question.answer[0], question.answer.split("-", 1)[1]
    for other in ("P", "F", "T", "L"):
        new_tag = f"{other}T-{number}"
        if other == letter or new_tag in used:
            continue
        node = instrument.model_copy(update={"tag": new_tag})
        twin = _replace(graph, [node if n.id == instrument.id else n for n in graph.nodes])
        try:
            answer = answer_question(twin, question)
        except (GroundlineError, ValueError):
            continue
        if answer and answer != question.answer:
            return twin
    return graph


def relabel_on_path(graph: ProcessGraph, question: Question) -> ProcessGraph:
    """Renumber one intermediate valve on the asked path (XV-317 → XV-3nn): one label changes.

    The ordered tag sequence then differs in exactly one position; endpoints (named in the question)
    are never touched, so the question text stays identical."""
    if not isinstance(question.answer, tuple) or len(question.answer) < 3:
        return graph
    used = {n.tag for n in graph.nodes}
    for tag in question.answer[1:-1]:
        node = graph.by_tag.get(tag)
        if node is None or node.kind not in ("valve_gate", "valve_globe", "valve_check", "valve_control"):
            continue
        prefix, number = tag.split("-", 1)
        for step in range(1, 100):
            new_tag = f"{prefix}-{(int(number) - 300 + step) % 100 + 300:03d}"
            if new_tag in used:
                continue
            twin = _replace(
                graph, [n.model_copy(update={"tag": new_tag}) if n.id == node.id else n for n in graph.nodes]
            )
            if answer_question(twin, question) != question.answer:
                return twin
            break
    return graph


def q7_repoint(graph: ProcessGraph, question: Question) -> ProcessGraph:
    controllers = [n for n in graph.nodes if n.kind == "controller"]
    valves = [n for n in graph.nodes if n.kind == "valve_control"]
    if not controllers or len(valves) < 2:
        return graph
    ctrl_tag = question.program.removeprefix("actuates(").removesuffix(")")
    controller = graph.by_tag.get(ctrl_tag)
    if controller is None or controller.kind != "controller":
        return graph
    output = [e for e in graph.edges if e.u == controller.id and e.kind == "signal"]
    if not output:
        return graph
    old = sorted(output, key=lambda e: e.id)[0]
    driven = {e.v for e in graph.edges if e.kind == "signal" and e.id != old.id}
    # a control valve has one signal port: re-point to a valve no other controller drives
    for target in sorted((v for v in valves if v.id not in driven), key=lambda n: n.id):
        if target.id == old.v:
            continue
        edge = Edge(id=old.id, u=old.u, v=target.id, kind="signal", directed=True)
        edges = [edge if e.id == old.id else e for e in graph.edges]
        twin = _replace(graph, edges=edges)
        if answer_question(twin, question) != question.answer:
            return twin
    return graph


MUTATIONS: dict[QType, tuple[Mutation, ...]] = {
    "Q1_REACH": (q1_toggle,),
    "Q2_ISOLATE": (q2_make_check_valve,),
    "Q3_UPSTREAM_INSTR": (q3_retype_instrument,),
    "Q5_COUNT_INLETS": (q5_drop_feed,),
    "Q6_PATH": (relabel_on_path,),
    "Q7_ACTUATES": (q7_repoint,),
}


def mutations_for(qtype: QType) -> Sequence[Mutation]:
    """Answer-flipping, placement-preserving twin edits per question type (SPEC §8). Q4 has none yet
    (its SPEC mutation adds/removes a tee, which moves blocks); Q8 pairs are convention renders."""
    return MUTATIONS.get(qtype, ())


def q4_join_at_crossing(graph: ProcessGraph, question: Question, layout: Layout) -> tuple[ProcessGraph, Cell] | None:
    """Q4 'no' → 'yes': connect the two crossing lines with a junction at the crossing cell (SPEC §8).

    In the drawing the jump arc becomes a junction dot; every line keeps its course. Returns the twin graph
    and the cell where the new tee must be placed, or None if the question is not a crossing case."""
    if question.answer is not False:
        return None
    match = re.fullmatch(r"connected\(out\(([^)]+)\),in\(([^)]+)\)\)", question.program)
    if match is None or match[1] not in graph.by_tag or match[2] not in graph.by_tag:
        return None
    outgoing = next(iter(graph.out_edges(graph.by_tag[match[1]].id)), None)
    incoming = next(iter(graph.in_edges(graph.by_tag[match[2]].id)), None)
    if outgoing is None or incoming is None:
        return None
    crossings = [x for x in layout.crossings if set(x.edges) == {outgoing.id, incoming.id}]
    if len(crossings) != 1:  # crossing twice: a dot at one and a jump at the other would contradict itself
        return None
    crossing = crossings[0]
    tee = f"xt{len(graph.nodes):03d}"
    while tee in graph.by_id:
        tee += "x"
    edges = [e for e in graph.edges if e.id not in (outgoing.id, incoming.id)]
    edges += [
        Edge(id=outgoing.id, u=outgoing.u, v=tee, kind="process"),  # keeps "the line leaving A"
        Edge(id=f"{outgoing.id}j", u=tee, v=outgoing.v, kind="process"),
        Edge(id=f"{incoming.id}j", u=incoming.u, v=tee, kind="process"),
        Edge(id=incoming.id, u=tee, v=incoming.v, kind="process"),  # keeps "the line entering B"
    ]
    twin = _replace(graph, [*graph.nodes, Node(id=tee, kind="tee", tag=tee)], edges)
    return (twin, crossing.at) if answer_question(twin, question) is True else None
