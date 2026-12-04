"""Teresa's works from scanned editions (5.6c): the adapter, `ingest/teresa_scans.py`.
The last tests read the frozen texts and skip without them."""
import json
import os
import re

import pytest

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

FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "ocr", "texts", f"{WAY.work}.json")
needs_text = pytest.mark.skipif(not os.path.exists(FROZEN), reason="no frozen text")


@pytest.fixture(scope="module")
def way():
    return T.build_document(WAY)


@needs_text
def test_the_frozen_text_passed_its_gate():
    from ocr.fixes import read_text
    assert read_text(WAY.work)["gate"] == "pass"


@needs_text
def test_the_way_holds_its_introduction_and_42_chapters_without_the_outlines(way):
    from headings import problems
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in way.passages))
    assert keys == ["introduction"] + [f"chapter-{n}" for n in range(1, 43)]
    first = {}
    for p in way.passages:
        first.setdefault(p.chapter_key.split("/", 1)[1], p)
    assert first["chapter-1"].content.startswith("1. This convent was founded")
    assert way.passages[-1].content.endswith("Amen.\n\nJesus.")
    for p in way.passages:
        assert p.metadata["text_source"] == "ocr"
        assert problems(p.content, (p.metadata or {}).get("headings")) == [], p.anchor
        for q in p.content.split("\n\n"):
            assert not re.match(r"^\d+\.\s[^.]{0,120}\.\s+2\.\s", q), (p.anchor, q[:60])   # an outline
            assert not re.search(r"[*†‡¶|{}¢®©~_+%€\\/]|\b[a-z]+\d|STANBROOK|MCMXIX", q), p.anchor
    petitions = [p.content[m["at"]:m["end"]] for p in way.passages
                 for m in (p.metadata or {}).get("headings") or [] if m["level"] == 2]
    assert "'Give Us This Day Our Daily Bread.'" in petitions and len(petitions) == 9
    assert len({p.anchor for p in way.passages}) == len(way.passages)


@needs_text
def test_the_passage_registry_holds_exactly_the_built_anchors(way):
    path = os.path.join(os.path.dirname(FROZEN), "..", "..", "registry", "passages", "medieval.jsonl")
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == way.id and r["status"] == "active"}
    assert active == {p.anchor for p in way.passages}
