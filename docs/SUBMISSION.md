# SUBMISSION.md — portal field drafts and deck guidance

Portal field limits are 1024 characters. This draft reflects the current repository state; replace
no status with a performance claim unless it has been measured and can be replayed. See
[TECHNICAL_OVERVIEW.md](./TECHNICAL_OVERVIEW.md) for the architecture, evaluation alignment,
results, risks, and full deck outline.

Groundline is a **Track 2 Visual Task Factory** submission. The participant guide's Harbor,
`task.toml`, Docker, and starter-repository requirements describe Track 1 coding-task submissions;
they should not be applied to this visual-task project unless the organizers explicitly provide a
separate Track 2 instruction.

## Challenge
Visual Task Factory

## Prototype Brief (draft; within the portal's 1024-character limit)

Groundline is an offline-first prototype for generating P&ID visual-understanding tasks. It samples typed process graphs, renders schematics with aligned ID buffers, and derives reference answers with graph solvers rather than an evaluated model. A predeclared five-seed Q1 sweep certified 41 base/twin pairs across bins 0–3, but none in bin 4. Groq quota throttling left visual evaluation incomplete at 45/82 items (23/45 exact-match; Wilson 95% CI 37.0–65.0%); B1 was unmeasured. The 22 fully measured pairs had 0/22 both correct and 0/22 answer flips. A positive-only geometry self-test is preliminary. These are exploratory results, not broad accuracy estimates. Two-provider blind checks, domain review, bin-4 yield, wider qtype coverage, and full twin mutation coverage remain incomplete.

## Technology Stack (draft)

Python 3.11, uv, Pydantic, NumPy, Pillow, SciPy, PyYAML, and model adapters including OpenAI-compatible endpoints. The project includes deterministic graph sampling and solvers, an orthogonal layout/router, SVG/PNG rendering, pixel-aligned ID buffers, JSON artifacts, response caching, and replay/report commands. Quality checks use pytest, Hypothesis, mypy, and Ruff. Groq is the currently configured provider; credentials remain local and are never committed. The live pilot's ignored run/cache artifacts and its reproducible summary are documented in `docs/findings.md`.

## GitHub Public Repository Link
https://github.com/<you>/groundline

## Demo Video Link
Unlisted YouTube or Drive link, viewable by anyone with the link. Script: dossier, "Demo strategy" section. Max 5 minutes.

## Solution deck

Use the organizer's supplied template if required, export to PDF, and keep it under 5 MB. Suggested
8-slide narrative:

1. Title and one-line solution claim.
2. The visual relationship-understanding problem.
3. Groundline's graph-to-image-to-evaluation pipeline.
4. Why reference answers are independent and how ID-buffer round-trip checks work.
5. One real base item, question, certificate result, and opposite-answer twin.
6. Variation, determinism, caching, and replay (clearly label implemented scope).
7. Recorded offline pilot, the narrow live result with sample size/interval, and engineering checks,
   each with a reproduction command; mark the broader matrix **NOT MEASURED**.
8. Limitations, risks, next validation steps, and practical impact.

Use actual generated images and ID buffers. Avoid placeholder charts and presenting incomplete
question types or verifier tests as finished. See [TECHNICAL_OVERVIEW.md](./TECHNICAL_OVERVIEW.md)
for slide-by-slide content and a timed demo narrative. The Track 2 guide explicitly expects findings
on model strengths and weaknesses; the three-pair pilot is a first signal, but the absence of answer
flips and the wide interval leave this as Groundline's largest gap. Do not imply that this smoke test
or the offline replay is a broad model evaluation.

## Before you press Submit
- [ ] Repo public; README one-command reproduction works on a fresh clone
- [ ] `--replay` reproduces every reported number with no network
- [ ] No personal keys in git history (`git log -p | grep -i -E "sk-|api_key"`)
- [ ] Brief updated with 1-2 measured findings (replace generic wording; stay under 1024)
- [ ] Video link opens in a private browser window
- [ ] Deck PDF under 5 MB
- [ ] Submit before the portal deadline shown in the participant dashboard (event page states 6 Dec 2026, 11:59 PM IST); aim earlier to leave a buffer
