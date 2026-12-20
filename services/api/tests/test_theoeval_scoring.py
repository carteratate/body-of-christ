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
