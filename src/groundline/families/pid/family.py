"""P&ID family implementing the Family protocol. mutations/reconstruct arrive in M2."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, cast

import numpy as np

from groundline.core.schemas import (
    DifficultyVector,
    Edge,
    Element,
    Layout,
    Node,
    NodeKind,
    ProcessGraph,
    QType,
    Scene,
)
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
        from groundline.certify.pixelgraph import reconstruct

        element_roles = tuple(r for r in roles if isinstance(r, Element))
        result = reconstruct(idbuf, element_roles)
        reconstructed_nodes = result.nodes
        reconstructed_edges = result.edges
        nodes = tuple(
            Node(
                id=node.ref,
                kind=cast(NodeKind, node.variant.split(":", 1)[0] if node.variant else "tee"),
                tag=node.tag or node.ref,
                state=cast(Literal["open", "closed"] | None, node.variant.rsplit(":", 1)[1])
                if node.variant and ":" in node.variant
                else None,
            )
            for node in reconstructed_nodes
        )
        edges = tuple(
            Edge(
                id=edge.ref,
                u=(edge.flow or edge.endpoints)[0],
                v=(edge.flow or edge.endpoints)[1],
                kind=cast(Literal["process", "signal"], edge.role),
                directed=True,
            )
            for edge in reconstructed_edges
            if len(edge.endpoints) == 2
        )
        return ProcessGraph(nodes=nodes, edges=edges)


FAMILIES = {"pid": PidFamily()}
