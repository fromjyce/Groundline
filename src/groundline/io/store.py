"""Run directory I/O. Layout:

    runs/<id>/manifest.json
    runs/<id>/candidates/<item_id>/{candidate.json, image.png, idbuf.png, scene.svg}
    runs/<id>/rejects/<item_id>.json          (reason code + per-attempt reasons)

JSON is written with sorted keys and fixed indentation; no timestamps, so reruns are byte-identical.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from groundline.core.hashing import canonical_json
from groundline.core.schemas import Candidate, Item
from groundline.generate import Generated, Rejected


def _dump(obj: Any) -> str:
    return json.dumps(json.loads(canonical_json(obj)), sort_keys=True, indent=1) + "\n"


def write_generated(run: Path, g: Generated) -> None:
    d = run / "candidates" / g.candidate.item_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "candidate.json").write_text(_dump(g.candidate))
    (d / "image.png").write_bytes(g.png)
    (d / "idbuf.png").write_bytes(g.idbuf)
    (d / "scene.svg").write_text(g.svg)
    (run / "rejects" / f"{g.candidate.item_id}.json").unlink(missing_ok=True)


def write_rejected(run: Path, r: Rejected) -> None:
    candidate_dir = run / "candidates" / r.item_id
    for name in ("candidate.json", "image.png", "idbuf.png", "scene.svg"):
        (candidate_dir / name).unlink(missing_ok=True)
    (run / "rejects").mkdir(parents=True, exist_ok=True)
    rec = {"item_id": r.item_id, "code": r.code, "attempts": list(r.attempts), "stage": "generate"}
    (run / "rejects" / f"{r.item_id}.json").write_text(_dump(rec))


def write_manifest(run: Path, manifest: dict[str, Any]) -> None:
    run.mkdir(parents=True, exist_ok=True)
    (run / "manifest.json").write_text(_dump(manifest))


def load_candidates(run: Path) -> list[Candidate]:
    return [Candidate.model_validate_json(p.read_text()) for p in sorted((run / "candidates").glob("*/candidate.json"))]


def write_item(run: Path, item: Item) -> None:
    d = run / "items" / item.item_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "item.json").write_text(_dump(item))


def write_rejection(run: Path, item_id: str, code: str, stage: str) -> None:
    d = run / "rejects"
    d.mkdir(parents=True, exist_ok=True)
    rec = {"item_id": item_id, "code": code, "attempts": [], "stage": stage}
    (d / f"{item_id}.json").write_text(_dump(rec))


def load_items(run: Path) -> list[Item]:
    return [Item.model_validate_json(p.read_text()) for p in sorted((run / "items").glob("*/item.json"))]
