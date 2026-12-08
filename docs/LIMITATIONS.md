# Limitations

Things not done to spec, or measured weaknesses, with what was done instead. Each entry: date,
what, evidence (command), status.

- 2026-11-19 — **Q2 isolation yield at the bin extremes.** `groundline generate --n 100 --grid
  configs/grid_main.yaml --seed 1` rejected 4/100 items, all `Q2_ISOLATE` with `NO_CANDIDATE` after 12
  graph attempts (b0 sizes 2–4, b4 size 4). Bin-0 sheets are too small to contain a *unique* 2–4 valve
  isolation; any two valves in series make the cut non-unique. Rejects are kept in `rejects/` with
  per-attempt reasons. Options for M2/M3: restrict Q2 sizes per bin, or accept and report the gap.
- 2026-11-19 — **Label size at high bins.** Nominal tag font at 1536 px long side: bin 3 min 8.1 px,
  bin 4 min 7.6 px (2/19 sheets < 8 px; glyph height is smaller than nominal size). SPEC §7.2's
  `min_label_px = 8` check (M2) will reject some bin-3/4 sheets as `LABEL_COLLISION`/`TINY_ELEMENT`
  candidates. Cause: wide band layouts scaled down to 1536 px. Not tuned in M1; measure in the M2 pilot.
- 2026-11-19 — **Not cross-platform byte-identical yet.** Determinism is verified on one machine
  (macOS arm64, Pillow from uv.lock). Pillow's bundled font removes the system-font dependency, but
  FreeType/zlib builds could still differ across platforms; untested.
- 2026-11-19 — `Family` protocol (families/base.py) still imports `Hints` and `Program` from the pid
  family; move them to `families/base.py` before the transit family (Tier 2).
- 2026-12-05 — **Live model evidence is only a narrow smoke test.** One Groq model scored 3/6 on
  three certified Q1 base/twin pairs (bins 0–2), with 0/3 pairs both correct and 0/3 answer-flip
  consistency under the current prompt. The 95% Wilson interval is 18.8–81.2%; this is not a
  representative model estimate; those scores apply to renderer v0.1.0. On a separate
  predeclared five-seed sample, compact-cell renderer v0.1.1 certified 40 Q1 pairs across bins 0–4,
  including 7/20 bin-4 candidates. No model evaluation has been run on the changed v0.1.1 images.
  The three-model M0 comparison and go/no-go remain blocked.
- 2026-12-04 — **Certification scope is partial.** Pixel topology and answer re-solving are exercised
  for the Q1 pilot. Node tags are supplied by the element-role table rather than OCR, arrow direction
  is inferred from pixel centroids, and signal direction uses symbol conventions. These paths need
  broader adversarial tests before treating every P&ID question type as fully certified.
- 2026-12-05 — *Superseded 2026-12-08:* blind necessity was incomplete with one configured model; two
  model families now run (see below). Original note: non-boolean certification needs three text-only
  samples from two distinct sources; with one, those candidates rejected as `NECESSITY_UNTESTED`. The single-model B1 pilot has one response per item and is exploratory,
  not a substitute for that certificate check. Boolean items use the paired opposite-answer
  construction; the live model did not flip its answer on the three tested pairs.
- 2026-12-04 — *Superseded 2026-12-08 (v0.2.0):* twin mutation coverage was partial (Q1, Q5, Q7).
- 2026-12-05 — **No P&ID domain review is recorded.** Generated sheets have not been independently
  reviewed for readability, plausibility, or answerability from the image alone. Synthetic
  self-consistency does not establish industrial realism.
- 2026-12-06 — **Geometry self-test evidence is preliminary.** Controlled mutations were rerendered
  and rejected on every applicable v0.1.1 artifact: pipe merges 80/80, check-valve-arrow deletions
  16/16 (64 not applicable), label overlaps 80/80, junction-dot shrinkage 50/50 (30 not applicable),
  and valve occlusions 80/80. The dedicated label-collision check was first for 24/80 label cases;
  37 were first rejected as `TINY_ELEMENT` and 19 as `OCCLUDED`. Counts are artifact-level: 80
  artifacts form 40 dependent base/twin pairs, not 80 independent samples. This positive-only
  synthetic test does not establish specificity or the SPEC §7.5 general detection target.
- 2026-12-06 — **Independent validation remains unavailable.** Non-boolean necessity still lacks
  three text-only samples from each of two distinct providers, and no independent P&ID-literate
  review has been completed. Do not claim non-boolean necessity or industrial realism is validated.
- 2026-12-05 — **Full pilot and submission packaging remain incomplete.** No representative visual
  accuracy estimate, contamination estimate, set-level blind accuracy, 640-item certified dataset,
  video, or deck has been produced.
- 2026-12-08 — *Resolved in v0.2.0:* Q8 is rendered mirrored (right-to-left) and paired with the standard
  render of the same graph; Q7 signal variants are compared by role prefix and round-trip; Q5 uses a
  placement-preserving drop-one-feed twin; Q2, Q3, Q4 and Q6 have twins. Twin coverage is now Q1–Q8.
- 2026-12-08 — **Twins are rejected, not repaired.** A topology twin that cannot be drawn on the base
  placement (route overlap < 0.90, or a block would grow) is rejected as `TWIN_NOFLIP`. This lowers yield
  for Q2, Q3 and Q7 rather than shipping a re-laid-out, non-minimal pair.
- 2026-12-08 — **Q4 bases are always crossings.** The twin turns the jump into a junction dot at the same
  cell; the reverse edit (dot → jump) is not implemented. Every pair still holds one "no" and one "yes",
  but a base-only subset would be all "no". Crossings within 3 cells of a route end are not asked about
  (the split stub would be too short to see). Flow arrows on the split pipes are re-spaced, so the visual
  diff is the dot plus a few arrowheads, not the dot alone.
- 2026-12-08 — **Blind independence is by model family on one gateway.** Necessity uses Qwen and
  GPT-OSS, both served by Groq. Different training lineages, same provider. A second provider would be
  stronger evidence.
- 2026-12-08 — **B2 (graph JSON) uses one model** (gpt-oss-120b) to stay within the Groq free-tier daily
  request budget; the perception gap B2 − B0 therefore compares two different models and is reported as
  such, not as a same-model gap.
- 2026-12-08 — **The hosted showcase is the macOS build, shipped as data.** Cached model responses are
  keyed by image bytes and Linux byte identity is untested, so the Docker image ships `data/showcase`
  (built on macOS arm64) instead of re-rendering it. Live generation in the container runs on Linux, and
  its bytes may differ from macOS for the same seed.
- 2026-12-08 — **Code review fixes (v0.2.0, after review).** A full code review found and fixed: flow direction
  for pipes drawn without an arrow was taken from node-id order, not pixels (the certifier now reverses each
  such pipe and rejects the item as `ROUNDTRIP_MISMATCH` if the answer changes); jump arcs were held to the
  40 px element minimum instead of the 8 px cue minimum; the blind check read answers more strictly than
  scoring did and kept only the first model of a family; Q7 twins could re-point a signal to an already
  driven valve; Q5 twins could delete a pump with the feed; Q4 twins on lines that cross twice drew a dot at
  one crossing and a jump at the other; the app matched scores and images across runs by item id alone.
- 2026-12-08 — **Open after review.** The arrow-direction reading projects node centres onto the arrow
  heading, which misreads U- and Z-shaped pipes (15 process edges in the showcase). Answers that depend on
  such an edge are rejected, not certified wrongly, so the effect is lower yield, not a wrong label. Some Q4
  junction twins fail `SEP_FAIL` at 1 px on the split halves (layout), and the Q5 twin drops the inlet with
  the highest edge id rather than the bottom-most one, so other inlets can shift ports and the twin is
  rejected. All three lower yield only.
