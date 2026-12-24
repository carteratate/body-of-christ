"""The Pohle-Preuss and Koch-Preuss volumes from scanned editions (5.6c): the adapter,
`ingest/preuss_scans.py`, and each volume's outline. The volume tests read the frozen text
and skip without it."""
import json
import re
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
    ("as 99:1. Again, as 1:3. Then", "as 99:1. Again, as 1:3. Then"),  # ratios
    ("Gal. IV,4sq.: “ Misit", "Gal. IV,4sq.: “ Misit"),
    ("ἐπὶ τῷ ὀνόματι10 occur", "ἐπὶ τῷ ὀνόματι occur"),        # a call after Greek
    ("ὁ παντοκράτωρ67 to whom", "ὁ παντοκράτωρ to whom"),
    ("ἡ φυσική 1 ἕνωσις", "ἡ φυσική ἕνωσις"),
    ("ex intelligentiâ86 procedit", "ex intelligentiâ procedit"),  # accented Latin
    ("de gratiâ 115 Christi", "de gratiâ Christi"),
    ("formed man.” 8 John of Damascus", "formed man.” John of Damascus"),  # not a book
    ("we all die.” 1 Tim. II, 14", "we all die.” 1 Tim. II, 14"),
    ("of Satan.” 2 Cor. XI, 3", "of Satan.” 2 Cor. XI, 3"),
    ("as in 1 John II, 3 and 1 John 3, 9", "as in 1 John II, 3 and 1 John 3, 9"),
    # A section sign before its figure is the text's, not a note's mark.
    ("which we have adopted in §2, we", "which we have adopted in §2, we"),
    ("a word § and its note", "a word and its note"),
    ("A. D. 529. Canon 15 says:", "A. D. 529. Canon 15 says:"),   # a council's canon
    ("et gratiâ 115 apud Deum", "et gratiâ apud Deum"),   # after a Latin circumflex
    ("solâ intelligentiâ86 quae", "solâ intelligentiâ quae"),
    ("ἕνωσις φυσική1 and μία", "ἕνωσις φυσική and μία"),   # after a Greek word
    ("on the Cross (Article 1) and then", "on the Cross (Article 1) and then"),
    ("particularly Chapters 8 to 10. As", "particularly Chapters 8 to 10. As"),
    ("the proposition (No. 73) of Baius", "the proposition (No. 73) of Baius"),
    ("of which numbers 15 to 22 refer", "of which numbers 15 to 22 refer"),
    # A canon's number, small letter included.
    ("expressly condemned in canon 3 of the same", "expressly condemned in canon 3 of the same"),
    # A birth year.
    ("Tertullian of Carthage (b. 160) can be cited", "Tertullian of Carthage (b. 160) can be cited"),
    ("but of God.” 48 John III, 5", "but of God.” John III, 5"),   # past the 4 books
    ("of Kings.” 4 Kings II, 11", "of Kings.” 4 Kings II, 11"),
    # A call right before an Epistle's number leaves the number (Koch, vol. I, p. 150).
    ("over it.\" 29 1 Cor. X, 13: \"God", "over it.\" 1 Cor. X, 13: \"God"),
    ("bear it.\"30 1 Pet. V, 9: \"Whom", "bear it.\" 1 Pet. V, 9: \"Whom"),
    ("and A. Vermeersch, S. J.,89a to whom", "and A. Vermeersch, S. J., to whom"),
    # A section sign before its figure is the text's, not a note's mark (Koch, vol. II).
    ("hinders marriage (can. 1058, § 1), and", "hinders marriage (can. 1058, § 1), and"),
    ("Canon 1065 (§ 1) exhorts", "Canon 1065 (§ 1) exhorts"),
    ("the same illness20). Nor", "the same illness). Nor"),
    # A count is not a call.
    ("by Quesnel, 101 of whose propositions", "by Quesnel, 101 of whose propositions"),
])
def test_the_call_rule_keeps_scripture_and_takes_preuss_calls(text, kept):
    assert P.strip_calls(text) == kept
TRINITY = P.TRINITY
AUTHOR = P.AUTHOR
CHRISTOLOGY = P.CHRISTOLOGY
SOTERIOLOGY = P.SOTERIOLOGY
MARIOLOGY = P.MARIOLOGY
GRACE = P.GRACE
SACRAMENTS_1 = P.SACRAMENTS_1
SACRAMENTS_2 = P.SACRAMENTS_2
SACRAMENTS_3 = P.SACRAMENTS_3
SACRAMENTS_4 = P.SACRAMENTS_4
ESCHATOLOGY = P.ESCHATOLOGY
MORAL_INTRODUCTION = P.MORAL_INTRODUCTION
MORAL_SIN = P.MORAL_SIN
MORAL_SELF = P.MORAL_SELF
MORAL_GOD = P.MORAL_GOD
MORAL_FELLOWMEN = P.MORAL_FELLOWMEN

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
    # A short title for readers; the full one and the edition stay in the metadata.
    assert doc.title == "God"
    assert doc.metadata["bibliography"] == {
        "full_title": "God: His Knowability, Essence, and Attributes",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. I",
        "edition": "Authorized English version with some abridgement and added references",
        "place": "St. Louis", "publisher": "B. Herder", "year": 1911, "copyright": 1911,
        "nihil_obstat": "14 Dec. 1910", "imprimatur": "15 Dec. 1910"}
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
    assert doc.title == "The Divine Trinity"
    assert doc.metadata["bibliography"]["full_title"] == "The Divine Trinity: A Dogmatic Treatise"
    assert doc.metadata["bibliography"]["copyright"] == 1911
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


def test_the_two_tables_of_notions_stay_with_their_explanation():
    """Pp. 241-242's tables, set Person by Person (Carter, 21 Dec 2026). The first's six
    entries reduce to five Notions, active spiration being shared; the second is a list
    Pohle rejects. Neither may be read, or retrieved, without the words that say so."""
    doc = _frozen(TRINITY)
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
    assert doc.title == "God, the Author of Nature and the Supernatural"
    assert doc.metadata["bibliography"]["full_title"] == (
        "God the Author of Nature and the Supernatural (De Deo Creante et "
        "Elevante): A Dogmatic Treatise")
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


def test_christology_builds_whole():
    doc = _frozen(CHRISTOLOGY)
    assert doc.id == "a399e1c3-2b63-5bdb-a711-536ec5318f21"
    assert len(doc.passages) == 141
    assert doc.metadata["source_key"] == "theologians/christology00pohluoft/christology"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(CHRISTOLOGY.work) if e["kind"] == "section"]
    assert chapters == [f"{CHRISTOLOGY.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Pohle's Preface and the Introduction; Part I with its two chapters (7 sections with
    # their articles) and Part II with its two (16); the Appendix on Nestorius.
    assert groups == {"preface": 1, "introduction": 1, "part-1": 7, "part-2": 16, "appendix": 1}
    # Dated by its first publication (copyright 1913); the credit names the second edition
    # the scan prints (St. Louis, 1916), the one transcribed.
    assert doc.year == 1913 and doc.metadata["genre"] == "treatise"
    assert doc.title == "Christology"
    assert doc.metadata["bibliography"]["full_title"] == (
        "Christology: A Dogmatic Treatise on the Incarnation")
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{CHRISTOLOGY.slug}/part-1"] == \
        "Part I: Duality in Unity, or the Constitutive Elements of Christ"
    assert labels[f"{CHRISTOLOGY.slug}/part-2/chapter-2/section-2/article-1"] == \
        "Part II, Chapter II, Section 2, Article 1: The Ethical Perfection of Christ's Human " \
        "Will, or His Holiness"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    # Part I's second chapter's first section is a group: its headings open its first article.
    opening = first[f"{CHRISTOLOGY.slug}/part-1/chapter-2/section-1/article-1"]
    assert opening.content.startswith(
        "Section 1\n\nReality and Integrity of Christ's Sacred Humanity\n\nArticle 1\n\n"
        "The Reality of Christ's Sacred Humanity, as Defined Against the Docetae\n\n")
    assert [(m["role"], m.get("level")) for m in opening.metadata["headings"]] == [
        ("heading", 3)] * 4
    assert first[f"{CHRISTOLOGY.slug}/preface"].content.startswith(
        "Preface\n\nIn treating of God as the Author of Nature and the Supernatural, we showed")
    assert first[f"{CHRISTOLOGY.slug}/appendix"].content.startswith(
        "Appendix\n\nIn the text (pp. 90 sq.) we have given")
    # The Readings lists known by their opening are left out (Carter, 9 Dec 2026).
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Garnerius, De Haeresi" not in text
    # Calls after a circumflex or a Greek word are taken off; the build check's fixes hold.
    assert "et gratiâ apud Deum" in text and "ἕνωσις φυσική and μία" in text
    assert "β) External proofs" in text and "in the past; (3) the Logos" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(CHRISTOLOGY.title), p.anchor
    pinned = json.loads((CALLS / f"{CHRISTOLOGY.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(CHRISTOLOGY) == pinned


def test_soteriology_builds_whole():
    doc = _frozen(SOTERIOLOGY)
    assert doc.id == "e4234764-0a5c-5f4a-a572-6138b0d4886a"
    assert len(doc.passages) == 76
    assert doc.metadata["source_key"] == "theologians/soteriology00pohluoft/soteriology"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(SOTERIOLOGY.work) if e["kind"] == "section"]
    assert chapters == [f"{SOTERIOLOGY.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction; Part I with its Prefatory Remarks and two chapters (11 sections with
    # their articles) and Part II with its three chapters (4). No preface in this volume.
    assert groups == {"introduction": 1, "part-1": 12, "part-2": 5}
    # Dated 1914, its title page's year (Carter, 22 Dec 2026); the copyright is 1913.
    assert doc.year == 1914 and doc.metadata["genre"] == "treatise"
    assert doc.title == "Soteriology"
    assert doc.metadata["bibliography"]["full_title"] == (
        "Soteriology: A Dogmatic Treatise on the Redemption")
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{SOTERIOLOGY.slug}/part-1"] == "Part I: The Work of Redemption"
    # The print closes this title with a stop; the label does not.
    assert labels[f"{SOTERIOLOGY.slug}/part-1/chapter-2/section-1/article-2"] == \
        "Part I, Chapter II, Section 1, Article 2: The Dogma of Christ's Vicarious Atonement " \
        "Proved from Revelation"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    assert first[f"{SOTERIOLOGY.slug}/part-1"].content.startswith(
        "Part I\n\nThe Work of Redemption\n\nPrefatory Remarks\n\nThe Redemption could not")
    # Part I's second chapter's first section is a group: its headings open its first article.
    opening = first[f"{SOTERIOLOGY.slug}/part-1/chapter-2/section-1/article-1"]
    assert opening.content.startswith(
        "Chapter II\n\nThe Redemption of the Human Race Through Christ's Vicarious Atonement"
        "\n\nSection 1\n\nThe Reality of Christ's Vicarious Atonement\n\nArticle 1\n\n"
        "Vicarious Atonement Defined\n\n")
    assert first[f"{SOTERIOLOGY.slug}/introduction"].content.startswith(
        "Introduction\n\nChristology deals with the Person of our Divine Redeemer")
    # The Readings lists known by their opening are left out (Carter, 9 Dec 2026).
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Billuart, De Incarnatione" not in text and "Le Sacrifice de" not in text
    # The book's own divisions keep their figures; the build check's fixes hold.
    assert "(Article 1) and then" in text and "Chapters 8 to 10" in text
    assert "de Ratione Salutis Nostrae ex Sermonibus" in text
    assert '(5) The "chastisement of our peace was upon him;" (6)' in text
    assert "3. Speculations Regarding the Location of the Limbo.—" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(SOTERIOLOGY.title), p.anchor
    pinned = json.loads((CALLS / f"{SOTERIOLOGY.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(SOTERIOLOGY) == pinned


def test_mariology_builds_whole():
    doc = _frozen(MARIOLOGY)
    assert doc.id == "7604c0e5-a364-53d4-bfe4-ff73f81e1774"
    assert len(doc.passages) == 76
    assert doc.metadata["source_key"] == "theologians/mariologydogmati00pohl/mariology"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(MARIOLOGY.work) if e["kind"] == "section"]
    assert chapters == [f"{MARIOLOGY.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction, Part I with its two chapters (5 sections), Part II with its two (9),
    # and the Appendix with its three chapters (4).
    assert groups == {"introduction": 1, "part-1": 5, "part-2": 9, "appendix": 4}
    # Its first edition, St. Louis 1914 (copyright 1914): no first_published.
    assert doc.year == 1914 and doc.metadata["genre"] == "treatise"
    assert doc.title == "Mariology"
    assert doc.metadata["bibliography"]["full_title"] == (
        "Mariology: A Dogmatic Treatise on the Blessed Virgin Mary, Mother of "
        "God, with an Appendix on the Worship of the Saints, Relics, and Images")
    assert doc.metadata["bibliography"]["supplied_pages"] == [
        {"page": "2", "scan": "mariologydogmati00pohl_0", "leaf": 10, "reason": "blank",
         "url": "https://archive.org/details/mariologydogmati00pohl_0/page/n10"}]
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{MARIOLOGY.slug}/part-1"] == \
        "Part I: Mary's Divine Motherhood as the Source of All Her Prerogatives"
    assert labels[f"{MARIOLOGY.slug}/appendix/chapter-3"] == \
        "Appendix, Chapter III: The Worship of Images"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    # The scan's p. 2 is a blank leaf; its Introduction is read from another copy of the
    # same edition (mariologydogmati00pohl_0, leaf n10), its two notes' calls left out.
    assert first[f"{MARIOLOGY.slug}/introduction"].content == (
        "Introduction\n\nMariology is that part of Dogmatic Theology which treats of the "
        "Blessed Virgin Mary, the Mother of our Divine Redeemer.\n\nMariology is closely "
        "related to both Christology and Soteriology. Mary is truly Deipara because Christ is "
        "truly Godman. As His mother she is the mother of our Redeemer, and thus intimately "
        "bound up with the atonement.\n\nThe chief prerogative of the Blessed Virgin is her "
        "divine motherhood. From it flow all her other prerogatives. Hence Mariology naturally "
        "falls into two main divisions: (1) The divine motherhood of Mary considered as the "
        "source of all her prerogatives, and (2) These prerogatives considered in themselves.")
    assert first[f"{MARIOLOGY.slug}/part-1"].content.startswith(
        "Part I\n\nMary's Divine Motherhood as the Source of All Her Prerogatives\n\n"
        "The Blessed Virgin Mary is really and truly the Mother of God.")
    # The print's title has no comma after "Saints"; kept as printed.
    assert first[f"{MARIOLOGY.slug}/appendix"].content.startswith(
        "Appendix\n\nOn the Worship of the Saints Relics, and Images\n\nThe worship due")
    # The Readings lists known by their opening are left out (Carter, 9 Dec 2026).
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Incompa-rabili" not in text and "Le Culte des Saints" not in text
    # A condemned proposition's number stays; the build check's fixes hold, the misprints
    # corrected under the series rule among them.
    assert "the proposition (No. 73) of Baius" in text
    assert "thy father and I have sought" in text
    assert "αὐτοῦ πτέρναν." in text and "The Magdeburg Centuriators" in text
    assert "the Seventh Ecumenical Council also" in text and "γ) Bellarmine held" in text
    assert "(amara, afflicta)" in text and "χαριτόω means I show" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(MARIOLOGY.title), p.anchor
    pinned = json.loads((CALLS / f"{MARIOLOGY.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(MARIOLOGY) == pinned


def test_grace_builds_whole():
    doc = _frozen(GRACE)
    assert doc.id == "bf78a3b8-5381-5ad6-b64a-f4331dd8077d"
    assert len(doc.passages) == 192
    assert doc.metadata["source_key"] == "theologians/graceactualhabit07pohl/grace-actual-habitual"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(GRACE.work) if e["kind"] == "section"]
    assert chapters == [f"{GRACE.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction, Part I with its three chapters, down to the Article, and Part II.
    assert groups == {"introduction": 1, "part-1": 19, "part-2": 17}
    # Its first edition, dated by its title page, 1915; the copyright is 1914.
    assert doc.year == 1915 and doc.metadata["genre"] == "treatise"
    assert doc.title == "Grace, Actual and Habitual"
    assert doc.metadata["bibliography"] == {
        "full_title": "Grace, Actual and Habitual: A Dogmatic Treatise",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. VII",
        "edition": "Authorized English version, based on the fifth German edition, with some "
                   "abridgement and additional references",
        "place": "St. Louis", "publisher": "B. Herder", "year": 1915, "copyright": 1914,
        "nihil_obstat": "21 Nov. 1914", "imprimatur": "23 Nov. 1914"}
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{GRACE.slug}/part-1/chapter-3"] == \
        "Part I, Chapter III: Grace in Its Relation to Free-Will"
    assert labels[f"{GRACE.slug}/part-1/chapter-2/section-1/article-1"] == \
        "Part I, Chapter II, Section 1, Article 1: The Capacity of Mere Nature Without Grace"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    assert first[f"{GRACE.slug}/introduction"].content.startswith(
        "Introduction\n\nHumanity was reconciled to God by the Redemption.")
    # "ARTICLE 3" ends one passage of the frozen text and its title opens the next (p. 96).
    assert first[f"{GRACE.slug}/part-1/chapter-2/section-1/article-3"].content.startswith(
        "Article 3\n\nThe Necessity of Actual Grace for the States of Unbelief, Mortal Sin, "
        "and Justification\n\n")
    # "SECTION 2" and "SECTION 3" restored by fixes (pp. 410, 423).
    assert first[f"{GRACE.slug}/part-2/chapter-3/section-2"].content.startswith(
        "Section 2\n\nThe Requisites of Merit\n\n")
    assert first[f"{GRACE.slug}/part-2/chapter-3/section-3"].content.startswith(
        "Section 3\n\nThe Objects of Merit\n\n")
    # The Readings lists known by their opening are left out (Carter, 9 Dec 2026).
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Schiffini" not in text and "Billuart" in text
    # Calls the rule cannot tell from a verse, a ratio or a date are taken off by fixes; one
    # before "John" is taken off by the rule.
    assert "1 Tim. II, 4 applies primarily" in text and "Is. VIII, 14 and Matth." in text
    assert 'A. D. 100: "Since then' in text and 'love God;"—and with' in text
    assert 'but of God." John III, 5' in text and 'friends of God." John XV, 14' in text
    # A misprint corrected under the series rule; three printed mistakes that change the sense
    # corrected from Preuss's second edition, 1917 (pp. 67, 154, 300; Carter, 22 Dec 2026).
    assert "notably Suarez and Bellarmine, take" in text
    assert "Paschasius Quesnel, 101 of whose propositions were formally condemned" in text
    assert ("sight of the important distinction between the natural and the supernatural "
            "love of God.") in text
    assert 'as "heretical" by Pope Innocent X. Hence it is of faith' in text
    assert "it is uncertain, unequal, and capable of being lost." in text
    assert "incompatible by a law of nature" in text and "text: (1) Our Lord's" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(GRACE.title), p.anchor
    pinned = json.loads((CALLS / f"{GRACE.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(GRACE) == pinned


def test_the_sacraments_vol_1_builds_whole():
    volume = SACRAMENTS_1
    doc = _frozen(volume)
    assert doc.id == "8d350531-70ce-5bb1-969f-2eba8e7b4c49"
    assert len(doc.passages) == 148
    assert doc.metadata["source_key"] == \
        "theologians/sacramentsdogmat01pohluoft/sacraments-general-baptism-confirmation"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction, the Sacraments in General (five chapters), Baptism, Confirmation.
    assert groups == {"introduction": 1, "part-1": 21, "part-2": 11, "part-3": 7}
    # Its first edition: title page and copyright are both 1915.
    assert doc.year == 1915 and doc.metadata["genre"] == "treatise"
    assert doc.title == "The Sacraments: In General, Baptism, Confirmation"
    assert doc.metadata["bibliography"] == {
        "full_title": "The Sacraments: A Dogmatic Treatise, Volume I: The Sacraments in "
                      "General, Baptism, Confirmation",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. VIII",
        "edition": "Authorized English version, based on the fifth German edition, with some "
                   "abridgment and additional references",
        "place": "St. Louis", "publisher": "B. Herder", "year": 1915, "copyright": 1915,
        "nihil_obstat": "3 Nov. 1915", "imprimatur": "3 Nov. 1915"}
    assert doc.collection == "medieval" and doc.author == P.POHLE
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/part-1/chapter-3/section-1"] == \
        "Part I, Chapter III, Section 1: The Efficacy of the Sacraments ex Opere Operato"
    assert labels[f"{volume.slug}/part-2/chapter-4/section-2"] == \
        "Part II, Chapter IV, Section 2: Infant Baptism"
    first = {}
    for p in doc.passages:
        first.setdefault(p.chapter_key, p)
    assert first[f"{volume.slug}/introduction"].content.startswith(
        "Introduction\n\nThe justification of the sinner, with which we have dealt in")
    assert first[f"{volume.slug}/part-1/chapter-2/section-2/article-1"].content.startswith(
        "Article 1\n\nEffects Common to All the Sacraments\n\n")
    # The Readings lists are left out (Carter, 9 Dec 2026), the second paragraph of p. 120's
    # ("On the sacramentals cfr. Probst") with them.
    text = "\n\n".join(p.content for p in doc.passages)
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Benediktionen" not in text and "Billuart" in text
    # A question's number is no call; misprints corrected under the series rule.
    assert "of which numbers 15 to 22 refer to the seven Sacraments" in text
    assert "a proper disposition on the part of the recipient" in text   # p. 142
    assert "some thirty years or more" in text                           # p. 242
    # Pp. 303 and 305, damaged in this scan, compared with another copy of the edition.
    assert "Some, laying special emphasis on the fact that Confirmation is" in text
    assert "as a means of grace for the saving of souls proves that all men are" in text
    assert "merely useful but not necessary, necessitate praecepti, why did Christ" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_the_sacraments_vol_2_builds_whole():
    volume = SACRAMENTS_2
    doc = _frozen(volume)
    assert doc.id == "a0236220-c065-5265-b79c-4501b23fa393"
    assert len(doc.passages) == 189
    assert doc.metadata["source_key"] == \
        "theologians/sacramentsdogmat02pohluoft/sacraments-holy-eucharist"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction, the Real Presence, the Eucharist as a Sacrament, the Mass.
    assert groups == {"introduction": 1, "part-1": 19, "part-2": 17, "part-3": 18}
    # The first edition's title page (sacramentsdogmat02pohl_0) and the copyright are 1916;
    # the scan is the second edition, 1917.
    assert doc.year == 1916 and doc.metadata["genre"] == "treatise"
    assert doc.title == "The Sacraments: The Holy Eucharist"
    # P. 81: the year is blurred in this scan (the OCR read 859), clear in the second copy.
    assert [p.anchor for p in doc.passages if "Greek schism in 869" in p.content]
    assert doc.metadata["bibliography"] == {
        "full_title": "The Sacraments: A Dogmatic Treatise, Volume II: The Holy Eucharist",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. IX",
        "edition": "Adapted and edited by Arthur Preuss; second, revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1917,
        "copyright": 1916, "nihil_obstat": "13 Sept. 1917", "imprimatur": "15 Sept. 1917",
        "supplied_pages": [
            {"page": "58", "scan": "thesacraments02pohluoft", "leaf": 69,
             "reason": "illegible",
             "url": "https://archive.org/details/thesacraments02pohluoft/page/n69"}]}
    assert doc.collection == "medieval" and doc.author == P.POHLE
    assert ", adapted and edited by Arthur Preuss, " in doc.metadata["source"]
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/part-1/chapter-1/section-2/article-1"] == \
        "Part I, Chapter I, Section 2, Article 1: Heretical Errors vs. the Teaching of the Church"
    assert labels[f"{volume.slug}/part-3"] == \
        "Part III: The Holy Eucharist as a Sacrifice, or the Mass"
    # Pp. 23-24 print the four accounts of the institution in two columns: each is read
    # whole, under its own reference.
    text = "\n\n".join(p.content for p in doc.passages)
    marks = ["The Petrine Account", "Matth. XXVI, 26 sqq.:", "Mark XIV, 22 sqq.:",
             "The Pauline Account", "Luke XXII, 19 sqq.:", "1 Cor. XI, 24 sq.:"]
    places = [text.index(m) for m in marks]
    assert places == sorted(places)
    # The Readings lists are left out (Carter, 9 Dec 2026).
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Coghlan" not in text and "James Weale" not in text
    # A verse is no call, and the build check's fixes hold.
    assert "(im usu" not in text and "(in usu, non ante vel post usum)" in text   # p. 49
    assert "Alger of Liège" in text                                               # p. 48
    # An editorial reading: both copies print the first letters in broken type (p. 298).
    assert "true sacrifices because they lack" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_the_sacraments_vol_3_builds_whole():
    volume = SACRAMENTS_3
    doc = _frozen(volume)
    assert doc.id == "63bc70f9-34cc-5503-98de-14bd8c680e42"
    assert len(doc.passages) == 121
    assert doc.metadata["source_key"] == \
        "theologians/sacramentsdogmat03pohluoft/sacraments-penance"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction, the power to forgive sins, Penance as a Sacrament, the three acts.
    assert groups == {"introduction": 1, "part-1": 12, "part-2": 6, "part-3": 17}
    # The first edition's title page (sacramentsdogmat03pohl_1) and the copyright are 1917;
    # the scan is the second edition, 1918.
    assert doc.year == 1917 and doc.metadata["genre"] == "treatise"
    assert doc.title == "The Sacraments: Penance"
    assert doc.metadata["bibliography"] == {
        "full_title": "The Sacraments: A Dogmatic Treatise, Volume III: Penance",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. X",
        "edition": "Adapted and edited by Arthur Preuss; second, revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1918,
        "copyright": 1917, "nihil_obstat": "15 Nov. 1917", "imprimatur": "16 Nov. 1917"}
    assert doc.collection == "medieval" and doc.author == P.POHLE
    assert ", adapted and edited by Arthur Preuss, " in doc.metadata["source"]
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    # P. 170 prints "ARTICLE 2" a second time; the contents has "Art. 3".
    assert labels[f"{volume.slug}/part-3/chapter-1/section-2/article-3"] == \
        "Part III, Chapter I, Section 2, Article 3: Attritionism vs. Contritionism"
    # The full title ("..., or the Catholic Doctrine of Indulgences") is past the label's limit.
    assert labels[f"{volume.slug}/part-3/chapter-3/section-2"] == \
        "Part III, Chapter III, Section 2: The Remission of Temporal Punishments Outside " \
        "the Sacrament of Penance"
    text = "\n\n".join(p.content for p in doc.passages)
    # The Readings lists are left out (Carter, 9 Dec 2026); the one on pp. 215-216 runs over a
    # page, and Chapter III follows it.
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Henry Charles Lea's History" not in text and "Notes on a History" not in text
    assert "Chapter III\n\nSatisfaction\n\nSection 1\n\n" in text
    # A birth year is no call, and a call before a colon is taken off.
    assert "Tertullian of Carthage (b. 160) can be cited" in text                 # p. 213
    assert 'in the see of Alexandria (+ 384): "Which sins' in text                # p. 30
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_the_sacraments_vol_4_builds_whole():
    volume = SACRAMENTS_4
    doc = _frozen(volume)
    assert doc.id == "b008fe22-98b5-5f5a-816f-d1a9d7816758"
    assert len(doc.passages) == 106
    assert doc.metadata["source_key"] == \
        "theologians/sacramentsdogmat04pohluoft/sacraments-extreme-unction-holy-orders-matrimony"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Extreme Unction, Holy Orders, Matrimony, each with its own Introduction.
    assert groups == {"part-1": 8, "part-2": 13, "part-3": 13}
    # The first edition's title page (sacramentsdogmat04pohl_1) and the copyright are 1917;
    # the scan is the second edition, 1918.
    assert doc.year == 1917 and doc.metadata["genre"] == "treatise"
    assert doc.title == "The Sacraments: Extreme Unction, Holy Orders, Matrimony"
    assert doc.metadata["bibliography"] == {
        "full_title": "The Sacraments: A Dogmatic Treatise, Volume IV: Extreme Unction, "
                      "Holy Orders, Matrimony",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. XI",
        "edition": "Adapted and edited by Arthur Preuss; second, revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1918,
        "copyright": 1917, "nihil_obstat": "2 Apr. 1918", "imprimatur": "3 Apr. 1918"}
    assert doc.collection == "medieval" and doc.author == P.POHLE
    assert ", adapted and edited by Arthur Preuss, " in doc.metadata["source"]
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/part-2/introduction"] == "Part II, Introduction"
    assert labels[f"{volume.slug}/part-3/chapter-5"] == \
        "Part III, Chapter V: The Church's Control Over Christian Marriage—Impediments"
    text = "\n\n".join(p.content for p in doc.passages)
    # The Readings lists are left out (Carter, 9 Dec 2026); two run over a page, and Parts II
    # and III follow them.
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Henry Charles Lea" not in text and "Sulerzyski" not in text
    assert "Part II\n\nHoly Orders\n\nIntroduction\n\n" in text
    assert "Part III\n\nMatrimony\n\nIntroduction\n\n" in text
    # A canon's number is no call.
    assert "expressly condemned in canon 3 of the same Session" in text            # p. 222
    # Quotation marks after "The words" pair as printed.
    assert 'The words "Increase and multiply" are on a level with "subdue the earth' in text
    # A printed mistake that changes the sense, answered in brackets (Carter, 22 Dec 2026).
    assert "the invisible [visible] rite is accompanied by and produces invisible grace" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_eschatology_builds_whole():
    volume = ESCHATOLOGY
    doc = _frozen(volume)
    assert doc.id == "63846728-be2b-533d-9dd8-70251cbe21a2"
    assert len(doc.passages) == 64
    assert doc.metadata["source_key"] == "theologians/eschatology00pohluoft/eschatology"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction, the individual, the human race.
    assert groups == {"introduction": 1, "part-1": 11, "part-2": 7}
    # The first edition's title page (V12Eschatology) and the copyright are 1917; the scan
    # is the second edition, 1918.
    assert doc.year == 1917 and doc.metadata["genre"] == "treatise"
    assert doc.title == "Eschatology"
    assert doc.metadata["bibliography"] == {
        "full_title": "Eschatology, or The Catholic Doctrine of the Last Things: A Dogmatic "
                      "Treatise",
        "author": "Joseph Pohle", "adaptor": "Arthur Preuss",
        "series": "Dogmatic Theology, vol. XII",
        "edition": "Adapted and edited by Arthur Preuss; second, revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1918,
        "copyright": 1917, "nihil_obstat": "17 May 1918", "imprimatur": "18 May 1918"}
    assert doc.collection == "medieval" and doc.author == P.POHLE
    assert ", adapted and edited by Arthur Preuss, " in doc.metadata["source"]
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/part-1/chapter-1"] == "Part I, Chapter I: Death"
    # Part II has text of its own before its first chapter (p. 102).
    assert labels[f"{volume.slug}/part-2"] == "Part II: Eschatology of the Human Race"
    text = "\n\n".join(p.content for p in doc.passages)
    # The Readings lists are left out (Carter, 9 Dec 2026), and so is the editor's
    # Acknowledgment printed after the last of them (p. 160), which the outline drops.
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Corrodi" not in text and "Atzberger" not in text
    assert "cknowledgment" not in text and "Wolfgarten" not in text
    assert P.load_outline(volume.work)[-1]["kind"] == "drop"
    assert doc.passages[-1].content.endswith("called a Doctor of the Catholic Church.")
    # An Epistle's number is no call once its chapter's numeral is read right (p. 115).
    assert "of the world, viz., 2 Pet. III, 10:" in text and "Cfr. Gen. III, 17 sq.:" in text
    # The "not" of 2 Thess. II, 11 that every edition drops, in brackets (Carter, 22 Dec 2026).
    assert "all may be judged that have [not] believed the truth" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_kochs_introduction_and_morality_builds_whole():
    volume = MORAL_INTRODUCTION
    doc = _frozen(volume)
    assert doc.id == "5e82052d-a521-5155-9e52-661c867bcbc2"
    assert len(doc.passages) == 98
    assert doc.metadata["source_key"] == \
        "theologians/moraltheology01kochuoft/moral-theology-introduction-morality"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Introduction's ten chapters (the ninth with three sections), and Morality's own
    # introduction and five chapters in 30 sections. The chapters are numbered apart.
    assert groups == {"introduction": 13, "morality": 31}
    # The first edition is 1918; the scan is the third, 1925, whose title page names no
    # authorized English version.
    assert doc.year == 1918 and doc.metadata["genre"] == "manual"
    assert doc.title == "Moral Theology: Introduction and Morality"
    assert doc.metadata["bibliography"] == {
        "full_title": "A Handbook of Moral Theology, Volume I: Introduction: Definition, "
                      "Scope, Object, Sources, Methods, History, and Literature of Moral "
                      "Theology; Morality, Its Subject, Norm, and Object",
        "author": "Antony Koch", "adaptor": "Arthur Preuss",
        "series": "A Handbook of Moral Theology, vol. I",
        "edition": "Based on the “Lehrbuch der Moraltheologie” of the late Antony Koch, D.D., "
                   "Professor in the University of Tübingen, by Arthur Preuss; third, revised "
                   "edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1925,
        "copyright": 1918, "nihil_obstat": "28 June 1925", "imprimatur": "28 June 1925"}
    assert ("Morality, Its Subject, Norm, and Object, by Antony Koch, adapted and edited by "
            "Arthur Preuss (St. Louis: B. Herder Book Co., 1925)") in doc.metadata["source"]
    assert doc.collection == "medieval" and doc.author == P.KOCH
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/introduction/chapter-1"] == \
        "Introduction, Chapter I: Definition and Scope of Moral Theology"
    assert labels[f"{volume.slug}/morality/introduction"] == \
        "Morality, Its Subject, Norm, and Object: Introduction"
    assert labels[f"{volume.slug}/morality/chapter-1/section-1"] == \
        "Morality, Chapter I, Section 1: Free-Will as the Subjective Condition of Morality"
    # The Introduction's heading and subtitle open its first chapter (p. 1).
    assert doc.passages[0].content.startswith(
        "Introduction\n\nDefinition, Scope, Object, Sources, Methods, History, and Literature "
        "of Moral Theology\n\nChapter I\n\nDefinition and Scope of Moral Theology\n\n1. ")
    text = "\n\n".join(p.content for p in doc.passages)
    # The 42 Readings lists are left out (Carter, 9 Dec 2026), those run over two pages too.
    readings = [q for p in P.read_text(volume.work)["passages"]
                for q in p["text"].split("\n\n") if P.is_readings(q)]
    assert len(readings) == 42
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "Tarracona" not in text and "sqq." not in text
    assert doc.passages[-1].content.endswith('Opposed to them are the "works of the flesh."')
    # The calls before an Epistle's number (p. 150) and Preuss's lettered one (p. 71).
    assert 'dominion over it." 1 Cor. X, 13: "God' in text
    assert 'able to bear it." 1 Pet. V, 9: "Whom' in text
    assert "A. Vermeersch, S. J., to whom" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_kochs_sin_and_the_means_of_grace_builds_whole():
    volume = MORAL_SIN
    doc = _frozen(volume)
    assert doc.id == "786041b8-ecb5-528f-8313-d06688a54d93"
    assert len(doc.passages) == 79
    assert doc.metadata["source_key"] == \
        "theologians/moraltheology02kochuoft/moral-theology-sin-means-of-grace"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Sin: two chapters of four sections. The Means of Grace: two sections, then eight, of
    # which Penance has seven articles, then the Sacramentals. Then the Appendix.
    assert groups == {"part-1": 8, "part-2": 18, "appendix": 1}
    # The first edition is January 1919 by its own title page and the second edition's verso;
    # the scan is the third, 1928, whose verso gives the first as 1918.
    assert doc.year == 1919 and doc.metadata["genre"] == "manual"
    assert doc.title == "Moral Theology: Sin and the Means of Grace"
    assert doc.metadata["bibliography"] == {
        "full_title": "A Handbook of Moral Theology, Volume II: Sin and the Means of Grace",
        "author": "Antony Koch", "adaptor": "Arthur Preuss",
        "series": "A Handbook of Moral Theology, vol. II",
        "edition": "Based on the “Lehrbuch der Moraltheologie” of the late Antony Koch, D.D., "
                   "Professor of Theology in the University of Tübingen, by Arthur Preuss; "
                   "third, revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1928,
        "copyright": 1919, "nihil_obstat": "11 Jan. 1928", "imprimatur": "14 Jan. 1928"}
    assert ("Sin and the Means of Grace, by Antony Koch, adapted and edited by Arthur Preuss "
            "(St. Louis: B. Herder Book Co., 1928)") in doc.metadata["source"]
    assert doc.collection == "medieval" and doc.author == P.KOCH
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/part-1/chapter-2/section-2"] == \
        "Part I, Chapter II, Section 2: The Seven Capital Sins"
    assert labels[f"{volume.slug}/part-2/chapter-2/section-5/article-5"] == \
        "Part II, Chapter II, Section 5, Article 5: The Seal of Confession"
    assert labels[f"{volume.slug}/appendix"] == \
        "Appendix: The Marriage Impediments Under the New Code of Canon Law"
    assert doc.passages[0].content.startswith("Part I\n\nSin\n\nChapter I\n\nNature and Origin")
    text = "\n\n".join(p.content for p in doc.passages)
    # The 27 Readings lists, one to a section, are left out (Carter, 9 Dec 2026).
    readings = [q for p in P.read_text(volume.work)["passages"]
                for q in p["text"].split("\n\n") if P.is_readings(q)]
    assert len(readings) == 27
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    assert "pp. " not in text and "Vol. " not in text
    # An OCR passage that held only leaked notes (p. 95) is empty: the text runs on over it.
    assert [p["id"] for p in P.read_text(volume.work)["passages"] if not p["text"]] == ["0062"]
    assert "no sinner need be given up." in text and "A man may be addicted" in text
    # The Code's paragraphs keep their sign (pp. 217 to 220), and p. 129's call goes.
    assert text.count("§") == 6 and "(can. 1058, § 1)" in text
    assert "the same illness). Nor does it bind" in text
    assert doc.passages[-1].content.endswith('of these, and at least two witnesses."')
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_kochs_mans_duties_to_himself_builds_whole():
    volume = MORAL_SELF
    doc = _frozen(volume)
    assert doc.id == "47cb1558-a337-5c12-ba78-3039b0546820"
    assert len(doc.passages) == 69
    assert doc.metadata["source_key"] == \
        "theologians/moraltheology03kochuoft/moral-theology-duties-to-himself"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Part I's six chapters have no sections. Part II: three sections, then a chapter with a
    # paragraph of its own before its four, a chapter whole, and two sections.
    assert groups == {"introduction": 1, "part-1": 6, "part-2": 11}
    assert doc.year == 1919 and doc.metadata["genre"] == "manual"
    assert doc.title == "Moral Theology: Man's Duties to Himself"
    assert doc.metadata["bibliography"] == {
        "full_title": "A Handbook of Moral Theology, Volume III: Man's Duties to Himself",
        "author": "Antony Koch", "adaptor": "Arthur Preuss",
        "series": "A Handbook of Moral Theology, vol. III",
        "edition": "Based on the “Lehrbuch der Moraltheologie” of the late Antony Koch, D.D., "
                   "Professor of Theology in the University of Tübingen, by Arthur Preuss; "
                   "third, revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1926,
        "copyright": 1919, "nihil_obstat": "28 Aug. 1926", "imprimatur": "30 Aug. 1926"}
    assert ("Man's Duties to Himself, by Antony Koch, adapted and edited by Arthur Preuss "
            "(St. Louis: B. Herder Book Co., 1926)") in doc.metadata["source"]
    assert doc.collection == "medieval" and doc.author == P.KOCH
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/introduction"] == "Introduction"
    assert labels[f"{volume.slug}/part-1/chapter-1"] == \
        "Part I, Chapter I: Nature and Obligation of Christian Self-Love"
    assert labels[f"{volume.slug}/part-2/chapter-2"] == "Part II, Chapter II: The Duty of Labor"
    assert labels[f"{volume.slug}/part-2/chapter-2/section-4"] == \
        "Part II, Chapter II, Section 4: Manual and Intellectual Labor, and Recreation"
    assert doc.passages[0].content.startswith("Introduction\n\nIn the two preceding volumes")
    assert doc.passages[1].content.startswith(
        "Part I\n\nIndividual or Personal Duties\n\nChapter I\n\nNature and Obligation")
    text = "\n\n".join(p.content for p in doc.passages)
    # The 14 Readings lists are left out (Carter, 9 Dec 2026).
    readings = [q for p in P.read_text(volume.work)["passages"]
                for q in p["text"].split("\n\n") if P.is_readings(q)]
    assert len(readings) == 14
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    # The text's own references to pages (p. 26) stay; no note's does.
    assert re.findall(r"\bpp?\. \d+ \w+\.", text) == ["pp. 79 sq.", "pp. 72 sq."]
    # Two calls the rule cannot tell from the text are taken off by fixes (pp. 45, 152).
    assert "Association for 1906 and the articles of Dr. James J. Walsh in America will" in text
    assert "a rich man that is perverse.' … Blessed the poor man" in text
    assert "If thou hast not part\nIn death as well as birth,\nA sorry guest thou art" in text
    assert doc.passages[-1].content.endswith("encouragement from their fellowmen.")
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_an_hour_and_a_contraction_are_not_note_calls():
    # Koch IV, pp. 118 and 329.
    assert P.strip_calls("Prime to 6 A. M., Terce to 9 A. M.; None to 3 P. M.; Vespers.34") == \
        "Prime to 6 A. M., Terce to 9 A. M.; None to 3 P. M.; Vespers."
    assert P.strip_calls("a minister who can’t strike ile") == "a minister who can’t strike ile"


def test_kochs_mans_duties_to_god_builds_whole():
    volume = MORAL_GOD
    doc = _frozen(volume)
    assert doc.id == "d0681f74-d4bc-5fc7-bfcc-3be8f498005b"
    assert len(doc.passages) == 151
    assert doc.metadata["source_key"] == \
        "theologians/handbookofmoralt0004koch/moral-theology-duties-to-god"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        parts = k.split("/")[1:]
        group = "/".join(parts[:2]) if parts[0] == "part-1" else parts[0]
        groups[group] = groups.get(group, 0) + 1
    # Part I's two lettered divisions each number their chapters from I.
    assert groups == {"part-1/theological-virtues": 11, "part-1/prayer": 6, "part-2": 17,
                      "part-3": 15, "appendix": 1}
    assert doc.year == 1921 and doc.metadata["genre"] == "manual"
    assert doc.title == "Moral Theology: Man's Duties to God"
    assert doc.metadata["bibliography"] == {
        "full_title": "A Handbook of Moral Theology, Volume IV: Man's Duties to God",
        "author": "Antony Koch", "adaptor": "Arthur Preuss",
        "series": "A Handbook of Moral Theology, vol. IV",
        "edition": "Adapted and edited by Arthur Preuss; second revised edition",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1921,
        "copyright": 1921, "nihil_obstat": "24 Oct. 1921", "imprimatur": "27 Oct. 1921"}
    assert ("Man's Duties to God, by Antony Koch, adapted and edited by Arthur Preuss "
            "(St. Louis: B. Herder Book Co., 1921)") in doc.metadata["source"]
    assert doc.collection == "medieval" and doc.author == P.KOCH
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    assert labels[f"{volume.slug}/part-1/theological-virtues/chapter-1/section-1"] == \
        "Part I, The Theological Virtues, Chapter I, Section 1: Nature and Necessity of Faith"
    assert labels[f"{volume.slug}/part-1/prayer/chapter-1"] == \
        "Part I, Prayer, Chapter I: The Nature, Efficacy, and Object of Prayer"
    assert labels[f"{volume.slug}/part-3/chapter-3/section-2/article-1"] == \
        "Part III, Chapter III, Section 2, Article 1: Days of Fasting and Abstinence"
    # The contents leave this chapter's heading out; the text prints it (p. 399).
    assert labels[f"{volume.slug}/part-3/chapter-6"] == \
        "Part III, Chapter VI: The Law of the Church Concerning Books"
    assert labels[f"{volume.slug}/appendix"] == "Appendix"
    assert doc.passages[0].content.startswith("Part I\n\nThe Duty of Internal Worship\n\nA. The")
    text = "\n\n".join(p.content for p in doc.passages)
    # The 44 Readings lists are left out (Carter, 9 Dec 2026).
    readings = [q for p in P.read_text(volume.work)["passages"]
                for q in p["text"].split("\n\n") if P.is_readings(q)]
    assert len(readings) == 44
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    # The text's own references to pages and to a journal stay; no note's does.
    assert re.findall(r"\bpp?\. (\d+)", text) == ["336", "280", "388", "295", "418"]
    # The hours of the Office (p. 118), and the fasting law's figures.
    assert ("Prime to 6 A. M., Terce to 9 A. M.; Sext to midday; None to 3 P. M.; "
            "Vespers to 6 P. M. The Office") in text
    assert "more than four ounces (120 grains), regardless" in text
    assert "a minister who can’t strike ile [oil] in twenty minutes" in text
    assert doc.passages[-1].content.startswith("Appendix\n\nThe Fathers of the First Provincial")
    assert doc.passages[-1].content.endswith("privilege of extending the Paschal season.")
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned


def test_kochs_mans_duties_to_his_fellowmen_builds_whole():
    volume = MORAL_FELLOWMEN
    doc = _frozen(volume)
    assert doc.id == "4a9ad275-8da2-5471-97aa-b2fda17f7763"
    assert len(doc.passages) == 223
    assert doc.metadata["source_key"] == \
        "theologians/bwb_S0-EJP-278/moral-theology-duties-to-fellowmen"
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Every section of the outline, in its order, and nothing else.
    outline = [e["key"] for e in P.load_outline(volume.work) if e["kind"] == "section"]
    assert chapters == [f"{volume.slug}/{k}" for k in outline]
    groups: dict[str, int] = {}
    for k in chapters:
        parts = k.split("/")[1:]
        group = "/".join(parts[2:4] if parts[2:3] == ["section-10"] else parts[:2])
        groups[group] = groups.get(group, 0) + 1
    # Restitution's two lettered divisions each number their articles from 1.
    assert groups == {
        "part-1/chapter-1": 3, "part-1/chapter-2": 7, "part-1/chapter-3": 3,
        "part-1/chapter-4": 8, "part-1/chapter-5": 9, "section-10/general": 5,
        "section-10/particular": 6, "part-2/chapter-1": 1, "part-2/chapter-2": 5,
        "part-2/chapter-3": 3}
    assert doc.year == 1924 and doc.metadata["genre"] == "manual"
    assert doc.title == "Moral Theology: Man's Duties to His Fellowmen"
    assert doc.metadata["bibliography"] == {
        "full_title": "A Handbook of Moral Theology, Volume V: Man's Duties to His Fellowmen",
        "author": "Antony Koch", "adaptor": "Arthur Preuss",
        "series": "A Handbook of Moral Theology, vol. V",
        "edition": "Adapted and edited by Arthur Preuss",
        "place": "St. Louis", "publisher": "B. Herder Book Co.", "year": 1924,
        "copyright": 1924, "nihil_obstat": "26 Dec. 1923", "imprimatur": "27 Dec. 1923"}
    assert ("Man's Duties to His Fellowmen, by Antony Koch, adapted and edited by Arthur Preuss "
            "(St. Louis: B. Herder Book Co., 1924)") in doc.metadata["source"]
    assert doc.collection == "medieval" and doc.author == P.KOCH
    labels = {p.chapter_key: p.chapter_label for p in doc.passages}
    restitution = f"{volume.slug}/part-1/chapter-5/section-10"
    assert labels[f"{restitution}/general"] == \
        "Part I, Chapter V, Section 10, Restitution in General"
    assert labels[f"{restitution}/general/article-3"] == \
        "Part I, Chapter V, Section 10, Restitution in General, Article 3: " \
        "The Circumstances of Restitution"
    assert labels[f"{restitution}/particular/article-6"] == \
        "Part I, Chapter V, Section 10, Restitution in Particular, Article 6: " \
        "Restitution for Spiritual Damage"
    assert labels[f"{volume.slug}/part-2/chapter-1"] == \
        "Part II, Chapter I: Definition and Division of Society"
    assert doc.passages[0].content.startswith(
        "Part I\n\nMan’s Duties to His Fellowmen Individually\n\nChapter I")
    text = "\n\n".join(p.content for p in doc.passages)
    # The 50 Readings lists are left out (Carter, 9 Dec 2026).
    readings = [q for p in P.read_text(volume.work)["passages"]
                for q in p["text"].split("\n\n") if P.is_readings(q)]
    assert len(readings) == 50
    assert not [q for q in text.split("\n\n") if P.is_readings(q)]
    # The text's own references to pages stay; no note's does.
    assert re.findall(r"\bpp?\. (\d+)", text) == ["297", "279", "293", "366"]
    # Figures the call rule must not take for calls (pp. 325 and 329).
    assert "there were 556 of them with combined resources of nearly 72,000,000 lire" in text
    assert "contributes $1000 to the business" in text
    # Printed mistakes that change the sense (Carter, 22 Dec 2026): p. 82 takes the second
    # edition's words; pp. 260, 311 and 424, which no edition seen corrects, get brackets.
    assert "neither the angels nor the Son know the day or the hour" in text
    assert "demand that the lender [borrower] be held responsible" in text
    assert "his creditor’s [debtor’s] necessity" in text
    assert "to pay his debtors [creditors] in full" in text
    assert doc.passages[-1].content.endswith("“La sana religione fa sano il governo.”")
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert p.chapter_label and p.reference.startswith(volume.title), p.anchor
    pinned = json.loads((CALLS / f"{volume.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(volume) == pinned
