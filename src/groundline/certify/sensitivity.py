"""Twin sensitivity certificate helpers."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from groundline.core.schemas import CheckResult, ProcessGraph, Question


def check_sensitive(
    base_graph: ProcessGraph,
    twin_graph: ProcessGraph,
    base_answer: object,
    twin_answer: object,
) -> CheckResult:
    """Require the twin graph to produce a different answer."""
    if base_answer == twin_answer:
        return CheckResult(passed=False, code="TWIN_NOFLIP", detail="twin preserves answer")
    return CheckResult(passed=True)


def try_mutations(
    graph: ProcessGraph,
    question: Question,
    mutations: Sequence[Callable[[ProcessGraph, Question], ProcessGraph]],
    reanswer: Callable[[ProcessGraph, Question], object],
) -> ProcessGraph | None:
    """Try up to five pure mutations and return the first answer-flipping twin."""
    for mutation in mutations[:5]:
        twin = mutation(graph, question)
        if reanswer(graph, question) != reanswer(twin, question):
            return twin
    return None
