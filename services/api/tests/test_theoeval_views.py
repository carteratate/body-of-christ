"""Step 2D (#692): the six views, and the exit test's three hand reconciliations: one quality
score, one critical path and one bill, each worked out here without the code under test."""

from __future__ import annotations

import math
import socket
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from theoeval.readapi import RunReader, make_app
from theoeval.records import ProviderSpan, StageEvent
from theoeval.sample import run_sample
from theoeval.synthetic import PRICES, run_synthetic
from theoeval.views import Views, critical_path


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the views must not touch the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    return tmp_path_factory.mktemp("views-home")


@pytest.fixture(scope="module")
def prayer(home):
    return run_sample("prayer", home=home, run_id="views-prayer")


@pytest.fixture(scope="module")
def synthetic(home):
    return run_synthetic(home=home, run_id="views-synthetic", n_cases=10, seed=0)


@pytest.fixture(scope="module")
def client(home, prayer, synthetic):
    return TestClient(make_app(home))


def _w(i):
    return 1 / math.log2(i + 1)


# --- Hand reconciliation 1: a quality score --------------------------------------------


def test_a111s_q_on_the_prayer_fixture_reconciles_by_hand(client):
    # a111 displays grades 3 3 4 3 4 3 (Matthew, Philippians, ST ad 1, ST ad 3, Augustine to
    # Proba, Catena). The pool holds every passage either arm saw: 4 4 4 3 3 3 3 2 2 1 1 0.
    shown = [3, 3, 4, 3, 4, 3]
    pool = sorted([4, 4, 4, 3, 3, 3, 3, 2, 2, 1, 1, 0], reverse=True)
    dcg = sum((2**g - 1) * _w(i) for i, g in enumerate(shown, start=1))
    ideal = sum((2**g - 1) * _w(i) for i, g in enumerate(pool[:10], start=1))
    R = 100 * dcg / ideal
    Y = 100 * (1 - math.exp(-(0.6 * 4 + 1.0 * 2) / 4))  # four 3s (0.6), two 4s (1.0)
    P = 100.0  # every card is 3+, signal value 1
    C, H = 25 * 3, 25 * 3  # the set judge: complementarity 3, holistic 3
    Q = 0.30 * R + 0.25 * Y + 0.20 * P + 0.15 * C + 0.10 * H
    q = client.get("/api/runs/views-prayer/views/quality").json()
    a111 = next(a for a in q["arms_data"] if a["arm_id"] == "a111")
    assert a111["Q"]["value"] == pytest.approx(Q)
    assert a111["components"]["R"]["value"] == pytest.approx(R)
    assert a111["components"]["Y"]["value"] == pytest.approx(Y)
    assert a111["Q"]["denominator"] == 1 and a111["Q"]["n_contributing"] > 0


# --- Hand reconciliation 2: a critical path --------------------------------------------


def test_a111s_critical_path_on_the_prayer_fixture_reconciles_by_hand(client):
    # Spec timings (ms): fts 0-310, hyde 0-880, embed 880-1030, query 880-1080,
    # retrieve:hyde 1030-1240, cohere 1240-1650, listwise 1650-4150. The chain of waits that
    # ends last: hyde -> embed -> retrieve:hyde -> cohere -> listwise, 0 to 4150 ms. Summing
    # every duration (310+880+150+200+210+410+2500 = 4660) would overstate it.
    lat = client.get("/api/runs/views-prayer/views/latency", params={"attempt": "views-prayer:a111:0"}).json()
    w = lat["waterfall"]
    assert w["critical_path"]["value"] == 4150
    assert w["critical_path"]["numerator"] == "hyde + embed + retrieve:hyde + cohere + listwise"
    assert w["sum_of_durations_ms"] == 4660 and w["attempt_ms"] == 4150
    assert w["first_backend_result_ms"] == 310
    assert lat["missing"] == ["the time the browser takes to draw the page"]


def test_parallel_spans_are_never_summed():
    s = [ProviderSpan(span_id=n, stage="retrieve:fts", provider="f", billing="fake", start_ns=a, end_ns=b)
         for n, a, b in (("a", 0, 100), ("b", 0, 90), ("c", 100, 150))]
    assert critical_path(s) == (["a", "c"], 150)


# --- Hand reconciliation 3: a bill -----------------------------------------------------


def test_one_synthetic_attempts_bill_reconciles_by_hand(synthetic, client):
    r = RunReader(synthetic.path)
    try:
        att = "views-synthetic:synthetic-00:a111:0"
        spans = [s for s in r.records("provider_spans", ProviderSpan) if s.attempt_id == att]
    finally:
        r.close()
    u = {s.stage: s.usage for s in spans}
    # Pinned prices: HyDE $1/M in, $5/M out; embedding $0.02/M; Cohere $0.002 per search unit;
    # listwise $3/M in, $15/M out. Retrieval calls are unpriced.
    hand = (Decimal(str(u["hyde"]["input_tokens"])) * Decimal("1") / 10**6
            + Decimal(str(u["hyde"]["output_tokens"])) * Decimal("5") / 10**6
            + Decimal(str(u["embed"]["input_tokens"])) * Decimal("0.02") / 10**6
            + Decimal(str(u["cohere"]["search_units"])) * Decimal("0.002")
            + Decimal(str(u["listwise"]["input_tokens"])) * Decimal("3") / 10**6
            + Decimal(str(u["listwise"]["output_tokens"])) * Decimal("15") / 10**6)
    assert PRICES["cohere"]["search_units"] == Decimal("0.002")
    cost = client.get("/api/runs/views-synthetic/views/cost").json()
    got = next(x for x in cost["per_attempt"] if x["attempt_id"] == att)["estimate"]
    assert got == pytest.approx(float(hand), abs=1e-9)
    assert all(a["spend"]["value"] == 0 for a in cost["arms_data"])  # fakes spend nothing


# --- The views ------------------------------------------------------------------------


def test_every_view_answers_with_indicators_and_drill_down(client):
    for name in ("overview", "quality", "trace", "latency", "cost", "reliability"):
        v = client.get(f"/api/runs/views-synthetic/views/{name}").json()
        assert v["indicators"]["fixture"] and v["indicators"]["synthetic_judgments"], name
        assert v["exploratory"] is False
    o = client.get("/api/runs/views-synthetic/views/overview").json()
    q = o["arms_data"][0]["Q"]
    assert set(q) >= {"value", "numerator", "denominator", "scope", "version", "exclusions", "contributing"}
    assert client.get("/api/runs/views-synthetic/views/nope").status_code == 404
    assert client.get("/api/runs/views-synthetic/views/trace", params={"arm": "zzz"}).status_code == 422


def test_the_frontier_holds_no_dominated_arm(client):
    arms = client.get("/api/runs/views-synthetic/views/overview").json()["arms_data"]
    vals = {a["arm_id"]: (a["Q"]["value"], a["latency_median"]["value"], a["cost_per_attempt"]["value"]) for a in arms}
    for a in arms:
        for d in a["dominated_by"]:
            qa, ta, ca = vals[a["arm_id"]]
            qd, td, cd = vals[d]
            assert qd >= qa and td <= ta and cd <= ca and (qd > qa or td < ta or cd < ca)
        assert a["frontier"] == (not a["dominated_by"])


def test_a_local_reweighting_is_labelled_exploratory_and_reranks(client):
    base = client.get("/api/runs/views-synthetic/views/overview").json()
    moved = client.get("/api/runs/views-synthetic/views/overview", params={"R": 1, "Y": 0, "P": 0, "C": 0, "H": 0}).json()
    assert moved["exploratory"] is True and moved["profile"]["name"] == "exploratory"
    assert [a["Q"]["value"] for a in moved["arms_data"]] != [a["Q"]["value"] for a in base["arms_data"]]
    same = client.get("/api/runs/views-synthetic/views/overview", params={"R": 0.3}).json()
    assert same["exploratory"] is False  # the frozen weights, typed again, are not exploratory


def test_quality_compares_arms_only_on_paired_open_questions(client, synthetic):
    q = client.get("/api/runs/views-synthetic/views/quality").json()
    r = RunReader(synthetic.path)
    try:
        open_cases = {c for c, case in r.cases.items() if case.profile == "open"}
    finally:
        r.close()
    assert set(q["paired_cases"]) < open_cases  # the degraded a100 attempt drops its question for every arm
    a000 = next(a for a in q["arms_data"] if a["arm_id"] == "a000")
    assert a000["vs_baseline"]["n_cases"] == len(q["paired_cases"])
    assert a000["exact"] and a000["gap"]  # reported under their own profiles


def test_reliability_shows_the_failure_its_retry_and_the_degradation(client):
    rel = {a["arm_id"]: a for a in client.get("/api/runs/views-synthetic/views/reliability").json()["arms_data"]}
    assert rel["a001"]["failures"][0]["reason"] == "listwise timed out (synthetic)"
    assert rel["a001"]["retries"][0]["parent"] == rel["a001"]["failures"][0]["attempt_id"]
    assert rel["a001"]["first_attempt_success"]["value"] == pytest.approx(9 / 10)
    assert rel["a001"]["experienced_success"]["value"] == 1
    assert rel["a100"]["degraded"][0]["degradations"] == ["hyde_partial"]


def test_cost_per_success_counts_the_failed_attempts_spend(client):
    cost = {a["arm_id"]: a for a in client.get("/api/runs/views-synthetic/views/cost").json()["arms_data"]}
    a001 = cost["a001"]
    assert a001["per_success"]["numerator"] == pytest.approx(a001["estimate"]["value"])
    assert a001["per_success"]["denominator"] == 10


def test_trace_macro_averages_and_names_what_replaced_each_lost_strong_passage(client):
    t = client.get("/api/runs/views-synthetic/views/trace", params={"arm": "a111"}).json()
    stages = [s["stage"] for s in t["stages"]]
    assert stages.index("collection_trim") < stages.index("listwise") < stages.index("display")
    eff = next(s for s in t["stages"] if s["stage"] == "collection_trim")["figures"]["efficiency"]
    assert 0 < eff["value"] <= 1 and eff["denominator"] <= 10
    assert all(x["lost_grade"] >= 3 for x in t["lost_strong"])
    assert t["lost_strong"] and all("kept_grade" in x for x in t["lost_strong"])


def test_views_reproduce_on_the_same_seed(home, synthetic):
    other = run_synthetic(home=home, run_id="views-synthetic-again", n_cases=10, seed=0)
    a, b = RunReader(synthetic.path), RunReader(other.path)
    try:
        qa = [x["Q"]["value"] for x in Views(a).overview()["arms_data"]]
        qb = [x["Q"]["value"] for x in Views(b).overview()["arms_data"]]
    finally:
        a.close()
        b.close()
    assert qa == qb


# --- Review round 1 regressions -------------------------------------------------------


def test_zero_length_spans_at_one_instant_do_not_hang_the_critical_path():
    s = [ProviderSpan(span_id=n, stage="retrieve:fts", provider="f", billing="fake", start_ns=a, end_ns=b)
         for n, a, b in (("x", 10, 10), ("y", 10, 10), ("z", 10, 20))]
    path, total = critical_path(s)
    assert path[-1] == "z" and len(path) == len(set(path)) and total == 10


def test_the_critical_path_is_named_in_path_order():
    s = [ProviderSpan(span_id=n, stage=st, provider="f", billing="fake", start_ns=a, end_ns=b)
         for n, st, a, b in (("b", "listwise", 100, 200), ("a", "hyde", 0, 100))]
    assert critical_path(s)[0] == ["a", "b"]


def test_a_non_finite_yield_scale_is_refused(client):
    for bad in ("nan", "inf"):
        assert client.get("/api/runs/views-synthetic/views/overview", params={"yield_scale": bad}).status_code == 422


def test_a_question_one_arm_lost_is_disclosed_on_every_arm(synthetic):
    r = RunReader(synthetic.path)
    try:
        v = Views(r)
        q_by_arm = {arm: dict(cases) for arm, cases in v.case_q.items()}
        victim = sorted(v.paired_cases)[0]
        q_by_arm["a000"][victim] = None  # as if a000's attempt on it had failed
        v = Views(r)
        v.__dict__["case_q"] = q_by_arm
        q = v.quality()
        o = v.overview()
    finally:
        r.close()
    assert victim not in q["paired_cases"]
    a001 = next(a for a in q["arms_data"] if a["arm_id"] == "a001")
    asked = r.cases[victim].question  # the note names the question in words
    assert any(asked in x for x in a001["Q"]["exclusions"])
    assert any(asked in x for x in a001["components"]["R"]["exclusions"])
    assert victim in a001["vs_baseline"]["unpaired"] and "synthetic-03" in a001["vs_baseline"]["unpaired"]
    assert any(asked in x for x in next(a for a in o["arms_data"] if a["arm_id"] == "a001")["Q"]["exclusions"])


def test_a_gain_inside_the_tie_margin_is_a_tie_not_a_win():
    from theoeval.bootstrap import paired_bootstrap

    base = {f"q{i}": 50.0 for i in range(20)}
    cand = {f"q{i}": 50.0 + 0.1 + (i % 3) * 0.09 for i in range(20)}
    assert paired_bootstrap(base, cand, iterations=1000).verdict == "tie"


# --- Gap audit (G2, G3): incomplete pools and empty displays -----------------------------


def _records(rd):
    from theoeval.records import Attempt, Case, Judgment, Passage, StageEvent

    return (rd.manifest(), list(rd.iter(Attempt)), list(rd.iter(StageEvent)),
            list(rd.iter(Judgment)), {p.passage_id: p for p in rd.iter(Passage)},
            {c.case_id: c for c in rd.iter(Case)})


def test_an_empty_successful_display_scores_zero_not_excluded(synthetic):
    from theoeval.artifacts import latest_attempts
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import score_attempts

    _, attempts, events, judgments, passages, _ = _records(synthetic)
    profile = PROFILES["position-v1"]
    before = {s.attempt.attempt_id: s for s in score_attempts(attempts, events, judgments, profile, passages)}
    target = next(a for a in latest_attempts(attempts)
                  if before[a.attempt_id].components is not None and before[a.attempt_id].components.R)
    emptied = [e for e in events if not (e.attempt_id == target.attempt_id and e.stage == "display")]
    after = {s.attempt.attempt_id: s for s in score_attempts(attempts, emptied, judgments, profile, passages)}
    s = after[target.attempt_id]
    assert s.excluded is None and s.components is not None
    assert (s.components.R, s.components.C, s.components.H) == (0, 0, 0) and s.q(profile) == 0


def test_a_partly_judged_pool_is_flagged_and_not_ranked(synthetic):
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import POOL_JUDGED, score_run

    manifest, attempts, events, judgments, passages, cases = _records(synthetic)
    profile = PROFILES["position-v1"]
    full = {s.score_id: s for s in score_run(manifest, attempts, events, judgments, profile, passages, cases)}
    assert all(s.components.get(POOL_JUDGED) == 1 for s in full.values() if s.components)
    # Drop the judgments of one unshown pool passage of the first case: that case's pool is
    # now partly judged, and so is every arm's aggregate over the paired cases.
    case = sorted(cases)[0]
    shown = {e.passage_id for e in events if e.stage == "display"}
    pid = next(e.passage_id for e in events
               if e.eligible and e.passage_id not in shown and e.decision != "attached"
               and any(a.attempt_id == e.attempt_id and a.case_id == case for a in attempts))
    kept = [j for j in judgments if not (j.case_id == case and j.passage_id == pid)]
    partial = score_run(manifest, attempts, events, kept, profile, passages, cases)
    per_case = [s for s in partial if s.case_id == case and s.components]
    assert per_case and all(s.components[POOL_JUDGED] < 1 for s in per_case)
    aggs = [s for s in partial if s.case_id is None and s.components]
    assert aggs and all(s.components[POOL_JUDGED] < 1 for s in aggs)


def test_the_overview_does_not_rank_an_arm_with_a_partly_judged_pool():
    rows = [{"arm_id": a, "Q": {"value": q}, "latency_median": {"value": 100}, "cost_per_attempt": {"value": 0.01},
             "pool_judged": j} for a, q, j in (("a", 60.0, 1.0), ("b", 70.0, 0.9))]
    frontier, dominated = Views._pareto(rows)
    assert frontier == {"a"} and not dominated


def test_quality_marks_a_partly_judged_verdict_provisional(home, synthetic):
    from theoeval.artifacts import RunDir
    from theoeval.records import Judgment

    # A copy of the synthetic run with one unshown pool passage's judgments removed.
    rd = run_synthetic(home=home, run_id="views-partial", n_cases=10, seed=0)
    judgments = list(rd.iter(Judgment))
    from theoeval.records import StageEvent

    events = list(rd.iter(StageEvent))
    shown = {e.passage_id for e in events if e.stage == "display"}
    target = next(j for j in judgments if j.task == "passage" and j.passage_id and j.passage_id not in shown)
    path = rd.path / "judgments.jsonl"
    lines = [ln for ln in path.read_text("utf-8").splitlines()
             if not (f'"{target.passage_id}"' in ln and f'"{target.case_id}"' in ln and '"passage"' in ln)]
    path.write_text("\n".join(lines) + "\n", "utf-8")
    from theoeval.export import export_run

    export_run(RunDir.open("views-partial", home))
    v = Views(RunReader(rd.path), baseline="a111")
    q = v.quality()
    other = next(a for a in q["arms_data"] if a["arm_id"] != "a111")
    assert other["vs_baseline"]["verdict"].startswith("provisional (")
    assert any(x.startswith("grading incomplete") for x in other["Q"]["exclusions"])
    assert not any(a["frontier"] for a in v.overview()["arms_data"])


def test_the_trace_view_weighs_each_question_once_on_the_real_runners_trace(home):
    from theoeval.fastlane import run_fastlane
    from theoeval.readapi import RunReader

    rd = run_fastlane(home=home, run_id="views-fastlane")
    v = Views(RunReader(rd.path))
    t = v.trace("control")
    seat = next(s for s in t["stages"] if s["stage"] == "seat_trim")
    assert seat["instances"] > seat["attempts"] == t["attempts"]  # one instance per collection
    assert len(seat["per_collection"]) > 1
    assert seat["figures"]["n_in"]["denominator"] <= seat["attempts"]
    assert all(not s["per_collection"] for s in t["stages"] if s["stage"] in ("dedup", "listwise", "display"))


# --- Gap audit (G18, G19): latency milestones; explanations and repricing in Cost ----------


def test_cost_keeps_explanations_apart_and_names_repricing_missing(client):
    c = client.get("/api/runs/views-synthetic/views/cost").json()
    assert "explanations" in c and c["missing"] == ["costs at today's prices"]
    by_stage = c["by_stage"]
    explain = by_stage.get("explain", {}).get("estimate", 0.0)
    judge = by_stage.get("judge", {}).get("estimate", 0.0)
    arms_total = sum(a["estimate"]["value"] for a in c["arms_data"])
    attempts_total = sum(r["estimate"] for r in c["per_attempt"])
    assert arms_total == pytest.approx(attempts_total - explain - judge, abs=1e-9)
    assert c["explanations"]["estimate"]["value"] == pytest.approx(explain)


def test_latency_reports_first_result_and_first_strong_card(client):
    lat = client.get("/api/runs/views-synthetic/views/latency").json()
    assert lat["missing"] == ["the time the browser takes to draw the page"]
    for arm in lat["per_arm"].values():
        first, strong = arm["first_backend_result"]["value"], arm["first_strong_displayed"]["value"]
        if strong is not None:
            assert arm["min"] - 1e-6 <= strong <= arm["max"] + 1e-6
        if first is not None and strong is not None:
            assert first <= strong + 1e-6



# --- Gap audit (G6): raw against displayed-context grades ---------------------------------


def test_reliability_lists_where_the_displayed_context_changes_a_grade(tmp_path):
    from theoeval.artifacts import RunDir
    from theoeval.export import export_run
    from theoeval.records import Judgment

    run_sample("prayer", home=tmp_path, run_id="ctx")
    rd = RunDir.open("ctx", tmp_path)
    raw = [j for j in rd.iter(Judgment) if j.task == "passage" and j.status == "valid"][:2]
    for i, j in enumerate(raw):
        rd.append(j.model_copy(update={"judgment_id": f"ctx-displayed-{i}", "context_variant": "displayed",
                                       "subject_hash": f"ctx-a-{i}",
                                       "grade": j.grade if i == 0 else (j.grade + 1) % 5}))
    # The first passage is also shown with a second context, under which it reads differently.
    rd.append(raw[0].model_copy(update={"judgment_id": "ctx-displayed-b", "context_variant": "displayed",
                                        "subject_hash": "ctx-b-0", "grade": (raw[0].grade + 2) % 5}))
    export_run(rd)
    judge = TestClient(make_app(tmp_path)).get("/api/runs/ctx/views/reliability").json()["judge"]
    ctx = judge["context"]
    assert ctx["judged_both"] == 3
    # The first passage's two contexts are two requests, not one passage graded twice: the
    # judge-consistency check has nothing to compare.
    assert judge["calibration"] is None
    by_subject = {d["subject_hash"]: d for d in ctx["disagreements"]}
    assert set(by_subject) == {"ctx-a-1", "ctx-b-0"}  # context A of the first passage agrees with raw
    assert by_subject["ctx-a-1"]["raw"] == raw[1].grade
    assert by_subject["ctx-b-0"]["displayed"] == (raw[0].grade + 2) % 5
    assert (ctx["higher"], ctx["lower"]) == (
        sum(d["displayed"] > d["raw"] for d in ctx["disagreements"]),
        sum(d["displayed"] < d["raw"] for d in ctx["disagreements"]))


def test_the_synthetic_run_grades_some_cards_as_shown_and_the_scores_ignore_those_grades(client, synthetic):
    """J7: the synthetic run has cards graded with an attached context, some differently, so the
    Reliability tab has disagreements to show; scores still read the grade alone."""
    ctx = client.get("/api/runs/views-synthetic/views/reliability").json()["judge"]["context"]
    assert ctx["judged_both"] > 0 and ctx["disagreements"]
    assert ctx["higher"] + ctx["lower"] == len(ctx["disagreements"])
    assert len(ctx["disagreements"]) < ctx["judged_both"]  # some agree
    for d in ctx["disagreements"]:
        assert abs(d["displayed"] - d["raw"]) == 1
    r = RunReader(synthetic.path)
    try:
        raw = {(j.case_id, j.passage_id): j.grade for j in r.judgments
               if j.task == "passage" and j.context_variant == "raw"}
        assert all(r.grades[k][0] == g for k, g in raw.items() if k in r.grades)
    finally:
        r.close()


def test_reliability_says_when_no_passage_was_graded_both_ways(client):
    ctx = client.get("/api/runs/views-prayer/views/reliability").json()["judge"]["context"]
    assert ctx["judged_both"] == 0 and ctx["disagreements"] == [] and "No passage" in ctx["note"]


# --- Gap audit (G9): redundancy, stage cost and delay, the matched bypass ----------------


def test_trace_reports_stage_costs_and_the_matched_bypass(client):
    t = client.get("/api/runs/views-synthetic/views/trace", params={"arm": "a111"}).json()
    costs = t["stage_costs"]
    assert costs and all(v["critical_path_ms"]["value"] >= 0 for v in costs.values())
    assert any(v["cost_per_attempt"]["value"] is not None for v in costs.values())
    bypass = t["bypass"]
    assert {b["bypass_arm"] for b in bypass.values()} == {"a011", "a101", "a110"}
    for b in bypass.values():
        assert b["q_delta"]["denominator"] > 0
        assert b["cost_delta_per_attempt"]["value"] is not None
        # Q counts paired questions; cost counts both arms' attempts on those questions.
        assert b["cost_delta_per_attempt"]["denominator"] == 2 * b["q_delta"]["denominator"]


def test_a_fixture_without_prices_reports_cost_unknown_not_zero(client):
    t = client.get("/api/runs/views-prayer/views/trace", params={"arm": "a111"}).json()
    assert all(v["cost_per_attempt"]["value"] is None for v in t["stage_costs"].values())
    assert t["bypass"]["listwise"]["bypass_arm"] == "a110"
    assert t["bypass"]["hyde"] == {"bypass_arm": None, "reason": "no arm differs from this one only in this stage"}


def test_redundancy_counts_repeated_text_and_the_set_judges_repetition_labels():
    from theoeval.transitions import transitions

    events = [
        StageEvent(attempt_id="x", stage="display", stage_id="d", stage_seq=1,
                   passage_id=p, decision="kept", input_rank=i, output_rank=i, eligible=True)
        for i, p in enumerate(["p1", "p2", "p3", "p4"], 1)
    ]
    grades = {"p1": 4, "p2": 4, "p3": 3, "p4": 2}
    same_text = {"p1": "h1", "p2": "h1", "p3": "h3", "p4": "h4"}
    out = transitions("x", events, grades, {"p4": "repetition"}, same_text)
    assert out[-1].redundant_out == 2
    assert transitions("x", events, grades)[-1].redundant_out is None


def test_stored_scores_carry_the_interval_the_quality_view_shows(client, synthetic):
    """G5: with a baseline, each other arm's aggregate Score stores its paired interval, the
    same 95% bootstrap the Quality view draws (same questions, families, draws and seed)."""
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import score_run

    manifest, attempts, events, judgments, passages, cases = _records(synthetic)
    q = client.get("/api/runs/views-synthetic/views/quality").json()
    baseline = q["baseline"]
    profile = PROFILES[q["profile"]["name"]]
    scores = score_run(manifest, attempts, events, judgments, profile, passages, cases, baseline=baseline)
    aggs = {s.arm_id: s for s in scores if s.case_id is None}
    assert aggs[baseline].interval is None and aggs[baseline].baseline_arm_id is None
    for entry in q["arms_data"]:
        if entry["arm_id"] == baseline:
            continue
        stored = aggs[entry["arm_id"]]
        assert stored.baseline_arm_id == baseline
        assert stored.interval is not None
        assert list(stored.interval) == pytest.approx(entry["vs_baseline"]["interval"])
    assert all(s.interval is None for s in scores if s.case_id is not None)  # per question: no interval
    without = score_run(manifest, attempts, events, judgments, profile, passages, cases)
    assert all(s.interval is None and s.baseline_arm_id is None for s in without)
    with pytest.raises(ValueError, match="not in the run"):
        score_run(manifest, attempts, events, judgments, profile, passages, cases, baseline="nope")
