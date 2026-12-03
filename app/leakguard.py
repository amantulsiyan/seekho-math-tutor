"""Check every tutor message before it is shown: it must not give away the answer.

The templates in hints.py are written to be safe, but anything an LLM touches
(phrasing, translation) is checked here again, in code.

A message leaks if it contains:
  - the final answer, written as "x = 4", "x is 4", "x = 12/3", or in Hindi/Kannada digits
  - the corrected step, before the ladder reaches L5
"""
from __future__ import annotations

import re

import sympy as sp

from .parser import ParseError, normalise, parse_line

# Devanagari (०-९) and Kannada (೦-೯) digits -> 0-9
_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")}
_DIGITS.update({ord(c): str(i) for i, c in enumerate("೦೧೨೩೪೫೬೭೮೯")})

_ANSWER_LIKE = re.compile(
    r"\b([a-z])\s*(?:=|is|equals|बराबर)\s*(±?\s*-?\s*[\d./()+\-×÷*\s]+?)(?=$|[^\d./()+\-×÷*\s]|\s(?:or|and)\b)",
    re.IGNORECASE)


def to_ascii_digits(text: str) -> str:
    return text.translate(_DIGITS)


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", normalise(to_ascii_digits(s))).lower()


def stated_values(text: str, var: str) -> list[sp.Expr]:
    """Numbers the message says the unknown is equal to."""
    out = []
    for m in _ANSWER_LIKE.finditer(to_ascii_digits(text)):
        if m.group(1).lower() != var.lower():
            continue
        raw = m.group(2).strip().rstrip(".,")
        if not raw:
            continue
        vals = [raw.lstrip("±").strip()]
        try:
            for r in vals:
                v = sp.nsimplify(parse_line(f"{var} = {r}").values[0])
                out += [v, -v] if raw.startswith("±") else [v]
        except (ParseError, Exception):
            continue
    return out


def leaks(text: str, truth: sp.Set, var: str = "x", fix: str | None = None,
          allow_fix: bool = False, allowed_values: tuple = ()) -> str | None:
    """Return a reason string if `text` gives away the answer, else None."""
    answers = set(truth) if isinstance(truth, sp.FiniteSet) else set()
    allowed = {sp.nsimplify(v) for v in allowed_values}
    for v in stated_values(text, var):
        if v in answers and v not in allowed:
            return f"states the answer {var} = {v}"
    if fix and not allow_fix and _squash(fix) in _squash(text):
        return "shows the corrected step too early"
    return None


def leaks_fix_part(text: str, fix: str | None, known: tuple[str, ...] = ()) -> str | None:
    """Stricter check for free-form (LLM) replies: either side of the corrected step
    counts as a leak, unless the student already has it (question or their own lines)."""
    if not fix or "=" not in fix:
        return None
    seen = {_squash(k) for k in known}
    seen |= {_squash(side) for k in known if "=" in k for side in k.split("=")}
    body = _squash(text)
    for side in fix.split("="):
        s = _squash(side)
        # skip trivial sides (a bare number like "18") and things the student already wrote
        if not re.search(r"[a-z]", s) or len(s) < 3 or s in seen:
            continue
        if s in body:
            return f"shows part of the corrected step ({side.strip()})"
    return None
