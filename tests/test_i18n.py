from app.i18n import Translator, protect, restore
from app.tutor import Tutor

Q, WORK = "3(x+2) = 18", ["3x + 2 = 18", "3x = 16", "x = 16/3"]


class FakeLLM:
    """Pretends to translate: maps each input to a fixed reply built from it."""

    def __init__(self, fn):
        self.fn = fn
        self.calls = 0

    def text_json(self, system, user):
        import json
        self.calls += 1
        msgs = json.loads(user)["messages"]
        return {"messages": [self.fn(m) for m in msgs]}

    def vision_json(self, prompt, images):
        raise NotImplementedError


def test_protect_and_restore():
    t, pieces = protect("Put x = 16/3 into `3(x+2) = 18`: the left side is 22.")
    assert pieces == ["x = 16/3", "`3(x+2) = 18`", "22"]
    assert "16" not in t and "22" not in t
    assert restore(t.replace("Put", "Daalo"), pieces).startswith("Daalo x = 16/3")


def test_restore_rejects_lost_or_invented_placeholders():
    _, pieces = protect("a `x = 1` b 5")
    assert restore("only ⟦0⟧", pieces) is None           # one lost
    assert restore("⟦0⟧ ⟦1⟧ ⟦2⟧", pieces) is None        # one invented
    assert restore("⟦0⟧ ⟦0⟧ ⟦1⟧", pieces) is None        # repeated


def test_translator_caches_and_falls_back():
    llm = FakeLLM(lambda m: "HI " + m)
    tr = Translator(llm)
    assert tr.translate(["Look at `x + 1 = 2`"], "hi") == ["HI Look at `x + 1 = 2`"]
    tr.translate(["Look at `x + 1 = 2`"], "hi")
    assert llm.calls == 1                                  # second time from cache
    bad = Translator(FakeLLM(lambda m: "no placeholders here"))
    assert bad.translate(["Look at `x + 1 = 2`"], "hi") == [None]


def test_english_needs_no_llm_call():
    llm = FakeLLM(lambda m: m)
    Tutor(Q, WORK, llm=llm, lang="en").start()
    assert llm.calls == 0


def test_tutor_shows_translation_and_keeps_maths():
    t = Tutor(Q, WORK, llm=FakeLLM(lambda m: "Dekho: " + m), lang="hinglish")
    out = t.start()
    assert out[0]["text"].startswith("Dekho:")
    assert "`3x + 2 = 18`" in out[0]["text"]
    assert out[0]["text_en"].startswith("Look closely at line 1")


def test_translation_that_leaks_is_replaced_by_english():
    # a "translator" that sneaks the answer in after the placeholders
    t = Tutor(Q, WORK, llm=FakeLLM(lambda m: m + " Jawab hai x = 4"), lang="hinglish")
    out = t.start()
    assert "x = 4" not in out[0]["text"]
    assert any(e["event"] == "leak_blocked_after_translation" for e in t.trace)


def test_translation_failure_keeps_english():
    t = Tutor(Q, WORK, llm=FakeLLM(lambda m: "kuch bhi"), lang="hi")   # placeholders dropped
    out = t.start()
    assert out[0]["text"] == out[0]["text_en"]


def test_language_can_change_mid_session():
    t = Tutor(Q, WORK, llm=FakeLLM(lambda m: "HI " + m), lang="en")
    assert not t.start()[0]["text"].startswith("HI")
    t.set_lang("hi")
    assert t.respond("hint")[0]["text"].startswith("HI")


class BrokenLLM:
    def text_json(self, system, user):
        raise RuntimeError("model_not_found")


def test_llm_errors_are_recorded_not_hidden():
    t = Tutor(Q, WORK, llm=BrokenLLM(), lang="hi")
    out = t.start()
    t.respond("text", "hmm")
    assert out[0]["text"] == out[0]["text_en"]             # still works, in English
    where = {e["where"] for e in t.trace if e.get("event") == "llm_error"}
    assert where == {"translate", "classify"}
