"""S. Cyril's Commentary on S. John from the Library of the Fathers (5.6c, `ingest/cyril_scans.py`)."""
from __future__ import annotations

import pytest

from ingest import cyril_scans as cs
from ocr.fixes import TEXTS_DIR


def _texts(*volumes: list[tuple[list[str], str]]) -> list[dict]:
    """Frozen texts, one per volume: each passage's paragraphs and page."""
    return [{"metadata": {"text_source": "ocr", "scan_id": f"scan{n}"},
             "passages": [{"id": f"{k:04d}", "pages": [page], "leaves": [k],
                           "text": "\n\n".join(paras)}
                          for k, (paras, page) in enumerate(volume, 1)]}
            for n, volume in enumerate(volumes, 1)]


def test_verses_and_their_chapters_are_read_and_lists_are_not():
    assert cs.verse_of("xiii. 1 Now before the feast") == (13, [1])
    assert cs.verse_of("Chap. vi. And after these things") == (6, [1])
    assert cs.verse_of("16, 17 And therefore did the Jews") == (None, [16, 17])
    assert cs.verse_of("1. That in nothing is the Son inferior") is None
    assert cs.verse_of("i. e., the illumination") is None


def test_sections_follow_the_gospel_and_carry_headings(monkeypatch):
    monkeypatch.setattr(cs, "GOSPEL_CHAPTERS", ((2, "And the third day"),))
    texts = _texts([
        (["INTRODUCTION.", "The Lord will give utterance."], "1"),
        (["CHAPTERS IN BOOK I.", "CHAPTER 1. That the Son is Everlasting.",
          "OUR FATHER AMONG THE SAINTS", "BOOK I.", "Exact of a truth.",
          "CHAPTER I. That the Son is Everlasting.", "In the beginning was the Word.",
          "Than the beginning nothing is older.", "5 And the light shineth.", "So it is."], "7"),
        (["CHAPTER II. That the Son works signs.", "Chap. ii.2,3 And the third day there was "
          "a marriage.", "Cyril explains the marriage.", "THE END."], "154"),
    ])
    secs = cs.sections(cs.COMMENTARY_ON_JOHN, texts)
    assert [(s.key, s.label) for s in secs] == [
        ("introduction", "Introduction"),
        ("book-1/john-1", "Book I: John 1:1–5"),
        ("book-1/john-2", "Book I: John 2:2–3"),
    ]
    book = secs[1]
    # The book's heading first, then its list of chapters; the printer's title is gone.
    assert book.paragraphs[:3] == ["BOOK I.", "CHAPTERS IN BOOK I.",
                                   "CHAPTER 1. That the Son is Everlasting."]
    assert "OUR FATHER AMONG THE SAINTS" not in book.paragraphs
    assert book.heads["BOOK I."] == 1 and book.heads["CHAPTER I. That the Son is Everlasting."] == 2
    # A chapter's title just before the verse that opens a section opens it too.
    assert secs[2].paragraphs[0] == "CHAPTER II. That the Son works signs."
    assert "THE END." not in secs[2].paragraphs


def test_a_chapter_of_the_gospel_missed_stops_the_build(monkeypatch):
    monkeypatch.setattr(cs, "GOSPEL_CHAPTERS", ((2, "And the third day"),))
    texts = _texts([(["BOOK I.", "1 In the beginning.", "Commentary."], "7")])
    with pytest.raises(ValueError, match="chapters open"):
        cs.sections(cs.COMMENTARY_ON_JOHN, texts)


def test_a_verse_set_out_stays_with_the_commentary_under_it(monkeypatch):
    monkeypatch.setattr(cs, "MAX_CHARS", 60)
    pieces = cs._pieces(["a" * 40, "5 And the light.", "b" * 40], {"5 And the light."})
    assert [text for _, text in pieces] == ["a" * 40, "5 And the light.\n\n" + "b" * 40]
    # Even where the paragraph under it is too long to join it whole.
    pieces = cs._pieces(["5 And the light.", "Word. " * 20], {"5 And the light."})
    assert pieces[0][1].startswith("5 And the light.\n\nWord.")


@pytest.mark.skipif(not (TEXTS_DIR / "lof-cyril-john-2.json").exists(),
                    reason="frozen OCR texts not present")
def test_the_commentary_builds_from_both_volumes():
    doc = cs.build_document(cs.COMMENTARY_ON_JOHN)
    assert doc.author == "Cyril of Alexandria" and doc.collection == "church-fathers"
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Introduction" and labels[1].startswith("Book I: John 1:1")
    assert labels[-1] == "Book XII: John 21:1–25"
    assert {p.metadata["scan_id"] for p in doc.passages} == set(cs.COMMENTARY_ON_JOHN.scans)
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    # A passage is printed in one volume: vol. I's last words never open vol. II's first.
    [closing] = [p for p in doc.passages if "Thanks be to CHRIST" in p.content]
    assert closing.content.endswith("Thanks be to CHRIST")
    assert closing.metadata["scan_id"] == cs.COMMENTARY_ON_JOHN.scans[0]
    # A verse set out goes with the paragraph under it, so a piece may run a little over.
    assert all(len(p.content) <= cs.MAX_CHARS + 600 for p in doc.passages)


@pytest.mark.skipif(not (TEXTS_DIR / "lof-cyril-john-2.json").exists(),
                    reason="frozen OCR texts not present")
def test_the_check_page_sees_a_passage_as_the_build_sets_it():
    from ocr.fixes import read_text
    data = read_text("lof-cyril-john-1")
    view = cs.reader_view(data, "0266")
    roles = [role for _, role in view]
    assert roles.count("epigraph") == 1 and set(roles) == {"text", "epigraph"}
    [verse] = [text for text, role in view if role == "epigraph"]
    assert verse.startswith("Sir, Thou hast nothing to draw with") and "“" not in verse
    assert any("“" in text for text, role in view if role == "text")
    # Every passage the check can draw shows something; the titles the build leaves out
    # show as left out.
    assert all(cs.reader_view(data, p["id"]) for p in data["passages"])
    assert "dropped" in {role for _, role in cs.reader_view(data, "0006")}


def _spans(text, *runs):
    out, at = [], 0
    for run in runs:
        i = text.index(run, at)
        out.append((i, i + len(run)))
        at = i + len(run)
    return out


def test_scripture_in_italics_is_quoted_by_its_place_and_not_twice():
    t = "says Isaiah, The beast shall honour Me, and so on."
    assert cs.quoted(t, _spans(t, "The beast shall honour Me,")) \
        == "says Isaiah, “The beast shall honour Me”, and so on."
    # One word, Greek, or a run the text already quotes, with or without a space inside
    # its marks, stays as it is.
    t = 'the Word, " If Thou hadst been here" λόγος'
    assert cs.quoted(t, _spans(t, "Word,", "If Thou hadst been here", "λόγος")) == t
    # The run is found by its place, not its words: the italic one is the second.
    t = "being a Man, he said, being a Man."
    s = t.rindex("being a Man")
    assert cs.quoted(t, [(s, s + len("being a Man"))]) == "being a Man, he said, “being a Man”."


def test_a_verse_set_out_is_an_epigraph_and_commentary_after_it_is_not(monkeypatch):
    monkeypatch.setattr(cs, "GOSPEL_CHAPTERS", ())
    verse = "26 I baptize with water."
    comment = "He says, Behold the Lamb, plainly, and much more of Cyril's own words here."
    texts = _texts([(["BOOK I.", verse + " " + comment], "7")])
    whole = verse + " " + comment
    texts[0]["passages"][0]["italics"] = [[a + 9, b + 9] for a, b in _spans(
        whole, "I baptize with water.", "Behold the Lamb,")]
    [section] = [s for s in cs.sections(cs.COMMENTARY_ON_JOHN, texts) if s.book]
    assert section.heads[verse] == cs.EPIGRAPH
    assert section.paragraphs[-1] == "He says, “Behold the Lamb”, plainly, and much more of Cyril's own words here."


def test_quotes_stay_with_their_own_words():
    # A quotation mark opening the next sentence does not enclose the run before it.
    t = "He says, I am the Good Shepherd. 'Certainly therefore,' he goes on."
    assert cs.quoted(t, _spans(t, "I am the Good Shepherd.")).startswith(
        "He says, “I am the Good Shepherd.” 'Certainly")
    # A run that crosses a quotation mark the text already has is left as it is.
    t = 'that "the Son of Man" is glorified, he says.'
    assert cs.quoted(t, _spans(t, 'the Son of Man" is glorified,')) == t
    # Nor one that begins or ends a quotation the text already has.
    t = '"We know," say they, "that God has spoken unto Moses": certainly.'
    assert cs.quoted(t, _spans(t, "that God has spoken unto Moses")) == t
    # Two quotations parted by Cyril's own short word stay two.
    t = "He is above all, if from above, and so on."
    assert cs.quoted(t, _spans(t, "above all,", "from above,")) \
        == "He is “above all”, if “from above”, and so on."


def test_a_verse_runs_on_across_an_upright_word():
    para = cs._Para("69 And we believe and are sure that Thou art that Christ. Peter speaks "
                    "for them all here, as one who loved Him most of all.", 1, ["1"], [])
    t = para.text
    para.italics = _spans(t, "And", "believe and are sure that Thou art that Christ.")
    verse, comment = cs.split_verse(para)
    assert verse.text == "69 And we believe and are sure that Thou art that Christ."
    assert comment.text.startswith("Peter speaks")
