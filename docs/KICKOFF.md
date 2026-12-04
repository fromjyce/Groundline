# KICKOFF.md — how to drive Claude Code through the build

## 0. Setup (10 minutes)

```
mkdir groundline && cd groundline && git init
# copy CLAUDE.md, SPEC.md, KICKOFF.md, SUBMISSION.md into the repo root
gh repo create groundline --public --source . --push   # or create on github.com
cp .env.example .env   # after M1 creates it; fill keys locally only
claude                 # start Claude Code in the repo root
```

Use plan mode (Shift+Tab) at the start of every milestone. Do not accept a plan that skips the
acceptance tests in SPEC §11. One milestone per session where possible; start a fresh session
(`/clear`) between milestones so context stays clean. CLAUDE.md is loaded automatically.

## 1. Prompt for M0 (paste as is, tomorrow morning)

> Read CLAUDE.md and SPEC.md. Execute milestone M0 only (SPEC §11). Build a throwaway headroom
> spike in spikes/m0_headroom/: a minimal P&ID-like graph sampler, a naive left-to-right layout,
> a clean SVG→PNG render with a drawn legend, and question types Q1, Q3, Q4, Q5 with solver answers.
> Generate 3 difficulty levels × 8 items. Write an eval script that calls the models listed in
> configs/models.yaml through an OpenAI-compatible client (base_url and key from .env), caches every
> response to disk, parses the ANSWER line, and writes an accuracy table by model × level × qtype to
> docs/findings.md with Wilson 95% intervals. Show me 3 rendered images before running any model.
> Do not build the real engine yet. Report the go/no-go decision against the M0 rule.

Before running it: put the organiser-provided endpoint, key and model names in `.env` /
`configs/models.yaml`. If organiser credits are not active yet, use your own keys for M0 only
(~100 calls).

## 2. Prompt for M1

> M0 decision: GO (paste the table). Execute milestone M1 from SPEC §11. Plan first in
> docs/plans/M1.md with the acceptance tests listed before any implementation. Order: core schemas,
> rng and hashing, grammar with invariant tests, solvers with brute-force property tests, layout,
> router with no-overlap and halo property tests, svg render, ID buffer from the same geometry,
> question programs Q1–Q6, store, generate CLI. Commit after each module with make check green.
> After the renderer works, run make demo and show me 5 images with their ID buffers.

## 3. Prompt for M2

> Execute M2 from SPEC §11. The sufficiency check is the core of the project: implement
> reconstruct(idbuf, roles) so it cannot import ProcessGraph (add a test that asserts the import
> graph). Implement all five sufficiency checks, uniqueness with min-cut enumeration, necessity
> with ≥2 blind providers, the mutation library with flip property tests, the twin pipeline, the
> verifier self-test with all five defect types, the adapters, parse/score, cache and --replay.
> Run the self-test and report detection rate per defect with CIs. Then run a pilot: 5 bins ×
> Q1–Q6 × 4 items on 2 models, and show me the rejection reasons by bin.

## 4. Prompt for M3

> Execute M3 from SPEC §11 with configs/grid_main.yaml. Add Q7 and Q8, baselines B1 and B2, and
> the full report. Run 4 models. Every number in report.html must come from metrics.json, and
> metrics.json must regenerate identically under --replay. If budget limits bite, drop to 8 items
> per cell and log it in LIMITATIONS.md. If M2 finished on time, implement the transit family via
> the Family protocol without editing certify/, eval/ or analysis/ — prove it with a test.

## 5. Prompt for M4

> Write docs/findings.md: 5–8 findings, each stated as one sentence with the metric, its 95% CI,
> and the exact command that produced it. Candidates: per-relation D50 by model; perception gap
> (B2 − image) by qtype; consistency gap (single vs pair); convention drop on Q8 (McNemar p);
> rejection share by reason at the hardest bin; verifier self-test detection rates; uncertified vs
> certified contamination estimate. Then write README.md per CLAUDE.md "Definition of done".
> No number may appear in prose without a command next to it.

## 6. Review gates (do these yourself, each milestone)

- Open 10 random items and their twins. Does each twin differ by exactly one visible change? Is the
  answer obviously recoverable by a careful human? If not, that is a certifier bug.
- Read 10 raw model responses. Are parse failures real or is the parser too strict?
- Check one number in the report by hand from the JSONL.
- `git log` — small commits, make check green on each.

## 7. Things that will go wrong, and the answer

| Symptom | Fix |
|---|---|
| Router produces spaghetti at high density | Lower max nodes per bin; widen halo; accept fewer bins rather than ugly sheets |
| Most high-density items rejected `SEP_FAIL` | That is a finding (renderer limit); report it, widen canvas for that bin |
| Models near 100% everywhere | Shrink gaps and labels, add distractors and crossings; Q2/Q4/Q6 usually carry headroom |
| Blind model gets tag questions right | Tags leaking via question wording; randomise tag numbers, remove tag hints from phrasing |
| Organiser API caps hit | Cache, 8 per cell, drop one model, adaptive sampling near D50 |
| Claude Code wants to add an LLM judge or LLM-written questions | Refuse: CLAUDE.md non-negotiable 1 |
