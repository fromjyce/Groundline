# TILL_NOW_CONTEXT — hand-off for any assistant (state as of 2026-11-19)

Paste this file into a new session first, then point the assistant at `docs/CLAUDE.md` and
`docs/SPEC.md`. Those two files are authoritative: SPEC = behaviour, CLAUDE = how work is done.
If they conflict, stop and ask the user.

## 1. What the project is

**Groundline**: generator + certifier + evaluation harness for synthetic visual-understanding tasks,
for the Innodata AI Hackathon, Track 2 (Visual Task Factory). First image family: P&ID-style process
schematics. Pipeline: sample a typed process graph → lay it out on an orthogonal grid → render a PNG
and a pixel-aligned ID buffer → compile typed questions whose answers come from graph solvers →
(M2) certify each item (unique / sufficient / necessary / sensitive) → evaluate vision models.

Deadlines (IST): code freeze **4 Dec 2026 23:59**, submit by **6 Dec 2026 20:00** (portal closes 23:55).

Non-negotiables (full list in CLAUDE.md): no LLM/VLM anywhere in answer verification; determinism
(same version+config+seed ⇒ byte-identical outputs); nothing uncertified in `items/`; never fabricate
results (unmeasured = `NOT MEASURED`); log manual fixes via `groundline log-manual`; keys only in
`.env` (gitignored); cache every model call; render at the exact pixel size sent to the model.

## 2. Where things are

- Git: branch **`m1-engine`** (local only, not pushed, not merged into `main`). `main` has only the
  initial commit. Key commits on `m1-engine`, oldest first:
  `b0f7c0b` M0 spike + tracker · `3146904` tooling · `22602cb` core · `bf69b3a` grammar ·
  `a9b0cb0` solvers · `d8425b0` layout/router · `020a87e` render · `71811be` questions ·
  `b9f1088` pipeline/CLI · `bddb2da` docs status (+ this file).
- Docs (all in `docs/`, NOT repo root): `CLAUDE.md`, `SPEC.md`, `KICKOFF.md` (per-milestone prompts),
  `SUBMISSION.md`, `TRACKER.md` (open items — keep updated), `DECISIONS.md` (design choices not in
  SPEC), `LIMITATIONS.md` (measured weaknesses), `plans/M0.md`, `plans/M1.md`.
- Note: Claude Code auto-loads only a root `CLAUDE.md`; ours is in `docs/`. Tell the assistant to read it.

```
configs/  models.yaml (TEMPLATE, models: [] — user must fill)  render.yaml (long_side_px 1536)
          grid_pilot.yaml (Q1–Q6 × bins 0–4 × 4)  grid_main.yaml (Q1–Q8 × 5 bins × 16)
          families/pid.yaml (difficulty bins 0–4)
src/groundline/
  __init__.py            GENERATOR_VERSION = "0.1.0"
  core/   schemas.py (pydantic v2 frozen: ProcessGraph, Layout, Scene, Question, Candidate, Item, Certificate…)
          rng.py (make_rng(seed, *stream))  hashing.py (canonical_json, item_hash)  errors.py (reason codes)
  families/base.py       Family protocol (SPEC §9)
  families/pid/          grammar.py symbols.py layout.py scene.py legend.py questions.py family.py
  graph/solvers.py       reach, isolate/min_cuts (max-flow + exact enumeration), first_upstream,
                         tee_connected, count_in, unique_path, actuates, between
  layout/grid.py router.py   layered placement + A* router with halo
  render/geometry.py raster.py idbuffer.py svg.py
  generate.py            pure pipeline: Spec → Generated | Rejected
  io/  config.py store.py viewer.py manual_log.py
  cli.py                 groundline generate | viewer | log-manual  (certify/eval/report/inject-defects = stubs, exit 2)
tests/ unit/ property/ integration/ golden/ (3 golden ID buffers, 0-pixel tolerance)
spikes/m0_headroom/      throwaway M0 spike with its own uv env (generate.py, evaluate.py)
```

## 3. Commands

```
make setup     # uv sync + pre-commit hook (hook runs `make check` on every commit)
make check     # ruff + mypy --strict + pytest (xdist, coverage ≥85%); ~60 s, 59 tests, 99% coverage
make demo      # 20 candidates into runs/demo + runs/demo/index.html, offline, ~11 s
uv run groundline generate --n 100 --grid configs/grid_main.yaml --seed 1 --out runs/x
uv run groundline viewer --run runs/x
UPDATE_GOLDEN=1 uv run pytest tests/unit/test_render.py   # only when a render change is intended
# M0 spike:
cd spikes/m0_headroom && uv run python generate.py && uv run python evaluate.py [--replay]
```
Env: Python 3.11 via uv; Pillow, numpy, pydantic, pyyaml. No cairo needed for the engine.

## 4. Milestone status

**M0 (headroom spike) — gate OPEN.** Spike built (24 sheets, Q1/Q3/Q4/Q5, eval script with disk
cache, Wilson CIs, go/no-go logic). **No model has been run**: `configs/models.yaml` has no models and
there is no `.env`. `docs/findings.md` does not exist. Do not write "GO" anywhere until a real table
exists. Rule: GO if any frontier model < 80% at the hardest level; if all ≥ 90%, raise difficulty and
rerun once; still ≥ 90% ⇒ escalate (switch family) — originally due 22 Nov.

**M1 (engine) — done except user's visual review.** Acceptance (docs/plans/M1.md):
A1 determinism PASS (n=100 twice, `diff -r` identical, 389 files); A2 router properties PASS;
A4 golden ID buffers PASS; grammar invariants, solver brute-force, question re-derivation PASS.
A3 (5 sheets look like schematics) awaiting the user: `runs/a1a/review/*.png` (runs/ is gitignored —
regenerate with the A1 command above if missing).

**M2–M4 — not started.** See SPEC §11 and KICKOFF.md §3–5 for the prompts.

## 5. Design decisions already made (details in DECISIONS.md — don't re-litigate)

- Instruments are in-line process nodes (bubble + stem). Tees are explicit graph nodes, always drawn
  as junction dots; every geometric crossing is a jump (horizontal pipe hops; vertical pipe gets a
  small gap so no pixels touch). Labels sit inside each symbol's reserved footprint.
- Visual PNG and ID buffer are both drawn by Pillow from the same Scene primitives (visual at 4× +
  Lanczos; ID buffer 1×, no AA, ids in RGB24, labels as filled text bboxes). SVG is export-only.
- Q1 reach: pipes carry flow either way except backwards through check valves; closed valves block.
  Q2 isolation uses the same rule (drawn states ignored; check valves not closable); must be the
  unique minimum cut, size 1–4. Q3 "first upstream" is unique only if it shields every other
  candidate. Q4 yes = lines meet at a tee dot; no = their routes cross with a jump. Q5 inlets 1–5.
  Q6 unique directed simple path, 3–12 tags. Q1 "no" only where a closed valve decides it.
- The answer-format line ("End your reply with exactly one line: ANSWER: …") is added by the eval
  prompt, not stored in `Question.text`.
- `generate` writes `Candidate` (uncertified) to `runs/<id>/candidates/`; rejects go to `rejects/`
  with per-attempt reason codes. 12 graph attempts per item, 3 layout seeds per graph.
- Added reason code `NO_CANDIDATE`; `item_hash` length-prefixes its parts.

## 6. Known problems (LIMITATIONS.md)

- Q2 yield: 4/100 rejected (bins 0 and 4) — no unique 2–4 valve cut.
- Tag text ~7.6 px on some bin-4 sheets; SPEC's `min_label_px = 8` (M2) will reject some.
- Byte-determinism verified on macOS arm64 only.
- `families/base.py` imports `Hints`/`Program` from the pid family; move before adding transit.
- Coverage tracer under-reports lines run inside Hypothesis tests; hand-written cases were added.

## 7. Next steps (in order)

1. **Close M0.** Fill `configs/models.yaml` with 3 frontier models (OpenAI-compatible endpoint;
   per-model `params` override, e.g. `max_completion_tokens` for reasoning models), create `.env`
   from `.env.example`, run `cd spikes/m0_headroom && uv run python evaluate.py` (~288 calls), read 10
   raw responses to check the parser, commit `spikes/m0_headroom/cache/` + `docs/findings.md`, record
   GO/NO-GO in TRACKER (G0). Caveat: the spike's Q1 used arrow-directed flow; M1 uses SPEC's rule.
2. **Review the 5 M1 sheets** (A3) and mark M1-9 done; then merge/push `m1-engine`
   (user's decision — nothing has been pushed).
3. **M2 (certifier + twins + harness)**, per SPEC §7, §8, §10 and KICKOFF §3:
   - `certify/uniqueness.py` (reuse `solvers.min_cuts`, `unique_path`, `first_upstream` NonUnique).
   - `certify/sufficiency.py`: `reconstruct(idbuf, roles)` must not import ProcessGraph (add an
     import-graph test). Rebuild the Scene from candidate graph+layout with `build_scene` (deterministic),
     decode the ID buffer (`render.idbuffer.decode`), roles = `scene.elements` (role/ref/variant).
     Checks: visibility (evidence elements; denominator = element rasterised alone), separation
     (scipy distance transform — scipy not yet a dependency), labels, glyph cues, round-trip.
     Reconstruction hints: pipe ends touch node block faces / tee dots; jumps join only the two halves
     of their own pipe; arrow elements give direction; valve state is in `Element.variant`
     (e.g. `valve_gate:closed`).
   - `certify/necessity.py` (blind, ≥2 providers, k=3), `sensitivity.py` + `families/pid/mutations.py`
     (flip property tests), twin pipeline, `certify/defects.py` + `inject-defects` (5 defect types,
     Wilson CIs, target ≥95%).
   - `adapters/openai_compat.py` (+ anthropic, google), `eval/prompts.py parse.py score.py cache.py`,
     `--replay`. The M0 spike's `evaluate.py` has a working cache/parse/Wilson core to port.
   - Make `make demo` run certify. Pilot: 5 bins × Q1–Q6 × 4 on 2 models; report rejections by bin.
4. **M3** (1–2 Dec): Q7 (solver `actuates` exists) and Q8, baselines B1/B2, full grid, report.html
   from metrics.json, replay identical. **M4** (3–5 Dec): findings (each with metric, CI, command),
   README, video, deck.

## 8. Working agreements with the user

- One commit per module, conventional messages, `make check` green (pre-commit enforces it).
  Commit trailer used so far: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Update `docs/TRACKER.md` in the same commit that changes a status; add design choices to
  DECISIONS.md and measured weaknesses to LIMITATIONS.md immediately.
- Never weaken a test to pass; never put a number in docs without the command that produced it.
- Show the user rendered images before spending model budget.
