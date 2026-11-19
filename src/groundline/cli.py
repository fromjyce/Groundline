"""groundline CLI. Side effects (disk) happen here and in io/."""

from __future__ import annotations

import argparse
import getpass
import sys
from collections import Counter
from pathlib import Path

from groundline import GENERATOR_VERSION
from groundline.core.hashing import config_hash
from groundline.core.schemas import QType
from groundline.families.pid.family import FAMILIES
from groundline.generate import Generated, generate_one, plan
from groundline.io.config import REPO, load_bins, load_yaml
from groundline.io.manual_log import log_manual
from groundline.io.store import write_generated, write_manifest, write_rejected
from groundline.io.viewer import write_viewer


def cmd_generate(a: argparse.Namespace) -> int:
    fam = FAMILIES[a.family]
    grid = load_yaml(a.grid)
    available = {p.qtype for p in fam.questions()}
    qtypes: list[QType] = [q for q in grid["qtypes"] if q in available]
    missing = [q for q in grid["qtypes"] if q not in available]
    if missing:
        print(f"note: not implemented yet, skipped: {', '.join(missing)}", file=sys.stderr)
    all_bins = load_bins()
    bins = {b: all_bins[b] for b in grid["bins"]}
    long_side = int(load_yaml(REPO / "configs" / "render.yaml")["long_side_px"])
    n = a.n if a.n is not None else len(qtypes) * len(bins) * int(grid["per_cell"])
    run = Path(a.out) if a.out else REPO / "runs" / f"{a.family}-s{a.seed}-n{n}"
    specs = plan(a.family, qtypes, bins, n, a.seed, long_side)
    codes: Counter[str] = Counter()
    for s in specs:
        r = generate_one(fam, s)
        if isinstance(r, Generated):
            write_generated(run, r)
            codes["OK"] += 1
        else:
            write_rejected(run, r)
            codes[r.code] += 1
    config = {"family": a.family, "grid": grid, "bins": {b: d.model_dump() for b, d in bins.items()},
              "long_side": long_side, "qtypes": qtypes}  # fmt: skip
    write_manifest(run, {"generator_version": GENERATOR_VERSION, "config": config, "config_hash": config_hash(config),
                         "seed": a.seed, "n": n, "counts": dict(sorted(codes.items()))})  # fmt: skip
    print(
        f"{run}: {codes['OK']}/{n} candidates; rejects: {dict(sorted((k, v) for k, v in codes.items() if k != 'OK'))}"
    )
    return 0


def cmd_viewer(a: argparse.Namespace) -> int:
    print(write_viewer(Path(a.run)))
    return 0


def cmd_log_manual(a: argparse.Namespace) -> int:
    rec = log_manual(Path(a.log), a.who or getpass.getuser(), a.what, a.why, a.item)
    print(rec)
    return 0


def cmd_pending(name: str, milestone: str) -> int:
    print(f"groundline {name}: not implemented yet (lands in {milestone}, SPEC §11)", file=sys.stderr)
    return 2


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="groundline")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="generate uncertified candidates into runs/<id>/candidates")
    g.add_argument("--family", default="pid", choices=sorted(FAMILIES))
    g.add_argument("--grid", default=str(REPO / "configs" / "grid_main.yaml"))
    g.add_argument("--n", type=int, default=None)
    g.add_argument("--seed", type=int, default=1)
    g.add_argument("--out", default=None)
    v = sub.add_parser("viewer", help="write runs/<id>/index.html")
    v.add_argument("--run", required=True)
    m = sub.add_parser("log-manual", help="record a manual intervention")
    m.add_argument("--item", action="append", default=[])
    m.add_argument("--what", required=True)
    m.add_argument("--why", required=True)
    m.add_argument("--who", default=None)
    m.add_argument("--log", default=str(REPO / "manual_log.jsonl"))
    for name in ("certify", "eval", "report", "inject-defects"):
        sub.add_parser(name, help="not implemented yet")
    return p


PENDING = {"certify": "M2", "eval": "M2", "report": "M3", "inject-defects": "M2"}


def main(argv: list[str] | None = None) -> int:
    p = parser()
    a, extra = p.parse_known_args(argv)
    if a.cmd in PENDING:
        return cmd_pending(a.cmd, PENDING[a.cmd])
    if extra:
        p.error(f"unrecognized arguments: {' '.join(extra)}")
    return {"generate": cmd_generate, "viewer": cmd_viewer, "log-manual": cmd_log_manual}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
