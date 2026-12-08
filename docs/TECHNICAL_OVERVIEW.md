# Groundline — technical overview and evaluation brief

Status: architecture and evidence summary. **Finals update, 8 Dec 2026, generator v0.2.0:** twins for all
eight question types, a two-family blind check, seeded style variation with a contrast check, negative
controls, dataset export, and a redesigned app. Current measured numbers are in
[RESULTS.md](RESULTS.md), which is generated. Sections below that describe v0.1.x status are kept as history;
where they conflict with RESULTS.md, LIMITATIONS.md (2026-12-08 entries) or DECISIONS.md, those files win.
This document distinguishes implemented behavior from the target design and from measured
results. It is not a claim that the full target benchmark is complete.

## 1. Executive summary

Groundline is an offline-first prototype for the Innodata AI Hackathon's Visual Task Factory
challenge. It generates synthetic P&ID-style process schematics, asks questions about the
relationships shown in each image, derives reference answers from a typed graph, and includes
checks intended to reject ambiguous or visually unsupported tasks before evaluating vision models.

The central design choice is that an evaluated model is not the answer key. Groundline computes an
answer from the source graph and attempts to independently reconstruct the relevant graph from a
pixel-aligned ID buffer, then re-runs the solver. This makes the reference answer auditable and
avoids LLM-based answer verification.

The repository has a working generation engine, Q1 base/twin certification, a first live one-model
Q1 pilot, and a predeclared multi-seed Q1 sweep. A compact-cell renderer update improved certified
yield across the five Q1 bins. The live pilot scored 3/6 exact-match with 0/3 answer-flip consistency,
but used the prior renderer; it is evidence of a model failure mode, not a representative accuracy
estimate for the current renderer. Groundline is **not yet a complete, validated benchmark**:
non-boolean blind checks require another provider, several question types lack twin mutations,
the new renderer has not been evaluated live, and the geometry-level verifier check is positive-only
preliminary evidence.

## 2. Challenge fit and judging

The hackathon brief asks for a reusable pipeline that generates synthetic visual tasks and
independently verified answers, plus a framework that reveals where multimodal models succeed or
struggle. The organizer's published evaluation weights are:

| Criterion | Weight | Groundline evidence to show |
|---|---:|---|
| Working implementation | 25% | Generate a sheet, question, solver answer, certification result, and replay/report path live or from a clean offline run. |
| Accuracy and validation | 25% | Explain graph-derived references and pixel round-trip checks. Show the narrow live pilot with its interval; mark broad model accuracy as unmeasured. |
| Meaningful variation | 20% | Show different graph structures, difficulty bins, question programs, and a minimal-pair example. Do not equate different wording with different reasoning. |
| Originality and engineering | 15% | Determinism, evidence-aware certification, pixel ID buffers, caching/replay, and explicit limitations. |
| Practical impact and clarity | 15% | Explain why visual topology errors matter in process diagrams, show exact scoring, and make the demo understandable. |

These are the criteria from the event information provided for this submission. They are not
Groundline measurements.

The linked [Participant Guide & Technical Specifications](https://docs.google.com/document/d/1dk_C057AJFQsL5UzmNZ1YoQB7AWSml7go0NUrX-UrCM/) also groups judging into implementation/repeatability, validity/validation evidence, and task quality/novelty. It says both tracks submit runnable source, sample outputs, validation evidence, technical explanation, and a walkthrough demo. For **Track 2**, it specifically asks teams to choose their own image family and practical visual problem, then submit their pipeline, generated task outputs, and findings on model strengths and weaknesses.

### Important: do not confuse Track 1 requirements with Track 2

The participant guide contains extensive Track 1 instructions for coding-task factories: choosing
`pallets/click`, `colinhacks/zod`, or `jsoncpp`; using Harbor; creating `task.toml` packages; and
running Harbor `nop`/`oracle` checks in Docker. Those instructions apply to **Track 1**, not
Groundline's **Track 2 Visual Task Factory** entry. The guide does not require Groundline to switch
to one of those code repositories or package its visual questions as Harbor coding tasks.

Groundline should instead demonstrate the Track 2 pipeline, actual generated visual tasks, the
independently derived answers, validation evidence, and—critically—real model evaluation findings.
The Harbor matrix is not a substitute for the pixel/solver validation described here. If the
participant dashboard later shows a Track 2-specific packaging requirement that is not in this
guide, confirm it with the organizers rather than importing Track 1 requirements by assumption.

### Likely evaluator questions

1. Can I run the pipeline from a clean checkout without credentials?
2. Is every reference answer independent of the model being evaluated?
3. Does the image actually contain enough readable evidence to support the answer?
4. Do tasks vary by underlying visual relation and difficulty, not just phrasing?
5. Are results reproducible, cached, and separated from unmeasured outcomes?
6. What is complete today, and what remains a prototype limitation?

The deck and demo should answer these questions in that order. A transparent, narrow claim is
stronger than describing every planned question type as already certified.

### What the demo must prove against the judging criteria

| What the evaluator is looking for | Best evidence in the demo/submission | Current Groundline position |
|---|---|---|
| Implementation and repeatability | Run generation and certification; show the saved task artifacts and the exact offline replay command. | Generation and a narrow Q1 base/twin smoke path work; clean-checkout walkthrough should still be rehearsed. |
| Validity and validation evidence | Show the solver-derived answer, the aligned ID buffer, a passing certificate, a rejection reason, and tests/logs. | Q1 offline evidence and a preliminary geometry-mutant check exist; multi-provider necessity and general defect validation remain incomplete. |
| Task quality, novelty, meaningful variation | Contrast different visual relations and graph structures; show a twin where one visible state change flips the answer. | Several question programs exist, but only a subset has answer-flipping mutation support and certified coverage. |
| Findings on model strengths and weaknesses | Show actual cached responses, score denominators, results by task type/difficulty, and failures. | One narrow Q1 pilot is measured; multi-model and broader task findings remain the largest gap. |
| Practical impact and clarity | Explain why topology/state-reading errors matter in process diagrams; keep the example and limits understandable. | Application story is available; avoid implying industrial deployment or safety validation. |

The participant guide and event overview describe judging at different levels of detail. The event
overview provides the five weighted categories above; the participant guide gives broader
implementation, validity, and task-quality groupings. The safest strategy is to provide evidence
for both, especially runnable repeatability, validation, and genuine model findings.

## 3. User-facing problem and proposed solution

Vision models can identify objects in an image while still misreading the relationships between
them. A P&ID makes those relationships explicit through process lines, direction arrows, valve
states, junctions, crossings, instruments, and control signals. A useful evaluation task therefore
needs more than an image caption or an answer that another model judges.

Groundline aims to provide:

- **Controlled task generation:** sample a typed graph with known topology and state.
- **Visual rendering:** render that graph into a schematic at a specified pixel size.
- **Independent reference answers:** compile questions into solver programs over the graph.
- **Evidence validation:** use a second, flat-colour ID rendering of the same geometry to check
  visibility and reconstruct topology from pixels.
- **Sensitivity checks:** pair a base item with a minimally edited twin whose answer changes.
- **Reproducible evaluation:** cache model calls and support offline replay without inventing scores.

The intended application is reliable measurement of visual reasoning over process connectivity.
The current prototype is a synthetic evaluation tool; it is not a safety system, process simulator,
or validated industrial P&ID reader.

## 4. End-to-end data flow

```text
YAML config + seed
        |
        v
P&ID grammar sampler ----------> typed ProcessGraph
        |                              |
        v                              v
grid placement + orthogonal router   question program + graph solver
        |                              |
        +----------> Scene <-----------+
                       |
             +---------+---------+
             v                   v
       visual PNG          ID buffer PNG
             |                   |
             +------ Candidate --+
                       |
                 certification
        uniqueness / sufficiency / necessity / sensitivity
                       |
             certified Item + twin
                       |
          model adapter + response cache
                       |
              parse / exact score
                       |
               metrics / report
```

### Step-by-step

1. **Configuration and randomness.** The CLI loads a family grid and difficulty vectors. Generation
   uses explicit NumPy random generators seeded from the run inputs and item coordinates. Items
   receive deterministic identifiers and hashes.
2. **Graph sampling.** The P&ID grammar creates source, equipment, valve, instrument, controller,
   sink, and tee nodes, along with directed process and signal edges. The graph records valve state
   and tags.
3. **Layout and routing.** Layer placement arranges nodes on a grid; an A* router creates
   orthogonal routes and records crossings. A route failure is retried and ultimately becomes a
   reason-coded reject rather than a silently malformed candidate.
4. **Question compilation.** A question program selects a target satisfying its balance or
   uniqueness constraints. It records the typed answer, canonical solver program, and evidence
   references. Answers come from graph solvers, not model output.
5. **Scene rendering.** A shared Scene contains geometric primitives and element-role metadata.
   Pillow renders the visual image and the flat ID buffer from that geometry. SVG is an export for
   inspection. A candidate is stored separately from a certified item.
6. **Certification.** The certifier checks answer consistency, pixel visibility and selected
   geometry conditions, then attempts a mutation and re-certification of the twin. Only passing
   base/twin artifacts are placed in `items/`; failures go to `rejects/`.
7. **Evaluation.** The adapter sends the prompt and image at the configured render size. Responses
   are cached by provider/model/prompt/image/parameters. The parser reads the final `ANSWER:` line
   and exact typed scoring compares the response to the solver answer.
8. **Replay and reporting.** Replay uses cached responses only. A missing response is represented as
   `NOT MEASURED`; it is not converted into a fabricated score.

### Current module architecture

The implementation is organized around a pure generation/certification core, with CLI and I/O
modules owning filesystem and network side effects:

| Area | Main modules | Responsibility and current boundary |
|---|---|---|
| Core contracts | `core/schemas.py`, `core/rng.py`, `core/hashing.py`, `core/errors.py` | Frozen Pydantic artifacts, deterministic random streams, stable hashes, and reason-coded failures. |
| Family and task generation | `families/base.py`, `families/pid/grammar.py`, `families/pid/questions.py`, `families/pid/mutations.py` | Family protocol plus P&ID graph sampling, Q1–Q6 question compilation, and available graph mutations. The protocol is a reuse boundary; a second family is not implemented. |
| Graph reasoning | `graph/solvers.py`, `families/pid/answers.py` | Deterministic solvers produce typed answers from graph structure and state, independent of evaluated models. |
| Layout and routing | `families/pid/layout.py`, `layout/grid.py`, `layout/router.py` | Place graph nodes and route orthogonal connections; bounded routing retries surface failures rather than silently accepting broken layouts. |
| Scene and rendering | `families/pid/scene.py`, `families/pid/symbols.py`, `families/pid/legend.py`, `render/geometry.py`, `render/raster.py`, `render/idbuffer.py`, `render/svg.py` | Build shared geometry, then emit the visual PNG, flat-colour ID buffer, and SVG inspection artifact. |
| Certification | `certify/uniqueness.py`, `sufficiency.py`, `pixelgraph.py`, `necessity.py`, `sensitivity.py`, `certificate.py`, `defects.py` | Check answer uniqueness, evidence visibility and pixel round-trip, blind necessity responses, answer-flipping twins, and controlled geometry mutations. The mutation check is preliminary, positive-only evidence, not proof of the SPEC target. |
| Model evaluation | `eval/prompts.py`, `parse.py`, `score.py`, `cache.py`; `adapters/*` | Build typed prompts, parse the final answer line, exact-score responses, hash/cache calls, and route to OpenAI-compatible, Anthropic, or Google adapters. Only one Groq model is configured for this run. |
| CLI and persistence | `cli.py`, `io/config.py`, `io/env.py`, `io/store.py`, `io/manual_log.py` | CLI orchestration; YAML and local `.env` loading; deterministic JSON/image artifact writes; manual intervention logging. Network and disk effects are kept out of the pure generator. |
| Analysis and demo | `analysis/metrics.py`, `io/viewer.py`, `cli.py report` | Wilson accuracy intervals, qtype/bin accuracy summaries, a static interactive run viewer, and a basic HTML/JSON report. Full curves, D50 fitting, pair statistics, and perception-gap analysis are not implemented. |

The current runtime artifact layout for a run is:

```text
runs/<run-id>/
  manifest.json
  candidates/<item-id>/{candidate.json,image.png,idbuf.png,scene.svg}
  items/<item-id>/{item.json,image.png,idbuf.png}
  rejects/<item-id>.json
  cache/                         # response JSON keyed by model/prompt/image/parameters
  scores.json
  metrics.json
  report.html
  index.html                     # offline interactive viewer
```

The `items/` directory is intended to contain only certified base/twin artifacts. The checked-in
`runs/demo` snapshot predates the latest live-pilot workflow and may contain stale certificate
state; use a fresh output directory and current code when reproducing certification.

### Current CLI workflow

```bash
uv run groundline generate --family pid --grid configs/grid_pilot.yaml --n 20 --seed 7 --out runs/<fresh-run>
uv run groundline certify --in runs/<fresh-run>
uv run groundline viewer --run runs/<fresh-run>
uv run groundline eval --items runs/<fresh-run>/items --models configs/models.yaml --cache runs/<fresh-run>/cache --out runs/<fresh-run>
uv run groundline report --run runs/<fresh-run>
uv run groundline eval --items runs/<fresh-run>/items --models configs/models.yaml --cache runs/<fresh-run>/cache --out runs/<fresh-run> --replay
```

`generate`, `certify`, `viewer`, `eval`, `report`, `log-manual`, and `inject-defects` have CLI paths.
`inject-defects` mutates scene geometry, rerenders the ID buffer, reruns sufficiency checks, and
writes per-defect rejection reasons, misses, applicability counts, and intervals. Run outputs under
`runs/` are ignored by Git; commit only deliberately selected public sample artifacts after checking
that they contain no secrets.

## 5. Technical design

### 5.1 Data model and deterministic artifacts

Pydantic frozen schemas define graph, layout, scene, question, candidate, certificate, and item
artifacts. Tuples and sorted output are used to make serialization stable. The item hash includes
the generator version, canonical configuration, seed, and rendered PNG bytes.

The run store separates:

- `candidates/`: generated but uncertified data;
- `items/`: certified base and twin artifacts only;
- `rejects/`: reason-coded generation or certification failures;
- cache files and run-level outputs such as manifests, scores, and metrics.

Determinism is intended for the same generator version, configuration, and seed. Cross-platform
byte identity has not been demonstrated; the documented check is on macOS arm64.

### 5.2 P&ID generation

The sampler builds a plausible process topology, not a physical process simulation. The main train
contains a source, valves, a pump, units, and a sink. Additional feeds, bypasses, drains, recycles,
instruments, and control loops are selected using difficulty parameters. Numeric tags are sampled
rather than assigned sequentially to discourage shortcuts based on tag ordering.

The configured grid has five difficulty bins and an eight-question target in the specification.
The current P&ID question compiler implements Q1–Q7: reachability, isolation, upstream instrument,
junction connectivity, inlet count, path sequence, and control-valve actuation. Q8 is generated as a
path question but is not yet rendered mirrored, so it is not a convention test (see LIMITATIONS). Even for Q1–Q6,
the existence of a question program does **not** mean its full certificate or twin-mutation path is
complete.

### 5.3 Questions and solver answers

The question compiler attaches a canonical program and typed answer from graph solvers. The current
Q1–Q6 programs cover:

- reachability under valve and check-valve rules;
- minimum valve cuts for isolation;
- first upstream instrument under a uniqueness condition;
- whether lines connect through tees;
- number of process inlets; and
- unique directed path.

The solver answer is attached to the Question artifact and is re-derived during uniqueness and
round-trip checks. Model responses are used only for evaluation, never as the reference answer.

### 5.4 Rendering and pixel evidence

One Scene geometry drives both the visual render and the ID buffer. In the ID buffer, element IDs
are encoded as flat colours without anti-aliasing. A role table links each ID to its semantic role
and graph reference. This lets the certifier measure which evidence pixels survive rasterization
and identify which drawn elements touch.

The reconstruction path is designed to consume the ID pixels and role metadata rather than the
source ProcessGraph. The current implementation also has known limitations: tags come from
role metadata rather than OCR, arrow direction is inferred from pixel geometry, and signal
direction uses symbol conventions. These are engineering checks on a generated representation,
not proof that an arbitrary vision model will perceive it correctly.

### 5.5 Certification checks

The intended certificate is an ordered set of checks:

1. **Uniqueness:** the solver yields the candidate's single legal answer.
2. **Sufficiency:** evidence elements pass visibility, separation, label, and cue checks; topology
   reconstructed from the ID buffer yields the same answer when re-solved.
3. **Necessity:** text-only blind models do not reliably answer from wording alone. Boolean items
   instead rely on identical question text with opposite-answer twins.
4. **Sensitivity:** a minimal change to the graph flips the answer and the twin itself passes the
   required checks.

In the current working path, Q1 base/twin certification has an offline smoke test and a narrow
live-evaluation dataset. Boolean Q1 necessity is inferred from identical question text paired with
opposite certified answers; this does not establish that the evaluated vision model uses the image.
For non-boolean candidates, `certify` only requests blind samples when at least two distinct
providers are configured; otherwise necessity fails as `NECESSITY_UNTESTED`. Multi-provider blind
necessity and full mutation coverage remain incomplete. A geometry-mutation experiment now tests
five defects by mutating scene primitives, rerendering, and rerunning sufficiency. It is a synthetic,
positive-only smoke test; details and observed misses are in [findings.md](./findings.md). Do not
present the entire four-part certificate as complete across all question types.

### 5.6 Evaluation and scoring

Model prompts include the question and a typed answer-format instruction. The parser uses the last
`ANSWER:` line. Scoring is exact match for booleans, integers, tags, tag sets, and ordered tag
sequences. For isolation, a set missing a valve is wrong. The implementation has baseline choices
and reporting foundations, but a full baseline study and benchmark report are not complete.

Model-call caching and replay are important both for cost control and for judge reproducibility.
The current configured model file contains one Groq model entry; the repository also contains
adapter code for other providers. Cache keys include provider, model, prompt, image bytes, and
parameters. The current score artifact records measured status, exact correctness, parse-failure
status, task type/bin, and the response. The report writes Wilson 95% accuracy intervals, accuracy
by qtype/bin, measured count, and parse-failure count/rate. It does not yet calculate pair
consistency, McNemar tests, D50, cost/latency summaries, or the perception gap. The B0 visual and
B1 text-only paths are exercised; B2 graph-as-text exists in the CLI. B3/B4 are accepted CLI option
values but do not yet have their specified two-stage or human-study behavior. No API credentials
should be committed or pasted into a public submission.

## 6. Current results and what they mean

### Offline pilot

The repository's recorded pilot reports 20 generated candidates at seed 7, with three Q1 base
candidates certified and their three opposite-answer twins stored: six certified artifacts total.
The other 17 candidates were rejected for `NECESSITY_UNTESTED`, `TINY_ELEMENT`, or
`LABEL_COLLISION`. Replay wrote six score records, each unmeasured, so accuracy and its confidence
interval are null rather than zero or an invented value.

Reproduce the documented offline path with:

```bash
uv run groundline generate --family pid --grid configs/grid_pilot.yaml --n 20 --seed 7 --out runs/offline-pilot-20261205
uv run groundline certify --in runs/offline-pilot-20261205
uv run groundline viewer --run runs/offline-pilot-20261205
uv run groundline eval --items runs/offline-pilot-20261205/items --models configs/models.yaml --cache runs/offline-pilot-20261205/cache --out runs/offline-pilot-20261205 --replay
uv run groundline report --run runs/offline-pilot-20261205
```

This pilot demonstrates that a narrow offline path can produce candidates, certify some Q1
base/twin pairs, and preserve the absence of model measurements. It does **not** measure offline
visual model accuracy, model headroom, spec-compliant blind accuracy, contamination, or the full
benchmark's certified yield.

### Live one-model pilot

A fresh seed-7, 20-candidate run certified three Q1 base items and their three opposite-answer
twins. The configured Groq model was evaluated on all six artifacts at 1536 px. Under the current
answer-only prompt it scored 3/6 (50.0%; Wilson 95% CI 18.8–81.2%), with no parse failures. It
answered `no` for both members of all three pairs: pair accuracy was 0/3 and answer-flip
consistency was 0/3. The B1 text-only baseline also scored 3/6 and 0/3 pair accuracy, as expected
when each identical question is paired with opposite answers. This baseline used only one sample
per item and does not satisfy the two-provider necessity test.

The sample is limited to one model, one qtype, bins 0–2, and three pairs. It cannot support an M0
go/no-go decision, model ranking, or broad accuracy claim. Prompt variations on the same six items
changed both parse-failure rate and accuracy; the result table in [findings.md](./findings.md)
records those experiments and identifies the current prompt as the primary run.

### Expanded predeclared Q1 sweep — renderer v0.1.0

The fixed Q1 grid was attempted across five seeds and all five bins: 100/100 candidates generated,
41 base/twin pairs certified, and 82 artifacts eligible. No bin-4 item passed certification. The
Groq visual baseline has 45/82 measured artifacts (23/45 exact match; Wilson 95% CI 37.0–65.0%);
the remaining 37 are explicitly unmeasured after provider token-quota throttling. On the 22 fully
measured pairs, the model answered `no` for both members, with 0/22 both-correct pairs and 0/22
answer flips. B1 text-only was not measured for this sweep. The interrupted measured subset is
descriptive only; it is not the predeclared complete comparison or a representative accuracy
estimate. Those calls used renderer v0.1.0 and must not be attributed to v0.1.1 images. See
[findings.md](./findings.md) for counts, bin coverage, cache location, and replay.

### Compact-cell renderer v0.1.1

The original 100-candidate sample certified no bin-4 pairs. To address undersized labels and
evidence cues without weakening the certifier, the renderer's cell unit was reduced from 16 to 12
and pipe stroke adjusted proportionally; rendering remains at 1536 px and certificate thresholds
are unchanged. Re-running the same five seeds generated all 100 candidates and certified 40
base/twin pairs across bins 0–4: 9, 10, 8, 6, and 7 pairs respectively. In bin 4, 7/20 candidates
now certify, versus 0/20 before the change. These are certification-yield results, not a model
accuracy result. Because the images changed, v0.1.0 cached model responses cannot be replayed as
v0.1.1 evaluations.

The judge-facing demo uses a separate 64-candidate selection that certified 16 Q1 pairs, including
one bin-4 pair. Its dashboard displays eight pairs. These counts are not the full five-seed sweep;
live scores on the v0.1.1 images remain `NOT MEASURED`.

Reproduction commands and all measured cells are recorded in [findings.md](./findings.md). The run
and response cache are local, git-ignored artifacts; the key is not stored with them.

### Engineering checks

On 6 Dec 2026, `make check` passed Ruff, formatting, strict mypy, and 78 tests, with 91.27% total
coverage. The renderer update also regenerated only the three affected golden ID-buffer snapshots.
The report HTML labels measured response count, accuracy, and parse failures:

```bash
make check
```

This is evidence that the checked-in suite passes on the current environment. It is not evidence
that every generated item is valid or every spec acceptance criterion is complete.

### Results status table

| Measurement | Status | How to describe it |
|---|---|---|
| Candidate generation and deterministic serialization | Implemented and tested; documented deterministic run is on one platform | State the exact seed/config and platform limitation. |
| Q1 base/twin certification smoke path | Demonstrated in the recorded offline pilot | Describe as a pilot, not full coverage. |
| Live visual-model pilot | **Exploratory: 3/6 Q1 items** | Report the n=6 and wide 18.8–81.2% CI; do not generalize or rank models. |
| Expanded predeclared Q1 pilot, v0.1.0 | **Partial: 45/82 B0 artifacts; B1 NOT MEASURED** | Report the 37 unmeasured responses and quota stop; this result applies to prior-renderer images. |
| Compact-cell Q1 certification, v0.1.1 | **40/100 base/twin pairs across all bins** | Report yield by bin; live model performance on these images is not measured. |
| M0 three-model headroom comparison | **NOT MEASURED** | No go/no-go conclusion is supported. |
| Two-provider blind necessity results | **NOT MEASURED** | Non-boolean blind certification remains incomplete. |
| Independent P&ID domain review | **NOT COMPLETED** | Synthetic self-consistency does not establish industrial readability, plausibility, or answerability. |
| Controlled geometry-mutation rejection check | **PRELIMINARY** | No applicable mutation was missed, but 80 artifacts represent 40 dependent pairs, not 80 independent pairs. See counts and first-check reasons below; no false-positive controls or general SPEC-target claim. |
| Full Q1–Q8 certified dataset / full grid | **NOT COMPLETE** | The main grid is a configuration target, not a delivered result. |
| Full accuracy-by-difficulty curves, D50, and perception gap | **NOT MEASURED** | The partial v0.1.0 run has 22 fully measured pairs; v0.1.1 has no model scores. |

No live model score should appear in the deck unless it is generated from a recorded response cache,
reproduces under replay, and is accompanied by its sample definition and uncertainty.

### Geometry mutation results

The v0.1.1 geometry experiment mutated certified scenes, rerendered their ID buffers, and ran the
normal certifier. A rejection may come from a different check than the one the mutation was designed
to target:

| Mutation | Rejected / eligible | Expected check fired first | Misses | Not applicable | Item-level Wilson 95% CI |
|---|---:|---:|---:|---:|---:|
| Pipe merge | 80/80 | 80 | 0 | 0 | 95.4–100.0% |
| Check-valve arrow deletion | 16/16 | 16 | 0 | 64 | 80.6–100.0% |
| Label overlap | 80/80 | 24 | 0 | 0 | 95.4–100.0% |
| Junction-dot shrink | 50/50 | 50 | 0 | 30 | 92.9–100.0% |
| Valve occlusion | 80/80 | 80 | 0 | 0 | 95.4–100.0% |

For label overlap, the remaining 56 rejections occurred earlier as `TINY_ELEMENT` (37) or
`OCCLUDED` (19), rather than `LABEL_COLLISION`. Arrow deletion and junction-dot shrink were not
applicable when those features were absent. Denominators and intervals count individual artifacts;
the 80 artifacts are 40 dependent base/twin pairs, not 80 independent samples. This is a
positive-only synthetic stress test and does not establish specificity or the SPEC's general
defect-detection target.

## 7. Challenges, risks, and mitigations

| Risk or challenge | Why it matters | Current response / honest mitigation |
|---|---|---|
| Incomplete live model sample | Only 45/82 eligible Q1 v0.1.0 artifacts were measured before provider throttling; v0.1.1 images are unmeasured. | Preserve cache/replay, report renderer version with results, and do not transfer scores between image versions. |
| Incomplete blind necessity | Text may reveal the answer for non-boolean questions; otherwise image dependence is not established. | Do not claim necessity is proven for those items. Add a second provider and three cached text-only samples per provider before certifying them. |
| Partial twin mutation set | Many question types cannot demonstrate answer sensitivity through a certified minimal pair. | Keep the demonstrated claim to Q1; implement and property-test additional mutations only if time permits. |
| Geometry self-test is positive-only | Controlled mutation rejection does not test false positives, and base/twin artifacts are dependent; label overlaps are often rejected by visibility checks before the label check. | Report per-defect counts, expected-check matches, applicability, and limits; do not claim the SPEC target. |
| Small labels and dense layouts | A visually valid graph may render with unreadable or occluded evidence. | Treat rejections as meaningful quality control; inspect representative high-bin sheets and report yield/reasons. |
| Reconstruction uses metadata for tags | The round-trip is not OCR and cannot validate text recognition. | Describe it as topology reconstruction with role metadata; do not call it full visual understanding or end-to-end OCR validation. |
| Synthetic diagrams may not match field drawings | Results may not transfer to noisy or non-standard industrial documents. | State the scope: clean generated P&ID-style schematics, not full ISA coverage, scan noise, or real-world deployment. |
| One-platform determinism evidence | Raster libraries and compression can differ across platforms. | Pin dependencies and platform for the demo; state cross-platform byte identity is untested. |
| Credentials and model budget | Leaked keys are a security and cost risk; unbounded calls can exhaust budget. | Use local environment variables, never commit `.env`, use small batches, and verify cache reuse. |
| Deadline-driven scope pressure | Overstating incomplete capabilities harms trust and can create a brittle demo. | Prioritize a clean, reproducible Q1 demonstration, accurate scope statements, and submission assets over adding unvalidated question types. |

## 8. How to strengthen the solution before evaluation

### Priority 1 — Make the demonstrated slice undeniable

- Run the offline demo from a clean checkout and confirm generation, certification, viewer, replay,
  and report all complete.
- Choose a base item and twin that show a single visible change and opposite answers. Put the
  question, answer key, certificate summary, and image side-by-side in the demo.
- Show one rejection and its machine-readable reason. This demonstrates that the certifier can
  reject candidates rather than merely labeling all outputs valid.
- Keep claims narrow: current strong evidence is the deterministic generation foundation and Q1
  offline base/twin path.

### Priority 2 — Produce a small real evaluation if authorized credentials are available

- Use only authorized model/API access; do not put credentials in the repository or chat.
- The v0.1.0 predeclared Q1 sweep has 82 eligible artifacts, but provider throttling stopped the
  visual run at 45. The v0.1.1 images have no model scores; evaluate them separately when authorized
  provider capacity is available, then complete B1 independently.
- Cache every response. Re-run with `--replay` and confirm identical score records and metrics.
- Report the denominator, question types, bins, parse failures, accuracy, and confidence interval.
  Keep missing cells as `NOT MEASURED`.
- Do not infer the benchmark's overall difficulty or model ranking from a tiny Q1-only sample.

If broader live access is unavailable, submit the narrow measured pilot with its denominator and
uncertainty, and clearly state that the full model matrix remains unmeasured. A transparent
prototype is preferable to fabricated results.

### Priority 3 — Validate claims and artifact hygiene

- Inspect the exact images and ID buffers used in the demo, not only the HTML or graph JSON.
- Ensure item certificates, image dimensions, question text, and replay cache match.
- Confirm generated output is reproducible with the documented commands.
- Verify public repository history contains no keys or local `.env` values.
- Make the README and submission brief match the implementation status in this document.

### Priority 4 — Only then expand coverage

If time remains, the highest-value completeness tasks are: measure model performance on v0.1.1
images; complete a second-provider blind check; obtain a P&ID-literate domain review; and add tested
answer-flipping mutations for more question types. Compact-cell rendering improved bin-4 yield
without changing certificate thresholds. The geometry self-test remains positive-only. Avoid
claiming Q1–Q8 coverage until each type passes its own end-to-end acceptance checks.

## 9. Recommended demo narrative

Target a short, clear walkthrough:

1. **Problem:** a model can recognize symbols yet still misunderstand connectivity.
2. **Generate:** show the seed/config and resulting P&ID image.
3. **Question and independent answer:** show the question and graph-solver reference answer.
4. **Pixel audit:** show the matching ID buffer and explain evidence visibility plus round-trip
   reconstruction in plain language.
5. **Twin:** show the minimally changed image and the flipped answer.
6. **Evaluate/replay:** show how a response is parsed and scored; if no model response exists, show
   `NOT MEASURED`, not a simulated score.
7. **Limitations:** state the partial question coverage, missing live comparisons, and next
   validation steps.

Avoid spending demo time on implementation details before the audience sees one complete item
through the pipeline.

### Suggested five-minute video timing

- **0:00–0:25 — Problem and application.** Explain that the target is process connectivity/state
  reading, not generic image description, and why a missed connection or valve state matters to
  diagram interpretation.
- **0:25–1:00 — Generate.** Run or show the exact deterministic generation command and open the
  resulting schematic. Name the seed/config so it is reproducible.
- **1:00–2:10 — Verify the task.** Show the question, graph-solver reference answer, ID buffer, and
  certificate checks. State what is reconstructed from pixels and what currently comes from role
  metadata.
- **2:10–2:55 — Show variation and sensitivity.** Compare a base item to its Q1 twin; point out the
  one state change and demonstrate that the answer flips. Show another distinct question/graph only
  if it is actually generated and validated.
- **2:55–3:45 — Show model evidence.** Open the historical v0.1.0 Groq pilot: 3/6 exact-match,
  18.8–81.2% Wilson interval, and 0/3 twin answer flips. Point out that the model answered `no`
  for both images and that these are not v0.1.1 results.
- **3:45–4:25 — Show certifier stress test.** Report the v0.1.1 positive-only geometry mutations:
  no misses among applicable mutations, but only 24/80 label cases were first caught by the
  dedicated label check. Do not present this as general reliability.
- **4:25–5:00 — Reproduce and disclose gaps.** Show cache/replay or `make check`; say that v0.1.1
  live scores, a second-provider check, and domain review are not measured.

The historical pilot provides real but weak model evidence for v0.1.0. Keep it separate from the
v0.1.1 certification-yield demo. The current model-performance gap remains: no live responses have
been collected on the updated images, and the sample is limited to Q1. Neither run supports broad
claims about model capability or strengths across question types.

## 10. Recommended solution deck

Use the organizer's supplied deck template if one is required. Keep slides visual, use readable
screenshots, and place the command or artifact source next to every result. A compact 8-slide story:

1. **Title and one-line claim** — Groundline, Visual Task Factory, team, and what it produces.
2. **Problem** — object recognition is not relationship understanding; show a small P&ID example.
3. **Solution / pipeline** — graph → layout → image + ID buffer → verified question → model score.
4. **Why the answer is trustworthy** — source solver answer, pixel-only topology round trip,
   certification checks, and what role metadata currently supplies.
5. **Live walkthrough / example** — one base item, its question, answer, certificate result, and
   the visible twin change.
6. **Variation and engineering** — graph/question variation, difficulty configuration,
   deterministic generation, cache/replay; distinguish implemented from planned.
7. **Results and validation** — the offline pilot, narrow live result with sample size/interval, and
   `make check` evidence with commands. Label the broader model matrix **NOT MEASURED**.
8. **Limitations, risks, next steps, and impact** — clear scope, validation gaps, why more reliable
   visual reasoning tests matter, and the next validation milestone.

If the organizer template provides a different slide count, preserve this narrative and combine
slides rather than shrinking text. Prefer original generated diagrams, the actual ID buffer,
pipeline diagrams, and concise tables over decorative stock imagery. Do not show credentials,
placeholder accuracy charts, or future capabilities as completed features.

## 11. Submission claims checklist

- [ ] Describe Groundline as an offline-first **prototype**, not a completed full benchmark.
- [ ] State that answers are derived by graph solvers and not by an LLM/VLM.
- [ ] Explain the ID buffer and pixel round-trip without claiming OCR validation.
- [ ] Identify Q1 base/twin certification as the demonstrated narrow path.
- [ ] Label the live pilot as exploratory; mark two-provider blind checks, defect rates, and full-grid results `NOT MEASURED` or incomplete.
- [ ] Include exact reproduction commands next to results.
- [ ] Use only public-safe repository content; keep credentials local.
- [ ] Link the demo and deck, verify both open for evaluators, and test the repository instructions.

## 12. Sources of truth

- [SPEC.md](./SPEC.md) — intended behavior and acceptance criteria.
- [CLAUDE.md](./CLAUDE.md) — engineering and integrity requirements.
- [findings.md](./findings.md) — offline and live pilot results, plus the wider unmeasured metrics.
- [LIMITATIONS.md](./LIMITATIONS.md) — known gaps and risks.
- [TRACKER.md](./TRACKER.md) — implementation status.
- [SUBMISSION.md](./SUBMISSION.md) — portal field drafts and packaging checklist.
- [Participant Guide & Technical Specifications](https://docs.google.com/document/d/1dk_C057AJFQsL5UzmNZ1YoQB7AWSml7go0NUrX-UrCM/) — organizer guide; distinguish its Track 1 Harbor section from the Track 2 Visual Task Factory requirements.
