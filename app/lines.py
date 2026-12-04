"""Find where each written line sits in the photo, using the pixels (not the LLM).

The vision model reads the text well but its box coordinates were measured to be
off by a different scale in x and y, so the highlight landed on the wrong line.
Instead we use a classic method:

  1. ink   = pixels much darker than the local background (handles shadows and
             faint ruled lines on notebook paper); how much darker is set by the
             photo's own contrast, so faint pen in a dim photo still counts
  2. rows  = count ink pixels in every row -> horizontal "bands" of writing
  3. tidy  = merge bands split by a small gap (e.g. a fraction), drop specks
  4. match = the student's N lines are the last N bands (the question is above them)

A phone photo can arrive sideways with nothing saying so (WhatsApp strips the
rotation tag), and the browser shows it sideways too. Then the lines run down the
photo, so we look for bands in the columns instead, and take their order from the
end where the lines line up: handwriting starts every line at the same margin.

If the bands don't fit the transcription, we return None and the UI simply
doesn't draw a box on the photo, rather than pointing at the wrong line.
"""
from __future__ import annotations

import io

from PIL import Image, ImageChops, ImageFilter, ImageOps

WORK_WIDTH = 600          # analyse a small copy: fast, and enough for line bands


def _ink_mask(img: Image.Image):
    g = ImageOps.grayscale(img)
    w, h = g.size
    g = g.resize((WORK_WIDTH, max(1, int(h * WORK_WIDTH / w))))
    background = g.filter(ImageFilter.GaussianBlur(radius=15))
    darker = ImageChops.subtract(background, g)          # how much darker than the surroundings
    # ink: 60 grey levels darker on a clear page; less on a dim photo where even the pen is faint
    levels = sorted(darker.getdata())
    cut = max(20, min(60, levels[int(len(levels) * 0.995)] * 0.6))
    # a 3x3 median removes the speckle a phone camera adds in the dark, and keeps pen strokes
    ink = darker.point(lambda v: 255 if v > cut else 0).filter(ImageFilter.MedianFilter(3))
    W, H = ink.size
    px = ink.load()
    return [[px[x, y] > 0 for x in range(W)] for y in range(H)], W, H


def _bands(rows: list[int], min_ink: int) -> list[list[int]]:
    bands, start = [], None
    for y, n in enumerate(rows + [0]):
        if n >= min_ink and start is None:
            start = y
        elif n < min_ink and start is not None:
            bands.append([start, y])
            start = None
    return bands


def _lines(profile: list[int]) -> list[list[int]]:
    """Bands of writing along one axis of the ink profile, tidied."""
    if not any(profile):
        return []
    bands = _bands(profile, min_ink=max(2, int(max(profile) * 0.05)))
    # drop specks first (a dot, a smudge between lines), so they can't bridge two lines
    mass = [sum(profile[a:b]) for a, b in bands]
    bands = [b for b, m in zip(bands, mass) if m >= max(mass, default=0) * 0.03]
    if not bands:
        return []
    # merge bands split by a small gap (a fraction's bar, a superscript, the dot of an i);
    # lines of handwriting can sit close, so only a gap much smaller than a line joins them
    heights = sorted(b[1] - b[0] for b in bands)
    med = heights[len(heights) // 2] or 1
    merged = [bands[0]]
    for b in bands[1:]:
        if b[0] - merged[-1][1] < med * 0.15:
            merged[-1][1] = b[1]
        else:
            merged.append(b)
    heights = sorted(b[1] - b[0] for b in merged)
    med = heights[len(heights) // 2] or 1
    return [b for b in merged if b[1] - b[0] >= med * 0.4]


def _spread(values: list[int]) -> int:
    return max(values) - min(values) if values else 0


def _find(image_bytes: bytes) -> tuple[list[list[int]], list[list[int]]]:
    """Line boxes read upright (top to bottom) and read sideways (in the order the lines were written)."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    mask, W, H = _ink_mask(img)

    upright = []
    for y0, y1 in _lines([sum(r) for r in mask]):
        cols = [x for x in range(W) if any(mask[y][x] for y in range(y0, y1))]
        if not cols:
            continue
        pad_y = int((y1 - y0) * 0.25)
        upright.append([
            int(max(0, cols[0] - 6) * 1000 / W), int(max(0, y0 - pad_y) * 1000 / H),
            int(min(W, cols[-1] + 6) * 1000 / W), int(min(H, y1 + pad_y) * 1000 / H),
        ])

    sideways, starts, ends = [], [], []
    for x0, x1 in _lines([sum(mask[y][x] for y in range(H)) for x in range(W)]):
        rows = [y for y in range(H) if any(mask[y][x0:x1])]
        if not rows:
            continue
        pad_x = int((x1 - x0) * 0.08)        # the lines sit close: the ring adds the room
        starts.append(rows[0])
        ends.append(rows[-1])
        sideways.append([
            int(max(0, x0 - pad_x) * 1000 / W), int(max(0, rows[0] - 6) * 1000 / H),
            int(min(W, x1 + pad_x) * 1000 / W), int(min(H, rows[-1] + 6) * 1000 / H),
        ])
    # lines begin together at the margin and end ragged. Begun at the top: the photo is turned
    # clockwise, so the first line is on the right. Begun at the bottom: anticlockwise, first on the left.
    if _spread(starts) <= _spread(ends):
        sideways.reverse()
    return upright, sideways


def find_line_boxes(image_bytes: bytes) -> list[list[int]]:
    """All writing bands, top to bottom, as [x0, y0, x1, y1] in 0..1000 of width/height."""
    return _find(image_bytes)[0]


def _fits(boxes: list[list[int]], n_steps: int, question_on_photo: bool) -> bool:
    # the question written above the working needs a band of its own: with only n bands, two
    # lines have run together, and the last n would put step 1 on the question
    least = n_steps + (1 if question_on_photo else 0)
    return 0 < n_steps and least <= len(boxes) <= n_steps + 3


def assign_boxes(image_bytes: bytes, n_steps: int, question_on_photo: bool = False) -> list[list[int]] | None:
    """Boxes for the student's n_steps lines (the last n bands), or None if they don't fit."""
    try:
        upright, sideways = _find(image_bytes)
    except Exception:
        return None
    boxes = _oriented(upright, sideways)
    return boxes[-n_steps:] if _fits(boxes, n_steps, question_on_photo) else None


def _oriented(upright: list[list[int]], sideways: list[list[int]]) -> list[list[int]]:
    """Decide which way the photo is turned first, then use only that reading.

    Read the wrong way, the lines of a sideways photo run together into one or two tall
    blocks; an upright page shows its rows. (Counting columns instead is no test: the gaps
    between words make columns too. And trying sideways just because the upright bands
    didn't fit drew a standing ring on an upright photo.)
    """
    return sideways if len(upright) <= 2 and len(sideways) > len(upright) else upright


def assign_page_boxes(image_bytes: bytes, steps_per_question: list[int]) -> list[list[list[int]]] | None:
    """Boxes for every question's steps on a page holding several questions.

    The bands must match the page exactly, one band per line: each question's line, then its
    steps, question after question. Anything else (a question written over two lines, a stray
    mark) returns None, so the UI circles the line in the typed list rather than in the wrong
    place on the photo.
    """
    try:
        upright, sideways = _find(image_bytes)
    except Exception:
        return None
    want = sum(1 + n for n in steps_per_question)
    boxes = _oriented(upright, sideways)
    if not steps_per_question or len(boxes) != want:
        return None
    out, i = [], 0
    for n in steps_per_question:
        i += 1                                 # the question's own line
        out.append(boxes[i:i + n])
        i += n
    return out
