"""Stromata III in Henry Chadwick's English (#399): the OCR units, the alignment to ANF's
passages, the build and the registry."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

import registry
from ingest import stromata_chadwick as sc
from ocr.furniture import Paragraph
from ocr.units import ChadwickSections

_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "church-fathers")
vendored = pytest.mark.skipif(not os.path.isdir(_SRC), reason="sources not vendored")


def _paras(*texts):
    return [Paragraph(t, t, [1]) for t in texts]


WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
         "eleven", "twelve")


def _book(n_sections: int, extra: dict[int, str] | None = None) -> list[str]:
    """Title lines, then chapter I holding sections 1..n, each a paragraph, the odd ones
    ending on a note call."""
    extra = extra or {}
    return ["On Marriage", "Miscellanies, Book III", "THE TEXT", "CHAPTER I"] + [
        extra.get(n, f"{n}. Section {WORDS[n - 1]} says this." + (" 7" if n % 2 else ""))
        for n in range(1, n_sections + 1)]


@pytest.fixture
def units(monkeypatch):
    u = ChadwickSections()
    monkeypatch.setattr(u, "SECTIONS", 4)
    return u


def test_units_are_sections_without_numbers_notes_or_headings(units):
    out = units.split(_paras(*_book(4)))
    assert [u.id for u in out] == ["ch01/s001", "ch01/s002", "ch01/s003", "ch01/s004"]
    assert [p.text for u in out for p in u.paragraphs] == [
        f"Section {w} says this." for w in WORDS[:4]]


def test_a_section_may_open_inside_a_paragraph_after_a_note_call(units):
    texts = _book(4, {2: '2. He wrote: "Man is weak." 35 3. Moreover he said so.'})
    del texts[-2]                              # section 3 is inside section 2's paragraph
    out = units.split(_paras(*texts))
    assert [p.text for u in out for p in u.paragraphs] == [
        "Section one says this.", 'He wrote: "Man is weak."', "Moreover he said so.",
        "Section four says this."]


def test_split_and_misread_numbers_are_found(monkeypatch):
    u = ChadwickSections()
    monkeypatch.setattr(u, "SECTIONS", 12)
    texts = _book(12, {1: "i. The first.", 10: "1 0. The tenth.", 11: "1 1 . The eleventh."})
    out = u.split(_paras(*texts))
    assert [x.id for x in out][-3:] == ["ch01/s010", "ch01/s011", "ch01/s012"]
    assert out[0].paragraphs[0].text == "The first."
    assert out[10].paragraphs[0].text == "The eleventh."


def test_chapter_headings_set_the_chapter_and_a_missing_section_raises(units):
    texts = _book(4)
    texts.insert(6, "CHAPTER II")
    assert [u.id for u in units.split(_paras(*texts))] == [
        "ch01/s001", "ch01/s002", "ch02/s003", "ch02/s004"]
    with pytest.raises(ValueError, match="section 4 is not where expected"):
        units.split(_paras(*_book(3)))


def test_a_verse_line_continues_its_paragraph(units):
    texts = _book(4, {2: '2. Empedocles says: "When I saw the place, I wept and'})
    texts.insert(6, 'wailed."')
    out = units.split(_paras(*texts))
    assert [p.continues for p in out[1].paragraphs] == [False, True]


# ── The frozen text and its alignment ───────────────────────────────────────

def test_frozen_text_passed_its_gate_and_holds_the_110_sections():
    frozen = sc.read_text(sc.WORK)
    assert frozen["gate"] == "pass"
    assert frozen["metadata"] == {"text_source": "ocr", "scan_id": "alexandrianchris012826mbp"}
    assert sorted(sc.sections(frozen)) == list(range(1, 111))


def test_an_opening_must_start_a_sentence():
    assert sc._find("He said. If, as they say, so.", "If, as they say") == 9
    assert sc._find("he wished if, as they say, so.", "if, as they say") is None
    assert sc._find('"Thou shalt not covet," he said.', "Thou shalt not covet") == 0


# ── The build ───────────────────────────────────────────────────────────────

@vendored
@pytest.mark.sources
def test_build_restores_book_iii_in_english_with_its_ids():
    import card_notes
    from ingest.church_fathers import build_all
    reg = registry.current()
    import build_cache
    built = next(d for d in build_cache.cached(build_all) if d.id == sc.STROMATA)
    # As `publication.prepare` stores the card's notes (4.4).
    doc = card_notes.apply(built, reg.entry_by_document[sc.STROMATA])
    assert doc.metadata["card_translator"] == "Ante-Nicene Fathers (1885–1896)"
    book = [p for p in doc.passages if p.anchor.split("/")[0] == sc.BOOK]
    assert [p.anchor for p in book] == [a for a, _, _ in sc.PIECES]
    assert not any((p.metadata or {}).get("translator") for p in doc.passages
                   if p.anchor.split("/")[0] != sc.BOOK)
    for p in book:
        assert p.note is None and p.metadata["text_replaced"] == sc.TEXT_REPLACED
        assert p.metadata["translator"] == "Translated by Henry Chadwick (1954)"
        assert p.chapter_key == sc.BOOK and p.chapter_label == "Book III"
        assert "footnotes" not in p.metadata and "editor_note_count" not in p.metadata
        row = reg.row_by_anchor[(sc.STROMATA, p.anchor)]
        assert row["status"] == "active"
    assert doc.notes is None


# ── The registry and the rights row ─────────────────────────────────────────

# 3.3's entries for Book III: its 33 passages and an earlier live piece merged into one.
REMOVALS = tuple(f"rm-{n}" for n in range(4002, 4036))
MERGED = "6ecf68f1-eb0d-5976-9b43-8fe77b7edd50"     # …/introduction/p12
MERGED_INTO = "vi.iv.iii/from-p67"
