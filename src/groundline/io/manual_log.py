"""Append-only manual intervention log (CLAUDE.md non-negotiable 5)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path


def log_manual(path: Path, who: str, what: str, why: str, items: list[str]) -> dict[str, object]:
    when = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    rec: dict[str, object] = {"who": who, "when": when, "what": what, "why": why, "items": sorted(items)}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec
