"""Application service layer for the hosted demo (app/streamlit_app.py).

Wraps the CLI pipeline — generate → certify → (optional) evaluate — as pure-ish functions that work
in a private temporary run directory and return everything the UI shows. No Streamlit imports here,
so this module is typed (mypy --strict) and unit-tested like the rest of the engine.

Security notes for the public deployment:
- Live model calls go only to an allowlisted set of HTTPS endpoints (`PROVIDERS`); a caller cannot make
  the server request an arbitrary URL.
- A caller-supplied API key is passed straight to the provider client and never logged, cached or
  written to disk. Responses from bring-your-own-key calls are not written to the shared cache.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from groundline import GENERATOR_VERSION
from groundline.adapters.openai_compat import call_openai_compat
from groundline.analysis.report import Pair
from groundline.certify.certificate import BlindSource, certify_candidate
from groundline.core.schemas import Candidate, Item, QType
from groundline.eval.parse import parse_answer
from groundline.eval.prompts import visual_prompt
from groundline.eval.score import exact_match
from groundline.families.pid.family import FAMILIES
from groundline.generate import Generated, Rejected, Spec, generate_one
from groundline.io.config import REPO, load_bins, load_yaml
from groundline.io.store import load_items, write_generated
from groundline.render.idbuffer import decode, false_colour

MAX_SEED = 10_000_000


@dataclass(frozen=True)
class QTypeInfo:
    label: str
    relation: str  # what visual reasoning skill the question exercises
    twin: str  # the single edit that makes the minimal-pair twin
    blind: bool  # needs the text-only blind check (non-boolean answers)


QTYPES: dict[QType, QTypeInfo] = {
    "Q1_REACH": QTypeInfo("Q1 · Reachability", "Can flow get from A to B, given every valve's open/closed state?",
                          "toggle one decisive valve (open ↔ closed)", False),
    "Q2_ISOLATE": QTypeInfo("Q2 · Isolation set", "Which valves must close to cut all flow into a unit? (min cut)",
                            "swap one cut valve for a check valve (NRV), so the cut changes", True),
    "Q3_UPSTREAM_INSTR": QTypeInfo("Q3 · First upstream instrument", "Trace against the flow to the first instrument",
                                   "retype the nearest instrument (e.g. PT → TT)", True),
    "Q4_CONNECTED_AT": QTypeInfo("Q4 · Junction vs crossing", "Do two lines join at a dot, or just cross with a jump?",
                                 "replace the crossing jump with a junction dot", False),
    "Q5_COUNT_INLETS": QTypeInfo("Q5 · Inlet count", "Count process lines entering a vessel (signal lines excluded)",
                                 "remove one isolated feed line", True),
    "Q6_PATH": QTypeInfo("Q6 · Ordered path", "List every tagged item on the unique flow path from A to B",
                         "renumber one valve on the path", True),
    "Q7_ACTUATES": QTypeInfo("Q7 · Control loop", "Which valve does a controller drive (dashed signal line)?",
                             "re-point the signal line to another control valve", True),
    "Q8_CONVENTION": QTypeInfo("Q8 · Drawing convention", "Same path question on a right-to-left (mirrored) drawing",
                               "pair = mirrored and standard drawing of one graph; answer unchanged", True),
}  # fmt: skip


@dataclass(frozen=True)
class Provider:
    label: str
    base_url: str
    default_model: str


PROVIDERS: dict[str, Provider] = {
    "groq": Provider("Groq", "https://api.groq.com/openai/v1", "qwen/qwen3.8-27b"),
    "openrouter": Provider("OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    "openai": Provider("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    "google": Provider("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash"),
}


# Key prefix -> provider, most specific first. Detection is local; the key is only ever sent to the match.
KEY_PREFIXES: tuple[tuple[str, str], ...] = (("sk-or-", "openrouter"), ("gsk_", "groq"), ("AIza", "google"),
                                             ("sk-", "openai"))  # fmt: skip
_NOT_VISION = ("audio", "realtime", "transcribe", "tts", "embedding", "search", "moderation", "whisper", "guard",
               "dall-e", "gpt-image", "orpheus")  # fmt: skip


def detect_provider(api_key: str) -> str | None:
    key = api_key.strip()
    return next((provider for prefix, provider in KEY_PREFIXES if key.startswith(prefix)), None)


def _looks_vision(provider: str, model_id: str, extra: dict[str, Any]) -> bool:
    mid = model_id.lower()
    if any(word in mid for word in _NOT_VISION):
        return False
    if provider == "openrouter":
        return "image" in (extra.get("architecture") or {}).get("input_modalities", [])
    if provider == "google":
        return "gemini" in mid
    if provider == "openai":
        return mid.startswith(("gpt-4o", "gpt-4.1", "gpt-5", "o3", "o4"))
    return mid == PROVIDERS["groq"].default_model or "llama-4" in mid or "vision" in mid


def vision_models(provider: str, api_key: str) -> list[str]:
    """Image-capable models this key can use, from the allowlisted provider's /models list (default first).
    One request, no retries; the key is not stored."""
    if provider not in PROVIDERS:
        raise ValueError(f"provider {provider!r} is not allowlisted")
    from openai import OpenAI

    client = OpenAI(base_url=PROVIDERS[provider].base_url, api_key=api_key.strip(), timeout=15.0, max_retries=0)
    found = {
        m.id.removeprefix("models/")
        for m in client.models.list()
        if _looks_vision(provider, m.id.removeprefix("models/"), dict(m.model_extra or {}))
    }
    default = PROVIDERS[provider].default_model
    return sorted(found, key=lambda mid: (mid != default, mid))


@dataclass
class PipelineRun:
    """Everything one generate+certify pass produced, for display."""

    spec: Spec
    seconds_generate: float = 0.0
    seconds_certify: float = 0.0
    candidate: Candidate | None = None
    generation_reject: Rejected | None = None
    base: Item | None = None
    twin: Item | None = None
    rejection: dict[str, Any] | None = None
    images: dict[str, bytes] = field(default_factory=dict)

    @property
    def certified(self) -> bool:
        return self.base is not None and self.twin is not None


def make_spec(qtype: QType, bin_id: int, seed: int, index: int = 0, styled: bool = False) -> Spec:
    if qtype not in QTYPES:
        raise ValueError(f"unsupported question type {qtype}")
    bins = load_bins()
    if bin_id not in bins:
        raise ValueError(f"unknown difficulty bin {bin_id}")
    if not 0 <= seed <= MAX_SEED or not 0 <= index < 1000:
        raise ValueError("seed or index out of range")
    long_side = int(load_yaml(REPO / "configs" / "render.yaml")["long_side_px"])
    return Spec("pid", qtype, bin_id, index, seed, bins[bin_id], long_side, styled)


BLIND_CACHE = REPO / "data" / "cache" / "blind"


def replay_blind() -> BlindSource | None:
    """Blind (necessity) check served from the committed cache only: no network, no server key spent.
    Questions whose text-only samples were collected offline can certify live; others stay
    NECESSITY_UNTESTED, exactly as in the benchmark."""
    from groundline.cli import blind_source  # local import: cli is the composition root

    return blind_source(load_yaml(REPO / "configs" / "models.yaml"), BLIND_CACHE, replay=True)


def spec_for(item: Item, seed: int) -> Spec:
    """The Spec that regenerates a showcase item: run seed + the per-cell index in its id (+ its style)."""
    index = int(item.item_id.rsplit("-", 1)[1])
    return make_spec(item.question.qtype, item.bin, seed, index, styled=item.layout.style is not None)


def run_pipeline(spec: Spec, blind: BlindSource | None = None) -> PipelineRun:
    """Generate one candidate and certify it in a throwaway run directory."""
    out = PipelineRun(spec=spec)
    started = time.perf_counter()
    result = generate_one(FAMILIES[spec.family], spec)
    out.seconds_generate = time.perf_counter() - started
    if isinstance(result, Rejected):
        out.generation_reject = result
        return out
    out.candidate = result.candidate
    out.images["base"] = result.png
    out.images["base_idbuf"] = false_colour(decode(result.idbuf))
    with tempfile.TemporaryDirectory(prefix="groundline-") as tmp:
        run = Path(tmp)
        out.seconds_certify = _certify_into(run, result, out, blind)
    return out


def _certify_into(run: Path, result: Generated, out: PipelineRun, blind: BlindSource | None) -> float:
    write_generated(run, result)
    started = time.perf_counter()
    item = certify_candidate(result.candidate, run, blind)
    elapsed = time.perf_counter() - started
    if item is None:
        reject = run / "rejects" / f"{result.candidate.item_id}.json"
        out.rejection = json.loads(reject.read_text()) if reject.exists() else {"code": "UNKNOWN"}
        return elapsed
    stored = {i.item_id: i for i in load_items(run)}
    out.base = stored[item.item_id]
    out.twin = next(i for i in stored.values() if i.twin_of == item.item_id)
    out.images["twin"] = (run / out.twin.image_path).read_bytes()
    out.images["twin_idbuf"] = false_colour(decode((run / out.twin.idbuf_path).read_bytes()))
    out.images["diff"] = diff_overlay(out.images["base"], out.images["twin"])
    return elapsed


def diff_overlay(base_png: bytes, twin_png: bytes, threshold: int = 40) -> bytes:
    """Base image with every pixel that differs in the twin painted red (the minimal-pair edit)."""
    base = np.asarray(Image.open(io.BytesIO(base_png)).convert("L"), dtype=np.int16)
    twin = np.asarray(Image.open(io.BytesIO(twin_png)).convert("L"), dtype=np.int16)
    if base.shape != twin.shape:
        raise ValueError("base and twin images differ in size; not a minimal pair")
    changed = np.abs(base - twin) > threshold
    rgb = np.stack([base, base, base], axis=-1).clip(0, 255).astype(np.uint8)
    rgb = (rgb * 0.45 + 140).astype(np.uint8)  # fade the unchanged drawing
    if changed.any():
        ys, xs = np.nonzero(changed)
        pad = 18
        y0, y1 = max(0, ys.min() - pad), min(rgb.shape[0] - 1, ys.max() + pad)
        x0, x1 = max(0, xs.min() - pad), min(rgb.shape[1] - 1, xs.max() + pad)
        for y in (y0, y0 + 1, y1 - 1, y1):
            rgb[y, x0 : x1 + 1] = (220, 30, 30)
        for x in (x0, x0 + 1, x1 - 1, x1):
            rgb[y0 : y1 + 1, x] = (220, 30, 30)
        rgb[changed] = (220, 30, 30)
    buf = io.BytesIO()
    Image.fromarray(rgb, "RGB").save(buf, format="PNG")
    return buf.getvalue()


def changed_pixels(base_png: bytes, twin_png: bytes, threshold: int = 40) -> int:
    base = np.asarray(Image.open(io.BytesIO(base_png)).convert("L"), dtype=np.int16)
    twin = np.asarray(Image.open(io.BytesIO(twin_png)).convert("L"), dtype=np.int16)
    return int(np.count_nonzero(np.abs(base - twin) > threshold))


@dataclass(frozen=True)
class EvalResult:
    item_id: str
    expected: object
    parsed: object
    correct: bool
    parse_failed: bool
    response: str
    latency_ms: int


def evaluate_item(item: Item, png: bytes, provider: str, model: str, api_key: str) -> EvalResult:
    """Ask one allowlisted provider about one certified item, at the exact certified pixel size."""
    if provider not in PROVIDERS:
        raise ValueError(f"provider {provider!r} is not allowlisted")
    if not api_key.strip() or not model.strip() or len(model) > 200:
        raise ValueError("an API key and a model id are required")
    params: dict[str, object] = {"temperature": 0.1, "max_tokens": 1024}
    response = call_openai_compat(  # one attempt: an interactive request never sits in a retry loop
        PROVIDERS[provider].base_url, api_key.strip(), model.strip(), visual_prompt(item.question), png, params,
        attempts=1,
    )  # fmt: skip
    parsed = parse_answer(response.text, item)
    return EvalResult(
        item_id=item.item_id,
        expected=item.question.answer,
        parsed=parsed,
        correct=exact_match(item, response.text),
        parse_failed=parsed is None,
        response=response.text[:2000],
        latency_ms=response.latency_ms,
    )


# ---------- precomputed showcase (built into the image; see scripts/build_showcase.py) ----------
# The shipped slim export wins; a fresh local build (runs/showcase) is used when no export exists.
SHOWCASE = (
    Path(os.environ["GROUNDLINE_SHOWCASE"])
    if os.environ.get("GROUNDLINE_SHOWCASE")
    else next(
        (p for p in (REPO / "data" / "showcase", REPO / "runs" / "showcase") if (p / "summary.json").exists()),
        REPO / "data" / "showcase",
    )
)
BASELINE_LABELS = {
    "b0": "B0 · image + question",
    "b1": "B1 · question only (no image)",
    "b2": "B2 · question + graph JSON (no image)",
}


@dataclass(frozen=True)
class RunInfo:
    dir: str
    label: str
    grid: str
    seed: int
    seconds: dict[str, float] = field(default_factory=dict)  # wall time per build stage, when recorded


@dataclass
class Showcase:
    available: bool
    generator_version: str = GENERATOR_VERSION
    runs: list[RunInfo] = field(default_factory=list)
    # (run dir, qtype, bin) -> count
    candidates: Counter[tuple[str, str, int]] = field(default_factory=Counter)
    certified: Counter[tuple[str, str, int]] = field(default_factory=Counter)
    generation_rejects: Counter[str] = field(default_factory=Counter)
    reject_reasons: Counter[tuple[str, str, str]] = field(default_factory=Counter)  # (run, qtype, code)
    defects: dict[str, Any] = field(default_factory=dict)
    scores: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # baseline -> rows
    pairs: list[Pair] = field(default_factory=list)
    roots: dict[str, Path] = field(default_factory=dict)

    def pairs_in(self, run: str | None = None, qtype: str | None = None) -> list[Pair]:
        return [
            p for p in self.pairs if (run is None or p.run == run) and (qtype is None or p.base.question.qtype == qtype)
        ]

    def image(self, item: Item, run: str) -> bytes:
        """The PNG of `item` in `run`. Item ids repeat across runs, so the run is always required."""
        return (self.roots[run] / item.image_path).read_bytes()


def load_showcase(root: Path = SHOWCASE) -> Showcase:
    """Summarise the prebuilt showcase: yield by run/type/bin, reject reasons, defects, replayed scores."""
    if not (root / "summary.json").exists():
        return Showcase(available=False)
    summary = json.loads((root / "summary.json").read_text())
    show = Showcase(available=True, generator_version=str(summary.get("generator_version", GENERATOR_VERSION)))
    for meta in summary.get("runs", []):
        info = RunInfo(
            str(meta["dir"]),
            str(meta.get("label", meta["dir"])),
            str(meta["grid"]),
            int(meta["seed"]),
            {str(k): float(v) for k, v in meta.get("seconds", {}).items()},
        )
        run = root / info.dir
        if not run.is_dir():
            continue
        show.runs.append(info)
        show.roots[info.dir] = run
        qtype_of: dict[str, str] = {}
        for cand in run.glob("candidates/*/candidate.json"):
            c = json.loads(cand.read_text())
            qtype_of[str(c["item_id"])] = str(c["question"]["qtype"])
            show.candidates[(info.dir, str(c["question"]["qtype"]), int(c["bin"]))] += 1
        for reject in run.glob("rejects/*.json"):
            r = json.loads(reject.read_text())
            if r.get("stage") == "generate":
                show.generation_rejects[str(r["code"])] += 1
            else:
                show.reject_reasons[(info.dir, qtype_of.get(str(r["item_id"]), "?"), str(r["code"]))] += 1
        items = load_items(run)
        by_id = {i.item_id: i for i in items}
        for item in items:
            if item.twin_of is not None and item.twin_of in by_id:
                base = by_id[item.twin_of]
                show.certified[(info.dir, base.question.qtype, base.bin)] += 1
                show.pairs.append(Pair(info.dir, base, item))
        defects = run / "defect_self_test.json"
        if defects.exists():
            _merge_defects(show.defects, json.loads(defects.read_text())["summary"])
        for baseline in BASELINE_LABELS:
            scores = run / f"eval_{baseline}" / "scores.json"
            if scores.exists():
                # item ids repeat across runs: tag each row so it only matches pairs from its own run
                rows = [r | {"run": info.dir} for r in json.loads(scores.read_text())]
                show.scores.setdefault(baseline, []).extend(rows)
    return show


# Rejections in plain language: what a generator without the certificate would have shipped.
AUDIT: dict[str, tuple[str, ...]] = {
    "Answer not unique": ("NONUNIQUE",),
    "Drawing disagrees with the label": ("ROUNDTRIP_MISMATCH",),
    "Evidence not visible at the model's resolution": (
        "SEP_FAIL", "OCCLUDED", "TINY_ELEMENT", "LABEL_COLLISION", "LOW_CONTRAST",
    ),
    "Answerable without the image": ("BLIND_LEAK",),
}  # fmt: skip
NO_TWIN = ("TWIN_NOFLIP", "ROUTE_FAIL")  # a sound task the factory could not pair: not a label flaw


@dataclass(frozen=True)
class LabelAudit:
    candidates: int  # rendered candidates, each with a solver label
    certified: int  # certified pairs (a pair counts once: its base candidate)
    flawed: dict[str, int]  # AUDIT category -> rejected candidates
    untested: int  # NECESSITY_UNTESTED: not a flaw, the blind check has not run yet
    no_twin: int  # TWIN_NOFLIP / ROUTE_FAIL: no clean one-edit twin, not a label flaw
    other: int  # any code outside AUDIT

    @property
    def flawed_total(self) -> int:
        return sum(self.flawed.values())


def label_audit(show: Showcase, run: str | None = None) -> LabelAudit:
    def keep(r: str) -> bool:
        return run is None or r == run

    code_to_cat = {code: cat for cat, codes in AUDIT.items() for code in codes}
    flawed = dict.fromkeys(AUDIT, 0)
    untested = no_twin = other = 0
    for (r, _, code), n in show.reject_reasons.items():
        if not keep(r):
            continue
        if code == "NECESSITY_UNTESTED":
            untested += n
        elif code in NO_TWIN:
            no_twin += n
        elif code in code_to_cat:
            flawed[code_to_cat[code]] += n
        else:
            other += n
    return LabelAudit(
        candidates=sum(n for (r, _, _), n in show.candidates.items() if keep(r)),
        certified=sum(n for (r, _, _), n in show.certified.items() if keep(r)),
        flawed=flawed,
        untested=untested,
        no_twin=no_twin,
        other=other,
    )


def _merge_defects(total: dict[str, Any], summary: dict[str, Any]) -> None:
    for name, row in summary.items():
        agg = total.setdefault(name, {"eligible": 0, "detected": 0, "expected_reason_detected": 0, "not_applicable": 0})
        for key in agg:
            agg[key] += int(row.get(key, 0))
