# Tracker

Open items that block or follow from milestones. Update in the same commit that changes the status.
Status: `TODO` · `DOING` · `BLOCKED (on whom/what)` · `DONE (commit)`.

## Gates

| # | Item | Status | Notes |
|---|---|---|---|
| G0 | M0 go/no-go decided from a real model table | BLOCKED (additional models/providers) | A one-model Groq smoke test is measured on 3 Q1 pairs, but M0 requires a comparison across three models; no go/no-go is claimed. |
| G1 | M2 implementation baseline | DOING | Offline Q1 base/twin certification and a narrow live eval are demonstrated. Full blind-provider, mutation, and geometry-defect requirements remain incomplete; see LIMITATIONS.md. |

## M0 follow-ups

| # | Item | Status | Notes |
|---|---|---|---|
| M0-1 | Fill `configs/models.yaml` with 3 frontier models | BLOCKED (user) | Current config has one Groq vision model; select the other comparison models. |
| M0-2 | Create `.env` from `.env.example` (base_url + key) | BLOCKED (user) | Add credentials locally only; never commit or paste into chat. |
| M0-3 | Run `cd spikes/m0_headroom && uv run python evaluate.py`; publish the reproducible model table | TODO | One live Q1 smoke test exists; the three-model comparison and stratified M0 table remain unmeasured. |
| M0-4 | Apply M0 rule; if all ≥ 90% at L3, raise difficulty and rerun once | TODO | Escalation deadline 22 Nov. |
| M0-5 | Archive or delete `spikes/m0_headroom/` after decision | TODO | SPEC §2. |

## M1 (engine) — see docs/plans/M1.md

| # | Item | Status | Notes |
|---|---|---|---|
| M1-1 | Tooling: pyproject, uv.lock, Makefile, ruff, mypy, pytest, pre-commit | DONE (3146904) | |
| M1-2 | core: schemas, rng, hashing, errors | DONE (22602cb) | |
| M1-3 | grammar + invariant tests | DONE (bf69b3a) | |
| M1-4 | solvers + brute-force property tests | DONE (a9b0cb0) | |
| M1-5 | layout + router + property tests | DONE (d8425b0) | |
| M1-6 | render: geometry, raster, svg, ID buffer; golden ID buffers | DONE (020a87e) | |
| M1-7 | questions Q1–Q6 | DONE (71811be) | |
| M1-8 | store + `generate` CLI + `make demo` | DONE (b9f1088) | demo has no certify step until M2. |
| M1-9 | 5 sheets + ID buffers shown to user | DOING — 5 composites in runs/a1a/review/ awaiting user review | |

## M2/M3 implementation

| Item | Status | Notes |
|---|---|---|
| M2 certifier baseline | DOING | Uniqueness, pixel topology reconstruction/re-solving, visibility checks, Q1 twin, and offline eval/report are exercised. Blind necessity is blocked for non-boolean items without two providers; defect CLI is not a geometry-level verifier test. |
| M3 Q7/Q8 | PARTIAL | Q7/Q8 question programs exist. The full mutation matrix and Q8 convention-pair certification are not implemented. |

## Later / noticed

| # | Item | Status | Notes |
|---|---|---|---|
| L-1 | CLAUDE.md and SPEC.md live in `docs/`, not repo root; Claude Code only auto-loads a root `CLAUDE.md` | TODO (user decision) | Move or add a root stub that points to docs/. |
| L-2 | `make demo` must include `certify` once M2 lands | DONE (2026-12-04) | Makefile includes generation, certification, and viewer. |
| L-3 | Q2 rejects at bins 0/4 (4/100 in A1 run) | TODO (M2) | See LIMITATIONS.md. |
| L-4 | Tag font < 8 px on some bin-4 sheets; M2 label check will bite | TODO (M2 pilot) | See LIMITATIONS.md. |
| L-5 | Move `Hints`/`Program` out of pid into families/base.py | TODO (before transit) | |
| L-6 | Q7 `actuates` solver exists; Q7 program + Q8 not yet | DONE (2026-12-04) | grid_main now generates both question types. |
| L-7 | `certify`, `eval`, and `report` CLI paths | DOING | Core offline Q1 pipeline works; non-boolean blind certification needs two providers, and defect injection remains incomplete. |

## Finals (2026-12-08)

| Item | Status | Notes |
|---|---|---|
| Local setup on new Mac | DONE | uv via pip; `make check` 93 passed, 91.8% coverage |
| Twin minimal-pair bug | DONE | layout kept; regression test; v0.1.2 |
| Certification speed for live demo | DONE | bin 4: 27 s → 1.1 s; equivalence test |
| Hosted prototype (Streamlit + Docker + HF Space) | DOING | app redesigned (6 tabs, logo, icons); image ships `data/showcase`; deploy is the last step |
| Q8 mirrored render, Q7 round-trip, Q5 placement-preserving twin | DONE | v0.2.0 |
| Twins for Q2, Q3, Q4 (junction), Q6 | DONE | v0.2.0; Q4 bases are crossings, `join_layout` |
| Two-family blind necessity (Qwen + GPT-OSS), cached + replay | DONE | 384 samples for the finals grid |
| Seeded style variation + LOW_CONTRAST check + washout defect | DONE | `configs/grid_styles.yaml`, seed 2027 |
| Negative controls in the defect self-test | DONE | control_rerender, control_shift |
| Dataset export (`groundline export`, app download) | DONE | JSONL + images + card + SHA256SUMS |
| Human baseline (try-it-yourself tab) | DONE | session-only, CSV download |
| Generated results report | DONE | `scripts/make_report.py` → docs/RESULTS.md |
| CI (GitHub Actions, macOS) | DONE | `.github/workflows/ci.yml` |
| Model results on v0.2.0 images | DOING | Groq free tier: qwen 200k tokens/day ≈ 90 image calls; lanes resume from cache |

## Judge review (2026-12-08)

Front end, from an Innodata judge's point of view:

| # | Item | Status | Notes |
|---|---|---|---|
| J-1 | One measured headline on the Overview (item vs pair accuracy, text-only) | DONE (data pending) | Computed from replayed scores; reads NOT MEASURED until B0/B1 collection finishes |
| J-2 | Rejections framed as a label-quality audit | DONE | `service.label_audit`; Overview "The problem" + Results §2 in plain language, raw codes in an expander |
| J-3 | Guided path: Overview → Live factory → Challenge → Results | DONE | "Try it yourself" and "Test a model" merged into Challenge |
| J-4 | Live factory says which types certify from any seed; friendlier hold-back message | DONE | Q1/Q4 (boolean pairs) certify live; others need cached blind answers |
| J-5 | Results lead with a one-line takeaway; tables in expanders | DONE | yield, audit, self-test, models |
| J-6 | Buyer's view of the dataset (data.jsonl row, training row, card) | DONE | Dataset → "What you receive" |
| J-7 | Readable at 1280 px on a projector | DONE | max width 1180 px; grids wrap below 1100 px. Not yet checked on a real projector |

Distinctive additions:

| # | Item | Status | Notes |
|---|---|---|---|
| D-1 | Label-quality audit | DONE | see J-2 |
| D-2 | Headline pair-accuracy gap | DOING | waits on collection; then rebuild the showcase |
| D-3 | Real human baseline (2–3 people × ~20 pairs) | BLOCKED (user: find participants) | Participants download a CSV from the Challenge tab; the report reads the CSVs, no number is typed by hand |
| D-4 | Model failures by twin edit type, with 95% CIs | DONE (data pending) | per-type pair accuracy; tooltip names the edit |
| D-5 | Fine-tuning export (`train_llava.jsonl`) | DONE | in `groundline export` and the app zip |
| D-6 | Measured throughput (seconds per certified pair) | DONE (needs rebuild) | `build_showcase.py` records generate/certify wall time per run |
| D-7 | Fix: scores matched across runs by item id | DONE | item ids repeat across runs; rows are now run-tagged. Inflated the pair counts in the app and RESULTS.md (e.g. 97 vs 26 measured pairs); regression test added |

## Code review (2026-12-08)

Four reviewers read all of `src/`, `app/` and `scripts/`. Findings and status:

| # | Area | Finding | Status |
|---|---|---|---|
| R-1 | certify | Arrowless pipes oriented by node-id order in the pixel round-trip (a certified Q3 depended on it) | DONE: reverse-each-undrawn-edge invariance check |
| R-2 | certify | Arrow heading misread on U/Z-shaped pipes | OPEN (yield only; see LIMITATIONS) |
| R-3 | certify | Jump arcs held to the 40 px element minimum (false TINY_ELEMENT) | DONE |
| R-4 | certify | Certificate recorded `min_cue_px: 1`, check used 8 | DONE: shared constants |
| R-5 | certify | NonUnique from a twin mutation would abort `certify` | DONE |
| R-6 | certify | Blind check: stricter parsing than scoring; second model in a family dropped | DONE |
| R-7 | twins | Q7 re-pointed to an already-driven valve (most Q7 twins failed routing) | DONE |
| R-8 | twins | Q5 feed removal could delete a pump/exchanger | DONE |
| R-9 | twins | Q4 lines crossing twice: dot at one crossing, jump at the other | DONE: such pairs get no twin |
| R-10 | twins | Q5 drops highest edge id, not bottom-most inlet | OPEN (yield only) |
| R-11 | app | Images and human-baseline tasks looked up by item id across runs (148/316 wrong images) | DONE |
| R-12 | app/report | Scores matched across runs by item id (97 vs 26 pairs) | DONE |
| R-13 | app | Audit counted "no clean twin" as a label flaw | DONE: counted separately |
| R-14 | report | RESULTS.md listed the styles run under the Q1 sweep | DONE |
| R-15 | eval | Key pool did not fail over on a revoked key; any provider error lost the whole eval output | DONE |
| R-16 | eval | One model's rate limit blanked every other model | DONE: per model |
| R-17 | eval | `groundline report` pooled models into one accuracy | DONE: per model |
| R-18 | eval | Cache writes not atomic | DONE |
| R-19 | eval | Answer parser rejected `Yes.`, `**ANSWER:**`, `4 inlets`, `→` | DONE |
| R-20 | adapters | Google key in the URL; Anthropic/Google ignored params in the cache key | DONE |
| R-21 | app | BYOK sat in a 8-attempt retry loop | DONE: one attempt |
| R-22 | app | Groq BYOK default model no longer offered | DONE: qwen/qwen3.8-27b |
| R-23 | deploy | Credential scan missed `sk-proj-`/`sk-or-` keys and printed matches | DONE |
