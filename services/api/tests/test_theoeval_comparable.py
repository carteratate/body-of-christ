"""Carter's review item 2: setups are compared, by the dashboard and the CLI, only when they were
scored the same way (the same graded pool version, the same scoring profile, every card graded);
one that was not gets no rank, only a reason. Offline: synthetic runs only."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from theoeval import cli_ops
from theoeval.readapi import RunStore
from theoeval.records import Score
from theoeval.synthetic import run_synthetic
from theoeval.views import Views


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    h = tmp_path_factory.mktemp("cmp-home")
    run_synthetic(home=h, run_id="cmp", n_cases=6, seed=0)
    return h


def views(home) -> Views:
    return Views(RunStore(home).reader("cmp"))


def ranks(arms):
    return {a["arm_id"]: a["rank"] for a in arms}


def test_every_setup_scored_the_same_way_is_ranked_by_overall_score(home):
    arms = views(home).overview()["arms_data"]
    ranked = sorted((a for a in arms if a["rank"] is not None), key=lambda a: a["rank"])
    assert [a["rank"] for a in ranked] == list(range(1, len(ranked) + 1))
    assert [a["Q"]["value"] for a in ranked] == sorted((a["Q"]["value"] for a in ranked), reverse=True)
    for a in arms:  # a rank, or a reason: never both, never neither
        assert (a["rank"] is None) == (a["unranked"] is not None)


def test_a_setup_scored_against_another_pool_gets_no_rank_only_a_reason(home, monkeypatch):
    v = views(home)
    odd = v.arm_ids[0]
    scores = [s.model_copy(update={"pool_version": "other/v9"}) if s.arm_id == odd and s.case_id is None else s
              for s in v.scores]
    monkeypatch.setattr(Views, "scores", property(lambda self: scores))
    arms = {a["arm_id"]: a for a in v.overview()["arms_data"]}
    assert arms[odd]["rank"] is None and "different set of graded passages" in arms[odd]["unranked"]
    others = sorted(r for a, r in ranks(arms.values()).items() if a != odd and r is not None)
    assert others == list(range(1, len(others) + 1))


def test_a_partly_graded_setup_gets_no_rank(home):
    v = views(home)
    arms = v.overview()["arms_data"]
    arms[0]["pool_judged"] = 0.9
    v._rank(arms)
    assert arms[0]["rank"] is None and "grading is incomplete (only 90%" in arms[0]["unranked"]
    assert sorted(a["rank"] for a in arms[1:] if a["rank"] is not None) == list(range(1, len(arms)))


def _score(arm, case, value, pool="p/v1", profile="original-v1"):
    return Score(score_id=f"{arm}-{case}", run_id="r", arm_id=arm, case_id=case, pool_version=pool,
                 profile=profile, eligible=1, value=value)


def test_the_cli_pairs_only_questions_scored_against_the_same_pool_and_says_when_none_are():
    base = [_score("a", "c1", 50.0), _score("a", "c2", 40.0)]
    same = cli_ops.compare(base, [_score("b", "c1", 60.0), _score("b", "c2", 30.0, pool="p/v2")])
    assert same["comparable"] and same["cases_paired"] == 1 and same["pool_version_differs"] == ["c2"]
    none = cli_ops.compare(base, [_score("b", "c1", 60.0, pool="p/v2"), _score("b", "c2", 30.0, pool="p/v2")])
    assert not none["comparable"] and "same graded passages" in none["reason"]


def test_the_cli_refuses_another_profile_or_another_scoring_version(monkeypatch):
    with pytest.raises(SystemExit, match="another profile"):
        cli_ops._same_scoring("r", "r", [_score("a", "c1", 1.0)], [_score("b", "c1", 1.0, profile="position-v1")],
                              "original-v1", None)
    version = {"r1": "scoring-v1", "r2": "scoring-v2"}
    monkeypatch.setattr("theoeval.artifacts.RunDir.open", staticmethod(
        lambda run, home=None: SimpleNamespace(manifest=lambda: SimpleNamespace(metric_version=version[run]))))
    with pytest.raises(SystemExit, match="scoring-v1 and r2 by scoring-v2"):
        cli_ops._same_scoring("r1", "r2", [], [], "original-v1", None)
    version["r2"] = "scoring-v1"
    cli_ops._same_scoring("r1", "r2", [], [], "original-v1", None)  # the same version: no complaint


def test_the_cli_and_the_dashboard_default_to_the_same_profile(home):
    parser = cli_ops.argparse.ArgumentParser()
    cli_ops.register(parser.add_subparsers(), lambda _args: None)
    args = parser.parse_args(["compare", "--runs", "cmp"])
    assert args.profile == views(home).profile.name == "original-v1"
