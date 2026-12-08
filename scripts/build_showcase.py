"""Build runs/showcase: the predeclared finals benchmark plus the five-seed Q1 sweep, offline.

Runs (all predeclared in docs/findings.md; do not cherry-pick):
- final:        configs/grid_final.yaml, seed 2026 — every question type × every difficulty bin
- styles:       configs/grid_styles.yaml, seed 2027 — same grid with seeded drawing styles
- q1-seed-NNN:  configs/grid_q1_pilot.yaml, seeds 101..505 — the replication sweep for the headline type

Deterministic (same generator version ⇒ same artifacts), no credentials, no network. Run at Docker build
time so the hosted app opens instantly, or locally:  uv run python scripts/build_showcase.py

Blind (necessity) checks and model scores are replayed from the committed response cache (data/cache/)
only. A non-boolean item with no cached blind samples stays NECESSITY_UNTESTED; an item with no cached
model response is NOT MEASURED. Nothing is invented. Fill the cache with collect_showcase_responses.py.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from groundline import GENERATOR_VERSION
from groundline.cli import main

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "runs" / "showcase"
EXPORT = REPO / "data" / "showcase"  # slim copy the app and the Docker image ship (built on macOS arm64)
MODELS = REPO / "configs" / "models.yaml"
CACHE_DIR = REPO / "data" / "cache"
BASELINES = ("b0", "b1", "b2")  # visual; text-only question (blind); text graph JSON (perception ceiling)


def runs() -> list[dict[str, object]]:
    final = {"dir": "final", "grid": "grid_final.yaml", "seed": 2026, "n": None, "label": "Finals grid (all types)"}
    sweep = [
        {"dir": f"q1-seed-{s}", "grid": "grid_q1_pilot.yaml", "seed": s, "n": 20, "label": f"Q1 sweep seed {s}"}
        for s in (101, 202, 303, 404, 505)
    ]
    styles = {
        "dir": "styles",
        "grid": "grid_styles.yaml",
        "seed": 2027,
        "n": None,
        "label": "Style variation (all types, seeded drawing styles)",
    }
    return [final, styles, *sweep]


def _run(*argv: str) -> None:
    code = main(list(argv))
    if code != 0:
        raise SystemExit(f"groundline {argv[0]} exited {code}")


def eval_args(run: Path, baseline: str, replay: bool) -> list[str]:
    args = [
        "eval",
        "--items",
        str(run / "items"),
        "--models",
        str(MODELS),
        "--cache",
        str(CACHE_DIR / baseline),
        "--out",
        str(run / f"eval_{baseline}"),
        "--baseline",
        baseline,
    ]
    return [*args, "--replay"] if replay else args


def certify_args(run: Path, replay: bool) -> list[str]:
    args = ["certify", "--in", str(run), "--blind-models", str(MODELS), "--cache", str(CACHE_DIR / "blind")]
    return [*args, "--replay"] if replay else args


def generate(out: Path, spec: dict[str, object]) -> Path:
    run = out / str(spec["dir"])
    argv = [
        "generate",
        "--family",
        "pid",
        "--grid",
        str(REPO / "configs" / str(spec["grid"])),
        "--seed",
        str(spec["seed"]),
        "--out",
        str(run),
    ]
    if spec["n"] is not None:
        argv += ["--n", str(spec["n"])]
    _run(*argv)
    return run


def build(out: Path = OUT) -> None:
    if out.exists():
        shutil.rmtree(out)
    specs = runs()
    for spec in specs:
        t0 = time.perf_counter()
        run = generate(out, spec)
        t1 = time.perf_counter()
        _run(*certify_args(run, replay=True))  # blind answers replay from cache: this is CPU time only
        spec["seconds"] = {"generate": round(t1 - t0, 2), "certify": round(time.perf_counter() - t1, 2)}
        if any((run / "items").glob("*/item.json")):
            _run("inject-defects", "--in", str(run), "--n", "200")
            for baseline in BASELINES:
                _run(*eval_args(run, baseline, replay=True))
    summary = {"generator_version": GENERATOR_VERSION, "runs": specs}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    if out == OUT:
        export(out, EXPORT)


def export(src: Path, dst: Path) -> None:
    """Copy only what load_showcase() reads: summary, per-run manifest, candidate JSON (for yield counts),
    certified item JSON + PNG, rejects, defect summary and replayed scores. ID buffers, SVGs and candidate
    images are regenerable from seeds and are left out to keep the shipped copy small."""
    if dst.exists():
        shutil.rmtree(dst)
    keep = (
        "summary.json",
        "*/manifest.json",
        "*/candidates/*/candidate.json",
        "*/items/*/item.json",
        "*/items/*/image.png",
        "*/rejects/*.json",
        "*/defect_self_test.json",
        "*/eval_*/scores.json",
    )
    for pattern in keep:
        for path in src.glob(pattern):
            target = dst / path.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
