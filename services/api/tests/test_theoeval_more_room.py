"""Experiment 019: how places are shared, the rule, and that a saved answer is used only for its own request."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from theoeval.artifacts import ArtifactError
from theoeval.hashing import sha256
from theoeval.more_room import LONGER, SHARED, TODAY, searches
from theoeval.more_room.rules import share, verdict

pytestmark = pytest.mark.usefixtures("offline")


def test_each_collection_keeps_its_best_five_and_the_highest_scores_take_the_rest():
    got = share({"high": [0.9] * 40, "middle": [0.8] * 40, "low": [0.4] * 40, "short": [0.35] * 2}, places=40)
    assert got == {"high": 20, "middle": 13, "low": 5, "short": 2}  # 20 is the most one may have


def test_nine_full_collections_fill_ninety_places():
    assert sum(share({str(n): [0.9 - n / 20] * 50 for n in range(9)}).values()) == 90


def _chunk(i: str, score: float):
    return SimpleNamespace(chunk_id=i, reranker_score=score)


def test_the_pool_is_best_first_and_a_collection_below_the_cut_off_sends_only_its_best():
    pool = searches.shared_pool({"a": [_chunk("a1", 0.9), _chunk("a2", 0.31), _chunk("a3", 0.29)], "b": [_chunk("b1", 0.2), _chunk("b2", 0.1)], "c": []})
    assert [c.chunk_id for c in pool] == ["a1", "a2", "b1"]


@pytest.mark.parametrize(("longer", "over_longer", "shared", "want"), [
    (True, True, True, SHARED), (True, False, True, LONGER), (True, True, False, LONGER), (False, False, True, "Carter decides"),
    (False, True, False, TODAY), (False, False, False, TODAY)])
def test_the_verdict(longer, over_longer, shared, want):
    assert verdict({(TODAY, LONGER): longer, (LONGER, SHARED): over_longer, (TODAY, SHARED): shared}) == want


async def test_a_saved_answer_answers_only_its_own_request():
    ask = searches.saved_answer({"model": "m", "system": sha256("s"), "user": sha256("u"), "text": "{}", "error": None})
    got = await ask(SimpleNamespace(model_id="m"), "s", "u", 1)
    assert (got.text, got.input_tokens) == ("{}", 0)
    with pytest.raises(ArtifactError):
        await ask(SimpleNamespace(model_id="m"), "s", "other", 1)


def test_cards_are_laid_out_as_the_saved_call_had_them():
    cards = [_chunk("x", 1), _chunk("y", 1)]
    searches.in_order(["y", "x"]).shuffle(cards)
    assert [c.chunk_id for c in cards] == ["y", "x"]
    with pytest.raises(ArtifactError):
        searches.in_order(["y"]).shuffle(cards)
