"""Canonical JSON and content hashes. item_hash per SPEC §3."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel


def _plain(obj: Any) -> Any:
    if isinstance(obj, BaseModel):
        return obj.model_dump(mode="json")
    return obj


def canonical_json(obj: Any) -> str:
    """Sorted keys, no whitespace, ASCII only. Dict/set order can never leak into output."""
    return json.dumps(_plain(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_hex(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def config_hash(config: Any) -> str:
    return sha256_hex(canonical_json(config))


def item_hash(generator_version: str, config: Any, seed: int, png_bytes: bytes) -> str:
    """sha256(generator_version ‖ canonical_json(config) ‖ seed ‖ png_bytes)."""
    h = hashlib.sha256()
    for part in (generator_version.encode(), canonical_json(config).encode(), str(seed).encode(), png_bytes):
        h.update(len(part).to_bytes(8, "big"))
        h.update(part)
    return h.hexdigest()
