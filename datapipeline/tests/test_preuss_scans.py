"""The Pohle-Preuss and Koch-Preuss volumes from scanned editions (5.6c): the adapter,
`ingest/preuss_scans.py`, and each volume's outline. The volume tests read the frozen text."""
import json
import re
from functools import cache, partial
from pathlib import Path

import pytest

from headings import problems
from ingest import preuss_scans as P
from ocr.fixes import read_text
from ocr.label import is_scanned
from tests.scan_world import frozen_text

GOD = P.GOD
CALLS = Path(__file__).parent / "fixtures" / "preuss_spaced_calls"
REGISTRY = Path(__file__).parents[1] / "registry" / "passages" / "medieval.jsonl"


def _spaced_figures(volume) -> dict[str, list[str]]:
    """Every figure set off by a space that the call rule weighs in a volume, with its
    context: those it takes off as note calls and those it keeps as numbers the text means."""
    out: dict[str, list[str]] = {"removed": [], "kept": []}
    for p in read_text(volume.work)["passages"]:
        text = P._CALL.sub("", p["text"])
        for m in P._SPACED_CALL.finditer(text):
            kind = "kept" if P._keeps(text, m.start()) else "removed"
            out[kind].append(f"{p['id']}: {text[max(0, m.start() - 30):m.end() + 12]}")
    return out


@pytest.mark.parametrize("text, kept", [
    ("1 Cor. II, 7 sqq.", "1 Cor. II, 7 sqq."),           # a book's number, a verse
    ("as in 1 Cor. XV, 44 (", "as in 1 Cor. XV, 44 ("),
    ("(John I, 14)", "(John I, 14)"),                     # the chapter numeral I
    ("(prop. 23)", "(prop. 23)"),
    ("some 2,500 times", "some 2,500 times"),
    ("face to face.24c Now", "face to face. Now"),        # Preuss's lettered call
    ("Gregory of Nyssa 12a already", "Gregory of Nyssa already"),
    ("everything.\" 158 And", "everything.\" And"),          # three figures
    ("Novatian (A.D. 250), who", "Novatian (A.D. 250), who"),  # dates and counts
    ("When (about 360) Macedonius", "When (about 360) Macedonius"),
    ("thes. 6 and 7, Romae", "thes. 6 and 7, Romae"),
    ("Edinburgh, 5 vols.", "Edinburgh, 5 vols."),
    ("I am Who am.”1 And", "I am Who am.” And"),             # curly quotes
    ("died!” 12 The assembled", "died!” The assembled"),
    ("(A. D. 675.11) and A. D. 380,29 then", "(A. D. 675.) and A. D. 380, then"),
    ("as 99:1. Again, as 1:3. Then", "as 99:1. Again, as 1:3. Then"),  # ratios
    ("Gal. IV,4sq.: “ Misit", "Gal. IV,4sq.: “ Misit"),
    ("ἐπὶ τῷ ὀνόματι10 occur", "ἐπὶ τῷ ὀνόματι occur"),        # a call after Greek
    ("ἡ φυσική 1 ἕνωσις", "ἡ φυσική ἕνωσις"),
    ("ex intelligentiâ86 procedit", "ex intelligentiâ procedit"),  # accented Latin
    ("de gratiâ 115 Christi", "de gratiâ Christi"),
    ("formed man.” 8 John of Damascus", "formed man.” John of Damascus"),  # not a book
    ("we all die.” 1 Tim. II, 14", "we all die.” 1 Tim. II, 14"),
    ("as in 1 John II, 3 and 1 John 3, 9", "as in 1 John II, 3 and 1 John 3, 9"),
    # A section sign before its figure is the text's, not a note's mark.
    ("which we have adopted in §2, we", "which we have adopted in §2, we"),
    ("a word § and its note", "a word and its note"),
    ("but of God.” 48 John III, 5", "but of God.” John III, 5"),   # past the 4 books
    ("of Kings.” 4 Kings II, 11", "of Kings.” 4 Kings II, 11"),
    # A call right before an Epistle's number leaves the number (Koch, vol. I, p. 150).
    ("over it.\" 29 1 Cor. X, 13: \"God", "over it.\" 1 Cor. X, 13: \"God"),
    ("bear it.\"30 1 Pet. V, 9: \"Whom", "bear it.\" 1 Pet. V, 9: \"Whom"),
    ("and A. Vermeersch, S. J.,89a to whom", "and A. Vermeersch, S. J., to whom"),
    # A section sign before its figure is the text's, not a note's mark (Koch, vol. II).
    ("hinders marriage (can. 1058, § 1), and", "hinders marriage (can. 1058, § 1), and"),
    ("the same illness20). Nor", "the same illness). Nor"),
])
def test_the_call_rule_keeps_scripture_and_takes_preuss_calls(text, kept):
    assert P.strip_calls(text) == kept

OUTLINE = [
    {"kind": "section", "level": 1, "key": "introduction",
     "label": "General Introduction", "short": "General Introduction",
     "paras": ["GENERAL INTRODUCTION"], "show": ["General Introduction"]},
    {"kind": "group", "level": 1, "key": "part-1", "paras": ["PART I", "THE KNOWABILITY OF GOD"],
     "show": ["Part I", "The Knowability of God"]},
    {"kind": "section", "level": 2, "key": "part-1/chapter-1",
     "label": "Part I, Chapter I: Human Reason Can Know God", "short": "Part I, Chapter I",
     "paras": ["CHAPTER I", "HUMAN REASON CAN KNOW GOD"],
     "show": ["Chapter I", "Human Reason Can Know God"]},
]
_data = partial(frozen_text, work=GOD.work)


@pytest.mark.parametrize("text, readings", [
    ("Readings: — Kleutgen, De Ipso Deo, p. 1.", True),
    ("READINGS. — Scheeben, Dogmatik, Vol. I.", True),
    ("General Readings: — Hurter, Compendium.", True),
    ("Readings of the Fathers show this plainly.", False),
    ("a) Theology is a science.", False),
])
def test_a_readings_list_is_known_by_its_opening(text, readings):
    assert P.is_readings(text) is readings


def test_the_build_leaves_the_readings_out_and_takes_its_headings_from_the_outline():
    data = _data(
        ["GENERAL INTRODUCTION", "1. Theology is the science of faith.",
         "Readings: — Hunter, Outlines of Dogmatic Theology, I."],
        ["PART I", "THE KNOWABILITY OF GOD", "CHAPTER I", "HUMAN REASON CAN KNOW GOD",
         "God can be known from His works."],
        ["READINGS. — Kleutgen, De Ipso Deo."])
    doc = P.build_document(GOD, data, OUTLINE)
    assert [(p.chapter_key, p.chapter_label) for p in doc.passages] == [
        ("god-knowability-essence-attributes/introduction", "General Introduction"),
        ("god-knowability-essence-attributes/part-1/chapter-1",
         "Part I, Chapter I: Human Reason Can Know God")]
    intro, chapter = doc.passages
    assert intro.content == "General Introduction\n\n1. Theology is the science of faith."
    # A group's headings open its first section.
    assert chapter.content == ("Part I\n\nThe Knowability of God\n\nChapter I\n\n"
                               "Human Reason Can Know God\n\nGod can be known from His works.")
    assert [(m["role"], m.get("level")) for m in chapter.metadata["headings"]] == [
        ("heading", 1), ("heading", 1), ("heading", 2), ("heading", 2)]
    assert all(is_scanned(p) for p in doc.passages)
    assert doc.collection == "medieval" and doc.author == P.POHLE
    assert doc.metadata["source_key"] == \
        "theologians/V01GodHisKnowability/god-knowability-essence-attributes"


def test_a_heading_out_of_place_is_refused():
    data = _data(["GENERAL INTRODUCTION", "Text.", "CHAPTER I", "HUMAN REASON CAN KNOW GOD",
                  "PART I", "THE KNOWABILITY OF GOD", "Text."])
    with pytest.raises(ValueError):
        P.build_document(GOD, data, OUTLINE)


@cache
def _frozen(volume):
    return P.build_document(volume)


@cache
def _registered() -> dict[str, set[str]]:
    """The active anchors of each document in the passage registry."""
    out: dict[str, set[str]] = {}
    with open(REGISTRY, encoding="utf-8") as f:
        for row in (json.loads(line) for line in f if line.strip()):
            if row["status"] == "active":
                out.setdefault(row["document_id"], set()).add(row["anchor"])
    return out


@pytest.mark.parametrize("volume", P.VOLUMES, ids=lambda v: v.work)
def test_each_volume_builds_its_outline(volume):
    doc = _frozen(volume)
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert list(dict.fromkeys(p.chapter_key for p in doc.passages)) == [
        f"{volume.slug}/{k}" for k in outline]
    # A change that moves a cut must reconcile the passage registry in the same PR.
    assert _registered()[doc.id] == {p.anchor for p in doc.passages}
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
        # The Readings lists are left out (Carter, 9 Dec 2026).
        assert not any(P.is_readings(q) for q in p.content.split("\n\n")), p.anchor
    # The figures set off by a space, each read: those taken off as calls and those kept as
    # references (pinned, so a change to the rule, or a new volume, shows both lists).
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


@pytest.mark.parametrize("volume", P.VOLUMES, ids=lambda v: v.work)
def test_no_passage_is_cut_at_a_saints_name(volume):
    doc = _frozen(volume)
    # Not inside the name ("the lead of St. | Thomas").
    assert not [p.anchor for p in doc.passages if re.search(r"\bS[ts]\.$", p.content)]
    # Nor just before one, in the middle of the sentence ("Let us again quote | St. Thomas").
    assert not [q.anchor for p, q in zip(doc.passages, doc.passages[1:])
                if re.match(r"S[ts]\. ", q.content) and not re.search(r"""[.!?:]["”’')]*$""", p.content)]


def test_a_saints_name_is_kept_with_its_sentence():
    def kept(text):
        return P._SAINT.search(text)[0]
    assert kept("It is so. Let us quote St. Thomas here.") == "Let us quote St. Thomas"
    assert kept("(It is so.) Let us quote St. Thomas here.") == "Let us quote St. Thomas"
    assert kept("It is so. This all hold (Cfr. St. Thomas).") == "This all hold (Cfr. St. Thomas)."


def test_the_two_tables_of_notions_stay_with_their_explanation():
    """Pp. 241-242's tables, set Person by Person (Carter, 21 Dec 2026). The first's six
    entries reduce to five Notions, active spiration being shared; the second is a list
    Pohle rejects. Neither may be read, or retrieved, without the words that say so."""
    doc = _frozen(P.TRINITY)
    first, second = (next(p.content for p in doc.passages if entry in p.content)
                     for entry in ("Pater: a) innascibilitas", "Pater: a) non generatur"))
    assert first == second
    assert ("The subjoined scheme will make our meaning clearer:\n\n"
            "Pater: a) innascibilitas; b) generatio activa; c) spiratio activa.\n\n"
            "Filius: a) generatio passiva; b) spiratio activa.\n\n"
            "Spiritus S.: a) spiratio passiva.\n\n"
            "Hence there can be no more than six Notions. Since, however, spiratio activa is "
            "common to both Father and Son, theologians usually reduce the number to five."
            ) in first
    assert ("Negative marks of distinction cannot be counted as Notions; else the list of "
            "divine Notions would contain twelve, to-wit:\n\n"
            "Pater: a) non generatur; b) sed generat; c) non spiratur; d) sed spirat.\n\n"
            "Filius: a) non generat; b) sed generatur; c) non spiratur; d) sed spirat.\n\n"
            "Spiritus S.: a) non generatur; b) non generat; c) non spirat; d) sed spiratur."
            "\n\nb) Only such negative marks are really and properly Notions") in first


def test_an_hour_and_a_contraction_are_not_note_calls():
    # Koch IV, pp. 118 and 329.
    assert P.strip_calls("Prime to 6 A. M., Terce to 9 A. M.; None to 3 P. M.; Vespers.34") == \
        "Prime to 6 A. M., Terce to 9 A. M.; None to 3 P. M.; Vespers."
    assert P.strip_calls("a minister who can’t strike ile") == "a minister who can’t strike ile"
