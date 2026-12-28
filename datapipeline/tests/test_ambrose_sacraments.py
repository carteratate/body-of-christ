"""De Sacramentis (Thompson, 1919), 5.6a."""
import copy

import pytest

from ingest import ambrose_sacraments as sacraments
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{sacraments.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@built
def test_every_paragraph_stands_in_its_chapter():
    # The Catechism cites the work by book, chapter and paragraph.
    doc, = sacraments.build_documents()
    where = {(s.book, n): s.chapter for s in sacraments.sections(read_text(sacraments.WORK))
             for n in (int(t.split(".")[0]) for t in s.paragraphs)}
    assert [where[k] for k in ((1, 1), (2, 20), (4, 7), (4, 14), (5, 7), (5, 24), (6, 26))] == [
        1, 7, 2, 4, 2, 4, 5]
    text = "\n\n".join(p.content for p in doc.passages)
    # A paragraph cut by a passage's end is whole again.
    assert "ought always to have a remedy." in text
    assert "it is poured for remission of sins, I ought always to receive it" in text
    assert "if we show his death, we show remission of sins." in text
    # The Canon's speech runs over two paragraphs, its marks still paired.
    assert "'saying, Take, and drink ye all of this; for this is my blood.'\"" in text


@built
@pytest.mark.parametrize("find", ["12. What stands out", "CHAPTER VI", "BOOK III"])
def test_a_lost_number_or_heading_stops_the_build(find):
    data = copy.deepcopy(read_text(sacraments.WORK))
    p = next(p for p in data["passages"] if find in p["text"])
    p["text"] = p["text"].replace(find, "", 1)
    with pytest.raises(ValueError, match="out of order|out of place|ends at"):
        sacraments.sections(data)


def test_quotation_marks_the_scan_spaced_are_paired():
    assert sacraments.clean('of "faithful "is given; " our father Abraham," he') == (
        'of "faithful" is given; "our father Abraham," he')
    with pytest.raises(ValueError, match="without its pair"):
        sacraments.cleaned(['one "two', "three"])


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "thompson-de-sacramentis); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(sacraments.WORK)["gate"] == "pass"
