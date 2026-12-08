"""Run directory I/O. Layout:

    runs/<id>/manifest.json
    runs/<id>/candidates/<item_id>/{candidate.json, image.png, idbuf.png, scene.svg}
    runs/<id>/rejects/<item_id>.json          (reason code + per-attempt reasons)

JSON is written with sorted keys and fixed indentation; no timestamps, so reruns are byte-identical.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from groundline.core.hashing import canonical_json
from groundline.core.schemas import Candidate, CheckResult, Item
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


def write_rejection(
    run: Path,
    item_id: str,
    code: str,
    stage: str,
    detail: str = "",
    checks: Mapping[str, CheckResult | None] | None = None,
) -> None:
    """Reason-coded reject record; `checks` keeps every certificate check result for auditing."""
    d = run / "rejects"
    d.mkdir(parents=True, exist_ok=True)
    rec: dict[str, Any] = {"item_id": item_id, "code": code, "attempts": [], "stage": stage, "detail": detail}
    if checks is not None:
        rec["checks"] = {name: c.model_dump() if c is not None else None for name, c in checks.items()}
    (d / f"{item_id}.json").write_text(_dump(rec))


def reset_certification(run: Path, item_id: str) -> None:
    """Forget a previous certify outcome for one candidate so re-certifying (e.g. after the blind cache
    fills) cannot leave a stale item or reject behind. Generation rejects have no candidate: untouched."""
    for name in (item_id, f"{item_id}-tw"):
        shutil.rmtree(run / "items" / name, ignore_errors=True)
    (run / "rejects" / f"{item_id}.json").unlink(missing_ok=True)


def load_items(run: Path) -> list[Item]:
    return [Item.model_validate_json(p.read_text()) for p in sorted((run / "items").glob("*/item.json"))]
