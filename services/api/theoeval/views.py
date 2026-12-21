"""The dashboard's six views, computed from one run's records (#692, plan "Dashboard v1").

Overview (Pareto), Quality, Trace, Latency, Cost and Reliability. Each number is a *figure*:
``{"value", "key", "numerator", "denominator", "scope", "version", "exclusions",
"contributing", "n_contributing"}``, so the dashboard can open its definition, what it was
computed from, what was left out and which records contributed. Everything is recomputed
from the records with the same code the frozen scores use; with a profile other than a
frozen one, every answer says ``exploratory``.

Comparisons are paired: an arm's Q, diagnostics and intervals use only the open questions
every arm scored. Exact-lookup and gap questions are reported under their own profiles.
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict
from decimal import Decimal
from functools import cached_property
from statistics import mean, median, median_low
from typing import TYPE_CHECKING, Any

from theoeval.bootstrap import BOOTSTRAP_ITERATIONS, BOOTSTRAP_VERSION, NOT_ESTIMATED, mean_interval, paired_bootstrap
from theoeval.judgeview import judging as judge_state
from theoeval.metrics import (
    METRICS_VERSION,
    diagnostics,
    gap_report,
    judge_flags,
    missing_works,
    promotion_blocks,
    score_exact,
)
from theoeval.plain import arm_meaning
from theoeval.records import Attempt, ProviderSpan
from theoeval.scoring import PROFILES, Profile
from theoeval.scoring_run import POOL_JUDGED, displayed, score_attempts, score_run, scorable, set_grades
from theoeval.transitions import COUNTS, TRANSITIONS_VERSION, contributions_for, macro_average, path_discovery, transitions

UNCERTAINTY_ITERATIONS = 2000  # one arm's mean: many figures per view, so fewer resamples

if TYPE_CHECKING:
    from theoeval.readapi import RunReader

MAX_CONTRIBUTING = 200


# Every figure says how uncertain it is (G15). Means over questions carry a seeded bootstrap
# interval resampling whole question families; anything else says that none was estimated.



def fig(value: Any, key: str, *, scope: str, version: str, numerator: Any = None, denominator: Any = None,
        exclusions: Sequence[str] = (), contributing: Iterable[str] = (), unit: str | None = None,
        uncertainty: dict[str, Any] | None = None) -> dict[str, Any]:
    ids = list(dict.fromkeys(contributing))
    return {"value": value, "key": key, "numerator": numerator, "denominator": denominator, "scope": scope,
            "version": version, "exclusions": list(exclusions), "contributing": ids[:MAX_CONTRIBUTING],
            "n_contributing": len(ids), "unit": unit, "uncertainty": uncertainty or NOT_ESTIMATED}


def family_interval(per_case: Mapping[str, float | None], families: Mapping[str, str], *,
                    seed: int = 0) -> dict[str, Any]:
    """The uncertainty of a mean over questions: a 95% bootstrap interval, families resampled whole."""
    iv = mean_interval(per_case, families=families, iterations=UNCERTAINTY_ITERATIONS, seed=seed)
    n = sum(v is not None for v in per_case.values())
    n_fam = len({families.get(c, c) for c, v in per_case.items() if v is not None})
    return {"kind": "bootstrap", "interval": list(iv) if iv else None, "level": 0.95,
            "note": (f"Worked out by redrawing the {n} question(s), in their {n_fam} related group(s) (a question "
                     "and its rewordings make one group), "
                     f"{UNCERTAINTY_ITERATIONS:,} times. It says how much the average depends on which of these "
                     "questions were asked, not how it would do on every possible question.")
                    if iv else f"No range: it needs questions from at least two related groups ({n} question(s) "
                               "here)."}


def _p(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[max(0, -(-int(q * 100) * len(s) // 100) - 1)]


def _ms(a: Attempt) -> float | None:
    return None if a.finished_at is None else (a.finished_at - a.started_at).total_seconds() * 1000


def critical_path(spans: Sequence[ProviderSpan]) -> tuple[list[str], int]:
    """Walk back from the span that ends last, each time to the span that ended latest no
    later than the current one started. Returns span ids in order and the end-to-end
    nanoseconds (last end - first start). Parallel durations are never summed."""
    if not spans:
        return [], 0
    by_end = sorted(spans, key=lambda s: (s.end_ns, s.start_ns))
    cur = by_end[-1]
    path = [cur]
    seen = {id(cur)}
    while True:
        # Only spans strictly before the current one in (end, start) order, never one already
        # on the path: zero-length spans at one instant must not send the walk round in circles.
        prev = [s for s in by_end if s.end_ns <= cur.start_ns and id(s) not in seen
                and (s.end_ns, s.start_ns) < (cur.end_ns, cur.start_ns)]
        if not prev:
            break
        cur = max(prev, key=lambda s: (s.end_ns, s.end_ns - s.start_ns))
        seen.add(id(cur))
        path.append(cur)
    path.reverse()
    return [s.span_id for s in path], max(s.end_ns for s in spans) - min(s.start_ns for s in spans)


def _pct(fraction: float) -> str:
    """A judged fraction as a percentage, rounded down: one unjudged entry in 300 is 99%."""
    return f"{math.floor(fraction * 100)}%"


def _incomplete(judged: float | None) -> list[str]:
    if judged is None or judged >= 1:
        return []
    return [f"grading incomplete: as little as {_pct(judged)} of a question's passages are graded (or can be), "
            "so the overall score is provisional and the setup is not ranked"]



# Optional explanations stream after a search's results and are not part of what an arm is
# evaluated on (plan #686, Dashboard 5): their cost is reported apart.
OPTIONAL_STAGE = "explain"


class Views:
    def __init__(self, r: RunReader, profile: Profile | None = None, baseline: str | None = None,
                 cohort: Sequence[str] | None = None):
        """``cohort`` limits the comparison to some arms: questions are paired over those arms
        only, so a question another arm failed comes back. The judged pool, which sets the
        ideal, still holds every arm's evidence, so a score does not move with the cohort."""
        self.r = r
        profile = profile or PROFILES["original-v1"]
        frozen = next((f for f in PROFILES.values() if _same(f, profile)), None)
        self.profile = frozen or profile
        self.exploratory = frozen is None
        every = [a.arm_id for a in r.manifest.arms]
        arms = every
        if cohort:
            unknown = [a for a in cohort if a not in every]
            if unknown:
                raise ValueError(f"unknown arm(s) in the cohort: {', '.join(unknown)}")
            arms = [a for a in every if a in set(cohort)]
        if baseline is not None and baseline not in arms:
            raise ValueError(f"baseline arm {baseline!r} is not in the compared arms")
        self.baseline = baseline or (arms[-1] if arms else None)
        self.arm_ids = arms
        self.cohort_limited = arms != every
        self._manifest = r.manifest if not self.cohort_limited else r.manifest.model_copy(
            update={"arms": tuple(a for a in r.manifest.arms if a.arm_id in set(arms))})

    # -- shared joins ----------------------------------------------------------------

    @property
    def version(self) -> str:
        return f"{self.r.manifest.metric_version or 'scoring-v1'}/{self.profile.name}" + (
            " (exploratory)" if self.exploratory else "")

    @property
    def frozen(self) -> tuple[Any, list[Any], dict[str, Any]]:
        """The run's scoring basis (``RunReader.scoring_basis``): the frozen pool ``theoeval
        score`` recorded, or the run's own grades, so the views and ``compare`` agree."""
        return self.r.scoring_basis

    @cached_property
    def judgments(self) -> list[Any]:
        """The judgments the scores are graded by: the run's own, or those of every run that
        judged its frozen pool, limited to this run's questions (a judging run can also have
        judged other runs' questions, which say nothing about this one)."""
        cases = {a.case_id for a in self.r.attempts} | set(self.r.cases)
        return [j for j in self.r.scoring_basis[1] if j.case_id in cases]

    @cached_property
    def scored(self):
        frozen, judgments, _ = self.frozen
        if frozen is False:
            return []
        return score_attempts(self.r.attempts, self.r.events, judgments, self.profile, self.r.passage_records,
                              self.r.cases, frozen=frozen)

    @cached_property
    def scores(self):
        frozen, judgments, _ = self.frozen
        if frozen is False:
            return []
        return score_run(self._manifest, self.r.attempts, self.r.events, judgments, self.profile,
                         self.r.passage_records, self.r.cases, frozen=frozen)

    @cached_property
    def case_q(self) -> dict[str, dict[str, float | None]]:
        """arm -> case -> Q (repetitions averaged), open questions only."""
        out: dict[str, dict[str, float | None]] = defaultdict(dict)
        for s in self.scores:
            if s.case_id is not None:
                out[s.arm_id][s.case_id] = s.value
        return out

    @cached_property
    def case_components(self) -> dict[str, dict[str, dict[str, float]]]:
        """arm -> case -> its components (repetitions averaged), open questions only."""
        out: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        for s in self.scores:
            if s.case_id is not None and s.value is not None:
                out[s.arm_id][s.case_id] = s.components
        return out

    @cached_property
    def _intervals(self) -> dict[tuple[str, str], dict[str, Any]]:
        return {}

    def interval(self, arm: str, key: str) -> dict[str, Any]:
        """G15: the bootstrap uncertainty of an arm's mean of ``key`` ("Q" or a component) over the
        paired questions, resampling question families. Seeded, so a view is reproducible. Kept on
        this Views (one per request): the overview and quality ask for the same ranges."""
        if (arm, key) not in self._intervals:
            self._intervals[arm, key] = self._interval(arm, key)
        return self._intervals[arm, key]

    def _interval(self, arm: str, key: str) -> dict[str, Any]:
        if key == "Q":
            per = {c: self.case_q[arm].get(c) for c in self.paired_cases}
        else:
            per = {c: self.case_components[arm].get(c, {}).get(key) for c in self.paired_cases}
        if any(v is None for v in per.values()):
            return {**NOT_ESTIMATED, "note": "No range: this figure has no value on some of the questions compared."}
        fams = {c: self.r.cases[c].family_id or c for c in self.paired_cases if c in self.r.cases}
        return family_interval(per, fams)

    @cached_property
    def paired_cases(self) -> list[str]:
        cases = {c for arm in self.case_q.values() for c in arm}
        return sorted(c for c in cases if all(self.case_q[a].get(c) is not None for a in self.arm_ids))

    @cached_property
    def unpaired_cases(self) -> list[str]:
        """Open questions some arm scored but not every arm: left out of every comparison."""
        cases = {c for arm in self.case_q.values() for c, v in arm.items() if v is not None}
        return sorted(cases - set(self.paired_cases))

    def unpaired_note(self) -> list[str]:
        return [f"\"{self.r.cases[c].question if c in self.r.cases else c}\": not every setup has a score for it, "
                "so it is left out for all of them" for c in self.unpaired_cases]

    @cached_property
    def latest(self) -> list[Attempt]:
        """The attempts every view reads: the cohort's arms only, when one is set. Scoring still
        builds the pool from every attempt (``score_attempts`` reads the reader directly)."""
        if not self.cohort_limited:
            return self.r.attempts
        keep = set(self.arm_ids)
        return [a for a in self.r.attempts if a.arm_id in keep]

    @cached_property
    def by_attempt_events(self):
        out = defaultdict(list)
        for e in self.r.events:
            out[e.attempt_id].append(e)
        return out

    def shown(self, a: Attempt) -> list[str]:
        return displayed(self.by_attempt_events[a.attempt_id], a.attempt_id)

    def grade(self, case_id: str, pid: str) -> int | None:
        g = self.r.basis_grades[0].get((case_id, pid))
        return None if g is None else g[0]

    def pool_grades(self, case_id: str) -> dict[str, int]:
        return {p: g for p in self.r.basis_grades[1].get(case_id, []) if (g := self.grade(case_id, p)) is not None}

    @cached_property
    def spans(self) -> list[ProviderSpan]:
        """Provider calls; with a cohort, only those of its arms' attempts and those tied to no
        attempt (the judge's), so cost totals follow the cohort."""
        spans = self.r.records("provider_spans", ProviderSpan)
        if not self.cohort_limited:
            return spans
        ids = {a.attempt_id for a in self.latest}
        return [s for s in spans if s.attempt_id is None or s.attempt_id in ids]

    def _head(self) -> dict[str, Any]:
        return {"run": self.r.run_summary(), "indicators": self.r.indicators(), "exploratory": self.exploratory,
                "profile": {"name": self.profile.name, "weights": self.profile.weights, "signal": self.profile.signal,
                            "yield_scale": self.profile.yield_scale},
                "baseline": self.baseline, "arms": [{"arm_id": a.arm_id, "label": a.label, "code": a.code,
                                                     "meaning": arm_meaning(a)} for a in self.r.manifest.arms],
                "paired_cases": self.paired_cases, "cohort": self.arm_ids, "cohort_limited": self.cohort_limited,
                "no_comparison": self.no_comparison(),
                # Question text by id, so every view can show the question rather than its id.
                "questions": {c: case.question for c, case in self.r.cases.items()},
                "pool": self.frozen[2]}

    def no_comparison(self) -> str | None:
        """Why no quality can be compared in this run, in plain words, or None when it can."""
        if self.paired_cases:
            return None
        has_grades = any(j.task == "passage" and j.status == "valid" for j in self.judgments)
        has_set = any(j.task == "set" and j.status == "valid" for j in self.judgments)
        open_cases = [c for c in self.r.cases.values() if c.profile == "open"]
        if self.r.cases and not open_cases:
            return ("Every question in this run is a known-answer or no-answer question. Those are scored on their "
                    "own (see Quality), so there is no overall score to compare setups by.")
        if not has_grades:
            return ("This run has no grades yet, so there are no quality scores to compare. A run that only checks "
                    "that every setup runs never gets them; a judged run gets them once grading is done.")
        if not has_set:
            return ("The passages here have grades, but no setup's results were graded as a whole set, which the "
                    "overall score needs. So this run shows what each step kept and dropped, and what it cost, "
                    "but not which setup is better. Open a synthetic or judged run to compare quality.")
        if not any(s.value is not None for s in self.scores if s.case_id is not None):
            return ("No setup's results could be scored on a question: each was missing a grade it needed (the "
                    "Overview's list of left-out questions says which).")
        return ("No question was scored for every setup, and setups are compared only on questions all of them "
                "answered. See the exclusions for what each setup is missing.")

    def _open_scored(self, arm: str) -> list:
        """Scored attempts of the paired open questions for one arm."""
        keep = set(self.paired_cases)
        return [s for s in self.scored if s.attempt.arm_id == arm and s.attempt.case_id in keep
                and s.components is not None]

    # -- 1. Overview -----------------------------------------------------------------

    def overview(self, *, exclude_blocked: bool = False, cost_cap: float | None = None,
                 latency_cap: float | None = None) -> dict[str, Any]:
        """The leaderboard and the Pareto frontier. The filters (correctness, budget) apply
        before the frontier: a filtered arm stays in the table, says why it was set aside, and
        neither joins the frontier nor dominates any arm on it."""
        n = len(self.paired_cases)
        arms = []
        blocks = self._blocks()
        for arm in self.arm_ids:
            agg = next((s for s in self.scores if s.arm_id == arm and s.case_id is None), None)
            mine = [a for a in self.latest if a.arm_id == arm]
            lat = [m for a in mine if a.latency_eligible and (m := _ms(a)) is not None]
            first = [a for a in mine if a.parent_attempt_id is None]
            ok_first = [a for a in first if a.completion == "completed"]
            cost = self._arm_cost(arm)
            excl = [s.excluded for s in self.scored if s.attempt.arm_id == arm and s.excluded] + self.unpaired_note()
            judged = agg.components.get(POOL_JUDGED) if agg else None
            excl += _incomplete(judged)
            lat_ids = [a.attempt_id for a in mine if a.latency_eligible and _ms(a) is not None]
            arms.append({
                "arm_id": arm,
                "Q": fig(agg.value if agg else None, "Q",
                         numerator=None if not agg or agg.value is None else agg.value * n,
                         denominator=n, scope=f"the average of this setup's scores on the {n} question(s) every setup answered, each counting the same",
                         version=self.version, exclusions=excl, contributing=agg.contributing if agg else (),
                         uncertainty=self.interval(arm, "Q")),
                "latency_median": fig(median(lat) if lat else None, "latency", numerator=None, denominator=len(lat),
                                      scope="searches with a usable time, from start to finish", unit="ms",
                                      version="timing-v1", contributing=lat_ids),
                "latency_p95": fig(_p(lat, 0.95), "latency_p95", denominator=len(lat), unit="ms", version="timing-v1",
                                   scope="searches with a usable time; 19 in 20 took this long or less", contributing=lat_ids),
                "cost_per_attempt": fig(cost["per_attempt"], "cost_per_attempt", numerator=cost["estimate"],
                                        denominator=len(mine), unit="usd", version=cost["pricing"],
                                        scope="what each search used, at the run's fixed prices, averaged over all searches, failed ones included",
                                        contributing=cost["span_ids"]),
                "first_attempt_success": fig(len(ok_first) / len(first) if first else None, "reliability",
                                             numerator=len(ok_first), denominator=len(first), version="reliability-v1",
                                             scope="searches that finished on their first try", contributing=[a.attempt_id for a in first]),
                "pool_judged": judged,
                "blocks": fig(len(blocks[arm]), "blocks", denominator=None, version=METRICS_VERSION,
                              scope="problems in any result this setup showed, on every question (not only the ones every setup "
                                    "answered)",
                              contributing=[b["case_id"] for b in blocks[arm]]),
            })
        for a in arms:
            why = []
            if exclude_blocked and a["blocks"]["value"]:
                why.append(f"{a['blocks']['value']} problem(s) that rule it out")
            cost = a["cost_per_attempt"]["value"]
            if cost_cap is not None and (cost is None or cost > cost_cap):
                why.append("its cost is unknown" if cost is None else f"costs ${cost:.5f} per search, above ${cost_cap:g}")
            t = a["latency_median"]["value"]
            if latency_cap is not None and (t is None or t > latency_cap):
                why.append("its time is unknown" if t is None else f"typically takes {t:.0f} ms, above {latency_cap:g} ms")
            a["filtered_out"] = why
        self._rank(arms)
        # A setup with no rank is never on the frontier, nor beats one that is.
        frontier, dominated = self._pareto([a for a in arms if not a["filtered_out"] and a["unranked"] is None])
        for a in arms:
            a["frontier"] = a["arm_id"] in frontier
            a["dominated_by"] = dominated.get(a["arm_id"], [])
            missing = [k for k, f in (("overall score", "Q"), ("typical time", "latency_median"),
                                      ("cost", "cost_per_attempt")) if a[f]["value"] is None]
            if a["pool_judged"] is not None and a["pool_judged"] < 1:
                missing.append(f"complete grading (only {_pct(a['pool_judged'])} of the passages graded)")
            a["not_comparable"] = (f"can't tell: no {', '.join(missing[:-1])} or {missing[-1]}" if len(missing) > 1
                                   else f"can't tell: no {missing[0]}" if missing else None)
        return {**self._head(), "view": "overview", "comparable_cases": n, "arms_data": arms,
                "filters": {"exclude_blocked": exclude_blocked, "cost_cap": cost_cap, "latency_cap": latency_cap},
                "frontier_note": "A setup is beaten when another is at least as good on score, typical time and "
                                 "cost, and better on one. Being a best trade-off does not mean the difference is "
                                 "real: the Quality view gives the ranges."}

    def _rank(self, arms: list[dict[str, Any]]) -> None:
        """Carter's review item 2: a setup is ranked only against setups scored the same way: the
        same graded pool (version), the same scoring profile, every card graded. One that is not
        gets no rank, only the reason; the rest are ranked by overall score."""
        # Defensive: score_run gives every arm one pool label (the run's own or the frozen pool
        # theoeval score recorded). Setups on different pools are none of them ranked, never a majority.
        pools = {s.pool_version for s in self.scores if s.case_id is None and s.value is not None}
        for a in arms:
            why = []
            if a["Q"]["value"] is None:
                why.append("no overall score on the questions every setup answered")
            elif len(pools) > 1:
                why.append("the setups were scored against different sets of graded passages")
            if a["pool_judged"] is not None and a["pool_judged"] < 1:
                why.append(f"grading is incomplete (only {_pct(a['pool_judged'])} of the passages graded)")
            a["unranked"] = "; ".join(why) or None
        order = sorted((a for a in arms if a["unranked"] is None), key=lambda a: -a["Q"]["value"])
        for a in arms:
            a["rank"] = None
        for i, a in enumerate(order, start=1):
            a["rank"] = i

    @staticmethod
    def _pareto(arms: list[dict[str, Any]]) -> tuple[set[str], dict[str, list[str]]]:
        def vec(a):
            q, t, c = a["Q"]["value"], a["latency_median"]["value"], a["cost_per_attempt"]["value"]
            if a.get("pool_judged") is not None and a["pool_judged"] < 1:
                return None  # a partly judged pool is not ranked as complete
            return None if q is None or t is None or c is None else (q, -t, -c)
        dominated: dict[str, list[str]] = defaultdict(list)
        pts = {a["arm_id"]: vec(a) for a in arms}
        for x, vx in pts.items():
            for y, vy in pts.items():
                if x != y and vx and vy and all(b >= a for a, b in zip(vx, vy)) and any(b > a for a, b in zip(vx, vy)):
                    dominated[x].append(y)
        return {x for x, v in pts.items() if v and not dominated.get(x)}, dict(dominated)

    # -- 2. Quality ------------------------------------------------------------------

    def _blocks(self) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for a in self.latest:
            case = self.r.cases.get(a.case_id)
            if case is None or not scorable(a):
                continue
            shown = [self.r.passage_records[p] for p in self.shown(a) if p in self.r.passage_records]
            eligible = {e.passage_id: e.eligible for e in self.by_attempt_events[a.attempt_id] if e.stage == "display"}
            for b in promotion_blocks(case, shown, eligible, judge_flags(self.judgments, a.case_id)):
                out[a.arm_id].append({"case_id": a.case_id, "attempt_id": a.attempt_id, **asdict(b)})
        return out

    def quality(self) -> dict[str, Any]:
        n = len(self.paired_cases)
        families = {c: self.r.cases[c].family_id for c in self.paired_cases if c in self.r.cases}
        blocks = self._blocks()
        out = []
        for arm in self.arm_ids:
            scored = self._open_scored(arm)
            agg = next((s for s in self.scores if s.arm_id == arm and s.case_id is None), None)
            judged = agg.components.get(POOL_JUDGED) if agg else None
            hist = {str(g): 0 for g in range(5)}
            rank_sum: dict[int, list[int]] = defaultdict(list)
            per_case_diag = []
            works_missing = []
            coverage: dict[str, dict[str, int]] = defaultdict(lambda: {"cards": 0, "strong": 0})
            ids = []
            for s in scored:
                a = s.attempt
                cards = [(p, self.grade(a.case_id, p) or 0) for p in self.shown(a)]
                d = diagnostics(cards, self.pool_grades(a.case_id))
                # d.grades counts a repeated card as 0, as Q's P does.
                for i, ((p, _raw), g) in enumerate(zip(cards, d.grades), start=1):
                    hist[str(g)] += 1
                    rank_sum[i].append(g)
                    col = self.r.passage_records[p].collection if p in self.r.passage_records else "?"
                    coverage[col]["cards"] += 1
                    coverage[col]["strong"] += g >= 3
                per_case_diag.append(d)
                ids.append(a.attempt_id)
                case = self.r.cases.get(a.case_id)
                missing = missing_works(case, [self.r.passage_records[p] for p in self.shown(a)
                                               if p in self.r.passage_records]) if case else []
                if missing:
                    works_missing.append({"case_id": a.case_id, "attempt_id": a.attempt_id, "works": missing})

            def avg(name, ds=per_case_diag):
                vals = [getattr(d, name) for d in ds if getattr(d, name) is not None]
                return fig(mean(vals) if vals else None, name, numerator=sum(vals) if vals else None,
                           denominator=len(vals), scope=f"the average over {len(vals)} of {len(ds)} searches, those where it applies",
                           version=METRICS_VERSION, contributing=ids)
            hits = {k: fig(mean(d.hit[k] for d in per_case_diag) if per_case_diag else None, f"hit@{k}",
                           numerator=sum(d.hit[k] for d in per_case_diag), denominator=len(per_case_diag),
                           scope="searches with a card graded 3 or 4 among the first cards shown", version=METRICS_VERSION,
                           contributing=ids) for k in (1, 3, 5, 10)}
            categories: dict[str, list[float]] = defaultdict(list)
            for c in self.paired_cases:
                q = self.case_q[arm].get(c)
                if q is not None:
                    categories[self.r.cases[c].category or "uncategorised" if c in self.r.cases else "?"].append(q)
            entry = {
                "arm_id": arm,
                "Q": fig(agg.value if agg else None, "Q",
                         numerator=None if not agg or agg.value is None else agg.value * n,
                         denominator=n, scope=f"the average of this setup's scores on the {n} question(s) every setup answered",
                         version=self.version, contributing=agg.contributing if agg else (),
                         exclusions=[s.excluded for s in self.scored if s.attempt.arm_id == arm and s.excluded]
                         + self.unpaired_note() + _incomplete(judged), uncertainty=self.interval(arm, "Q")),
                "components": {k: fig(agg.components.get(k) if agg else None, k, denominator=n, version=self.version,
                                      scope=f"the average over the {n} question(s) every setup answered",
                                      exclusions=self.unpaired_note() + _incomplete(judged),
                                      uncertainty=self.interval(arm, k))
                               for k in ("R", "Y", "P", "C", "H", "ndcg3", "ndcg5")},
                "grade_histogram": {g: fig(v, "grade_histogram", denominator=sum(hist.values()), version=self.version,
                                           scope="cards shown on the questions every setup answered (a repeated card counts as 0)", contributing=ids)
                                    for g, v in hist.items()},
                "rank_curve": [{"rank": i, "mean_grade": mean(gs), "n": len(gs)} for i, gs in sorted(rank_sum.items())],
                "requested_works_missing": works_missing,
                "diagnostics": {name: avg(name) for name in ("strong_precision", "weak_burden", "first_strong_rank",
                                                             "reciprocal_rank", "known_recall")},
                "hit": hits,
                "categories": {k: {"mean_q": mean(v), "n": len(v)} for k, v in sorted(categories.items())},
                "collections": dict(coverage),
                "blocks": blocks[arm],
                "exact": self._exact(arm),
                "gap": self._gap(arm),
            }
            if self.baseline and arm != self.baseline:
                b = paired_bootstrap({c: self.case_q[self.baseline].get(c) for c in self.paired_cases},
                                     {c: self.case_q[arm].get(c) for c in self.paired_cases}, families=families,
                                     baseline_name=self.baseline, candidate_name=arm,
                                     iterations=BOOTSTRAP_ITERATIONS)
                base_agg = next((s for s in self.scores if s.arm_id == self.baseline and s.case_id is None), None)
                least = min((x for x in (judged, base_agg.components.get(POOL_JUDGED) if base_agg else None)
                             if x is not None), default=None)
                if least is not None and least < 1:
                    # Partly judged pools are not ranked as complete: the verdict is marked
                    # provisional, which the dashboard shows without a win or loss colour.
                    b = dataclasses.replace(b, verdict=f"provisional ({_pct(least)} of the passages graded): {b.verdict}")
                entry["vs_baseline"] = {**asdict(b), "unpaired": self.unpaired_cases, "figure": fig(
                    b.mean_diff, "paired_diff", numerator=None, denominator=b.n_cases, version=BOOTSTRAP_VERSION,
                    exclusions=self.unpaired_note(),
                    scope=f"{arm}'s score minus {self.baseline}'s, averaged over {b.n_cases} shared question(s) in "
                          f"{b.n_families} related group(s); the range comes from re-drawing whole groups at random",
                    contributing=self.paired_cases)}
                entry["regressions"] = sorted(
                    ({"case_id": c, "question": self.r.cases[c].question if c in self.r.cases else None,
                      "baseline": self.case_q[self.baseline][c], "arm": self.case_q[arm][c],
                      "diff": (self.case_q[arm][c] or 0) - (self.case_q[self.baseline][c] or 0)}
                     for c in self.paired_cases), key=lambda r: r["diff"])
            out.append(entry)
        return {**self._head(), "view": "quality", "arms_data": out}

    def _exact(self, arm: str) -> list[dict[str, Any]]:
        out = []
        for a in self.latest:
            case = self.r.cases.get(a.case_id)
            if a.arm_id != arm or case is None or case.profile != "exact_lookup" or not scorable(a):
                continue
            s = score_exact(case, [self.r.passage_records[p] for p in self.shown(a)])
            out.append({"case_id": a.case_id, "attempt_id": a.attempt_id, "value": s.value, "success": s.success,
                        "rank": s.rank, "citation_correct": s.citation_correct, "components": s.components})
        return out

    def _gap(self, arm: str) -> list[dict[str, Any]]:
        out = []
        for a in self.latest:
            case = self.r.cases.get(a.case_id)
            if a.arm_id != arm or case is None or case.profile != "gap" or not scorable(a):
                continue
            shown = self.shown(a)
            unjudged = [p for p in shown if self.grade(a.case_id, p) is None]
            cards = [(p, self.grade(a.case_id, p) or 0) for p in shown]
            g = gap_report(cards, self.pool_grades(a.case_id), judge_flags(self.judgments, a.case_id))
            out.append({"case_id": a.case_id, "attempt_id": a.attempt_id, **asdict(g),
                        "approximate": bool(unjudged), "unjudged": unjudged})
        return out

    # -- 3. Trace --------------------------------------------------------------------

    def trace(self, arm: str) -> dict[str, Any]:
        if arm not in self.arm_ids:
            raise ValueError(f"unknown arm {arm!r}")
        per_stage: dict[str, list] = defaultdict(list)
        seq: dict[str, list[int]] = defaultdict(list)
        lost = []
        discovery = defaultdict(lambda: {"returned": 0, "strong": 0, "unique_strong": 0})
        overlap: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        missing_known = 0
        attempts = [a for a in self.latest if a.arm_id == arm and scorable(a)
                    and self.r.cases.get(a.case_id) is not None]
        contents = {p: rec.content_sha256 for p, rec in self.r.passage_records.items()}
        for a in attempts:
            grades = self.pool_grades(a.case_id)
            contrib = contributions_for(self.judgments, a.displayed_set_hash)
            for t in transitions(a.attempt_id, self.by_attempt_events[a.attempt_id], grades, contrib, contents):
                per_stage[t.stage].append(t)
                seq[t.stage].append(t.stage_seq)
                for s in t.lost_strong:
                    p, k = self.r.passage_records.get(s.lost), self.r.passage_records.get(s.kept) if s.kept else None
                    lost.append({"case_id": a.case_id, "attempt_id": a.attempt_id, "stage": t.stage,
                                 "lost": s.lost, "lost_ref": p.reference if p else None, "lost_grade": s.lost_grade,
                                 "kept": s.kept, "kept_ref": k.reference if k else None, "kept_grade": s.kept_grade,
                                 "contribution": s.contribution, "group": s.group})
            d = path_discovery(a.attempt_id, self.by_attempt_events[a.attempt_id], grades)
            for lbl in d.paths:
                discovery[lbl]["returned"] += d.paths[lbl]
                discovery[lbl]["strong"] += d.strong[lbl]
                discovery[lbl]["unique_strong"] += len(d.unique_strong[lbl])
                for other, v in d.overlap[lbl].items():
                    overlap[lbl][other] += v
            missing_known += len(d.missing_known_strong)
        stages = []
        for stage, ts in sorted(per_stage.items(), key=lambda kv: mean(seq[kv[0]])):
            contributing = list(dict.fromkeys(t.attempt_id for t in ts))

            def figures(group: list) -> dict[str, Any]:
                notes = list(dict.fromkeys(n for t in group for n in t.approximations))
                return {k: fig(v["mean"], f"transition.{k}", numerator=None, denominator=v["n"],
                               scope=f"for each question, the step's runs "
                                     f"{'added up' if k in COUNTS and not group[0].retrieval else 'averaged'} "
                                     f"(one per collection where it runs per collection), then the average over "
                                     f"{v['n']} of {v['of']} questions, those where it applies",
                               version=TRANSITIONS_VERSION, exclusions=notes,
                               contributing=list(dict.fromkeys(t.attempt_id for t in group)))
                        for k, v in macro_average(group).items()}

            by_col: dict[str, list] = defaultdict(list)
            for t in ts:
                if t.collection is not None:
                    by_col[t.collection].append(t)
            stages.append({"stage": stage, "attempts": len(contributing), "instances": len(ts),
                           "retrieval": ts[0].retrieval, "figures": figures(ts),
                           "per_collection": {c: figures(g) for c, g in sorted(by_col.items())}
                           if len(by_col) > 1 else {},
                           "out_grades": _sum_hist(t.out_grades for t in ts),
                           "in_grades": None if ts[0].retrieval else _sum_hist(t.in_grades for t in ts if t.in_grades)})
        lost.sort(key=lambda x: (-x["lost_grade"], x["case_id"], x["stage"]))
        return {**self._head(), "view": "trace", "arm": arm, "attempts": len(attempts), "stages": stages,
                "lost_strong": lost, "paths": dict(discovery), "overlap": {k: dict(v) for k, v in overlap.items()},
                "missing_known_strong": missing_known,
                "stage_costs": self._stage_costs(attempts), "bypass": self._bypass(arm)}

    @cached_property
    def _spans_by_attempt(self) -> dict[str, list[ProviderSpan]]:
        out: dict[str, list[ProviderSpan]] = defaultdict(list)
        for s in self.spans:
            # Costs read these whole; a shared copy (`cache_hit`, a replayed capture's calls)
            # took no time here, so every timing below leaves it out.
            if s.attempt_id and s.stage != OPTIONAL_STAGE:
                out[s.attempt_id].append(s)
        return out

    @cached_property
    def _paths(self) -> dict[str, tuple[set[str], float]]:
        """Each attempt's critical path (span ids) and its length in ms."""
        out = {}
        for aid, spans in self._spans_by_attempt.items():
            path, total = critical_path([s for s in spans if not s.cache_hit])
            out[aid] = (set(path), total / 1e6)
        return out

    def _stage_costs(self, attempts: list[Attempt]) -> dict[str, Any]:
        """Per provider-call stage (the span's stage, so HyDE's embedding is under ``embed``):
        estimated cost and the time its calls spend on the critical path, averaged over the
        attempts that recorded spans. Cost is unknown when no span of the stage is priced."""
        ids = [a.attempt_id for a in attempts if self._spans_by_attempt.get(a.attempt_id)]
        with_spans = set(ids)
        timed = {a.attempt_id for a in attempts if a.latency_eligible and a.attempt_id in with_spans}
        cost: dict[str, float] = defaultdict(float)
        priced: dict[str, bool] = defaultdict(bool)
        delay: dict[str, float] = defaultdict(float)
        for aid in ids:
            on_path = self._paths[aid][0]
            for s in self._spans_by_attempt[aid]:
                cost[s.stage] += float(s.standalone_cost_usd or 0)
                priced[s.stage] |= s.standalone_cost_usd is not None
                if aid in timed and not s.cache_hit:
                    delay[s.stage] += (s.end_ns - s.start_ns) / 1e6 if s.span_id in on_path else 0.0
        n = len(ids)
        no_spans = len(attempts) - n
        excl = [f"{no_spans} attempt(s) recorded no provider calls"] if no_spans else []
        return {stage: {
            "cost_per_attempt": fig(cost[stage] / n if n and priced[stage] else None, "stage_cost", unit="usd",
                                    denominator=n, version=self.r.manifest.pricing_date or "no pricing date",
                                    scope="estimated standalone cost of this provider-call stage, per attempt",
                                    exclusions=excl + ([] if priced[stage] else ["no priced spans"]),
                                    contributing=ids),
            "critical_path_ms": fig(delay[stage] / len(timed) if timed else None, "stage_critical_delay",
                                    unit="ms", denominator=len(timed), version="timing-v1",
                                    exclusions=[f"{n - len(timed)} attempt(s) with no counted timing "
                                                "(fake clock or not latency-eligible)"] if n > len(timed) else [],
                                    scope="time this provider-call stage spends on the attempt's critical path, "
                                          "per latency-eligible attempt", contributing=sorted(timed)),
        } for stage in sorted(set(cost) | set(delay))}

    def _bypass(self, arm: str) -> dict[str, Any]:
        """For each optional stage the arm runs, the matched bypass: the one arm of the same
        family (no registry pipeline, or the same pipeline with that stage's digit turned off)
        and the same settings, differing only in that stage. Q, cost and critical path are all
        taken over the paired questions both arms scored."""
        arms = {a.arm_id: a for a in self.r.manifest.arms if a.arm_id in self.arm_ids}
        me = arms.get(arm)
        if me is None:
            return {}
        out: dict[str, Any] = {}
        for i, (stage, field) in enumerate((("hyde", "hyde"), ("cohere", "dedicated_rerank"),
                                            ("listwise", "listwise_rerank"))):
            if not getattr(me, field):
                continue
            code = me.code[:i] + "0" + me.code[i + 1:]
            if me.pipeline is not None and not re.search(rf"_{me.code}$", me.pipeline):
                out[stage] = {"bypass_arm": None, "reason": f"pipeline {me.pipeline} has no family of variants"}
                continue
            want_pipeline = None if me.pipeline is None else me.pipeline[:-3] + code
            matches = sorted(a.arm_id for a in arms.values()
                             if a.code == code and a.settings == me.settings and a.pipeline == want_pipeline)
            if len(matches) != 1:
                out[stage] = {"bypass_arm": None,
                              "reason": "no arm differs from this one only in this stage" if not matches
                              else f"several arms qualify ({', '.join(matches)})"}
                continue
            other = matches[0]
            cases = self.paired_cases
            case_set = set(cases)
            q = [self.case_q[arm][c] - self.case_q[other][c] for c in cases]

            def totals(a_id: str) -> tuple[float | None, float | None, int]:
                atts = [a for a in self.latest if a.arm_id == a_id and a.case_id in case_set
                        and self._spans_by_attempt.get(a.attempt_id)]
                spans = [s for a in atts for s in self._spans_by_attempt[a.attempt_id]]
                cost = (sum(float(s.standalone_cost_usd or 0) for s in spans) / len(atts)
                        if atts and any(s.standalone_cost_usd is not None for s in spans) else None)
                ms = [self._paths[a.attempt_id][1] for a in atts if a.latency_eligible]
                return cost, median(ms) if ms else None, len(atts)

            (c1, p1, n1), (c2, p2, n2) = totals(arm), totals(other)
            scope = f"candidate minus {other} over the {len(cases)} paired questions both scored"
            out[stage] = {
                "bypass_arm": other,
                "q_delta": fig(mean(q) if q else None, "bypass_q_delta", denominator=len(q), version=self.version,
                               scope=scope),
                "cost_delta_per_attempt": fig(None if c1 is None or c2 is None else c1 - c2, "bypass_cost_delta",
                                              unit="usd", denominator=n1 + n2,
                                              scope=scope + "; per attempt with provider calls, an unpriced "
                                                            "(free) call counting $0",
                                              version=self.r.manifest.pricing_date or "no pricing date",
                                              exclusions=[] if c1 is not None and c2 is not None
                                              else ["no priced provider calls"]),
                "critical_path_delta_ms": fig(None if p1 is None or p2 is None else p1 - p2, "bypass_path_delta",
                                              unit="ms", denominator=n1 + n2, version="timing-v1",
                                              scope=scope + " (difference of medians over latency-eligible "
                                                            "attempts)",
                                              exclusions=[] if p1 is not None and p2 is not None
                                              else ["no latency-eligible attempts"]),
            }
        return out

    def transition(self, arm: str, stage: str, case_id: str | None = None) -> dict[str, Any]:
        """One stage of one arm, question by question (G11): every passage the stage saw, with its
        input and output ranks, decision, reason and incoming pool grade; for each strong passage
        it cut, the weakest kept passage that took its place; and the instance's ceiling figures.
        ``case_id`` narrows it to one question."""
        if arm not in self.arm_ids:
            raise ValueError(f"unknown arm {arm!r}")
        if case_id is not None and case_id not in self.r.cases:
            raise ValueError(f"unknown question {case_id!r}")
        attempts = [a for a in self.latest if a.arm_id == arm and scorable(a) and a.case_id in self.r.cases
                    and (case_id is None or a.case_id == case_id)]
        questions = []
        for a in sorted(attempts, key=lambda x: (x.case_id, x.attempt_id)):
            evs = [e for e in self.by_attempt_events[a.attempt_id] if e.stage == stage and e.decision != "attached"]
            if not evs:
                continue
            grades = self.pool_grades(a.case_id)
            contrib = contributions_for(self.judgments, a.displayed_set_hash)
            ts = {t.stage_id: t for t in transitions(a.attempt_id, self.by_attempt_events[a.attempt_id], grades,
                                                     contrib) if t.stage == stage}
            by_instance: dict[str, list] = defaultdict(list)
            for e in evs:
                by_instance[e.stage_id].append(e)
            instances = []
            for sid, ievs in sorted(by_instance.items(), key=lambda kv: kv[1][0].stage_seq):
                t = ts.get(sid)
                subs = {s.lost: s for s in t.lost_strong} if t else {}
                rows = []
                for e in sorted(ievs, key=lambda e: (e.input_rank is None, e.input_rank or 0,
                                                     e.output_rank is None, e.output_rank or 0, e.passage_id)):
                    p = self.r.passage_records.get(e.passage_id)
                    s = subs.get(e.passage_id)
                    k = self.r.passage_records.get(s.kept) if s and s.kept else None
                    rows.append({"passage_id": e.passage_id, "reference": p.reference if p else None,
                                 "collection": e.collection, "path_label": e.path_label,
                                 "input_rank": e.input_rank, "output_rank": e.output_rank, "decision": e.decision,
                                 "reason": e.reason, "merged_into": e.merged_into, "grade": grades.get(e.passage_id),
                                 "substitute": None if s is None else {
                                     "passage_id": s.kept, "reference": k.reference if k else None,
                                     "grade": s.kept_grade, "contribution": s.contribution}})
                instances.append({
                    "stage_id": sid, "stage_seq": ievs[0].stage_seq,
                    "collection": t.collection if t else None,
                    "figures": None if t is None else {
                        k: getattr(t, k) for k in ("n_in", "n_out", "k", "strong_in", "strong_out",
                                                   "retained_gain", "legal_best_gain", "topk_incoming_gain",
                                                   "unconstrained_best_gain", "efficiency", "cap_cost")},
                    "in_grades": t.in_grades if t else None, "out_grades": t.out_grades if t else None,
                    "approximations": list(t.approximations) if t else [], "passages": rows})
            questions.append({"case_id": a.case_id, "question": self.r.cases[a.case_id].question,
                              "attempt_id": a.attempt_id, "repetition": a.repetition, "instances": instances})
        stages = sorted({e.stage for a in self.latest if a.arm_id == arm for e in self.by_attempt_events[a.attempt_id]
                         if e.decision != "attached"},
                        key=lambda s: min(e.stage_seq for a in self.latest if a.arm_id == arm
                                          for e in self.by_attempt_events[a.attempt_id] if e.stage == s))
        if stage not in stages:
            raise ValueError(f"arm {arm!r} has no stage {stage!r}")
        return {**self._head(), "view": "transition", "arm": arm, "stage": stage, "case_id": case_id,
                "retrieval": stage.startswith("retrieve:"), "stages": stages, "questions": questions,
                "note": "Place in: where the passage stood in the list this step received; place out: where it "
                        "stood in the list it passed on. A dash means it had no such place: a step that finds "
                        "passages or merges several lists receives no single list, and a cut passage is not passed "
                        "on. \"Kept in its place\" is empty unless the step cut a strong passage. Grades are the judge's grades for the question (? means "
                        "not graded). When a strong passage was cut, \"kept in its place\" names the weakest "
                        "passage this step kept in the same group (the same collection, for a step that works "
                        "collection by collection)."}

    # -- 4. Latency ------------------------------------------------------------------

    def _milestones(self, a: Attempt) -> tuple[float | None, float | None]:
        """(first backend result, first grade 3+ displayed) in ms.

        First backend result: the first retrieval span's end after the attempt's first span;
        None when the run records no retrieval spans (live runs record paid calls only).
        First grade 3+ displayed: the attempt's own time when it displayed a grade 3+ card.
        An in-process attempt ends when ranking returns, and the stream sends every card
        together after ranking, so this is a lower bound: it leaves out the card lookups
        before the first card is sent and the browser."""
        spans = [s for s in self.spans if s.attempt_id == a.attempt_id and s.stage not in (OPTIONAL_STAGE, "judge")
                 and not s.cache_hit]
        retrieved = [s.end_ns for s in spans if s.stage.startswith("retrieve:")]
        first = (min(retrieved) - min(s.start_ns for s in spans)) / 1e6 if retrieved else None
        strong = any((self.grade(a.case_id, p) or 0) >= 3 for p in self.shown(a))
        return first, _ms(a) if strong else None

    def latency(self, attempt_id: str | None = None) -> dict[str, Any]:
        per_arm = {}
        for arm in self.arm_ids:
            mine = [a for a in self.latest if a.arm_id == arm]
            timed = {a.attempt_id: self._milestones(a) for a in mine if a.latency_eligible}
            firsts = sorted(m[0] for m in timed.values() if m[0] is not None)
            strongs = sorted(m[1] for m in timed.values() if m[1] is not None)
            lat = sorted(m for a in mine if a.latency_eligible and (m := _ms(a)) is not None)
            per_arm[arm] = {"values": lat, "median": fig(median(lat) if lat else None, "latency", denominator=len(lat),
                                                         unit="ms", version="timing-v1", scope="searches with a usable time",
                                                         contributing=[a.attempt_id for a in mine
                                                                       if a.latency_eligible and _ms(a) is not None]),
                            "first_backend_result": fig(
                                median(firsts) if firsts else None, "first_backend_result", denominator=len(firsts),
                                unit="ms", version="timing-v1",
                                scope="latency-eligible attempts with retrieval spans: first retrieval span's end "
                                      "after the first span (live runs record paid calls only, so none)",
                                contributing=[k for k, m in timed.items() if m[0] is not None]),
                            "first_strong_displayed": fig(
                                median(strongs) if strongs else None, "first_strong_displayed", denominator=len(strongs),
                                unit="ms", version="timing-v1",
                                scope="latency-eligible attempts that displayed a grade 3+ card: the attempt's time, "
                                      "which ends with ranking; a lower bound (no card lookups, no browser render)",
                                exclusions=[f"{len(timed) - len(strongs)} attempt(s) displayed no grade 3+ card or have no finish time"]
                                if len(strongs) < len(timed) else [],
                                contributing=[k for k, m in timed.items() if m[1] is not None]),
                            "p95": _p(lat, 0.95), "min": lat[0] if lat else None, "max": lat[-1] if lat else None,
                            "attempts": [{"attempt_id": a.attempt_id, "case_id": a.case_id, "ms": _ms(a),
                                          "completion": a.completion} for a in mine]}
        out = {**self._head(), "view": "latency", "per_arm": per_arm,
               "missing": ["the time the browser takes to draw the page"],
               "missing_reason": "These runs have no browser. The time until the first strong card appears is when "
                                 "ranking ends, since every card is sent at once."}
        if attempt_id is not None:
            a = next((x for x in self.latest if x.attempt_id == attempt_id), None)
            if a is None:
                raise ValueError(f"unknown attempt {attempt_id!r}")
            spans = [s for s in self.spans if s.attempt_id == attempt_id and not s.cache_hit]
            path, total = critical_path(spans)
            stage_of = {s.span_id: s.stage for s in spans}
            t0 = min((s.start_ns for s in spans), default=0)
            retrieval_end = [s.end_ns for s in spans if s.stage.startswith("retrieve:")]
            out["waterfall"] = {
                "attempt_id": attempt_id, "arm_id": a.arm_id, "case_id": a.case_id,
                "spans": [{"span_id": s.span_id, "stage": s.stage, "provider": s.provider,
                           "start_ms": (s.start_ns - t0) / 1e6, "end_ms": (s.end_ns - t0) / 1e6,
                           "queue_ms": s.queue_ns / 1e6, "throttle_ms": s.throttle_ns / 1e6, "retries": s.retries,
                           "critical": s.span_id in path} for s in sorted(spans, key=lambda s: (s.start_ns, s.end_ns))],
                "critical_path": fig(total / 1e6, "critical_path", unit="ms", version="timing-v1",
                                     numerator=" + ".join(stage_of[p] for p in path) or None,
                                     scope="from the first call's start to the last call's end, following only the calls the search waited on",
                                     contributing=path),
                "sum_of_durations_ms": sum(s.end_ns - s.start_ns for s in spans) / 1e6,
                "first_backend_result_ms": (min(retrieval_end) - t0) / 1e6 if retrieval_end else None,
                "attempt_ms": _ms(a),
            }
        return out

    # -- 5. Cost ---------------------------------------------------------------------

    def _arm_cost(self, arm: str) -> dict[str, Any]:
        """An arm's evaluation cost. Optional explanations are not part of a search's result
        and are reported apart (``cost()["explanations"]``)."""
        ids = {a.attempt_id for a in self.latest if a.arm_id == arm}
        spans = [s for s in self.spans if s.attempt_id in ids and s.stage != OPTIONAL_STAGE]
        # The estimate is standalone: an attempt that replayed a shared capture carries that
        # capture's calls as `cache_hit` copies, so it costs what it would alone. Spend counts
        # only what was paid, and a copy paid nothing.
        est = sum((s.standalone_cost_usd or Decimal(0) for s in spans), Decimal(0))
        spend = sum((s.cost_usd or Decimal(0) for s in spans if s.billing == "paid" and not s.cache_hit), Decimal(0))
        shared = sum((s.standalone_cost_usd or Decimal(0) for s in spans if s.cache_hit), Decimal(0))
        return {"estimate": float(est), "spend": float(spend), "shared": float(shared),
                "per_attempt": float(est) / len(ids) if ids else None,
                "span_ids": [s.span_id for s in spans if s.standalone_cost_usd is not None],
                "shared_ids": [s.span_id for s in spans if s.cache_hit],
                "pricing": self.r.manifest.pricing_date or "no pricing date"}

    def _counted_once(self) -> set[str]:
        """The shared copies (`cache_hit`) that stand for their purchase in this view: the
        first copy of each paid call that is not among the view's spans itself (bought in
        an earlier run, or by a setup the view leaves out). Every other copy is reuse."""
        present = {s.span_id for s in self.spans if not s.cache_hit}
        out: dict[str, str] = {}
        for s in self.spans:
            if s.cache_hit and s.parent_span_id not in present:
                out.setdefault(s.parent_span_id or s.span_id, s.span_id)
        return set(out.values())

    def cost(self) -> dict[str, Any]:
        attempt_arm = {a.attempt_id: a.arm_id for a in self.latest}
        by: dict[str, dict[str, dict[str, Any]]] = {"stage": {}, "provider": {}}
        stands_for = self._counted_once()
        for s in self.spans:
            for dim, k in (("stage", s.stage), ("provider", s.provider)):
                row = by[dim].setdefault(k, {"calls": 0, "estimate": 0.0, "spend": 0.0, "usage": defaultdict(float),
                                             "billing": set(), "reused": 0})
                if s.cache_hit and s.span_id not in stands_for:  # counted once, where it was bought
                    row["reused"] += 1
                    continue
                row["calls"] += 1
                row["estimate"] += float(s.standalone_cost_usd or 0)
                row["spend"] += float(s.cost_usd or 0) if s.billing == "paid" else 0.0
                row["billing"].add(s.billing)
                for u, v in s.usage.items():
                    row["usage"][u] += v
        for dim in by.values():
            for row in dim.values():
                row["usage"] = dict(row["usage"])
                row["billing"] = sorted(row["billing"])
        arms = []
        for arm in self.arm_ids:
            c = self._arm_cost(arm)
            mine = [a for a in self.latest if a.arm_id == arm]
            ok = [a for a in mine if a.completion == "completed"]
            arms.append({"arm_id": arm, "spend": fig(c["spend"], "spend", unit="usd", version="spend-v1",
                                                     scope="calls that were actually paid for", contributing=c["span_ids"]),
                         "estimate": fig(c["estimate"], "cost_estimate", unit="usd", version=c["pricing"],
                                         scope="what every search used, at the run's fixed prices, failed ones included",
                                         contributing=c["span_ids"]),
                         "per_attempt": c["per_attempt"],
                         "shared": fig(c["shared"], "cost_shared", unit="usd", version=c["pricing"],
                                       scope="the part of the estimate that is retrieval bought once and reused "
                                             "here", contributing=c["shared_ids"]),
                         "per_success": fig(c["estimate"] / len(ok) if ok else None, "cost_per_success", unit="usd",
                                            numerator=c["estimate"], denominator=len(ok), version=c["pricing"],
                                            scope="the estimated cost of all searches divided by the ones that finished",
                                            contributing=c["span_ids"])})
        judge = [s for s in self.spans if s.stage == "judge"]
        explain = [s for s in self.spans if s.stage == OPTIONAL_STAGE]
        per_attempt = defaultdict(float)
        for s in self.spans:
            if s.attempt_id:  # standalone: a shared copy counts toward each attempt that reused it
                per_attempt[s.attempt_id] += float(s.standalone_cost_usd or 0)
        return {**self._head(), "view": "cost", "by_stage": by["stage"], "by_provider": by["provider"], "arms_data": arms,
                "per_attempt": [{"attempt_id": k, "arm_id": attempt_arm.get(k), "estimate": v}
                                for k, v in sorted(per_attempt.items())],
                "judge": {"calls": len(judge), "billing": sorted({s.billing for s in judge}),
                          "usage": _sum_usage(s.usage for s in judge),
                          "note": "Grading runs on a subscription or is simulated, so it never costs production money."},
                "explanations": {"calls": len(explain),
                                 "estimate": fig(sum(float(s.standalone_cost_usd or 0) for s in explain),
                                                 "cost_estimate", unit="usd",
                                                 version=self.r.manifest.pricing_date or "no pricing date",
                                                 scope="the optional explanations shown under the cards, counted apart "
                                                       "from every setup's cost",
                                                 contributing=[s.span_id for s in explain])},
                "pricing_date": self.r.manifest.pricing_date,
                "missing": ["costs at today's prices"],
                "missing_reason": "Working out today's prices needs each call's usage by model; live runs record "
                                  "dollars per step and practice runs record usage without a model, so only the "
                                  "run's fixed prices apply.",
                "note": "Estimates multiply what each call used (tokens, searches) by the run's fixed prices. Money spent "
                        "counts only calls that were actually paid for. Retrieval that searches share is bought once "
                        "and reused: the step and provider totals count it once (\"Reused\" says how many more "
                        "times it served), and each setup's estimate includes it, as if that setup ran alone. A "
                        "call whose usage was not recorded is estimated at the most it could have cost. The optional explanations are counted apart "
                        "from the setups (this run does not record them yet)."}


    # -- 6. Reliability --------------------------------------------------------------

    def citations(self) -> dict[str, Any]:
        """What citation-directed retrieval added, lost and cost (#728): ``citation_view``."""
        from theoeval.citation_view import build

        return build(self)

    def reliability(self) -> dict[str, Any]:
        sets = set_grades(self.judgments)
        arms = []
        for arm in self.arm_ids:
            mine = [a for a in self.latest if a.arm_id == arm]
            first = [a for a in mine if a.parent_attempt_id is None]
            retries = [a for a in mine if a.parent_attempt_id is not None]
            unjudged = sum(1 for a in mine if scorable(a) for p in self.shown(a) if self.grade(a.case_id, p) is None)
            # An empty display has no set to judge (it scores zero), so it is never missing one.
            no_set = [a.attempt_id for a in mine if scorable(a) and self.shown(a) and a.displayed_set_hash not in sets]
            arms.append({
                "arm_id": arm,
                "first_attempts": len(first),
                "first_attempt_success": fig(sum(a.completion == "completed" for a in first) / len(first) if first else None,
                                             "reliability", numerator=sum(a.completion == "completed" for a in first),
                                             denominator=len(first), version="reliability-v1",
                                             scope="searches that finished on their first try", contributing=[a.attempt_id for a in first]),
                "retries": [{"attempt_id": a.attempt_id, "parent": a.parent_attempt_id, "case_id": a.case_id,
                             "completion": a.completion} for a in retries],
                "failures": [{"attempt_id": a.attempt_id, "case_id": a.case_id, "completion": a.completion,
                              "reason": a.reason} for a in mine if a.completion in ("failed", "abandoned")],
                "degraded": [{"attempt_id": a.attempt_id, "case_id": a.case_id, "degradations": list(a.degradations),
                              "reason": a.reason} for a in mine if a.completion == "degraded"],
                "unjudged_cards": unjudged, "missing_set_judgments": no_set,
                "experienced_success": fig(
                    len({a.case_id for a in mine if a.completion == "completed"}) / len({a.case_id for a in mine})
                    if mine else None, "experienced_success", version="reliability-v1",
                    numerator=len({a.case_id for a in mine if a.completion == "completed"}),
                    denominator=len({a.case_id for a in mine}), scope="questions where the reader got results in the end, after any second try; a fallback does not count",
                    contributing=[a.attempt_id for a in mine]),
            })
        stability = self._stability()
        reps = defaultdict(list)
        for j in self.judgments:
            # A synthetic queue judgment (the judging sample) copies a fixture grade: not a draw.
            if j.backend == "synthetic" and j.batch_id is not None:
                continue
            if j.task == "passage" and j.status == "valid" and j.grade is not None:
                # One group per request: a passage shown with two contexts is two subjects, never
                # one passage "graded twice".
                reps[(j.case_id, j.passage_id, j.context_variant, j.subject_hash)].append(j.grade)
        raw_grades: dict[tuple[str, str | None], list[int]] = defaultdict(list)
        for (c, p, variant, _), gs in reps.items():
            if variant == "raw":
                raw_grades[(c, p)] += gs
        repeated = [g for g in reps.values() if len(g) > 1]
        calibration = None if not repeated else {
            "items": len(repeated),
            "exact": mean(len(set(g)) == 1 for g in repeated),
            "within_one": mean(max(g) - min(g) <= 1 for g in repeated),
            "severe": sum(max(g) - min(g) >= 2 for g in repeated)}
        # One passage can be displayed with several attached contexts, each its own judged
        # subject: compare each displayed subject with the passage's raw grade, never a pool of them.
        shown_draws: dict[tuple[str, str, str], list[int]] = defaultdict(list)
        for j in self.judgments:
            if j.backend == "synthetic" and j.batch_id is not None:
                continue  # a synthetic queue's copy, as in the calibration counts above
            if (j.task == "passage" and j.status == "valid" and j.grade is not None and j.passage_id
                    and j.context_variant == "displayed"):
                shown_draws[(j.case_id, j.passage_id, j.subject_hash)].append(j.grade)
        compared = [(k, g) for k, g in sorted(shown_draws.items()) if (k[0], k[1]) in raw_grades]
        differ = []
        for (c, p, subject), grades in compared:
            raw, shown = median_low(raw_grades[(c, p)]), median_low(grades)
            if raw != shown:
                rec = self.r.passage_records.get(p)
                differ.append({"case_id": c, "passage_id": p, "subject_hash": subject,
                               "reference": rec.reference if rec else None, "raw": raw, "displayed": shown})
        context = {
            "judged_both": len(compared), "disagreements": differ,
            "higher": sum(d["displayed"] > d["raw"] for d in differ),
            "lower": sum(d["displayed"] < d["raw"] for d in differ),
            "note": "Each passage graded alone (raw: the quality of what the search found) and with an attached "
                    "context the reader sees beside it (displayed: the quality of the card the reader gets), one "
                    "row per context. The two are kept apart and never added together: R and nDCG use the raw "
                    "grade; Y and P use the displayed grade in its place. A disagreement shows where the context "
                    "changes what the passage means."
                    if compared else
                    "No passage in this run was graded both alone and with its displayed context."}
        prefs = [j for j in self.judgments if j.task == "preference" and j.status == "valid"]
        statuses = defaultdict(int)
        for j in self.judgments:
            statuses[j.status] += 1
        judging = judge_state(self.r.path, self.r.path.parent.parent)
        pauses = (judging["queue"] or {}).get("limits", {}).get("subscription", []) if judging["queue"] else []
        return {**self._head(), "view": "reliability", "arms_data": arms, "stability": stability,
                "judge": {"statuses": dict(statuses), "calibration": calibration,
                          "calibration_note": None if calibration else
                          "No passage was graded twice in this run, so the judge's consistency is not measured.",
                          "preferences": len(prefs), "swapped": sum(bool(j.swapped) for j in prefs),
                          "context": context},
                "judging": judging,
                "quota_pauses": pauses,
                "quota_note": (f"Grading paused {len(pauses)} time(s) at the subscription's usage limit." if pauses
                               else "Grading never had to pause for the subscription's usage limit.")}

    def _stability(self) -> list[dict[str, Any]]:
        """Per question and arm, against the baseline: displayed-set overlap (Jaccard),
        whether the first strong card is the same passage, and the paired Q difference."""
        if not self.baseline:
            return []
        out = []
        base = {a.case_id: a for a in self.latest if a.arm_id == self.baseline and scorable(a)}
        for a in self.latest:
            if a.arm_id == self.baseline or not scorable(a) or a.case_id not in base:
                continue
            b = base[a.case_id]
            sa, sb = set(self.shown(a)), set(self.shown(b))

            def first_strong(x: Attempt) -> str | None:
                return next((p for p in self.shown(x) if (self.grade(x.case_id, p) or 0) >= 3), None)
            qa, qb = self.case_q[a.arm_id].get(a.case_id), self.case_q[self.baseline].get(a.case_id)
            out.append({"case_id": a.case_id, "arm_id": a.arm_id,
                        "overlap": len(sa & sb) / len(sa | sb) if sa | sb else None,
                        "same_first_strong": first_strong(a) == first_strong(b) if first_strong(b) else None,
                        "q_diff": None if qa is None or qb is None else qa - qb})
        return out


def _same(a: Profile, b: Profile) -> bool:
    return (a.weights == b.weights and a.signal == b.signal and a.yield_scale == b.yield_scale
            and a.yield_values == b.yield_values and a.signal_values == b.signal_values and a.k == b.k)


def _sum_hist(hists: Iterable[dict[str, int] | None]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for h in hists:
        for k, v in (h or {}).items():
            out[k] += v
    return dict(out)


def _sum_usage(usages: Iterable[dict[str, float]]) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for u in usages:
        for k, v in u.items():
            out[k] += v
    return dict(out)
