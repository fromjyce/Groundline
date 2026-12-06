"""P&ID symbol footprints (cells) and glyph primitives. Labels live inside the footprint so routes
can never run over them."""

from __future__ import annotations

import math

from groundline.core.schemas import Circle, Fill, Polygon, Polyline, Primitive, ProcessGraph, Rect, Text
from groundline.layout.grid import BlockSpec


def block_spec(g: ProcessGraph, n: str) -> BlockSpec:
    kind = g.by_id[n].kind
    ports = max(len(g.in_edges(n)), len(g.out_edges(n)), 1)
    if kind == "tee":
        return BlockSpec(1, 1, point=True)
    if kind in ("source", "sink"):
        return BlockSpec(5, 1, (0,), (0,))
    if kind in ("valve_gate", "valve_globe", "valve_check"):
        return BlockSpec(3, 2, (1,), (1,))  # row 0 label, row 1 glyph
    if kind == "valve_control":
        return BlockSpec(3, 3, (1,), (1,), sig_cols=(1,))  # row 0 actuator, 1 glyph, 2 label
    if kind == "instrument":
        return BlockSpec(3, 4, (3,), (3,), sig_cols=(1,))  # rows 0-2 bubble, row 3 pipe
    if kind == "controller":
        return BlockSpec(3, 3, sig_cols=(0, 2))
    if kind in ("pump", "heat_exchanger"):
        return BlockSpec(4, 4, (2,), (2,))  # row 0 label, rows 1-3 glyph
    rows = tuple(2 + 2 * i for i in range(max(ports, 2)))  # vessel / tank: row 0 label
    return BlockSpec(4, 2 + 2 * max(ports, 2), rows, rows)


# ---------------- glyphs (units: one cell = C) ----------------
C = 12.0
LW = 1.35  # pipe stroke; preserves the prior pixel width after cell compaction.
GW = 1.5  # glyph stroke
FONT = 10.0


def _bowtie(x: float, y: float, fill: Fill, hw: float = 11, hh: float = 6.5) -> list[Primitive]:
    return [
        Polygon(points=((x - hw, y - hh), (x, y), (x - hw, y + hh)), fill=fill, width=GW),
        Polygon(points=((x + hw, y - hh), (x, y), (x + hw, y + hh)), fill=fill, width=GW),
    ]


def g_valve(x: float, y: float, closed: bool, globe: bool = False) -> list[Primitive]:
    out = _bowtie(x, y, "ink" if closed else "paper")
    if globe:
        out.append(Circle(cx=x, cy=y, r=3.2, fill="ink", width=GW))
    return out


def g_check(x: float, y: float) -> list[Primitive]:
    return [
        Polygon(points=((x - 10, y - 6.5), (x + 6, y), (x - 10, y + 6.5)), fill="paper", width=GW),
        Polyline(points=((x + 7, y - 7.5), (x + 7, y + 7.5)), width=2.2),
    ]


def g_actuator(x: float, top: float, body_y: float) -> list[Primitive]:
    """Diaphragm actuator: stem from the valve body up to a dome whose flat side faces down."""
    r, base = 7.0, top + 9.0
    dome = tuple((x + r * math.cos(math.radians(a)), base - r * math.sin(math.radians(a))) for a in range(0, 181, 15))
    return [
        Polyline(points=((x, body_y - 3), (x, base)), width=GW),
        Polygon(points=dome, fill="paper", width=GW),
    ]


def g_pump(x: float, y: float, r: float = 17) -> list[Primitive]:
    return [
        Circle(cx=x, cy=y, r=r, fill="paper", width=1.7),
        Polygon(points=((x - r * 0.45, y - r * 0.6), (x + r * 0.75, y), (x - r * 0.45, y + r * 0.6)), fill="none",
                width=1.3),
    ]  # fmt: skip


def g_hx(x: float, y: float, r: float = 17) -> list[Primitive]:
    zz = [(x - r, y)] + [(x - r + 4 + i * (2 * r - 8) / 6, y + (6 if i % 2 else -6)) for i in range(7)] + [(x + r, y)]
    return [Circle(cx=x, cy=y, r=r, fill="paper", width=1.7), Polyline(points=tuple(zz), width=1.3)]


def g_vessel(x0: float, y0: float, w: float, h: float) -> list[Primitive]:
    return [Rect(x0=x0, y0=y0, x1=x0 + w, y1=y0 + h, radius=w / 2, fill="paper", width=1.8)]


def g_tank(x0: float, y0: float, w: float, h: float) -> list[Primitive]:
    return [Rect(x0=x0, y0=y0, x1=x0 + w, y1=y0 + h, fill="paper", width=1.8),
            Polyline(points=((x0, y0 + 6), (x0 + w, y0 + 6)), width=1.0)]  # fmt: skip


def g_pentagon(x0: float, y0: float, w: float, h: float) -> list[Primitive]:
    tip = 8.0
    pts = ((x0, y0), (x0 + w - tip, y0), (x0 + w, y0 + h / 2), (x0 + w - tip, y0 + h), (x0, y0 + h))
    return [Polygon(points=pts, fill="paper", width=GW)]


def g_bubble(x: float, y: float, r: float = 15) -> list[Primitive]:
    return [
        Circle(cx=x, cy=y, r=r, fill="paper", width=GW),
        Polyline(points=((x - r, y), (x + r, y)), width=0.8),
    ]


def g_controller(x: float, y: float, r: float = 15) -> list[Primitive]:
    return [Rect(x0=x - r - 2, y0=y - r - 2, x1=x + r + 2, y1=y + r + 2, fill="paper", width=1.0),
            *g_bubble(x, y, r)]  # fmt: skip


def g_dot(x: float, y: float, r: float = 4.4) -> list[Primitive]:
    return [Circle(cx=x, cy=y, r=r, fill="ink", width=0)]


def two_line_tag(x: float, y: float, tag: str, size: float = 8.5) -> list[Primitive]:
    letters, num = tag.split("-")
    return [
        Text(x=x, y=y - 6.5, size=size, text=letters, bold=True),
        Text(x=x, y=y + 6.5, size=size, text=num),
    ]
