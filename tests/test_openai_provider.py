"""What the OpenAI provider actually sends (the API itself is faked).

OpenAI's JSON mode refuses a request unless the word "json" is in the *input
messages*; the `instructions` field does not count. Missing it made every Hindi /
Hinglish translation fail, so the tutor silently replied in English.
"""
from types import SimpleNamespace

from app.llm.openai_provider import OpenAIProvider


def provider():
    calls = []

    class Responses:
        def create(self, **kw):
            calls.append(kw)
            return SimpleNamespace(output_text='{"ok": true}')

    p = object.__new__(OpenAIProvider)          # skip __init__: no key or network needed
    p.client = SimpleNamespace(responses=Responses())
    p.vision_model, p.text_model = "vision-model", "text-model"
    return p, calls


def input_text(call) -> str:
    out = []
    for m in call["input"]:
        c = m["content"]
        out.append(c if isinstance(c, str) else " ".join(x.get("text", "") for x in c))
    return " ".join(out)


def test_json_word_is_in_the_input_even_if_only_the_system_prompt_says_json():
    p, calls = provider()
    # the translator's shape: JSON is mentioned in the system prompt, the input is a bare payload
    assert p.text_json("Translate. Return JSON.", '{"messages": ["Look at line 2."]}') == {"ok": True}
    assert "json" in input_text(calls[0]).lower()
    assert calls[0]["instructions"] == "Translate. Return JSON."
    assert calls[0]["text"] == {"format": {"type": "json_object"}}


def test_no_extra_message_when_input_already_says_json():
    p, calls = provider()
    p.text_json("system", "Answer as JSON: is 2 = 2?")
    assert len(calls[0]["input"]) == 1


def test_vision_prompt_without_json_word_gets_the_reminder():
    p, calls = provider()
    p.vision_json("Read the handwriting.", [b"\xff\xd8fake"])
    assert "json" in input_text(calls[0]).lower()
    assert calls[0]["input"][0]["content"][1]["type"] == "input_image"
