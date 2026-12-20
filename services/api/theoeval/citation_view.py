"""The citation view (#728): what citation-directed retrieval added, lost and cost.

One record per citation-arm attempt, ``CitationSummary``, holds the ``citations`` stage's
``info`` exactly as eval2b's step writes it (``app/rag/steps/citation_retrieval.py``,
``trace_admitted``): the lifecycle of each proposed citation, the fallback counts and the
proposal's model, usage and time. Later stages are read from the stage events by passage
id, as for any passage, and grades from the judgments.

**Against production.** "New" means new against the baseline arm on the same question:
- *never seen*: a strong passage (grade 3 or 4) that is nowhere in production's trace for the
  question (no retrieval path or stage saw it);
- *seen, not shown*: a strong passage production saw but did not display (Cohere or a later
  cut dropped it), which a citation brought back.
Both count once per question, however many citations name the passage.

**Same budget and bigger pool are never ranked together** (``citation_arms.budget``).

**Fallback** is not run (Carter, #728); the view shows what a fallback at 1, 3, 5 and 8
visible resolved passages would have done, by replacing the arm's score with production's on
the questions below the threshold. Exact-reference questions are counted apart.

Nothing here judges: an ungraded passage is counted as ungraded, never as weak.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean, median
from typing import TYPE_CHECKING, Any, ClassVar

from theoeval.artifacts import read_jsonl, register_append_only
from theoeval.citation_arms import BIGGER_POOL, SAME_BUDGET, CitationArm, parse
from theoeval.records import Record

if TYPE_CHECKING:
    from theoeval.views import Views

CITATIONS_VERSION = "citations-v1"
THRESHOLDS = (1, 3, 5, 8)
CITATION_STAGES = ("citations", "citation_inject")
MAX_LOST = 40
CUT = ("dropped", "merged", "not_selected")
# Survival is counted from the attempt's ``citations`` stage on. eval2b opens that stage once,
# right after fusion and eligibility, for 2a, 2b and 2c (configuration 1: as the head of its
# trace), so every later stage is one the cited passages went through; ``citation_inject``, at
# each mode's own step, is where the passages the pool lacked came in.


class CitationSummary(Record):
    """The ``citations`` stage's ``info`` for one attempt (eval2b's trace), as a run record."""

    KIND: ClassVar[str] = "citation_summary"

    attempt_id: str
    case_id: str
    arm_id: str
    mode: str
    downstream: str | None = None
    placement: str | None = None
    cap: int
    # Per citation: rank, raw, outcome, reason, version, passages [{id, collection, status,
    # found_by_retrieval}]. Kept as the step writes it, so a field it adds is not lost.
    lifecycle: list[dict[str, Any]]
    # resolved_eligible, resolved_visible, admitted, exact_reference, below_threshold,
    # citations, zero_citations.
    fallback: dict[str, Any]
    # model, level, usage, latency_ms, catalogue_version, prompt_hash, elapsed_ms.
    proposal: dict[str, Any]


register_append_only(CitationSummary, "citation_summaries.jsonl")

# The resolver's outcomes (eval2a's taxonomy) in plain words, in the order the view lists them.
OUTCOMES = {
    "resolved": "found in the corpus",
    "ambiguous": "could mean more than one passage",
    "unsupported_form": "written in a form the lookup does not read",
    "edition_mismatch": "numbered for another edition or translation",
    "corpus_gap": "a real work we do not hold",
    "not_found": "not found (it may not exist)",
    "ineligible": "found, but none of its passages may be shown (retired, hidden, or rights not cleared)",
    "other": "other problem",
}
# What became of each resolved passage before any later step (eval2b's lifecycle status).
STATUSES = {
    "admitted": "went into the search",
    "over_cap": "left out: over the limit of cited passages",
    "duplicate": "already brought by an earlier citation",
    "out_of_scope": "in a collection this search does not cover",
    "no_row": "the lookup returned no passage details",
    "visibility_unchecked": "left out: could not check it may be shown",
    "excluded_by_scope": "outside the chosen kinds of document or authors",
    "scope_unchecked": "left out: could not check it is inside the chosen kinds",
    "not_searchable": "hidden from search",
    "not_in_corpus": "no longer in the corpus",
    "ineligible": "may not be shown (retired, hidden, or rights not cleared)",
}


def summary_from_info(info: dict[str, Any], *, attempt_id: str, case_id: str, arm_id: str) -> CitationSummary:
    """The record for one attempt, from the ``citations`` stage's ``info`` exactly as eval2b's
    ``trace_admitted`` writes it. The runner calls this when it writes stage summaries out."""
    return CitationSummary(attempt_id=attempt_id, case_id=case_id, arm_id=arm_id, mode=info["mode"],
                           downstream=info.get("downstream"), placement=info.get("placement"), cap=info["cap"],
                           lifecycle=list(info.get("lifecycle") or []), fallback=dict(info.get("fallback") or {}),
                           proposal=dict(info.get("proposal") or {}))


def status_key(s: str) -> str:
    return s.split(":", 1)[0]


def read_summaries(views: Views) -> list[CitationSummary]:
    latest = {a.attempt_id for a in views.latest}
    return [s for s in read_jsonl(views.r.path / "citation_summaries.jsonl", CitationSummary).records
            if s.attempt_id in latest]


def citation_arms(views: Views) -> dict[str, CitationArm]:
    return {a.arm_id: c for a in views.r.manifest.arms if a.arm_id in views.arm_ids
            and (c := parse(a.pipeline)) is not None}


def reference_arm(views: Views) -> str | None:
    """What "new" is measured against: the comparison setup when it is not a citation setup,
    else production's control in the compared setups (else any non-citation setup)."""
    arms = {a.arm_id: a for a in views.r.manifest.arms if a.arm_id in views.arm_ids}
    plain = [a for a in arms.values() if parse(a.pipeline) is None]
    if views.baseline in arms and parse(arms[views.baseline].pipeline) is None:
        return views.baseline
    prod = [a for a in plain if "production" in a.label.lower()]
    return (prod or plain)[0].arm_id if (prod or plain) else None


def _f(value: Any, key: str, scope: str, **kw: Any) -> dict[str, Any]:
    from theoeval.views import fig

    return fig(value, key, scope=scope, version=CITATIONS_VERSION, **kw)


def _avg(xs: list[float]) -> float | None:
    return mean(xs) if xs else None


def build(views: Views) -> dict[str, Any]:
    r = views.r
    arms = citation_arms(views)
    base = reference_arm(views)
    summaries = read_summaries(views)
    by_attempt = {s.attempt_id: s for s in summaries}
    cases = r.cases

    # Production per question: every passage its trace saw, and what it showed.
    prod_seen: dict[str, set[str]] = defaultdict(set)
    prod_shown: dict[str, set[str]] = defaultdict(set)
    for a in views.latest:
        if a.arm_id == base:
            prod_seen[a.case_id] |= {e.passage_id for e in views.by_attempt_events[a.attempt_id]}
            prod_shown[a.case_id] |= set(views.shown(a))
    prod_cases = set(prod_seen)

    def grade(case_id: str, pid: str) -> int | None:
        return views.grade(case_id, pid)

    rows = []
    for arm_id, cite in arms.items():
        mine = [a for a in views.latest if a.arm_id == arm_id]
        summ = [by_attempt[a.attempt_id] for a in mine if a.attempt_id in by_attempt]
        missing = [a.attempt_id for a in mine if a.attempt_id not in by_attempt and a.completion != "failed"]
        rows.append(_arm(views, arm_id, cite, mine, summ, missing, prod_seen, prod_shown, prod_cases, grade, base))

    # Lists are kept apart by budget: the dashboard never ranks across them.
    groups = {b: [x["arm_id"] for x in rows if x["budget"] == b] for b in (SAME_BUDGET, BIGGER_POOL)}
    categories = sorted({c.category or "uncategorised" for c in cases.values()})
    empty = None
    if not arms:
        empty = ("This run has no citation setups (setups where an AI names the passages it thinks answer the "
                 "question), so there is nothing to show here. To see this view filled in, open a run made with "
                 "\"python -m theoeval sample --citations\" (the run named citations, when made that way).")
    elif not summaries:
        empty = ("This run's citation setups recorded nothing about their citations, so their outcomes cannot be "
                 "shown. The search runner does not write these records yet; the citations sample run has them.")
    elif base is None or not prod_cases:
        empty = ("There is no production search on these questions to compare with, so nothing can be called new. "
                 "Add the production control to the run.")
    return {**views._head(), "view": "citations", "version": CITATIONS_VERSION, "empty": empty,
            "reference_arm": base, "budget_groups": groups, "categories": categories,
            "thresholds": list(THRESHOLDS), "outcome_names": OUTCOMES, "status_names": STATUSES,
            "arms_data": rows}


def _arm(views: Views, arm_id: str, cite: CitationArm, mine: list, summ: list[CitationSummary],
         missing: list[str], prod_seen: dict[str, set[str]], prod_shown: dict[str, set[str]],
         prod_cases: set[str], grade, base: str | None) -> dict[str, Any]:
    r = views.r
    ids = [s.attempt_id for s in summ]
    outcomes: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    found = [0, 0]  # found by a retrieval path, judged (not None)
    per_attempt_new: list[int] = []
    per_attempt_new_shown: list[int] = []
    per_attempt_g4_new: list[int] = []
    new_never: set[tuple[str, str]] = set()
    new_unshown: set[tuple[str, str]] = set()
    proposed: list[int] = []
    zero = 0
    by_coll: dict[str, Counter[str]] = defaultdict(Counter)
    by_cat: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    stage_rows: dict[str, Counter[str]] = defaultdict(Counter)
    stage_seq: dict[str, list[int]] = defaultdict(list)
    lost: list[dict[str, Any]] = []
    already_shown = 0
    admitted_total = 0
    ungraded = 0
    strong_docs: set[str] = set()
    new_cases: set[str] = set()
    shown_cited = shown_total = 0
    exact_q: Counter[str] = Counter()
    new_docs: set[str] = set()
    by_id = {a.attempt_id: a for a in mine}
    for s in summ:
        a = by_id.get(s.attempt_id)
        case_id = s.case_id
        case = r.cases.get(case_id)
        cat = (case.category if case else None) or "uncategorised"
        shown = set(views.shown(a)) if a is not None else set()
        events = views.by_attempt_events.get(s.attempt_id, [])
        entry = min((e.stage_seq for e in events if e.stage == "citations"), default=None)
        proposed.append(len(s.lifecycle))
        zero += not s.lifecycle
        admitted: list[str] = []
        for c in s.lifecycle:
            outcomes[c.get("outcome") or "other"] += 1
            for p in c.get("passages", []):
                k = status_key(p.get("status") or "")
                statuses[k] += 1
                if k == "admitted":
                    admitted.append(p["id"])
                    if p.get("found_by_retrieval") is not None:
                        found[1] += 1
                        found[0] += bool(p["found_by_retrieval"])
        admitted = list(dict.fromkeys(admitted))
        admitted_total += len(admitted)
        n_new = n_new_shown = n_g4 = 0
        for pid in admitted:
            g = grade(case_id, pid)
            passage = r.passage_records.get(pid)
            coll = passage.collection if passage else "unknown"
            by_coll[coll]["admitted"] += 1
            if pid in shown:
                by_coll[coll]["shown"] += 1
            if pid in prod_shown.get(case_id, set()):
                already_shown += 1
            if g is None:
                ungraded += 1
                by_coll[coll]["ungraded"] += 1
            strong = g is not None and g >= 3
            if pid in shown:
                shown_cited += 1
            if strong:
                by_coll[coll]["strong"] += 1
                if passage:
                    strong_docs.add(passage.document_id)
            if strong and case_id in prod_cases and pid not in prod_shown[case_id]:
                (new_never if pid not in prod_seen[case_id] else new_unshown).add((case_id, pid))
                n_new += 1
                n_g4 += g == 4
                new_cases.add(case_id)
                n_new_shown += pid in shown
                by_coll[coll]["new_strong"] += 1
                if passage:
                    new_docs.add(passage.document_id)
            # How far it got: each stage after the citations joined, in order, whatever its grade.
            # The citation_inject step stays in: it is where a passage the pool lacked came in,
            # so the counts after it add up.
            mine_ev = sorted((e for e in events if e.passage_id == pid and e.stage != "citations"
                              and (entry is None or e.stage_seq > entry)), key=lambda e: e.stage_seq)
            cut = None
            for e in mine_ev:
                stage_seq[e.stage].append(e.stage_seq)
                stage_rows[e.stage]["entered"] += 1
                stage_rows[e.stage]["strong_entered"] += strong
                if e.decision in ("kept", "added"):
                    stage_rows[e.stage]["kept"] += 1
                    stage_rows[e.stage]["strong_kept"] += strong
                elif e.decision in CUT:
                    stage_rows[e.stage]["cut"] += 1
                    stage_rows[e.stage]["strong_cut"] += strong
                    cut = cut or e
            if strong and pid not in shown and len(lost) < MAX_LOST:
                lost.append({"case_id": case_id, "passage_id": pid, "attempt_id": s.attempt_id, "grade": g,
                             "reference": passage.reference if passage else None,
                             "document_title": passage.document_title if passage else None,
                             "stage": cut.stage if cut else None, "decision": cut.decision if cut else None,
                             "reason": cut.reason if cut else None,
                             "new_vs_production": case_id in prod_cases and pid not in prod_shown[case_id]})
        shown_total += len(shown)
        # Questions that name their passage: did a strong cited passage come back, and was it shown?
        if s.fallback.get("exact_reference") or (case is not None and case.profile == "exact_lookup"):
            exact_q["searches"] += 1
            exact_q["strong_cited"] += any((grade(case_id, p) or 0) >= 3 for p in admitted)
            exact_q["strong_shown"] += any((grade(case_id, p) or 0) >= 3 and p in shown for p in admitted)
        by_cat[cat]["cases"].append(case_id)
        per_attempt_new.append(n_new)
        per_attempt_new_shown.append(n_new_shown)
        per_attempt_g4_new.append(n_g4)
        by_cat[cat]["new_strong"].append(n_new)
        by_cat[cat]["new_shown"].append(n_new_shown)

    # Quality against production, question by question (repetitions averaged).
    q = views.case_q.get(arm_id, {})
    qb = views.case_q.get(base or "", {})
    paired = sorted(c for c, v in q.items() if v is not None and qb.get(c) is not None)
    diffs = {c: q[c] - qb[c] for c in paired}
    for c, d in diffs.items():
        case = r.cases.get(c)
        by_cat[(case.category if case else None) or "uncategorised"]["q_delta"].append(d)

    # Fallback, not run: what it would have done.
    below: dict[str, dict[int, list[bool]]] = defaultdict(lambda: defaultdict(list))
    exact: dict[str, bool] = {}
    for s in summ:
        exact[s.case_id] = exact.get(s.case_id, False) or bool(s.fallback.get("exact_reference"))
        for t in THRESHOLDS:
            v = (s.fallback.get("below_threshold") or {}).get(str(t))
            if v is not None:
                below[s.case_id][t].append(bool(v))
    fallback = []
    for t in THRESHOLDS:
        # A question's repetitions can differ: production stands in for the share of them below.
        share = {c: sum(d[t]) / len(d[t]) for c, d in below.items() if d.get(t)}
        fires = {c for c, f in share.items() if f > 0}
        with_fb = [share.get(c, 0) * qb[c] + (1 - share.get(c, 0)) * q[c] for c in paired]
        fallback.append({
            "threshold": t,
            "questions_below": len(fires), "questions": len(below),
            "exact_below": sum(1 for c in fires if exact.get(c)), "exact": sum(1 for v in exact.values() if v),
            "q_delta_with_fallback": _f(_avg([w - qb[c] for w, c in zip(with_fb, paired)]), "cite_fallback_q_delta",
                                        f"questions both this setup and production answered ({len(paired)}); on "
                                        f"the {len(fires & set(paired))} with fewer than {t} cited passages found, "
                                        "production's score stands in (for the share of repetitions below it)",
                                        denominator=len(paired), contributing=paired),
        })

    # Time and cost the citations added.
    spans = [sp for sp in views.spans if sp.attempt_id in set(ids) and sp.stage in CITATION_STAGES]
    cost_by_attempt: dict[str, float] = defaultdict(float)
    priced = set()
    for sp in spans:
        if sp.standalone_cost_usd is not None:
            cost_by_attempt[sp.attempt_id] += float(sp.standalone_cost_usd)
            priced.add(sp.attempt_id)
    proposer_ms = [float(s.proposal["latency_ms"]) for s in summ if s.proposal.get("latency_ms") is not None]
    tokens = Counter()
    for s in summ:
        for k, v in (s.proposal.get("usage") or {}).items():
            if isinstance(v, (int, float)):
                tokens[k] += v
    total: dict[str, float] = defaultdict(float)
    for sp in views.spans:
        if sp.attempt_id is not None and sp.standalone_cost_usd is not None:
            total[sp.attempt_id] += float(sp.standalone_cost_usd)
    cost_arm = [total[a.attempt_id] for a in mine if a.attempt_id in total]
    cost_base = [total[a.attempt_id] for a in views.latest if a.arm_id == base and a.attempt_id in total]
    ms_arm = [m for a in mine if a.latency_eligible and (m := _ms(a)) is not None]
    ms_base = [m for a in views.latest if a.arm_id == base and a.latency_eligible
               and (m := _ms(a)) is not None]
    completed = sum(1 for a in mine if a.completion == "completed")

    n = len(summ)
    attempt_scope = f"this setup's {n} search(es) with a citation record"
    exclusions = [f"{len(missing)} search(es) have no citation record"] if missing else []
    return {
        "arm_id": arm_id, "configuration": cite.configuration, "mode": cite.mode, "downstream": cite.downstream,
        "placement": cite.placement, "cap": cite.cap, "level": cite.level, "model": cite.model,
        "budget": cite.budget, "meaning": cite.meaning(), "searches": n, "missing_records": missing,
        "proposed_per_question": _f(_avg(proposed), "cite_proposed", attempt_scope, numerator=sum(proposed),
                                    denominator=n, exclusions=exclusions, contributing=ids),
        "zero_citation_share": _f(zero / n if n else None, "cite_zero_share", attempt_scope, numerator=zero,
                                  denominator=n, contributing=ids),
        "admitted_per_question": _f(admitted_total / n if n else None, "cite_admitted", attempt_scope,
                                    numerator=admitted_total, denominator=n, contributing=ids),
        "found_by_retrieval_share": _f(found[0] / found[1] if found[1] else None, "cite_found_by_retrieval",
                                       "passages that went into the search, in setups that also ran the normal "
                                       "search" + ("" if cite.mode != "alone" else " (this setup runs none)"),
                                       numerator=found[0], denominator=found[1], contributing=ids),
        "new_strong_per_question": _f(_avg(per_attempt_new), "cite_new_strong", attempt_scope,
                                      numerator=sum(per_attempt_new), denominator=n, contributing=ids,
                                      exclusions=[f"{ungraded} cited passage(s) not graded yet"] if ungraded else []),
        "new_strong_shown_per_question": _f(_avg(per_attempt_new_shown), "cite_new_strong_shown", attempt_scope,
                                            numerator=sum(per_attempt_new_shown), denominator=n, contributing=ids),
        "new_exceptional_per_question": _f(_avg(per_attempt_g4_new), "cite_new_exceptional", attempt_scope,
                                           numerator=sum(per_attempt_g4_new), denominator=n, contributing=ids),
        "questions_with_new": len(new_cases),
        "new_never_seen": len(new_never), "new_seen_not_shown": len(new_unshown),
        "already_shown_by_production": already_shown, "admitted": admitted_total, "ungraded": ungraded,
        "duplicates": statuses.get("duplicate", 0),
        "works_strong": len(strong_docs), "works_new": len(new_docs),
        "q_delta": _f(_avg(list(diffs.values())), "cite_q_delta",
                      f"the {len(paired)} question(s) both this setup and production answered",
                      denominator=len(paired), contributing=paired),
        "outcomes": dict(outcomes), "statuses": dict(statuses),
        "survival": [{"stage": st, **dict(c)} for st, c in
                     sorted(stage_rows.items(), key=lambda kv: median(stage_seq[kv[0]]))],
        "by_collection": {k: dict(v) for k, v in sorted(by_coll.items())},
        "by_category": {k: {"questions": len(set(v["cases"])) or len(v["q_delta"]),
                            "new_strong_per_question": _avg(v["new_strong"]),
                            "new_shown_per_question": _avg(v["new_shown"]),
                            "q_delta": _avg(v["q_delta"])} for k, v in sorted(by_cat.items())},
        "fallback": fallback,
        "added_cost_per_search": _f(_avg([cost_by_attempt[i] for i in priced]) if priced else None,
                                    "cite_added_cost", f"the {len(priced)} search(es) whose citation calls have a "
                                    "price", unit="usd", denominator=len(priced),
                                    contributing=[sp.span_id for sp in spans]),
        "proposer_ms": _f(median(proposer_ms) if proposer_ms else None, "cite_proposer_ms",
                          f"{len(proposer_ms)} citation request(s)", unit="ms", denominator=len(proposer_ms),
                          contributing=ids),
        "time_vs_production_ms": _f(median(ms_arm) - median(ms_base) if ms_arm and ms_base else None,
                                    "cite_time_delta", "typical time of this setup's searches minus production's",
                                    unit="ms", denominator=len(ms_arm), contributing=[a.attempt_id for a in mine]),
        "proposer_tokens_per_search": {k: v / n for k, v in tokens.items()} if n else {},
        "cost_vs_production": _f(mean(cost_arm) - mean(cost_base) if cost_arm and cost_base else None,
                                 "cite_cost_delta", "estimated cost per search of this setup minus production's, every "
                                 "call included (a skipped search step counts as saved)", unit="usd",
                                 denominator=len(cost_arm), contributing=[a.attempt_id for a in mine]),
        "shown_from_citations": _f(shown_cited / shown_total if shown_total else None, "cite_shown_share",
                                   f"the {shown_total} card(s) this setup showed", numerator=shown_cited,
                                   denominator=shown_total, contributing=ids),
        "exact_reference": {"searches": exact_q["searches"], "strong_cited": exact_q["strong_cited"],
                            "strong_shown": exact_q["strong_shown"]},
        "ruled_out": len(views._blocks().get(arm_id, [])),
        "worked": _f(completed / len(mine) if mine else None, "cite_worked",
                     f"this setup's {len(mine)} search(es)", numerator=completed, denominator=len(mine),
                     contributing=[a.attempt_id for a in mine]),
        "lost_strong": lost,
    }


def _ms(a) -> float | None:
    return None if a.finished_at is None else (a.finished_at - a.started_at).total_seconds() * 1000
