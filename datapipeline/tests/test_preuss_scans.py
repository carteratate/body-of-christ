"""The Pohle-Preuss and Koch-Preuss volumes from scanned editions (5.6c): the adapter,
`ingest/preuss_scans.py`, and each volume's outline. The volume tests read the frozen text
and skip without it."""
import pytest

from headings import problems
from ingest import preuss_scans as P
from ocr.fixes import TEXTS_DIR
from ocr.label import is_scanned

GOD = P.GOD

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
    # vol. I, p. 143: the OCR's reading of "READINGS", left as read in a list left out.
    ("RiAbiKGS: — Scholz, Handbuch der Theologie des Alten Bundes.", True),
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
