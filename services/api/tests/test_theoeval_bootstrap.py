"""Step 2D (#692): paired bootstrap over whole questions or families."""

from __future__ import annotations

import pytest

from theoeval.bootstrap import paired_bootstrap


def test_a_consistent_gain_gets_an_interval_above_zero():
    base = {f"q{i}": 50.0 + i for i in range(20)}
    cand = {k: v + 5 for k, v in base.items()}
    r = paired_bootstrap(base, cand, iterations=2000)
    assert r.mean_diff == pytest.approx(5) and r.interval == (pytest.approx(5), pytest.approx(5))
    assert r.verdict == "candidate better" and (r.wins, r.ties, r.losses) == (20, 0, 0)


def test_noise_around_zero_is_inconclusive():
    base = {f"q{i}": 50.0 for i in range(20)}
    cand = {f"q{i}": 50.0 + (8 if i % 2 else -8) for i in range(20)}
    r = paired_bootstrap(base, cand, iterations=2000)
    assert r.interval[0] < 0 < r.interval[1] and r.verdict == "inconclusive"


def test_the_same_seed_reproduces_the_interval_exactly():
    base = {f"q{i}": float(i % 7) for i in range(15)}
    cand = {f"q{i}": float((i * 3) % 11) for i in range(15)}
    assert paired_bootstrap(base, cand, seed=7) == paired_bootstrap(base, cand, seed=7)


def test_only_paired_cases_count_and_the_rest_are_reported():
    r = paired_bootstrap({"a": 1, "b": 2, "c": None}, {"a": 3, "b": None, "d": 5}, iterations=100)
    assert r.n_cases == 1 and r.unpaired == ("b", "c", "d")
    assert r.verdict == "inconclusive" and r.interval is None  # one family cannot give an interval


def test_families_are_resampled_whole_so_paraphrases_do_not_count_twice():
    # Ten paraphrases of one question all favour the candidate; five other questions do not.
    base = {**{f"p{i}": 50.0 for i in range(10)}, **{f"q{i}": 50.0 for i in range(5)}}
    cand = {**{f"p{i}": 60.0 for i in range(10)}, **{f"q{i}": 50.0 + (3 if i % 2 else -3) for i in range(5)}}
    fam = {**{f"p{i}": "prayer" for i in range(10)}, **{f"q{i}": f"q{i}" for i in range(5)}}
    as_cases = paired_bootstrap(base, cand, iterations=4000)
    as_families = paired_bootstrap(base, cand, families=fam, iterations=4000)
    assert as_families.n_families == 6 and as_cases.n_families == 15
    width = lambda r: r.interval[1] - r.interval[0]  # noqa: E731
    assert width(as_families) > width(as_cases)
    assert as_cases.verdict == "candidate better" and as_families.verdict == "inconclusive"


def test_no_paired_case_is_no_data():
    assert paired_bootstrap({}, {}).verdict == "no data"
