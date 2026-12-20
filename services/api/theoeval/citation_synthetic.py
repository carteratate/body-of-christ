"""A seeded synthetic run of citation-directed retrieval arms beside production (#728).

Until eval2b's runner writes citation records from real offline runs, the citation view needs
something to show. This builds on ``synthetic.run_synthetic``: production (all three switches)
is the control, and six citation arms (configurations 1, 2a, 2b and 2c, in both budgets) get
an invented proposer whose citations resolve to the question's synthetic passages, more often
to well-graded ones. Each attempt gets:

- one ``CitationSummary`` shaped exactly like eval2b's ``citations`` stage ``info``;
- a ``citations`` stage event per admitted passage, and for 2a, 2b and 2c a
  ``citation_inject`` event for each one that was not already in the arm's pool, followed by
  invented decisions at the stages after it (a strong one is sometimes shown, replacing the
  last card, so the displayed set and its hash change);
- for configuration 1, a trace of its own: the cited passages are the only candidates;
- a ``citations`` provider span for the proposer, priced at the fixture rates.

**Nothing here is a measurement.** Every citation, outcome, grade, time and price is a random
draw; the run is labelled practice data like every synthetic run.

    cd services/api && .venv/bin/python -m theoeval sample --citations
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from theoeval.artifacts import RunDir
from theoeval.citation_arms import parse
from theoeval.citation_view import THRESHOLDS, CitationSummary
from theoeval.hashing import passage_subject_hash, set_hash
from theoeval.records import ArmConfig, Attempt, ProviderSpan, StageEvent
from theoeval.synthetic import _Case, run_synthetic

PROPOSER_MS = 650
ARMS = (
    ("alone_none", "cite_alone_none_c25_A1_luna", (False, False, False)),
    ("alone_both", "cite_alone_both_c25_A2_luna", (False, True, True)),
    ("rrf", "cite_rrf_c8_A2_luna", (True, True, True)),
    ("cohere_sub", "cite_cohere_sub_c8_A2_luna", (True, True, True)),
    ("cohere_exp", "cite_cohere_expand_c8_A2_luna", (True, True, True)),
    ("seats_sub", "cite_seats_sub_c8_A2_haiku", (True, True, True)),
)
OUTCOME_WEIGHTS = {"resolved": 60, "ambiguous": 7, "unsupported_form": 4, "edition_mismatch": 6, "corpus_gap": 8,
                   "not_found": 11, "ineligible": 4}
# Where each mode's passages join the production trace (stage names of the synthetic tracer).
# 2a applies to the fused pool, so its first step after the citations is the shortlist.
JOIN = {"rrf": "collection_trim", "cohere_pool": "cohere", "listwise_seats": "listwise"}
AFTER = ("collection_trim", "cohere", "seat_trim", "listwise", "display")
# The runner's own reason codes for a cut at each step (the dashboard's REASON names them).
REASON_AT = {"collection_trim": "cohere_unit_budget", "seat_trim": "beyond_seats"}


def arms() -> tuple[ArmConfig, ...]:
    out = [ArmConfig(arm_id=a, label=f"citations: {p}", hyde=h, dedicated_rerank=c, listwise_rerank=lw, pipeline=p)
           for a, p, (h, c, lw) in ARMS]
    out.append(ArmConfig(arm_id="production", label="production (control)", hyde=True, dedicated_rerank=True,
                         listwise_rerank=True, pipeline="production"))
    return tuple(out)


def _event(base: StageEvent, **kw: Any) -> StageEvent:
    fields = {"attempt_id": base.attempt_id, "stage_seq": 0, "stage_id": "", "passage_id": "", "decision": "kept",
              "v": base.v}
    fields.update(kw)
    return StageEvent(**fields)


def _extend(c: _Case, records: dict[str, Any], rng: random.Random) -> list[CitationSummary]:
    events: list[StageEvent] = records["stage_events.jsonl"]
    spans: list[ProviderSpan] = records["provider_spans.jsonl"]
    attempts: list[Attempt] = records["attempts.jsonl"]
    alias = c.spec["aliases"]
    grades = {alias[a]: g for a, g in c.spec["grades"].items()}
    pids = list(grades)
    cfg = {a.arm_id: parse(a.pipeline) for a in arms()}
    out = []
    gap = c.case.profile == "gap"
    for i, a in enumerate(list(attempts)):
        cite = cfg.get(a.arm_id)
        if cite is None:
            continue
        mine = [e for e in events if e.attempt_id == a.attempt_id]
        retrieved = {e.passage_id for e in mine if e.stage.startswith("retrieve:")}
        # The proposer: a few citations, most to a real passage, better-graded ones likelier.
        n_cit = 0 if gap and rng.random() < 0.6 else rng.choice((0, 2, 3, 4, 5, 6) if not gap else (1, 2))
        ranked = sorted(pids, key=lambda p: -(grades[p] + rng.gauss(0, 1.3 if cite.level != "A0" else 2.0)))
        lifecycle, seen, admitted, eligible = [], set(), [], []
        for rank in range(1, n_cit + 1):
            outcome = rng.choices(list(OUTCOME_WEIGHTS), weights=list(OUTCOME_WEIGHTS.values()))[0]
            if gap and outcome == "resolved":
                outcome = "corpus_gap"
            passages = []
            if outcome == "resolved":
                for pid in ranked[rank - 1: rank - 1 + rng.choice((1, 1, 2))]:
                    if pid in seen:
                        status = "duplicate"
                    elif len(admitted) >= cite.cap:
                        status = "over_cap"
                        eligible.append(pid)
                    else:
                        status = "admitted"
                        admitted.append(pid)
                        eligible.append(pid)
                    seen.add(pid)
                    passages.append({"id": pid, "collection": c.passages[pid].collection, "status": status,
                                     "found_by_retrieval": None if cite.mode == "alone" else pid in retrieved})
            elif outcome == "ineligible":
                pid = ranked[-rank]
                passages.append({"id": pid, "collection": c.passages[pid].collection, "status": "ineligible:retired",
                                 "found_by_retrieval": None if cite.mode == "alone" else pid in retrieved})
            reason = {"ambiguous": "two works share this title", "edition_mismatch": "numbered for the Vulgate",
                      "corpus_gap": "work not held", "not_found": "no such section",
                      "unsupported_form": "a page number"}.get(outcome)
            lifecycle.append({"rank": rank, "raw": f"Synthetic citation {rank} for {c.case.case_id}",
                              "outcome": outcome, "reason": reason, "version": "synthetic-resolver-1",
                              "passages": passages})
        if cite.mode == "alone":
            shown = _alone(events, a, admitted, cite.downstream or "none", grades, rng)
        else:
            shown = _inject(events, a, admitted, cite, grades, rng)
        if shown is not None:
            attempts[i] = a.model_copy(update={
                "displayed_set_hash": set_hash(c.case.case_id, [passage_subject_hash(c.passages[p]) for p in shown]),
                "outcome": a.outcome if shown else "no_candidates"})
        _proposer_span(spans, a, cite, rng)
        visible = len(eligible)  # eval2b counts these before the cap
        out.append(CitationSummary(
            attempt_id=a.attempt_id, case_id=c.case.case_id, arm_id=a.arm_id, mode=cite.mode,
            downstream=cite.downstream, placement=cite.placement, cap=cite.cap, lifecycle=lifecycle,
            fallback={"resolved_eligible": len(eligible), "resolved_visible": visible, "admitted": len(admitted),
                      "exact_reference": c.case.profile == "exact_lookup",
                      "below_threshold": {str(t): visible < t for t in THRESHOLDS},
                      "citations": n_cit, "zero_citations": n_cit == 0},
            proposal={"model": f"synthetic-{cite.model}", "level": cite.level,
                      "usage": {"input": {"A0": 1500, "A1": 25000, "A2": 80000}[cite.level] + rng.randint(0, 900),
                                "output": 90 * n_cit + rng.randint(40, 120)},
                      "latency_ms": PROPOSER_MS + rng.randint(-200, 600), "catalogue_version": f"synthetic-{cite.level}",
                      "prompt_hash": "synthetic", "elapsed_ms": PROPOSER_MS},
        ))
    return out


def _proposer_span(spans: list[ProviderSpan], a: Attempt, cite, rng: random.Random) -> None:
    mine = [s for s in spans if s.attempt_id == a.attempt_id]
    took = (PROPOSER_MS + rng.randint(-200, 600)) * 1_000_000
    if cite.mode == "alone":
        # Nothing is retrieved: the proposer comes first and every later call waits for it.
        keep = [s for s in mine if s.stage in ("cohere", "listwise")]
        for s in mine:
            spans.remove(s)
        t = took
        for s in sorted(keep, key=lambda s: s.start_ns):
            d = s.end_ns - s.start_ns
            spans.append(s.model_copy(update={"start_ns": t, "end_ns": t + d}))
            t += d
    template = mine[0] if mine else None
    spans.append(ProviderSpan(
        span_id=f"{a.attempt_id}:citations", attempt_id=a.attempt_id, stage="citations",
        stage_id=f"{a.attempt_id}:citations", provider="synthetic", model=f"synthetic-{cite.model}",
        billing="fake", start_ns=0, end_ns=took, v=template.v if template else 1,
    ))


def _rank(pids: list[str], grades: dict[str, int], rng: random.Random, noise: float) -> list[str]:
    return sorted(pids, key=lambda p: -(grades[p] + rng.gauss(0, noise)))


def _alone(events: list[StageEvent], a: Attempt, admitted: list[str], downstream: str, grades: dict[str, int],
           rng: random.Random) -> list[str]:
    """Configuration 1: the trace starts at the citations; nothing is retrieved."""
    old = [e for e in events if e.attempt_id == a.attempt_id]
    for e in old:
        events.remove(e)
    base = old[0]
    sid = lambda st: f"{a.attempt_id}:{st}"  # noqa: E731
    new: list[StageEvent] = []
    seq, parent = 10, ()

    def stage(name: str, keep: list[str], given: list[str], why: str, cut: str = "dropped") -> None:
        nonlocal seq, parent
        for r, p in enumerate(keep, 1):
            new.append(_event(base, stage=name, stage_seq=seq, stage_id=sid(name), parent_stage_ids=parent,
                              passage_id=p, input_rank=given.index(p) + 1, output_rank=r,
                              collection=None, decision="kept"))
        for p in given:
            if p not in keep:
                new.append(_event(base, stage=name, stage_seq=seq, stage_id=sid(name), parent_stage_ids=parent,
                                  passage_id=p, input_rank=given.index(p) + 1, decision=cut,
                                  reason=why if cut == "dropped" else None))
        parent, seq = (sid(name),), seq + 10

    stage("citations", admitted, admitted, "")
    cur = list(admitted)
    if downstream in ("cohere", "both"):
        ordered = _rank(cur, grades, rng, 0.8)
        stage("cohere", ordered, cur, "")
        cur = ordered[:8]
        stage("seat_trim", cur, ordered, "beyond_seats")
    if downstream in ("llm", "both"):
        pick = _rank(cur, grades, rng, 0.6)[:5]
        stage("listwise", pick, cur, "", cut="not_selected")
        cur = pick
    else:
        stage("seat_trim", cur[:5], cur, "beyond_seats")
        cur = cur[:5]
    stage("display", cur, cur, "")
    events.extend(new)
    return cur


def _inject(events: list[StageEvent], a: Attempt, admitted: list[str], cite, grades: dict[str, int],
            rng: random.Random) -> list[str] | None:
    """2a, 2b, 2c: production's trace, with the cited passages that were not in its pool
    joining at their stage and carried, or cut, after it."""
    mine = [e for e in events if e.attempt_id == a.attempt_id]
    if not mine:
        return None
    base = mine[0]
    seq_of = {e.stage: e.stage_seq for e in mine}
    id_of = {e.stage: e.stage_id for e in mine}
    for e in mine:  # room for the citation stages between the tracer's
        events[events.index(e)] = e.model_copy(update={"stage_seq": e.stage_seq * 10})
    join = JOIN[cite.mode]
    # As eval2b opens it: the citations stage right after fusion, for every mode; the injection
    # just before each mode's own step.
    sid = f"{a.attempt_id}:citations"
    for r, p in enumerate(admitted, 1):
        events.append(_event(base, stage="citations", stage_seq=seq_of.get("fuse", 0) * 10 + 3, stage_id=sid,
                             passage_id=p, output_rank=r, decision="kept"))
    if join not in seq_of:
        return None
    # A cited passage already shown changes nothing. Any other one is re-decided from where the
    # citations join: one the normal search never found enters there, and one it found but cut
    # is brought back there (its later events are replaced).
    shown_before = {e.passage_id for e in mine if e.stage == "display"}
    new = [p for p in admitted if p not in shown_before]
    cutoff = seq_of[join] * 10
    for e in [e for e in events if e.attempt_id == a.attempt_id and e.passage_id in new
              and e.stage_seq >= cutoff and e.stage not in ("citations", "citation_inject")]:
        events.remove(e)
    inject_id = f"{a.attempt_id}:citation_inject"
    why = {"rrf": "citation", "cohere_pool": "citation_expansion" if cite.placement == "expand" else "citation",
           "listwise_seats": "citation_reserved_seat"}[cite.mode]
    for r, p in enumerate(new, 1):
        events.append(_event(base, stage="citation_inject", stage_seq=seq_of[join] * 10 - 5, stage_id=inject_id,
                             parent_stage_ids=(sid,), passage_id=p, output_rank=r, decision="added", reason=why))
    display = sorted((e for e in events if e.attempt_id == a.attempt_id and e.stage == "display"),
                     key=lambda e: e.output_rank or 0)
    shown = [e.passage_id for e in display]
    started = False
    for st in AFTER:
        if st == join:
            started = True
        if not started or st not in seq_of:
            continue
        for p in list(new):
            g = grades[p]
            if st == "listwise":
                take = shown and ((g == 4 and rng.random() < 0.6) or (g == 3 and rng.random() < 0.3))
                if take:
                    out_p = shown[-1]
                    _swap(events, a.attempt_id, out_p, p, seq_of, id_of, base)
                    shown[-1] = p
                else:
                    events.append(_event(base, stage=st, stage_seq=seq_of[st] * 10, stage_id=id_of[st], passage_id=p,
                                         decision="not_selected"))
                new.remove(p)
                continue
            if st == "display":
                continue
            keep = st == "cohere" or (g >= 3 and rng.random() < 0.75) or (g == 2 and rng.random() < 0.3)
            events.append(_event(base, stage=st, stage_seq=seq_of[st] * 10, stage_id=id_of[st], passage_id=p,
                                 output_rank=50 + new.index(p) if keep else None,
                                 decision="kept" if keep else "dropped",
                                 reason=None if keep else REASON_AT.get(st, "global_cap")))
            if not keep:
                new.remove(p)
    return shown


def _swap(events: list[StageEvent], attempt_id: str, out_p: str, in_p: str, seq_of, id_of, base) -> None:
    """A cited passage takes the last card's place at the final pick and on display."""
    for i, e in enumerate(events):
        if e.attempt_id != attempt_id or e.passage_id != out_p:
            continue
        if e.stage == "listwise" and e.decision == "kept":
            rank = e.output_rank
            events[i] = e.model_copy(update={"decision": "not_selected", "output_rank": None})
            events.append(_event(base, stage="listwise", stage_seq=seq_of["listwise"] * 10,
                                 stage_id=id_of["listwise"], passage_id=in_p, output_rank=rank, decision="kept"))
        elif e.stage == "display":
            events[i] = e.model_copy(update={"passage_id": in_p})


def run_citation_synthetic(home: Path | None = None, run_id: str | None = None, n_cases: int = 10,
                           seed: int = 0) -> RunDir:
    return run_synthetic(home, run_id, n_cases, seed, arm_list=arms(), extend=_extend,
                         suite=f"citations-synthetic-{n_cases}-seed{seed}")
