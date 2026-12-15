"""Salvian's On the Government of God, from Pearse's transcription checked against the scan
(5.6a, the expansion sweep's section 5; `ingest/salvian_government.py`)."""
from __future__ import annotations

import pytest

from ingest import salvian_government as sg
from ocr.fixes import TEXTS_DIR, read_text


def _text(*paragraphs: str) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": sg.SCAN},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text}
                         for k, text in enumerate(paragraphs, 1)]}


def _book(n: int, chapters: int) -> list[str]:
    heading = f"THE {sg._BOOKS[n - 1]} BOOK"
    return [heading] + [f"{k}. Chapter {k} of book {n}." for k in range(1, chapters + 1)]


def _work(**changed: int) -> list[str]:
    counts = list(sg.CHAPTERS)
    for book, n in changed.items():
        counts[int(book[1:]) - 1] = n
    paras = ["PREFACE", "TO THE HOLY BISHOP SALONIUS, SALVIAN SENDS GREETINGS IN THE LORD",
             "Practically all men."]
    for b, n in enumerate(counts, 1):
        paras += _book(b, n)
    return paras


def test_the_preface_and_each_chapter_are_sections_and_the_book_headings_go():
    paras = _work()
    paras.insert(6, "Further words of chapter 2, with 3. a number inside.")
    out = sg.sections(_text(*paras))
    assert len(out) == 1 + sum(sg.CHAPTERS)
    assert out[0][:3] == ("preface", "Preface", [
        "TO THE HOLY BISHOP SALONIUS, SALVIAN SENDS GREETINGS IN THE LORD",
        "Practically all men."])
    assert out[2][:3] == ("book-1/chapter-2", "Book I, Chapter 2", [
        "2. Chapter 2 of book 1.", "Further words of chapter 2, with 3. a number inside."])
    assert out[-1][1] == "Book VIII, Chapter 5"
    assert not any("BOOK" in p for _, _, ps, _ in out for p in ps)


def test_a_chapter_missed_stops_the_build():
    with pytest.raises(ValueError, match="chapters per book"):
        sg.sections(_text(*_work(b4=18)))


def test_a_text_not_opening_at_the_preface_stops_the_build():
    with pytest.raises(ValueError, match="not the Preface"):
        sg.sections(_text(*_work()[1:]))


@pytest.mark.skipif(not (TEXTS_DIR / f"{sg.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_work_builds():
    doc = sg.build_document()
    assert (doc.author, doc.collection, doc.year) == (
        "Salvian of Marseilles", "church-fathers", 440)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Preface" and labels[-1] == "Book VIII, Chapter 5"
    assert len(labels) == 1 + sum(sg.CHAPTERS)
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    assert "--" not in text and " BOOK\n" not in text
    assert doc.notes == sg.NOTE


@pytest.mark.skipif(not (TEXTS_DIR / f"{sg.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_text_passed_its_gate():
    assert read_text(sg.WORK)["gate"] == "pass"


def test_the_note_has_card_wording():
    # A stage refuses a document whose note has no card wording (batch 15, 15 Dec 2026).
    import card_notes
    assert card_notes.fact_notes(sg.NOTE) == (
        card_notes.overview("The surviving text breaks off in Book VIII.", "incomplete"),)
