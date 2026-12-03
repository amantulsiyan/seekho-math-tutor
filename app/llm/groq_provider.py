"""Groq implementation of LLMProvider (JSON mode for both vision and text)."""
from __future__ import annotations

import base64
import json
import os

from .base import LLMError


class GroqProvider:
    def __init__(self, api_key: str | None = None, vision_model: str | None = None,
                 text_model: str | None = None):
        from groq import Groq  # imported here so tests never need the package configured

        key = api_key or os.getenv("GROQ_API_KEY")
        if not key:
            raise LLMError("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")
        self.client = Groq(api_key=key)
        self.vision_model = vision_model or os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
        self.text_model = text_model or os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile")

    def _call(self, model: str, messages: list, temperature: float) -> dict:
        try:
            resp = self.client.chat.completions.create(
                model=model, messages=messages, temperature=temperature,
                response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content)
        except json.JSONDecodeError as exc:
            raise LLMError("model did not return valid JSON") from exc
        except Exception as exc:
            raise LLMError(f"Groq call failed: {exc}") from exc

    def vision_json(self, prompt: str, images: list[bytes]) -> dict:
        content = [{"type": "text", "text": prompt}]
        for img in images[:3]:  # Groq allows at most 3 images per request
            b64 = base64.b64encode(img).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        # temperature 0: we want a faithful copy, not creativity
        return self._call(self.vision_model, [{"role": "user", "content": content}], 0.0)

    def text_json(self, system: str, user: str) -> dict:
        return self._call(self.text_model,
                          [{"role": "system", "content": system}, {"role": "user", "content": user}], 0.3)
