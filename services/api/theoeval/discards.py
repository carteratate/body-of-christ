"""The exhaustive diagnostic mode: what a live search never let past its first two cuts.

A normal live run records every passage from the merge on. Three losses come earlier, and are
only named (or not even that) in its records:

- **beyond_depth**: each path (word search, the question's vector, HyDE's vectors) returns
  its best ``k`` passages per collection. Whatever ranked lower was never seen;
- **below_threshold**: vector search returns nothing under a fixed similarity, however few
  passages it has found;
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
- the vector index is approximate. A deeper question can find a passage that belonged in the
  first ``k`` and was missed (``index_miss``).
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
DEFAULT_FACTOR = 3


class ListDepth(Record):
    """How deep one path looked in one collection, in the search and in the probe."""

    KIND: ClassVar[str] = "list_depth"

    collection: str
    path: str  # hyde, query or fts; HyDE's several lists are counted together
    returned: int  # different passages the search got
    deeper: int  # different passages the probe got
    ended: bool  # the probe's list stopped short of its depth: nothing else passes its own rule


class DepthProbe(Record):
    """One attempt's probe: what was asked, and whether its discards are complete."""

    KIND: ClassVar[str] = "depth_probe"

    attempt_id: str
    collected: bool
    reason: str | None = None  # why not, or what is missing
    k: int | None = None
    depth: int | None = None
    lists: tuple[ListDepth, ...] = ()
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


def _ranks(vector: Mapping[str, Any], fts: Mapping[str, Any]) -> dict[tuple[str, str], dict[str, tuple[int, dict]]]:
    """(collection, path) -> passage id -> (best rank, row)."""
    out: dict[tuple[str, str], dict[str, tuple[int, dict]]] = {}
    lists = [(col, p.family, p.rows) for col, paths in vector.items() for p in paths]
    lists += [(col, "fts", rows) for col, rows in fts.items()]
    for col, path, rows in lists:
        best = out.setdefault((col, path), {})
        for rank, row in enumerate(rows, 1):
            pid = str(row["id"])
            if pid not in best or rank < best[pid][0]:
                best[pid] = (rank, row)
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
        try:
            # Its own task: degradations it records, or a trace, never reach the search's.
            return await asyncio.create_task(self._collect({c.chunk_id for cs in merged.values() for c in cs}))
        except Exception as exc:
            logger.warning("discards: the deeper look failed (%s: %s)", type(exc).__name__, exc)
            return {"probe": {"collected": False, "reason": f"the deeper look failed: {type(exc).__name__}"},
                    "discards": []}

    async def _collect(self, merged: set[str]) -> dict[str, Any]:
        from app.rag.steps import degradation, fetch_positions, retrieve_vector
        from app.rag.steps.types import ChunkCandidate

        degradation.begin_degradation_accounting()
        if not self._calls:
            return {"probe": {"collected": False, "reason": "the search retrieved nothing"}, "discards": []}
        shallow = _ranks(self._found("vector"), self._found("fts"))
        k = max(kw["k"] for _, _, kw, _ in self._calls.values())
        deeper: dict[str, Any] = {}
        for name, (real, a, kw, _) in self._calls.items():
            deeper[name] = await real(*a, **{**kw, "k": k * self.factor})
        deep = _ranks(deeper.get("vector", {}), deeper.get("fts", {}))
        floor: dict[tuple[str, str], dict[str, tuple[int, dict]]] = {}
        if "vector" in self._calls:  # once more without the similarity floor, where the floor ended a list
            real, a, kw, _ = self._calls["vector"]
            with mock.patch.object(retrieve_vector, "_QDRANT_SCORE_THRESHOLD", 0.0):
                floorless = _ranks(await real(*a, **{**kw, "k": k * self.factor}), {})
            above = {pid for found in deep.values() for pid in found}
            floor = {key: {pid: hit for pid, hit in found.items() if pid not in above}
                     for key, found in floorless.items() if self._ended(deeper, *key, k * self.factor)}
        problems = [f"{e['stage']} {e.get('scope') or ''}".strip() for e in degradation.event_dicts()]

        seen = {pid for found in shallow.values() for pid in found}
        rows: dict[str, dict] = {}
        ranks: dict[str, dict[str, int]] = {}
        missed: set[str] = set()
        for (col, path), found in [*shallow.items(), *deep.items(), *floor.items()]:
            for pid, (rank, row) in found.items():
                if pid in merged:
                    continue
                rows.setdefault(pid, row)
                ranks.setdefault(pid, {})[path] = rank  # the deeper list is later, and wins
                if pid not in seen and rank <= k and pid in deep.get((col, path), {}):
                    missed.add(pid)
        below = {pid for found in floor.values() for pid in found} - seen
        fields = {f.name for f in dataclasses.fields(ChunkCandidate)} - {"chunk_id", "rrf_score", "position"}
        # No position: the search's own lookup then checks every one against the database, and
        # drops any that is hidden or retired.
        found = [ChunkCandidate(chunk_id=pid, rrf_score=0.0, position=None,
                                **{f: row.get(f) for f in fields}) for pid, row in rows.items()]
        before = len(degradation.event_dicts())
        checked = (await fetch_positions.run({"all": found})).get("all", [])
        failed = [e for e in degradation.event_dicts()[before:] if e["reason"] != "orphaned_candidates"]
        if failed:
            return {"probe": {"collected": False, "reason": "the discards could not be checked against the database"},
                    "discards": []}
        depth = k * self.factor
        return {
            "probe": {
                "collected": True, "k": k, "depth": depth, "not_searchable": len(found) - len(checked),
                "reason": f"not every deeper list was read: {'; '.join(sorted(set(problems)))}" if problems else None,
                "lists": [{"collection": col, "path": path, "returned": len(shallow.get((col, path), {})),
                           "deeper": len(deep.get((col, path), {})),
                           "ended": self._ended(deeper, col, path, depth)}
                          for col, path in sorted({*shallow, *deep})],
            },
            "discards": [{"stage": "fuse" if c.chunk_id in seen else
                          "below_threshold" if c.chunk_id in below else "beyond_depth", "ranks": ranks[c.chunk_id],
                          "index_miss": c.chunk_id in missed, "candidate": dataclasses.asdict(c)}
                         for c in checked],
        }

    def _found(self, name: str) -> Any:
        return self._calls[name][3] if name in self._calls else {}

    @staticmethod
    def _ended(deeper: Mapping[str, Any], col: str, path: str, depth: int) -> bool:
        if path == "fts":
            return len(deeper.get("fts", {}).get(col, ())) < depth
        lists = [p.rows for p in deeper.get("vector", {}).get(col, ()) if p.family == path]
        return all(len(rows) < depth for rows in lists)


def candidates(value: Mapping[str, Any]) -> list[Any]:
    from app.rag.steps.types import ChunkCandidate

    return [ChunkCandidate(**d["candidate"]) for d in value["discards"]]


def records(value: Mapping[str, Any], attempt_id: str,
            passages: Mapping[str, Passage]) -> tuple[DepthProbe, list[DiscardedPassage]]:
    """What :meth:`Probe.collect` returned, as one attempt's records."""
    return (DepthProbe(attempt_id=attempt_id, **value["probe"]),
            [DiscardedPassage(attempt_id=attempt_id, stage=d["stage"], ranks=d["ranks"], index_miss=d["index_miss"],
                              passage=passages[d["candidate"]["chunk_id"]]) for d in value["discards"]])
