"""The only two things the app needs from an LLM provider.

Everything else (checking maths, finding the error, the leak check) is code,
so swapping Groq for another provider means writing one small class.
"""
from __future__ import annotations

from typing import Protocol


class LLMProvider(Protocol):
    def vision_json(self, prompt: str, images: list[bytes]) -> dict:
        """Send a prompt plus images, get back a parsed JSON object."""
        ...

    def text_json(self, system: str, user: str) -> dict:
        """Send a text prompt, get back a parsed JSON object."""
        ...


class LLMError(RuntimeError):
    """The provider failed or returned something unusable."""
