"""Gregory the Great's Dialogues (P. W., 1608, ed. Gardner, 1911), 5.6a."""
import copy

import pytest

from ingest import gregory_dialogues as dialogues
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{dialogues.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def _changed(old, new):
    data = copy.deepcopy(read_text(dialogues.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    return data


@built
@pytest.mark.parametrize("old, new, stops", [
    ("Chapter Thirty-nine: whether there be any fire", "Whether there be any fire",
     "Chapter Forty where 39 is due"),
    ("\n\nThe Third Book", "", "Chapter One where 39 is due"),
    ("PETER. It is most true that you say.\n\n", "", "639 paragraphs, not 640"),
    ("by prayer he obtained at God's hands", "by prayer he obtained at God s hands", "a slip on p. "),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    with pytest.raises(ValueError, match=stops):
        dialogues.sections(_changed(old, new))


@built
def test_the_dialogues_are_cited_by_book_and_chapter():
    doc, = dialogues.build_documents()
    by_chapter = {p.chapter_key: p for p in reversed(doc.passages)}
    # The third book opens with a prologue, which the transcription sets before its first page.
    assert by_chapter["dialogues/book-3/prologue"].content.startswith("Being careful to entreat")
    purgatory = by_chapter["dialogues/book-4/chapter-39"]
    assert purgatory.reference.startswith("The Dialogues of St. Gregory the Great, Book 4, Chapter 39")
    assert purgatory.metadata["pages"][0] == "232"
    # Book 1 ends on p. 48; Book 2's title page is p. 51.
    assert [p for p in doc.passages if "/book-1/" in p.chapter_key][-1].metadata["pages"] == ["47", "48"]


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "gardner-gregory-dialogues); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(dialogues.WORK)["gate"] == "pass"
