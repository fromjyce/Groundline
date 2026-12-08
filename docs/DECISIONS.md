# Decisions

Design decisions not fixed by SPEC. Format: date — decision. Alternatives. Why.

- 2026-11-19 — M1 started before the M0 go/no-go gate closed. Alt: wait for model keys. Why: user
  decision; keys not available yet. Tracked as G0 in TRACKER.md.
- 2026-11-19 — `item_hash` length-prefixes each part before hashing (SPEC writes plain ‖). Alt: raw
  concatenation. Why: raw concatenation is ambiguous (seed 12 + "3…" vs seed 1 + "23…").
- 2026-11-19 — Added reason code `NO_CANDIDATE` (question program cannot meet its balance rule on a
  graph). Alt: reuse NONUNIQUE. Why: different cause, different fix (resample vs reject); keeps
  rejection statistics honest.
- 2026-11-19 — Generation writes `Candidate` (no certificate) to `candidates/`; `Item` = Candidate +
  Certificate, written only by `certify`. Why: CLAUDE.md non-negotiable 3.
- 2026-11-19 — `Element.variant` added (e.g. valve open/closed glyph) and `Scene.geometry` maps an
  element id to a tuple of primitives (a glyph is several shapes). Why: SPEC §7.2 reconstruction needs
  the glyph variant; one primitive per element cannot draw a valve.
- 2026-11-19 — Route stores every occupied cell, plus the port names it starts/ends on. Alt: corner
  points only. Why: overlap/halo property tests and the ID buffer both need cells; corners are derivable.
- 2026-11-19 — Q1 reach follows SPEC literally: pipes carry flow both ways except backwards through a
  check valve; closed valves cannot be entered. (The M0 spike used arrow-directed reach.) Question
  text must state this rule. Alt: directed reach. Why: SPEC §6 "reverse check valves removed" only
  has meaning under undirected traversal.
- 2026-11-19 — Q2 isolation uses the same flow rule as Q1 (pipes either way, check valves one way):
  x is isolated when no source can reach it. Drawn valve states are ignored (the question asks what to
  close); check valves are not closable. Min cut size from Edmonds–Karp on the node-split step
  network, then exact enumeration of all cuts of that size over valves on source→x walks (≤ 4 by the
  balance rule). Alt: drawn-flow-only isolation. Why: on one sheet "isolated" must mean "unreachable"
  in the Q1 sense, otherwise back-flow paths make the reference answer physically wrong.
- 2026-11-19 — Q3 "first upstream" is unique only if the nearest candidate shields every other
  upstream candidate (removing it leaves no other candidate upstream). Equivalent to: every upstream
  path hits the same instrument first. Alt: nearest by BFS depth. Why: depth is not visible on the
  sheet; "first along every branch" is.
- 2026-11-19 — Both the visual PNG and the ID buffer are rasterised by Pillow from the same Scene
  primitives through one drawing routine (visual at 4× then Lanczos-downsampled; ID buffer at 1×,
  no anti-aliasing). SVG is exported from the same Scene for viewing only. Alt: cairosvg for the
  visual (as in M0). Why: guarantees identical coordinates/widths/z-order for the sufficiency check,
  removes the system cairo dependency, and Pillow's bundled font makes renders platform-independent.
- 2026-11-19 — Jumps: the horizontal pipe hops with a semicircle and the vertical pipe is cut with a
  small gap at the arc apex, so no pixel of one pipe touches the other at a crossing. Why: pixel
  adjacency is the reconstruction rule (SPEC §7.2); a continuous under-line would touch the arc.
- 2026-11-19 — Tees are explicit grammar nodes and always drawn as junction dots; every geometric
  crossing is a jump. SPEC §5's `p_junction` (realise a connected crossing as a tee) is not used: the
  grammar already decides where lines connect. Satisfies "never a dot where not connected, never a
  jump where connected (at that point)".
- 2026-11-19 — Labels are inside each symbol's footprint (reserved grid cells), so the router can
  never draw a pipe through a label.
- 2026-11-19 — Line length 120 (ruff); CLAUDE.md sets none.
- 2026-11-19 — The answer-format line (§10.1) is appended by the eval prompt, not stored in
  `Question.text`; `Question.text` is the question only. Why: one source for the format contract; twins
  share `question.text` exactly either way.
- 2026-11-19 — Q2 balance: requested cut size i%4+1, with a grammar hint giving some vessel/tank that
  many inlet lines. Any two valves in series make a cut non-unique, so without the hint sizes 3–4 are
  rare. Yield per size/bin is reported by generation (rejects), not hidden.
- 2026-11-19 — Q1 "no" items are only drawn from pairs that are connected with all valves open, so the
  closed valve is what decides the answer (not a missing pipe).
- 2026-12-04 — Live provider calls are optional and cached. Replay/evaluation produces
  `NOT MEASURED` instead of fabricated scores when no cache or live configuration exists.
- 2026-12-08 — Twins keep the base layout (state-only edits) or the base placement (topology edits),
  and are rejected if they cannot. Alt: re-layout the twin (previous behaviour). Why: SPEC §7.4 minimal
  pair; a re-laid-out twin confounds the answer flip with a different drawing.
- 2026-12-08 — Sufficiency uses cropped, cached per-element masks and a single-pass pixel index instead
  of per-element full-image PNG round-trips. Alt: keep the slow path. Why: makes live certification
  possible in the hosted demo. Equivalence is tested against the ID-buffer rasterisation.
- 2026-12-08 — Hosted prototype = Streamlit on a Hugging Face Docker Space. Logic lives in the typed
  `groundline/service.py`; the UI is thin. Live model calls use bring-your-own-key against an allowlist
  of provider endpoints (no arbitrary URLs from a public server). Keys are never stored, logged or cached,
  and BYOK responses never enter the benchmark cache. Alt: a server-side key (cost/abuse risk) or no live
  calls (weaker demo).
- 2026-12-08 — Generator version 0.1.2: twin artifacts changed, so cached responses from earlier versions
  must not be replayed as current results.
- 2026-12-08 — Blind (necessity) independence is by model family (`family` in models.yaml), not by HTTP
  gateway: Qwen (Alibaba) and GPT-OSS (OpenAI) on Groq, 3 samples each at temperature 0.8, cached and
  replayable (`certify --replay`). It runs lazily, only for candidates that already passed unique,
  sufficient and sensitive, to spend budget only where it decides the outcome. Alt: two gateways. Why:
  what makes guesses independent is the weights, and only one key is available.
- 2026-12-08 — Certificate checks run and are reported in the order unique → sufficient → sensitive →
  necessary; a reject record carries every check result, and untested checks are `null`, not passes.
- 2026-12-08 — Q4 twin = join the two crossing pipes with a tee at the crossing cell; both routes are
  split there and keep every cell (`join_layout`), so the drawing changes from jump arc to junction dot.
  Q4 bases are always crossings ("no"); the pair supplies the "yes". Alt: re-route the twin (drew loops).
- 2026-12-08 — Q8 = the same graph and question drawn mirrored (right-to-left flow) and standard; the
  answer is unchanged, so Q8 measures sensitivity to drawing convention (McNemar on paired correctness),
  not an answer flip.
- 2026-12-08 — Q5 balance 2–5 so the drop-one-feed twin (answer − 1) always exists; base + twin cover 1–5.
- 2026-12-08 — Defect self-test includes two negative controls (unchanged re-render, 2 px whole-drawing
  shift) that must pass, so the false-rejection rate is measured alongside detection.
- 2026-12-08 — `Frozen.model_copy` drops `cached_property` indexes (`by_id`, `route_by_id`): pydantic copies
  `__dict__`, so an updated copy otherwise answered lookups from the old fields.
- 2026-12-08 — Generator version 0.2.0: twins for Q2–Q8, mirrored Q8 renders, Q4 crossing-only bases.
- 2026-12-08 — The hosted image ships the macOS-built showcase (`data/showcase`) instead of rebuilding it:
  cached responses are keyed by image bytes. B2 runs on gpt-oss-120b only (`graph_models`) to keep the
  vision model's daily request budget for B0.
