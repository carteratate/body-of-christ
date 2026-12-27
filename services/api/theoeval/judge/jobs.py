"""Judge jobs: question-isolated units of judging work, planned before anything is sent.

A :class:`JudgeJob` is one request to the judge about one case: a batch of passages, one
displayed set, or one preference pair. It holds the anonymous-ID map back to the real
passages and the request hashes, never text: the prompt is rebuilt at dispatch from the text
store, so a passage whose text changed fails its hash instead of being silently replaced.

A job's history is a stream of :class:`JobEvent` records (dispatched, then one terminal
state per try). Both are append-only records in the run directory
(``judge_jobs.jsonl``, ``judge_events.jsonl``).

Passage order inside a batch is shuffled with a seed derived from the job, so retrieval rank
never shows through; set and preference jobs keep display order, and a preference job swaps
its sides on a deterministic sample.
"""

from __future__ import annotations

import random
from collections.abc import Collection, Sequence
from datetime import datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from theoeval.artifacts import register_append_only
from theoeval.hashing import passage_subject_hash, request_hash, set_hash, sha256
from theoeval.judge.anonymity import Ineligible, TextStore, judge_item
from theoeval.judge.pools import Pool
from theoeval.judge.rubrics import RUBRICS
from theoeval.judge.splitting import Budget, estimate_tokens, fits_whole, job_tokens, split_batches
from theoeval.records import Case, ContextVariant, JudgeTask, Passage, Record

JobState = Literal[
    "dispatched",       # sent; a dispatched job with no terminal event died mid-request
    "valid",            # every output validated and stored
    "uncertain",        # validated, but the judge declined to commit to a grade
    "abstained",        # validated, the judge declined to judge
    "invalid",          # output failed validation; counts against the retry cap
    "error",            # the backend failed (timeout, crash); counts against the retry cap
    "limit",            # a subscription limit: not the job's fault, never counts as a try
    "refused",          # a billing or isolation breach stopped the queue; not counted
    "interrupted",      # found dispatched on resume; counts as a try (usage is unknown)
    "unjudgeable",      # cannot be judged intact; blocks complete scoring
]

TERMINAL: frozenset[str] = frozenset({"valid", "uncertain", "abstained", "unjudgeable"})
COUNTS_AS_TRY: frozenset[str] = frozenset({"invalid", "error", "interrupted"})


class JobItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    anon_id: str
    passage_id: str
    content_sha256: str
    context_sha256: str | None = None
    subject_hash: str
    # Passage jobs: one request per passage. Set and preference jobs carry the job's.
    request_hash: str | None = None


class JudgeJob(Record):
    KIND: ClassVar[str] = "judge_job"

    job_id: str
    run_id: str
    case_id: str
    task: JudgeTask
    rubric_version: str
    model: str
    effort: str | None = None
    repetition: int = 0
    context_variant: ContextVariant | None = None
    items: tuple[JobItem, ...]
    items_b: tuple[JobItem, ...] = ()
    request_hash: str | None = None
    subject_hash: str | None = None
    subject_hash_b: str | None = None
    swapped: bool | None = None
    pool_name: str | None = None
    pool_version: int | None = None
    est_tokens: int
    unjudgeable_reason: str | None = None

    @model_validator(mode="after")
    def _shape(self) -> JudgeJob:
        ids = [i.anon_id for i in (*self.items, *self.items_b)]
        if len(ids) != len(set(ids)):
            raise ValueError("anonymous IDs are unique within a job")
        if not self.items:
            raise ValueError("a job judges at least one passage")
        if self.task == "passage":
            if self.context_variant is None or any(i.request_hash is None for i in self.items):
                raise ValueError("a passage job names its context variant and each item's request hash")
        else:
            if self.request_hash is None or self.subject_hash is None:
                raise ValueError(f"a {self.task} job carries its request and subject hashes")
        if self.task == "preference" and (not self.items_b or self.subject_hash_b is None or self.swapped is None):
            raise ValueError("a preference job shows two sets and records whether they were swapped")
        return self

    @property
    def jobable(self) -> bool:
        return self.unjudgeable_reason is None


class JobEvent(Record):
    KIND: ClassVar[str] = "judge_job_event"

    job_id: str
    run_id: str
    try_no: int
    state: JobState
    at: datetime
    reserved_tokens: int = 0
    used_tokens: int | None = None
    span_id: str | None = None
    detail: str | None = None


register_append_only(JudgeJob, "judge_jobs.jsonl")
register_append_only(JobEvent, "judge_events.jsonl")


# --- Planning -------------------------------------------------------------------------


def _job_id(*parts: object) -> str:
    return "job-" + sha256(repr(parts))[:24]


def _subject(p: Passage, variant: ContextVariant) -> str:
    return passage_subject_hash(p, p.context_sha256 if variant == "displayed" else None)


def _sizes(passages: Sequence[Passage], texts: TextStore, variant: ContextVariant) -> list[int | None]:
    """Each passage's text tokens, or None when it cannot be sent at all."""
    out: list[int | None] = []
    for p in passages:
        try:
            it = judge_item(p, "x", texts, variant)
        except Ineligible:
            out.append(None)
            continue
        out.append(estimate_tokens(it.text) + (estimate_tokens(it.context) if it.context else 0))
    return out


def _ineligible_reason(p: Passage, texts: TextStore, variant: ContextVariant) -> str:
    try:
        judge_item(p, "x", texts, variant)
    except Ineligible as e:
        return f"ineligible: {e}"
    return "too_large: does not fit with output headroom"


def plan_passage_jobs(
    *,
    run_id: str,
    case: Case,
    pool: Pool,
    texts: TextStore,
    model: str,
    effort: str | None,
    budget: Budget,
    repetitions: int = 1,
    variants: Sequence[ContextVariant] = ("raw", "displayed"),
    only: Collection[str] | None = None,
    plan_tag: str = "",
    first_repetition: int = 0,
) -> list[JudgeJob]:
    """Jobs to grade every entry of a frozen pool for one case, each variant it has.

    ``displayed`` is planned once for each distinct attached context an entry was shown
    with: without context the two variants are the same request. Each repetition is a fresh
    draw with its own shuffle, never the original cached answer.

    ``only`` limits planning to entries with those raw subject hashes. ``plan_tag`` names a
    planning condition (calibration's batch sizes): it goes into every job ID and shuffle
    seed, so the same passages planned under two conditions are two sets of jobs.
    ``first_repetition`` numbers the draws from there: more draws of passages already judged.
    """
    rubric = RUBRICS["passage"]
    entries = [e for e in pool.entries if e.case_id == case.case_id and (only is None or e.subject_hash in only)]
    jobs: list[JudgeJob] = []
    for variant in variants:
        passages = [e.passage for e in entries] if variant == "raw" else [d for e in entries for d in e.displayed()]
        if not passages:
            continue
        for rep in range(first_repetition, first_repetition + repetitions):
            order = list(passages)
            random.Random(f"{pool.name}:{pool.version}:{case.case_id}:{variant}:{rep}{plan_tag}").shuffle(order)
            sizes = _sizes(order, texts, variant)
            sendable = [p for p, s in zip(order, sizes) if s is not None]
            split = split_batches(sendable, [s for s in sizes if s is not None], budget)
            unjudgeable = [p for p, s in zip(order, sizes) if s is None] + split.unjudgeable
            groups: list[tuple[list[Passage], str | None]] = [(b, None) for b in split.batches]
            groups += [([p], _ineligible_reason(p, texts, variant)) for p in unjudgeable]
            for batch, reason in groups:
                items = tuple(
                    JobItem(
                        anon_id=f"P{i + 1}",
                        passage_id=p.passage_id,
                        content_sha256=p.content_sha256,
                        context_sha256=p.context_sha256 if variant == "displayed" else None,
                        subject_hash=_subject(p, variant),
                        request_hash=request_hash(
                            case.case_id, "passage", _subject(p, variant), rubric.version,
                            model=model, effort=effort, context_variant=variant,
                        ),
                    )
                    for i, p in enumerate(batch)
                )
                item_sizes = [s for s in _sizes(batch, texts, variant) if s is not None]
                jobs.append(JudgeJob(
                    job_id=_job_id(run_id, "passage", tuple(i.request_hash for i in items), rep, *((plan_tag,) if plan_tag else ())),
                    run_id=run_id, case_id=case.case_id, task="passage", rubric_version=rubric.version,
                    model=model, effort=effort, repetition=rep, context_variant=variant, items=items,
                    pool_name=pool.name, pool_version=pool.version,
                    est_tokens=job_tokens(item_sizes, budget) if reason is None else 0,
                    unjudgeable_reason=reason,
                ))
    return jobs


def displayed_subjects(displayed: Sequence[Passage]) -> list[str]:
    """Subject hashes of displayed cards, each with its attached context."""
    return [_subject(p, "displayed") for p in displayed]


def _set_items(prefix: str, displayed: Sequence[Passage]) -> tuple[JobItem, ...]:
    return tuple(
        JobItem(
            anon_id=f"{prefix}{i + 1}", passage_id=p.passage_id, content_sha256=p.content_sha256,
            context_sha256=p.context_sha256, subject_hash=_subject(p, "displayed"),
        )
        for i, p in enumerate(displayed)
    )


def _checked_set_hash(case: Case, displayed: Sequence[Passage], recorded: str | None) -> str:
    h = set_hash(case.case_id, displayed_subjects(displayed))
    if recorded is not None and recorded != h:
        raise ValueError("displayed passages do not match the attempt's displayed_set_hash; the capture is stale")
    return h


def _whole_reason(displayed: Sequence[Passage], texts: TextStore, budget: Budget) -> tuple[str | None, list[int]]:
    sizes = _sizes(displayed, texts, "displayed")
    if any(s is None for s in sizes):
        bad = next(p for p, s in zip(displayed, sizes) if s is None)
        return _ineligible_reason(bad, texts, "displayed"), []
    known = [s for s in sizes if s is not None]
    if not fits_whole(known, budget):
        return "too_large: the whole set does not fit with output headroom", known
    return None, known


def plan_set_job(
    *, run_id: str, case: Case, displayed: Sequence[Passage], displayed_set_hash: str | None,
    texts: TextStore, model: str, effort: str | None, budget: Budget, repetition: int = 0,
) -> JudgeJob:
    """One set job over a displayed set, in display order. Never split."""
    if not displayed:
        raise ValueError("an empty set has nothing to judge; it scores as empty, not as a set grade")
    rubric = RUBRICS["set"]
    sh = _checked_set_hash(case, displayed, displayed_set_hash)
    rh = request_hash(case.case_id, "set", sh, rubric.version, model=model, effort=effort)
    reason, sizes = _whole_reason(displayed, texts, budget)
    return JudgeJob(
        job_id=_job_id(run_id, "set", rh, repetition), run_id=run_id, case_id=case.case_id, task="set",
        rubric_version=rubric.version, model=model, effort=effort, repetition=repetition,
        items=_set_items("C", displayed), request_hash=rh, subject_hash=sh,
        est_tokens=job_tokens(sizes, budget) if reason is None else 0, unjudgeable_reason=reason,
    )


def plan_preference_job(
    *, run_id: str, case: Case,
    first: Sequence[Passage], first_hash: str | None,
    second: Sequence[Passage], second_hash: str | None,
    texts: TextStore, model: str, effort: str | None, budget: Budget,
    swap_rate: float = 0.5, repetition: int = 0, swap: bool | None = None,
) -> JudgeJob:
    """A preference between two displayed sets. ``first`` and ``second`` are in the runner's
    order; a deterministic sample is swapped so the judge's A is the runner's second set.
    The judgment records what was shown as A and B, and ``swapped`` maps it back.
    ``swap`` forces the orientation (calibration judges both, to count side reversals)."""
    if not first or not second:
        raise ValueError("a preference compares two nonempty sets")
    rubric = RUBRICS["preference"]
    h1 = _checked_set_hash(case, first, first_hash)
    h2 = _checked_set_hash(case, second, second_hash)
    swapped = swap if swap is not None else (
        random.Random(f"{run_id}:{case.case_id}:{h1}:{h2}:{repetition}").random() < swap_rate)
    a, b, ha, hb = (second, first, h2, h1) if swapped else (first, second, h1, h2)
    rh = request_hash(case.case_id, "preference", ha, rubric.version, model=model, effort=effort, subject_hash_b=hb)
    reason, sizes = _whole_reason([*a, *b], texts, budget)
    return JudgeJob(
        job_id=_job_id(run_id, "preference", rh, repetition), run_id=run_id, case_id=case.case_id,
        task="preference", rubric_version=rubric.version, model=model, effort=effort, repetition=repetition,
        items=_set_items("A", a), items_b=_set_items("B", b), request_hash=rh, subject_hash=ha,
        subject_hash_b=hb, swapped=swapped,
        est_tokens=job_tokens(sizes, budget) if reason is None else 0, unjudgeable_reason=reason,
    )
