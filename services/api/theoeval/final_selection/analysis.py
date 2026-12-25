"""The measures of Experiment 006, from a built run and whatever grades exist.

Per question (:func:`question`): every candidate with its grade and its fate under each
setup, each setup's measures, the passages it missed, and the reference. Over questions
(:func:`report`): averages, the paired comparisons declared in ``arms.COMPARISONS``, what
each rule changed, and whether prompt and rules act together. Written beside the run
(:func:`write`) for the dashboard and the report; recomputed whenever grades change.

Rules that hold throughout:

- A question is the unit. Setups are compared on the same questions only, and intervals
  redraw whole question families.
- An ungraded passage is unknown. A list holding one has no quality measures, and the
  question is listed as left out with the reason.
- The exact-lookup and library-gap questions are reported apart, never in an average.
- A measure that has no meaning for a question (the share of exceptional passages shown
  when there were none) is absent there, not 0 or 100, and its count of questions says so.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median, stdev
from typing import Any

from theoeval.artifacts import RunDir, atomic_write_text
from theoeval.bootstrap import BOOTSTRAP_ITERATIONS, paired_bootstrap
from theoeval.calibration.sources import Source
from theoeval.final_selection import is_experiment_run, methods, prompts
from theoeval.final_selection.arms import B, C1, C2, C3, COHERE, D, FACTORIAL, design_of
from theoeval.final_selection.build import sidecars
from theoeval.final_selection.freeze import Frozen, read
from theoeval.final_selection.judging import POOL, _judging_runs, passage_notes, pool_version
from theoeval.final_selection.oracle import ORACLE, best_points, oracle
from theoeval.hashing import passage_subject_hash
from theoeval.metrics import gap_report, score_exact
from theoeval.records import Case, Judgment, StageEvent
from theoeval.scoring import ORIGINAL, score_open
from theoeval.scoring_run import displayed_grades, lost_at, set_grades

VERSION = 2
GRADES = (4, 3, 2, 1, 0)
STRONG = 3

# name -> (label, plain meaning, formula, better direction, tie margin, unit)
MEASURES: dict[str, dict[str, Any]] = {
    "Q": {"label": "Overall score", "plain": "The five quality parts, weighted and added.",
          "formula": "0.30 R + 0.25 Y + 0.20 P + 0.15 C + 0.10 H", "better": "up", "margin": 0.5, "unit": "points"},
    "R": {"label": "Ranking", "plain": "Are the best passages near the top?",
          "formula": "100 × nDCG@10 against the best order of the whole graded pool", "better": "up", "margin": 0.5, "unit": "points"},
    "Y": {"label": "Useful passages", "plain": "How much valuable material is shown; each strong passage adds less than the one before.",
          "formula": "100 × (1 − e^(−V/4)), V = Σ [0, 0, 0.2, 0.6, 1] by grade", "better": "up", "margin": 0.5, "unit": "points"},
    "P": {"label": "Precision", "plain": "How much of what is shown is worth reading.",
          "formula": "100 × mean of [0, 0, 0.5, 1, 1] by grade", "better": "up", "margin": 0.5, "unit": "points"},
    "C": {"label": "Variety", "plain": "Do the passages add different things? The judge grades the whole list.",
          "formula": "25 × the judge's 0–4 grade", "better": "up", "margin": 0.5, "unit": "points"},
    "H": {"label": "Usefulness as a whole", "plain": "The judge's grade of the whole list as a starting point.",
          "formula": "25 × the judge's 0–4 grade", "better": "up", "margin": 0.5, "unit": "points"},
    "base": {"label": "Points from the passages alone", "plain": "Ranking, useful passages and precision together, before any grade of the whole list.",
             "formula": "0.30 R + 0.25 Y + 0.20 P (out of 75)", "better": "up", "margin": 0.5, "unit": "points"},
    "ndcg3": {"label": "Ranking, top 3", "plain": "The ranking score for the first three cards only.",
              "formula": "100 × nDCG@3", "better": "up", "margin": 0.5, "unit": "points"},
    "ndcg5": {"label": "Ranking, top 5", "plain": "The ranking score for the first five cards only.",
              "formula": "100 × nDCG@5", "better": "up", "margin": 0.5, "unit": "points"},
    "exceptional_recall": {"label": "Exceptional passages shown", "plain": "Of the exceptional passages available, the share shown.",
                           "formula": "100 × exceptional shown ÷ exceptional in the pool; no value when there are none",
                           "better": "up", "margin": 0.5, "unit": "%"},
    "exceptional_retention": {"label": "Exceptional places used", "plain": "The same, but fair when there are more exceptional passages than places to show them.",
                              "formula": "100 × exceptional shown ÷ min(exceptional in the pool, places); no value when there are none",
                              "better": "up", "margin": 0.5, "unit": "%"},
    "strong_precision": {"label": "Share of cards that are strong", "plain": "Of the cards shown, the share graded 3 or 4.",
                         "formula": "100 × cards graded 3 or 4 ÷ cards shown", "better": "up", "margin": 0.5, "unit": "%"},
    "exceptional": {"label": "Exceptional cards", "plain": "Cards graded 4.", "formula": "count", "better": "up", "margin": 0, "unit": "cards"},
    "strong": {"label": "Strong cards", "plain": "Cards graded 3.", "formula": "count", "better": "up", "margin": 0, "unit": "cards"},
    "supporting": {"label": "Supporting cards", "plain": "Cards graded 2.", "formula": "count", "better": None, "margin": 0, "unit": "cards"},
    "weak": {"label": "Weak or irrelevant cards", "plain": "Cards graded 0 or 1.", "formula": "count", "better": "down", "margin": 0, "unit": "cards"},
    "first_exceptional": {"label": "First exceptional card at", "plain": "Position of the first card graded 4.",
                          "formula": "position; no value when none is shown", "better": "down", "margin": 0, "unit": "position"},
    "first_strong": {"label": "First strong card at", "plain": "Position of the first card graded 3 or 4.",
                     "formula": "position; no value when none is shown", "better": "down", "margin": 0, "unit": "position"},
    "regret": {"label": "Points short of the best possible", "plain": "How far the passage points fall below the most any list from this pool could earn.",
               "formula": "best possible passage points − this setup's", "better": "down", "margin": 0.5, "unit": "points"},
    "avoidable_misses": {"label": "Strong passages passed over for weaker ones",
                         "plain": "Strong or exceptional passages left out while a card with a lower grade was shown.",
                         "formula": "count of missed passages graded 3 or 4 whose grade beats the lowest shown", "better": "down", "margin": 0, "unit": "passages"},
    "repeats": {"label": "Cards that repeat", "plain": "Cards the judge of the whole list called a repetition of an earlier one.",
                "formula": "count", "better": "down", "margin": 0, "unit": "cards"},
    "cautions": {"label": "Cards with an attribution warning", "plain": "Cards where the judge saw a risk of misleading the reader about who holds the view.",
                 "formula": "count", "better": "down", "margin": 0, "unit": "cards"},
    "collections": {"label": "Collections shown", "plain": "How many of the nine collections appear.", "formula": "count", "better": None, "margin": 0, "unit": "collections"},
    "length": {"label": "Cards shown", "plain": "How long the list is.", "formula": "count", "better": None, "margin": 0, "unit": "cards"},
}

# Where a passage was lost, in words. ``score_floor`` splits dedup's own reason.
FATES = {
    "score_floor": "The ranking scored it too low to show",
    "near_duplicate": "It is nearly the same text as a neighbouring passage that was preferred",
    "source_cap": "Its work already had 2 passages",
    "quota_cap": "Its collection already had 3 passages",
    "display_budget": "The places were full before its turn came",
    "other": "Left out",
}


def fate(e: StageEvent) -> str:
    if e.stage == "dedup":
        return "near_duplicate" if e.decision == "merged" else "score_floor"
    return e.stage if e.stage in FATES else "other"


def measures(shown: Sequence[str], grades: Mapping[str, int], *, count: int | None,
             whole: tuple[int, int] | None = None) -> dict[str, float | None] | None:
    """One list's measures, or None when a shown card is ungraded. ``grades`` is the pool."""
    if any(i not in grades for i in shown):
        return None
    g = [grades[i] for i in shown]
    c = score_open([(i, grades[i]) for i in shown], list(grades.values()), ORIGINAL,
                   complementarity=whole[0] if whole else None, holistic=whole[1] if whole else None)
    have = Counter(grades.values())
    n4 = sum(x == 4 for x in g)
    places = min(have[4], count or len(shown))
    return {
        "Q": c.q(ORIGINAL), "R": c.R, "Y": c.Y, "P": c.P, "C": c.C, "H": c.H, "ndcg3": c.ndcg3, "ndcg5": c.ndcg5,
        "base": None if c.R is None else c.base(ORIGINAL),
        "exceptional_recall": 100 * n4 / have[4] if have[4] else None,
        "exceptional_retention": 100 * n4 / places if places else None,
        "strong_precision": 100 * sum(x >= STRONG for x in g) / len(g) if g else None,
        "exceptional": n4, "strong": sum(x == 3 for x in g), "supporting": sum(x == 2 for x in g),
        "weak": sum(x <= 1 for x in g),
        "first_exceptional": next((i for i, x in enumerate(g, 1) if x == 4), None),
        "first_strong": next((i for i, x in enumerate(g, 1) if x >= STRONG), None),
        "length": len(shown),
    }


# --- one question -----------------------------------------------------------------------------


class _Evidence:
    """A run's records and the grades this experiment's judging gives it."""

    def __init__(self, run_id: str, home: Path | None) -> None:
        self.home = home
        self.run = RunDir.open(run_id, home)
        self.source = Source.load(run_id, home)
        self.cases = {c.case_id: c for c in self.run.iter(Case)}
        self.side = sidecars(self.run)
        self.design = design_of(self.run.manifest())
        self.arms = [a.arm_id for a in self.run.manifest().arms]
        self.candidates = self.run.manifest().scope.get("candidates")  # another experiment's frozen inputs, when it says so
        # Lists as each setup's own rules leave them, not cut to production's length.
        self.uncut = self.run.manifest().scope.get("length") == "natural"
        self.version = pool_version(run_id, home)
        self.grades: dict[str, dict[str, int]] = defaultdict(dict)
        self.judgments: list[Judgment] = []
        self.label: str | None = None
        if self.version is not None:
            from theoeval.cli_ops import frozen_pool_for

            frozen, self.judgments, _ = frozen_pool_for(run_id, home, pool=POOL, version=self.version)
            self.label = frozen.label
            for a in self.source.attempts:
                if a.case_id in self.grades:
                    continue
                for pid in self.side[a.case_id]["pool"]:
                    g = frozen.grades.grade(a.case_id, self.source.passages[pid])
                    if hasattr(g, "grade"):
                        self.grades[a.case_id][pid] = g.grade
        assert not displayed_grades(self.judgments)  # attached context is not judged (docs/eval/experiment-006.md)
        self.sets = set_grades(self.judgments)
        self.set_notes = _set_notes(self.judgments)
        self.notes = passage_notes(home)
        self.preferences = _preferences(home)
        self.frozen: dict[str, Frozen] = {}

    def frozen_for(self, case_id: str) -> Frozen:
        if case_id not in self.frozen:
            f = read(case_id, self.home, experiment=self.candidates)
            if f.digest != self.side[case_id]["frozen"]:
                raise ValueError(f"{case_id}: the frozen input is not the one the run was built from")
            self.frozen[case_id] = f
        return self.frozen[case_id]


def _set_notes(judgments: Sequence[Judgment]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for j in judgments:
        if j.task == "set" and j.status == "valid":
            out.setdefault(j.subject_hash, {"why": j.justification, "labels": {
                c.passage_id: {"label": c.label, "reason": c.reason, "insight": c.insight} for c in j.contributions}})
    return out


def _preferences(home: Path | None) -> dict[tuple[str, frozenset[str]], list[Judgment]]:
    out: dict[tuple[str, frozenset[str]], dict[str, Judgment]] = defaultdict(dict)
    for path in _judging_runs(home):
        if is_experiment_run(path.name):
            for j in RunDir(path).iter(Judgment):
                if j.task == "preference" and j.status == "valid" and j.subject_hash_b:
                    out[(j.case_id, frozenset((j.subject_hash, j.subject_hash_b)))].setdefault(j.request_hash, j)
    return {k: list(v.values()) for k, v in out.items()}


async def question(ev: _Evidence, case_id: str) -> dict[str, Any]:
    side, case = ev.side[case_id], ev.cases[case_id]
    frozen, grades = ev.frozen_for(case_id), ev.grades.get(case_id, {})
    pool, passages = side["pool"], ev.source.passages
    whole_pool = len(grades) == len(pool)
    count = side["matched_count"]
    attempts = {a.arm_id: a for a in ev.source.attempts if a.case_id == case_id}
    ranks = {name: {row[0]: {"rank": i, "score": row[1], "fit": row[2]} for i, row in enumerate(rows, 1)}
             for name, rows in side["rankings"].items()}
    notes = {i: ev.notes.get((case_id, passage_subject_hash(passages[i])), {}) for i in pool}
    # What the most earning list of ``n`` cards could score. Uncut lists are each held to their own length.
    best_of = {n: best_points(sorted(grades.values(), reverse=True), list(grades.values()), n)
               for n in ({count} | {len(s) for s in side["shown"].values()} if ev.uncut else {count})} if whole_pool else {}
    best = best_of.get(count)

    setups: dict[str, dict[str, Any]] = {}
    fates: dict[str, dict[str, dict[str, Any]]] = {}
    for arm in ev.arms:
        a = attempts[arm]
        events = ev.source.events[a.attempt_id]
        shown, natural = side["shown"][arm], side["natural"][arm]
        lost = {pid: e for pid, e in lost_at(events, a.attempt_id).items() if pid in ranks[COHERE]}
        fates[arm] = {pid: {"fate": fate(e), "held_by": side["held_slots"][arm].get(pid, [])} for pid, e in lost.items()}
        s = ev.sets.get(a.displayed_set_hash or "")
        places = len(shown) if ev.uncut else count
        m = measures(shown, grades, count=places, whole=(s[0], s[1]) if s else None) if whole_pool else None
        labels = ev.set_notes.get(a.displayed_set_hash or "", {})
        if m is not None:
            floor = min((grades[i] for i in shown), default=-1)
            m["avoidable_misses"] = sum(1 for i in pool if i not in shown and grades[i] >= STRONG and grades[i] > floor)
            most = best_of.get(places)
            m["regret"] = None if most is None or m["base"] is None else most[0] - m["base"]
            m["collections"] = len({passages[i].collection for i in shown})
            m["cautions"] = sum(1 for i in shown if notes[i].get("voice_risk") or notes[i].get("misleading_attribution"))
            m["repeats"] = sum(1 for x in labels["labels"].values() if x["label"] == "repetition") if labels else None
        setups[arm] = {
            "shown": shown, "natural": natural, "short_by": 0 if ev.uncut else max(0, count - len(shown)),
            "measures": m, "set_hash": a.displayed_set_hash,
            "natural_measures": measures(natural, grades, count=None) if whole_pool else None,
            "top10_measures": measures(shown[:10], grades, count=10) if whole_pool else None,
            "attached": [i for i in shown if i in side.get("attached", {})],
            "guaranteed": [e.passage_id for e in events if e.stage == "collection_guarantee" and e.decision == "added"],
            "cut_by": dict(Counter(f["fate"] for f in fates[arm].values())),
            "whole_list": None if not s else {"variety": s[0], "usefulness": s[1], "why": labels.get("why"),
                                              "labels": labels.get("labels", {})},
        }

    reference = None
    if whole_pool:
        d = await oracle(frozen, grades, count)
        ids = [c.chunk_id for c in d.shown]
        reference = {"shown": ids, "measures": measures(ids, grades, count=count), "best_points": best}

    # Passages within reach of each other in one work, which may say much the same.
    near: dict[str, list[str]] = defaultdict(list)
    chunks = {i: frozen.chunk(i) for i in pool}
    for i in pool:
        for k in pool:
            x, y = chunks[i], chunks[k]
            if i != k and x.document_id == y.document_id and x.chapter_key == y.chapter_key and x.chapter_key:
                near[i].append(k)
    candidates = [{
        "passage_id": i, "grade": grades.get(i), "note": notes[i], "collection": passages[i].collection,
        "cohere": ranks[COHERE][i], "rankings": {n: r[i] for n, r in ranks.items() if n != COHERE},
        "work": chunks[i].document_title, "same_chapter": near.get(i, []),
        "setups": {arm: ({"shown": setups[arm]["shown"].index(i) + 1} if i in setups[arm]["shown"] else fates[arm][i])
                   for arm in ev.arms},
    } for i in pool]

    out: dict[str, Any] = {
        "case_id": case_id, "question": case.question, "profile": case.profile, "difficulty": case.difficulty,
        "category": case.category, "family": case.family_id, "matched_count": count,
        "pool": {"size": len(pool), "graded": len(grades), "by_grade": {str(g): n for g, n in Counter(grades.values()).items()}},
        "attached": [i for i in pool if i in side.get("attached", {})],
        "complete": whole_pool, "candidates": candidates, "setups": setups, "reference": reference,
        "answers": side["answers"], "cohere_only_product": side["cohere_only_product"], "source": side["source"],
        "stages": {arm: _stage_table(pool, grades, ranks, ev.design.by_id[arm].ranking, setups[arm]["shown"]) for arm in ev.arms},
        "missed": {arm: _missed(pool, grades, setups[arm]["shown"], fates[arm]) for arm in ev.arms},
        "changes": {f"{a}>{b}": _change(setups, ranks, a, b, grades) for a, b, _ in ev.design.comparisons},
        "preferences": {f"{a}>{b}": _preference(ev, case_id, setups, a, b) for a, b in ev.design.head_to_head},
    }
    if case.profile == "exact_lookup":
        out["special"] = {arm: asdict(score_exact(case, [passages[i] for i in setups[arm]["shown"]])) for arm in ev.arms}
        out["special_available"] = score_exact(case, [passages[i] for i in pool]).success
    elif case.profile == "gap" and whole_pool:
        flags = {i: [k for k in ("voice_risk", "misleading_attribution") if n.get(k)] for i, n in notes.items()}
        out["special"] = {arm: asdict(gap_report([(i, grades[i]) for i in setups[arm]["shown"]], grades, flags)) for arm in ev.arms}
    return out


def _regraded(q: Mapping[str, Any], arm: str, up: Sequence[str], down: Sequence[str]) -> float | None:
    """The overall score of ``arm`` had ``up`` been graded one step higher and ``down`` one lower."""
    s, step = q["setups"][arm], {**dict.fromkeys(up, 1), **dict.fromkeys(down, -1)}
    grades = {c["passage_id"]: min(4, max(0, c["grade"] + step.get(c["passage_id"], 0))) for c in q["candidates"]}
    w = s["whole_list"]
    return (measures(s["shown"], grades, count=q["matched_count"], whole=(w["variety"], w["usefulness"]) if w else None) or {}).get("Q")


def context_range(rows: Sequence[Mapping[str, Any]], a: str, b: str) -> dict[str, float] | None:
    """How far ``b`` minus ``a`` moves if passages readers see with an objection or an answer,
    which the judge read alone, were each graded one step off. Four cases: all of them one step
    higher, all one lower, and two chosen to hurt the comparison: every passage whose raise
    favours ``b`` higher and the rest lower, then the reverse. Not a proof: passages act
    together, so some other mix of errors could go slightly further."""
    def diff(q: Mapping[str, Any], up: Sequence[str], down: Sequence[str]) -> float | None:
        x, y = _regraded(q, a, up, down), _regraded(q, b, up, down)
        return None if x is None or y is None else y - x

    cases: list[list[float]] = [[], [], [], []]
    for q in rows:
        if diff(q, [], []) is None:
            continue
        every = q["attached"]
        for_b = [i for i in every if (diff(q, [i], []) or 0) > (diff(q, [], [i]) or 0)]
        for_a = [i for i in every if i not in for_b]
        for into, up, down in zip(cases, (every, [], for_b, for_a), ([], every, for_a, for_b), strict=True):
            into.append(diff(q, up, down) or 0.0)
    if not cases[0]:
        return None
    means = [mean(c) for c in cases]
    return {"lowest": min(means), "highest": max(means)}


def _context(rows: Sequence[Mapping[str, Any]], arms: Sequence[str], has: Sequence[tuple[str, str, str]]) -> dict[str, Any]:
    """How many cards readers see with more than the judge read, and how far that could move
    each comparison."""
    open_q = [q for q in rows if q["profile"] == "open"]
    done = [q for q in open_q if q["complete"]]
    return {
        "setups": {a: {"cards": sum(len(q["setups"][a]["shown"]) for q in open_q),
                       "attached": sum(len(q["setups"][a]["attached"]) for q in open_q),
                       "questions": sum(bool(q["setups"][a]["attached"]) for q in open_q)} for a in arms},
        "comparisons": [{"first": a, "second": b, "range": context_range(done, a, b)} for a, b, _ in has]}


def _stage_table(pool: Sequence[str], grades: Mapping[str, int], ranks: Mapping[str, Any], ranking: str,
                 shown: Sequence[str]) -> dict[str, dict[str, int]]:
    """Grade -> how many were available, passed the ranking, and were shown."""
    out = {}
    for g in (*GRADES, None):
        ids = [i for i in pool if grades.get(i) == g]
        out["ungraded" if g is None else str(g)] = {
            "available": len(ids), "passed": sum(1 for i in ids if ranks[ranking][i]["fit"]),
            "shown": sum(1 for i in ids if i in shown)}
    return out


def _missed(pool: Sequence[str], grades: Mapping[str, int], shown: Sequence[str], fates: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Strong and exceptional passages the setup left out, best first. ``beats`` are the
    shown cards with a lower grade: with none, there was no room for it."""
    out = [{"passage_id": i, "grade": grades[i], **fates[i],
            "beats": [s for s in shown if s in grades and grades[s] < grades[i]]}
           for i in pool if i not in shown and grades.get(i, 0) >= STRONG]
    return sorted(out, key=lambda r: (-r["grade"], -len(r["beats"])))


def _change(setups: Mapping[str, Any], ranks: Mapping[str, Any], a: str, b: str, grades: Mapping[str, int]) -> dict[str, Any]:
    """What going from setup ``a`` to ``b`` adds, removes and moves."""
    x, y = setups[a]["shown"], setups[b]["shown"]
    added, removed = [i for i in y if i not in x], [i for i in x if i not in y]
    moved = {i: x.index(i) - y.index(i) for i in x if i in y and x.index(i) != y.index(i)}
    return {"same_set": not added and not removed, "same_order": x == y, "added": added, "removed": removed,
            "promoted": [i for i, n in moved.items() if n > 0], "demoted": [i for i, n in moved.items() if n < 0],
            "added_grades": [grades.get(i) for i in added], "removed_grades": [grades.get(i) for i in removed]}


def _preference(ev: _Evidence, case_id: str, setups: Mapping[str, Any], a: str, b: str) -> dict[str, Any]:
    """The judge's choice between two lists, asked both ways round. A choice that changes
    with the order is no preference."""
    ha, hb = setups[a]["set_hash"], setups[b]["set_hash"]
    if ha == hb:
        return {"result": "same_list", "answers": []}
    answers = []
    for j in ev.preferences.get((case_id, frozenset((ha, hb))), []):
        first = a if j.subject_hash == ha else b
        other = b if first == a else a
        answers.append({"shown_first": first, "chose": {"A": first, "B": other}.get(j.preference or "", "tie"),
                        "why": j.justification})
    chose = {x["chose"] for x in answers}
    if len(answers) < 2:
        result = "not_judged"
    elif len(chose) == 1:
        result = chose.pop()
    elif "tie" in chose:
        result = "tie"
    else:
        result = "depends_on_order"
    return {"result": result, "answers": answers}


# --- over questions ---------------------------------------------------------------------------


def _paired(rows: Sequence[Mapping[str, Any]], a: str, b: str, name: str, *, of: str = "measures",
            only: Callable[[Mapping[str, Any]], bool] | None = None, level: float = 0.95) -> dict[str, Any]:
    """The difference ``b`` minus ``a`` in one measure over the questions both have it for."""
    chosen = [q for q in rows if only is None or only(q)]
    x = {q["case_id"]: (q["setups"][a][of] or {}).get(name) for q in chosen}
    y = {q["case_id"]: (q["setups"][b][of] or {}).get(name) for q in chosen}
    r = paired_bootstrap(x, y, families={q["case_id"]: q["family"] for q in chosen}, iterations=BOOTSTRAP_ITERATIONS,
                         level=level, tie_margin=MEASURES[name]["margin"])
    diffs = {c: y[c] - x[c] for c in x if x[c] is not None and y[c] is not None}
    values = list(diffs.values())
    sd = stdev(values) if len(values) > 1 else None
    return {"n": r.n_cases, "mean": r.mean_diff, "median": median(values) if values else None, "interval": r.interval,
            "wins": r.wins, "ties": r.ties, "losses": r.losses, "better": MEASURES[name]["better"],
            # Mean difference over the spread of differences: 0.2 small, 0.5 medium, 0.8 large.
            "effect": mean(values) / sd if sd else None, "per_question": diffs}


def _average(rows: Sequence[Mapping[str, Any]], arm: str, of: str = "measures") -> dict[str, dict[str, Any]]:
    out = {}
    for name in MEASURES:
        got = [v for q in rows if (v := (q["setups"][arm][of] or {}).get(name)) is not None]
        out[name] = {"mean": mean(got) if got else None, "n": len(got)}
    return out


def _interaction(rows: Sequence[Mapping[str, Any]], name: str) -> dict[str, Any]:
    """(new prompt's gain without the rules) − (its gain with them), question by question."""
    f = FACTORIAL
    cells: dict[str, dict[str, float]] = {k: {} for k in f}
    for q in rows:
        v = {k: (q["setups"][arm]["measures"] or {}).get(name) for k, arm in f.items()}
        if all(x is not None for x in v.values()):
            for k, x in v.items():
                cells[k][q["case_id"]] = x
    ids = list(cells["today_rules"])
    with_rules = {c: cells["new_rules"][c] - cells["today_rules"][c] for c in ids}
    without = {c: cells["new_free"][c] - cells["today_free"][c] for c in ids}
    r = paired_bootstrap(with_rules, without, families={q["case_id"]: q["family"] for q in rows},
                         iterations=BOOTSTRAP_ITERATIONS, tie_margin=MEASURES[name]["margin"])
    return {"n": len(ids), "cells": {k: mean(v.values()) if v else None for k, v in cells.items()},
            "prompt_with_rules": mean(with_rules.values()) if ids else None,
            "prompt_without_rules": mean(without.values()) if ids else None,
            "interaction": r.mean_diff, "interval": r.interval}


def _rule(rows: Sequence[Mapping[str, Any]], arm: str, name: str) -> dict[str, Any]:
    """What removing one rule changes: how often it acts, and with what effect."""
    key = f"{B}>{arm}"
    changed = [q["case_id"] for q in rows if not q["changes"][key]["same_set"]]
    reordered = [q["case_id"] for q in rows if q["changes"][key]["same_set"] and not q["changes"][key]["same_order"]]
    swap: dict[str, Counter[str]] = {"added": Counter(), "removed": Counter()}
    for q in rows:
        for side in swap:
            swap[side].update("ungraded" if g is None else str(g) for g in q["changes"][key][f"{side}_grades"])
    cuts = {"source_cap": "source_cap", "quota": "quota_cap"}.get(name)
    acted = [q["case_id"] for q in rows if (q["setups"][B]["cut_by"].get(cuts, 0) if cuts else q["setups"][B]["guaranteed"])]
    return {"arm": arm, "questions": len(rows), "acted": len(acted), "changed": changed, "reordered": reordered,
            "passages_stopped": sum(q["setups"][B]["cut_by"].get(cuts, 0) for q in rows) if cuts else
            sum(len(q["setups"][B]["guaranteed"]) for q in rows),
            "swapped_in": dict(swap["added"]), "swapped_out": dict(swap["removed"]),
            "all": {m: _paired(rows, B, arm, m) for m in ("Q", "base", "R", "Y", "P")},
            "when_changed": {m: _paired(rows, B, arm, m, only=lambda q: q["case_id"] in changed)
                             for m in ("Q", "base", "R", "Y", "P")}}


def _preference_totals(rows: Sequence[Mapping[str, Any]], a: str, b: str) -> dict[str, Any]:
    n = Counter(q["preferences"][f"{a}>{b}"]["result"] for q in rows)
    decided = n[a] + n[b]
    return {"first": a, "second": b, "prefers_first": n[a], "prefers_second": n[b], "tie": n["tie"],
            "depends_on_order": n["depends_on_order"], "same_list": n["same_list"], "not_judged": n["not_judged"],
            "share_second": n[b] / decided if decided else None}


def _losses(rows: Sequence[Mapping[str, Any]], arm: str) -> dict[str, Any]:
    out: dict[str, Counter[str]] = {"4": Counter(), "3": Counter()}
    avoidable = Counter()
    for q in rows:
        for m in q["missed"][arm]:
            out[str(m["grade"])][m["fate"]] += 1
            avoidable[str(m["grade"])] += bool(m["beats"])
    return {"by_fate": {g: dict(c) for g, c in out.items()}, "avoidable": dict(avoidable),
            "available": {g: sum(q["pool"]["by_grade"].get(g, 0) for q in rows) for g in out}}


def report(ev: _Evidence, questions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    open_q = [q for q in questions if q["profile"] == "open"]
    complete = [q for q in open_q if q["complete"]]
    arms = ev.arms
    has, planned, base = ev.design.comparisons, ev.design.planned, ev.design.baseline
    names = [m for m in MEASURES if m not in ("length", "collections")]
    out: dict[str, Any] = {
        "version": VERSION, "run_id": ev.run.path.name, "pool": ev.label, "experiment": ev.design.experiment, "baseline": base,
        "length": "natural" if ev.uncut else "matched",
        "arms": [{"arm_id": a.arm_id, "letter": a.letter, "label": a.label, "plain": a.plain,
                  "ranking": a.ranking, "dropped": list(a.policy.dropped)} for a in ev.design.arms],
        "reference_arm": {"arm_id": D, "letter": "D", "label": ORACLE.label, "plain": ORACLE.plain},
        "measures": MEASURES, "fates": FATES,
        "judges": sorted({f"{j.backend}: {j.model}" for j in ev.judgments if j.status == "valid"}),
        "prompts": prompts.versions(), "prompt_diff": prompts.diff(),
        "coverage": {
            "questions": len(questions), "open": len(open_q), "scored": len(complete),
            "special": [q["case_id"] for q in questions if q["profile"] != "open"],
            "passages": sum(q["pool"]["size"] for q in questions), "graded": sum(q["pool"]["graded"] for q in questions),
            "left_out": [{"case_id": q["case_id"], "why": f"{q['pool']['size'] - q['pool']['graded']} of "
                          f"{q['pool']['size']} candidates have no grade yet"} for q in open_q if not q["complete"]],
            "no_whole_list_grade": {a: [q["case_id"] for q in complete if (q["setups"][a]["measures"] or {}).get("C") is None]
                                    for a in arms}},
        "averages": {a: _average(complete, a) for a in arms},
        "natural": {a: _average(complete, a, "natural_measures") for a in arms},
        "top10": {a: _average(complete, a, "top10_measures") for a in arms},
        "comparisons": [{"first": a, "second": b, "asks": why, "exploratory": (a, b, why) not in ev.design.declared or (ev.uncut and ev.design.experiment == "exp006"),
                         "measures": {m: _paired(complete, a, b, m) for m in names},
                         # With several comparisons, one 95% range can miss by chance. This range
                         # is wide enough for all of them at once.
                         "strict_interval": _paired(complete, a, b, "Q", level=1 - 0.05 / planned)["interval"],
                         "same_length": sum(1 for q in complete if len(q["setups"][a]["shown"]) == len(q["setups"][b]["shown"])),
                         "at_natural_length": {m: _paired(complete, a, b, m, of="natural_measures") for m in ("base", "R", "Y", "P")},
                         "top10": {m: _paired(complete, a, b, m, of="top10_measures") for m in ("base", "R", "Y", "P")}}
                        for a, b, why in has],
        "rules": {name: _rule(complete, arm, name) for name, arm in (("source_cap", C1), ("guarantee", C2), ("quota", C3))
                  if {arm, B} <= set(arms) and complete},
        "interaction": {m: _interaction(complete, m) for m in ("Q", "base", "R", "Y", "P")}
        if set(FACTORIAL.values()) <= set(arms) and complete else None,
        "preferences": [_preference_totals(open_q, a, b) for a, b in ev.design.head_to_head],
        "losses": {a: _losses(complete, a) for a in arms},
        "stages": {a: _sum_tables([q["stages"][a] for q in questions if q["profile"] == "open"]) for a in arms},
        "reference": _reference(complete),
        "unique_lists": sum(len({s["set_hash"] for s in q["setups"].values()}) for q in questions),
        "lengths": {q["case_id"]: {"matched": q["matched_count"], **{a: len(q["setups"][a]["shown"]) for a in arms}}
                    for q in questions},
        "online_cost": _online(questions),
        "context": _context(questions, arms, has), "methods": methods.report(questions, base) if base in arms else None,
        "cohere_only": {"questions": len(questions),
                        "outside_pool": [q["case_id"] for q in questions if q["cohere_only_product"]["outside_pool"]],
                        "passages": sum(len(q["cohere_only_product"]["outside_pool"]) for q in questions)},
        "questions": [_line(q, arms, base) for q in questions],
    }
    return out


def _sum_tables(tables: Sequence[Mapping[str, Mapping[str, int]]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for t in tables:
        for g, row in t.items():
            into = out.setdefault(g, dict.fromkeys(row, 0))
            for k, n in row.items():
                into[k] += n
    return out


def _reference(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    refs = [q["reference"] for q in rows if q["reference"]]
    if not refs:
        return None
    keep = ("R", "Y", "P", "base", "ndcg3", "exceptional", "strong", "supporting", "weak", "length", "exceptional_recall", "exceptional_retention",
            "first_exceptional")
    out: dict[str, Any] = {"n": len(refs), "best_points": mean(r["best_points"][0] for r in refs)}
    for m in keep:
        got = [r["measures"][m] for r in refs if r["measures"] and r["measures"][m] is not None]
        out[m] = mean(got) if got else None
    return out


def _online(questions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """What the final AI step costs and takes with each prompt, from the provider's own
    token counts. The replays cost nothing and their run time means nothing."""
    out = {}
    for p in dict.fromkeys(p for q in questions for p in q["answers"]):
        got = [q["answers"][p] for q in questions if p in q["answers"]]
        if got:
            secs = sorted(a["seconds"] for a in got)
            out[p] = {"answers": len(got), "cost_per_search": mean(float(a["cost_usd"]) for a in got),
                      "seconds_median": median(secs), "seconds_slowest": secs[-1],
                      "input_tokens": mean(a["input_tokens"] for a in got), "output_tokens": mean(a["output_tokens"] for a in got),
                      "refused_answers": sum(len(a["refused_tries"]) for a in got)}
    return out


def _line(q: Mapping[str, Any], arms: Sequence[str], base: str) -> dict[str, Any]:
    """One question's row in the experiment's list."""
    b = q["setups"][base]["measures"] if base in arms else None
    return {k: q[k] for k in ("case_id", "question", "profile", "difficulty", "complete", "matched_count", "pool")} | {
        "scores": {a: {m: (q["setups"][a]["measures"] or {}).get(m) for m in ("Q", "base")} for a in arms},
        "missed_exceptional": sum(1 for m in q["missed"][base] if m["grade"] == 4) if b else None,
        "avoidable": b["avoidable_misses"] if b else None,
        "changed": {k: not c["same_set"] for k, c in q["changes"].items()}}


FOLDER = "final_selection"


async def analyse(run_id: str, home: Path | None = None) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    ev = _Evidence(run_id, home)
    questions = {c: await question(ev, c) for c in sorted(ev.side)}
    return report(ev, list(questions.values())), questions


async def write(run_id: str, home: Path | None = None) -> dict[str, Any]:
    """Analyse and save beside the run: ``derived/final_selection/{report,<case>}.json``."""
    whole, questions = await analyse(run_id, home)
    base = RunDir.open(run_id, home).path / "derived" / FOLDER
    for name, value in {"report": whole, **questions}.items():
        atomic_write_text(base / f"{name}.json", json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
    return whole
