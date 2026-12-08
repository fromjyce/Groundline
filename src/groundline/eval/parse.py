from __future__ import annotations

import re

from groundline.core.schemas import AnswerValue, Item


def answer_line(text: str) -> str | None:
    """The value on the last ANSWER line, without markdown or a trailing period. Shared by scoring and the
    blind check, so a blind guess is read exactly as a scored answer would be."""
    # tolerate markdown around the label (**ANSWER:**, > ANSWER:) but never read past the end of the line
    matches = re.findall(r"(?im)^[ \t>*_`#-]*ANSWER[ \t*_`]*:[ \t*_`]*(.+?)[ \t]*$", text)
    if not matches:
        return None
    return str(matches[-1]).strip().strip("*_`").strip().rstrip(".").strip()


def parse_int(value: str) -> int | None:
    number = re.fullmatch(r"(-?\d+)(?:\s+[A-Za-z][A-Za-z ]*)?", value)  # "4", "4 valves"; not "4 or 5"
    return int(number.group(1)) if number else None


SEQ_SPLIT = r"\s*(?:->|→|,)\s*"


def parse_answer(text: str, item: Item) -> AnswerValue | None:
    """Parse the final ANSWER line and normalize it for exact typed scoring."""
    value = answer_line(text)
    if value is None:
        return None
    answer_type = item.question.answer_type
    if answer_type == "bool":
        if value.lower() in ("yes", "true", "1"):
            return True
        if value.lower() in ("no", "false", "0"):
            return False
        return None
    if answer_type == "int":
        return parse_int(value)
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
        parts = tuple(p.strip().upper() for p in re.split(SEQ_SPLIT, value) if p.strip())
        if any(p not in tags for p in parts):
            return None
        return parts
    return None
