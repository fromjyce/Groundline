import io
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from groundline.core.rng import make_rng
from groundline.core.schemas import Arc, Circle, Polygon, Polyline, Rect, Scene, Text
from groundline.families.pid.grammar import sample
from groundline.families.pid.layout import layout
from groundline.families.pid.scene import build_scene
from groundline.io.config import load_bins
from groundline.render import geometry as G
from groundline.render.idbuffer import decode, encode, false_colour, idbuf_png
from groundline.render.raster import render_visual
from groundline.render.svg import to_svg

BINS = load_bins()
GOLDEN = Path(__file__).resolve().parents[1] / "golden"
CASES = [(0, 1), (2, 4), (4, 5)]


def scene_for(b: int, seed: int) -> Scene:
    g = sample(make_rng(seed, "g"), BINS[b])
    return build_scene(g, layout(g, make_rng(seed, "l"), BINS[b]))


@pytest.fixture(scope="module", params=CASES, ids=[f"b{b}s{s}" for b, s in CASES])
def scene(request: pytest.FixtureRequest) -> Scene:
    return scene_for(*request.param)


def test_sizes_match_and_long_side(scene: Scene) -> None:
    vis = Image.open(io.BytesIO(render_visual(scene)))
    ids = decode(idbuf_png(scene))
    assert vis.size == (scene.width_px, scene.height_px) == (ids.shape[1], ids.shape[0])
    assert max(vis.size) == 1536


def test_every_drawn_element_is_visible_in_idbuf(scene: Scene) -> None:
    present = set(np.unique(decode(idbuf_png(scene))).tolist())
    for el in scene.elements:
        if el.role in ("node", "pipe", "signal", "dot", "label", "jump", "arrow"):
            assert el.id in present, (el.role, el.ref)
    assert present - {0} <= {el.id for el in scene.elements}


def test_render_is_deterministic(scene: Scene) -> None:
    assert render_visual(scene) == render_visual(scene)
    assert idbuf_png(scene) == idbuf_png(scene)


def test_svg_has_every_element(scene: Scene) -> None:
    svg = to_svg(scene)
    assert svg.count('<g id="el') == len(scene.elements)


@pytest.mark.parametrize(("b", "seed"), CASES)
def test_golden_idbuf(b: int, seed: int) -> None:
    """0-pixel tolerance (CLAUDE.md). Regenerate deliberately with UPDATE_GOLDEN=1."""
    path = GOLDEN / f"idbuf_b{b}_s{seed}.png"
    png = idbuf_png(scene_for(b, seed))
    if os.environ.get("UPDATE_GOLDEN") == "1" or not path.exists():
        path.write_bytes(png)
    assert np.array_equal(decode(path.read_bytes()), decode(png))


def test_idbuf_codec() -> None:
    for i in (0, 1, 255, 256, 70000, (1 << 24) - 1):
        r, g, b = encode(i)
        assert (r << 16) | (g << 8) | b == i
    with pytest.raises(ValueError):
        encode(1 << 24)
    img = Image.open(io.BytesIO(false_colour(np.array([[0, 5]], dtype=np.uint32))))
    assert img.getpixel((0, 0)) == (255, 255, 255) and img.getpixel((1, 0)) != (255, 255, 255)


def test_geometry_helpers() -> None:
    pieces, arcs = G.hop_pieces([(0, 0), (100, 0), (100, 50)], [(40, 0), (70, 0)], 5, 2)
    assert pieces == [[(0, 0), (35.0, 0)], [(45.0, 0), (65.0, 0)], [(75.0, 0), (100, 0), (100, 50)]]
    assert [a.cx for a in arcs] == [40, 70] and arcs[0].width == 2
    back, _ = G.hop_pieces([(100, 0), (0, 0)], [(40, 0)], 5, 2)
    assert back == [[(100, 0), (45.0, 0)], [(35.0, 0), (0, 0)]]
    assert G.gap_pieces([(0, 0), (0, 20)], [((0, 10), 2)]) == [[(0, 0), (0, 8.0)], [(0, 12.0), (0, 20)]]
    assert G.simplify([(0, 0), (5, 0), (10, 0), (10, 5)]) == [(0, 0), (10, 0), (10, 5)]
    assert len(G.dashes([[(0, 0), (20, 0)]], 5, 5)) == 2
    assert G.arrow_spot([(0, 0), (5, 0)], [], 10, 1) is None
    assert G.arrow_spot([(0, 0), (0, 50)], [(0, 25)], 10, 8) == ((0, 10), "S")  # 0.35/0.65 are 7.5 away
    for d in "NSEW":
        assert len(G.arrowhead(0, 0, d, 3).points) == 3
    prims = [
        Polyline(points=((1, 1), (2, 2)), width=1),
        Polygon(points=((0, 0), (1, 0), (0, 1)), fill="ink", width=1),
        Circle(cx=1, cy=1, r=1, fill="paper", width=1),
        Rect(x0=0, y0=0, x1=2, y1=2, fill="none", width=1),
        Arc(cx=1, cy=1, r=1, start=180, end=360, width=1),
        Text(x=1, y=1, size=10, text="A"),
    ]
    for p in prims:
        assert G.scale(p, 2).kind == p.kind
    assert G.scale(prims[5], 2).size == 20  # type: ignore[union-attr]
    svg = to_svg(Scene(width_px=4, height_px=4, elements=(), geometry={}))
    assert svg.startswith("<svg")
