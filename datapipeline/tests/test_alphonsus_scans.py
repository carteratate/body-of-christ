"""St. Alphonsus de Liguori's Centenary Edition volumes from scanned editions (5.6c): the
adapter, `ingest/alphonsus_scans.py`, and each volume's outline. The volume tests read the
frozen text."""
import json
import re
from pathlib import Path

import pytest

from headings import problems
from ingest import alphonsus_scans as A
from ocr.fixes import read_text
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


# A curly mark the build should have folded, or a note call left standing after a word's
# closing mark ("3.30" and "10,000" are the text's own figures).
LEFT = re.compile(r"[“”‘’]|[^\s\d][\"'.…,;!?]\d")
# A call the frozen text still holds ("Lord;2go away"), the only one.
LEFT_STANDING = {"incarnation/novena/meditation-7/from-p10"}


@pytest.mark.parametrize("vol", A.VOLUMES, ids=lambda v: v.slug)
def test_each_volume_reads_clean(vol):
    # The source checks refuse these too, but CI, without the source files, skips them.
    doc = A.build_document(vol)
    references = [p.reference for p in doc.passages]
    assert sorted({r for r in references if references.count(r) > 1}) == []
    assert not [p.anchor for p in doc.passages
                if re.search("[æœÆŒ]", p.chapter_label + p.reference)]
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert is_scanned(p), p.anchor
        assert bool(LEFT.search(p.content)) == (p.anchor in LEFT_STANDING), p.anchor
        # "To the Same" names the person in the label, for a reader who sees that letter alone.
        if doc.metadata["genre"] == "letter":
            assert "the same" not in p.chapter_label.lower(), p.anchor
    # The figures set off by a space, each read: those taken off as calls and those kept as
    # references (pinned, so a change to the rule, or a new volume, shows both lists).
    pinned = json.loads((CALLS / f"{vol.work}.json").read_text(encoding="utf-8"))
    assert _spaced_figures(vol) == pinned


def test_a_verse_a_canon_and_a_homily_keep_their_figures():
    for text in ("see verse 7 of this psalm", "The verses 1, 2, 6, and 7 are easy",
                 "(In Genes. hom. 4 and after)", "l. 2, c 8 of the City", "Sess. xxiv. can. 6 says",
                 "(1 Paral. xvi. 8)", "verses 5 et seq. of the psalm", "Apol. 2, p. 4",
                 # Hours, money and a Latin date.
                 "Supper at 3.30.", "at 1 or at 1.30 o'clock",
                 "(deducting 43 carlini for binding), 30.10", "sub die 23 Septembris",
                 # A section sign before its number.
                 "In § 2 and 3 of this Rule", "Chapter VII., § 2.",
                 "at the end of § iv.: you must", "(Praxis Confess. cap. vii. § vii. n. 110 seq.)",
                 # A year, and a range that opens a paragraph.
                 "in the year 33 after the birth of Christ.\n\n5 to 7 Jesus, having taken leave"):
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


def test_a_note_call_after_a_curly_closing_mark_comes_off():
    assert A.strip_calls("“ Sitio,”2 he said; “and why?” 4 Who") == '" Sitio," he said; "and why?" Who'
    assert A.strip_calls("a tarì2 a day") == "a tarì a day"        # after an accented letter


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
        {"id": "0001", "pages": ["5"], "text": "Si quis non amat.\n\nI.\n\nPRAYERS.\n\nAntiphona\n\nI.\n\nOn."}]}}
    outline = [
        # A text printed over the section opens it, as its epigraph.
        {"kind": "epigraph", "paras": ["Si quis non amat."]},
        {"kind": "section", "key": "part-1", "label": "Part I", "paras": ["I.", "PRAYERS."],
         "level": 1, "show": ["I.", "Prayers"]},
        {"kind": "head", "paras": ["Antiphona"], "level": 2, "show": ["Antiphona"]},
        {"kind": "head", "paras": ["I."], "level": 3, "show": ["I."]}]
    doc = A.build_document(WAY, A.read_volume(WAY, texts), outline)
    (passage,) = doc.passages
    marks = passage.metadata["headings"]
    shown = [(passage.content[m["at"]:m["end"]], m.get("level", m["role"])) for m in marks]
    assert shown == [("Si quis non amat.", "epigraph"), ("I.", 1), ("Prayers", 1), ("Antiphona", 2), ("I.", 3)]
    assert problems(passage.content, marks) == []
