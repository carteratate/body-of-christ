import asyncio
import logging
from contextlib import asynccontextmanager

from app.config import settings
from app.logging_setup import configure_logging

# Before the remaining app imports, so anything they log while loading is routed too.
configure_logging(settings.log_format)

from fastapi import FastAPI
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app import corpus_schema
from app.auth import closed_sessions
from app.corpus_lifecycle import CorpusLifecycleError
from app.db import close_pool, get_pool, init_pool
from app.guest_identity import from_our_proxy
from app.rag.api_keys import close_api_keys, init_api_keys, is_ready as hyde_is_ready
from app.rag.steps.embed import close_embed, init_embed, is_ready as embed_is_ready
from app.rag.steps.hyde_luna import close as close_hyde_luna, init as init_hyde_luna
from app.rag.steps.hyde_luna import is_ready as hyde_luna_is_ready
from app.rag.steps import named_passages
from app.rag.steps.rerank_haiku import close_rerank, init_rerank
from app.rag.steps.rerank_cohere import close_cohere, init_cohere, is_ready as cohere_is_ready
from app.rag.steps.llm_rerank.openai_provider import close as close_luna, init as init_luna
from app.rag.steps.llm_rerank.openai_provider import PROVIDER as luna_provider
from app.rag.steps.explain import close_explain, init_explain
from app.rag.qdrant_client import (
    close_qdrant,
    get_qdrant_client,
    init_qdrant,
    read_collection,
    resolve_read_target,
    searchable_indexed,
)
from app.routes.bookmarks import router as bookmarks_router
from app.routes.documents import router as documents_router
from app.routes.labels import router as labels_router
from app.routes.account import router as account_router
from app.routes.me import router as me_router
from app.routes.preferences import router as preferences_router
from app.routes.search import router as search_router
from app.routes.sources import router as sources_router
from app.routes.evaluate import router as evaluate_router
from app.routes.guest_search import router as guest_search_router
from app.routes.examples import router as examples_router
from app.routes.guest_search import cleanup_expired_guest_trials, drain_guest_search_tasks
from app.routes.translations import router as translations_router
from app.routes.reading_progress import router as reading_progress_router
from app.routes.product_feedback import router as product_feedback_router


logger = logging.getLogger(__name__)


def _search_readiness() -> dict[str, bool]:
    return {
        "database": get_pool() is not None,
        "embeddings": embed_is_ready(),
        "hyde": hyde_is_ready() and (
            (
                settings.hyde_passage_provider != "luna"
                and settings.hyde_genre_provider != "luna"
            ) or hyde_luna_is_ready()
        ),
        "qdrant": get_qdrant_client() is not None,
        "cohere": cohere_is_ready(),
        "terminal_reranker": luna_provider.is_ready(),
    }


async def _live_search_readiness() -> tuple[dict[str, bool], dict[str, str | None]]:
    """Run bounded, non-billable checks for dependencies that expose a safe ping.

    Model providers expose initialization state separately because validating their
    credentials would require a billable inference request. The response names this
    distinction explicitly instead of presenting configuration as live connectivity.

    Also returns what search reads in Qdrant: `qdrant_read`, the configured collection
    or alias, `qdrant_target`, the collection it resolves to, and
    `qdrant_searchable_filter`, whether search filters on `searchable` (both None when
    the check failed).
    """
    live = {"database": False, "qdrant": False}
    qdrant = {"qdrant_read": read_collection(), "qdrant_target": None,
              "qdrant_searchable_filter": None}
    pool = get_pool()
    if pool is not None:
        try:
            await asyncio.wait_for(pool.fetchval("SELECT 1"), timeout=3.0)
            live["database"] = True
        except Exception:
            logger.warning("search health: database live check failed")
    client = get_qdrant_client()
    if client is not None:
        async def _check_qdrant() -> tuple[str, bool]:
            target = await resolve_read_target(client)
            await client.get_collection(target)
            return target, await searchable_indexed()

        try:
            target, filtered = await asyncio.wait_for(_check_qdrant(), timeout=3.0)
        except Exception:
            logger.warning("search health: qdrant live check failed")
        else:
            qdrant["qdrant_target"], qdrant["qdrant_searchable_filter"] = target, filtered
            live["qdrant"] = True
    return live, qdrant


async def _db_keepalive() -> None:
    """Ping the DB every 90s to keep the asyncpg connection pool warm, and learn of the
    sessions other processes closed: at once, and then each time."""
    while True:
        await closed_sessions.load()
        await asyncio.sleep(90)
        pool = get_pool()
        if pool is not None:
            try:
                await pool.fetchval("SELECT 1")
            except Exception as exc:
                logger.warning("db_keepalive: ping failed (%s)", exc.__class__.__name__)


async def _guest_retention_cleanup() -> None:
    """Enforce guest-research retention even when no new guest search arrives."""
    while True:
        await cleanup_expired_guest_trials()
        await asyncio.sleep(6 * 60 * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The override is for in-process runs, which never reach this lifespan. Outside the
    # try below: a server must not come up reading a staged corpus, or read-only.
    if settings.corpus_read_schema != "public":
        raise RuntimeError(
            f"CORPUS_READ_SCHEMA is {settings.corpus_read_schema!r}: the API serves only "
            "the public schema"
        )
    if not settings.internal_api_secret:
        # Every route trusts the web server to be its only caller.
        if settings.app_env == "production":
            raise RuntimeError("INTERNAL_API_SECRET is required in production")
        logger.warning("INTERNAL_API_SECRET is not set — all requests will bypass the secret check")
    try:
        await init_pool()
    except Exception as exc:
        logger.warning("DB pool init failed (%s); starting without DB", exc.__class__.__name__)
    # Which corpus-cleanup objects (0042) exist; re-read lazily every five minutes.
    await corpus_schema.current()
    init_embed()
    init_qdrant()
    # Whether search can filter on `searchable` yet (2.2b); re-read every five minutes.
    try:
        await asyncio.wait_for(searchable_indexed(), timeout=5.0)
    except TimeoutError:
        logger.warning("Qdrant searchable index check timed out; will retry on first search")
    init_api_keys()
    init_hyde_luna()
    init_rerank()
    init_cohere()
    init_luna()
    init_explain()
    readiness = _search_readiness()
    missing = [name for name, ready in readiness.items() if not ready]
    if missing:
        message = f"Search dependencies not ready: {', '.join(missing)}"
        if settings.app_env == "production":
            raise RuntimeError(message)
        logger.warning(message)
    keepalive_task = asyncio.create_task(_db_keepalive())
    guest_cleanup_task = asyncio.create_task(_guest_retention_cleanup())
    # Not part of readiness: a search without the table runs without named passages.
    named_passages_task = asyncio.create_task(named_passages.keep_loaded())
    yield
    keepalive_task.cancel()
    guest_cleanup_task.cancel()
    named_passages_task.cancel()
    # Guest SSE connections may already be gone while their explanation and
    # transfer persistence continues. Drain those producers before closing the
    # model and database clients they own.
    await drain_guest_search_tasks()
    await close_luna()
    await close_cohere()
    await close_rerank()
    await close_api_keys()
    await close_hyde_luna()
    await close_embed()
    await close_qdrant()
    await close_explain()
    await close_pool()


# A path with a stray slash at its end is not found, not redirected: behind the proxies the
# redirect would name this server's own plain http address.
app = FastAPI(title="theocorpus-api", lifespan=lifespan, redirect_slashes=False)


@app.exception_handler(CorpusLifecycleError)
async def _corpus_lifecycle_error(request: Request, exc: CorpusLifecycleError) -> JSONResponse:
    """A removed (410, with its tombstone) or moved (404, with its redirect) document or
    passage in the reader (corpus cleanup 2.4a)."""
    return JSONResponse(status_code=exc.status_code, content=exc.body)


@app.exception_handler(RequestValidationError)
async def _invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's own 422. It repeats the value it refuses, which JSON may be unable to
    carry (NaN, text that is not Unicode): then each error is sent without it."""
    try:
        return await request_validation_exception_handler(request, exc)
    except Exception:
        def text(value: object) -> str:
            return str(value).encode("utf-8", "replace").decode("utf-8")

        return JSONResponse(status_code=422, content={"detail": [
            {"type": text(error.get("type")), "msg": text(error.get("msg")),
             "loc": [part if isinstance(part, int) else text(part)
                     for part in error.get("loc", ())]}
            for error in exc.errors()]})


class InternalSecretMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/health", "/health/db", "/health/search"):
            return await call_next(request)
        if not settings.internal_api_secret:
            return await call_next(request)
        if not from_our_proxy(request):
            return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
        return await call_next(request)


app.add_middleware(InternalSecretMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(me_router, prefix="/v1")
app.include_router(account_router, prefix="/v1")
app.include_router(search_router, prefix="/v1")
app.include_router(documents_router, prefix="/v1")
app.include_router(bookmarks_router, prefix="/v1")
app.include_router(labels_router, prefix="/v1")
app.include_router(preferences_router, prefix="/v1")
app.include_router(sources_router, prefix="/v1")
app.include_router(evaluate_router, prefix="/v1")
app.include_router(guest_search_router, prefix="/v1")
app.include_router(reading_progress_router, prefix="/v1")
app.include_router(product_feedback_router, prefix="/v1")
app.include_router(examples_router, prefix="/v1")
app.include_router(translations_router, prefix="/v1")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/health/db")
async def health_db() -> dict:
    pool = get_pool()
    if pool is None:
        return {"ok": False, "error": "DatabaseUnavailable"}
    try:
        await pool.fetchval("SELECT 1")
        return {"ok": True}
    except Exception:
        return {"ok": False, "error": "DatabaseError"}


@app.get("/health/search")
async def health_search() -> JSONResponse:
    initialized = _search_readiness()
    live, qdrant = await _live_search_readiness()
    ok = all(initialized.values()) and all(live.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={
            "ok": ok,
            "initialized": initialized,
            "live": live,
            **qdrant,
            "note": (
                "Model-provider credentials are configuration-checked only; validating "
                "them requires a billable inference request."
            ),
        },
    )
