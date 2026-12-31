"""Named passages (Experiment 017): a model names real passages it knows, and the ones the
library holds are rated beside what search found.

While the search runs, `gpt-6.1-terra` is asked which passages are most worth reading on the
question (`named_prompt.py`). `app.citations` finds each named place in the library, and at
most `MOST_PASSAGES` of those passages join the pool the first ranking call rates. They skip
Cohere, take nobody's seat, and get no special treatment after that. Only for a search where
the site picks the amount (`PipelineConfig.naming`).

**It can only add.** When the names are late, the call fails or the places cannot be looked
up, the search goes on as it would without them, and a recovery event (not a degradation)
says why. Once everything else is ready a search waits at most `settings.naming_wait_s`.
An answer given up on may still be billed by the provider, and that is not counted.

Places are looked up in a table of every searchable passage's reference, held in memory
(`load`). It loads in the background at startup, and again after a publish or a rollback.
Until the first load, searches run without names. A stale table shows nothing it should not:
`_passages` reads every passage from Postgres again, with search's visibility rule.
The table holds one Bible, the World English, whose numbering the prompt asks for and whose
vectors `_closest` compares; a Douay-Rheims search swaps the passages found (`swap_ids`).

Evaluation: a replay (`runner.run(retrieved=)`) names nothing, and an in-process run gets no
names unless it calls `load()` first.

Results: docs/eval/experiment-017.md.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.citations import Citation, CitationIndex, PassageRow, resolve
from app.config import settings
from app.db import get_pool
from app.rag import progress
from app.rag.collection_scope import CollectionScope
from app.rag.pipelines import trace as stage_trace
from app.rag.qdrant_client import get_qdrant_client, read_collection
from app.rag.steps import bible_translation, degradation, named_prompt
from app.rag.steps.cost_tracker import CostTracker
from app.rag.steps.llm_rerank.base import call_provider
from app.rag.steps.llm_rerank.openai_provider import OpenAIProvider
from app.rag.steps.types import RankedChunk, StepTiming
from app.translations import BIBLE_TRANSLATION, document_clause

logger = logging.getLogger(__name__)

STEP = "named_passages"
CLOSEST = 3          # passages kept of a place that covers more, the closest to the question
MOST_PASSAGES = 30   # in one search
# A place covering more is not a place ("Can. 1-1752"), and reading its vectors would stall
# the server. The widest of Experiment 017's 75 searches covered 15.
WIDEST_PLACE = 50
MAX_OUTPUT_TOKENS = 2_500
SCORE_SOURCE = "named"

_REFRESH_S = 600.0   # how often to ask whether the library changed
_RETRY_S = 60.0      # while there is no table at all
_BATCH = 2_000       # rows read at a time

_VISIBLE = "c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL"
_PLACES_SQL = f"""
    SELECT c.id::text AS passage_id, d.id::text AS document_id, d.collection, d.title, d.author,
           coalesce(c.reference, '') AS reference, c.chapter_label, c.unit_label, c.position,
           d.genre, d.issuer
    FROM chunks c JOIN documents d ON d.id = c.document_id WHERE {_VISIBLE}{document_clause(BIBLE_TRANSLATION)}"""
_PASSAGES_SQL = f"""
    SELECT c.id::text AS chunk_id, c.content, c.reference, d.collection,
           d.id::text AS document_id, d.title AS document_title, d.author, c.anchor,
           c.chapter_key, c.position, c.annotation, c.unit_label, c.voice
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.id = ANY($1::uuid[]) AND {_VISIBLE}"""
# When the library last changed. A publish sets one, a rollback the other.
_CHANGED_SQL = "SELECT max(greatest(applied_at, rolled_back_at)) FROM corpus_publishes"


@dataclass(frozen=True)
class NamingConfig:
    model: str = "gpt-6.1-terra"
    effort: str = "low"

    def provider(self) -> OpenAIProvider:
        return OpenAIProvider(self.model, self.effort, name="namer", schema_name="named_passages")


# --- the table of places ----------------------------------------------------------------------

_index: CitationIndex | None = None
_loaded_at_change: Any = None


def is_loaded() -> bool:
    return _index is not None


def _place(row: Mapping[str, Any]) -> PassageRow:
    # Titles, authors and chapters repeat on thousands of rows; interned, each is held once.
    fields: dict[str, Any] = {
        k: sys.intern(v) if isinstance(v, str) else v for k, v in row.items()}
    return PassageRow(**fields)


async def load() -> bool:
    """Read the table if there is none or the library changed since. Whether it was read."""
    global _index, _loaded_at_change
    pool = get_pool()
    if pool is None:
        raise RuntimeError("no database pool")
    started = time.perf_counter()
    async with pool.acquire() as conn:
        # Read before the rows, so a publish that lands between the two is seen next time.
        changed = await conn.fetchval(_CHANGED_SQL)
        if _index is not None and changed == _loaded_at_change:
            return False
        # In batches: one read of every row held three times the memory of the table.
        rows: list[PassageRow] = []
        async with conn.transaction(readonly=True):
            cursor = await conn.cursor(_PLACES_SQL)
            while batch := await cursor.fetch(_BATCH, timeout=60):
                rows += [_place(row) for row in batch]
    # Two seconds of work, in a thread so searches keep streaming.
    _index = await asyncio.to_thread(CitationIndex.from_rows, rows)
    _loaded_at_change = changed
    logger.info("%s: table loaded, passages=%d works=%d seconds=%.1f",
                STEP, len(rows), len(_index.works), time.perf_counter() - started)
    return True


async def keep_loaded() -> None:
    while True:
        try:
            await load()
        except Exception as exc:
            logger.warning("%s: table not loaded (%s: %s); %s", STEP, type(exc).__name__, exc,
                           "keeping the last one" if is_loaded() else "searches run without names")
        await asyncio.sleep(_REFRESH_S if is_loaded() else _RETRY_S)


def forget() -> None:
    global _index, _loaded_at_change
    _index = _loaded_at_change = None


# --- from names to passages -------------------------------------------------------------------


async def _closest(ids: Sequence[str], vector: Sequence[float]) -> list[str]:
    """`ids`, the closest to the question first, by the vectors search itself uses."""
    client = get_qdrant_client()
    if client is None:
        raise RuntimeError("no Qdrant client")
    points = await client.retrieve(
        collection_name=read_collection(), ids=list(ids), with_vectors=True, with_payload=False)
    length = sum(b * b for b in vector) ** 0.5

    def closeness(v: Any) -> float:
        return sum(a * b for a, b in zip(v, vector, strict=True)) / (sum(a * a for a in v) ** 0.5 * length)

    near = {str(p.id): closeness(p.vector) for p in points}
    return sorted(near, key=lambda i: (-near[i], i))


def _in_scope(row: PassageRow, scope: CollectionScope | None) -> bool:
    """Search's rule: only an explicit genre, issuer or document is ever excluded."""
    return scope is None or not (
        row.genre in scope.excluded_genres or row.issuer in scope.excluded_issuers
        or row.document_id in scope.excluded_documents)


def _places(
    named: Sequence[Citation], index: CitationIndex, collections: Sequence[str],
    scopes: Mapping[str, CollectionScope],
) -> list[tuple[str, ...]]:
    """The passages of each named place we hold, in the order named, within the prompt's limits."""
    each, most = named_prompt.limits(len(collections))
    places: list[tuple[str, ...]] = []
    used: dict[str, int] = {}
    for citation in named:
        found = resolve(citation, index, scope=frozenset(collections))
        if not 0 < len(found.passage_ids) <= WIDEST_PLACE or found.work_key is None:
            continue
        first = index.works[found.work_key].rows[0]  # genre, issuer and document are the work's
        if (not _in_scope(first, scopes.get(first.collection))
                or used.get(first.collection, 0) >= each or len(places) >= most):
            continue
        used[first.collection] = used.get(first.collection, 0) + 1
        places.append(found.passage_ids)
    return places


async def _passages(ids: Sequence[str]) -> list[RankedChunk]:
    """The passages search may show, in the order of `ids`."""
    pool = get_pool()
    if pool is None:
        raise RuntimeError("no database pool")
    async with pool.acquire() as conn:
        rows = {r["chunk_id"]: r for r in await conn.fetch(_PASSAGES_SQL, list(ids))}
    # The score is a placeholder the rating replaces.
    return [RankedChunk(**dict(rows[i]), reranker_score=0.0, include=True, score_source=SCORE_SOURCE)
            for i in ids if i in rows]


# Strong references: a call given up on finishes stopping after its search has moved on.
_RUNNING: set[asyncio.Task] = set()


def _finished(task: asyncio.Task) -> None:
    _RUNNING.discard(task)
    if not task.cancelled():
        task.exception()  # retrieved, so asyncio does not log it as lost


class Names:
    """One search's names, asked for in the background from `start` to `join` or `close`."""

    def __init__(self, config: NamingConfig, index: CitationIndex, query: str,
                 collections: Sequence[str], scopes: Mapping[str, CollectionScope],
                 cost_tracker: CostTracker, translation: str = BIBLE_TRANSLATION) -> None:
        self._vector: asyncio.Future[Sequence[float]] = asyncio.get_running_loop().create_future()
        self.timings: list[StepTiming] = []
        self._task = asyncio.create_task(
            self._find(config, index, query, collections, scopes, cost_tracker, translation))
        _RUNNING.add(self._task)
        self._task.add_done_callback(_finished)

    def give_vector(self, vector: Sequence[float]) -> None:
        """The question's embedding, which the search makes anyway."""
        if not self._vector.done():
            self._vector.set_result(vector)

    async def _find(self, config: NamingConfig, index: CitationIndex, query: str,
                    collections: Sequence[str], scopes: Mapping[str, CollectionScope],
                    cost_tracker: CostTracker, translation: str) -> list[RankedChunk]:
        started = time.perf_counter()
        provider = config.provider()
        got = await call_provider(
            provider, named_prompt.system(collections), query, MAX_OUTPUT_TOKENS, named_prompt.SCHEMA)
        cost_tracker.record(
            STEP, provider.model_id, input_tokens=got.input_tokens, output_tokens=got.output_tokens,
            cached_tokens=got.cached_tokens, cache_write_tokens=got.cache_write_tokens)
        if got.completion_error:
            raise ValueError(got.completion_error)
        named = named_prompt.read(got.text)
        places = _places(named, index, collections, scopes)
        if any(len(ids) > 1 for ids in places):
            vector = await self._vector
            nearest = await asyncio.gather(*(
                _closest(ids, vector) for ids in places if len(ids) > 1))
            wide = iter(nearest)
            places = [tuple(next(wide)[:CLOSEST]) if len(ids) > 1 else ids for ids in places]
        # The closest passage of every place in the order named, then the second closest of each.
        ids = list(dict.fromkeys(
            p[n] for n in range(CLOSEST) for p in places if n < len(p)))[:MOST_PASSAGES]
        if ids and translation != BIBLE_TRANSLATION:
            ids = (await bible_translation.swap_ids(ids))[:MOST_PASSAGES]
        found = await _passages(ids) if ids else []
        progress.report("named")
        self.timings.append(StepTiming(STEP, time.perf_counter() - started))
        logger.info("%s: named=%d held=%d passages=%d seconds=%.2f",
                    STEP, len(named), len(places), len(found), self.timings[-1].duration_s)
        return found

    async def join(self, pool: list[RankedChunk]) -> list[RankedChunk]:
        """`pool` and the named passages not in it; `pool` itself when there are none in time."""
        started = time.perf_counter()
        try:
            # Not asyncio.timeout: it would also wait for the cancelled call to clean up.
            await asyncio.wait({self._task}, timeout=settings.naming_wait_s)
            if not self._task.done():
                self.close()
                raise TimeoutError(f"no names within {settings.naming_wait_s} s")
            found = self._task.result()
        except Exception as exc:
            logger.warning("%s: searching without names (%s: %s)", STEP, type(exc).__name__, exc)
            degradation.record_recovery(
                STEP, type(exc).__name__, "searched_without_names", details={"message": str(exc)[:300]})
            found = []
        self.timings.append(StepTiming(f"{STEP}_wait", time.perf_counter() - started))
        there = {c.chunk_id for c in pool}
        new = [c for c in found if c.chunk_id not in there]
        logger.info("%s: waited=%.2fs new=%d pool=%d", STEP, self.timings[-1].duration_s, len(new), len(pool))
        if not new:
            return pool
        joined = [*pool, *new]
        _trace(pool, joined)
        return joined

    def close(self) -> None:
        """Stop the call if nobody will use its answer: late, or the search failed or was left."""
        self._task.cancel()


@stage_trace.guarded
def _trace(pool: list[RankedChunk], joined: list[RankedChunk]) -> None:
    trace = stage_trace.current()
    if trace is not None:
        trace.narrow(STEP, pool, joined, reason="", added_reason="named",
                     parents=tuple(s.stage_id for s in trace.stages if s.stage == "seat_trim"))


def start(config: NamingConfig, query: str, collections: Sequence[str],
          scopes: Sequence[CollectionScope], cost_tracker: CostTracker,
          translation: str = BIBLE_TRANSLATION) -> Names | None:
    """Ask for names now, or None (with a recovery event) when they could not be used."""
    if _index is None or not config.provider().is_ready():
        degradation.record_recovery(
            STEP, "table_not_loaded" if _index is None else "provider_not_ready", "searched_without_names")
        return None
    return Names(config, _index, query, collections, {s.collection: s for s in scopes}, cost_tracker,
                 translation)
