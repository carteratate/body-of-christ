"""Adomnán's Life of St. Columba (Reeves, 1874), 5.6a."""
import copy

import pytest

from ingest import adomnan
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{adomnan.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@built
@pytest.mark.parametrize("old, new, stops", [
    ("CHAPTER XX. ", "", "where Chapter 20 is due"),
    ("CHAPTER XI.\n\n", "", "where Chapter 11 is due"),
    ("Of Cronan the Bishop.\n\n", "", "329 paragraphs and 16 inner titles"),
    ('"Ring the bell', "Ring the bell", "a quotation mark lost or misplaced on p. 12"),
    ("But it came to", "But it^came to", "a slip on p. 86"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(adomnan.WORK))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        adomnan.sections(data)


@built
def test_a_chapter_is_cited_by_book_and_number():
    doc, = adomnan.build_documents()
    boar, = [p for p in doc.passages if p.chapter_key == "life-of-columba/book-2/chapter-27"]
    assert boar.reference == "The Life of St. Columba, Book 2, Chapter 27"
    assert boar.content.startswith("How a Wild Boar was destroyed through his prayers.\n\nOn one occasion")


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "reeves-adomnan); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(adomnan.WORK)["gate"] == "pass"
