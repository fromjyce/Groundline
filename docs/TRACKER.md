# Tracker

Open items that block or follow from milestones. Update in the same commit that changes the status.
Status: `TODO` · `DOING` · `BLOCKED (on whom/what)` · `DONE (commit)`.

## Gates

| # | Item | Status | Notes |
|---|---|---|---|
| G0 | M0 go/no-go decided from a real model table | BLOCKED (user: models + keys) | No model has been run. `docs/findings.md` does not exist yet. M1 was started before this gate by user decision (2026-11-19); if M0 returns NO-GO, M1 layout/question work may need rework. |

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
| M1-1 | Tooling: pyproject, uv.lock, Makefile, ruff, mypy, pytest, pre-commit | TODO | |
| M1-2 | core: schemas, rng, hashing, errors | TODO | |
| M1-3 | grammar + invariant tests | TODO | |
| M1-4 | solvers + brute-force property tests | TODO | |
| M1-5 | layout + router + property tests | TODO | |
| M1-6 | render: geometry, raster, svg, ID buffer; golden ID buffers | TODO | |
| M1-7 | questions Q1–Q6 | TODO | |
| M1-8 | store + `generate` CLI + `make demo` | TODO | demo has no certify step until M2. |
| M1-9 | 5 sheets + ID buffers shown to user | TODO | |

## Later / noticed

| # | Item | Status | Notes |
|---|---|---|---|
| L-1 | CLAUDE.md and SPEC.md live in `docs/`, not repo root; Claude Code only auto-loads a root `CLAUDE.md` | TODO (user decision) | Move or add a root stub that points to docs/. |
| L-2 | `make demo` must include `certify` once M2 lands | TODO | CLAUDE.md definition. |
