"""OpenAI client for Luna HyDE passage generation and Bible genre selection."""
from __future__ import annotations

import asyncio
from typing import Any

import openai

from app.config import settings

# Short source-style prose and a four-item enum pick: no reasoning needed, and
# reasoning tokens would bill as output and eat max_completion_tokens.
REASONING_EFFORT = "none"

_client: openai.AsyncOpenAI | None = None
_semaphore: asyncio.Semaphore | None = None

_BIBLE_GENRE_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "bible_hyde_genres",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "genres": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "free", "psalms", "ot-wisdom", "ot-prophets",
                            "ot-stories", "nt-stories", "nt-epistles", "nt-teachings",
                        ],
                    },
                    "minItems": 4,
                    "maxItems": 4,
                },
            },
            "required": ["genres"],
            "additionalProperties": False,
        },
    },
}


def init() -> None:
    global _client, _semaphore
    _client = openai.AsyncOpenAI(
        api_key=settings.openai_api_key, timeout=45.0, max_retries=2,
    )
    _semaphore = asyncio.Semaphore(settings.hyde_luna_concurrency)


def is_ready() -> bool:
    return _client is not None and _semaphore is not None


async def close() -> None:
    global _client, _semaphore
    if _client is not None:
        await _client.close()
        _client = None
    _semaphore = None


class IncompleteAnswer(ValueError):
    """An answer cut off, refused or empty. It was billed all the same, so it carries what
    the caller needs to record its cost."""

    def __init__(self, message: str, model: str, usage: Any) -> None:
        super().__init__(message)
        self.model = model
        self.input_tokens, self.output_tokens = _tokens(usage)


def _tokens(usage: Any) -> tuple[int, int]:
    return (usage.prompt_tokens, usage.completion_tokens) if usage else (0, 0)


async def _complete(
    system: str, query: str, *, model: str, max_tokens: int, what: str, **options: Any,
) -> tuple[str, int, int]:
    """One complete, non-empty answer and its billed input/output token counts."""
    if _client is None or _semaphore is None:
        raise RuntimeError("Luna HyDE client not initialized")
    async with _semaphore:
        response = await _client.chat.completions.create(
            model=model,
            reasoning_effort=REASONING_EFFORT,
            max_completion_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": query},
            ],
            **options,
        )
    choice = response.choices[0]
    if choice.finish_reason != "stop" or getattr(choice.message, "refusal", None):
        raise IncompleteAnswer(
            f"{what} incomplete: finish_reason={choice.finish_reason}", model, response.usage)
    content = (choice.message.content or "").strip()
    if not content:
        raise IncompleteAnswer(f"{what} returned an empty answer", model, response.usage)
    return content, *_tokens(response.usage)


async def generate(
    system: str, query: str, max_tokens: int, model: str | None = None,
) -> tuple[str, int, int]:
    """Return a complete passage and billed input/output token counts.

    `model` defaults to `settings.hyde_luna_model`; a pipeline config may override it.
    """
    return await _complete(
        system, query, model=model or settings.hyde_luna_model, max_tokens=max_tokens,
        what="Luna HyDE",
    )


async def select_bible_genres(
    system: str, query: str, model: str | None = None,
) -> tuple[str, int, int]:
    """Return a schema-constrained JSON object and billed token counts.

    `model` defaults to `settings.hyde_genre_luna_model`, which is deliberately
    separate from the passage model.
    """
    return await _complete(
        system, query, model=model or settings.hyde_genre_luna_model, max_tokens=100,
        what="Luna genre selection", response_format=_BIBLE_GENRE_SCHEMA,
    )
