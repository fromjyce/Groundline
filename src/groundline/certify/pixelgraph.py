"""Reconstruct P&ID topology from ID-buffer pixels and element roles only."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import binary_dilation

from groundline.core.schemas import Element
from groundline.render.idbuffer import decode


@dataclass(frozen=True)
class PixelNode:
    ref: str
    variant: str | None
    tag: str | None


@dataclass(frozen=True)
class PixelEdge:
    ref: str
    role: str
    endpoints: tuple[str, ...]
    direction: str | None
    flow: tuple[str, str] | None


@dataclass(frozen=True)
class PixelGraph:
    nodes: tuple[PixelNode, ...]
    edges: tuple[PixelEdge, ...]


def _touching_ids(ids: NDArray[np.uint32], mask: NDArray[np.bool_], candidates: set[int]) -> set[int]:
    near = binary_dilation(mask, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=bool))
    return {int(i) for i in np.unique(ids[near]) if int(i) in candidates}


def reconstruct(idbuf: NDArray[np.uint32] | bytes, roles: Sequence[Element]) -> PixelGraph:
    """Rebuild element connectivity only from ID pixels and role metadata.

    Edge endpoints are determined by 4-neighbour pixel contact with node glyphs and tee dots.
    """
    ids = decode(idbuf) if isinstance(idbuf, bytes) else idbuf
    endpoint_elements = {e.id: e for e in roles if e.role in ("node", "dot")}
    pipe_roles = {e.id: e for e in roles if e.role in ("pipe", "signal")}
    endpoint_ids = set(endpoint_elements)
    centers = {
        element.id: np.mean(np.argwhere(ids == element.id), axis=0) for element in roles if np.any(ids == element.id)
    }
    nodes = tuple(
        PixelNode(ref=e.ref, variant=e.variant, tag=e.tag)
        for e in sorted(endpoint_elements.values(), key=lambda item: (item.ref, item.id))
        if np.any(ids == e.id)
    )
    arrows = {e.ref: e for e in roles if e.role == "arrow"}
    edges: list[PixelEdge] = []
    for element in sorted(pipe_roles.values(), key=lambda item: item.ref):
        mask = ids == element.id
        touched = _touching_ids(ids, mask, endpoint_ids) if np.any(mask) else set()
        refs = tuple(sorted(endpoint_elements[ident].ref for ident in touched))
        arrow = arrows.get(element.ref)
        direction = arrow.variant if arrow is not None else None
        flow: tuple[str, str] | None = None
        if len(refs) == 2:
            if arrow is not None and arrow.id in centers:
                vectors = {
                    "E": np.array([0.0, 1.0]),
                    "W": np.array([0.0, -1.0]),
                    "S": np.array([1.0, 0.0]),
                    "N": np.array([-1.0, 0.0]),
                }
                vector = vectors.get(arrow.variant or "")
                if vector is not None:
                    downstream = max(
                        refs,
                        key=lambda ref: float(
                            np.dot(
                                centers[next(i for i in touched if endpoint_elements[i].ref == ref)]
                                - centers[arrow.id],
                                vector,
                            )
                        ),
                    )
                    upstream = refs[0] if refs[1] == downstream else refs[1]
                    flow = (upstream, downstream)
            elif element.role == "signal":
                controller_ids = [ident for ident in touched if endpoint_elements[ident].variant == "controller"]
                if len(controller_ids) == 1:
                    controller = endpoint_elements[controller_ids[0]]
                    other_id = next(ident for ident in touched if ident != controller.id)
                    other = endpoint_elements[other_id]
                    if other.variant == "valve_control":
                        flow = (controller.ref, other.ref)
                    elif other.variant == "instrument":
                        flow = (other.ref, controller.ref)
        edges.append(
            PixelEdge(
                ref=element.ref,
                role=element.role,
                endpoints=refs,
                direction=direction,
                flow=flow,
            )
        )
    return PixelGraph(nodes=nodes, edges=tuple(edges))
