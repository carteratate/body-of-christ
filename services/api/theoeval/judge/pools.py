"""Versioned judgment pools (plan #686, "Pooling and reliability").

A pool is the union, for each case, of every candidate any arm, stage or repetition saw.
Exact equivalents (same subject hash: same text, judge-visible facts and context) are
merged with all their provenance kept; nothing is merged on similarity, so two translations
of one witness stay two entries. A pool version is frozen once written. New discoveries go
into a new version that keeps every earlier entry, and every compared arm is rescored
against the same version.

Pools span runs, so they live beside runs, not inside one:

    $THEOEVAL_HOME/pools/<name>/v<version>.json    written once, atomically

:class:`PoolGrades` reads grades for a pool. A passage the pool does not hold, or one with
no valid judgment yet, is :data:`UNKNOWN`, never grade 0: recall is "against known judged
evidence", and scoring must treat unknown as missing.
"""

from __future__ import annotations

import json
import os
import statistics
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from theoeval.artifacts import ArtifactError, check_version, default_home
from theoeval.calibration.sources import EARLY_STAGES
from theoeval.hashing import passage_subject_hash, sha256
from theoeval.records import ContextVariant, Judgment, Passage, Record, StageEvent

_NAME_OK = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-_.")


class Provenance(BaseModel):
    """Where a pool entry was seen: one stage event of one attempt."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str
    attempt_id: str
    arm_id: str | None = None
    stage: str
    passage_id: str
    displayed: bool = False


class PoolEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    subject_hash: str  # the raw subject (passage without attached context)
    # The representative, with context_sha256 cleared: equivalents share every judge-visible
    # fact. Each distinct attached context a sighting showed is in ``contexts``; each one is
    # a separate displayed-variant subject.
    passage: Passage
    contexts: tuple[str, ...] = ()
    provenance: tuple[Provenance, ...]

    def displayed(self) -> list[Passage]:
        return [self.passage.model_copy(update={"context_sha256": c}) for c in self.contexts]


class Pool(Record):
    KIND: ClassVar[str] = "pool"

    name: str
    version: int
    parent_version: int | None = None
    created_at: datetime
    entries: tuple[PoolEntry, ...]

    @model_validator(mode="after")
    def _shape(self) -> Pool:
        if not self.name or set(self.name) - _NAME_OK:
            raise ValueError(f"bad pool name {self.name!r}")
        if self.version < 1 or (self.parent_version is not None and self.parent_version >= self.version):
            raise ValueError("versions start at 1 and grow")
        keys = [(e.case_id, e.subject_hash) for e in self.entries]
        if len(keys) != len(set(keys)):
            raise ValueError("a pool holds each subject once per case")
        for e in self.entries:
            if e.passage.context_sha256 is not None:
                raise ValueError("a pool entry's representative is the raw passage; contexts go in contexts")
            if passage_subject_hash(e.passage) != e.subject_hash:
                raise ValueError("a pool entry's subject hash does not match its passage")
        return self

    @property
    def digest(self) -> str:
        return sha256(json.dumps(sorted(f"{e.case_id}:{e.subject_hash}" for e in self.entries)))

    def subjects(self, case_id: str) -> set[str]:
        return {e.subject_hash for e in self.entries if e.case_id == case_id}


@dataclass(frozen=True)
class Candidate:
    """One sighting of a passage, for building a pool."""

    case_id: str
    passage: Passage
    provenance: Provenance


def candidates_from_run(
    run_id: str,
    case_of_attempt: dict[str, str],
    arm_of_attempt: dict[str, str],
    events: Iterable[StageEvent],
    passages: dict[str, Passage],
) -> list[Candidate]:
    """Every passage any stage of the run saw, with its sighting. Attached context is shown
    with a card but is not a candidate, so it is left out; so is one the merge cut, which a live
    run names in its events but does not record."""
    out = []
    for e in events:
        if e.decision == "attached" or e.attempt_id not in case_of_attempt:
            continue
        if e.passage_id not in passages and e.stage in EARLY_STAGES:
            continue  # a live run records only what the merge passed on (theoeval.live)
        out.append(Candidate(
            case_id=case_of_attempt[e.attempt_id],
            passage=passages[e.passage_id],
            provenance=Provenance(
                run_id=run_id, attempt_id=e.attempt_id, arm_id=arm_of_attempt.get(e.attempt_id),
                stage=e.stage, passage_id=e.passage_id,
                displayed=e.stage == "display" and e.decision in ("kept", "added"),
            ),
        ))
    return out


def _merge(entries: dict[tuple[str, str], PoolEntry], cands: Iterable[Candidate]) -> None:
    for c in cands:
        raw = c.passage.model_copy(update={"context_sha256": None})
        key = (c.case_id, passage_subject_hash(raw))
        ctx = (c.passage.context_sha256,) if c.passage.context_sha256 else ()
        old = entries.get(key)
        if old is None:
            entries[key] = PoolEntry(case_id=c.case_id, subject_hash=key[1], passage=raw, contexts=ctx, provenance=(c.provenance,))
            continue
        contexts = old.contexts + tuple(x for x in ctx if x not in old.contexts)
        provenance = old.provenance if c.provenance in old.provenance else (*old.provenance, c.provenance)
        if contexts != old.contexts or provenance != old.provenance:
            entries[key] = old.model_copy(update={"contexts": contexts, "provenance": provenance})


def build_pool(name: str, candidates: Iterable[Candidate], *, created_at: datetime) -> Pool:
    entries: dict[tuple[str, str], PoolEntry] = {}
    _merge(entries, candidates)
    return Pool(name=name, version=1, created_at=created_at, entries=tuple(entries.values()))


def extend_pool(pool: Pool, candidates: Iterable[Candidate], *, created_at: datetime) -> Pool:
    """A new version holding every entry of ``pool`` plus any new discoveries. Returns
    ``pool`` itself when nothing is new, so a rerun does not mint empty versions."""
    entries = {(e.case_id, e.subject_hash): e for e in pool.entries}
    before = dict(entries)
    _merge(entries, candidates)
    if entries == before:
        return pool
    return Pool(
        name=pool.name, version=pool.version + 1, parent_version=pool.version,
        created_at=created_at, entries=tuple(entries.values()),
    )


# --- Storage --------------------------------------------------------------------------


@dataclass(frozen=True)
class PoolStore:
    home: Path | None = None

    def _dir(self, name: str) -> Path:
        if not name or set(name) - _NAME_OK:
            raise ArtifactError(f"bad pool name {name!r}")
        root = (self.home or default_home()).resolve()
        for parent in (root, *root.parents):
            if (parent / ".git").exists():
                raise ArtifactError(f"pools stay outside Git; {root} is inside {parent}")
        return root / "pools" / name

    def write(self, pool: Pool) -> Path:
        path = self._dir(pool.name) / f"v{pool.version}.json"
        if pool.parent_version is not None:
            parent = self.read(pool.name, pool.parent_version)
            mine = {(e.case_id, e.subject_hash): e for e in pool.entries}
            missing = [k for k in ((e.case_id, e.subject_hash) for e in parent.entries) if k not in mine]
            if missing:
                raise ArtifactError(f"pool {pool.name} v{pool.version} drops {len(missing)} entries of v{pool.parent_version}")
            narrowed = [e for e in parent.entries if not set(e.contexts) <= set(mine[(e.case_id, e.subject_hash)].contexts)]
            if narrowed:
                raise ArtifactError(f"pool {pool.name} v{pool.version} drops attached contexts from {len(narrowed)} entries")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write a complete temp file, then link it into place. The link is atomic and fails
        # if the version exists, so a crash never leaves a partial version and two writers
        # can never both claim one. The temp name is outside the v*.json glob.
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(pool.model_dump_json(indent=1) + "\n")
                f.flush()
                os.fsync(f.fileno())
            try:
                os.link(tmp, path)
            except FileExistsError as e:
                raise ArtifactError(f"pool {pool.name} v{pool.version} is frozen; write a new version") from e
        finally:
            Path(tmp).unlink(missing_ok=True)
        return path

    def read(self, name: str, version: int) -> Pool:
        path = self._dir(name) / f"v{version}.json"
        if not path.exists():
            raise ArtifactError(f"no pool {name} v{version}")
        raw = json.loads(path.read_text("utf-8"))
        check_version(raw, Pool)
        return Pool.model_validate(raw, context={"stored": True})

    def versions(self, name: str) -> list[int]:
        d = self._dir(name)
        if not d.exists():
            return []
        return sorted(int(p.stem[1:]) for p in d.glob("v*.json") if p.stem[1:].isdigit())

    def latest(self, name: str) -> Pool | None:
        vs = self.versions(name)
        return self.read(name, vs[-1]) if vs else None


# --- Grades ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Unknown:
    """No usable grade. ``reason`` says why; scoring treats it as missing, never as 0."""

    reason: Literal["not_in_pool", "unjudged", "no_valid_draw", "unjudgeable"]


@dataclass(frozen=True)
class Graded:
    grade: int  # median of the valid draws (the lower median for an even count)
    draws: tuple[int, ...]
    batched: bool  # any draw came from a batch of more than one passage


UNKNOWN = Unknown("unjudged")


class PoolGrades:
    """Passage grades for one pool version, from the judgments of any number of runs.

    Only judgments whose ``subject_hash`` the pool holds, under the given rubric (and model,
    when named), count. Every draw is kept; the grade is their median.

    A queue judgment (one with a ``batch_id``) counts only when its try completed:
    ``batches`` maps each completed try's batch ID to its item count, as
    ``queue.JobBook.complete_batches()`` gives it. Judgments a crash left from a try that
    never completed are never a draw. A judgment with no batch ID (a synthetic fixture
    grade) is not from the queue and always counts.
    """

    def __init__(
        self, pool: Pool, judgments: Iterable[Judgment], *, rubric_version: str, model: str | None = None,
        batches: Mapping[str, int] | None = None,
    ) -> None:
        self.pool = pool
        self._valid: dict[tuple[str, str, str], list[tuple[int, str | None]]] = {}
        self._seen: dict[tuple[str, str, str], set[str]] = {}
        sizes = dict(batches or {})
        for j in judgments:
            if j.task != "passage" or j.rubric_version != rubric_version or (model and j.model != model):
                continue
            key = (j.case_id, j.subject_hash, j.context_variant or "raw")
            if j.status in ("invalid", "unjudgeable"):
                self._seen.setdefault(key, set()).add(j.status)
                continue
            if j.batch_id is not None and batches is None:
                raise ValueError("queue judgments need batches= (JobBook.complete_batches()) to tell completed tries")
            if j.batch_id is not None and j.batch_id not in sizes:
                continue  # from a try that never completed
            self._seen.setdefault(key, set()).add(j.status)
            if j.status == "valid" and j.grade is not None:
                self._valid.setdefault(key, []).append((j.grade, j.batch_id))
        self._sizes = sizes

    def grade(self, case_id: str, passage: Passage, variant: ContextVariant = "raw") -> Graded | Unknown:
        raw = passage_subject_hash(passage.model_copy(update={"context_sha256": None}))
        if raw not in self.pool.subjects(case_id):
            return Unknown("not_in_pool")
        if variant == "displayed" and passage.context_sha256 is None:
            variant = "raw"  # with no attached context the two variants are one request
        subject = passage_subject_hash(passage, passage.context_sha256) if variant == "displayed" else raw
        key = (case_id, subject, variant)
        draws = self._valid.get(key)
        if draws:
            grades = tuple(g for g, _ in draws)
            batched = any(self._sizes.get(b or "", 1) > 1 for _, b in draws)
            return Graded(grade=int(statistics.median_low(grades)), draws=grades, batched=batched)
        seen = self._seen.get(key, set())
        if "unjudgeable" in seen:
            return Unknown("unjudgeable")
        if seen:
            return Unknown("no_valid_draw")
        return Unknown("unjudged")

    def coverage(self, case_ids: Sequence[str] | None = None) -> tuple[int, int]:
        """(entries with a valid raw grade, entries) for the given cases: the judged fraction
        a partially judged pool reports instead of ranking as complete."""
        entries = [e for e in self.pool.entries if case_ids is None or e.case_id in case_ids]
        judged = sum(1 for e in entries if isinstance(self.grade(e.case_id, e.passage), Graded))
        return judged, len(entries)
