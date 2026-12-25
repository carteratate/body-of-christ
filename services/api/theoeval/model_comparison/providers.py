"""One small adapter per provider: production's request in that provider's own format.

Every adapter sends the same instructions, the same cards and the same answer schema. What
differs is only where each API wants them. ``body`` is what is sent, as plain data, so it can be
read, tested and shown without sending anything. ``send`` makes one request and never retries:
the caller reserves money for one request at a time and times each one by itself.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, ClassVar, Protocol

from pydantic_settings import BaseSettings, SettingsConfigDict

from theoeval.model_comparison.spec import ModelFacts, SpecError


@dataclass(frozen=True)
class Ask:
    """One request, before any provider's format."""

    model: str
    reasoning: str
    system: str
    user: str
    schema: dict[str, Any]
    max_output_tokens: int
    params: dict[str, Any]
    cache_key: str  # keeps one model's cached prompts from speeding up another's


@dataclass(frozen=True)
class Tokens:
    """Every count includes what the next ones break out: ``prompt`` holds ``cached`` and
    ``cache_write``, ``output`` holds ``reasoning``."""

    prompt: int
    output: int
    cached: int = 0
    cache_write: int = 0
    reasoning: int | None = None  # None: the provider did not say

    def cost(self, facts: ModelFacts) -> Decimal:
        p = facts.price(self.prompt)
        plain = self.prompt - self.cached - self.cache_write
        return (plain * p.input + self.cached * p.cached + self.cache_write * p.cache_write + self.output * p.output) / Decimal(1_000_000)


@dataclass(frozen=True)
class Reply:
    text: str
    tokens: Tokens | None
    model: str | None = None       # the name the provider answered with
    request_id: str | None = None
    problem: str | None = None     # why it cannot be a full answer, by the provider's own word
    kind: str | None = None        # truncated | refused | context_window | incomplete


@dataclass(frozen=True)
class Failure:
    """A request that gave no answer."""

    kind: str           # rate_limited | overloaded | timeout | connection | bad_request | no_access | provider_error
    text: str
    again: bool         # worth asking again
    billed: bool | None  # None: nobody knows
    wait: float | None = None  # what the provider asked us to wait


class Keys(BaseSettings):
    """The one key production does not have. The others come from ``app.config``."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    gemini_api_key: str = ""


class Adapter(Protocol):
    name: ClassVar[str]

    def body(self, ask: Ask) -> dict[str, Any]: ...
    async def send(self, body: dict[str, Any]) -> Reply: ...
    async def available(self, model: str) -> str: ...
    async def close(self) -> None: ...


class OpenAI:
    """Chat Completions, field for field as ``app/rag/steps/llm_rerank/openai_provider.py`` sends it."""

    name = "openai"

    def __init__(self, timeout: float) -> None:
        import openai

        from app.config import settings

        self._client = openai.AsyncOpenAI(api_key=settings.openai_api_key, timeout=timeout, max_retries=0)

    @staticmethod
    def body(ask: Ask) -> dict[str, Any]:
        return {
            "model": ask.model, "reasoning_effort": ask.reasoning, "max_completion_tokens": ask.max_output_tokens,
            "messages": [{"role": "system", "content": ask.system}, {"role": "user", "content": ask.user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "rerank_scores", "strict": True, "schema": ask.schema}},
            "prompt_cache_key": ask.cache_key, **ask.params}

    async def send(self, body: dict[str, Any]) -> Reply:
        return self.read(await self._client.chat.completions.create(**body))

    @staticmethod
    def read(r: Any) -> Reply:
        choice, u = r.choices[0], r.usage
        tokens = None
        if u:
            i, o = u.prompt_tokens_details, u.completion_tokens_details
            tokens = Tokens(u.prompt_tokens, u.completion_tokens, (i and i.cached_tokens) or 0, (i and i.cache_write_tokens) or 0,
                            o.reasoning_tokens if o else None)
        problem = kind = None
        if getattr(choice.message, "refusal", None):
            problem, kind = "the model refused", "refused"
        elif choice.finish_reason != "stop":
            problem = f"stopped early: {choice.finish_reason}"
            kind = {"length": "truncated", "content_filter": "refused"}.get(choice.finish_reason, "incomplete")
        return Reply(choice.message.content or "", tokens, r.model, r.id, problem, kind)

    async def available(self, model: str) -> str:
        return (await self._client.models.retrieve(model)).id

    async def close(self) -> None:
        await self._client.close()


class Anthropic:
    """Messages, with the same schema through ``output_config.format``. ``none`` turns thinking
    off (the API takes that at effort ``low``); any other setting is the effort."""

    name = "anthropic"

    def __init__(self, timeout: float) -> None:
        import anthropic

        from app.config import settings

        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, timeout=timeout, max_retries=0)

    @staticmethod
    def body(ask: Ask) -> dict[str, Any]:
        off = ask.reasoning == "none"
        return {
            "model": ask.model, "max_tokens": ask.max_output_tokens, "system": ask.system,
            "messages": [{"role": "user", "content": ask.user}],
            "thinking": {"type": "disabled" if off else "adaptive"},
            "output_config": {"effort": "low" if off else ask.reasoning, "format": {"type": "json_schema", "schema": ask.schema}},
            **ask.params}

    async def send(self, body: dict[str, Any]) -> Reply:
        return self.read(await self._client.messages.create(**body))

    @staticmethod
    def read(r: Any) -> Reply:
        u = r.usage
        read, wrote = u.cache_read_input_tokens or 0, u.cache_creation_input_tokens or 0
        details = getattr(u, "output_tokens_details", None)
        tokens = Tokens(u.input_tokens + read + wrote, u.output_tokens, read, wrote,
                        getattr(details, "thinking_tokens", None) if details else None)
        kind = {"end_turn": None, "stop_sequence": None, "max_tokens": "truncated", "refusal": "refused",
                "model_context_window_exceeded": "context_window"}.get(r.stop_reason, "incomplete")
        return Reply("".join(b.text for b in r.content if b.type == "text"), tokens, r.model, r.id,
                     f"stopped early: {r.stop_reason}" if kind else None, kind)

    async def available(self, model: str) -> str:
        return (await self._client.models.retrieve(model)).id

    async def count(self, body: dict[str, Any]) -> int:
        """The prompt's exact length in this model's tokens. The endpoint is free."""
        sent = {k: v for k, v in body.items() if k != "max_tokens"}
        return (await self._client.messages.count_tokens(**sent)).input_tokens

    async def close(self) -> None:
        await self._client.close()


class Google:
    """``generateContent`` over plain HTTP, so no new package is needed."""

    name = "google"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/"

    def __init__(self, timeout: float) -> None:
        import httpx

        key = Keys().gemini_api_key
        if not key:
            raise SpecError("no GEMINI_API_KEY in services/api/.env: Google's models cannot be asked until one is added")
        self._client = httpx.AsyncClient(timeout=timeout, headers={"x-goog-api-key": key})

    @staticmethod
    def body(ask: Ask) -> dict[str, Any]:
        return {
            "model": ask.model, "systemInstruction": {"parts": [{"text": ask.system}]},
            "contents": [{"role": "user", "parts": [{"text": ask.user}]}],
            "generationConfig": {"maxOutputTokens": ask.max_output_tokens, "thinkingConfig": {"thinkingLevel": ask.reasoning},
                                 "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": ask.schema}}},
            **ask.params}

    async def send(self, body: dict[str, Any]) -> Reply:
        rest = {k: v for k, v in body.items() if k != "model"}
        r = await self._client.post(f"{self.URL}{body['model']}:generateContent", json=rest)
        r.raise_for_status()
        return self.read(r.json())

    @staticmethod
    def read(r: dict[str, Any]) -> Reply:
        u = r.get("usageMetadata") or {}
        thought = u.get("thoughtsTokenCount") or 0
        tokens = Tokens(u["promptTokenCount"], (u.get("candidatesTokenCount") or 0) + thought, u.get("cachedContentTokenCount") or 0,
                        reasoning=thought) if "promptTokenCount" in u else None
        found = r.get("candidates") or []
        if not found:
            why = (r.get("promptFeedback") or {}).get("blockReason", "no answer")
            return Reply("", tokens, r.get("modelVersion"), r.get("responseId"), f"the prompt was blocked: {why}", "refused")
        c = found[0]
        text = "".join(p.get("text", "") for p in (c.get("content") or {}).get("parts", []) if not p.get("thought"))
        reason = c.get("finishReason", "STOP")
        kind = {"STOP": None, "MAX_TOKENS": "truncated", "SAFETY": "refused", "PROHIBITED_CONTENT": "refused",
                "BLOCKLIST": "refused", "RECITATION": "refused", "SPII": "refused"}.get(reason, "incomplete")
        return Reply(text, tokens, r.get("modelVersion"), r.get("responseId"), f"stopped early: {reason}" if kind else None, kind)

    async def available(self, model: str) -> str:
        r = await self._client.get(f"{self.URL}{model}")
        r.raise_for_status()
        return r.json()["name"].removeprefix("models/")

    async def close(self) -> None:
        await self._client.aclose()


ADAPTERS: dict[str, Any] = {a.name: a for a in (OpenAI, Anthropic, Google)}


def failure(exc: Exception) -> Failure:
    """What a provider's error means, from its status code. All three report one the same way."""
    response = getattr(exc, "response", None)
    status = getattr(exc, "status_code", None) or getattr(response, "status_code", None)
    said = _words(exc, response)
    if status is None:
        slow = "timeout" in type(exc).__name__.lower()
        # The request may have reached the provider and been worked on.
        return Failure("timeout" if slow else "connection", said, True, None)
    wait = None
    try:
        wait = float(response.headers.get("retry-after"))  # type: ignore[union-attr]
    except (AttributeError, TypeError, ValueError):
        pass
    if any(w in said.lower() for w in ("usage limit", "credit balance", "insufficient_quota", "exceeded your current quota")):
        # The account has reached a limit or run out of credit: nothing about the model, and waiting does not help.
        return Failure("no_access", said, False, False)
    if status == 429:
        return Failure("rate_limited", said, True, False, wait)
    if status in (401, 403, 404):
        return Failure("no_access", said, False, False)
    if status == 409:
        return Failure("provider_error", said, True, False, wait)
    if status == 408:
        return Failure("timeout", said, True, None, wait)
    if status in (503, 529):
        return Failure("overloaded", said, True, False, wait)
    if status < 500:
        long = any(w in said.lower() for w in ("context length", "context_length", "too long", "maximum number of tokens"))
        return Failure("context_window" if long else "bad_request", said, False, False)
    return Failure("provider_error", said, True, None, wait)  # it may have done the work first


def _words(exc: Exception, response: Any) -> str:
    """The error in short, never the request or a header (either could hold a key)."""
    message = getattr(exc, "message", None)
    if not message and response is not None:
        try:
            message = json.dumps(response.json().get("error", {}).get("message", ""))
        except Exception:  # noqa: BLE001 - an error page that is not JSON says nothing we need
            message = ""
    status = getattr(exc, "status_code", None) or getattr(response, "status_code", None)
    return f"{type(exc).__name__}{f' {status}' if status else ''}: {message or ''}"[:400].rstrip(": ")


def shown(body: dict[str, Any]) -> dict[str, Any]:
    """A request as the dashboard shows it: every setting, with the long texts left out."""
    def walk(x: Any) -> Any:
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return f"({len(x)} characters)" if isinstance(x, str) and len(x) > 200 else x
    return walk(body)
