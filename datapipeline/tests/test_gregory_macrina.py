"""Gregory of Nyssa's Life of St. Macrina (Clarke, 1916), 5.6a."""
import copy

import pytest

from ingest import gregory_macrina as macrina
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{macrina.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def _changed(old, new):
    data = copy.deepcopy(read_text(macrina.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    return data


@built
@pytest.mark.parametrize("old, new, stops", [
    ("The Story of a Scar\n\n", "", "'The All-Night Vigil: A Crowd of Visitors Arrives' where 'The Story of a Scar'"),
    ("Saddest of all in their grief", "saddest of all in their grief", "a paragraph cut short on p. 60"),
])
def test_a_lost_title_or_cut_paragraph_stops_the_build(old, new, stops):
    with pytest.raises(ValueError, match=stops):
        macrina.sections(_changed(old, new))


@built
def test_the_life_is_cited_by_its_titles():
    doc, = macrina.build_documents()
    prayer = next(p for p in doc.passages if p.chapter_key == "life-of-st-macrina/macrina-s-dying-prayer")
    assert prayer.reference.startswith("The Life of St. Macrina, Macrina's Dying Prayer")
    assert "Thou, O Lord, hast freed us from the fear of death." in prayer.content


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "clarke-gregory-macrina); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(macrina.WORK)["gate"] == "pass"
