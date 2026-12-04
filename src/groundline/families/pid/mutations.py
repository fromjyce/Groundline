"""Pure P&ID twin mutations (SPEC §8)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from groundline.core.schemas import Edge, Node, ProcessGraph, QType, Question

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
    if not valves:
        return graph
    valve = sorted(valves, key=lambda n: n.id)[0]
    state = "closed" if valve.state != "closed" else "open"
    nodes = [n if n.id != valve.id else Node(id=n.id, kind=n.kind, tag=n.tag, state=state) for n in graph.nodes]
    return _replace(graph, nodes)


def q5_toggle_inlet(graph: ProcessGraph, question: Question) -> ProcessGraph:
    vessels = [n for n in graph.nodes if n.kind in ("tank", "vessel")]
    if not vessels:
        return graph
    target = sorted(vessels, key=lambda n: n.id)[0]
    sources = [n for n in graph.nodes if n.kind == "source"]
    if not sources:
        return graph
    source = sorted(sources, key=lambda n: n.id)[0]
    edge_id = f"m_e_{target.id}"
    if any(e.id == edge_id for e in graph.edges):
        edges = [e for e in graph.edges if e.id != edge_id]
    else:
        edges = [*graph.edges, Edge(id=edge_id, u=source.id, v=target.id, kind="process", directed=True)]
    return _replace(graph, edges=edges)


def q7_repoint(graph: ProcessGraph, question: Question) -> ProcessGraph:
    controllers = [n for n in graph.nodes if n.kind == "controller"]
    valves = [n for n in graph.nodes if n.kind == "valve_control"]
    if not controllers or len(valves) < 2:
        return graph
    controller = sorted(controllers, key=lambda n: n.id)[0]
    output = [e for e in graph.edges if e.u == controller.id and e.kind == "signal"]
    if not output:
        return graph
    target = sorted(valves, key=lambda n: n.id)[1]
    old = sorted(output, key=lambda e: e.id)[0]
    edge = Edge(id=old.id, u=old.u, v=target.id, kind="signal", directed=True)
    edges = [edge if e.id == old.id else e for e in graph.edges]
    return _replace(graph, edges=edges)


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
