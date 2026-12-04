"""Tutor for problems that are not pure equations (word problems, text in the working).

The model reads the whole solution and finds the first wrong line, but code
still has the last word wherever it can check:

  * SymPy cross-check   every pair of neighbouring lines that both parse as
                        equations is verified. If the model blames a line SymPy
                        proves correct, or misses one SymPy proves wrong, the
                        model is asked again with that fact, and SymPy wins.
  * leak guard          every message is checked in code: it must not contain
                        the final answer or the corrected line.
  * judging replies     if the student's new line and the line before it are
                        both equations, SymPy decides if it is right, not the model.

Same public API as Tutor: start(), respond(kind, content), set_lang(), snapshot(), trace.
"""
from __future__ import annotations

import json
import re
import time

import sympy as sp

from .i18n import LANGS, Translator
from .leakguard import _squash
from .llm.base import LLMError
from .parser import ParsedLine, ParseError, parse_line
from .verifier import solution_set

MAX_HINTS = 4

ANALYSE = """You are an expert maths teacher checking a student's written solution.
Find the FIRST line of the student's working that contains a mistake: a wrong setup from the \
question, a wrong method, a conceptual error, an arithmetic slip, or a misread number.
Lines are numbered from 1. Judge only what is written; later lines that follow correctly from a \
wrong line are not new mistakes.

Reply JSON only:
{
  "first_wrong_line": <line number, or null if every line is correct>,
  "mistake": "short name of the mistake, e.g. 'Wrong unit conversion' (empty if none)",
  "explanation": "for the teacher only: what went wrong and why",
  "hints": ["4 hints for the student, each more specific than the last"],
  "corrected_line": "what that line should have been",
  "final_answer": "the correct final answer to the question, short",
  "is_complete": <true if the student's last line states a final answer>
}
Hint rules: talk to the student kindly and briefly. Hint 1 only points at the line. Later hints \
explain the idea. NEVER put the final answer or the corrected line in any hint."""

JUDGE = """You are a kind maths tutor helping a student fix one line of their solution.
You know the private corrected line and the final answer: never reveal either.
Decide what the student's message is:
  "attempt"  = a new version of the wrong line, a next step, or a final answer
  "question" = they ask something about the problem or the idea
  "other"    = anything else
For an attempt, decide if it is mathematically correct as the next step (it does not have to \
match the corrected line word for word) and whether it states the final answer.

Reply JSON only:
{"intent": "attempt" | "question" | "other", "correct": true | false,
 "is_final_answer": true | false,
 "reply": "1-3 short sentences to the student. Encourage, explain the idea, no answer."}"""

SIMPLER = """You are a kind maths tutor. The student is confused about one line of their solution.
Explain the idea behind the mistake in very simple steps (at most 4 short sentences), maybe with a \
tiny everyday example. Never reveal the final answer or the corrected line. End with a small \
question they can answer. Reply JSON {"reply": "..."}."""


def _msg(text: str, level: str | None = None, highlight: int | None = None) -> dict:
    return {"role": "tutor", "text": text, "level": level, "level_name": "", "highlight": highlight}


def _try_parse(text: str) -> ParsedLine | None:
    try:
        return parse_line(text)
    except ParseError:
        return None


def _same_solutions(a: ParsedLine, b: ParsedLine) -> bool | None:
    """True/False if SymPy can compare the two lines, None if it can't."""
    var = a.var or b.var
    if var is None or (b.var is not None and a.var is not None and a.var != b.var):
        return None
    try:
        return solution_set(a, var) == solution_set(b, var)
    except Exception:
        return None


class LLMTutor:
    engine = "llm"

    def __init__(self, question: str, steps: list[str], llm, lang: str = "en"):
        if llm is None:
            raise LLMError("Checking a word problem needs the AI model. Add your API key, "
                           "or type the working as equations.")
        self.question, self.lines = question.strip(), [s.strip() for s in steps]
        self.llm = llm
        self.lang = lang if lang in LANGS else "en"
        self.translator = Translator(llm)
        self.parsed = [_try_parse(l) for l in self.lines]
        self.q_parsed = _try_parse(self.question)
        self.analysis: dict = {}
        self.bad_idx: int | None = None
        self.anchor_text: str = self.question          # last line known to be correct
        self.anchor: ParsedLine | None = self.q_parsed
        self.accepted: list[str] = []
        self.hint_pos = 0
        self.state = {"phase": "fix", "mode": "normal", "level": None, "hints_used": 0,
                      "wrong_replies": 0, "tries_at_level": 0, "confused_clicks": 0,
                      "misconception": None, "misconception_title": "", "reason": ""}
        self.trace: list[dict] = []

    # ---------- public API ----------

    def start(self) -> list[dict]:
        sym_bad, sym_ok = self._sympy_check()
        a = self._analyse()
        idx = self._line_index(a)

        # SymPy has the last word on equation-to-equation steps
        if (idx is not None and idx in sym_ok) or (sym_bad is not None and (idx is None or sym_bad < idx)):
            target = sym_bad
            note = (f"An exact algebra check proved line {idx + 1} is correct. " if idx in sym_ok else "") + \
                   (f"The algebra check proved line {sym_bad + 1} is wrong: it changes the solutions of "
                    f"line {sym_bad}. Explain the mistake in line {sym_bad + 1}."
                    if sym_bad is not None else "Look at the other lines again.")
            self.trace.append({"t": time.time(), "event": "sympy_override", "llm_line": idx, "sympy_line": sym_bad})
            a = self._analyse(note) or a
            idx = self._line_index(a)
            if target is not None:
                idx = target
            elif idx in sym_ok:
                idx = None
        self.analysis = a

        if idx is None:
            if a.get("is_complete", True):
                self._set_phase("done", "Every line checked: no mistake found.")
                return self._log("start", [_msg("Every line of your working is correct, and you reached the "
                                                "answer. Well done.")])
            self._set_phase("finish", "No mistake so far, but the answer is not finished yet.")
            self.anchor_text = self.lines[-1]
            self.anchor = self.parsed[-1]
            return self._log("start", [_msg("Everything so far is correct. Carry on and write your next line.")])

        self.bad_idx = idx
        self.anchor_text = self.question if idx == 0 else self.lines[idx - 1]
        self.anchor = self.q_parsed if idx == 0 else self.parsed[idx - 1]
        title = str(a.get("mistake") or "Mistake found")
        self.state.update(misconception=title, misconception_title=title)
        self._set_phase("fix", f"First wrong line: {idx + 1} ({title}).")
        before = "Everything before it is right, but s" if idx > 0 else "S"
        text = (f"Look closely at line {idx + 1}: `{self.lines[idx]}`. "
                f"{before}omething in this line is not right. Can you spot it?")
        return self._log("start", [_msg(text, "L0", idx)])

    def respond(self, kind: str, content: str = "") -> list[dict]:
        if self.state["phase"] == "done":
            out = [_msg("This problem is finished. Start a new one to keep practising.")]
        elif kind == "hint":
            out = [self._next_hint()]
        elif kind == "confused":
            self.state["confused_clicks"] += 1
            self.state["mode"] = "scaffold"
            out = [_msg(self._simpler())]
        else:
            out = self._handle_reply(content)
        return self._log(kind, out, content)

    def set_lang(self, lang: str):
        if lang in LANGS:
            self.lang = lang

    def working(self) -> tuple[str, list[str]]:
        """The question and the student's lines for this problem, for the UI's working panel."""
        return self.question, list(self.lines)

    def snapshot(self) -> dict:
        s = dict(self.state)
        s.update(engine=self.engine, lang=self.lang, expect="line", bad_line=self.bad_idx, bad_text=None,
                 anchor=self.accepted[-1] if self.accepted else None, ladder=[], ladder_pos=self.hint_pos,
                 level_name="")
        return s

    # ---------- analysis ----------

    def _sympy_check(self) -> tuple[int | None, set[int]]:
        """(first line SymPy proves wrong, lines SymPy proves right)."""
        bad, ok = None, set()
        chain = [self.q_parsed] + self.parsed
        for i in range(1, len(chain)):
            a, b = chain[i - 1], chain[i]
            if a is None or b is None:
                continue
            same = _same_solutions(a, b)
            if same is True:
                ok.add(i - 1)
            elif same is False and bad is None:
                bad = i - 1
        return bad, ok

    def _analyse(self, note: str = "") -> dict:
        numbered = "\n".join(f"{i + 1}. {l}" for i, l in enumerate(self.lines))
        user = f"Question:\n{self.question}\n\nStudent's working:\n{numbered}"
        if note:
            user += f"\n\nImportant: {note}"
        for _ in range(2):
            try:
                r = self.llm.text_json(ANALYSE, user)
                if isinstance(r, dict) and "first_wrong_line" in r:
                    self.trace.append({"t": time.time(), "event": "analysis", "note": note, "result": r})
                    return r
            except Exception as exc:
                self.trace.append({"t": time.time(), "event": "llm_error", "where": "analyse", "error": str(exc)})
        return {}

    def _line_index(self, a: dict) -> int | None:
        n = a.get("first_wrong_line")
        try:
            n = int(n)
        except (TypeError, ValueError):
            return None
        return n - 1 if 1 <= n <= len(self.lines) else None

    # ---------- replies ----------

    def _next_hint(self) -> dict:
        hints = [h for h in (self.analysis.get("hints") or []) if isinstance(h, str) and h.strip()][:MAX_HINTS]
        if not hints:
            return _msg("Read the question again and check each number and operation in that line.")
        if self.hint_pos < len(hints):
            text = hints[self.hint_pos]
            self.hint_pos += 1
            self.state["hints_used"] += 1
            level = f"L{self.hint_pos}"
        else:
            text = hints[-1] + " This is the strongest hint I can give without giving the answer away."
            level = f"L{len(hints)}"
        self.state["level"] = level
        self.state["reason"] = f"Hint {min(self.hint_pos, len(hints))} of {len(hints)}."
        return _msg(self._guard(text), level, self.bad_idx)

    def _simpler(self) -> str:
        self.state["reason"] = "Student is confused, so I explained the idea in smaller steps."
        try:
            r = self.llm.text_json(SIMPLER, self._context())
            reply = str(r.get("reply", "")).strip()
            if reply:
                return self._guard(reply)
        except Exception as exc:
            self.trace.append({"t": time.time(), "event": "llm_error", "where": "simpler", "error": str(exc)})
        return self._next_hint()["text"]

    def _handle_reply(self, content: str) -> list[dict]:
        content = content.strip()
        if not content:
            return [_msg("Write your corrected line, or ask me a question.")]
        try:
            r = self.llm.text_json(JUDGE, self._context() + f"\nStudent's message: {content}")
        except Exception as exc:
            self.trace.append({"t": time.time(), "event": "llm_error", "where": "judge", "error": str(exc)})
            r = {}
        intent = r.get("intent") if r.get("intent") in ("attempt", "question", "other") else "attempt"
        reply = str(r.get("reply") or "").strip()
        correct, final = bool(r.get("correct")), bool(r.get("is_final_answer"))

        attempt = _try_parse(content)
        if attempt is not None:
            intent = "attempt"
            check = _same_solutions(self.anchor, attempt) if self.anchor is not None else None
            if check is not None:                       # SymPy decides, not the model
                if check != correct:
                    self.trace.append({"t": time.time(), "event": "sympy_override_reply",
                                       "llm_correct": correct, "sympy_correct": check})
                correct = check
                final = attempt.kind == "solutions"

        if intent == "question":
            self.state["reason"] = "Student asked a question, so I answered it without using a hint."
            return [_msg(self._guard(reply) if reply else "Good question. Look at that line again, step by step.")]
        if intent == "other":
            return [_msg("Okay. When you're ready, write your corrected line, or ask for a hint.")]

        if correct:
            self.accepted.append(content)
            self.anchor_text, self.anchor = content, attempt
            if final:
                self._set_phase("done", "Student fixed the mistake and reached the answer.")
                return [_msg("Correct. You found the mistake and solved it yourself.")]
            was_fix = self.state["phase"] == "fix"
            self._set_phase("finish", "Mistake fixed; finishing the solution." if was_fix else "Step correct.")
            self.bad_idx = None
            return [_msg("That's right. Carry on from here and write your next line.")]

        self.state["wrong_replies"] += 1
        self.state["reason"] = f"Wrong reply #{self.state['wrong_replies']}: giving the next hint."
        lead = self._guard(reply) if reply else "Not quite."
        return [_msg(lead), self._next_hint()]

    def _context(self) -> str:
        a = self.analysis
        wrong = self.lines[self.bad_idx] if self.bad_idx is not None else "-"
        return (f"Question: {self.question}\nStudent's working:\n" +
                "\n".join(f"{i + 1}. {l}" for i, l in enumerate(self.lines)) +
                f"\nLines the student has since corrected: {json.dumps(self.accepted)}"
                f"\nWrong line: {wrong}\nLast correct line: {self.anchor_text}"
                f"\nMistake: {a.get('mistake', '')}\nPrivate corrected line: {a.get('corrected_line', '')}"
                f"\nPrivate final answer: {a.get('final_answer', '')}")

    # ---------- safety ----------

    def leak_reason(self, text: str) -> str | None:
        """Code check: the message must not contain the final answer or the corrected line."""
        known = {_squash(x) for x in [self.question, *self.lines, *self.accepted]}
        body = _squash(text)
        for label, secret in (("final answer", self.analysis.get("final_answer")),
                              ("corrected line", self.analysis.get("corrected_line"))):
            s = _squash(str(secret or ""))
            if len(s) >= 3 and s not in known and s in body:
                return f"shows the {label}"
        # any number from the answer that the student hasn't written themselves ("She pays 50")
        known_nums = set(re.findall(r"\d+(?:\.\d+)?(?:/\d+)?", " ".join([self.question, *self.lines, *self.accepted])))
        for num in re.findall(r"\d+(?:\.\d+)?(?:/\d+)?", str(self.analysis.get("final_answer") or "")):
            if num in known_nums:
                continue
            if re.search(rf"(?<![\d./]){re.escape(num)}(?![\d./])", text):
                return f"states the answer value {num}"
        return None

    def _guard(self, text: str) -> str:
        reason = self.leak_reason(text)
        if reason:
            self.trace.append({"t": time.time(), "event": "leak_blocked", "reason": reason, "text": text})
            return "Look at that line again carefully and check each number and operation."
        return text

    # ---------- bookkeeping ----------

    def _set_phase(self, phase: str, reason: str):
        self.state["phase"], self.state["reason"] = phase, reason

    def _localise(self, messages: list[dict]) -> list[dict]:
        if self.lang == "en":
            return messages
        translated = self.translator.translate([m["text"] for m in messages], self.lang)
        if self.translator.last_error:
            self.trace.append({"t": time.time(), "event": "llm_error", "where": "translate",
                               "error": self.translator.last_error})
            self.translator.last_error = None
        for m, tr in zip(messages, translated):
            m["text_en"] = m["text"]
            if tr is None:
                continue
            reason = self.leak_reason(tr)
            if reason:
                self.trace.append({"t": time.time(), "event": "leak_blocked_after_translation",
                                   "reason": reason, "text": tr})
                continue
            m["text"] = tr
        return messages

    def _log(self, event: str, messages: list[dict], content: str = "") -> list[dict]:
        messages = self._localise(messages)
        self.trace.append({"t": time.time(), "event": event, "input": content, "lang": self.lang,
                           "messages": [m.get("text_en", m["text"]) for m in messages],
                           "shown": [m["text"] for m in messages], "state": self.snapshot()})
        return messages


def is_broken_maths(text: str) -> bool:
    """A line that is meant to be an equation but can't be read (vs. a line of words)."""
    if "=" not in text:
        return False
    try:
        parse_line(text)
        return False
    except ParseError as exc:
        return "found words" not in str(exc)
