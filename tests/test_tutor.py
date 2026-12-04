"""Persona tests: the two students from the brief, driven through the same tutor."""
import sympy as sp

from app import hints
from app.leakguard import leaks, stated_values
from app.tutor import Tutor

Q, WORK = "3(x+2) = 18", ["3x + 2 = 18", "3x = 16", "x = 16/3"]


def texts(msgs):
    return " ".join(m["text"] for m in msgs)


def assert_no_answer(t: Tutor, msgs):
    for m in msgs:
        assert sp.Integer(4) not in stated_values(m["text"], "x"), m["text"]


def test_quick_student():
    t = Tutor(Q, WORK)
    out = t.start()
    assert out[0]["level"] == "L0" and out[0]["highlight"] == 0
    assert t.state["misconception"] == "DIST_FIRST_ONLY"

    out = t.respond("hint")                       # one hint: the contradiction
    assert out[0]["level"] == "L1" and "16/3" in out[0]["text"]
    assert_no_answer(t, out)

    out = t.respond("line", "3x + 6 = 18")        # fixes it
    assert t.state["phase"] == "finish" and "fast track" in t.state["reason"]

    out = t.respond("line", "3x = 12")
    out = t.respond("line", "x = 4")              # solves it themselves
    assert t.state["phase"] == "transfer"
    problem = t.pending["problem"]
    ans = sorted(sp.solve(problem.eq.lhs - problem.eq.rhs, sp.Symbol("x")))[0]
    out = t.respond("line", f"x = {ans}")
    assert t.state["phase"] == "done" and t.state["hints_used"] == 1


def test_confused_student():
    t = Tutor(Q, WORK)
    seen = t.start()
    seen += t.respond("line", "3x + 2 = 18")      # same mistake again
    seen += t.respond("text", "I don't understand")   # -> scaffold
    assert t.state["mode"] == "scaffold"
    assert "step-by-step" in t.state["reason"]
    assert t.expect == "number"                   # MICRO: student calculates 3(16/3 + 2)
    seen += t.respond("line", "18")               # wrong number
    assert "22" in texts(seen[-2:])
    seen += t.respond("hint")                     # practice problem
    assert t.expect == "practice"
    p = t.pending["problem"]
    seen += t.respond("line", p.raw.split("(")[0] + "x + 1 = 99")  # wrong practice step
    seen += t.respond("line", "3x + 6 = 18")      # finally fixes own line
    assert t.state["phase"] == "finish"
    assert t.state["hints_used"] >= 3
    assert_no_answer(t, seen)


def test_confused_button_switches_mode():
    t = Tutor(Q, WORK)
    t.start()
    t.respond("confused")
    assert t.state["mode"] == "scaffold" and t.state["confused_clicks"] == 1


def test_new_mistake_later_gets_new_diagnosis():
    t = Tutor(Q, WORK)
    t.start()
    t.respond("line", "3x + 6 = 18")
    out = t.respond("line", "3x = 18 + 6")        # sign error in the next step
    assert t.state["misconception"] == "SIGN_ON_TRANSPOSE"
    assert out[-1]["level"] == "L0"


def test_ladder_never_shows_final_answer():
    t = Tutor("3x = 12", ["x = 12 - 3"])
    seen = t.start()
    for _ in range(8):
        seen += t.respond("hint")
    assert_no_answer(t, seen)
    assert "12/3" not in texts(seen)


def test_all_correct():
    t = Tutor(Q, ["3x + 6 = 18", "3x = 12", "x = 4"])
    t.start()
    assert t.state["phase"] == "done"


def test_unfinished_but_correct():
    t = Tutor(Q, ["3x + 6 = 18"])
    t.start()
    assert t.state["phase"] == "finish"


def test_lost_root_mentions_student_value_without_leak_flag():
    t = Tutor("x^2 = 9", ["x = 3"])
    seen = t.start() + t.respond("hint")
    assert "x = 3" in texts(seen)                 # the student's own value is fine to repeat
    assert "-3" not in texts(seen)


# ---------- leak guard ----------

def test_leakguard_catches_answer_forms():
    truth = sp.FiniteSet(4)
    assert leaks("So x = 4.", truth)
    assert leaks("x is 4", truth)
    assert leaks("तो x = ४ है", truth)             # Devanagari digit
    assert leaks("x = 12/3", truth)
    assert not leaks("Try x = 1 in both lines", truth)
    assert not leaks("4(y + 5) = 4y + 20", truth)


def test_leakguard_fix_only_at_l5():
    truth = sp.FiniteSet(4)
    assert leaks("Write 3x + 6 = 18 here", truth, fix="3x + 6 = 18")
    assert not leaks("Write 3x + 6 = 18 here", truth, fix="3x + 6 = 18", allow_fix=True)


def test_blank_marks_the_difference():
    assert hints._blank_from_fix("3x + 6 = 18", "3x + 2 = 18") == "3x + __ = 18"
    assert hints._blank_from_fix("2x = 11 - 5", "2x = 11 + 5") == "2x = 11 __ 5"


def test_l5_never_shows_a_wrong_step():
    t = Tutor(Q, WORK)
    t.start()
    t.respond("line", "3x + 5 = 18")          # a different slip
    seen = []
    for _ in range(6):
        seen += t.respond("hint")
    l5 = [m["text"] for m in seen if m["level"] == "L5"]
    assert l5 and "3x + 6 = 18" in l5[0]
    assert t.state["misconception"] == "DIST_FIRST_ONLY"


def test_practice_and_transfer_are_fresh():
    t = Tutor(Q, WORK)
    t.start()
    t.respond("confused")
    t.respond("line", "22")
    t.respond("hint")
    practice = t.pending["problem"].raw
    t.respond("line", "3x + 6 = 18")          # skip practice reply path: fix own line
    t.respond("line", "x = 4")
    transfer = t.pending["problem"]
    assert transfer.raw != practice
    x = sp.Symbol("x")
    assert 4 not in sp.solve(transfer.eq.lhs - transfer.eq.rhs, x)


import pytest  # noqa: E402

ALL_RULES = [
    ("3(x+2) = 18", ["3x + 2 = 18"]),
    ("10 - (x+2) = 5", ["10 - x + 2 = 5"]),
    ("2x + 5 = 11", ["2x = 11 + 5"]),
    ("3x = 12", ["x = 12 - 3"]),
    ("2x + 3 = 15", ["5x = 15"]),
    ("(x+3)^2 = 25", ["x^2 + 9 = 25"]),
    ("x^2 - 5x + 6 = 0", ["(x-2)(x-3) = 0", "x = -2 or x = -3"]),
    ("x^2 = 9", ["x = 3"]),
    ("5x - 3 = 2x + 9", ["5x - 2x = 9 + 3", "3x = 13"]),
    ("2x + 4 = 10", ["x^2 = 7"]),
]


@pytest.mark.parametrize("question,work", ALL_RULES)
@pytest.mark.parametrize("path", ["hints", "confused"])
def test_every_rule_full_ladder_no_leak(question, work, path):
    t = Tutor(question, work)
    seen = t.start()
    if path == "confused":
        seen += t.respond("confused")
    for _ in range(8):
        seen += t.respond("line", "1") if t.expect == "number" else t.respond("hint")
    truth = set(t.truth)
    for m in seen:
        vals = set(stated_values(m["text"], "x")) - t.student_values
        assert not (vals & truth), (m["level"], m["text"])


def test_question_gets_an_answer_not_a_hint():
    t = Tutor(Q, WORK)
    t.start()
    pos = t.pos
    out = t.respond("text", "why can't I just add 2?")
    assert t.pos == pos and t.state["mode"] == "normal"   # ladder not moved, not scaffold
    assert out and "Good question" in out[0]["text"]
    assert_no_answer(t, out)


def test_chit_chat_does_not_burn_a_hint():
    t = Tutor(Q, WORK)
    t.start()
    hints_before = t.state["hints_used"]
    out = t.respond("text", "hmm")
    assert t.state["hints_used"] == hints_before
    assert "Hint" in out[0]["text"]


class _LeakyLLM:
    def text_json(self, system, user):
        if "label" in system:
            return {"label": "question"}
        return {"reply": "The 3 must multiply both terms, giving `3x + 6`. Try again."}


def test_question_answer_cannot_show_part_of_the_fix():
    t = Tutor(Q, WORK, llm=_LeakyLLM())
    t.translator.llm = None                       # keep English, no translation call
    t.start()
    out = t.respond("text", "why is my line wrong?")
    assert "3x + 6" not in out[0]["text"] and "3x+6" not in out[0]["text"].replace(" ", "")
    assert any(e["event"] == "leak_blocked" and "part of the corrected" in e["reason"] for e in t.trace)


def test_fix_part_allows_what_student_already_wrote():
    from app.leakguard import leaks_fix_part
    assert leaks_fix_part("Look at `3x + 2` again", "3x + 6 = 18", ("3(x+2) = 18", "3x + 2 = 18")) is None
    assert leaks_fix_part("Compare with 18", "3x + 6 = 18", ()) is None
    assert leaks_fix_part("it is 3x+6", "3x + 6 = 18", ()) is not None


def test_confused_or_hint_after_fixing_the_line():
    """Regression: 'I'm confused' / 'Hint' right after a correct fix used to crash (500)."""
    t = Tutor("Solve 5x - 3 = 2x + 9", ["5x - 2x = 9 - 3", "3x = 6", "x = 2"])
    t.start()
    out = t.respond("line", "5x - 2x = 9 + 3")
    assert t.state["phase"] == "finish" and "correct" in texts(out)
    for kind in ("confused", "hint", "confused"):
        msgs = t.respond(kind)
        assert "5x - 2x = 9 + 3" in texts(msgs) and "nothing to fix" in texts(msgs)
        assert_no_answer(t, msgs)
    assert t.state["phase"] == "finish"
    t.respond("line", "3x = 12"); t.respond("line", "x = 4")
    assert t.state["phase"] == "transfer"                     # solved: now a transfer problem
    problem = t.pending["problem"].raw
    for kind in ("hint", "confused"):                          # help during it talks about that problem
        msgs = t.respond(kind)
        assert problem in texts(msgs) and "x = 4" not in texts(msgs)
    assert t.state["phase"] == "transfer"


def test_hint_when_every_line_is_right_but_unfinished():
    t = Tutor("Solve 2x + 4 = 10", ["2x = 6"])
    t.start()
    for kind in ("hint", "confused"):
        msgs = t.respond(kind)
        assert "2x = 6" in texts(msgs)
        assert_no_answer(t, msgs)


def test_marks_the_first_wrong_line_for_the_red_circle():
    """The UI circles the first wrong line: on the photo (bad_line), or in the chat (bad_text) when the
    mistake is in a line the student typed after fixing the first one."""
    t = Tutor("Solve 5x - 3 = 2x + 9", ["5x - 2x = 9 - 3", "3x = 6", "x = 2"])
    t.start()
    s = t.snapshot()
    assert s["bad_line"] == 0 and s["bad_text"] is None       # on the photo: line 1
    t.respond("line", "5x - 2x = 9 + 3")                      # fixed it
    assert t.snapshot()["bad_line"] is None and t.snapshot()["bad_text"] is None
    t.respond("line", "3x = 10")                              # a new mistake, typed in the chat
    assert t.snapshot()["bad_text"] == "3x = 10"
    t.respond("line", "3x = 11")                              # another wrong try: keep the first one circled
    assert t.snapshot()["bad_text"] == "3x = 10"
    t.respond("line", "3x = 12")                              # fixed: nothing circled
    assert t.snapshot()["bad_text"] is None and t.state["phase"] == "finish"
