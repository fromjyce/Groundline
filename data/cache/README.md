# Committed model-response cache

`b0/` holds raw model responses for the showcase items, keyed by
`sha256(provider, model, prompt, params, image_bytes)` (see `src/groundline/eval/cache.py`).
Files contain response text and token/latency counts only — never credentials.

`scripts/build_showcase.py` replays this cache with `--replay`: no network, no keys. Items without a
cached response are reported as NOT MEASURED.

To (re)collect with your own key in `.env`:

    uv run python scripts/collect_showcase_responses.py
