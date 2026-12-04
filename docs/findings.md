# Findings

## Offline Q1 pilot

- 20/20 candidates generated at seed `7`; 3 Q1 candidates certified with opposite-answer twins
  (bins 0, 1, and 2), for 6 certified item artifacts total.
- The run is reproducible with `groundline generate --grid configs/grid_pilot.yaml --n 20 --seed 7`,
  followed by `certify`, `viewer`, `eval --replay`, and `report`. Artifacts are in
  `/tmp/groundline-demo-c516c297-52df-4710-8070-5f19fcea06aa`.
- Replay produced 6 score records, all `measured: false`; accuracy is `null`. This confirms the
  pipeline does not fabricate model measurements.
- The 17 non-certified candidates were rejected for `NECESSITY_UNTESTED` (9), `TINY_ELEMENT` (5),
  or `LABEL_COLLISION` (3).
- Visual and ID-buffer outputs for five bins were inspected after the signal-port rendering change.
- `make check` passed: Ruff, mypy, and 73 tests; total coverage was 90.61%.

## Not measured

- Live visual-model accuracy and M0 go/no-go table: `NOT MEASURED`.
- Blind-model accuracy: `NOT MEASURED`.
- Geometry-level defect detection rates and confidence intervals: `NOT MEASURED`; current injection
  modifies the ID buffer rather than scene geometry.
