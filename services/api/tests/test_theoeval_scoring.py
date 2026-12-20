"""The plan's scoring acceptance fixtures (#686, "Scoring acceptance fixtures").

Synthetic, disjoint passage identities per side; the ideal pool is the union of both
sides. Digits are grades in display order. The expected first-three-component points are
the plan's own figures, to two decimals.
"""

from __future__ import annotations

import pytest

from theoeval.scoring import ORIGINAL, POSITION, IncompleteJudgments, score_open


def _cards(side: str, digits: str):
    return [(f"{side}{i}", int(d)) for i, d in enumerate(digits)]


def _pair(left: str, right: str, profile=ORIGINAL, cl=None, hl=None, cr=None, hr=None):
    pool = [int(d) for d in left + right]
    lc = score_open(_cards("L", left), pool, profile, cl, hl)
    rc = score_open(_cards("R", right), pool, profile, cr, hr)
    return lc, rc


@pytest.mark.parametrize("name, left, right, expected", [
    ("A", "44", "333333", (47.86, 51.88)),
    ("B", "444433332200000", "444333", (57.03, 57.26)),
    ("B reordered", "440004433332200", "444333", (52.70, 57.26)),
    ("C", "44444", "444", (60.21, 49.36)),
    ("D", "4444333", "44433333", (61.77, 61.45)),
])
def test_the_first_three_components_match_the_plan(name, left, right, expected):
    lc, rc = _pair(left, right)
    assert (round(lc.base(ORIGINAL), 2), round(rc.base(ORIGINAL), 2)) == expected, name


def test_position_sensitive_signal_lets_trailing_noise_cost_less_than_interrupting_noise():
    trailing, _ = _pair("444433332200000", "444333", POSITION)
    interrupted, _ = _pair("440004433332200", "444333", POSITION)
    assert round(trailing.base(POSITION), 2) == 59.53
    assert round(interrupted.base(POSITION), 2) == 53.57


def test_set_grades_decide_case_c_for_the_three_distinct_arguments():
    # Mock set grades test arithmetic only: C 1 vs 4, H 3 vs 4.
    lc, rc = _pair("44444", "444", cl=1, hl=3, cr=4, hr=4)
    assert rc.q(ORIGINAL) > lc.q(ORIGINAL)
    # The plan: the set component must supply over 10.85 points to overcome the base lead.
    assert round(lc.base(ORIGINAL) - rc.base(ORIGINAL), 2) == 10.85


def test_case_d_goes_right_on_complementarity_at_equal_holistic_grades():
    lc, rc = _pair("4444333", "44433333", cl=3, hl=3, cr=4, hr=3)
    assert rc.q(ORIGINAL) > lc.q(ORIGINAL)


def test_an_exact_duplicate_card_earns_nothing_more():
    pool = [4, 3]
    once = score_open([("a", 4), ("b", 3)], pool, ORIGINAL)
    twice = score_open([("a", 4), ("a", 4), ("b", 3)], pool, ORIGINAL)
    assert twice.Y == once.Y and twice.R < once.R


def test_a_missing_grade_is_not_scored_as_zero():
    with pytest.raises(IncompleteJudgments):
        score_open([("a", 4), ("b", None)], [4], ORIGINAL)


def test_a_pool_with_nothing_relevant_leaves_ranked_quality_undefined():
    c = score_open([("a", 0)], [0, 0], ORIGINAL, 2, 2)
    assert c.R is None and c.q(ORIGINAL) is None


def test_an_empty_display_with_relevant_evidence_available_scores_zero():
    c = score_open([], [4, 3], ORIGINAL, 0, 0)
    assert (c.R, c.Y, c.P, c.q(ORIGINAL)) == (0.0, 0.0, 0.0, 0.0)


# --- Gap audit (G1): scoring against a frozen pool version ---------------------------------


def _pooled_sample(home, run_id, pool_name, drop_displayed=False):
    from datetime import datetime, timezone

    from theoeval.judge.pools import PoolStore, build_pool, candidates_from_run
    from theoeval.records import Attempt, Passage, StageEvent
    from theoeval.sample import run_sample

    rd = run_sample("prayer", home=home, run_id=run_id)
    atts, evs = list(rd.iter(Attempt)), list(rd.iter(StageEvent))
    ps = {p.passage_id: p for p in rd.iter(Passage)}
    shown = {e.passage_id for e in evs if e.stage == "display"}
    if drop_displayed:
        gone = sorted(shown)[0]
        evs_for_pool = [e for e in evs if e.passage_id != gone]
    else:
        evs_for_pool = evs
    cands = candidates_from_run(run_id, {a.attempt_id: a.case_id for a in atts},
                                {a.attempt_id: a.arm_id for a in atts}, evs_for_pool, ps)
    pool = build_pool(pool_name, cands, created_at=datetime(2026, 12, 20, tzinfo=timezone.utc))
    PoolStore(home).write(pool)
    return rd


def test_a_run_rescored_against_its_own_frozen_pool_keeps_its_scores_and_names_the_version(tmp_path):
    from theoeval.artifacts import read_jsonl
    from theoeval.cli_ops import score_against_pool
    from theoeval.records import Score

    rd = _pooled_sample(tmp_path, "pooled", "prayer-frozen")
    path = rd.path / "derived" / "scores-position-v1.jsonl"
    before = {s.score_id: s for s in read_jsonl(path, Score).records}
    assert all(s.pool_version.startswith("unfrozen:") for s in before.values())
    label, counts = score_against_pool("pooled", tmp_path, pool="prayer-frozen", version=1, rubric="synthetic-0")
    after = {s.score_id: s for s in read_jsonl(path, Score).records}
    assert label == "prayer-frozen/v1" and counts["position-v1"] == len(before)
    assert {k: s.value for k, s in after.items()} == {k: s.value for k, s in before.items()}
    assert {s.pool_version for s in after.values()} == {"prayer-frozen/v1"}


def test_a_displayed_passage_outside_the_frozen_version_excludes_the_attempt(tmp_path):
    from theoeval.judge.pools import PoolGrades, PoolStore
    from theoeval.records import Attempt, Judgment, Passage, StageEvent
    from theoeval.scoring import PROFILES
    from theoeval.scoring_run import FrozenPool, score_attempts

    rd = _pooled_sample(tmp_path, "stale", "prayer-stale", drop_displayed=True)
    pool = PoolStore(tmp_path).read("prayer-stale", 1)
    judgments = list(rd.iter(Judgment))
    frozen = FrozenPool(pool, PoolGrades(pool, judgments, rubric_version="synthetic-0"))
    scored = score_attempts(list(rd.iter(Attempt)), list(rd.iter(StageEvent)), judgments, PROFILES["position-v1"],
                            {p.passage_id: p for p in rd.iter(Passage)}, frozen=frozen)
    stale = [s for s in scored if s.excluded and "not in pool prayer-stale/v1" in s.excluded]
    assert stale and all(s.components is None for s in stale)


def test_score_without_a_named_or_used_pool_says_so(tmp_path):
    from theoeval.cli_ops import score_against_pool
    from theoeval.sample import run_sample

    run_sample("prayer", home=tmp_path, run_id="nopool")
    with pytest.raises(SystemExit, match="name one with --pool"):
        score_against_pool("nopool", tmp_path)
