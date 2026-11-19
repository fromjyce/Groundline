"""M0 spike: SVG render with a drawn legend, rasterised to PNG at the exact size sent to models."""

from __future__ import annotations

import io

import cairosvg
from PIL import Image

from layout import Layout
from sampler import Graph

C = 16  # svg units per cell
LW = 1.8  # pipe stroke
FONT = 10
LONG_SIDE = 1536


def _t(x, y, s, size=FONT, anchor="middle", weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{weight}" dominant-baseline="central" stroke="none" fill="#000">{s}</text>')


def _line(x1, y1, x2, y2, w=LW, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke-width="{w}"{d}/>'


# ---- glyphs, centred at (x, y) ----
def g_valve(x, y, closed):
    f = "#000" if closed else "#fff"
    return (f'<path d="M{x-11},{y-6} L{x+11},{y+6} L{x+11},{y-6} L{x-11},{y+6} Z" fill="{f}" '
            f'stroke-width="1.4"/>')


def g_check(x, y):
    return (f'<path d="M{x-10},{y-6} L{x+7},{y} L{x-10},{y+6} Z" fill="#fff" stroke-width="1.4"/>'
            + _line(x + 8, y - 7, x + 8, y + 7, 2))


def g_pump(x, y, r=17):
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fff" stroke-width="1.6"/>'
            f'<path d="M{x-r*0.45},{y-r*0.6} L{x+r*0.75},{y} L{x-r*0.45},{y+r*0.6} Z" fill="none" stroke-width="1.3"/>')


def g_hx(x, y, r=17):
    zz = " ".join(f"L{x - r + 4 + i * (2 * r - 8) / 6:.1f},{y + (6 if i % 2 else -6)}" for i in range(7))
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fff" stroke-width="1.6"/>'
            f'<path d="M{x-r},{y} {zz} L{x+r},{y}" fill="none" stroke-width="1.3"/>')


def g_vessel(x0, y0, w, h):
    return f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="{w/2}" fill="#fff" stroke-width="1.8"/>'


def g_tank(x0, y0, w, h):
    return (f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#fff" stroke-width="1.8"/>'
            + _line(x0, y0 + 6, x0 + w, y0 + 6, 1))


def g_pent(x0, y0, w, h, label):
    tip = 8
    return (f'<path d="M{x0},{y0} L{x0+w-tip},{y0} L{x0+w},{y0+h/2} L{x0+w-tip},{y0+h} L{x0},{y0+h} Z" '
            f'fill="#fff" stroke-width="1.4"/>' + _t(x0 + (w - tip) / 2 + 1, y0 + h / 2, label, FONT - 1))


def g_bubble(x, y, ikind, num, r=15):
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="#fff" stroke-width="1.4"/>'
            + _line(x - r, y, x + r, y, 0.8) + _t(x, y - 6.5, ikind, 9, weight="bold") + _t(x, y + 6.5, num, 9))


def g_arrow(x, y, d, s=5.5):
    pts = {"E": [(s, 0), (-s, -s * 0.7), (-s, s * 0.7)], "W": [(-s, 0), (s, -s * 0.7), (s, s * 0.7)],
           "S": [(0, s), (-s * 0.7, -s), (s * 0.7, -s)], "N": [(0, -s), (-s * 0.7, s), (s * 0.7, s)]}[d]
    p = " ".join(f"{x+a:.1f},{y+b:.1f}" for a, b in pts)
    return f'<polygon points="{p}" fill="#000" stroke="none"/>'


def g_dot(x, y, r=4.2):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="#000" stroke="none"/>'


# ---- nodes ----
def _node(g: Graph, L: Layout, n: str) -> str:
    nd = g.nodes[n]
    r, c = L.pos[n]
    w, h = L.size[n]
    x0, y0, W, H = c * C, r * C, w * C, h * C
    cx = x0 + W / 2
    k = nd.kind
    if k == "tee":
        return g_dot(cx, y0 + C / 2)
    if k in ("source", "sink"):
        return g_pent(x0, y0 + 1, W, H - 2, nd.tag)
    out = []
    if k in ("valve", "check"):
        y = y0 + 1.5 * C
        out += [_line(x0, y, x0 + W, y), g_valve(cx, y, nd.state == "closed") if k == "valve" else g_check(cx, y),
                _t(cx, y0 + C / 2, nd.tag)]
    elif k == "instrument":
        y = y0 + 3.5 * C
        num = nd.tag.split("-")[1]
        out += [_line(x0, y, x0 + W, y), _line(cx, y, cx, y0 + 1.3 * C + 15, 1.2),
                g_bubble(cx, y0 + 1.3 * C, nd.ikind, num)]
    elif k in ("pump", "heat_exchanger"):
        y = y0 + 2.5 * C
        out += [_line(x0, y, x0 + W, y), (g_pump if k == "pump" else g_hx)(cx, y), _t(cx, y0 + C / 2, nd.tag)]
    else:  # vessel / tank: stubs to each port row
        bx0, bw = x0 + 0.5 * C, W - C
        for i in range(max(len(g.pred(n)), len(g.succ(n)))):
            y = y0 + (2 + 2 * i + 0.5) * C
            if i < len(g.pred(n)):
                out.append(_line(x0, y, bx0 + 2, y))
            if i < len(g.succ(n)):
                out.append(_line(bx0 + bw - 2, y, x0 + W, y))
        out.append((g_vessel if k == "vessel" else g_tank)(bx0, y0 + C, bw, H - C))
        out.append(_t(cx, y0 + C / 2, nd.tag))
    return "".join(out)


# ---- pipes ----
def _center(cell):
    return ((cell[1] + 0.5) * C, (cell[0] + 0.5) * C)


def _points(g: Graph, L: Layout, eid: str, u: str, v: str) -> list[tuple[float, float]]:
    cells = L.routes[eid]
    pts = []
    if g.nodes[u].kind == "tee":
        pts.append(_center(L.pos[u]))
    else:
        x, y = _center(cells[0])
        pts.append((x - C / 2, y))
    pts += [_center(cl) for cl in cells]
    if g.nodes[v].kind == "tee":
        pts.append(_center(L.pos[v]))
    else:
        x, y = _center(cells[-1])
        pts.append((x + C / 2, y))
    simp = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = simp[-1], pts[i], pts[i + 1]
        if not ((a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1])):
            simp.append(b)
    simp.append(pts[-1])
    return simp


def _pipe(pts, hops: list[tuple[float, float]], r=5.0) -> str:
    d = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if y1 == y2 and x1 != x2:
            sg = 1 if x2 > x1 else -1
            xs = sorted([hx for hx, hy in hops if hy == y1 and min(x1, x2) < hx < max(x1, x2)],
                        key=lambda hx: sg * hx)
            for hx in xs:
                sweep = 1 if sg > 0 else 0
                d.append(f"L{hx - sg*r:.1f},{y1:.1f} A{r},{r} 0 0 {sweep} {hx + sg*r:.1f},{y1:.1f}")
        d.append(f"L{x2:.1f},{y2:.1f}")
    return f'<path d="{" ".join(d)}" fill="none" stroke-width="{LW}"/>'


def _arrow_for(pts, avoid: list[tuple[float, float]]) -> str:
    segs = sorted(zip(pts, pts[1:]), key=lambda s: -(abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1])))
    for (x1, y1), (x2, y2) in segs:
        ln = abs(x2 - x1) + abs(y2 - y1)
        if ln < 1.5 * C:
            continue
        d = ("E" if x2 > x1 else "W") if y1 == y2 else ("S" if y2 > y1 else "N")
        for f in (0.5, 0.35, 0.65, 0.2, 0.8):
            x, y = x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
            if all(abs(x - ax) + abs(y - ay) > 1.2 * C for ax, ay in avoid):
                return g_arrow(x, y, d)
    return ""


LEGEND = [
    ("valve_open", "Gate valve, open"), ("valve_closed", "Gate valve, closed (blocks flow)"),
    ("check", "Check valve (flow one way only)"), ("pump", "Pump"), ("hx", "Heat exchanger"),
    ("vessel", "Vessel"), ("tank", "Tank"), ("bubble", "Instrument: PT pressure, FT flow, TT temp., LT level"),
    ("dot", "Junction: lines connected"), ("jump", "Crossing: lines NOT connected"),
    ("arrow", "Flow direction"), ("pent", "Feed (IN) / product (OUT) boundary"),
]


def _legend(x0, y0, width) -> tuple[str, int]:
    row_h = 40
    out = []
    x, row = x0 + C, 0
    for key, label in LEGEND:
        item_w = 50 + len(label) * 6.4 + 28
        if x + item_w > x0 + width - C and x > x0 + C:
            x, row = x0 + C, row + 1
        y = y0 + 34 + row * row_h
        gx = x + 22
        glyph = {
            "valve_open": _line(gx - 18, y, gx + 18, y) + g_valve(gx, y, False),
            "valve_closed": _line(gx - 18, y, gx + 18, y) + g_valve(gx, y, True),
            "check": _line(gx - 18, y, gx + 18, y) + g_check(gx, y),
            "pump": g_pump(gx, y, 14), "hx": g_hx(gx, y, 14),
            "vessel": g_vessel(gx - 10, y - 15, 20, 30), "tank": g_tank(gx - 10, y - 15, 20, 30),
            "bubble": g_bubble(gx, y, "PT", "123", 14),
            "dot": _line(gx - 18, y, gx + 18, y) + _line(gx, y, gx, y + 16) + g_dot(gx, y),
            "jump": _pipe([(gx - 18, y), (gx + 18, y)], [(gx, y)], 5) + _line(gx, y - 16, gx, y + 16),
            "arrow": _line(gx - 18, y, gx + 18, y) + g_arrow(gx + 4, y, "E"),
            "pent": g_pent(gx - 20, y - 8, 40, 16, ""),
        }[key]
        out += [glyph, _t(x + 50, y, label, FONT + 1, anchor="start")]
        x += item_w
    h = 34 + (row + 1) * row_h
    out.insert(0, f'<rect x="{x0 + 4}" y="{y0}" width="{width - 8}" height="{h - 6}" fill="#fff" stroke-width="1"/>'
               + _t(x0 + C, y0 + 13, "LEGEND", FONT + 1, anchor="start", weight="bold"))
    return "".join(out), h


def to_svg(g: Graph, L: Layout) -> tuple[str, int, int]:
    W = max(L.cols * C, 900)
    Hd = L.rows * C
    legend, lh = _legend(0, Hd, W)
    H = Hd + lh + 6
    s = LONG_SIDE / max(W, H)
    pw, ph = round(W * s), round(H * s)
    hops: dict[str, list] = {}
    xings = []
    for cell, h_eid, _ in L.crossings:
        hops.setdefault(h_eid, []).append(_center(cell))
        xings.append(_center(cell))
    body = []
    for eid, u, v in sorted(g.edges):
        pts = _points(g, L, eid, u, v)
        body.append(_pipe(pts, hops.get(eid, [])))
        body.append(_arrow_for(pts, xings))
    nodes = [_node(g, L, n) for n in sorted(g.nodes)]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{pw}" height="{ph}" viewBox="0 0 {W} {H}">'
           f'<rect width="{W}" height="{H}" fill="#fff"/>'
           f'<g stroke="#000" fill="#000" font-family="Helvetica, Arial, sans-serif" stroke-linecap="butt">'
           + "".join(body) + "".join(nodes) + legend + "</g></svg>")
    return svg, pw, ph


def to_png(svg: str, pw: int, ph: int) -> bytes:
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=pw, output_height=ph)
    im = Image.open(io.BytesIO(png))
    assert im.size == (pw, ph), (im.size, pw, ph)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()
