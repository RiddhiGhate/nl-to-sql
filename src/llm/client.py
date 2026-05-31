"""A tiny, provider-agnostic LLM client.

For now it wraps Google's Gemini (generous free tier — good for development).
The public surface is just `LLMClient(...).complete(prompt, system=...)`, so we
can later add Groq/Claude backends behind the same interface without changing
callers.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

# Default Gemini model. Override with GEMINI_MODEL in .env if you like.
DEFAULT_MODEL = "gemini-2.5-flash"


class LLMClient:
    """Thin wrapper over the Gemini API.

    Reads GEMINI_API_KEY (and optional GEMINI_MODEL) from the environment /
    .env file. Use temperature=0 by default so SQL generation is deterministic.
    """

    def __init__(self, model: str | None = None, temperature: float = 0.0) -> None:
        # load_dotenv reads the .env file into os.environ (no-op if already loaded).
        load_dotenv()

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Copy .env.example to .env and add "
                "your key from https://aistudio.google.com"
            )

        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        self.temperature = temperature
        self._client = genai.Client(api_key=api_key)

    def complete(self, prompt: str, system: str | None = None) -> str:
        """Send a prompt and return the model's text response.

        `system` is an optional system instruction that steers behavior
        (e.g. "You are a SQL expert. Return only SQL.").
        """
        response = self._client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=self.temperature,
            ),
        )
        return (response.text or "").strip()
