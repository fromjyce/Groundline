"""M0 spike: evaluate models on out/items.jsonl, cache every call, write docs/findings.md.

    uv run python evaluate.py              # live calls (cache hits are free)
    uv run python evaluate.py --replay     # cache only, zero network, no key needed
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import yaml
from dotenv import load_dotenv

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
OUT = HERE / "out"
CACHE = HERE / "cache"
SYSTEM = "You are reading a process schematic. Use only what is drawn. The legend explains symbols."
FORMAT = {"bool": "yes|no", "int": "<integer>", "tag": "<TAG>", "tag_set": "<TAG>, <TAG>",
          "tag_seq": "<TAG> -> <TAG> -> ..."}
CHANCE_INSTR = {"PT", "FT", "TT", "LT"}


def load_models(path: Path) -> list[dict]:
    cfg = yaml.safe_load(path.read_text())
    d = cfg.get("defaults", {})
    out = []
    for m in cfg.get("models") or []:
        out.append({**d, **m, "params": m.get("params", d.get("params", {}))})
    if not out:
        raise SystemExit(f"no models listed in {path}; fill it in first")
    return out


def prompt_text(q: dict) -> str:
    return (f"{q['text']}\n\nEnd your reply with exactly one line: ANSWER: {FORMAT[q['answer_type']]}")


def cache_key(provider: str, model: str, prompt: dict, image: bytes, params: dict) -> str:
    blob = json.dumps(dict(provider=provider, model=model, prompt=prompt,
                           image=hashlib.sha256(image).hexdigest(), params=params), sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def call(client, m: dict, q: dict, image: bytes) -> dict:
    url = "data:image/png;base64," + base64.b64encode(image).decode()
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": url, "detail": "high"}},
                                         {"type": "text", "text": prompt_text(q)}]}]
    for attempt in range(5):
        t0 = time.monotonic()
        try:
            r = client.chat.completions.create(model=m["model"], messages=msgs, **m["params"])
            ch = r.choices[0]
            return dict(text=ch.message.content or "", finish_reason=ch.finish_reason,
                        usage=r.usage.model_dump() if r.usage else None,
                        latency_s=round(time.monotonic() - t0, 2))
        except Exception as e:  # noqa: BLE001 — spike: retry anything, surface the last error
            err = f"{type(e).__name__}: {str(e)[:300]}"
            status = getattr(e, "status_code", None)
            if status in (400, 401, 403, 404):
                break
            time.sleep(2 ** attempt)
    return dict(error=err)


ANS = re.compile(r"ANSWER\s*[:：]\s*(.+)", re.I)


def parse(text: str, q: dict) -> tuple[str | None, bool]:
    """Returns (normalised prediction, parse_fail)."""
    m = None
    for line in reversed(text.strip().splitlines()):
        m = ANS.search(line.replace("*", "").replace("`", ""))
        if m:
            break
    if not m:
        return None, True
    v = m.group(1).strip().strip(".").strip()
    t = q["answer_type"]
    if t == "bool":
        w = v.lower().split()[0] if v.split() else ""
        return w.strip(".,;"), False
    if t == "int":
        d = re.search(r"-?\d+", v)
        return (d.group(0) if d else v), False
    if t == "tag":
        return re.sub(r"\s*-\s*", "-", v.upper()).split()[0] if v else "", False
    return v, False


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def chance(q: dict) -> float:
    if q["answer_type"] == "bool":
        return 0.5
    if q["qtype"] == "Q5":
        return 0.2
    kind = q["answer"].split("-")[0]
    return 1 / sum(t.split("-")[0] == kind for t in q["tags"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=str(ROOT / "configs" / "models.yaml"))
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "docs" / "findings.md"))
    args = ap.parse_args()
    load_dotenv(ROOT / ".env")
    models = load_models(Path(args.models))
    qs = [json.loads(line) for line in (OUT / "items.jsonl").read_text().splitlines()]
    CACHE.mkdir(exist_ok=True)
    results = []
    for m in models:
        base_url = os.environ.get(m["base_url_env"], "")
        provider = urlparse(base_url).netloc or "unset"
        client = None
        if not args.replay:
            from openai import OpenAI
            key = os.environ.get(m["api_key_env"])
            if not base_url or not key:
                raise SystemExit(f"{m['base_url_env']} / {m['api_key_env']} not set in .env")
            client = OpenAI(base_url=base_url, api_key=key, timeout=180)

        def job(q, m=m, provider=provider, client=client):
            img = (OUT / q["image"]).read_bytes()
            prompt = dict(system=SYSTEM, user=prompt_text(q))
            key = cache_key(provider, m["model"], prompt, img, m["params"])
            f = CACHE / f"{key}.json"
            if f.exists():
                rec = json.loads(f.read_text())
            elif args.replay:
                rec = dict(error="CACHE_MISS")
            else:
                rec = call(client, m, q, img)
                rec.update(model=m["model"], provider=provider, qid=q["qid"], params=m["params"])
                if "error" not in rec:
                    f.write_text(json.dumps(rec, indent=1, sort_keys=True))
            return q, rec

        with ThreadPoolExecutor(args.workers) as ex:
            for q, rec in ex.map(job, qs):
                if "error" in rec:
                    results.append(dict(model=m["name"], q=q, status="ERROR", error=rec["error"]))
                    continue
                pred, pf = parse(rec["text"], q)
                ok = (not pf) and pred == q["answer"] and (q["answer_type"] != "tag" or pred in q["tags"])
                results.append(dict(model=m["name"], q=q, status="PARSE_FAIL" if pf else "OK",
                                    pred=pred, correct=ok))
        n_err = sum(r["model"] == m["name"] and r["status"] == "ERROR" for r in results)
        print(f"{m['name']}: {len(qs)} questions, {n_err} errors")
    rows_path = HERE / "results.jsonl"
    with open(rows_path, "w") as f:
        for r in results:
            f.write(json.dumps(dict(model=r["model"], qid=r["q"]["qid"], level=r["q"]["level"],
                                    qtype=r["q"]["qtype"], answer=r["q"]["answer"], pred=r.get("pred"),
                                    status=r["status"], correct=r.get("correct"),
                                    error=r.get("error")), sort_keys=True) + "\n")
    Path(args.out).write_text(report(results, [m["name"] for m in models], args.replay))
    print("wrote", args.out)


def _cell(rs: list[dict]) -> str:
    rs = [r for r in rs if r["status"] != "ERROR"]
    n, k = len(rs), sum(bool(r.get("correct")) for r in rs)
    if n == 0:
        return "NOT MEASURED"
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {k/n:.0%} [{lo:.0%}, {hi:.0%}]"


def report(results: list[dict], names: list[str], replay: bool) -> str:
    by = defaultdict(list)
    for r in results:
        by[(r["model"], r["q"]["level"])].append(r)
        by[(r["model"], r["q"]["level"], r["q"]["qtype"])].append(r)
    levels = sorted({r["q"]["level"] for r in results})
    qtypes = sorted({r["q"]["qtype"] for r in results})
    L = ["# Findings", "", "## M0 headroom spike (SPEC §11)", "",
         "Reproduce: `cd spikes/m0_headroom && uv run python generate.py --seed 1 --per-level 8 && "
         "uv run python evaluate.py --replay`", "",
         "Accuracy = exact match on the parsed `ANSWER:` line; parse failures and API errors are counted "
         "as wrong and as excluded respectively (counts below). Brackets: Wilson 95% interval. "
         "Each level: 8 sheets × 4 questions (Q1, Q3, Q4, Q5) = 32 questions. Items are uncertified "
         "spike items (no sufficiency/necessity checks yet).", "",
         "### Accuracy by model × level", "",
         "| model | " + " | ".join(f"L{lv}" for lv in levels) + " |",
         "|---|" + "---|" * len(levels)]
    for nm in names:
        L.append(f"| {nm} | " + " | ".join(_cell(by[(nm, lv)]) for lv in levels) + " |")
    L += ["", "### Accuracy by model × level × qtype", "",
          "| model | level | " + " | ".join(qtypes) + " |", "|---|---|" + "---|" * len(qtypes)]
    for nm in names:
        for lv in levels:
            L.append(f"| {nm} | L{lv} | " + " | ".join(_cell(by[(nm, lv, qt)]) for qt in qtypes) + " |")
    qs = {r["q"]["qid"]: r["q"] for r in results}
    L += ["", "### Chance baseline (B0, mean exact chance per item)", "",
          "| level | " + " | ".join(qtypes) + " |", "|---|" + "---|" * len(qtypes)]
    for lv in levels:
        cells = []
        for qt in qtypes:
            cs = [chance(q) for q in qs.values() if q["level"] == lv and q["qtype"] == qt]
            cells.append(f"{sum(cs)/len(cs):.0%}")
        L.append(f"| L{lv} | " + " | ".join(cells) + " |")
    L += ["", "### Parse failures and errors", "", "| model | PARSE_FAIL | ERROR |", "|---|---|---|"]
    for nm in names:
        rs = [r for r in results if r["model"] == nm]
        L.append(f"| {nm} | {sum(r['status']=='PARSE_FAIL' for r in rs)} | {sum(r['status']=='ERROR' for r in rs)} |")
    L += ["", "### Go / no-go", "", decision(by, names, levels[-1])]
    if replay:
        L += ["", "_Generated from cache (`--replay`)._"]
    return "\n".join(L) + "\n"


def decision(by, names, top) -> str:
    accs = {}
    for nm in names:
        rs = [r for r in by[(nm, top)] if r["status"] != "ERROR"]
        if rs:
            accs[nm] = sum(bool(r.get("correct")) for r in rs) / len(rs)
    if not accs:
        return "NOT MEASURED"
    s = ", ".join(f"{k} {v:.0%}" for k, v in accs.items())
    if any(v < 0.8 for v in accs.values()):
        return f"**GO.** At L{top}: {s}. Rule: GO if any frontier model < 80% at the hardest level."
    if all(v >= 0.9 for v in accs.values()):
        return (f"**NO-GO (as is).** At L{top}: {s}. All ≥ 90% ⇒ raise density, shrink gaps/labels, add "
                "distractors, rerun once; still ≥ 90% ⇒ escalate (switch family) before 22 Nov.")
    return (f"**NOT GO by the rule (no model < 80%), but not the ≥ 90% escalation case either.** At L{top}: "
            f"{s}. Treat as weak headroom: raise difficulty and rerun once.")


if __name__ == "__main__":
    main()
