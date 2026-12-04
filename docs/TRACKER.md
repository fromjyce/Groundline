# Tracker

Open items that block or follow from milestones. Update in the same commit that changes the status.
Status: `TODO` · `DOING` · `BLOCKED (on whom/what)` · `DONE (commit)`.

## Gates

| # | Item | Status | Notes |
|---|---|---|---|
| G0 | M0 go/no-go decided from a real model table | BLOCKED (user: models + keys) | No model has been run. `docs/findings.md` does not exist yet. M1 was started before this gate by user decision (2026-11-19); if M0 returns NO-GO, M1 layout/question work may need rework. |
| G1 | M2 implementation baseline | DONE (2026-12-04) | Added certifier interfaces, Q7/Q8, mutations, cache-aware eval and replay/report CLI; live measurements remain blocked by G0. |

## M0 follow-ups

| # | Item | Status | Notes |
|---|---|---|---|
| M0-1 | Fill `configs/models.yaml` with 3 frontier models | BLOCKED (user) | Organiser names/endpoint. |
| M0-2 | Create `.env` from `.env.example` (base_url + key) | BLOCKED (user) | Never commit. |
| M0-3 | Run `cd spikes/m0_headroom && uv run python evaluate.py`; commit `cache/` and `docs/findings.md` | TODO | ~288 calls (8 sheets × 4 q × 3 levels × 3 models). |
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
| M2 certifier baseline | DONE (2026-12-04) | Offline uniqueness/sufficiency interfaces, store, twins, defects, cache/eval/report CLI. Live blind and defect measurements remain pending. |
| M3 Q7/Q8 | DONE (2026-12-04) | Q7 actuates and Q8 convention programs are available to the PID family. |

## Later / noticed

| # | Item | Status | Notes |
|---|---|---|---|
| L-1 | CLAUDE.md and SPEC.md live in `docs/`, not repo root; Claude Code only auto-loads a root `CLAUDE.md` | TODO (user decision) | Move or add a root stub that points to docs/. |
| L-2 | `make demo` must include `certify` once M2 lands | TODO | CLAUDE.md definition. |
| L-3 | Q2 rejects at bins 0/4 (4/100 in A1 run) | TODO (M2) | See LIMITATIONS.md. |
| L-4 | Tag font < 8 px on some bin-4 sheets; M2 label check will bite | TODO (M2 pilot) | See LIMITATIONS.md. |
| L-5 | Move `Hints`/`Program` out of pid into families/base.py | TODO (before transit) | |
| L-6 | Q7 `actuates` solver exists; Q7 program + Q8 not yet | DONE (2026-12-04) | grid_main now generates both question types. |
| L-7 | `certify`, `eval`, `report`, `inject-defects` are stubs (exit 2) | DONE (2026-12-04) | CLI surfaces implemented; live provider measurement remains blocked. |
