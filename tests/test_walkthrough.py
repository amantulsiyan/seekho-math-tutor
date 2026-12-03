from app.walkthrough import Walkthrough


def test_auto_advances_past_a_finished_question():
    # Q1 is already correct and complete -> it finishes at once and we move on to Q2's mistake.
    wt = Walkthrough([
        ("2x = 10", ["x = 5"]),              # correct and complete
        ("3(x+2) = 18", ["3x + 2 = 18"]),    # bracket mistake on line 1
    ], llm=None, lang="en")
    msgs = wt.start()
    s = wt.snapshot()
    assert s["problems_total"] == 2
    assert s["problem"] == 2                 # skipped the finished Q1
    assert s["bad_line"] == 0
    assert any("question 2" in m["text"].lower() for m in msgs)
    assert wt.working()[0] == "3(x+2) = 18"


def test_finishing_a_question_moves_to_the_next():
    wt = Walkthrough([
        ("3(x+2) = 18", ["3x + 2 = 18"]),    # starts wrong: needs fixing first
        ("2x = 8", ["x = 4"]),
    ], llm=None, lang="en")
    wt.start()
    assert wt.snapshot()["problem"] == 1
    wt.respond("line", "3x + 6 = 18")        # correct rewrite of the bracket step
    wt.respond("line", "x = 4")              # solves Q1 -> should advance to Q2
    assert wt.snapshot()["problem"] == 2
