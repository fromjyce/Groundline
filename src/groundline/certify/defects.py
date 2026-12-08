"""Known-geometry defect injection for certifier self-tests."""

from __future__ import annotations

from collections import Counter

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import distance_transform_edt

from groundline.certify.sufficiency import check_sufficiency
from groundline.core.schemas import (
    Arc,
    Circle,
    Element,
    Polygon,
    Polyline,
    Primitive,
    ProcessGraph,
    Question,
    Rect,
    RenderStyle,
    Scene,
    Text,
)
from groundline.render.idbuffer import idbuf_png
from groundline.render.raster import render_visual


class DefectNotApplicable(ValueError):
    """A requested geometry defect cannot be constructed for this item."""


def inject_defect(
    ids: NDArray[np.uint32],
    element_id: int,
    defect: str,
    paired_id: int | None = None,
) -> NDArray[np.uint32]:
    """Apply one controlled pixel defect to an ID-buffer array."""
    out = ids.copy()
    mask = out == element_id
    if defect == "occlude":
        coords = np.argwhere(mask)
        if len(coords):
            keep = max(1, int(len(coords) * 0.30))
            out[tuple(coords[keep:].T)] = 0
    elif defect == "shrink":
        coords = np.argwhere(mask)
        if len(coords):
            y, x = coords[len(coords) // 2]
            out[mask] = 0
            out[y, x] = element_id
    elif defect == "delete":
        out[mask] = 0
    elif defect == "merge":
        if paired_id is None:
            raise ValueError("merge defect requires paired_id")
        other = np.argwhere(out == paired_id)
        first = np.argwhere(mask)
        if not len(first) or not len(other):
            return out
        distances = distance_transform_edt(~mask)
        nearest = np.unravel_index(int(np.argmin(np.where(out == paired_id, distances, np.inf))), out.shape)
        source = np.unravel_index(
            int(
                np.argmin(
                    np.where(
                        mask,
                        (np.indices(out.shape)[0] - nearest[0]) ** 2 + (np.indices(out.shape)[1] - nearest[1]) ** 2,
                        np.inf,
                    )
                )
            ),
            out.shape,
        )
        out[nearest] = element_id
        out[source] = element_id
    elif defect == "label_overlap":
        if paired_id is None:
            raise ValueError("label_overlap defect requires paired_id")
        coords = np.argwhere(mask)
        if len(coords):
            replaced = max(1, int(len(coords) * 0.70))
            out[tuple(coords[:replaced].T)] = paired_id
    else:
        raise ValueError(f"unknown defect: {defect}")
    return out


def summarize(results: dict[str, bool]) -> dict[str, float]:
    """Return detection rates and detection counts by defect type."""
    counts: Counter[str] = Counter()
    detected: Counter[str] = Counter()
    for defect, passed in results.items():
        counts[defect] += 1
        detected[defect] += int(passed)
    return {name: detected[name] / counts[name] for name in sorted(counts)}


def inject_geometry_defect(
    scene: Scene,
    graph: ProcessGraph,
    evidence: tuple[str, ...],
    defect: str,
) -> Scene:
    """Return a scene with one controlled defect applied to its rendered geometry.

    Controls (`control_rerender`, `control_shift`) change nothing that matters and must PASS; they
    measure the false-rejection rate, which a positive-only self-test cannot."""
    if defect == "control_rerender":
        return scene
    if defect == "control_shift":
        return _shift(scene, 2.0, 1.0)
    if defect == "merge":
        return _merge_pipes(scene, graph)
    if defect == "delete":
        return _delete_check_valve_arrow(scene, graph, evidence)
    if defect == "label_overlap":
        return _overlap_evidence_label(scene, evidence)
    if defect == "shrink":
        return _shrink_evidence_dot(scene, evidence)
    if defect == "occlude":
        return _occlude_evidence_valve(scene, graph, evidence)
    if defect == "washout":
        return _washout(scene)
    raise ValueError(f"unknown geometry defect: {defect}")


CONTROLS = ("control_rerender", "control_shift")
WASHOUT = RenderStyle(ink=150, paper=205, blur=2.2, noise=18.0, noise_seed=7)


def _washout(scene: Scene) -> Scene:
    """Photometric defect: faded toner on grey paper, heavy blur and noise. Geometry is untouched, so only
    the contrast check can catch it (the ID buffer is identical)."""
    base = scene.style or RenderStyle()
    return scene.model_copy(update={"style": base.model_copy(update=WASHOUT.model_dump(exclude={"stroke", "text"}))})


def _shift(scene: Scene, dx: float, dy: float) -> Scene:
    """Translate the whole drawing by a few pixels (a benign change: topology and visibility unchanged)."""
    if dx >= MARGIN_PX or dy >= MARGIN_PX:
        raise DefectNotApplicable("shift larger than the sheet margin")

    def move(p: Primitive) -> Primitive:
        if isinstance(p, Polyline | Polygon):
            return p.model_copy(update={"points": tuple((x + dx, y + dy) for x, y in p.points)})
        if isinstance(p, Circle | Arc):
            return p.model_copy(update={"cx": p.cx + dx, "cy": p.cy + dy})
        if isinstance(p, Rect):
            return p.model_copy(update={"x0": p.x0 + dx, "x1": p.x1 + dx, "y0": p.y0 + dy, "y1": p.y1 + dy})
        return p.model_copy(update={"x": p.x + dx, "y": p.y + dy})

    return scene.model_copy(update={"geometry": {k: tuple(move(p) for p in v) for k, v in scene.geometry.items()}})


MARGIN_PX = 8.0


def _merge_pipes(scene: Scene, graph: ProcessGraph) -> Scene:
    pipes = [element for element in scene.elements if element.role == "pipe"]
    options: list[tuple[float, Element, int, int, float]] = []
    for index, first in enumerate(pipes):
        edge_a = graph.edge_by_id.get(first.ref)
        if edge_a is None:
            continue
        for second in pipes[index + 1 :]:
            edge_b = graph.edge_by_id.get(second.ref)
            if edge_b is None or {edge_a.u, edge_a.v} & {edge_b.u, edge_b.v}:
                continue
            options.extend(_parallel_options(scene, first, second))
    if not options:
        raise DefectNotApplicable("no separate parallel pipe segments are available")
    _, element, primitive_index, segment_index, target_y = min(options, key=lambda row: row[0])
    primitives = list(scene.geometry[element.id])
    line = primitives[primitive_index]
    if not isinstance(line, Polyline):
        raise DefectNotApplicable("selected pipe segment is not a polyline")
    points = list(line.points)
    delta = target_y - points[segment_index][1]
    for point_index in (segment_index, segment_index + 1):
        x, y = points[point_index]
        points[point_index] = (x, y + delta)
    primitives[primitive_index] = line.model_copy(update={"points": tuple(points)})
    geometry = dict(scene.geometry)
    geometry[element.id] = tuple(primitives)
    return scene.model_copy(update={"geometry": geometry})


def _parallel_options(
    scene: Scene,
    first: Element,
    second: Element,
) -> list[tuple[float, Element, int, int, float]]:
    options: list[tuple[float, Element, int, int, float]] = []
    for index, first_line in enumerate(scene.geometry[first.id]):
        if not isinstance(first_line, Polyline):
            continue
        for segment, (a, b) in enumerate(zip(first_line.points, first_line.points[1:], strict=False)):
            if abs(a[1] - b[1]) > 0.01 or abs(a[0] - b[0]) < 12:
                continue
            first_low, first_high = sorted((a[0], b[0]))
            for second_line in scene.geometry[second.id]:
                if not isinstance(second_line, Polyline):
                    continue
                for c, d in zip(second_line.points, second_line.points[1:], strict=False):
                    overlap = min(first_high, max(c[0], d[0])) - max(first_low, min(c[0], d[0]))
                    separation = abs(a[1] - c[1])
                    if abs(c[1] - d[1]) > 0.01 or overlap < 12 or separation < 4:
                        continue
                    center_gap = max(2.0, (round(first_line.width) + round(second_line.width)) / 2 + 1)
                    target_y = c[1] + (center_gap if a[1] >= c[1] else -center_gap)
                    options.append((separation, first, index, segment, target_y))
    return options


def _delete_check_valve_arrow(scene: Scene, graph: ProcessGraph, evidence: tuple[str, ...]) -> Scene:
    check_valves = {node.id for node in graph.nodes if node.kind == "valve_check"}
    for arrow in scene.elements:
        edge = graph.edge_by_id.get(arrow.ref)
        if arrow.role == "arrow" and arrow.ref in evidence and edge is not None and ({edge.u, edge.v} & check_valves):
            return _without_element(scene, arrow.id)
    raise DefectNotApplicable("no evidence arrow adjacent to a check valve")


def _without_element(scene: Scene, element_id: int) -> Scene:
    elements = tuple(element for element in scene.elements if element.id != element_id)
    geometry = {key: value for key, value in scene.geometry.items() if key != element_id}
    return scene.model_copy(update={"elements": elements, "geometry": geometry})


def _overlap_evidence_label(scene: Scene, evidence: tuple[str, ...]) -> Scene:
    pipe_lines = [
        primitive
        for element in scene.elements
        if element.role == "pipe" and element.ref in evidence
        for primitive in scene.geometry[element.id]
        if isinstance(primitive, Polyline)
    ]
    labels = [element for element in scene.elements if element.role == "label" and element.ref in evidence]
    if not pipe_lines or not labels:
        raise DefectNotApplicable("evidence needs both a pipe and a label")
    line = max(
        pipe_lines,
        key=lambda item: sum(abs(b[0] - a[0]) for a, b in zip(item.points, item.points[1:], strict=False)),
    )
    segment = max(
        zip(line.points, line.points[1:], strict=False),
        key=lambda pair: abs(pair[1][0] - pair[0][0]),
    )
    x, y = (segment[0][0] + segment[1][0]) / 2, (segment[0][1] + segment[1][1]) / 2
    label = labels[0]
    primitives = tuple(
        primitive.model_copy(update={"x": x, "y": y}) if isinstance(primitive, Text) else primitive
        for primitive in scene.geometry[label.id]
    )
    geometry = dict(scene.geometry)
    geometry[label.id] = primitives
    return scene.model_copy(update={"geometry": geometry})


def _shrink_evidence_dot(scene: Scene, evidence: tuple[str, ...]) -> Scene:
    dot = next(
        (element for element in scene.elements if element.role == "dot" and element.ref in evidence),
        None,
    )
    if dot is None:
        raise DefectNotApplicable("no junction dot is part of the evidence")
    primitives = tuple(
        primitive.model_copy(update={"r": 0.25, "width": 0.25}) if isinstance(primitive, Circle) else primitive
        for primitive in scene.geometry[dot.id]
    )
    if primitives == scene.geometry[dot.id]:
        raise DefectNotApplicable("junction dot has no circle geometry")
    geometry = dict(scene.geometry)
    geometry[dot.id] = primitives
    return scene.model_copy(update={"geometry": geometry})


def _occlude_evidence_valve(scene: Scene, graph: ProcessGraph, evidence: tuple[str, ...]) -> Scene:
    valve_ids = {
        node.id
        for node in graph.nodes
        if node.kind in ("valve_gate", "valve_globe", "valve_control") and node.id in evidence
    }
    valve = next((element for element in scene.elements if element.role == "node" and element.ref in valve_ids), None)
    if valve is None:
        raise DefectNotApplicable("no closable evidence valve is available")
    bounds = _geometry_bounds(scene.geometry[valve.id])
    if bounds is None:
        raise DefectNotApplicable("evidence valve has no bounded geometry")
    x0, y0, x1, y1 = bounds
    occluder_id = max(scene.geometry, default=0) + 1
    occluder = Element(id=occluder_id, ref="defect-occluder", role="legend")
    geometry = dict(scene.geometry)
    geometry[occluder_id] = (Rect(x0=x0, y0=y0, x1=x0 + (x1 - x0) * 0.75, y1=y1, fill="paper", width=0),)
    return scene.model_copy(update={"elements": (*scene.elements, occluder), "geometry": geometry})


def _geometry_bounds(primitives: tuple[Primitive, ...]) -> tuple[float, float, float, float] | None:
    coordinates: list[tuple[float, float]] = []
    for primitive in primitives:
        if isinstance(primitive, Polyline):
            coordinates.extend(primitive.points)
        elif isinstance(primitive, Circle):
            coordinates.extend(
                (
                    (primitive.cx - primitive.r, primitive.cy - primitive.r),
                    (primitive.cx + primitive.r, primitive.cy + primitive.r),
                )
            )
        elif isinstance(primitive, Rect):
            coordinates.extend(((primitive.x0, primitive.y0), (primitive.x1, primitive.y1)))
        elif isinstance(primitive, Polygon):
            coordinates.extend(primitive.points)
        elif isinstance(primitive, Arc):
            coordinates.extend(
                (
                    (primitive.cx - primitive.r, primitive.cy - primitive.r),
                    (primitive.cx + primitive.r, primitive.cy + primitive.r),
                )
            )
    if not coordinates:
        return None
    xs, ys = zip(*coordinates, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def geometry_detection(
    scene: Scene,
    graph: ProcessGraph,
    question: Question,
    evidence: tuple[str, ...],
    defect: str,
) -> tuple[bool, str, bool]:
    """Rerender a geometry mutation; report rejection and whether the expected check fired."""
    expected_codes: dict[str, set[str | None]] = {
        "control_rerender": {None},
        "control_shift": {None},
        "merge": {"SEP_FAIL"},
        "delete": {"ROUNDTRIP_MISMATCH"},
        "label_overlap": {"LABEL_COLLISION"},
        "shrink": {"TINY_ELEMENT", "OCCLUDED"},
        "occlude": {"OCCLUDED", "TINY_ELEMENT"},
        "washout": {"LOW_CONTRAST"},
    }
    mutated = inject_geometry_defect(scene, graph, evidence, defect)
    png = render_visual(mutated) if mutated.style is not None else None  # contrast applies to styled sheets
    result = check_sufficiency(mutated, idbuf_png(mutated), evidence, graph, question, png)
    expected = expected_codes[defect]
    reason = result.code or "PASSED"
    if result.detail:
        reason = f"{reason}: {result.detail}"
    return not result.passed, reason, result.code in expected
