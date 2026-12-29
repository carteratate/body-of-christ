"""S. Basil's Address to Young Men (Padelford, 1902), 5.6a."""
import pytest

from ingest import basil_address as basil
from normalize.roman import to_roman
from ocr.fixes import TEXTS_DIR, read_text


def _data(sections):
    texts = [basil.TITLE.upper()] + [f"{to_roman(n)}. Section {n}." for n in sections]
    return {"metadata": {"scan_id": basil.SCAN}, "passages": [
        {"id": f"{i:04}", "text": t, "settings": [""], "pages": [str(100 + i)],
         "paragraph_pages": [str(100 + i)]} for i, t in enumerate(texts, 1)]}


@pytest.mark.parametrize("sections", [range(1, 10), [1, 2, 4, 3, 5, 6, 7, 8, 9, 10]])
def test_a_section_missing_or_misplaced_stops_the_build(sections):
    with pytest.raises(ValueError, match="missing or out of order"):
        basil.paragraphs(_data(sections))


built = pytest.mark.skipif(not (TEXTS_DIR / f"{basil.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@built
def test_the_text_is_whole():
    doc, = basil.build_documents()
    text = "\n\n".join(p.content for p in doc.passages)
    assert text.startswith("I. Many considerations, young men,")
    assert text.endswith("were you to shun these right counsels!")
    assert (doc.passages[0].metadata["pages"][0], doc.passages[-1].metadata["pages"][-1]) == (
        "101", "120")


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "padelford-basil-address); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(basil.WORK)["gate"] == "pass"
