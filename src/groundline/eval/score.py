from __future__ import annotations

from groundline.core.schemas import Item
from groundline.eval.parse import parse_answer


def exact_match(item: Item, response: str) -> bool:
    parsed = parse_answer(response, item)
    expected = item.question.answer
    if item.question.answer_type == "tag_set" and isinstance(parsed, tuple) and isinstance(expected, tuple):
        return set(parsed) == set(expected)
    return parsed == expected


def set_f1(item: Item, response: str) -> float:
    parsed = parse_answer(response, item)
    expected = item.question.answer
    if not isinstance(parsed, tuple) or not isinstance(expected, tuple):
        return 0.0
    actual, wanted = set(parsed), set(expected)
    if not actual and not wanted:
        return 1.0
    intersection = len(actual & wanted)
    precision = intersection / len(actual) if actual else 0.0
    recall = intersection / len(wanted) if wanted else 0.0
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0
