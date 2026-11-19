"""Single source of randomness. Every random draw flows from a Generator made here."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import TypeVar

import numpy as np

T = TypeVar("T")


def _stable_int(s: int | str) -> int:
    if isinstance(s, int):
        return s
    return int.from_bytes(hashlib.sha256(s.encode()).digest()[:8], "big")


def make_rng(seed: int, *stream: int | str) -> np.random.Generator:
    """Deterministic generator for (seed, stream...). Same inputs ⇒ same sequence on any platform."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed, *map(_stable_int, stream)])))


def pick(rng: np.random.Generator, seq: Sequence[T]) -> T:
    """Uniform choice from a non-empty sequence (order of `seq` must itself be deterministic)."""
    if not seq:
        raise ValueError("pick from empty sequence")
    return seq[int(rng.integers(len(seq)))]
