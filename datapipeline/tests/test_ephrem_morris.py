"""Ephrem's Rhythms on the Faith (Morris, 1847), 5.6a."""
import copy

import pytest

from ingest import ephrem_morris as morris
from ocr.fixes import TEXTS_DIR, read_text

pytestmark = pytest.mark.skipif(not (TEXTS_DIR / f"{morris.WORK}.json").exists(),
                                reason="frozen OCR text not present")


@pytest.mark.parametrize("old, new, stops", [
    ("RHYTHM THE SECOND.\n\n", "", "'RHYTHM THE THIRD.' where 'RHYTHM THE SECOND.' is due"),
    ("\n\n2. ", " ", r"Rhythm 7: sections \[1, 3, 4\]"),
    ("The right-minded [sons] turned", "The right-minded ^sons turned", "a slip on p. 141"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(morris.WORK))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        morris.rhythms(data)


@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "morris-ephrem); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(morris.WORK)["gate"] == "pass"
