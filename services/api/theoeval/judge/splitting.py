"""Fit judge jobs inside the model's context without ever truncating text.

Token counts are estimated conservatively from UTF-8 bytes (``BYTES_PER_TOKEN``, below the
~4 bytes per token English usually takes), so an estimate errs toward splitting. A passage
batch is split between intact passages. A single passage, or a whole set or preference pair,
that cannot fit with its output headroom is unjudgeable: it is recorded as such and blocks
complete scoring, never cut down.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")

BYTES_PER_TOKEN = 3


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text.encode("utf-8")) / BYTES_PER_TOKEN)


@dataclass(frozen=True)
class Budget:
    """The context a job may use. ``context_tokens`` is the model's window; the rest is held
    back. Defaults are deliberately below Opus's window: calibration (plan step 0) picks the
    largest batch that stays reliable."""

    context_tokens: int = 150_000
    fixed_overhead_tokens: int = 4_000  # system prompt, rubric, question, output contract
    output_base_tokens: int = 1_000
    output_per_item_tokens: int = 350
    item_overhead_tokens: int = 60  # tags and attribution line around each passage
    max_batch: int = 10

    def __post_init__(self) -> None:
        if self.max_batch < 1:
            raise ValueError("max_batch is at least 1")

    def cost(self, item_tokens: int) -> int:
        return item_tokens + self.item_overhead_tokens + self.output_per_item_tokens

    @property
    def available(self) -> int:
        return self.context_tokens - self.fixed_overhead_tokens - self.output_base_tokens


@dataclass(frozen=True)
class Split(Generic[T]):
    batches: list[list[T]]
    unjudgeable: list[T]


def split_batches(items: Sequence[T], sizes: Sequence[int], budget: Budget) -> Split[T]:
    """Pack items, in the order given, into batches that fit. ``sizes[i]`` is item i's
    estimated text tokens (passage plus any context). An item too large alone is
    unjudgeable; nothing is ever shortened."""
    if len(items) != len(sizes):
        raise ValueError("one size per item")
    batches: list[list[T]] = []
    unjudgeable: list[T] = []
    current: list[T] = []
    used = 0
    for item, size in zip(items, sizes):
        cost = budget.cost(size)
        if cost > budget.available:
            unjudgeable.append(item)
            continue
        if current and (used + cost > budget.available or len(current) >= budget.max_batch):
            batches.append(current)
            current, used = [], 0
        current.append(item)
        used += cost
    if current:
        batches.append(current)
    return Split(batches, unjudgeable)


def fits_whole(sizes: Sequence[int], budget: Budget) -> bool:
    """Whether a whole set (or both sets of a preference) fits in one request. Sets are never
    split: complementarity needs every card in order."""
    return sum(budget.cost(s) for s in sizes) <= budget.available


def job_tokens(sizes: Sequence[int], budget: Budget) -> int:
    """The tokens a queue reserves before dispatching one job: input plus output headroom.

    Not a hard bound: thinking at high effort is not budgeted separately, so one job can
    exceed it. Actual usage settles the reservation when the CLI reports it."""
    return budget.fixed_overhead_tokens + budget.output_base_tokens + sum(budget.cost(s) for s in sizes)
