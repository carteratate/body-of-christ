"""Score a run's attempts from its records: the join between traces, judgments and
``scoring.score_open``.

Inputs are records, so the same code scores a run directory when it is written and
rescores the exported tables when the dashboard explores another profile; the two cannot
disagree. Nothing here calls a model.

- A passage's grade is the median (low) of its valid judgments on the raw candidate, over
  repetitions. Displayed-context judgments are not mixed in.
- A case's pool is every passage any attempt of the case saw at any stage, across arms:
  the nDCG ceiling for every arm compared in the run. An unjudged pool member is counted
  as missing, never as grade 0.
- An attempt is scored only when it completed, is quality-eligible and every displayed card
  has a grade. Anything else is excluded and counted, never scored as complete.
- Repetitions of one case under one arm are averaged, then cases are weighted equally.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from statistics import mean, median_low

from theoeval.artifacts import latest_attempts
from theoeval.records import Attempt, Judgment, Manifest, Score, StageEvent
from theoeval.scoring import Components, IncompleteJudgments, Profile, score_open

COMPONENTS = ("R", "Y", "P", "C", "H", "ndcg3", "ndcg5")


def passage_grades(judgments: Iterable[Judgment]) -> dict[tuple[str, str], tuple[int, list[str]]]:
    """(case_id, passage_id) -> (median-low grade, contributing judgment ids)."""
    draws: dict[tuple[str, str], list[Judgment]] = defaultdict(list)
    for j in judgments:
        if j.task == "passage" and j.status == "valid" and j.context_variant == "raw" and j.passage_id:
            draws[(j.case_id, j.passage_id)].append(j)
    out = {}
    for key, js in draws.items():
        grades = [j.grade for j in js if j.grade is not None]
        out[key] = (median_low(grades), [j.judgment_id for j in js])
    return out


def set_grades(judgments: Iterable[Judgment]) -> dict[str, tuple[int, int, list[str]]]:
    """displayed set hash -> (complementarity, holistic, contributing judgment ids)."""
    draws: dict[str, list[Judgment]] = defaultdict(list)
    for j in judgments:
        if j.task == "set" and j.status == "valid":
            draws[j.subject_hash].append(j)
    return {
        h: (
            median_low([j.complementarity for j in js if j.complementarity is not None]),
            median_low([j.holistic for j in js if j.holistic is not None]),
            [j.judgment_id for j in js],
        )
        for h, js in draws.items()
    }


def displayed(events: Iterable[StageEvent], attempt_id: str) -> list[str]:
    """Passage ids the attempt displayed, in display order."""
    shown = [e for e in events if e.attempt_id == attempt_id and e.stage == "display" and e.decision in ("kept", "added")]
    return [e.passage_id for e in sorted(shown, key=lambda e: e.output_rank or 0)]


@dataclass(frozen=True)
class AttemptScore:
    attempt: Attempt
    components: Components | None
    excluded: str | None
    pool_size: int
    unjudged_in_pool: int
    contributing: tuple[str, ...]

    def q(self, profile: Profile) -> float | None:
        return None if self.components is None else self.components.q(profile)


def pool_version(case_id: str, grades: dict[tuple[str, str], tuple[int, list[str]]]) -> str:
    ids = sorted(jid for (c, _), (_, jids) in grades.items() if c == case_id for jid in jids)
    return "unfrozen:" + hashlib.sha256("\n".join(ids).encode()).hexdigest()[:12]


def score_attempts(
    attempts: Iterable[Attempt], events: Sequence[StageEvent], judgments: Sequence[Judgment], profile: Profile
) -> list[AttemptScore]:
    latest = latest_attempts(attempts)
    grades = passage_grades(judgments)
    sets = set_grades(judgments)
    by_attempt: dict[str, list[StageEvent]] = defaultdict(list)
    for e in events:
        by_attempt[e.attempt_id].append(e)
    pool_ids: dict[str, set[str]] = defaultdict(set)
    for a in latest:
        pool_ids[a.case_id].update(e.passage_id for e in by_attempt[a.attempt_id] if e.decision != "attached")

    out: list[AttemptScore] = []
    for a in latest:
        pool = sorted(pool_ids[a.case_id])
        judged = [grades[(a.case_id, p)] for p in pool if (a.case_id, p) in grades]
        pool_grades = [g for g, _ in judged]
        base = dict(attempt=a, pool_size=len(pool), unjudged_in_pool=len(pool) - len(judged))
        if a.completion != "completed" or not a.quality_eligible:
            out.append(AttemptScore(components=None, excluded=f"attempt {a.completion}"
                                    + ("" if a.quality_eligible else ", not quality-eligible"), contributing=(), **base))
            continue
        shown = displayed(by_attempt[a.attempt_id], a.attempt_id)
        cards = [(p, grades.get((a.case_id, p), (None, []))[0]) for p in shown]
        s = sets.get(a.displayed_set_hash or "")
        try:
            comps = score_open(cards, pool_grades, profile,
                               complementarity=s[0] if s else None, holistic=s[1] if s else None)
        except IncompleteJudgments:
            missing = sum(1 for _, g in cards if g is None)
            out.append(AttemptScore(components=None, excluded=f"{missing} displayed card(s) unjudged",
                                    contributing=(), **base))
            continue
        contributing = [a.attempt_id]
        for p in dict.fromkeys(shown):
            contributing += grades[(a.case_id, p)][1]
        if s:
            contributing += s[2]
        excluded = None if s else "no set judgment: C, H and Q undefined"
        out.append(AttemptScore(components=comps, excluded=excluded, contributing=tuple(contributing), **base))
    return out


def _avg(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return None if len(vals) != len(values) or not vals else mean(vals)


def _components(scored: list[AttemptScore], profile: Profile) -> dict[str, float | None]:
    comps = {k: _avg([getattr(s.components, k) for s in scored]) for k in COMPONENTS}
    comps["base"] = _avg([s.components.base(profile) for s in scored if s.components])
    return comps


def score_run(
    manifest: Manifest, attempts: Iterable[Attempt], events: Sequence[StageEvent],
    judgments: Sequence[Judgment], profile: Profile,
) -> list[Score]:
    """One Score per (arm, case), repetitions averaged, then one per arm over cases."""
    grades = passage_grades(judgments)
    scored = score_attempts(attempts, events, judgments, profile)
    out: list[Score] = []
    for arm in manifest.arms:
        mine = [s for s in scored if s.attempt.arm_id == arm.arm_id]
        cases = list(dict.fromkeys(s.attempt.case_id for s in mine))
        case_q: list[float] = []
        case_comps: list[dict[str, float | None]] = []
        missing_cases = 0
        contributing: list[str] = []
        for case_id in cases:
            reps = [s for s in mine if s.attempt.case_id == case_id]
            ok = [s for s in reps if s.components is not None and s.q(profile) is not None]
            comps = _components(ok, profile) if ok else {}
            value = _avg([s.q(profile) for s in ok]) if ok else None
            contrib = tuple(c for s in ok for c in s.contributing)
            out.append(Score(
                score_id=f"{manifest.run_id}:{profile.name}:{arm.arm_id}:{case_id}", run_id=manifest.run_id,
                arm_id=arm.arm_id, case_id=case_id, pool_version=pool_version(case_id, grades), profile=profile.name,
                eligible=len(ok), missing=len(reps) - len(ok), components=comps, value=value, contributing=contrib,
            ))
            if value is None:
                missing_cases += 1
            else:
                case_q.append(value)
                case_comps.append(comps)
                contributing += contrib
        agg = {k: (mean(c[k] for c in case_comps) if case_comps and all(c.get(k) is not None for c in case_comps) else None)
               for k in (*COMPONENTS, "base")}
        pools = sorted({pool_version(c, grades) for c in cases})
        out.append(Score(
            score_id=f"{manifest.run_id}:{profile.name}:{arm.arm_id}:all", run_id=manifest.run_id, arm_id=arm.arm_id,
            pool_version=pools[0] if len(pools) == 1 else "multiple:" + ",".join(pools), profile=profile.name,
            eligible=len(case_q), missing=missing_cases, components=agg if case_q else {},
            value=mean(case_q) if case_q else None, contributing=tuple(dict.fromkeys(contributing)),
        ))
    return out
