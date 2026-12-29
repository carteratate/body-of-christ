"""Egeria's Pilgrimage (McClure and Feltoe, 1919), 5.6a."""
import copy

import pytest

from ingest import egeria
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{egeria.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@built
@pytest.mark.parametrize("old, new, stops", [
    ("\n\nThe Bush", "", "where 'The Bush' is due"),
    ("2. Sext and None.\n\n", "", "part 1: 3 where 2 is due"),
    ("the holy mountain of God. And", "the holy mountain of God.1 And", "a slip on p. 1"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(egeria.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        egeria.sections(data)


@built
def test_the_services_are_cited_by_part_and_title():
    doc, = egeria.build_documents()
    creed = next(p for p in doc.passages if p.chapter_key == "pilgrimage/part-7/3")
    assert creed.reference == 'The Pilgrimage of Etheria, Baptism: "Traditio" of the Creed'
    assert doc.passages[0].reference.startswith("The Pilgrimage of Etheria, The Approach to Sinai")


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "mcclure-egeria); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(egeria.WORK)["gate"] == "pass"
