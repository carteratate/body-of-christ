"""The citation view (#728): arm names, the synthetic sample, and what the view counts."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from theoeval.artifacts import RunDir, read_jsonl
from theoeval.citation_arms import BIGGER_POOL, SAME_BUDGET, parse
from theoeval.citation_synthetic import run_citation_synthetic
from theoeval.citation_view import THRESHOLDS, CitationSummary, summary_from_info
from theoeval.readapi import DEFINITIONS, make_app
from theoeval.records import StageEvent
from theoeval.synthetic import run_synthetic


@pytest.fixture(scope="module")
def home(tmp_path_factory) -> Path:
    h = tmp_path_factory.mktemp("cites")
    run_citation_synthetic(home=h, run_id="cites", n_cases=10, seed=0)
    run_synthetic(home=h, run_id="plain", n_cases=3, seed=0)
    return h


@pytest.fixture(scope="module")
def client(home) -> TestClient:
    return TestClient(make_app(home))


@pytest.fixture(scope="module")
def view(client) -> dict:
    r = client.get("/api/runs/cites/views/citations")
    assert r.status_code == 200, r.text
    return r.json()


# --- arm names ---------------------------------------------------------------------------


def test_every_registry_arm_name_parses_with_its_budget():
    # The names eval2b's registry gives (registry.citation_arm_name), with and without the tail.
    assert parse("cite_rrf") == parse("cite_rrf_c8_A2_luna")
    a = parse("cite_alone_both")
    assert (a.mode, a.downstream, a.cap, a.level, a.model, a.budget) == ("alone", "both", 25, "A2", "luna", SAME_BUDGET)
    assert parse("cite_cohere_sub_c5_A1_haiku").budget == SAME_BUDGET
    b = parse("cite_seats_expand_c10_A0_frontier")
    assert (b.mode, b.placement, b.cap, b.level, b.model, b.budget) == (
        "listwise_seats", "expand", 10, "A0", "frontier", BIGGER_POOL)
    for bad in (None, "", "production", "fastlane_x", "cite_alone", "cite_cohere", "cite_nope", "cite_seats_c8",
                "cite_rrf_c8_A2_luna_extra"):
        assert parse(bad) is None, bad


def test_a_citation_setup_says_what_it_does_wherever_it_is_named(view):
    arms = {a["arm_id"]: a for a in view["arms"]}
    assert arms["alone_both"]["meaning"].startswith("setup 1: the luna AI model names passages with a list of our works and")
    assert "Cohere, then picked by the AI final pick" in arms["alone_both"]["meaning"]
    assert "replacing the same number" in arms["cohere_sub"]["meaning"]
    assert "added on top" in arms["cohere_exp"]["meaning"] and "(bigger pool)" in arms["cohere_exp"]["meaning"]
    assert arms["production"]["meaning"].startswith("today's production search")


# --- the view ------------------------------------------------------------------------------


def test_budgets_are_listed_apart_and_production_is_the_reference(view):
    assert view["reference_arm"] == "production" and view["empty"] is None
    assert view["budget_groups"] == {SAME_BUDGET: ["alone_none", "alone_both", "rrf", "cohere_sub", "seats_sub"],
                                     BIGGER_POOL: ["cohere_exp"]}
    assert all(a["searches"] == 10 and not a["missing_records"] for a in view["arms_data"])


def _records(home: Path):
    run = RunDir.open("cites", home).path
    summaries = read_jsonl(run / "citation_summaries.jsonl", CitationSummary).records
    events = read_jsonl(run / "stage_events.jsonl", StageEvent).records
    return summaries, events


def test_new_strong_passages_are_counted_against_productions_trace(home, client, view):
    """Recount "new" from the records: admitted, graded 3-4, not displayed by production;
    never seen when production's trace never names it."""
    summaries, events = _records(home)
    grades = {}
    for c in client.get("/api/runs/cites/overview").json()["cases"]:
        case = client.get(f"/api/runs/cites/cases/{c['case_id']}").json()
        grades.update({(c["case_id"], p["passage_id"]): p["grade"] for p in case["pool"]})
    prod = [e for e in events if e.attempt_id.endswith(":production:0")]
    seen = {(e.attempt_id.split(":")[1], e.passage_id) for e in prod}
    shown = {(e.attempt_id.split(":")[1], e.passage_id) for e in prod if e.stage == "display"}
    for arm in view["arms_data"]:
        never = unshown = 0
        for s in (s for s in summaries if s.arm_id == arm["arm_id"]):
            admitted = dict.fromkeys(p["id"] for c in s.lifecycle for p in c["passages"] if p["status"] == "admitted")
            for pid in admitted:
                key = (s.case_id, pid)
                if (grades.get(key) or 0) >= 3 and key not in shown:
                    never += key not in seen
                    unshown += key in seen
        assert (arm["new_never_seen"], arm["new_seen_not_shown"]) == (never, unshown), arm["arm_id"]
        assert arm["new_strong_per_question"]["numerator"] == never + unshown
        assert arm["new_strong_shown_per_question"]["numerator"] <= never + unshown
    assert any(a["new_never_seen"] for a in view["arms_data"]) and any(a["new_seen_not_shown"] for a in view["arms_data"])
    assert any(a["new_strong_shown_per_question"]["value"] for a in view["arms_data"])


def test_outcomes_are_kept_apart_never_one_hallucination_count(view):
    for a in view["arms_data"]:
        assert set(a["outcomes"]) <= set(view["outcome_names"])
        assert sum(a["outcomes"].values()) == a["proposed_per_question"]["numerator"]
    outcomes = {o for a in view["arms_data"] for o in a["outcomes"]}
    assert {"resolved", "not_found", "corpus_gap"} <= outcomes
    statuses = {s for a in view["arms_data"] for s in a["statuses"]}
    assert statuses <= set(view["status_names"]) and "admitted" in statuses


def test_survival_starts_where_the_citations_join(view, home):
    arms = {a["arm_id"]: a for a in view["arms_data"]}
    first = {k: a["survival"][0]["stage"] for k, a in arms.items() if a["survival"]}
    # Counted from the citations stage on, which follows fusion: nothing before it (no fusion, no
    # retrieval) counts; a passage the pool lacked comes in at "citation_inject".
    for k in ("rrf", "cohere_sub", "seats_sub"):
        assert first[k] in ("collection_trim", "citation_inject"), k
        assert any(r["stage"] == "citation_inject" for r in arms[k]["survival"]), k
    assert not any(r["stage"] == "fuse" for k in ("rrf", "cohere_sub", "seats_sub") for r in arms[k]["survival"])
    assert not any(r["stage"].startswith("retrieve:") for a in arms.values() for r in a["survival"])
    # Configuration 1 has no retrieval at all, and the AI final pick only when asked for.
    assert "listwise" not in [r["stage"] for r in arms["alone_none"]["survival"]]
    assert "listwise" in [r["stage"] for r in arms["alone_both"]["survival"]]
    for a in arms.values():
        for r in a["survival"]:
            assert r.get("kept", 0) + r.get("cut", 0) <= r["entered"]


def test_found_by_retrieval_is_unknown_for_configuration_1(view):
    arms = {a["arm_id"]: a for a in view["arms_data"]}
    assert arms["alone_none"]["found_by_retrieval_share"]["value"] is None
    assert arms["rrf"]["found_by_retrieval_share"]["value"] is not None


def test_fallback_counts_grow_with_the_threshold_and_exact_reference_is_apart(view):
    for a in view["arms_data"]:
        below = [f["questions_below"] for f in a["fallback"]]
        assert [f["threshold"] for f in a["fallback"]] == list(THRESHOLDS)
        assert below == sorted(below)
        assert all(f["exact"] == 1 and f["exact_below"] <= f["exact"] for f in a["fallback"])
    # With every question below the threshold, the fallback is production: no difference.
    alone = next(a for a in view["arms_data"] if a["arm_id"] == "alone_none")
    top = alone["fallback"][-1]
    if top["questions_below"] == top["questions"]:
        assert top["q_delta_with_fallback"]["value"] == 0


def test_breakdowns_by_collection_and_category(view):
    a = next(a for a in view["arms_data"] if a["arm_id"] == "seats_sub")
    assert sum(c.get("admitted", 0) for c in a["by_collection"].values()) == a["admitted"]
    assert set(a["by_category"]) <= set(view["categories"])


def test_time_and_cost_added(view):
    for a in view["arms_data"]:
        assert a["added_cost_per_search"]["value"] > 0 and a["added_cost_per_search"]["unit"] == "usd"
        assert a["proposer_ms"]["value"] > 0
        assert a["worked"]["value"] == 1


def test_the_other_views_still_read_a_citation_run(client):
    for name in ("overview", "quality", "trace", "latency", "cost", "reliability"):
        assert client.get(f"/api/runs/cites/views/{name}").status_code == 200, name


def test_a_citation_setup_as_comparison_never_becomes_the_reference(client):
    v = client.get("/api/runs/cites/views/citations", params={"baseline": "rrf"}).json()
    assert v["reference_arm"] == "production"
    v = client.get("/api/runs/cites/views/citations", params={"arms": "rrf,seats_sub"}).json()
    assert v["reference_arm"] is None and "no production search" in v["empty"]


def test_empty_states_say_why(client, home, tmp_path):
    v = client.get("/api/runs/plain/views/citations").json()
    assert v["arms_data"] == [] and "no citation setups" in v["empty"]
    src = RunDir.open("cites", home).path
    copy = tmp_path / "home"
    dest = copy / src.relative_to(home)
    shutil.copytree(src, dest)
    (dest / "citation_summaries.jsonl").unlink()
    v = TestClient(make_app(copy)).get("/api/runs/cites/views/citations").json()
    assert "recorded nothing about their citations" in v["empty"]
    assert all(a["missing_records"] for a in v["arms_data"])


def test_every_citation_figure_has_a_definition_and_plain_words(view):
    keys = {v["key"] for a in view["arms_data"] for v in a.values() if isinstance(v, dict) and "key" in v}
    keys |= {f["q_delta_with_fallback"]["key"] for a in view["arms_data"] for f in a["fallback"]}
    src = (Path(__file__).resolve().parents[1] / "theoeval" / "citation_view.py").read_text("utf-8")
    keys |= set(re.findall(r'"(cite_[a-z_]+)"', src))
    assert keys and keys <= set(DEFINITIONS)
    assert all(DEFINITIONS[k]["plain"] and DEFINITIONS[k]["label"] for k in keys)


def test_ungraded_passages_still_show_how_far_they_got(home, monkeypatch):
    """How far a passage got does not depend on its grade; only the strong counts do."""
    from theoeval.views import Views

    client = TestClient(make_app(home))
    graded = client.get("/api/runs/cites/views/citations").json()
    monkeypatch.setattr(Views, "grade", lambda self, case_id, pid: None)
    v = TestClient(make_app(home)).get("/api/runs/cites/views/citations").json()
    for a, b in zip(v["arms_data"], graded["arms_data"]):
        assert [(r["stage"], r["entered"]) for r in a["survival"]] == [(r["stage"], r["entered"]) for r in b["survival"]]
        assert a["new_strong_per_question"]["numerator"] == 0 and a["ungraded"] == a["admitted"]
        assert not any(r.get("strong_entered") for r in a["survival"])


def test_counts_are_per_question_and_shown_share_and_exact_reference(view):
    for a in view["arms_data"]:
        assert a["questions_with_new"] <= 10
        s = a["shown_from_citations"]
        assert s["denominator"] and 0 <= s["value"] <= 1
        assert a["exact_reference"]["searches"] == 1
        assert a["exact_reference"]["strong_shown"] <= a["exact_reference"]["strong_cited"]
    alone = next(a for a in view["arms_data"] if a["arm_id"] == "alone_none")
    assert alone["shown_from_citations"]["value"] in (None, 1)  # every card it shows is a cited one
    assert alone["cost_vs_production"]["value"] < 0  # it skips the normal search


def test_the_record_is_the_citations_stage_info_unchanged():
    info = {"mode": "listwise_seats", "downstream": None, "placement": "substitute", "cap": 8,
            "lifecycle": [{"rank": 1, "raw": "ST I q2 a3", "outcome": "resolved", "reason": None, "version": "r1",
                           "passages": [{"id": "p1", "collection": "summa", "status": "admitted",
                                         "found_by_retrieval": False}]}],
            "fallback": {"resolved_eligible": 1, "resolved_visible": 1, "admitted": 1, "exact_reference": False,
                         "below_threshold": {"1": False, "3": True, "5": True, "8": True}, "citations": 1,
                         "zero_citations": False},
            "proposal": {"model": "m", "level": "A2", "usage": {"input": 9}, "latency_ms": 5.0}}
    s = summary_from_info(info, attempt_id="a", case_id="c", arm_id="x")
    assert (s.mode, s.placement, s.cap) == ("listwise_seats", "substitute", 8)
    assert s.lifecycle == info["lifecycle"] and s.fallback == info["fallback"] and s.proposal == info["proposal"]


@pytest.mark.parametrize("name", ["cite_alone_both", "cite_rrf", "cite_cohere_sub", "cite_cohere_expand",
                                  "cite_seats_sub", "cite_seats_expand"])
async def test_eval2bs_real_citation_stage_feeds_the_record_and_the_view_reads_every_word(name):
    """The record is built from what eval2b's step really writes (an offline run of its arm),
    and every outcome and status in it is one the view can name; its name parses to the same
    configuration."""
    from app.rag.pipelines.registry import citation_arm
    from tests.test_theoeval_citation_arms import run
    from theoeval.citation_view import OUTCOMES, STATUSES, status_key
    from theoeval.trace_adapter import stage_events, stage_summaries

    config = citation_arm(name)
    _, _, st, _ = await run(config)
    (info,) = [s["info"] for s in stage_summaries(st) if s["stage"] == "citations"]
    s = summary_from_info(info, attempt_id="a-1", case_id="q", arm_id=name)
    arm = parse(config.name)
    assert (s.mode, s.downstream, s.placement, s.cap) == (arm.mode, arm.downstream, arm.placement, arm.cap)
    assert {c["outcome"] for c in s.lifecycle} <= set(OUTCOMES)
    assert {status_key(p["status"]) for c in s.lifecycle for p in c["passages"]} <= set(STATUSES)
    assert {"below_threshold", "exact_reference", "resolved_visible"} <= set(s.fallback)
    # Survival starts at the citations stage, which the events carry.
    assert any(e.stage == "citations" for e in stage_events(st, "a-1"))
