"""Budget derivation: pool sizes must adapt to strategy without ever returning 0."""
from __future__ import annotations

import pytest

from app.config import settings
from app.rag.steps import budget


# --- cohere_pool ---

@pytest.mark.parametrize("candidates, sent", [(0, 0), (1, 1), (87, 87), (100, 100), (5000, 100)])
def test_cohere_reads_every_candidate_up_to_the_cap(candidates, sent):
    assert budget.cohere_pool(candidates) == sent


# --- retrieval_k ---

def test_retrieval_k_shrinks_as_paths_are_added():
    two = budget.retrieval_k(100, n_paths=2)
    five = budget.retrieval_k(100, n_paths=5)
    assert two > five


def test_retrieval_k_respects_clamps():
    assert budget.retrieval_k(1, n_paths=50) == settings.retrieval_k_min
    assert budget.retrieval_k(100_000, n_paths=1) == settings.retrieval_k_max
    assert budget.retrieval_k(100, n_paths=0) == settings.retrieval_k_min


# --- cohere_keep ---

def test_cohere_keep_adds_slack_only_when_an_llm_follows():
    assert budget.cohere_keep(4, with_llm=False) == 4
    assert budget.cohere_keep(4, with_llm=True) == 4 + settings.cohere_keep_extra


# --- terminal seats (issue #235) ---

@pytest.mark.parametrize("collections,expected", [
    (1, 25),   # 80 // 1 = 80, held to the maximum
    (2, 25),   # 40, held to the maximum
    (6, 13),   # 80 // 6
    (8, 10),   # 80 // 8
    (10, 10),  # 8, raised to the minimum
])
def test_seats_split_a_total_budget_between_a_minimum_and_maximum(collections, expected):
    seats = budget.TerminalSeats(minimum=10, total=80, maximum=25)
    assert seats.per_collection(collections) == expected


def test_seats_without_a_total_are_fixed_at_the_minimum():
    seats = budget.TerminalSeats(minimum=10)
    assert [seats.per_collection(n) for n in (1, 6, 10)] == [10, 10, 10]


@pytest.mark.parametrize("kwargs", [
    {"minimum": 0},
    {"minimum": 10, "total": -1},
    {"minimum": 10, "maximum": 9},
])
def test_invalid_seat_rules_are_rejected(kwargs):
    with pytest.raises(ValueError):
        budget.TerminalSeats(**kwargs)


# --- llm_pool ---

def test_llm_pool_passes_through_when_under_cap():
    counts = {"bible": 5, "summa": 4}
    assert budget.llm_pool(counts) == counts


def test_llm_pool_trims_to_global_cap():
    counts = {f"c{i}": 8 for i in range(10)}  # 80 total
    allocation = budget.llm_pool(counts)
    assert sum(allocation.values()) == settings.llm_pool_global_cap


def test_llm_pool_guarantees_a_floor_per_contributing_collection():
    """A strong collection must not crowd a weaker one out of the pool entirely."""
    counts = {"bible": 60, "church-law": 2}
    allocation = budget.llm_pool(counts)
    assert allocation["church-law"] >= min(settings.llm_pool_floor_per_col, 2)
    assert sum(allocation.values()) <= settings.llm_pool_global_cap


def test_llm_pool_handles_empty_input():
    assert budget.llm_pool({}) == {}


# --- regression: bugs found by randomized stress testing ---

def test_llm_pool_excludes_zero_count_collections_in_the_passthrough_branch():
    """Callers index their own candidate lists by these keys, so a collection that
    contributed nothing must never appear. The trimming branch filtered these out but
    the under-cap passthrough branch did not."""
    assert budget.llm_pool({"bible": 5, "empty": 0}) == {"bible": 5}


def test_llm_pool_honours_the_cap_when_the_floor_alone_would_exceed_it():
    """With more contributing collections than cap/floor, the per-collection floor
    summed past the global cap and the function returned an over-cap allocation —
    defeating the cap that exists because listwise ranking degrades on long lists."""
    counts = {f"c{i}": 1 for i in range(100)}
    allocation = budget.llm_pool(counts)
    assert sum(allocation.values()) == settings.llm_pool_global_cap
    assert all(v >= 1 for v in allocation.values())


def test_llm_pool_seats_largest_contributors_when_over_subscribed():
    counts = {"tiny": 1, "big": 50, "mid": 10}
    assert set(budget.llm_pool(counts, cap=2)) == {"big", "mid"}


def test_llm_pool_never_exceeds_cap_or_over_allocates_across_random_shapes():
    """Property test: the two bugs above were only visible under randomized input."""
    import random

    random.seed(11)
    for _ in range(2000):
        counts = {
            f"c{i}": random.randint(0, 60)
            for i in range(random.randint(1, 120))
        }
        allocation = budget.llm_pool(counts)
        assert sum(allocation.values()) <= settings.llm_pool_global_cap
        for col, n in allocation.items():
            assert 0 < n <= counts[col]
