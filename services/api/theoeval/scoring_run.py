"""Score a run's attempts from its records: the join between traces, judgments and
``scoring.score_open``.

Inputs are records, so the same code scores a run directory when it is written and
rescores the exported tables when the dashboard explores another profile; the two cannot
disagree. Nothing here calls a model.

- A passage's grade is the median (low) of its valid judgments on the raw candidate, over
  repetitions. That raw grade is the retrieval-stage grade: the pool, R and nDCG use it.
- A displayed card shown with attached context (an objection beside its reply) also has a
  displayed-context grade, the median of its valid judgments with that context. It is the
  reader-facing grade: Y and P use it in place of the raw one, never beside it. A card
  with no attached context has one grade, its raw one. A card whose displayed-context
  grade is missing falls back to its raw grade, and the attempt is flagged.
- A case's pool (:func:`case_pools`) is every passage an eligible stage event of a completed,
  quality-eligible attempt of the case saw, across arms, minus attached context and any
  passage that is not live: the "same eligible judged pool" that sets the nDCG ceiling for
  every arm compared. An unjudged pool member is counted as missing, never as grade 0.
- An attempt is scored only when it completed, is quality-eligible and every displayed card
  has a grade. Anything else is excluded with its reason, never scored as complete. An
  attempt whose pool holds nothing relevant has R undefined and is flagged for gap analysis.
- Against a frozen pool (:class:`FrozenPool`, plan #686 "Pooling and reliability"), a case's
  pool is that pool version's live entries and grades come from ``judge.pools.PoolGrades``,
  matched by subject hash, so every compared arm and run is scored against the same version
  and ``Score.pool_version`` names it (``<name>/v<k>``). A displayed passage the version
  does not hold excludes the attempt until a new version takes it in.
- Repetitions of one case under one arm are averaged. An arm's aggregate weights equally the
  cases every arm in the run scored (paired), so arms are never ranked over different
  question sets; a case missing for any arm counts as ``missing`` on every arm.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import mean, median_low
from typing import Any

from theoeval.artifacts import latest_attempts
from theoeval.bootstrap import BOOTSTRAP_ITERATIONS, paired_bootstrap
from theoeval.hashing import passage_subject_hash
from theoeval.records import Attempt, Case, Judgment, Manifest, Passage, Score, StageEvent
from theoeval.scoring import Components, IncompleteJudgments, Profile, score_open

COMPONENTS = ("R", "Y", "P", "C", "H", "ndcg3", "ndcg5")
# Score.components key: the fraction of the case's eligible pool that is judged (an arm's
# aggregate carries its least-judged paired case). Not a component of Q.
POOL_JUDGED = "pool_judged"


def displayed_grades(judgments: Iterable[Judgment]) -> dict[tuple[str, str], tuple[int, list[str]]]:
    """(case_id, displayed subject hash) -> (median-low grade, contributing judgment ids), from
    valid displayed-context judgments: the grade of a passage as shown with its context."""
    draws: dict[tuple[str, str], list[Judgment]] = defaultdict(list)
    for j in judgments:
        if j.task == "passage" and j.status == "valid" and j.context_variant == "displayed" and j.grade is not None:
            draws[(j.case_id, j.subject_hash)].append(j)
    return {k: (median_low([j.grade for j in js if j.grade is not None]), [j.judgment_id for j in js])
            for k, js in draws.items()}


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


@dataclass(frozen=True)
class FrozenPool:
    """One written pool version and its grades (``judge.pools.Pool`` and ``PoolGrades``).

    Pool entries are keyed by subject (``sub:<raw subject hash>``), so a run's exact
    equivalents under different passage ids are one entry, as the pool merges them.
    ``judgments_digest`` names the judgments the grades were read from: two runs scored
    against one version with different judgments get different labels, and ``compare``
    keeps them apart."""

    pool: Any
    grades: Any
    judgments_digest: str = ""
    counted: tuple[str, ...] = ()  # the judgment ids whose passage grades the version counts

    @property
    def label(self) -> str:
        base = f"{self.pool.name}/v{self.pool.version}"
        return f"{base}+{self.judgments_digest[:12]}" if self.judgments_digest else base

    @staticmethod
    def key(p: Passage) -> str:
        return "sub:" + raw_subject(p)

    def inputs(self, passages: Mapping[str, Passage], events: Iterable[StageEvent]) -> tuple[
            dict[str, list[str]], dict[tuple[str, str], tuple[int, list[str]]]]:
        """(case pools, grades) in the shape ``case_pools`` and ``passage_grades`` give, keyed by
        subject. As in ``case_pools``, an entry counts only while live (by this run's record
        of the passage when the run holds it, else by the pool's) and eligible (an entry this
        run saw only on ineligible events is left out)."""
        from theoeval.judge.pools import Graded

        run_live: dict[str, bool] = {}
        for p in passages.values():
            k = self.key(p)
            run_live[k] = run_live.get(k, False) or p.lifecycle == "live"
        seen: set[str] = set()
        eligible: set[str] = set()
        for e in events:
            p = passages.get(e.passage_id)
            if p is None or e.decision == "attached":
                continue
            seen.add(self.key(p))
            if e.eligible:
                eligible.add(self.key(p))
        pools: dict[str, list[str]] = defaultdict(list)
        grades: dict[tuple[str, str], tuple[int, list[str]]] = {}
        for entry in self.pool.entries:
            k = "sub:" + entry.subject_hash
            live = run_live[k] if k in run_live else entry.passage.lifecycle == "live"
            if not live or (k in seen and k not in eligible):
                continue
            pools[entry.case_id].append(k)
            g = self.grades.grade(entry.case_id, entry.passage)
            if isinstance(g, Graded):
                grades[(entry.case_id, k)] = (g.grade, [f"pool:{self.label}:{entry.subject_hash[:12]}"])
        return dict(pools), grades


def raw_subject(p: Passage) -> str:
    """A passage's subject hash without attached context: a pool entry's key."""
    return passage_subject_hash(p.model_copy(update={"context_sha256": None}))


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


CUTS = frozenset({"dropped", "merged", "not_selected"})


def lost_at(events: Iterable[StageEvent], attempt_id: str) -> dict[str, StageEvent]:
    """Each passage the attempt saw but did not display, with the stage that lost it: the
    first cut at or after the last stage that kept or added it. A passage one stage cut and a
    later stage added back (the collection guarantee) is lost at the later cut. The read
    API's ``losses`` query applies the same rule, so the CLI and the dashboard agree."""
    evs = sorted((e for e in events if e.attempt_id == attempt_id),
                 key=lambda e: (e.stage_seq, e.input_rank is None, e.input_rank or 0))
    shown = set(displayed(evs, attempt_id))
    last_kept: dict[str, int] = {}
    for e in evs:
        if e.decision in ("kept", "added"):
            last_kept[e.passage_id] = max(last_kept.get(e.passage_id, -1), e.stage_seq)
    out: dict[str, StageEvent] = {}
    for e in evs:
        pid = e.passage_id
        if (pid not in shown and pid not in out and e.decision in CUTS
                and e.stage_seq >= last_kept.get(pid, -1)):
            out[pid] = e
    return out


@dataclass(frozen=True)
class AttemptScore:
    attempt: Attempt
    components: Components | None
    excluded: str | None
    pool_size: int
    unjudged_in_pool: int
    contributing: tuple[str, ...]
    flags: tuple[str, ...] = ()

    def q(self, profile: Profile) -> float | None:
        return None if self.components is None else self.components.q(profile)


def pool_version(case_id: str, grades: dict[tuple[str, str], tuple[int, list[str]]], pool: Iterable[str],
                 shown: dict[tuple[str, str], tuple[int, list[str]]] | None = None) -> str:
    """The pool's members and the judgments that graded them; ``unfrozen`` until pools are frozen.
    ``shown`` adds the case's displayed-context judgments, which Y and P read: two scorings
    with different ones are different versions."""
    members = set(pool)
    ids = sorted([f"member:{p}" for p in members]
                 + [jid for (c, p), (_, jids) in grades.items() if c == case_id and p in members for jid in jids]
                 + [jid for (c, _), (_, jids) in (shown or {}).items() if c == case_id for jid in jids])
    return "unfrozen:" + hashlib.sha256("\n".join(ids).encode()).hexdigest()[:12]


def scorable(a: Attempt) -> bool:
    return a.completion == "completed" and a.quality_eligible


def case_pools(
    attempts: Iterable[Attempt], events: Iterable[StageEvent], passages: Mapping[str, Passage]
) -> dict[str, list[str]]:
    """case_id -> the passage ids that set the nDCG ceiling for every arm of the case."""
    latest = {a.attempt_id: a for a in latest_attempts(attempts)}
    pools: dict[str, set[str]] = defaultdict(set)
    for e in events:
        a = latest.get(e.attempt_id)
        if a is None or not scorable(a) or not e.eligible or e.decision == "attached":
            continue
        p = passages.get(e.passage_id)
        if p is None or p.lifecycle != "live":
            continue
        pools[a.case_id].add(e.passage_id)
    return {c: sorted(ids) for c, ids in pools.items()}


def score_attempts(
    attempts: Iterable[Attempt], events: Sequence[StageEvent], judgments: Sequence[Judgment], profile: Profile,
    passages: Mapping[str, Passage], cases: Mapping[str, Case] | None = None, frozen: FrozenPool | None = None,
) -> list[AttemptScore]:
    """``cases``, when given, leaves exact-lookup and gap cases out of Q: they have their own
    profiles (``theoeval.metrics``). An attempt of one is listed with that reason. ``frozen``
    scores against a written pool version instead of the run's own pool."""
    latest = latest_attempts(attempts)
    sets = set_grades(judgments)
    by_attempt: dict[str, list[StageEvent]] = defaultdict(list)
    for e in events:
        by_attempt[e.attempt_id].append(e)
    shown_with_context = displayed_grades(judgments) if frozen is None else {}
    if frozen is None:
        grades = passage_grades(judgments)
        pools = case_pools(latest, events, passages)

        def kf(pid: str) -> str:
            return pid
    else:
        pools, grades = frozen.inputs(passages, events)

        def kf(pid: str) -> str:
            return frozen.key(passages[pid]) if pid in passages else pid

    out: list[AttemptScore] = []
    for a in latest:
        pool = pools.get(a.case_id, [])
        judged = [grades[(a.case_id, p)] for p in pool if (a.case_id, p) in grades]
        pool_grades = [g for g, _ in judged]
        base = dict(attempt=a, pool_size=len(pool), unjudged_in_pool=len(pool) - len(judged))
        kind = cases[a.case_id].profile if cases and a.case_id in cases else "open"
        if kind != "open":
            out.append(AttemptScore(components=None, excluded=f"{kind} case: not scored by Q (it has its own profile)",
                                    contributing=(), **base))
            continue
        if not scorable(a):
            out.append(AttemptScore(components=None, excluded=f"attempt {a.completion}"
                                    + ("" if a.quality_eligible else ", not quality-eligible"), contributing=(), **base))
            continue
        shown = displayed(by_attempt[a.attempt_id], a.attempt_id)
        # A card that should never have been shown earns nothing and flags the attempt: one
        # outside the eligible pool (not live, or never eligible anywhere), or one whose own
        # display event says it was ineligible. Scoring an off-pool grade would push R past 100.
        ineligible_here = {kf(e.passage_id) for e in by_attempt[a.attempt_id]
                           if e.stage == "display" and not e.eligible}
        if frozen is not None:
            outside = {kf(p) for p in shown if kf(p) not in set(pool) and kf(p) not in ineligible_here
                       and p in passages and passages[p].lifecycle == "live"}
            if outside:
                out.append(AttemptScore(
                    components=None, contributing=(), **base,
                    excluded=f"{len(outside)} displayed passage(s) not in pool {frozen.label}: "
                             "extend the pool to a new version and rescore every arm"))
                continue
        allowed = set(pool) - ineligible_here

        def why(p: str) -> str:
            if kf(p) in ineligible_here:
                return "marked ineligible where it was displayed"
            return passages[p].lifecycle if p in passages else "unknown passage"

        flags = tuple(f"displayed {p} although it may not be shown ({why(p)}); scored as 0"
                      for p in dict.fromkeys(shown) if kf(p) not in allowed)
        cards = [(kf(p), grades.get((a.case_id, kf(p)), (None, []))[0] if kf(p) in allowed else 0) for p in shown]
        # The reader-facing grade: a card shown with attached context is graded as shown.
        reader: list[int | None] = []
        reader_ids: list[str] = []
        no_displayed: list[str] = []
        # Live runs record attached material as stage events but give the passage no context
        # hash, so its displayed variant is never judged: such a card is flagged, not mixed.
        attached_to = {e.attached_to for e in by_attempt[a.attempt_id] if e.decision == "attached" and e.attached_to}
        for p, (_, g) in zip(shown, cards):
            ps = passages.get(p)
            # An attempt that records what it attached is the authority: a card it showed alone
            # keeps its raw grade, even if another arm showed the same passage with context.
            alone_here = bool(attached_to) and p not in attached_to
            if g is None or kf(p) not in allowed or ps is None or ps.context_sha256 is None or alone_here:
                reader.append(g)
                if g is not None and kf(p) in allowed and p in attached_to:
                    no_displayed.append(p)
                continue
            if frozen is not None:
                from theoeval.judge.pools import Graded

                dg = frozen.grades.grade(a.case_id, ps, "displayed")
                got = (dg.grade, [f"pool:{frozen.label}:displayed:{passage_subject_hash(ps, ps.context_sha256)[:12]}"]) \
                    if isinstance(dg, Graded) else None
            else:
                got = shown_with_context.get((a.case_id, passage_subject_hash(ps, ps.context_sha256)))
            if got is None:
                reader.append(g)
                no_displayed.append(p)
            else:
                reader.append(got[0])
                reader_ids += got[1]
        if no_displayed:
            flags += (f"{len(set(no_displayed))} card(s) shown with attached context have no displayed-context "
                      "grade; their raw grade stands in for Y and P",)
        s = sets.get(a.displayed_set_hash or "")
        if not shown:
            # An empty successful search has no set to judge (judge/jobs.py plans none) and
            # scores zero: no complementarity, no holistic value. Where the pool holds no
            # relevant evidence R stays undefined and the case goes to gap analysis below.
            s = (0, 0, [])
        try:
            comps = score_open(cards, pool_grades, profile,
                               complementarity=s[0] if s else None, holistic=s[1] if s else None, reader=reader)
        except IncompleteJudgments:
            missing = sum(1 for _, g in cards if g is None)
            out.append(AttemptScore(components=None, excluded=f"{missing} displayed card(s) unjudged",
                                    contributing=(), **base))
            continue
        contributing = [a.attempt_id]
        for k in dict.fromkeys(kf(p) for p in shown):
            if k in allowed:
                contributing += grades[(a.case_id, k)][1]
        contributing += list(dict.fromkeys(reader_ids))
        if s:
            contributing += s[2]
        excluded = None
        if comps.R is None:
            excluded = ("no relevant evidence in the judged pool: R undefined (flagged for gap analysis)"
                        if len(judged) == len(pool) else
                        f"no relevant evidence among the judged {len(judged)} of {len(pool)} pool entries: "
                        "R undefined until the pool is judged")
        elif not s:
            excluded = "no set judgment: C, H and Q undefined"
        out.append(AttemptScore(components=comps, excluded=excluded, contributing=tuple(contributing), flags=flags,
                                **base))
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
    judgments: Sequence[Judgment], profile: Profile, passages: Mapping[str, Passage],
    cases: Mapping[str, Case] | None = None, frozen: FrozenPool | None = None, baseline: str | None = None,
) -> list[Score]:
    """One Score per (arm, case), repetitions averaged, then one per arm over the cases every
    arm scored. ``missing`` on an arm's aggregate counts the cases left out of the pairing.
    With ``cases``, only open questions are scored here. With ``frozen``, every score is
    against that pool version and names it. With ``baseline`` (an arm of the run), every other
    arm's aggregate also stores its paired interval against it: the same 95% bootstrap over
    the paired questions, whole families redrawn, that the Quality view shows."""
    if baseline is not None and baseline not in {a.arm_id for a in manifest.arms}:
        raise ValueError(f"baseline arm {baseline!r} is not in the run")
    families = {c.case_id: c.family_id for c in (cases or {}).values()}
    attempts = [a for a in attempts if not cases or a.case_id not in cases or cases[a.case_id].profile == "open"]
    grades: dict[tuple[str, str], tuple[int, list[str]]] = {}
    pools: dict[str, list[str]] = {}
    shown_ctx = displayed_grades(judgments) if frozen is None else {}
    if frozen is None:  # the run-local pool's version is a hash of its members and judgments
        grades = passage_grades(judgments)
        pools = case_pools(attempts, events, passages)
    scored = score_attempts(attempts, events, judgments, profile, passages, frozen=frozen)
    out: list[Score] = []
    per_case: dict[str, dict[str, tuple[float, dict[str, float | None], tuple[str, ...]]]] = defaultdict(dict)
    cases = list(dict.fromkeys(s.attempt.case_id for s in scored))
    for arm in manifest.arms:
        mine = [s for s in scored if s.attempt.arm_id == arm.arm_id]
        for case_id in dict.fromkeys(s.attempt.case_id for s in mine):
            reps = [s for s in mine if s.attempt.case_id == case_id]
            ok = [s for s in reps if s.components is not None and s.q(profile) is not None]
            comps = _components(ok, profile) if ok else {}
            value = _avg([s.q(profile) for s in ok]) if ok else None
            contrib = tuple(c for s in ok for c in s.contributing)
            if reps and reps[0].pool_size:
                # How much of the pool that sets the case's nDCG ceiling is judged. Below 1 the
                # case's R and Y are provisional, and views do not rank it as complete.
                comps = {**comps, POOL_JUDGED: (reps[0].pool_size - reps[0].unjudged_in_pool) / reps[0].pool_size}
            out.append(Score(
                score_id=f"{manifest.run_id}:{profile.name}:{arm.arm_id}:{case_id}", run_id=manifest.run_id,
                arm_id=arm.arm_id, case_id=case_id, pool_version=frozen.label if frozen else pool_version(case_id, grades, pools.get(case_id, []),
                                                                                    shown_ctx),
                profile=profile.name,
                eligible=len(ok), missing=len(reps) - len(ok), components=comps, value=value, contributing=contrib,
            ))
            if value is not None:
                per_case[arm.arm_id][case_id] = (value, comps, contrib)
    paired = [c for c in cases if all(c in per_case[a.arm_id] for a in manifest.arms)]
    versions = sorted({frozen.label if frozen else pool_version(c, grades, pools.get(c, []), shown_ctx)
                       for c in paired})
    for arm in manifest.arms:
        rows = [per_case[arm.arm_id][c] for c in paired]
        interval = None
        if baseline is not None and arm.arm_id != baseline and rows:
            interval = paired_bootstrap({c: per_case[baseline][c][0] for c in paired},
                                        {c: per_case[arm.arm_id][c][0] for c in paired},
                                        families={c: families.get(c, c) for c in paired},
                                        iterations=BOOTSTRAP_ITERATIONS).interval
        agg = {k: (mean(r[1][k] for r in rows) if rows and all(r[1].get(k) is not None for r in rows) else None)
               for k in (*COMPONENTS, "base")}
        judged = [r[1][POOL_JUDGED] for r in rows if r[1].get(POOL_JUDGED) is not None]
        if judged:
            agg[POOL_JUDGED] = min(judged)  # the least-judged paired case bounds the arm
        out.append(Score(
            score_id=f"{manifest.run_id}:{profile.name}:{arm.arm_id}:all", run_id=manifest.run_id, arm_id=arm.arm_id,
            pool_version=versions[0] if len(versions) == 1 else ("multiple:" + ",".join(versions) if versions else "none"),
            profile=profile.name, eligible=len(paired), missing=len(cases) - len(paired),
            components=agg if rows else {}, value=mean(r[0] for r in rows) if rows else None,
            contributing=tuple(dict.fromkeys(c for r in rows for c in r[2])),
            baseline_arm_id=baseline if baseline is not None and arm.arm_id != baseline else None, interval=interval,
        ))
    return out
