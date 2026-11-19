"""Legend drawn on every sheet (SPEC §6 prompt contract: the legend explains symbols)."""

from __future__ import annotations

from groundline.core.schemas import Polyline, Primitive, Rect, Text
from groundline.families.pid import symbols as S
from groundline.render.geometry import arrowhead, dashes, hop_pieces

ENTRIES = [
    ("valve_open", "Valve, open"), ("valve_closed", "Valve, closed (blocks flow)"),
    ("globe", "Globe valve (open / closed as filled)"), ("check", "Check valve (passes flow one way only)"),
    ("control", "Control valve"), ("pump", "Pump"), ("hx", "Heat exchanger"), ("vessel", "Vessel"),
    ("tank", "Tank"), ("bubble", "Instrument: PT pressure, FT flow, TT temperature, LT level"),
    ("controller", "Controller (FIC, PIC, LIC, TIC)"), ("dot", "Junction: lines connected"),
    ("jump", "Crossing: lines NOT connected"), ("arrow", "Flow direction"),
    ("signal", "Signal line (not a pipe)"), ("pent", "Feed (IN) / product (OUT)"),
]  # fmt: skip
ROW_H, TOP = 42.0, 36.0


def _line(x1: float, y1: float, x2: float, y2: float) -> Primitive:
    return Polyline(points=((x1, y1), (x2, y2)), width=S.LW)


def _glyph(key: str, x: float, y: float) -> list[Primitive]:
    stub = [_line(x - 18, y, x + 18, y)]
    if key == "jump":
        pieces, arcs = hop_pieces([(x - 18, y), (x + 18, y)], [(x, y)], 6, S.LW)
        under = [_line(x, y - 16, x, y - 10.5), _line(x, y - 1.5, x, y + 16)]
        return [Polyline(points=tuple(p), width=S.LW) for p in pieces] + list(arcs) + under
    table: dict[str, list[Primitive]] = {
        "valve_open": stub + S.g_valve(x, y, False), "valve_closed": stub + S.g_valve(x, y, True),
        "globe": stub + S.g_valve(x, y, False, globe=True), "check": stub + S.g_check(x, y),
        "control": [_line(x - 18, y + 5, x + 18, y + 5), *S.g_valve(x, y + 5, False), *S.g_actuator(x, y - 16, y + 5)],
        "pump": S.g_pump(x, y, 14), "hx": S.g_hx(x, y, 14), "vessel": S.g_vessel(x - 10, y - 15, 20, 30),
        "tank": S.g_tank(x - 10, y - 15, 20, 30), "bubble": S.g_bubble(x, y, 14) + S.two_line_tag(x, y, "PT-123", 8),
        "controller": S.g_controller(x, y, 13) + S.two_line_tag(x, y, "FIC-123", 7.5),
        "dot": [*stub, _line(x, y, x, y + 16), *S.g_dot(x, y)],
        "arrow": [*stub, arrowhead(x + 4, y, "E", 5.5)],
        "signal": [Polyline(points=tuple(p), width=1.3) for p in dashes([[(x - 18, y), (x + 18, y)]], 4, 3)],
        "pent": S.g_pentagon(x - 20, y - 8, 40, 16),
    }  # fmt: skip
    return table[key]


def legend(x0: float, y0: float, width: float) -> tuple[list[tuple[str, list[Primitive]]], float]:
    """Returns ([(ref, primitives)], height) for a legend box at (x0, y0) spanning `width` units."""
    out: list[tuple[str, list[Primitive]]] = []
    x, row = x0 + S.C, 0
    for key, label in ENTRIES:
        item_w = 52 + len(label) * 6.3 + 26
        if x + item_w > x0 + width - S.C and x > x0 + S.C:
            x, row = x0 + S.C, row + 1
        y = y0 + TOP + row * ROW_H
        out.append(
            (
                f"legend:{key}",
                [*_glyph(key, x + 22, y), Text(x=x + 52, y=y, size=11, text=label, anchor="start")],
            )
        )
        x += item_w
    h = TOP + (row + 1) * ROW_H
    frame: list[Primitive] = [Rect(x0=x0 + 4, y0=y0, x1=x0 + width - 4, y1=y0 + h - 6, fill="none", width=1.0),
             Text(x=x0 + S.C, y=y0 + 14, size=11, text="LEGEND", anchor="start", bold=True)]  # fmt: skip
    return [("legend:frame", frame), *out], h
