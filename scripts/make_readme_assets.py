"""Render README figures from the built showcase (real certified artifacts, nothing drawn by hand).

uv run python scripts/make_readme_assets.py        # writes docs/assets/*.png
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from groundline.render.raster import font
from groundline.service import Showcase, diff_overlay, load_showcase

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "docs" / "assets"
WIDTH = 1400


def _drawing_only(png: bytes) -> Image.Image:
    """Crop to the diagram: drop the legend band at the bottom and trim the white margin."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    a = np.asarray(im.convert("L"))
    rows = np.nonzero((a < 200).any(axis=1))[0]
    # the legend is the last block of ink rows after the largest blank gap
    gaps = np.diff(rows)
    cut = rows[int(np.argmax(gaps))] + 1 if len(gaps) and gaps.max() > 25 else a.shape[0]
    cols = np.nonzero((a[:cut] < 200).any(axis=0))[0]
    return im.crop((max(0, cols[0] - 12), max(0, rows[0] - 12), min(im.width, cols[-1] + 12), cut + 6))


def _caption(im: Image.Image, text: str) -> Image.Image:
    out = Image.new("RGB", (im.width, im.height + 44), "white")
    out.paste(im, (0, 44))
    ImageDraw.Draw(out).text((8, 10), text, fill=(25, 25, 25), font=font(22))
    return out


def _stack(images: list[Image.Image]) -> Image.Image:
    scaled = [im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.Resampling.LANCZOS) for im in images]
    out = Image.new("RGB", (WIDTH, sum(i.height for i in scaled) + 16 * (len(scaled) - 1)), "white")
    y = 0
    for im in scaled:
        out.paste(im, (0, y))
        y += im.height + 16
    return out


def _fmt(answer: object) -> str:
    if isinstance(answer, bool):
        return "yes" if answer else "no"
    return ", ".join(answer) if isinstance(answer, tuple) else str(answer)


def build(show: Showcase) -> list[Path]:
    ASSETS.mkdir(parents=True, exist_ok=True)
    written = []
    for name, run, qtype in (
        ("pair_q1", "final", "Q1_REACH"),
        ("pair_q4", "final", "Q4_CONNECTED_AT"),
        ("pair_styled", "styles", None),
    ):
        pairs = show.pairs_in(run, qtype)
        if not pairs:
            continue
        p = pairs[0]
        base_png, twin_png = show.image(p.base, p.run), show.image(p.twin, p.run)
        figure = _stack(
            [
                _caption(_drawing_only(base_png), f"Base — {p.base.question.text}  →  {_fmt(p.base.question.answer)}"),
                _caption(_drawing_only(twin_png), f"Twin — same question, one edit  →  {_fmt(p.twin.question.answer)}"),
                _caption(_drawing_only(diff_overlay(base_png, twin_png)), "Changed pixels (red)"),
            ]
        )
        path = ASSETS / f"{name}.png"
        figure.save(path, optimize=True)
        written.append(path)
    return written


if __name__ == "__main__":
    show = load_showcase()
    if not show.available:
        sys.exit("showcase not built: make showcase")
    for path in build(show):
        print(path)
