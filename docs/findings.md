# Findings

## Offline Q1 pilot

- 20/20 candidates generated at seed `7`; 3 Q1 base candidates certified with opposite-answer
  twins (bins 0, 1, and 2), for 6 certified item artifacts total.
- Reproduced on 2026-12-05 with this offline command sequence:

  ```bash
  uv run groundline generate --family pid --grid configs/grid_pilot.yaml --n 20 --seed 7 --out /tmp/groundline-judge-readiness-20261205
  uv run groundline certify --in /tmp/groundline-judge-readiness-20261205
  uv run groundline viewer --run /tmp/groundline-judge-readiness-20261205
  uv run groundline eval --items /tmp/groundline-judge-readiness-20261205/items --models configs/models.yaml --cache /tmp/groundline-judge-readiness-20261205/cache --out /tmp/groundline-judge-readiness-20261205 --replay
  uv run groundline report --run /tmp/groundline-judge-readiness-20261205
  ```

- Replay produced 6 score records, all `measured: false`; accuracy and its confidence interval are
  both `null`. This confirms missing responses are not converted into fabricated scores.
- The 17 non-certified candidates were rejected for `NECESSITY_UNTESTED` (9), `TINY_ELEMENT` (5),
  or `LABEL_COLLISION` (3). These are rejection reasons, not measured model failures.
- Visual and ID-buffer outputs for five bins were inspected after the signal-port rendering change.
- The latest `make check` (2026-12-06) passed Ruff, formatting, strict mypy, and 78 tests, with
  91.27% total coverage.

## Live Groq pilot

A fresh run was generated and certified with the current code; the old ignored `runs/demo` snapshot
was not used because it contains legacy certificate artifacts. The fresh run produced 20 candidates,
3 certified Q1 base items with opposite-answer twins (6 certified artifacts), and 17 rejects:
9 `NECESSITY_UNTESTED`, 5 `TINY_ELEMENT`, and 3 `LABEL_COLLISION`.

The configured Groq model (`groq-qwen3.8-27b`) was evaluated at the certified 1536 px image size:

| Baseline | Exact match | Wilson 95% CI | Parse failures | Both pair members correct | Answer-flip consistency |
|---|---:|---:|---:|---:|---:|
| B0 visual | 3/6 (50.0%) | 18.8–81.2% | 0/6 | 0/3 | 0/3 |
| B1 text-only | 3/6 (50.0%) | 18.8–81.2% | 0/6 | 0/3 | 0/3 |

This is only Q1 reachability, bins 0–2, three minimal pairs, one model, and one sample per item.
The model returned the same `no` answer for both members of every pair in the final prompt run;
the visual pilot therefore did not demonstrate sensitivity to the image changes. These numbers
are an exploratory smoke test, not an M0 headroom result or a model ranking. The B1 run is also
not a necessity certificate: it has neither three samples per item nor a second provider.

Prompt-format experiments on the same six items produced different scores and are not independent
measurements: the original prompt yielded 3/6 with 3 parse failures; a concise-reasoning prompt
yielded 4/6 with 1 parse failure; the current answer-only prompt yielded 3/6 with none. The current
prompt and 1024-token output ceiling are used for the table above. Parse failures are now written
explicitly to each score row and summarized in `metrics.json`.

Reproduce on a fresh output directory with local credentials in `.env`:

```bash
uv run groundline generate --family pid --grid configs/grid_pilot.yaml --n 20 --seed 7 --out runs/live-groq-pilot-20261205
uv run groundline certify --in runs/live-groq-pilot-20261205
uv run groundline eval --items runs/live-groq-pilot-20261205/items --models configs/models.yaml --cache runs/live-groq-pilot-20261205/cache --out runs/live-groq-pilot-20261205/eval_final
uv run groundline report --run runs/live-groq-pilot-20261205/eval_final
uv run groundline eval --items runs/live-groq-pilot-20261205/items --models configs/models.yaml --cache runs/live-groq-pilot-20261205/cache --out runs/live-groq-pilot-20261205/eval_blind_final --baseline b1
uv run groundline report --run runs/live-groq-pilot-20261205/eval_blind_final
```

The run directory and response cache are git-ignored; no credential is stored with the results.

## Predeclared Q1 candidate sweep

The frozen pilot grid in `configs/grid_q1_pilot.yaml` requests four Q1 candidates per difficulty
bin. It was generated with independent seeds `101`, `202`, `303`, `404`, and `505` (20 candidates
per seed; 100 total). Generation succeeded for all 100 candidates. Certification accepted 41
base/twin pairs (82 artifacts): 16 pairs in bin 0, 13 in bin 1, 9 in bin 2, and 3 in bin 3. No
bin-4 item certified. All 20 bin-4 attempts were rejected: 18 `TINY_ELEMENT` and 2
`LABEL_COLLISION`. Do not describe this as five-bin certified coverage.

The complete generated candidate and certification records are preserved under the ignored
`runs/live-q1-predeclared-20261205/seed-*/` directories. All certified items are eligible for the
expanded live comparison; rejected candidates are not silently replaced or scored.

Reproduce the candidate sweep:

```bash
for seed in 101 202 303 404 505; do
  run="runs/live-q1-predeclared-20261205/seed-${seed}"
  uv run groundline generate --family pid --grid configs/grid_q1_pilot.yaml --n 20 --seed "$seed" --out "$run"
  uv run groundline certify --in "$run"
done
```

## Compact-cell renderer v0.1.1

The v0.1.0 predeclared sweep certified 0/20 bin-4 candidates. To improve evidence and label pixel
size without reducing the certifier's thresholds, the cell unit was compacted from 16 to 12 and
pipe stroke scaled proportionally. The renderer version was incremented; the fixed 1536 px model
input and certification thresholds are unchanged.

The same five seeds and 20-candidate grid were regenerated under v0.1.1:

| Difficulty bin | Certified base/twin pairs |
|---|---:|
| 0 | 9 |
| 1 | 10 |
| 2 | 8 |
| 3 | 6 |
| 4 | 7 |
| **Total** | **40/100 candidates** |

This improves bin-4 yield from 0/20 to 7/20 and provides certified coverage in all five bins. The
60 rejected candidates remain recorded with their rejection codes. This is measured certification
yield, not measured model accuracy. The v0.1.0 Groq responses cannot be applied to the changed
v0.1.1 images; no live model evaluation of v0.1.1 was completed.

The fresh run artifacts are preserved under the ignored
`runs/live-q1-compactcells-20261206/seed-*/` directories. Reproduce the five-seed sweep:

```bash
for seed in 101 202 303 404 505; do
  run="runs/live-q1-compactcells-20261206/seed-${seed}"
  uv run groundline generate --family pid --grid configs/grid_q1_pilot.yaml --n 20 --seed "$seed" --out "$run"
  uv run groundline certify --in "$run"
done
```

For the judge-facing demo, the selected 64-candidate run produced 16 certified Q1 pairs, including
one bin-4 pair. The demo dashboard displays eight pairs; model scores for these v0.1.1 images are
`NOT MEASURED`. Keep these demo counts separate from the full five-seed result above.

## Generator v0.1.2 — minimal-pair twin fix (2026-12-08)

**Bug found and fixed.** Under v0.1.1 the twin was re-laid-out with a fresh random stream, so a "minimal
pair" could be a different-looking drawing: on the demo run the bin-4 twin differed from its base in
70,969 pixels, versus 141 for bins 0–1. Twins now keep the base layout exactly for state-only mutations
(Q1), and keep every placement fixed and only re-route for topology mutations. A twin that cannot be drawn
on the base placement is rejected. A regression test asserts layout equality and that the changed pixels
fit inside one valve glyph (`tests/unit/test_certification.py::test_q1_twin_is_a_minimal_pair`). Boolean
items whose twin cannot flip are now reported as `TWIN_NOFLIP`, not `NECESSITY_UNTESTED`.

Same predeclared five seeds, same grid, unchanged thresholds:

| Difficulty bin | 0 | 1 | 2 | 3 | 4 | Total |
|---|---:|---:|---:|---:|---:|---:|
| Certified base/twin pairs (of 20) | 9 | 10 | 9 | 6 | 7 | **41/100** |

Rejections: `OCCLUDED` 35, `TWIN_NOFLIP` 14, `TINY_ELEMENT` 6, `ROUNDTRIP_MISMATCH` 4. Geometry self-test
over the 82 certified artifacts: merge 82/82, check-valve arrow deletion 18/18 (64 n/a), label overlap
82/82 (22 first caught by the label check), junction-dot shrink 50/50 (32 n/a), valve occlusion 82/82.
The same positive-only caveats as below apply. Certification is also 10–25× faster (bin 4: 27 s → 1.1 s
per item) through cropped per-element masks and a one-pass pixel index. Outcomes are unchanged and a test
asserts pixel equality with the reference rasterisation.

Reproduce (offline, ~90 s): `make showcase`. Then `uv run python -c "from groundline.service import
load_showcase as l; s=l(); print(s.certified_by_bin, s.reject_reasons)"`.

## Expanded live Q1 comparison (incomplete)

The configured Groq model (`groq-qwen3.8-27b`) was evaluated with the fixed answer-only prompt on
the 82 certified artifacts. Provider token quota throttling stopped the B0 visual run after 45
responses, and the B1 text-only baseline was not measured. The interrupted run was replayed from
the response cache so every eligible artifact has an explicit measured/unmeasured score row.

| Baseline | Exact match | Wilson 95% CI | Parse failures | Fully measured pairs | Both pair members correct | Answer-flip consistency |
|---|---:|---:|---:|---:|---:|---:|
| B0 visual | 23/45 measured (51.1%); 37/82 unmeasured | 37.0–65.0% | 0/45 | 22/41 | 0/22 | 0/22 |
| B1 text-only | NOT MEASURED | — | — | — | — | — |

For all 22 fully measured pairs (44 artifacts), the model answered `no` for both base and twin.
The measured B0 subset is incomplete because the provider limit determined where collection
stopped; its confidence interval is descriptive, not a basis for a population or benchmark claim.
By bin, B0 measured 18/32 eligible artifacts in bin 0, 14/26 in bin 1, 9/18 in bin 2, and 4/6 in
bin 3. Bin 4 had no certified items, so it has no model result. These results do not meet the
predeclared goal of evaluating every eligible artifact with both baselines.

These response files apply to the prior v0.1.0 images only. The responses already collected are
preserved in the per-seed cache and `eval_b0/scores.json` files. Replay any seed without network
calls:

```bash
uv run groundline eval --items runs/live-q1-predeclared-20261205/seed-101/items --models configs/models.yaml --cache runs/live-q1-predeclared-20261205/cache --out runs/live-q1-predeclared-20261205/seed-101/eval_b0 --baseline b0 --replay
```

## Geometry-mutation certifier check — renderer v0.1.1

`groundline inject-defects` changes `Scene.geometry`, rerenders the ID buffer, and runs the normal
sufficiency checks. It was run over all 80 certified artifacts (40 dependent base/twin pairs) from
the compact-cell five-seed sweep. The table reports any certifier rejection separately from whether
the defect's intended check code was the first failure. A defect is not called a miss when another
check rejected the same mutation.

| Mutation | Rejected / eligible | Expected-check matches | Misses | Not applicable | Item-level Wilson 95% CI |
|---|---:|---:|---:|---:|---:|
| Merge separate pipes | 80/80 | 80 | 0 | 0 | 95.4–100.0% |
| Delete check-valve arrow | 16/16 | 16 | 0 | 64 | 80.6–100.0% |
| Overlap a label with a pipe | 80/80 | 24 | 0 | 0 | 95.4–100.0% |
| Shrink evidence junction dot | 50/50 | 50 | 0 | 30 | 92.9–100.0% |
| Occlude evidence valve | 80/80 | 80 | 0 | 0 | 95.4–100.0% |

For label overlap, 56/80 rejections were `TINY_ELEMENT` (37) or `OCCLUDED` (19), not
`LABEL_COLLISION`; the certifier rejects the mutation, but the dedicated label check is often not
the first failing check. Thus the dedicated label check was the first rejection for 24/80 cases,
not all label-overlap rejections. Delete and shrink are not applicable when the selected certified
artifact lacks the required check-valve arrow or junction dot. Denominators and Wilson intervals
here are artifact-level: base and twin artifacts are dependent and do not represent 80 independent
pairs. These are controlled, positive-only mutations on synthetic certified items; this experiment
does not measure false positives or establish the SPEC's general defect-detection target.

Reproduce one seed's geometry self-test with:

```bash
uv run groundline inject-defects --in runs/live-q1-predeclared-20261205/seed-101 --n 200
```

## Not measured

- Three-model M0 comparison and go/no-go decision: `NOT MEASURED`.
- Spec-compliant non-boolean necessity (two providers × three samples): `NOT MEASURED`.
- Independent P&ID domain review, human comparison, contamination audit, non-Q1 accuracy, and
  bin-4 accuracy: `NOT MEASURED`.
- General defect-detection validity, specificity, and the SPEC target: `NOT ESTABLISHED`; the
  positive-only synthetic geometry experiment above is preliminary.
