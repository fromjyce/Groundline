from __future__ import annotations

from groundline.core.schemas import Question


def format_answer(question: Question) -> str:
    formats = {
        "bool": "yes|no",
        "int": "<integer>",
        "tag": "<TAG>",
        "tag_set": "<TAG>, <TAG>",
        "tag_seq": "<TAG> -> <TAG> -> ...",
    }
    return formats[question.answer_type]


def visual_prompt(question: Question) -> str:
    return f"{question.text}\nReturn only one line, with no explanation: ANSWER: {format_answer(question)}"


def text_prompt(question: Question) -> str:
    return visual_prompt(question)
