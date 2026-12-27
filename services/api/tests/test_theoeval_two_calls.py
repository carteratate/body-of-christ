"""Experiment 011, part 1 (theoeval/two_calls): the shortlist, the second call's checks, and what a reader gets when it fails."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace

import pytest

from app.rag.steps import site_choice
from theoeval.final_selection import arms
from theoeval.final_selection.build import cohere_ranking
from theoeval.final_selection.rehearsal import frozen_question
from theoeval.final_selection.select import select
from theoeval.two_calls import arrange, rehearsal, study

CASE = "legacy-000"


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def frozen():
    return frozen_question(CASE)


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    return run(rehearsal.rehearse(tmp_path_factory.mktemp("two-calls")))


def scored(frozen, score):
    """The pool rated by ``score(chunk, place)``, best first."""
    rows = [replace(c, reranker_score=s, include=s >= 0.30, score_source="luna")
            for n, c in enumerate(frozen.pool_chunks()) for s in (score(c, n),)]
    return sorted(rows, key=lambda c: -c.reranker_score)


def test_the_shortlist_is_the_best_30_and_one_from_each_missing_collection(frozen):
    last = frozen.pool_chunks()[-1].collection
    rated = scored(frozen, lambda c, n: 0.31 if c.collection == last else 0.9 - n / 1000)
    short = run(arrange.shortlist(frozen, rated))
    cols = [c.collection for c in short[arrange.SHORTLIST:]]
    assert len(short) == arrange.SHORTLIST + 1 and cols == [last]
    near = {f"{CASE}-{last}-1", f"{CASE}-{last}-2"}  # invented neighbours with the same fingerprint
    assert not near <= {c.chunk_id for c in short}


def test_nothing_under_the_floor_is_shortlisted_even_for_a_missing_collection(frozen):
    last = frozen.pool_chunks()[-1].collection
    short = run(arrange.shortlist(frozen, scored(frozen, lambda c, n: 0.29 if c.collection == last else 0.5)))
    assert last not in {c.collection for c in short} and all(c.include for c in short)


def test_the_second_call_sees_no_score_and_one_seeded_order(frozen):
    short = run(arrange.shortlist(frozen, scored(frozen, lambda c, n: 0.8765)))
    cards = arrange.laid_out(CASE, short)
    assert cards == arrange.laid_out(CASE, short[::-1]) and cards != short
    said = arrange.user_for(frozen.question, cards)
    assert "0.8765" not in said and all(c.content in said for c in short)


def test_a_condemned_voice_brings_productions_warning(frozen):
    from app.rag.steps.passage_role import CONDEMNED, CONDEMNED_INSTRUCTION

    cards = frozen.pool_chunks()[:2]
    assert CONDEMNED_INSTRUCTION not in arrange.system_for(arrange.CURRENT, cards)
    assert CONDEMNED_INSTRUCTION in arrange.system_for(arrange.CURRENT, [replace(cards[0], voice=CONDEMNED)])


@pytest.mark.parametrize("text, kind", [
    ("", "malformed_json"), ('{"positions": [0', "malformed_json"), ("[0]", "wrong_shape"), ('{"positions": ["0"]}', "wrong_shape"),
    ('{"positions": [true]}', "wrong_shape"), ('{"positions": []}', "nothing_chosen"), ('{"positions": [30]}', "unknown_positions"),
    ('{"positions": [-1]}', "unknown_positions"), ('{"positions": [2, 2]}', "duplicate_positions"),
    (json.dumps({"positions": list(range(21))}), "too_many")])
def test_each_unusable_answer_is_named(text, kind):
    assert arrange.check(text, 30)[0] == kind


def test_a_usable_answer_is_shown_in_its_own_order(frozen):
    cards = frozen.pool_chunks()[:4]
    assert arrange.chosen('{"positions": [3, 0]}', cards) == [cards[3], cards[0]]


def test_the_live_setup_is_the_sites_own_choice(frozen):
    rated = scored(frozen, lambda c, n: 0.9 - n / 200)
    arm = arms.Arm("x", "X", "x", "x", "x", arms.SITE)
    got = run(select(frozen, arm, rated, budget=None))
    want = site_choice.run([c for c in rated if c.chunk_id not in {i for s in got.trace.stages if s.stage == "dedup" for i in
                                                                   [d.passage_id for d in s.decisions if d.decision == "merged"]}], list(frozen.collections))
    assert [c.chunk_id for c in got.shown] == [c.chunk_id for c in want] and len(want) == site_choice.MAX_PASSAGES


def test_when_nothing_passes_the_live_setup_shows_the_best_five(frozen):
    got = run(select(frozen, arms.Arm("x", "X", "x", "x", "x", arms.SITE), scored(frozen, lambda c, n: 0.2 - n / 1000), budget=None))
    assert len(got.shown) == 5 and got.used_minimum_floor


def test_a_listed_ranking_is_shown_as_it_stands(frozen):
    pool = cohere_ranking(frozen)
    ranked = [replace(c, include=n < 3) for n, c in enumerate(pool[::-1])]
    got = run(select(frozen, arms.Arm("x", "X", "x", "x", "x", arms.LISTED), ranked, budget=None))
    assert [c.chunk_id for c in got.shown] == [c.chunk_id for c in ranked[:3]]


def test_a_question_whose_second_call_keeps_failing_gets_the_sites_choice_and_is_counted(done):
    first = sorted(done["fallbacks"][study.B])
    assert first == sorted(done["fallbacks"][study.C]) and len(first) == 1  # one stubborn question, both models
    q = done["questions"][first[0]]
    assert q["setups"][study.B]["shown"] == q["setups"][study.C]["shown"] and q["setups"][study.B]["shown"]
    assert q["answers"][study.B]["refused_tries"] == ["a passage is listed twice"] * 2


def test_the_rehearsal_reads_every_setup_and_judges_the_chosen_one_only(done):
    other = ({study.B, study.C} - {done["pick"]}).pop()
    assert done["verdict"] in ("go on", "stop", "unclear")
    assert not done["judged"][done["pick"]].get("not_judged")
    assert done["judged"][other].get("not_judged") or done["judged"][other].get("same_list")
    assert all(s["whole_list"] is None for q in done["questions"].values() for s in q["setups"].values())
    assert study.text(done)


@pytest.mark.parametrize("wins, losses, interval, said", [
    (12, 7, (-1.0, 2.0), "go on"), (12, 8, (0.5, 2.0), "unclear"), (9, 9, (0.5, 2.0), "stop"), (15, 3, (-3.0, -0.1), "stop"),
    (8, 7, (-3.0, 0.1), "unclear")])
def test_the_rule_is_the_one_fixed_beforehand(wins, losses, interval, said):
    assert study.verdict(wins, losses, interval) == said


def test_the_cheaper_setup_is_judged_when_points_are_close():
    assert study.pick({study.B: 60.5, study.C: 60.0}) == study.C
    assert study.pick({study.B: 60.6, study.C: 60.0}) == study.B
    assert study.pick({study.B: 59.0, study.C: 60.0}) == study.C


def test_the_prompt_carter_approved_is_never_edited():
    from theoeval.hashing import sha256

    assert sha256(arrange.system_for("arrange-v1", ())) == "f9f6a0bc7a5d4c5fe46ea4a6805b5d1f8e028835bf0bc4822a3aee581570101e"
