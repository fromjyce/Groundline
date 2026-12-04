"""Re-derive typed P&ID answers from a graph and canonical question program."""

from __future__ import annotations

import re

from groundline.core.schemas import AnswerValue, ProcessGraph, Question
from groundline.graph import solvers


def _tag_id(graph: ProcessGraph, tag: str) -> str:
    node = graph.by_tag.get(tag)
    if node is None:
        raise ValueError(f"question references unknown tag {tag}")
    return node.id


def answer_question(graph: ProcessGraph, question: Question) -> AnswerValue:
    """Resolve the question program using graph solvers; never consult model output."""
    if question.qtype == "Q1_REACH":
        match = re.fullmatch(r"reach\(([^,]+),([^)]+)\)", question.program)
        if match is None:
            raise ValueError(f"invalid Q1 program {question.program}")
        return solvers.reach(graph, _tag_id(graph, match[1]), _tag_id(graph, match[2]))
    if question.qtype == "Q2_ISOLATE":
        match = re.fullmatch(r"isolate\(([^)]+)\)", question.program)
        if match is None:
            raise ValueError(f"invalid Q2 program {question.program}")
        cut = solvers.isolate(graph, _tag_id(graph, match[1]))
        return tuple(sorted(graph.by_id[n].tag for n in cut or ()))
    if question.qtype == "Q3_UPSTREAM_INSTR":
        match = re.fullmatch(r"first_upstream\(([^,]+),([A-Z])T\)", question.program)
        if match is None:
            raise ValueError(f"invalid Q3 program {question.program}")
        node_id = solvers.first_upstream(graph, _tag_id(graph, match[1]), match[2])
        return graph.by_id[node_id].tag if node_id else ""
    if question.qtype == "Q4_CONNECTED_AT":
        match = re.fullmatch(r"connected\(out\(([^)]+)\),in\(([^)]+)\)\)", question.program)
        if match is None:
            raise ValueError(f"invalid Q4 program {question.program}")
        start, end = _tag_id(graph, match[1]), _tag_id(graph, match[2])
        outgoing = next((e for e in graph.out_edges(start) if e.kind == "process"), None)
        incoming = next((e for e in graph.in_edges(end) if e.kind == "process"), None)
        return bool(outgoing and incoming and solvers.tee_connected(graph, outgoing, incoming))
    if question.qtype == "Q5_COUNT_INLETS":
        match = re.fullmatch(r"count_in\(([^)]+)\)", question.program)
        if match is None:
            raise ValueError(f"invalid Q5 program {question.program}")
        return solvers.count_in(graph, _tag_id(graph, match[1]))
    if question.qtype in ("Q6_PATH", "Q8_CONVENTION"):
        match = re.fullmatch(r"path\(([^,]+),([^)]+)\)", question.program)
        if match is None:
            raise ValueError(f"invalid path program {question.program}")
        path = solvers.unique_path(graph, _tag_id(graph, match[1]), _tag_id(graph, match[2]))
        return tuple(graph.by_id[n].tag for n in path or () if graph.by_id[n].kind != "tee")
    if question.qtype == "Q7_ACTUATES":
        match = re.fullmatch(r"actuates\(([^)]+)\)", question.program)
        if match is None:
            raise ValueError(f"invalid Q7 program {question.program}")
        valve_id = solvers.actuates(graph, _tag_id(graph, match[1]))
        return graph.by_id[valve_id].tag if valve_id else ""
    raise ValueError(f"unsupported question type {question.qtype}")
