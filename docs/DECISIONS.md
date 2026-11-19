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
