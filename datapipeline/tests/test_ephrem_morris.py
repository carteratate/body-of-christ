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
    # A line the scans' OCR lost beside a side note: this one held the whole opening of a section.
    ("\n\n5. Wherefore, if He were to separate", " Wherefore, if He were to separate", "Rhythms and sections"),
    ("The right-minded [sons] turned", "The right-minded ^sons turned", "a slip on p. 141"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(morris.WORK))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        morris.rhythms(data)


def test_each_passage_has_its_own_reference_and_its_pages():
    faith, three = morris.build_documents()
    for d in (faith, three):
        assert len({p.reference for p in d.passages}) == len(d.passages)
    # Rhythm 2 ends at the foot of p. 112: Rhythm 3 opens the next page.
    pages = {p.reference.rsplit(", ", 1)[1]: p.metadata["pages"] for p in faith.passages}
    assert pages["Rhythm 2"] == ["110", "111", "112"]
    assert pages["Rhythm 80"] == ["360", "361"]


@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "morris-ephrem); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(morris.WORK)["gate"] == "pass"
