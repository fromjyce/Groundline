"""P&ID family implementing the Family protocol. mutations/reconstruct arrive in M2."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from groundline.core.schemas import DifficultyVector, Layout, ProcessGraph, QType, Scene
from groundline.families.pid import grammar
from groundline.families.pid.layout import layout as pid_layout
from groundline.families.pid.questions import PROGRAMS, Program
from groundline.families.pid.scene import build_scene


class PidFamily:
    name = "pid"

    def sample(self, rng: np.random.Generator, difficulty: DifficultyVector, hints: grammar.Hints) -> ProcessGraph:
        return grammar.sample(rng, difficulty, hints)

    def layout(self, g: ProcessGraph, rng: np.random.Generator, difficulty: DifficultyVector) -> Layout:
        return pid_layout(g, rng, difficulty)

    def scene(self, g: ProcessGraph, layout: Layout, long_side: int) -> Scene:
        return build_scene(g, layout, long_side)

    def questions(self) -> Sequence[Program]:
        return tuple(PROGRAMS[q] for q in sorted(PROGRAMS))

    def mutations(self, qtype: QType) -> Sequence[object]:
        raise NotImplementedError("twin mutations land in M2 (SPEC §8)")

    def reconstruct(self, idbuf: np.ndarray, roles: Sequence[object]) -> ProcessGraph:
        raise NotImplementedError("pixel-only reconstruction lands in M2 (SPEC §7.2)")


FAMILIES = {"pid": PidFamily()}
