"""Family protocol (SPEC §9). Certifier, eval, analysis, store and CLI depend only on this."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import numpy as np

from groundline.core.schemas import DifficultyVector, Layout, ProcessGraph, QType, Scene
from groundline.families.pid.grammar import Hints
from groundline.families.pid.questions import Program

GraphLike = ProcessGraph


class Family(Protocol):
    name: str

    def sample(self, rng: np.random.Generator, difficulty: DifficultyVector, hints: Hints) -> GraphLike: ...
    def layout(self, g: GraphLike, rng: np.random.Generator, difficulty: DifficultyVector) -> Layout: ...
    def scene(self, g: GraphLike, layout: Layout, long_side: int) -> Scene: ...
    def questions(self) -> Sequence[Program]: ...
    def mutations(self, qtype: QType) -> Sequence[object]: ...
    def reconstruct(self, idbuf: np.ndarray, roles: Sequence[object]) -> GraphLike: ...
