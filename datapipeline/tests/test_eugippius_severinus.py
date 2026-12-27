"""Eugippius's Life of Severinus in Robinson's translation (1914), from the scan (5.6a,
`ingest/eugippius_severinus.py`)."""
from __future__ import annotations

import re

import pytest

from ingest import eugippius_severinus as es
from ocr.fixes import TEXTS_DIR, read_text

_FROZEN = (TEXTS_DIR / f"{es.WORK}.json").exists()

_ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def _numeral(n: int) -> str:
    tens = {1: "X", 2: "XX", 3: "XXX", 4: "XL"}
    return tens.get(n // 10, "") + ([""] + _ROMAN)[n % 10]


def _text(*paragraphs: str, continues: int | None = None) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": es.SCAN},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text,
                          **({"continues": True} if k == continues else {})}
                         for k, text in enumerate(paragraphs, 1)]}


def _book(*extra: str) -> list[str]:
    paras = ["LETTER OF EUGIPPIUS TO PASCHASIUS", "To the holy Deacon.",
             "TABLE OF CHAPTERS", "I. How in the beginning.", "THE LIFE OF SAINT SEVERINUS"]
    for n in range(1, es.CHAPTERS + 1):
        paras += [f"CHAPTER {_numeral(n)}", f"Chapter {n}'s text."]
    return paras + ["LETTER OF PASCHASIUS TO EUGIPPIUS", "Paschasius the deacon.", *extra]


def test_the_sections_are_the_books_and_its_headings_go_to_the_labels():
    out = es.sections(_text(*_book()))
    assert [s.label for s in out[:3]] == ["Letter to Paschasius", "Table of Chapters",
                                          "Chapter I"]
    assert [s.label for s in out[-2:]] == ["Chapter XLVI", "Letter of Paschasius"]
    assert [s.key for s in out[-3:]] == ["chapter-45", "chapter-46", "letter-of-paschasius"]
    # The title the print repeats after the Table of Chapters is in neither section.
    assert [p.text for p in out[1].paras] == ["I. How in the beginning."]
    assert [p.text for p in out[2].paras] == ["Chapter 1's text."]
    assert [s.work for s in out] == [None] * 48 + ["letter-of-paschasius"]


def test_a_passage_that_continues_joins_its_first_paragraph_to_the_last():
    paras = _book()
    k = paras.index("Chapter 2's text.")
    paras.insert(k + 1, "and runs on.")
    out = es.sections(_text(*paras, continues=k + 2))
    assert [p.text for p in out[3].paras] == ["Chapter 2's text. and runs on."]


def test_a_chapter_missed_stops_the_build():
    paras = _book()
    k = paras.index("CHAPTER XII")
    del paras[k:k + 2]
    with pytest.raises(ValueError, match="not the book's"):
        es.sections(_text(*paras))


@pytest.mark.skipif(not _FROZEN, reason="frozen OCR text not present")
def test_the_life_builds_whole_with_paschasius_credited():
    doc = es.build_document()
    assert (doc.author, doc.collection, doc.year) == ("Eugippius", "church-fathers", 511)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert len(labels) == 2 + es.CHAPTERS + 1
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    assert {p.work_key for p in doc.passages if p.chapter_label == "Letter of Paschasius"} \
        == {"letter-of-paschasius"}
    assert [(w.work_key, w.author, w.notes) for w in doc.works] == [
        ("letter-of-paschasius", es.PASCHASIUS, es.PASCHASIUS_NOTE)]
    text = "\n\n".join(p.content for p in doc.passages)
    # No running head, page number, note call or note leaks into the text.
    assert not re.search(r"\bEUGIPPIUS\b|THE LIFE OF SEVERINUS|TABLE OF CHAPTERS", text)
    assert not re.search(r"\d", text.replace("511", "")), re.findall(r".{20}\d.{20}", text)
    assert "Rodenberg" not in text and "Jordanes" not in text
    assert "THE LIFE OF SAINT SEVERINUS" not in text
    # Its quotation marks are closed up to their words and paired.
    assert not re.search(r"[\"']|“ | ”", text)
    for para in text.split("\n\n"):
        assert para.count("“") == para.count("”"), para
    # A passage the clean-up once filed with the notes (p. 45) is in its place.
    assert "Likewise many of other races, to which the fame of so great a miracle" in text
    assert "found to be the author of forged letters" in text


@pytest.mark.skipif(not _FROZEN, reason="frozen OCR text not present")
def test_the_text_has_not_failed_its_gate():
    # "pending" until Carter's sample check; then "pass".
    assert read_text(es.WORK)["gate"] in ("pass", "pending")
