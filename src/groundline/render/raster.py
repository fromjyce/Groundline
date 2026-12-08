"""Rasterise a Scene with Pillow. The visual PNG and the ID buffer share one drawing routine, so both
come from identical coordinates, widths and z-order (SPEC §7.2). The visual image is drawn at SS×
and downsampled for anti-aliasing; the ID buffer is drawn at 1× without anti-aliasing."""

from __future__ import annotations

import io
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from groundline.core.schemas import Arc, Circle, Polygon, Polyline, Primitive, Rect, RenderStyle, Scene, Text

SS = 4
INK, PAPER = 0, 255
Color = int | tuple[int, int, int]


@lru_cache(maxsize=64)
def font(px: float) -> ImageFont.FreeTypeFont:
    """Pillow's bundled FreeType font: identical on every platform for a given Pillow version."""
    f = ImageFont.load_default(size=max(1.0, px))
    assert isinstance(f, ImageFont.FreeTypeFont)
    return f


def _w(width: float, k: float) -> int:
    return max(1, round(width * k)) if width > 0 else 0


def draw_primitive(d: ImageDraw.ImageDraw, p: Primitive, k: float, ink: Color, paper: Color, text_box: bool) -> None:
    """Draw one primitive scaled by k. text_box=True draws a label's filled bounding box instead of glyphs."""
    fills = {"ink": ink, "paper": paper, "none": None}
    if isinstance(p, Polyline):
        d.line([(x * k, y * k) for x, y in p.points], fill=ink, width=_w(p.width, k), joint="curve")
    elif isinstance(p, Polygon):
        d.polygon([(x * k, y * k) for x, y in p.points], fill=fills[p.fill], outline=ink if p.width else None,
                  width=_w(p.width, k))  # fmt: skip
    elif isinstance(p, Circle):
        box = ((p.cx - p.r) * k, (p.cy - p.r) * k, (p.cx + p.r) * k, (p.cy + p.r) * k)
        d.ellipse(box, fill=fills[p.fill], outline=ink if p.width else None, width=_w(p.width, k))
    elif isinstance(p, Rect):
        box = (p.x0 * k, p.y0 * k, p.x1 * k, p.y1 * k)
        d.rounded_rectangle(box, radius=p.radius * k, fill=fills[p.fill], outline=ink, width=_w(p.width, k))
    elif isinstance(p, Arc):
        box = ((p.cx - p.r) * k, (p.cy - p.r) * k, (p.cx + p.r) * k, (p.cy + p.r) * k)
        d.arc(box, p.start, p.end, fill=ink, width=_w(p.width, k))
    else:
        _text(d, p, k, ink, text_box)


def _text(d: ImageDraw.ImageDraw, p: Text, k: float, ink: Color, text_box: bool) -> None:
    f = font(p.size * k)
    anchor = "mm" if p.anchor == "middle" else "lm"
    if text_box:
        d.rectangle(d.textbbox((p.x * k, p.y * k), p.text, font=f, anchor=anchor), fill=ink)
    else:
        sw = max(1, round(p.size * k / 22)) if p.bold else 0
        d.text((p.x * k, p.y * k), p.text, font=f, anchor=anchor, fill=ink, stroke_width=sw, stroke_fill=ink)


def png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=9)
    return buf.getvalue()


def render_visual(scene: Scene) -> bytes:
    """Greyscale PNG at exactly (width_px, height_px). Reference style unless scene.style is set."""
    style = scene.style
    ink, paper = (INK, PAPER) if style is None else (style.ink, style.paper)
    big = Image.new("L", (scene.width_px * SS, scene.height_px * SS), paper)
    d = ImageDraw.Draw(big)
    for el in scene.elements:
        for p in scene.geometry[el.id]:
            draw_primitive(d, p, SS, ink, paper, text_box=False)
    im = big.resize((scene.width_px, scene.height_px), Image.Resampling.LANCZOS)
    if style is not None:
        im = _degrade(im, style)
    return png_bytes(im)


def _degrade(im: Image.Image, style: RenderStyle) -> Image.Image:
    """Scan-like degradation: Gaussian blur, then seeded Gaussian sensor noise. Deterministic."""
    if style.blur > 0:
        im = im.filter(ImageFilter.GaussianBlur(radius=style.blur))
    if style.noise > 0:
        rng = np.random.default_rng(style.noise_seed)
        a = np.asarray(im, dtype=np.float32) + rng.normal(0.0, style.noise, size=(im.height, im.width))
        im = Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "L")
    return im
