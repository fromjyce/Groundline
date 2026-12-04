"""Family-agnostic geometry helpers: pipe polylines with jump hops, under-crossing gaps, dashes,
arrowheads, and scaling primitives from layout units to output pixels."""

from __future__ import annotations

import itertools

from groundline.core.schemas import Arc, Circle, Point, Polygon, Polyline, Primitive, Rect, Text

Piece = list[Point]


def scale(p: Primitive, s: float) -> Primitive:
    def pt(q: Point) -> Point:
        return (round(q[0] * s, 3), round(q[1] * s, 3))

    def r(v: float) -> float:
        return round(v * s, 3)

    if isinstance(p, Polyline):
        return Polyline(points=tuple(map(pt, p.points)), width=r(p.width))
    if isinstance(p, Polygon):
        return Polygon(points=tuple(map(pt, p.points)), fill=p.fill, width=r(p.width))
    if isinstance(p, Circle):
        return Circle(cx=r(p.cx), cy=r(p.cy), r=r(p.r), fill=p.fill, width=r(p.width))
    if isinstance(p, Rect):
        return Rect(x0=r(p.x0), y0=r(p.y0), x1=r(p.x1), y1=r(p.y1), radius=r(p.radius), fill=p.fill,
                    width=r(p.width))  # fmt: skip
    if isinstance(p, Arc):
        return Arc(cx=r(p.cx), cy=r(p.cy), r=r(p.r), start=p.start, end=p.end, width=r(p.width))
    return Text(x=r(p.x), y=r(p.y), size=r(p.size), text=p.text, anchor=p.anchor, bold=p.bold)


def simplify(points: list[Point]) -> list[Point]:
    """Drop collinear interior points (orthogonal polylines only)."""
    out = [points[0]]
    for i in range(1, len(points) - 1):
        a, b, c = out[-1], points[i], points[i + 1]
        if not (a[0] == b[0] == c[0] or a[1] == b[1] == c[1]):
            out.append(b)
    out.append(points[-1])
    return out


def _split(points: list[Point], cuts: list[tuple[Point, float]], horizontal: bool) -> list[Piece]:
    """Cut gaps of half-length h centred on each cut point lying on a segment of the given axis."""
    pieces: list[Piece] = [[points[0]]]
    for a, b in itertools.pairwise(points):
        along = 0 if horizontal else 1
        on_axis = (a[1] == b[1]) if horizontal else (a[0] == b[0])
        sg = 1.0 if b[along] >= a[along] else -1.0
        here = [] if not on_axis else sorted(
            ((c, h) for c, h in cuts if c[1 - along] == a[1 - along]
             and min(a[along], b[along]) < c[along] < max(a[along], b[along])),
            key=lambda ch: sg * ch[0][along])  # fmt: skip
        for c, h in here:
            pre, post = list(c), list(c)
            pre[along] -= sg * h
            post[along] += sg * h
            pieces[-1].append((pre[0], pre[1]))
            pieces.append([(post[0], post[1])])
        pieces[-1].append(b)
    return pieces


def hop_pieces(points: list[Point], hops: list[Point], r: float, width: float) -> tuple[list[Piece], list[Arc]]:
    """Horizontal pipe with a semicircular jump (bulging up) of radius r at each hop point."""
    pieces = _split(points, [(h, r) for h in hops], horizontal=True)
    arcs = [Arc(cx=h[0], cy=h[1], r=r, start=180, end=360, width=width) for h in hops]
    return pieces, arcs


def gap_pieces(points: list[Point], gaps: list[tuple[Point, float]]) -> list[Piece]:
    """Vertical pipe passing under jumps: cut a short gap where each hop's arc apex sits."""
    return _split(points, gaps, horizontal=False)


def dashes(pieces: list[Piece], on: float, off: float) -> list[Piece]:
    """Split orthogonal pieces into dash pieces (signal lines)."""
    out: list[Piece] = []
    for piece in pieces:
        for a, b in itertools.pairwise(piece):
            length = abs(b[0] - a[0]) + abs(b[1] - a[1])
            t = 0.0
            while t < length:
                t2 = min(t + on, length)
                out.append([_lerp(a, b, t / length), _lerp(a, b, t2 / length)])
                t = t2 + off
    return out


def _lerp(a: Point, b: Point, f: float) -> Point:
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)


def arrowhead(x: float, y: float, d: str, s: float) -> Polygon:
    k = 0.7 * s
    pts = {
        "E": ((x + s, y), (x - s, y - k), (x - s, y + k)), "W": ((x - s, y), (x + s, y - k), (x + s, y + k)),
        "S": ((x, y + s), (x - k, y - s), (x + k, y - s)), "N": ((x, y - s), (x - k, y + s), (x + k, y + s)),
    }[d]  # fmt: skip
    return Polygon(points=pts, fill="ink", width=0)


def arrow_spot(points: list[Point], avoid: list[Point], min_len: float, clear: float) -> tuple[Point, str] | None:
    """Midpoint-ish spot on the longest segment that keeps `clear` distance from every avoid point."""
    segs = sorted(
        itertools.pairwise(points),
        key=lambda s: -(abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1])),
    )
    for a, b in segs:
        if abs(b[0] - a[0]) + abs(b[1] - a[1]) < min_len:
            continue
        d = ("E" if b[0] > a[0] else "W") if a[1] == b[1] else ("S" if b[1] > a[1] else "N")
        for f in (0.5, 0.35, 0.65, 0.2, 0.8):
            p = _lerp(a, b, f)
            if all(abs(p[0] - q[0]) + abs(p[1] - q[1]) > clear for q in avoid):
                return p, d
    return None
