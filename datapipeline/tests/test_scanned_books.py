"""Scanned books built from an outline (5.6c): the shared adapter, `ingest/scanned_books.py`.
The tests of a real book read its frozen text and skip without it."""
import dataclasses
import json
import re

import pytest

import card_notes
from headings import problems
from ingest import scanned_books as M
from ocr.fixes import TEXTS_DIR

BOOK = M.Book("work", "scan", "a-book", "A Book", "An Author", 1900, "treatise", "source")
OUTLINE = [
    {"kind": "group", "paras": ["I", "THE PLAN"], "show": ["Part I", "The Plan"], "level": 1},
    {"kind": "section", "key": "part-1/i", "label": "Part I, I. The Design", "short": "Part I, I",
     "paras": ["I. THE DESIGN.", "CAUSA"], "show": ["I. The Design", "Causa"], "level": 2},
    {"kind": "head", "paras": ["I."], "show": ["I."], "level": 3},
    {"kind": "section", "key": "part-1/ii", "label": "Part I, II. The Model",
     "short": "Part I, II", "paras": ["II. THE MODEL."], "show": ["II. The Model"], "level": 2},
    {"kind": "drop", "paras": ["THE END."]},
]


def _data(*paragraphs):
    return {"work": "work", "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group)}
                         for k, group in enumerate(paragraphs, 1)]}


def _book():
    return _data(["I", "THE PLAN", "I. THE DESIGN.", "CAUSA", "Of grace1.", "I.", "Text."],
                 ["II. THE MODEL.", "More text.", "THE END."])


def test_an_outline_makes_the_sections_and_their_headings():
    trace = []
    first, second = M.sections(BOOK, _book(), OUTLINE, trace)
    assert (first.key, second.key) == ("part-1/i", "part-1/ii")
    assert first.paragraphs == ["Part I", "The Plan", "I. The Design", "Causa", "Of grace.",
                                "I.", "Text."]
    assert first.heads == {0: 1, 1: 1, 2: 2, 3: 2, 5: 3}
    assert (first.pages, second.pages) == (["1"], ["2"])
    assert [t for _, t, role in trace if role == "dropped"] == ["THE END."]


def test_a_book_in_two_volumes_is_read_as_one_and_each_passage_names_its_scan():
    book = dataclasses.replace(BOOK, parts=("work-b",))
    a = _data(["I", "THE PLAN", "I. THE DESIGN.", "CAUSA", "Of grace1.", "I.", "Text."])
    b = {**_data(["II. THE MODEL.", "More text.", "THE END."]), "work": "work-b",
         "metadata": {"scan_id": "scan-b"}}
    data = M.read_book(book, {"work": a, "work-b": b})
    assert [p["id"] for p in data["passages"]] == ["work/0001", "work-b/0001"]
    first, second = M.sections(book, data, OUTLINE)
    assert set(first.scans) == {"scan"} and set(second.scans) == {"scan-b"}
    # A book of one volume is read as it stands.
    assert M.read_book(BOOK, {"work": a}) is a


@pytest.mark.parametrize("paragraphs, problem", [
    (["Text before any heading."], "outside a section"),
    (["I", "THE PLAN", "Text under the Part."], "outside a section"),
    (["I", "THE PLAN", "I. THE DESIGN.", "CAUSA", "Text.", "I.", "Text."], "not found"),
    (["I", "THE PLAN", "I. THE DESIGN.", "CAUSA", "I.", "II. THE MODEL.", "Text.", "THE END."],
     "no text"),
])
def test_a_text_that_does_not_follow_its_outline_is_refused(paragraphs, problem):
    with pytest.raises(ValueError, match=problem):
        M.sections(BOOK, _data(paragraphs), OUTLINE)


@pytest.mark.parametrize("read, shown", [
    # The print sets one mark to open and to close.
    ("He says: ” I live ”, and goes.", "He says: “I live”, and goes."),
    ("He says:” I live” and goes.", "He says: “I live” and goes."),
    ("”Father”, He said, ” I thank Thee”.", "“Father”, He said, “I thank Thee”."),
    ("” ‘I live’, he says” (ibid.).", "“‘I live’, he says” (ibid.)."),
    ("« Si scires » and «donum Dei».", "“Si scires” and “donum Dei”."),
])
def test_one_way_quotation_marks_are_paired(read, shown):
    assert M.curl_quotes(read) == shown


def test_note_calls_come_off_and_figures_stay():
    assert M._text("The Son1”. In chapter 3 of 1. Cor., light,2 and 12 men.") == (
        "The Son”. In chapter 3 of 1. Cor., light, and 12 men.")


@pytest.mark.parametrize("text", ["John 3:16 and", "q.23, a.1", "Ps.118, 5", "A.D.70, it",
                                  "1,000 men", "1 Cor.3, 4"])
def test_a_figure_closed_up_to_its_reference_is_no_note_call(text):
    assert M.strip_calls(text) == text


@pytest.mark.parametrize("change", [{"kind": "heading"}, {"show": ["Part I"]},
                                    {"show": ["Part I", "The", "Plan"]}])
def test_a_faulty_outline_entry_is_refused(change):
    with pytest.raises(ValueError, match="outline entry 0"):
        M.sections(BOOK, _book(), [{**OUTLINE[0], **change}, *OUTLINE[1:]])


def test_dots_are_one_ellipsis():
    assert M._text("Lord ..... have mercy") == "Lord … have mercy"
    assert M._text("Lord... have mercy...") == "Lord… have mercy…"


# Prayers whose opening mark Fisher's printer never closed: each quotes a verse in marks of its own.
# The last is Angela of Foligno's: a speech of two paragraphs, the first with a saying in the same marks.
LEFT_OPEN = ("“O my Lord God, behold", "“Good Lord, since Thy time is everlasting",
             "“Blessed Lord, Thou in manner forgettest",
             "“Henceforth, oh my sons, ye will no longer")


@pytest.mark.parametrize("book", M.BOOKS, ids=lambda b: b.slug)
def test_a_book_builds_from_its_checked_text(book):
    if not (TEXTS_DIR / f"{book.work}.json").exists():
        pytest.skip("frozen OCR text not present")
    doc = M.build_document(book)
    assert (doc.title, doc.author) == (book.title, book.author)
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    pieces: dict[str, list[str]] = {}
    heads: set[str] = set()
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert all(p.metadata["pages"]), p.anchor
        assert not any(mark in p.content for mark in "^|*†‡«»"), p.anchor
        # A mark turned the wrong way stands against a space or a word on its wrong side.
        assert not re.search(r"“(?:\s|’(?!Tis\b))|[\w,;:.]“|[(]”|\s”(?!$)", p.content), p.anchor
        # A piece numbered "from-p1-2" goes on with the paragraph the passage before it cut.
        goes_on = re.search(r"/from-p\d+-\d+$", p.anchor)
        pieces.setdefault(list(pieces)[-1] if goes_on else p.anchor, []).append(p.content)
        heads |= {p.content[h["at"]:h["end"]] for h in p.metadata.get("headings", [])}
    # A paragraph too long for one passage can be cut inside a quotation, so its pieces are
    # read together. A speech of several paragraphs opens a mark at each and closes one at its
    # end, so a paragraph may end inside it where the next opens with its mark again.
    wholes = [(anchor, "".join(texts).split("\n\n")) for anchor, texts in pieces.items()]
    for (anchor, paras), (_, after) in zip(wholes, [*wholes[1:], ("", [""])]):
        text = "".join(paras)
        if text.count("“") == text.count("”"):
            continue
        # A speech can also go on under the next section's heading.
        opening = next((para for para in after if para not in heads), "")
        for para, following in zip(paras, [*paras[1:], opening]):
            unclosed = para.count("“") - para.count("”")
            unclosed -= sum(para.count(opening) for opening in LEFT_OPEN)
            # A speech's own paragraph may hold a closed quotation in the same marks.
            assert unclosed == 0 or (unclosed == 1 and following.startswith("“") and (
                para.startswith("“") or "”" not in para[para.rindex("“"):])), (anchor, para[:80])


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.MARMION_LIFE.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_marmion_christ_the_life_of_the_soul():
    doc = M.build_document(M.MARMION_LIFE)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert [sum(x.startswith(f"Part {n}, ") for x in labels) for n in ("I", "II")] == [6, 13]
    assert labels[0].startswith("Part I, I. The Divine Plan of Our Adoptive Predestination")
    text = "\n\n".join(p.content for p in doc.passages)
    # The Part's two groups open the conferences they stand over.
    for group, conference in (("A. Death to Sin", "III. Delicta Quis Intelligit?"),
                              ("B. Life for God", "V. The Truth in Charity")):
        assert f"{group}\n\n{conference}" in text
    # Others' matter before the text and the epigraph after it are left out (rule G).
    assert "Mercier" not in text and "Imprimatur" not in text
    # The Parts, groups and conferences with their subtitles; the numerals and Notes (100).
    heads = [h for p in doc.passages for h in p.metadata.get("headings", [])]
    assert len(heads) == 128
    # Marmion's own notes at the end of a conference stay.
    assert sum("Note" in p.content.split("\n\n") for p in doc.passages) == 4


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.MARMION_MYSTERIES.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_marmion_christ_in_his_mysteries():
    doc = M.build_document(M.MARMION_MYSTERIES)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # Twenty conferences numbered through the book; the mysteries' carry their season.
    assert labels.pop(0) == "Foreword"   # Marmion's own; the Pope's letter is left out
    assert [x.split(".")[0] for x in labels] == [
        *(f"Preliminary, {n}" for n in ("I", "II")), *(f"Part I, {n}" for n in ("III", "IV", "V")),
        *(f"Part II, {n}" for n in ("VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV",
                                    "XV", "XVI", "XVII", "XVIII", "XIX", "XX"))]
    assert labels[5] == "Part II, VI. Divine Preparations (Time of Advent)"
    text = "\n\n".join(p.content for p in doc.passages)
    # The fourteen Stations of the Cross are headings inside conference XIV.
    heads = [p.content[h["at"]:h["end"]] for p in doc.passages
             for h in p.metadata.get("headings", [])]
    assert sum(h.startswith(("I. Jesus Is Condemned", "XIV. Jesus Is Laid")) for h in heads) == 2
    assert len(heads) == 152
    # The epigraph after the text is left out, and the print's corrigenda are made.
    assert "VERBUM MANENS" not in text and "Pontificate" not in text
    assert "your eternal bond of love" in text and "the reality of His human nature" in text
    # Every figure left is one the text means.
    assert re.findall(r"\d+", text) == ["25", "1919", "1913", "91", "90", "90"]


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.POULAIN_GRACES.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_poulain_graces_of_interior_prayer():
    doc = M.build_document(M.POULAIN_GRACES)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # Two prefaces, 31 chapters, the Quietist extracts of chapter XXVII apart, and the canticle.
    assert len(labels) == 35 and sum(x.startswith("Chapter ") for x in labels) == 32
    assert labels[2] == "Chapter I. Principal Definitions" and labels[-1] == "The Mystic Union: Canticle"
    extracts = "Chapter XXVII. On Quietism: Extracts"
    # Every passage that quotes the condemned writers at length says so, and no other does.
    assert {p.chapter_label for p in doc.passages if p.note} == {extracts}
    assert all(p.note == M.POULAIN_QUIETISTS_NOTE for p in doc.passages if p.chapter_label == extracts)
    text = "\n\n".join(p.content for p in doc.passages)
    # Each chapter's sections are numbered in order; the print itself skips one number.
    breaks, last = [], 0
    for para in text.split("\n\n"):
        if para.startswith("Chapter ") or para.startswith("Author’s Preface"):
            last = 0
        elif m := re.match(r"(\d+)( bis| ter| quater)?\.—", para):
            number = int(m[1])
            if not (number == last + 1 or (number == last and m[2])):
                breaks.append((last, number))
            last = number
    assert breaks == [(41, 43)]
    # The contents, page-foot notes, running heads and the page of music are left out.
    assert "APPROBATION" not in text and "1st verse" not in text and "THE GRACES" not in text


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.MARMION_MONK.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_marmion_christ_the_ideal_of_the_monk():
    doc = M.build_document(M.MARMION_MONK)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # Marmion's preface, then eighteen conferences numbered through the two Parts.
    assert labels.pop(0) == "Preface"
    assert [sum(x.startswith(f"Part {n}, ") for x in labels) for n in ("I", "II")] == [4, 14]
    assert labels[4] == "Part II, V. Our Faith, the Victory over the World"
    text = "\n\n".join(p.content for p in doc.passages)
    # The second Part's two groups open the conferences they stand over.
    for group, conference in (("A. The Way of Abnegation\n\n(Reliquimus omnia)", "VIII. Compunction of Heart"),
                              ("B. The Life of Union with Christ\n\n(… et secuti sumus te)",
                               "XIII. The Opus Dei, Divine Praise")):
        assert f"{group}\n\n{conference}" in text
    # The index of conferences, running heads, page-foot notes and their calls are left out;
    # the five notes Marmion sets at the end of a conference stay.
    assert "INDEX OF" not in text and "Baudrillart" not in text and "IDEAL OF THE MONK" not in text
    assert sum("Note" in p.content.split("\n\n") for p in doc.passages) == 5
    # Every conference's numbered sections run in order from I.
    sections = [re.findall(r"(?m)^([IVX]+)\.$", "\n\n".join(
        p.content for p in doc.passages if p.chapter_label == label)) for label in labels]
    numerals = "I II III IV V VI VII VIII IX X XI".split()
    assert all(found == numerals[:len(found)] for found in sections)
    assert sum(map(len, sections)) == 115
    assert not re.search(r"[a-z.,;:”]\d", text)
    assert "what our Lord called “the tradition of men.”" in text
    assert text.endswith("Si revera Deum quaerit.”") or text.endswith("Si revera Deum quaerit.")


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.CONTRA_GENTILES_1.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_summa_contra_gentiles_book_1():
    doc = M.build_document(M.CONTRA_GENTILES_1)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # 102 chapters; the edition prints chapters LI and LII as one.
    numbers = [n for x in labels for n in re.findall(r"\d+", x.split(".")[0])]
    assert numbers == [str(n) for n in range(1, 103)] and len(labels) == 101
    assert labels[12] == "Chapter 13. Arguments in Proof of God's Existence"
    assert labels[50] == ("Chapters 51 and 52. Reasons for Inquiring How There Is a Multitude of "
                          "Things Understood in the Divine Intellect")
    text = "\n\n".join(p.content for p in doc.passages)
    heads = [p.content[h["at"]:h["end"]] for p in doc.passages
             for h in p.metadata.get("headings", [])]
    assert len(heads) == 202
    # Slips of the print put right by the Leonine Latin.
    assert "all that it knows, not successively but simultaneously" in text
    assert "it is past or future" in text and "rejoices in Himself and in other things" in text
    # The translator's preface and the volume's title are left out, and no note call is left.
    assert "embarked" not in text and "FIRST BOOK" not in text
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)
    assert text.endswith("be honour and glory for ever and ever. Amen.")


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.CONTRA_GENTILES_2.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_summa_contra_gentiles_book_2():
    doc = M.build_document(M.CONTRA_GENTILES_2)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # 101 chapters; the edition prints XIII and XIV, XXVIII and XXIX, LXXX and LXXXI as one.
    numbers = [n for x in labels for n in re.findall(r"\d+", x.split(".")[0])]
    assert numbers == [str(n) for n in range(1, 102)] and len(labels) == 98
    assert labels[7] == "Chapter 8. That God’s Power Is His Substance"
    text = "\n\n".join(p.content for p in doc.passages)
    # Slips of the print put right by the Leonine Latin.
    assert "Now the object of the will is a good understood" in text
    assert "comprise and contain corporeal creatures, not according to quantitative" in text
    assert "SECOND BOOK" not in text
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)
    assert text.endswith("and endureth through all ages. Amen.")


@pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w in
                            (M.CONTRA_GENTILES_3.work, *M.CONTRA_GENTILES_3.parts)),
                    reason="frozen OCR text not present")
def test_summa_contra_gentiles_book_3():
    doc = M.build_document(M.CONTRA_GENTILES_3)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # 163 chapters over two volumes; the edition prints V and VI, VIII and IX, XCV and XCVI,
    # CXXXVI and CXXXVII as one.
    numbers = [n for x in labels for n in re.findall(r"\d+", x.split(".")[0])]
    assert numbers == [str(n) for n in range(1, 164)] and len(labels) == 159
    # Each passage names the scan its volume was read from; Part II opens at LXXXIV.
    scans = {int(re.search(r"\d+", p.chapter_label)[0]): p.metadata["scan_id"]
             for p in doc.passages}
    assert {s for n, s in scans.items() if n < 84} == {"summacontragenti0000lond"}
    assert {s for n, s in scans.items() if n >= 84} == {"summacontragenti0000unse_l9e4"}
    text = "\n\n".join(p.content for p in doc.passages)
    # Slips of the print put right by the Leonine Latin, one in each volume.
    assert "A cause may be known through its effect in several ways" in text
    assert "the principle in speculative matters must always be necessary" in text
    assert "THIRD BOOK" not in text
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)
    assert text.endswith("to Him be honour and glory for ever. Amen.")


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.CONTRA_GENTILES_4.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_summa_contra_gentiles_book_4():
    doc = M.build_document(M.CONTRA_GENTILES_4)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert [x.split(".")[0] for x in labels] == [f"Chapter {n}" for n in range(1, 98)]
    # A title the page break cut in two, and one the scan ran on into its text.
    assert labels[43].endswith("Was Perfect in Body and Soul at the Moment of Conception")
    assert labels[96] == "Chapter 97. The State of the World After the Judgement"
    text = "\n\n".join(p.content for p in doc.passages)
    # The scan read page-foot notes into the sentences they stand under.
    assert "the opposition of affirmation and negation" in text
    assert not re.search(r"\bBk\.", text)
    assert "FOURTH BOOK" not in text
    # A page turn that cut a sentence, or a reference, in two.
    assert not re.search(r"(?:^|\n\n)[a-z0-9]", text)
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)
    assert text.endswith("AMEN.")


def test_a_section_sign_in_the_text_stays_and_one_that_calls_a_note_goes():
    assert M.strip_calls("as we saw (see § xvi.;) — part") == "as we saw (see § xvi.;) — part"
    assert M.strip_calls("signification (§ 29;) the notion") == "signification (§ 29;) the notion"
    assert M.strip_calls("originally constituted.§ In despite") == "originally constituted. In despite"
    assert M.strip_calls("a Cistercian (§ IX, and XLIX)") == "a Cistercian (§ IX, and XLIX)"
    assert "§" not in M.strip_calls("the kingdom of heaven. § I will give unto them")
    assert M.strip_calls("in wrath.”|| Who will") == "in wrath.” Who will"


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.MOEHLER_SYMBOLISM.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_moehler_symbolism():
    doc = M.build_document(M.MOEHLER_SYMBOLISM)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # The author's four prefaces, the Introduction's two parts and the 94 numbered sections.
    assert len(labels) == 100 and labels[0] == "Author's Preface to the First Edition"
    assert labels[4].startswith("Introduction, Part I. Nature")
    assert [x.split(".")[0] for x in labels[6:]] == [f"§ {n}" for n in range(1, 95)]
    text = "\n\n".join(p.content for p in doc.passages)
    # The German editor's preface and the appendix are others' words or notes, and left out.
    assert "fifth edition of this work was in the press" not in text and "APPENDIX" not in text
    # Slips of the print put right by the sense.
    assert "the former he is according to the flesh" in text
    assert "abominable therefore are the apostates" in text
    assert "Part II\n\nThe Smaller Protestant Sects" in text
    assert not re.search(r"[*†‡|^]|[^\s(]§|[A-Za-z.,;:!?”)]\d", text)
    assert text.endswith("very general diffusion.")


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.FABER_GROWTH.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_faber_growth_in_holiness():
    doc = M.build_document(M.FABER_GROWTH)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Prefatory Epistle"
    assert [x.split(".")[0] for x in labels[1:]] == [f"Chapter {n}" for n in range(1, 28)]
    text = "\n\n".join(p.content for p in doc.passages)
    # The Latin epigraphs before chapter 1 are whole paragraphs in Latin (rule E).
    assert "Quin etiam juniores" not in text and "GROWTH IN HOLINESS" not in text
    # Slips of the print put right by the sense.
    assert "mental prayer is necessary to perfection" in text
    assert "For it has no natural motive to feed upon" in text
    assert "Google" not in text and "THE END" not in text
    assert not re.search(r"[*†‡|^§]|[A-Za-z.,;:!?”)]\d", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.FABER_ALL_FOR_JESUS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_faber_all_for_jesus():
    doc = M.build_document(M.FABER_ALL_FOR_JESUS)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[:4] == ["Dedication", "Preface", "Preface to the Second Edition",
                          "Preface to the Fourth Edition"]
    assert [x.split(".")[0] for x in labels[4:13]] == [f"Chapter {n}" for n in range(1, 10)]
    assert labels[13:] == ["A Letter to the Members of the Confraternity of the Most Precious Blood"]
    text = "\n\n".join(p.content for p in doc.passages)
    # Lines the clean-up had filed with the foot-notes are back in the text.
    assert "It would be a waste of words to show how the practice" in text
    assert "It is not saying too much to call devotion to the" in text
    # A word the scan read as "b}'": the adapter takes the brace off as a mark.
    assert "That by this work we may worship" in text
    # A slip of the print put right by the sense.
    assert "We not only gain invaluable treasures for ourselves" in text
    assert "ALL FOR JESUS" not in text and "THE END" not in text
    assert not re.search(r"[*†‡|^§]|[A-Za-z.,;:!?”)]\d", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.SCHEEBEN_GLORIES.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_scheeben_glories_of_divine_grace():
    doc = M.build_document(M.SCHEEBEN_GLORIES)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[:3] == ["Author's Preface to the First Edition",
                          "Author's Preface to the Fourth Edition", "Introduction"]
    counts = {"I": 14, "II": 12, "III": 13, "IV": 8, "V": 13}
    assert [x.split(".")[0] for x in labels[3:]] == [
        f"Book {b}, Chapter {n}" for b, last in counts.items() for n in range(1, last + 1)]
    text = "\n\n".join(p.content for p in doc.passages)
    # The translator's own preface is left out (rule G).
    assert "Of making many books" not in text
    # A slip of the print put right by the sense.
    assert "Such external treasures do not touch the nature of man" in text
    # The scan sets the note figures apart from their words: none is left in the text.
    assert not re.search(r"[*†‡|^§]|[”’.,;:!?] \d{1,2}(?=\s|$)(?!\.)", re.sub(r"Chapters? [\d, ]+", "", text))


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.GERTRUDE_REVELATIONS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_gertrude_life_and_revelations():
    doc = M.build_document(M.GERTRUDE_REVELATIONS)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    counts = {"II": 24, "III": 72, "IV": 61, "V": 30}
    assert [x.split(".")[0] for x in labels] == [
        f"Part {p}, Chapter {n}" for p, last in counts.items() for n in range(1, last + 1)]
    text = "\n\n".join(p.content for p in doc.passages)
    # Each Part says who wrote it; Part I, the editor's life of the saint, is left out (rule G).
    assert text.startswith("Part II\n\nThe Revelations of St. Gertrude\n\nWritten by Herself")
    assert text.count("Compiled by the Religious of Her Monastery") == 3
    assert doc.notes == M.GERTRUDE_NOTE and doc.translation.startswith("Anonymous translation")
    # A chapter's feast and summary are headings, and its sections are marked in the text.
    assert "Chapter V\n\nFor the Feast of the Circumcision\n\nOf the holy name of Jesus" in text
    assert len(re.findall(r"(?m)^§ \d+\. ", text)) == 54
    # A sentence the scan broke, with a speck read into it (p. 528).
    assert "according to the merit which they have acquired" in text
    assert text.endswith("Deo gratias.")
    assert not re.search(r"[*†‡|^]|[A-Za-z.,;:!?”)]\d", text)


@pytest.mark.parametrize("book", [b for b in M.BOOKS if (TEXTS_DIR / f"{b.work}.json").exists()],
                         ids=lambda b: b.slug)
def test_no_stray_signs_in_the_frozen_text(book):
    """The adapter strips such a sign as a mark, which would hide a broken word ("b}'" for "by")."""
    for passage in json.loads((TEXTS_DIR / f"{book.work}.json").read_text())["passages"]:
        assert not re.search(r"[{}~<>\\_^]", passage["text"]), passage["id"]


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.GERTRUDE_EXERCISES.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_gertrude_exercises():
    doc = M.build_document(M.GERTRUDE_EXERCISES)
    assert list(dict.fromkeys(p.chapter_label for p in doc.passages)) == [
        "First Exercise. The Renewal of Baptismal Innocence",
        "Second Exercise. Spiritual Conversion",
        "Third Exercise. The Espousals and Consecration",
        "Fourth Exercise. Renewal of the Religious Profession",
        "Fifth Exercise. To Enkindle in the Soul the Love of God",
        "Sixth Exercise. Praise and Thanksgiving",
        "Seventh Exercise. Reparation. Preparation for Death"]
    text = "\n\n".join(p.content for p in doc.passages)
    # Dom Guéranger's introduction before each Exercise is left out (rule G).
    assert "\n\nSixth Exercise\n\nPraise and Thanksgiving\n\n" in text
    assert "Guéranger" not in text and "Gueranger" not in text
    # The canonical hours of the Fifth and the Seventh Exercise are headings.
    for hour in ("Matins", "Prime", "Tierce", "Sext", "None", "Vespers", "Compline"):
        assert text.count(f"\n\nAt {hour}\n\n") == 2, hour
    # The page's two narrow columns are read one after the other (p. 16).
    assert "Now renew within your soul the grace of Confirmation.\n\nO Jesus, King most" in text
    assert doc.translation == "Anonymous translation (Burns and Lambert, 1863)"
    assert not re.search(r"[*†‡|^]|[A-Za-z.,;:!?”)]\d", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.LALLEMANT_DOCTRINE.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_lallemant_spiritual_doctrine():
    doc = M.build_document(M.LALLEMANT_DOCTRINE)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    chapters = {"principle-1": 2, "principle-2/section-1": 3, "principle-2/section-2": 6,
                "principle-3": 5, "principle-4": 6, "principle-5": 4, "principle-6/section-1": 4,
                "principle-6/section-2": 2, "principle-6/section-3": 9, "principle-7": 4,
                "additions": 10}
    assert [k for k in keys if not k.endswith("introduction")] == [
        f"{part}/{n}" for part, last in chapters.items() for n in range(1, last + 1)]
    # The lines printed under a Principle's title, before its first chapter or section.
    assert [k for k in keys if k.endswith("introduction")] == [
        "introduction", "principle-2/introduction", "principle-6/introduction",
        "principle-7/introduction"]
    text = "\n\n".join(p.content for p in doc.passages)
    # The compiler's life of Father Lallemant and his advertisement are left out (rule G).
    assert text.startswith("The Spiritual Doctrine\n\nAll that F. Rigoleu collected")
    assert "Certain Thoughts of Father Lallemant\n\ncollected by\n\nFather John Joseph" in text
    # The section numbers the scan lost are back: every article's numbers run on.
    marks = re.findall(r"(?m)^(Chapter|Article|§) ([IVX]+)$", text)
    roman = {r: n for n, r in enumerate(
        ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"), 1)}
    last = 0
    for kind, number in marks:
        last = roman[number] if kind == "§" and roman[number] == last + 1 else (
            0 if kind != "§" else pytest.fail(f"§ {number} after § {last}"))
    assert doc.notes == M.LALLEMANT_NOTE and doc.date_display == "first published 1694"
    assert text.endswith("take away all scandals from Thy kingdom.”")
    assert not re.search(r"[*†‡|^]|[A-Za-z.,;:!?”)]\d", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.WILLIAM_GOLDEN_EPISTLE.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_william_golden_epistle():
    doc = M.build_document(M.WILLIAM_GOLDEN_EPISTLE)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["preface"] + [f"chapter-{n}" for n in range(1, 17)]
    text = "\n\n".join(p.content for p in doc.passages)
    # The preface numbers its own sections; the letter's 71 then run on through the chapters.
    sections = [int(n) for n in re.findall(r"(?m)^(\d+)\. ", text)]
    assert sections == [*range(1, 8), *range(1, 72)]
    # Pages 46 and 91 are blurred in the scan: read from the page images.
    assert "25. Now the cell, and steadfast endurance in the cell, are as it were the shop" in text
    assert "it may and ought to cleave unto Him whose image it is. And therefore although on" in text
    assert text.startswith("The Preface\n\nBrother William to his masters and brethren")
    assert text.endswith("My secret is to myself, my secret is to myself.")
    assert not re.search(r"[*†‡|^\[\]\u0400-\u04ff]|[A-Za-z.,;:!?”)]\d", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.AVILA_LETTERS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_avila_letters():
    doc = M.build_document(M.AVILA_LETTERS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == [f"letter-{n}" for n in range(1, 26)]
    text = "\n\n".join(p.content for p in doc.passages)
    # The translators' introductions to Letters I to IV are left out (rule G).
    assert text.startswith("Letter I\n\nTo Saint Teresa, Discussing Her Account of Her Spiritual "
                           "Life\n\nMay the grace and peace of Jesus Christ")
    assert "led by God along such extraordinary" not in text
    assert "It was the custom in Spain" not in text
    # Fifteen rules, each numbered as the print numbers them.
    rules = text[text.index("Fifteen rules for one who"):text.index("\n\nLetter III\n\n")]
    assert re.findall(r"(?m)^([IVX]+)\. ", rules) == [
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV",
        "XV"]
    assert doc.notes == M.AVILA_NOTE and doc.date_display == "by 1569"
    assert not re.search(r"[*†‡|^\[\]]|[A-Za-z.,;:!?”)]\d", text)


def test_a_long_label_ends_with_a_clause_or_an_ellipsis():
    clip = M.clip_label
    assert clip("Chapter 1. Short") == "Chapter 1. Short"
    clause = "Part V, Chapter 2. Of the happy death of St. Mechtilde, and her reward in heaven"
    assert clip(f"{clause} — Of the merits and intercession of the saints and how we may obtain "
                "their help") == clause
    # Neither "St." nor an initial ends a clause.
    long = "Chapter 3. Of the death of Sisters M. and L. and of St. " + "word " * 30
    assert clip(long).endswith(" word…") and len(clip(long)) <= 140
    # A comma does not finish the title's sense.
    title = ("Chapter 113. That the Rational Creature Is Directed to Its Action by God Not Only "
             "in Its Relation to the Species")
    assert clip(f"{title}, but Also in Its Relation to the Individual") == f"{title}…"


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.ELIZABETH_PRAISE.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_elizabeth_praise_of_glory():
    doc = M.build_document(M.ELIZABETH_PRAISE)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    counts = {"letters/friend": 4, "letters/canon": 6, "letters/madame": 7, "letters/carmelite": 2}
    assert keys == [
        *(f"last-retreat/{n}" for n in range(1, 17)), "prayer",
        *(f"{part}/{n}" for part, last in counts.items() for n in range(1, last + 1)),
        "letters/fragments", *(f"heaven-on-earth/{n}" for n in range(1, 11))]
    text = "\n\n".join(p.content for p in doc.passages)
    # Only her own writings: not the prioress's note, nor the priest's letter about her (p. 285).
    assert text.startswith("The Last Retreat of “Laudem Gloriae”\n\nFirst Day\n\n“Nescivi!”")
    assert "We have kept the titles" not in text and "CATEZ" not in text.upper()
    assert "easier to perceive the divine action" not in text
    assert "O my God, Trinity Whom I a" in text
    assert doc.notes == M.ELIZABETH_NOTE and doc.date_display == "1901 to 1906"
    assert not re.search(r"[*†‡§|^]|[.,;:!?”][ftJT%\d](?![\w’'])", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.VIANNEY_THOUGHTS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_thoughts_of_the_cure_of_ars():
    doc = M.build_document(M.VIANNEY_THOUGHTS)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels == [f"Chapter {n}. {title}" for n, title in enumerate((
        "Salvation", "Love for God", "The Pure Soul", "The Holy Spirit", "The Blessed Virgin",
        "Prayer", "The Priest", "The Eucharist", "Sin", "Hell", "Suffering",
        "Hope and Heaven"), 1)]
    text = "\n\n".join(p.content for p in doc.passages)
    # Each thought is a paragraph of its own; the translator's preface is not part of the text.
    assert "\n\nPrayer is a foretaste of Heaven, a product of paradise." in text
    assert "\n\nWe have always two secretaries, the demon" in text
    assert text.endswith("Behold the soul embalmed for all eternity!")
    assert "little flowers" not in text and "THOUGHTS OF THE CUR" not in text.upper()
    assert doc.notes == M.VIANNEY_THOUGHTS_NOTE and doc.date_display == "by 1859"
    assert not re.search(r"[*†‡§|^\"']|“ | ”", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.VIANNEY_SPIRIT.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_spirit_of_the_cure_of_ars():
    doc = M.build_document(M.VIANNEY_SPIRIT)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    counts = {"catechism": 21, "homily": 5, "exhortation": 17}
    assert keys == [f"{kind}-{n}" for kind, last in counts.items() for n in range(1, last + 1)]
    labels = {p.chapter_label for p in doc.passages}
    assert {"Catechism 1. On Salvation", "Catechism 15. On Sin (continued)", "Exhortation 1",
            "Homily 5. For the Last Sunday in the Year"} <= labels
    text = "\n\n".join(p.content for p in doc.passages)
    # Only his own words: not Monnin's introductions, nor his comment closing the second homily.
    assert "The cholera had visited" not in text and "We seem to find here" not in text
    assert "beauty of the comparison" not in text and "PART IV" not in text
    assert "[The rest of the homily was lost in cries of admiration" in text
    assert doc.notes == M.VIANNEY_SPIRIT_NOTE and doc.date_display == "by 1859"
    assert not re.search(r"[*†‡§|^\"']|“ | ”", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.KNOX_BELIEF.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_belief_of_catholics():
    doc = M.build_document(M.KNOX_BELIEF)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["preface", *(f"chapter-{n}" for n in range(1, 20))]
    labels = {p.chapter_label for p in doc.passages}
    assert {"Preface", "Chapter 1. The Modern Distaste for Religion",
            "Chapter 19. Catholicism and the Future"} <= labels
    text = "\n\n".join(p.content for p in doc.passages)
    # The stanza the clean-up filed with the page-foot notes is back in its place (p. 178).
    assert ("“Does the fish soar to find the ocean,\nThe eagle plunge to find the air,\n"
            "That we ask of the stars in motion\nIf they have rumour of thee there?\n\n"
            "Not where the wheeling systems darken,") in text
    # What only looks like a note call stays: a verse, a grade, the "t" of a contraction.
    for words in ("Matthew xix. 9. The exception", "C3 men in the battle of life",
                  "I don’t know nothing about that", "Why shouldn’t I?"):
        assert words in text
    # Library stamps, running heads and page-foot notes are out.
    assert "THE BELIEF OF CATHOLICS" not in text and "SEMINAR" not in text
    assert "Back to Methuselah" not in text and "scholastic opposite" not in text
    assert not re.search(r"[*†‡|^\"']|“ | ”|\bot\b|\bate the\b", text)


@pytest.mark.parametrize(("printed", "read"), [
    ("I don’t know. We can't tell.", "I don’t know. We can’t tell."),
    ("those who are C3 men", "those who are C3 men"),
    ("so it seemed to us all4 then", "so it seemed to us all then"),
    ("than such as I1, or a man’s,t indeed", "than such as I, or a man’s, indeed"),
])
def test_a_contraction_and_a_grade_are_not_note_calls(printed, read):
    assert M.strip_calls(printed) == read


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.CHESTERTON_THING.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_thing():
    doc = M.build_document(M.CHESTERTON_THING)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["introduction", *(f"chapter-{n}" for n in range(2, 36))]
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[1] == "The Sceptic as a Critic" and labels[-1] == "The Spirit of Christmas"
    assert {"Why I Am a Catholic", "Logic—and Lawn Tennis"} <= set(labels)
    text = "\n\n".join(p.content for p in doc.passages)
    # The last line of p. 44, which the clean-up filed with the page-foot notes.
    assert "but because it is sense." in text
    assert text.endswith("the spirit of liberty.")
    assert "The Forum for" not in text and "THE THING" not in text
    assert "The mediaeval mystic" in text and "medieval" not in text
    assert not re.search(r"[*†‡|^\"']|“ | ”", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.BELLARMINE_ASCENT.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_bellarmine_ascent():
    doc = M.build_document(M.BELLARMINE_ASCENT)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    chapters = [6, 5, 4, 8, 4, 6, 6, 10, 6, 8, 5, 5, 5, 4, 5]
    assert keys == ["preface", *(f"{step}/{c}" for step, n in enumerate(chapters, 1)
                                 for c in range(1, n + 1))]
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "The Author’s Preface"
    assert labels[2] == "Step I, Chapter 2. God Our Creator"
    text = "\n\n".join(p.content for p in doc.passages)
    # The openings the clean-up had filed with the page-foot notes, each under its headings.
    opening = {}
    for p in doc.passages:
        opening.setdefault(p.chapter_key.split("/", 1)[1], p.content)
    for step, name, title in ((2, "Second", "the Greater World"), (6, "Sixth", "Fire"),
                              (8, "Eighth", "the Reasonable Soul"), (10, "Tenth", "God’s Essence")):
        assert opening[f"{step}/1"].startswith(
            f"The {name} Step\n\nFrom the Consideration of {title}")
        assert len(opening[f"{step}/1"].split("\n\n")[4]) > 200
    assert text.endswith("Laus Deo qui dedit velle et perficere.")
    assert "THE MIND TO GOD" not in text and "Brodrick" not in text
    assert not re.search(r"[*†‡|^§¶\"\d]", text.replace("cap. 30", ""))


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.BELLARMINE_SEVEN_WORDS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_bellarmine_seven_words():
    doc = M.build_document(M.BELLARMINE_SEVEN_WORDS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["preface", *(f"1/{c}" for c in range(1, 13)), *(f"2/{c}" for c in range(1, 25))]
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # Titles that a page break cut in two.
    assert labels[7] == ("Book I, Chapter 7. The Third Fruit to Be Drawn from the Consideration of "
                         "the Second Word Spoken by Christ upon the Cross")
    assert labels[19] == "Book II, Chapter 7. The Literal Explanation of the Fifth Word, “I thirst”"
    text = "\n\n".join(p.content for p in doc.passages)
    # The contents and the page-foot notes the scan read into the sentences they stand under.
    assert "CONTENTS" not in text and "xxvii" not in text
    # Debris the first checks missed: a stray mark opening a paragraph, a mark with no space after
    # it, a name left in small capitals.
    assert not re.search(r"(?m)^(?:[),.;]|‘ )|[,;][A-Za-z]|— |our Lord JESUS|\bMARY\b", text)
    assert not re.search(r"[*†‡|^§¶\"]|“ | ”", text)
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.BERNARD_SEASONS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_bernard_sermons_advent_christmas():
    doc = M.build_document(M.BERNARD_SEASONS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == [*(f"advent/{n}" for n in range(1, 8)), "glories/preface",
                    *(f"glories/{n}" for n in range(1, 5)), "glories/apology",
                    *(f"christmas-eve/{n}" for n in range(1, 7)),
                    *(f"christmas-day/{n}" for n in range(1, 6)), "holy-innocents",
                    "circumcision/1", "circumcision/2", "circumcision-octave"]
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == ("First Sermon for Advent: On the Coming of Christ and the Circumstances "
                         "Which Attended It")
    text = "\n\n".join(p.content for p in doc.passages)
    # A heading and two whole lines the scan left out, and a letter that failed to print.
    assert "Sermons for Christmas Day\n\n" in text and "with the wisdom" in text
    assert "associates things divine with things human, the lowest with the highest" in text
    # A page-foot note and the sheets' signatures the scan read into the sentences they stand under.
    assert "ch. lxxi" not in text and not re.search(r"\b2[A-D]\b", text)
    assert text.endswith("nothing otherwise than has been commanded.")
    # No passage holds only a title and its verse, and none opens inside a printed paragraph.
    assert min(len(p.content) for p in doc.passages) > 400
    assert "is everywhere occurring? We have “over Sion,”" in text
    assert not re.search(r"[*†‡|^§¶\"]|“ | ”", text)
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.BERNARD_PSALM_90.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_bernard_sermons_psalm_90():
    doc = M.build_document(M.BERNARD_PSALM_90)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["preface", *(str(n) for n in range(1, 18))]
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[2] == "Second Sermon: On the Lord’s Care of His Elect"
    text = "\n\n".join(p.content for p in doc.passages)
    # Every sermon opens with its title, its subject and the verse it preaches on.
    assert len(re.findall(r"(?:^|\n\n)\w+ Sermon on Psalm XC\n\nOn [^\n]+\n\n“[^\n]+”\n\n", text)) == 17
    assert min(len(p.content) for p in doc.passages) > 400
    # The translator's notes, which the scan read into the text, are left out.
    assert "Translator" not in text and "Maria Cassabolita" not in text
    assert text.endswith("Who is over all things, God blessed for ever. Amen.")
    assert not re.search(r"[*†‡|^§¶\"]|“ | ”", text)
    assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.TERESA_CONCEPTIONS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_teresa_minor_works():
    texts = {}
    for book, keys in ((M.TERESA_EXCLAMATIONS, [str(n) for n in range(1, 17)]),
                       (M.TERESA_CONCEPTIONS, ["introduction", *(str(n) for n in range(1, 8))]),
                       (M.TERESA_MAXIMS, ["maxims"]),
                       (M.TERESA_POEMS, [*(str(n) for n in range(1, 35)), "prayer"])):
        doc = M.build_document(book)
        assert list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages)) == keys
        texts[book.slug] = text = "\n\n".join(p.content for p in doc.passages)
        assert not re.search(r"[*†‡|^§¶\"]|“ | ”", text)
        assert not re.search(r"[A-Za-z.,;:!?”)]\d|\d[A-Za-z]|[a-z”.,] \d+ [A-Za-z]", text)
    # Lines the scan left out at the foot of a page.
    assert "love alone gives value to our actions" in texts["exclamations"]
    conceptions = texts["conceptions-of-the-love-of-god"]
    assert "this our true Lover has need of us" in conceptions
    # The editors' lists of a chapter's sections, and their notes.
    assert "Peace proceeding from laxity" not in conceptions and "Migne" not in conceptions
    numbers = [int(n) for n in re.findall(r"(?m)^(\d+)\. ", texts["maxims"])]
    assert numbers == list(range(1, 70))
    # Verse keeps its lines and stanzas; a speaker's dash opens its line.
    poems = texts["poems"]
    assert "Draws near" not in poems and "so clear!\n—Angels, for the Dawn draws near.\n\nHark!" in poems
    assert "—God and my happy destiny!" in poems           # lost at the foot of p. 27
    # A caution stands on the 19 poems the editor does not vouch for.
    doubted = {p.chapter_key.split("/")[1] for p in M.build_document(M.TERESA_POEMS).passages
               if p.note in (M.TERESA_POEM_DOUBT, M.TERESA_POEM_UNLIKELY)}
    assert len(doubted) == 19 and not doubted & {"1", "2", "3", "4", "12", "21", "25", "33", "prayer"}
    assert "Let us both die!\n\nWhat will men" in poems and "eh?\n\nShepherd, I know" in poems
    # Poems 35 and 36 are not hers.
    assert "I am not moved, my God" not in poems and "Jesus of Nazareth" not in poems


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.BONAVENTURE_HOLINESS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_bonaventure_holiness_of_life():
    doc = M.build_document(M.BONAVENTURE_HOLINESS)
    text = "\n\n".join(p.content for p in doc.passages)
    assert list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages)) == [
        "preface", *(str(n) for n in range(1, 9))]
    # The archbishop's foreword and the editor's introduction, between the Preface and Chapter I.
    assert "MCINTYRE" not in text.upper() and "Breviloquium" not in text
    assert "succumbs frequently to temptation.\n\nSt. Isidore realised" in text   # a lost line
    assert "fulfilment of duty" in text and "inmost recesses" in text   # words broken over a page
    # No note call, page-foot note or stray mark; the one figure is the 118th Psalm's.
    assert re.findall(r"\d+\w*", text) == ["118th"]
    assert not re.search(r"[*†‡|^§¶\"]|“ | ”|\s—|nesss", text)


def test_montfort_secret_of_mary():
    doc = M.build_document(M.MONTFORT_SECRET)
    text = "\n\n".join(p.content for p in doc.passages)
    assert list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages)) == [
        "secret", "tree-of-life", "prayer-to-jesus", "prayer-to-mary"]
    # The devotions added in the Poitiers edition are no part of the Secret.
    assert "Which it is well to make every morning" not in text
    assert text.endswith("through time, and through eternity. Amen. So be it.")
    # Paragraphs that open at the top of a page; the print's guillemets set as quotation marks.
    assert "deserve to know.\n\nAccording to the measure" in text
    assert "“Make thyself,” He said, “my mother’s slave:” she did so" in text
    assert text.count("“") == text.count("”") == 24
    assert not re.search(r"[*†‡|^§¶\"«»]|“ | ”|\s—", text)


def test_alcantara_golden_treatise():
    doc = M.build_document(M.ALCANTARA_TREATISE)
    text = "\n\n".join(p.content for p in doc.passages)
    days = "monday tuesday wednesday thursday friday saturday sunday".split()
    assert list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages)) == [
        "1-1", "1-2", *(f"1-2-{d}" for d in days), "1-3", "1-4", *(f"1-4-{d}" for d in days),
        *(f"1-{n}" for n in range(5, 13)), *(f"2-{n}" for n in range(1, 6))]
    # The side notes leave the text, and the words broken beside them are whole.
    assert "What to do" not in text and "BLESSED ALCANTARA" not in text
    assert "Secondly, a diligent custody of the heart from every vain" in text
    assert "overcome with fighting, not with flying" in text
    assert "nothing more pleasant, nothing more easy, than to insist to prayer" in text
    assert "most addicted, laying open to our heavenly physician" in text
    assert not re.search(r"[*†‡|^§¶\"«»\d]|“ | ”|\s—|—\s", text)


def test_alacoque_autobiography():
    doc = M.build_document(M.ALACOQUE_LIFE)
    text = "\n\n".join(p.content for p in doc.passages)
    # The edition's 111 numbered summaries, printed in the side of the text, are its headings.
    assert [int(n) for n in re.findall(r"^(\d{1,3})\. [A-Z“]", text, re.M)] == list(range(1, 112))
    assert len({p.chapter_key for p in doc.passages}) == 105
    assert doc.passages[0].content.split("\n\n")[1] == "LIVE ✠ JESUS!"
    assert text.endswith("than over a soul in trouble and disquietude.")
    # Words that stood beside a summary, and a note at a page's foot.
    assert "I was now sent to one of my uncles whose daughter was a religious" in text
    assert "both from my quick and sensitive nature as also from creatures and the devil" in text
    assert "torn in the original" not in text
    assert "without Whom all the rest is nothing to me. When, therefore" in text and "“”" not in text
    assert not re.search(r"[*†‡|^§¶\"«»]|“ | ”|\s—|—\s|[a-z]\d", text)


def test_grou_manual_for_interior_souls():
    doc = M.build_document(M.GROU_INTERIOR_SOULS)
    text = "\n\n".join(p.content for p in doc.passages)
    assert list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages)) == [
        str(n) for n in range(1, 64)]
    assert doc.passages[0].content.startswith(
        "Chapter I\n\nOn True and Solid Devotion\n\nThe word devotion, which is derived")
    assert text.endswith("What danger can there possibly be in a way so perfect?")
    # Chapter numbers the scan lost, small words it dropped, and a line it repeated.
    assert "Chapter XXXIII\n\nOn Humility" in text and "Chapter LVIII\n\n" in text
    assert "He does not compose his exterior" in text
    assert text.count("Mary sacrificed herself, and more than herself, by sacrificing") == 1
    assert not re.search(r"[*†‡|^§¶\"«»]|“ | ”|\s—|—[ ]|““|“”|[a-z]\d", text)


def test_paul_of_the_cross_flowers_of_the_passion():
    doc = M.build_document(M.PAUL_CROSS_FLOWERS)
    text = "\n\n".join(p.content for p in doc.passages)
    assert list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages)) == [
        str(n) for n in range(1, 33)]
    # Titles in black letter, which the scan misread or lost, and the summary's eighteen parts.
    labels = {p.chapter_label for p in doc.passages}
    assert {"The Passion and Hope", "The Passion and Charity towards God"} <= labels
    assert re.findall(r"^([IVX]+)\. [A-Z][A-Za-z ]+$", text, re.M) == (
        "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII".split())
    # Thoughts the scan took for page-foot notes, and a true note.
    assert "I would fain say much, but in order" in text
    assert "6. After dinner take some recreation in company with others" in text
    assert "miraculously recovered" not in text
    # Words broken at a page's end, and paragraphs that open beside a speck and at a page's top.
    assert "dryness, desolation, abandonment" in text and "their derisions, and" in text
    assert "\n\nFar from consoling me" in text and "\n\nLord, dispose of me as Thou" in text
    assert not re.search(r"[*†‡|^§¶\"«»<>]|“ | ”|\s—|— |no paragraph|[a-z]\d", text)


def test_no_card_credits_an_anonymous_translation_to_a_translator():
    # An unnamed translation's line is named in `card_notes._TRANSLATIONS_AS_IS`; one left out of
    # it would read "Translated by Anonymous translation (…)".
    works = (TEXTS_DIR.parents[1] / "registry" / "works.json").read_text(encoding="utf-8")
    assert "Translated by Anonymous" not in works


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.LITTLE_FLOWERS.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_little_flowers():
    doc = M.build_document(M.LITTLE_FLOWERS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["introduction", *map(str, range(1, 53)),
                    *(f"{work}/{n}" for work, count in (("stigmas", 10), ("juniper", 15), ("giles", 9))
                      for n in range(1, count + 1))]
    labels = {p.chapter_key.split("/", 1)[1]: p.chapter_label for p in doc.passages}
    assert labels["20"] == ("Chapter 20. Of the miracle which St Francis performed when he "
                            "converted the Wolf of Gubbio")
    assert labels["stigmas/3"] == "The Third Consideration on the Holy Stigmas"
    text = "\n\n".join(p.content for p in doc.passages)
    # Slips of the print put right, and a page-foot note the OCR ran into the text.
    assert "received the counsel of St Clare" in text and "presume to have property" in text
    assert "and gave it to him" in text and "Compostella" not in text
    assert text.endswith("in the convent of the Friars Minor.")
    assert "PRINTERS" not in text and "The Little Flowers\n" not in text
    assert not re.search(r"[*†‡|^\"'\[\]]", text)


def test_francis_writings():
    doc = M.build_document(M.FRANCIS_WRITINGS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys[:28] == [f"admonition/{n}" for n in range(1, 29)]
    assert [k for k in keys if "-rule" in k] == [
        "first-rule", *(f"first-rule/{n}" for n in range(1, 24)),
        *(f"second-rule/{n}" for n in range(1, 13))]
    assert keys[-4:] == ["canticle", "office/holy-week", "office/easter", "office/christmas"]
    labels = {p.chapter_key.split("/", 1)[1]: p.chapter_label for p in doc.passages}
    assert labels["admonition/13"] == "Admonition 13. Of Patience"
    assert labels["canticle"] == "The Canticle of the Sun"
    canticle = "\n\n".join(p.content for p in doc.passages if p.chapter_label == labels["canticle"])
    assert "\nTo Thee alone do they belong, most High,\n" in canticle   # one verse to a line
    text = "\n\n".join(p.content for p in doc.passages)
    # Leo's name, printed with St. Francis's thau sign through it.
    assert "Brother Leo may the Lord bless thee" in text and "LeTo" not in text
    # No page of the printed book, and none of the translator's introductions or notes.
    assert "as above." in text and not re.search(r"\bpp?\. \d", text)
    assert "Wadding" not in text and "Quaracchi" not in text and "codex" not in text.lower()
    assert not re.search(r"[*†‡|^\"']", text)


def test_catherine_dialogue():
    doc = M.build_document(M.CATHERINE_DIALOGUE)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == [str(n) for n in range(1, 149)]
    labels = {p.chapter_key.split("/", 1)[1]: p.chapter_label for p in doc.passages}
    assert labels["88"] == "Chapter 88. How there are five kinds of tears"
    # The print sets a treatise's title under its first chapter's number; the reader sees the
    # treatise first.
    first = {p.anchor.split("/", 1)[1]: p.content for p in doc.passages}
    assert first["1"].startswith("The Dialogue of St. Catherine of Siena\n\nA Treatise of Divine "
                                 "Providence\n\nChapter I\n\nHow a soul")
    for n, name in ((9, "Discretion"), (65, "Prayer"), (135, "Obedience")):
        assert first[str(n)].startswith(f"A Treatise of {name}\n\nChapter ")
    text = "\n\n".join(p.content for p in doc.passages)
    # A chapter number the print gives as CLXVI, and slips of the print put right.
    assert "Chapter CXLVI\n\n" in text and "CLXVI" not in text
    assert "If they would only see" in text and "begotton" not in text
    assert "BALLANTYNE" not in text.upper() and "THE DIALOGUE OF ST" not in text
    assert text.endswith("my soul is about to become inebriated afresh.”")
    # The edition is not the whole book, and the reader is told so.
    assert doc.notes == M.CATHERINE_NOTE
    assert any("that S. Peter loved" in p.content for p in doc.passages)
    assert any("oh! Sea Profound" in p.content for p in doc.passages)
    assert not re.search(r"[*†‡|^\"'\d]", text)


def test_bridget_revelations():
    doc = M.build_document(M.BRIDGET_REVELATIONS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == [str(n) for n in range(1, 26)]
    labels = {p.chapter_key.split("/", 1)[1]: p.chapter_label for p in doc.passages}
    assert labels["10"] == "Chapter 10. On the Flight into Egypt"
    text = "\n\n".join(p.content for p in doc.passages)
    assert text.startswith("Revelations of St. Bridget\n\nChapter I\n\nPrayer of Praise")
    assert text.endswith("give mercy, grace, remission, and eternal life. Amen.")
    # Who speaks stands on its own line, and a revelation ends with the place it is taken from.
    speakers = ("The Blessed Virgin speaks.", "Christ speaks.", "St. Bridget speaks.")
    assert sum(para in speakers for para in text.split("\n\n")) == 10
    assert "in its preordained time. — Lib. vi., c. 55." in text
    assert text.count("\n\nOur Father. Hail Mary.") == 15   # one after each prayer on the Passion
    assert {p.chapter_key.split("/", 1)[1] for p in doc.passages if p.note} == {"25"}
    assert all(p.note == M.BRIDGET_PRAYERS_NOTE for p in doc.passages if p.note)
    # The reader is told what these extracts are, and that the prayers are probably not hers.
    assert doc.notes == M.BRIDGET_NOTE and doc.translation.startswith("Anonymous translation")
    assert "Digitized" not in text and "Neligan" not in text
    assert not re.search(r"[*†‡|^\"']", text)


def test_scupoli_and_bonilla():
    """One scan holds two authors' works, each its own document with its own outline."""
    combat, peace = map(M.build_document, (M.SCUPOLI_COMBAT, M.BONILLA_PEACE))
    for doc, chapters in ((combat, 66), (peace, 15)):
        keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
        assert keys == [str(n) for n in range(1, chapters + 1)]
        text = "\n\n".join(p.content for p in doc.passages)
        assert "THOUGHTS ON DEATH" not in text.upper() and "PENITENCE OF THE HEART" not in text.upper()
        assert not re.search(r"[*†‡|^\"']", text)
    assert combat.passages[0].content.startswith("Chapter I\n\nIn what Christian perfection consists")
    assert combat.passages[-1].content.endswith("till they be utterly destroyed. 3 Kings xv.")
    assert peace.passages[0].content.startswith("Chapter I\n\nOf the nature of Man’s Heart")
    assert peace.passages[-1].content.endswith("in anxiety must necessarily be.")
    assert (peace.author, peace.notes) == ("Juan de Bonilla", M.BONILLA_NOTE)
    # The check page shows each work's own passages, the second's as well as the first's.
    data = M.read_text(M.SCUPOLI_COMBAT.work)
    for passage in ("0001", data["passages"][150]["id"]):
        assert any(role == "text" for _, role in M.reader_view(data, passage)), passage


def test_fisher_penitential_psalms():
    doc = M.build_document(M.FISHER_PSALMS)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys == ["prologue", "psalm-1", "psalm-2", "psalm-3/part-1", "psalm-3/part-2",
                    "psalm-4/part-1", "psalm-4/part-2", "psalm-5/part-1", "psalm-5/part-2",
                    "psalm-6", "psalm-7"]
    text = "\n\n".join(p.content for p in doc.passages)
    # A heading the scan lost, and the sentence printed across two scan passages.
    assert "The Fifth Penitential Psalm\n\nDomine exaudi\n\nPsalm CI, Part I" in text
    assert "ex corde ingemuerit, omnium iniquitatum ejus non recordabor" in text
    assert text.endswith("grant unto us all. Amen.")   # the printer's colophon is left out
    assert "Wynkyn" not in text and "VOL." not in text
    # Marks and spaces on the wrong side of each other.
    assert not re.search(r":[’”]| \)|\w—\s|\w,\w", text)
    assert not re.search(r"[*†‡|^\"'\d]", text)


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.NEWMAN_NORFOLK.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_newman_letter_to_the_duke_of_norfolk():
    doc = M.build_document(M.NEWMAN_NORFOLK)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels == [
        "To His Grace the Duke of Norfolk", "§ 1. Introductory Remarks", "§ 2. The Ancient Church",
        "§ 3. The Papal Church", "§ 4. Divided Allegiance", "§ 5. Conscience",
        "§ 6. The Encyclical of 1864", "§ 7. The Syllabus", "§ 8. The Vatican Council",
        "§ 9. The Vatican Definition", "§ 10. Conclusion", "Postscript"]
    # Every page from the Letter's first to its last, in order.
    assert list(dict.fromkeys(n for p in doc.passages for n in p.metadata["pages"])) == [
        str(n) for n in range(175, 379)]
    text = "\n\n".join(p.content for p in doc.passages)
    # The Letter to Pusey, which opens the volume, is not part of it.
    assert "Eirenicon" not in text
    assert text.count("I shall drink, — to the Pope, if you please, — still, to Conscience first") == 1
    # Newman's page-foot notes leave the text (rule G); the Postscript answers them in his text.
    assert "Aliqui opinantur" not in text and "Hominibus illuc immigrantibus" not in text
    # The Postscript numbers its replies by the Letter's sections; the print gives § 2 no line.
    heads = [p.content[h["at"]:h["end"]] for p in doc.passages if p.chapter_label == "Postscript"
             for h in p.metadata.get("headings", [])]
    assert heads == ["Postscript", *(f"§ {n}." for n in (1, 3, 4, 5, 6, 7, 8, 9))]
    # The two lines from the Antigone, and the accents the OCR loses.
    assert "Οὔποτε τὰν Διὸς ἁρμονίαν\nθνατῶν παρεξίασι βουλαί" in text
    assert "ex cathedrâ" in text and "hic et nunc" in text


def test_newman_discourses_to_mixed_congregations():
    doc = M.build_document(M.NEWMAN_MIXED)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "To the Right Rev. Nicholas Wiseman" and len(labels) == 19
    assert labels[1] == "Discourse I. The Salvation of the Hearer the Motive of the Preacher"
    assert labels[18] == "Discourse XVIII. On the Fitness of the Glories of Mary"
    # Newman's letter to Wiseman, then every page of the discourses, in order.
    assert list(dict.fromkeys(n for p in doc.passages for n in p.metadata["pages"])) == [
        "v", "vi", *(str(n) for n in range(1, 377))]
    text = "\n\n".join(p.content for p in doc.passages)
    # The foot notes and the printer's lines leave the text; the hymn keeps its lines.
    assert "Passion-tide" not in text and "Dicendum videtur" not in text and "ABERDEEN" not in text
    assert ("Maria, mater gratiae,\nDulcis parens clementiae,\nTu nos ab hoste protege\n"
            "Et mortis horâ suscipe.") in text
    # A discourse whose last stop and closing marks the plate has lost.
    assert "I will call on the Name of the Lord.”" in text


def test_newman_meditations_and_devotions():
    doc = M.build_document(M.NEWMAN_MEDITATIONS)
    keys = list(dict.fromkeys(p.chapter_key.rsplit("/", 1)[-1] for p in doc.passages))
    # May's 31 days and the second paper for the 7th, the novena's nine, the twelve for Good
    # Friday, six litanies, and the 23 chapters on doctrine in their 51 parts.
    assert [k for k in keys if k.startswith("may-")] == [
        *(f"may-{d}" for d in range(1, 8)), "may-7-duplicate", *(f"may-{d}" for d in range(8, 32))]
    assert sum(k.startswith("novena-") for k in keys) == 9
    assert sum(k.startswith("good-friday-") for k in keys) == 12
    assert sum(k.startswith("litany-of-") for k in keys) == 7
    assert sum(k.startswith("doctrine-") for k in keys) == 51
    assert len(keys) == 129
    # Published after his death by another, which the reader is told.
    assert doc.notes == M.MEDITATIONS_NOTE and "after Newman's death" in doc.notes
    assert card_notes.fact_notes(doc.notes)[0].show == "overview"
    pages = [int(n) for n in dict.fromkeys(n for p in doc.passages for n in p.metadata["pages"])]
    assert pages == sorted(pages) and pages[0] == 3 and pages[-1] == 439
    text = "\n\n".join(p.content for p in doc.passages)
    # Verse and litanies keep their lines; a response bracketed beside a group is given once.
    assert ("His throne, thy bosom blest,\nO Mother undefiled,\nThat Throne, if aught beneath the "
            "skies,\nBeseems the sinless Child.") in text
    assert "Holy Mary,\nPray for us.\nHoly Mother of God,\nHoly Virgin of Virgins,\n" in text
    assert "Guard me, should the foe assail me;\nCall me when my life shall fail me;" in text
    # Neville's dedication, notice, foot notes and closing line, the Latin litany and the
    # second printing of the English one are left out.
    for gone in ("Kyrie", "W. N.", "ORATORY SCHOOL", "Year-Book", "Wilberforce", "indulgenced",
                 "was born Feb. 21"):
        assert gone not in text
    assert text.count("Counsellor of Popes") == 1
    # A slip in both printings, set right: "delight Thyself in in heaven".
    assert "delight Thyself in heaven" in text


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.ANGELA_CONSOLATION.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_angela_of_foligno_book_of_divine_consolation():
    doc = M.build_document(M.ANGELA_CONSOLATION)
    text = "\n\n".join(p.content for p in doc.passages)
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in doc.passages))
    assert keys[:2] == ["1/conversion", "1/1"]
    assert keys[2:41] == [f"2/{n}" for n in range(1, 40)]
    assert keys[41:] == [
        *(f"3/vision-{n}" for n in range(1, 11)), *(f"3/passion-{n}" for n in range(1, 8)),
        *(f"3/altar-{n}" for n in range(1, 8)), "3/virgin-1", "3/virgin-2",
        *(f"3/children-{n}" for n in range(1, 5)), "3/tribulations-1", "3/tribulations-2",
        "3/salvation", "last-writing", "testament", "passing-away"]
    # The scan lost most hyphens at the line's end, and read one line twice.
    assert "the love and the enlightened knowledge of God shall be ever with thee" in text
    assert "esteemed spiritual and be beloved of the spiritually minded" in text
    assert "that by nothing whatsoever that could be done or said could it henceforth" in text
    # Two words in the print, which a broken line's rule must not join.
    assert "all sin grieved more over this than over any other sin" in text
    assert "Wherefore I bethought me" in text and "as an evil-doer betwixt" in text
    assert not re.search(r"\b(?:where fore|there fore|under stand|be cause|him self)\b", text)
    # The printer's closing lines, the translator's notes and their calls are left out.
    assert not re.search(r"Here end|noted personage|[*†‡|^§¶\"«»<>\[\]]|“ | ”|\s—|— |[a-z;]\s?\d", text)
