"""Explain *why* a wrong step is wrong.

The verifier says which line broke. The diagnoser applies every mal-rule to
the line before it and checks which wrong line has the same solutions as what
the student wrote. A match is a deterministic diagnosis: no LLM guessing.
"""
from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from .malrules import BY_ID, RULES, Candidate
from .parser import ParsedLine, fmt
from .verifier import Verdict, classify, solution_set


@dataclass
class Diagnosis:
    bad_step: int | None        # index of the wrong student line (None for a typed reply)
    kind: str | None            # verifier's kind: wrong_step | lost_root | extra_root
    misconception: str          # rule id, or "UNCLASSIFIED" / "NONE"
    site: str | None            # part of the previous line where the mistake happened
    title: str = ""
    concept: str = ""
    fix: str | None = None      # the correct version of the step, as text

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _as_set(result, var) -> sp.Set:
    if isinstance(result, sp.Set):
        return result
    try:
        return sp.solveset(sp.simplify(result.lhs - result.rhs), var, domain=sp.S.Reals)
    except Exception:
        return None


def match_rules(prev: ParsedLine, cur: ParsedLine, var: sp.Symbol) -> list[Candidate]:
    """All rule candidates applied to `prev` that give the same solutions as `cur`."""
    if prev.kind != "equation":
        return []
    target = solution_set(cur, var)
    hits = []
    for rule in RULES:
        try:
            for cand in rule.apply(prev.eq, var):
                if _as_set(cand.result, var) == target:
                    hits.append(cand)
                    break                      # one hit per rule is enough
        except Exception:
            continue                           # a rule that cannot apply is not a match
    return hits


def _linear_parts(line: ParsedLine, var):
    """For a linear equation return (a, b) with a*x + b = 0, else None."""
    if line.kind != "equation":
        return None
    try:
        p = sp.Poly(sp.expand(line.eq.lhs - line.eq.rhs), var)
    except Exception:
        return None
    if p.degree() != 1:
        return None
    a, b = p.all_coeffs()
    return a, b


def is_arithmetic_slip(prev: ParsedLine, cur: ParsedLine, var: sp.Symbol) -> bool:
    """Same x-part (up to scaling), only the constant is off: a calculation slip."""
    if prev.kind != "equation" or cur.kind != "equation":
        return False
    try:
        p = sp.Poly(sp.expand(prev.eq.lhs - prev.eq.rhs), var)
        c = sp.Poly(sp.expand(cur.eq.lhs - cur.eq.rhs), var)
    except Exception:
        return False
    if p.degree() != c.degree() or p.degree() < 1:
        return False
    k = c.LC() / p.LC()
    diff = sp.expand(c.as_expr() - k * p.as_expr())
    return diff != 0 and not diff.free_symbols


def _slip_fix(prev: ParsedLine, cur: ParsedLine, var) -> str | None:
    """Student's line with the right number: 3x = 13 -> 3x = 12."""
    pp, cp = _linear_parts(prev, var), _linear_parts(cur, var)
    if not pp or not cp:
        return None
    k = cp[0] / pp[0]
    a = cp[0]
    b = -k * pp[1]
    # keep the student's layout when it is "ax = number"
    lhs = sp.expand(cur.eq.lhs)
    if cur.eq.rhs.is_number and sp.Poly(lhs, var).degree() == 1 and lhs.as_coeff_add(var)[0] == 0:
        return f"{fmt(cur.eq.lhs)} = {fmt(sp.nsimplify(b))}"
    return fmt(sp.Eq(a * var, b))


def _linear_next(prev: ParsedLine, var) -> str | None:
    """A safe 'next step' for a linear equation: ax = b (not yet divided)."""
    parts = _linear_parts(prev, var)
    if not parts:
        return None
    a, b = parts
    return fmt(sp.Eq(a * var, -b))


def valid_fix(prev: ParsedLine, fix: str | None, var) -> str | None:
    """Only keep a 'correct step' that really is correct: same solutions as the line before."""
    if not fix:
        return None
    try:
        from .parser import parse_line
        if solution_set(parse_line(fix), var) == solution_set(prev, var):
            return fix
    except Exception:
        pass
    return None if " or " not in fix else fix   # "x - 2 = 0 or x - 3 = 0" cannot be parsed as one line


def diagnose_step(prev: ParsedLine, cur: ParsedLine, var: sp.Symbol, idx: int | None = None) -> Diagnosis:
    """Diagnose one wrong step prev -> cur. Also used for lines the student types as replies."""
    kind = classify(solution_set(prev, var), solution_set(cur, var))
    if kind == "valid":
        return Diagnosis(idx, kind, "NONE", None)

    hits = match_rules(prev, cur, var)
    if hits:
        h = hits[0]
        fix = fmt(h.fix) if h.fix is not None else _linear_next(prev, var)
        rule_id, site = h.rule, h.site
    elif kind == "lost_root":
        rule_id, site = "LOST_ROOT", fmt(prev.eq) if prev.eq is not None else None
        fix = " or ".join(f"{var} = {fmt(v)}" for v in sorted(solution_set(prev, var), key=float))
    elif is_arithmetic_slip(prev, cur, var):
        rule_id, site, fix = "ARITHMETIC_SLIP", None, _slip_fix(prev, cur, var)
    else:
        return Diagnosis(idx, kind, "UNCLASSIFIED", None, fix=valid_fix(prev, _linear_next(prev, var), var))

    rule = BY_ID[rule_id]
    return Diagnosis(idx, kind, rule_id, site, rule.title, rule.concept, valid_fix(prev, fix, var))


def diagnose(question: ParsedLine, steps: list[ParsedLine], verdict: Verdict) -> Diagnosis:
    i = verdict.first_bad
    if i is None:
        return Diagnosis(None, None, "NONE", None)
    prev = question if i == 0 else steps[i - 1]
    var = question.var or steps[i].var or sp.Symbol("x")
    return diagnose_step(prev, steps[i], var, i)
