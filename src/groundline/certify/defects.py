"""Known-geometry defect injection for certifier self-tests."""

from __future__ import annotations

from collections import Counter

import numpy as np
from numpy.typing import NDArray


def inject_defect(ids: NDArray[np.uint32], element_id: int, defect: str) -> NDArray[np.uint32]:
    """Apply one of the five verifier-defect variants to an ID-buffer array."""
    out = ids.copy()
    mask = out == element_id
    if defect == "occlude":
        coords = np.argwhere(mask)
        if len(coords):
            keep = max(1, len(coords) // 3)
            out[tuple(coords[keep:].T)] = 0
    elif defect == "shrink":
        coords = np.argwhere(mask)
        if len(coords):
            y, x = coords[len(coords) // 2]
            out[:] = np.where((np.indices(out.shape)[0] == y) & (np.indices(out.shape)[1] == x), 0, out)
            out[y, x] = element_id
    elif defect == "delete":
        out[mask] = 0
    elif defect == "merge" or defect == "label_overlap":
        out[mask] = element_id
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
