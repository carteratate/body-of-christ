"""The catalogue (A0/A1/A2) and the citation proposer (#728), offline with a fake port."""
from __future__ import annotations

import json
import re
from dataclasses import replace

import pytest

from app.citations import Citation, CitationIndex, resolve
from app.citations.catalogue import LEVELS, build
from tests.test_citations import ROWS
from theoeval.proposer import (
    MAX_CITATIONS,
    PROPOSER_MAX_TOKENS,
    QUESTION_MAX_TOKENS,
    FakeProposer,
    Proposer,
    parse,
    system_prompt,
)

INDEX = CitationIndex.from_rows(ROWS)
ALL = ("bible", "catechism", "church-fathers", "church-law", "councils", "papal", "summa")


def test_levels_nest_and_only_list_the_searched_collections():
    a0, a1, a2 = (build(INDEX, lv, ALL) for lv in LEVELS)
    assert a0.works == 0 and "\nCity of God |" not in a0.text and "Summa Theologiae:" in a0.text
    assert a1.works == a2.works > 0 and a0.text.split("\n# Works")[0] == a1.text.split("\n# Works")[0]
    assert "\nCity of God | Augustine\n" in a1.text
    assert "\nCity of God | Augustine | Book 1-22 (some missing)\n" in a2.text
    assert "\nSumma Theologiae | Thomas Aquinas | I q. 2; I-II q. 2-90 (some missing); II-II q. 83\n" in a2.text
    assert "\nCouncil of Ephesus | Canon 7; parts: Letter to Pope Celestine\n" in a2.text
    assert "\n1 Corinthians; Joel; Psalms; Romans\n" in a2.text  # the Bible's books, on one line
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


def _shown_forms(line: str) -> tuple[str, str | None, list[str]]:
    """(work as a model would cite it, author, every locator the line shows: each range's ends)."""
    cells = line.split(" | ")
    key = cells.pop(0)[6:-1] if cells[0].startswith('work="') else None
    title = cells.pop(0)
    held = {w.title: w.author for w in INDEX.works.values()}
    author = cells.pop(0) if cells and held.get(title) and cells[0] == held[title] else None
    forms: list[str] = []
    for part in (cells[0].split("; ") if cells else []):
        part = part.removeprefix("parts: ").replace(" (some missing)", "")
        if part == "...":
            continue
        m = re.fullmatch(r"(.*?)(\d+)-(\d+)(.*)", part)
        forms += [m.group(1) + m.group(2) + m.group(4), m.group(1) + m.group(3) + m.group(4)] if m else [part]
    return key or title, author, forms


def test_every_form_a2_shows_resolves_to_its_work():
    """The catalogue never teaches a citation the resolver cannot resolve (#728 review)."""
    text = build(INDEX, "A2", ALL).text.split("# Works held")[1]
    checked = 0
    for line in text.splitlines()[2:]:
        if line.startswith("## ") or " | " not in line:
            continue
        work, author, forms = _shown_forms(line)
        expected = resolve(Citation(1, work, forms[0] if forms else "", author), INDEX).work_key
        assert expected, line
        for form in forms:
            res = resolve(Citation(1, work, form, author), INDEX)
            assert res.outcome in ("resolved", "edition_mismatch") and res.passage_ids, (line, form, res.reason)
            assert res.work_key == expected
            checked += 1
    assert checked > 30


def test_the_conventions_quote_forms_the_resolver_reads():
    """The places CONVENTIONS quotes parse as places (the fixture holds only some of the works)."""
    from app.citations import locators as loc
    from app.citations.catalogue import CONVENTIONS
    text = " ".join(CONVENTIONS.values())
    for quoted in ("Session 6, Decree on Justification, Chapter 4", "Session 6, Canon 9", "Book XIX, chapter 13",
                   "Can. 1055", "Letter 130", "Homily 53"):
        assert f'"{quoted}"' in text and loc.outline(quoted), quoted
    for quoted in ("II-II, q. 83, a. 2", "I, q. 2, a. 3, co.", "I-II, q. 90, a. 1, ad 2", "III, q. 60, prologue"):
        assert f'"{quoted}"' in text and loc.summa(quoted).question, quoted


@pytest.mark.parametrize("work, locator, author", [
    ("Council of Trent", "Session 6, Chapter 4", None), ("ccc", "1030-1032", None), ("cic", "Can. 1055", None),
    ("summa", "II-II, q. 83, a. 2", None), ("Rerum Novarum", "15", None), ("Rerum Novarum", "§15", None),
    ("Romans", "8:28", None), ("Lumen Gentium", "8", None), ("City of God", "Book XIX", "Augustine"),
    ("Letters of Augustine", "Letter 130", "Augustine")])
def test_the_conventions_examples_resolve(work, locator, author):
    assert resolve(Citation(1, work, locator, author), INDEX).outcome == "resolved"


def test_cyprians_letters_are_listed_with_their_numbering():
    line = next(x for x in build(INDEX, "A2", ALL).text.splitlines() if x.startswith("The Epistles of Cyprian"))
    assert line.endswith("Epistle 62 (ANF)")
    assert resolve(Citation(1, "The Epistles of Cyprian", "Epistle 62 (ANF)", "Cyprian"), INDEX).outcome == "resolved"


def test_a_work_no_citation_can_reach_is_not_listed():
    rows = [r for r in ROWS if r.title != "Rerum Novarum"] + [
        replace(r, retired=True) for r in ROWS if r.title == "Rerum Novarum"]
    a1 = build(CitationIndex.from_rows(rows), "A1", ALL)
    assert "\nRerum Novarum |" not in a1.text and a1.works == build(INDEX, "A1", ALL).works - 1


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
    assert none.citations == () and none.error is None and none.model == "claude-haiku-4-5"
    # The system prompt holds the catalogue and nothing of the question: one cache entry serves both.
    assert fake.calls[0]["system"] == fake.calls[1]["system"] == system_prompt(p.catalogue("A2", ALL))
    assert q not in fake.calls[0]["system"] and fake.calls[0]["user"] == q
    assert fake.calls[0]["max_tokens"] == PROPOSER_MAX_TOKENS
    assert none.usage["cache_read"] > 0 and got.usage["cache_write"] > 0
    assert got.prompt_hash != none.prompt_hash and got.system_hash == none.system_hash
    assert got.text == json.dumps({"citations": fake.script[q]})
    failed = p.propose("unscripted", collections=ALL, level="A0", model="luna")
    assert failed.citations == () and failed.error and "no scripted answer" in failed.error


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


def test_a_number_given_as_a_number_is_kept():
    got, err, _ = parse('{"citations": [{"work": "ccc", "locator": 2559}, {"work": "ccc", "locator": true}]}')
    assert err is None and [c.locator for c in got] == ["2559", None]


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
        # The estimate errs high: above a characters-per-3.3 count, the rate real tokenizers give.
        assert p.catalogue_tokens(lv, ALL) > len(p.catalogue(lv, ALL).text) / 3.3
    assert p.worst_case_tokens("A0", ALL)[0] < p.worst_case_tokens("A2", ALL)[0]
    assert Proposer.question_tokens("short") == QUESTION_MAX_TOKENS
    assert Proposer.question_tokens("x" * 5000) > QUESTION_MAX_TOKENS


def test_every_numbering_risk_has_a_tag_the_catalogue_shows():
    from app.citations.catalogue import NUMBERING_TAG
    from app.citations.resolver import NUMBERING_RISK
    assert set(NUMBERING_TAG) == set(NUMBERING_RISK)
    assert all(pattern.search(f"({NUMBERING_TAG[k]})") for k, (_, pattern) in NUMBERING_RISK.items())
