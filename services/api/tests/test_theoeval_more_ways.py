"""Experiment 017: the approved prompts, the lookup, and the rules."""

from __future__ import annotations

import pytest

from app.citations import CitationIndex, PassageRow
from app.rag.constants import CANONICAL_COLLECTIONS
from theoeval.more_ways import ANGLES, TODAY, naming, prompts, rules

pytestmark = pytest.mark.usefixtures("offline")

NINE = sorted(CANONICAL_COLLECTIONS)


def test_the_naming_prompt_is_the_approved_one_and_changes_only_where_it_should():
    p = prompts.naming(NINE)
    assert "Name up to 2 passages for each collection listed below" in p and "listed below." not in p.split("How to cite")[1]
    assert p.endswith('Answer with JSON only: {"citations": [{"work": "...", "locator": "...", "author": "..."}]}')
    assert "up to 4 " in prompts.naming(NINE[:3]) and "up to 8 " in prompts.naming(NINE[:1])
    assert prompts.naming(NINE, "WORKS").replace("WORKS\n\n", "") == p


def test_answers_are_read_and_a_bad_one_refused():
    (c,) = prompts.read_names('{"citations": [{"work": "Romans", "locator": "8:28", "author": ""}, {"work": " ", "locator": "1", "author": ""}]}')
    assert (c.work, c.locator, c.author) == ("Romans", "8:28", None)
    assert prompts.read_angles('{"searches": ["a", "b", "c"]}') == ["a", "b", "c"]
    with pytest.raises(ValueError):
        prompts.read_angles('{"searches": ["a", "b", ""]}')


def _index():
    return CitationIndex.from_rows([PassageRow(f"r{v}", "d1", "bible", "Romans", None, f"Romans 8:{v}", "Romans 8", None, position=v) for v in range(1, 9)])


async def test_a_wide_place_keeps_its_three_closest_and_an_unknown_one_is_dropped():
    async def close(ids):
        return {i: float(i[1:]) for i in ids}

    names = prompts.read_names('{"citations": [{"work": "Romans", "locator": "8:1-6", "author": ""}, {"work": "No Such Book", "locator": "1", "author": ""},'
                               ' {"work": "Romans", "locator": "8:6", "author": ""}, {"work": "Romans", "locator": "8:7", "author": ""}]}')
    rows, kept = await naming.look_up(names, _index(), NINE, close)
    assert kept == {"bible": ["r6", "r5", "r4"]}  # the second place repeats one, the third is over two
    assert [bool(r["kept"]) for r in rows] == [True, False, True, False] and rows[3]["outcome"] == "over the number asked for"


Q = [f"q{i}" for i in range(30)]


def _found(memory, listed, terra):
    return {o: {q: (n if i < 10 else 0) for i, q in enumerate(Q)} for o, n in zip(rules.OPTIONS, (memory, listed, terra), strict=True)}


def test_the_cheapest_namer_stands_unless_a_dearer_one_clearly_finds_more():
    assert rules.namer(_found(1, 1, 1))["namer"] == rules.MEMORY
    assert rules.namer(_found(1, 2, 2))["namer"] == rules.LISTED
    assert rules.namer(_found(1, 1, 2))["namer"] == rules.TERRA
    few = _found(1, 1, 1)
    few[rules.TERRA] |= {"q20": 1, "q21": 1, "q22": 1}  # three alone may be luck
    assert rules.namer(few)["namer"] == rules.MEMORY


def test_an_idea_moves_on_only_with_a_gain_beyond_luck_and_no_loss():
    assert rules.moves_on([1] * 5 + [0] * 25, [0] * 30)["moves on"]
    assert not rules.moves_on([1] * 4 + [0] * 26, [0] * 30)["moves on"]
    assert not rules.moves_on([1] * 5 + [0] * 25, [-1] + [0] * 29)["moves on"]


def test_an_idea_is_recommended_when_the_judge_leans_to_it_and_points_do_not_drop():
    flat = {q: 1.0 if i % 2 else -1.0 for i, q in enumerate(Q)}
    fam = {q: q for q in Q}
    won = {q: ANGLES if i < 8 else "tie" for i, q in enumerate(Q)}
    assert rules.recommend(won, flat, fam, ANGLES, TODAY)["recommend"]
    assert not rules.recommend(won, {q: -1.0 for q in Q}, fam, ANGLES, TODAY)["recommend"]
    assert not rules.recommend({q: TODAY if i < 8 else "tie" for i, q in enumerate(Q)}, flat, fam, ANGLES, TODAY)["recommend"]
