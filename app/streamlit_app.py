"""Groundline — hosted demo. Thin UI over groundline.service / groundline.analysis (typed and tested there).

Local:  uv run --extra app streamlit run app/streamlit_app.py      (binds 127.0.0.1, see .streamlit/config.toml)
"""

from __future__ import annotations

import base64
import csv
import html
import io
import random
import sys
import time
from pathlib import Path
from typing import Any

import altair as alt
import streamlit as st

# Hosted from a plain checkout (Streamlit Community Cloud) the package is not installed: use ../src.
_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from groundline import GENERATOR_VERSION
from groundline.analysis.metrics import wilson
from groundline.analysis.report import Pair, by_model, discordance, grouped_pair_stats, pair_stats
from groundline.core.schemas import CheckResult, Item, QType
from groundline.eval.parse import parse_answer
from groundline.eval.score import exact_match
from groundline.io.export import card, dataset_rows, dataset_zip, llava_row, summarize
from groundline.service import (
    BASELINE_LABELS,
    PROVIDERS,
    QTYPES,
    PipelineRun,
    Showcase,
    changed_pixels,
    detect_provider,
    diff_overlay,
    evaluate_item,
    label_audit,
    load_showcase,
    make_spec,
    replay_blind,
    run_pipeline,
    spec_for,
    vision_models,
)

ASSETS = Path(__file__).resolve().parent / "assets"
REPO_URL = "https://github.com/fromjyce/Groundline"
LOGO, FAVICON = ASSETS / "logo.png", ASSETS / "favicon.png"
st.set_page_config(page_title="Groundline · certified visual reasoning tasks", page_icon=str(FAVICON), layout="wide")

# Brand (from the logo) + neutrals. Chart series: validated all-pairs palette (dataviz validator, light mode).
NAVY, BLUE = "#122a42", "#29629d"
SERIES = ["#29629d", "#c4772f", "#1a9a80"]
INK, MUTED, LINE, SURFACE = "#1b2533", "#5f6b7a", "#e3e7ed", "#f5f7fa"
GOOD, BAD = "#2f6f4f", "#a3372f"  # status ink, always paired with an icon and a word
EVAL_COOLDOWN_S = 8
CHECKS = {
    "unique": ("Unique", "A graph solver re-derives the answer; set/sequence answers must have exactly one solution."),
    "sufficient": (
        "Visible",
        "Every evidence element is visible at the exact pixel size sent to the model (size, occlusion, "
        "separation, label legibility and, for styled sheets, ink contrast after blur and noise), and a graph "
        "rebuilt from the ID-buffer pixels alone gives the same answer.",
    ),
    "sensitive": ("Sensitive", "A one-edit twin flips the answer (or, for Q8, re-draws it) and is itself certified."),
    "necessary": (
        "Needs the image",
        "Text alone cannot answer it: two model families, 3 blind samples each, "
        "must not reach 2/3 correct. Booleans: the twin has the same text and the opposite answer.",
    ),
}

# Inline icons (Lucide-style strokes, 16 px) for custom HTML; Streamlit widgets use :material/...: icons.
_SVG = '<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' \
       'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{p}</svg>'  # fmt: skip
ICONS = {
    "pass": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5"/>',
    "fail": '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/>',
    "skip": '<circle cx="12" cy="12" r="9" stroke-dasharray="3 3"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "alert": '<path d="M12 3 2.5 20h19L12 3z"/><path d="M12 10v4M12 17h.01"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5 9-5z"/><path d="m3 13 9 5 9-5"/>',
    "external": '<path d="M7 17 17 7"/><path d="M8 7h9v9"/>',
    "shield": '<path d="M12 3 4 6v6c0 4.5 3.4 8 8 9 4.6-1 8-4.5 8-9V6l-8-3z"/><path d="m9 12 2 2 4-4"/>',
}


def icon(name: str, size: int = 16) -> str:
    return _SVG.format(s=size, p=ICONS[name])


def _data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


st.markdown(
    f"""
<style>
.block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1180px; }}
h1, h2, h3, h4 {{ color: {INK}; letter-spacing: -0.012em; }}
[data-testid="stCaptionContainer"], .gl-muted {{ color: {MUTED}; }}
hr {{ margin: 1.6rem 0; border-color: {LINE}; }}

.gl-header {{ display: flex; align-items: center; gap: 18px; padding: 4px 0 18px 0; border-bottom: 1px solid {LINE}; }}
.gl-header img {{ width: 58px; height: 58px; }}
.gl-header .name {{ font-size: 1.9rem; font-weight: 680; color: {NAVY}; line-height: 1.05; letter-spacing: -0.02em; }}
.gl-header .tagline {{ font-size: 1.02rem; color: {INK}; margin-top: 4px; }}
.gl-header .meta {{ margin-left: auto; text-align: right; font-size: .8rem; color: {MUTED}; line-height: 1.5; }}

.gl-stats {{ display: grid; grid-template-columns: repeat(4, 1fr); margin: 18px 0 8px 0; }}
.gl-stat {{ padding: 2px 20px; border-left: 1px solid {LINE}; }}
.gl-stat:first-child {{ border-left: none; padding-left: 0; }}
.gl-stat .v {{ font-size: 1.65rem; font-weight: 650; color: {NAVY}; line-height: 1.15;
              font-variant-numeric: tabular-nums; }}
.gl-stat .l {{ font-size: .82rem; color: {MUTED}; margin-top: 2px; }}

.gl-eyebrow {{ font-size: .72rem; font-weight: 650; letter-spacing: .08em; text-transform: uppercase; color: {BLUE};
              margin: 26px 0 2px 0; }}
.gl-h {{ font-size: 1.22rem; font-weight: 640; color: {INK}; margin: 0 0 10px 0; }}
.gl-lead {{ color: {MUTED}; font-size: .95rem; max-width: 760px; margin: -4px 0 14px 0; }}

.gl-steps {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 0; margin: 6px 0 4px 0; }}
.gl-step {{ position: relative; padding: 0 12px 0 0; }}
.gl-step .n {{ width: 24px; height: 24px; border-radius: 50%; border: 1.5px solid #b9c4d2; color: {MUTED};
              font-size: .75rem; font-weight: 600; display: flex; align-items: center; justify-content: center;
              background: #fff; position: relative; z-index: 1; }}
.gl-step::before {{ content: ""; position: absolute; top: 12px; left: 24px; right: 0; height: 1.5px;
                   background: {LINE}; }}
.gl-step:last-child::before {{ display: none; }}
.gl-step b {{ display: block; font-size: .86rem; color: {INK}; margin-top: 8px; font-weight: 620; }}
.gl-step span {{ display: block; font-size: .78rem; color: {MUTED}; line-height: 1.35; margin-top: 2px; }}
.gl-step.key .n {{ border-color: {NAVY}; background: {NAVY}; color: #fff; }}

.gl-cols {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px; margin: 4px 0; }}
.gl-col .t {{ display: flex; align-items: center; gap: 8px; font-weight: 630; color: {INK}; font-size: .95rem;
             margin-bottom: 4px; }}
.gl-col .t svg {{ color: {BLUE}; }}
.gl-col p {{ font-size: .9rem; color: #3a4554; line-height: 1.5; margin: 0; }}

.gl-q {{ border-left: 3px solid {NAVY}; background: {SURFACE}; padding: 12px 16px; border-radius: 0 6px 6px 0;
         font-size: 1.02rem; color: {INK}; margin: 6px 0 14px 0; }}
.gl-q small {{ display: block; color: {MUTED}; font-size: .76rem; letter-spacing: .04em; text-transform: uppercase;
              margin-bottom: 3px; }}

.gl-checks {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 12px 0; }}
.gl-check {{ display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border: 1px solid {LINE};
            border-radius: 6px; font-size: .82rem; color: {INK}; background: #fff; }}
.gl-check.pass svg {{ color: {GOOD}; }}
.gl-check.fail {{ border-color: #e8c9c6; }}
.gl-check.fail svg, .gl-check.fail .code {{ color: {BAD}; }}
.gl-check.skip {{ color: {MUTED}; }}
.gl-check .code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .76rem; }}

.gl-status {{ display: flex; gap: 10px; align-items: flex-start; border: 1px solid {LINE}; border-radius: 6px;
             padding: 11px 14px; margin: 4px 0 14px 0; font-size: .9rem; color: {INK}; background: #fff; }}
.gl-status svg {{ flex: none; margin-top: 2px; }}
.gl-status.pass svg {{ color: {GOOD}; }} .gl-status.fail svg {{ color: {BAD}; }}
.gl-status.info svg {{ color: {BLUE}; }} .gl-status.warn svg {{ color: #8a6420; }}
.gl-status b {{ font-weight: 630; }}

.gl-guide {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
.gl-guide div {{ border: 1px solid {LINE}; border-radius: 6px; padding: 12px 14px; font-size: .88rem; color: #3a4554; }}
.gl-guide b {{ display: block; color: {INK}; margin-bottom: 3px; }}

.gl-footer {{ display: flex; align-items: center; gap: 10px; margin-top: 40px; padding-top: 16px;
             border-top: 1px solid {LINE}; font-size: .8rem; color: {MUTED}; }}
.gl-footer img {{ width: 22px; height: 22px; }}
.gl-footer a {{ color: {MUTED}; text-decoration: underline; text-underline-offset: 2px; }}
.gl-footer a svg {{ vertical-align: -2px; margin-left: 2px; }}
.gl-footer a:hover {{ color: {BLUE}; }}
[data-testid="stImageCaption"] {{ color: {MUTED}; font-size: .8rem; }}
.gl-finding {{ margin: 14px 0 4px 0; padding: 12px 16px; border: 1px solid {LINE}; border-radius: 6px;
              font-size: .95rem; color: {INK}; line-height: 1.5; }}
.gl-finding small {{ display: block; color: {MUTED}; font-size: .72rem; font-weight: 650; letter-spacing: .08em;
                    text-transform: uppercase; margin-bottom: 2px; }}
.gl-takeaway {{ font-size: .92rem; color: {INK}; margin: -2px 0 10px 0; }}
@media (max-width: 1100px) {{
  .gl-stats, .gl-cols, .gl-guide {{ grid-template-columns: repeat(2, 1fr); row-gap: 14px; }}
  .gl-steps {{ grid-template-columns: repeat(4, 1fr); row-gap: 16px; }}
  .gl-stat:nth-child(3) {{ border-left: none; padding-left: 0; }}
}}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------- helpers
def fmt(answer: object) -> str:
    if isinstance(answer, bool):
        return "yes" if answer else "no"
    if isinstance(answer, tuple):
        return " → ".join(answer) if len(answer) > 2 else ", ".join(answer)
    return "—" if answer is None else str(answer)


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


def ci_text(ci: tuple[float, float] | None) -> str:
    return "—" if ci is None else f"{ci[0]:.0%}–{ci[1]:.0%}"


def section(eyebrow: str, title: str, lead: str = "") -> None:
    lead_html = f'<div class="gl-lead">{lead}</div>' if lead else ""
    st.markdown(f'<div class="gl-eyebrow">{eyebrow}</div><div class="gl-h">{title}</div>{lead_html}',
                unsafe_allow_html=True)  # fmt: skip


def question(text: str, label: str = "Question") -> None:
    st.markdown(f'<div class="gl-q"><small>{label}</small>{html.escape(text)}</div>', unsafe_allow_html=True)


def status(kind: str, title: str, body: str = "") -> None:
    """kind: pass | fail | info | warn. Title is bold; body is plain text (escaped)."""
    glyph = {"pass": "pass", "fail": "fail", "info": "info", "warn": "alert"}[kind]
    text = f"<b>{html.escape(title)}</b> {html.escape(body)}" if body else f"<b>{html.escape(title)}</b>"
    st.markdown(f'<div class="gl-status {kind}">{icon(glyph)}<div>{text}</div></div>', unsafe_allow_html=True)


def stat_row(tiles: list[tuple[str, str]]) -> None:
    body = "".join(f'<div class="gl-stat"><div class="v">{v}</div><div class="l">{label}</div></div>'
                   for v, label in tiles)  # fmt: skip
    st.markdown(f'<div class="gl-stats">{body}</div>', unsafe_allow_html=True)


def takeaway(text: str) -> None:
    st.markdown(f'<div class="gl-takeaway">{html.escape(text)}</div>', unsafe_allow_html=True)


def best_model(baseline: str) -> tuple[str, Any] | None:
    """The model with the most measured pairs under `baseline`, with its pair stats (None if unmeasured)."""
    stats = [(m, pair_stats(rows, SHOW.pairs)) for m, rows in by_model(SHOW.scores.get(baseline, [])).items()]
    stats = [(m, s) for m, s in stats if s.measured_pairs]
    return max(stats, key=lambda ms: ms[1].measured_pairs) if stats else None


def headline() -> str:
    vis, txt = best_model("b0"), best_model("b1")
    if vis is None:
        return "Model results: NOT MEASURED in this build (no cached vision-model answers)."
    m, s = vis
    out = (f"{m}, shown the image, answers {pct(s.item_accuracy)} of items correctly but gets both halves of a "
           f"pair right {pct(s.pair_accuracy)} of the time ({s.both_correct}/{s.measured_pairs} pairs, 95% CI "
           f"{ci_text(s.pair_ci)}).")  # fmt: skip
    if txt is not None:
        out += f" With the question alone, {txt[0]} gets {pct(txt[1].pair_accuracy)} of pairs."
    return out


def chips(checks: dict[str, Any]) -> None:
    out = []
    for name, (label, help_text) in CHECKS.items():
        c = checks.get(name)
        c = c.model_dump() if isinstance(c, CheckResult) else c
        tip = html.escape(help_text, quote=True)
        if c is None:
            out.append(f'<span class="gl-check skip" title="{tip}">{icon("skip")}{label} · not run</span>')
        elif c["passed"]:
            out.append(f'<span class="gl-check pass" title="{tip}">{icon("pass")}{label}</span>')
        else:
            code = html.escape(str(c.get("code")))
            out.append(f'<span class="gl-check fail" title="{tip}">{icon("fail")}{label} '
                       f'<span class="code">{code}</span></span>')  # fmt: skip
    st.markdown(f'<div class="gl-checks">{"".join(out)}</div>', unsafe_allow_html=True)


def check_table(checks: dict[str, Any]) -> None:
    rows = []
    for name, (label, help_text) in CHECKS.items():
        c = checks.get(name)
        c = c.model_dump() if isinstance(c, CheckResult) else c
        result = "Not run" if c is None else ("Pass" if c["passed"] else f"Fail · {c.get('code')}")
        rows.append({"check": label, "result": result, "detail": (c or {}).get("detail") or "",
                     "guarantees": help_text})  # fmt: skip
    st.dataframe(rows, hide_index=True, width="stretch")


def certificate_checks(item: Item) -> dict[str, CheckResult | None]:
    c = item.certificate
    return {"unique": c.unique, "sufficient": c.sufficient, "sensitive": c.sensitive, "necessary": c.necessary}


@st.cache_resource(show_spinner=False)
def showcase() -> Showcase:
    return load_showcase()


@st.cache_resource(show_spinner=False)
def blind() -> Any:
    return replay_blind()


@st.cache_data(max_entries=64, show_spinner=False)
def pipeline(qtype: str, bin_id: int, seed: int, index: int, styled: bool = False) -> PipelineRun:
    return run_pipeline(make_spec(qtype, bin_id, seed, index, styled), blind())  # type: ignore[arg-type]


def seed_of(show: Showcase, pair: Pair) -> int:
    return next(r.seed for r in show.runs if r.dir == pair.run)


def featured(show: Showcase, qtype: str) -> Pair | None:
    pairs = show.pairs_in("final", qtype) or show.pairs_in(None, qtype)
    return pairs[0] if pairs else None


def chart_theme(chart: alt.TopLevelMixin) -> Any:
    return (
        chart.configure(font="-apple-system, BlinkMacSystemFont, Inter, Segoe UI, sans-serif")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=MUTED,
            titleColor=MUTED,
            gridColor="#eef1f5",
            domainColor=LINE,
            tickColor=LINE,
            labelFontSize=12,
            titleFontSize=12,
            titleFontWeight=500,
        )
        .configure_legend(labelColor=INK, titleColor=MUTED, labelFontSize=12, titleFontSize=12, titleFontWeight=500)
    )


SHOW = showcase()
FINAL = SHOW.pairs_in("final")
POSITIVE = [k for k in SHOW.defects if not k.startswith("control")]
CONTROLS = [k for k in SHOW.defects if k.startswith("control")]
AUDIT = label_audit(SHOW)

# ---------------------------------------------------------------- header
st.logo(str(LOGO), size="large", icon_image=str(FAVICON))
st.markdown(
    f"""
<div class="gl-header">
  <img src="{_data_uri(LOGO)}" alt="Groundline logo"/>
  <div>
    <div class="name">Groundline</div>
    <div class="tagline">Visual-reasoning tasks whose answers are proven from the pixels, not guessed by a model.</div>
  </div>
  <div class="meta">Innodata AI Hackathon · Track 2<br/>Visual Task Factory · v{GENERATOR_VERSION}</div>
</div>
""",
    unsafe_allow_html=True,
)

if SHOW.available:
    n_cand = sum(SHOW.candidates.values())
    n_pairs = len(SHOW.pairs)
    types_cert = len({p.base.question.qtype for p in SHOW.pairs})
    det = sum(SHOW.defects[k]["detected"] for k in POSITIVE)
    elig = sum(SHOW.defects[k]["eligible"] for k in POSITIVE)
    stat_row([
        (f"{2 * n_pairs:,}", f"certified images · {n_pairs} minimal pairs from {n_cand} candidates"),
        (f"{types_cert} of {len(QTYPES)}", "question types certified end to end"),
        (pct(det / elig) if elig else "—", f"injected defects caught by the certifier ({det}/{elig})"),
        ("0", "model calls in the answer key"),
    ])  # fmt: skip
    st.markdown(f'<div class="gl-finding"><small>Measured result</small>{html.escape(headline())}</div>',
                unsafe_allow_html=True)  # fmt: skip

tabs = st.tabs([
    ":material/home: Overview", ":material/precision_manufacturing: Live factory", ":material/quiz: Challenge",
    ":material/monitoring: Results", ":material/dataset: Dataset", ":material/menu_book: Method",
])  # fmt: skip

# ---------------------------------------------------------------- overview
with tabs[0]:
    section("How it works", "From a seed to a certified minimal pair")
    steps = [
        ("Seed + config", "question type and difficulty bin"),
        ("Process graph", "pumps, vessels, valves with states, control loops"),
        ("Layout", "orthogonal A* routing; jumps vs junction dots"),
        ("Render twice", "the PNG the model sees and a per-element ID buffer"),
        ("Solver answer", "BFS, max-flow min-cut, unique paths"),
        ("Certificate", "unique · visible · sensitive · needs the image"),
        ("Evaluate", "cached model answers, offline replay"),
    ]
    flow = "".join(
        f'<div class="gl-step{" key" if t == "Certificate" else ""}"><div class="n">{i}</div><b>{t}</b>'
        f"<span>{d}</span></div>"
        for i, (t, d) in enumerate(steps, start=1)
    )
    st.markdown(f'<div class="gl-steps">{flow}</div>', unsafe_allow_html=True)

    if not SHOW.available or not SHOW.pairs:
        status("info", "Showcase not built yet.", "Run: uv run python scripts/build_showcase.py")
    else:
        section("Example", "One certified minimal pair",
                "Same question, one visual edit, opposite answer. A reader that ignores the image gives the same "
                "answer to both and cannot get the pair right.")  # fmt: skip
        options = [q for q in QTYPES if featured(SHOW, q) is not None]
        qpick = st.segmented_control(
            "Question type", options, default=options[0], format_func=lambda q: QTYPES[q].label.split(" · ")[1],
            key="ov_q", label_visibility="collapsed",
        )  # fmt: skip
        pair = featured(SHOW, qpick or options[0])
        assert pair is not None
        info = QTYPES[pair.base.question.qtype]
        question(pair.base.question.text, info.label)
        base_png, twin_png = SHOW.image(pair.base, pair.run), SHOW.image(pair.twin, pair.run)
        a, b = st.columns(2, gap="medium")
        a.image(base_png, caption=f"Base · solver answer: {fmt(pair.base.question.answer)}")
        b.image(twin_png, caption=f"Twin · solver answer: {fmt(pair.twin.question.answer)}")
        st.markdown(f'<div class="gl-muted" style="font-size:.88rem;margin:2px 0 10px 0">The one edit: {info.twin} '
                    f"· {changed_pixels(base_png, twin_png):,} pixels changed</div>",
                    unsafe_allow_html=True)  # fmt: skip
        chips(certificate_checks(pair.base))
        with st.expander("Show exactly what changed", icon=":material/difference:"):
            st.image(diff_overlay(base_png, twin_png))

    section("Why", "What problem this solves")
    st.markdown(
        f"""<div class="gl-cols">
<div class="gl-col"><div class="t">{icon("alert")}The problem</div><p>A generator's label is only as good as the
drawing. In this build, {AUDIT.flawed_total} of {AUDIT.candidates} solver-labelled candidates
({pct(AUDIT.flawed_total / AUDIT.candidates) if AUDIT.candidates else "—"}) were ambiguous, contradicted by the
drawing, unreadable at the model's resolution or guessable from the text. Without an audit, they ship.</p></div>
<div class="gl-col"><div class="t">{icon("shield")}The approach</div><p>Every task is generated with its ground
truth, then audited in pixel space: the graph is rebuilt from the rendered ID buffer and re-solved. Each task ships
with a one-edit twin whose answer flips.</p></div>
<div class="gl-col"><div class="t">{icon("target")}The impact</div><p>Certified training and evaluation data for
diagram AI with no human labelling: the QA layer of a data business, automated. Pair accuracy separates models that
read the drawing from models that guess.</p></div>
</div>""",
        unsafe_allow_html=True,
    )

    section("Guide", "Evaluate it in three minutes")
    st.markdown(
        """<div class="gl-guide">
<div><b>1 · Live factory</b>Generate a task from a seed and watch it get certified, or held back with the
reason.</div>
<div><b>2 · Challenge</b>Answer a pair yourself, or bring your own key and see whether a vision model notices the
one edit.</div>
<div><b>3 · Results</b>What was rejected and why, the certifier's self-test, and model scores with 95%
intervals.</div>
</div>""",
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------- live factory
with tabs[1]:
    section("Live factory", "Generate and certify a task from a seed",
            "Everything below is computed now, on this server: graph, layout, both renders, the solver answer and "
            "the full certificate. No model is called.")  # fmt: skip
    left, right = st.columns([1, 2.6], gap="large")
    with left:
        with st.container(border=True):
            qtype: QType = st.selectbox(
                "Question type", list(QTYPES), format_func=lambda q: QTYPES[q].label, key="live_q"
            )
            live_note = (
                "Certifies only for seeds with cached blind answers; use a benchmark example below."
                if QTYPES[qtype].blind
                else "Yes/no pair: certifies live from any seed."
            )
            st.caption(f"{QTYPES[qtype].relation}  \nTwin edit: *{QTYPES[qtype].twin}*  \n{live_note}")
            bin_id = st.select_slider(
                "Difficulty bin",
                options=[0, 1, 2, 3, 4],
                value=1,
                help="Bins scale unit count, feeds, recycles, instruments, loops and density.",
            )
            seed = int(st.number_input("Seed", min_value=0, max_value=10_000_000, value=7, step=1, key="live_seed"))
            index = int(st.number_input("Index in cell", min_value=0, max_value=999, value=0, step=1))
            styled = st.toggle(
                "Randomise drawing style",
                value=False,
                key="live_style",
                help="Seeded line weight, label size, toner/paper tone, scan blur and noise. "
                "The certificate decides whether the styled sheet is still readable.",
            )
            go = st.button(
                "Generate & certify", type="primary", width="stretch", key="live_go", icon=":material/play_arrow:"
            )
        example = featured(SHOW, qtype) if SHOW.available else None
        if example is not None:
            st.caption("Or regenerate a benchmark item from its seed (byte-identical, certified live):")
            if st.button(
                f"Load benchmark example ({example.base.item_id})", width="stretch", icon=":material/history:"
            ):
                spec = spec_for(example.base, seed_of(SHOW, example))
                st.session_state["live"] = (spec.qtype, spec.bin, spec.seed, spec.index, spec.styled)
        if go:
            st.session_state["live"] = (qtype, bin_id, seed, index, styled)
    params = st.session_state.setdefault("live", ("Q1_REACH", 1, 7, 0, False))
    with st.spinner("Sampling graph → layout → render → certify …"):
        run: PipelineRun = pipeline(*params)
    st.session_state["run"] = run
    with right:
        spec = run.spec
        st.caption(
            f"`{spec.item_id}` · seed {spec.seed} · generate {run.seconds_generate:.2f}s · "
            f"certify {run.seconds_certify:.2f}s"
        )
        if run.generation_reject is not None:
            status("fail", f"Generation rejected: {run.generation_reject.code}.",
                   f"{len(run.generation_reject.attempts)} attempts; no graph in this bin met the question's balance "
                   "rule. Try another seed or index.")  # fmt: skip
        elif run.candidate is not None:
            q = run.candidate.question
            question(q.text, QTYPES[q.qtype].label)
            if run.certified and run.base is not None and run.twin is not None:
                chips(certificate_checks(run.base))
                status("pass", "Certified pair.",
                       f"Base answer {fmt(run.base.question.answer)}, twin answer {fmt(run.twin.question.answer)}, "
                       f"{changed_pixels(run.images['base'], run.images['twin']):,} pixels apart.")  # fmt: skip
                v1, v2, v3 = st.tabs(
                    [
                        ":material/compare: Base / twin",
                        ":material/difference: What changed",
                        ":material/grid_on: ID buffer",
                    ]
                )
                with v1:
                    i1, i2 = st.columns(2)
                    i1.image(run.images["base"], caption=f"Base · {fmt(run.base.question.answer)}")
                    i2.image(run.images["twin"], caption=f"Twin · {fmt(run.twin.question.answer)}")
                with v2:
                    st.image(run.images["diff"], caption="Changed pixels in red")
                with v3:
                    st.caption(
                        "One flat colour per drawn element. The certifier rebuilds the graph from these pixels "
                        "alone and re-solves the question; the answer must match."
                    )
                    j1, j2 = st.columns(2)
                    j1.image(run.images["base_idbuf"], caption="Base ID buffer")
                    j2.image(run.images["twin_idbuf"], caption="Twin ID buffer")
                with st.expander("Certificate details", icon=":material/verified:"):
                    check_table(certificate_checks(run.base))
            else:
                rej = run.rejection or {}
                chips(rej.get("checks") or {})
                code = rej.get("code")
                if code == "NECESSITY_UNTESTED":
                    status("info", "Held back: the text-only check has not run for this seed.",
                           "The task passed the solver, visibility and twin checks. Its last check asks two model "
                           "families, without the image, to guess the answer; this demo only replays cached answers "
                           "and never spends a key, so it holds the task back rather than ship it untested. Load a "
                           "benchmark example to see one certify.")  # fmt: skip
                else:
                    status("warn", f"The factory refused this task: {code} ({rej.get('stage')}).",
                           f"{rej.get('detail') or ''} This is the certifier working: an ambiguous or visually "
                           "unsupported question never reaches the dataset. Try another seed.")  # fmt: skip
                i1, i2 = st.columns(2)
                i1.image(run.images["base"], caption=f"Candidate · solver answer {fmt(q.answer)}")
                i2.image(run.images["base_idbuf"], caption="Candidate ID buffer")
                if rej.get("checks"):
                    with st.expander("Certificate details", expanded=True, icon=":material/verified:"):
                        check_table(rej["checks"])

# ---------------------------------------------------------------- challenge: human baseline + BYOK
with tabs[2]:
    section("Challenge", "Can you, or a model, read the drawing?",
            "Each task has a twin with the same question and the opposite answer, so guessing from the text gets "
            "the pair wrong.")  # fmt: skip
    ch_you, ch_model = st.tabs([":material/person: Answer it yourself", ":material/smart_toy: Test a model"])

with ch_you:
    st.caption("Answers stay in this browser session only; nothing is stored on the server. Download them as CSV.")
    pool = SHOW.pairs if SHOW.available else []
    if not pool:
        status("info", "Showcase not built yet.")
    else:
        human: list[dict[str, Any]] = st.session_state.setdefault("human", [])
        qfilter = st.multiselect(
            "Question types",
            sorted({p.base.question.qtype for p in pool}),
            format_func=lambda q: QTYPES[q].label,
            key="hb_types",
        )
        # item ids repeat across runs: a task is identified by (run, item id)
        candidates = [(p.run, i) for p in pool for i in (p.base, p.twin) if not qfilter or i.question.qtype in qfilter]
        next_task = st.button("Next task", icon=":material/skip_next:")
        if (
            next_task
            or "hb_item" not in st.session_state
            or st.session_state["hb_item"] not in {(r_, i.item_id) for r_, i in candidates}
        ):
            hb_run, hb = random.Random(len(human) * 7919 + int(time.time())).choice(candidates)
            st.session_state["hb_item"] = (hb_run, hb.item_id)
            st.session_state.pop("hb_done", None)
        by_key = {(p.run, i.item_id): i for p in pool for i in (p.base, p.twin)}
        item_run, _ = st.session_state["hb_item"]
        item = by_key[st.session_state["hb_item"]]
        question(item.question.text, QTYPES[item.question.qtype].label)
        st.image(SHOW.image(item, item_run))
        with st.form("hb_form", clear_on_submit=False):
            if item.question.answer_type == "bool":
                guess = st.radio("Your answer", ["yes", "no"], horizontal=True, index=None)
            elif item.question.answer_type == "int":
                guess = str(st.number_input("Your answer", min_value=0, max_value=20, step=1))
            else:
                hint = (
                    "comma-separated tags in order" if item.question.answer_type == "tag_seq" else "tag(s), e.g. XV-301"
                )
                guess = st.text_input(f"Your answer ({hint})")
            submitted = st.form_submit_button("Submit", type="primary")
        if submitted and guess and not st.session_state.get("hb_done"):
            ok = exact_match(item, f"ANSWER: {guess}")
            human.append(
                {
                    "item_id": item.item_id,
                    "qtype": item.question.qtype,
                    "answer": fmt(item.question.answer),
                    "yours": guess,
                    "correct": ok,
                }
            )
            st.session_state["hb_done"] = True
            status("pass" if ok else "fail", "Correct." if ok else "Not quite.",
                   f"The solver answer is {fmt(item.question.answer)}.")  # fmt: skip
        if human:
            right_n = sum(r["correct"] for r in human)
            st.metric(
                "Your score this session",
                f"{right_n}/{len(human)}",
                f"Wilson 95% CI {ci_text(wilson(right_n, len(human)))}",
                delta_color="off",
            )
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=list(human[0]))
            writer.writeheader()
            writer.writerows(human)
            st.download_button("Download my answers (CSV)", buf.getvalue(), "groundline_human_baseline.csv", "text/csv",
                               icon=":material/download:")  # fmt: skip

# ---------------------------------------------------------------- BYOK model test
with ch_model:
    st.caption("Ask a vision model about a certified pair at the exact certified pixel size. Your key is used for "
               "these two requests only: never stored, logged or cached. Responses are not added to the "
               "benchmark.")  # fmt: skip
    sources: dict[str, tuple[Item, bytes, Item, bytes, str | None]] = {}
    live = st.session_state.get("run")
    if live is not None and live.certified:
        sources[f"Live factory: {live.base.item_id}"] = (
            live.base, live.images["base"], live.twin, live.images["twin"], None,
        )  # fmt: skip
    for p in FINAL[:40]:
        sources[f"Benchmark: {p.base.item_id} ({QTYPES[p.base.question.qtype].label})"] = (
            p.base, SHOW.image(p.base, p.run), p.twin, SHOW.image(p.twin, p.run), p.run,
        )  # fmt: skip
    if not sources:
        status("info", "Generate a certified pair in the Live factory first.")
    else:
        choice = st.selectbox("Pair to test", list(sources))
        base_item, base_png, twin_item, twin_png, src_run = sources[choice]
        question(base_item.question.text, QTYPES[base_item.question.qtype].label)
        p1, p2 = st.columns(2)
        p1.image(base_png, caption=f"Base · solver answer: {fmt(base_item.question.answer)}")
        p2.image(twin_png, caption=f"Twin · solver answer: {fmt(twin_item.question.answer)}")
        cached_rows = [
            {"model": r.get("model"), "item": "base" if r["item_id"] == base_item.item_id else "twin",
             "answer": fmt(parse_answer(str(r.get("response", "")), base_item if r["item_id"] == base_item.item_id
                                        else twin_item)),
             "correct": "yes" if r.get("correct") else "no"}
            for r in SHOW.scores.get("b0", [])
            if src_run is not None and r.get("run") == src_run and r.get("measured")
            and r["item_id"] in (base_item.item_id, twin_item.item_id)
        ]  # fmt: skip
        with st.expander("Answers already collected for this pair (no key needed)", icon=":material/history:",
                         expanded=bool(cached_rows)):  # fmt: skip
            if cached_rows:
                st.dataframe(sorted(cached_rows, key=lambda r: (str(r["model"]), r["item"])), hide_index=True,
                             width="stretch")  # fmt: skip
            else:
                st.caption("NOT MEASURED for this pair yet.")
        key = st.text_input("API key", type="password", placeholder="paste a Groq, OpenAI, OpenRouter or Gemini key")
        detected = detect_provider(key) if key else None
        c1, c2 = st.columns(2)
        names = list(PROVIDERS)
        provider = c1.selectbox("Provider", names, index=names.index(detected) if detected else 0,
                                format_func=lambda p: PROVIDERS[p].label, key=f"byok_provider_{detected}")  # fmt: skip
        if key:
            c1.caption(f"Detected from the key: {PROVIDERS[detected].label}" if detected
                       else "Could not tell the provider from this key: choose it above.")  # fmt: skip
        found = st.session_state.get("byok_models")
        options = found[1] if found and found[0] == provider and found[1] else None
        if options:
            model = c2.selectbox("Model (image-capable)", options, key=f"byok_model_{provider}")
        else:
            model = c2.text_input("Model id (image-capable)", value=PROVIDERS[provider].default_model,
                                  key=f"byok_model_text_{provider}")  # fmt: skip
        if c2.button("Find image models for this key", disabled=not key, icon=":material/search:"):
            try:
                with st.spinner("Asking the provider which models this key can use …"):
                    st.session_state["byok_models"] = (provider, vision_models(provider, key))
                st.rerun()
            except Exception as exc:  # shown without echoing request data
                status("fail", f"Could not list models: {type(exc).__name__}.", "Check the key, or type a model id.")
        wait = EVAL_COOLDOWN_S - (time.time() - float(st.session_state.get("last_eval", 0.0)))
        if st.button("Ask the model about base and twin", type="primary", disabled=not key, icon=":material/send:"):
            if wait > 0:
                status("warn", f"Please wait {wait:.0f}s between evaluations.")
            else:
                st.session_state["last_eval"] = time.time()
                results = []
                try:
                    with st.spinner("Calling the model on both images …"):
                        for item, png in ((base_item, base_png), (twin_item, twin_png)):
                            results.append(evaluate_item(item, png, provider, model, key))
                except Exception as exc:  # provider errors are shown without echoing request data
                    status("fail", f"Provider call failed: {type(exc).__name__}.", "Check the model id and key.")
                if len(results) == 2:
                    cols = st.columns(2)
                    for col, name, r in zip(cols, ("Base", "Twin"), results, strict=True):
                        verdict = "correct" if r.correct else ("unparseable" if r.parse_failed else "wrong")
                        col.metric(
                            f"{name}: expected {fmt(r.expected)}",
                            fmt(r.parsed),
                            verdict,
                            delta_color="normal" if r.correct else "inverse",
                        )
                        col.caption(f"{r.latency_ms} ms")
                        col.code(r.response[:600] or "(empty)", language=None)
                    both = all(r.correct for r in results)
                    flipped = results[0].parsed is not None and results[0].parsed != results[1].parsed
                    status("pass" if both else "fail", f"Pair {'correct' if both else 'not correct'}.",
                           "The answer changed with the image." if flipped
                           else "The model did not react to the one visual edit.")  # fmt: skip


# ---------------------------------------------------------------- results
def yield_heatmap(show: Showcase, run: str) -> Any:
    rows = []
    for q in QTYPES:
        for b in range(5):
            n = show.candidates.get((run, q, b), 0)
            k = show.certified.get((run, q, b), 0)
            if n:
                rows.append({"type": QTYPES[q].label, "bin": f"bin {b}", "yield": k / n, "label": f"{k}/{n}"})
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("bin:N", title="difficulty bin", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("type:N", title=None, sort=[QTYPES[q].label for q in QTYPES]),
        tooltip=[alt.Tooltip("type:N"), alt.Tooltip("bin:N"), alt.Tooltip("label:N", title="certified / candidates")],
    )
    rect = base.mark_rect(cornerRadius=3, stroke="white", strokeWidth=2).encode(
        color=alt.Color(
            "yield:Q",
            scale=alt.Scale(domain=[0, 1], range=["#f1f4f8", NAVY]),
            legend=alt.Legend(title="certified share", format="%"),
        )
    )
    text = base.mark_text(fontSize=12).encode(
        text="label:N", color=alt.condition("datum.yield > 0.55", alt.value("white"), alt.value(INK))
    )
    return chart_theme((rect + text).properties(height=34 * len(QTYPES) + 30))


def accuracy_dots(rows: list[dict[str, Any]], measure: str) -> Any:
    data = alt.Data(values=rows)
    base = alt.Chart(data).encode(
        y=alt.Y("type:N", title=None, sort=[QTYPES[q].label for q in QTYPES]),
        color=alt.Color("condition:N", scale=alt.Scale(range=SERIES), legend=alt.Legend(orient="top", title=None)),
        yOffset="condition:N",
    )
    rule = base.mark_rule(strokeWidth=2).encode(
        x=alt.X("lo:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%"), title=measure), x2="hi:Q"
    )
    dot = base.mark_circle(size=90, opacity=1).encode(
        x="value:Q",
        tooltip=[
            alt.Tooltip("condition:N"),
            alt.Tooltip("type:N"),
            alt.Tooltip("edit:N", title="twin edit"),
            alt.Tooltip("text:N", title=measure),
            alt.Tooltip("ci:N", title="Wilson 95% CI"),
        ],
    )
    return chart_theme((rule + dot).properties(height=48 * len({r["type"] for r in rows}) + 30))


with tabs[3]:
    if not SHOW.available:
        status("info", "Showcase not built yet.", "Run: uv run python scripts/build_showcase.py")
    else:
        runs_txt = "; ".join(f"{r.label} (`{r.grid}`, seed {r.seed})" for r in SHOW.runs)
        st.caption(
            f"Predeclared runs, generator v{SHOW.generator_version}: {runs_txt}. Rebuilt deterministically "
            "from seeds; model answers are replayed from a committed response cache."
        )
        section("1 · Yield", "Certified share by question type and difficulty")
        grids = [r for r in SHOW.runs if r.dir in ("final", "styles")]
        grid = (
            st.segmented_control(
                "Grid",
                [r.dir for r in grids],
                default=grids[0].dir if grids else None,
                format_func=lambda d: {"final": "Reference style", "styles": "Varied styles"}[d],
                key="res_grid",
            )
            or "final"
        )
        cells = [(q, b, SHOW.certified.get((grid, q, b), 0), n)
                 for (r_, q, b), n in SHOW.candidates.items() if r_ == grid and n]  # fmt: skip
        k_all, n_all = sum(c[2] for c in cells), sum(c[3] for c in cells)
        if cells:
            low = min(cells, key=lambda c: c[2] / c[3])
            takeaway(f"{k_all} of {n_all} candidates certified ({pct(k_all / n_all)}). Hardest cell: "
                     f"{QTYPES[low[0]].label}, bin {low[1]} ({low[2]}/{low[3]}).")  # fmt: skip
        st.altair_chart(yield_heatmap(SHOW, grid), width="stretch")
        st.caption(
            "Every type × every bin (reference: 4 per cell; styles: 2 per cell, each with a seeded drawing style). "
            "Low cells are the certifier refusing, not failing silently."
        )
        info_run = next((r_ for r_ in SHOW.runs if r_.dir == grid), None)
        if info_run is not None and info_run.seconds and k_all:
            sec = info_run.seconds
            gen, cert = sec.get("generate", 0.0), sec.get("certify", 0.0)
            st.caption(f"Build time for this grid on one CPU process: generate {gen:.0f} s, certify {cert:.0f} s "
                       f"({(gen + cert) / k_all:.1f} s per certified pair).")  # fmt: skip
        styled_pairs = SHOW.pairs_in("styles")
        if styled_pairs:
            styles = [p.base.layout.style for p in styled_pairs if p.base.layout.style is not None]
            blurred = sum(s.blur > 0 for s in styles)
            st.caption(
                f"Styled pairs certified: {len(styled_pairs)} — stroke ×{min(s.stroke for s in styles):.2f}–"
                f"{max(s.stroke for s in styles):.2f}, labels ×{min(s.text for s in styles):.2f}–"
                f"{max(s.text for s in styles):.2f}, ink {min(s.ink for s in styles)}–{max(s.ink for s in styles)}, "
                f"paper {min(s.paper for s in styles)}–{max(s.paper for s in styles)}, {blurred} with scan blur."
            )
        sweep = [r for r in SHOW.runs if r.dir.startswith("q1-")]
        if sweep:
            per = {
                r.label: (
                    sum(v for k, v in SHOW.certified.items() if k[0] == r.dir),
                    sum(v for k, v in SHOW.candidates.items() if k[0] == r.dir),
                )
                for r in sweep
            }
            st.caption(
                "Replication: Q1 across five predeclared seeds — "
                + ", ".join(f"seed {r.seed}: {per[r.label][0]}/{per[r.label][1]}" for r in sweep)
            )
        section("2 · Rejections", "What an unaudited generator would have shipped")
        if AUDIT.candidates:
            takeaway(f"{AUDIT.flawed_total} of {AUDIT.candidates} candidates "
                     f"({pct(AUDIT.flawed_total / AUDIT.candidates)}) had a solver label but a flawed task. "
                     f"{AUDIT.no_twin} more were sound but had no clean one-edit twin, and {AUDIT.untested} are "
                     "held back until their text-only check runs.")  # fmt: skip
        audit_bars = (
            alt.Chart(alt.Data(values=[{"reason": k, "n": v} for k, v in AUDIT.flawed.items() if v]))
            .mark_bar(color=BLUE, cornerRadiusEnd=3, height=14)
            .encode(x=alt.X("n:Q", title="candidates"), y=alt.Y("reason:N", sort="-x", title=None),
                    tooltip=["reason:N", "n:Q"])
        )  # fmt: skip
        st.altair_chart(
            chart_theme(audit_bars.properties(height=30 * sum(1 for v in AUDIT.flawed.values() if v) + 30)),
            width="stretch",
        )
        codes: dict[str, int] = {}
        for (_, _, code), v in SHOW.reject_reasons.items():
            codes[code] = codes.get(code, 0) + v
        for code, v in SHOW.generation_rejects.items():
            codes[f"{code} (generation)"] = v
        bars = (
            alt.Chart(alt.Data(values=[{"code": k, "n": v} for k, v in codes.items()]))
            .mark_bar(color=BLUE, cornerRadiusEnd=3, height=14)
            .encode(
                x=alt.X("n:Q", title="candidates"), y=alt.Y("code:N", sort="-x", title=None), tooltip=["code:N", "n:Q"]
            )
        )
        with st.expander("Raw reason codes", icon=":material/list:"):
            st.altair_chart(chart_theme(bars.properties(height=26 * len(codes) + 30)), width="stretch")
        with st.expander("Reject reasons by question type", icon=":material/table:"):
            table: dict[str, dict[str, Any]] = {}
            for (_, q, code), v in SHOW.reject_reasons.items():
                row = table.setdefault(q, {"type": QTYPES[q].label if q in QTYPES else q})
                row[code] = row.get(code, 0) + v
            st.dataframe(list(table.values()), hide_index=True, width="stretch")
        section("3 · Self-test", "Does the certifier catch broken images?")
        det = sum(SHOW.defects[k]["detected"] for k in POSITIVE)
        elig = sum(SHOW.defects[k]["eligible"] for k in POSITIVE)
        fr = sum(SHOW.defects[k]["detected"] for k in CONTROLS)
        ctrl = sum(SHOW.defects[k]["eligible"] for k in CONTROLS)
        if elig:
            takeaway(f"Caught {det} of {elig} injected defects ({pct(det / elig)}). Falsely rejected {fr} of {ctrl} "
                     "controls (unchanged or shifted drawings).")  # fmt: skip
        st.caption(
            "Certified items are re-rendered with one injected defect and re-certified. Controls re-render the "
            "item unchanged, or shift the whole drawing 2 px: they must pass, measuring false rejections."
        )
        drows = []
        for name, d in sorted(SHOW.defects.items(), key=lambda kv: kv[0].startswith("control")):
            ci = wilson(d["detected"], d["eligible"])
            control = name.startswith("control")
            drows.append(
                {
                    "injected": name.replace("_", " "),
                    "kind": "control (must pass)" if control else "defect",
                    "rejected": f"{d['detected']}/{d['eligible']}",
                    "rate": pct(d["detected"] / d["eligible"]) if d["eligible"] else "—",
                    "Wilson 95% CI": ci_text(ci),
                    "not applicable": d["not_applicable"],
                }
            )
        with st.expander("Self-test by defect", icon=":material/table:"):
            st.dataframe(drows, hide_index=True, width="stretch")
        section("4 · Models", "Do models use the image?")
        takeaway(headline())
        st.caption(
            "Same certified pairs, three conditions. **Pair accuracy** needs both base and twin right; a reader "
            "that ignores the image scores ≈0 on boolean pairs by construction. Bars are Wilson 95% intervals. "
            "Unmeasured items are excluded, never imputed."
        )
        summary_rows, dot_rows = [], []
        for baseline, label in BASELINE_LABELS.items():
            for model, rows in by_model(SHOW.scores.get(baseline, [])).items():
                ps = pair_stats(rows, SHOW.pairs)
                summary_rows.append(
                    {
                        "condition": label,
                        "model": model,
                        "items": f"{ps.correct_items}/{ps.measured_items}",
                        "item accuracy": pct(ps.item_accuracy),
                        "item 95% CI": ci_text(ps.item_ci),
                        "pairs both right": f"{ps.both_correct}/{ps.measured_pairs}",
                        "pair accuracy": pct(ps.pair_accuracy),
                        "pair 95% CI": ci_text(ps.pair_ci),
                        "answer flipped with the edit": f"{ps.flipped}/{ps.measured_pairs}",
                    }
                )
                for q, s in grouped_pair_stats(rows, SHOW.pairs, lambda p: p.base.question.qtype).items():
                    if s.measured_pairs and s.pair_ci is not None:
                        dot_rows.append(
                            {
                                "type": QTYPES[q].label,
                                "edit": QTYPES[q].twin,
                                "condition": f"{label} · {model}",  # type: ignore[index]
                                "value": s.pair_accuracy,
                                "lo": s.pair_ci[0],
                                "hi": s.pair_ci[1],
                                "text": f"{s.both_correct}/{s.measured_pairs}",
                                "ci": ci_text(s.pair_ci),
                            }
                        )
        if not summary_rows:
            status("info", "NOT MEASURED.", f"No cached model responses in this build (v{SHOW.generator_version}).")
        else:
            with st.expander("All conditions and models", icon=":material/table:"):
                st.dataframe(summary_rows, hide_index=True, width="stretch")
            conditions = sorted({r["condition"] for r in dot_rows})
            if dot_rows and len(conditions) <= 3:
                st.altair_chart(accuracy_dots(dot_rows, "pair accuracy"), width="stretch")
            elif dot_rows:
                pick = st.multiselect(
                    "Conditions to plot (max 3)", conditions, default=conditions[:3], max_selections=3
                )
                st.altair_chart(
                    accuracy_dots([r for r in dot_rows if r["condition"] in pick], "pair accuracy"),
                    width="stretch",
                )
            style_rows = []
            for baseline in ("b0",):
                for model, rows in by_model(SHOW.scores.get(baseline, [])).items():
                    for run_dir, label in (("final", "reference style"), ("styles", "varied styles")):
                        s_run = pair_stats(rows, SHOW.pairs_in(run_dir))
                        if s_run.measured_pairs:
                            style_rows.append(
                                {
                                    "model": model,
                                    "drawing": label,
                                    "item accuracy": pct(s_run.item_accuracy),
                                    "pair accuracy": f"{pct(s_run.pair_accuracy)} "
                                    f"({s_run.both_correct}/{s_run.measured_pairs})",
                                    "pair 95% CI": ci_text(s_run.pair_ci),
                                }
                            )
            if style_rows:
                st.markdown("**Does drawing style change vision-model accuracy?** (B0, certified pairs only)")
                st.dataframe(style_rows, hide_index=True, width="stretch")
            q8 = SHOW.pairs_in(None, "Q8_CONVENTION")
            for model, rows in by_model(SHOW.scores.get("b0", [])).items():
                d = discordance(rows, q8)
                if d.pairs:
                    p_txt = "—" if d.p_value is None else f"{d.p_value:.3f}"
                    st.markdown(
                        f"**Drawing-convention effect (Q8, {model}, B0):** on {d.pairs} mirrored/standard pairs, "
                        f"right only on the standard drawing: {d.only_second}; right only on the mirrored "
                        f"drawing: {d.only_first}; exact McNemar p = {p_txt}."
                    )


# ---------------------------------------------------------------- dataset explorer
@st.cache_data(show_spinner=False, max_entries=1)
def dataset_bytes() -> bytes:
    return dataset_zip([SHOW.roots[r.dir] for r in SHOW.runs])


@st.cache_resource(show_spinner=False)
def dataset_index() -> tuple[dict[str, dict[str, Any]], str]:
    runs = [SHOW.roots[r.dir] for r in SHOW.runs]
    rows = dataset_rows(runs)
    return {str(r["id"]): r for r in rows}, card(summarize(rows, runs))


with tabs[4]:
    if not SHOW.available or not SHOW.pairs:
        status("info", "Showcase not built yet.")
    else:
        section("Dataset", f"{len(SHOW.pairs)} certified pairs · {2 * len(SHOW.pairs)} images")
        d1, d2 = st.columns([3, 1])
        d1.markdown(
            "Every row carries its solver answer, pair id, drawing style and per-check certificate. "
            "Format: `images/` + `data.jsonl` (evaluation) + `train_llava.jsonl` (fine-tuning) + dataset card + "
            "SHA-256 checksums (also `groundline export --in RUN --out DIR`)."
        )
        if d2.button("Prepare dataset (.zip)", width="stretch", icon=":material/folder_zip:"):
            st.session_state["ds_zip"] = True
        if st.session_state.get("ds_zip"):
            d2.download_button(
                "Download",
                dataset_bytes(),
                "groundline-dataset.zip",
                "application/zip",
                width="stretch",
                type="primary",
                icon=":material/download:",
            )
        f1, f2, f3 = st.columns(3)
        types = sorted({p.base.question.qtype for p in SHOW.pairs})
        tsel = f1.selectbox("Question type", types, format_func=lambda q: QTYPES[q].label, key="ds_q")
        bins = sorted({p.base.bin for p in SHOW.pairs if p.base.question.qtype == tsel})
        bsel = f2.selectbox("Bin", bins, key="ds_b")
        subset = [p for p in SHOW.pairs if p.base.question.qtype == tsel and p.base.bin == bsel]
        idx = f3.selectbox(
            "Pair", range(len(subset)), format_func=lambda i: subset[i].base.item_id + f" ({subset[i].run})"
        )
        pair = subset[idx]
        question(pair.base.question.text, QTYPES[pair.base.question.qtype].label)
        base_png, twin_png = SHOW.image(pair.base, pair.run), SHOW.image(pair.twin, pair.run)
        a, b = st.columns(2, gap="medium")
        a.image(base_png, caption=f"Base · {fmt(pair.base.question.answer)}")
        b.image(twin_png, caption=f"Twin · {fmt(pair.twin.question.answer)}")
        chips(certificate_checks(pair.base))
        model_rows = []
        for baseline, label in BASELINE_LABELS.items():
            for r in SHOW.scores.get(baseline, []):
                if (r.get("measured") and r.get("run") == pair.run
                        and r["item_id"] in (pair.base.item_id, pair.twin.item_id)):  # fmt: skip
                    which = "base" if r["item_id"] == pair.base.item_id else "twin"
                    model_rows.append(
                        {
                            "condition": label,
                            "model": r.get("model"),
                            "item": which,
                            "correct": "yes" if r.get("correct") else "no",
                            "final answer line": next(
                                (
                                    ln
                                    for ln in reversed(str(r.get("response", "")).splitlines())
                                    if ln.upper().startswith("ANSWER")
                                ),
                                "",
                            ),
                        }
                    )
        tabs_ds = st.tabs(
            [
                ":material/difference: What changed",
                ":material/smart_toy: Model answers",
                ":material/inventory_2: What you receive",
                ":material/data_object: Full item JSON",
            ]
        )
        with tabs_ds[0]:
            st.image(diff_overlay(base_png, twin_png))
        with tabs_ds[1]:
            if model_rows:
                st.dataframe(model_rows, hide_index=True, width="stretch")
            else:
                st.caption("NOT MEASURED")
        with tabs_ds[2]:
            index, dataset_card = dataset_index()
            row_id = f"{pair.run}/{pair.base.item_id}"
            st.caption("The base image's rows exactly as they appear in the download.")
            st.markdown("**data.jsonl**")
            st.json(index.get(row_id, {}), expanded=True)
            st.markdown("**train_llava.jsonl**")
            st.json(llava_row(pair.base, row_id, f"images/{row_id}.png"), expanded=True)
            with st.expander("Dataset card (README.md)", icon=":material/description:"):
                st.markdown(dataset_card)
        with tabs_ds[3]:
            st.json(pair.base.model_dump(mode="json", exclude={"graph", "layout"}), expanded=False)

# ---------------------------------------------------------------- method & limits
with tabs[5]:
    section("Method", "Question types and their twin edits")
    st.dataframe(
        [
            {
                "type": i.label,
                "asks": i.relation,
                "twin edit": i.twin,
                "blind text-only check": "yes (non-boolean)" if i.blind else "by construction (boolean pair)",
            }
            for i in QTYPES.values()
        ],
        hide_index=True,
        width="stretch",
    )
    section("Certificate", "Four checks every task must pass")
    st.dataframe(
        [{"check": label, "guarantees": text} for label, text in CHECKS.values()],
        hide_index=True,
        width="stretch",
    )
    st.markdown(
        """
#### Why the answer key can be trusted
1. **No model in the answer path.** Answers come from graph solvers (BFS under valve rules, max-flow min-cut
   enumeration, unique-path search). Models only ever appear as *subjects* or as blind guessers.
2. **Pixel round-trip.** Connectivity is rebuilt from ID-buffer pixels only (pipe↔node contact, junction dots, arrow
   direction, valve-state glyph) and re-solved; it must give the same answer.
3. **Visibility at the model's resolution.** Evidence must clear pixel-count, occlusion, separation and label-size
   thresholds at the exact image size sent to the model.
4. **Minimal pairs.** Topology edits keep every component in place; a Q4 twin keeps every pipe cell and only swaps
   the jump for a dot. Pair accuracy therefore measures image use, not question priors.
5. **Self-tested.** Injected defects (merged lines, deleted evidence, label overlap, shrink, occlusion, and a
   photometric washout) must be rejected; unchanged and shifted controls must pass.
6. **Style variation is certified, not assumed.** Seeded line weight and label size enter the geometry, so the
   ID-buffer checks audit them; toner/paper tone, scan blur and sensor noise are checked on the evidence pixels
   (contrast ≥ 60 grey levels, ≥ 35% of the reference contrast, contrast-to-noise ≥ 4) or the item is rejected
   as `LOW_CONTRAST`. Base and twin always share one style, so the pair stays minimal.

#### Honest limits
- Synthetic, clean P&ID-style sheets: not ISA-complete, not a safety tool.
- Node tags in the round-trip come from the element-role table, not OCR.
- Blind independence is by model family (two families on one gateway), not by provider company.
- Model results cover the models in `configs/models.yaml` only; anything not in the cache is NOT MEASURED.
- Determinism is byte-verified on macOS arm64; cross-platform byte identity is untested.
- Style variation covers tone, weight, blur and noise; no rotation, perspective or handwriting.
"""
    )

st.markdown(
    f'<div class="gl-footer"><img src="{_data_uri(FAVICON)}" alt=""/>Groundline v{GENERATOR_VERSION} · '
    "certified visual-reasoning tasks · "
    f'<a href="{REPO_URL}" target="_blank" rel="noopener noreferrer">source, docs and reproduction steps in the '
    f"repository README {icon('external', 13)}</a></div>",
    unsafe_allow_html=True,
)
