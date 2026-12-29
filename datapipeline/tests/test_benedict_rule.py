"""The Rule of St. Benedict (Hunter Blair, 1906), 5.6a."""
import copy

import pytest

from ingest import benedict_rule as rule
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{rule.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def _changed(old, new):
    data = copy.deepcopy(read_text(rule.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    return data


@built
@pytest.mark.parametrize("old, new, stops", [
    ("III. Of calling", "Of calling", "Chapter 4 where 3 is due"),
    ("72. And never to despair of the mercy of God.", "", "272 paragraphs, not 273"),
    (" our true king.", " our true king,\n\n", "a paragraph cut short on p. 3"),
    ("16. To visit the sick.", "17. To visit the sick.", "out of order"),
])
def test_lost_or_cut_text_stops_the_build(old, new, stops):
    with pytest.raises(ValueError, match=stops):
        rule.sections(_changed(old, new))


@built
def test_the_rule_is_cited_by_its_chapters():
    doc, = rule.build_documents()
    assert doc.passages[0].reference == "The Rule of St. Benedict, Prologue (part 1 of 3)"
    assert doc.passages[-1].chapter_label.startswith("Chapter 73, ")
    assert doc.passages[-1].metadata["pages"][-1] == "193"


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "hunter-blair-benedict-rule); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(rule.WORK)["gate"] == "pass"
