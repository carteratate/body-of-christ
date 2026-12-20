"""Step 2D (#692): per-transition diagnostics, reconciled by hand on the prayer fixture.

Fixture grades: P1 4, P3 4, P7 4, P2 3, P4 3, P5 3, P6 3, P8 2, P9 2, P11 1, P12 1, P10 0.
Gain is 2^g - 1: 4 -> 15, 3 -> 7, 2 -> 3, 1 -> 1, 0 -> 0.
"""

from __future__ import annotations

import pytest

from theoeval.fixture import load_fixture
from theoeval.records import StageEvent
from theoeval.transitions import macro_average, path_discovery, transitions


@pytest.fixture(scope="module")
def fx():
    return load_fixture("prayer")


def _ids(fx):
    return fx.spec["aliases"], {v: k for k, v in fx.spec["aliases"].items()}


def _grades(fx):
    return {p: fx.passage_grade(p) for p in fx.passages}


def _by_stage(fx, arm):
    return {t.stage: t for t in transitions(fx.attempt_for(arm).attempt_id, fx.stage_events, _grades(fx))}


def test_the_collection_trim_kept_a_zero_over_augustines_grade_four_and_says_so(fx):
    alias, back = _ids(fx)
    t = _by_stage(fx, "a111")["collection_trim"]
    # In: all 12 (gain 81). Out: all but P7 (4) and P12 (1): 81 - 15 - 1 = 65.
    assert (t.n_in, t.n_out, t.k) == (12, 10, 10)
    assert t.retained_gain == 65
    # Legal best keeps each collection's own count. Church fathers had P3 4, P7 4, P8 2, P12 1,
    # P10 0 and kept three: best 15 + 15 + 3 = 33, kept P3, P8, P10 = 18. Other collections kept all.
    assert t.legal_best_gain == 80 and t.efficiency == pytest.approx(65 / 80)
    assert t.unconstrained_best_gain == 80 and t.cap_cost == 0  # the per-collection cap cost nothing here
    assert t.topk_incoming_gain == 65  # the trim is keep-incoming-top-k by fused rank
    assert t.strong_in == 7 and t.strong_out == 6 and t.strong_survival == pytest.approx(6 / 7)
    assert t.grade4_in == 3 and t.grade4_survival == pytest.approx(2 / 3)
    assert t.low_removed == pytest.approx(1 / 3)  # P12 cut; P10 and P11 kept
    [loss] = t.lost_strong
    assert back[loss.lost] == "P7" and loss.lost_grade == 4
    assert back[loss.kept] == "P10" and loss.kept_grade == 0 and loss.group == "church-fathers"


def test_listwise_chose_as_well_as_the_best_six_and_better_than_keeping_cohere_order(fx):
    t = _by_stage(fx, "a111")["listwise"]
    # In: P1 P2 P3 P4 P5 P6 P8 P9 (8). Kept P1 P3 P4 P2 P5 P6: 15+15+7+7+7+7 = 58.
    assert (t.n_in, t.k, t.retained_gain, t.legal_best_gain) == (8, 6, 58, 58)
    assert t.efficiency == 1 and t.topk_incoming_gain < 58


def test_a_stage_with_nothing_to_choose_has_undefined_ratios_not_zero():
    e = [StageEvent(attempt_id="a", stage="quota_cap", stage_seq=1, stage_id="s", passage_id="x", decision="dropped",
                    reason="r", collection="c")]
    [t] = transitions("a", e, {"x": 0})
    assert t.efficiency is None and t.strong_survival is None and t.grade4_survival is None
    assert t.low_removed == 1


def test_an_unjudged_passage_marks_the_figure_approximate_and_counts_as_unjudged(fx):
    grades = {p: g for p, g in _grades(fx).items() if g != 0}  # P10 unjudged
    t = {x.stage: x for x in transitions(fx.attempt_for("a111").attempt_id, fx.stage_events, grades)}["fuse"]
    assert t.approximate and t.unjudged_in == 1 and t.in_grades["unjudged"] == 1


def test_path_discovery_finds_what_only_hyde_returned(fx):
    alias, back = _ids(fx)
    d = path_discovery(fx.attempt_for("a111").attempt_id, fx.stage_events, _grades(fx))
    assert d.paths == {"fts": 6, "hyde": 8, "query": 7}
    assert sorted(back[p] for p in d.unique_strong["hyde"]) == ["P2", "P5"]
    assert d.unique_strong["fts"] == [] and d.missing_known_strong == []
    assert d.overlap["fts"]["query"] == 3  # P6, P10, P11


def test_macro_average_counts_where_a_figure_is_defined(fx):
    a = _by_stage(fx, "a111")["collection_trim"]
    b = _by_stage(fx, "a110")["collection_trim"]
    m = macro_average([a, b])
    assert m["efficiency"] == {"mean": pytest.approx(65 / 80), "n": 2, "of": 2}


# --- Gap audit (G7, G8) -------------------------------------------------------------------


def _ev(attempt, stage, seq, sid, pid, decision, col, rank=None):
    from theoeval.records import StageEvent

    return StageEvent(attempt_id=attempt, stage=stage, stage_seq=seq, stage_id=sid, passage_id=pid, decision=decision,
                      reason=None if decision == "kept" else "r", collection=col, input_rank=rank,
                      output_rank=rank if decision == "kept" else None,
                      merged_into="x" if decision == "merged" else None)


def test_a_question_with_many_collections_weighs_one_question():
    from theoeval.transitions import macro_average

    # Question q1 runs seat_trim in three collections and keeps its strong passage in each
    # (efficiency 1); question q2 runs it in one collection and keeps the weak one (0).
    events = []
    for col in ("bible", "papal", "summa"):
        events += [_ev("q1", "seat_trim", 1, f"s-{col}", f"{col}-good", "kept", col, 1),
                   _ev("q1", "seat_trim", 1, f"s-{col}", f"{col}-bad", "dropped", col, 2)]
    events += [_ev("q2", "seat_trim", 1, "s", "good", "dropped", "bible", 1), _ev("q2", "seat_trim", 1, "s", "bad", "kept",
                                                                               "bible", 2)]
    grades = {"bible-good": 4, "papal-good": 4, "summa-good": 4, "good": 4,
              "bible-bad": 0, "papal-bad": 0, "summa-bad": 0, "bad": 0}
    ts = transitions("q1", events, grades) + transitions("q2", events, grades)
    assert len(ts) == 4
    assert {t.collection for t in ts if t.attempt_id == "q1"} == {"bible", "papal", "summa"}
    assert [t.collection for t in ts if t.attempt_id == "q2"] == [None]  # one instance: not per collection
    m = macro_average(ts)
    assert m["efficiency"] == {"mean": pytest.approx(0.5), "n": 2, "of": 2}  # not (1+1+1+0)/4
    assert m["n_in"]["mean"] == pytest.approx((6 + 2) / 2)  # q1's three collections sum to 6


def test_dedup_and_source_cap_are_labelled_approximate():
    events = [_ev("a", stage, 1, "s", p, d, "bible", r) for stage in ("dedup",)
              for p, d, r in (("x", "kept", 1), ("y", "merged", 2))]
    [t] = transitions("a", events, {"x": 3, "y": 4})
    assert any("near-duplicates" in n for n in t.approximations)
    [t] = transitions("a", [e.model_copy(update={"stage": "source_cap"}) for e in events], {"x": 3, "y": 4})
    assert any("limit per source" in n for n in t.approximations)
    [t] = transitions("a", [e.model_copy(update={"stage": "quota_cap"}) for e in events], {"x": 3, "y": 4})
    assert t.approximations == ()
