<div align="center">

<img src="app/assets/logo.png" alt="Groundline logo" width="88"/>

# Groundline

**A visual-task factory whose answers are proven from the pixels, not guessed by a model.**

[![CI](https://github.com/fromjyce/Groundline/actions/workflows/ci.yml/badge.svg)](https://github.com/fromjyce/Groundline/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-blue)
![mypy strict](https://img.shields.io/badge/types-mypy%20--strict-informational)
![ruff](https://img.shields.io/badge/lint-ruff-informational)
![coverage ≥ 85%](https://img.shields.io/badge/coverage-%E2%89%A585%25-brightgreen)

[**Live demo**](https://groundline-teamjar.streamlit.app/) · [**Results**](docs/RESULTS.md) · [**Technical overview**](docs/TECHNICAL_OVERVIEW.md) ·
[**Design decisions**](docs/DECISIONS.md) · [**Limitations**](docs/LIMITATIONS.md) · [**Deploy**](docs/DEPLOY.md)

*Innodata AI Hackathon 2026 · Track 2: Visual Task Factory · finalist*

</div>

![A certified minimal pair: base, twin and the changed pixels](docs/assets/pair_q1.png)

Groundline generates engineering diagrams (P&ID-style process sheets), asks visual-reasoning questions about
them, and ships a task only after a four-part **certificate** passes:

| Check | Guarantee |
|---|---|
| **Unique** | A graph solver (never an LLM) derives the answer; set and sequence answers have exactly one solution. |
| **Visible** | Every piece of evidence is visible at the exact pixel size sent to the model. The graph is rebuilt from a per-element **ID-buffer** render and re-solved, and must give the same answer. On styled sheets, ink contrast after blur and noise is measured too. |
| **Sensitive** | A **minimal-pair twin** changes one visual detail and flips the answer: a valve toggled, a crossing turned into a junction, a feed removed, and so on. Q8 instead pairs a mirrored drawing with the standard one. |
| **Needs the image** | Text alone can't answer it. Two model families each get 3 blind text-only samples and must not reach 2/3 correct. Boolean pairs pass by construction: same text, opposite answers. |

Because every task comes as a pair with identical text, **pair accuracy** separates models that read the drawing
from models that guess. A single accuracy number hides that difference.

> Synthetic research prototype for evaluating and training diagram understanding. Not an industrial P&ID reader,
> process simulator or safety system.

## Contents

[What is in the box](#what-is-in-the-box) · [Quick start](#quick-start) · [CLI](#cli) ·
[How it works](#how-it-works) · [For evaluators](#for-evaluators) · [Repository guide](#repository-guide) ·
[Limits](#limits-see-docslimitationsmd) · [FAQ](#faq) · [Security](#security)

## What is in the box

- **8 question types** × **5 difficulty bins**: reachability under valve states, isolation sets (min cut),
  upstream instruments, junction vs crossing, inlet counts, ordered paths, control loops, and drawing
  convention (mirrored sheets).
- **Seeded style variation**: line weight, label size, toner/paper tone, scan blur and sensor noise. Each
  style is certified, not assumed. Base and twin share one style, so the pair stays minimal.
- **Label-quality audit**: every rejected candidate is kept with its reason and grouped in plain language
  (answer not unique, drawing disagrees with the label, evidence not visible at the model's resolution,
  answerable without the image). This is what a generator without the certificate would have shipped.
  Candidates rejected only for lacking a clean one-edit twin are counted separately.
- **Certifier self-test**: injected defects (merged lines, deleted evidence, label overlap, shrink, occlusion,
  photometric washout) must be rejected. Two negative controls (unchanged re-render, 2 px shift) must pass,
  which measures the false-rejection rate.
- **Evaluation** in three conditions on the same certified pairs: B0 image + question, B1 question only,
  B2 question + graph JSON. Every call is cached, the replay is offline, and missing responses stay
  **NOT MEASURED**. They are never imputed.
- **Dataset export**: `images/` + `data.jsonl` (evaluation) + `train_llava.jsonl` (single-turn image
  conversations for fine-tuning) + dataset card + SHA-256 checksums.
- **Hosted app** with six tabs, in the order a reviewer would use them: overview, live factory, challenge
  (answer a pair yourself, or test a model with your own key), results, dataset explorer and download,
  method & limits.

Measured results are in **[docs/RESULTS.md](docs/RESULTS.md)**. That file is generated from the showcase by
`scripts/make_report.py`; no number in it is typed by hand.

## Quick start

Requirements: Python 3.11 and [uv](https://docs.astral.sh/uv/) (`pip install uv` works if Homebrew is unavailable).

```bash
make setup
make check        # ruff, mypy --strict, ~110 tests incl. golden images and an app smoke test
make app          # the hosted app, locally on 127.0.0.1:8501
make demo         # 20 candidates → certify → static viewer at runs/demo/index.html
```

No API key is needed for any of these. Blind checks and model scores replay from the committed cache in
`data/cache/`.

## CLI

```bash
uv run groundline generate --grid configs/grid_final.yaml --seed 2026 --out runs/final
uv run groundline certify  --in runs/final --cache data/cache/blind --replay   # drop --replay to call models
uv run groundline inject-defects --in runs/final --n 200
uv run groundline eval --items runs/final/items --cache data/cache/b0 --out runs/final/eval_b0 --baseline b0 --replay
uv run groundline export --in runs/final --out runs/final-dataset
```

Reproduce the full benchmark offline: `make showcase` (about 15 min; writes `runs/showcase` and the slim
`data/showcase` the app ships). Then `uv run python scripts/make_report.py` writes `docs/RESULTS.md`.
To spend API budget filling the cache, run `make collect` (Groq key in `.env`; see
`scripts/collect_showcase_responses.py` for the per-model lanes).

## How it works

```text
seed + grid ──> typed process graph ──> question program + graph-solver answer
                     │
                     ▼
        orthogonal layout + A* routing (crossings = jumps, junctions = dots)
                     │
                     ▼
        one Scene ──> visual PNG (+ seeded style)  and  flat-colour ID buffer
                     │
                     ▼
certificate: unique · visible (pixel round-trip, contrast) · sensitive (minimal-pair twin) · needs the image
                     │
                     ▼
     certified base/twin pair ──> eval B0/B1/B2 (cached, replayable) ──> report, dataset export
```

Twins keep every component in place. State edits keep the whole layout. Topology edits keep the placement
and must reuse ≥ 90% of the routes, or they are rejected. The Q4 twin keeps every pipe cell and swaps the
jump for a dot.

## For evaluators

Where each judging criterion is addressed, and how to check it yourself:

| Criterion | Where to look | Check it |
|---|---|---|
| Working implementation | `src/groundline/` (CLI: generate → certify → inject-defects → eval → report/export), `app/` | `make check`, `make demo`, `make app` |
| Accuracy & validation | `certify/` (solvers, ID-buffer round-trip, contrast, blind check), defect self-test with controls | Results tab §3, [RESULTS.md](docs/RESULTS.md) self-test table |
| Meaningful variation | 8 question types × 5 bins (`configs/families/pid.yaml`), seeded drawing styles, mirrored convention pairs | `configs/grid_final.yaml`, `configs/grid_styles.yaml`, Results tab §1 |
| Originality & engineering | minimal pairs that keep the placement, pixel-audited certificate, cache-replayable eval, [DECISIONS.md](docs/DECISIONS.md) | `tests/property/`, `tests/golden/` |
| Practical impact & clarity | label-quality audit, certified dataset export (eval + fine-tuning JSONL, checksums), pair accuracy, human baseline, BYOK model test | `groundline export`, Results §2, Dataset and Challenge tabs |

Every number in the docs comes from a command: `make showcase` (offline, deterministic) and then
`uv run python scripts/make_report.py`.

## Repository guide

| Path | Contents |
|---|---|
| `src/groundline/` | Generation, rendering, certification, evaluation, export, CLI |
| `src/groundline/service.py`, `app/` | Typed service layer and the Streamlit app |
| `src/groundline/analysis/` | Metrics: Wilson intervals, pair statistics, exact McNemar |
| `configs/` | Difficulty bins, predeclared grids (`grid_final`, `grid_styles`, `grid_q1_pilot`), models |
| `data/cache/` | Committed model-response cache (responses only, never keys) |
| `data/showcase/` | Prebuilt benchmark the app and Docker image ship (built on macOS arm64) |
| `scripts/` | Showcase build, response collection, report, Hugging Face deploy |
| `docs/RESULTS.md` | Generated results |
| `docs/TECHNICAL_OVERVIEW.md`, `docs/DECISIONS.md`, `docs/LIMITATIONS.md` | Design, decisions, known gaps |

## Limits (see docs/LIMITATIONS.md)

- Clean synthetic sheets: not ISA-complete, not reviewed by a P&ID engineer. Styles cover tone, weight, blur
  and noise, but not rotation or handwriting.
- Blind independence is by model family (Qwen and GPT-OSS), both on one gateway (Groq).
- Model results cover the configured models only, within free-tier daily token caps. Anything not collected
  is NOT MEASURED.
- Byte determinism is verified on macOS arm64; Linux renders may differ.

## FAQ

**Why P&ID diagrams?** Connectivity is the hard part of reading engineering drawings, and it has an exact ground
truth: a graph. Valves, junctions versus crossings, flow direction and control loops give eight distinct
reasoning skills on one engine.

**Isn't synthetic data too easy?** The certificate guarantees answerability, not easiness. Difficulty bins scale
size, density, recycles and loops. Styles add tone, blur and noise. The twin shows whether a model used the image.

**Can I add my own model?** Add it to `configs/models.yaml` (any OpenAI-compatible endpoint), then run
`groundline eval`. Responses are cached and replayable. For multiple keys per provider (e.g. several Groq orgs),
set `GROQ_API_KEY`, `GROQ_API_KEY_2`, …; they are used round-robin with failover on daily caps.

**Can I fine-tune on it?** Yes: `train_llava.jsonl` pairs each image with its question and the solver
answer. Split by `pair_id`, never by row: a base and its twin share the question, so splitting a pair leaks
the answer.

**Why are some cells NOT MEASURED?** They have no cached model response yet (free-tier daily caps). Missing
values are reported, never imputed.

## Security

Keys live only in a local, git-ignored `.env`. In the hosted app, bring-your-own-key calls go only to an
allowlist of provider endpoints. Keys are never stored, logged or cached, and those responses never enter
the benchmark. Before publishing the repository, check that no secret is in tracked files **or Git history**.
