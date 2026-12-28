"""Teresa's works from scanned editions (5.6c): the adapter, `ingest/teresa_scans.py`.
The last tests read the frozen texts."""
import json
import os
import re

import pytest

from headings import problems
from ingest import teresa_scans as T

WAY = T.WORKS[0]


@pytest.mark.parametrize("ocr, clean", [
    ("for the reasons already given in the work above mentioned,1 and also", "for the reasons already given in the work above mentioned, and also"),
    ("How it wearies my heart6 to think of this!", "How it wearies my heart to think of this!"),
    ("that your 'kingdom is not of this world'1 and that", "that your 'kingdom is not of this world' and that"),
    ("CHAPTER V.1", "CHAPTER V."),
])
def test_note_calls_come_off(ocr, clean):
    assert T.strip_calls(ocr) == clean


def test_numbers_the_text_means_stay():
    text = "11. I repeat that I know of 2 or 3 souls, and the year 1562."
    assert T.strip_calls(text) == text


def test_titles_in_capitals_take_title_case():
    assert T._title("THAT THE NECESSITIES OF THE BODY SHOULD BE DISREGARDED. OF THE ADVANTAGES "
                    "OF POVERTY.") == ("That the Necessities of the Body Should Be Disregarded. Of "
                                       "the Advantages of Poverty.")
    assert T._title("'BUT DELIVER US FROM EVIL. AMEN.'") == "'But Deliver Us from Evil. Amen.'"


SMALL = T.Work("w", "scan", "work", "A Way", 1566, "treatise", 2, "source")


def _text(*paragraphs, continues=()):
    return [{"id": f"{k:04d}", "pages": [str(k)], "text": t, "continues": k in continues}
            for k, t in enumerate(paragraphs, 1)]


def test_the_editors_outline_goes_whole_or_in_pieces_and_petitions_stay():
    chapters = T.way_chapters(SMALL, _text(
        "INTRODUCTION\n\nWHICH CONTAINS THE REASONS.\n\nThe sisters asked me.",
        "CHAPTER I\n\nTHE REASON WHY.\n\n1. Why the convent was founded.\n\n2. Reasons for it.",
        "the corporal austerities.\n\n1. " + "This convent was founded for the reasons given. " * 4,
        "CHAPTER II.\n\nOF PRAYER.\n\n1. All perfection in the Pater Noster.\n\n'THY KINGDOM COME.'"
        "\n\n1. " + "The good Jesus taught us to pray. " * 5 + "\n\nJESUS.\n\nHERE ENDS THE WAY OF "
        "PERFECTION TRANSLATED BY THE BENEDICTINES\n\nA.D. MCMXIX", continues=(3,)))
    assert [(c.key, c.label, c.paragraphs[:1], c.heads) for c in chapters] == [
        ("introduction", "Introduction. Which Contains the Reasons", ["The sisters asked me."], {}),
        ("chapter-1", "Chapter I. The Reason Why", [("1. " + "This convent was founded for the "
                                                     "reasons given. " * 4).strip()], {}),
        ("chapter-2", "Chapter II. Of Prayer", ["'Thy Kingdom Come.'"], {"'Thy Kingdom Come.'": 2})]
    assert chapters[2].paragraphs[-1] == "Jesus."


def test_a_chapter_out_of_order_or_a_missing_one_fails():
    with pytest.raises(ValueError, match="after chapter 0"):
        T.way_chapters(SMALL, _text("CHAPTER II\n\nT.\n\n1. " + "Text. " * 30))
    with pytest.raises(ValueError, match="1 chapters"):
        T.way_chapters(SMALL, _text("CHAPTER I\n\nT.\n\n1. " + "Text. " * 30))


# --------------------------------------------------------------------------- frozen text

REGISTRY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "registry", "passages", "medieval.jsonl")


@pytest.fixture(scope="module")
def way():
    return T.build_document(WAY)


@pytest.mark.parametrize("work", ["way", "foundations", "letters"])
def test_the_passage_registry_holds_exactly_the_built_anchors(work, request):
    document = request.getfixturevalue(work)
    with open(REGISTRY, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == document.id and r["status"] == "active"}
    anchors = [p.anchor for p in document.passages]
    assert active == set(anchors) and len(anchors) == len(set(anchors))
    for p in document.passages:
        assert problems(p.content, (p.metadata or {}).get("headings")) == [], p.anchor
        assert not re.search(r"[*†‡¶|¢®^]", p.content), p.anchor


# --------------------------------------------------------------------------- the Foundations

FOUNDATIONS = T.WORKS[1]


@pytest.mark.parametrize("ocr, clean", [
    ("the doctor Ripalda/ a great servant", "the doctor Ripalda, a great servant"),
    ("later on;f but", "later on; but"),
    ("one forthwith;> then", "one forthwith; then"),
    ("came thither* a father", "came thither a father"),
    ("a nobleman from Alba,' who had", "a nobleman from Alba, who had"),
    ("to the saying,' \" For want", "to the saying, \" For want"),
    ("he said, 'I am here, my child,' and went", "he said, 'I am here, my child,' and went"),
    ('he said, "Go to the house,\' and', 'he said, "Go to the house,\' and'),
    ("the sisters' house, as I said,' and", "the sisters' house, as I said, and"),
])
def test_lewiss_note_marks_come_off(ocr, clean):
    assert T.strip_marks(ocr) == clean


def test_a_word_broken_across_passages_is_joined_and_numerals_keep_their_capitals():
    assert T.join("which they were not able to con-", "trol; they") == (
        "which they were not able to control; they")
    assert T.join("the Holy Ghost —", "and so") == "the Holy Ghost — and so"
    assert T._title("THE FIRST MASS SAID APRIL XIX, OCTAVE OF EASTER 1582.") == (
        "The First Mass Said April XIX, Octave of Easter 1582.")


SMALL_F = T.Work("f", "scan", "work", "Foundations", 1573, "other", 2, "source", kind="foundations")


def test_the_foundations_reader():
    chapters = T.foundations_chapters(SMALL_F, _text(
        "BOOK\n\nOF\n\nTHE FOUNDATIONS OF S. TERESA.\n\nWRITTEN BY HERSELF.\n\nPROLOGUE.\n\n1. Experience.",
        "CHAPTER I.\n\nIHS.\n\nJESUS.\n\nHOW THIS FOUNDATION WAS MADE.\n\n1. It was not able to con-",
        "trol it.\n\nCHAPTER II.\n\nOF AVILA.\n\n1. Text.\n\nEND OF THE BOOK OF THE FOUNDATIONS.",
        continues=(3,)))
    assert [(c.key, c.label, c.paragraphs) for c in chapters] == [
        ("prologue", "Prologue", ["1. Experience."]),
        ("chapter-1", "Chapter I. How This Foundation Was Made", ["IHS.", "Jesus.", "1. It was not able to control it."]),
        ("chapter-2", "Chapter II. Of Avila", ["1. Text."])]




@pytest.fixture(scope="module")
def foundations():
    return T.build_document(FOUNDATIONS)


# --------------------------------------------------------------------------- the Letters

SMALL_L = T.Work("l", "s1", "letters", "Letters", 1561, "letter", 3, "source", kind="letters")


def test_the_letters_reader():
    chapters = T.letters_chapters(SMALL_L, [
        ("I", "s1", _text(
            "SAINT TERESA'S LETTERS\n\nPREFATORY NOTE\n\nWhen this letter was written.\n\nI\n\n"
            "Avila, December 30, 1561^\n\nTO DON LORENZO DE CEPEDA, AT LIMA\n\nThanks for "
            "money.\n\nJESUS!\n\nMay the Holy Ghost be with you.",
            "LETTER OF ST. LUIS BERTRAND.\n\nMother Teresa, I received.\n\nII\n\nPREFATORY NOTE"
            "\n\nThe editors on this bill.\n\nAvila, 1562\n\nSeñor Venegrillo, Garcia has brought"
            "\n\nA LETTER\n\n"
            "Avila, June 28, 1568\n\nTO CRISTOBAL RODRIGUEZ DE MOYA\n\nAn answer.\n\nOur Lord "
            "has brought",
            "the ten bushels.", continues=(3,))),
        ("II", "s2", _text(
            "III\n\nToledo, 1570*\n\nTO DOÑA LUISA DE LA CERDA, IN ANDALUSIA\n\nOn Malagon.\n\n"
            "JESUS!\n\nText of it.\n\nEND OF THE FIRST VOLUME OF\n\nTHE LETTERS"))])
    assert [(c.key, c.label, c.scan, c.paragraphs, c.pages) for c in chapters] == [
        ("letter-1", "Letter 1. To Don Lorenzo de Cepeda, at Lima", "s1",
         ["To Don Lorenzo de Cepeda, at Lima", "Avila, December 30, 1561", "JESUS!",
          "May the Holy Ghost be with you."], ["I.1"]),
        ("letter-2", "Letter 2", "s1", ["Avila, 1562", "Señor Venegrillo, Garcia has brought"],
         ["I.2"]),
        ("letter-2-a", "A Letter. To Cristobal Rodriguez de Moya", "s1",
         ["To Cristobal Rodriguez de Moya", "Avila, June 28, 1568",
          "Our Lord has brought the ten bushels."], ["I.2", "I.3"]),
        ("letter-3", "Letter 3. To Doña Luisa de la Cerda, in Andalusia", "s2",
         ["To Doña Luisa de la Cerda, in Andalusia", "Toledo, 1570", "JESUS!", "Text of it."],
         ["II.1"])]
    assert chapters[0].heads == {"To Don Lorenzo de Cepeda, at Lima": 1,
                                 "Avila, December 30, 1561": 2}


def test_a_letter_out_of_order_fails():
    with pytest.raises(ValueError, match="after 1"):
        T.letters_chapters(SMALL_L, [("I", "s", _text("I\n\nTO A\n\nS.\n\nText.\n\nIII"))])


def test_the_avisos_after_the_last_letter_are_a_chapter_of_their_own():
    work = T.Work("l", "s", "letters", "Letters", 1561, "letter", 1, "source", kind="letters")
    chapters = T.letters_chapters(work, [("IV", "s4", _text(
        "I\n\nTO ONE\n\nA summary.\n\nText of it.\n\nTHREE AVISOS ADDRESSED BY ST. TERESA TO HER "
        "NUNS.\n\nI\n\nJESUS!\n\nGood companions benefit us.\n\nII\n\nJESUS!\n\nA second.\n\n"
        "END OF FOURTH & LAST VOLUME OF\n\nINDEX"))])
    assert [(c.key, c.label) for c in chapters] == [
        ("letter-1", "Letter 1. To One"),
        ("avisos", "Three Avisos Addressed by St. Teresa to Her Nuns")]
    assert chapters[1].paragraphs == ["Three Avisos Addressed by St. Teresa to Her Nuns", "I",
                                      "JESUS!", "Good companions benefit us.", "II", "JESUS!",
                                      "A second."]
    assert chapters[1].heads == {"Three Avisos Addressed by St. Teresa to Her Nuns": 1,
                                 "I": 2, "II": 2}


# --------------------------------------------------------------------------- the Letters' frozen text

LETTERS = T.WORKS[2]


@pytest.fixture(scope="module")
def letters():
    return T.build_document(LETTERS)


def test_the_letters_keep_teresas_words_and_leave_out_the_editors(letters):
    # Sol r1: invocations kept, the editors' summaries left out.
    for n in (49, 467, 469):
        start = next(p for p in letters.passages if p.chapter_key.endswith(f"/letter-{n}"))
        assert "\n\nJESUS!\n\n" in start.content, n
    for n in (42, 260):
        start = next(p for p in letters.passages if p.chapter_key.endswith(f"/letter-{n}"))
        assert "spiritual challenge of the friars" not in start.content.split("\n\n", 2)[2]
        assert "The Saint sends" not in start.content, n
    # The editors' asides are left out, her own stays (Sol fresh review).
    text = "\n\n".join(p.content for p in letters.passages)
    assert "Testimony is borne to the wonderful work" not in text     # after XL (editors')
    assert "A cross here stands for signature" not in text
    assert "The address of the letter is" not in text
    assert "(I meant to say that to-day is May 8.)" in text
    # A date line repeated before the signature is text, not a second heading (CCCCLV).
    for p in letters.passages:
        texts = [p.content[m["at"]:m["end"]] for m in (p.metadata or {}).get("headings") or []]
        assert len(texts) == len(set(texts)), p.anchor
