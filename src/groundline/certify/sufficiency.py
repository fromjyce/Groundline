"""Pixel-only topology extraction and P&ID sufficiency checks."""

from __future__ import annotations

import io
from collections.abc import Sequence
from functools import lru_cache
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from groundline.certify.pixelgraph import index_ids, reconstruct
from groundline.core.errors import GroundlineError
from groundline.core.schemas import CheckResult, Edge, Element, Node, NodeKind, Primitive, ProcessGraph, Question, Scene
from groundline.families.pid.answers import answer_question
from groundline.render.idbuffer import decode
from groundline.render.raster import draw_primitive

MIN_SEP = 4.0


class _Solo:
    """An element rasterised alone, stored as a tight crop: mask[y0:y1, x0:x1] of the full sheet."""

    __slots__ = ("mask", "x0", "x1", "y0", "y1")

    def __init__(self, full: NDArray[np.bool_]) -> None:
        ys, xs = np.nonzero(full.any(axis=1))[0], np.nonzero(full.any(axis=0))[0]
        if not len(xs):
            self.y0 = self.x0 = self.y1 = self.x1 = 0
            self.mask = np.zeros((0, 0), dtype=bool)
            return
        self.y0, self.y1, self.x0, self.x1 = int(ys[0]), int(ys[-1]) + 1, int(xs[0]), int(xs[-1]) + 1
        self.mask = full[self.y0 : self.y1, self.x0 : self.x1]

    def count(self) -> int:
        return int(np.count_nonzero(self.mask))

    def overlaps(self, other: _Solo) -> bool:
        y0, y1 = max(self.y0, other.y0), min(self.y1, other.y1)
        x0, x1 = max(self.x0, other.x0), min(self.x1, other.x1)
        if y0 >= y1 or x0 >= x1:
            return False
        a = self.mask[y0 - self.y0 : y1 - self.y0, x0 - self.x0 : x1 - self.x0]
        b = other.mask[y0 - other.y0 : y1 - other.y0, x0 - other.x0 : x1 - other.x0]
        return bool(np.any(a & b))


def _solo(scene: Scene, element: Element) -> _Solo:
    """Rasterise one element exactly as the ID buffer draws it (same routine, no anti-aliasing)."""
    return _solo_cached(scene.width_px, scene.height_px, scene.geometry[element.id])


@lru_cache(maxsize=8192)
def _solo_cached(width: int, height: int, primitives: tuple[Primitive, ...]) -> _Solo:
    """Pure function of the primitives, so base and twin share every unchanged element's mask."""
    im = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(im)
    for primitive in primitives:
        draw_primitive(draw, primitive, 1.0, 255, 255, text_box=True)
    return _Solo(np.asarray(im) > 0)


MIN_ELEMENT_PX = 40  # glyphs, pipes, labels
MIN_CUE_PX = 8  # small cues (jump arcs, junction dots, flow arrows) are checked by _check_cues instead
CUE_ROLES = ("jump", "dot", "arrow")


def _check_visibility(scene: Scene, ids: NDArray[np.uint32], evidence: Sequence[str]) -> CheckResult:
    selected = [e for e in scene.elements if e.ref in evidence and e.role not in CUE_ROLES]
    if not selected:
        return CheckResult(passed=False, code="OCCLUDED", detail="no evidence elements")
    for element in selected:
        solo_pixels = _solo(scene, element).count()
        visible_pixels = int(np.count_nonzero(ids == element.id))
        if solo_pixels == 0:
            return CheckResult(passed=False, code="OCCLUDED", detail=f"element {element.id} has no raster")
        if visible_pixels < MIN_ELEMENT_PX:
            return CheckResult(passed=False, code="TINY_ELEMENT", detail=f"element {element.id}: {visible_pixels}px")
        if visible_pixels < solo_pixels * 0.60:
            return CheckResult(passed=False, code="OCCLUDED", detail=f"element {element.id} visibility below 0.60")
    return CheckResult(passed=True)


def _check_separation(ids: NDArray[np.uint32], roles: Sequence[Element], graph: ProcessGraph) -> CheckResult:
    """Min pixel distance between unconnected pipes must be ≥ MIN_SEP. Distances are computed on a
    window around each pipe padded by MIN_SEP; anything outside it is already ≥ MIN_SEP away."""
    elements = [e for e in roles if e.role in ("pipe", "signal")]
    height, width = ids.shape
    boxes = index_ids(ids).boxes
    for index, first in enumerate(elements):
        edge_a = graph.edge_by_id.get(first.ref)
        if edge_a is None or first.id not in boxes:
            continue
        rows, cols = boxes[first.id]
        pad = int(MIN_SEP) + 1
        y0, y1 = max(0, rows.start - pad), min(height, rows.stop + pad)
        x0, x1 = max(0, cols.start - pad), min(width, cols.stop + pad)
        window = ids[y0:y1, x0:x1]
        distances = distance_transform_edt(window != first.id)
        for second in elements[index + 1 :]:
            edge_b = graph.edge_by_id.get(second.ref)
            if edge_b is None or {edge_a.u, edge_a.v} & {edge_b.u, edge_b.v}:
                continue
            mask_b = window == second.id
            if not mask_b.any():
                continue
            distance = float(np.min(distances[mask_b]))
            if distance < MIN_SEP:
                return CheckResult(
                    passed=False,
                    code="SEP_FAIL",
                    detail=f"{first.ref}/{second.ref} separation={distance:.2f}px",
                )
    return CheckResult(passed=True)


def _check_labels(scene: Scene, ids: NDArray[np.uint32]) -> CheckResult:
    labels = [e for e in scene.elements if e.role == "label"]
    ink = [e for e in scene.elements if e.role not in ("label", "legend")]
    solo_ink = [(element, _solo(scene, element)) for element in ink]
    for label in labels:
        solo = _solo(scene, label)
        total = solo.count()
        if not total:
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} missing")
        visible_pixels = int(np.count_nonzero(ids == label.id))
        if visible_pixels < int(total * 0.60):
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} is occluded")
        rows = np.nonzero(solo.mask.any(axis=1))[0]
        height = int(rows.max() - rows.min() + 1)
        if height < 8:
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} is {height}px high")
        for other, other_solo in solo_ink:
            if other.ref == label.ref:
                continue
            if solo.overlaps(other_solo):
                return CheckResult(
                    passed=False,
                    code="LABEL_COLLISION",
                    detail=f"label {label.ref} overlaps {other.role} {other.ref}",
                )
        if not visible_pixels:
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {label.ref} hidden")
    return CheckResult(passed=True)


def _check_cues(ids: NDArray[np.uint32], roles: Sequence[Element], evidence: Sequence[str]) -> CheckResult:
    for element in roles:
        if element.role in CUE_ROLES and element.ref in evidence:
            count = int(np.count_nonzero(ids == element.id))
            if count < MIN_CUE_PX:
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
    undrawn: list[int] = []  # edges whose direction the pixels do not show (no arrow, no controller cue)
    for pixel_edge in rebuilt.edges:
        if len(pixel_edge.endpoints) != 2 or pixel_edge.role not in ("pipe", "signal"):
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=f"{pixel_edge.ref}: pixels do not identify exactly two endpoints",
            )
        if pixel_edge.flow is None:
            undrawn.append(len(pixel_edges))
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
    nodes = tuple(sorted(pixel_nodes, key=lambda node: node.id))

    def solve(edges: list[Edge]) -> object:
        return answer_question(ProcessGraph(nodes=nodes, edges=tuple(sorted(edges, key=lambda e: e.id))), question)

    try:
        pixel_answer = solve(pixel_edges)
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
    # An edge drawn without a direction cue was oriented arbitrarily above. The answer must not depend on
    # that choice: reverse each such edge in turn and require the same answer.
    for i in undrawn:
        flipped = list(pixel_edges)
        flipped[i] = flipped[i].model_copy(update={"u": flipped[i].v, "v": flipped[i].u})
        try:
            same = solve(flipped) == pixel_answer
        except (GroundlineError, KeyError, ValueError, StopIteration):
            same = False
        if not same:
            return CheckResult(
                passed=False,
                code="ROUNDTRIP_MISMATCH",
                detail=f"{pixel_edges[i].id}: flow direction is not drawn and reversing it changes the answer",
            )
    return CheckResult(passed=True)


def check_sufficiency(
    scene: Scene,
    idbuf: bytes,
    evidence: Sequence[str],
    graph: ProcessGraph | None = None,
    question: Question | None = None,
    png: bytes | None = None,
) -> CheckResult:
    """Run evidence visibility, separation, labels, cues and topology round-trip checks, then (for a styled
    sheet, given its PNG) the photometric contrast check on the evidence pixels."""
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
        round_trip = _check_round_trip(ids, scene.elements, graph, question)
        if not round_trip.passed:
            return round_trip
    if png is not None and scene.style is not None:
        return check_contrast(scene, ids, png, evidence)
    return CheckResult(passed=True)


# Photometric thresholds for styled sheets (SPEC §7.2 visibility, extended to tone/blur/noise).
MIN_CONTRAST = 60.0  # grey levels between paper and an evidence element's mean ink
MIN_CONTRAST_KEPT = 0.35  # fraction of the reference-style contrast that must survive the style
MIN_CNR = 4.0  # contrast-to-noise ratio


def check_contrast(scene: Scene, ids: NDArray[np.uint32], png: bytes, evidence: Sequence[str]) -> CheckResult:
    """Every evidence element must stay legible after the sheet's tone, blur and noise.

    Contrast of an element = paper level − mean grey over its ink pixels (its ID-buffer pixels that are dark
    in the reference render), measured on the styled PNG and on the same Scene in the reference style
    (black on white, no blur, no noise)."""
    from groundline.render.raster import render_visual

    style = scene.style
    if style is None:
        return CheckResult(passed=True)
    styled = np.asarray(Image.open(io.BytesIO(png)).convert("L"), dtype=np.float32)
    clean_png = render_visual(scene.model_copy(update={"style": None}))
    clean = np.asarray(Image.open(io.BytesIO(clean_png)).convert("L"), dtype=np.float32)
    if styled.shape != ids.shape or clean.shape != ids.shape:
        return CheckResult(passed=False, code="LOW_CONTRAST", detail="image and ID buffer sizes differ")
    paper = float(np.median(styled))
    worst = (float("inf"), "")
    for element in (e for e in scene.elements if e.ref in evidence):
        mask = (ids == element.id) & (clean < 128)  # the element's ink, not its paper-filled interior
        if not mask.any():
            continue
        c_styled = paper - float(styled[mask].mean())
        c_clean = 255.0 - float(clean[mask].mean())
        kept = c_styled / c_clean if c_clean > 0 else 1.0
        cnr = c_styled / max(style.noise, 1.0)
        if c_styled < MIN_CONTRAST or kept < MIN_CONTRAST_KEPT or cnr < MIN_CNR:
            return CheckResult(
                passed=False,
                code="LOW_CONTRAST",
                detail=f"element {element.id} ({element.role} {element.ref}): contrast {c_styled:.0f} grey levels, "
                f"{kept:.0%} of reference, CNR {cnr:.1f}",
            )
        worst = min(worst, (c_styled, element.ref))
    return CheckResult(passed=True, detail=f"min evidence contrast {worst[0]:.0f} grey levels" if worst[1] else "")
