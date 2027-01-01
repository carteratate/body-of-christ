"""Patrick's Confession and Letter (White, 1920), 5.6a."""
import copy

import pytest

from ingest import patrick
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{patrick.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@built
@pytest.mark.parametrize("old, new, stops", [
    ("\n\n17. And there verily", " And there verily", "section 18 where 17 is due"),
    ("Taberniæ.", "Taberniæ.1", "a slip on p. 31"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(patrick.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        patrick.sections(data)


@built
def test_each_writing_is_cited_by_its_sections():
    confession, letter = patrick.build_documents()
    assert confession.passages[0].reference == "The Confession of St. Patrick, §1–8"
    assert confession.passages[-1].content.endswith("And this is my confession before I die.")
    assert confession.passages[-1].metadata["pages"] == ["50", "51"]
    assert letter.passages[0].content.startswith("1. Patrick the sinner, unlearned verily")


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "white-patrick); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(patrick.WORK)["gate"] == "pass"
