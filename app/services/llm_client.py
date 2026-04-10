"""
LLM client — thin async wrapper around any OpenAI-compatible API.
Works with OpenAI, Groq, Together AI, OpenRouter, and Ollama out of the box.
"""
import json
import re
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings


class LLMClient:

    def __init__(self) -> None:
        self._client = AsyncOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
        )
        self.model = settings.LLM_MODEL

    async def complete(
        self,
        system_prompt: str,
        user_prompt:   str,
        temperature:   float = 0.1,
        max_tokens:    int   = 2048,
    ) -> str:
        """Plain-text completion."""
        response = await self._client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
        )
        return response.choices[0].message.content.strip()

    async def complete_json(
        self,
        system_prompt: str,
        user_prompt:   str,
        temperature:   float = 0.0,
        max_tokens:    int   = 2048,
    ) -> Any:
        """
        JSON completion — strips markdown fences before parsing.
        Returns a dict or list depending on the prompt's schema.
        """
        raw = await self.complete(
            system_prompt=(
                system_prompt
                + "\n\nRespond ONLY with valid JSON. "
                  "No markdown fences. No explanatory text before or after."
            ),
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        clean = re.sub(r"^```(?:json)?\s*", "", raw.strip())
        clean = re.sub(r"\s*```$",           "", clean.strip())
        try:
            return json.loads(clean)
        except json.JSONDecodeError:
            # Last-resort: extract first {...} or [...] block
            m = re.search(r"(\{.*\}|\[.*\])", clean, re.DOTALL)
            if m:
                return json.loads(m.group(1))
            raise


# Module-level singleton
llm_client = LLMClient()
