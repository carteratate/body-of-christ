"""Small builders the API tests share."""
from __future__ import annotations

import contextlib
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from starlette.requests import Request

from app.config import settings
from app.deps.auth import get_current_user, get_optional_current_user
from app.models.auth import AuthUser
from app.rag import qdrant_client
from app.rag.steps import retrieve_fts, retrieve_vector
from tests.pg_cluster import pool_on


def route_client(router, user_id: str | None = "u") -> TestClient:
    """One router under /v1, signed in as `user_id` (None: a visitor without an account)."""
    app = FastAPI()
    app.include_router(router, prefix="/v1")
    user = AuthUser(user_id=user_id) if user_id else None
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_optional_current_user] = lambda: user
    return TestClient(app)


def guest_request(guest_token: str | None = None) -> Request:
    headers = [] if guest_token is None else [(b"x-theocorpus-guest-token", guest_token.encode())]
    return Request({"type": "http", "headers": headers})


async def no_explanation(*args, **kwargs):
    """`stream_explanation`, streaming nothing."""
    return
    yield  # makes this an async generator


@contextlib.asynccontextmanager
async def memory_qdrant(monkeypatch, payloads: list[dict]):
    """Vector search over an in-memory collection of one passage per payload, all on the
    same vector, with a placeholder `content` unless the payload sets one. Yields the
    client."""
    client = AsyncQdrantClient(location=":memory:")
    await client.create_collection("chunks", vectors_config=VectorParams(
        size=4, distance=Distance.COSINE))
    await client.upsert("chunks", points=[
        PointStruct(id=str(uuid.UUID(int=n)), vector=[1.0, 0.0, 0.0, 0.0],
                    payload={"content": f"passage {n}", **payload})
        for n, payload in enumerate(payloads, start=1)
    ], wait=True)
    monkeypatch.setattr(settings, "qdrant_read_collection", "chunks")
    monkeypatch.setattr(qdrant_client, "_searchable_indexed", False)
    monkeypatch.setattr(qdrant_client, "_searchable_checked_at", float("inf"))
    try:
        with patch.object(retrieve_vector, "get_qdrant_client", return_value=client):
            yield client
    finally:
        await client.close()


async def vector_document_ids(scope) -> set[str]:
    """The documents one vector search under `scope` finds in `memory_qdrant`."""
    rows = await retrieve_vector._search_vector(scope, [1.0, 0.0, 0.0, 0.0], 10, "query")
    return {row["document_id"] for row in rows}


async def keyword_document_ids(cluster, scope, collection: str, mode: str, question: str) -> set[str]:
    """The documents one keyword search of `collection` under `scope` finds."""
    async with pool_on(cluster, "app.rag.steps.retrieve_fts", "app.corpus_schema"):
        found = await retrieve_fts.run(question, [collection], 4, k=10, mode=mode,
                                       scopes={collection: scope} if scope else None)
    return {row["document_id"] for row in found.get(collection, [])}


def luna_completion(content: str = "A passage.", prompt: int = 10, completion: int = 20,
                    finish_reason: str = "stop") -> SimpleNamespace:
    """An OpenAI chat completion as the Luna steps read it."""
    return SimpleNamespace(
        choices=[SimpleNamespace(
            finish_reason=finish_reason,
            message=SimpleNamespace(content=content, refusal=None),
        )],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
    )
