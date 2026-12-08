from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path


def call_key(provider: str, model: str, prompt: str, image: bytes, params: dict[str, object]) -> str:
    payload = json.dumps(
        {"provider": provider, "model": model, "prompt": prompt, "params": params},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload + b"\0" + image).hexdigest()


def cache_get(cache: Path, key: str) -> str | None:
    path = cache / f"{key}.json"
    if not path.exists():
        return None
    return path.read_text()


def cache_put(cache: Path, key: str, response: str) -> None:
    """Atomic: write a temp file in the same directory, then rename, so a crash never leaves a truncated entry."""
    cache.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=cache, prefix=f".{key}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(response)
        os.replace(tmp, cache / f"{key}.json")
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
