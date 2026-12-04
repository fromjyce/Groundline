"""P&ID family implementing the Family protocol. mutations/reconstruct arrive in M2."""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

import numpy as np

from groundline.core.schemas import DifficultyVector, Edge, Element, Layout, Node, ProcessGraph, QType, Scene
from groundline.families.pid import grammar
from groundline.families.pid.layout import layout as pid_layout
from groundline.families.pid.mutations import mutations_for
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
        return tuple(mutations_for(qtype))

    def reconstruct(self, idbuf: np.ndarray, roles: Sequence[object]) -> ProcessGraph:
        from groundline.certify.sufficiency import reconstruct

        element_roles = tuple(r for r in roles if isinstance(r, Element))
        result = reconstruct(idbuf, element_roles)
        reconstructed_nodes = cast(list[dict[str, object]], result["nodes"])
        reconstructed_process_edges = cast(list[str], result["process_edges"])
        nodes = tuple(
            Node(
                id=str(node["ref"]),
                kind="instrument" if str(node["ref"]).startswith("n") else "tee",
                tag=str(node["ref"]),
                state=None,
            )
            for node in reconstructed_nodes
        )
        edges = tuple(
            Edge(
                id=str(ref),
                u=str(ref),
                v=str(ref),
                kind="process",
                directed=True,
            )
            for ref in reconstructed_process_edges
        )
        return ProcessGraph(nodes=nodes, edges=edges)


FAMILIES = {"pid": PidFamily()}
