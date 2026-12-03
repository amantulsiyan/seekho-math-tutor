"""Deterministic step checker.

A step from line i-1 to line i is valid when it keeps the same set of real
solutions. Comparing the sets (instead of the text) also tells us what kind
of mistake it is:

  same set           -> valid
  strict subset      -> lost_root       (x^2 = 9  ->  x = 3)
  strict superset    -> extra_root      (an extraneous solution appeared)
  anything else      -> wrong_step
"""
from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from .parser import ParsedLine


@dataclass
class StepResult:
    idx: int            # index of the line being checked (transition idx-1 -> idx)
    ok: bool
    kind: str           # valid | lost_root | extra_root | wrong_step
    before: sp.Set
    after: sp.Set


@dataclass
class Verdict:
    steps: list[StepResult]
    first_bad: int | None       # index of the first wrong line, None if all valid
    final_correct: bool         # last line is an answer line that solves the question
    true_solutions: sp.Set


def solution_set(line: ParsedLine, var: sp.Symbol) -> sp.Set:
    if line.kind == "solutions":
        return sp.FiniteSet(*[sp.nsimplify(sp.simplify(v)) for v in line.values])
    expr = sp.simplify(line.eq.lhs - line.eq.rhs)
    return sp.solveset(expr, var, domain=sp.S.Reals)


def classify(before: sp.Set, after: sp.Set) -> str:
    if before == after:
        return "valid"
    if after.is_subset(before):
        return "lost_root"
    if before.is_subset(after):
        return "extra_root"
    return "wrong_step"


def verify(question: ParsedLine, steps: list[ParsedLine]) -> Verdict:
    var = question.var or next((s.var for s in steps if s.var), sp.Symbol("x"))
    truth = solution_set(question, var)

    results: list[StepResult] = []
    prev = truth
    for i, line in enumerate(steps):
        cur = solution_set(line, var)
        kind = classify(prev, cur)
        results.append(StepResult(i, kind == "valid", kind, prev, cur))
        prev = cur

    first_bad = next((r.idx for r in results if not r.ok), None)
    # finished only if the last line is an answer ("x = 4"), not just a correct equation
    final_ok = bool(steps) and steps[-1].kind == "solutions" and solution_set(steps[-1], var) == truth
    return Verdict(results, first_bad, final_ok, truth)


def disagreeing_value(a: ParsedLine, b: ParsedLine, var: sp.Symbol, tries=(1, 2, 0, -1, 3)):
    """Find a simple x where the two lines' (lhs - rhs) differ.

    Used for the cognitive-conflict hint: "put x = 1 in both lines".
    Returns (x, value_in_a, value_in_b) for each side, or None.
    """
    if a.kind != "equation" or b.kind != "equation":
        return None
    for t in tries:
        try:
            la, ra = (sp.sympify(side).subs(var, t) for side in (a.eq.lhs, a.eq.rhs))
            lb, rb = (sp.sympify(side).subs(var, t) for side in (b.eq.lhs, b.eq.rhs))
            la, ra, lb, rb = (sp.nsimplify(sp.simplify(v)) for v in (la, ra, lb, rb))
        except Exception:
            continue
        if (la - ra) != (lb - rb) or la != lb:
            return {"x": t, "a": (la, ra), "b": (lb, rb)}
    return None
