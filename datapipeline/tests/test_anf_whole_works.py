"""The ANF volumes' whole works (5.6a): what their cuts must not lose or misplace."""
import defusedxml.ElementTree as ET
import pytest

from ingest import anf_whole_works as W
from ingest.common import _block_text


def _p(text: str, cls: str = "BodyText"):
    return ET.fromstring(f'<p class="{cls}">{text}</p>')


def test_a_rubric_opens_the_words_after_it_and_thrice_closes_the_words_before():
    blocks = [_p("The People.", "Heading7"), _p("O Lord, have mercy."), _p("(Thrice.)", "Heading7"),
              _p("The Priest.", "Heading7"), _p("Glory to God."), _p("Dismissal.", "Heading7")]
    assert [" ".join(_block_text(b).split()) for b in W._rubrics(blocks)] == [
        "The People. O Lord, have mercy. (Thrice.)", "The Priest. Glory to God.", "Dismissal."]


def test_a_correction_that_no_longer_fits_its_text_stops_the_build(monkeypatch):
    work = W.WORKS[0]
    monkeypatch.setitem(W._FIXES, f"{work.file}#{work.div}", (("beard", "heard"),))
    div = ET.fromstring("<div2><p>often beard<note>beard</note></p></div2>")
    assert _block_text(W._corrected(work, div)[0]) == "often heard"
    with pytest.raises(ValueError, match="found 2 times"):
        W._corrected(work, ET.fromstring("<div2><p>beard, beard</p></div2>"))
