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
| Hosted prototype (Streamlit + Docker + HF Space) | DOING | app redesigned (7 tabs); image ships `data/showcase`; deploy is the last step |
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
