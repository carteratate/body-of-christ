"""The Didascalia Apostolorum (Connolly, 1929), 5.6a, and the reader of its typed text."""
import copy

import pytest

from ingest import didascalia
from ocr.ecw import read_ecw
from ocr.fixes import TEXTS_DIR, read_text

built = pytest.mark.skipif(not (TEXTS_DIR / f"{didascalia.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def test_the_reader_drops_page_numbers_references_and_stray_question_marks(tmp_path):
    page = tmp_path / "d.html"
    page.write_text(
        '<p class="MsoNormal">Before the text.</p>'
        '<p class="MsoNormal">[[2]] THE CATHOLIC DIDASCALIA</p>'
        '<p class="MsoNormal">[ii. 57] He said:? <i>Hast thou sin</i>[[4]]<i>ned? be silent</i> '
        '[Gen. 4.7]; and (p. 7) who? is? he</p>', encoding="utf-8")
    title, para = read_ecw(page, 2)
    assert title[:2] == ("THE CATHOLIC DIDASCALIA", ["2"])
    text, pages, italics = para
    assert text.startswith("[ii. 57] He said: Hast thou sin") and "Gen" not in text
    assert "(p. 7)" not in text and "[[" not in text
    assert pages == ["2", "4"]
    assert text[slice(*italics[0])].startswith("Hast thou sin")
    # A page with no number, or a wrong one, is placed by its opening words, or the read stops.
    assert read_ecw(page, 2, {"ned? be": "3"})[1][1] == ["2", "3"]
    with pytest.raises(ValueError, match="not found once"):
        read_ecw(page, 2, {"no such words": "3"})


def test_scripture_is_quoted_by_whole_words():
    # The typed page starts one run a letter late and breaks another at a stop.
    text = "it is said: Judge not, that ye be not judged ; and again he said"
    a, b, c = text.index("udge"), text.index(","), text.index("that")
    assert didascalia.scripture(text, [(a, b), (c, text.index(" ;") + 1)]) == (
        'it is said: "Judge not, that ye be not judged"; and again he said')


@built
def test_a_lost_paragraph_or_chapter_stops_the_build(monkeypatch):
    data = copy.deepcopy(read_text(didascalia.WORK))
    p = next(p for p in data["passages"] if "CHAPTER XII\n" in p["text"] or
             p["text"].endswith("CHAPTER XII"))
    p["text"] = p["text"].replace("CHAPTER XII", "", 1)
    with pytest.raises(ValueError, match="out of order"):
        didascalia.sections(data)
    data = copy.deepcopy(read_text(didascalia.WORK))
    data["passages"].pop(100)
    monkeypatch.setattr(didascalia, "read_text", lambda work: data)
    with pytest.raises(ValueError, match="paragraphs lost"):
        didascalia.build_documents()


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "connolly-didascalia); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(didascalia.WORK)["gate"] == "pass"
