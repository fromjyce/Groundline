"""Explicit errors with machine-readable reason codes (CLAUDE.md engineering standards)."""

from __future__ import annotations

from typing import Literal

ReasonCode = Literal[
    "SEP_FAIL",
    "OCCLUDED",
    "NONUNIQUE",
    "BLIND_LEAK",
    "ROUNDTRIP_MISMATCH",
    "ROUTE_FAIL",
    "TWIN_NOFLIP",
    "LABEL_COLLISION",
    "TINY_ELEMENT",
    "NO_CANDIDATE",
    "NECESSITY_UNTESTED",
    "LOW_CONTRAST",
]


class GroundlineError(Exception):
    """Base error. `code` is the reason code written to rejects/."""

    def __init__(self, code: ReasonCode, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code: ReasonCode = code
        self.detail = detail


class RouteFail(GroundlineError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("ROUTE_FAIL", detail)


class NonUnique(GroundlineError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("NONUNIQUE", detail)


class NoCandidate(GroundlineError):
    """A question program found no (target, answer) satisfying its balance rule on this graph."""

    def __init__(self, detail: str = "") -> None:
        super().__init__("NO_CANDIDATE", detail)
