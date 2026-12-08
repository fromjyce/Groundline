# Groundline

**A reproducible visual-task factory for P&ID-style process diagrams.**

Groundline generates synthetic piping and instrumentation diagrams (P&IDs), creates questions
about their connectivity, and checks whether each question has visible evidence in the rendered
image. It is an offline-first research prototype for evaluating visual reasoning—not an industrial
P&ID reader, process simulator, or safety system.

## Why Groundline?

A vision model can recognize a valve or vessel and still misunderstand how the components connect.
Groundline focuses on those relationships: it builds a typed process graph, renders that graph as a
diagram, and derives reference answers from graph solvers rather than from the model being tested.
This gives each generated task a traceable source of truth and a path to inspect how it was
validated.

## How it works

```text
Seed + generation config
          |
          v
Typed process graph ──> Question + graph-solver reference answer
          |
          v
Layout and routed diagram geometry
          |
          v
Rendered P&ID + aligned pixel ID buffer
          |
          v
Certification ──> accepted base/twin items or reason-coded rejection
          |
          v
Optional model evaluation ──> cached responses, replay, and reports
```

The image and flat-colour ID buffer are rendered from shared geometry. Certification checks
selected answer, evidence-visibility, and pixel/topology conditions; where implemented, it also
checks that a minimally changed twin changes the answer. Model responses can be cached and replayed
without network calls. A missing response remains **NOT MEASURED** rather than being treated as a
score.

## Hosted prototype

**Live demo:** _<Hugging Face Space URL>_ — no install, no credentials.

- **Live task factory:** pick a question type, difficulty bin and seed; Groundline generates the diagram,
  certifies it in about a second, and shows the solver answer, the pixel ID buffer, every certificate check,
  and the one-edit twin with the changed pixels highlighted. Rejected tasks show their reason code.
- **Test a vision model:** run any vision model on the current base/twin pair with your own API key
  (Groq, OpenRouter, OpenAI or Gemini endpoints only). The key is used for that request and is never
  stored, logged or cached.
- **Benchmark evidence:** the predeclared five-seed Q1 sweep, rebuilt deterministically at deploy time:
  yield by bin, rejection reasons, the certifier defect self-test, and replayed model scores.

Run the same app locally (binds `127.0.0.1:8501`):

```bash
make setup
make app
```

## Quick start

Requirements: Python 3.11 and [uv](https://docs.astral.sh/uv/) (`pip install uv` works if Homebrew is unavailable).

```bash
make setup
make demo
```

Open `runs/demo/index.html` to explore the generated run. The demo generates 20 candidates using a
fixed seed, certifies eligible items, and builds a local viewer; it does not require model API
credentials. **`make demo` replaces the existing `runs/demo` directory.**

Run the project checks with:

```bash
make check
```

## Try the CLI

Generate and certify a fresh run:

```bash
uv run groundline generate \
  --family pid \
  --grid configs/grid_pilot.yaml \
  --n 20 \
  --seed 7 \
  --out runs/my-run

uv run groundline certify --in runs/my-run
uv run groundline viewer --run runs/my-run
```

Open `runs/my-run/index.html`. For reproducibility, keep the seed, grid, renderer version, and
resulting run artifacts together.

### Optional model evaluation

Live evaluation uses the model/provider settings in `configs/models.yaml` and credentials supplied
locally through environment variables or `.env`. Never put API keys in source files, commits, issues,
or screenshots. The offline demo and test suite do not need credentials.

```bash
uv run groundline eval \
  --items runs/my-run/items \
  --models configs/models.yaml \
  --cache runs/my-run/cache \
  --out runs/my-run/eval

uv run groundline report --run runs/my-run/eval
```

Replay only responses already in the cache:

```bash
uv run groundline eval \
  --items runs/my-run/items \
  --models configs/models.yaml \
  --cache runs/my-run/cache \
  --out runs/my-run/replay \
  --replay
```

Replay does not make API calls or fill in missing measurements. It is the recommended way to
reproduce reported evaluation results.

## Current evidence

Results below describe the current documented experiments; they are not broad benchmark claims.

- **Generator v0.1.2 certification sweep** (`make showcase`): 100 Q1 candidates across five predeclared
  seeds; 41 certified base/twin pairs across bins 0–4 (9/10/9/6/7), including 7/20 in bin 4. Every twin is
  now a true minimal pair: same layout, only the toggled valve glyph changes. Thresholds were not relaxed.
  Certification yield is not model accuracy.
- **Historical Groq evaluation, renderer v0.1.0:** 45/82 eligible image items measured, with 23/45
  exact matches (Wilson 95% CI 37.0–65.0%). Among 22 fully measured pairs, the model answered
  `no` for both images and flipped on 0/22 pairs. B1 text-only was not measured.
- **Geometry mutation experiment, renderer v0.1.1:** all applicable tested mutations were rejected.
  This was a positive-only synthetic test over 80 artifacts representing 40 dependent pairs; it
  does not measure false positives or establish general certifier reliability.

The historical model results apply **only to v0.1.0 images**. Model results on v0.1.2 images appear in the
hosted app's Benchmark tab only if they were collected into the committed cache (`data/cache/`); otherwise
they are shown as NOT MEASURED. See [the findings log](docs/findings.md) for experiment details,
denominators, and reproduction commands.

## Scope and limitations

Groundline is currently a prototype with a deliberately narrow evidence base:

- Certified evaluation evidence is focused on Q1 reachability tasks; full Q1–Q8 coverage is not
  complete.
- Model scores on current (v0.1.2) images exist only where collected into `data/cache/`.
- Q8 "reversed convention" is generated as a question but is not yet drawn mirrored, so it is not
  claimed as a convention test.
- Non-boolean blind necessity checks requiring two distinct providers have not been completed.
- No independent P&ID-literate domain review is recorded; synthetic consistency does not establish
  industrial realism.
- The geometry mutation experiment is preliminary and does not establish specificity or the
  specification's general defect-detection target.

These boundaries are part of the results, not claims that the missing validation has been completed.
For the full architecture, evaluation status, and risks, see the
[technical overview](docs/TECHNICAL_OVERVIEW.md) and [limitations](docs/LIMITATIONS.md).

## Repository guide

| Path | Contents |
|---|---|
| `src/groundline/` | Graph/task generation, P&ID rendering, certification, evaluation, and CLI |
| `src/groundline/service.py`, `app/` | Typed service layer and Streamlit UI for the hosted prototype |
| `scripts/` | Showcase build, response collection, Hugging Face deploy |
| `Dockerfile`, `deploy/hf/` | Container image and Space metadata |
| `data/cache/` | Committed model-response cache (responses only, never keys) replayed offline |
| `configs/` | Generation grids and model configuration |
| `tests/` | Unit, property, and golden-image tests |
| `docs/TECHNICAL_OVERVIEW.md` | Architecture, status, evaluation alignment, and demo guidance |
| `docs/findings.md` | Measured results, experiment denominators, and reproduction steps |
| `docs/LIMITATIONS.md` | Known gaps and unvalidated claims |
| `docs/SUBMISSION.md` | Hackathon submission and deck guidance |

## Security

Keep provider credentials local and untracked. Before making a repository public, verify that no
secrets are present in tracked files **or Git history**; removing a key from the latest file version
does not remove it from earlier commits. Revoke and replace any credential that may have been
exposed.
