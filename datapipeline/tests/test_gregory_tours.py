"""Gregory of Tours's History of the Franks (Dalton, 1927), 5.6a."""
import copy

import pytest

from ingest import gregory_tours as tours
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{tours.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def _changed(old, new):
    data = copy.deepcopy(read_text(tours.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    return data


@built
@pytest.mark.parametrize("old, new, stops", [
    ("31. Of the baptism of Clovis.", "Of the baptism of Clovis.", "Chapter 32 where 31 is due"),
    ("Vigils.\n\n", "", "1155 paragraphs, not 1156"),
    ("Purposing to record the wars of kings", "purposing to record the wars of kings",
     "a paragraph cut short on p. 5"),
    ("out of the land of Egypt'? There", "out of the land of Egypt' There", "a slip on p. "),
])
def test_lost_or_cut_text_stops_the_build(old, new, stops):
    with pytest.raises(ValueError, match=stops):
        tours.sections(_changed(old, new))


@built
def test_the_history_is_cited_by_the_usual_chapter_numbers():
    doc, = tours.build_documents()
    by_chapter = {p.chapter_key: p for p in reversed(doc.passages)}
    # The print's "22 (31)": the baptism of Clovis is II, 31 everywhere else.
    baptism = by_chapter["history-of-the-franks/book-2/chapter-31"]
    assert baptism.reference.startswith("The History of the Franks, Book 2, Chapter 31")
    assert "Then the queen commanded the holy Remigius" in baptism.content
    assert doc.passages[0].reference == "The History of the Franks, Preface"
    # Book 1 ends on p. 30; the list of Book 2's chapters stands on pp. 31-34.
    assert [p for p in doc.passages if "/book-1/" in p.chapter_key][-1].metadata["pages"] == ["30"]


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "dalton-gregory-tours); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(tours.WORK)["gate"] == "pass"
