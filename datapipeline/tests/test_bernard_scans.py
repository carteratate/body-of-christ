"""St. Bernard's treatises from scanned editions (5.6c): the adapter, `ingest/bernard_scans.py`.
The last test reads the frozen text and skips without it."""
import dataclasses

import pytest

from headings import problems
from ingest import bernard_scans as B, scan_text
from ocr.fixes import TEXTS_DIR

OC = B.ON_CONSIDERATION


def _data(*paragraphs, continues=()):
    """A frozen text of one passage per paragraph group."""
    return {"work": OC.work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _two_books():
    return _data(
        ["PROLOGUE", "I AM thinking, Most Holy Father, of writing something."],
        ["BOOK I", "[St. Bernard shows how unhappy a Pope must be.]", "CHAPTER I",
         "St. Bernard sympathizes with the Pope in his many cares",
         "1. Well, then, where shall I begin? Share,1 I say, for I take it that you have con-"],
        ["descension enough.", "CHAPTER II", "The strength of evil custom",
         "2. I say ' I sorrow ', since the Apostle saith, ' Who is weak ? '"],
        ["BOOK II", "[Eugenius had delegated to St. Bernard the office of preaching",
         "He next points out the four subjects.]", "CHAPTER I",
         "St. Bernard apologizes", "1. The Pope's own words."],
        continues={3})


def test_the_prologue_and_the_chapters_make_the_sections():
    trace = []
    sections = B.sections(dataclasses.replace(OC, books=2), _two_books(), trace)
    assert [(s.key, s.label) for s in sections] == [
        ("prologue", "Prologue"),
        ("book-1/chapter-1", "Book I, Chapter I: St. Bernard sympathizes with the Pope in his "
                             "many cares"),
        ("book-1/chapter-2", "Book I, Chapter II: The strength of evil custom"),
        ("book-2/chapter-1", "Book II, Chapter I: St. Bernard apologizes")]
    prologue, first, second, third = sections
    assert prologue.heads == {"Prologue": 1}
    # A Book's heading goes into its first chapter; the chapter's number and title are
    # level 2.
    assert first.heads == {"BOOK I": 1, "CHAPTER I": 2,
                           "St. Bernard sympathizes with the Pope in his many cares": 2}
    # The note call comes off; a word broken across passages is joined.
    assert first.paragraphs[-1] == ("1. Well, then, where shall I begin? Share, I say, for I "
                                    "take it that you have condescension enough.")
    # Spaced single marks are closed up to what they enclose.
    assert second.paragraphs[-1] == "2. I say 'I sorrow', since the Apostle saith, 'Who is weak ?'"
    # The translator's summary is left out, though the OCR split it.
    dropped = [text for _, text, role in trace if role == "dropped"]
    assert dropped == ["[St. Bernard shows how unhappy a Pope must be.]",
                       "[Eugenius had delegated to St. Bernard the office of preaching",
                       "He next points out the four subjects.]"]
    assert third.paragraphs[-1] == "1. The Pope's own words."


def test_a_chapter_out_of_order_is_refused():
    data = _data(["PROLOGUE", "Text."], ["BOOK I", "CHAPTER II", "Title", "1. Text."])
    with pytest.raises(ValueError, match="after Book 1, chapter 0"):
        B.sections(dataclasses.replace(OC, books=1), data)


@pytest.mark.parametrize("ocr, clean", [
    ("said ' I sorrow ', since", "said 'I sorrow', since"),
    ("Consider ' height ' as, ' depth '.", "Consider 'height' as, 'depth'."),
    ("St. Peter's chair and the Saints' lives", "St. Peter's chair and the Saints' lives"),
    ("to everybody '; it will", "to everybody'; it will"),
    ("the usual answer is—' We don't care", "the usual answer is—'We don't care"),
    ('reduced to " forms ", for', 'reduced to "forms", for'),
    ("is ' economical ' — that of the steward", "is 'economical'—that of the steward"),
])
def test_single_marks_close_up(ocr, clean):
    assert B._close_up(ocr) == clean


@pytest.mark.parametrize("ocr, clean", [
    ("cut you down? 2 ' The children", "cut you down? ' The children"),
    ("the abyss 3 of His judgements", "the abyss of His judgements"),
    ("a den of robbers 1; do you", "a den of robbers; do you"),
    ("through Jesus Christ.' 6", "through Jesus Christ.'"),
    ("the comprehension of the Saints,1 and", "the comprehension of the Saints, and"),
    # A section's number opens its paragraph and stays.
    ("1. Well, then, where shall I begin?", "1. Well, then, where shall I begin?"),
    # A closing mark after a comma, and an apostrophe, are not calls.
    ("' to the birth,' saith the prophet", "' to the birth,' saith the prophet"),
    ("We don't care", "We don't care"),
])
def test_note_calls_come_off_and_nothing_else(ocr, clean):
    assert B.strip_calls(ocr) == clean


def test_the_check_page_shows_the_build(monkeypatch):
    monkeypatch.setattr(B, "WORKS", (dataclasses.replace(OC, books=2),))
    view = B.reader_view(_two_books(), "0002")
    assert view[0] == ("BOOK I", "heading")
    assert ("[St. Bernard shows how unhappy a Pope must be.]", "dropped") in view


@pytest.mark.skipif(not (TEXTS_DIR / f"{OC.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_on_consideration_builds_from_its_checked_text():
    doc = B.build_document(OC)
    assert doc.author == "Bernard of Clairvaux" and doc.date_display == "1148 to 1153"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Prologue" and len(labels) == 52
    assert labels[-1] == "Book V, Chapter XIV: What it is to 'comprehend' God"
    # Book summaries are left out; a bracket the translator sets inside a sentence stays.
    assert not any(q.startswith("[") for p in doc.passages for q in p.content.split("\n\n"))
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡", " ' ")), p.anchor
    assert any("departures [from the senses]" in p.content for p in doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    assert not scan_text.LONE_CALL.search(text)                     # no call left standing
    assert "'The children have come to the birth,' saith the prophet" in text


GF = B.GRACE_AND_FREE_WILL


def test_grace_and_free_will_is_its_preface_and_chapters():
    data = {"work": GF.work, "metadata": {"scan_id": "scan"}, "passages": [
        {"id": "0001", "pages": ["1"], "text": "\n\n".join([
            "THE TREATISE OF ST. BERNARD CONCERNING GRACE AND FREE WILL", "PREFACE",
            "Brother Bernard to the Lord William, Abbat of St. Thierry.",
            "The little work concerning grace and free will, which lately,1 I began."])},
        {"id": "0002", "pages": ["3"], "text": "\n\n".join([
            "CHAPTER I", "That to the merit of a good work is needed the consent of the free will.",
            "It happened once that, when I was publicly commending the grace of God, one of the"])},
        {"id": "0003", "pages": ["4"], "continues": True, "text": "bystanders demanded."}]}
    trace = []
    sections = B.grace_sections(dataclasses.replace(GF, books=1), B.read_paragraphs(data), trace)
    assert [(s.key, s.label) for s in sections] == [
        ("preface", "Preface"),
        ("chapter-1", "Chapter I: That to the merit of a good work is needed the consent of the "
                      "free will")]
    preface, first = sections
    assert preface.heads == {"Preface": 1}
    assert preface.paragraphs[1:] == [
        "Brother Bernard to the Lord William, Abbat of St. Thierry.",
        "The little work concerning grace and free will, which lately, I began."]
    assert first.heads["CHAPTER I"] == 1
    assert first.paragraphs[-1].endswith("one of the bystanders demanded.")
    assert [t for _, t, role in trace if role == "dropped"] == [
        "THE TREATISE OF ST. BERNARD CONCERNING GRACE AND FREE WILL"]


@pytest.mark.skipif(not (TEXTS_DIR / f"{GF.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_grace_and_free_will_builds_from_its_checked_text():
    doc = B.build_document(GF)
    assert doc.author == "Bernard of Clairvaux" and doc.title == "Concerning Grace and Free Will"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Preface" and len(labels) == 15
    assert labels[-1].startswith("Chapter XIV: What part is to be assigned to grace")
    text = "\n\n".join(p.content for p in doc.passages)
    assert not scan_text.LONE_CALL.search(text) and "TREATISE" not in text
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡", " ' ")), p.anchor
