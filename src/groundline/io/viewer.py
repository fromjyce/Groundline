"""Write an offline, interactive dashboard for inspecting a Groundline run."""

from __future__ import annotations

import json
from collections.abc import Iterable
from html import escape
from pathlib import Path

from groundline.analysis.metrics import wilson
from groundline.core.schemas import Candidate, Item
from groundline.eval.parse import parse_answer
from groundline.io.store import load_candidates, load_items
from groundline.render.idbuffer import decode, false_colour

CSS = """
:root{color-scheme:dark;--bg:#0b1118;--panel:#111b25;--panel-2:#15222e;--line:#263746;
--text:#eaf1f5;--muted:#91a4b2;--lime:#c8f169;--cyan:#76d6d1;--amber:#f4bd69;--red:#ff8c82;
font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
*{box-sizing:border-box}body{margin:0;
background:radial-gradient(ellipse at 82% -15%,#1d3540 0,transparent 38%),var(--bg);
color:var(--text);min-height:100vh}button,input,select{font:inherit}button{cursor:pointer}
.shell{width:min(1440px,calc(100% - 48px));margin:auto}.topbar{height:76px;border-bottom:1px solid #ffffff12;
display:flex;align-items:center;justify-content:space-between}.brand{display:flex;align-items:center;gap:12px;
font-weight:700;letter-spacing:-.03em}.brand-mark{width:34px;height:34px;border-radius:10px;background:var(--lime);
color:#17210a;display:grid;place-items:center;font-size:17px;font-weight:900}.brand-sub{font-size:12px;color:var(--muted);
font-weight:500;letter-spacing:0}.top-status{font-size:11px;letter-spacing:.13em;text-transform:uppercase;color:var(--lime);
border:1px solid #c8f16955;padding:8px 11px;border-radius:999px}
.hero{padding:48px 0 28px;display:grid;grid-template-columns:1fr auto;align-items:end;gap:24px}
.eyebrow{color:var(--cyan);font-size:11px;font-weight:700;letter-spacing:.16em;text-transform:uppercase}
h1{font-size:clamp(34px,5vw,58px);letter-spacing:-.055em;line-height:1.02;margin:12px 0}
.lede{max-width:680px;color:var(--muted);font-size:15px;line-height:1.65;margin:0}
.run-chip{border:1px solid var(--line);border-radius:12px;padding:12px 15px;color:var(--muted);font-size:12px}
.run-chip strong{display:block;color:var(--text);font-size:14px;margin-top:5px}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:12px 0 30px}
.stat{background:linear-gradient(145deg,#14212c,#101922);border:1px solid var(--line);
border-radius:14px;padding:17px 18px}
.stat-label{color:var(--muted);font-size:11px;letter-spacing:.1em;text-transform:uppercase}
.stat-value{font-size:25px;font-weight:700;letter-spacing:-.04em;margin-top:9px}
.stat-note{font-size:11px;color:var(--muted);margin-top:5px}.accent-lime{color:var(--lime)}.accent-cyan{color:var(--cyan)}
.accent-amber{color:var(--amber)}
.section-head{display:flex;justify-content:space-between;align-items:end;gap:20px;margin:34px 0 14px}
.section-head h2{font-size:20px;letter-spacing:-.03em;margin:0}
.section-head p{color:var(--muted);font-size:12px;margin:5px 0 0}
.filters{display:grid;grid-template-columns:minmax(220px,1fr) 180px 150px 150px;gap:9px;
padding:11px;background:#101922;border:1px solid var(--line);border-radius:14px;margin-bottom:16px}
.control{height:42px;width:100%;border:1px solid var(--line);background:#0d151d;color:var(--text);
border-radius:9px;padding:0 12px;outline:none}.control:focus{border-color:var(--cyan)}
.control::placeholder{color:#6e8290}.result-count{font-size:12px;color:var(--muted);white-space:nowrap}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;padding-bottom:56px}
.pair-audits{display:grid;gap:12px;margin-bottom:28px}.pair-audit{background:var(--panel);
border:1px solid var(--line);border-radius:14px;padding:14px}.pair-title{display:flex;justify-content:space-between;
gap:12px;color:var(--muted);font-size:12px;margin-bottom:10px}.pair-columns{display:grid;
grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.pair-side{min-width:0;border:1px solid var(--line);
border-radius:10px;overflow:hidden}.pair-side h3{margin:0;padding:9px 11px;font:12px ui-monospace,monospace}
.pair-side img{width:100%;height:160px;object-fit:contain;background:#e8e8e4;display:block}
.pair-answer{padding:9px 11px;font-size:12px;display:grid;gap:5px}.pair-answer strong{color:var(--lime)}
.pair-outcome{font-size:12px;color:var(--muted);padding-top:10px}.pair-outcome b{color:var(--amber)}
.task-card{min-width:0;background:linear-gradient(160deg,#121d27,#0f1821);border:1px solid var(--line);
border-radius:16px;overflow:hidden;transition:border-color .18s,transform .18s}
.task-card:hover{border-color:#506576;transform:translateY(-2px)}.task-card[hidden]{display:none}
.card-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px 17px 10px}
.id-line{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:#c2d0d9;font-size:12px}
.badges{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
.badge{font-size:10px;letter-spacing:.08em;text-transform:uppercase;padding:5px 8px;border-radius:999px;
background:#ffffff0b;border:1px solid var(--line);color:var(--muted)}
.badge-certified{color:var(--lime);border-color:#c8f16955;background:#c8f1690d}
.badge-rejected{color:var(--red);border-color:#ff8c8255;background:#ff8c820d}
.badge-candidate{color:var(--amber);border-color:#f4bd6955;background:#f4bd690d}
.question{font-size:15px;line-height:1.5;margin:0;padding:4px 17px 14px;min-height:66px}
.preview{position:relative;background:#e8e8e4;border-top:1px solid var(--line);border-bottom:1px solid var(--line);
height:280px;display:grid;place-items:center;overflow:hidden}
.preview img{width:100%;height:100%;object-fit:contain;display:block}
.preview img.mode-id{image-rendering:pixelated}.preview-empty{color:#7c8790;font-size:13px}
.image-tools{position:absolute;left:12px;bottom:12px;display:flex;gap:5px;padding:4px;background:#0b1118e8;
border:1px solid #ffffff20;border-radius:10px;backdrop-filter:blur(8px)}
.image-tools button{border:0;background:transparent;color:#aab8c1;border-radius:7px;padding:7px 9px;font-size:11px}
.image-tools button[aria-pressed=true]{background:var(--lime);color:#18210e;font-weight:700}
.card-foot{padding:13px 17px 16px}.card-meta{display:flex;align-items:center;justify-content:space-between;gap:8px;
color:var(--muted);font-size:11px}.answer{color:var(--lime);font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
font-size:12px;text-align:right}.answer-label{color:var(--muted);font:inherit}
details{margin-top:12px;border-top:1px solid #ffffff12;padding-top:10px}
summary{cursor:pointer;color:#b8c7d0;font-size:12px}
.detail-grid{display:grid;grid-template-columns:110px 1fr;gap:7px 12px;margin:12px 0 0;font-size:11px}
.detail-grid dt{color:var(--muted)}.detail-grid dd{margin:0;overflow-wrap:anywhere}
.checks{display:flex;gap:5px;flex-wrap:wrap}
.check{padding:4px 7px;border-radius:6px;background:#ffffff0b;color:var(--muted)}
.check-pass{color:var(--lime)}.check-fail{color:var(--red)}.empty{grid-column:1/-1;padding:52px 20px;text-align:center;
border:1px dashed var(--line);border-radius:14px;color:var(--muted)}
.footer{border-top:1px solid #ffffff12;padding:18px 0 28px;
color:var(--muted);font-size:11px;display:flex;justify-content:space-between;gap:12px}
@media(max-width:850px){.hero{grid-template-columns:1fr}.run-chip{width:max-content}
.filters{grid-template-columns:1fr 1fr}
.grid{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:520px){.shell{width:min(100% - 28px,1440px)}.topbar{height:64px}.hero{padding-top:34px}
.filters{grid-template-columns:1fr}.stats{gap:8px}.stat{padding:13px}.stat-value{font-size:21px}
.preview{height:220px}.pair-columns{grid-template-columns:1fr}.pair-side img{height:190px}
.section-head{align-items:start;flex-direction:column}.footer{flex-direction:column}}
"""

SCRIPT = """
const cards = Array.from(document.querySelectorAll(".task-card"));
const search = document.querySelector("#search");
const qtype = document.querySelector("#qtype");
const bin = document.querySelector("#bin");
const status = document.querySelector("#status");
const resultCount = document.querySelector("#result-count");
function filterCards() {
  const term = search.value.trim().toLowerCase();
  let visible = 0;
  for (const card of cards) {
    const matches = (!term || card.dataset.search.includes(term))
      && (!qtype.value || card.dataset.qtype === qtype.value)
      && (!bin.value || card.dataset.bin === bin.value)
      && (!status.value || card.dataset.status === status.value);
    card.hidden = !matches;
    if (matches) visible += 1;
  }
  resultCount.textContent = visible + " of " + cards.length + " shown";
}
for (const control of [search, qtype, bin, status]) {
  control.addEventListener(control === search ? "input" : "change", filterCards);
}
document.addEventListener("click", event => {
  const button = event.target.closest("[data-view]");
  if (!button) return;
  const card = button.closest(".task-card");
  const image = card.querySelector(".preview img");
  if (!image) return;
  const showId = button.dataset.view === "id";
  image.src = showId ? image.dataset.idbuf : image.dataset.image;
  image.alt = showId ? "False-colour element ID buffer" : "Generated process schematic";
  image.classList.toggle("mode-id", showId);
  for (const option of card.querySelectorAll("[data-view]")) {
    option.setAttribute("aria-pressed", String(option === button));
  }
});
filterCards();
"""


def _safe_asset(run: Path, relative: str) -> str:
    asset = Path(relative)
    if asset.is_absolute() or ".." in asset.parts:
        raise ValueError(f"asset path must stay inside the run directory: {relative}")
    resolved_run = run.resolve()
    if not (resolved_run / asset).resolve().is_relative_to(resolved_run):
        raise ValueError(f"asset path must stay inside the run directory: {relative}")
    return asset.as_posix()


def _preview_path(run: Path, idbuf_path: str) -> str | None:
    relative = _safe_asset(run, idbuf_path)
    source = run / relative
    if not source.is_file():
        return None
    preview = source.with_name("idbuf_vis.png")
    preview.write_bytes(false_colour(decode(source.read_bytes())))
    return preview.relative_to(run).as_posix()


def _checks(item: Item) -> str:
    cert = item.certificate
    results = [
        ("Unique", cert.unique),
        ("Pixels", cert.sufficient),
        ("Blind", cert.necessary),
        ("Twin", cert.sensitive),
    ]
    badges = []
    for label, result in results:
        if result is None:
            continue
        outcome = "PASS" if result.passed else (result.code or "FAIL")
        style = "check-pass" if result.passed else "check-fail"
        badges.append(f'<span class="check {style}">{label}: {escape(outcome)}</span>')
    return "".join(badges)


def _card(run: Path, entry: Candidate | Item, status: str, reason: str | None = None) -> str:
    question = entry.question
    item_id = escape(entry.item_id)
    image_path = _safe_asset(run, entry.image_path)
    idbuf_path = _preview_path(run, entry.idbuf_path)
    image_exists = (run / image_path).is_file()
    status_label = {"certified": "Certified", "rejected": "Rejected", "candidate": "Candidate"}[status]
    status_style = {"certified": "badge-certified", "rejected": "badge-rejected", "candidate": "badge-candidate"}[
        status
    ]
    search_text = escape(
        " ".join((entry.item_id, question.qtype, question.text, question.program, str(question.answer))).lower(),
        quote=True,
    )
    image = (
        f'<img class="preview-image" src="{escape(image_path, quote=True)}" '
        f'data-image="{escape(image_path, quote=True)}" '
        f'data-idbuf="{escape(idbuf_path or "", quote=True)}" '
        f'alt="Generated process schematic" loading="lazy">'
        if image_exists
        else '<span class="preview-empty">No rendered image for this rejected attempt</span>'
    )
    answer_title = "Reference answer" if status == "certified" else "Candidate answer"
    answer_block = (
        f'<div class="card-meta"><span>{escape(question.qtype)} · bin {entry.bin} · {entry.render_px[0]}×'
        f'{entry.render_px[1]} px</span><span class="answer"><span class="answer-label">{answer_title}: '
        f"</span>{escape(str(question.answer))}</span></div>"
    )
    check_block = f'<div class="checks">{_checks(entry)}</div>' if isinstance(entry, Item) else ""
    reason_block = f"<dt>Reject reason</dt><dd>{escape(reason)}</dd>" if reason else ""
    twin_block = f"<dt>Twin of</dt><dd>{escape(entry.twin_of)}</dd>" if entry.twin_of else ""
    return (
        f'<article class="task-card" data-qtype="{escape(question.qtype, quote=True)}" '
        f'data-bin="{entry.bin}" data-status="{status}" data-search="{search_text}">'
        f'<div class="card-head"><span class="id-line">{item_id}</span><div class="badges">'
        f'<span class="badge {status_style}">{status_label}</span>'
        f'<span class="badge">{escape(question.qtype)}</span><span class="badge">BIN {entry.bin}</span></div></div>'
        f'<p class="question">{escape(question.text)}</p><div class="preview">{image}'
        f'<div class="image-tools"><button type="button" data-view="image" aria-pressed="true">Diagram</button>'
        f'<button type="button" data-view="id" aria-pressed="false" {"disabled" if idbuf_path is None else ""}>'
        f'ID buffer</button></div></div><div class="card-foot">{answer_block}'
        f'<details><summary>Answer program and validation details</summary><dl class="detail-grid">'
        f"<dt>Program</dt><dd><code>{escape(question.program)}</code></dd>"
        f"<dt>Evidence refs</dt><dd>{escape(', '.join(question.evidence))}</dd>"
        f"{twin_block}{reason_block}"
        f"{('<dt>Certificate checks</dt><dd>' + check_block + '</dd>') if check_block else ''}"
        f"</dl></details></div></article>"
    )


def _rejection_card(item_id: str, reason: str, stage: str) -> str:
    safe_id, safe_reason, safe_stage = escape(item_id), escape(reason), escape(stage)
    searchable = escape(f"{item_id} {reason} {stage}".lower(), quote=True)
    return (
        f'<article class="task-card" data-qtype="REJECTED" data-bin="" data-status="rejected" '
        f'data-search="{searchable}"><div class="card-head"><span class="id-line">{safe_id}</span>'
        f'<div class="badges"><span class="badge badge-rejected">Rejected</span>'
        f'<span class="badge">{safe_stage}</span></div></div><div class="card-foot">'
        f'<p class="question">This attempt did not produce a usable candidate.</p>'
        f'<div class="card-meta"><span>Machine-readable rejection</span>'
        f'<span class="answer">{safe_reason}</span></div></div></article>'
    )


def _entries(run: Path) -> tuple[list[str], int, int, int]:
    candidates = load_candidates(run)
    items = load_items(run)
    rejection_records: dict[str, dict[str, object]] = {}
    for path in sorted((run / "rejects").glob("*.json")):
        record = json.loads(path.read_text())
        rejection_records[str(record.get("item_id", path.stem))] = record

    item_ids = {item.item_id for item in items}
    cards = [_card(run, item, "certified") for item in items]
    candidate_ids: set[str] = set()
    for candidate in candidates:
        candidate_ids.add(candidate.item_id)
        if candidate.item_id in item_ids:
            continue
        rejection = rejection_records.get(candidate.item_id, {})
        reason = str(rejection["code"]) if "code" in rejection else None
        cards.append(_card(run, candidate, "rejected" if reason else "candidate", reason))
    for item_id, rejection in sorted(rejection_records.items()):
        if item_id not in candidate_ids:
            cards.append(
                _rejection_card(item_id, str(rejection.get("code", "UNKNOWN")), str(rejection.get("stage", "")))
            )
    return cards, len(candidates), len(items), len(rejection_records)


def _score_records(path: Path | None) -> list[dict[str, object]]:
    if path is None or not path.is_file():
        return []
    records = json.loads(path.read_text())
    return [record for record in records if isinstance(record, dict)] if isinstance(records, list) else []


def _prediction(item: Item, record: dict[str, object] | None) -> tuple[str, object | None, str]:
    if record is None or not record.get("measured"):
        return "NOT MEASURED", None, "Not measured"
    parsed = parse_answer(str(record.get("response", "")), item)
    if parsed is None:
        return "PARSE FAIL", None, "Parse failure"
    correct = record.get("correct") is True
    return _display_answer(parsed), parsed, "Correct" if correct else "Incorrect"


def _display_answer(answer: object) -> str:
    if isinstance(answer, bool):
        return "Yes" if answer else "No"
    if isinstance(answer, tuple):
        return ", ".join(answer)
    return str(answer)


def _paired_audits(
    run: Path,
    items: list[Item],
    visual_scores: list[dict[str, object]],
    baseline_scores: list[dict[str, object]],
) -> str:
    twins: dict[str, Item] = {item.twin_of: item for item in items if item.twin_of}
    models = sorted({str(record.get("model", "model")) for record in visual_scores})
    audits: list[str] = []
    for base in items:
        twin = twins.get(base.item_id)
        if twin is None:
            continue
        audits.extend(_pair_audit(run, base, twin, models, visual_scores, baseline_scores))
    return "".join(audits) if audits else '<p class="stat-note">No certified base/twin pairs in this run.</p>'


def _pair_audit(
    run: Path,
    base: Item,
    twin: Item,
    models: list[str],
    visual_scores: list[dict[str, object]],
    baseline_scores: list[dict[str, object]],
) -> list[str]:
    audits = []
    for model in models or ["NOT MEASURED"]:
        base_score = next(
            (r for r in visual_scores if r.get("item_id") == base.item_id and r.get("model") == model), None
        )
        twin_score = next(
            (r for r in visual_scores if r.get("item_id") == twin.item_id and r.get("model") == model), None
        )
        base_pred, base_value, base_status = _prediction(base, base_score)
        twin_pred, twin_value, twin_status = _prediction(twin, twin_score)
        base_baseline = next(
            (r for r in baseline_scores if r.get("item_id") == base.item_id and r.get("model") == model), None
        )
        twin_baseline = next(
            (r for r in baseline_scores if r.get("item_id") == twin.item_id and r.get("model") == model), None
        )
        base_blind, _, base_blind_status = _prediction(base, base_baseline)
        twin_blind, _, twin_blind_status = _prediction(twin, twin_baseline)
        pair_scored = base_value is not None and twin_value is not None
        flips = base_value != twin_value if pair_scored else None
        both_correct = base_status == "Correct" and twin_status == "Correct" if pair_scored else None
        audits.append(
            _pair_markup(
                run,
                base,
                twin,
                model,
                base_pred,
                base_status,
                twin_pred,
                twin_status,
                flips,
                both_correct,
                base_blind,
                base_blind_status,
                twin_blind,
                twin_blind_status,
                bool(baseline_scores),
            )
        )
    return audits


def _pair_markup(
    run: Path,
    base: Item,
    twin: Item,
    model: str,
    base_prediction: str,
    base_status: str,
    twin_prediction: str,
    twin_status: str,
    flips: bool | None,
    both_correct: bool | None,
    base_blind: str,
    base_blind_status: str,
    twin_blind: str,
    twin_blind_status: str,
    has_baseline: bool,
) -> str:
    base_path, twin_path = _safe_asset(run, base.image_path), _safe_asset(run, twin.image_path)
    baseline_label = " · B1 text-only baseline attached" if has_baseline else ""
    flip_label = "NOT MEASURED" if flips is None else "PASS" if flips else "FAIL"
    pair_label = "NOT SCOREABLE" if both_correct is None else "both correct" if both_correct else "not both correct"
    flip_value = "not measured" if flips is None else str(flips).lower()
    base_side = _pair_side(
        "BASE",
        base.item_id,
        base_path,
        _display_answer(base.question.answer),
        base_prediction,
        base_status,
        base_blind,
        base_blind_status if has_baseline else None,
    )
    twin_side = _pair_side(
        "TWIN",
        twin.item_id,
        twin_path,
        _display_answer(twin.question.answer),
        twin_prediction,
        twin_status,
        twin_blind,
        twin_blind_status if has_baseline else None,
    )
    return (
        f'<article class="pair-audit"><div class="pair-title"><span>{escape(model)} · '
        f"{escape(base.question.qtype)} · bin {base.bin}{baseline_label}</span>"
        f'<span>Image sensitivity: <b>{flip_label}</b></span></div><div class="pair-columns">'
        f"{base_side}{twin_side}"
        f'</div><div class="pair-outcome">Pair score: <b>{pair_label}</b>. Same question text; '
        f"model prediction changed: <b>{flip_value}</b>.</div></article>"
    )


def _pair_side(
    label: str,
    item_id: str,
    image_path: str,
    answer: str,
    prediction: str,
    status: str,
    blind_prediction: str,
    blind_status: str | None,
) -> str:
    blind_line = (
        f"<span>B1 text-only: <strong>{escape(blind_prediction)}</strong> · {escape(blind_status)}</span>"
        if blind_status
        else ""
    )
    return (
        f'<section class="pair-side"><h3>{label} · {escape(item_id)}</h3>'
        f'<img src="{escape(image_path, quote=True)}" alt="{label} P&amp;ID diagram" loading="lazy">'
        f'<div class="pair-answer"><span>Reference: <strong>{escape(answer)}</strong></span>'
        f"<span>Model: <strong>{escape(prediction)}</strong> · {escape(status)}</span>{blind_line}</div></section>"
    )


def _measurement_summary(records: list[dict[str, object]], label: str) -> str:
    measured = [record for record in records if record.get("measured")]
    if not measured:
        return f'<div class="stat-note">{label}: NOT MEASURED</div>'
    correct = sum(record.get("correct") is True for record in measured)
    interval = wilson(correct, len(measured))
    confidence = f"{interval[0]:.1%}–{interval[1]:.1%}" if interval else "n/a"
    names = ", ".join(sorted({str(record.get("model", "model")) for record in measured}))
    baselines = ", ".join(sorted({str(record.get("baseline", "b0")).upper() for record in measured}))
    parse_failures = sum(record.get("parse_failed") is True for record in measured)
    return (
        f'<div class="stat-note">{escape(names)} · {escape(baselines)} · n={len(measured)} · '
        f"Wilson 95% CI {confidence} · parse failures {parse_failures}</div>"
    )


def _pair_metric_summary(items: list[Item], scores: list[dict[str, object]]) -> str:
    item_by_id = {item.item_id: item for item in items}
    twins = {item.twin_of: item for item in items if item.twin_of}
    models = sorted({str(record.get("model", "model")) for record in scores})
    summaries = []
    for model in models:
        pairs = []
        for base_id, twin in twins.items():
            base = item_by_id.get(base_id)
            if base is None:
                continue
            base_record = next((r for r in scores if r.get("item_id") == base_id and r.get("model") == model), None)
            twin_record = next(
                (r for r in scores if r.get("item_id") == twin.item_id and r.get("model") == model), None
            )
            _, base_value, base_status = _prediction(base, base_record)
            _, twin_value, twin_status = _prediction(twin, twin_record)
            if base_value is None or twin_value is None:
                continue
            pairs.append(
                (
                    base_value != twin_value,
                    base_status == "Correct" and twin_status == "Correct",
                )
            )
        if pairs:
            flips = sum(changed for changed, _ in pairs)
            both_correct = sum(correct for _, correct in pairs)
            summaries.append(
                f'<div class="stat-note">{escape(model)} · paired: measured {len(pairs)}/{len(twins)}; '
                f"both correct {both_correct}/{len(pairs)}; "
                f"answer flips {flips}/{len(pairs)}</div>"
            )
        elif twins:
            summaries.append(f'<div class="stat-note">{escape(model)} · paired: NOT MEASURED (0/{len(twins)})</div>')
    if not models and twins:
        summaries.append(f'<div class="stat-note">Paired results: NOT MEASURED (0/{len(twins)})</div>')
    return "".join(summaries)


def _select_options(values: Iterable[str], label: str) -> str:
    options = "".join(
        f'<option value="{escape(value, quote=True)}">{escape(value)}</option>' for value in sorted(values)
    )
    return (
        f'<select class="control" id="{label}" aria-label="Filter by {label}">'
        f'<option value="">All {label}s</option>{options}</select>'
    )


def _document(
    run: Path,
    cards: list[str],
    candidate_count: int,
    item_count: int,
    reject_count: int,
    baseline_scores_path: Path | None = None,
    visual_scores_path: Path | None = None,
) -> str:
    items = load_items(run)
    visual_scores = _score_records(visual_scores_path or run / "scores.json")
    baseline_scores = _score_records(baseline_scores_path)
    measured = [record for record in visual_scores if record.get("measured")]
    accuracy = (
        f"{sum(record.get('correct') is True for record in measured) / len(measured):.1%}"
        if measured
        else "NOT MEASURED"
    )
    card_html = (
        "".join(cards)
        or '<div class="empty">No run artifacts found. Generate candidates, then refresh this viewer.</div>'
    )
    qtypes = {candidate.question.qtype for candidate in load_candidates(run)} | {
        item.question.qtype for item in load_items(run)
    }
    bins = {str(candidate.bin) for candidate in load_candidates(run)} | {str(item.bin) for item in load_items(run)}
    manifest_path = run / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
    run_seed = manifest.get("seed", "—")
    generator_version = manifest.get("generator_version", "—")
    title = escape(run.name)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Groundline · {title}</title><style>{CSS}</style></head><body><div class="shell">'
        '<header class="topbar"><div class="brand"><span class="brand-mark">G</span>'
        '<span>GROUNDLINE<br><span class="brand-sub">Visual reasoning lab</span></span></div>'
        '<span class="top-status">Offline run inspector</span></header>'
        '<section class="hero"><div><div class="eyebrow">Synthetic P&amp;ID evaluation</div>'
        "<h1>See the reasoning<br>behind every answer.</h1>"
        '<p class="lede">Inspect generated diagrams, pixel evidence, solver references, and model '
        "measurements—all from one reproducible run.</p></div>"
        f'<div class="run-chip">CURRENT RUN<strong>{title}</strong><span>seed {escape(str(run_seed))} '
        f"· generator {escape(str(generator_version))}</span></div></section>"
        '<section class="stats" aria-label="Run summary">'
        f'<div class="stat"><div class="stat-label">Candidates</div><div class="stat-value">{candidate_count}</div>'
        '<div class="stat-note">Generated graph-to-image tasks</div></div>'
        f'<div class="stat"><div class="stat-label">Certified artifacts</div><div class="stat-value accent-lime">'
        f'{item_count}</div><div class="stat-note">Includes base items and twins</div></div>'
        f'<div class="stat"><div class="stat-label">Rejected attempts</div><div class="stat-value accent-amber">'
        f'{reject_count}</div><div class="stat-note">With machine-readable reason codes</div></div>'
        f'<div class="stat"><div class="stat-label">Model accuracy</div><div class="stat-value accent-cyan">'
        f"{escape(accuracy)}</div>{_measurement_summary(visual_scores, 'B0 visual')}"
        f"{_measurement_summary(baseline_scores, 'B1 text-only')}"
        f"{_pair_metric_summary(items, visual_scores)}</div></section>"
        f'<section class="pair-audits" aria-label="Counterfactual pair audit">'
        f"{_paired_audits(run, items, visual_scores, baseline_scores)}</section>"
        '<div class="section-head"><div><h2>Task explorer</h2>'
        "<p>Compare the rendered sheet with its pixel ID map; inspect answers and certificate checks.</p></div>"
        '<span class="result-count" id="result-count"></span></div>'
        '<section class="filters" aria-label="Task filters">'
        '<input class="control" id="search" type="search" placeholder="Search tags, question text, or item ID">'
        f"{_select_options(qtypes, 'qtype')}{_select_options(bins, 'bin')}"
        '<select class="control" id="status" aria-label="Filter by status"><option value="">All statuses</option>'
        '<option value="certified">Certified</option><option value="candidate">Candidate</option>'
        '<option value="rejected">Rejected</option></select></section>'
        f'<main class="grid" id="task-grid">{card_html}</main>'
        '<footer class="footer"><span>Groundline · answers are derived independently of evaluated models</span>'
        "<span>Static HTML · no external assets or network required</span></footer></div>"
        f"<script>{SCRIPT}</script></body></html>"
    )


def write_viewer(
    run: Path,
    baseline_scores_path: Path | None = None,
    visual_scores_path: Path | None = None,
) -> Path:
    """Create a self-contained run dashboard and human-viewable ID-buffer previews."""
    cards, candidates, items, rejects = _entries(run)
    output = run / "index.html"
    output.write_text(_document(run, cards, candidates, items, rejects, baseline_scores_path, visual_scores_path))
    return output
