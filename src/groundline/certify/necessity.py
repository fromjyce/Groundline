"""Blind-model necessity checks.

Network calls are intentionally kept outside this module.  Callers provide blinded responses.
"""

from __future__ import annotations

from collections.abc import Sequence

from groundline.core.schemas import CheckResult, Question


def check_necessity(question: Question, responses: Sequence[str]) -> CheckResult:
    """Reject if a non-boolean blind result is correct in at least 2 of 3 samples."""
    if question.answer_type == "bool":
        return CheckResult(passed=True, detail="pair-only blind metric; not rejected for booleans")
    if len(responses) < 3:
        return CheckResult(passed=True, detail="blind models not configured")
    answer = str(question.answer).lower()
    normalized = [r.strip().lower() for r in responses[:3]]
    correct = sum(r == answer for r in normalized)
    if correct >= 2:
        return CheckResult(passed=False, code="BLIND_LEAK", detail=f"{correct}/3 blind samples correct")
    return CheckResult(passed=True)
