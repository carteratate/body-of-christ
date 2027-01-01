import logging
import time
from dataclasses import dataclass
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app import card_notes, corpus_schema, held_texts, public_domain
from app.conditional import ConditionalRoute, etag_of
from app.db import POOL_ACQUIRE_TIMEOUT_SECONDS, get_pool
from app.deps.auth import get_current_user
from app.models.auth import AuthUser
from app.models.corpus import OverviewNote
from app.reader_access import source_url

logger = logging.getLogger(__name__)
router = APIRouter(route_class=ConditionalRoute)

_sources_cache: "SourcesResponse | None" = None
_sources_cache_ts: float = 0.0
_sources_cache_filtered: bool = False  # read with the retirement filter (0042)
_SOURCES_TTL: float = 3600.0

# chunk_count is precomputed at publication (migration 0037). COALESCE counts chunks
# only for a document with no current outline. Retired documents and passages (0042,
# corpus cleanup 2.4a) are left out; `{visible_c}` and `{visible_d}` are empty without
# 0042. A retirement shows here after the API restart that follows a publish (4.1b).
_SOURCES_SQL = """
    SELECT d.id::text AS id, d.collection, d.title, d.author, d.year,
           NULLIF(d.translation, '') AS translation, d.metadata,
           COALESCE(d.chunk_count,
                    (SELECT count(*) FROM chunks c WHERE c.document_id = d.id{visible_c}))::int AS chunk_count
    FROM documents d WHERE true{visible_d}
    ORDER BY d.collection, d.year NULLS LAST, d.title
"""


def _visible(sql: str, schema: corpus_schema.CorpusSchema) -> str:
    return (sql.replace("{visible_c}", schema.visible("c"))
               .replace("{visible_d}", schema.visible("d")))


# Excerpt-only documents (issue #265). Read on every request, not cached with the
# list, so a reader-access sync shows here at once instead of after the hour's TTL.
_EXCERPT_SQL = "SELECT id::text AS id FROM documents WHERE reader_access = 'excerpt'"

# The public list closes a retired document with them. The cached list keeps a retired
# one for up to an hour when no restart follows, and the public book pages take
# `open_to_guests` from here, so it must read closed at once. Needs 0042, which the
# public list already requires.
_PUBLIC_CLOSED_SQL = _EXCERPT_SQL + " OR retired_at IS NOT NULL"


class SourceDocument(BaseModel):
    id: str
    collection: str
    title: str
    author: Optional[str] = None
    year: Optional[int] = None
    translation: Optional[str] = None
    metadata: Optional[dict] = None
    chunk_count: int
    # "excerpt": no reader; the Library links to `source_url` instead.
    reader_access: Literal["full", "excerpt"] = "full"
    source_url: Optional[str] = None
    # Texts of this document read online instead (4.3, `metadata.held_texts`, which
    # `metadata` here leaves out). It changes only at a publish, before the restart.
    held_count: int = 0
    # The document-wide notes (4.4), which the Library row of an excerpt-only document
    # shows, since its overview answers 403. None for a document from before 4.4.
    overview_notes: Optional[list[OverviewNote]] = None


class SourcesResponse(BaseModel):
    sources: list[SourceDocument]


@router.get("/sources", response_model=SourcesResponse)
async def get_sources(
    user: AuthUser = Depends(get_current_user),
    metadata: Literal["all", "library"] = "all",
) -> SourcesResponse:
    """Return all documents in the corpus with passage counts.

    Every row carries a real document_id (the reader opens it directly). Bible is
    returned as book-level documents grouped by translation on the frontend.

    The document list is cached in-memory for 1 hour since the corpus changes only
    at ingestion time; reader access is read fresh on every request.
    `metadata=library` leaves out the metadata no page reads, a third of the answer.
    """
    library = await _library()
    if metadata == "all":
        return library
    return SourcesResponse(sources=[
        s.model_copy(update={"metadata": _public_metadata(s.metadata)}) for s in library.sources])


# ── The public Library (pre-outreach sprint, workstream 2) ──────────────────────────
# What a signed-out visitor may see of the catalogue: the same documents as /sources,
# with a deliberately narrow contract. No account is involved, nothing is written, and
# no field carries user data. `metadata` keeps only the keys the Library page reads to
# group, label and search documents, and only the full title of `bibliography`; internal
# ones (source files and keys, card notes and versions, URLs, held-text lists) are left
# out. Reading a document is unchanged: the
# reader routes still require an account or a guest's own result.
PUBLIC_METADATA_KEYS = frozenset({
    "council", "council_number", "document_type", "year", "pope", "genre", "issuer_label",
})

# Excerpt-only documents are read at most this often for the public list, so anonymous
# traffic does not reach the database on every request.
_PUBLIC_EXCERPT_TTL: float = 60.0
_public_excerpt_ids: "set[str] | None" = None
_public_excerpt_ts: float = 0.0


class PublicLibraryDocument(BaseModel):
    id: str
    collection: str
    title: str
    author: Optional[str] = None
    year: Optional[int] = None
    translation: Optional[str] = None
    metadata: Optional[dict] = None
    chunk_count: int
    reader_access: Literal["full", "excerpt"] = "full"
    source_url: Optional[str] = None
    held_count: int = 0
    # A visitor without an account may open it in the reader: public domain and full
    # text (`app.public_domain`). The reader enforces the same rule itself.
    open_to_guests: bool = False


class PublicLibraryResponse(BaseModel):
    sources: list[PublicLibraryDocument]


def _public_metadata(metadata: Optional[dict]) -> Optional[dict]:
    if not metadata:
        return None
    kept = {k: v for k, v in metadata.items() if k in PUBLIC_METADATA_KEYS}
    # The full title of a work shown under a short one, which the Library's search reads.
    # The rest of the bibliography (publisher, scans, leaves) stays out.
    bibliography = metadata.get("bibliography")
    full_title = bibliography.get("full_title") if isinstance(bibliography, dict) else None
    if isinstance(full_title, str) and full_title:
        kept["bibliography"] = {"full_title": full_title}
    return kept or None


@dataclass(frozen=True)
class _BuiltLibrary:
    """The public answer as sent, and everything it was built from. It is used only while
    those are unchanged, so it adds nothing to how long a closed document stays listed."""
    corpus: SourcesResponse
    closed: set[str]
    public_domain: frozenset[str]
    body: bytes
    etag: str


_built_library: "_BuiltLibrary | None" = None


@router.get("/library", response_model=PublicLibraryResponse)
async def get_public_library() -> Response:
    """The Library's catalogue for visitors without an account (see above), built and
    serialized once for as long as it stays the same."""
    global _built_library
    built = _built_library
    corpus, closed = await _library_parts(public=True)
    if (built is None or built.corpus is not corpus or built.closed != closed
            or built.public_domain != public_domain.document_ids()):
        body = _public_library(_with_access(corpus, closed)).model_dump_json().encode()
        built = _built_library = _BuiltLibrary(
            corpus, closed, public_domain.document_ids(), body, etag_of(body))
    return Response(built.body, media_type="application/json", headers={"ETag": built.etag})


def _public_library(library: SourcesResponse) -> PublicLibraryResponse:
    return PublicLibraryResponse(sources=[
        PublicLibraryDocument(
            id=s.id, collection=s.collection, title=s.title, author=s.author, year=s.year,
            translation=s.translation, metadata=_public_metadata(s.metadata),
            chunk_count=s.chunk_count, reader_access=s.reader_access, source_url=s.source_url,
            held_count=s.held_count,
            open_to_guests=s.reader_access == "full" and public_domain.is_public_domain(s.id),
        )
        for s in library.sources
    ])


def _recent_excerpt_ids(public: bool) -> "set[str] | None":
    """A recent read of the excerpt-only documents, for the public list only."""
    if (public and _public_excerpt_ids is not None
            and (time.monotonic() - _public_excerpt_ts) < _PUBLIC_EXCERPT_TTL):
        return _public_excerpt_ids
    return None


async def _excerpt_ids(conn, public: bool) -> set[str]:
    global _public_excerpt_ids, _public_excerpt_ts
    recent = _recent_excerpt_ids(public)
    if recent is not None:
        return recent
    ids = {r["id"] for r in await conn.fetch(_PUBLIC_CLOSED_SQL if public else _EXCERPT_SQL)}
    if public:
        _public_excerpt_ids, _public_excerpt_ts = ids, time.monotonic()
    return ids


async def _library(public: bool = False) -> SourcesResponse:
    """Every visible document, with reader access applied."""
    return _with_access(*await _library_parts(public))


async def _library_parts(public: bool = False) -> tuple[SourcesResponse, set[str]]:
    """Every visible document, and which are excerpt-only, read now for an account.
    `public` reuses a recent read of it, and refuses (503) rather than guess: no list
    read without the retirement filter, and no reader access assumed when its read
    fails."""
    corpus = _cached_corpus()
    if public and not _sources_cache_filtered:
        corpus = None
    recent = _recent_excerpt_ids(public)
    if corpus is not None and recent is not None:
        return corpus, recent
    pool = get_pool()
    if not pool:
        if corpus is not None and not public:
            return corpus, set()
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")
    try:
        async with pool.acquire(timeout=POOL_ACQUIRE_TIMEOUT_SECONDS) as conn:
            if corpus is None:
                corpus = await _load_corpus(conn, require_retired=public)
            excerpt_ids = await _excerpt_ids(conn, public)
    except HTTPException:
        raise
    except Exception as exc:
        if corpus is None or public:
            logger.error("get_sources query failed (%s)", exc.__class__.__name__)
            raise HTTPException(status_code=503, detail="Service temporarily unavailable") from exc
        # The cached list still serves; the reader route enforces access on its own.
        logger.warning("reader access read failed (%s); serving the cached Library",
                       exc.__class__.__name__)
        excerpt_ids = set()
    return corpus, excerpt_ids


def _with_access(corpus: SourcesResponse, excerpt_ids: set[str]) -> SourcesResponse:
    if not excerpt_ids:
        return corpus
    return SourcesResponse(sources=[
        s.model_copy(update={
            "reader_access": "excerpt",
            "source_url": source_url(s.collection, s.metadata),
        }) if s.id in excerpt_ids else s
        for s in corpus.sources
    ])


def _cached_corpus() -> SourcesResponse | None:
    """Every document, cached for an hour: the list changes only at publication."""
    if _sources_cache is not None and (time.monotonic() - _sources_cache_ts) < _SOURCES_TTL:
        return _sources_cache
    return None


async def _load_corpus(conn, require_retired: bool = False) -> SourcesResponse:
    global _sources_cache, _sources_cache_ts, _sources_cache_filtered

    used: list[corpus_schema.CorpusSchema] = []

    async def load(schema: corpus_schema.CorpusSchema):
        used.append(schema)
        return await conn.fetch(_visible(_SOURCES_SQL, schema))

    rows = await corpus_schema.run_with_fallback(load, conn)
    # Read without the retirement filter (a failed schema probe, or a database before
    # 0042): never sent to the public Library, which reads again instead of the cache.
    filtered = used[-1].retired
    if require_retired and not filtered:
        logger.warning("public Library refused: the catalogue was read without the retirement filter")
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")
    sources = [
        SourceDocument(
            id=r["id"], collection=r["collection"], title=r["title"],
            author=r["author"] or None, year=r["year"], translation=r["translation"],
            metadata=held_texts.public_metadata(dict(r["metadata"])) if r["metadata"] else None,
            chunk_count=r["chunk_count"], held_count=held_texts.held_count(r["metadata"]),
            overview_notes=card_notes.overview_notes(r["metadata"]),
        ) for r in rows
    ]
    response = SourcesResponse(sources=sources)
    _sources_cache = response
    _sources_cache_filtered = filtered
    _sources_cache_ts = time.monotonic()
    return response
