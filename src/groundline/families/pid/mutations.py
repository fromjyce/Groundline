"""Pure P&ID twin mutations (SPEC §8)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from groundline.core.schemas import Edge, Node, ProcessGraph, QType, Question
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


def q5_toggle_inlet(graph: ProcessGraph, question: Question) -> ProcessGraph:
    target_tag = question.program.removeprefix("count_in(").removesuffix(")")
    target = graph.by_tag.get(target_tag)
    if target is None or target.kind not in ("tank", "vessel"):
        return graph
    sources = [n for n in graph.nodes if n.kind == "source"]
    if not sources:
        return graph
    source = sorted(sources, key=lambda n: n.id)[0]
    incoming = [e for e in graph.in_edges(target.id) if e.kind == "process"]
    if len(incoming) >= 5:
        remove = sorted(incoming, key=lambda e: e.id)[-1]
        twin = _replace(graph, edges=[e for e in graph.edges if e.id != remove.id])
        return twin if answer_question(twin, question) != question.answer else graph
    used = {e.id for e in graph.edges}
    idx = 0
    while f"m_e_{target.id}_{idx}" in used:
        idx += 1
    edge = Edge(id=f"m_e_{target.id}_{idx}", u=source.id, v=target.id, kind="process", directed=True)
    twin = _replace(graph, edges=[*graph.edges, edge])
    return twin if answer_question(twin, question) != question.answer else graph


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
    for target in sorted(valves, key=lambda n: n.id):
        if target.id == old.v:
            continue
        edge = Edge(id=old.id, u=old.u, v=target.id, kind="signal", directed=True)
        edges = [edge if e.id == old.id else e for e in graph.edges]
        twin = _replace(graph, edges=edges)
        if answer_question(twin, question) != question.answer:
            return twin
    return graph


def q6_reanswer(graph: ProcessGraph, question: Question) -> ProcessGraph:
    return graph


def mutations_for(qtype: QType) -> Sequence[Mutation]:
    if qtype == "Q1_REACH":
        return (q1_toggle,)
    if qtype == "Q5_COUNT_INLETS":
        return (q5_toggle_inlet,)
    if qtype == "Q7_ACTUATES":
        return (q7_repoint,)
    return ()
