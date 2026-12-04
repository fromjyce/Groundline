"""Pixel-only topology extraction and P&ID sufficiency checks."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import distance_transform_edt

from groundline.certify.pixelgraph import reconstruct
from groundline.core.errors import GroundlineError
from groundline.core.schemas import CheckResult, Edge, Element, Node, NodeKind, ProcessGraph, Question, Scene
from groundline.families.pid.answers import answer_question
from groundline.render.idbuffer import decode, idbuf_png


def _solo_mask(scene: Scene, element: Element) -> NDArray[np.bool_]:
    solo = Scene(
        width_px=scene.width_px,
        height_px=scene.height_px,
        elements=(element,),
        geometry={element.id: scene.geometry[element.id]},
    )
    return cast(NDArray[np.bool_], decode(idbuf_png(solo)) == element.id)


def _check_visibility(scene: Scene, ids: NDArray[np.uint32], evidence: Sequence[str]) -> CheckResult:
    selected = [e for e in scene.elements if e.ref in evidence]
    if not selected:
        return CheckResult(passed=False, code="OCCLUDED", detail="no evidence elements")
    for element in selected:
        solo_pixels = int(np.count_nonzero(_solo_mask(scene, element)))
        visible_pixels = int(np.count_nonzero(ids == element.id))
        if solo_pixels == 0:
            return CheckResult(passed=False, code="OCCLUDED", detail=f"element {element.id} has no raster")
        if visible_pixels < 40:
            return CheckResult(passed=False, code="TINY_ELEMENT", detail=f"element {element.id}: {visible_pixels}px")
        if visible_pixels < solo_pixels * 0.60:
            return CheckResult(passed=False, code="OCCLUDED", detail=f"element {element.id} visibility below 0.60")
    return CheckResult(passed=True)


def _check_separation(ids: NDArray[np.uint32], roles: Sequence[Element], graph: ProcessGraph) -> CheckResult:
    elements = [e for e in roles if e.role in ("pipe", "signal")]
    for index, first in enumerate(elements):
        edge_a = graph.edge_by_id.get(first.ref)
        if edge_a is None:
            continue
        mask_a = ids == first.id
        if not mask_a.any():
            continue
        distances = distance_transform_edt(~mask_a)
        for second in elements[index + 1 :]:
            edge_b = graph.edge_by_id.get(second.ref)
            if edge_b is None or {edge_a.u, edge_a.v} & {edge_b.u, edge_b.v}:
                continue
            mask_b = ids == second.id
            if not mask_b.any():
                continue
            distance = float(np.min(distances[mask_b]))
            if distance < 4.0:
                return CheckResult(
                    passed=False,
                    code="SEP_FAIL",
                    detail=f"{first.ref}/{second.ref} separation={distance:.2f}px",
                )
    return CheckResult(passed=True)


def _check_labels(scene: Scene, ids: NDArray[np.uint32]) -> CheckResult:
    labels = [e for e in scene.elements if e.role == "label"]
    ink = [e for e in scene.elements if e.role not in ("label", "legend")]
    solo_ink = [(element, _solo_mask(scene, element)) for element in ink]
    for label in labels:
        mask = _solo_mask(scene, label)
        ys, xs = np.nonzero(mask)
        if not len(xs):
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} missing")
        visible_pixels = int(np.count_nonzero(ids == label.id))
        if visible_pixels < int(len(xs) * 0.60):
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} is occluded")
        height = int(ys.max() - ys.min() + 1)
        if height < 8:
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} is {height}px high")
        for other, other_mask in solo_ink:
            if other.ref == label.ref:
                continue
            if np.any(mask & other_mask):
                return CheckResult(
                    passed=False,
                    code="LABEL_COLLISION",
                    detail=f"label {label.ref} overlaps {other.role} {other.ref}",
                )
        if not np.any(ids == label.id):
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} hidden")
    return CheckResult(passed=True)


def _check_cues(ids: NDArray[np.uint32], roles: Sequence[Element], evidence: Sequence[str]) -> CheckResult:
    for element in roles:
        if element.role in ("jump", "dot", "arrow") and element.ref in evidence:
            count = int(np.count_nonzero(ids == element.id))
            if count < 8:
                return CheckResult(passed=False, code="TINY_ELEMENT", detail=f"{element.role} {element.ref}: {count}px")
    return CheckResult(passed=True)


def _check_round_trip(
    ids: NDArray[np.uint32],
    roles: Sequence[Element],
    graph: ProcessGraph,
    question: Question,
) -> CheckResult:
    rebuilt = reconstruct(ids, roles)
    reconstructed_edges = {e.ref: set(e.endpoints) for e in rebuilt.edges}
    reconstructed_nodes = {node.ref: node.variant for node in rebuilt.nodes}
    role_by_ref = {element.ref: element for element in roles if element.role in ("node", "dot")}
    for node in graph.nodes:
        expected_variant = node.kind + (f":{node.state}" if node.state else "")
        if node.kind == "tee":
            expected_variant = "tee"
        actual = reconstructed_nodes.get(node.id)
        element = role_by_ref.get(node.id)
        if actual != expected_variant or element is None:
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=f"{node.id}: pixels identify {actual!r}, expected {expected_variant!r}",
            )
        if node.kind != "tee" and element.tag != node.tag:
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=f"{node.id}: pixel role tag is {element.tag!r}, expected {node.tag!r}",
            )
    for edge in graph.edges:
        pixel_edge = next((item for item in rebuilt.edges if item.ref == edge.id), None)
        edge_endpoints = reconstructed_edges.get(edge.id)
        expected_endpoints = {edge.u, edge.v}
        if edge_endpoints is None or edge_endpoints != expected_endpoints or pixel_edge is None:
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=(
                    f"{edge.id}: pixels connect {sorted(edge_endpoints or set())}, "
                    f"expected {sorted(expected_endpoints)}"
                ),
            )
        if (
            edge.kind == "process"
            and any(graph.by_id[endpoint].kind == "valve_check" for endpoint in expected_endpoints)
            and pixel_edge.flow is None
        ):
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=f"{edge.id}: check-valve flow direction is not visible",
            )
    pixel_nodes: list[Node] = []
    for pixel_node in rebuilt.nodes:
        variant = pixel_node.variant or "tee"
        kind, separator, state = variant.partition(":")
        pixel_nodes.append(
            Node(
                id=pixel_node.ref,
                kind=cast(NodeKind, kind),
                tag=pixel_node.tag or pixel_node.ref,
                state=cast(Literal["open", "closed"] | None, state if separator else None),
            )
        )
    pixel_edges: list[Edge] = []
    for pixel_edge in rebuilt.edges:
        if len(pixel_edge.endpoints) != 2 or pixel_edge.role not in ("pipe", "signal"):
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=f"{pixel_edge.ref}: pixels do not identify exactly two endpoints",
            )
        source, target = pixel_edge.flow or (pixel_edge.endpoints[0], pixel_edge.endpoints[1])
        edge_kind: Literal["process", "signal"] = "process" if pixel_edge.role == "pipe" else "signal"
        pixel_edges.append(
            Edge(
                id=pixel_edge.ref,
                u=source,
                v=target,
                kind=edge_kind,
            )
        )
    try:
        pixel_answer = answer_question(
            ProcessGraph(
                nodes=tuple(sorted(pixel_nodes, key=lambda node: node.id)),
                edges=tuple(sorted(pixel_edges, key=lambda edge: edge.id)),
            ),
            question,
        )
    except (GroundlineError, KeyError, ValueError, StopIteration) as exc:
        return CheckResult(
            passed=False,
            code="ROUNDTRIP_MISMATCH",
            detail=f"pixel graph cannot answer question: {exc}",
        )
    if pixel_answer != question.answer:
        return CheckResult(
            passed=False,
            code="ROUNDTRIP_MISMATCH",
            detail=f"pixel graph answer {pixel_answer!r} differs from {question.answer!r}",
        )
    return CheckResult(passed=True)


def check_sufficiency(
    scene: Scene,
    idbuf: bytes,
    evidence: Sequence[str],
    graph: ProcessGraph | None = None,
    question: Question | None = None,
) -> CheckResult:
    """Run evidence visibility, separation, labels, cues and topology round-trip checks."""
    ids = decode(idbuf)
    visible = _check_visibility(scene, ids, evidence)
    if not visible.passed:
        return visible
    if graph is not None:
        separated = _check_separation(ids, scene.elements, graph)
        if not separated.passed:
            return separated
    labels = _check_labels(scene, ids)
    if not labels.passed:
        return labels
    cues = _check_cues(ids, scene.elements, evidence)
    if not cues.passed:
        return cues
    if graph is not None:
        if question is None:
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail="question is required to re-solve the pixel graph",
            )
        return _check_round_trip(ids, scene.elements, graph, question)
    return CheckResult(passed=True)
