"""The two embedding models under test: what is sent, what it may cost, and vectors saved batch by batch.

Every batch is held against the cap before it is sent and settled at the provider's own token count, at the list price
(Voyage's first 200 million tokens are free, so its real bill is lower). A batch already saved is never bought again.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from theoeval.artifacts import ArtifactError
from theoeval.hashing import sha256
from theoeval.model_comparison.answers import Store
from theoeval.never_find import EXPERIMENT, library
from theoeval.policy import PolicyRefused, SpendPolicy

CAP = Decimal("14")
MILLION = Decimal(1_000_000)
TRIES = 6


@dataclass(frozen=True)
class Embedder:
    name: str
    title: str
    model: str
    url: str
    dims: int
    most: int            # texts a request
    characters: int      # characters a request, well inside the provider's token limit
    every: float         # seconds between requests, inside the provider's rate limit
    query: str
    document: str
    per_million: Decimal = Decimal("0.12")


COHERE = Embedder("cohere", "Cohere Embed 5 Pro", "embed-v5.0-pro", "https://api.cohere.com/v2/embed", 1536, 96, 400_000, 3.0, "search_query", "search_document")
VOYAGE = Embedder("voyage", "Voyage 4 Large", "voyage-4-large", "https://api.voyageai.com/v1/embeddings", 1024, 1000, 200_000, 1.5, "query", "document")
ALL = {e.name: e for e in (COHERE, VOYAGE)}


def key_for(e: Embedder) -> str:
    from app.config import settings
    from theoeval.rerankers.providers import Keys

    key = Keys().voyage_api_key if e is VOYAGE else settings.cohere_api_key
    if not key:
        raise PolicyRefused(f"no key for {e.title} in services/api/.env")
    return key


def body(e: Embedder, texts: Sequence[str], kind: str) -> dict[str, Any]:
    if e is VOYAGE:
        return {"model": e.model, "input": list(texts), "input_type": kind, "output_dimension": e.dims, "truncation": False}
    return {"model": e.model, "texts": list(texts), "input_type": kind, "output_dimension": e.dims, "embedding_types": ["float"], "truncate": "NONE"}


def read(e: Embedder, raw: Mapping[str, Any], sent: int) -> tuple[np.ndarray, int]:
    """The vectors in sending order, and the tokens billed."""
    if e is VOYAGE:
        rows = [r["embedding"] for r in sorted(raw["data"], key=lambda r: r["index"])]
        tokens = raw["usage"]["total_tokens"]
    else:
        rows, tokens = raw["embeddings"]["float"], raw["meta"]["billed_units"]["input_tokens"]
    got = np.asarray(rows, dtype=np.float32)
    if got.shape != (sent, e.dims):
        raise ArtifactError(f"{e.title} returned {got.shape} for {sent} texts of {e.dims} numbers")
    return got, int(tokens)


def cost(e: Embedder, tokens: int) -> Decimal:
    return tokens * e.per_million / MILLION


def worst_case(e: Embedder, texts: Sequence[str]) -> Decimal:
    """A token holds at least one byte."""
    return cost(e, sum(len(t.encode()) + 16 for t in texts))


class Buyer:
    """One connection, one ledger."""

    def __init__(self, store: Store, policy: SpendPolicy, transport: httpx.AsyncBaseTransport | None = None, keys: Mapping[str, str] | None = None,
                 wait: Callable[[float], Any] = asyncio.sleep) -> None:
        self.store, self.policy, self.keys, self.wait = store, policy, keys, wait
        self.http = httpx.AsyncClient(timeout=120.0, transport=transport)

    async def embed(self, e: Embedder, texts: Sequence[str], kind: str, label: str) -> np.ndarray:
        key = self.keys[e.name] if self.keys is not None else key_for(e)
        problem = ""
        for n in range(TRIES):
            held, name = self.policy.reserve(worst_case(e, texts)), f"{label}:{time.time_ns()}"
            self.store.log(id=name, state="reserved", usd=str(held))
            try:
                r = await self.http.post(e.url, headers={"Authorization": f"Bearer {key}"}, json=body(e, texts, kind))
            except httpx.HTTPError as exc:  # it may have been charged: its worst case stays in the ledger
                self.policy.settle(held, held)
                problem = type(exc).__name__
            else:
                if r.status_code == 200:
                    raw = r.json()
                    vectors, tokens = read(e, raw, len(texts))
                    self.store.log(id=name, state="settled", usd=str(cost(e, tokens)), known=True)
                    self.policy.settle(held, cost(e, tokens))
                    return vectors
                self.store.log(id=name, state="settled", usd="0", known=False)
                self.policy.settle(held, Decimal(0))
                problem = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code not in (408, 429) and r.status_code < 500:
                    raise ArtifactError(f"{e.title}: {problem}")
            await self.wait(min(60.0, 5.0 * 2**n))
        raise ArtifactError(f"{e.title}: {TRIES} tries failed, last {problem}")


def policy_for(store: Store, authorized_by: str, cap_usd: Decimal = CAP) -> SpendPolicy:
    if cap_usd > CAP:
        raise PolicyRefused(f"Experiment 018 may spend ${CAP}; ${cap_usd} is more")
    policy = SpendPolicy("paid", cap_usd, authorized_by)
    policy._spent = store.spent()
    return policy


async def buy(e: Embedder, buyer: Buyer, collections: Sequence[str] | None = None, home: Path | None = None, say: Callable[[str], None] = print) -> None:
    """Every batch of these collections not saved yet, a few at a time."""
    rows = [r for r in library.passages(home) if collections is None or r["collection"] in collections]
    folder = library.folder(home) / "parts" / e.name
    folder.mkdir(parents=True, exist_ok=True)
    by: dict[str, list[dict[str, str]]] = {}
    for r in rows:
        by.setdefault(r["collection"], []).append(r)
    todo = []
    for col, mine in sorted(by.items(), key=lambda kv: len(kv[1])):
        for start, texts in library.batches([r["text"] for r in mine], e.most, e.characters):
            name = sha256(json.dumps([e.model, e.dims, *texts], ensure_ascii=False))[:24]
            if not (folder / f"{name}.npz").exists():
                todo.append((name, [r["id"] for r in mine[start:start + len(texts)]], texts, col))
    say(f"{e.title}: {len(todo)} requests to make")
    gate, done, last = asyncio.Semaphore(6), 0, time.monotonic() - e.every

    async def one(name: str, ids: list[str], texts: list[str], col: str) -> None:
        nonlocal done
        try:
            got = await buyer.embed(e, texts, e.document, f"{e.name}:{name}")
            partial = folder / f"{name}.partial.npz"
            np.savez(partial, ids=np.asarray(ids), vectors=got)
            partial.rename(folder / f"{name}.npz")
        finally:
            gate.release()
        done += 1
        if done % 50 == 0 or done == len(todo):
            say(f"{e.title}: {done} of {len(todo)} ({col}), ${buyer.policy.spent:.2f} spent in all")

    async with asyncio.TaskGroup() as tasks:
        for job in todo:
            await gate.acquire()
            await buyer.wait(max(0.0, last + e.every - time.monotonic()))
            last = time.monotonic()
            tasks.create_task(one(*job))


def gather(e: Embedder, home: Path | None = None, collections: Sequence[str] | None = None) -> tuple[list[str], np.ndarray]:
    """The saved vectors of these collections, in the library's order."""
    ids = [r["id"] for r in library.passages(home) if collections is None or r["collection"] in collections]
    at, out, seen = {i: n for n, i in enumerate(ids)}, np.zeros((len(ids), e.dims), dtype=np.float32), 0
    for part in sorted((library.folder(home) / "parts" / e.name).glob("*.npz")):
        if part.name.endswith(".partial.npz"):
            continue
        with np.load(part) as got:
            for i, v in zip(got["ids"].tolist(), got["vectors"], strict=True):
                if i in at:
                    out[at[i]], seen = v, seen + 1
    missing = int((~out.any(axis=1)).sum())
    if missing:
        raise ArtifactError(f"{e.title}: {missing} of {len(ids)} passages have no vector yet")
    return ids, out


def store(home: Path | None = None) -> Store:
    return Store(EXPERIMENT, home)
