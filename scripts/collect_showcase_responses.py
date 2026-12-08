"""Collect live model responses for the showcase into the committed cache (data/cache/).

Needs credentials in .env (see configs/models.yaml). Safe to re-run and to interrupt: cached responses
are reused, so budget is spent once. Scores are NOT taken from here: build_showcase.py replays the cache
afterwards, so the published numbers are replay-reproducible. Items never collected stay NOT MEASURED.

Each provider rate limit is per model, so collection runs in one "lane" per model, in parallel:

    uv run python scripts/collect_showcase_responses.py blind              # necessity samples (both families)
    uv run python scripts/collect_showcase_responses.py vision [RUN ...]   # qwen: B0 image, then B1
    uv run python scripts/collect_showcase_responses.py text   [RUN ...]   # gpt-oss: B1, then B2 graph JSON
    uv run python scripts/collect_showcase_responses.py all                # everything, sequentially

RUN is a showcase run dir name (final, styles, q1-seed-101, ...); default: all, most important first.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml
from build_showcase import MODELS, OUT, certify_args, eval_args, generate, runs  # type: ignore[import-not-found]

from groundline.cli import main
from groundline.io.config import load_yaml

RETRIES, RETRY_SLEEP_S = 400, 600.0  # waits out rolling daily token caps (Groq free tier: ~3 days)
LANES: dict[str, tuple[str, tuple[str, ...]]] = {
    # lane -> (model name, baselines in priority order)
    "vision": ("qwen3.8-27b", ("b0",)),  # the only vision model; its daily token cap goes to B0
    "text": ("gpt-oss-120b", ("b1", "b2")),
}


def lane_config(model_name: str, tmp: Path) -> Path:
    """models.yaml restricted to one model (same entries and params, so cache keys are unchanged)."""
    config: dict[str, Any] = load_yaml(MODELS)
    for section in ("models", "text_models"):
        config[section] = [m for m in config.get(section, []) if m.get("name") == model_name]
    config["graph_models"] = [n for n in config.get("graph_models", []) if n == model_name] or ["__none__"]
    path = tmp / f"models-{model_name}.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    return path


def ensure_generated(names: list[str]) -> None:
    for spec in runs():
        if spec["dir"] in names and not (OUT / str(spec["dir"]) / "candidates").exists():
            generate(OUT, spec)
            main(certify_args(OUT / str(spec["dir"]), replay=True))


def collect_blind(names: list[str]) -> int:
    ensure_generated(names)
    for name in names:
        for attempt in range(RETRIES + 1):
            code = main(certify_args(OUT / name, replay=False))
            if code == 0 or attempt == RETRIES:
                break
            time.sleep(RETRY_SLEEP_S)  # daily token cap: wait, then resume from the blind cache
        if code != 0:
            print(f"{name} blind: stopped (exit {code}); remaining items NECESSITY_UNTESTED", file=sys.stderr)
            return code
    return 0


def collect_lane(lane: str, names: list[str]) -> int:
    model_name, baselines = LANES[lane]
    ensure_generated(names)
    with tempfile.TemporaryDirectory(prefix=f"groundline-{lane}-") as tmp:
        config = lane_config(model_name, Path(tmp))
        for baseline in baselines:
            for name in names:
                run = OUT / name
                if not any((run / "items").glob("*/item.json")):
                    continue
                args = [*eval_args(run, baseline, replay=False), "--interleave"]
                args[args.index("--models") + 1] = str(config)
                args[args.index("--out") + 1] = str(Path(tmp) / f"{name}-{baseline}")  # scores come from replay
                for attempt in range(RETRIES + 1):
                    code = main(args)
                    print(f"[{lane}] {name} {baseline}: exit {code}", flush=True)
                    if code == 0 or attempt == RETRIES:
                        break
                    time.sleep(RETRY_SLEEP_S)  # long rate-limit window: wait it out, resume from cache
                if code != 0:
                    return code
    return 0


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    selected = sys.argv[2:] or [str(s["dir"]) for s in runs()]
    if what == "blind":
        raise SystemExit(collect_blind(selected))
    if what in LANES:
        raise SystemExit(collect_lane(what, selected))
    if what == "all":
        raise SystemExit(collect_blind(selected) or collect_lane("vision", selected) or collect_lane("text", selected))
    raise SystemExit(f"unknown stage {what!r}: blind | vision | text | all")
