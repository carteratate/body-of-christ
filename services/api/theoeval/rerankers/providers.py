"""The rerankers under test: what each is sent, what it answers and what it charges.

Plain HTTP for all of them, so no client library is timed against another. A search is one call per
collection, all at the same time, as production makes them. Nothing here retries, waits or reserves
money: ``study.buy`` does.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

from theoeval.policy import PolicyRefused

MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Reranker:
    name: str
    title: str
    model: str
    url: str
    max_tokens_per_doc: int
    per_unit: Decimal | None = None      # dollars per search unit (100 pieces of up to 500 tokens)
    per_million: Decimal | None = None   # dollars per million tokens, the question counted once per passage
    source: str = ""
    free: str = ""


COHERE_URL, VOYAGE_URL = "https://api.cohere.com/v2/rerank", "https://api.voyageai.com/v1/rerank"
_COHERE_PAGE, _VOYAGE_PAGE = "https://cohere.com/pricing, read 27 Dec 2026", "https://docs.voyageai.com/docs/pricing, read 27 Dec 2026"
TODAY = Reranker("today", "Today (Rerank 4 Pro)", "rerank-v4.0-pro", COHERE_URL, 1_500, per_unit=Decimal("0.0025"),
                 source="Carter's brief; a unit's definition from " + _COHERE_PAGE)
PRO = Reranker("pro", "Rerank 5 Pro", "rerank-v5.0-pro", COHERE_URL, 4_096, per_million=Decimal("0.05"), source=_COHERE_PAGE)
FAST = Reranker("fast", "Rerank 5 Fast", "rerank-v5.0-fast", COHERE_URL, 4_096, per_million=Decimal("0.02"), source=_COHERE_PAGE)
VOYAGE = Reranker("voyage", "Voyage rerank-3", "rerank-3", VOYAGE_URL, 4_096, per_million=Decimal("0.05"), source=_VOYAGE_PAGE,
                  free="the first 200 million tokens")
ALL = {r.name: r for r in (TODAY, PRO, FAST, VOYAGE)}
NEW = (PRO, FAST, VOYAGE)


class Keys(BaseSettings):
    """The one key production does not have. Read from the file, never put in the environment."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    voyage_api_key: str = ""


def key_for(r: Reranker) -> str:
    from app.config import settings

    key = Keys().voyage_api_key if r.url == VOYAGE_URL else settings.cohere_api_key
    if not key:
        raise PolicyRefused(f"no key for {r.title} in services/api/.env")
    return key


def body(r: Reranker, query: str, documents: Sequence[str]) -> dict[str, Any]:
    if r.url == VOYAGE_URL:
        # Voyage has no limit per passage to set (its own is 32,000 tokens). None of ours comes near 4,096.
        if longest := [d for d in documents if len(d) > 3 * r.max_tokens_per_doc]:
            raise PolicyRefused(f"{len(longest)} passages may pass {r.max_tokens_per_doc} tokens, which Voyage would not cut")
        return {"model": r.model, "query": query, "documents": list(documents), "truncation": True}
    return {"model": r.model, "query": query, "documents": list(documents), "top_n": len(documents), "max_tokens_per_doc": r.max_tokens_per_doc}


@dataclass
class Call:
    """One collection's answer."""

    collection: str
    seconds: float = 0.0
    scores: list[float] = field(default_factory=list)   # in the order the passages were sent
    units: float | None = None
    tokens: int | None = None
    billing: dict[str, Any] = field(default_factory=dict)  # what the provider said about it, untouched
    status: int | None = None
    problem: str | None = None

    @property
    def limited(self) -> bool:
        return self.status == 429


def read(r: Reranker, raw: Mapping[str, Any], sent: int) -> tuple[list[float], float | None, int | None, dict[str, Any]]:
    """(scores in sending order, units, tokens, billing). Refuses an answer that does not score every passage once."""
    rows = raw["data"] if r.url == VOYAGE_URL else raw["results"]
    scores = {int(x["index"]): float(x["relevance_score"]) for x in rows}
    if len(rows) != sent or set(scores) != set(range(sent)):
        raise ValueError(f"{len(scores)} of {sent} passages scored")
    said = dict(raw.get("usage") or {}) if r.url == VOYAGE_URL else dict(raw.get("meta") or {})
    if r.url == VOYAGE_URL:
        return [scores[i] for i in range(sent)], None, said.get("total_tokens"), said
    billed = said.get("billed_units") or {}
    tokens = next((billed[k] for k in ("input_tokens", "text_tokens", "total_tokens") if billed.get(k)), None)
    return [scores[i] for i in range(sent)], billed.get("search_units"), None if tokens is None else int(tokens), said


def cost(r: Reranker, call: Call) -> Decimal | None:
    """What the provider's own figures say it cost at the list price; None when they do not say."""
    if r.per_unit is not None:
        return None if call.units is None else Decimal(str(call.units)) * r.per_unit
    assert r.per_million is not None
    return None if call.tokens is None else call.tokens * r.per_million / MILLION


def worst_case(r: Reranker, query: str, documents: Mapping[str, Sequence[str]]) -> Decimal:
    """A token holds at least one byte, whatever the provider's own way of counting."""
    q, total = len(query.encode()) + 16, Decimal(0)
    for docs in documents.values():
        sizes = [len(d.encode()) + 16 for d in docs]
        if r.per_unit is not None:
            total += math.ceil(sum(math.ceil((min(n, r.max_tokens_per_doc) + q) / 500) for n in sizes) / 100) * r.per_unit
        else:
            assert r.per_million is not None
            total += sum(n + q for n in sizes) * r.per_million / MILLION
    return total


class Client:
    """One connection pool per provider, with the defaults production's own client uses."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, keys: Mapping[str, str] | None = None, timeout: float = 60.0) -> None:
        self._transport, self._keys, self._timeout = transport, keys, timeout
        self._http: dict[str, httpx.AsyncClient] = {}

    def _client(self, r: Reranker) -> httpx.AsyncClient:
        if r.url not in self._http:
            key = self._keys[r.url] if self._keys is not None else key_for(r)
            self._http[r.url] = httpx.AsyncClient(headers={"Authorization": f"Bearer {key}"}, timeout=self._timeout, transport=self._transport)
        return self._http[r.url]

    async def _one(self, r: Reranker, query: str, collection: str, documents: Sequence[str]) -> Call:
        out, sent = Call(collection), body(r, query, documents)
        t0 = time.perf_counter()
        try:
            got = await self._client(r).post(r.url, json=sent)
            raw = got.content
            out.seconds, out.status = round(time.perf_counter() - t0, 4), got.status_code
            if got.status_code != 200:
                out.problem = f"HTTP {got.status_code}: {raw[:300].decode('utf-8', 'replace')}"
            else:
                out.scores, out.units, out.tokens, out.billing = read(r, got.json(), len(documents))
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            out.seconds = out.seconds or round(time.perf_counter() - t0, 4)
            out.problem = f"{type(exc).__name__}: {str(exc)[:300]}"
        return out

    async def search(self, r: Reranker, query: str, documents: Mapping[str, Sequence[str]]) -> tuple[list[Call], float]:
        """Every collection at once; and how long the slowest took, from the first request to the last answer."""
        t0 = time.perf_counter()
        calls = await asyncio.gather(*(self._one(r, query, c, d) for c, d in documents.items()))
        return list(calls), round(time.perf_counter() - t0, 4)

    async def close(self) -> None:
        for c in self._http.values():
            await c.aclose()
