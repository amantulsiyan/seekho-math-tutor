"""OpenAI implementation of LLMProvider, using the Responses API in JSON mode."""
from __future__ import annotations

import base64
import json
import os

from .base import LLMError


class OpenAIProvider:
    def __init__(self, api_key: str | None = None, vision_model: str | None = None,
                 text_model: str | None = None):
        from openai import OpenAI  # imported here so tests never need the package configured

        key = api_key or os.getenv("OPENAI_API_KEY")
        if not key:
            raise LLMError("OPENAI_API_KEY is not set. Copy .env.example to .env and add your key.")
        self.client = OpenAI(api_key=key)
        self.vision_model = vision_model or os.getenv("OPENAI_VISION_MODEL", "gpt-6.1-terra")
        self.text_model = text_model or os.getenv("OPENAI_TEXT_MODEL", "gpt-6.2-sol")

    def _call(self, model: str, instructions: str | None, content: list | str) -> dict:
        try:
            resp = self.client.responses.create(
                model=model,
                instructions=instructions,
                input=[{"role": "user", "content": content}],
                text={"format": {"type": "json_object"}},
            )
            return json.loads(resp.output_text)
        except json.JSONDecodeError as exc:
            raise LLMError("model did not return valid JSON") from exc
        except Exception as exc:
            raise LLMError(f"OpenAI call failed: {exc}") from exc

    def vision_json(self, prompt: str, images: list[bytes]) -> dict:
        content = [{"type": "input_text", "text": prompt}]
        for img in images[:3]:
            b64 = base64.b64encode(img).decode()
            content.append({"type": "input_image", "image_url": f"data:image/jpeg;base64,{b64}", "detail": "high"})
        return self._call(self.vision_model, None, content)

    def text_json(self, system: str, user: str) -> dict:
        # JSON mode requires the word "JSON" somewhere in the prompt
        if "json" not in (system + user).lower():
            system += "\nReply in JSON."
        return self._call(self.text_model, system, user)
