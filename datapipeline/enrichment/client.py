"""AsyncAnthropic wrapper for the three-pass enrichment (structured via tool-use).

Pass 1 (generation) and Passes 2/3 (classification, annotation assembly) use
separate EnrichmentClient instances so each can be pointed at its own model
(Opus for generation, Sonnet for classification/annotation) without disturbing
the shared retry/semaphore call machinery.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import TypeVar

import anthropic
import pydantic

from config import settings
from enrichment.schema import (
    GenerationOutput, ClassificationOutput, AnnotationOutput,
)

logger = logging.getLogger(__name__)

_Output = TypeVar("_Output", bound=pydantic.BaseModel)

_GEN_TOOL = "emit_enrichment"
_CLS_TOOL = "emit_labels"
_ANN_TOOL = "emit_annotation"


def _repair_stringified_labels(data: dict) -> dict:
    """Pass 2 occasionally returns `labels` as a JSON-encoded string instead of
    a native array (a known tool-use quirk, more common on passages with heavy
    nested quotation). This decodes exactly that shape; any other is returned unchanged,
    so schema validation and the retry handle it."""
    if not isinstance(data, dict):
        return data
    labels = data.get("labels")
    if not isinstance(labels, str):
        return data
    trimmed = labels.strip()
    if not (trimmed.startswith("[") and trimmed.endswith("]")):
        return data
    try:
        decoded = json.loads(trimmed)
    except json.JSONDecodeError:
        return data
    if not isinstance(decoded, list):
        return data
    logger.info("enrichment: event=repaired_stringified_labels count=%d", len(decoded))
    return {**data, "labels": decoded}


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def cost(self, input_per_m: float, output_per_m: float) -> float:
        return (self.input_tokens / 1_000_000) * input_per_m + \
               (self.output_tokens / 1_000_000) * output_per_m


class SchemaValidationError(Exception):
    """Raised when a tool-use response doesn't match its Pydantic schema (bad enum value,
    missing field, wrong type) or holds no tool call. Carries the raw tool-call dict
    and usage so the caller can retry and, on a second failure, persist the raw
    response for the classification_failed/annotation_failed record."""

    def __init__(self, raw: dict, usage: Usage, original: Exception) -> None:
        self.raw = raw
        self.usage = usage
        self.original = original
        super().__init__(str(original))


def _is_transient(exc: anthropic.APIError) -> bool:
    """Whether the same request may succeed later: anything but a 4xx answer other than
    a timeout, a conflict or a rate limit."""
    return (not isinstance(exc, anthropic.APIStatusError) or exc.status_code >= 500
            or exc.status_code in (408, 409, 429))


class EnrichmentClient:
    # Models that accept `thinking: {"type": "disabled"}` — i.e. the ones where
    # thinking is on unless we say otherwise. Matched by prefix so a future
    # dated snapshot of the same family still resolves.
    _THINKING_ON_BY_DEFAULT = ("claude-opus-5", "claude-sonnet-5", "claude-fable-5")

    def __init__(self, api_key: str, model: str, concurrency: int) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model
        self._sem = asyncio.Semaphore(concurrency)
        self._supports_thinking = model.startswith(self._THINKING_ON_BY_DEFAULT)

    async def close(self) -> None:
        await self._client.close()

    async def _call(self, system: str, user: str, tool_name: str, schema: dict,
                    temperature: float | None,
                    thinking: bool = False, effort: str | None = None) -> tuple[dict, Usage]:
        tool = {"name": tool_name, "description": "Emit the structured result.",
                "input_schema": schema}
        # Every one of these is omitted rather than defaulted, because on the
        # newest models sending the parameter at all is a 400 even with a value
        # the model would otherwise accept: Opus 5 removed `temperature`, and
        # `thinking: disabled` is rejected above `high` effort. Omission is the
        # only universally safe representation of "leave this alone".
        optional: dict = {}
        if temperature is not None:
            optional["temperature"] = temperature
        if thinking:
            optional["thinking"] = {"type": "adaptive"}
        elif self._supports_thinking:
            # Opus 5 thinks by default, so "off" must be stated explicitly;
            # older models treat an omitted `thinking` as off already and
            # reject the disabled form outright.
            optional["thinking"] = {"type": "disabled"}
        if effort is not None:
            optional["output_config"] = {"effort": effort}

        last_exc: Exception | None = None
        async with self._sem:
            for attempt in range(3):
                try:
                    resp = await self._client.messages.create(
                        model=self._model,
                        max_tokens=settings.OPUS_MAX_TOKENS,
                        system=system,
                        tools=[tool],
                        tool_choice={"type": "tool", "name": tool_name},
                        messages=[{"role": "user", "content": user}],
                        **optional,
                    )
                    usage = Usage(resp.usage.input_tokens, resp.usage.output_tokens)
                    block = next((b for b in resp.content
                                  if getattr(b, "type", None) == "tool_use"), None)
                    if block is None:            # a refusal: billed all the same
                        reason = getattr(resp, "stop_reason", None)
                        raise SchemaValidationError(
                            {"stop_reason": reason}, usage,
                            ValueError(f"no {tool_name} call in the answer (stop reason {reason})"))
                    return block.input, usage
                except anthropic.APIError as exc:
                    last_exc = exc
                    if attempt == 2 or not _is_transient(exc):
                        raise
                    await asyncio.sleep(2 ** (attempt + 1))
        raise RuntimeError("unreachable") from last_exc

    async def _call_validated(self, system: str, user: str, tool_name: str, model: type[_Output],
                              temperature: float | None, retry_errors: str | None,
                              repair=None, **options) -> tuple[_Output, Usage]:
        if retry_errors:
            user = f"{user}\n\nYour previous response was invalid:\n{retry_errors}\nPlease correct it."
        data, usage = await self._call(system, user, tool_name, model.model_json_schema(),
                                       temperature, **options)
        if repair is not None:
            data = repair(data)
        try:
            return model.model_validate(data), usage
        except pydantic.ValidationError as exc:
            raise SchemaValidationError(data, usage, exc) from exc

    async def generate(self, system: str, context: str, temperature: float | None,
                       retry_errors: str | None = None,
                       thinking: bool = False, effort: str | None = None,
                       ) -> tuple[GenerationOutput, Usage]:
        return await self._call_validated(system, context, _GEN_TOOL, GenerationOutput,
                                          temperature, retry_errors,
                                          thinking=thinking, effort=effort)

    async def classify(self, system: str, context: str,
                        facets: list[tuple[str, str, str]], temperature: float,
                        retry_errors: str | None = None) -> tuple[ClassificationOutput, Usage]:
        """`facets` is a list of (facet_id, text, question) triples."""
        numbered = "\n".join(
            f"[{fid}] {text}\n    QUESTION: {question}"
            for fid, text, question in facets
        )
        user = f"{context}\n\nFACETS TO CLASSIFY:\n{numbered}"
        return await self._call_validated(system, user, _CLS_TOOL, ClassificationOutput,
                                          temperature, retry_errors,
                                          repair=_repair_stringified_labels)

    async def assemble_annotation(self, system: str, context: str,
                                   facets_with_labels: list[dict], temperature: float,
                                   retry_errors: str | None = None) -> tuple[AnnotationOutput, Usage]:
        """`facets_with_labels` is a list of dicts with facet id/text/question plus
        their final Pass 2 labels (grounding, evidence, kind, kind_secondary)."""
        numbered = "\n".join(
            f"[{f['id']}] {f['text']}\n    QUESTION: {f['question']}\n"
            f"    LABEL: {f['kind']}"
            f"{'/' + f['kind_secondary'] if f.get('kind_secondary') else ''} | {f['grounding']}"
            for f in facets_with_labels
        )
        user = f"{context}\n\nFACETS WITH FINAL LABELS (in order):\n{numbered}"
        return await self._call_validated(system, user, _ANN_TOOL, AnnotationOutput,
                                          temperature, retry_errors)
