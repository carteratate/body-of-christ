"""What a running search tells the page about itself, for the search animation.

`pipeline.py` listens with `reporting`; the steps say what just finished with `report`.
Nothing listens in evaluation or scripts, where a report costs one ContextVar read.

It only watches. A report is a handful of counts, never a passage, and an error in one is
logged and dropped, so no search can fail or change because of it. The page draws what
arrives and waits for the results either way. The kinds and their fields are read by
apps/web/src/lib/search-progress.ts.
"""
from __future__ import annotations

import contextlib
import contextvars
import logging
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any

from app.rag.steps.types import RetrievalPath

logger = logging.getLogger(__name__)

_listener: contextvars.ContextVar[Callable[[dict[str, Any]], None] | None] = (
    contextvars.ContextVar("search_progress", default=None))


@contextlib.contextmanager
def reporting(listener: Callable[[dict[str, Any]], None]) -> Iterator[None]:
    """Everything the block runs, and the tasks it starts, reports to `listener`."""
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


def report(kind: str, counts: Callable[[], dict[str, Any]] | None = None) -> None:
    """`kind` has happened. `counts` is worked out only if someone is listening."""
    listener = _listener.get()
    if listener is None:
        return
    try:
        listener({"kind": kind, **(counts() if counts is not None else {})})
    except Exception:
        logger.warning("search progress: %s was not reported", kind, exc_info=True)


def by_collection(items: Iterable[Any]) -> dict[str, int]:
    return dict(Counter(item.collection for item in items))


def found_by(paths: Sequence[RetrievalPath], keyword: Sequence[Mapping[str, Any]],
             read: Iterable[Any]) -> list[dict[str, Any]]:
    """One collection's passages (`read`), split among the searches that found them.

    Each counts once, for the meaning search that ranked it highest (a tie goes to the
    question, then to the earlier sample passage). Keyword search is credited only with what
    no meaning search found, so the parts add up to the whole.
    """
    question = [p for p in paths if p.family == "query"]
    samples = [p for p in paths if p.family == "hyde"]
    ranks = [{str(row["id"]): rank for rank, row in enumerate(p.rows)} for p in [*question, *samples]]
    kinds = ["question"] * len(question) + ["imagined"] * len(samples) + ["keyword"]
    credit = [0] * len(kinds)
    for passage in read:
        best = min(((rank[passage.chunk_id], n) for n, rank in enumerate(ranks)
                    if passage.chunk_id in rank), default=None)
        credit[-1 if best is None else best[1]] += 1
    return [{"kind": kind, "count": count} for kind, count in zip(kinds, credit, strict=True)]
