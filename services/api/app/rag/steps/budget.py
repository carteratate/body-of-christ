"""Derives how many documents flow through each rerank stage.

Every pool size in the rerank path is computed here rather than hardcoded, so the
number of documents adapts to the strategy actually being run: how many retrieval
paths are active, how many collections the user selected, and their quota.

Cohere reads every candidate retrieval offers, up to `cohere_max_pool` a call: Rerank 5
bills by the token, so there is no billing unit to pack (Rerank 4 had one, and about a
quarter of a wide search's candidates were never read to stay inside it).
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

from app.config import settings

logger = logging.getLogger(__name__)


def estimate_tokens(text: str) -> int:
    """Rough token count for budgeting only.

    Deliberately a heuristic: `tiktoken` is not an API-service dependency and Cohere's
    tokenizer is not `cl100k` anyway. It prices a rerank call only when the response does
    not say what it billed.
    """
    return max(1, len(text) // 4)


def cohere_pool(candidates: int) -> int:
    """How many of a collection's candidates, best first, one Cohere call reads."""
    return min(candidates, settings.cohere_max_pool)


def retrieval_k(pool_target: int, n_paths: int) -> int:
    """Per-strategy retrieval limit.

    Each active retrieval path returns its own ranked list and RRF dedupes across
    them, so the per-path limit shrinks as paths are added: asking 5 paths for 50
    each buys latency for candidates RRF discards. The 1.5 factor is overlap
    headroom — paths agree substantially, so the union is well below the sum.
    """
    if n_paths <= 0:
        return settings.retrieval_k_min
    raw = math.ceil(pool_target / n_paths * 1.5)
    return max(settings.retrieval_k_min, min(settings.retrieval_k_max, raw))


def cohere_keep(quota: int, *, with_llm: bool) -> int:
    """Documents Cohere keeps per collection.

    `both` keeps quota+extra so downstream dedup, per-source caps and the collection
    guarantee have slack; `cohere_only` is terminal, so quota is exactly right.
    """
    return quota + settings.cohere_keep_extra if with_llm else quota


@dataclass(frozen=True)
class TerminalSeats:
    """How many Cohere-ranked candidates per collection reach the listwise call.

    The alternative to production's quota-based keep and fixed global cap (issue
    #235). Seats per collection are `total // collections`, held between `minimum`
    and `maximum`, so a search over few collections looks deeper at little cost: the
    listwise call's latency follows the pool's total size. `total=0` fixes the seats
    at `minimum`. The global cap becomes seats x collections, so it never trims.

    A 2026-10 depth study (20 eval queries, 16 seats per collection) put 13% of the
    listwise ranker's final picks below Cohere's 10th place and 5% below its 13th;
    production's quota+3 keep and 40-seat cap seated 65% of them.
    """

    minimum: int
    total: int = 0
    maximum: int | None = None

    def __post_init__(self) -> None:
        if self.minimum < 1:
            raise ValueError(f"minimum must be >= 1, got {self.minimum}")
        if self.total < 0:
            raise ValueError(f"total must be >= 0, got {self.total}")
        if self.maximum is not None and self.maximum < self.minimum:
            raise ValueError(
                f"maximum ({self.maximum}) must be >= minimum ({self.minimum})"
            )

    def per_collection(self, collections: int) -> int:
        seats = max(self.minimum, self.total // max(collections, 1))
        return seats if self.maximum is None else min(seats, self.maximum)


def llm_pool(
    per_collection_counts: dict[str, int], *, cap: int | None = None,
) -> dict[str, int]:
    """Trim per-collection Cohere keeps to a global listwise budget.

    Returns how many candidates to take from each collection. Every collection that
    contributed anything keeps at least `llm_pool_floor_per_col`, so a strong
    collection cannot crowd a weaker one out of the pool entirely; the remainder is
    allocated largest-first. Listwise attention degrades as the list grows, which is
    why there is a global cap at all rather than simply sending every keep.
    """
    # A collection that contributed nothing must never appear in the allocation —
    # callers index their own candidate lists by these keys.
    contributing = {c: n for c, n in per_collection_counts.items() if n > 0}
    if not contributing:
        return {}

    cap = settings.llm_pool_global_cap if cap is None else cap
    if sum(contributing.values()) <= cap:
        return contributing

    floor = settings.llm_pool_floor_per_col
    allocation = {c: min(floor, n) for c, n in contributing.items()}
    floor_total = sum(allocation.values())

    if floor_total > cap:
        # More collections than the cap can seat at the floor. Honour the cap — it
        # exists because listwise ranking degrades on long lists — and seat the
        # largest contributors first, one slot each. Reachable only if collections
        # are added or the cap lowered, so it is a misconfiguration, not routine.
        logger.warning(
            "budget.llm_pool: %d contributing collections cannot all be seated at "
            "floor=%d within cap=%d; seating the %d largest at 1 slot each",
            len(allocation), floor, cap, cap,
        )
        ordered = sorted(contributing, key=lambda c: contributing[c], reverse=True)
        return {c: 1 for c in ordered[:cap]}

    remaining = cap - floor_total

    # Round-robin the remainder so the cap is distributed evenly rather than
    # exhausted by whichever collection happens to be largest.
    headroom = {c: contributing[c] - allocation[c] for c in allocation}
    while remaining > 0 and any(v > 0 for v in headroom.values()):
        for col in sorted(headroom, key=lambda c: headroom[c], reverse=True):
            if remaining <= 0:
                break
            if headroom[col] <= 0:
                continue
            allocation[col] += 1
            headroom[col] -= 1
            remaining -= 1
    return allocation
