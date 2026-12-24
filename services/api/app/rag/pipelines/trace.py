"""Optional stage tracing: what every narrowing did to every passage, for evaluation.

Off by default. `runner.run(..., trace=StageTrace())` turns it on for one run; the steps
reach the trace through `current()`, which is None otherwise, so with tracing off the
only work a step does for it is one ContextVar read. A traced run must decide exactly
what an untraced one decides: nothing here consumes randomness, mutates a candidate, or
changes an order (`tests/test_theoeval_tracing.py` holds both to master's recorded runs).

The vocabulary is the evaluation platform's (`theoeval.records.STAGES` and
`StageEvent.decision`); `theoeval.trace_adapter` turns a trace into StageEvent records.
This module imports nothing from `theoeval`, which is not in the API image.

A stage instance has an id and the ids of the instances whose output it read, so fusion
names every retrieval path it merged and a global stage names every collection it
gathered. A decision is the first and only thing a stage says about a passage:

- `kept` / `added` with an output rank (added: put in by this stage, with a reason);
- `dropped` with a reason a reader can check against the stage's inputs;
- `merged` into a named representative (dedup's near-duplicates);
- `attached` to a card as context, with its relation (stitching).
"""
from __future__ import annotations

import contextvars
import functools
import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ParamSpec, Protocol

logger = logging.getLogger(__name__)
_P = ParamSpec("_P")


class _Ranked(Protocol):
    chunk_id: str
    collection: str


@dataclass(frozen=True)
class TracedDecision:
    passage_id: str
    decision: str
    collection: str | None = None
    input_rank: int | None = None
    output_rank: int | None = None
    score: float | None = None
    score_source: str | None = None
    reason: str | None = None
    merged_into: str | None = None
    attached_to: str | None = None
    relation: str | None = None
    source_cap: int | None = None
    cutoff: int | None = None


@dataclass
class TracedStage:
    stage: str
    stage_id: str
    parent_ids: tuple[str, ...] = ()
    collection: str | None = None
    path: str | None = None
    path_label: str | None = None
    decisions: list[TracedDecision] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_json(cls, value: dict[str, Any]) -> TracedStage:
        """The inverse of `dataclasses.asdict`, for a captured retrieval's stages."""
        return cls(
            stage=value["stage"], stage_id=value["stage_id"], parent_ids=tuple(value["parent_ids"]),
            collection=value.get("collection"), path=value.get("path"),
            path_label=value.get("path_label"), info=dict(value.get("info") or {}),
            decisions=[TracedDecision(**d) for d in value.get("decisions", [])],
        )


def score_of(item: Any) -> tuple[float | None, str | None]:
    """A candidate's score and where it came from: RRF before reranking, the reranker's
    own `score_source` after."""
    if hasattr(item, "reranker_score"):
        return item.reranker_score, getattr(item, "score_source", None)
    if hasattr(item, "rrf_score"):
        return item.rrf_score, "rrf"
    return None, None


class StageTrace:
    """Collects the stages of one run in execution order."""

    def __init__(self) -> None:
        self.stages: list[TracedStage] = []
        self._counts: dict[str, int] = {}
        # The latest stage instance per collection (None: the run-wide one), so a new
        # stage's parents default to whatever produced its input.
        self._heads: dict[str | None, str] = {}
        # Reasons a step learned for a passage before the stage that drops it is
        # recorded (fetch_positions knows why a row is missing; the runner records
        # the eligibility stage after it returns).
        self._pending: dict[str, dict[str, str]] = {}
        # What a recorder hook raised (`guarded`): the run went on undisturbed.
        self.errors: list[str] = []

    # --- recording ------------------------------------------------------------------

    def open(
        self, stage: str, *, collection: str | None = None,
        parents: Sequence[str] | None = None, path: str | None = None,
        path_label: str | None = None, info: dict[str, Any] | None = None,
        head: bool = True,
    ) -> TracedStage:
        n = self._counts.get(stage, 0)
        self._counts[stage] = n + 1
        suffix = "/".join(x for x in (collection, path_label) if x)
        stage_id = f"{stage}[{suffix}]#{n}" if suffix else f"{stage}#{n}"
        traced = TracedStage(
            stage=stage, stage_id=stage_id,
            parent_ids=tuple(parents) if parents is not None else self._parents(collection),
            collection=collection, path=path, path_label=path_label, info=dict(info or {}),
        )
        self.stages.append(traced)
        if head:
            self._heads[collection] = stage_id
        return traced

    def _parents(self, collection: str | None) -> tuple[str, ...]:
        if collection is not None:
            own = self._heads.get(collection)
            return (own,) if own else tuple(x for x in (self._heads.get(None),) if x)
        if None in self._heads:
            return (self._heads[None],)
        return tuple(v for k, v in self._heads.items() if k is not None)

    def stage_ids(self, stage_prefix: str, collection: str | None) -> tuple[str, ...]:
        return tuple(
            s.stage_id for s in self.stages
            if s.stage.startswith(stage_prefix) and s.collection == collection
        )

    def ranked(
        self, stage: str, items: Iterable[Any], *, collection: str | None = None,
        parents: Sequence[str] | None = None, path: str | None = None,
        path_label: str | None = None, info: dict[str, Any] | None = None,
        scores: Mapping[str, float] | None = None, score_source: str | None = None,
    ) -> TracedStage:
        """A stage that produced a ranked list from nothing it narrowed (retrieval).
        `scores` gives the raw score by passage id when the items carry none (a vector
        list's similarities), with `score_source` naming it."""
        traced = self.open(stage, collection=collection, parents=parents, path=path,
                           path_label=path_label, info=info)
        for rank, item in enumerate(items, 1):
            pid, col = _identity(item)
            score, source = score_of(item)
            if score is None and scores and pid in scores:
                score, source = scores[pid], score_source
            traced.decisions.append(TracedDecision(
                pid, "kept", col, output_rank=rank, score=score, score_source=source))
        return traced

    def narrow(
        self, stage: str, before: Sequence[Any], after: Sequence[Any], *,
        reason: str, collection: str | None = None,
        parents: Sequence[str] | None = None, reasons: dict[str, str] | None = None,
        merged_into: dict[str, str] | None = None, added_reason: str | None = None,
        source_cap: int | None = None, cutoff: int | None = None,
        info: dict[str, Any] | None = None, opaque: bool = False,
    ) -> TracedStage:
        """Compare one stage's input with its output.

        `opaque`: the stage is a model whose omissions have no checkable reason, so a
        missing passage is `not_selected` rather than dropped.

        A passage in the output is kept (or added, when it was not in the input, with
        `added_reason`); one missing from it is dropped with `reasons[id]` or `reason`,
        or merged when `merged_into` names its representative. A passage seen twice in
        the input counts once, at its first rank.
        """
        traced = self.open(stage, collection=collection, parents=parents, info=info)
        in_rank: dict[str, int] = {}
        for rank, item in enumerate(before, 1):
            in_rank.setdefault(_identity(item)[0], rank)
        out_ids: set[str] = set()
        for rank, item in enumerate(after, 1):
            pid, col = _identity(item)
            out_ids.add(pid)
            score, source = score_of(item)
            added = pid not in in_rank
            traced.decisions.append(TracedDecision(
                pid, "added" if added else "kept", col,
                input_rank=in_rank.get(pid), output_rank=rank, score=score,
                score_source=source, reason=(added_reason or reason) if added else None,
                source_cap=source_cap, cutoff=cutoff,
            ))
        seen: set[str] = set()
        for rank, item in enumerate(before, 1):
            pid, col = _identity(item)
            if pid in out_ids or pid in seen:
                continue
            seen.add(pid)
            score, source = score_of(item)
            into = (merged_into or {}).get(pid)
            gone = "merged" if into else "not_selected" if opaque else "dropped"
            traced.decisions.append(TracedDecision(
                pid, gone, col, input_rank=rank,
                score=score, score_source=source,
                reason=None if into or opaque else (reasons or {}).get(pid, reason),
                merged_into=into, source_cap=source_cap, cutoff=cutoff,
            ))
        return traced

    def attach(self, stage: str, card_id: str, collection: str | None, relation: str,
               parts: Iterable[Any], *, parents: Sequence[str] | None = None) -> None:
        if parents is None and None in self._heads:
            # Context attaches to a final result, so it follows the run-wide stages,
            # not the card's collection's last per-collection one.
            parents = (self._heads[None],)
        traced = self.open(stage, collection=collection, parents=parents, head=False)
        for part in parts:
            pid, col = _identity(part)
            traced.decisions.append(TracedDecision(
                pid, "attached", col, attached_to=card_id, relation=relation))

    def adopt(self, stages: Sequence[TracedStage]) -> None:
        """Take stages recorded by another run of the same retrieval (a replayed
        capture) as if this run had recorded them: same ids, counts and heads."""
        for stage in stages:
            self.stages.append(stage)
            n = int(stage.stage_id.rsplit("#", 1)[1]) + 1
            self._counts[stage.stage] = max(self._counts.get(stage.stage, 0), n)
            self._heads[stage.collection] = stage.stage_id

    def note_reason(self, stage: str, passage_id: str, reason: str) -> None:
        self._pending.setdefault(stage, {})[passage_id] = reason

    def pending_reasons(self, stage: str) -> dict[str, str]:
        """The reasons noted for `stage`, cleared so a later instance starts empty."""
        return self._pending.pop(stage, {})

    # --- reading ----------------------------------------------------------------------

    def stage_named(self, stage: str, collection: str | None = None) -> list[TracedStage]:
        return [s for s in self.stages if s.stage == stage
                and (collection is None or s.collection == collection)]


def _identity(item: Any) -> tuple[str, str | None]:
    if isinstance(item, dict):
        return str(item["id"]), item.get("collection")
    return item.chunk_id, getattr(item, "collection", None)


_current: contextvars.ContextVar[StageTrace | None] = contextvars.ContextVar(
    "stage_trace", default=None,
)


def current() -> StageTrace | None:
    """The active run's trace, or None when tracing is off (always, in production)."""
    return _current.get()


def guarded(hook: Callable[_P, None]) -> Callable[_P, None]:
    """A recorder hook that may not change what its step decides: an exception in it
    is noted on the active trace (`StageTrace.errors`) and logged, never raised."""
    @functools.wraps(hook)
    def wrapper(*args: _P.args, **kwargs: _P.kwargs) -> None:
        try:
            hook(*args, **kwargs)
        except Exception as exc:
            logger.warning("stage trace hook %s failed: %r", hook.__name__, exc)
            trace = current()
            if trace is not None:
                trace.errors.append(f"{hook.__name__}: {type(exc).__name__}: {exc}")
    return wrapper


def activate(trace: StageTrace | None) -> contextvars.Token:
    return _current.set(trace)


def deactivate(token: contextvars.Token) -> None:
    _current.reset(token)
