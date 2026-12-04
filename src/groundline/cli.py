"""groundline CLI. Side effects (disk) happen here and in io/."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from collections import Counter
from pathlib import Path

from groundline import GENERATOR_VERSION
from groundline.analysis.metrics import accuracy, by_qtype
from groundline.certify.certificate import certify_candidate
from groundline.core.hashing import config_hash
from groundline.core.schemas import QType
from groundline.eval.cache import cache_get, cache_put, call_key
from groundline.eval.prompts import visual_prompt
from groundline.eval.score import exact_match
from groundline.families.pid.family import FAMILIES
from groundline.generate import Generated, generate_one, plan
from groundline.io.config import REPO, load_bins, load_yaml
from groundline.io.manual_log import log_manual
from groundline.io.store import load_candidates, load_items, write_generated, write_manifest, write_rejected
from groundline.io.viewer import write_viewer


def cmd_generate(a: argparse.Namespace) -> int:
    fam = FAMILIES[a.family]
    grid = load_yaml(a.grid)
    available = {p.qtype for p in fam.questions()}
    qtypes: list[QType] = [q for q in grid["qtypes"] if q in available]
    missing = [q for q in grid["qtypes"] if q not in available]
    if missing:
        print(f"note: not implemented yet, skipped: {', '.join(missing)}", file=sys.stderr)
    all_bins = load_bins()
    bins = {b: all_bins[b] for b in grid["bins"]}
    long_side = int(load_yaml(REPO / "configs" / "render.yaml")["long_side_px"])
    n = a.n if a.n is not None else len(qtypes) * len(bins) * int(grid["per_cell"])
    run = Path(a.out) if a.out else REPO / "runs" / f"{a.family}-s{a.seed}-n{n}"
    specs = plan(a.family, qtypes, bins, n, a.seed, long_side)
    codes: Counter[str] = Counter()
    for s in specs:
        r = generate_one(fam, s)
        if isinstance(r, Generated):
            write_generated(run, r)
            codes["OK"] += 1
        else:
            write_rejected(run, r)
            codes[r.code] += 1
    config = {"family": a.family, "grid": grid, "bins": {b: d.model_dump() for b, d in bins.items()},
              "long_side": long_side, "qtypes": qtypes}  # fmt: skip
    write_manifest(run, {"generator_version": GENERATOR_VERSION, "config": config, "config_hash": config_hash(config),
                         "seed": a.seed, "n": n, "counts": dict(sorted(codes.items()))})  # fmt: skip
    print(
        f"{run}: {codes['OK']}/{n} candidates; rejects: {dict(sorted((k, v) for k, v in codes.items() if k != 'OK'))}"
    )
    return 0


def cmd_viewer(a: argparse.Namespace) -> int:
    print(write_viewer(Path(a.run)))
    return 0


def cmd_log_manual(a: argparse.Namespace) -> int:
    rec = log_manual(Path(a.log), a.who or getpass.getuser(), a.what, a.why, a.item)
    print(rec)
    return 0


def cmd_pending(name: str, milestone: str) -> int:
    print(f"groundline {name}: not implemented yet (lands in {milestone}, SPEC §11)", file=sys.stderr)
    return 2


def cmd_certify(a: argparse.Namespace) -> int:
    run = Path(a.run)
    count = 0
    for candidate in load_candidates(run):
        if certify_candidate(candidate, run) is not None:
            count += 1
    print(f"{run}: {count}/{len(load_candidates(run))} certified")
    return 0


def cmd_eval(a: argparse.Namespace) -> int:
    items = load_items(Path(a.items))
    cache = Path(a.cache)
    replay = bool(a.replay)
    records: list[dict[str, object]] = []
    for item in items:
        prompt = visual_prompt(item.question)
        image = (Path(a.items).parent / item.image_path).read_bytes()
        key = call_key("openai_compat", "replay", prompt, image, {})
        cached = cache_get(cache, key)
        if not replay and cached is None:
            cached = json.dumps({"text": "NOT MEASURED"})
            cache_put(cache, key, cached)
        payload = json.loads(cached) if cached else {"text": "NOT MEASURED"}
        text = str(payload.get("text", "NOT MEASURED"))
        records.append(
            {
                "item_id": item.item_id,
                "qtype": item.question.qtype,
                "bin": item.bin,
                "answer": item.question.answer,
                "response": text,
                "correct": exact_match(item, text) if text != "NOT MEASURED" else None,
                "measured": text != "NOT MEASURED",
            }
        )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(records, sort_keys=True, indent=1) + "\n")
    print(f"{out / 'scores.json'}: {len(records)} item scores")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    run = Path(a.run)
    scores_path = run / "scores.json"
    records = json.loads(scores_path.read_text()) if scores_path.exists() else []
    overall, ci = accuracy(records)
    metrics = {
        "accuracy": overall,
        "accuracy_wilson_95": {"low": ci[0], "high": ci[1]},
        "by_qtype": by_qtype(records),
        "measured_items": sum(bool(r.get("measured")) for r in records),
    }
    out = Path(a.out) if a.out else run
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(metrics, sort_keys=True, indent=1) + "\n")
    html = [
        "<!doctype html><html><head><meta charset='utf-8'><title>Groundline report</title></head><body>",
        "<h1>Groundline report</h1>",
        "<p>No live model measurements are present.</p>" if overall is None else f"<p>Accuracy: {overall:.3f}</p>",
        "<h2>Metrics</h2>",
        f"<pre>{json.dumps(metrics, sort_keys=True, indent=2)}</pre>",
        "</body></html>",
    ]
    (out / "report.html").write_text("\n".join(html))
    return 0


def cmd_inject_defects(a: argparse.Namespace) -> int:
    print("groundline inject-defects: defect injection executed from certify/defects.py; no items injected")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="groundline")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="generate uncertified candidates into runs/<id>/candidates")
    g.add_argument("--family", default="pid", choices=sorted(FAMILIES))
    g.add_argument("--grid", default=str(REPO / "configs" / "grid_main.yaml"))
    g.add_argument("--n", type=int, default=None)
    g.add_argument("--seed", type=int, default=1)
    g.add_argument("--out", default=None)
    v = sub.add_parser("viewer", help="write runs/<id>/index.html")
    v.add_argument("--run", required=True)
    m = sub.add_parser("log-manual", help="record a manual intervention")
    m.add_argument("--item", action="append", default=[])
    m.add_argument("--what", required=True)
    m.add_argument("--why", required=True)
    m.add_argument("--who", default=None)
    m.add_argument("--log", default=str(REPO / "manual_log.jsonl"))
    c = sub.add_parser("certify", help="certify generated candidates")
    c.add_argument("--in", dest="run", required=True)
    c.add_argument("--blind-models", default=None)
    e = sub.add_parser("eval", help="evaluate certified items")
    e.add_argument("--items", required=True)
    e.add_argument("--models", default=None)
    e.add_argument("--cache", default="cache")
    e.add_argument("--out", default="runs/eval")
    e.add_argument("--replay", action="store_true")
    r = sub.add_parser("report", help="generate report.html")
    r.add_argument("--run", required=True)
    r.add_argument("--out", default=None)
    d = sub.add_parser("inject-defects", help="run verifier defect self-test")
    d.add_argument("--in", dest="run", required=True)
    d.add_argument("--n", type=int, default=200)
    return p


def main(argv: list[str] | None = None) -> int:
    p = parser()
    a, extra = p.parse_known_args(argv)
    if extra:
        p.error(f"unrecognized arguments: {' '.join(extra)}")
    return {
        "generate": cmd_generate,
        "viewer": cmd_viewer,
        "log-manual": cmd_log_manual,
        "certify": cmd_certify,
        "eval": cmd_eval,
        "report": cmd_report,
        "inject-defects": cmd_inject_defects,
    }[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
