"""How much a search's results move when nothing was changed, and which step moves them.

The stabilization study (docs/eval/stabilization-study.md) runs each question several times in
a nested design: **draws** repeat the whole search (repetitions), and inside a draw **replicas**
rerank the very same retrieved passages again (``plan``/``run --replicas K`` copies each setup;
copies share one retrieval capture). Judge draws repeat the grading of fixed results. So:

- replicas of one draw differ only by the **rerankers**;
- draw averages differ by **retrieval** on top of that. The same setup without HyDE shows what
  retrieval moves by itself; the excess with HyDE is **HyDE's**;
- judge draws of one result differ only by the **judge**.

Two measures. *Overlap* needs no judge: the share of passages two runs have in common
(Jaccard: shared over all). *Shown quality* is 0 to 100: each shown passage's gain
(2^grade - 1), discounted by its position, over the same list all graded 4. It is not the
platform's score: it needs grades only for what was shown, and asks nothing about what was
missed, so it suits repeats of one question and not a ranking of setups.

A repeat that shows other passages also meets other grading errors, so one grading makes the
judge's noise look like the search's. With two or more gradings each search component is
estimated *across* them (:func:`shared`): errors made in different gradings are independent and
cancel. With one, the report says the components still hold judge noise.

Variances are estimated per question (nested analysis of variance), averaged over questions,
and only then floored at zero.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from pathlib import Path
from statistics import mean, variance
from typing import Any

from theoeval.artifacts import RunDir, latest_attempts
from theoeval.bootstrap import mean_interval
from theoeval.hashing import passage_subject_hash
from theoeval.records import Attempt, Judgment, Passage, StageEvent
from theoeval.scoring_run import displayed, scorable

REPLICA = re.compile(r"^(?P<arm>.+)~(?P<n>\d+)$")
STAGES = (("fuse", "found and merged"), ("seat_trim", "sent to the final rerank"), ("display", "shown"))


def replica_id(arm_id: str, n: int) -> str:
    """The ``n``-th copy's id: the setup's own id for the first, ``id~2``, ``id~3``... after."""
    return arm_id if n == 1 else f"{arm_id}~{n}"


def base_arm(arm_id: str) -> str:
    m = REPLICA.match(arm_id)
    return m["arm"] if m else arm_id


def jaccard(a: Iterable[str], b: Iterable[str]) -> float | None:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else None


def shown_quality(grades: Sequence[int]) -> float:
    """0 to 100, the grades in shown order."""
    weights = [1 / math.log2(n + 2) for n in range(len(grades))]
    return 100 * sum(w * (2**g - 1) for w, g in zip(weights, grades)) / (15 * sum(weights))


def nested(values: Mapping[int, Sequence[float]]) -> tuple[float, float] | None:
    """(within-draw variance, between-draw variance) of one question's replicas by draw. The
    second is unbiased, so it can be negative. None without two draws and a repeated one."""
    groups = [v for v in values.values() if v]
    df = sum(len(v) - 1 for v in groups)
    if len(groups) < 2 or df < 1:
        return None
    within = sum((len(v) - 1) * variance(v) for v in groups if len(v) > 1) / df
    return within, variance([mean(v) for v in groups]) - within * mean(1 / len(v) for v in groups)


def shared(gradings: Sequence[Mapping[int, Sequence[float]]]) -> tuple[float, float] | None:
    """:func:`nested` for the movement every grading agrees on. ``gradings`` holds the same
    replicas by draw, once per grading; averaged over pairs of gradings, each pair's covariance
    components are (nested(a + b) - nested(a) - nested(b)) / 2. One grading gives ``nested``."""
    if len(gradings) == 1:
        return nested(gradings[0])
    parts = []
    for a, b in combinations(gradings, 2):
        both = nested({d: [x + y for x, y in zip(a[d], b[d], strict=True)] for d in a})
        one, two = nested(a), nested(b)
        if both is None or one is None or two is None:
            return None
        parts.append([(both[i] - one[i] - two[i]) / 2 for i in (0, 1)])
    return (mean(p[0] for p in parts), mean(p[1] for p in parts)) if parts else None


def _component(per_case: Mapping[str, float]) -> dict[str, Any] | None:
    if not per_case:
        return None
    interval = mean_interval(per_case)

    def sd(x: float) -> float:
        return round(math.sqrt(max(0.0, x)), 2)
    return {"variance": round(mean(per_case.values()), 3), "sd": sd(mean(per_case.values())),
            "sd_interval": [sd(x) for x in interval] if interval else None, "questions": len(per_case)}


def analyse(run_id: str, home: Path | None = None, *, judged: str | None = None,
            without_hyde: str | None = None) -> dict[str, Any]:
    """The study's figures for ``run_id``; quality needs ``judged``, the judging run of what it
    showed. ``without_hyde`` names the setup whose retrieval spread is subtracted for HyDE."""
    rd = RunDir.open(run_id, home)
    attempts = [a for a in latest_attempts(rd.iter(Attempt)) if scorable(a)]
    keep = {a.attempt_id for a in attempts}
    events: dict[str, list[StageEvent]] = defaultdict(list)
    for e in rd.iter(StageEvent):
        if e.attempt_id in keep:
            events[e.attempt_id].append(e)
    subject = {p.passage_id: passage_subject_hash(p.model_copy(update={"context_sha256": None}))
               for p in rd.iter(Passage)}
    kept: dict[tuple[str, str], list[str]] = {}
    for a in attempts:
        for stage, _ in STAGES:
            kept[a.attempt_id, stage] = (displayed(events[a.attempt_id], a.attempt_id) if stage == "display" else
                                         [e.passage_id for e in events[a.attempt_id]
                                          if e.stage == stage and e.decision == "kept"])

    # (case, subject) -> judge draw -> grade
    grades: dict[tuple[str, str], dict[int, int]] = defaultdict(dict)
    if judged is not None:
        judging = RunDir.open(judged, home)
        if judging.manifest().parent_run_id != run_id:
            raise ValueError(f"{judged} judges {judging.manifest().parent_run_id}, not {run_id}")
        for j in judging.iter(Judgment):
            if j.task == "passage" and j.status == "valid" and j.context_variant == "raw" and j.grade is not None:
                grades[j.case_id, j.subject_hash][j.repetition] = j.grade
    judge_draws = sorted({d for g in grades.values() for d in g})

    def quality(a: Attempt, draw: int) -> float | None:
        out = []
        for pid in kept[a.attempt_id, "display"]:
            got = grades.get((a.case_id, subject.get(pid, "")), {})
            g = got.get(draw)
            if g is None:
                return None
            out.append(g)
        return shown_quality(out) if out else None

    setups: dict[str, dict[str, Any]] = {}
    retrieval_var: dict[str, dict[str, float]] = {}
    for arm in sorted({base_arm(a.arm_id) for a in attempts}):
        mine: dict[str, list[Attempt]] = defaultdict(list)
        for a in attempts:
            if base_arm(a.arm_id) == arm:
                mine[a.case_id].append(a)
        overlap = {}
        for stage, what in STAGES:
            same: dict[str, float] = {}
            across: dict[str, float] = {}
            for case, group in mine.items():
                pairs: dict[bool, list[float]] = {True: [], False: []}
                for x, y in combinations(group, 2):
                    j = jaccard(kept[x.attempt_id, stage], kept[y.attempt_id, stage])
                    if j is not None:
                        pairs[x.repetition == y.repetition].append(j)
                if pairs[True]:
                    same[case] = mean(pairs[True])
                if pairs[False]:
                    across[case] = mean(pairs[False])
            overlap[stage] = {"what": what,
                              "same_retrieval": round(mean(same.values()), 3) if same else None,
                              "whole_search": round(mean(across.values()), 3) if across else None}
        rerank: dict[str, float] = {}
        retrieval: dict[str, float] = {}
        judge: dict[str, float] = {}
        levels: list[float] = []
        ungraded = 0
        for case, group in mine.items():
            by_grading: list[dict[int, list[float]]] = [defaultdict(list) for _ in judge_draws]
            noise = []
            for a in group:
                per_judge = [x for d in judge_draws if (x := quality(a, d)) is not None]
                if not per_judge or len(per_judge) < len(judge_draws):
                    ungraded += 1
                    continue
                for by_draw, q in zip(by_grading, per_judge):
                    by_draw[a.repetition].append(q)
                levels.append(mean(per_judge))
                if len(per_judge) > 1:
                    noise.append(variance(per_judge))
            if by_grading and (parts := shared(by_grading)) is not None:
                rerank[case], retrieval[case] = parts
            if noise:
                judge[case] = mean(noise)
        retrieval_var[arm] = retrieval
        setups[arm] = {
            "searches": sum(map(len, mine.values())), "questions": len(mine), "ungraded_searches": ungraded,
            "overlap": overlap, "mean_quality": round(mean(levels), 1) if levels else None,
            "rerankers": _component(rerank), "retrieval": _component(retrieval), "judge": _component(judge),
            "whole_search": _component({c: rerank[c] + retrieval[c] for c in rerank}),
        }
    hyde = None
    if without_hyde is not None:
        if without_hyde not in setups:
            raise ValueError(f"{without_hyde} is not in the run: {', '.join(setups)}")
        hyde = {arm: _component({c: v - retrieval_var[without_hyde][c] for c, v in var.items()
                                 if c in retrieval_var[without_hyde]})
                for arm, var in retrieval_var.items() if arm != without_hyde}
    return {"run": run_id, "judged": judged, "judge_draws": len(judge_draws), "without_hyde": without_hyde,
            "setups": setups, "hyde": hyde}


def smallest_visible(sd: float, questions: int, draws: int = 1) -> float:
    """The difference in average quality between two setups that noise of this size alone
    produces one time in twenty."""
    return 1.96 * sd * math.sqrt(2 / (questions * draws))


def render(report: Mapping[str, Any]) -> str:
    out = [f"How much results move when nothing changed: {report['run']}"]

    def pct(x: float | None) -> str:
        return "-" if x is None else f"{x:.0%}"

    def line(name: str, c: Mapping[str, Any] | None) -> str:
        if c is None:
            return f"  {name:<34} not measured"
        span = f"  ({c['sd_interval'][0]} to {c['sd_interval'][1]})" if c["sd_interval"] else ""
        return f"  {name:<34} ±{c['sd']}{span}"
    for arm, s in report["setups"].items():
        out += ["", f"{arm}: {s['searches']} searches over {s['questions']} question(s)", "",
                f"  {'passages in common':<34} {'same retrieval':>15} {'whole search again':>19}"]
        out += [f"  {o['what']:<34} {pct(o['same_retrieval']):>15} {pct(o['whole_search']):>19}"
                for o in s["overlap"].values()]
        out.append("")
        if s["mean_quality"] is None:
            out.append("  Quality: not judged yet.")
            continue
        out.append(f"  Shown quality averages {s['mean_quality']} of 100. Typical swing (standard deviation), and its 95% range:")
        if report["judge_draws"] < 2:
            out.append("  Graded once: these search figures still hold some of the judge's noise. Do not name a "
                       "main cause until everything shown is graded at least twice.")
        out += [line("the rerankers alone", s["rerankers"]), line("retrieval", s["retrieval"])]
        if report["hyde"] and arm in report["hyde"]:
            out.append(line("  of which HyDE", report["hyde"][arm]))
        out += [line("the whole search", s["whole_search"]), line("the judge, on one search", s["judge"])]
        if s["whole_search"]:
            sd = s["whole_search"]["sd"]
            out.append("  Noise of the search alone can fake a difference between two setups of "
                       + ", ".join(f"{smallest_visible(sd, n, d):.1f} ({n} questions, {d} run{'s' if d > 1 else ''} each)"
                                   for n, d in ((10, 1), (100, 1), (100, 3))) + ".")
        if s["ungraded_searches"]:
            out.append(f"  {s['ungraded_searches']} searches left out: not everything they showed is graded in every grading.")
    return "\n".join(out)
