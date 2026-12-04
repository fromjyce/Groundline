# SUBMISSION.md — portal field drafts

Update the bracketed parts with measured results before submitting. Limits are 1024 characters.

## Challenge
Visual Task Factory

## Prototype Brief (draft; replace with measured results before submission)

Groundline is an offline-first prototype for generating P&ID visual-understanding tasks. It samples typed process graphs, renders schematics with aligned ID buffers, and derives answers with graph solvers. The Q1 pilot can generate a candidate, validate visible evidence and a pixel-reconstructed answer, then store a paired opposite-answer twin only when its checks pass. An offline replay/report path preserves missing model results as unmeasured. This is a working prototype, not yet a full benchmark: live model comparisons, two-provider blind checks, complete mutation coverage, geometry-level defect injection, and submission assets remain outstanding. Its goal is to make visual reasoning evaluations reproducible and auditable rather than relying on model-graded answers.

## Technology Stack (draft)

Python 3.11, uv, Pydantic, NumPy, Pillow, SciPy, PyYAML, and an OpenAI-compatible model adapter. The project includes deterministic graph sampling and solvers, a custom orthogonal layout/router, SVG/PNG rendering, pixel-aligned ID buffers, JSON artifacts, a response cache, and replay/report commands. Quality checks use pytest, Hypothesis, mypy, and Ruff. Current configured model provider: Groq via its OpenAI-compatible API; no credentials or live measurements are stored in the repository.

## GitHub Public Repository Link
https://github.com/<you>/groundline

## Demo Video Link
Unlisted YouTube or Drive link, viewable by anyone with the link. Script: dossier, "Demo strategy" section. Max 5 minutes.

## Solution deck
Organiser template (Google Slides) exported as PDF, under 5 MB. Compress images; no full-resolution PNGs.

## Before you press Submit
- [ ] Repo public; README one-command reproduction works on a fresh clone
- [ ] `--replay` reproduces every reported number with no network
- [ ] No personal keys in git history (`git log -p | grep -i -E "sk-|api_key"`)
- [ ] Brief updated with 1-2 measured findings (replace generic wording; stay under 1024)
- [ ] Video link opens in a private browser window
- [ ] Deck PDF under 5 MB
- [ ] Submit by 20:00 IST on 6 Dec (portal closes 23:55)
