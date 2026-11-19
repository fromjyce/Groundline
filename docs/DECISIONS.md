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
- 2026-11-19 — Q2 isolation is computed against drawn flow direction (sources → x), all valves treated
  as closable-if-gate/globe/control regardless of current state; check valves are not closable.
  Min cut size from Edmonds–Karp on the node-split network, then exact enumeration of all cuts of
  that size over valves on source→x paths (≤ 4 by the balance rule).
- 2026-11-19 — Q3 "first upstream" is unique only if the nearest candidate shields every other
  upstream candidate (removing it leaves no other candidate upstream). Equivalent to: every upstream
  path hits the same instrument first. Alt: nearest by BFS depth. Why: depth is not visible on the
  sheet; "first along every branch" is.
