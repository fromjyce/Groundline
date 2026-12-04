"""Uniqueness checks for typed question answers."""

from __future__ import annotations

from groundline.core.errors import NonUnique
from groundline.core.schemas import CheckResult, ProcessGraph, Question
from groundline.graph.solvers import isolate, unique_path


def check_unique(question: Question, graph: ProcessGraph) -> CheckResult:
    """Return a passing result only when the source graph has one legal answer."""
    try:
        if question.qtype == "Q2_ISOLATE":
            matches: list[tuple[str, ...] | None] = []
            for node in graph.nodes:
                if node.kind == "source":
                    continue
                try:
                    cut = isolate(graph, node.id)
                except NonUnique:
                    continue
                if cut is not None:
                    matches.append(tuple(sorted(graph.by_id[v].tag for v in cut)))
            answer = tuple(sorted(question.answer)) if isinstance(question.answer, tuple) else ()
            if not matches or answer not in matches:
                return CheckResult(passed=False, code="NONUNIQUE", detail="answer not a unique minimum cut")
        elif question.qtype == "Q6_PATH" and isinstance(question.answer, tuple):
            matching = [n for n in graph.nodes if n.tag == question.answer[0]]
            if len(matching) != 1:
                return CheckResult(passed=False, code="NONUNIQUE", detail="ambiguous start")
            end = [n for n in graph.nodes if n.tag == question.answer[-1]]
            if len(end) != 1:
                return CheckResult(passed=False, code="NONUNIQUE", detail="ambiguous end")
            unique_path(graph, matching[0].id, end[0].id)
    except (NonUnique, StopIteration):
        return CheckResult(passed=False, code="NONUNIQUE", detail="multiple source answers")
    return CheckResult(passed=True)
