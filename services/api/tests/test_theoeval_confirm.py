"""Experiment 011, part 2 (theoeval/two_calls/confirm.py): the searches, the rule, and Carter's blind page."""

from __future__ import annotations

import asyncio
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

import pytest

from app.rag.pipelines.registry import PIPELINES
from app.rag.search_plan import FOCUSED_TERMINAL_CANDIDATE_BUDGET, resolve_search_plan
from theoeval.artifacts import RunDir
from theoeval.judge.jobs import JudgeJob
from theoeval.suites.partitions import holdout_ids
from theoeval.suites.scenarios import scenario
from theoeval.suites.suite import load_suite
from theoeval.two_calls import blind, confirm, rehearsal
from theoeval.two_calls.study import A, B


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    return tmp_path_factory.mktemp("part-2")


@pytest.fixture(scope="module")
def done(home):
    return asyncio.run(rehearsal.rehearse_part_2(home))


# --- the searches -----------------------------------------------------------------------------


def test_the_45_questions_are_the_ones_no_part_of_this_was_tuned_on():
    ids = set(load_suite("confirm-45").case_ids)
    assert len(ids) == 45 and ids | set(load_suite("development-30").case_ids) == set(load_suite("development-75").case_ids)
    assert not ids & (holdout_ids() | set(load_suite("development-30").case_ids))
    assert [len(confirm.keys(g)) for g in confirm.SETS] == [30, 15, 30]


def test_the_narrow_searches_are_the_seeds_own():
    fresh = load_suite("fresh-30").case_ids
    pairs = {c: e["collections"] for c, e in scenario(confirm.NARROW).cases.items()}
    assert pairs == confirm.narrow_pairs(fresh) and set(pairs) == set(fresh)
    ones, threes = [v[0] for v in pairs.values() if len(v) == 1], [v for v in pairs.values() if len(v) == 3]
    assert len(ones) == len(threes) == 15 and Counter(Counter(ones).values()) == {1: 3, 2: 6}
    assert set(Counter(c for t in threes for c in t).values()) == {5} and len(Counter(c for t in threes for c in t)) == 9


def test_one_collection_recorded_at_quota_10_searches_as_the_site_does_without_a_quota():
    asked, site = resolve_search_plan(["bible"], 10), resolve_search_plan(["bible"], None)
    assert asked.one_collection_in_depth and site.one_collection_in_depth  # every Bible genre
    seats = PIPELINES["hyde_cohere_luna_seats10t80_ftsminmatch"].rerank.terminal_seats
    assert seats is not None and seats.per_collection(1) == FOCUSED_TERMINAL_CANDIDATE_BUDGET


# --- the rule ---------------------------------------------------------------------------------


def test_luck_is_worked_out_exactly():
    assert confirm.sign_flip([1.0] * 5) == 2 / 32
    assert confirm.sign_flip([1.0, -1.0]) == 1.0 and confirm.sign_flip([0.0]) == 1.0
    assert confirm.sign_flip([1.0, 0.5]) == 0.5  # +-1.5 in two of four, +-0.5 in the others


def results(wide: str, narrow: str) -> dict[str, str]:
    name = {"+": B, "-": A, "0": "depends_on_order"}
    return {**{f"q{i}": name[x] for i, x in enumerate(wide)}, **{f"q{i}.narrow": name[x] for i, x in enumerate(narrow)}}


def rule(r, *, points=0.5, weak=0.0, failed=0, blind=None, skipped=False):
    return confirm.decide(r, {f"q{i}": points + i / 100 for i in range(5)}, {f"q{i}": weak for i in range(5)}, failed, blind, skipped)


def test_each_question_counts_once():
    assert confirm.by_question(results("++0", "-0")) == {"q0": 0, "q1": 0.5, "q2": 0}


GOOD = results("+" * 12, "+++-")


@pytest.mark.parametrize("change, lost", [
    ({}, []), ({"r": results("+" * 8 + "-" * 4, "")}, ["main"]), ({"points": -1.0}, ["points"]), ({"weak": 0.2}, ["points"]),
    ({"failed": 1}, ["fallbacks"]), ({"blind": {A: 6, B: 5}}, ["blind"]), ({"blind": {A: 5, B: 5, "same": 2}}, [])])
def test_every_condition_can_stop_the_switch(change, lost):
    got = rule(**{"r": GOOD, "blind": {B: 7, A: 5}, **change})
    assert [k for k, ok in got["checks"].items() if not ok] == lost
    assert got["verdict"] == ("keep" if lost else "switch")


def test_losing_only_the_narrow_searches_is_carters_decision_and_nothing_is_final_before_his_reading():
    r = results("+" * 20, "+---")
    assert rule(r, blind={B: 7, A: 5})["verdict"].startswith("Carter's decision")
    assert rule(GOOD)["verdict"] == "waiting for Carter's reading"


def test_a_skipped_reading_leaves_the_other_four_conditions_to_decide():
    got = rule(GOOD, skipped=True)
    assert got["verdict"] == "switch" and got["checks"]["blind"] is None
    assert rule(GOOD, skipped=True, points=-1.0)["verdict"] == "keep"


def test_terra_choosing_nothing_is_not_counted_as_a_failure():
    assert [confirm.why_fell_back(w) for w in (confirm.NOTHING, confirm.SKIPPED, "a passage is listed twice")] == ["nothing", "skipped", "failed"]


def test_the_slow_case_leaves_five_of_a_hundred_slower():
    assert confirm.slow(range(1, 101)) == 95 and confirm.slow([3, 1]) == 3


# --- a rehearsal ------------------------------------------------------------------------------


def test_terra_in_one_call_reads_the_wide_searches_only(done):
    for k, x in done["searches"].items():
        assert set(x["shown"]) == ({A, B} if k.endswith(".narrow") else {A, B, confirm.D})
        assert (x["graded"] is not None) == (x["group"] == confirm.FRESH)
        assert "not_judged" not in {p["result"] for p in x["judged"].values()}
        assert len(x["collections"]) == 9 or k.endswith(".narrow")


def test_only_the_lists_are_judged(done, home):
    for g in (confirm.NEW, confirm.NARROWED):
        assert {j.task for j in RunDir.open(f"{confirm.run_of(g)}-judge", home).iter(JudgeJob)} == {"preference"}


def test_a_stopped_session_asks_nothing_twice_and_failed_tries_count_in_the_time(done, home):
    plan = confirm.Plan(home, list(done["searches"]))
    store = confirm.Store(confirm.EXPERIMENT, home)
    k = next(k for k, x in done["searches"].items() if x["fell_back"])
    got = asyncio.run(confirm.answer(plan, store, confirm.Unit(k, B)))
    assert len(got.tries) >= 3 and got.seconds == pytest.approx(sum(t.seconds for t in got.tries))
    assert all(confirm.ended(plan, asyncio.run(confirm.steps(plan, store, u))) for u in (confirm.Unit(k, s) for s in confirm.setups(plan, k)))


def test_steadiness_compares_three_answers(done):
    assert set(done["steadiness"]) == {A, B} and all(0 <= v <= 1 for s in done["steadiness"].values() for v in s.values())


# --- the blind page ---------------------------------------------------------------------------


def test_the_page_says_nothing_of_the_setups_and_keeps_each_choice(done, home):
    plan = confirm.Plan(home, list(done["searches"]))
    lists = {k: x["shown"] for k, x in done["searches"].items()}
    keys = blind.chosen(lists)
    assert blind.tally(home, keys) is None
    srv = blind.server(plan, lists, 0, "127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        want: Counter[str] = Counter()
        for n, k in enumerate(keys):
            said = urllib.request.urlopen(f"{base}/{n}").read().decode()
            assert not any(w in said.lower() for w in ("terra", "luna", "live-site", "two-call", "grade", "score"))
            assert plan.frozen[k].chunk(lists[k][blind.left(k)][0]).reference in said.split('id="R"')[0]
            urllib.request.urlopen(f"{base}/{n}", urllib.parse.urlencode({"choice": "left", "note": "<b>"}).encode())
            want[blind.left(k)] += 1
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/0", b"choice=neither")
        assert "&lt;b&gt;" in urllib.request.urlopen(f"{base}/0").read().decode()
    finally:
        srv.shutdown()
    assert blind.tally(home, keys) == dict(want)
