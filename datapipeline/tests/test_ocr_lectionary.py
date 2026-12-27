"""Lectionary Central's typed Moralia (`ocr/lectionary.py`, 5.6a): the page's text from its
title to the next-book link, the site's brackets and sense headings gone, a paragraph cut by
a margin numeral joined again, and pages found by aligning words with the OCR."""
from __future__ import annotations

from ocr.lectionary import assign_pages, read_lectionary


def _page(*paragraphs: str) -> bytes:
    body = '<p class="MsoNormal">&nbsp;</p>'.join(
        f'<p class="MsoNormal">{p}</p>' for p in paragraphs)
    return f"<html><body>{body}</body></html>".encode()


def test_a_page_runs_from_its_title_to_the_next_book_and_its_brackets_go(tmp_path):
    path = tmp_path / "Book01.html"
    path.write_bytes(_page(
        "Home | Contents",
        "BOOK I.",
        "The first verses are explained.",
        "HISTORICAL INTERPRETATION.",
        "1. There was a man in the land of Uz [Job 1, 1] , whose name was <i>Job</i>.",
        "[ii]",
        "Greater wealth usually becomes a snare.",
        "2. For there are some [so Vulg.] in such wise simple.",
        "BOOK II",
        "After the link."))
    out = read_lectionary(path)
    assert [t for t, _ in out] == [
        "BOOK I.",
        "The first verses are explained.",
        "1. There was a man in the land of Uz, whose name was Job. "
        "Greater wealth usually becomes a snare.",
        "2. For there are some in such wise simple."]
    text, italics = out[2]
    assert [text[s:e] for s, e in italics] == ["Job"]


def test_a_numeral_before_a_numbered_section_does_not_join_it(tmp_path):
    path = tmp_path / "Book02.html"
    path.write_bytes(_page("BOOK II.", "1. The end of one.", "[iii]", "2. The next one.",
                           "[a] A translator's note."))
    assert [t for t, _ in read_lectionary(path)] == [
        "BOOK II.", "1. The end of one.", "2. The next one."]


def test_a_note_printed_after_the_last_book_is_left_out(tmp_path):
    path = tmp_path / "Book29.html"
    path.write_bytes(_page("BOOK XXIX.", "1. The text.", "____________ Note from §. 74 above:",
                           "The translator's note."))
    assert [t for t, _ in read_lectionary(path)] == ["BOOK XXIX.", "1. The text."]


def test_pages_come_from_the_ocr_words_each_paragraph_matches():
    ocr = [(w, "1") for w in "front matter here".split()] + \
          [(w, "2") for w in "there was a man in the land".split()] + \
          [(w, "3") for w in "of uz whose name was job and".split()]
    pages, end = assign_pages(["There was a man in the land of Uz,", "whose name was Job"],
                              ocr)
    assert pages == [["2", "3"], ["3"]]
    assert end == len(ocr) - 1


def test_an_unclosed_bracket_stops_the_reader(tmp_path):
    import pytest

    path = tmp_path / "Book03.html"
    path.write_bytes(_page("BOOK III.", "1. The text [Job 3, 1 and the rest of the paragraph."))
    with pytest.raises(ValueError, match="unclosed"):
        read_lectionary(path)
