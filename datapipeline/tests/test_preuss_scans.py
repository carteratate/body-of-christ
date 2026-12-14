"""The Pohle-Preuss and Koch-Preuss volumes from scanned editions (5.6c): the adapter,
`ingest/preuss_scans.py`, and each volume's outline. The volume tests read the frozen text
and skip without it."""
import json
from pathlib import Path

import pytest

from headings import problems
from ingest import preuss_scans as P
from ocr.fixes import TEXTS_DIR, read_text
from ocr.label import is_scanned

GOD = P.GOD
CALLS = Path(__file__).parent / "fixtures" / "preuss_spaced_calls"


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
    ("Wisdom XIII, 1 sqq.", "Wisdom XIII, 1 sqq."),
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
    ("attended by 380 bishops", "attended by 380 bishops"),
    ("occurs 150 times in Genesis", "occurs 150 times in Genesis"),
    ("as, e. g., 2 × 2 = 4", "as, e. g., 2 × 2 = 4"),
    ("The figure 1 is consequently", "The figure 1 is consequently"),
    ("I am Who am.”1 And", "I am Who am.” And"),             # curly quotes
    ("died!” 12 The assembled", "died!” The assembled"),
    ("(A. D. 675.11) and A. D. 380,29 then", "(A. D. 675.) and A. D. 380, then"),
    ("(+ after 394). In", "(+ after 394). In"),
    ("textum 1 Ioa. V, 7", "textum 1 Ioa. V, 7"),
    ("A. D. 529. Canon 15 says:", "A. D. 529. Canon 15 says:"),   # a council's canon
])
def test_the_call_rule_keeps_scripture_and_takes_preuss_calls(text, kept):
    assert P.strip_calls(text) == kept
TRINITY = P.TRINITY
AUTHOR = P.AUTHOR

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


def _data(*paragraphs):
    return {"work": GOD.work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group)}
                         for k, group in enumerate(paragraphs, 1)]}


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


def _frozen(volume):
    if not (TEXTS_DIR / f"{volume.work}.json").exists():
        pytest.skip("frozen text not present")
    return P.build_document(volume)


def test_god_his_knowability_builds_whole():
    doc = _frozen(GOD)
    assert doc.id == "9a27559c-f03a-55e9-b483-e755273ae75e"
    assert len(doc.passages) == 243
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(GOD.work) if e["kind"] == "section"]
    assert chapters == [f"{GOD.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The General Introduction and the Prefatory Remarks; Part I's two chapters (20
    # sections with their articles), Part II with its three chapters (11) and Part III
    # with its four (38).
    assert groups == {"introduction": 1, "prefatory-remarks": 1, "part-1": 20,
                      "part-2": 11, "part-3": 38}
    assert doc.year == 1911 and doc.metadata["genre"] == "treatise"
    # The Readings lists are left out (Carter, 9 Dec 2026), the one the OCR garbled too.
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Scholz, Handbuch der Theologie" not in text
    # The book's title over Part I is left out.
    assert "HIS KNOWABILITY, ESSENCE, AND ATTRIBUTES" not in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(GOD.title), p.anchor
    # The figures set off by a space, each read: those taken off as calls and those kept as
    # references (pinned, so a change to the rule, or a new volume, shows both lists).
    pinned = json.loads((CALLS / f"{GOD.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(GOD) == pinned


def test_the_divine_trinity_builds_whole():
    doc = _frozen(TRINITY)
    assert doc.id == "32aec1c2-37a6-55a1-8a66-9b6c50cde27f"
    assert len(doc.passages) == 146
    assert doc.metadata["source_key"] == \
        "theologians/divinetrinitydog00pohluoft/divine-trinity"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(TRINITY.work) if e["kind"] == "section"]
    assert chapters == [f"{TRINITY.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introductory Remarks; Part I with its four chapters (28 sections with their
    # articles) and Part II with its three (5).
    assert groups == {"introductory-remarks": 1, "part-1": 28, "part-2": 5}
    assert doc.year == 1912 and doc.metadata["genre"] == "treatise"
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{TRINITY.slug}/part-1"] == \
        "Part I: The Holy Trinity in Unity, or the Threefold Personality of God"
    assert labels[f"{TRINITY.slug}/part-1/chapter-2/section-1/article-2"] == \
        "Part I, Chapter II, Section 1, Article 2: The Modalism of Sabellius"
    assert labels[f"{TRINITY.slug}/part-2/chapter-3"] == \
        "Part II, Chapter III: The Unity of Mutual Inexistence, or Perichoresis"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    # Part II's first chapter is a group: its headings open its first section.
    opening = first[f"{TRINITY.slug}/part-2/chapter-1/section-1"]
    assert opening.content.startswith(
        "Chapter I\n\nOneness of Nature, or the Consubstantiality of the Three Divine "
        "Persons\n\nSection 1\n\nTritheism and the Church\n\n")
    assert [(m["role"], m.get("level")) for m in opening.metadata["headings"]] == [
        ("heading", 2), ("heading", 2), ("heading", 3), ("heading", 3)]
    # The Readings lists known by their opening are left out (Carter, 9 Dec 2026).
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Drach, De Harmonie" not in text
    # The book's title over the Introductory Remarks is left out.
    assert first[f"{TRINITY.slug}/introductory-remarks"].content.startswith(
        "Introductory Remarks\n\n1. It belongs to the first treatise")
    assert "THE DIVINE TRINITY" not in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(TRINITY.title), p.anchor
    pinned = json.loads((CALLS / f"{TRINITY.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(TRINITY) == pinned


def test_god_the_author_of_nature_builds_whole():
    doc = _frozen(AUTHOR)
    assert doc.id == "b0f117c0-2938-5bbd-902e-2920b2f3647d"
    assert len(doc.passages) == 166
    assert doc.metadata["source_key"] == \
        "theologians/GodTheAuthorOfNature/god-author-nature-supernatural"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(AUTHOR.work) if e["kind"] == "section"]
    assert chapters == [f"{AUTHOR.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction; Part I with its three chapters (16 sections with their articles)
    # and Part II with its three (28).
    assert groups == {"introduction": 1, "part-1": 16, "part-2": 28}
    # Dated by its first publication (copyright 1912); the credit names the second edition
    # the scan prints (St. Louis, 1916), the one transcribed.
    assert doc.year == 1912 and doc.metadata["genre"] == "treatise"
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{AUTHOR.slug}/part-1"] == "Part I: Creation Considered as a Divine Act"
    assert labels[f"{AUTHOR.slug}/part-2/chapter-2/section-3/article-1"] == \
        "Part II, Chapter II, Section 3, Article 1: The Sin of Adam Considered as the First " \
        "Sin, and Its Effects on Our Proto-Parents"
    assert labels[f"{AUTHOR.slug}/part-2/chapter-3"] == "Part II, Chapter III: Christian Angelology"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    # Part I's first chapter is a group: its headings open its first section.
    opening = first[f"{AUTHOR.slug}/part-1/chapter-1/section-1"]
    assert opening.content.startswith(
        "Chapter I\n\nThe Beginning of the World, or Creation as a Production out of "
        "Nothing\n\nSection 1\n\nThe Dogma\n\n")
    assert [(m["role"], m.get("level")) for m in opening.metadata["headings"]] == [
        ("heading", 2), ("heading", 2), ("heading", 3), ("heading", 3)]
    assert first[f"{AUTHOR.slug}/introduction"].content.startswith(
        "Introduction\n\nIn two previous volumes we considered God")
    # The Readings lists known by their opening are left out (Carter, 9 Dec 2026).
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Stentrup, Das Dogma" not in text
    # A council's canons keep their numbers; the Hebrew verb the OCR dropped is restored.
    assert "Canon 3 anathematizes" in text and "Canon 15 says" in text
    assert "such verbs as עָשָׂה and יָצַר, which" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(AUTHOR.title), p.anchor
    pinned = json.loads((CALLS / f"{AUTHOR.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(AUTHOR) == pinned
