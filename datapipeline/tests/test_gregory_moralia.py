"""Gregory's Morals on the Book of Job, from Lectionary Central's transcription checked against
the scans (5.6a, the expansion sweep's section 5; `ingest/gregory_moralia.py`)."""
from __future__ import annotations

import re

import pytest

from card_notes import card_translator
from ingest import gregory_moralia as gm
from normalize.roman import to_roman


def _text(*paragraphs: str) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": gm.SCAN},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text}
                         for k, text in enumerate(paragraphs, 1)]}


_ROMANS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")


def _volume(books=range(1, 11)) -> list[str]:
    paras = ["THE EPISTLE, Wherein he explains the time.", "To the Most Devout Brother.",
             "1. The epistle's first section.",
             "THE PREFACE, Wherein he in few words goes through the particulars.",
             "1. IT is often a question."]
    for n in books:
        paras += [f"BOOK {_ROMANS[n - 1]}.", f"The summary of book {n}."]
        if n == 4:
            paras += ["THE PREFACE.", "HE who looks to the text."]
        elif n == 6:
            paras += ["SAVING the historical verity."]
        else:
            paras += [f"1. Book {n} opens."]
        paras += [f"2. Book {n} goes on."]
    return paras


def test_the_epistle_preface_and_books_are_sections_and_titles_and_summaries_go():
    out = gm.sections(_text(*_volume()))
    assert [k for k, *_ in out] == ["epistle", "preface"] + [f"book-{n}" for n in range(1, 11)]
    assert out[0][1:3] == ("The Epistle to Leander",
                           ["To the Most Devout Brother.", "1. The epistle's first section."])
    assert out[2][1:3] == ("Book I", ["1. Book 1 opens.", "2. Book 1 goes on."])
    assert out[5][2] == ["HE who looks to the text.", "2. Book 4 goes on."]
    assert out[7][2][0] == "SAVING the historical verity."
    text = [p for _, _, ps, _ in out for p in ps]
    assert not any(p.startswith(("BOOK", "THE PREFACE", "The summary")) for p in text)


def test_a_book_missed_stops_the_build():
    with pytest.raises(ValueError, match="books"):
        gm.sections(_text(*_volume(books=[b for b in range(1, 11) if b != 7])))


def test_a_book_not_opening_at_its_first_section_stops_the_build():
    paras = _volume()
    paras.remove("1. Book 2 opens.")
    paras.remove("2. Book 2 goes on.")
    paras.insert(paras.index("BOOK II.") + 2, "An unnumbered paragraph.")
    with pytest.raises(ValueError, match="Book II opens"):
        gm.sections(_text(*paras))


def test_the_work_builds():
    doc = gm.build_document()
    assert (doc.author, doc.collection, doc.title) == (
        "Gregory the Great", "church-fathers", "Morals on the Book of Job")
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels == ["The Epistle to Leander", "Preface"] + [
        f"Book {to_roman(n)}" for n in range(1, 36)]
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    assert "INTERPRETATION" not in text
    # Lectionary Central's margin items are gone; the two brackets left are the print's own
    # (Book IV, p. 213: "[Now the 'rising of the dawn' ..."; Book XXIV, "a messenger [or
    # Angel]").
    assert (text.count("[") == 2 and "[Now the ‘rising of the dawn’" in text
            and "a messenger [or Angel] speaking" in text)
    # No mark the print cannot have set: the transcription held some ("eloquently,, Who").
    assert not re.search(r",[,.:;?!]|;[,:;]|:[,:;]|[?!],\w", text)
    # Each passage carries the pages its own paragraphs open on, not its whole book's.
    book_1 = [p for p in doc.passages if p.chapter_key.endswith("/book-1")]
    assert book_1[0].metadata["pages"] == ["32"] and book_1[-1].metadata["pages"] == ["65", "66"]
    assert max(len(p.metadata["pages"]) for p in doc.passages) <= 3


def test_the_last_book_may_open_unnumbered():
    # Book XXXV opens "Because this is the last book of this work", then "2.".
    paras = [p for n in range(30, 36) for p in (
        f"BOOK {to_roman(n)}.", f"The summary of book {n}.",
        "Because this is the last book." if n == 35 else f"1. Book {n} opens.", "2. On.")]
    out = gm.sections(_text(*paras), "lf-gregory-moralia-4")
    assert out[-1][1:3] == ("Book XXXV", ["Because this is the last book.", "2. On."])


def test_a_book_missing_only_its_first_section_stops_the_build():
    paras = _volume()
    paras.remove("1. Book 3 opens.")
    with pytest.raises(ValueError, match="Book III opens"):
        gm.sections(_text(*paras))


def test_a_printed_rule_is_no_paragraph():
    paras = _volume()
    paras.insert(3, "______________________________________")
    out = gm.sections(_text(*paras))
    assert out[0][2] == ["To the Most Devout Brother.", "1. The epistle's first section."]


def test_a_passage_carries_the_pages_of_its_own_paragraphs():
    pieces = [(0, "a\n\nb"), (2, "c (part)"), (2, "c (rest)"), (3, "d")]
    assert [gm._last_paragraph(pieces, n, 4) for n in range(1, 5)] == [1, 2, 2, 3]
    out = gm.sections(_text(*_volume()))
    assert out[0][3] == ["2", "3"]          # one page per paragraph, not per section
    assert len(out[2][3]) == len(out[2][2])


def test_the_card_names_a_translation_credited_to_its_series():
    # The Library of the Fathers names no translator of the Morals.
    credit = "Translated in the Library of the Fathers (Oxford, 1844–1850)"
    assert card_translator(credit, None) == credit
