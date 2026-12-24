"""Step 2D (#692): the diagnostics beside Q, the exact-lookup and gap profiles, promotion
blocks, and negative controls: perturbations that must never raise a score."""

from __future__ import annotations

import itertools

import pytest

from theoeval.metrics import (
    diagnostics,
    gap_report,
    normalize_reference,
    promotion_blocks,
    reference_matches,
    score_exact,
)
from theoeval.records import Assertion, Case, Passage
from theoeval.scoring import ORIGINAL, POSITION, score_open


def _cards(digits: str, side: str = "x"):
    return [(f"{side}{i}", int(d)) for i, d in enumerate(digits)]


def _pool(*sides):
    return {pid: g for s in sides for pid, g in s}


# --- Diagnostics ----------------------------------------------------------------------


def test_diagnostics_of_a_mixed_display():
    shown = _cards("0431")
    pool = _pool(shown, [("y", 4), ("z", 2)])
    d = diagnostics(shown, pool)
    assert d.strong_precision == 0.5 and d.weak_burden == 0.5
    assert d.first_strong_rank == 2 and d.reciprocal_rank == 0.5
    assert d.hit == {1: False, 3: True, 5: True, 10: True}
    assert d.strong_in_pool == 3 and d.strong_shown == 2 and d.known_recall == pytest.approx(2 / 3)


def test_an_empty_display_has_no_precision_and_no_hit():
    d = diagnostics([], {"a": 4})
    assert d.strong_precision is None and d.weak_burden is None
    assert d.first_strong_rank is None and d.reciprocal_rank == 0 and not any(d.hit.values())
    assert d.known_recall == 0


def test_known_recall_is_undefined_without_known_strong_evidence():
    assert diagnostics(_cards("21"), {"x0": 2, "x1": 1}).known_recall is None


def test_a_repeated_card_is_burden_and_not_a_second_strong_find():
    d = diagnostics([("a", 4), ("a", 4)], {"a": 4})
    assert d.strong_precision == 0.5 and d.weak_burden == 0.5 and d.strong_shown == 1


# --- Negative controls: what must never raise a score ---------------------------------

_DISPLAYS = ["44", "333333", "444433332200000", "4444333", "43210", "2", "0000"]


@pytest.mark.parametrize("digits", _DISPLAYS)
@pytest.mark.parametrize("profile", [ORIGINAL, POSITION], ids=lambda p: p.name)
def test_appending_junk_never_raises_any_component(digits, profile):
    base = _cards(digits)
    junk = base + [("junk0", 0), ("junk1", 0)]
    pool = [g for _, g in junk]
    a = score_open(base, pool, profile, 2, 2)
    b = score_open(junk, pool, profile, 2, 2)
    assert b.Y <= a.Y + 1e-9 and b.P <= a.P + 1e-9 and (b.R or 0) <= (a.R or 0) + 1e-9


def test_known_formula_behaviour_a_trailing_tangential_card_nudges_ranked_quality_up():
    """Reported, not hidden: nDCG's gain 2^r - 1 gives grade 1 a gain of 1, so appending a
    tangential card raises R slightly (Y does not move, P falls). Its effect on Q is small and
    P outweighs it, but a judge that grades noise 1 rather than 0 favours longer lists in R."""
    base = _cards("44")
    more = base + [("t", 1)]
    pool = [4, 4, 1]
    a, b = score_open(base, pool, ORIGINAL, 2, 2), score_open(more, pool, ORIGINAL, 2, 2)
    assert b.R > a.R and b.Y == a.Y and b.P < a.P and b.q(ORIGINAL) < a.q(ORIGINAL)


@pytest.mark.parametrize("digits", _DISPLAYS)
def test_repeating_a_card_never_raises_any_component(digits):
    base = _cards(digits)
    pool = [g for _, g in base]
    a = score_open(base, pool, ORIGINAL, 2, 2)
    b = score_open(base + base[:1], pool, ORIGINAL, 2, 2)
    assert b.Y <= a.Y + 1e-9 and b.P <= a.P + 1e-9 and (b.R or 0) <= (a.R or 0) + 1e-9


@pytest.mark.parametrize("digits", ["4321", "43210", "3311", "44000"])
def test_moving_junk_earlier_lowers_ranked_quality_and_position_signal_but_not_yield(digits):
    best = _cards(digits)
    worst = sorted(best, key=lambda c: c[1])
    pool = [g for _, g in best]
    b = score_open(best, pool, POSITION, 2, 2)
    w_ = score_open(worst, pool, POSITION, 2, 2)
    assert w_.R < b.R and w_.P < b.P and w_.Y == pytest.approx(b.Y)
    o_b, o_w = score_open(best, pool, ORIGINAL, 2, 2), score_open(worst, pool, ORIGINAL, 2, 2)
    assert o_w.P == pytest.approx(o_b.P)  # the original P is order-blind, which is why position-v1 exists


def test_an_all_junk_display_loses_to_any_display_with_a_strong_card():
    pool = [0, 0, 0, 3]
    junk = score_open(_cards("000"), pool, ORIGINAL, 2, 2)
    one = score_open(_cards("3", "s"), pool, ORIGINAL, 2, 2)
    assert one.q(ORIGINAL) > junk.q(ORIGINAL)


def test_scores_ignore_which_arm_produced_a_display():
    """Label-blind: the same display under different passage names scores the same."""
    pool = [4, 3, 3, 2]
    a = score_open(_cards("432", "left"), pool, ORIGINAL, 3, 3)
    b = score_open(_cards("432", "right"), pool, ORIGINAL, 3, 3)
    assert a == b


def test_raising_one_grade_never_lowers_a_component():
    for digits in ["210", "0123", "3300"]:
        base = _cards(digits)
        for i, (pid, g) in enumerate(base):
            if g == 4:
                continue
            up = base[:i] + [(pid, g + 1)] + base[i + 1:]
            pool = [max(a[1], b[1]) for a, b in zip(base, up)]
            a, b = score_open(base, pool, ORIGINAL, 2, 2), score_open(up, pool, ORIGINAL, 2, 2)
            assert b.Y >= a.Y and b.P >= a.P and (b.R or 0) >= (a.R or 0)


def test_no_permutation_of_a_display_beats_the_ideal_order():
    cards = _cards("4320")
    pool = [g for _, g in cards]
    best = score_open(cards, pool, ORIGINAL).R
    for perm in itertools.permutations(cards):
        assert score_open(list(perm), pool, ORIGINAL).R <= best + 1e-9


# --- Exact lookup ---------------------------------------------------------------------


def _passage(pid: str, ref: str | None, author: str | None = None, **kw) -> Passage:
    base = dict(passage_id=pid, document_id=f"d-{pid}", corpus_version="t", content_sha256="0" * 64,
                collection=kw.pop("collection", "bible"), document_title="T", reference=ref, author=author,
                access="full")
    return Passage(**{**base, **kw})


def _exact_case(*assertions: tuple[str, str]) -> Case:
    return Case(case_id="exact", question="q", intent="i", split="fixture", family_id="f", profile="exact_lookup",
                assertions=tuple(Assertion(kind=k, value=v) for k, v in assertions))


@pytest.mark.parametrize("expected, actual, ok", [
    ("John 3:16", "John 3:16", True),
    ("John 3:16", "john 3 : 16", True),
    ("John 3:16", "John 3:16–21", True),
    ("John 3:1", "John 3:16", False),
    ("Summa Theologiae I, q. 2, a. 3", "Summa Theologiae I, q. 2, a. 3: Whether God exists?", True),
    ("Philippians 4:6", None, False),
])
def test_reference_matching(expected, actual, ok):
    assert reference_matches(expected, actual) is ok


def test_normalizing_a_reference_drops_case_accents_and_dash_kind():
    assert normalize_reference("Pensées, Section VII — 12") == normalize_reference("pensees, section vii - 12")


def test_exact_lookup_rewards_the_right_card_at_the_top_and_nothing_for_volume():
    case = _exact_case(("cites_reference", "Philippians 4:6"), ("attributed_to", "Paul"))
    right = _passage("p", "Philippians 4:6-7", "Paul")
    top = score_exact(case, [right])
    later = score_exact(case, [_passage("a", "Matthew 6:8"), right])
    padded = score_exact(case, [right] + [_passage(f"j{i}", "Psalm 1") for i in range(8)])
    assert top.value == 100 and top.rank == 1 and top.citation_correct
    assert later.rank == 2 and later.value < top.value
    assert padded.value == top.value  # no yield incentive
    miss = score_exact(case, [_passage("a", "Matthew 6:8")])
    assert not miss.success and miss.value == 0


def test_a_misattributed_exact_hit_loses_the_citation_component_and_blocks_promotion():
    case = _exact_case(("cites_reference", "Philippians 4:6"), ("attributed_to", "Paul"))
    wrong = _passage("p", "Philippians 4:6-7", "Timothy")
    s = score_exact(case, [wrong])
    assert s.success and s.citation_correct is False and s.value == pytest.approx(80)
    kinds = {b.kind for b in promotion_blocks(case, [wrong], {}, {})}
    assert kinds == {"attribution"}


def test_an_exact_case_needs_its_reference():
    with pytest.raises(ValueError):
        score_exact(_exact_case(), [])


# --- Gap cases ------------------------------------------------------------------------


def test_a_gap_reports_abstention_and_misleading_results_separately():
    pool = {"a": 1, "b": 0}
    quiet = gap_report(_cards("10"), pool, {})
    assert quiet.abstained and quiet.justified and quiet.misleading == ()
    loud = gap_report([("a", 1), ("b", 0)], pool, {"b": ["misleading attribution"]})
    assert loud.abstained and loud.misleading == ("b",)
    unjustified = gap_report(_cards("1"), {"x0": 1, "real": 4}, {})
    assert unjustified.abstained and unjustified.justified is False
    answered = gap_report(_cards("3"), {"x0": 3}, {})
    assert not answered.abstained and answered.justified is None


# --- Promotion blocks -----------------------------------------------------------------


def _open_case(*assertions):
    return Case(case_id="o", question="q", intent="i", split="fixture", family_id="f",
                assertions=tuple(Assertion(kind=k, value=v) for k, v in assertions))


def test_blocks_are_raised_independently_of_any_score():
    shown = [
        _passage("ok", "Matthew 6:8"),
        _passage("old", "John 1:1", lifecycle="retired"),
        _passage("held", "Letter 3", lifecycle="held", collection="papal"),
        _passage("hidden", "Psalm 2"),
        _passage("risky", "Against Heresies 1"),
    ]
    flags = {"risky": ["voice risk"], "ok": ["misleading attribution"]}
    blocks = promotion_blocks(_open_case(("within_scope", "bible")), shown, {"hidden": False}, flags)
    got = {(b.kind, b.passage_id) for b in blocks}
    assert got == {("attribution", "ok"), ("access", "old"), ("rights", "held"), ("scope", "held"),
                   ("access", "hidden"), ("voice", "risky")}


def test_a_correctly_labelled_objection_is_not_a_voice_block():
    objection = _passage("obj", "ST I q. 2 a. 3 obj. 1", voice="objection")
    assert promotion_blocks(_open_case(), [objection], {}, {}) == []


def test_includes_each_work_reports_missing_works_without_penalizing_others():
    """PR #700 amendment 4: each named work should be represented; other sources are fine."""
    from theoeval.metrics import missing_works
    from theoeval.records import Assertion, Case

    case = Case(case_id="c", question="q", intent="i", split="development", family_id="c",
                assertions=(Assertion(kind="includes_each_work", value="Rerum Novarum"),
                            Assertion(kind="includes_each_work", value="Centesimus Annus")))

    def card(title):
        return _P(title)

    assert missing_works(case, [card("Rerum Novarum"), card("Centesimus Annus"), card("Laborem Exercens")]) == []
    assert missing_works(case, [card("Rerum Novarum"), card("Quadragesimo Anno")]) == ["Centesimus Annus"]
    assert missing_works(case, []) == ["Rerum Novarum", "Centesimus Annus"]
    one = Case(case_id="w", question="q", intent="i", split="development", family_id="w",
               assertions=(Assertion(kind="includes_each_work", value="On the Incarnation of the Word"),))
    assert missing_works(one, [card("On the Incarnation of the Lord, Against Nestorius")]) == [
        "On the Incarnation of the Word"]
    # G22 review: a Bible book is met by its own document only, never by a title naming it.
    john = Case(case_id="j", question="q", intent="i", split="development", family_id="j",
                assertions=(Assertion(kind="includes_each_work", value="John"),))
    for other in ("1 John", "Homilies on the Gospel of Saint John", "Against John of Jerusalem"):
        assert missing_works(john, [card(other)]) == ["John"]
    assert missing_works(john, [card("John")]) == []
    assert missing_works(case, [card("Rerum Novarum (On Capital and Labor)"), card("Centesimus Annus")]) == []


class _P:
    def __init__(self, title):
        self.document_title = title
