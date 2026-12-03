"""Pick the LLM provider from the environment: LLM_PROVIDER=openai (default) or groq."""
from __future__ import annotations

import os

from .base import LLMError


def make_provider():
    name = os.getenv("LLM_PROVIDER", "").strip().lower()
    if not name:
        # default to OpenAI; fall back to Groq only when that is the only key configured
        name = "groq" if os.getenv("GROQ_API_KEY") and not os.getenv("OPENAI_API_KEY") else "openai"
    if name == "groq":
        from .groq_provider import GroqProvider
        return GroqProvider()
    if name == "openai":
        from .openai_provider import OpenAIProvider
        return OpenAIProvider()
    raise LLMError(f"Unknown LLM_PROVIDER '{name}'. Use 'openai' or 'groq'.")
