"""Chrysostom's Four Discourses on Lazarus, from Pearse's transcription checked against the
scan (5.6a part 3, `ingest/chrysostom_lazarus.py`)."""
from __future__ import annotations

import pytest

from ingest import chrysostom_lazarus as cl
from ocr.fixes import TEXTS_DIR, read_text


def _text(*paragraphs: str) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": cl.SCAN},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text}
                         for k, text in enumerate(paragraphs, 1)]}


def test_each_discourse_opens_at_its_first_section_and_the_printers_line_goes():
    data = _text("1. Yesterday, on the festival.", "2. And again.",
                 "1. Have you seen the rich man?", "1. Lazarus.",
                 "1. The fourth.", "Last words.", "THE END.")
    out = cl.discourses(data)
    assert [label for label, _, _ in out] == [
        "Discourse I", "Discourse II", "Discourse III", "Discourse IV"]
    assert out[0][1] == ["1. Yesterday, on the festival.", "2. And again."]
    assert out[3][1] == ["1. The fourth.", "Last words."]
    assert out[3][2] == ["5", "6"]


def test_a_discourse_missed_stops_the_build():
    with pytest.raises(ValueError, match="3 discourses"):
        cl.discourses(_text("1. One.", "1. Two.", "1. Three."))


@pytest.mark.skipif(not (TEXTS_DIR / f"{cl.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_four_discourses_build_with_the_catechisms_passage():
    doc = cl.build_document()
    assert (doc.author, doc.collection, doc.year) == ("John Chrysostom", "church-fathers", 386)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels == ["Discourse I", "Discourse II", "Discourse III", "Discourse IV"]
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    assert "THE END." not in text and "--" not in text
    # CCC 2446 cites Discourse II.
    robbery = [p for p in doc.passages
               if "This also is robbery—not to impart our good things to others" in p.content]
    assert [p.chapter_label for p in robbery] == ["Discourse II"]


@pytest.mark.skipif(not (TEXTS_DIR / f"{cl.WORK}.json").exists(),
                    reason="frozen OCR text not present")
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "chrysostom-lazarus); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(cl.WORK)["gate"] == "pass"
