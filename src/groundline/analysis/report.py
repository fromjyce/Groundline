"""Benchmark metrics over certified minimal pairs (pure functions; used by the app and the report).

Every function takes replayed score rows (see `groundline eval`, scores.json) and certified pairs.
Rows with `measured: false` are excluded, never imputed. Rows from different models are never mixed:
group by model first (`by_model`).
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from groundline.analysis.metrics import wilson
from groundline.core.schemas import Item
from groundline.eval.parse import parse_answer

Row = dict[str, Any]


@dataclass(frozen=True)
class Pair:
    run: str  # showcase run directory name
    base: Item
    twin: Item


@dataclass(frozen=True)
class PairStats:
    measured_items: int
    correct_items: int
    measured_pairs: int
    both_correct: int
    flipped: int  # parsed answer differs between base and twin: the model reacted to the one edit

    @property
    def item_ci(self) -> tuple[float, float] | None:
        return wilson(self.correct_items, self.measured_items)

    @property
    def pair_ci(self) -> tuple[float, float] | None:
        return wilson(self.both_correct, self.measured_pairs)

    @property
    def item_accuracy(self) -> float | None:
        return self.correct_items / self.measured_items if self.measured_items else None

    @property
    def pair_accuracy(self) -> float | None:
        return self.both_correct / self.measured_pairs if self.measured_pairs else None


def by_model(rows: Iterable[Row]) -> dict[str, list[Row]]:
    out: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        out[str(row.get("model"))].append(row)
    return dict(sorted(out.items()))


RowKey = tuple[str | None, str]


def _index(rows: Iterable[Row]) -> tuple[dict[RowKey, Row], bool]:
    """Measured rows keyed by (run, item_id). Item ids repeat across runs, so rows that carry a `run` (as
    load_showcase tags them) only ever match pairs from that run; untagged rows (one run) key on run=None."""
    measured = [r for r in rows if r.get("measured")]
    tagged = any("run" in r for r in measured)
    if tagged and not all("run" in r for r in measured):
        raise ValueError("rows mix run-tagged and untagged entries")
    return {(str(r["run"]) if tagged else None, str(r["item_id"])): r for r in measured}, tagged


def _pair_rows(index: dict[RowKey, Row], tagged: bool, p: Pair) -> tuple[Row | None, Row | None]:
    run = p.run if tagged else None
    return index.get((run, p.base.item_id)), index.get((run, p.twin.item_id))


def pair_stats(rows: Iterable[Row], pairs: Sequence[Pair]) -> PairStats:
    """Item and pair metrics for ONE model's rows. Raises if rows from several models are mixed."""
    rows = list(rows)
    if len({str(r.get("model")) for r in rows if r.get("measured")}) > 1:
        raise ValueError("pair_stats needs rows from a single model; group with by_model first")
    index, tagged = _index(rows)
    keys = {(p.run if tagged else None, i.item_id) for p in pairs for i in (p.base, p.twin)}
    measured_pairs = both = flipped = 0
    for p in pairs:
        a, b = _pair_rows(index, tagged, p)
        if a is None or b is None:
            continue
        measured_pairs += 1
        both += bool(a.get("correct")) and bool(b.get("correct"))
        flipped += _parsed(a, p.base) != _parsed(b, p.twin)
    in_pairs = [r for key, r in index.items() if key in keys] if pairs else list(index.values())
    return PairStats(
        measured_items=len(in_pairs),
        correct_items=sum(bool(r.get("correct")) for r in in_pairs),
        measured_pairs=measured_pairs,
        both_correct=both,
        flipped=flipped,
    )


def grouped_pair_stats(
    rows: Iterable[Row], pairs: Sequence[Pair], key: Callable[[Pair], object]
) -> dict[object, PairStats]:
    """pair_stats per group of pairs (e.g. key=lambda p: p.base.question.qtype)."""
    rows = list(rows)
    groups: dict[object, list[Pair]] = defaultdict(list)
    for p in pairs:
        groups[key(p)].append(p)
    return {k: pair_stats(rows, v) for k, v in sorted(groups.items(), key=lambda kv: str(kv[0]))}


@dataclass(frozen=True)
class Discordance:
    """Paired comparison of two conditions on the same pairs (e.g. mirrored vs standard drawing)."""

    pairs: int
    only_first: int  # first condition correct, second wrong
    only_second: int
    p_value: float | None  # exact two-sided McNemar (binomial) test; None without discordant pairs


def mcnemar_exact(only_first: int, only_second: int) -> float | None:
    n = only_first + only_second
    if n == 0:
        return None
    k = min(only_first, only_second)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / float(2**n)
    return min(1.0, 2 * tail)


def discordance(rows: Iterable[Row], pairs: Sequence[Pair]) -> Discordance:
    """Base-vs-twin correctness on pairs where both are measured (for Q8: mirrored base vs standard twin)."""
    index, tagged = _index(rows)
    n = first = second = 0
    for p in pairs:
        a, b = _pair_rows(index, tagged, p)
        if a is None or b is None:
            continue
        n += 1
        first += bool(a.get("correct")) and not b.get("correct")
        second += bool(b.get("correct")) and not a.get("correct")
    return Discordance(pairs=n, only_first=first, only_second=second, p_value=mcnemar_exact(first, second))


def _parsed(row: Row, item: Item) -> object:
    return parse_answer(str(row.get("response", "")), item)
