"""Export certified items as a portable dataset: images/, data.jsonl, train_llava.jsonl, a dataset card and
SHA-256 checksums.

One JSONL row per image in data.jsonl (evaluation format). train_llava.jsonl carries the same rows as
single-turn image conversations (LLaVA-style) for fine-tuning. Base and twin share `pair_id`; `role` says
which is which. Only certified items are exported (an item without a certified twin is never written), so
every row carries a passed certificate. Output is deterministic: rows sorted by id, JSON keys sorted, no timestamps.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from groundline import GENERATOR_VERSION
from groundline.core.schemas import Item
from groundline.io.store import load_items


def certified_pairs(run: Path) -> list[tuple[Item, Item]]:
    items = {i.item_id: i for i in load_items(run)}
    return [(items[t.twin_of], t) for t in sorted(items.values(), key=lambda i: i.item_id)
            if t.twin_of is not None and t.twin_of in items]  # fmt: skip


def _answer(value: object) -> object:
    return list(value) if isinstance(value, tuple) else value


def row(item: Item, pair_id: str, role: str, image: str) -> dict[str, Any]:
    c = item.certificate
    return {
        "id": item.item_id,
        "pair_id": pair_id,
        "role": role,
        "image": image,
        "width": item.render_px[0],
        "height": item.render_px[1],
        "question": item.question.text,
        "answer_type": item.question.answer_type,
        "answer": _answer(item.question.answer),
        "qtype": item.question.qtype,
        "bin": item.bin,
        "program": item.question.program,
        "drawing": {
            "mirrored": item.layout.mirrored,
            "style": item.layout.style.model_dump() if item.layout.style else None,
        },
        "certificate": {name: getattr(c, name).passed for name in ("unique", "sufficient", "sensitive", "necessary")},
        "generator_version": item.generator_version,
        "seed": item.seed,
        "item_hash": item.item_hash,
    }


def answer_text(item: Item) -> str:
    """The answer as the target string for training: yes/no, an integer, or tags joined by ', '."""
    a = item.question.answer
    if isinstance(a, bool):
        return "yes" if a else "no"
    return ", ".join(a) if isinstance(a, tuple) else str(a)


def llava_row(item: Item, row_id: str, image: str) -> dict[str, Any]:
    return {
        "id": row_id,
        "image": image,
        "conversations": [
            {"from": "human", "value": f"<image>\n{item.question.text}"},
            {"from": "gpt", "value": answer_text(item)},
        ],
    }


def dataset_rows(runs: Sequence[Path]) -> list[dict[str, Any]]:
    """data.jsonl rows for every certified pair, without reading any image bytes."""
    rows = []
    for run in runs:
        for base, twin in certified_pairs(run):
            pair_id = f"{run.name}/{base.item_id}"
            for item, role in ((base, "base"), (twin, "twin")):
                image = f"images/{run.name}/{item.item_id}.png"
                rows.append(row(item, pair_id, role, image) | {"id": f"{run.name}/{item.item_id}"})
    rows.sort(key=lambda r: str(r["id"]))
    return rows


def summarize(rows: Sequence[dict[str, Any]], runs: Sequence[Path]) -> dict[str, Any]:
    return {
        "generator_version": GENERATOR_VERSION,
        "rows": len(rows),
        "pairs": len(rows) // 2,
        "by_qtype": dict(sorted(Counter(str(r["qtype"]) for r in rows if r["role"] == "base").items())),
        "by_bin": {str(k): v for k, v in sorted(Counter(int(r["bin"]) for r in rows if r["role"] == "base").items())},
        "styled_pairs": sum(1 for r in rows if r["role"] == "base" and r["drawing"]["style"] is not None),
        "runs": [run.name for run in runs],
    }


def export_dataset(runs: Sequence[Path], out: Path) -> dict[str, Any]:
    """Write the dataset under `out` (replacing images/ and data.jsonl) and return its summary."""
    files = dict(_dataset_files(runs))
    for name, data in files.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    summary: dict[str, Any] = json.loads(files["summary.json"])
    return summary


def dataset_zip(runs: Sequence[Path]) -> bytes:
    """The same dataset as one in-memory zip (for a browser download)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in _dataset_files(runs):
            info = zipfile.ZipInfo(f"groundline-dataset/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return buf.getvalue()


def _dataset_files(runs: Sequence[Path]) -> Iterable[tuple[str, bytes]]:
    rows: list[dict[str, Any]] = []
    train: list[dict[str, Any]] = []
    images: dict[str, bytes] = {}
    for run in runs:
        for base, twin in certified_pairs(run):
            pair_id = f"{run.name}/{base.item_id}"
            for item, role in ((base, "base"), (twin, "twin")):
                name = f"images/{run.name}/{item.item_id}.png"
                row_id = f"{run.name}/{item.item_id}"
                images[name] = (run / item.image_path).read_bytes()
                rows.append(row(item, pair_id, role, name) | {"id": row_id})
                train.append(llava_row(item, row_id, name))
    rows.sort(key=lambda r: str(r["id"]))
    train.sort(key=lambda r: str(r["id"]))
    summary = summarize(rows, runs)
    summary_bytes = (json.dumps(summary, indent=1, sort_keys=True) + "\n").encode()
    files = {
        "data.jsonl": _jsonl(rows),
        "train_llava.jsonl": _jsonl(train),
        "summary.json": summary_bytes,
        "README.md": card(summary).encode(),
        **images,
    }
    sums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items()))
    yield from sorted(files.items())
    yield "SHA256SUMS", sums.encode()


def _jsonl(rows: Iterable[dict[str, Any]]) -> bytes:
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows).encode()


def card(summary: dict[str, Any]) -> str:
    qtypes = ", ".join(f"{k} {v}" for k, v in summary["by_qtype"].items())
    return f"""# Groundline certified P&ID minimal pairs

Synthetic process diagrams (P&ID style) with visual-reasoning questions. Generator v{summary["generator_version"]}.

- {summary["rows"]} images in {summary["pairs"]} base/twin pairs
- {summary["styled_pairs"]} pairs with a seeded drawing style
- Pairs by question type: {qtypes}

Every answer comes from a graph solver, never from a model. Every row passed the Groundline certificate:
unique answer, evidence visible at this exact pixel size (re-derived from an ID-buffer render), a
minimal-pair twin with one visual edit and the opposite answer (Q8: same answer, mirrored drawing), and
for non-boolean questions a blind text-only check by two model families.

Columns: `id`, `pair_id`, `role` (base|twin), `image`, `width`, `height`, `question`, `answer_type`, `answer`,
`qtype`, `bin`, `program`, `drawing` (mirrored, style), `certificate` (per-check pass), `generator_version`,
`seed`, `item_hash`.

`train_llava.jsonl` holds the same images as single-turn conversations (`<image>` + question → answer string)
for fine-tuning. Keep base and twin in the same split: splitting a pair leaks its answer.

Scoring: exact match on the typed answer; report **pair accuracy** (both base and twin right) next to item
accuracy, because a reader that ignores the image cannot get a boolean pair right.

Limits: synthetic, clean sheets; not ISA-complete; not reviewed by a P&ID engineer; not a safety tool.
Verify file integrity with `shasum -a 256 -c SHA256SUMS`.
"""
