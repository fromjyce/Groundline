# CLAUDE.md — Groundline

Read this file and `SPEC.md` fully before writing any code. `SPEC.md` is the source of truth for
behaviour; this file is the source of truth for how work is done. If they conflict, stop and ask.

## What we are building

Groundline: a generator + certifier + evaluation harness for synthetic visual-understanding tasks.
First image family: process schematics (P&ID-style). Second family (Tier 2): transit maps, on the
same engine. Submission for the Innodata AI Hackathon, Track 2 (Visual Task Factory).
Hard deadline: **6 Dec 2026, 23:55 IST**. Code freeze: **4 Dec 2026, 23:59 IST**.

Judging criteria (final, verbatim intent):
1. Implementation 25% — generation AND evaluation pipeline runs end to end, reusable across >1 example.
2. Validity 25% — questions require visual understanding; the image gives sufficient evidence;
   reference answers verified independently of the evaluated model.
3. Variation 20% — tasks vary the underlying visual relationships or reasoning requirements.
4. Originality 15% — design choices, sensible scope, resource use, honest limitations,
   quality of findings on model strengths and weaknesses.
5. Impact 15% — application, why errors matter, how scoring separates correct from incorrect; demo clarity.

Every feature must trace to one of these. If it does not, do not build it.

## Non-negotiables

1. **No VLM or LLM anywhere in the answer-verification path.** Answers come from graph solvers on the
   source state and are re-derived from the pixel-reconstructed graph. Models appear only in
   (a) the blind check and (b) the evaluated runs.
2. **Determinism.** Same `(generator_version, config, seed)` ⇒ byte-identical PNG, JSON, and hash.
   All randomness flows from one `numpy.random.Generator` passed explicitly. No `random` module,
   no wall-clock, no dict-order or set-order dependence in output. Sort before emitting.
3. **Nothing ships uncertified.** An item without a passing certificate never reaches `items/`.
   Rejections are written to `rejects/` with a machine-readable reason code.
4. **Never fabricate results.** No placeholder numbers in reports, README or deck. A metric not yet
   measured is printed as `NOT MEASURED`. Every figure in docs must be reproducible by a command
   listed next to it.
5. **Log every manual intervention** to `manual_log.jsonl` via `groundline log-manual` (who, when,
   what, why, item ids). The FAQ allows manual fixes only if recorded.
6. **Secrets.** Keys are read from environment / `.env` only. `.env` is gitignored; ship `.env.example`.
   Never print a key, never write one to a log, cache file, or report. (Submission handling of keys:
   see SPEC §12.)
7. **Cache every model call** keyed by `sha256(provider, model, prompt, image_bytes, params)`.
   Re-runs must not re-spend budget. A `--replay` mode runs the full eval from cache with zero
   network, so judges can reproduce results without keys.
8. **Certify at the resolution the model receives.** Images are rendered at the exact pixel size sent
   to the API (default long side 1536 px; per-provider cap in config). Never rely on server-side resize.

## Engineering standards

- Python 3.11, `uv` for env and lockfile. Package in `src/groundline/`.
- `ruff` (lint + format), `mypy --strict` on `src/`, `pytest` with `hypothesis` for property tests.
- Pydantic v2 models for every artifact crossing a module boundary (Graph, Layout, Scene, Item,
  Certificate, ModelResponse, Score). No raw dicts across modules.
- Pure functions for sampler, solvers, question programs, certifier checks. Side effects (disk,
  network) only in `io/`, `adapters/`, `cli.py`.
- Every module ships with tests in the same PR. Coverage target ≥ 85% on `src/groundline/` excluding
  `adapters/`. Solvers and certifier checks: 100% branch coverage.
- Property tests required for: solver correctness on random graphs (vs. brute force on small graphs),
  twin mutation flips the answer, determinism (generate twice, compare hashes), router never
  overlaps distinct pipes.
- No function > 60 lines, no module > 500 lines. Type every signature. Docstrings state invariants.
- Errors are explicit: custom exceptions with reason codes (`SEP_FAIL`, `OCCLUDED`, `NONUNIQUE`,
  `BLIND_LEAK`, `ROUNDTRIP_MISMATCH`, `ROUTE_FAIL`, `TWIN_NOFLIP`, `LABEL_COLLISION`, `TINY_ELEMENT`).
- Commits: small, conventional (`feat:`, `fix:`, `test:`, `docs:`), each leaves `make check` green.

## Commands (keep these working at all times)

```
make setup      # uv sync, pre-commit install
make check      # ruff + mypy + pytest (must pass before every commit)
make demo       # generate 20 items, certify, render viewer HTML, no network
groundline generate --family pid --n 640 --grid configs/grid_main.yaml --seed 1
groundline certify  --in runs/<id>/candidates --blind-models configs/models.yaml
groundline eval     --items runs/<id>/items --models configs/models.yaml [--replay]
groundline report   --run runs/<id> --out runs/<id>/report.html
groundline inject-defects --in runs/<id>/items --n 200   # verifier self-test
groundline log-manual --item <id> --what "<...>" --why "<...>"
```

## How to work in this repo

1. For each milestone in SPEC §11: enter plan mode, write the plan into `docs/plans/M<k>.md`,
   list the acceptance tests first, then implement until they pass. Do not start M<k+1> until
   M<k>'s acceptance checklist is green and committed.
2. Write the failing test before the implementation for every solver, check, and mutation.
3. After any change to renderer or layout: run `make demo`, then open 5 random PNGs and their
   ID buffers and look at them. Visual regressions are bugs. Keep golden images in
   `tests/golden/` and diff with a tolerance of 0 pixels for the ID buffer.
4. When a design decision is made that is not in SPEC, append it to `docs/DECISIONS.md`
   (date, decision, alternatives, why). This feeds the Originality write-up.
5. When something cannot be done to spec in the time left, record it in `docs/LIMITATIONS.md`
   immediately, with what was done instead. Honest limitations are scored.
6. Never weaken a test to make it pass. If a test is wrong, explain why in the commit message.
7. Prefer the simplest thing that satisfies the acceptance test. No frameworks, no database,
   no web backend, no GPU. Streamlit only for the demo viewer (Tier 2).

## Definition of done (whole project)

- `make check` green; `make demo` runs offline in < 2 min on a laptop.
- `runs/final/` contains: 640 certified items + 640 twins, certificates, rejects with reasons,
  model responses (cached), `report.html`, `metrics.json`, `manual_log.jsonl`.
- Verifier self-test result (defect detection rate) present in report.
- README: one-command reproduction, architecture diagram, results with the command that produced
  each number, limitations, prior-art citations.
- `--replay` reproduces every reported number with no network and no keys.
