from __future__ import annotations

import re

from groundline.core.schemas import AnswerValue, Item


def parse_answer(text: str, item: Item) -> AnswerValue | None:
    """Parse the final ANSWER line and normalize it for exact typed scoring."""
    matches = re.findall(r"(?im)^ANSWER:\s*(.+?)\s*$", text)
    if not matches:
        return None
    value = matches[-1].strip()
    answer_type = item.question.answer_type
    if answer_type == "bool":
        if value.lower() in ("yes", "true", "1"):
            return True
        if value.lower() in ("no", "false", "0"):
            return False
        return None
    if answer_type == "int":
        try:
            return int(value)
        except ValueError:
            return None
    tags = set(item.graph.tags())
    if answer_type == "tag":
        normalized = value.upper().strip()
        return normalized if normalized in tags else None
    if answer_type == "tag_set":
        parts = tuple(sorted(p.strip().upper() for p in value.split(",") if p.strip()))
        if any(p not in tags for p in parts):
            return None
        return parts
    if answer_type == "tag_seq":
        parts = tuple(p.strip().upper() for p in re.split(r"\s*(?:->|,)\s*", value) if p.strip())
        if any(p not in tags for p in parts):
            return None
        return parts
    return None
