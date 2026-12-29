"""Optatus of Milevis, Against the Donatists (Vassall-Phillips, 1917), 5.6a."""
import copy

import pytest

from ingest import optatus_donatists as optatus
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{optatus.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def _changed(old, new):
    data = copy.deepcopy(read_text(optatus.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    return data


@built
@pytest.mark.parametrize("old, new, stops", [
    ("\n\nIII. The Succession of Bishops of Rome.", "", "Book 2: Chapter IV where 3 is due"),
    ("Peace has been given to all Christians.\n\n", "Peace has been given to all Christians. ", "1158 paragraphs, not 1159"),
    ("One Faith, most honoured brethren", "One Faith,most honoured brethren", "a slip on p. 1"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    with pytest.raises(ValueError, match=stops):
        optatus.sections(_changed(old, new))


@built
def test_the_work_is_cited_by_book_and_chapter():
    doc, = optatus.build_documents()
    rome = next(p for p in doc.passages if p.chapter_key == "against-the-donatists/book-2/chapter-3")
    assert rome.reference.startswith("Against the Donatists, Book 2, Chapter 3")
    # The transcription has "Aries", a real word no comparison reported.
    assert any("Marinus of Arles" in p.content for p in doc.passages)
    # The summary at the head of a book is the translator's, not the work's text.
    assert not any("Who were the Betrayers at the Time" in p.content for p in doc.passages)


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "vassall-phillips-optatus); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(optatus.WORK)["gate"] == "pass"
