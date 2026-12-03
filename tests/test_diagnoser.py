import pytest

from app.diagnoser import diagnose
from app.parser import parse_line, parse_steps
from app.verifier import verify


def run(question, lines):
    q, s = parse_line(question), parse_steps(lines)
    return diagnose(q, s, verify(q, s))


@pytest.mark.parametrize("question,lines,bad,rule", [
    ("3(x+2) = 18",        ["3x + 2 = 18", "3x = 16"],              0, "DIST_FIRST_ONLY"),
    ("10 - (x+2) = 5",     ["10 - x + 2 = 5", "12 - x = 5"],        0, "NEG_DIST"),
    ("2x + 5 = 11",        ["2x = 11 + 5", "2x = 16", "x = 8"],      0, "SIGN_ON_TRANSPOSE"),
    ("3x = 12",            ["x = 12 - 3"],                           0, "WRONG_INVERSE"),
    ("4x + 8 = 3x + 10",   ["4x + 8 - 3x = 10", "x + 8 = 10", "x = 18"], 2, "SIGN_ON_TRANSPOSE"),
    ("2x + 3 = 15",        ["5x = 15", "x = 3"],                     0, "COMBINE_UNLIKE"),
    ("(x+3)^2 = 25",       ["x^2 + 9 = 25", "x^2 = 16"],             0, "SQUARE_OF_SUM"),
    ("x^2 - 5x + 6 = 0",   ["(x-2)(x-3) = 0", "x = -2 or x = -3"],   1, "ROOT_SIGN_FROM_FACTOR"),
    ("x^2 = 9",            ["x = 3"],                                0, "LOST_ROOT"),
    ("5x - 3 = 2x + 9",    ["5x - 2x = 9 + 3", "3x = 13"],           1, "ARITHMETIC_SLIP"),
])
def test_rules_detected(question, lines, bad, rule):
    d = run(question, lines)
    assert d.bad_step == bad
    assert d.misconception == rule
    assert d.concept


def test_site_points_at_bracket():
    d = run("3(x+2) = 18", ["3x + 2 = 18"])
    assert "x + 2" in d.site


def test_correct_solution_has_no_diagnosis():
    d = run("3(x+2) = 18", ["3x + 6 = 18", "3x = 12", "x = 4"])
    assert d.misconception == "NONE" and d.bad_step is None


def test_unknown_error_is_unclassified():
    d = run("2x + 4 = 10", ["x^2 = 7"])
    assert d.misconception == "UNCLASSIFIED" and d.bad_step == 0
