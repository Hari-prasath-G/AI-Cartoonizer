"""LLM provider interface + Anthropic implementation.

This is a cloud swap-point. Today: Anthropic API (just needs an API key).
Later: add a BedrockProvider with the same interface and switch via config —
no business-logic changes.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from anthropic import Anthropic

from app.config import settings


class LLMProvider(ABC):
    """Minimal contract the rest of the app depends on."""

    @abstractmethod
    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, Any],
        model: str,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Return a dict validated against `schema` (JSON Schema object)."""
        raise NotImplementedError


class AnthropicProvider(LLMProvider):
    """Forces structured output via tool-use so we never parse free text."""

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or settings.anthropic_api_key
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Copy backend/.env.example to "
                "backend/.env and add your key."
            )
        self._client = Anthropic(api_key=key)

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, Any],
        model: str,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        tool_name = "emit_result"
        resp = self._client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            tools=[
                {
                    "name": tool_name,
                    "description": "Return the result strictly matching the schema.",
                    "input_schema": schema,
                }
            ],
            tool_choice={"type": "tool", "name": tool_name},
        )
        for block in resp.content:
            if block.type == "tool_use" and block.name == tool_name:
                return dict(block.input)
        raise RuntimeError("Model did not return structured tool output.")


# Simple singleton accessor (lazy so importing doesn't require a key).
_llm: LLMProvider | None = None


def get_llm() -> LLMProvider:
    global _llm
    if _llm is None:
        _llm = AnthropicProvider()
    return _llm
