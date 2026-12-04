"""Find where each written line sits in the photo, using the pixels (not the LLM).

The vision model reads the text well but its box coordinates were measured to be
off by a different scale in x and y, so the highlight landed on the wrong line.
Instead we use a classic method:

  1. ink   = pixels much darker than the local background (handles shadows and
             faint ruled lines on notebook paper)
  2. rows  = count ink pixels in every row -> horizontal "bands" of writing
  3. tidy  = merge bands split by a small gap (e.g. a fraction), drop specks
  4. match = the student's N lines are the last N bands (the question is above them)

If the bands don't fit the transcription, we return None and the UI simply
doesn't draw a box on the photo, rather than pointing at the wrong line.
"""
from __future__ import annotations

import io

from PIL import Image, ImageFilter, ImageOps

WORK_WIDTH = 600          # analyse a small copy: fast, and enough for line bands


def _ink_mask(img: Image.Image):
    g = ImageOps.grayscale(img)
    w, h = g.size
    scale = WORK_WIDTH / w
    g = g.resize((WORK_WIDTH, max(1, int(h * scale))))
    background = g.filter(ImageFilter.GaussianBlur(radius=15))
    gp, bp = g.load(), background.load()
    W, H = g.size
    # ink: at least 60 grey levels darker than the blurred surroundings
    return [[(bp[x, y] - gp[x, y]) > 60 for x in range(W)] for y in range(H)], W, H


def _bands(rows: list[int], min_ink: int) -> list[list[int]]:
    bands, start = [], None
    for y, n in enumerate(rows + [0]):
        if n >= min_ink and start is None:
            start = y
        elif n < min_ink and start is not None:
            bands.append([start, y])
            start = None
    return bands


def find_line_boxes(image_bytes: bytes) -> list[list[int]]:
    """All writing bands, top to bottom, as [x0, y0, x1, y1] in 0..1000 of width/height."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    mask, W, H = _ink_mask(img)
    rows = [sum(r) for r in mask]
    if not any(rows):
        return []
    bands = _bands(rows, min_ink=max(2, int(max(rows) * 0.05)))
    if not bands:
        return []

    # merge bands split by a small gap (fractions, superscripts, dots)
    heights = sorted(b[1] - b[0] for b in bands)
    med = heights[len(heights) // 2] or 1
    merged = [bands[0]]
    for b in bands[1:]:
        if b[0] - merged[-1][1] < med * 0.35:
            merged[-1][1] = b[1]
        else:
            merged.append(b)
    heights = sorted(b[1] - b[0] for b in merged)
    med = heights[len(heights) // 2] or 1
    merged = [b for b in merged if b[1] - b[0] >= med * 0.4]

    boxes = []
    for y0, y1 in merged:
        cols = [x for x in range(W) if any(mask[y][x] for y in range(y0, y1))]
        if not cols:
            continue
        pad_y = int((y1 - y0) * 0.25)
        boxes.append([
            int(max(0, cols[0] - 6) * 1000 / W), int(max(0, y0 - pad_y) * 1000 / H),
            int(min(W, cols[-1] + 6) * 1000 / W), int(min(H, y1 + pad_y) * 1000 / H),
        ])
    return boxes


def assign_boxes(image_bytes: bytes, n_steps: int) -> list[list[int]] | None:
    """Boxes for the student's n_steps lines (the last n bands), or None if they don't fit."""
    try:
        boxes = find_line_boxes(image_bytes)
    except Exception:
        return None
    if n_steps == 0 or len(boxes) < n_steps or len(boxes) > n_steps + 3:
        return None
    return boxes[-n_steps:]


def assign_page_boxes(image_bytes: bytes, steps_per_question: list[int]) -> list[list[list[int]]] | None:
    """Boxes for every question's steps on a page holding several questions.

    The bands must match the page exactly, one band per line: each question's line, then its
    steps, question after question. Anything else (a question written over two lines, a stray
    mark) returns None, so the UI circles the line in the typed list rather than in the wrong
    place on the photo.
    """
    try:
        boxes = find_line_boxes(image_bytes)
    except Exception:
        return None
    if not steps_per_question or len(boxes) != sum(1 + n for n in steps_per_question):
        return None
    out, i = [], 0
    for n in steps_per_question:
        i += 1                                 # the question's own line
        out.append(boxes[i:i + n])
        i += n
    return out
