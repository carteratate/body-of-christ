"""One search as a funnel, per collection: what each search path found, then how each later
step narrowed it (Carter, 21 Dec 2026).

Built only from the attempt's StageEvents. The runner's stages are grouped into the parts a
reader knows, and each part keeps the names of the stages in it:

- ``path:<label>``: one list of one retrieval path (meaning, word, sample-answer search, or
  the passages an AI named);
- ``merge``: the lists combined (RRF), and passages search may not show removed;
- ``shortlist``: the top of each collection sent to Cohere;
- ``cohere``: Cohere's reorder and the top few it leaves per collection (``seats`` is that same
  cut in a setup without Cohere);
- ``named``: passages an AI named, added part-way;
- ``ai``: the AI's final pick, with the duplicate check that applies it (the runner records the
  AI's refusals there, as ``below_include_floor``);
- ``limits``: the last limits and guarantees;
- ``shown``: the cards.

A passage is carried from part to part until an event cuts it. One that vanishes with no event
is counted as ``unrecorded``, never given a reason.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from theoeval.records import StageEvent

KEEPS = frozenset({"kept", "added"})
CUTS = frozenset({"dropped", "merged", "not_selected"})
LIMITS = ("source_cap", "collection_guarantee", "min_floor", "quota_cap")
# Stages that move no candidate: context shown with a card, and calls with no passages.
_IGNORED = frozenset({"attach_context", "fetch_context", "explain", "judge", "hyde", "hyde_genre", "embed"})


def is_path(stage: str) -> bool:
    return stage.startswith("retrieve:") or stage == "citations"


def path_key(e: StageEvent) -> str:
    return "path:" + (e.path_label or e.stage.removeprefix("retrieve:"))


def part_of(stage: str, recorded: Iterable[str]) -> str:
    """The funnel part a (non-path) stage belongs to, given every stage the attempt recorded."""
    if stage in ("fuse", "fetch_positions", "eligibility"):
        return "merge"
    if stage == "collection_trim":
        return "shortlist"
    if stage in ("cohere", "seat_trim"):
        return "cohere" if "cohere" in recorded else "seats"
    if stage == "citation_inject":
        return "named"
    if stage == "listwise" or (stage == "dedup" and "listwise" in recorded):
        return "ai"
    if stage == "dedup" or stage in LIMITS:
        return "limits"
    return "shown" if stage == "display" else stage


@dataclass
class Row:
    """What one part did with one passage."""

    passage_id: str
    status: str  # kept | added | cut
    decision: str
    reason: str | None = None
    stage: str | None = None
    input_rank: int | None = None  # its place in the list the part received
    output_rank: int | None = None  # its place in the list the part passed on
    cut_rank: int | None = None  # its place when it was cut
    cutoff: int | None = None
    raw_score: float | None = None
    score_source: str | None = None
    merged_into: str | None = None


@dataclass
class Part:
    key: str
    stages: list[str]
    came_in: int
    rows: list[Row] = field(default_factory=list)
    cutoffs: dict[str, list[int]] = field(default_factory=dict)

    @property
    def out(self) -> list[str]:
        return [r.passage_id for r in self.rows if r.status != "cut"]

    @property
    def cut(self) -> list[str]:
        return [r.passage_id for r in self.rows if r.status == "cut"]


@dataclass
class Funnel:
    paths: list[Part]
    parts: list[Part]
    found_by: dict[str, list[str]]  # passage -> the paths that found it, in path order


def _cutoffs(events: Iterable[StageEvent]) -> dict[str, list[int]]:
    out: dict[str, set[int]] = defaultdict(set)
    for e in events:
        if e.cutoff is not None:
            out[e.stage].add(e.cutoff)
    return {s: sorted(v) for s, v in out.items()}


def _rank(n: int | None) -> tuple[bool, int]:
    return (n is None, n or 0)


def _row(pid: str, events: list[StageEvent], *, was_in: bool, kept: bool) -> Row:
    """One passage's events within one part, in order, as one row."""
    last = events[-1]
    if not kept:
        last = next(e for e in reversed(events) if e.decision in CUTS)
    scored = next((e for e in reversed(events) if e.raw_score is not None), None)
    added = next((e for e in events if e.decision == "added"), None)
    status = "cut" if not kept else "kept" if was_in else "added"
    tell = added if status == "added" and added is not None else last
    return Row(
        passage_id=pid, status=status, decision=tell.decision, reason=tell.reason, stage=tell.stage,
        input_rank=next((e.input_rank for e in events if e.input_rank is not None), None),
        output_rank=next((e.output_rank for e in reversed(events) if e.output_rank is not None), None) if kept else None,
        cut_rank=None if kept else last.input_rank, cutoff=last.cutoff,
        raw_score=scored.raw_score if scored else None, score_source=scored.score_source if scored else None,
        merged_into=last.merged_into if not kept else None)


def build(events: Iterable[StageEvent], *, order: Iterable[StageEvent] | None = None) -> Funnel:
    """The funnel of ``events`` (one attempt, or one collection of it). ``order`` is the whole
    attempt's events, so that every collection gets the same paths and parts even where it had
    nothing left to pass on."""
    evs = sorted((e for e in events if e.decision != "attached" and e.stage not in _IGNORED), key=lambda e: e.stage_seq)
    whole = evs if order is None else sorted(
        (e for e in order if e.decision != "attached" and e.stage not in _IGNORED), key=lambda e: e.stage_seq)
    recorded = {e.stage for e in whole}

    found_by: dict[str, list[str]] = defaultdict(list)
    fused: set[str] = set()
    paths: list[Part] = []
    path_stage = {path_key(e): e.stage for e in whole if is_path(e.stage)}
    # A fixed order, so two setups' lanes line up.
    first = {"path:query": 0, "path:fts": 1}
    for key in sorted(path_stage, key=lambda k: (first.get(k, 2), k)):
        mine = [e for e in evs if is_path(e.stage) and path_key(e) == key]
        by_pid: dict[str, list[StageEvent]] = defaultdict(list)
        for e in mine:
            by_pid[e.passage_id].append(e)
        part = Part(key, [path_stage[key]], came_in=len(by_pid), cutoffs=_cutoffs(mine))
        for pid, pes in by_pid.items():
            kept = any(e.decision in KEEPS for e in pes)
            part.rows.append(_row(pid, pes, was_in=True, kept=kept))
            if kept:
                found_by[pid].append(key)
                if path_stage[key] != "citations":
                    fused.add(pid)
        part.rows.sort(key=lambda r: (r.status == "cut", _rank(r.output_rank), r.passage_id))
        paths.append(part)

    keys: dict[str, list[str]] = {}
    for e in whole:
        if not is_path(e.stage):
            stages = keys.setdefault(part_of(e.stage, recorded), [])
            if e.stage not in stages:
                stages.append(e.stage)
    # Passages an AI named reach the merge only when the merge lists them itself.
    alive: dict[str, None] = dict.fromkeys(p for p in found_by if p in fused or "merge" not in keys)
    parts: list[Part] = []
    for key, stages in keys.items():
        mine = [e for e in evs if e.stage in stages and not is_path(e.stage)]
        part = Part(key, stages, came_in=len(alive), cutoffs=_cutoffs(mine))
        by_pid = defaultdict(list)
        for e in mine:
            by_pid[e.passage_id].append(e)
        survivors: dict[str, None] = {}
        for pid in dict.fromkeys([*alive, *by_pid]):
            pes = by_pid.get(pid)
            if not pes:
                if key == "shown":
                    part.rows.append(Row(pid, "cut", "unrecorded"))
                else:  # the part did not touch it: it goes on as it was
                    part.rows.append(Row(pid, "kept", "kept"))
                    survivors[pid] = None
                continue
            # The last stage to handle it decides; within one stage, any instance that kept it wins.
            last_stage = pes[-1].stage
            kept = any(e.decision in KEEPS for e in pes if e.stage == last_stage)
            if not kept and pid not in alive and not any(e.decision in KEEPS for e in pes):
                # Never a candidate here (a guarantee the stage considered and did not use).
                continue
            part.rows.append(_row(pid, pes, was_in=pid in alive, kept=kept))
            if kept:
                survivors[pid] = None
        part.rows.sort(key=lambda r: (r.status == "cut", _rank(r.output_rank if r.status != "cut" else r.cut_rank),
                                      r.passage_id))
        parts.append(part)
        alive = survivors
    return Funnel(paths, parts, dict(found_by))


def histogram(ids: Iterable[str], grades: Mapping[str, int | None]) -> dict[str, int]:
    h = {str(g): 0 for g in range(5)} | {"unjudged": 0}
    for pid in ids:
        g = grades.get(pid)
        h["unjudged" if g is None else str(g)] += 1
    return h


def summary(f: Funnel, grades: Mapping[str, int | None]) -> dict[str, Any]:
    """The counts the picture is drawn from; the passages come one part at a time."""
    def part(p: Part) -> dict[str, Any]:
        return {"key": p.key, "stages": p.stages, "came_in": p.came_in, "out": len(p.out), "cut": len(p.cut),
                "added": sum(1 for r in p.rows if r.status == "added"),
                "out_grades": histogram(p.out, grades), "cut_grades": histogram(p.cut, grades),
                "reasons": reasons(p)}
    return {"found": len(f.found_by),
            "paths": [{**part(p), "only_here": sum(1 for v in f.found_by.values() if v == [p.key])} for p in f.paths],
            "parts": [part(p) for p in f.parts]}


def reasons(p: Part) -> list[dict[str, Any]]:
    """Why the part cut what it cut, most common first."""
    c = Counter((r.stage, r.decision, r.reason) for r in p.rows if r.status == "cut")
    return [{"stage": s, "decision": d, "reason": why, "count": n}
            for (s, d, why), n in sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))]
