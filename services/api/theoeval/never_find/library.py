"""The library as its vectors see it, read only: every searchable passage with the exact text it was embedded from.

A passage is embedded with its author, title and chapter, and a little of its neighbours. How much depends on the source it was
built from, which only the data pipeline knows, so each known amount is tried until the text matches the fingerprint stored with the vector.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from app.translations import BIBLE_TRANSLATION, document_clause
from theoeval.artifacts import ArtifactError
from theoeval.model_comparison.answers import Store
from theoeval.never_find import EXPERIMENT

OVERLAPS = (200, 0, 250, 300, 120)  # the data pipeline's, before and after
OURS = "openai"
DIMS = 1536
_MARKER = re.compile(r"\{\{v:\d+\}\}\s*")
ROWS = f"""SELECT c.id::text AS id, d.id::text AS document_id, d.collection, d.title, c.chapter_key, c.chapter_label, c.content, c.position
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL{document_clause(BIBLE_TRANSLATION)} ORDER BY d.id, c.position, c.id"""


CATALOGUE = f"""SELECT c.id::text AS id, d.id::text AS document_id, d.collection, d.title, coalesce(d.author, '') AS author, coalesce(c.reference, '') AS reference,
    c.chapter_key, coalesce(c.chapter_label, '') AS chapter_label, coalesce(c.unit_label, '') AS unit_label, c.position, d.genre, d.issuer, d.reader_access, c.content
    FROM chunks c JOIN documents d ON d.id = c.document_id
    WHERE c.searchable AND c.retired_at IS NULL AND d.retired_at IS NULL{document_clause(BIBLE_TRANSLATION)}"""


def folder(home: Path | None = None) -> Path:
    return Store(EXPERIMENT, home).folder / "library"


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def embedded_text(rows: Sequence[dict[str, Any]], n: int, author: str | None, overlap: int) -> str:
    """What the data pipeline embeds for the ``n``-th of a document's searchable passages."""
    row = rows[n]
    parts = [f"{author + ' — ' if author else ''}{row['title']}, {row['chapter_label']}"]
    if overlap and n and rows[n - 1]["chapter_key"] == row["chapter_key"]:
        parts.append(rows[n - 1]["content"][-overlap:])
    parts.append(row["content"])
    if overlap and n + 1 < len(rows) and rows[n + 1]["chapter_key"] == row["chapter_key"]:
        parts.append(rows[n + 1]["content"][:overlap])
    return _MARKER.sub("", " ".join(parts).strip())


def match(rows: Sequence[dict[str, Any]], n: int, author: str | None, wanted: str) -> str | None:
    return next((t for o in OVERLAPS if fingerprint(t := embedded_text(rows, n, author, o)) == wanted), None)


async def build(home: Path | None = None) -> dict[str, int]:
    """Save every passage's embedded text and our own vector for it."""
    from app.db import get_pool
    from app.rag.qdrant_client import get_qdrant_client, read_collection

    pool, client = get_pool(), get_qdrant_client()
    assert pool is not None and client is not None
    async with pool.acquire() as conn, conn.transaction(readonly=True):
        rows = [dict(r) for r in await conn.fetch(ROWS)]
    points: dict[str, tuple[dict[str, Any], np.ndarray]] = {}  # compact: a vector as a list of numbers takes six times the memory
    gate = asyncio.Semaphore(6)

    async def fetch(ids: list[str]) -> None:
        async with gate:
            got = await client.retrieve(read_collection(), ids=ids, with_vectors=True, with_payload=["author", "embed_sha256"])
        points.update({str(p.id): (p.payload or {}, np.asarray(p.vector, dtype=np.float32)) for p in got})

    wanted = [r["id"] for r in rows]
    await asyncio.gather(*(fetch(wanted[n:n + 500]) for n in range(0, len(wanted), 500)))
    by_document: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_document.setdefault(r["document_id"], []).append(r)
    out, vectors, unmatched, absent = [], [], 0, 0
    for mine in by_document.values():
        for n, r in enumerate(mine):
            if r["id"] not in points:
                absent += 1
                continue
            payload, vector = points.pop(r["id"])
            author = payload.get("author")
            text = match(mine, n, author, payload.get("embed_sha256") or "")
            if text is None:
                unmatched += 1
                text = embedded_text(mine, n, author, OVERLAPS[0])
            out.append({"id": r["id"], "collection": r["collection"], "text": text})
            vectors.append(vector)
    folder(home).mkdir(parents=True, exist_ok=True)
    with (folder(home) / "passages.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    save(OURS, np.stack(vectors), home)
    return {"passages": len(out), "text not matched": unmatched, "no vector": absent, "characters": sum(len(r["text"]) for r in out)}


async def catalogue(home: Path | None = None) -> int:
    """Save what a reader could see of every passage, in the same order: the hunt reads this, never the database."""
    from app.db import get_pool

    pool = get_pool()
    assert pool is not None
    async with pool.acquire() as conn, conn.transaction(readonly=True):
        got = {r["id"]: dict(r) for r in await conn.fetch(CATALOGUE)}
    order = [r["id"] for r in passages(home)]
    if gone := [i for i in order if i not in got]:
        raise ArtifactError(f"{len(gone)} passages left the library since its text was saved; build it again")
    with (folder(home) / "catalogue.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(got[i], ensure_ascii=False) + "\n" for i in order)
    return len(order)


def passages(home: Path | None = None) -> list[dict[str, str]]:
    with (folder(home) / "passages.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def vectors_path(model: str, home: Path | None = None) -> Path:
    return folder(home) / f"{model}.npy"


def save(model: str, vectors: np.ndarray, home: Path | None = None) -> None:
    norm = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.isfinite(vectors).all() or (norm == 0).any():
        raise ArtifactError(f"{model}: a vector is empty or broken")
    np.save(vectors_path(model, home), (vectors / norm).astype(np.float32))


def vectors(model: str, home: Path | None = None) -> np.ndarray:
    return np.load(vectors_path(model, home), mmap_mode="r")


def closest(matrix: np.ndarray, rows: np.ndarray, query: np.ndarray, k: int) -> list[tuple[int, float]]:
    """The ``k`` rows nearest the query among ``rows``, exactly, nearest first."""
    scores = (matrix @ (query / np.linalg.norm(query)).astype(matrix.dtype))[rows]  # picking rows first would copy the whole file
    top = np.argsort(-scores, kind="stable")[:k]
    return [(int(rows[i]), float(scores[i])) for i in top]


def batches(texts: Sequence[str], most: int, characters: int) -> Iterator[tuple[int, list[str]]]:
    start, size = 0, 0
    for n, t in enumerate(texts):
        if n > start and (n - start == most or size + len(t) > characters):
            yield start, list(texts[start:n])
            start, size = n, 0
        size += len(t)
    if start < len(texts):
        yield start, list(texts[start:])
