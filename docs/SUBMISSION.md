# SUBMISSION.md — portal field drafts

Update the bracketed parts with measured results before submitting. Limits are 1024 characters.

## Challenge
Visual Task Factory

## Prototype Brief (1011 chars)

Groundline generates process schematics (P&ID-style) from a typed graph with state (valve open/closed, flow direction, signal loops), asks typed questions (reachability, isolation set, upstream instrument, junction vs line-jump, inlet count, path, control-loop target, convention flip) and computes answers with graph solvers. No item ships without a certificate: unique answer; sufficient evidence, proven by rebuilding the graph from a flat-colour ID-buffer render at the exact resolution sent to the model and re-deriving the answer, plus gap, occlusion and label checks; necessary, via blind text-only models from two providers; sensitive, via a minimal-pair twin whose one state edit flips the answer. No LLM is used to verify answers. Models are scored by exact match, pair consistency and accuracy-vs-difficulty curves, separating perception from reasoning (graph-as-text baseline). A verifier self-test injects known defects. Why it matters: a missed isolation valve on a real plant is a safety failure.

## Technology Stack (792 chars)

Python 3.11, uv. networkx (graph sampling, reachability, min-cut isolation via max-flow, cut enumeration). Custom grid layout + A* orthogonal router. svgwrite + cairosvg (visual render); Pillow + numpy + scipy.ndimage (aliasing-free ID-buffer render, pixel graph reconstruction, distance-transform separation checks). pydantic v2 schemas; typer CLI; JSONL + PNG artifact store with seeded, hash-reproducible generation. Model adapters: OpenAI-compatible, Anthropic and Google SDKs, with a response cache and offline --replay mode. Analysis: statsmodels (logistic D50 fits, McNemar), Wilson CIs, matplotlib, Jinja2 HTML report. Streamlit viewer for image / ID buffer / twin / certificate. Quality: pytest + hypothesis property tests, mypy --strict, ruff. Runs on CPU only; no database, no GPU.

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
