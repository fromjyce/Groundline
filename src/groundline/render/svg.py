"""SVG export of a Scene for crisp viewing. Not the image sent to models (that is raster.py)."""

from __future__ import annotations

import math
from html import escape

from groundline.core.schemas import Arc, Circle, Polygon, Polyline, Primitive, Rect, Scene

FILL = {"ink": "#000", "paper": "#fff", "none": "none"}


def _prim(p: Primitive) -> str:
    if isinstance(p, Polyline):
        pts = " ".join(f"{x:g},{y:g}" for x, y in p.points)
        return f'<polyline points="{pts}" fill="none" stroke-width="{p.width:g}"/>'
    if isinstance(p, Polygon):
        pts = " ".join(f"{x:g},{y:g}" for x, y in p.points)
        sw = f'stroke-width="{p.width:g}"' if p.width else 'stroke="none"'
        return f'<polygon points="{pts}" fill="{FILL[p.fill]}" {sw}/>'
    if isinstance(p, Circle):
        sw = f'stroke-width="{p.width:g}"' if p.width else 'stroke="none"'
        return f'<circle cx="{p.cx:g}" cy="{p.cy:g}" r="{p.r:g}" fill="{FILL[p.fill]}" {sw}/>'
    if isinstance(p, Rect):
        return (f'<rect x="{p.x0:g}" y="{p.y0:g}" width="{p.x1 - p.x0:g}" height="{p.y1 - p.y0:g}" '
                f'rx="{p.radius:g}" fill="{FILL[p.fill]}" stroke-width="{p.width:g}"/>')  # fmt: skip
    if isinstance(p, Arc):
        a0, a1 = math.radians(p.start), math.radians(p.end)
        x0, y0 = p.cx + p.r * math.cos(a0), p.cy + p.r * math.sin(a0)
        x1, y1 = p.cx + p.r * math.cos(a1), p.cy + p.r * math.sin(a1)
        return f'<path d="M{x0:g},{y0:g} A{p.r:g},{p.r:g} 0 0 1 {x1:g},{y1:g}" fill="none" stroke-width="{p.width:g}"/>'
    anchor = "middle" if p.anchor == "middle" else "start"
    weight = ' font-weight="bold"' if p.bold else ""
    return (f'<text x="{p.x:g}" y="{p.y:g}" font-size="{p.size:g}" text-anchor="{anchor}"{weight} '
            f'dominant-baseline="central" stroke="none" fill="#000">{escape(p.text)}</text>')  # fmt: skip


def to_svg(scene: Scene) -> str:
    body = "".join(
        f'<g id="el{el.id}" data-role="{el.role}" data-ref="{escape(el.ref)}">'
        + "".join(_prim(p) for p in scene.geometry[el.id]) + "</g>"
        for el in scene.elements
    )  # fmt: skip
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{scene.width_px}" height="{scene.height_px}" '
            f'viewBox="0 0 {scene.width_px} {scene.height_px}"><rect width="100%" height="100%" fill="#fff"/>'
            f'<g stroke="#000" font-family="Helvetica, Arial, sans-serif">{body}</g></svg>')  # fmt: skip
