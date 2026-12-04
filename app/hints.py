"""Content for every rung of the hint ladder.

Most hints are *computed*, not generated: the numbers in a contradiction, the
blank in a fill-in step and the practice problems all come from code, so they
are always correct and never contain the final answer by accident.

Levels:
  L0  point at the wrong line
  L1  contradiction: the student's own answer does not fit the line before
  L2  a question about the idea they are missing
  L3  a worked example with different numbers (uses y, not x)
  L4  fill in the blank on their own step
  L5  show the corrected step (never the final answer)
Scaffold extras (for a student who stays confused):
  MICRO     a small calculation the student does themselves
  PRACTICE  the same trap on an easier problem
"""
from __future__ import annotations

import random
import re

import sympy as sp

from .diagnoser import Diagnosis
from .parser import ParsedLine, fmt, parse_line
from .verifier import solution_set

LEVEL_NAMES = {
    "L0": "Point at the line",
    "L1": "Show the contradiction",
    "L2": "Ask about the idea",
    "L3": "Similar example",
    "L4": "Fill the blank",
    "L5": "Show the corrected step",
    "MICRO": "Small calculation",
    "PRACTICE": "Easier practice",
}


def _num(v) -> str:
    v = sp.nsimplify(v)
    return fmt(v)


def line_text(line: ParsedLine) -> str:
    return line.raw.strip()


# ---------- L0 ----------

def locate(line_no: int | None, cur: ParsedLine) -> str:
    where = f"line {line_no + 1}" if line_no is not None else "this line"
    before = "Everything before it is right, but s" if line_no else "S"
    return (f"Look closely at {where}: `{line_text(cur)}`. "
            f"{before}omething changes in this line that should not. Can you spot what it is?")


# ---------- L1: contradiction ----------

def student_value(prev: ParsedLine, cur: ParsedLine, var):
    """A value that makes the student's line true but not the line before."""
    s, p = solution_set(cur, var), solution_set(prev, var)
    if isinstance(s, sp.FiniteSet):
        for v in sorted(s, key=lambda t: float(t)):
            if v not in p:
                return v
    return None


def evaluate_sides(line: ParsedLine, var, value):
    lhs = sp.nsimplify(sp.sympify(line.eq.lhs).subs(var, value))
    rhs = sp.nsimplify(sp.sympify(line.eq.rhs).subs(var, value))
    return lhs, rhs


def contradiction(prev: ParsedLine, cur: ParsedLine, var, diag: Diagnosis) -> str:
    if diag.misconception == "LOST_ROOT":
        return (f"Your line `{line_text(cur)}` gives only part of the answer. "
                f"Is there another number that also makes `{line_text(prev)}` true? Try a negative number.")
    v = student_value(prev, cur, var)
    if v is not None and prev.kind == "equation":
        lhs, rhs = evaluate_sides(prev, var, v)
        return (f"Let's test your line. `{line_text(cur)}` is true when {var} = {_num(v)}. "
                f"Now put {var} = {_num(v)} into the line before, `{line_text(prev)}`: "
                f"the left side is {_num(lhs)} but the right side is {_num(rhs)}. "
                "They don't match, so this step changed the equation instead of just rewriting it.")
    # fallback: compare the two lines at x = 1
    if prev.kind == "equation" and cur.kind == "equation":
        a, b = evaluate_sides(prev, var, 1), evaluate_sides(cur, var, 1)
        return (f"Try {var} = 1 in both lines. `{line_text(prev)}` gives {_num(a[0])} = {_num(a[1])}, "
                f"but `{line_text(cur)}` gives {_num(b[0])} = {_num(b[1])}. "
                "Two lines of the same working should behave the same way.")
    return f"Compare `{line_text(prev)}` and `{line_text(cur)}` carefully. Do they really say the same thing?"


# ---------- L2: concept question ----------

_QUESTIONS = {
    "DIST_FIRST_ONLY": "In `{site}`, the number outside the bracket multiplies which terms: only the first one, or every term inside?",
    "NEG_DIST": "In `{site}`, what happens to the sign of each term inside the bracket when you open it?",
    "SIGN_ON_TRANSPOSE": "You moved `{site}` to the other side of '='. When a term crosses '=', what happens to its sign?",
    "WRONG_INVERSE": "In `{site}`, {var} is multiplied by a number. What is the opposite of multiplying, to undo it?",
    "COMBINE_UNLIKE": "Can a number and a {var}-term be added into one term? Check with {var} = 1: is `{site}` the same as what you wrote?",
    "SQUARE_OF_SUM": "Is (a + b)² the same as a² + b²? Try a = 1 and b = 1: what is (1 + 1)², and what is 1² + 1²?",
    "ROOT_SIGN_FROM_FACTOR": "For `{site}` to be 0, one bracket must be 0. If `{var} - 2 = 0`, what is {var}: 2 or -2?",
    "LOST_ROOT": "Which numbers, when squared, give the number on the right? Remember (-3)² = 9 too.",
    "ARITHMETIC_SLIP": "Your method is right. Redo the calculation in this line slowly, one number at a time.",
    "UNCLASSIFIED": "What did you do to get from `{prev}` to `{cur}`? Did you do exactly the same thing to both sides, and to every term?",
}


def concept_question(diag: Diagnosis, prev: ParsedLine, cur: ParsedLine, var) -> str:
    t = _QUESTIONS.get(diag.misconception, _QUESTIONS["UNCLASSIFIED"])
    return t.format(site=diag.site or line_text(prev), var=var, prev=line_text(prev), cur=line_text(cur))


# ---------- L3: worked example with different numbers ----------

_ANALOGUES = {
    "DIST_FIRST_ONLY": "Example: 4(y + 5) = 4×y + 4×5 = 4y + 20. The 4 multiplies both y and 5, so it is not 4y + 5.",
    "NEG_DIST": "Example: 10 - (y + 4) = 10 - y - 4. The minus changes the sign of both y and 4.",
    "SIGN_ON_TRANSPOSE": "Example: y + 7 = 12 becomes y = 12 - 7. The +7 crossed '=' and became -7.",
    "WRONG_INVERSE": "Example: 5y = 20 becomes y = 20 ÷ 5. We undo ×5 by dividing by 5, not by subtracting 5.",
    "COMBINE_UNLIKE": "Example: 4y + 3 = 11. 4y and 3 cannot be added together. Move the 3 first: 4y = 11 - 3.",
    "SQUARE_OF_SUM": "Example: (y + 2)² = y² + 2×y×2 + 2² = y² + 4y + 4. Check with y = 1: (1 + 2)² = 9 and 1 + 4 + 4 = 9. But 1² + 2² = 5, which is wrong.",
    "ROOT_SIGN_FROM_FACTOR": "Example: (y - 5)(y + 1) = 0 means y - 5 = 0 or y + 1 = 0, so y = 5 or y = -1. The sign flips.",
    "LOST_ROOT": "Example: y² = 16 means y = 4 or y = -4, because (-4)² = 16 as well.",
    "ARITHMETIC_SLIP": "Example: 7y = 9 + 5 means 7y = 14. Work out each number carefully before the next step.",
    "UNCLASSIFIED": "Every step must keep the equation balanced: whatever you do, do it to both sides and to every term.",
}


def analogue(diag: Diagnosis) -> str:
    return _ANALOGUES.get(diag.misconception, _ANALOGUES["UNCLASSIFIED"])


# ---------- L4: fill in the blank ----------

_TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-zA-Z]+|[^\s]")


def _blank_from_fix(fix: str, cur_text: str) -> str | None:
    """Put a blank where the correct step differs from what the student wrote."""
    spans = list(_TOKEN.finditer(fix))
    f = [m.group() for m in spans]
    c = _TOKEN.findall(cur_text.replace(" ", ""))
    target = None
    if len(f) == len(c):
        target = next((i for i, (a, b) in enumerate(zip(f, c)) if a != b), None)
    if target is None:
        nums_in_cur = set(re.findall(r"\d+", cur_text))
        target = next((i for i, t in enumerate(f) if t.isdigit() and t not in nums_in_cur), None)
    if target is None:
        return None
    m = spans[target]
    return fix[: m.start()] + "__" + fix[m.end():]


def blank(diag: Diagnosis, prev: ParsedLine, cur: ParsedLine, var) -> str:
    if diag.misconception == "ROOT_SIGN_FROM_FACTOR":
        return f"Fill the blank: if `{var} - 2 = 0` then `{var} = __`. Now do the same for each bracket in `{diag.site}`."
    if diag.misconception == "LOST_ROOT":
        known = sorted(solution_set(cur, var), key=float)
        if known:
            return f"Fill the blank: `{var} = {_num(known[0])}` or `{var} = __`."
    if diag.fix:
        b = _blank_from_fix(diag.fix, line_text(cur))
        if b:
            return f"Fill the blank and write the full line: `{b}`"
    return f"Rewrite the step from `{line_text(prev)}` again, changing one thing at a time."


# ---------- L5: corrected step ----------

def is_final_answer(text: str, truth: sp.Set) -> bool:
    """Would showing `text` give away the final answer?"""
    try:
        p = parse_line(text)
    except Exception:
        return False
    return p.kind == "solutions"


def corrected(diag: Diagnosis, truth: sp.Set) -> str | None:
    if not diag.fix or is_final_answer(diag.fix, truth):
        return None
    return (f"Here is the correct version of this step: `{diag.fix}`. "
            "Copy it, check that you see why, and then carry on to the answer yourself.")


# ---------- MICRO: a calculation the student does ----------

def micro(prev: ParsedLine, cur: ParsedLine, var):
    """Returns (question, expected_number, follow_up_text) or None."""
    if prev.kind != "equation":
        return None
    v = student_value(prev, cur, var)
    if v is not None:
        lhs, rhs = evaluate_sides(prev, var, v)
        q = (f"Let's check it together. Your line is true for {var} = {_num(v)}. "
             f"Put {var} = {_num(v)} into `{line_text(prev)}`. What number do you get on the left side?")
        follow = (f"So the left side is {_num(lhs)}, but the right side is {_num(rhs)}. "
                  f"{var} = {_num(v)} does not fit the line before, so the mistake is in this step.")
        return q, lhs, follow
    lhs, rhs = evaluate_sides(prev, var, 1)
    q = f"Put {var} = 1 into the left side of `{line_text(prev)}`. What number do you get?"
    follow = f"Right side is {_num(rhs)}. Now compare with your line using {var} = 1 too."
    return q, lhs, follow


# ---------- PRACTICE / TRANSFER problems ----------

def _gen(rule: str, rng: random.Random, var: str = "x") -> str:
    r = rng.choice([2, 3, 4, 5, 6])
    a = rng.choice([2, 3, 4, 5])
    b = rng.choice([1, 2, 3, 4, 5, 7])
    x = var
    if rule == "DIST_FIRST_ONLY":
        return f"{a}({x} + {b}) = {a * (r + b)}"
    if rule == "NEG_DIST":
        c = a * 5 + b + r
        return f"{c} - ({x} + {b}) = {c - (r + b)}"
    if rule in ("SIGN_ON_TRANSPOSE", "COMBINE_UNLIKE"):
        return f"{a}{x} + {b} = {a * r + b}"
    if rule == "WRONG_INVERSE":
        return f"{a}{x} = {a * r}"
    if rule == "SQUARE_OF_SUM":
        return f"({x} + {b})^2 = {(r + b) ** 2}"
    if rule == "ROOT_SIGN_FROM_FACTOR":
        q = r + rng.choice([1, 2, 3])
        return f"({x} - {r})({x} - {q}) = 0"
    if rule == "LOST_ROOT":
        return f"{x}^2 = {r * r}"
    c = a + rng.choice([1, 2, 3])
    return f"{c}{x} - {b} = {a}{x} + {(c - a) * r - b}"   # ARITHMETIC_SLIP / UNCLASSIFIED


def practice_problem(rule: str, rng: random.Random, avoid: tuple = (), avoid_answers=frozenset()) -> ParsedLine:
    """A fresh problem with the same trap. Never one already used, never with the same answer."""
    used = {a.replace(" ", "") for a in avoid}
    for _ in range(30):
        text = _gen(rule, rng)
        p = parse_line(text)
        sols = solution_set(p, p.var)
        if text.replace(" ", "") in used or (isinstance(sols, sp.FiniteSet) and set(sols) & set(avoid_answers)):
            continue
        return p
    return p


def first_step(problem: ParsedLine, rule: str, var) -> str | None:
    """The correct first step of a practice problem, for the rule it was built to test."""
    from .malrules import BY_ID
    from .diagnoser import _linear_next, valid_fix
    try:
        for cand in BY_ID[rule].apply(problem.eq, var):
            if cand.fix is not None:
                f = valid_fix(problem, fmt(cand.fix), var)
                if f:
                    return f
    except Exception:
        pass
    return valid_fix(problem, _linear_next(problem, var), var)
