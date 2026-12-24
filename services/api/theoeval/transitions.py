"""Per-transition diagnostics: what each stage kept, what it cost, and how well it chose (#692).

Plan, "Trace every narrowing". For each stage instance of an attempt:

- incoming and outgoing grade histograms, pool sizes and unjudged counts; grade 4 and grade
  3+ surviving; the fraction of grade 0-1 removed. A zero denominator gives None, never 0.
- **Selection efficiency at k**, k = the number of incoming passages it kept: the gain it kept
  divided by the best gain reachable from the same input under the same legal constraint
  (per collection, keeping each collection's own count, for the per-collection cuts; else
  global). Beside it: keeping the incoming top k (by input rank), and the unconstrained
  ceiling (the global best k), which shows what the cap itself cost. Gain is 2^grade - 1.
  An unjudged passage contributes no gain and marks the figure ``approximate``.
- **Lost high-grade passages** (3+), each beside the passage kept in its place: the
  lowest-graded passage the stage kept from the same group, with the set judge's
  contribution label for it when one exists (distinct, corroboration, repetition...). A loss
  count alone cannot establish harm.

Retrieval stages have no input; they report output and **path discovery**: unique strong
finds per path, pairwise overlap, and the known strong evidence the attempt never retrieved.
Per-case figures macro-average across questions with :func:`macro_average`.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from statistics import mean

from theoeval.records import Judgment, StageEvent

TRANSITIONS_VERSION = "transitions-v2"  # v2: averaged per question first; approximations named
# Cuts made per collection, each keeping its own count: the legal best is per collection.
PER_COLLECTION = frozenset({"collection_trim", "seat_trim", "quota_cap", "cohere"})
# Stages whose real constraint the best-reachable gain does not model: their efficiency and
# cap cost compare the stage against a looser best, so they are labelled approximate.
UNMODELLED = {
    "source_cap": "approximate: the best possible ignores the limit per source",
    "dedup": "approximate: the best possible ignores which passages are near-duplicates",
}
UNJUDGED = "approximate: some passages coming in were not graded"
CUT = frozenset({"dropped", "merged", "not_selected"})


def gain(g: int | None) -> float:
    return 0.0 if g is None else 2.0**g - 1.0


def _hist(ids: Iterable[str], grades: Mapping[str, int]) -> dict[str, int]:
    h = {str(g): 0 for g in range(5)} | {"unjudged": 0}
    for p in ids:
        g = grades.get(p)
        h["unjudged" if g is None else str(g)] += 1
    return h


def _frac(num: int, den: int) -> float | None:
    return None if den == 0 else num / den


@dataclass(frozen=True)
class Substitute:
    lost: str
    lost_grade: int
    kept: str | None
    kept_grade: int | None
    contribution: str | None
    group: str | None


@dataclass
class Transition:
    attempt_id: str
    stage: str
    stage_id: str
    stage_seq: int
    retrieval: bool
    n_in: int | None
    n_out: int
    in_grades: dict[str, int] | None
    out_grades: dict[str, int]
    unjudged_in: int | None
    unjudged_out: int
    grade4_in: int | None
    grade4_out: int
    strong_in: int | None
    strong_out: int
    grade4_survival: float | None
    strong_survival: float | None
    low_removed: float | None
    k: int | None
    retained_gain: float | None
    legal_best_gain: float | None
    topk_incoming_gain: float | None
    unconstrained_best_gain: float | None
    efficiency: float | None
    topk_efficiency: float | None
    cap_cost: float | None
    approximate: bool
    lost_strong: list[Substitute] = field(default_factory=list)
    collection: str | None = None  # the one collection a per-collection instance covers
    redundant_out: int | None = None  # kept passages repeating another kept one (not for retrieval)
    approximations: tuple[str, ...] = ()  # why the figures are approximate, in words

    def as_dict(self) -> dict:
        return asdict(self)


def _best(ids: Sequence[str], k: int, grades: Mapping[str, int]) -> float:
    return sum(sorted((gain(grades.get(p)) for p in ids), reverse=True)[:k])


def transitions(
    attempt_id: str, events: Sequence[StageEvent], grades: Mapping[str, int],
    contributions: Mapping[str, str] | None = None, contents: Mapping[str, str] | None = None,
) -> list[Transition]:
    """``grades`` maps passage id to its pool grade (unjudged passages are absent);
    ``contributions`` maps a displayed passage to the set judge's label for it; ``contents``
    maps a passage to its text hash, for the redundancy count (``redundant_out``)."""
    contributions = contributions or {}
    contents = contents or {}

    def redundant(ids: Sequence[str], stage: str) -> int | None:
        """Kept passages that repeat another kept passage: the same text under another id, and
        at display also the cards the set judge labelled ``repetition`` (another translation
        or a near-copy of an earlier card). None when neither source is available."""
        if not contents and not (stage == "display" and contributions):
            return None
        seen: set[str] = set()
        n = 0
        for p in ids:
            h = contents.get(p)
            if h is not None and h in seen:
                n += 1
            elif stage == "display" and contributions.get(p) == "repetition":
                n += 1
            if h is not None:
                seen.add(h)
        return n
    by_stage: dict[tuple[int, str, str], list[StageEvent]] = defaultdict(list)
    for e in events:
        if e.attempt_id == attempt_id and e.decision != "attached":
            by_stage[(e.stage_seq, e.stage, e.stage_id)].append(e)
    instances: dict[str, int] = defaultdict(int)
    for _seq, stage, _sid in by_stage:
        instances[stage] += 1
    out: list[Transition] = []
    for (seq, stage, sid), evs in sorted(by_stage.items()):
        retrieval = stage.startswith("retrieve:")
        kept = [e for e in evs if e.decision in ("kept", "added")]
        # A stage the attempt ran once per collection: name the instance's collection.
        cols = {e.collection for e in evs}
        collection = next(iter(cols)) if instances[stage] > 1 and len(cols) == 1 else None
        kept_ids = list(dict.fromkeys(e.passage_id for e in kept))
        strong_out = sum(1 for p in kept_ids if (grades.get(p) or 0) >= 3)
        g4_out = sum(1 for p in kept_ids if grades.get(p) == 4)
        if retrieval:
            out.append(Transition(
                attempt_id=attempt_id, stage=stage, stage_id=sid, stage_seq=seq, retrieval=True, n_in=None,
                n_out=len(kept_ids), in_grades=None, out_grades=_hist(kept_ids, grades), unjudged_in=None,
                unjudged_out=sum(1 for p in kept_ids if p not in grades), grade4_in=None, grade4_out=g4_out,
                strong_in=None, strong_out=strong_out, grade4_survival=None, strong_survival=None, low_removed=None,
                k=None, retained_gain=None, legal_best_gain=None, topk_incoming_gain=None,
                unconstrained_best_gain=None, efficiency=None, topk_efficiency=None, cap_cost=None,
                approximate=any(p not in grades for p in kept_ids), collection=collection,
                approximations=(UNJUDGED,) if any(p not in grades for p in kept_ids) else (),
            ))
            continue
        incoming = [e for e in evs if e.decision != "added"]
        in_ids = list(dict.fromkeys(e.passage_id for e in incoming))
        kept_in = [p for p in dict.fromkeys(e.passage_id for e in incoming if e.decision == "kept")]
        cut_ids = [p for p in in_ids if p not in set(kept_in)]
        strong_in = sum(1 for p in in_ids if (grades.get(p) or 0) >= 3)
        g4_in = sum(1 for p in in_ids if grades.get(p) == 4)
        low_in = [p for p in in_ids if p in grades and grades[p] <= 1]
        low_cut = [p for p in cut_ids if p in grades and grades[p] <= 1]
        k = len(kept_in)

        def group(e: StageEvent) -> str | None:
            return e.collection if stage in PER_COLLECTION else None

        groups: dict[str | None, list[StageEvent]] = defaultdict(list)
        for e in incoming:
            groups[group(e)].append(e)
        legal = 0.0
        topk = 0.0
        for g, gevs in groups.items():
            ids = list(dict.fromkeys(e.passage_id for e in gevs))
            kg = sum(1 for p in ids if p in set(kept_in))
            legal += _best(ids, kg, grades)
            ranked = sorted(gevs, key=lambda e: (e.input_rank is None, e.input_rank or 0))
            topk += sum(gain(grades.get(p)) for p in list(dict.fromkeys(e.passage_id for e in ranked))[:kg])
        retained = sum(gain(grades.get(p)) for p in kept_in)
        unconstrained = _best(in_ids, k, grades)

        lost: list[Substitute] = []
        for p in cut_ids:
            gp = grades.get(p)
            if gp is None or gp < 3:
                continue
            e = next(x for x in incoming if x.passage_id == p)
            peers = [x.passage_id for x in groups[group(e)] if x.passage_id in set(kept_in)]
            sub = min(peers, key=lambda q: (grades.get(q, -1), q), default=None)
            lost.append(Substitute(lost=p, lost_grade=gp, kept=sub, kept_grade=grades.get(sub) if sub else None,
                                   contribution=contributions.get(sub) if sub else None, group=group(e)))
        out.append(Transition(
            attempt_id=attempt_id, stage=stage, stage_id=sid, stage_seq=seq, retrieval=False, n_in=len(in_ids),
            n_out=len(kept_ids), in_grades=_hist(in_ids, grades), out_grades=_hist(kept_ids, grades),
            unjudged_in=sum(1 for p in in_ids if p not in grades), unjudged_out=sum(1 for p in kept_ids if p not in grades),
            grade4_in=g4_in, grade4_out=g4_out, strong_in=strong_in, strong_out=strong_out,
            grade4_survival=_frac(sum(1 for p in kept_in if grades.get(p) == 4), g4_in),
            strong_survival=_frac(sum(1 for p in kept_in if (grades.get(p) or 0) >= 3), strong_in),
            low_removed=_frac(len(low_cut), len(low_in)),
            k=k, retained_gain=retained, legal_best_gain=legal, topk_incoming_gain=topk,
            unconstrained_best_gain=unconstrained,
            efficiency=None if legal == 0 else retained / legal,
            topk_efficiency=None if legal == 0 else topk / legal,
            cap_cost=None if unconstrained == 0 else 1 - legal / unconstrained,
            approximate=any(p not in grades for p in in_ids), lost_strong=lost, collection=collection,
            redundant_out=redundant(kept_ids, stage),
            approximations=((UNJUDGED,) if any(p not in grades for p in in_ids) else ())
            + ((UNMODELLED[stage],) if stage in UNMODELLED else ()),
        ))
    return out


@dataclass(frozen=True)
class PathDiscovery:
    paths: dict[str, int]                     # path label -> passages returned
    strong: dict[str, int]                    # path label -> strong passages returned
    unique_strong: dict[str, list[str]]       # strong passages only this path found
    overlap: dict[str, dict[str, int]]        # pairwise count of shared passages
    missing_known_strong: list[str]           # strong pool passages this attempt never retrieved


def path_discovery(attempt_id: str, events: Sequence[StageEvent], grades: Mapping[str, int]) -> PathDiscovery:
    found: dict[str, set[str]] = defaultdict(set)
    for e in events:
        if e.attempt_id == attempt_id and e.stage.startswith("retrieve:") and e.decision in ("kept", "added"):
            found[e.path_label or e.stage.split(":", 1)[1]].add(e.passage_id)
    strong = {p for p, g in grades.items() if g >= 3}
    retrieved = set().union(*found.values()) if found else set()
    labels = sorted(found)
    return PathDiscovery(
        paths={lbl: len(found[lbl]) for lbl in labels},
        strong={lbl: len(found[lbl] & strong) for lbl in labels},
        unique_strong={lbl: sorted((found[lbl] & strong) - set().union(*(found[o] for o in labels if o != lbl)))
                       for lbl in labels},
        overlap={a: {b: len(found[a] & found[b]) for b in labels} for a in labels},
        missing_known_strong=sorted(strong - retrieved),
    )


def contributions_for(judgments: Iterable[Judgment], set_hash: str | None) -> dict[str, str]:
    """The set judge's per-card contribution labels for one displayed set."""
    for j in judgments:
        if j.task == "set" and j.status == "valid" and j.subject_hash == set_hash:
            return {c.passage_id: c.label for c in j.contributions}
    return {}


# Counts a question's per-collection instances split between them: its figure is their sum.
COUNTS = frozenset({"n_in", "n_out", "unjudged_in", "unjudged_out", "grade4_in", "grade4_out", "strong_in",
                    "strong_out", "redundant_out"})
NUMERIC = ("n_in", "n_out", "unjudged_in", "unjudged_out", "grade4_in", "grade4_out", "strong_in", "strong_out",
           "grade4_survival", "strong_survival", "low_removed", "efficiency", "topk_efficiency", "cap_cost",
           "redundant_out")


def macro_average(per_case: Sequence[Transition]) -> dict[str, dict[str, float | int | None]]:
    """One stage's transitions across questions: each figure first taken over a question's own
    instances of the stage (one per collection for a per-collection stage: counts summed,
    ratios averaged), then averaged over the
    questions where it is defined, with how many that was (``n``) out of how many questions
    (attempts) reached the stage (``of``). A question with nine collections weighs one."""
    by_attempt: dict[str, list[Transition]] = defaultdict(list)
    for t in per_case:
        by_attempt[t.attempt_id].append(t)
    out: dict[str, dict[str, float | int | None]] = {}
    for name in NUMERIC:
        vals = []
        for ts in by_attempt.values():
            mine = [getattr(t, name) for t in ts if getattr(t, name) is not None]
            if mine:
                # Retrieval lists (per path and vector) overlap, so their counts are averaged.
                vals.append(sum(mine) if name in COUNTS and not ts[0].retrieval else mean(mine))
        out[name] = {"mean": mean(vals) if vals else None, "n": len(vals), "of": len(by_attempt)}
    return out
