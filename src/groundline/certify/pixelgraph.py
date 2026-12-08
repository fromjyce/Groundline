"""Reconstruct P&ID topology from ID-buffer pixels and element roles only."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import binary_dilation, find_objects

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


@dataclass(frozen=True)
class PixelIndex:
    """One pass over the ID buffer: per element id, its bounding box (slices) and pixel centroid
    (row, col). Equivalent to scanning `ids == id` per element, without O(elements × pixels) cost."""

    boxes: dict[int, tuple[slice, slice]]
    centers: dict[int, NDArray[np.float64]]


def index_ids(ids: NDArray[np.uint32]) -> PixelIndex:
    if ids.size == 0:
        return PixelIndex(boxes={}, centers={})
    values, inverse = np.unique(ids, return_inverse=True)
    labels = inverse.reshape(ids.shape) + 1  # compact labels 1..K so find_objects stays small
    flat = labels.ravel()
    rows, cols = np.indices(ids.shape)
    counts = np.bincount(flat)
    sum_r = np.bincount(flat, weights=rows.ravel())
    sum_c = np.bincount(flat, weights=cols.ravel())
    boxes: dict[int, tuple[slice, slice]] = {}
    centers: dict[int, NDArray[np.float64]] = {}
    for k, box in enumerate(find_objects(labels), start=1):
        value = int(values[k - 1])
        if box is None or value == 0:
            continue
        boxes[value] = (box[0], box[1])
        centers[value] = np.array([sum_r[k] / counts[k], sum_c[k] / counts[k]])
    return PixelIndex(boxes=boxes, centers=centers)


def _touching_ids(ids: NDArray[np.uint32], element_id: int, box: tuple[slice, slice], candidates: set[int]) -> set[int]:
    """Ids 4-adjacent to (or under) the element's pixels. Only a 1-px border around its bbox can be touched."""
    height, width = ids.shape
    y0, y1 = max(0, box[0].start - 1), min(height, box[0].stop + 1)
    x0, x1 = max(0, box[1].start - 1), min(width, box[1].stop + 1)
    window = ids[y0:y1, x0:x1]
    near = binary_dilation(window == element_id, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=bool))
    return {int(i) for i in np.unique(window[near]) if int(i) in candidates}


def reconstruct(idbuf: NDArray[np.uint32] | bytes, roles: Sequence[Element]) -> PixelGraph:
    """Rebuild element connectivity only from ID pixels and role metadata.

    Edge endpoints are determined by 4-neighbour pixel contact with node glyphs and tee dots.
    """
    ids = decode(idbuf) if isinstance(idbuf, bytes) else idbuf
    endpoint_elements = {e.id: e for e in roles if e.role in ("node", "dot")}
    pipe_roles = {e.id: e for e in roles if e.role in ("pipe", "signal")}
    endpoint_ids = set(endpoint_elements)
    index = index_ids(ids)
    centers = index.centers
    nodes = tuple(
        PixelNode(ref=e.ref, variant=e.variant, tag=e.tag)
        for e in sorted(endpoint_elements.values(), key=lambda item: (item.ref, item.id))
        if e.id in index.boxes
    )
    arrows = {e.ref: e for e in roles if e.role == "arrow"}
    edges: list[PixelEdge] = []
    for element in sorted(pipe_roles.values(), key=lambda item: item.ref):
        box = index.boxes.get(element.id)
        touched = _touching_ids(ids, element.id, box, endpoint_ids) if box is not None else set()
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
                controller_ids = [
                    ident
                    for ident in touched
                    if (endpoint_elements[ident].variant or "").split(":", 1)[0] == "controller"
                ]
                if len(controller_ids) == 1:
                    controller = endpoint_elements[controller_ids[0]]
                    other_id = next(ident for ident in touched if ident != controller.id)
                    other = endpoint_elements[other_id]
                    other_kind = (other.variant or "").split(":", 1)[0]  # valve variants carry ":open"/":closed"
                    if other_kind == "valve_control":
                        flow = (controller.ref, other.ref)
                    elif other_kind == "instrument":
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
