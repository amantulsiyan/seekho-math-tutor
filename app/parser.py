"""Turn a student's written line (plain text from the extractor) into SymPy.

Everything is parsed with evaluate=False so that a student's unexpanded
`3(x+2)` stays unexpanded. If SymPy auto-simplified on parse, the very
mistakes we are hunting (e.g. bad distribution) would be hidden.

A parsed line is one of:
  - an equation:        3(x+2) = 18
  - a solution set:     x = 2 or x = 3  /  x = ±3  /  x = 2, 3
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)

# Characters students (and OCR) produce that SymPy does not understand.
_REPLACEMENTS = {
    "×": "*", "·": "*", "÷": "/", "−": "-", "–": "-", "—": "-",
    "²": "^2", "³": "^3", "√": "sqrt", "π": "pi",
    "≤": "<=", "≥": ">=", "≠": "!=", " ": " ",
}


class ParseError(ValueError):
    """Raised when a line cannot be turned into maths. The UI asks the student to fix it."""


@dataclass
class ParsedLine:
    raw: str
    kind: str                      # "equation" | "solutions"
    var: sp.Symbol | None = None
    eq: sp.Eq | None = None        # for kind == "equation"
    values: list[sp.Expr] = field(default_factory=list)  # for kind == "solutions"


# "Q1. Solve:", "Find x:", "Solve for x," ... in front of the equation
_LEAD_WORDS = re.compile(
    r"^\s*(q(uestion)?\s*\d*\s*[.:)]?\s*)?(find\s+[a-z](?![a-z])|(solve|find|simplify)(\s+for\s+[a-z])?)?\s*[:,.-]?\s*",
    re.IGNORECASE)


def normalise(text: str) -> str:
    s = _LEAD_WORDS.sub("", text.strip(), count=1)
    for a, b in _REPLACEMENTS.items():
        s = s.replace(a, b)
    s = re.sub(r"sqrt\s*(\d+(\.\d+)?)", r"sqrt(\1)", s)  # √9 -> sqrt(9)
    s = s.rstrip(".;")
    return s


def _expr(text: str) -> sp.Expr:
    text = text.strip()
    if not text:
        raise ParseError("empty side of an equation")
    try:
        return parse_expr(text, transformations=TRANSFORMS, evaluate=False)
    except Exception as exc:  # SymPy raises many different types here
        raise ParseError(f"could not read '{text}'") from exc


def _num(v: sp.Expr) -> sp.Expr:
    """Answers are compared as values, so evaluate them (1/2 -> Rational(1, 2))."""
    return sp.nsimplify(sp.simplify(v))


def _pick_var(exprs: list[sp.Expr]) -> sp.Symbol | None:
    syms = set().union(*(e.free_symbols for e in exprs))
    if not syms:
        return None
    if any(len(str(v)) > 1 for v in syms):
        raise ParseError("found words in the maths: " + ", ".join(sorted(map(str, syms))))
    if len(syms) > 1:
        x = sp.Symbol("x")
        if x in syms:
            return x
        raise ParseError("more than one unknown in a line: " + ", ".join(sorted(map(str, syms))))
    return next(iter(syms))


_ALLOWED_WORDS = {"sqrt", "pi", "or", "and"}

_SOL_SPLIT = re.compile(r"\s*(?:\bor\b|,|;|\band\b)\s*", re.IGNORECASE)


def parse_line(text: str) -> ParsedLine:
    s = normalise(text)
    words = [w for w in re.findall(r"[A-Za-z]{2,}", s) if w.lower() not in _ALLOWED_WORDS]
    if words:
        raise ParseError("found words in the maths: " + ", ".join(words))
    if s.count("=") != 1:
        raise ParseError("each line should have exactly one '=' sign")

    lhs_txt, rhs_txt = s.split("=")

    # "x = 2 or x = 3" has more '=' in the parts; handle "x = 2 or 3" / "x = ±3" here.
    # A solution line: left side is a bare variable and right side is number(s).
    if "±" in rhs_txt or "+-" in rhs_txt or _SOL_SPLIT.search(rhs_txt):
        return _parse_solutions(lhs_txt, rhs_txt, text)

    lhs, rhs = _expr(lhs_txt), _expr(rhs_txt)
    var = _pick_var([lhs, rhs])
    if isinstance(lhs, sp.Symbol) and not rhs.free_symbols:
        return ParsedLine(text, "solutions", lhs, values=[_num(rhs)])
    return ParsedLine(text, "equation", var, eq=sp.Eq(lhs, rhs, evaluate=False))


def _parse_solutions(lhs_txt: str, rhs_txt: str, raw: str) -> ParsedLine:
    lhs = _expr(lhs_txt)
    if not isinstance(lhs, sp.Symbol):
        raise ParseError("a list of answers must look like 'x = 2 or 3'")
    values: list[sp.Expr] = []
    for part in _SOL_SPLIT.split(rhs_txt):
        part = part.strip()
        if not part:
            continue
        part = re.sub(rf"^{lhs.name}\s*", "", part)  # "x = 2 or x 3" leftovers
        part = part.lstrip("=").strip()
        m = re.match(r"^(±|\+-)\s*(.+)$", part)
        if m:
            v = _expr(m.group(2))
            values += [v, -v]
        else:
            values.append(_expr(part))
    if any(v.free_symbols for v in values):
        raise ParseError("answers should be numbers")
    return ParsedLine(raw, "solutions", lhs, values=[_num(v) for v in values])


def is_readable_math(text: str) -> bool:
    """Can this line be read as maths at all — an equation, an inequality, or an expression?

    The deterministic engine only handles '=' equations, but a line need not be one to be
    valid: `3x <= 12`, `x > 0`, a bare expression or a word-problem sentence are all fine and
    go to the model. This just tells those apart from genuine garbage (`3x + =`), which we
    still ask the student to fix rather than hand to the model.
    """
    s = normalise(text)
    if not s:
        return False
    expr = re.sub(r"(?<![<>=!])=(?!=)", "==", s)   # a lone '=' -> '==' so SymPy reads a relation
    try:
        parse_expr(expr, transformations=TRANSFORMS, evaluate=False)
        return True
    except Exception:
        return False


def parse_steps(lines: list[str]) -> list[ParsedLine]:
    """Parse all lines. Joins 'x = 2 or x = 3' style that contains two '=' first."""
    return [parse_line(_join_double_eq(l)) for l in lines]


def _join_double_eq(text: str) -> str:
    # "x = 2 or x = 3" -> "x = 2 or 3"
    m = re.match(r"^\s*([a-zA-Z])\s*=\s*(.+?)\s*(\bor\b|,)\s*\1\s*=\s*(.+)$", text)
    if m:
        return f"{m.group(1)} = {m.group(2)} or {m.group(4)}"
    return text


def fmt(e) -> str:
    """Show an (unevaluated) SymPy object the way a student would write it.

    3*(x + 2) - 1*5  ->  3(x + 2) - 5      x**2  ->  x^2      (x - 1*2)*(x - 1*3)  ->  (x - 2)(x - 3)
    """
    if isinstance(e, str):
        return e
    if isinstance(e, sp.Equality):
        return f"{fmt(e.lhs)} = {fmt(e.rhs)}"
    if isinstance(e, sp.FiniteSet):
        return " or ".join(fmt(v) for v in sorted(e, key=lambda v: float(v)))
    s = sp.sstr(e, order="none")
    s = s.replace("**", "^")
    s = re.sub(r"(-\s*)1\*", r"\1", s)              # - 1*5 -> - 5
    s = re.sub(r"^1\*", "", s)
    s = re.sub(r"(\d)\*(?=[a-zA-Z(])", r"\1", s)     # 3*x -> 3x, 3*(..) -> 3(..)
    s = re.sub(r"\)\*(?=[a-zA-Z(])", ")", s)         # (..)*(..) -> (..)(..)
    s = s.replace("*", "×")
    s = s.replace("+ -", "- ")
    return s
