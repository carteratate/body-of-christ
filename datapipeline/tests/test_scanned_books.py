"""Scanned books built from an outline (5.6c): the shared adapter, `ingest/scanned_books.py`.
The tests of a real book read its frozen text and skip without it."""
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


@pytest.mark.parametrize("book", M.BOOKS, ids=lambda b: b.slug)
def test_a_book_builds_from_its_checked_text(book):
    if not (TEXTS_DIR / f"{book.work}.json").exists():
        pytest.skip("frozen OCR text not present")
    doc = M.build_document(book)
    assert (doc.title, doc.author) == (book.title, book.author)
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    for p in doc.passages:
        assert not problems(p.content, p.metadata.get("headings", [])), p.anchor
        assert all(p.metadata["pages"]), p.anchor
        assert not any(mark in p.content for mark in "^|*†‡«»"), p.anchor
    # A quotation that runs over several paragraphs opens each of them and closes once
    # (Newman's own letters in the Letter to the Duke of Norfolk): the last mark counts.
    paras = [(p.anchor, q) for p in doc.passages for q in p.content.split("\n\n")]
    for (anchor, q), (_, after) in zip(paras, [*paras[1:], ("", "")]):
        runs_on = q.startswith("“") and after.startswith("“")
        assert q.count("“") - q.count("”") in ((0, 1) if runs_on else (0,)), (anchor, q[:60])
    for p in doc.passages:
        # A mark turned the wrong way stands against a space or a word on its wrong side.
        assert not re.search(r"“[\s’]|[\w,;:.]“|[(]”|\s”(?!$)", p.content), p.anchor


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
    assert "ex cathedra " not in text and "ex cathedrâ" in text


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
