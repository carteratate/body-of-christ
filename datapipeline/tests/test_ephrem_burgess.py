"""Ephrem's Select Metrical Hymns and Homilies (Burgess, 1853), 5.6a."""
import copy

import pytest

from ingest import ephrem_burgess as burgess
from ocr.fixes import TEXTS_DIR, read_text
from ocr.typed import read_collated

built = pytest.mark.skipif(not (TEXTS_DIR / f"{burgess.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def test_the_verse_reader_keeps_a_strophes_lines(tmp_path):
    page = tmp_path / "text.txt"
    page.write_text("[[2]] I fear to weep,\nBecause I am\n[[3]] instructed\n", encoding="utf-8")
    assert [p.text for p in read_collated(page, verse=True)] == ["I fear to weep,\nBecause I am\ninstructed"]
    assert [p.text for p in read_collated(page)] == ["I fear to weep, Because I am instructed"]


@built
@pytest.mark.parametrize("old, new, stops", [
    ("II. On the Death of Children.\n\n", "", "a strophe of one line on p. 4"),
    ("Whom grace fashioned\n", "", "Select Metrical Hymns: pieces, strophes and lines"),
    ("Whom grace fashioned", "Whom grace^ fashioned", "a slip on p. 1"),
])
def test_lost_text_or_a_slip_stops_the_build(old, new, stops):
    data = copy.deepcopy(read_text(burgess.WORK))
    passage = next(p for p in data["passages"] if old in p["text"])
    passage["text"] = passage["text"].replace(old, new, 1)
    with pytest.raises(ValueError, match=stops):
        burgess.sections(data)


@built
def test_only_the_doubtful_hymns_are_set_apart_as_disputed():
    hymns, homilies = burgess.build_documents()
    keys = {p.chapter_key.split("/")[-1]: p.work_key for p in hymns.passages}
    assert (keys["hymn-34"], keys["hymn-35"]) == ("hymns-1-34", "hymn-35")
    assert not homilies.works and not any(p.work_key for p in homilies.passages)
    assert hymns.passages[0].content.startswith(
        "On the Death of a Child.\n\nMotives for restraining sorrow.\n\nOh my Son, tenderly beloved!\nWhom grace")


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "burgess-ephrem); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(burgess.WORK)["gate"] == "pass"
