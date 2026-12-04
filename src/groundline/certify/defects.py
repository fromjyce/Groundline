"""Known-geometry defect injection for certifier self-tests."""

from __future__ import annotations

from collections import Counter

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import distance_transform_edt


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
