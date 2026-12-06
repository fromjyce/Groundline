from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    if total == 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, center - half), min(1.0, center + half))


def accuracy(records: Iterable[dict[str, object]]) -> tuple[float | None, tuple[float, float] | None]:
    measured = [r for r in records if r.get("measured")]
    total = len(measured)
    correct = sum(bool(r.get("correct")) for r in measured)
    if total == 0:
        return None, None
    return correct / total, wilson(correct, total)


def by_qtype(records: Iterable[dict[str, object]]) -> dict[str, float | None]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for record in records:
        grouped[str(record["qtype"])].append(record)
    out: dict[str, float | None] = {}
    for qtype, rows in sorted(grouped.items()):
        value, _ = accuracy(rows)
        out[qtype] = value
    return out
