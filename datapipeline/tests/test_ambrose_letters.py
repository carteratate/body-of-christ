"""S. Ambrose's Letters (Library of the Fathers 45), the ones NPNF2-10 leaves out (5.6a)."""
import re

import pytest

from ingest import ambrose_letters as al
from ocr.fixes import TEXTS_DIR, read_text


def _data(*passages, **more):
    return {"passages": [{"id": f"{n:04}", "text": "\n\n".join(p for p, _ in paras),
                          "settings": [s for _, s in paras],
                          "paragraph_pages": [str(n)] * len(paras), **more.get(f"p{n}", {})}
                         for n, paras in enumerate(passages, 1)]}


def _letters(*first, **more):
    """Every heading I to XCI, `first` in place of Letter I's text."""
    numerals = [f"LETTER {al_roman(n)}." for n in range(2, 92)]
    return _data([("LETTER I. [A.D.379]", "quote"), *first[0]], *first[1:],
                 *[[(h, "quote"), ("1. IT is.", "")] for h in numerals], **more)


def al_roman(n: int) -> str:
    out = ""
    for value, sign in ((90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"),
                        (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + sign, n - value
    return out


def test_a_letter_leaves_out_its_summary_and_address():
    out = al.sections(_letters([("The summary.", "quote sm"), ("AMBROSE TO GRATIAN.", ""),
                                ("1. IT was not that I lacked.", ""), ("2. Farewell.", "")]))
    assert (out[0].key, out[0].label) == ("letter-1", "Letter I, To the Emperor Gratian")
    assert out[0].paragraphs == ["1. It was not that I lacked.", "2. Farewell."]
    keys = {s.key for s in out}
    assert not keys & {f"letter-{n}" for n in al.HELD | al.LATIN}
    assert len(out) == 91 - len(al.HELD | al.LATIN)


def test_a_passage_that_continues_joins_the_paragraph_before_it():
    out = al.sections(_letters([("1. We are heirs of God and", "")],
                               [("joint heirs with Christ.", "")], p2={"continues": True}))
    assert out[0].paragraphs == ["1. We are heirs of God and joint heirs with Christ."]


def test_a_missing_letter_stops_the_build():
    data = _letters([("1. IT was.", "")])
    del data["passages"][5]
    with pytest.raises(ValueError, match="missing or out of order"):
        al.sections(data)


@pytest.mark.parametrize("raw,want", [
    ("the Council ,", "the Council,"), ("said; ' We have", "said; 'We have"),
    ("the crow's eyes ' as", "the crow's eyes' as"), ("me here.' ' You are", "me here.' 'You are"),
    ("judgement .'", "judgement.'"), ("one -- two", "one\u2014two"), ("S.Paul", "S. Paul")])
def test_tidy(raw, want):
    assert al.tidy(raw) == want


built = pytest.mark.skipif(not (TEXTS_DIR / f"{al.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@built
def test_the_work_builds():
    doc = al.build_document()
    assert (doc.author, doc.collection) == ("Ambrose", "church-fathers")
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert len(labels) == 81 and labels[-1] == "Letter XCI, To Candidianus"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    authors = {p.chapter_key.split("/")[-1]: p.passage_author for p in doc.passages
               if p.passage_author}
    assert authors == {"gratian": "Emperor Gratian", "council-of-aquileia": "Council of Aquileia",
                       "siricius": "Pope Siricius", "bonosus": "Anonymous"}
    assert {p.chapter_key.split("/")[-1] for p in doc.passages if p.note} == {"letter-23"}


@built
def test_the_text_is_clear_of_the_transcriptions_slips():
    for p in al.build_document().passages:
        assert not re.search(r"^[a-z]", p.content, re.M), p.anchor
        assert not re.search(r"[*#]| [,;:?!]| ' |--|\b0\b|LETTER ", p.content), p.anchor
        assert not re.search(r"\b(the the|a a|her her|is is|what what)\b", p.content), p.anchor
        assert not re.search(r"""[,.;:?!]["'][A-Za-z]|[a-z][,.;:?!][A-Za-z]""", p.content), p.anchor


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "lf-ambrose-letters); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(al.WORK)["gate"] == "pass"
