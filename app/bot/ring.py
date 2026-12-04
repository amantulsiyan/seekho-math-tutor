"""Draw the red ring around the wrong line on the student's photo (the web app's
PhotoMarker, as a picture). Boxes are in 0..1000 units of the photo's width and
height, measured on the upright photo, so the photo is turned upright first."""
from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageOps

RED = (220, 38, 38)
MAX_SIDE = 1600


def ring_box(box, width: int, height: int) -> tuple[float, float, float, float]:
    """A line's box (0..1000) -> the ellipse around it, in pixels. Same padding as the web app."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = w / 2 + max(18, w * 0.06), h / 2 + max(22, h * 0.45)
    sx, sy = width / 1000, height / 1000
    return (max(0, (cx - rx) * sx), max(0, (cy - ry) * sy),
            min(width - 1, (cx + rx) * sx), min(height - 1, (cy + ry) * sy))


def draw_ring(photo: bytes, box) -> bytes:
    """The photo as JPEG with a red ring around `box`."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(photo))).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    draw = ImageDraw.Draw(img)
    stroke = max(4, round(min(img.size) / 160))
    draw.ellipse(ring_box(box, *img.size), outline=RED, width=stroke)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return out.getvalue()
