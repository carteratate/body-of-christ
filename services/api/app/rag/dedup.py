"""Position+cosine dedup and per-source cap for post-scoring results.

apply_dedup(ranked) drops the lower-scorer in any pair from the same document
where abs(position_a - position_b) <= 2 AND cosine_similarity is above the line
(`cosine_threshold`: 0.9 on today's fingerprints, per collection on a publish's
prefixed ones), then
caps results at 2 per *source* (see `source_key`). Input must already be sorted
descending by reranker_score (the pipeline's global sort precedes this call).

The cap exists for source diversity: without it a single work can fill a
collection's entire quota. What counts as "a source" is not uniform across the
corpus, which is why `source_key` exists rather than a bare document_title —
see its docstring.
"""
from __future__ import annotations

import logging
import math

from app.rag.pipelines import trace as stage_trace
from app.rag.qdrant_client import get_qdrant_client, read_collection
from app.rag.steps.types import RankedChunk

logger = logging.getLogger(__name__)

_COSINE_THRESHOLD = 0.9
# Today's `chunks` holds fingerprints of each passage's text under its chapter label. A
# collection the stage-then-apply writer builds prefixes each with its author, title and
# chapter (datapipeline/writers/search_writer.py, `embedding_prefix`), which neighbours
# share, so their fingerprints sit closer: at 0.9 the filter fired on 67% of neighbouring
# Summa pairs instead of 20.5%. These lines make it fire on each collection's new
# fingerprints as often as 0.9 does on today's (measured on the republish build,
# 20 Nov 2026; corpus cleanup 4.2). A collection not listed keeps 0.9. The writer marks
# every point it builds with `embed_sha256`, and today's points carry none, so the pair's
# own points say which line applies, whatever the alias points at.
_PREFIXED_THRESHOLDS = {
    "summa": 0.950,
    "councils": 0.928,
    "church-fathers": 0.923,
    "catechism": 0.919,
    # `papal` takes the line two of its three old collections shared; `church-law` and
    # `theologians` keep the lines of `canon-law` and `medieval` (5.1b).
    "papal": 0.930,
    "church-law": 0.912,
    "theologians": 0.931,
}


def cosine_threshold(collection: str, prefixed: bool) -> float:
    """The near-duplicate line for a pair from `collection`: 0.9 unless both points are
    a publish's prefixed fingerprints."""
    return _PREFIXED_THRESHOLDS.get(collection, _COSINE_THRESHOLD) if prefixed else _COSINE_THRESHOLD
_POSITION_PROXIMITY = 2
_PER_SOURCE_CAP = 2

# Collections stored as ONE document whose title names the whole corpus rather
# than a distinct work. Keying the cap on document_title for these limits the
# ENTIRE collection to _PER_SOURCE_CAP results per search — measured against the
# 80-query eval suite, the Summa (49.5% of the corpus, one document titled
# "Summa Theologiae") hit that ceiling in 41 of 80 queries and never returned a
# third result. For these the cap keys on the reader chapter instead.
#
# What a chapter IS differs by collection, and only the mechanism is uniform:
# a Summa chapter is one article (3,120 of them, ~9 chunks each); a Canon Law
# chapter is a Book/Title/Chapter division (233, ~7 each); a Catechism chapter
# is a mechanical 100-paragraph pagination bucket ("CCC §§600–699" — 29 of them,
# ~28 each), NOT a topical section. Measured on real FTS results the Catechism
# still benefits (a top-12 spreads across 1–10 buckets, so the ceiling rises
# from 2 to ~4-8), just less cleanly than the Summa.
#
# COST: raising these ceilings grows the final result set. Simulated over 400
# Summa-dominant 40-candidate pools at quota=5, mean results/search went 21.8 ->
# 26.4 (+4.6, ~+21%). Each extra result costs one SEQUENTIAL explanation stream
# (pipeline.py step 9) plus a DB write, so this is real latency and spend — though
# chunks stream before explanations, so time-to-first-result is unchanged. quota is
# bounded 3-5 (models/search.py), capping the worst case at +9 per search.
#
# COST (2026-09-18): two separate effects, with different causes. Both come from the
# per-source cap keying on the reader chapter for these collections, so distinct
# articles or psalms count as distinct sources.
# FOCUSED search over a single-document collection now fills its quota instead of
# stopping at four; measured on synthetic pools it went 4 -> quota (10), so +6.
# STANDARD search over the Bible went 2 -> quota — that one comes ENTIRELY from adding
# "bible" to the set below, so the Psalter is keyed per psalm rather than as one book.
# Standard quota is 3-5, so its worst case is +3, not +2.
# quota_cap still bounds the total per collection and focused search is
# single-collection by construction, so neither is unbounded growth.
# The Bible joins them for the same structural reason: `datapipeline/ingest/bible.py`
# builds one Document per book, so the whole Psalter is a single document titled
# "Psalms". A Bible chapter is a cleaner grain than any of the above — it is a topical
# unit (one psalm), not a mechanical bucket like the Catechism's 100-paragraph
# pagination — and ingest already writes chapter_key=make_anchor(book_slug, chapter)
# on every verse chunk.
_CHAPTER_KEYED_COLLECTIONS: frozenset[str] = frozenset({
    "summa", "catechism", "church-law", "bible",
})

# Collections that use the chapter grain in FOCUSED search only. Church Fathers holds
# 128 documents, so in a mixed standard search the per-title cap is what keeps one
# Father from taking every slot, and it stays. A focused search is single-collection
# by construction, though, and a question about one work ("Augustine on lust in the
# Confessions") ranks nearly all its strong candidates inside that one document:
# keyed per title, focused search stopped at FOCUSED_MAX_PASSAGES_PER_SOURCE (4)
# however many distinct chapters ranked — the same ceiling as issue #105, reached
# through a multi-document collection instead of a single-document one. Every
# church-fathers chunk carries chapter_key (verified 2026-10-13: 9,783 of 9,783; the
# Confessions has 276 distinct chapters across 329 chunks), and the demotion in
# `chapter_grain_collections` still applies if a candidate arrives without one.
# COST: focused quota_cap still bounds the result set at 10, so the worst case is
# +6 results for a single-work focused search.
_FOCUSED_CHAPTER_KEYED_COLLECTIONS: frozenset[str] = (
    _CHAPTER_KEYED_COLLECTIONS | frozenset({"church-fathers"})
)


def chapter_grain_collections(
    chunks: list[RankedChunk],
    per_source_cap: int | None = None,
    *,
    focused: bool = False,
) -> frozenset[str]:
    """Which collections may use the chapter grain for THIS result set.

    Only collections actually present in `chunks` are returned, so the result
    describes what was decided rather than restating the configured set.
    `focused` selects `_FOCUSED_CHAPTER_KEYED_COLLECTIONS` instead of
    `_CHAPTER_KEYED_COLLECTIONS`; take it from `SearchPlan.focused`, never from a
    raw quota.

    The grain is decided per collection, once — never per chunk, because a result set
    can carry chapter_key on some chunks and not others. `retrieve_fts` selects it
    directly; Qdrant-sourced candidates depend on `fetch_positions` backfilling it
    from Postgres, and that backfill is skipped wholesale when the pool is
    unavailable or its query fails (see fetch_positions.run). Deciding per chunk
    would then open two disjoint buckets for one collection and admit
    `_PER_SOURCE_CAP` from each — making the degraded path LOOSER than the healthy
    one, and surfacing exactly the same-article redundancy the cap exists to prevent.
    Excluding the whole collection instead makes the degraded path fall back to
    precisely the pre-change behaviour.

    Note the Qdrant side of that mix is a property of the data, not of the schema:
    `build_point` has never written chapter_key, but
    `datapipeline/scripts/reconcile_qdrant_payloads.py --fields structural` backfills
    it into existing payloads without re-embedding. Once that has run for a
    collection, its candidates carry chapter_key regardless of `fetch_positions`, and
    this demotion stops being reachable for it — which is the point of running it.
    """
    configured = (
        _FOCUSED_CHAPTER_KEYED_COLLECTIONS if focused else _CHAPTER_KEYED_COLLECTIONS
    )
    present = {chunk.collection for chunk in chunks} & configured
    incomplete = {
        chunk.collection
        for chunk in chunks
        if chunk.collection in present and not chunk.chapter_key
    }
    demoted = present & incomplete
    if demoted:
        # The consequence is stated only when the caller actually applies a source
        # cap. min_floor does not — it spreads across works — so naming a number
        # here would describe a limit that call site never enforces.
        if per_source_cap is not None:
            logger.info(
                "dedup: chapter grain unavailable for %s (missing chapter_key on "
                "at least one candidate); falling back to the per-title grain, "
                "which caps each of those collections at %d results for this "
                "search", sorted(demoted), per_source_cap,
            )
        else:
            logger.info(
                "dedup: chapter grain unavailable for %s (missing chapter_key on "
                "at least one candidate); falling back to the per-title grain "
                "for this search", sorted(demoted),
            )
    return frozenset(present - incomplete)


def source_key(chunk: RankedChunk, chapter_grain: frozenset[str]) -> tuple[str, ...]:
    """The unit the per-source cap counts against.

    Returns a variable-length tuple, never a delimited string: the two kinds have
    different arities, so a title can never collide with a chapter key however
    either is punctuated.

    `collection` is part of both keys. Migration 0014 is
    UNIQUE(collection, title, translation, author) — `collection` is IN the
    constraint, so the same title may legitimately exist in two collections, and
    keying without it would merge two unrelated works into one bucket. No such
    pair exists in the corpus today (verified 2026-08-19), so this is structural
    protection rather than a live fix.

    Both branches then key on document_title rather than document_id, deliberately:
    `translation` is also in that constraint, so one work may hold several
    documents (one per translation). Keying on document_id would give each
    translation its own full allowance and return the same passage twice.

    Known, pre-existing consequence: church-fathers holds 128 documents under 127
    titles — Polycarp's and Ignatius' `Epistle to the Philippians` are distinct
    works sharing a title *within one collection*, so they share a bucket. Keying
    on document_id would fix that but would break the translation case above,
    which is the more common one.

    Callers must derive `chapter_grain` from the SAME list they then key, via
    `chapter_grain_collections`. Passing a grain computed from a different list can
    put a collection in the grain while some chunk of it has no chapter_key; the
    guard below keeps that safe (such a chunk falls back to the title key rather
    than joining a shared null-keyed bucket) but the resulting mix of grains within
    one collection is not a meaningful cap — compute the two together.
    """
    if chunk.collection in chapter_grain and chunk.chapter_key:
        return ("chapter", chunk.collection, chunk.document_title, chunk.chapter_key)
    return ("title", chunk.collection, chunk.document_title)


def _cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0
    return dot / (mag_a * mag_b)


async def apply_dedup(
    ranked: list[RankedChunk],
    *,
    per_source_cap: int = _PER_SOURCE_CAP,
    focused: bool = False,
) -> list[RankedChunk]:
    """Drop cosine-close adjacent duplicates and apply the requested source cap.

    Assumes `ranked` is already sorted descending by reranker_score.
    Standard searches use the historical cap of two. Focused search passes four,
    and `focused=True`, which widens the chapter grain to
    `_FOCUSED_CHAPTER_KEYED_COLLECTIONS`.
    """
    # 1. Find pairs within _POSITION_PROXIMITY in the same document
    by_doc: dict[str, list[RankedChunk]] = {}
    for chunk in ranked:
        if chunk.include:
            by_doc.setdefault(chunk.document_id, []).append(chunk)

    close_pairs: list[tuple[str, str]] = []
    for chunks in by_doc.values():
        for i, a in enumerate(chunks):
            for b in chunks[i + 1:]:
                if (
                    a.position is not None
                    and b.position is not None
                    and abs(a.position - b.position) <= _POSITION_PROXIMITY
                ):
                    close_pairs.append((a.chunk_id, b.chunk_id))

    # 2. Fetch vectors for close pairs and compute cosine similarity
    to_drop: set[str] = set()
    trace = stage_trace.current()
    keeper: dict[str, str] = {}  # filled only when tracing: dropped id -> the pair's other
    if close_pairs:
        close_ids = {cid for pair in close_pairs for cid in pair}
        client = get_qdrant_client()
        if client is not None:
            try:
                points = await client.retrieve(
                    collection_name=read_collection(),
                    ids=list(close_ids),
                    with_vectors=True,
                    with_payload=["embed_sha256"],
                )
                vec_map: dict[str, list[float]] = {
                    str(p.id): p.vector
                    for p in points
                    if p.vector is not None
                }
                score_map = {r.chunk_id: r.reranker_score for r in ranked}
                prefixed = {str(p.id) for p in points
                            if isinstance(p.payload, dict) and p.payload.get("embed_sha256")}
                collection_of = {r.chunk_id: r.collection for r in ranked}
                for id_a, id_b in close_pairs:
                    if id_a in to_drop or id_b in to_drop:
                        continue
                    vec_a = vec_map.get(id_a)
                    vec_b = vec_map.get(id_b)
                    if vec_a is None or vec_b is None:
                        continue
                    # A pair shares a document, so it shares a collection.
                    line = cosine_threshold(collection_of[id_a],
                                            id_a in prefixed and id_b in prefixed)
                    if _cosine_sim(vec_a, vec_b) > line:
                        drop = (
                            id_a if score_map.get(id_a, 0.0) < score_map.get(id_b, 0.0) else id_b
                        )
                        to_drop.add(drop)
                        if trace is not None:
                            keeper[drop] = id_b if drop == id_a else id_a
            except Exception as exc:
                logger.warning("apply_dedup: Qdrant vector fetch failed, skipping cosine check: %s", exc)

    # 3. Apply cosine dedup + per-source cap in one pass (input already score-sorted).
    # The grain is resolved against the surviving set, so a chunk that cosine dedup
    # already dropped cannot demote its whole collection to the title grain.
    survivors = [c for c in ranked if c.include and c.chunk_id not in to_drop]
    chapter_grain = chapter_grain_collections(survivors, per_source_cap, focused=focused)
    source_counts: dict[tuple[str, ...], int] = {}
    final: list[RankedChunk] = []
    for chunk in survivors:
        key = source_key(chunk, chapter_grain)
        count = source_counts.get(key, 0)
        if count < per_source_cap:
            source_counts[key] = count + 1
            final.append(chunk)
    if trace is not None:
        _trace(trace, ranked, survivors, final, keeper, per_source_cap)
    return final


@stage_trace.guarded
def _trace(
    trace: stage_trace.StageTrace, ranked: list[RankedChunk], survivors: list[RankedChunk],
    final: list[RankedChunk], keeper: dict[str, str], per_source_cap: int,
) -> None:
    """`dedup`: a passage the terminal reranker scored under its include floor is
    dropped (`below_include_floor`); a near-duplicate is merged into the passage it
    was paired with (which may itself go later, to the source cap). Then `source_cap`:
    a passage past its source's allowance is dropped (`per_source_cap`)."""
    reasons = {c.chunk_id: "below_include_floor" for c in ranked if not c.include}
    # A passage can be merged into one that a later pair merged in turn (B into A,
    # then A into C): name the survivor the chain ends at.
    for dropped, into in list(keeper.items()):
        seen = {dropped}
        while into in keeper and into not in seen:
            seen.add(into)
            into = keeper[into]
        keeper[dropped] = into
    trace.narrow("dedup", ranked, survivors, reason="below_include_floor",
                 reasons=reasons, merged_into=keeper)
    trace.narrow("source_cap", survivors, final, reason="per_source_cap",
                 source_cap=per_source_cap)
