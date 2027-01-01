"""Possidius's Life of St. Augustine (Weiskotten, 1919), 5.6a."""
import pytest

from ingest import possidius_augustine as possidius
from normalize.roman import to_roman
from ocr.fixes import TEXTS_DIR, read_text


def _data(chapters=range(1, 32), extra=()):
    texts = [possidius._PRINT_TITLE, "PREFACE", "The preface."]
    for n in chapters:
        texts += [f"CHAPTER {to_roman(n)}. Heading {n}", f"Text {n}.",
                  *(t for k, t in extra if k == n)]
    return {"metadata": {"scan_id": possidius.SCAN}, "passages": [
        {"id": f"{i:04}", "text": t, "settings": [""], "pages": [str(39 + 2 * i)],
         "paragraph_pages": [str(39 + 2 * i)]} for i, t in enumerate(texts)]}


def test_a_section_for_the_preface_and_each_chapter():
    doc, = possidius.build_documents(_data())
    assert len(doc.passages) == 32
    assert doc.passages[1].reference == "Life of St. Augustine, Chapter I, Heading 1"
    assert doc.passages[1].content == "Text 1."
    assert doc.passages[1].metadata["pages"] == ["47"]


def test_a_missing_chapter_stops_the_build():
    with pytest.raises(ValueError, match="out of order"):
        possidius.sections(_data([1, 3]))
    with pytest.raises(ValueError, match="30 chapters, not 31"):
        possidius.sections(_data(range(1, 31)))


def test_a_paragraph_the_print_runs_on_over_the_page_is_joined():
    out = possidius.sections(_data(extra=[(22, "His spoons only were silver, but.")]))
    assert out[22].paragraphs == ["Text 22. His spoons only were silver, but."]


built = pytest.mark.skipif(not (TEXTS_DIR / f"{possidius.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@pytest.fixture(scope="module")
def doc():
    return possidius.build_documents()[0]


@built
def test_the_text_is_whole(doc):
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Preface" and labels[31] == "Chapter XXXI, Death and burial"
    assert doc.passages[-1].content.endswith("in the world to come. Amen.")
    assert doc.passages[-1].metadata["pages"] == ["143", "145"]


@built
def test_the_letter_to_honoratus_is_augustines(doc):
    letter = [p for p in doc.passages if p.passage_author]
    assert {p.passage_author for p in letter} == {"Augustine"}
    assert {p.chapter_label[:12] for p in letter} == {"Chapter XXX,"}
    assert letter[0].content.startswith("2. But this advice, as you write,")
    first = doc.passages[letter[0].position - 1]
    assert "Augustine sends greeting in the Lord." in first.content


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "weiskotten-possidius-life); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(possidius.WORK)["gate"] == "pass"
