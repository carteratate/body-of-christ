"""Restart recovery: what a resumed run still has to do, from its attempts alone.

A run appends each attempt ``running`` when it starts and again when it ends
(``artifacts.latest_attempts`` reads the last record). After a crash, a usage limit or a
kill, :func:`recover` sorts every plan item into one of:

- **done**: its latest attempt completed or degraded (a degraded search is an outcome to
  report, not a reason to try again);
- **orphaned**: its latest attempt is still ``running`` with nothing reserved, so the
  process died mid-attempt. The resume appends that attempt again as ``abandoned``
  (reason ``interrupted``), then runs a new attempt with it as parent;
- **blocked**: its latest attempt is not completed or degraded and still holds a paid
  reservation (the spend policy refuses to start while any reservation is open). That request's real cost
  is unknown, so nothing resumes until an operator settles it (the spend policy refuses
  too);
- **to_run**: never attempted, or its last attempt failed or was abandoned and the retry
  cap allows another. A retry is a new attempt with the old one as parent, never an
  overwrite, so retries stay visible;
- **exhausted**: failed ``max_failures`` times; left for a person to look at.

Only missing work runs again. An attempt for an item the plan does not hold, or a run
recorded under another plan, is refused rather than mixed in (:class:`PlanMismatch`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from theoeval.artifacts import latest_attempts
from theoeval.records import Attempt, Manifest
from theoeval.suites.plan import ExecutionPlan, PlanItem

# How often an item may end in failure, and how many attempts it may make in all
# (interruptions included), before the resume stops trying it.
MAX_FAILURES = 3
MAX_ATTEMPTS = 6


class PlanMismatch(RuntimeError):
    """The run's records belong to another plan."""


@dataclass(frozen=True)
class Retry:
    item: PlanItem
    attempt_id: str
    parent_attempt_id: str | None


@dataclass
class Recovery:
    done: list[PlanItem] = field(default_factory=list)
    to_run: list[Retry] = field(default_factory=list)
    orphaned: list[Attempt] = field(default_factory=list)
    blocked: list[Attempt] = field(default_factory=list)
    exhausted: list[PlanItem] = field(default_factory=list)

    def summary(self) -> dict[str, int]:
        return {
            "done": len(self.done), "to_run": len(self.to_run), "orphaned": len(self.orphaned),
            "blocked": len(self.blocked), "exhausted": len(self.exhausted),
        }


def check_resume(manifest: Manifest, plan: ExecutionPlan) -> None:
    """Refuse to resume a run under a plan other than the one it started with."""
    recorded = manifest.scope.get("plan_hash")
    if recorded != plan.plan_hash:
        raise PlanMismatch(
            f"run {manifest.run_id} was planned as {recorded}, this plan is {plan.plan_hash}: "
            "a changed suite, scenario, arm, seed, corpus or default makes a new run"
        )
    if manifest.suite != plan.suite or manifest.subset_hash != plan.subset_hash:
        raise PlanMismatch(f"run {manifest.run_id} measured suite {manifest.suite}, not {plan.suite}")


def interrupted(attempt: Attempt, now: datetime) -> Attempt:
    """The record that closes an orphaned attempt before its retry."""
    return attempt.model_copy(update={
        "completion": "abandoned", "finished_at": now, "reason": "interrupted",
        "quality_eligible": False, "latency_eligible": False,
    })


def recover(
    plan: ExecutionPlan,
    attempts: Iterable[Attempt],
    *,
    max_failures: int = MAX_FAILURES,
    max_attempts: int = MAX_ATTEMPTS,
) -> Recovery:
    by_item: dict[tuple[str, str, int], list[Attempt]] = {}
    items = {(i.case_id, i.arm_id, i.repetition): i for i in plan.items}
    for a in latest_attempts(attempts):
        key = (a.case_id, a.arm_id, a.repetition)
        if key not in items:
            raise PlanMismatch(f"attempt {a.attempt_id} is for {key}, which this plan does not hold")
        by_item.setdefault(key, []).append(a)

    out = Recovery()
    for key, item in items.items():
        history = by_item.get(key, [])
        if not history:
            out.to_run.append(Retry(item, plan.attempt_id(item, 1), None))
            continue
        last = history[-1]
        if last.completion in ("completed", "degraded"):
            out.done.append(item)
            continue
        if last.reserved_usd > Decimal("0"):
            out.blocked.append(last)
            continue
        if last.completion == "running":
            out.orphaned.append(last)
        failures = sum(1 for a in history if a.completion == "failed")
        if failures >= max_failures or len(history) >= max_attempts:
            out.exhausted.append(item)
            continue
        out.to_run.append(Retry(item, plan.attempt_id(item, len(history) + 1), last.attempt_id))
    out.to_run.sort(key=lambda r: r.item.seq)
    return out
