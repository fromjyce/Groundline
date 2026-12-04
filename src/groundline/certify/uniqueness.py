"""Uniqueness checks for typed question answers."""

from __future__ import annotations

from groundline.core.errors import GroundlineError
from groundline.core.schemas import CheckResult, ProcessGraph, Question
from groundline.families.pid.answers import answer_question


def check_unique(question: Question, graph: ProcessGraph) -> CheckResult:
    """Return a passing result only when the source graph has one legal answer."""
    try:
        answer = answer_question(graph, question)
    except GroundlineError as exc:
        return CheckResult(passed=False, code=exc.code, detail=exc.detail)
    except (KeyError, ValueError, StopIteration) as exc:
        return CheckResult(passed=False, code="NONUNIQUE", detail=str(exc))
    if answer != question.answer:
        return CheckResult(passed=False, code="NONUNIQUE", detail="solver answer differs from candidate answer")
    return CheckResult(passed=True)
