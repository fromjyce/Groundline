"""groundline CLI. Side effects (disk) happen here and in io/."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from collections import Counter
from html import escape as html_escape
from pathlib import Path
from typing import Any, TypedDict

from openai import APIError, RateLimitError

from groundline import GENERATOR_VERSION
from groundline.adapters.dispatch import ProviderConfigurationError, invoke_model
from groundline.analysis.metrics import accuracy, by_qtype, wilson
from groundline.analysis.report import by_model
from groundline.certify.certificate import BlindSource, certify_candidate
from groundline.certify.defects import CONTROLS, DefectNotApplicable, geometry_detection
from groundline.core.hashing import config_hash
from groundline.core.schemas import Item, QType, Question
from groundline.eval.cache import cache_get, cache_put, call_key
from groundline.eval.parse import parse_answer
from groundline.eval.prompts import visual_prompt
from groundline.eval.score import exact_match
from groundline.families.pid.family import FAMILIES
from groundline.generate import Generated, generate_one, plan
from groundline.io.config import REPO, load_bins, load_yaml
from groundline.io.env import load_env
from groundline.io.export import export_dataset
from groundline.io.manual_log import log_manual
from groundline.io.store import (
    load_candidates,
    load_items,
    reset_certification,
    write_generated,
    write_manifest,
    write_rejected,
)
from groundline.io.viewer import write_viewer


class WilsonInterval(TypedDict):
    low: float
    high: float


class DefectSummary(TypedDict):
    eligible: int
    detected: int
    missed: int
    expected_reason_detected: int
    unexpected_rejections: int
    not_applicable: int
    rate: float | None
    wilson_95: WilsonInterval | None


class DefectReport(TypedDict):
    run: str
    items_tested: int
    summary: dict[str, DefectSummary]
    records: dict[str, list[dict[str, object]]]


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
    specs = plan(a.family, qtypes, bins, n, a.seed, long_side, bool(grid.get("styles", False)))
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
    baseline_scores = Path(a.baseline_scores) if a.baseline_scores else None
    visual_scores = Path(a.scores) if a.scores else None
    print(write_viewer(Path(a.run), baseline_scores, visual_scores))
    return 0


def cmd_log_manual(a: argparse.Namespace) -> int:
    rec = log_manual(Path(a.log), a.who or getpass.getuser(), a.what, a.why, a.item)
    print(rec)
    return 0


def cmd_pending(name: str, milestone: str) -> int:
    print(f"groundline {name}: not implemented yet (lands in {milestone}, SPEC §11)", file=sys.stderr)
    return 2


def _model_index(model_config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """name -> model entry across `models` and `text_models` (text entries win on duplicate names)."""
    entries = [*model_config.get("models", []), *model_config.get("text_models", [])]
    return {str(m.get("name", m.get("model"))): m for m in entries}


def _merged_params(model_config: dict[str, Any], model: dict[str, Any], *extra: dict[str, Any]) -> dict[str, Any]:
    params = dict(model_config.get("defaults", {}).get("params", {}))
    params.update(model.get("params", {}))
    for more in extra:
        params.update(more)
    return params


def _baseline_models(model_config: dict[str, Any], baseline: str) -> list[dict[str, Any]]:
    """B0 → `models` (vision). B1 → `text_models`. B2 → `graph_models` (names) if set, else `text_models`."""
    if baseline == "b0":
        return list(model_config.get("models", []))
    text = list(model_config.get("text_models", [])) or list(model_config.get("models", []))
    if baseline == "b2" and model_config.get("graph_models"):
        wanted = set(model_config["graph_models"])
        return [m for m in text if m.get("name") in wanted]
    return text


def blind_source(model_config: dict[str, Any], cache: Path, replay: bool = False) -> BlindSource | None:
    """Text-only sampler for necessity: k samples per configured blind model, grouped by model family.
    Returns None when fewer than two distinct families are configured (necessity is then untested).
    replay=True reads the cache only; a model with any missing sample contributes nothing, so the item
    is NECESSITY_UNTESTED rather than certified on partial evidence."""
    blind = model_config.get("blind", {})
    index = _model_index(model_config)
    chosen = [index[name] for name in blind.get("models", []) if name in index]
    if len({str(m.get("family", m.get("name"))) for m in chosen}) < 2:
        return None
    samples = int(blind.get("samples", 3))
    defaults = model_config.get("defaults", {})

    def sample(question: Question) -> dict[str, list[str]]:
        prompt = visual_prompt(question)
        out: dict[str, list[str]] = {}
        for model in chosen:
            family = str(model.get("family", model.get("name")))
            texts: list[str] = []
            for k in range(samples):
                params = _merged_params(model_config, model, blind.get("params", {}), {"seed": k})
                key = call_key(
                    str(model.get("provider", "openai_compat")), str(model.get("model")), prompt, b"", params
                )
                cached = cache_get(cache, key)
                if cached is None:
                    if replay:
                        break  # partial evidence never counts: this model contributes nothing
                    result = invoke_model({**model, "params": params}, {**defaults, "params": {}}, prompt, b"")
                    cached = json.dumps({"text": result.text}, sort_keys=True)
                    cache_put(cache, key, cached)
                texts.append(str(json.loads(cached).get("text", "")))
            else:
                out[f"{family}/{model.get('name', model.get('model'))}"] = texts
        return out

    return sample


def cmd_certify(a: argparse.Namespace) -> int:
    run = Path(a.run)
    if run.name == "candidates":
        run = run.parent
    model_config = load_yaml(a.blind_models)
    load_env(REPO / ".env")
    candidates = load_candidates(run)
    if not candidates:
        raise ValueError(f"{run}: no candidates found")
    cache = Path(a.cache) if a.cache else run / "cache" / "blind"
    source = None if a.no_blind else blind_source(model_config, cache, replay=a.replay)
    count = 0
    for candidate in candidates:
        reset_certification(run, candidate.item_id)
        try:
            if certify_candidate(candidate, run, source) is not None:
                count += 1
        except (APIError, OSError, ProviderConfigurationError) as exc:  # provider/network errors; OSError: urllib
            print(f"groundline certify: blind check stopped ({type(exc).__name__}); rerun to resume from cache",
                  file=sys.stderr)  # fmt: skip
            return 2
    print(f"{run}: {count}/{len(candidates)} candidates certified")
    return 0


def interleave_pairs(items: list[Item]) -> list[Item]:
    """Round-robin over (qtype, bin) cells; each base is followed by its twin; unpaired items last."""
    by_id = {i.item_id: i for i in items}
    twins = {i.twin_of: i for i in items if i.twin_of is not None}
    cells: dict[tuple[str, int], list[Item]] = {}
    for base in (i for i in items if i.twin_of is None and i.item_id in twins):
        cells.setdefault((base.question.qtype, base.bin), []).append(base)
    ordered: list[Item] = []
    queues = [cells[k] for k in sorted(cells)]
    while any(queues):
        for queue in queues:
            if queue:
                base = queue.pop(0)
                ordered += [base, twins[base.item_id]]
    seen = {i.item_id for i in ordered}
    return ordered + [i for i in by_id.values() if i.item_id not in seen]


def cmd_eval(a: argparse.Namespace) -> int:
    items_path = Path(a.items)
    run = items_path.parent if items_path.name == "items" else items_path
    items = load_items(run)
    if getattr(a, "interleave", False):
        items = interleave_pairs(items)
    cache = Path(a.cache)
    replay = bool(a.replay)
    load_env(REPO / ".env")
    baseline = a.baseline
    model_config = load_yaml(a.models) if a.models else {"models": []}
    records: list[dict[str, object]] = []
    stopped: set[str] = set()  # models whose provider stopped answering (rate limit, dead key, outage)
    for item in items:
        image = b"" if baseline in ("b1", "b2") else (run / item.image_path).read_bytes()
        if baseline == "b2":
            prompt = (
                visual_prompt(item.question)
                + "\nCanonical graph JSON:\n"
                + json.dumps(item.graph.model_dump(mode="json"), sort_keys=True)
            )
        elif baseline == "b1":
            prompt = visual_prompt(item.question)
        else:
            prompt = visual_prompt(item.question)
        for model in _baseline_models(model_config, baseline):
            name = str(model.get("name", model.get("model", "unnamed")))
            model_id = str(model.get("model", name))
            provider = str(model.get("provider", "openai_compat"))
            params = dict(model_config.get("defaults", {}).get("params", {}))
            params.update(model.get("params", {}))
            key = call_key(provider, model_id, prompt, image, params)
            cached = cache_get(cache, key)
            if cached is None and not replay and name not in stopped:
                defaults = model_config.get("defaults", {})
                try:
                    response = invoke_model(model, defaults, prompt, image)
                except ProviderConfigurationError as exc:
                    print(f"groundline eval: {exc}; add local endpoint/key values to .env", file=sys.stderr)
                    return 2
                except (APIError, OSError) as exc:  # one model's provider failing never blanks the others
                    what = "rate limit reached" if isinstance(exc, RateLimitError) else type(exc).__name__
                    print(f"groundline eval: {name}: {what}; its remaining items will be NOT MEASURED; "
                          "cached responses are preserved", file=sys.stderr)  # fmt: skip
                    stopped.add(name)
                else:
                    payload = {
                        "text": response.text,
                        "input_tokens": response.input_tokens,
                        "output_tokens": response.output_tokens,
                        "latency_ms": response.latency_ms,
                    }
                    cached = json.dumps(payload, sort_keys=True)
                    cache_put(cache, key, cached)
            payload = json.loads(cached) if cached else {"text": "NOT MEASURED"}
            text = str(payload.get("text", "NOT MEASURED"))
            measured = text != "NOT MEASURED"
            records.append(
                {
                    "item_id": item.item_id,
                    "model": name,
                    "provider": provider,
                    "baseline": baseline,
                    "qtype": item.question.qtype,
                    "bin": item.bin,
                    "answer": item.question.answer,
                    "response": text,
                    "correct": exact_match(item, text) if measured else None,
                    "parse_failed": parse_answer(text, item) is None if measured else None,
                    "measured": measured,
                }
            )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(records, sort_keys=True, indent=1) + "\n")
    print(f"{out / 'scores.json'}: {len(records)} item scores")
    return 2 if stopped else 0


def _model_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    overall, ci = accuracy(records)
    measured_items = sum(bool(record.get("measured")) for record in records)
    parse_failures = sum(bool(record.get("measured")) and record.get("parse_failed") is True for record in records)
    return {
        "accuracy": overall,
        "accuracy_wilson_95": {"low": ci[0], "high": ci[1]} if ci is not None else None,
        "by_qtype": by_qtype(records),
        "by_bin": {
            str(bin_id): accuracy([r for r in records if r.get("bin") == bin_id])[0]
            for bin_id in sorted({int(r["bin"]) for r in records if "bin" in r})
        },
        "measured_items": measured_items,
        "parse_failures": parse_failures,
        "parse_failure_rate": parse_failures / measured_items if measured_items else None,
    }


def cmd_report(a: argparse.Namespace) -> int:
    """Metrics per model: rows from different models are never pooled into one accuracy."""
    run = Path(a.run)
    scores_path = run / "scores.json"
    records = json.loads(scores_path.read_text()) if scores_path.exists() else []
    metrics = {"models": {model: _model_metrics(rows) for model, rows in by_model(records).items()}}
    out = Path(a.out) if a.out else run
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(metrics, sort_keys=True, indent=1) + "\n")
    lines = [
        f"<li>{html_escape(model)}: measured {m['measured_items']}; accuracy "
        f"{'NOT MEASURED' if m['accuracy'] is None else format(m['accuracy'], '.3f')}; "
        f"parse failures {m['parse_failures']}</li>"
        for model, m in metrics["models"].items()
    ]
    measured = any(m["measured_items"] for m in metrics["models"].values())
    html = [
        "<!doctype html><html><head><meta charset='utf-8'><title>Groundline report</title></head><body>",
        "<h1>Groundline report</h1>",
        f"<ul>{''.join(lines)}</ul>" if measured else "<p>No measured model responses are present.</p>",
        "<h2>Metrics</h2>",
        f"<pre>{html_escape(json.dumps(metrics, sort_keys=True, indent=2))}</pre>",
        "</body></html>",
    ]
    (out / "report.html").write_text("\n".join(html))
    return 0


def cmd_inject_defects(a: argparse.Namespace) -> int:
    run = Path(a.run)
    if run.name == "items":
        run = run.parent
    items = load_items(run)
    if not items:
        raise ValueError(f"{run}: no certified items found")
    if a.n < 1:
        raise ValueError("--n must be positive")
    results = _run_geometry_defects(run, items[: a.n])
    output = run / "defect_self_test.json"
    output.write_text(json.dumps(results, sort_keys=True, indent=1) + "\n")
    for defect, summary in results["summary"].items():
        interval = summary["wilson_95"]
        confidence = f"{interval['low']:.1%}–{interval['high']:.1%}" if interval else "n/a"
        print(
            f"{defect}: {summary['detected']}/{summary['eligible']} rejected; "
            f"{summary['expected_reason_detected']}/{summary['eligible']} expected-check matches; "
            f"{summary['missed']} missed; {summary['not_applicable']} not applicable; "
            f"Wilson 95% CI {confidence}"
        )
    print(output)
    return 0


def cmd_export(a: argparse.Namespace) -> int:
    summary = export_dataset([Path(r) for r in a.runs], Path(a.out))
    print(f"{a.out}: {summary['pairs']} certified pairs, {summary['rows']} images")
    return 0


def _run_geometry_defects(run: Path, items: list[Item]) -> DefectReport:
    defect_names = ("merge", "delete", "label_overlap", "shrink", "occlude", "washout", *CONTROLS)
    details: dict[str, list[dict[str, object]]] = {name: [] for name in defect_names}
    for item in items:
        family = FAMILIES[item.family]
        scene = family.scene(item.graph, item.layout, max(item.render_px))
        for defect in defect_names:
            try:
                detected, reason, expected_reason_detected = geometry_detection(
                    scene, item.graph, item.question, item.question.evidence, defect
                )
            except DefectNotApplicable as exc:
                details[defect].append({"item_id": item.item_id, "status": "not_applicable", "detail": str(exc)})
            else:
                details[defect].append(
                    {
                        "item_id": item.item_id,
                        "status": "detected" if detected else "missed",
                        "expected_reason_detected": expected_reason_detected,
                        "reason": reason,
                    }
                )
    summary = {defect: _defect_summary(records) for defect, records in details.items()}
    return {"run": run.name, "items_tested": len(items), "summary": summary, "records": details}


def _defect_summary(records: list[dict[str, object]]) -> DefectSummary:
    eligible = [record for record in records if record["status"] != "not_applicable"]
    detected = sum(record["status"] == "detected" for record in eligible)
    expected_reason_detected = sum(record.get("expected_reason_detected") is True for record in eligible)
    interval = wilson(detected, len(eligible))
    ci: WilsonInterval | None = {"low": interval[0], "high": interval[1]} if interval else None
    skipped = [record for record in records if record["status"] == "not_applicable"]
    return {
        "eligible": len(eligible),
        "detected": detected,
        "missed": len(eligible) - detected,
        "expected_reason_detected": expected_reason_detected,
        "unexpected_rejections": detected - expected_reason_detected,
        "not_applicable": len(skipped),
        "rate": detected / len(eligible) if eligible else None,
        "wilson_95": ci,
    }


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
    v.add_argument("--scores", default=None, help="optional B0 visual scores.json path")
    v.add_argument("--baseline-scores", default=None, help="optional B1 scores.json to compare with visual results")
    m = sub.add_parser("log-manual", help="record a manual intervention")
    m.add_argument("--item", action="append", default=[])
    m.add_argument("--what", required=True)
    m.add_argument("--why", required=True)
    m.add_argument("--who", default=None)
    m.add_argument("--log", default=str(REPO / "manual_log.jsonl"))
    c = sub.add_parser("certify", help="certify generated candidates")
    c.add_argument("--in", dest="run", required=True)
    c.add_argument("--blind-models", default=str(REPO / "configs" / "models.yaml"))
    c.add_argument("--cache", default=None, help="blind-response cache dir (default: <run>/cache/blind)")
    c.add_argument("--no-blind", action="store_true", help="never run blind checks (non-boolean items untested)")
    c.add_argument("--replay", action="store_true", help="blind check from cache only; no network")
    e = sub.add_parser("eval", help="evaluate certified items")
    e.add_argument("--items", required=True)
    e.add_argument("--models", default=str(REPO / "configs" / "models.yaml"))
    e.add_argument("--cache", default="cache")
    e.add_argument("--out", default="runs/eval")
    e.add_argument("--replay", action="store_true")
    e.add_argument(
        "--baseline",
        choices=["b0", "b1", "b2"],
        default="b0",
        help="b0 image+question, b1 question only, b2 question + canonical graph JSON (no image)",
    )
    e.add_argument("--interleave", action="store_true",
                   help="query pairs round-robin over (type, bin), base+twin together, so a quota stop still "
                   "leaves every type covered")  # fmt: skip
    r = sub.add_parser("report", help="generate report.html")
    r.add_argument("--run", required=True)
    r.add_argument("--out", default=None)
    x = sub.add_parser("export", help="write certified pairs as a dataset (images/, data.jsonl, card, checksums)")
    x.add_argument("--in", dest="runs", action="append", required=True, help="run directory (repeatable)")
    x.add_argument("--out", required=True)
    d = sub.add_parser("inject-defects", help="rerender controlled geometry defects and recertify")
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
        "export": cmd_export,
    }[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
