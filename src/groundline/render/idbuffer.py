"""ID buffer: every pixel holds the id of the topmost element drawn there (0 = background).
Ids are packed into RGB24. Drawn from the same primitives as the visual render, without
anti-aliasing; labels contribute their filled text bounding box."""

from __future__ import annotations

import io

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from groundline.core.schemas import Scene
from groundline.render.raster import draw_primitive, png_bytes

MAX_ID = (1 << 24) - 1


def encode(i: int) -> tuple[int, int, int]:
    if not 0 <= i <= MAX_ID:
        raise ValueError(f"element id {i} out of RGB24 range")
    return (i >> 16) & 255, (i >> 8) & 255, i & 255


def render_idbuf(scene: Scene) -> Image.Image:
    im = Image.new("RGB", (scene.width_px, scene.height_px), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for el in scene.elements:
        c = encode(el.id)
        for p in scene.geometry[el.id]:
            draw_primitive(d, p, 1.0, c, c, text_box=True)
    return im


def idbuf_png(scene: Scene) -> bytes:
    return png_bytes(render_idbuf(scene))


def decode(png: bytes) -> NDArray[np.uint32]:
    """PNG bytes → (H, W) uint32 element-id array."""
    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB"), dtype=np.uint32)
    return ((a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]).astype(np.uint32)


def encode_array_png(ids: NDArray[np.uint32]) -> bytes:
    """Encode an ID array to RGB24 PNG without changing its pixel dimensions."""
    rgb = np.stack(
        ((ids >> 16) & 255, (ids >> 8) & 255, ids & 255),
        axis=-1,
    ).astype(np.uint8)
    return png_bytes(Image.fromarray(rgb, "RGB"))


def false_colour(ids: NDArray[np.uint32]) -> bytes:
    """Human-viewable ID buffer: each id gets a stable pseudo-random colour, background white."""
    h = (ids * np.uint32(2654435761)) & np.uint32(0xFFFFFF)
    rgb = np.stack([(h >> 16) & 255, (h >> 8) & 255, h & 255], axis=-1).astype(np.uint8)
    rgb = (rgb // 2 + 64).astype(np.uint8)
    rgb[ids == 0] = 255
    return png_bytes(Image.fromarray(rgb, "RGB"))
