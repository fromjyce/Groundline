"""Write docs/RESULTS.md from the built showcase (runs/showcase). Every number is computed, none typed in.

uv run python scripts/make_report.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from groundline.analysis.metrics import wilson
from groundline.analysis.report import by_model, discordance, grouped_pair_stats, pair_stats
from groundline.service import BASELINE_LABELS, QTYPES, Showcase, load_showcase

REPO = Path(__file__).resolve().parents[1]


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


def ci(c: tuple[float, float] | None) -> str:
    return "—" if c is None else f"{c[0]:.0%}–{c[1]:.0%}"


def table(header: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def report(show: Showcase) -> str:
    out = [
        f"# Results (generated)\n\nGenerator v{show.generator_version}. Produced by `scripts/make_report.py` from "
        "`runs/showcase`; do not edit by hand. Unmeasured items are excluded, never imputed. Intervals are "
        "Wilson 95%.\n"
    ]
    out.append("Runs (predeclared): " + "; ".join(f"{r.label} — `{r.grid}`, seed {r.seed}" for r in show.runs) + "\n")

    out.append("## Certified yield (finals grid)\n")
    rows = []
    for q in QTYPES:
        cells = [(show.certified.get(("final", q, b), 0), show.candidates.get(("final", q, b), 0)) for b in range(5)]
        k, n = sum(c[0] for c in cells), sum(c[1] for c in cells)
        rows.append([QTYPES[q].label, *(f"{a}/{b}" for a, b in cells), f"**{k}/{n}**", ci(wilson(k, n))])
    out.append(table(["type", "bin 0", "bin 1", "bin 2", "bin 3", "bin 4", "total", "95% CI"], rows) + "\n")
    sweep = [r for r in show.runs if r.dir.startswith("q1-")]
    if sweep:
        rows = [
            [
                r.seed,
                sum(v for k, v in show.certified.items() if k[0] == r.dir),
                sum(v for k, v in show.candidates.items() if k[0] == r.dir),
            ]
            for r in sweep
        ]
        out.append(
            "Q1 replication sweep (certified pairs / candidates): "
            + ", ".join(f"seed {s}: {k}/{n}" for s, k, n in rows)
            + "\n"
        )

    out.append("## Reject reasons\n")
    codes: dict[str, dict[str, int]] = {}
    for (_, q, code), v in show.reject_reasons.items():
        codes.setdefault(code, {}).setdefault(q, 0)
        codes[code][q] += v
    qs = [q for q in QTYPES if any(q in d for d in codes.values())]
    rows = [
        [c, *(d.get(q, 0) for q in qs), sum(d.values())]
        for c, d in sorted(codes.items(), key=lambda kv: -sum(kv[1].values()))
    ]
    out.append(table(["code", *(q.split("_")[0] for q in qs), "total"], rows))
    if show.generation_rejects:
        out.append("\nGeneration-stage rejects: " + ", ".join(f"{k} {v}" for k, v in show.generation_rejects.items()))
    out.append("")

    out.append("## Certifier self-test (injected defects and controls)\n")
    rows = []
    for name, d in sorted(show.defects.items(), key=lambda kv: kv[0].startswith("control")):
        kind = "control: must pass" if name.startswith("control") else "defect: must reject"
        rows.append(
            [
                name,
                kind,
                f"{d['detected']}/{d['eligible']}",
                ci(wilson(d["detected"], d["eligible"])),
                d["expected_reason_detected"],
                d["not_applicable"],
            ]
        )
    out.append(table(["injected", "kind", "rejected", "95% CI", "expected check", "n/a"], rows) + "\n")

    out.append("## Model results on certified pairs\n")
    rows, by_type = [], []
    for baseline, label in BASELINE_LABELS.items():
        for model, rs in by_model(show.scores.get(baseline, [])).items():
            s = pair_stats(rs, show.pairs)
            if not s.measured_items:
                continue
            rows.append(
                [
                    label,
                    model,
                    f"{s.correct_items}/{s.measured_items}",
                    pct(s.item_accuracy),
                    ci(s.item_ci),
                    f"{s.both_correct}/{s.measured_pairs}",
                    pct(s.pair_accuracy),
                    ci(s.pair_ci),
                    f"{s.flipped}/{s.measured_pairs}",
                ]
            )
            for q, g in grouped_pair_stats(rs, show.pairs, lambda p: p.base.question.qtype).items():
                if g.measured_pairs:
                    by_type.append(
                        [
                            QTYPES[q].label,
                            label.split(" ·")[0],
                            model,  # type: ignore[index]
                            f"{g.correct_items}/{g.measured_items}",
                            pct(g.item_accuracy),
                            f"{g.both_correct}/{g.measured_pairs}",
                            pct(g.pair_accuracy),
                            ci(g.pair_ci),
                        ]
                    )
    if not rows:
        out.append("NOT MEASURED: no cached model responses for this generator version.\n")
    else:
        out.append(
            table(
                [
                    "condition",
                    "model",
                    "items",
                    "item acc",
                    "item CI",
                    "pairs",
                    "pair acc",
                    "pair CI",
                    "answer flipped",
                ],
                rows,
            )
            + "\n"
        )
        out.append("### By question type\n")
        out.append(
            table(["type", "cond.", "model", "items", "item acc", "pairs", "pair acc", "pair CI"], sorted(by_type))
            + "\n"
        )
        q8 = show.pairs_in(None, "Q8_CONVENTION")
        for model, rs in by_model(show.scores.get("b0", [])).items():
            d = discordance(rs, q8)
            if d.pairs:
                p = "—" if d.p_value is None else f"{d.p_value:.3f}"
                out.append(
                    f"Q8 drawing convention ({model}, B0): {d.pairs} mirrored/standard pairs; right only on "
                    f"standard {d.only_second}, only on mirrored {d.only_first}; exact McNemar p = {p}.\n"
                )
    return "\n".join(out)


if __name__ == "__main__":
    show = load_showcase()
    if not show.available:
        sys.exit("runs/showcase not built: uv run python scripts/build_showcase.py")
    path = REPO / "docs" / "RESULTS.md"
    path.write_text(report(show) + "\n")
    print(path)
