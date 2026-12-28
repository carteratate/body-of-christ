"""Bishop Sarapion's Prayer-Book (Wordsworth, 1923), 5.6a."""
import copy

import pytest

from ingest import sarapion_prayers as sarapion
from ocr.fixes import TEXTS_DIR, read_text

pytestmark = pytest.mark.skipif(not (TEXTS_DIR / f"{sarapion.WORK}.json").exists(),
                                reason="frozen OCR text not present")


@pytest.mark.parametrize("old, new, stops", [
    ("8. Prayer on behalf of those being baptized.", "", "prayer 9 where 8 is due"),
    ("We pray for all Rulers, may they have a peaceable life.\n\n", "", r"\(30, 47, "),
    ("[OPENING COLLECT.]\n\n", "", "prayers, paragraphs and headings"),
    ("[THE HAND-WASHING AND THE PEACE?]", "[THE HAND-WASHING AND THE PEACE ?]", "at a prayer's end"),
    ("the advent of thy beloved Son", "the advent (ἐπιδημία) of thy beloved Son", "a slip on p. 60"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(sarapion.WORK))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        sarapion.prayers(data)


def test_a_heading_goes_with_its_prayer_and_a_page_ends_where_its_text_does():
    [document] = sarapion.build_documents()
    prayer = {p.reference.split("Prayer ")[1]: p for p in document.passages}
    assert prayer["6"].content.endswith("[DISMISSAL OF THE FAITHFUL.]")
    assert prayer["7"].content.startswith("II. (7—11) BAPTISMAL PRAYERS.\n\n7. Sanctification of Waters.")
    assert [prayer[n].metadata["pages"] for n in ("1 (part 2 of 2)", "15", "27")] == [
        ["63", "64"], ["74", "75", "76"], ["89", "90", "91"]]


@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "wordsworth-sarapion); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(sarapion.WORK)["gate"] == "pass"
