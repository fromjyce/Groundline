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
- `make check` passed: Ruff, mypy, and 73 tests; total coverage was 91.01%.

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

## Not measured

- Three-model M0 comparison and go/no-go decision: `NOT MEASURED`.
- Spec-compliant non-boolean necessity (two providers × three samples): `NOT MEASURED`.
- Human comparison, contamination audit, other-qtype accuracy, and bins 3–4 accuracy: `NOT MEASURED`.
- Geometry-level defect detection rates and confidence intervals: `NOT MEASURED`; current injection
  modifies the ID buffer rather than scene geometry.
