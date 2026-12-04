import io
from pathlib import Path

from PIL import Image, ImageDraw

from app.lines import assign_boxes, assign_page_boxes, find_line_boxes

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def page(lines=4, ruled=True) -> bytes:
    img = Image.new("RGB", (1000, 600), (250, 248, 240))
    d = ImageDraw.Draw(img)
    if ruled:
        for y in range(50, 600, 40):
            d.line([(0, y), (1000, y)], fill=(205, 215, 235), width=2)   # faint notebook lines
    for i in range(lines):
        y = 60 + i * 120
        d.rectangle([80, y, 80 + 200 + 60 * i, y + 45], fill=(20, 30, 110))  # a "line of writing"
    b = io.BytesIO()
    img.save(b, format="JPEG")
    return b.getvalue()


def test_finds_each_written_line_and_ignores_ruling():
    boxes = find_line_boxes(page())
    assert len(boxes) == 4
    tops = [b[1] for b in boxes]
    assert tops == sorted(tops)
    # 2nd band covers y = 180..225 px of 600 -> 300..375 of 1000
    assert boxes[1][1] <= 300 <= boxes[1][3] and boxes[1][1] <= 375 <= boxes[1][3]


def test_steps_are_the_last_bands():
    boxes = assign_boxes(page(lines=4), 3)      # question + 3 steps
    assert len(boxes) == 3 and boxes[0][1] > 150


def test_question_on_photo_never_gets_step_ring():
    # question + 4 steps written, but two lines ran together into one band: only 4 bands.
    # The last 4 would start at the question, so circle nothing on the photo instead.
    assert assign_boxes(page(lines=4), 4, question_on_photo=True) is None
    # all 5 bands found: steps are the last 4, below the question
    boxes = assign_boxes(page(lines=5), 4, question_on_photo=True)
    assert len(boxes) == 4 and boxes[0][1] > 150
    # question not on the photo: 4 bands are the 4 steps
    assert len(assign_boxes(page(lines=4), 4)) == 4


def test_upright_photo_never_gets_a_standing_ring():
    # an upright page whose rows don't fit must not fall back to columns read as sideways lines
    img = Image.new("RGB", (1000, 600), (250, 248, 240))
    d = ImageDraw.Draw(img)
    for i in range(4):                       # 4 rows, each made of 5 separate "words"
        for j in range(5):
            d.rectangle([60 + j * 190, 60 + i * 130, 60 + j * 190 + 120, 105 + i * 130], fill=(20, 30, 110))
    b = io.BytesIO()
    img.save(b, format="JPEG")
    assert assign_boxes(b.getvalue(), 4, question_on_photo=True) is None
    boxes = assign_boxes(b.getvalue(), 3, question_on_photo=True)
    assert len(boxes) == 3 and all(x1 - x0 > y1 - y0 for x0, y0, x1, y1 in boxes)


def test_mismatch_gives_no_boxes():
    assert assign_boxes(page(lines=2), 3) is None
    assert assign_boxes(page(lines=0), 1) is None


def test_real_sample_lines():
    data = (SAMPLES / "synthetic_dist_error.jpg").read_bytes()
    assert len(find_line_boxes(data)) == 4      # question + 3 lines of working


def test_page_with_two_questions_gets_a_box_per_step():
    """Each question's steps get their own bands, skipping each question's line."""
    data = (SAMPLES / "two_questions.png").read_bytes()
    boxes = assign_page_boxes(data, [3, 3])
    assert boxes is not None and [len(b) for b in boxes] == [3, 3]
    every = [b for q in boxes for b in q]
    tops = [b[1] for b in every]
    assert tops == sorted(tops)                       # top to bottom, question 1 before question 2
    assert boxes[1][0][1] > boxes[0][-1][3]           # Q2's first step is below Q1's last step


def test_page_that_does_not_add_up_gives_no_boxes():
    data = (SAMPLES / "two_questions.png").read_bytes()
    assert assign_page_boxes(data, [3, 2]) is None    # one band unaccounted for: don't guess
    assert assign_page_boxes(data, []) is None


def turned(data: bytes, degrees: int) -> bytes:
    """The page photographed sideways: PIL turns anticlockwise for positive degrees."""
    img = Image.open(io.BytesIO(data)).rotate(degrees, expand=True)
    b = io.BytesIO()
    img.save(b, format="JPEG")
    return b.getvalue()


def test_sideways_photo_still_gets_a_box_per_line():
    """A phone photo can arrive sideways with no rotation tag; the lines then run down the photo."""
    clockwise = assign_boxes(turned(page(lines=4), -90), 3)
    assert clockwise is not None and len(clockwise) == 3
    for x0, y0, x1, y1 in clockwise:
        assert y1 - y0 > x1 - x0                          # tall boxes: lines run top to bottom
    # turned clockwise, the first line is on the right, so the steps go right to left
    lefts = [b[0] for b in clockwise]
    assert lefts == sorted(lefts, reverse=True)

    anticlockwise = assign_boxes(turned(page(lines=4), 90), 3)
    assert anticlockwise is not None
    lefts = [b[0] for b in anticlockwise]
    assert lefts == sorted(lefts)                         # first line on the left


def test_faint_pen_on_a_dim_photo_is_still_found():
    img = Image.open(io.BytesIO(page(lines=4))).point(lambda v: 90 + v * 0.25)   # dim, low contrast
    b = io.BytesIO()
    img.save(b, format="JPEG")
    assert len(find_line_boxes(b.getvalue())) == 4
