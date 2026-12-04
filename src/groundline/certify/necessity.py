"""Blind-model necessity checks.

Network calls are intentionally kept outside this module.  Callers provide blinded responses.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from groundline.core.schemas import CheckResult, Question


def _answer_line(response: str) -> str:
    matches = re.findall(r"(?im)^ANSWER:\s*(.+?)\s*$", response)
    return matches[-1].strip().lower() if matches else ""


def _normalize(question: Question, response: str) -> object:
    value = _answer_line(response)
    if question.answer_type == "bool":
        return value in ("yes", "true") if value in ("yes", "true", "no", "false") else None
    if question.answer_type == "int":
        try:
            return int(value)
        except ValueError:
            return None
    if question.answer_type == "tag_set":
        return tuple(sorted(part.strip().upper() for part in value.split(",") if part.strip()))
    if question.answer_type == "tag_seq":
        return tuple(part.strip().upper() for part in re.split(r"\s*(?:->|,)\s*", value) if part.strip())
    return value.upper()


def check_necessity(question: Question, responses: Mapping[str, Sequence[str]]) -> CheckResult:
    """Require 3 text-only samples from each of at least two distinct providers."""
    providers = {name: samples[:3] for name, samples in responses.items() if len(samples) >= 3}
    if len(providers) < 2:
        return CheckResult(
            passed=False,
            code="NECESSITY_UNTESTED",
            detail=f"need 3 blind samples from 2 providers; got {len(providers)} providers",
        )
    expected: object
    if isinstance(question.answer, tuple):
        expected = tuple(sorted(question.answer)) if question.answer_type == "tag_set" else question.answer
    else:
        expected = question.answer
    for provider, samples in providers.items():
        correct = sum(_normalize(question, sample) == expected for sample in samples)
        if correct >= 2:
            return CheckResult(
                passed=False,
                code="BLIND_LEAK",
                detail=f"{provider}: {correct}/3 blind samples correct",
            )
    return CheckResult(passed=True)
