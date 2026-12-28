"""Experiment 015: the two sides differ by the similarity cut-off alone, and the rule."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import pytest

from app.rag.steps import embed, hyde_s25, retrieve_vector
from theoeval.artifacts import ArtifactError
from theoeval.no_floor import NEW, TODAY, live
from theoeval.no_floor.compare import decide
from theoeval.policy import PolicyRefused

pytestmark = pytest.mark.usefixtures("offline")


async def test_only_the_new_side_searches_without_the_cut_off():
    asked = []

    async def search(scope, vec, limit, label, params=None, scores=None):
        asked.append((retrieve_vector._QDRANT_SCORE_THRESHOLD, vec, limit, label))
        scores.update({"a": 0.7, "b": 0.4})
        return [{"id": "a"}, {"id": "b"}]

    lists: dict = {}
    with mock.patch.object(retrieve_vector, "_search_vector", search):
        for side in (TODAY, NEW):
            with live.cut_off(side, lists):
                await retrieve_vector._search_vector(SimpleNamespace(collection="bible"), [1.0], 50, "query")
    assert [a[0] for a in asked] == [0.5, None] and asked[0][1:] == asked[1][1:]
    assert retrieve_vector._QDRANT_SCORE_THRESHOLD == 0.5
    assert lists == {"bible/query": [["a", 0.7], ["b", 0.4]]}


async def test_the_question_and_the_imagined_passages_are_bought_once_and_shared():
    made = []

    async def one(text, tracker=None):
        made.append(text)
        return [float(len(made))]

    async def imagine(query, collections, tracker, **kw):
        made.append("imagined")
        return {"bible": [[float(len(made))]]}

    with mock.patch.object(embed, "run", one), mock.patch.object(hyde_s25, "run", imagine):
        shared, got = live.Shared(None), []
        for _ in range(2):
            with shared.seams():
                got.append((await embed.run("q", None), await hyde_s25.run("q", ["bible"], None, scopes=None)))
        assert got[0] == got[1] and made == ["q", "imagined"]
        with pytest.raises(ArtifactError, match="differently"), shared.seams():
            await hyde_s25.run("q", ["bible"], None, all_bible_genres=True)


def _got(today, new):
    side = {"cohere": [], "calls": []}
    return {"sides": {TODAY: {**side, "lists": {"bible/query": today}}, NEW: {**side, "lists": {"bible/query": new}}}}


def test_a_difference_the_cut_off_does_not_explain_is_named():
    assert live.problems(_got([["a", 0.7]], [["a", 0.7], ["b", 0.4]])) == []
    assert live.problems(_got([["a", 0.7]], [["a", 0.7], ["b", 0.6]]))
    assert live.problems(_got([["a", 0.4]], [["a", 0.4]]))


def test_the_searches_are_the_75_and_the_30_bible_questions():
    every = live.searches()
    assert len(every) == 105 and sorted(live.in_order()) == sorted(every)
    assert live.asked("landmark-14")[0].startswith("Why confess to a priest")
    assert sorted(k for i in range(live.SHARDS) for k in live.in_order()[i :: live.SHARDS]) == sorted(every)


async def test_buying_refuses_more_than_the_limit(tmp_path):
    with pytest.raises(PolicyRefused, match="10"):
        await live.buy(0, cap_usd=Decimal("10.01"), authorized_by="test", home=tmp_path)


Q = [f"q{i}" for i in range(20)]
FAMILY = {q: q for q in Q}
LEVEL = {q: 1.0 if i % 2 else -1.0 for i, q in enumerate(Q)}
MORE = [1] * 6 + [0] * 24


def test_the_rule_needs_a_gain_and_no_loss():
    tie = dict.fromkeys(Q, "tie")
    assert decide(MORE, tie, LEVEL, FAMILY)["verdict"] == "remove the cut-off"
    assert decide([1] * 4 + [0] * 26, tie, LEVEL, FAMILY)["verdict"] == "keep the cut-off"  # four alone may be luck
    assert decide([-1] * 6 + [0] * 24, tie, LEVEL, FAMILY)["verdict"] == "keep the cut-off"
    assert decide(MORE, dict.fromkeys(Q, "today"), LEVEL, FAMILY)["verdict"] == "keep the cut-off"
    assert decide(MORE, tie, {q: v - 5 for q, v in LEVEL.items()}, FAMILY)["verdict"] == "keep the cut-off"
