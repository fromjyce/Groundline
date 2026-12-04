"""Pixel sufficiency checks and pixel-only reconstruction interface."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from groundline.core.schemas import CheckResult, Element, Scene
from groundline.render.idbuffer import decode, idbuf_png


def reconstruct(idbuf: NDArray[np.uint32] | bytes, roles: Sequence[Element]) -> dict[str, object]:
    """Rebuild the smallest graph description from ID pixels and element roles only.

    This function deliberately has no ProcessGraph dependency.  Neighbouring node and pipe
    pixels establish process adjacency; dots add junctions and jumps do not.
    """
    ids = decode(idbuf) if isinstance(idbuf, bytes) else idbuf
    node_roles = {e.id: e for e in roles if e.role == "node"}
    pipe_roles = {e.id: e for e in roles if e.role in ("pipe", "signal")}
    dot_roles = {e.id: e for e in roles if e.role == "dot"}
    jump_roles = {e.id: e for e in roles if e.role == "jump"}
    node_neighbors: dict[str, list[str]] = {}
    for eid, element in node_roles.items():
        mask = ids == eid
        ys, xs = np.nonzero(mask)
        if not len(xs):
            continue
        near: set[str] = set()
        for yy, xx in zip(ys, xs, strict=True):
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                other = int(ids[min(max(yy + dy, 0), ids.shape[0] - 1), min(max(xx + dx, 0), ids.shape[1] - 1)])
                if other in pipe_roles:
                    near.add(pipe_roles[other].ref)
        node_neighbors[element.ref] = sorted(near)
    return {
        "nodes": [{"ref": e.ref, "variant": e.variant} for e in roles if e.role == "node"],
        "node_neighbors": node_neighbors,
        "dots": sorted(e.ref for e in dot_roles.values()),
        "jumps": sorted(e.ref for e in jump_roles.values()),
        "process_edges": sorted(e.ref for e in pipe_roles.values() if e.role == "pipe"),
        "signal_edges": sorted(e.ref for e in pipe_roles.values() if e.role == "signal"),
    }


def check_sufficiency(scene: Scene, idbuf: bytes, evidence: Sequence[str]) -> CheckResult:
    """Check evidence visibility and basic label/glyph pixel thresholds."""
    ids = decode(idbuf)
    evidence_elements = [e for e in scene.elements if e.ref in evidence]
    if not evidence_elements:
        return CheckResult(passed=False, code="OCCLUDED", detail="no evidence elements")
    min_visible_px = 40
    min_visible_frac = 0.60
    for element in evidence_elements:
        solo_scene = Scene(
            width_px=scene.width_px,
            height_px=scene.height_px,
            elements=(element,),
            geometry={element.id: scene.geometry[element.id]},
        )
        solo_ids = decode(idbuf_png(solo_scene))
        solo_pixels = int(np.count_nonzero(solo_ids == element.id))
        if solo_pixels == 0:
            return CheckResult(passed=False, code="OCCLUDED", detail=f"element {element.id} absent")
        pixels = int(np.count_nonzero(ids == element.id))
        if pixels < min_visible_px:
            return CheckResult(passed=False, code="TINY_ELEMENT", detail=f"element {element.id}: {pixels}px")
        if pixels < solo_pixels * min_visible_frac:
            return CheckResult(passed=False, code="OCCLUDED", detail=f"element {element.id} occluded")
    for element in (e for e in scene.elements if e.role == "label"):
        rendered_height = element.id  # never used as geometry; labels are checked below
        if rendered_height <= 0:
            return CheckResult(passed=False, code="LABEL_COLLISION", detail="invalid label")
        if not np.any(ids == element.id):
            return CheckResult(passed=False, code="LABEL_COLLISION", detail=f"label {element.id} absent")
    cues = [e for e in evidence_elements if e.role in ("jump", "dot")]
    if cues and not all(np.count_nonzero(ids == e.id) >= 1 for e in cues):
        return CheckResult(passed=False, code="TINY_ELEMENT", detail="missing evidence cue")
    return CheckResult(passed=True)
