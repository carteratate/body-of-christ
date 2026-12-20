"""The catalogue (A0/A1/A2) and the citation proposer (#728), offline with a fake port."""
from __future__ import annotations

import pytest

import json

from app.citations import Citation, CitationIndex, resolve
from app.citations.catalogue import LEVELS, build
from tests.test_citations import ROWS
from theoeval.proposer import (
    MAX_CITATIONS,
    PROPOSER_MAX_TOKENS,
    FakeProposer,
    NotScripted,
    Proposer,
    parse,
    system_prompt,
)

INDEX = CitationIndex.from_rows(ROWS)
ALL = ("bible", "catechism", "church-fathers", "church-law", "councils", "papal", "summa")


def test_levels_nest_and_only_list_the_searched_collections():
    a0, a1, a2 = (build(INDEX, lv, ALL) for lv in LEVELS)
    assert a0.works == 0 and "church-fathers/city-of-god" not in a0.text and "Summa Theologiae:" in a0.text
    assert a1.works == a2.works > 0 and a0.text.split("\n# Works")[0] == a1.text.split("\n# Works")[0]
    assert "church-fathers/city-of-god | City of God | Augustine\n" in a1.text
    assert "church-fathers/city-of-god | City of God | Augustine | book 1-22 (some missing)" in a2.text
    assert "summa | Summa Theologiae | Thomas Aquinas | I q. 2; I-II q. 2-90 (some missing); II-II q. 83" in a2.text
    assert "councils/council-of-ephesus | Council of Ephesus |  | can 7; parts: Letter to Pope Celestine\n" in a2.text
    assert a0.tokens < a1.tokens < a2.tokens
    only = build(INDEX, "A1", ("summa",))
    assert "City of God" not in only.text and "Church Fathers:" not in only.text and only.works == 1


def test_the_catalogue_is_deterministic_and_versioned():
    shuffled = CitationIndex.from_rows(list(reversed(ROWS)))
    for lv in LEVELS:
        assert build(INDEX, lv, ALL) == build(shuffled, lv, tuple(reversed(ALL)))
    assert len({build(INDEX, lv, ALL).version for lv in LEVELS}) == 3
    with pytest.raises(ValueError):
        build(INDEX, "A3", ALL)  # type: ignore[arg-type]


def test_a2_lists_what_the_resolver_can_find():
    """Every book A2 names for City of God resolves."""
    for book in (1, 2, 19, 22):
        assert resolve(Citation(1, "City of God", f"Book {book}"), INDEX).outcome == "resolved"


def test_propose_reads_the_answer_and_allows_none():
    q, empty = "Why should I pray if God knows what I need?", "What is the best pizza topping?"
    fake = FakeProposer({q: [{"work": "summa", "locator": "II-II, q. 83, a. 2", "author": ""},
                             {"work": "ccc", "locator": "2559"}], empty: []})
    p = Proposer(fake, INDEX)
    got = p.propose(q, collections=ALL, level="A2", model="luna")
    assert [(c.rank, c.work, c.locator, c.author) for c in got.citations] == [
        (1, "summa", "II-II, q. 83, a. 2", None), (2, "ccc", "2559", None)]
    assert got.model == "gpt-5.6-luna" and got.level == "A2" and got.error is None
    assert got.catalogue_version == p.catalogue("A2", ALL).version
    assert [resolve(c, INDEX).outcome for c in got.citations] == ["resolved", "resolved"]
    none = p.propose(empty, collections=ALL, level="A2", model="haiku")
    assert none.citations == () and none.error is None and none.model == "claude-haiku-5-5"
    # The system prompt holds the catalogue and nothing of the question: one cache entry serves both.
    assert fake.calls[0]["system"] == fake.calls[1]["system"] == system_prompt(p.catalogue("A2", ALL))
    assert q not in fake.calls[0]["system"] and fake.calls[0]["user"] == q
    assert fake.calls[0]["max_tokens"] == PROPOSER_MAX_TOKENS
    assert none.usage["cache_read"] > 0 and got.usage["cache_write"] > 0
    assert got.prompt_hash != none.prompt_hash
    with pytest.raises(NotScripted):
        p.propose("unscripted", collections=ALL, level="A0", model="luna")


@pytest.mark.parametrize("text, n, error", [
    ('```json\n{"citations": [{"work": "ccc", "locator": "1"}]}\n```', 1, None),
    ('Here you go: {"citations": []} Hope it helps.', 0, None),
    ("I cannot help with that.", 0, "no JSON object in the answer"),
    ('{"citations": [', 0, "no JSON object in the answer"),
    ('{"citations": "ccc 1"}', 0, "the answer has no citations list"),
    ('{"cites": []}', 0, "the answer has no citations list"),
])
def test_unreadable_answers_give_no_citations_and_say_why(text, n, error):
    got, err, _ = parse(text)
    assert len(got) == n and err == error


def test_citations_are_capped_and_malformed_ones_dropped():
    items = [{"work": f"w{i}"} for i in range(MAX_CITATIONS + 2)]
    got, err, dropped = parse(json.dumps({"citations": [{"locator": "1"}, 7, *items]}))
    assert err is None and len(got) == MAX_CITATIONS and dropped == 4
    assert [c.rank for c in got] == list(range(1, MAX_CITATIONS + 1))


def test_worst_case_tokens_cover_the_whole_prompt():
    p = Proposer(FakeProposer({}), INDEX)
    for lv in LEVELS:
        inp, out = p.worst_case_tokens(lv, ALL)
        assert out == PROPOSER_MAX_TOKENS and inp > p.catalogue_tokens(lv, ALL)
    assert p.worst_case_tokens("A0", ALL)[0] < p.worst_case_tokens("A2", ALL)[0]
