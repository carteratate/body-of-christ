"""The question pages (`/questions/<slug>`): chosen passages for one question.

Public: no account and no guest session. `GET /v1/examples/{name}` runs no retrieval and
calls no model; it reads only the passages `curated_examples.json` lists, by chunk ID, and
returns them in the shape a restored search's results take (`search.saved_source`): no
scores, and the reason the definition holds as the explanation. A passage is dropped, with
its reason, when it is gone, retired, unsearchable, in a retired document, in another
document than the definition says, or when its reference or text no longer match what was
approved; a moved passage is dropped, not followed. With fewer than two passages left the
page is a 404, and below six a warning asks for a repair.

`GET /v1/questions` lists the pages, for the sitemap and the web's own 404.
`POST /v1/questions/{name}/visit` puts the page in a signed-in reader's search history.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import corpus_schema, curated_examples
from app.db import get_pool
from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.models.search import ChunkResult
from app.reader_access import document_access
from app.routes.common import require_pool
from app.translations import BIBLE_TRANSLATION
from app.routes.search import _RESTORE_COLUMNS, _restore_context, passage_extras, saved_source

logger = logging.getLogger(__name__)

router = APIRouter()

MIN_PASSAGES = 2
# Below this a page still shows, and the log asks for its passages to be repaired.
REPAIR_BELOW = 6
_TTL_SECONDS = 300.0
_cache: dict[str, tuple[float, "ExampleResponse | None"]] = {}


class ExampleResponse(BaseModel):
    id: str
    slug: str
    question: str
    description: str
    results: list[ChunkResult]
    # The passage the page opens with, when the definition names one still shown.
    expanded_chunk_id: str | None = None


class QuestionSummary(BaseModel):
    id: str
    slug: str
    question: str


class QuestionsResponse(BaseModel):
    questions: list[QuestionSummary]


class VisitResponse(BaseModel):
    # The history entry, which `DELETE /v1/searches/{id}` removes like any search.
    search_id: str


# The listed passages, with whether each is current and searchable (0042).
_PASSAGE_SQL = f"""
    SELECT {_RESTORE_COLUMNS},
           c.retired_at IS NULL AND d.retired_at IS NULL AS current, c.searchable
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY($1::uuid[])
"""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_current(row) -> bool:
    return bool(row["current"]) and bool(row["searchable"])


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
        return await pool.fetch(_PASSAGE_SQL,
                                [uuid.UUID(p.chunk_id) for p in example.passages])

    by_id = {str(r["chunk_id"]): r for r in await corpus_schema.run_with_fallback(load, pool)}
    shown = []
    for p in example.passages:
        row = by_id.get(p.chunk_id)
        if row is not None and not (_is_current(row) and _approved(p, row)):
            logger.warning("question page %s: passage %s is retired, unsearchable or no "
                           "longer matches its definition; dropped", example.id, p.chunk_id)
            row = None
        elif row is None:
            logger.warning("question page %s: passage %s is not shown", example.id,
                           p.chunk_id)
        if row is not None:
            shown.append((p, row))
    return shown


async def _build(example: curated_examples.Example) -> ExampleResponse | None:
    pool = require_pool(get_pool())
    async with asyncio.timeout(8):
        shown = await _load_rows(pool, example)
        if len(shown) < min(REPAIR_BELOW, len(example.passages)):
            logger.warning(
                "QUESTION PAGE NEEDS REPAIR: %s (/questions/%s) shows %d of its %d passages. "
                "Review the hidden ones and update curated_examples.json with "
                "scripts/question_page.py", example.id, example.slug, len(shown),
                len(example.passages))
        if len(shown) < MIN_PASSAGES:
            return None
        rows = [row for _, row in shown]
        context = await _restore_context(rows)
        access = await document_access(pool, {row["document_id"] for row in rows})
    notes, marks, facts = await passage_extras(pool, rows)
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
            "explanation": passage.reason,
            "context": context.get(chunk_id),
            "footnotes": notes.get(chunk_id, []),
            "headings": marks.get(chunk_id, []),
        }))
    return ExampleResponse(id=example.id, slug=example.slug, question=example.question,
                           description=example.description, results=results,
                           expanded_chunk_id=expanded)


async def _shown(name: str) -> ExampleResponse:
    """The page `name` (its ID or its address) shows now; cached for five minutes."""
    example = curated_examples.get(name)
    if example is None:
        raise HTTPException(status_code=404, detail="Example not found")
    cached = _cache.get(example.id)
    if cached is not None and time.monotonic() - cached[0] < _TTL_SECONDS:
        response = cached[1]
    else:
        try:
            response = await _build(example)
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("question page %s failed (%s)", example.id, exc.__class__.__name__)
            raise HTTPException(status_code=503,
                                detail="Service temporarily unavailable") from exc
        _cache[example.id] = (time.monotonic(), response)
    if response is None:
        raise HTTPException(status_code=404, detail="Example not available")
    return response


@router.get("/examples/{name}", response_model=ExampleResponse)
async def get_example(name: str) -> ExampleResponse:
    """A question page's question and passages. Public."""
    return await _shown(name)


@router.get("/questions", response_model=QuestionsResponse)
async def list_questions() -> QuestionsResponse:
    """Every question page. Public; reads no database."""
    return QuestionsResponse(questions=[
        QuestionSummary(id=e.id, slug=e.slug, question=e.question)
        for e in curated_examples.examples().values()])


@router.post("/questions/{name}/visit", response_model=VisitResponse)
async def record_visit(name: str, user: AuthUser = Depends(get_current_user)) -> VisitResponse:
    """Put the page in the reader's search history, once: a later visit moves its entry to
    the top, with the page as it is now. It is stored as a finished search, passages and reasons included, so a page
    loaded before question pages existed can open it too. It touches no search allowance."""
    page = await _shown(name)
    user_id = uuid.UUID(str(user.user_id))
    filters = {"collections": sorted({r.source.collection for r in page.results}),
               "translation": BIBLE_TRANSLATION, "quota": None,
               curated_examples.HISTORY_KEY: page.id}
    pool = require_pool(get_pool())
    try:
        async with asyncio.timeout(8), pool.acquire() as conn, conn.transaction():
            # Two tabs opening the page together must not both find no entry.
            await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                               f"question-visit:{user_id}:{page.id}")
            search_id = await conn.fetchval(
                f"""UPDATE searches SET created_at = now(), query = $3, filters = $4::jsonb, result_count = $5
                    WHERE user_id = $1 AND filters->>'{curated_examples.HISTORY_KEY}' = $2
                    RETURNING id""", user_id, page.id, page.question, filters, len(page.results))
            if search_id is None:
                search_id = uuid.uuid4()
                await conn.execute(
                    """INSERT INTO searches (id, user_id, query, filters, result_count)
                       VALUES ($1,$2,$3,$4::jsonb,$5)""",
                    search_id, user_id, page.question, filters, len(page.results))
            await conn.execute("DELETE FROM retrievals WHERE search_id = $1", search_id)
            await conn.executemany(
                """INSERT INTO retrievals (search_id, chunk_id, rank, explanation)
                   VALUES ($1,$2,$3,$4)""",
                [(search_id, uuid.UUID(r.chunk_id), rank, r.explanation)
                 for rank, r in enumerate(page.results, start=1)])
    except Exception as exc:
        logger.error("question visit failed (%s)", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
    return VisitResponse(search_id=str(search_id))
