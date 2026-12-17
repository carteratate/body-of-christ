"""GET /v1/examples/{slug}: a curated example search (pre-outreach sprint WS5).

Public: no account and no guest session. It runs no retrieval and calls no model; it
reads only the passages `curated_examples.json` lists, by chunk ID, and returns them in
the shape a restored search's results take (`search.saved_source`), without scores or
explanations. A passage is dropped when it is gone, retired, unsearchable, in a retired
document, in another document than the definition says, or when its reference or text
no longer match what was approved; a moved passage is dropped, not followed. With fewer than two passages left
the example is a 404, and the web falls back to the plain guest search.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import corpus_schema, curated_examples
from app.db import get_pool
from app.footnotes import fetch_footnotes, has_footnotes
from app.headings import fetch_headings
from app.models.search import ChunkResult
from app.rag.steps import document_facts
from app.reader_access import document_access
from app.routes.search import _RESTORE_COLUMNS, _restore_context, saved_source

logger = logging.getLogger(__name__)

router = APIRouter()

MIN_PASSAGES = 2
_TTL_SECONDS = 300.0
_cache: dict[str, tuple[float, "ExampleResponse | None"]] = {}


class ExampleResponse(BaseModel):
    slug: str
    question: str
    results: list[ChunkResult]
    # The passage the page opens with, when the definition names one still shown.
    expanded_chunk_id: str | None = None


def _passage_sql(schema: corpus_schema.CorpusSchema) -> str:
    """The listed passages, with whether each is current and searchable (0042)."""
    current = (",\n           c.retired_at IS NULL AND d.retired_at IS NULL AS current"
               if schema.lifecycle else "")
    searchable = ",\n           c.searchable" if schema.searchable else ""
    return f"""
    SELECT {_RESTORE_COLUMNS}{current}{searchable}
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY($1::uuid[])
"""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_current(row) -> bool:
    keys = row.keys()
    return ("current" not in keys or row["current"]) and (
        "searchable" not in keys or row["searchable"])


def _approved(passage: curated_examples.ExamplePassage, row) -> bool:
    if str(row["document_id"]) != passage.document_id:
        return False
    if row["reference"] != passage.reference:
        return False
    return _sha256(row["content"]) == passage.content_sha256


async def _load_rows(pool, example: curated_examples.Example):
    """Each listed passage's row, dropping one that is gone, retired, unsearchable or no
    longer the approved text. A moved passage is dropped too, not followed: what shows
    is only what was approved."""
    async def load(schema: corpus_schema.CorpusSchema):
        # Without the retirement and searchability columns (a failed schema probe answers
        # LEGACY) nothing could be dropped: fail, so a 503 is answered and nothing cached.
        if not (schema.lifecycle and schema.searchable):
            raise RuntimeError("curated example: passage visibility cannot be checked")
        return await pool.fetch(_passage_sql(schema),
                                [uuid.UUID(p.chunk_id) for p in example.passages])

    by_id = {str(r["chunk_id"]): r for r in await corpus_schema.run_with_fallback(load, pool)}
    shown = []
    for p in example.passages:
        row = by_id.get(p.chunk_id)
        if row is not None and not (_is_current(row) and _approved(p, row)):
            logger.warning("curated example %s: passage %s is retired, unsearchable or no "
                           "longer matches its definition; dropped", example.slug, p.chunk_id)
            row = None
        elif row is None:
            logger.warning("curated example %s: passage %s is not shown", example.slug,
                           p.chunk_id)
        if row is not None:
            shown.append((p, row))
    return shown


async def _build(example: curated_examples.Example) -> ExampleResponse | None:
    pool = get_pool()
    if not pool:
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")
    async with asyncio.timeout(8):
        shown = await _load_rows(pool, example)
        if len(shown) < MIN_PASSAGES:
            return None
        rows = [row for _, row in shown]
        context = await _restore_context(rows)
        access = await document_access(pool, {row["document_id"] for row in rows})
    notes, marks, (facts, _) = await asyncio.gather(
        fetch_footnotes(pool, [(str(r["chunk_id"]), r["content"]) for r in rows
                               if has_footnotes(r["collection"], r["document_title"])]),
        fetch_headings(pool, [(str(r["chunk_id"]), r["content"]) for r in rows]),
        document_facts.fetch_best_effort(pool, [str(r["chunk_id"]) for r in rows]),
    )
    results = []
    expanded = None
    for passage, row in shown:
        chunk_id = str(row["chunk_id"])
        if passage.expanded:
            expanded = chunk_id
        results.append(ChunkResult.model_validate({
            "chunk_id": chunk_id,
            "content": row["content"],
            "source": saved_source(row, row["content"], access, facts),
            "context": context.get(chunk_id),
            "footnotes": notes.get(chunk_id, []),
            "headings": marks.get(chunk_id, []),
        }))
    return ExampleResponse(slug=example.slug, question=example.question,
                           results=results,
                           expanded_chunk_id=expanded)


@router.get("/examples/{slug}", response_model=ExampleResponse)
async def get_example(slug: str) -> ExampleResponse:
    """A curated example's question and passages. Public; cached for five minutes."""
    example = curated_examples.get(slug)
    if example is None:
        raise HTTPException(status_code=404, detail="Example not found")
    cached = _cache.get(slug)
    if cached is not None and time.monotonic() - cached[0] < _TTL_SECONDS:
        response = cached[1]
    else:
        try:
            response = await _build(example)
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("curated example %s failed (%s)", slug, exc.__class__.__name__)
            raise HTTPException(status_code=503,
                                detail="Service temporarily unavailable") from exc
        _cache[slug] = (time.monotonic(), response)
    if response is None:
        raise HTTPException(status_code=404, detail="Example not available")
    return response
