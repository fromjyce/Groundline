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
  representative model estimate. A later predeclared five-seed sweep produced 41 certified pairs
  across bins 0–3, but none in bin 4. The expanded B0 run stopped at 45/82 measured artifacts
  because of provider token throttling; B1 was not measured, and the 22 complete pairs showed 0
  answer flips and 0 both-correct pairs. See `docs/findings.md` for the partial results and replay.
  The three-model M0 comparison and go/no-go remain blocked.
- 2026-12-04 — **Certification scope is partial.** Pixel topology and answer re-solving are exercised
  for the Q1 pilot. Node tags are supplied by the element-role table rather than OCR, arrow direction
  is inferred from pixel centroids, and signal direction uses symbol conventions. These paths need
  broader adversarial tests before treating every P&ID question type as fully certified.
- 2026-12-05 — **Blind necessity is incomplete.** Non-boolean certification needs three text-only
  samples from two distinct providers. Only one provider is configured, so those candidates reject
  as `NECESSITY_UNTESTED`. The single-model B1 pilot has one response per item and is exploratory,
  not a substitute for that certificate check. Boolean items use the paired opposite-answer
  construction; the live model did not flip its answer on the three tested pairs.
- 2026-12-04 — **Twin mutation coverage is partial.** Q1, Q5, and Q7 have mutations; Q2, Q3, Q4, Q6,
  and Q8 do not yet have answer-flipping mutation implementations and therefore cannot be certified
  through the full twin requirement.
- 2026-12-05 — **No P&ID domain review is recorded.** Generated sheets have not been independently
  reviewed for readability, plausibility, or answerability from the image alone. Synthetic
  self-consistency does not establish industrial realism.
- 2026-12-05 — **Geometry self-test evidence is preliminary.** Controlled scene mutations were
  rerendered and rejected on 82/82 eligible certified artifacts for pipe merges, label overlaps, and
  valve occlusions; check-valve-arrow deletion and junction-dot shrinkage were not applicable to
  many items. Most label-overlap rejections were reported by visibility checks rather than the
  dedicated label-collision check. The positive-only, paired synthetic sample does not establish
  specificity or the SPEC §7.5 general detection target.
- 2026-12-05 — **Full pilot and submission packaging remain incomplete.** No representative visual
  accuracy estimate, contamination estimate, set-level blind accuracy, 640-item certified dataset,
  video, or deck has been produced.
