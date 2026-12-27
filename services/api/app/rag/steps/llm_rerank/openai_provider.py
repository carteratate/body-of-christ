"""GPT Luna rerank provider (model id from `settings.rerank_luna_model`).

Its own client instance, matching this codebase's one-client-per-step-module
convention (steps/embed.py and steps/explain.py each hold their own).
"""
from __future__ import annotations

from typing import Any

import openai

from app.config import settings
from app.rag.steps.llm_rerank.base import ScoreResult

# Pinned rather than inherited, so a model swap cannot silently change effort. Medium is
# what Experiment 010 chose for GPT-6 Luna (docs/eval/experiment-010.md), and what
# GPT-5.6 Luna ran at before it.
REASONING_EFFORT = "medium"

_client: openai.AsyncOpenAI | None = None


def init() -> None:
    global _client
    _client = openai.AsyncOpenAI(
        api_key=settings.openai_api_key, timeout=60.0, max_retries=2,
    )


async def close() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


# Reasoning efforts a Luna model accepts. Checked when a pipeline config pins one,
# because an unsupported value only fails at request time, as a degraded rerank.
REASONING_EFFORTS = frozenset({"none", "low", "medium", "high", "xhigh", "max"})


class OpenAIProvider:
    """Luna reranker. `model`/`reasoning_effort` default to the settings/module pin;
    a pipeline config may override either for an evaluation arm (`with_overrides`).
    Overrides share the module client, so readiness and lifecycle are unchanged."""

    def __init__(self, model: str | None = None, reasoning_effort: str | None = None, *,
                 name: str = "luna", schema_name: str = "rerank_scores") -> None:
        self._model = model
        self._reasoning_effort = reasoning_effort
        self.name = name
        self._schema_name = schema_name

    def with_overrides(
        self, model: str | None, reasoning_effort: str | None,
    ) -> "OpenAIProvider":
        if model is None and reasoning_effort is None:
            return self
        return OpenAIProvider(model=model, reasoning_effort=reasoning_effort)

    @property
    def model_id(self) -> str:
        return self._model or settings.rerank_luna_model

    @property
    def reasoning_effort(self) -> str:
        # Read at call time so the module pin stays the single default.
        return self._reasoning_effort or REASONING_EFFORT

    def is_ready(self) -> bool:
        return _client is not None

    async def score(
        self, system: str, user: str, max_tokens: int,
        output_schema: dict[str, Any] | None = None,
    ) -> ScoreResult:
        if _client is None:
            raise RuntimeError("OpenAI rerank client not initialised")
        # The system prompt goes in as a system message so the same prompt text works
        # unchanged across both providers — parsing stays identical downstream.
        response_format = (
            {
                "type": "json_schema",
                "json_schema": {
                    "name": self._schema_name,
                    "strict": True,
                    "schema": output_schema,
                },
            }
            if output_schema is not None else openai.NOT_GIVEN
        )
        response = await _client.chat.completions.create(
            model=self.model_id,
            reasoning_effort=self.reasoning_effort,
            max_completion_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format=response_format,
        )
        choice = response.choices[0]
        completion_error = None
        completion_reason = None
        if choice.finish_reason != "stop":
            completion_error = f"OpenAI rerank incomplete: finish_reason={choice.finish_reason}"
            completion_reason = (
                "completion_truncated" if choice.finish_reason == "length"
                else "completion_incomplete"
            )
        if getattr(choice.message, "refusal", None):
            completion_error = "OpenAI rerank refused the structured-output request"
            completion_reason = "completion_refused"
        usage = response.usage
        details = getattr(usage, "prompt_tokens_details", None)
        return ScoreResult(
            text=choice.message.content or "",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            completion_error=completion_error,
            completion_reason=completion_reason,
            cached_tokens=getattr(details, "cached_tokens", None) or 0,
            cache_write_tokens=getattr(details, "cache_write_tokens", None) or 0,
        )


PROVIDER = OpenAIProvider()
