"""Walk the tutor through several problems from one page, one after another.

The page's photo holds several separate questions. Each is its own problem, so this
builds one single-problem Tutor (or LLMTutor) per question and hands control to the next
once the current one is done. The per-problem state machine is untouched; this only
decides when to move on, with the practice/transfer detour switched off so the student
flows straight from one question to the next.
"""
from __future__ import annotations

from .llm_tutor import LLMTutor
from .parser import ParseError
from .tutor import Tutor


def _msg(text: str) -> dict:
    return {"role": "tutor", "text": text, "level": None, "level_name": "", "highlight": None}


def _make_tutor(question: str, steps: list[str], llm, lang: str):
    """A single-problem tutor: exact SymPy engine for equations, the model for the rest."""
    try:
        return Tutor(question, steps, llm=llm, lang=lang, transfer=False)
    except ParseError:
        if llm is None:
            raise
        return LLMTutor(question, steps, llm=llm, lang=lang)


class Walkthrough:
    def __init__(self, problems: list[tuple[str, list[str]]], llm=None, lang: str = "en"):
        if not problems:
            raise ValueError("a page needs at least one question")
        self.lang = lang
        self.tutors = [_make_tutor(q, steps, llm, lang) for q, steps in problems]
        self.idx = 0

    # ---------- public API (same shape as Tutor) ----------

    @property
    def tutor(self):
        return self.tutors[self.idx]

    @property
    def trace(self) -> list[dict]:
        return [row for t in self.tutors for row in t.trace]

    def start(self) -> list[dict]:
        out = []
        if len(self.tutors) > 1:
            out.append(_msg(f"This page has {len(self.tutors)} questions. Let's take them one at a "
                            "time, starting with question 1."))
        out += self.tutor.start()
        return self._advance_while_done(out)

    def respond(self, kind: str, content: str = "") -> list[dict]:
        out = self.tutor.respond(kind, content)
        return self._advance_while_done(out)

    def set_lang(self, lang: str):
        self.lang = lang
        for t in self.tutors:
            t.set_lang(lang)

    def working(self) -> tuple[str, list[str]]:
        return self.tutor.working()

    def snapshot(self) -> dict:
        s = self.tutor.snapshot()
        s["problem"] = self.idx + 1
        s["problems_total"] = len(self.tutors)
        return s

    # ---------- moving between problems ----------

    def _advance_while_done(self, out: list[dict]) -> list[dict]:
        # a question can finish right away (all correct), so keep moving on until one needs work
        while self.tutor.state["phase"] == "done" and self.idx + 1 < len(self.tutors):
            self.idx += 1
            question = self.tutor.working()[0]
            out = out + [_msg(f"On to question {self.idx + 1} of {len(self.tutors)}: "
                              f"`{question}`.")] + self.tutor.start()
        return out
