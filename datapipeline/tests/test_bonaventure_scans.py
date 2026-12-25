"""St. Bonaventure's Life of Saint Francis from its scanned edition (5.6c): the adapter,
`ingest/bonaventure_scans.py`. The last test reads the frozen text and skips without it."""
import dataclasses
import re

import pytest

from headings import problems
from ingest import bonaventure_scans as B, scan_text
from ocr.fixes import TEXTS_DIR

LF = B.LIFE_OF_ST_FRANCIS
SMALL = dataclasses.replace(
    LF, parts=(("life", "", 2), ("miracles", "Miracles after His Death", 1)))


def _data(*paragraphs, continues=()):
    return {"work": LF.work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _life():
    return _data(
        ["PROLOGUE", "1. The grace of God our Saviour hath in these latter days appeared."],
        ["HERE BEGINNETH THE LIFE OF THE BLESSED FRANCIS", "CHAPTER I",
         "OF HIS MANNER OF LIFE IN THE SECULAR STATE",
         "1. There was a man in the city of Assisi,1 by name Francis, whose mem-"],
        ["ory is blessed.", "CHAPTER II", "OF HIS PERFECT CONVERSION UNTO GOD",
         '1. He said, " Lord, what wilt Thou have me to do ? "',
         "HERE ENDETH THE LIFE OF THE BLESSED FRANCIS"],
        ["HERE BEGINNETH THE NARRATION OF CERTAIN MIRACLES WROUGHT AFTER HIS DEATH",
         "I. First, concerning the powers of the sacred Stigmata.",
         "1. To the honour and glory of Almighty God."],
        continues={3})


def test_the_prologue_and_the_chapters_of_both_parts_make_the_sections():
    trace = []
    sections = B.sections(SMALL, _life(), trace)
    assert [(s.key, s.label) for s in sections] == [
        ("prologue", "Prologue"),
        ("life/chapter-1", "Chapter I: Of His Manner of Life in the Secular State"),
        ("life/chapter-2", "Chapter II: Of His Perfect Conversion Unto God"),
        ("miracles/chapter-1", "Miracles after His Death, Chapter I: First, concerning the "
                               "powers of the sacred Stigmata")]
    prologue, first, second, miracles = sections
    assert prologue.heads == {"Prologue": 1}
    # The line opening a part is a level-1 heading of its first chapter; the chapter's
    # number and title are level 2, a title in capitals in title case.
    assert first.heads == {"Here Beginneth the Life of the Blessed Francis": 1,
                           "Chapter I": 2,
                           "Of His Manner of Life in the Secular State": 2}
    # The note call comes off; a word broken across passages is joined.
    assert first.paragraphs[-1] == ("1. There was a man in the city of Assisi, by name "
                                    "Francis, whose memory is blessed.")
    # Double marks close up; the line closing the Life stays as text.
    assert second.paragraphs[-2] == '1. He said, "Lord, what wilt Thou have me to do ?"'
    assert second.paragraphs[-1] == "Here Endeth the Life of the Blessed Francis"
    assert "Here Endeth the Life of the Blessed Francis" not in second.heads
    # A chapter of the Miracles: its numeral and title in one line.
    assert miracles.heads["Chapter I"] == 2
    assert miracles.paragraphs[-1] == "1. To the honour and glory of Almighty God."


def test_a_chapter_out_of_order_is_refused():
    data = _data(["PROLOGUE", "Text."],
                 ["HERE BEGINNETH THE LIFE OF THE BLESSED FRANCIS", "CHAPTER II", "Title",
                  "1. Text."])
    with pytest.raises(ValueError, match="after chapter 0"):
        B.sections(SMALL, data)


@pytest.mark.parametrize("ocr, clean", [
    ("the Curia 1 and", "the Curia and"),
    ("the Curia,1 and", "the Curia, and"),
    ("1. There was a man", "1. There was a man"),
    ("a company of more than 5,000 Brethren", "a company of more than 5,000 Brethren"),
])
def test_note_calls_come_off(ocr, clean):
    assert B.strip_calls(ocr) == clean


@pytest.mark.parametrize("ocr, clean", [
    ('saying: " Thou mislikest us, a fool, and simple, " and thus',
     'saying: "Thou mislikest us, a fool, and simple," and thus'),
    ("say ' Our Father, Which art", "say 'Our Father, Which art"),
    ('name,—" the least,"—in', 'name,—"the least,"—in'),
    ("the Lord's covenant", "the Lord's covenant"),
    ('" To the rich man or the poor? " And when', '"To the rich man or the poor?" And when'),
    ('" This," saith he, " is what I desire"', '"This," saith he, "is what I desire"'),
    ("for righteousness' sake", "for righteousness' sake"),
])
def test_quotation_marks_close_up_by_what_stands_beside_them(ocr, clean):
    assert B.close_up(ocr) == clean


def test_the_check_page_shows_the_build(monkeypatch):
    monkeypatch.setattr(B, "WORKS", (SMALL,))
    view = B.reader_view(_life(), "0003")
    assert view[0] == ("1. There was a man in the city of Assisi, by name Francis, whose "
                       "memory is blessed.", "text")


@pytest.mark.skipif(not (TEXTS_DIR / f"{LF.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_life_builds_from_its_checked_text():
    doc = B.build_document(LF)
    assert doc.author == "Bonaventure" and doc.date_display == "1260 to 1263"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Prologue" and len(labels) == 26
    assert labels[1].startswith("Chapter I: Of His Manner of Life")
    assert labels[-1].startswith("Miracles after His Death, Chapter X: Of certain other")
    text = "\n\n".join(p.content for p in doc.passages)
    assert not scan_text.LONE_CALL.search(text) and "Digitized" not in text
    assert "more than 5,000 Brethren" in text
    # No quotation mark is left set off by spaces, and none faces the wrong way where a
    # quotation resumes after "saith he," ("saith he," is" for "saith he, "is").
    assert not re.search(r' " |\b(?:saith|said|say) \w+(?: \w+)*," [a-z]', text)
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡")), p.anchor
