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
- 2026-12-04 — Live M0/model evidence is not yet measured. `configs/models.yaml` has no models and
  no API keys are configured, so no accuracy, Wilson interval, or GO/NO-GO table is claimed.
- 2026-12-04 — The offline certifier implements uniqueness, visibility, basic glyph/label checks,
  blind-check interfaces, and pixel-only reconstruction. Full separation distance transforms,
  production blind-provider calls, and the 95% defect self-test have not been measured.
