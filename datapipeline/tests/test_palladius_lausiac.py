"""Palladius's Lausiac History, from Pearse's transcription checked against the scan (5.6a,
the expansion sweep's section 5; `ingest/palladius_lausiac.py`)."""
from __future__ import annotations

import pytest

from ingest import palladius_lausiac as pl
from ocr.fixes import TEXTS_DIR, read_text

_ROMANS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def _numeral(n: int) -> str:
    tens, ones = divmod(n, 10)
    return {0: "", 1: "X", 2: "XX", 3: "XXX", 4: "XL", 5: "L", 6: "LX", 7: "LXX"}[tens] + (
        _ROMANS[ones - 1] if ones else "")


def _text(*paragraphs: str) -> dict:
    return {"metadata": {"text_source": "ocr", "scan_id": pl.SCAN},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "leaves": [k], "text": text}
                         for k, text in enumerate(paragraphs, 1)]}


def _work(chapters: int = pl.CHAPTERS) -> list[str]:
    paras = ["[1] THIS book is a record.", pl._LETTER, "[1] I congratulate you.",
             pl._PROLOGUE, "[1] Forasmuch as many have left behind writings."]
    for n in range(1, chapters + 1):
        paras += [f"CHAPTER {_numeral(n)}. -- THE MONKS OF NITRIA", f"[1] Chapter {n}."]
    return paras


def test_the_preface_letter_prologue_and_chapters_are_sections():
    out = pl.sections(_text(*_work()))
    assert [k for k, *_ in out[:4]] == ["preface", "letter-to-lausus", "prologue", "chapter-1"]
    assert out[3][1] == "Chapter I, The Monks of Nitria"
    assert out[-1][1] == "Chapter LXXI, The Monks of Nitria"
    assert not any(p.startswith(("CHAPTER", "PROLOGUE", "COPY")) for _, _, ps, _ in out
                   for p in ps)


def test_a_chapter_missed_stops_the_build():
    with pytest.raises(ValueError, match="chapters"):
        pl.sections(_text(*_work(70)))


def test_names_fold_their_capitals():
    assert pl._name("SILVANIA (MELANIA continued)") == "Silvania (Melania continued)"
    assert pl._name("THE BROTHER WHO IS WITH THE WRITER") == \
        "The Brother who is with the Writer"


def test_section_numbers_and_dashes_are_cleaned():
    assert pl._clean("[1] He said - so - and [2] went----home.") == "He said—so—and went—home."
    assert pl._clean("[ [1] THIS Elpidius had a disciple.]") == "[THIS Elpidius had a disciple.]"


@pytest.mark.skipif(not (TEXTS_DIR / f"{pl.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_work_builds():
    doc = pl.build_document()
    assert (doc.author, doc.collection, doc.year) == ("Palladius", "church-fathers", 420)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[:4] == ["Preface", "Letter to Lausus", "Prologue", "Chapter I, Isidore"]
    assert len(labels) == 3 + pl.CHAPTERS
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    text = "\n\n".join(p.content for p in doc.passages)
    assert "--" not in text and " - " not in text
    assert not any(f"[{n}]" in text for n in range(1, 40))


@pytest.mark.skipif(not (TEXTS_DIR / f"{pl.WORK}.json").exists(),
                    reason="frozen OCR text not present")
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "clarke-palladius-lausiac); drop this mark when the text is refrozen "
                   "at pass")
def test_the_text_passed_its_gate():
    assert read_text(pl.WORK)["gate"] == "pass"
