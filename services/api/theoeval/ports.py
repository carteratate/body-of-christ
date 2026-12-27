"""Fakes shaped to the real runner's ports, so ``runner.run`` executes offline.

``theoeval.fakes`` answers questions; these answer the runner. Each replaces the lowest
seam a provider sits behind, so every line of step code between the seams runs for real:

| Port | Replaced | Real code still run |
|---|---|---|
| embed | ``embed._client`` | ``embed.run`` |
| HyDE | ``hyde_s25.run`` | the HyDE vectors' fan-out in ``retrieve_vector.run`` |
| vector search | ``retrieve_vector._search_vector`` | path assembly, path failures |
| keyword search | ``retrieve_fts.run`` | RRF over its list |
| corpus lookup | ``fetch_positions.get_pool`` | orphan and hidden drops, backfill |
| Cohere | ``rerank_cohere._client`` | the cap on one call, fallback, sorting |
| listwise | ``listwise.call_provider`` | shuffling, decoding, contract checks |
| dedup vectors | ``app.rag.dedup.get_qdrant_client`` | cosine merge, source caps |
| attached context | ``fetch_context.articles`` | ``stitch.assemble`` |

A :class:`PortScript` says what each provider answers. Every call is appended to
``FakePorts.calls``, which is how a test proves a disabled stage made zero calls. Nothing
here imports a client library or opens a socket, and a request the script does not cover
raises :class:`NotScripted` rather than inventing an answer.

Passage text carries ``⟦id⟧``, so the Cohere and listwise fakes read back which passage a
document is without trusting its position: the real code builds those documents.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
from unittest import mock

_ID = re.compile(r"⟦([^⟧]+)⟧")


class NotScripted(KeyError):
    """The script holds no answer for this request."""


def similarity(rank: int) -> float:
    """The fake vector search's similarity for its ``rank``-th hit (1-based): falling with
    rank, as Qdrant's does, and fixed so a test can name it."""
    return round(0.9 - 0.01 * rank, 4)


@dataclass
class FakePassage:
    """One corpus passage as the ports see it."""

    chunk_id: str
    collection: str
    document_id: str
    document_title: str
    text: str = ""
    reference: str | None = None
    author: str | None = None
    anchor: str | None = None
    position: int = 0
    chapter_key: str | None = None
    unit_label: str | None = None
    voice: str | None = None
    annotation: str | None = None
    # Postgres's view (fetch_positions): absent from chunks, or present but not searchable.
    orphan: bool = False
    hidden: bool = False
    # Qdrant's stored vector, read by dedup's cosine check. None: no vector returned.
    vector: list[float] | None = None

    @property
    def content(self) -> str:
        return f"⟦{self.chunk_id}⟧ {self.text}".rstrip()

    def vector_row(self) -> dict[str, Any]:
        return {
            "id": self.chunk_id, "content": self.content, "reference": self.reference,
            "collection": self.collection, "document_id": self.document_id,
            "document_title": self.document_title, "author": self.author,
            "anchor": self.anchor, "chapter_key": self.chapter_key,
            "unit_label": self.unit_label, "voice": self.voice,
            "position": None, "annotation": None,
        }

    def fts_row(self) -> dict[str, Any]:
        return {**self.vector_row(), "position": self.position, "annotation": self.annotation}


EMBEDDING_DIMS = 4
Answer = list[str] | BaseException


@dataclass
class PortScript:
    """What every provider answers for one search.

    ``vector`` is keyed ``(collection, label)``, labels as ``retrieve_vector`` names them
    (``hyde``, ``hyde_1``, ``query``). ``hyde`` is how many HyDE vectors each collection
    gets. ``cohere`` maps a collection to its scores, or to an exception for a failed
    call. ``listwise`` maps passage ids to scores; or it is ``"malformed"``,
    ``"not_ready"`` or an exception. ``articles`` is ``fetch_context.articles``' answer.
    """

    passages: dict[str, FakePassage]
    vector: dict[tuple[str, str], Answer] = field(default_factory=dict)
    fts: dict[str, list[str]] = field(default_factory=dict)
    fts_error: BaseException | None = None
    hyde: dict[str, int] = field(default_factory=dict)
    hyde_error: BaseException | None = None
    embed_error: BaseException | None = None
    cohere: dict[str, dict[str, float] | BaseException] = field(default_factory=dict)
    listwise: dict[str, float] | str | BaseException | None = None
    positions_error: BaseException | None = None
    articles: dict[tuple[str, str], list[str]] = field(default_factory=dict)

    @classmethod
    def of(cls, passages: list[FakePassage], **kw: Any) -> PortScript:
        ids = [p.chunk_id for p in passages]
        if len(set(ids)) != len(ids):
            raise ValueError("passage ids must be unique")
        return cls(passages={p.chunk_id: p for p in passages}, **kw)


def healthy_script(text: str) -> PortScript:
    """Four passages in every fresh-visitor collection, every provider healthy. ``text`` is
    each passage's text, with ``{}`` for its id."""
    from theoeval.suites.defaults import recorded

    passages, vector, fts, cohere = [], {}, {}, {}
    for col in recorded()["collections"]:
        ids = [f"{col}-{n}" for n in range(4)]
        passages += [FakePassage(i, col, f"doc-{col}", f"Work {col}", text.format(i), position=10 * n,
                                 chapter_key=f"{col}.{n}") for n, i in enumerate(ids)]
        vector[(col, "query")] = ids
        vector[(col, "hyde")] = ids[::-1]
        fts[col] = ids[:2]
        cohere[col] = {i: round(0.9 - 0.1 * n, 2) for n, i in enumerate(ids)}
    return PortScript.of(passages, vector=vector, fts=fts, cohere=cohere,
                         listwise={p.chunk_id: 0.8 for p in passages},
                         hyde={c: 1 for c in recorded()["collections"]})


def _ids_in(text: str) -> list[str]:
    return _ID.findall(text)


@dataclass
class FakePorts:
    script: PortScript
    calls: list[tuple] = field(default_factory=list)

    def count(self, port: str) -> int:
        return sum(1 for c in self.calls if c[0] == port)

    # --- embed ----------------------------------------------------------------------

    def _embed_client(self):
        ports = self

        async def create(*, input: str, model: str, dimensions: int):
            ports.calls.append(("embed", input))
            if ports.script.embed_error is not None:
                raise ports.script.embed_error
            vec = [0.1 * (i + 1) for i in range(EMBEDDING_DIMS)]
            return SimpleNamespace(
                data=[SimpleNamespace(embedding=vec)],
                usage=SimpleNamespace(prompt_tokens=max(1, len(input) // 4)),
            )

        return SimpleNamespace(embeddings=SimpleNamespace(create=create))

    # --- HyDE ----------------------------------------------------------------------

    async def hyde(self, query, collections, cost_tracker, *, all_bible_genres=False,
                   scopes=None, **_overrides):
        self.calls.append(("hyde", tuple(collections), all_bible_genres))
        if self.script.hyde_error is not None:
            raise self.script.hyde_error
        out: dict[str, list[list[float]]] = {}
        for col in collections:
            n = self.script.hyde.get(col, 0)
            if n:
                out[col] = [[float(i + 2)] * EMBEDDING_DIMS for i in range(n)]
        return out

    # --- vector search ---------------------------------------------------------------

    async def search_vector(self, scope, vec, limit, label, params=None, scores=None):
        col = scope.collection
        self.calls.append(("vector", col, label, limit))
        answer = self.script.vector.get((col, label))
        if answer is None:
            raise NotScripted((col, label))
        if isinstance(answer, BaseException):
            raise answer
        hits = answer[:limit]
        if scores is not None:  # the real search fills it only while tracing; so does this
            scores.update({i: similarity(rank) for rank, i in enumerate(hits, 1)})
        return [self.script.passages[i].vector_row() for i in hits]

    # --- keyword search ----------------------------------------------------------------

    async def fts(self, query, collections, quota, user_id=None, k=None, mode="and",
                  scopes=None):
        self.calls.append(("fts", tuple(collections), k, mode))
        if self.script.fts_error is not None:
            raise self.script.fts_error
        out: dict[str, list[dict]] = {}
        for col in collections:
            ids = self.script.fts.get(col)
            if ids:
                out[col] = [self.script.passages[i].fts_row() for i in ids[:k]]
        return out

    # --- corpus lookup -----------------------------------------------------------------

    def _pool(self):
        ports = self

        class _Conn:
            async def fetch(self, sql, ids):
                ports.calls.append(("positions", tuple(ids)))
                if ports.script.positions_error is not None:
                    raise ports.script.positions_error
                rows = []
                for i in ids:
                    p = ports.script.passages.get(i)
                    if p is None or p.orphan:
                        continue
                    rows.append({
                        "id": i, "position": p.position, "annotation": p.annotation,
                        "chapter_key": p.chapter_key, "unit_label": p.unit_label,
                        "voice": p.voice, "hidden": p.hidden,
                    })
                return rows

        @contextlib.asynccontextmanager
        async def acquire():
            yield _Conn()

        return SimpleNamespace(acquire=acquire)

    # --- Cohere --------------------------------------------------------------------------

    def _cohere_client(self):
        ports = self

        async def rerank(*, model, query, documents, top_n, max_tokens_per_doc):
            ids = [_ids_in(d)[0] for d in documents]
            col = ports.script.passages[ids[0]].collection
            ports.calls.append(("cohere", col, tuple(ids)))
            answer = ports.script.cohere.get(col)
            if answer is None:
                raise NotScripted(("cohere", col))
            if isinstance(answer, BaseException):
                raise answer
            missing = [i for i in ids if i not in answer]
            if missing:
                raise NotScripted(("cohere", col, tuple(missing)))
            results = [SimpleNamespace(index=n, relevance_score=answer[i])
                       for n, i in enumerate(ids)]
            results.sort(key=lambda r: r.relevance_score, reverse=True)
            return SimpleNamespace(
                results=results,
                meta=SimpleNamespace(billed_units=SimpleNamespace(input_tokens=28_000)),
            )

        return SimpleNamespace(rerank=rerank)

    # --- listwise --------------------------------------------------------------------------

    async def call_provider(self, provider, system, user, max_tokens, output_schema):
        from app.rag.steps.llm_rerank.base import ScoreResult

        ids = [_ids_in(json.loads(line)["source_material"])[0]
               for line in user.split("Passages:\n", 1)[1].splitlines()]
        self.calls.append(("listwise", tuple(ids)))
        answer = self.script.listwise
        if isinstance(answer, BaseException):
            raise answer
        if answer == "malformed":
            return ScoreResult('{"results": [', 100, 10)
        if not isinstance(answer, dict):
            raise NotScripted(("listwise", answer))
        missing = [i for i in ids if i not in answer]
        if missing:
            raise NotScripted(("listwise", tuple(missing)))
        payload = {"results": [{"position": n, "score": answer[i]} for n, i in enumerate(ids)]}
        return ScoreResult(json.dumps(payload), 100 * len(ids), 10 * len(ids))

    # --- dedup vectors -----------------------------------------------------------------------

    def _qdrant_client(self):
        ports = self

        async def retrieve(*, collection_name, ids, with_vectors, with_payload):
            ports.calls.append(("dedup_vectors", tuple(sorted(ids))))
            points = []
            for i in ids:
                p = ports.script.passages.get(i)
                if p is not None and p.vector is not None:
                    points.append(SimpleNamespace(id=i, vector=p.vector, payload={}))
            return points

        return SimpleNamespace(retrieve=retrieve)

    # --- attached context ----------------------------------------------------------------------

    async def articles(self, chapter_keys):
        from app.rag.steps.fetch_context import _to_chunk

        if not chapter_keys:  # the real lookup returns before any query, too
            return {}
        self.calls.append(("context", tuple(sorted(chapter_keys))))
        out = {}
        for key, ids in self.script.articles.items():
            if key[1] in chapter_keys:
                out[key] = [_to_chunk({**self.script.passages[i].fts_row(), "chunk_id": i}) for i in ids]
        return out


class _NoThrottle:
    async def acquire(self) -> None:
        return None


class _Unreachable:
    """Stands in for a real client so `is_ready()` holds; any use of it is a bug."""

    def __getattr__(self, name: str):
        raise AssertionError(f"a real client was reached: .{name}")


@contextlib.contextmanager
def fake_ports(script: PortScript) -> Iterator[FakePorts]:
    """Patch every provider port the runner reaches with the script's answers."""
    from app import corpus_schema
    from app.rag import dedup as dedup_core
    from app.rag.steps import (
        embed, fetch_context, fetch_positions, hyde_s25, rerank_cohere, retrieve_fts,
        retrieve_vector,
    )
    from app.rag.steps.llm_rerank import listwise, openai_provider

    ports = FakePorts(script)

    async def _legacy_schema(conn=None):
        return corpus_schema.LEGACY

    listwise_ready = script.listwise != "not_ready"
    with contextlib.ExitStack() as stack:
        patch = stack.enter_context
        patch(mock.patch.object(embed, "_client", ports._embed_client()))
        patch(mock.patch.object(hyde_s25, "run", ports.hyde))
        patch(mock.patch.object(retrieve_vector, "_search_vector", ports.search_vector))
        patch(mock.patch.object(retrieve_fts, "run", ports.fts))
        patch(mock.patch.object(fetch_positions, "get_pool", lambda: ports._pool()))
        patch(mock.patch.object(corpus_schema, "current", _legacy_schema))
        patch(mock.patch.object(rerank_cohere, "_client", ports._cohere_client()))
        patch(mock.patch.object(rerank_cohere, "_rate_limiter", _NoThrottle()))
        patch(mock.patch.object(listwise, "call_provider", ports.call_provider))
        patch(mock.patch.object(
            openai_provider, "_client", _Unreachable() if listwise_ready else None))
        patch(mock.patch.object(dedup_core, "get_qdrant_client", lambda: ports._qdrant_client()))
        patch(mock.patch.object(dedup_core, "read_collection", lambda: "fake"))
        patch(mock.patch.object(fetch_context, "articles", ports.articles))
        yield ports
