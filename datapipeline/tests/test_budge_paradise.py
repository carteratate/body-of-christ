"""Budge's Paradise of the Holy Fathers (1907), 5.6a."""
import copy

import pytest

from ingest import budge_paradise as budge
from ocr.fixes import TEXTS_DIR, read_text

pytestmark = pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w, _ in budge.VOLUMES.values()),
                                reason="frozen OCR text not present")


@pytest.mark.parametrize("volume, old, new, stops", [
    (2, "\n\n42. Abba Poemen said", " Abba Poemen said", r"\[\[42\], \[\]\]"),
    (2, "wherein dwelt a savage panther", "wherein dwelt\n\na savage panther", "a paragraph cut short on p. 52"),
    (1, "Chapter xx. Of a certain Holy Virgin\n\n", "", "chapter xxi after 19"),
    # The heading's OCR once took this paragraph's opening with it.
    (1, "\n\nNOW before we bring this history to a close", " NOW before we bring this history to a close",
     "The Asketikon.*chapters and paragraphs"),
    (1, "one Pithyrion, who", "one Pithyrion , who", "a slip on p. 374"),
])
def test_lost_text_or_a_slip_stops_the_build(volume, old, new, stops):
    data = copy.deepcopy(read_text(budge.VOLUMES[volume][0]))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        budge.chapters(volume, data)


def test_what_the_corpus_has_elsewhere_is_left_out_and_every_passage_has_its_own_reference():
    sayings, histories, asketikon, monks = budge.build_documents()
    for d in (sayings, histories, asketikon, monks):
        assert len({p.reference for p in d.passages}) == len(d.passages)
    assert not {"Chapter i", "Chapter ii", "Chapter xiv", "Chapter xv"} & {
        p.chapter_label.split(".")[0] for p in histories.passages}
    assert not any("Palladius" in p.content and "my beloved brother" in p.content for p in asketikon.passages)
    # A question is never cut off from its answer.
    assert not any(p.content.rsplit("\n\n", 1)[-1].split(". ", 1)[-1].startswith("B. ") for p in sayings.passages)


@pytest.mark.xfail(strict=True, reason="the samples wait for Carter's check (ocr serve "
                   "budge-paradise-1, budge-paradise-2); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert all(read_text(w)["gate"] == "pass" for w, _ in budge.VOLUMES.values())
