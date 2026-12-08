"""NPNF1-10's Homilies LIII, LIV, LVIII and LXXIX put back in their places: CCEL lost the
pages where they begin, and the Toronto scan supplies them (5.6a part 3, `ingest/npnf110.py`)."""
from __future__ import annotations

import os

import pytest

from ingest import npnf110 as N
from ocr.fixes import TEXTS_DIR, read_text

_SRC = os.path.join(os.path.dirname(__file__), "..", "sources", "church-fathers", "npnf110.xml")


def test_straight_quotation_marks_are_set_curly_in_pairs():
    assert N._curly('He said, " Send away the multitude, " but') \
        == "He said, “Send away the multitude,” but"
    assert N._curly("the Lord's 'little ones'") == "the Lord’s ‘little ones’"
    # An unpaired mark (a quotation running on) is read by its place.
    assert N._curly('"Blessed are ye') == "“Blessed are ye"
    assert N._curly('the kingdom." And') == "the kingdom.” And"


def test_a_passage_the_proofread_marks_continuing_runs_on_from_the_one_before():
    data = {"metadata": {"text_source": "ocr", "scan_id": N.SCAN}, "passages": [
        {"id": "u-01", "pages": ["1"], "leaves": [1], "text": "First.\n\nIt runs"},
        {"id": "u-02", "pages": ["2"], "leaves": [2], "text": "on here.\n\nNext.",
         "continues": True}]}
    assert N.units(data) == {"u": ["First.", "It runs on here.", "Next."]}


def test_the_scan_text_is_found_where_ccels_resumes():
    assert N._until(["a b", "c revealed to Peter, d"], "revealed to Peter") == (["a b"], "c")
    assert N._after(["a b", "x want of faith; y z", "w"], "want of faith;") == ("y z", ["w"])
    with pytest.raises(ValueError):
        N._until(["a"], "the other sheep")


@pytest.mark.skipif(not os.path.exists(_SRC) or not (TEXTS_DIR / f"{N.GAPS_WORK}.json").exists(),
                    reason="needs the gitignored sources and the frozen OCR texts")
def test_each_homily_stands_in_its_place_and_no_text_is_held_twice():
    from ingest.church_fathers import build_documents
    [doc] = build_documents(_SRC)
    by_key: dict[str, list] = {}
    for p in doc.passages:
        by_key.setdefault(p.chapter_key, []).append(p)
    # Each homily CCEL ran on under the one before ends with its own doxology, and each
    # restored one opens with its reading, marked as its epigraph.
    for key in ("iii.LII", "iii.homily-LIII", "iii.homily-LIV", "iii.LV", "iii.homily-LVIII",
                "iii.LXXV", "iii.homily-LXXIX"):
        assert by_key[key][-1].content.endswith("world without end. Amen."), key
    for number in ("LIII", "LIV", "LVIII", "LXXIX"):
        first = by_key[N.chapter_key(number)][0]
        [mark] = first.metadata["headings"]
        assert mark["role"] == "epigraph" and first.content.startswith("“")
    assert by_key["iii.homily-LIV"][0].chapter_label == "Homily LIV · Matt. XVI. 13"
    # No paragraph of these homilies is held twice (CCEL's run-on copy and the scan's).
    mine = ("iii.LII", "iii.LV", "iii.LXXV", "iii.homily-")
    paras = [q for p in doc.passages if p.chapter_key.startswith(mine)
             for q in p.content.split("\n\n") if len(q) > 80]
    assert len(paras) == len(set(paras))
    # The scan's text carries the OCR label, CCEL's alone does not.
    assert (by_key["iii.LII"][0].metadata or {}).get("text_source") != "ocr"
    assert by_key["iii.LII"][-1].metadata["text_source"] == "ocr"
    # The notes spliced from two pages are gone; the ones that belong stay.
    text = "\n".join(p.content for p in doc.passages)
    assert "θλω" not in text and "κατ τν" not in text


@pytest.mark.skipif(not (TEXTS_DIR / f"{N.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_four_homilies_text_passed_its_gate():
    assert read_text(N.WORK)["gate"] == "pass"     # Carter's check, 8 Dec 2026: 20 of 20


@pytest.mark.skipif(not (TEXTS_DIR / f"{N.GAPS_WORK}.json").exists(),
                    reason="frozen OCR text not present")
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "npnf110-matthew-gaps); drop this mark when the text is refrozen at pass")
def test_the_lost_pages_text_passed_its_gate():
    assert read_text(N.GAPS_WORK)["gate"] == "pass"
