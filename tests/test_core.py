import sympy as sp
import pytest

from app.parser import ParseError, parse_line, parse_steps
from app.verifier import disagreeing_value, verify

x = sp.Symbol("x")


def check(question, lines):
    return verify(parse_line(question), parse_steps(lines))


# ---------- parser ----------

def test_keeps_brackets_unexpanded():
    p = parse_line("3(x+2) = 18")
    assert p.kind == "equation"
    assert "x + 2" in str(p.eq.lhs)


def test_unicode_and_implicit_mult():
    p = parse_line("2x² − 5x + 2 = 0")
    assert sp.expand(p.eq.lhs - (2 * x**2 - 5 * x + 2)) == 0


@pytest.mark.parametrize("text,vals", [
    ("x = 4", {4}),
    ("x = ±3", {3, -3}),
    ("x = 2 or x = 3", {2, 3}),
    ("x = 2, 3", {2, 3}),
    ("x = 1/2 or 2", {sp.Rational(1, 2), 2}),
])
def test_solution_lines(text, vals):
    p = parse_steps([text])[0]
    assert p.kind == "solutions"
    assert set(p.values) == vals


@pytest.mark.parametrize("text", ["Solve 5x - 3 = 2x + 9", "Q1. Solve: 5x-3 = 2x+9",
                                  "Find x: 5x - 3 = 2x + 9", "solve for x, 5x - 3 = 2x + 9"])
def test_strips_question_words(text):
    p = parse_line(text)
    assert p.var == x and sp.solve(p.eq.lhs - p.eq.rhs, x) == [4]


def test_words_left_in_maths_raise():
    with pytest.raises(ParseError):
        parse_line("value = 3x + 2")


def test_bad_line_raises():
    with pytest.raises(ParseError):
        parse_line("3x + = ")
    with pytest.raises(ParseError):
        parse_line("3x + 2")


# ---------- verifier ----------

def test_all_correct():
    v = check("3(x+2) = 18", ["3x + 6 = 18", "3x = 12", "x = 4"])
    assert v.first_bad is None and v.final_correct


def test_distribution_error_found_at_first_line():
    v = check("3(x+2) = 18", ["3x + 2 = 18", "3x = 16", "x = 16/3"])
    assert v.first_bad == 0
    assert v.steps[0].kind == "wrong_step"
    # later lines are internally consistent with the wrong line
    assert v.steps[1].ok and v.steps[2].ok
    assert not v.final_correct


def test_sign_error_mid_solution():
    v = check("2x + 5 = 11", ["2x = 11 + 5", "2x = 16", "x = 8"])
    assert v.first_bad == 0


def test_error_in_later_step():
    v = check("5x - 3 = 2x + 9", ["5x - 2x = 9 + 3", "3x = 12", "x = 3"])
    assert v.first_bad == 2
    assert v.steps[2].kind == "wrong_step"


def test_lost_root():
    v = check("x^2 = 9", ["x = 3"])
    assert v.first_bad == 0 and v.steps[0].kind == "lost_root"


def test_root_sign_from_factor():
    v = check("x^2 - 5x + 6 = 0", ["(x-2)(x-3) = 0", "x = -2 or x = -3"])
    assert v.first_bad == 1 and v.steps[1].kind == "wrong_step"


def test_extra_root():
    v = check("x - 2 = 0", ["x^2 - 2x = 0", "x = 0 or 2"])
    assert v.first_bad == 0 and v.steps[0].kind == "extra_root"


def test_conflict_value():
    a, b = parse_line("3(x+2) = 18"), parse_line("3x + 2 = 18")
    c = disagreeing_value(a, b, x)
    assert c and c["x"] == 1
    assert c["a"][0] == 9 and c["b"][0] == 5
