"""The exhaustive diagnostic mode: what a live search never let past its first two cuts.

A normal live run records every passage from the merge on. Three losses come earlier, and are
only named (or not even that) in its records:

- **beyond_depth**: each path (word search, the question's vector, HyDE's vectors) returns
  its best ``k`` passages per collection. Whatever ranked lower was never seen;
- **below_threshold**: ranked within a vector search's best ``k``, but under its fixed
  similarity floor, so that list came back short;
- **fuse**: passages a path did return, but reciprocal rank fusion left out of the pool.

With the mode on (``plan``/``run --exhaustive N``), :class:`Probe` remembers what the search
asked each path and what came back. **After the search has finished and been recorded**, it
asks the same questions again ``N`` times deeper and keeps every passage of each kind, with
its text, rank and path. The search itself is untouched: same calls, same results, same
timing. The deeper questions reuse the vectors already bought, so they cost nothing; they
are extra reads of the live vector index and database.

They are kept apart from the run's passages and stage events (``discards.jsonl`` and
``depth_probes.jsonl``), so scores, pools and views are the same with the mode on or off.
``theoeval.judge.losses`` samples them for judging, beside the later stages' cuts.

Limits, stated wherever a figure is reported:

- it sees ``N`` times as deep, not the whole corpus (``ListDepth.ended`` says when a path ran
  out before that, which means nothing is left below);
- word search returns only passages that match the words, at any depth;
- the vector index is approximate. A deeper question can find a passage that belonged in a full
  list's first ``k`` and was missed (``index_miss``; it counts as ``beyond_depth``).

A probe is whole or nothing: if any deeper list could not be read, it is tried once more, and
then the attempt says its discards were not collected.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, ClassVar, Literal
from unittest import mock

from theoeval.artifacts import register_append_only
from theoeval.records import Passage, Record

logger = logging.getLogger(__name__)

EarlyStage = Literal["beyond_depth", "below_threshold", "fuse"]
VERSION = 1  # of what :meth:`Probe.collect` returns; a cached value of another version is not used


class ListDepth(Record):
    """How deep one path looked in one collection, in the search and in the probe."""

    KIND: ClassVar[str] = "list_depth"

    collection: str
    path: str  # hyde, query or fts; HyDE's several lists are counted together
    returned: int  # different passages the search got
    deeper: int  # different passages the probe got
    ended: bool  # the probe's lists stopped short of its depth: nothing is left below them


class DepthProbe(Record):
    """One attempt's probe: what was asked, and whether its discards are complete."""

    KIND: ClassVar[str] = "depth_probe"

    attempt_id: str
    collected: bool
    reason: str | None = None  # why not, or what is missing
    k: int | None = None
    depth: int | None = None
    lists: tuple[ListDepth, ...] = ()
    same_as: str | None = None  # an attempt of this run that replayed the same retrieval: its discards are these
    not_searchable: int = 0  # found, but hidden or retired in the database: never kept


class DiscardedPassage(Record):
    """A passage the search lost before the merge's output, with the facts to judge it by."""

    KIND: ClassVar[str] = "discarded_passage"

    attempt_id: str
    stage: EarlyStage
    passage: Passage
    ranks: dict[str, int]  # path -> its best rank there (1 is best), in the deepest list that has it
    index_miss: bool = False


register_append_only(DepthProbe, "depth_probes.jsonl")
register_append_only(DiscardedPassage, "discards.jsonl")


class Incomplete(RuntimeError):
    """A list the search asked for did not come back, in the search or in the deeper look."""


# (collection, path, n) -> passage ids and rows in rank order; n tells HyDE's lists apart.
Lists = dict[tuple[str, str, int], list[dict]]


def _lists(vector: Mapping[str, Any], fts: Mapping[str, Any], calls: Mapping[str, Any]) -> Lists:
    """Every list the calls asked for. The steps drop a list that failed; here that is an error,
    because a missing list must never read as an empty one."""
    out: Lists = {}
    if "vector" in calls:
        _, (query_vec, hyde_vecs, collections, *_), kw, _ = calls["vector"]
        for col in collections:
            asked = [("hyde", n) for n in range(len(hyde_vecs.get(col, [])))]
            if query_vec is not None and kw.get("query_path", True):
                asked.append(("query", 0))
            got = vector.get(col, [])
            if len(got) != len(asked):
                raise Incomplete(f"vector search of {col}")
            out.update({(col, path, n): found.rows for (path, n), found in zip(asked, got)})
    if "fts" in calls:
        for col in calls["fts"][1][1]:
            out[col, "fts", 0] = fts.get(col, [])  # a failure is caught by its recorded degradation
    return out


class Probe:
    """Watches one search's retrieval, then looks deeper once it is over."""

    def __init__(self, factor: int) -> None:
        if factor < 2:
            raise ValueError("an exhaustive probe looks at least twice as deep as the search")
        self.factor = factor
        self._calls: dict[str, tuple[Any, tuple, dict, Any]] = {}

    @contextlib.contextmanager
    def watching(self) -> Iterator[Probe]:
        """Remember the retrieval calls made inside, and their answers. Changes neither."""
        from app.rag.steps import retrieve_fts, retrieve_vector

        def watch(name: str, real: Any) -> Any:
            async def run(*a: Any, **kw: Any) -> Any:
                found = await real(*a, **kw)
                self._calls[name] = (real, a, kw, found)
                return found
            return run

        with (mock.patch.object(retrieve_vector, "run", watch("vector", retrieve_vector.run)),
              mock.patch.object(retrieve_fts, "run", watch("fts", retrieve_fts.run))):
            yield self

    async def collect(self, merged: Mapping[str, Iterable[Any]]) -> dict[str, Any]:
        """The discards of the watched search, whose merge passed on ``merged``, as plain data
        (:func:`records` turns it into records, and the stage cache keeps it for replays).
        Never raises: a probe that fails says so."""
        ids = {c.chunk_id for cs in merged.values() for c in cs}
        why = ""
        for _ in range(2):
            try:
                # Its own task: degradations it records, or a trace, never reach the search's.
                return await asyncio.create_task(self._collect(ids))
            except Exception as exc:
                why = f"{type(exc).__name__}: {exc}" if isinstance(exc, Incomplete) else type(exc).__name__
                logger.warning("discards: the deeper look failed (%s: %s)", type(exc).__name__, exc)
        return nothing(f"the deeper look failed ({why})")

    async def _collect(self, merged: set[str]) -> dict[str, Any]:
        from app.rag.steps import degradation, fetch_positions, retrieve_vector
        from app.rag.steps.types import ChunkCandidate

        degradation.begin_degradation_accounting()
        if not self._calls:
            return nothing("the search retrieved nothing")
        shallow = _lists(self._found("vector"), self._found("fts"), self._calls)
        k = max(kw["k"] for _, _, kw, _ in self._calls.values())
        depth = k * self.factor
        found: dict[str, Any] = {}
        # Without the similarity floor: what it held back is told apart by rank, below.
        with mock.patch.object(retrieve_vector, "_QDRANT_SCORE_THRESHOLD", 0.0):
            for name, (real, a, kw, _) in self._calls.items():
                found[name] = await real(*a, **{**kw, "k": depth})
        if events := degradation.event_dicts():
            raise Incomplete("; ".join(sorted({f"{e['stage']} {e.get('scope') or ''}".strip() for e in events})))
        deep = _lists(found.get("vector", {}), found.get("fts", {}), self._calls)

        seen = {str(row["id"]) for rows in shallow.values() for row in rows}
        rows: dict[str, dict] = {}
        ranks: dict[str, dict[str, int]] = {}
        floored: set[str] = set()
        missed: set[str] = set()
        for lists in (deep, shallow):  # the deeper rank wins; a shallow one stands in where it has none
            for (col, path, n), hits in lists.items():
                for rank, row in enumerate(hits, 1):
                    pid = str(row["id"])
                    if pid in merged:
                        continue
                    rows.setdefault(pid, row)
                    if lists is deep:
                        at = ranks.setdefault(pid, {})
                        at[path] = min(rank, at.get(path, rank))
                        if path != "fts" and rank <= k and pid not in seen:
                            short = len(shallow[col, path, n]) < k
                            (floored if short else missed).add(pid)
                    elif path not in ranks.setdefault(pid, {}):
                        ranks[pid][path] = rank
        fields = {f.name for f in dataclasses.fields(ChunkCandidate)} - {"chunk_id", "rrf_score", "position"}
        # No position: the search's own lookup then checks every one against the database, and
        # drops any that is hidden or retired.
        every = [ChunkCandidate(chunk_id=pid, rrf_score=0.0, position=None,
                                **{f: row.get(f) for f in fields}) for pid, row in rows.items()]
        checked = (await fetch_positions.run({"all": every})).get("all", [])
        if any(e["reason"] != "orphaned_candidates" for e in degradation.event_dicts()):
            raise Incomplete("the check against the database")

        def sizes(lists: Lists, col: str, path: str) -> list[int]:
            return [len(hits) for (c, p, _), hits in lists.items() if (c, p) == (col, path)]

        def unique(lists: Lists, col: str, path: str) -> int:
            return len({str(r["id"]) for (c, p, _), hits in lists.items() if (c, p) == (col, path) for r in hits})
        return {
            "version": VERSION,
            "probe": {
                "collected": True, "k": k, "depth": depth, "not_searchable": len(every) - len(checked),
                "lists": [{"collection": col, "path": path, "returned": unique(shallow, col, path),
                           "deeper": unique(deep, col, path),
                           "ended": all(size < depth for size in sizes(deep, col, path))}
                          for col, path in sorted({(c, p) for c, p, _ in deep})],
            },
            "discards": [{"stage": "fuse" if c.chunk_id in seen else
                          "below_threshold" if c.chunk_id in floored else "beyond_depth",
                          "ranks": ranks[c.chunk_id], "index_miss": c.chunk_id in missed - floored,
                          "candidate": dataclasses.asdict(c)} for c in checked],
        }

    def _found(self, name: str) -> Any:
        return self._calls[name][3] if name in self._calls else {}


def nothing(reason: str) -> dict[str, Any]:
    return {"version": VERSION, "probe": {"collected": False, "reason": reason}, "discards": []}


def candidates(value: Mapping[str, Any]) -> list[Any]:
    from app.rag.steps.types import ChunkCandidate

    return [ChunkCandidate(**d["candidate"]) for d in value["discards"]]


def records(value: Mapping[str, Any], attempt_id: str,
            passages: Mapping[str, Passage]) -> tuple[DepthProbe, list[DiscardedPassage]]:
    """What :meth:`Probe.collect` returned, as one attempt's records."""
    return (DepthProbe(attempt_id=attempt_id, **value["probe"]),
            [DiscardedPassage(attempt_id=attempt_id, stage=d["stage"], ranks=d["ranks"], index_miss=d["index_miss"],
                              passage=passages[d["candidate"]["chunk_id"]]) for d in value["discards"]])
