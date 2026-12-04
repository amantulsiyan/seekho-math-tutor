"""The tutor: a state machine that decides what to say next.

Phases
  fix       the student repairs the first wrong step
  finish    from the repaired line to the final answer (every line is checked)
  transfer  one new problem with the same trap: did they really get it?
  done

Two paths come out of the same rules, not two scripts:
  quick student     fixes the line after one or two hints -> transfer check -> done
  confused student  two wrong tries at a level, or "I'm confused" -> step-by-step
                    mode: a small calculation they do themselves, the worked
                    example, an easier practice problem, then back to their own line

Every decision is written to `state["reason"]` so the UI can show *why*.
"""
from __future__ import annotations

import random
import re
import time

import sympy as sp

from . import hints
from .diagnoser import Diagnosis, diagnose, diagnose_step
from .i18n import LANGS, Translator
from .leakguard import leaks, leaks_fix_part
from .parser import ParsedLine, ParseError, parse_line, parse_steps
from .verifier import solution_set, verify

LADDER = ["L0", "L1", "L2", "L3", "L4", "L5"]
SCAFFOLD = ["MICRO", "L3", "PRACTICE", "L4", "L5"]
MAX_TRIES_PER_LEVEL = 2

_CONFUSED_WORDS = re.compile(
    r"\b(confus\w*|don'?t (get|understand|know)|no idea|lost|help|samajh\s*nahi|nahi\s*samjha)\b",
    re.IGNORECASE)
_QUESTION_WORDS = re.compile(r"\b(why|how|what|which|when|where|kya|kyun|kyon|kaise|kab|kahan)\b|\?", re.IGNORECASE)
_UNDERSTOOD_WORDS = re.compile(r"\b(got it|i see|oh|ok(ay)?|understood|samajh gaya|samajh gayi|haan|yes)\b",
                               re.IGNORECASE)


def _msg(text: str, level: str | None = None, highlight: int | None = None, kind: str = "tutor") -> dict:
    return {"role": kind, "text": text, "level": level,
            "level_name": hints.LEVEL_NAMES.get(level, ""), "highlight": highlight}


class Tutor:
    def __init__(self, question: str, steps: list[str], llm=None, seed: int = 7, lang: str = "en",
                 transfer: bool = True):
        self.q = parse_line(question)
        self.step_lines = parse_steps(steps)
        self.transfer = transfer        # one practice problem after solving; off when walking a page
        self.var = self.q.var or next((s.var for s in self.step_lines if s.var), sp.Symbol("x"))
        self.truth = solution_set(self.q, self.var)
        self.llm = llm
        self.lang = lang if lang in LANGS else "en"
        self.translator = Translator(llm)
        self.rng = random.Random(seed)
        self.student_values = set()       # numbers the student already wrote: never a "leak"
        for s in self.step_lines:
            if s.kind == "solutions":
                self.student_values |= set(s.values)

        self.anchor: ParsedLine = self.q  # last line known to be correct
        self.bad: ParsedLine | None = None
        self.bad_idx: int | None = None
        self.bad_typed: str | None = None  # a wrong line typed in the chat (not on the photo), as written
        self.diag: Diagnosis | None = None
        self.ladder: list[str] = []
        self.pos = 0
        self.expect: str | None = None     # what kind of reply we are waiting for
        self.pending: dict = {}            # data for micro / practice / transfer
        self.state = {
            "phase": "fix", "mode": "normal", "level": None, "hints_used": 0,
            "wrong_replies": 0, "tries_at_level": 0, "confused_clicks": 0,
            "misconception": None, "misconception_title": "", "reason": "",
        }
        self.trace: list[dict] = []
        self.used_problems: list[str] = [question]

    # ---------- public API ----------

    def start(self) -> list[dict]:
        verdict = verify(self.q, self.step_lines)
        if verdict.first_bad is None:
            if verdict.final_correct:
                self._set_phase("done", "Every step checked: all correct.")
                return self._log("start", [_msg("Every step is correct and your answer works. Well done!")])
            self.anchor = self.step_lines[-1] if self.step_lines else self.q
            self._set_phase("finish", "All steps so far are correct; the answer is not finished yet.")
            self.expect = "line"
            return self._log("start", [_msg(
                f"Every step so far is correct. Carry on from `{self.anchor.raw}` and write your next line.")])

        i = verdict.first_bad
        prev = self.q if i == 0 else self.step_lines[i - 1]
        diag = diagnose(self.q, self.step_lines, verdict)
        return self._log("start", self._open_mistake(prev, self.step_lines[i], i, diag))

    def respond(self, kind: str, content: str = "") -> list[dict]:
        """kind: 'line' (a maths line), 'text' (free text), 'hint', 'confused'."""
        if self.state["phase"] == "done":
            return self._log(kind, [_msg("This problem is finished. Upload a new one to keep practising!")], content)
        if kind == "hint":
            out = self._next_hint()
        elif kind == "confused":
            self.state["confused_clicks"] += 1
            out = self._go_scaffold("Student said they are confused, so I'm switching to step-by-step mode.")
        elif kind == "line":
            out = self._handle_line(content)
        else:
            out = self._handle_text(content)
        return self._log(kind, out, content)

    def set_lang(self, lang: str):
        if lang in LANGS:
            self.lang = lang

    def working(self) -> tuple[str, list[str]]:
        """The question and the student's lines for this problem, for the UI's working panel."""
        return self.q.raw, [s.raw for s in self.step_lines]

    def snapshot(self) -> dict:
        s = dict(self.state)
        s["lang"] = self.lang
        s["level_name"] = hints.LEVEL_NAMES.get(s["level"], "")
        s["expect"] = self.expect
        s["bad_line"] = self.bad_idx
        s["bad_text"] = self.bad_typed
        s["anchor"] = self.anchor.raw if self.anchor else None
        s["ladder"] = self.ladder
        s["ladder_pos"] = self.pos
        return s

    # ---------- mistakes and the ladder ----------

    def _open_mistake(self, prev, cur, idx, diag: Diagnosis) -> list[dict]:
        self.anchor, self.bad, self.bad_idx, self.diag = prev, cur, idx, diag
        # the first wrong line the student typed in the chat stays marked until it's fixed
        self.bad_typed = cur.raw if idx is None else None
        if cur.kind == "solutions":
            self.student_values |= set(cur.values)
        self.ladder = list(LADDER) if self.state["mode"] == "normal" else ["L0"] + list(SCAFFOLD)
        self.pos = 0
        self.state.update(misconception=diag.misconception, misconception_title=diag.title or "Unrecognised mistake",
                          tries_at_level=0)
        if self.state["phase"] != "finish":
            self._set_phase("fix", f"Found the first wrong step: {diag.title or 'not in my mistake library'}.")
        self.expect = "line"
        return [self._give("L0")]

    def _give(self, level: str) -> dict:
        prev, cur, d, v = self.anchor, self.bad, self.diag, self.var
        hl = self.bad_idx
        self.state["level"] = level
        self.state["tries_at_level"] = 0
        if level != "L0":
            self.state["hints_used"] += 1
        self.expect = "line"

        if level == "L0":
            text = hints.locate(self.bad_idx, cur)
        elif level == "L1":
            text = hints.contradiction(prev, cur, v, d)
        elif level == "L2":
            text = hints.concept_question(d, prev, cur, v)
        elif level == "L3":
            text = hints.analogue(d) + f" Now look at your own line `{cur.raw}` again."
        elif level == "L4":
            text = hints.blank(d, prev, cur, v)
        elif level == "L5":
            text = hints.corrected(d, self.truth) or (hints.blank(d, prev, cur, v) +
                                                      " (This is the last step, so you write the answer yourself!)")
        elif level == "MICRO":
            m = hints.micro(prev, cur, v)
            if not m:
                return self._give("L1")
            text, expected, follow = m
            self.expect, self.pending = "number", {"answer": expected, "follow": follow}
        elif level == "PRACTICE":
            p = self._new_problem(d.misconception)
            self.expect, self.pending = "practice", {"problem": p}
            text = (f"Let's try the same idea on an easier one first: `{p.raw}`. "
                    "Write just the first step.")
        else:
            text = hints.analogue(d)

        return _msg(self._guard(text, allow_fix=(level == "L5")), level, hl)

    def _guard(self, text: str, allow_fix: bool = False) -> str:
        reason = leaks(text, self.truth, str(self.var), self.diag.fix if self.diag else None,
                       allow_fix=allow_fix, allowed_values=tuple(self.student_values))
        if reason:
            self.trace.append({"t": time.time(), "event": "leak_blocked", "reason": reason, "text": text})
            return hints.analogue(self.diag) if self.diag else "Look at that line again carefully."
        return text

    def _carry_on(self) -> dict:
        """No open mistake (every line so far is right): point at the next step, don't hint."""
        self.expect = "line"
        if self.state["phase"] == "transfer":
            idea = self.diag.concept if self.diag and self.diag.concept else ""
            return _msg(f"Use the same idea as before. {idea} Solve `{self.pending['problem'].raw}` "
                        f"one step at a time, then type `{self.var} = ...`.".replace("  ", " "), "TRANSFER")
        last = self.anchor.raw if self.anchor else None
        where = f"Your last line `{last}` is correct" if last else "Everything so far is correct"
        text = (f"{where}, so there's nothing to fix yet. What could you do next to get "
                f"{self.var} on its own? Write that as your next line.")
        self.expect = "line"
        return _msg(self._guard(text))

    def _next_hint(self) -> list[dict]:
        if self.bad is None:                 # mistake already fixed: nothing to climb a ladder for
            return [self._carry_on()]
        if self.pos + 1 < len(self.ladder):
            self.pos += 1
            return [self._give(self.ladder[self.pos])]
        # end of ladder: keep the blank on screen, never the answer
        return [self._give("L4")]

    def _go_scaffold(self, reason: str) -> list[dict]:
        if self.bad is None and self.state["phase"] in ("finish", "transfer"):
            # the mistake is fixed and the lines so far are right: reassure, then nudge on
            self.state["reason"] = reason
            return [_msg("No problem, you're on the right track."), self._carry_on()]
        if self.state["phase"] not in ("fix", "finish") or not self.diag:
            self.state["reason"] = reason
            return [_msg("Let's slow down. Tell me which part feels unclear, or ask for a hint.")]
        if self.state["mode"] != "scaffold":
            shown = set(self.ladder[: self.pos + 1])
            self.ladder = self.ladder[: self.pos + 1] + [l for l in SCAFFOLD if l not in shown or l == "L4"]
            self.state["mode"] = "scaffold"
        self.state["reason"] = reason
        return [_msg("No problem, let's go step by step.", kind="tutor")] + self._next_hint()

    # ---------- replies ----------

    def _handle_line(self, text: str) -> list[dict]:
        if self.expect == "number" and "=" not in text:
            return self._handle_number(text)
        try:
            line = parse_line(text)
        except ParseError as exc:
            return [_msg(f"I couldn't read that as maths ({exc}). Try something like `3x + 6 = 18`.")]
        # a correct line for their own problem always counts, whatever we were waiting for
        if self.expect in ("number", "practice") and self.state["phase"] in ("fix", "finish") \
                and solution_set(line, self.var) == solution_set(self.anchor, self.var) \
                and line.raw.replace(" ", "") != self.anchor.raw.replace(" ", ""):
            self.expect, self.pending = "line", {}
            return self._step_correct(line)
        if self.expect == "number":
            return self._handle_number(text)
        if self.expect == "practice":
            return self._handle_practice(line)
        if self.state["phase"] == "transfer":
            return self._handle_transfer(line)
        return self._handle_step(line)

    def _handle_step(self, line: ParsedLine) -> list[dict]:
        before, after = solution_set(self.anchor, self.var), solution_set(line, self.var)
        if before == after:
            if line.raw.replace(" ", "") == self.anchor.raw.replace(" ", ""):
                return [_msg(f"That's the same as the line before. What is the next step after `{self.anchor.raw}`?")]
            return self._step_correct(line)

        self.state["wrong_replies"] += 1
        self.state["tries_at_level"] += 1
        if line.kind == "solutions":
            self.student_values |= set(line.values)
        d = diagnose_step(self.anchor, line, self.var)

        if self.state["phase"] == "finish" and (self.diag is None or d.misconception != self.diag.misconception):
            # a new mistake later in the working: start a fresh ladder for it
            return [_msg("Careful, a new mistake crept in.")] + self._open_mistake(self.anchor, line, None, d)

        same = self.diag is not None and d.misconception == self.diag.misconception
        self.bad = line
        # keep teaching the original idea unless a *different named* mistake shows up
        if not same and d.misconception not in ("UNCLASSIFIED", "ARITHMETIC_SLIP"):
            self.diag = d
            self.state.update(misconception=d.misconception, misconception_title=d.title)
        lead = "Not quite, the same thing happened again." if same else "Not quite, but that's a different slip."
        if self.state["mode"] == "normal" and self.state["tries_at_level"] >= MAX_TRIES_PER_LEVEL:
            return [_msg(lead)] + self._go_scaffold(
                f"{MAX_TRIES_PER_LEVEL} wrong tries at the same hint, so I'm switching to step-by-step mode.")
        self.state["reason"] = f"Wrong reply #{self.state['wrong_replies']}: moving one rung up the ladder."
        return [_msg(lead)] + self._next_hint()

    def _step_correct(self, line: ParsedLine) -> list[dict]:
        self.anchor = line
        self.bad_typed = None
        solved = line.kind == "solutions" and solution_set(line, self.var) == self.truth
        if self.state["phase"] == "fix":
            fast = self.state["hints_used"] <= 1 and self.state["wrong_replies"] == 0
            self.state["reason"] = ("Fixed it with at most one hint: fast track." if fast else
                                    f"Fixed it after {self.state['hints_used']} hints.")
        if solved:
            if self.transfer:
                return self._start_transfer()
            self._set_phase("done", self.state["reason"] or "Solved it.")
            return [_msg(f"Correct! `{line.raw}` solves it. Well done.")]
        self._set_phase("finish", self.state["reason"] or "Step correct.")
        self.bad, self.bad_idx = None, None
        return [_msg(f"Yes! `{line.raw}` is correct. Now carry on from here and write your next line.")]

    def _handle_number(self, text: str) -> list[dict]:
        m = re.search(r"-?\d+(?:\.\d+)?(?:/\d+)?", text)
        expected, follow = self.pending["answer"], self.pending["follow"]
        self.expect = "line"
        if m and sp.nsimplify(m.group()) == sp.nsimplify(expected):
            head = "Exactly!"
        else:
            head = f"Not quite: it comes to {hints._num(expected)}."
        return [_msg(f"{head} {follow}", "MICRO")] + self._next_hint()

    def _handle_practice(self, line: ParsedLine) -> list[dict]:
        p: ParsedLine = self.pending["problem"]
        self.expect = "line"
        if solution_set(line, self.var) == solution_set(p, self.var) and line.raw.replace(" ", "") != p.raw.replace(" ", ""):
            out = [_msg("Correct! You avoided the trap there. Now let's use the same idea on your own line.", "PRACTICE")]
        else:
            step = hints.first_step(p, self.diag.misconception, self.var)
            show = f" A correct first step here is `{step}`." if step else ""
            out = [_msg(f"Not yet. {self.diag.concept or 'Do the same thing to both sides, to every term.'}{show}",
                        "PRACTICE")]
        return out + self._next_hint()

    def _handle_text(self, text: str) -> list[dict]:
        # a maths line typed into the text box: treat it as a line
        if "=" in text:
            try:
                parse_line(text)
                return self._handle_line(text)
            except ParseError:
                pass
        label = self._classify(text)
        if label == "confused":
            self.state["confused_clicks"] += 1
            return self._go_scaffold("Student's message sounded confused, so I'm switching to step-by-step mode.")
        if label == "understood":
            return [_msg("Great, show me: write the corrected line.")]
        if label == "question":
            self.state["reason"] = "Student asked a question, so I answered it without moving up the hint ladder."
            return [_msg(self._answer_question(text))]
        # anything else: talk back, don't silently burn a hint
        target = f"`{self.anchor.raw}`" if self.anchor is not None else "your last correct line"
        return [_msg(f"Okay. When you're ready, write your next line after {target}, "
                     "or tap Hint if you'd like a nudge.")]

    def _classify(self, text: str) -> str:
        if self.llm is not None:
            try:
                r = self.llm.text_json(
                    "You label a school student's message to a maths tutor. Reply JSON "
                    '{"label": "understood" | "partial" | "confused" | "question"}. '
                    '"question" = the student asks something specific (why/how/what...). '
                    '"confused" = they say they are lost without a specific question. '
                    "Messages may be in Hindi or Hinglish.",
                    text)
                if r.get("label") in ("understood", "partial", "confused", "question"):
                    return r["label"]
            except Exception as exc:
                self.trace.append({"t": time.time(), "event": "llm_error", "where": "classify", "error": str(exc)})
        if _CONFUSED_WORDS.search(text):
            return "confused"
        if _QUESTION_WORDS.search(text):
            return "question"
        if _UNDERSTOOD_WORDS.search(text):
            return "understood"
        return "partial"

    def _answer_question(self, text: str) -> str:
        """Answer the student's own question about the current step, never giving away the answer."""
        prev, cur, d = self.anchor, self.bad, self.diag
        if self.llm is not None:
            ctx = (f"Problem: {self.q.raw}\nLast correct line: {prev.raw if prev else '-'}\n"
                   f"Student's wrong line: {cur.raw if cur else '-'}\n"
                   f"Likely mistake: {d.title if d and d.title else 'unknown'}\n"
                   f"Phase: {self.state['phase']}\nStudent asks: {text}")
            try:
                r = self.llm.text_json(
                    "You are a kind school maths tutor. Answer the student's question in 1-3 short sentences. "
                    "Explain the idea; NEVER state the final answer, the value of the variable, or the corrected "
                    "line. Put maths in backticks. End by inviting them to try their line again. "
                    'Reply JSON {"reply": "..."}.', ctx)
                reply = str(r.get("reply", "")).strip()
                if reply:
                    known = (self.q.raw, *(s.raw for s in self.step_lines))
                    reason = leaks_fix_part(reply, d.fix if d else None, known)
                    if reason:
                        self.trace.append({"t": time.time(), "event": "leak_blocked", "reason": reason, "text": reply})
                    else:
                        return self._guard(reply)
            except Exception as exc:
                self.trace.append({"t": time.time(), "event": "llm_error", "where": "answer", "error": str(exc)})
        # no LLM: answer with the concept for this mistake, without moving the ladder
        if d is not None and prev is not None and cur is not None:
            return self._guard("Good question. " + hints.concept_question(d, prev, cur, self.var))
        return "Good question. Look at what changed between your last two lines, and check it still balances."

    # ---------- transfer check ----------

    def _start_transfer(self) -> list[dict]:
        rule = self.diag.misconception if self.diag else "UNCLASSIFIED"
        p = self._new_problem(rule)
        self.pending = {"problem": p, "tries": 0}
        self._set_phase("transfer", self.state["reason"] + " Checking with a new problem that has the same trap.")
        self.expect = "line"
        return [_msg("Correct, you solved it yourself!"),
                _msg(f"One more to make sure the idea sticks. Solve `{p.raw}` and type your final answer "
                     f"(for example `{self.var} = ...`).", "TRANSFER")]

    def _handle_transfer(self, line: ParsedLine) -> list[dict]:
        p: ParsedLine = self.pending["problem"]
        truth = solution_set(p, self.var)
        self.pending["tries"] += 1
        if line.kind == "solutions" and solution_set(line, self.var) == truth:
            self._set_phase("done", "Solved the transfer problem: the misconception looks fixed.")
            return [_msg("Perfect. You spotted the same trap on a new problem. That's real understanding.")]
        if self.pending["tries"] >= 2:
            self._set_phase("done", "Transfer problem still wrong after 2 tries: flag this topic for more practice.")
            return [_msg(f"Not quite. {self.diag.concept if self.diag else ''} "
                         "Let's practise this idea again later with a fresh problem.")]
        v = hints.student_value(p, line, self.var)
        if v is not None:
            lhs, rhs = hints.evaluate_sides(p, self.var, v)
            return [_msg(f"Check it: with {self.var} = {hints._num(v)}, `{p.raw}` gives {hints._num(lhs)} = "
                         f"{hints._num(rhs)}. Something is off. {self.diag.concept if self.diag else ''}")]
        return [_msg("Write your answer as `x = ...` (use 'or' if there are two).")]

    def _new_problem(self, rule: str) -> ParsedLine:
        p = hints.practice_problem(rule, self.rng, avoid=tuple(self.used_problems),
                                   avoid_answers=frozenset(self.truth) if isinstance(self.truth, sp.FiniteSet) else frozenset())
        self.used_problems.append(p.raw)
        return p

    # ---------- bookkeeping ----------

    def _set_phase(self, phase: str, reason: str):
        self.state["phase"] = phase
        self.state["reason"] = reason
        if phase == "done":
            self.expect = None

    def _localise(self, messages: list[dict]) -> list[dict]:
        """Translate the tutor's messages; keep English for any that fail the checks."""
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
            reason = leaks(tr, self.truth, str(self.var), self.diag.fix if self.diag else None,
                           allow_fix=(m.get("level") == "L5"), allowed_values=tuple(self.student_values))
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
