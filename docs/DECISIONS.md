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
