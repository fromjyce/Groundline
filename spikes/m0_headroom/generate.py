"""M0 spike: generate 3 levels x 8 sheets, each with one Q1/Q3/Q4/Q5 question.

    uv run python generate.py --seed 1 --per-level 8
Writes out/items/*.png and out/items.jsonl (one row per question).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import questions as Q
from layout import RouteFail, place, route
from render import to_png, to_svg
from sampler import LEVELS, sample_graph

OUT = Path(__file__).parent / "out"


def build_item(level: int, i: int, seed: int) -> tuple[list[dict], bytes, str, dict]:
    cfg = LEVELS[level]
    q5_k = (i + level) % 5 + 1
    for attempt in range(200):
        rng = np.random.default_rng([seed, level, i, attempt])
        g, target = sample_graph(rng, level, q5_k)
        try:
            L = place(g, rng, cfg["sweeps"])
            route(g, L, cfg["cross_pen"], cfg["bend_pen"])
            qs = [Q.q1(g, rng, want=i % 2 == 0), Q.q3(g, rng),
                  Q.q4(g, [(h, v) for _, h, v in L.crossings], rng, want=i % 4 in (0, 3)),
                  Q.q5(g, target, rng)]
        except (RouteFail, Q.NoQuestion):
            continue
        svg, pw, ph = to_svg(g, L)
        png = to_png(svg, pw, ph)
        meta = dict(attempt=attempt, width=pw, height=ph, n_nodes=len(g.nodes), n_edges=len(g.edges),
                    n_crossings=len(L.crossings), tags=g.tags())
        dump = dict(nodes={k: vars(v) for k, v in sorted(g.nodes.items())}, edges=sorted(g.edges))
        return qs, png, svg, {**meta, "graph": dump}
    raise RuntimeError(f"no valid item for level {level} idx {i}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--per-level", type=int, default=8)
    args = ap.parse_args()
    (OUT / "items").mkdir(parents=True, exist_ok=True)
    (OUT / "graphs").mkdir(parents=True, exist_ok=True)
    rows = []
    for level in sorted(LEVELS):
        for i in range(args.per_level):
            item_id = f"L{level}_{i:02d}"
            qs, png, svg, meta = build_item(level, i, args.seed)
            (OUT / "items" / f"{item_id}.png").write_bytes(png)
            (OUT / "items" / f"{item_id}.svg").write_text(svg)
            (OUT / "graphs" / f"{item_id}.json").write_text(json.dumps(meta, indent=1, sort_keys=True))
            for q in qs:
                rows.append(dict(qid=f"{item_id}_{q['qtype']}", item_id=item_id, level=level,
                                 image=f"items/{item_id}.png", sha256=hashlib.sha256(png).hexdigest(),
                                 tags=meta["tags"], **q))
            print(item_id, meta["width"], "x", meta["height"], "nodes", meta["n_nodes"],
                  "xings", meta["n_crossings"], "attempt", meta["attempt"],
                  " ".join(f"{q['qtype']}={q['answer']}" for q in qs))
    with open(OUT / "items.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
