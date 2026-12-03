"""The LLM tutor (word problems): model finds the line, code cross-checks and guards."""
from app.llm_tutor import LLMTutor, is_broken_maths

Q = "A pen costs 12 rupees. Riya buys 3 pens and a notebook for 14 rupees. How much does she pay?"
WORK = ["Cost of pens = 3 x 12 = 36", "Total = 36 - 14 = 22", "She pays 22 rupees"]


class ScriptLLM:
    """Answers the analysis prompt with `analysis`, the judge prompt with `judge`."""

    def __init__(self, analysis, judge=None, analyses=None):
        self.analyses = list(analyses or [])
        self.analysis, self.judge = analysis, judge or {}
        self.calls = []

    def text_json(self, system, user):
        self.calls.append(user)
        if "FIRST line" in system:
            return self.analyses.pop(0) if self.analyses else self.analysis
        if "intent" in system:
            return self.judge
        return {"reply": "Think about what 'and' means here."}


ANALYSIS = {"first_wrong_line": 2, "mistake": "Subtracted instead of added",
            "hints": ["Look at line 2.", "Does buying more make the total bigger or smaller?",
                      "She pays 50 in total.", "Which operation combines two costs?"],
            "corrected_line": "Total = 36 + 14 = 50", "final_answer": "50 rupees", "is_complete": True}


def test_finds_the_wrong_line():
    t = LLMTutor(Q, WORK, ScriptLLM(ANALYSIS))
    out = t.start()
    assert t.bad_idx == 1 and out[0]["highlight"] == 1
    assert "line 2" in out[0]["text"] and t.state["phase"] == "fix"


def test_hint_that_states_the_answer_is_blocked():
    t = LLMTutor(Q, WORK, ScriptLLM(ANALYSIS))
    t.start()
    seen = [t.respond("hint")[0]["text"] for _ in range(3)]
    assert not any("50" in s for s in seen)
    assert any(e["event"] == "leak_blocked" for e in t.trace)


def test_correct_reply_finishes():
    t = LLMTutor(Q, WORK, ScriptLLM(ANALYSIS, judge={"intent": "attempt", "correct": True,
                                                    "is_final_answer": True, "reply": "Yes"}))
    t.start()
    t.respond("text", "Total = 36 + 14 = 50")
    assert t.state["phase"] == "done"


def test_question_does_not_use_a_hint():
    t = LLMTutor(Q, WORK, ScriptLLM(ANALYSIS, judge={"intent": "question", "reply": "Adding combines costs."}))
    t.start()
    out = t.respond("text", "why is it wrong?")
    assert t.state["hints_used"] == 0 and "combines" in out[0]["text"]


def test_sympy_overrides_a_wrong_blame():
    # text in the working sends it to the LLM tutor; the model blames line 2, but SymPy
    # proves line 1 is already wrong (2x + 4 = 18 -> 2x = 22 changes the solution)
    q = "2x + 4 = 18"
    work = ["2x = 22", "so the answer is x = 11"]
    blame_line_2 = {**ANALYSIS, "first_wrong_line": 2, "final_answer": "x = 7", "corrected_line": "2x = 14"}
    llm = ScriptLLM(blame_line_2)
    t = LLMTutor(q, work, llm)
    t.start()
    assert t.bad_idx == 0
    assert any(e["event"] == "sympy_override" for e in t.trace)
    assert "algebra check" in llm.calls[-1]                  # the model was told the fact


def test_sympy_judges_equation_replies():
    q = "Twice a number plus 4 is 18. Find the number."
    work = ["2x + 4 = 18", "2x = 22", "x = 11"]
    a = {**ANALYSIS, "first_wrong_line": 2, "final_answer": "x = 7", "corrected_line": "2x = 14"}
    # the model wrongly says "incorrect"; SymPy proves 2x = 14 follows from 2x + 4 = 18
    t = LLMTutor(q, work, ScriptLLM(a, judge={"intent": "attempt", "correct": False, "reply": "No"}))
    t.start()
    t.respond("line", "2x = 14")
    assert t.state["phase"] == "finish"
    assert any(e["event"] == "sympy_override_reply" for e in t.trace)


def test_broken_maths_vs_words():
    assert is_broken_maths("3x + = ")
    assert not is_broken_maths("Total = 36 + 14")
    assert not is_broken_maths("She pays 22 rupees")
