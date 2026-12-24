"""St. Alphonsus de Liguori's Centenary Edition volumes from scanned editions (5.6c): the
adapter, `ingest/alphonsus_scans.py`, and each volume's outline. The volume tests read the
frozen text and skip without it."""
import json
import re
from pathlib import Path

import pytest

from headings import problems
from ingest import alphonsus_scans as A
from ocr.fixes import TEXTS_DIR, read_text
from ocr.label import is_scanned

WAY = A.WAY_OF_SALVATION

OUTLINE = [
    {"kind": "drop", "paras": ["THE WAY OF SALVATION AND OF PERFECTION."]},
    {"kind": "group", "level": 1, "paras": ["PART I.", "Meditations for all Times.*"],
     "show": ["Part I", "Meditations for all Times"]},
    {"kind": "section", "level": 2, "key": "part-1/meditation-1",
     "label": "Part I, Meditation I: Eternal Salvation", "short": "Part I, Meditation I",
     "paras": ["MEDITATION I.", "Eternal Salvation."],
     "show": ["Meditation I", "Eternal Salvation"]},
    {"kind": "section", "level": 2, "key": "part-1/meditation-2",
     "label": "Part I, Meditation II: Sin", "short": "Part I, Meditation II",
     "paras": ["MEDITATION II.", "Sin."], "show": ["Meditation II", "Sin"]},
    {"kind": "head", "level": 3, "paras": ["HYMN.", "On the Love of God."],
     "show": ["Hymn", "On the Love of God"]},
]


def _data(*paragraphs, continues=()):
    return {"work": WAY.work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _volume():
    return _data(
        ["THE WAY OF SALVATION AND OF PERFECTION.", "PART I.", "Meditations for all Times.*",
         "MEDITATION I.", "Eternal Salvation.",
         "1. Our most important affair is that of our salvation.1 What will be-"],
        ["come of me? O God!"],
        ["MEDITATION II.", "Sin.", "2. They violated Me, says the Lord? 2 And what of it?",
         "We say, 1, \"My God,\" and 2, \"I deserve hell.\"",
         "HYMN.", "On the Love of God.", "O God of loveliness!\nO Lord of Heaven above!"],
        ["How worthy to possess\nMy heart's devoted love!"],
        continues={2, 4})


def test_the_outline_makes_the_sections_and_their_headings():
    sections = A.sections(WAY, _volume(), OUTLINE)
    assert [(s.key, s.label) for s in sections] == [
        ("part-1/meditation-1", "Part I, Meditation I: Eternal Salvation"),
        ("part-1/meditation-2", "Part I, Meditation II: Sin")]
    first, second = sections
    # The book's title over Part I is left out; the Part's headings open its first section.
    assert first.paragraphs[:4] == ["Part I", "Meditations for all Times", "Meditation I",
                                    "Eternal Salvation"]
    assert first.heads == {0: 1, 1: 1, 2: 2, 3: 2}
    # A word broken across passages is joined; the call figure comes off.
    assert first.paragraphs[4] == ("1. Our most important affair is that of our salvation. "
                                   "What will become of me? O God!")
    # A call set off by a space comes off; Alphonsus's own counts before a comma stay.
    assert second.paragraphs[2] == "2. They violated Me, says the Lord? And what of it?"
    assert second.paragraphs[3] == 'We say, 1, "My God," and 2, "I deserve hell."'
    # A stanza cut between passages goes on line by line.
    assert second.paragraphs[-1] == ("O God of loveliness!\nO Lord of Heaven above!\n"
                                     "How worthy to possess\nMy heart's devoted love!")
    assert second.heads == {0: 2, 1: 2, 4: 3, 5: 3}


def test_a_stanza_cut_after_one_line_goes_on_line_by_line():
    data = _data(["THE WAY OF SALVATION AND OF PERFECTION.", "PART I.",
                  "Meditations for all Times.*", "MEDITATION I.", "Eternal Salvation.",
                  "Such is his beauty, such his grace,"],
                 ["That stars of heaven, or gems of earth,\nCompared with that divinest face"],
                 ["MEDITATION II.", "Sin.", "Text."], continues={2})
    first = A.sections(WAY, data, OUTLINE[:4])[0]
    assert first.paragraphs[-1] == ("Such is his beauty, such his grace,\nThat stars of heaven, "
                                    "or gems of earth,\nCompared with that divinest face")


def test_a_heading_out_of_place_is_refused():
    data = _data(["THE WAY OF SALVATION AND OF PERFECTION.", "PART I.",
                  "Meditations for all Times.*", "MEDITATION II.", "Sin.", "Text."])
    with pytest.raises(ValueError, match="heading out of place"):
        A.sections(WAY, data, OUTLINE)


def test_an_outline_heading_never_found_is_refused():
    data = _data(["THE WAY OF SALVATION AND OF PERFECTION.", "PART I.",
                  "Meditations for all Times.*", "MEDITATION I.", "Eternal Salvation.",
                  "Text."])
    with pytest.raises(ValueError, match="outline entry 3 of 5 not found"):
        A.sections(WAY, data, OUTLINE)


@pytest.mark.parametrize("ocr, clean", [
    ('" I am," saith he, " the way"', '"I am," saith he, "the way"'),
    ("''Listen to me,\" he said", '"Listen to me," he said'),
    ("to die is gain......having a desire", "to die is gain … having a desire"),
    ("love the Father, etc. . . . Arise, let us go", "love the Father, etc. … Arise, let us go"),
    ("the saints, says St. Francis de Sales 3 set down", "the saints, says St. Francis de Sales set down"),
    ("in eternity!\" 1—Oh! how", "in eternity!\"—Oh! how"),
    # Numbers a reference means stay: a verse after its chapter, a range, a sermon.
    ("Open to Me, my sister (Cant. v. 2).", "Open to Me, my sister (Cant. v. 2)."),
    ("A garden enclosed (iv. 12, 13). And", "A garden enclosed (iv. 12, 13). And"),
    ("amari.\"—Serm. 83 in Cant.", "amari.\"—Serm. 83 in Cant."),
    # A lowercase word with its stop ends a sentence; the call after it goes.
    ("so it is. 2 And thus", "so it is. And thus"),
])
def test_the_text_as_the_reader_shows_it(ocr, clean):
    assert A.clean_text(A._text(ocr)) == clean


CALLS = Path(__file__).parent / "fixtures" / "alphonsus_spaced_calls"


def _spaced_figures(volume) -> dict[str, list[str]]:
    """Every figure set off by a space that the call rule weighs in a volume, with its
    context: those it takes off as note calls and those it keeps as numbers the text means."""
    out: dict[str, list[str]] = {"removed": [], "kept": []}
    for work in (volume.work, *volume.parts):
        name = "" if work == volume.work else f"{work}/"
        for p in read_text(work)["passages"]:
            text = A._CALL.sub("", p["text"].translate(A._STRAIGHT))
            # The rule reads a paragraph at a time, so a figure may end one.
            ends = [m.end() for m in re.finditer(r"\n\n|$", text)]
            starts = [0, *ends[:-1]]
            found = [(a, m) for a, b in zip(starts, ends)
                     for m in A._SPACED_CALL.finditer(text[a:b].rstrip("\n"))]
            for a, m in found:
                kind = "kept" if A._keeps(text[a:], m.start()) else "removed"
                out[kind].append(
                    f"{name}{p['id']}: {text[max(0, a + m.start() - 30):a + m.end() + 12]}")
    return out


def _frozen(volume):
    if not (TEXTS_DIR / f"{volume.work}.json").exists():
        pytest.skip("frozen text not present")
    return A.build_document(volume)


def test_the_way_of_salvation_builds_whole():
    doc = _frozen(WAY)
    keys = [p.chapter_key for p in doc.passages]
    chapters = list(dict.fromkeys(keys))
    assert sum(k.startswith("way-of-salvation/part-1/") for k in chapters) == 97
    assert sum(k.startswith("way-of-salvation/part-2/") for k in chapters) == 45
    # Part III: eight treatises, 28 chapters in six of them; VII and VIII have none.
    assert sum(k.startswith("way-of-salvation/part-3/") for k in chapters) == 30
    assert doc.year == 1767 and doc.metadata["genre"] == "treatise"
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    # The figures set off by a space, each read: those taken off as calls and those kept as
    # references (pinned, so a change to the rule, or a new volume, shows both lists).
    pinned = json.loads((CALLS / f"{WAY.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(WAY) == pinned


def test_the_great_means_builds_whole():
    vol = A.GREAT_MEANS
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 101
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Prayer: the Dedication and Introduction, Part I's three chapters (14 sections with
    # their conclusions), Part II's introduction and four chapters (12), the Conclusion and
    # the Devout Practices; Mental Prayer's seven; the Retreat's letter, the eight days'
    # meditations (23) with their introduction and hymn and the ten Various Practices; the
    # Choice of a State of Life: five Counsels and their conclusion, fifteen Considerations,
    # the Answer, the Advice, the Discourse to Pious Maidens, the Vocation to the
    # Priesthood's three sections and the closing hymn.
    assert groups == {
        "dedication": 1, "introduction": 1, "part-1": 14, "part-2": 12, "conclusion": 1,
        "devout-practices": 1, "mental-prayer": 7, "retreat": 36, "choice": 28}
    assert doc.year == 1759 and doc.metadata["genre"] == "treatise"
    # The editor's pieces are left out (rule G): the retreat appendix, his note before the
    # Choice of a State of Life, and the priesthood appendix.
    text = "\n".join(p.content for p in doc.passages)
    for editor in ("The manner of making a retreat", "In 1750, St. Alphonsus published",
                   "MEANS TO BE ADOPTED IN ORDER TO KNOW", "We collect and briefly indicate"):
        assert editor not in text, editor
    # The leaf the Toronto scan lacks (pp. 20-21), read from the other copy, is spliced in,
    # and the text after it carries on its last sentence.
    assert "Definition of Prayer" in text and "we merit to receive greater favors. " in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_the_incarnation_builds_whole():
    vol = A.INCARNATION
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 161
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Novena's twelve discourses, the five sets of meditations (Advent's eighteen,
    # Meditation XV's misprinted "SECOND SUNDAY." corrected to THIRD), the other Novena
    # meditations with their Chaplet, the three feasts, the five hymns, the twelve
    # Stations, the forty Darts of Fire with their hymn, Pious Sentiments, the short pieces
    # after them and the Novena to the Holy Name.
    assert groups == {
        "discourses": 12, "advent": 18, "novena": 9, "christmas-octave": 12,
        "epiphany-octave": 8, "other-advent": 8, "other-novena": 10,
        "feast-circumcision": 1, "feast-epiphany": 1, "feast-holy-name": 1, "hymns": 5,
        "stations": 12, "darts-of-fire": 40, "sighs-of-love": 1, "aspirations": 1,
        "maxims": 1, "daily-acts": 1, "mental-prayer": 1, "ejaculatory-prayers": 1,
        "pious-sentiments": 7, "hymn-aspirations-to-jesus": 1, "holy-name-novena": 9,
        "hymn-to-the-infant-jesus": 1}
    assert doc.year == 1758 and doc.metadata["genre"] == "treatise"
    # The editor's appendix on indulgences is left out (rule G).
    assert not any("Indulgences Attached" in p.content for p in doc.passages)
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_the_passion_builds_whole():
    vol = A.PASSION
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 90
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Invocation, the address to the reader and the Introduction; the Reflections'
    # sixteen chapters, the Simple Exposition's introduction and sixteen chapters, the
    # Considerations' introduction and eleven chapters; the week's seven meditations, the
    # Eight, the Fifteen and the three on Paradise; the five exercises, the Way of the Cross,
    # and the two hymns with the Cantata.
    assert groups == {
        "invocation": 1, "to-the-reader": 1, "introduction": 1, "reflections": 16,
        "exposition": 17, "considerations": 12, "week": 7, "eight": 8, "fifteen": 15,
        "paradise": 3, "exercises": 5, "way-of-the-cross": 1, "hymns": 3}
    assert doc.year == 1761 and doc.metadata["genre"] == "treatise"
    # The editor's introduction to the Way of the Cross, his note on the Cantata and its
    # Italian text are left out (rules G and E).
    assert not any(t in p.content for p in doc.passages
                   for t in ("Redentore", "Blessed Alvarez", "Ed."))
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    # The proofreaders' curly marks are folded, so no call stays behind a closing one.
    assert not any(re.search(r"[“”‘’]|[\"'.,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


@pytest.mark.parametrize("vol", A.VOLUMES, ids=lambda v: v.slug)
def test_references_are_unique_and_labels_plain(vol):
    # The source checks refuse these too, but CI, without the source files, skips them.
    doc = _frozen(vol)
    references = [p.reference for p in doc.passages]
    assert sorted({r for r in references if references.count(r) > 1}) == []
    assert not [p.anchor for p in doc.passages
                if re.search("[æœÆŒ]", p.chapter_label + p.reference)]


def test_the_holy_eucharist_builds_whole():
    vol = A.HOLY_EUCHARIST
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 101
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Visits' thirty-one, with their dedication, address, introduction and manner; the
    # Practice of the Love of Jesus Christ's four introductory sections, thirteen chapters
    # and the Abstract of the Virtues; the Novena to the Holy Spirit's introduction and ten.
    assert groups == {
        "sacrifice": 4, "hearing-mass": 1, "confession": 1, "communion": 2,
        "indulgenced-prayers": 1, "loving-aspirations": 1, "hymns": 2, "visits": 35,
        "visits-hymns": 2, "corpus-christi": 8, "sacred-heart": 10,
        "affections-to-the-sacred-heart": 1, "sacred-heart-hymns": 2, "practice": 18,
        "holy-spirit": 11, "seven-gifts": 1, "hymn-to-the-holy-ghost": 1}
    # The texts printed over the Practice's first chapter open it, as epigraphs, Latin first.
    first = next(p for p in doc.passages if p.chapter_key.endswith("practice/chapter-1"))
    marks = first.metadata["headings"]
    assert [m["role"] for m in marks[:5]] == ["epigraph"] * 4 + ["heading"]
    assert first.content.startswith('"Si quis non amat Dominum')
    # "Affections and Prayers" heads its part of a meditation everywhere, never as text.
    assert not any(q in ("Affections and Prayers.", "Spiritual Communion.")
                   for p in doc.passages for q in p.content.split("\n\n"))
    assert doc.year == 1745 and doc.metadata["genre"] == "treatise"
    # The editor's notices before the Visits and the Practice are left out (rule G).
    assert not any("masterpieces of St. Alphonsus" in p.content or "ED." in p.content
                   for p in doc.passages)
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[\"'.,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_the_victories_of_the_martyrs_builds_whole():
    vol = A.VICTORIES
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 118
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Part II is the martyrs of Japan: its notice and thirty-two chapters.
    assert groups == {
        "introduction": 3, "preface": 1, "part-1": 75, "part-2": 33, "conclusion": 1, "hymns": 5}
    assert doc.year == 1776 and doc.metadata["genre"] == "other"
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[\"'.,;!?]\d", p.content) for p in doc.passages)
    # A day after its month is a number the text means ("In 1622, September 2 or 10").
    assert any("September 2 or 10" in p.content for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_the_true_spouse_builds_whole():
    vol = A.TRUE_SPOUSE
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 68
    assert doc.year == 1760 and doc.metadata["genre"] == "treatise"
    text = "\n\n".join(p.content for p in doc.passages)
    # The 1929 printing sets the decree of 1905 for Alphonsus's own pages on frequent
    # Communion; the decree is left out (rule G) and his pages are set back from Callan's.
    assert "1905" not in text and "Pius X," not in text and "settled definitely" not in text
    restored = [p for p in doc.passages
                if p.metadata["scan_id"] == "truespousechrist00liguuoft"]
    assert restored and all(p.chapter_key.endswith("chapter-18/section-3") for p in restored)
    own = "\n\n".join(p.content for p in restored)
    before = text.index("their opinion is that of the holy Fathers and of the Church.")
    assert before < text.index("St. Basil, in a letter to a friend, states")
    assert (text.index("find in you the dispositions necessary for frequent communion.")
            < text.index("4. Preparation for Communion"))
    # Its references keep their figures.
    assert "cap. 6, sec. 1)" in own and "In 4 sent. 2. Distin. 2. q. 3." in own
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    # No call left after a word's closing mark ('the Rule: "1. Prize' opens a list).
    assert not any(re.search(r"[“”‘’]|\S[\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_dignity_and_duties_builds_whole():
    vol = A.DIGNITY
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 78
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # Material for Sermons (ten chapters) and for Instructions (eleven), by their sections.
    assert groups["admonitions"] == 1 and set(groups) == {
        "admonitions", "part-1", "part-2", "appendix"}
    assert doc.year == 1760 and doc.metadata["genre"] == "treatise"
    text = "\n\n".join(p.content for p in doc.passages)
    # The four sins of a sacrilegious Mass keep their numbers.
    assert all(f"{n}. Because he" in text for n in (1, 2, 3, 4))
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|\S[\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_the_holy_mass_builds_whole():
    vol = A.HOLY_MASS
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    assert len(chapters) == 31
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The account of a miracle, the seventeen chapters of the Ceremonies, the Honorarium of
    # Masses, Preparation and Thanksgiving, and the Mass and the Office hurriedly said.
    assert groups == {"account": 1, "ceremonies": 17, "honorarium-of-masses": 1,
                      "preparation": 5, "hurriedly-said": 7}
    assert doc.year == 1761 and doc.metadata["genre"] == "treatise"
    text = "\n\n".join(p.content for p in doc.passages)
    # Left out whole: the rubrics each heading opens with and the Latin prayers and litanies
    # (rule E), the editor's appendix and his notices (rule G).
    for gone in ("Rub. Miss. tit", "Litaniæ", "Præparatio ad Missam", "Forma Intentionis",
                 "Aliena Ecclesia", "— Ed.", "—Ed."):
        assert gone not in text, gone
    # Three sections of Preparation III repeat vol. VI's, which keeps them.
    kept = {p.chapter_key.split("/")[-1] for p in doc.passages}
    assert not kept & {"acts-before-communion", "acts-after-communion", "loving-aspirations"}
    assert "The priest who wishes to say Mass should previously have recited" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|\S[\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_preaching_builds_whole():
    vol = A.PREACHING
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    groups = {}
    for k in chapters:
        group = "/".join(k.split("/")[1:3 if "/instructions/part" in k else 2])
        groups[group] = groups.get(group, 0) + 1
    # Three letters, the Exercises of the Missions, the acts for the common visit, the Method
    # of Giving Missions, a page on perseverance and the Instructions for the People.
    assert groups == {"letter-to-a-religious": 1, "refutation-of-a-french-book": 1,
                      "letter-on-the-missions": 1, "exercises": 37, "pious-acts": 1, "method": 3,
                      "perseverance-in-conversion": 1, "instructions": 3,
                      "instructions/part-1": 25, "instructions/part-2": 14}
    assert doc.year == 1761 and doc.metadata["genre"] == "treatise"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's notes, bracketed additions, lists of sermons and page on the commandments
    # of the Church (rule G); the Pange lingua and its prayer (rule E).
    for gone in ("— ED.", "—ED.", "In the United States", "year 1854", "sermon XLI", "s. XXXVII",
                 "Volume III, page 285", "Sundays and holy days observe", "Pange, lingua", "Oremus"):
        assert gone not in text, gone
    # Hours and a section's sign are the print's own numbers, not note calls.
    for kept in ("in the morning at 13 o'clock", "Supper at 3.30.", "at 1 or at 1.30 o'clock",
                 "Chapter VII., § 2.", "it in § 6 which"):
        assert kept in text, kept
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_miscellany_builds_whole():
    vol = A.MISCELLANY
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    groups = {}
    for k in chapters:
        group = k.split("/")[1]
        groups[group] = groups.get(group, 0) + 1
    # The Rules, four exhortations to religious, three Lives, two sermons, the Nine Discourses
    # with their collection of texts, and the works for bishops, seminaries and princes.
    assert groups == {"rules": 9, "exhortation-to-novices": 4, "exhortation-to-religious": 1,
                      "purity-of-intention": 1, "religious-poverty": 1, "life-of-cafaro": 15,
                      "life-of-sarnelli": 13, "life-of-vitus-curzius": 6,
                      "sermon-on-the-rosary": 1, "sermon-on-the-passion": 4,
                      "nine-discourses": 11, "reflections-for-bishops": 18, "seminaries": 5,
                      "fidelity-of-subjects": 4}
    assert doc.year == 1749 and doc.metadata["genre"] == "other"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's notes and pointers (rule G); the Counsels and Considerations on a religious
    # vocation (pp. 84-164), which vol. III already holds.
    for gone in ("— ED.", "—ED.", "We do not precisely know when these Notes", "Villecourt",
                 "Father Tannoia", "Here follows an Appendix", "wrote this Life in 1752",
                 "Counsels Concerning a Religious Vocation"):
        assert gone not in text, gone
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_letters_1_builds_whole():
    vol = A.LETTERS[0]
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # One section for each of the volume's 373 letters, in order.
    assert [k.split("/")[-1] for k in chapters] == [f"letter-{n}" for n in range(1, 374)]
    labels = dict((p.chapter_key.split("/")[-1], p.chapter_label) for p in doc.passages)
    # "To the Same" names the person in the label, for a reader who sees that letter alone.
    assert labels["letter-11"] == "Letter 11: To the Priest Giuseppe Cerchia at Castellammare"
    assert not any("the same" in label.lower() for label in labels.values())
    assert doc.year == 1730 and doc.metadata["genre"] == "letter"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's summary over each letter, his source line under it and his remarks (rule G);
    # the documents by others he prints with seven of them.
    for gone in ("After the original", "After an old copy", "Quoted by Tannoia", "Same source",
                 "written in the name of the saint", "The archbishop answered",
                 "Cardinal gave the following answer", "Letter of the Sovereign Pontiff",
                 "Answer of the Congregation", "the Pope sent the following answer",
                 "eulogy pronounced", "archbishop gave the following answer"):
        assert gone not in text, gone
    # A chapter's and a decision's numbers are not note calls.
    for kept in ("in chapter 10 of the Foundations", "decision 32 of the Rota"):
        assert kept in text, kept
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_letters_2_builds_whole():
    vol = A.LETTERS[1]
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Letters 374 to 754, one section each, in order (the numbers run on from vol. 1).
    assert [k.split("/")[-1] for k in chapters] == [f"letter-{n}" for n in range(374, 755)]
    labels = dict((p.chapter_key.split("/")[-1], p.chapter_label) for p in doc.passages)
    assert labels["letter-403"] == labels["letter-402"].replace("402", "403")
    assert not any("the same" in label.lower() for label in labels.values())
    assert doc.year == 1762 and doc.metadata["genre"] == "letter"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's summaries, source lines and remark (rule G); the Index's decree after
    # Letter 376 and Clement XIII's reply after Letter 476.
    for gone in ("After the original", "After an old copy", "Tannoia, Book iii", "Cited by",
                 "We here give a fragment", "Answer to the petition", "SCHIARA",
                 "Answer of the Pope"):
        assert gone not in text, gone
    # Letter 423: the edition lost words where p. 64 turns, and the gap is marked.
    assert "hands of ecclesiastics. […] accept the house at Corato" in text
    # A list's figures at the end of their paragraphs are the saint's; a figure after an
    # accented letter is a note call.
    assert "Superfine gingerbreads: 4\n\nQueen's biscuits: 4" in text
    assert "a tarì a day" in text and not re.search(r"tarì ?\d", text)
    # A letter's signature is not left as a passage of its own.
    assert min(len(p.content) for p in doc.passages) >= 110
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_letters_3_builds_whole():
    vol = A.LETTERS[2]
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Letters 755 to 1065, then the seven of the supplement, which the print numbers afresh.
    assert [k.split("/")[-1] for k in chapters] == (
        [f"letter-{n}" for n in range(755, 1066)] + [f"supplement-{n}" for n in range(1, 8)])
    labels = dict((p.chapter_key.split("/")[-1], p.chapter_label) for p in doc.passages)
    assert labels["supplement-1"].startswith("Supplementary Letter 1: To Mgr. Teodoro Basta")
    assert not any("the same" in label.lower() for label in labels.values())
    assert doc.year == 1774 and doc.metadata["genre"] == "letter"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's summaries and source lines (rule G); the answers others gave to the
    # petitions in Letters 810 and 834.
    for gone in ("After the original", "After an old copy", "Tannoia, Book iv",
                 "following rescript was addressed", "RATTA, Regent",
                 "The answer to this petition", "MARQUIS CITO"):
        assert gone not in text, gone
    # Numbers the text means, not note calls: a rate and a Latin date's.
    assert "I must give 10 per cent. of my pension" in text
    assert A._keeps("sub die 23 Septembris", 7)
    assert "In § 2 and 3 of this Rule" in text
    # A heading's year is no note number.
    assert "The Same Rule approved by the King, but under another Form, in 1780" in text
    # The label that says the secretary wrote Letter 845.
    assert "(Letter written by order of the saint.)" in text
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_letters_4_builds_whole():
    vol = A.LETTERS[3]
    doc = _frozen(vol)
    chapters = list(dict.fromkeys(p.chapter_key for p in doc.passages))
    # Letters 1 to 241 with "151 (bis)"; 2, 3 and 5 are wholly Latin and left out (rule E).
    numbers = [str(n) for n in range(1, 242) if n not in (2, 3, 5)]
    numbers.insert(numbers.index("151") + 1, "151-bis")
    assert [k.split("/")[-1] for k in chapters] == [f"letter-{n}" for n in numbers]
    labels = dict((p.chapter_key.split("/")[-1], p.chapter_label) for p in doc.passages)
    assert not any("the same" in label.lower() for label in labels.values())
    assert doc.year == 1746 and doc.metadata["genre"] == "letter"
    # Every letter of this volume prints its year.
    dated = {p.chapter_key for p in doc.passages if re.search(r"1[67]\d\d", p.content)}
    assert dated == set(chapters)
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's summaries and source lines (rule G), and the Latin letters.
    for gone in ("After the original", "After an old copy", "Si forsan opus",
                 "Pluribus abhinc annis", "Tuae dignitatis majestas"):
        assert gone not in text, gone
    # Numbers the text means, not note calls: money, pages, a count, a range.
    for kept in ("(deducting 43 carlini for binding), 30.10", "85.85", "look at page 8 of my work",
                 "In all, 17 volumes", "De consensu, 26 to 31",
                 # His own place and date, which open like a source line ("From the original").
                 "From the Mission at Nola, February 10, 1759.",
                 "From the Mission at Nola, February 15, 1759."):
        assert kept in text, kept
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_letters_5_builds_whole():
    vol = A.LETTERS[4]
    doc = _frozen(vol)
    chapters = [k.split("/")[-1] for k in dict.fromkeys(p.chapter_key for p in doc.passages)]
    # Letters 242 to 378, then the Supplementary Letters, numbered afresh. The print's
    # supplementary Letters 8 and 9 are already in vol. XV (*Preaching*).
    assert chapters == [f"letter-{n}" for n in range(242, 379)] + [f"supplement-{n}" for n in range(1, 8)]
    labels = dict((p.chapter_key.split("/")[-1], p.chapter_label) for p in doc.passages)
    assert not any("the same" in label.lower() for label in labels.values())
    assert labels["letter-373"] == "Letter 373: Declaration annulling the conferring of a benefice"
    assert doc.year == 1744 and doc.metadata["genre"] == "letter"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's summaries and source lines (rule G), and the Congregation's replies.
    for gone in ("After the original", "After an old copy", "After the Roman edition",
                 "Tannoia, Life", "As a complement of this report", "returned the following response",
                 "The following is the response of the Sacred Congregation"):
        assert gone not in text, gone
    # Numbers the text means, not note calls, and lines that open like a source line.
    for kept in ("quaest. 74 a. 8", "sess. 21)", "about 80 priests", "art. 2 ad 1)", "de 2 praecept",
                 "cap. Constitutis 10 de Appell", "Prop. 47 damnata",
                 "From the beginning of our administration", "After Mass, all shall recite",
                 "Notification IV", "The Formal Condition of the Diocese"):
        assert kept in text, kept
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_divine_office_builds_whole():
    vol = A.DIVINE_OFFICE
    doc = _frozen(vol)
    chapters = [k.split("/", 1)[1] for k in dict.fromkeys(p.chapter_key for p in doc.passages)]
    # The dedication, the introduction, then every psalm once (118 over three hours) and the
    # canticles, in the order the Office says them.
    assert chapters[:9] == ["dedication", *(f"introduction/{n}" for n in ("i", "ii", "iii", "iv", "v", "vi", "vii")),
                            "psalm-94"]
    psalms = [k for k in chapters if k.startswith("psalm-")]
    assert sorted(psalms, key=lambda k: (int(k.split("/")[0][6:]), k)) == sorted(
        [f"psalm-{n}" for n in range(1, 151)] + ["psalm-118/terce", "psalm-118/sext-and-none"],
        key=lambda k: (int(k.split("/")[0][6:]), k))
    assert [k for k in chapters[8:] if not k.startswith("psalm-")] == [
        "canticle-of-the-three-children", "canticle-of-zachary", "canticle-of-the-prophet-isaias",
        "canticle-of-ezechias", "canticle-of-anna-mother-of-samuel", "canticle-of-moses",
        "canticle-of-habacuc", "canticle-of-moses-2", "magnificat", "canticle-of-simeon"]
    labels = {p.chapter_key.split("/", 1)[1]: p.chapter_label for p in doc.passages}
    assert labels["psalm-6"] == "Psalm VI (Sunday at Matins, First Nocturn)"
    assert doc.year == 1774 and doc.metadata["genre"] == "commentary"
    text = "\n\n".join(p.content for p in doc.passages)
    # The editor's directions to a psalm printed elsewhere (rule G).
    for gone in ("(For Psalm", "Here the first six verses", "Which Is Psalm XXX. Of"):
        assert gone not in text, gone
    assert any(p.content.startswith("Explanation of the Psalms and Canticles\n\n") for p in doc.passages)
    assert min(len(p.content) for p in doc.passages) >= 110
    # Figures the text means, not note calls.
    for kept in ("Dan. iii. 40", "in verses 1-5", "verses 5, 11, 12", "described in verses 26, 27",
                 "in verse 25.", "hom. 4)", "verse 17, in which", "nullum habuit regem"):
        assert kept in text, kept
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p)
    assert not any(re.search(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d", p.content) for p in doc.passages)
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_a_verse_a_canon_and_a_homily_keep_their_figures():
    for text in ("see verse 7 of this psalm", "The verses 1, 2, 6, and 7 are easy",
                 "(In Genes. hom. 4 and after)", "l. 2, c 8 of the City", "Sess. xxiv. can. 6 says",
                 "(1 Paral. xvi. 8)", "verses 5 et seq. of the psalm", "Apol. 2, p. 4"):
        assert A.strip_calls(text) == text


def test_a_cut_names_its_text_by_its_first_and_last_words():
    data = {"metadata": {"scan_id": "a"}, "passages": [
        {"id": "0001", "pages": ["1"], "leaves": [1],
         "text": "ONE.\n\nKept.\n\n\"Latina prima\n\nLatina ultima.\"\n\nKept too."}]}
    outline = [{"kind": "section", "key": "one", "level": 1, "label": "One",
                "paras": ["ONE."], "show": ["One"]},
               {"kind": "cut", "starts": '"Latina prima', "ends": 'ultima."'}]
    (section,) = A.sections(WAY, data, outline)
    assert section.paragraphs == ["One", "Kept.", "Kept too."]
    outline[1]["ends"] = "nowhere"
    with pytest.raises(ValueError, match="no end to the cut"):
        A.sections(WAY, data, outline)


def test_a_part_splices_into_another_part():
    import dataclasses
    vol = dataclasses.replace(WAY, parts=("second", "gap"))
    def passage(k, text):
        return {"id": k, "pages": ["1"], "leaves": [1], "text": text}
    texts = {WAY.work: {"metadata": {"scan_id": "a"}, "passages": [passage("0001", "One.")]},
             "second": {"metadata": {"scan_id": "b"},
                        "passages": [passage("0001", "Two.\n\n⟦gap⟧\n\nFour.")]},
             "gap": {"metadata": {"scan_id": "c"}, "passages": [passage("0001", "Three.")]}}
    data = A.read_volume(vol, texts)
    assert [(p["scan"], p["text"]) for p in data["passages"]] == [
        ("a", "One."), ("b", "Two."), ("c", "Three."), ("b", "Four.")]


def test_a_year_and_a_range_keep_their_figures():
    text = "in the year 33 after the birth of Christ.\n\n5 to 7 Jesus, having taken leave"
    assert A.strip_calls(text) == text
    assert A.strip_calls("he came to 3 the city") == "he came to the city"


def test_a_note_call_after_a_curly_closing_mark_comes_off():
    assert A.strip_calls("“ Sitio,”2 he said; “and why?” 4 Who") == '" Sitio," he said; "and why?" Who'


def test_a_volume_splices_a_part_at_its_marker_and_appends_the_rest():
    import dataclasses

    vol = dataclasses.replace(WAY, parts=("gap", "tail"))
    texts = {
        WAY.work: {"metadata": {"scan_id": "main"}, "passages": [
            {"id": "0001", "pages": ["19"], "text": "First.\n\n⟦gap⟧\n\nAfter the gap."},
            {"id": "0002", "pages": ["22"], "text": "Last of the main.", "continues": True}]},
        "gap": {"metadata": {"scan_id": "other"}, "passages": [
            {"id": "0001", "pages": ["20"], "text": "From the other copy."}]},
        "tail": {"metadata": {"scan_id": "later"}, "passages": [
            {"id": "0001", "pages": ["513"], "text": "The second volume."}]}}
    data = A.read_volume(vol, texts)
    assert [(p["id"], p["text"], p["scan"]) for p in data["passages"]] == [
        (f"{WAY.work}/0001", "First.", "main"),
        ("gap/0001", "From the other copy.", "other"),
        (f"{WAY.work}/0001+", "After the gap.", "main"),
        (f"{WAY.work}/0002", "Last of the main.", "main"),
        ("tail/0001", "The second volume.", "later")]
    paras = A.read_paragraphs(data)
    assert [p.text for p in paras] == ["First.", "From the other copy.",
                                       "After the gap. Last of the main.", "The second volume."]
    assert [p.scan for p in paras] == ["main", "other", "main", "later"]


def test_a_marker_naming_no_part_is_refused():
    texts = {WAY.work: {"metadata": {"scan_id": "main"}, "passages": [
        {"id": "0001", "pages": ["1"], "text": "⟦nowhere⟧"}]}}
    with pytest.raises(ValueError, match="names no part"):
        A.read_volume(WAY, texts)


def test_text_after_a_splice_carries_on_the_leaf_s_sentence_when_it_opens_in_lower_case():
    import dataclasses

    vol = dataclasses.replace(WAY, parts=("gap",))
    texts = {
        WAY.work: {"metadata": {"scan_id": "main"}, "passages": [
            {"id": "0001", "pages": ["19"],
             "text": "First.\n\n⟦gap⟧\n\nfavors. And on.\n\nNext."}]},
        "gap": {"metadata": {"scan_id": "other"}, "passages": [
            {"id": "0001", "pages": ["20"], "text": "we merit to receive greater"}]}}
    paras = A.read_paragraphs(A.read_volume(vol, texts))
    assert [p.text for p in paras] == [
        "First.", "we merit to receive greater favors. And on.", "Next."]


def test_a_passage_with_two_markers_is_refused():
    import dataclasses

    vol = dataclasses.replace(WAY, parts=("gap",))
    texts = {WAY.work: {"metadata": {"scan_id": "main"}, "passages": [
        {"id": "0001", "pages": ["1"], "text": "⟦gap⟧\n\nx\n\n⟦gap⟧"}]},
        "gap": {"metadata": {"scan_id": "other"}, "passages": []}}
    with pytest.raises(ValueError, match="2 markers"):
        A.read_volume(vol, texts)


def test_a_section_the_print_gives_no_heading_takes_the_one_supplied():
    texts = {WAY.work: {"metadata": {"scan_id": "main"}, "passages": [
        {"id": "0001", "pages": ["5"], "text": "TO THE INCARNATE WORD,\n\nFIRST.\n\nOn."}]}}
    outline = [
        {"kind": "section", "key": "dedication", "label": "Dedication", "paras": [],
         "show": ["Dedication"]},
        {"kind": "section", "key": "first", "label": "First", "paras": ["FIRST."],
         "show": ["First"]}]
    out = A.sections(WAY, A.read_volume(WAY, texts), outline)
    assert [(s.key, s.paragraphs, s.heads, s.pages) for s in out] == [
        ("dedication", ["Dedication", "TO THE INCARNATE WORD,"], {0: 1}, ["5"]),
        ("first", ["First", "On."], {0: 1}, ["5"])]
    with pytest.raises(ValueError, match="prints nothing"):
        A.sections(WAY, A.read_volume(WAY, texts), [{"kind": "head", "paras": []}])


def test_a_heading_printed_twice_in_a_section_takes_each_level_in_reading_order():
    texts = {WAY.work: {"metadata": {"scan_id": "main"}, "passages": [
        {"id": "0001", "pages": ["5"], "text": "I.\n\nPRAYERS.\n\nAntiphona\n\nI.\n\nOn."}]}}
    outline = [
        {"kind": "section", "key": "part-1", "label": "Part I", "paras": ["I.", "PRAYERS."],
         "level": 1, "show": ["I.", "Prayers"]},
        {"kind": "head", "paras": ["Antiphona"], "level": 2, "show": ["Antiphona"]},
        {"kind": "head", "paras": ["I."], "level": 3, "show": ["I."]}]
    doc = A.build_document(WAY, A.read_volume(WAY, texts), outline)
    (passage,) = doc.passages
    marks = passage.metadata["headings"]
    shown = [(passage.content[m["at"]:m["end"]], m["level"]) for m in marks]
    assert shown == [("I.", 1), ("Prayers", 1), ("Antiphona", 2), ("I.", 3)]
    assert problems(passage.content, marks) == []


@pytest.mark.parametrize("text", ["Chapter VII., § 2.", "at the end of § iv.: you must",
                                  "(Praxis Confess. cap. vii. § vii. n. 110 seq.)"])
def test_a_section_sign_before_its_number_stays(text):
    assert A.strip_calls(text) == text
