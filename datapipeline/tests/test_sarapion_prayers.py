"""Bishop Sarapion's Prayer-Book (Wordsworth, 1923), 5.6a."""
import copy

import pytest

from ingest import sarapion_prayers as sarapion
from ocr.fixes import TEXTS_DIR, read_text

pytestmark = pytest.mark.skipif(not (TEXTS_DIR / f"{sarapion.WORK}.json").exists(),
                                reason="frozen OCR text not present")


@pytest.mark.parametrize("old, new, stops", [
    ("8. Prayer on behalf of those being baptized.", "", "prayer 9 where 8 is due"),
    ("We pray for all Rulers, may they have a peaceable life.\n\n", "", r"\(30, 47\), not \(30, 48\)"),
    ("the advent of thy beloved Son", "the advent (ἐπιδημία) of thy beloved Son", "a slip on p. 60"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(sarapion.WORK))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        sarapion.prayers(data)


@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "wordsworth-sarapion); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(sarapion.WORK)["gate"] == "pass"
