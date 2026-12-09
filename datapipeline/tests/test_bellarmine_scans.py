"""St. Robert Bellarmine's spiritual works from scanned editions (5.6c): the adapter,
`ingest/bellarmine_scans.py`. The last test reads the frozen text and skips without it."""
import dataclasses

import pytest

from headings import problems
from ingest import bellarmine_scans as B
from ocr.fixes import TEXTS_DIR

ADW = B.ART_OF_DYING_WELL
SMALL = dataclasses.replace(ADW, chapters=(2,))


def _data(*paragraphs, continues=()):
    return {"work": ADW.work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _work():
    return _data(
        ["PREFACE OF BELLARMINE.", "Being now free from public business, I gave myself."],
        ["CHAPTER I.", "HE WHO DESIRES TO DIE WELL, MUST LIVE WELL",
         'Thus St. Paul speaketh: " You must needs go out of this world,"* (chap. v. 10.) '
         'and con-'],
        ["tinueth.", "CHAPTER II", "THE SECOND PRECEPT, WHICH IS, TO DIE TO THE WORLD.",
         "Let us now hear how St. James speaks."],
        continues={3})


def test_the_preface_and_the_chapters_make_the_sections():
    sections = B.sections(SMALL, _work())
    assert [(s.key, s.label) for s in sections] == [
        ("preface", "Preface"),
        ("chapter-1", "Chapter I: He Who Desires to Die Well, Must Live Well"),
        ("chapter-2", "Chapter II: The Second Precept, Which Is, to Die to the World")]
    preface, first, second = sections
    assert preface.heads == {"Preface": 1}
    assert first.heads == {"Chapter I": 1,
                           "He Who Desires to Die Well, Must Live Well": 2}
    # The call mark comes off, the reference in brackets stays, quotation marks close up,
    # and a word broken across passages is joined.
    assert first.paragraphs[-1] == ('Thus St. Paul speaketh: "You must needs go out of this '
                                    'world," (chap. v. 10.) and continueth.')
    # A chapter line printed without its stop is read the same.
    assert second.heads["Chapter II"] == 1


@pytest.mark.parametrize("ocr, clean", [
    ('" Charity," as says the words of the apostle; " If I should have all faith"',
     '"Charity," as says the words of the apostle; "If I should have all faith"'),
    ('" I am," saith he, " the way"', '"I am," saith he, "the way"'),
    ('" Whosoever shall say, it shall be done unto him: " of which faith',
     '"Whosoever shall say, it shall be done unto him:" of which faith'),
    # A mark before a dash or a closing bracket closes, so the next spaced one opens.
    ('" ye shall not be overcome" — to restrain the enemy: " and I will be"',
     '"ye shall not be overcome"—to restrain the enemy: "and I will be"'),
    ('the glory " revealed in us;") but which is a " fountain of living water,"',
     'the glory "revealed in us;") but which is a "fountain of living water,"'),
])
def test_quotation_marks_close_up(ocr, clean):
    assert B._close_up(ocr) == clean


@pytest.mark.parametrize("ocr, clean", [
    ("to die is gain......having a desire", "to die is gain … having a desire"),
    ("risen upon us. ......What hath pride", "risen upon us. … What hath pride"),
    ("a trumpet before thee, &c.......... Let not", "a trumpet before thee, &c. … Let not"),
])
def test_a_row_of_dots_stays_an_omission(ocr, clean):
    assert B.clean_text(B._text(ocr)) == clean


def test_a_chapter_out_of_order_is_refused():
    data = _data(["PREFACE OF BELLARMINE.", "Text."], ["CHAPTER II.", "TITLE", "Text."])
    with pytest.raises(ValueError, match="chapter 0"):
        B.sections(SMALL, data)


@pytest.mark.skipif(not (TEXTS_DIR / f"{ADW.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_art_of_dying_well_builds_from_its_checked_text():
    doc = B.build_document(ADW)
    assert doc.author == "Robert Bellarmine"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Preface" and len(labels) == 17
    assert labels[-1].startswith("Chapter XVI: The Sixteenth Precept")
    text = "\n\n".join(p.content for p in doc.passages)
    assert " \" " not in text and "(chap. iv. 4.)" in text
    assert "PRINTERS" not in text and 'apostle; "If I should' in text
    assert "&c. … Murders" in text
    assert all(page for p in doc.passages for page in p.metadata["pages"])
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡")), p.anchor


EH = B.ETERNAL_HAPPINESS


def test_a_work_in_books_keys_its_chapters_by_book():
    data = {"work": EH.work, "metadata": {"scan_id": "scan"}, "passages": [
        {"id": "0001", "pages": ["v"],
         "text": "PREFACE\n\nLast year, for my own use.\n\nBELLARMINE."},
        {"id": "0002", "pages": ["1"], "text": "\n\n".join([
            "THE KINGDOM OF GOD, OR THE ETERNAL HAPPINESS OF THE SAINTS.", "BOOK I.",
            "CHAPTER I.", "THE EXTENT OF THE KINGDOM OF GOD.", "The kingdom of God is wide."])},
        {"id": "0003", "pages": ["51"], "text": "\n\n".join([
            "THE ETERNAL HAPPINESS OF THE SAINTS,", "BOOK II.", "CHAPTER I.",
            "ON THE BEAUTY OF THE CITY OF GOD.", "Glorious things are said of thee."])}]}
    trace = []
    sections = B.sections(dataclasses.replace(EH, chapters=(1, 1)), data, trace)
    assert [(s.key, s.label) for s in sections] == [
        ("preface", "Preface"),
        ("book-1/chapter-1", "Book I, Chapter I: The Extent of the Kingdom of God"),
        ("book-2/chapter-1", "Book II, Chapter I: On the Beauty of the City of God")]
    assert sections[2].heads == {"Book II": 1, "Chapter I": 2,
                                 "On the Beauty of the City of God": 2}
    assert [t for _, t, role in trace if role == "dropped"] == [
        "THE KINGDOM OF GOD, OR THE ETERNAL HAPPINESS OF THE SAINTS.",
        "THE ETERNAL HAPPINESS OF THE SAINTS,"]


@pytest.mark.skipif(not (TEXTS_DIR / f"{EH.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_eternal_happiness_builds_from_its_checked_text():
    doc = B.build_document(EH)
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Preface" and len(labels) == 57
    assert labels[-1] == "Book V, Chapter VIII: On the Crown"
    text = "\n\n".join(p.content for p in doc.passages)
    assert " \" " not in text and "THE ETERNAL HAPPINESS" not in text
    assert "LAUS DEO" not in text and "PRINTERS" not in text
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡")), p.anchor
