"""Experiment 008: every setup's lists at every threshold (theoeval/threshold_study)."""

from __future__ import annotations

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from theoeval.artifacts import ArtifactError
from theoeval.threshold_study.replay import GRID, Step, at
from theoeval.threshold_study.study import (
    ability, admitted, held_out, meaning, why_lost, write)

RUN = "exp007-rehearsal"
LUNA = "gpt-6-luna-none"


def step(start, *shown, why=None, held=None, guaranteed=()):
    return Step(start, tuple(shown), why or {}, held or {}, tuple(guaranteed))


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    from theoeval.model_comparison.rehearsal import rehearse
    from theoeval.model_comparison.spec import load

    home = tmp_path_factory.mktemp("home")
    spec = load("exp007-screening", questions=["legacy-007", "legacy-019", "new-003", "new-019"], repetitions=2)
    asyncio.run(rehearse(spec, home))
    return home


@pytest.fixture(scope="module")
def study(home):
    return asyncio.run(write(RUN, home))


def test_the_list_in_force_is_the_last_that_starts_at_or_below_the_threshold():
    found = [step(0.0, "a", "b"), step(0.31, "a")]
    assert at(found, 0.30).shown == ("a", "b") and at(found, 0.31).shown == ("a",) and at(found, 0.95).shown == ("a",)


def test_each_loss_has_one_cause():
    grades = {"best": 4, "cut": 4, "beaten": 4, "full": 4, "twin": 4, "weak": 1, "good": 4}
    free = step(0.0, "best", "cut", "weak", "good", why={"beaten": "quota_cap", "full": "quota_cap", "twin": "near_duplicate"},
                held={"beaten": ["weak"], "full": ["good"]})
    found = [free, step(0.4, "best", "weak", "good", why={"cut": "score_floor"})]
    assert why_lost(found, 0.4, grades, "best") is None
    assert why_lost(found, 0.4, grades, "cut") == "threshold"      # shown when nothing is cut
    assert why_lost(found, 0.4, grades, "beaten") == "ranking"     # a weaker passage has its place
    assert why_lost(found, 0.4, grades, "full") == "rules"         # its places went to its equals
    assert why_lost(found, 0.4, grades, "twin") == "duplicate"


def test_ordering_ability_ignores_how_the_scores_are_scaled():
    grades = {"a": 4, "b": 3, "c": 1, "d": 0}
    fair = {"a": 0.9, "b": 0.5, "c": 0.6, "d": 0.1}
    squeezed = {k: v / 10 for k, v in fair.items()}
    one, other = ability([(grades, fair)]), ability([(grades, squeezed)])
    assert one == other and one["strong"] == 75 and one["exceptional"] == 100
    assert ability([(grades, dict.fromkeys(grades, 0.5))])["strong"] == 50  # all level: a guess


def test_the_histogram_and_the_bands_hold_every_candidate():
    m = meaning([(4, 1.0), (4, 0.95), (2, 0.30), (0, 0.0), (1, 0.29)])
    assert sum(map(sum, m["bars"].values())) == 5 and m["bars"]["4"][-1] == 2 and m["bars"]["2"][6] == 1 and m["bars"]["1"][5] == 1
    assert [b["n"] for b in m["bands"]] == [1, 0, 1, 1, 0, 0, 0, 0, 0, 2]
    assert m["bands"][9]["exceptional"] == 100 and m["bands"][1]["grade"] is None


def test_a_lower_threshold_is_judged_by_the_cards_it_adds():
    rows = admitted({"q": ([step(0.0, "a", "b", "c"), step(0.26, "a", "b"), step(0.61, "a")], {"a": 4, "b": 3, "c": 0})})
    of = {r["from"]: r for r in rows}
    assert of[0.3]["grades"] == {"0": 1, "1": 0, "2": 0, "3": 0, "4": 0} and of[0.3]["worth_reading"] == 0
    assert of[0.65]["grades"]["3"] == 1 and of[0.65]["strong"] == 100
    assert sum(r["cards"] for r in rows) == 2


def test_a_threshold_is_read_on_questions_it_was_not_chosen_on():
    # Each question alone likes another threshold: chosen on the others, it gains nothing.
    n = len(GRID)
    peaks = {f"q{i}": 10 + 15 * i for i in range(5)}
    lucky = {c: [5.0 if k == p else 1.0 if k == 30 else 0.0 for k in range(n)] for c, p in peaks.items()}
    got = held_out(lucky, {c: c for c in lucky}, 0.30)
    assert got["perfect"] == 5 and got["left_out"]["mean"] < 0
    # One that suits them all holds up, and the stretch as good as it is named.
    steady = {c: [3.0 if 40 <= k <= 50 else 1.0 for k in range(n)] for c in lucky}
    got = held_out(steady, {c: c for c in steady}, 0.30)
    assert got["level"] == [0.40, 0.50] and got["best"] == 0.45 and got["left_out"]["mean"] == 2 and got["halves"]["better"] == 100


def test_the_study_replays_the_runs_own_lists_and_scores(home, study):
    report = json.loads((home / "runs" / RUN / "derived" / "final_selection" / "report.json").read_text("utf-8"))
    here = GRID.index(0.30)
    assert study["left_out"] and {s["key"] for s in study["setups"]} == {a["arm_id"] for a in report["arms"]}
    for s in study["setups"]:
        assert s["cutoff"] == 0.30
        for ours, theirs in (("points", "base"), ("length", "length"), ("weak", "weak"), ("ndcg3", "ndcg3")):
            assert s["curves"][ours][here] == pytest.approx(report["averages"][s["key"]][theirs]["mean"])
    assert {len(s["again"]) for s in study["setups"]} == {0, 2}  # asked twice, but for the setups with older saved answers


def test_a_run_whose_lists_the_replay_cannot_repeat_is_refused(home, monkeypatch):
    from theoeval.threshold_study import study as module

    monkeypatch.setattr(module.settings, "listwise_include_floor", 0.5)
    with pytest.raises(ArtifactError, match="does not give the run's list"):
        asyncio.run(write(RUN, home))


def test_a_new_threshold_becomes_a_run_of_its_own_whose_lists_match_the_replay(home, study):
    from theoeval.final_selection.analysis import _Evidence
    from theoeval.threshold_study.build import build

    asyncio.run(build(RUN, "exp008-rehearsal", [f"{LUNA}@0.45"], [f"{LUNA}@0.45"], home=home))
    ev = _Evidence("exp008-rehearsal", home)
    arm = next(a for a in ev.design.arms if a.arm_id == f"{LUNA}-from-45")
    assert arm.policy.floor == 0.45 and arm.ranking == LUNA
    for q in study["questions"]:
        c = q["case_id"]
        saved = json.loads((home / "runs" / RUN / "derived" / "final_selection" / "thresholds" / f"{c}.json").read_text("utf-8"))
        now = [s for s in saved["setups"][LUNA]["steps"] if s["from"] <= 0.45][-1]["shown"]
        assert ev.side[c]["natural"][arm.arm_id] == [saved["passages"][i]["passage_id"] for i in now]


def test_the_dashboard_reads_it_and_says_what_is_missing(home, study):
    from theoeval.readapi import make_app

    client = TestClient(make_app(home))
    base = f"/api/runs/{RUN}/selection"
    whole = client.get(f"{base}/thresholds").json()
    assert whole["study"]["baseline"] == study["baseline"] and whole["indicators"]["threshold_study"] is True
    one = client.get(f"{base}/thresholds/legacy-007").json()
    assert one["question"]["passages"] and set(one["guide"]["titles"]) == set(one["question"]["setups"])
    assert client.get(f"{base}/thresholds/nope").status_code == 404
    assert client.get(f"{base}/thresholds/..%2Fmodels").status_code == 404
    (home / "runs" / RUN / "derived" / "final_selection" / "thresholds.json").rename(home / "kept.json")
    r = client.get(f"{base}/thresholds")
    assert r.status_code == 404 and "threshold_study study" in r.json()["detail"]


def test_places_and_pairs_do_not_depend_on_the_scale():
    from theoeval.threshold_study.behaviour import ndcg, noise, ordered, places

    assert places({"a": 0.9, "b": 0.5, "c": 0.5, "d": 0.1}) == {"a": 100, "b": 50, "c": 50, "d": 0}
    grades = {"a": 4, "b": 2, "c": 0}
    assert ordered({"a": 0.3, "b": 0.2, "c": 0.1}, grades) == 100 and ordered({"a": 0.3, "b": 0.3, "c": 0.9}, grades) == pytest.approx(100 / 6)
    assert ndcg({"a": 0.3, "b": 0.2, "c": 0.1}, grades, 3) == 100
    # Two answers that each slip on another pair are right together: all of it was chance.
    one, two = {"a": 0.9, "b": 0.5, "c": 0.6}, {"a": 0.6, "b": 0.7, "c": 0.1}
    got = noise({"q": [one, two]}, {"q": grades})
    assert got["averaged"] == 100 and got["one"] == pytest.approx(200 / 3) and noise({"q": [one]}, {"q": grades}) is None


def test_two_rankings_are_compared_by_kind_of_passage(home):
    from theoeval.threshold_study.behaviour import compare, text

    d = asyncio.run(compare(RUN, LUNA, "gpt-5.6-luna-medium", home))
    assert sum(x["passages"] for x in d["collection"].values()) == sum(x["passages"] for x in d["place_in_prompt"].values()) > 0
    assert set(d["tops"][LUNA]["5"]) == set("01234") and sum(d["tops"][LUNA]["3"].values()) == 3 * d["questions"]
    assert "pairs in the right order" in text(d)
    with pytest.raises(ArtifactError, match="no setup"):
        asyncio.run(compare(RUN, LUNA, "nope", home))


def test_luck_in_a_tie_changes_no_score_for_the_first_places():
    from theoeval.threshold_study.behaviour import ndcg

    grades = {"a": 4, "b": 0}
    level = [ndcg(dict.fromkeys(order, 0.5), grades, 1) for order in (("a", "b"), ("b", "a"))]
    assert level == [50, 50]


def test_a_matched_cutoff_lets_as_many_through_however_the_scores_shift():
    from theoeval.threshold_study.repeated import averaged, matching

    base = [{"a": 0.9, "b": 0.5, "c": 0.3, "d": 0.1}]
    lower = [{k: round(v - 0.08, 2) for k, v in base[0].items()}]
    t = matching(base, lower)
    assert t == 0.22 and sum(s >= t for s in lower[0].values()) == 3
    assert matching(base, base) == 0.30
    assert averaged([{"a": 0.2}, {"a": 0.4}]) == {"a": pytest.approx(0.3)}


def test_repeated_answers_are_read_together_and_their_average_becomes_a_run(home):
    from theoeval.final_selection.analysis import _Evidence
    from theoeval.threshold_study import repeated

    got = asyncio.run(repeated.read(RUN, home))
    base = got["baseline"]
    assert got["cutoff"][base] == 0.30 and len(got["by_answer"][base]) == 2 and len(got["by_answer"][f"{base}, averaged"]) == 1
    assert base not in got["change"] and f"{LUNA}, averaged" in repeated.text(got)

    asyncio.run(repeated.build(RUN, "exp009-rehearsal", LUNA, 2, home))
    ev = _Evidence("exp009-rehearsal", home)
    name = f"{LUNA}-average-of-2"
    assert ev.design.by_id[name].policy == ev.design.by_id[LUNA].policy and set(ev.side) == set(_Evidence(RUN, home).side)
    with pytest.raises(ArtifactError, match="3 answers"):
        asyncio.run(repeated.build(RUN, "exp009-again", LUNA, 3, home))
