"""Library of common wrong rules ("mal-rules") Class 10 students apply.

Each rule takes the previous line (still unexpanded, because the parser uses
evaluate=False) and returns the wrong lines a student would write if they
applied that rule. The diagnoser then checks whether one of those wrong lines
matches what the student actually wrote.

Every candidate carries the `site`: the exact part of the line the rule was
applied to, so the UI and the hints can point at it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterator

import sympy as sp

from .parser import fmt


@dataclass
class Candidate:
    rule: str
    result: sp.Eq | sp.Set    # a wrong equation, or a wrong set of answers
    site: str                 # the part of the previous line the rule touched
    fix: sp.Eq | str | None = None   # what the correct step would have been


@dataclass
class Rule:
    id: str
    title: str                # short name shown in the state panel
    concept: str              # the idea the student is missing (used by hints)
    apply: Callable[[sp.Eq, sp.Symbol], Iterator[Candidate]]


# ---------- helpers ----------

def _rebuild(e: sp.Basic, args) -> sp.Basic:
    return e.func(*args, evaluate=False) if e.args else e


def _rewrite_nodes(e: sp.Basic, fn):
    """Yield (wrong_expression, right_expression, node) for every node fn can rewrite.

    fn(node) yields (wrong, right) pairs; right may be None when the rule has no
    simple "correct rewrite". Only one node is changed per candidate: a student
    usually makes one mistake per step.
    """
    for wrong, right in fn(e):
        yield wrong, right, e
    for i, a in enumerate(e.args):
        for w, r, node in _rewrite_nodes(a, fn):
            args = list(e.args)
            args[i] = w
            right = None
            if r is not None:
                rargs = list(e.args)
                rargs[i] = r
                right = _rebuild(e, rargs)
            yield _rebuild(e, args), right, node


def _on_both_sides(eq: sp.Eq, fn, rule: str) -> Iterator[Candidate]:
    for w, r, node in _rewrite_nodes(eq.lhs, fn):
        fix = sp.Eq(_flat(r), eq.rhs, evaluate=False) if r is not None else None
        yield Candidate(rule, sp.Eq(w, eq.rhs, evaluate=False), fmt(node), fix)
    for w, r, node in _rewrite_nodes(eq.rhs, fn):
        fix = sp.Eq(eq.lhs, _flat(r), evaluate=False) if r is not None else None
        yield Candidate(rule, sp.Eq(eq.lhs, w, evaluate=False), fmt(node), fix)


def _coeff_and_bracket(e: sp.Basic):
    """For a(b + c + ...) return (a, [b, c, ...]), else None."""
    if not isinstance(e, sp.Mul):
        return None
    adds = [a for a in e.args if isinstance(a, sp.Add)]
    if len(adds) != 1:
        return None
    rest = [a for a in e.args if a is not adds[0]]
    coeff = sp.Mul(*rest, evaluate=False) if len(rest) > 1 else rest[0]
    return coeff, list(adds[0].args)


def _nice(e: sp.Basic) -> sp.Basic:
    """Order an expanded sum like a student writes it: highest power first, number last."""
    if not isinstance(e, sp.Add):
        return e
    def deg(t):
        syms = t.free_symbols
        return -sum(sp.degree(t, s) for s in syms) if syms else 1
    return sp.Add(*sorted(e.args, key=deg), evaluate=False)


def _flat(e: sp.Basic) -> sp.Basic:
    """10 + (-x - 2)  ->  10 - x - 2 : remove brackets around a sum inside a sum."""
    if not e.args:
        return e
    args = [_flat(a) for a in e.args]
    if isinstance(e, sp.Add):
        out = []
        for a in args:
            out.extend(a.args if isinstance(a, sp.Add) else [a])
        return sp.Add(*out, evaluate=False)
    return _rebuild(e, args)


def _is_negative(c: sp.Basic) -> bool:
    try:
        return bool(sp.sympify(c).could_extract_minus_sign())
    except Exception:
        return False


# ---------- the rules ----------

def dist_first_only(eq, var):
    # 3(x + 2) -> 3x + 2  : multiplies only the first term in the bracket
    def fn(e):
        cb = _coeff_and_bracket(e)
        if cb and not _is_negative(cb[0]):
            c, terms = cb
            yield (sp.Add(sp.Mul(c, terms[0], evaluate=False), *terms[1:], evaluate=False),
                   _nice(sp.expand(e)))
    yield from _on_both_sides(eq, fn, "DIST_FIRST_ONLY")


def neg_dist(eq, var):
    # -(x + 2) -> -x + 2  /  -2(x - 3) -> -2x - 3 : the minus is not given to every term
    def fn(e):
        cb = _coeff_and_bracket(e)
        if cb and _is_negative(cb[0]):
            c, terms = cb
            right = _nice(sp.expand(e))
            yield sp.Add(sp.Mul(c, terms[0], evaluate=False), *terms[1:], evaluate=False), right
            # also: sign handled but number not multiplied: -2(x-3) -> -2x + 3
            yield sp.Add(sp.Mul(c, terms[0], evaluate=False),
                         *[sp.Mul(-1, t, evaluate=False) for t in terms[1:]], evaluate=False), right
    yield from _on_both_sides(eq, fn, "NEG_DIST")


def sign_on_transpose(eq, var):
    # 2x + 5 = 11 -> 2x = 11 + 5 : term moved across '=' without changing sign
    for side, other, left in ((eq.lhs, eq.rhs, True), (eq.rhs, eq.lhs, False)):
        terms = list(side.args) if isinstance(side, sp.Add) else [side]
        if len(terms) < 2 and other == 0:
            continue
        for t in terms:
            remaining = [u for u in terms if u is not t]
            new_side = sp.Add(*remaining, evaluate=False) if remaining else sp.Integer(0)
            new_other = sp.Add(other, t, evaluate=False)
            good_other = sp.Add(other, sp.Mul(-1, t), evaluate=False)   # -t, evaluated
            if left:
                res = sp.Eq(new_side, new_other, evaluate=False)
                fix = sp.Eq(new_side, good_other, evaluate=False)
            else:
                res = sp.Eq(new_other, new_side, evaluate=False)
                fix = sp.Eq(good_other, new_side, evaluate=False)
            yield Candidate("SIGN_ON_TRANSPOSE", res, fmt(t), fix)


def wrong_inverse(eq, var):
    # 3x = 12 -> x = 12 - 3, or x = 3/12, or x = 12 * 3 : wrong operation to undo multiplication
    for side, other in ((eq.lhs, eq.rhs), (eq.rhs, eq.lhs)):
        if isinstance(side, sp.Mul) and var in side.free_symbols and not other.free_symbols:
            coeff = sp.simplify(side / var)
            if coeff.free_symbols or coeff in (0, 1):
                continue
            fix = sp.Eq(var, sp.Mul(other, sp.Pow(coeff, -1, evaluate=False), evaluate=False), evaluate=False)
            for wrong in (other - coeff, coeff / other, other * coeff):
                yield Candidate("WRONG_INVERSE", sp.Eq(var, wrong, evaluate=False), fmt(side), fix)


def combine_unlike(eq, var):
    # 2x + 3 -> 5x : adds a number to an x-term
    def fn(e):
        if not isinstance(e, sp.Add):
            return
        nums = [a for a in e.args if not a.free_symbols]
        xs = [a for a in e.args if a.free_symbols == {var} and sp.degree(sp.simplify(a), var) == 1]
        for n in nums:
            for t in xs:
                c = sp.simplify(t / var)
                rest = [a for a in e.args if a is not n and a is not t]
                yield sp.Add(sp.Mul(c + n, var, evaluate=False), *rest, evaluate=False), None
    yield from _on_both_sides(eq, fn, "COMBINE_UNLIKE")


def square_of_sum(eq, var):
    # (x + 3)^2 -> x^2 + 9 : squares each term separately
    def fn(e):
        if isinstance(e, sp.Pow) and e.exp == 2 and isinstance(e.base, sp.Add):
            yield (sp.Add(*[sp.Pow(t, 2, evaluate=False) for t in e.base.args], evaluate=False),
                   _nice(sp.expand(e)))
    yield from _on_both_sides(eq, fn, "SQUARE_OF_SUM")


def root_sign_from_factor(eq, var):
    # (x - 2)(x - 3) = 0 -> x = -2, -3 : reads the number in the bracket as the root
    lhs, rhs = (eq.lhs, eq.rhs) if eq.rhs == 0 else (eq.rhs, eq.lhs)
    if rhs != 0 or not isinstance(lhs, sp.Mul):
        return
    roots, factors = [], []
    for f in lhs.args:
        if f.free_symbols:
            factors.append(f)
            r = sp.solve(sp.simplify(f), var)
            if len(r) != 1:
                return
            roots.append(r[0])
    if roots:
        fix = " or ".join(f"{fmt(f)} = 0" for f in factors)
        yield Candidate("ROOT_SIGN_FROM_FACTOR", sp.FiniteSet(*[-r for r in roots]), fmt(lhs), fix)


RULES: list[Rule] = [
    Rule("DIST_FIRST_ONLY", "Bracket only partly multiplied",
         "The number outside a bracket multiplies every term inside it.", dist_first_only),
    Rule("NEG_DIST", "Minus not given to every term",
         "A minus sign in front of a bracket changes the sign of every term inside.", neg_dist),
    Rule("SIGN_ON_TRANSPOSE", "Sign not changed when moving a term",
         "When a term moves to the other side of '=', its sign changes (+ becomes -).", sign_on_transpose),
    Rule("WRONG_INVERSE", "Wrong operation to undo",
         "To undo multiplying by a number, divide both sides by that number.", wrong_inverse),
    Rule("COMBINE_UNLIKE", "Added unlike terms",
         "Only like terms can be added: x-terms with x-terms, numbers with numbers.", combine_unlike),
    Rule("SQUARE_OF_SUM", "Squared each term separately",
         "(a + b)² = a² + 2ab + b², not a² + b².", square_of_sum),
    Rule("ROOT_SIGN_FROM_FACTOR", "Wrong sign of root from a factor",
         "If (x - a) = 0 then x = a: the root has the opposite sign to the number in the bracket.",
         root_sign_from_factor),
]

# Diagnosed from the verifier's result, not by rewriting.
EXTRA = {
    "LOST_ROOT": Rule("LOST_ROOT", "A solution was lost",
                      "x² = k has two solutions, +√k and -√k. Dividing by x can also lose x = 0.",
                      lambda eq, var: iter(())),
    "ARITHMETIC_SLIP": Rule("ARITHMETIC_SLIP", "Calculation slip",
                            "The method is right, but a number was calculated wrongly.",
                            lambda eq, var: iter(())),
}

BY_ID = {r.id: r for r in RULES} | EXTRA
