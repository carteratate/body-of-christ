"""Cyril of Alexandria's Commentary on S. Luke, from Pearse's transcription put back to the
print (5.6a, the expansion sweep's section 5; `ingest/cyril_luke.py`)."""
from __future__ import annotations

import re

import pytest

from ingest import cyril_luke as cl
from ocr.fixes import TEXTS_DIR, read_text


def _text(volume: int, *paragraphs: str) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": cl.SCANS[volume - 1]},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text}
                         for k, text in enumerate(paragraphs, 1)]}


@pytest.mark.parametrize("text, printed, verses, words", [
    ("11:19-26. But if I", "11:19–26", [(11, 19), (11, 26)], "But if I"),
    ("cc. 2:21-24.", "2:21–24", [(2, 21), (2, 24)], ""),
    ("14: 15-24. And when", "14:15–24", [(14, 15), (14, 24)], "And when"),
    ("21:37-22:6. And by day", "21:37–22:6", [(21, 37), (22, 6)], "And by day"),
    ("22:39-42,45,46. And He", "22:39–42, 45, 46", [(22, 39), (22, 42), (22, 45), (22, 46)],
     "And He"),
    ("19:45-48; 20:1-8. And", "19:45–48; 20:1–8", [(19, 45), (19, 48), (20, 1), (20, 8)], "And"),
    ("11:52 ... 12:1-3. Woe", "11:52 ... 12:1–3", [(11, 52), (12, 1), (12, 3)], "Woe"),
])
def test_a_verse_set_out_gives_its_numbers(text, printed, verses, words):
    assert cl.verses_of(text) == (verses, printed, words)


def test_a_sentence_is_no_verse():
    assert cl.verses_of("He saith, 11:19 is the place.") is None


def test_the_first_word_loses_its_capitals():
    assert cl.opening_word("THE very wise Paul") == "The very wise Paul"
    assert cl.opening_word("I HEAR one of the prophets") == "I hear one of the prophets"
    assert cl.opening_word('"AWAKE ye, and watch,"') == '"Awake ye, and watch,"'
    assert cl.opening_word("HE Who is the fountain") == "He Who is the fountain"
    assert cl.opening_word("A man said") == "A man said"


def test_source_notes_go_and_the_translators_words_stay():
    assert cl.tidy("[From Mai.] And Levi verily was saved") == "And Levi verily was saved"
    assert cl.tidy("[From the Syriac. MS.14,551.] * * * * * receive those") == \
        "* * * receive those"
    assert cl.tidy("wear [at the passover] the garb") == "wear [at the passover] the garb"
    assert cl.tidy('He says, " Give as alms.\'\' And----lo') == 'He says, "Give as alms." And—lo'


def test_a_run_of_fragments_is_cut_by_the_gospels_chapter():
    first = _text(1, "1:2. Who from the beginning.", "Text one.", cl._FIRST, "2:4. Because.", "Two.",
                  "SERMON XII. Upon the fast.", "4:1-2. But Jesus.", "THE prophets speak.",
                  "[from Mai.] Lo! He appears.", "4:3. And the devil said.", "Three.",
                  "5:2. And He saw two ships.", "Four.")
    second = _text(2, "SERMON CLIII.", "23:32-43. And there were led.", "Five.",
                   cl._LAST_FRAGMENTS, "23:44. There was darkness.", "Six.", "PRAISE GOD.")
    out = cl.sections([first, second])
    assert [(s.key, s.label) for s in out] == [
        ("luke-1", "Luke 1:2 (fragments)"), ("sermon-1", "Sermon I: Luke 2:4"),
        ("sermon-12", "Sermon XII: Luke 4:1–2"), ("luke-4", "Luke 4:3 (fragments)"),
        ("luke-5", "Luke 5:2 (fragments)"), ("sermon-153", "Sermon CLIII: Luke 23:32–43"),
        ("sermons-154-156", "Sermons CLIV–CLVI: Luke 23:44 (fragments)")]
    assert out[2].paragraphs == ["Upon the fast.", "4:1–2. But Jesus.", "The prophets speak."]
    assert out[3].paragraphs[0] == "Lo! He appears."


def test_a_sermon_missing_at_the_end_stops_the_build():
    with pytest.raises(ValueError, match="out of order"):
        cl.sections([_text(1, "1:2. Who.", "SERMON II.", "2:8. And.", "Text."), _text(2, "More.")])


built = pytest.mark.skipif(not (TEXTS_DIR / f"{cl.WORKS[1]}.json").exists(),
                           reason="frozen OCR text not present")


@built
def test_the_work_builds():
    doc = cl.build_document()
    assert (doc.author, doc.collection, doc.year) == ("Cyril of Alexandria", "church-fathers", 430)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert len(labels) == 133
    assert "Sermon I: Luke 2:1–7" in labels
    assert "Sermon LXXXI: Luke 11:19–26" in labels and "Luke 4:3–41 (fragments)" in labels
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    for gone in ("--", "From Mai", "Syriac", "MS.", "restarts", "PRAISE GOD", "''", "eighty Sermons"):
        assert gone not in text, gone
    # The print's opening words of Sermon LXXXI's text, which the transcription modernised.
    assert "He that is not with Me is against Me: and he that gathereth not with Me" in text
    # No passage ends on a verse or a heading.
    for p in doc.passages:
        marks = (p.metadata or {}).get("headings", [])
        assert not marks or marks[-1]["end"] < len(p.content), p.anchor


def test_a_passages_pages_run_to_its_last_paragraph():
    section = cl._Section("sermon-1", "Sermon I", paragraphs=["a", "b", "c", "d"],
                          pages=["I.1", "I.2", "I.4", "II.363"], volumes=[1, 1, 1, 2])
    assert cl._pages(section, 0, 2) == ["I.1", "I.2", "I.3", "I.4"]
    assert cl._pages(section, 1, 3) == ["I.2", "I.3", "I.4"]     # its own volume's only


def test_a_passage_that_continues_joins_the_paragraph_before_it():
    data = {"passages": [{"pages": ["1"], "text": "One\n\nthat as yet"},
                         {"pages": ["2"], "text": "is no matter.\n\nThree", "continues": True,
                          "italics": [[0, 2]]}]}
    paras = cl.read_paragraphs(data)
    assert [p.text for p in paras] == ["One", "that as yet is no matter.", "Three"]
    assert paras[1].italics == [(12, 14)]


@built
def test_a_sections_last_passage_covers_more_than_its_opening_page():
    last = {p.chapter_key: p for p in cl.build_document().passages}.values()
    assert sum(len(p.metadata["pages"]) > 1 for p in last) > len(last) / 4


# Slips an independent reader found and the text is now clear of.
@built
def test_the_text_is_clear_of_the_transcriptions_slips():
    for p in cl.build_document().passages:
        assert not re.search(r"^[a-z]", p.content, re.M), p.anchor
        assert not re.search(r"\b(?!viz\.)[a-z]+\. [a-z]", p.content), p.anchor
        assert not re.search(r"""[,.;:?!]["'][A-Za-z]|[a-z][,.;:?!][A-Z]""", p.content), p.anchor
        assert not re.search(r"\b(the the|a a|for for)\b", p.content), p.anchor


@built
@pytest.mark.xfail(strict=True, reason="the samples wait for Carter's check (ocr serve "
                   "payne-smith-cyril-luke-1); drop this mark when the texts are refrozen at pass")
def test_the_text_passed_its_gate():
    assert all(read_text(w)["gate"] == "pass" for w in cl.WORKS)
