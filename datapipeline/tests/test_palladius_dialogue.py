"""Palladius's Dialogue on the Life of Chrysostom, from Pearse's transcription checked against
the scan (5.6a, the expansion sweep's section 5; `ingest/palladius_dialogue.py`)."""
from __future__ import annotations

import pytest

from ingest import palladius_dialogue as pd
from ocr.fixes import TEXTS_DIR, read_text

_ROMANS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII",
           "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"]


def _text(*paragraphs: str) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": pd.SCAN},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text}
                         for k, text in enumerate(paragraphs, 1)]}


def _work(chapters: int = pd.CHAPTERS) -> list[str]:
    paras = []
    for n in range(1, chapters + 1):
        paras += [f"CHAPTER {_ROMANS[n - 1]}. THE TRIAL OF ANTONINUS----CHRYSOSTOM 'S VISIT",
                  "A Sub-heading", f"Deac. Chapter {n}."]
    return paras


def test_each_chapter_is_a_section_and_its_heading_goes():
    out = pd.sections(_text(*_work()))
    assert len(out) == pd.CHAPTERS
    assert out[0][:3] == ("chapter-1", "Chapter I, The Trial of Antoninus—Chrysostom's Visit",
                          ["A Sub-heading", "Deac. Chapter 1."])


def test_a_chapter_missed_stops_the_build():
    with pytest.raises(ValueError, match="chapters"):
        pd.sections(_text(*_work(19)))


def test_a_text_not_opening_at_chapter_one_stops_the_build():
    with pytest.raises(ValueError, match="not Chapter I"):
        pd.sections(_text("Before the first chapter.", *_work()))


def test_dashes_and_spaced_possessives_are_cleaned():
    assert pd._clean("Chrysostom' s friends - and----the 'word' so") == \
        "Chrysostom's friends—and—the 'word' so"


def test_sub_headings_are_told_from_speech_and_narrative():
    for heading in ("An Illustration from the New Testament", '"Leave the Church"',
                    "Theodorus desires the Truth, and Nothing but the Truth",
                    "Chrysostom as Deacon and Priest."):
        assert pd._is_heading(heading), heading
    for line in ("Deac. For example, father?", "Bish. How?", "Episc. That is so.",
                 "And Theodorus said----", "The speaker answered:",
                 "That is very clear, said Theodorus."):
        assert not pd._is_heading(line), line


def test_a_paragraph_runs_to_where_the_next_opens():
    # An empty paragraph is skipped; a passage without paragraph pages runs over its own.
    data = {"passages": [{"id": "0001", "pages": ["7", "8", "9"],
                          "paragraph_pages": ["7", "x", "9"], "text": "a\n\n\n\nb"},
                         {"id": "0002", "pages": ["9", "10"], "text": "c"}]}
    assert pd.paragraph_pages(data) == [["7", "8", "9"], ["9"], ["9", "10"]]
    pieces = [(0, "a"), (1, "b (part)"), (1, "b (rest)"), (2, "c")]
    assert [pd._last_paragraph(pieces, n, 3) for n in range(1, 5)] == [0, 1, 1, 2]


@pytest.mark.skipif(not (TEXTS_DIR / f"{pd.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_work_builds():
    doc = pd.build_document()
    assert (doc.author, doc.collection, doc.year) == ("Palladius", "church-fathers", 408)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Chapter I, Introductory" and len(labels) == pd.CHAPTERS
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    assert "--" not in text and "CHAPTER" not in text
    # A sub-heading goes with the paragraph under it, never at a passage's end.
    assert not [p.anchor for p in doc.passages if pd._is_heading(p.content.split("\n\n")[-1])]
    # A passage's pages are those its own paragraphs run over.
    pages = {p.anchor: p.metadata["pages"] for p in doc.passages}
    assert pages["dialogue-on-the-life-of-chrysostom/chapter-1/from-p25"] == ["7", "8", "9"]


@pytest.mark.skipif(not (TEXTS_DIR / f"{pd.WORK}.json").exists(),
                    reason="frozen OCR text not present")
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "moore-palladius-dialogue); drop this mark when the text is refrozen at "
                   "pass")
def test_the_text_passed_its_gate():
    assert read_text(pd.WORK)["gate"] == "pass"
