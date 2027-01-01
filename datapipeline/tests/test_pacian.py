"""S. Pacian of Barcelona (Library of the Fathers 17), 5.6a."""
import re

import pytest

from ingest import pacian
from ocr.fixes import TEXTS_DIR, read_text


def _data(cut=()):
    """A text of the works' five pieces, each its greeting and first and last paragraphs."""
    paras = []
    for work in pacian.WORKS:
        for key, _, last in work.pieces:
            if key == "letter-1":
                paras.append(("If Apostles only could absolve. 325", "quote"))
            if key.startswith("letter"):
                paras.append(("Pacian to Sympronian his brother, greeting.", ""))
            paras += [("1. The first.", ""), (f"{last}. The last.", "")]
    paras = [p for i, p in enumerate(paras) if i not in cut]
    return {"metadata": {"scan_id": pacian.SCAN}, "passages": [
        {"id": f"{i:04}", "text": text, "settings": [setting], "pages": [str(i), str(i + 1)],
         "paragraph_pages": [str(i)]} for i, (text, setting) in enumerate(paras, 1)]}


def test_a_piece_opens_where_the_numbers_start_again():
    docs = pacian.build_documents(_data())
    assert [d.title for d in docs] == [
        "Letters to Sympronian", "Exhortation to Penance", "Discourse on Baptism"]
    letters = docs[0].passages
    assert [p.reference for p in letters][0] == "Letters to Sympronian, Letter I, Of the Catholic Name"
    assert letters[0].content == ("Pacian to Sympronian his brother, greeting.\n\n1. The first."
                                  "\n\n15. The last.")
    assert docs[2].passages[0].reference == (
        "Discourse on Baptism, To the Faithful and the Catechumens")


def test_pages_run_to_where_the_next_piece_opens():
    docs = pacian.build_documents(_data())
    # The last paragraph of Letter I ends on page 5, where Letter II opens.
    assert docs[0].passages[0].metadata["pages"] == ["2", "3", "4", "5"]


def test_a_new_work_opens_a_fresh_page():
    docs = pacian.build_documents(_data())
    # The Exhortation opens on page 11, so Letter III ends on page 10.
    assert [d.passages[-1].metadata["pages"][-1] for d in docs[:2]] == ["10", "12"]


def test_a_text_cut_short_stops_the_build():
    with pytest.raises(ValueError, match="cut short"):
        pacian.build_documents(_data(cut=(3,)))


@pytest.mark.parametrize("raw,runs,want", [
    # Scripture in italics is quoted, across the space a note's call left.
    ("he saith, Turn ye , all of you .", ["Turn ye", ", all of you"],
     'he saith, "Turn ye, all of you".'),
    # Inside a speech the print quotes, with single marks.
    ('"The Lord said, Turn ye all, to us."', ["Turn ye all,"],
     "\"The Lord said, 'Turn ye all', to us.\""),
    # And where the Scripture ends the speech.
    ('"The Lord said, Turn ye all."', ["Turn ye all."], "\"The Lord said, 'Turn ye all.'\""),
    ('"The Lord said, Turn ye all ."', ["Turn ye all"], "\"The Lord said, 'Turn ye all'.\""),
    # A quotation its speaker's name interrupts, with one word on one side.
    ("We, says the Apostle, have no such custom.", ["We,", "have no such custom."],
     '"We", says the Apostle, "have no such custom."'),
    ("Hast thou no tares in thy corn?", ["tares", "corn?"], "Hast thou no tares in thy corn?"),
    # A run a word longer or shorter than the print's.
    ("clouds carried about of winds we understand", ["clouds carried about of winds we"],
     '"clouds carried about of winds" we understand'),
    ("us, forgiving us all sins, as saith Paul", ["us, forgiving us all sins, as"],
     'us, "forgiving us all sins", as saith Paul'),
    ("and again, I will praise Thee.", ["will praise Thee."], 'and again, "I will praise Thee."'),
    ('(as, Turn ye all?)', ["Turn ye all?)"], '(as, "Turn ye all?")'),
    ("the name of Apostaticum, Capitolinum, or", ["Apostaticum, Capitolinum,"],
     "the name of Apostaticum, Capitolinum, or"),
    ("If thou believest . . . thou mayest.", [], "If thou believest . . . thou mayest."),
    ("over their lips,----these things", [], "over their lips,—these things"),
])
def test_scripture(raw, runs, want):
    spans = [(raw.index(r), raw.index(r) + len(r)) for r in runs]
    assert pacian.scripture(raw, spans) == want


built = pytest.mark.skipif(not (TEXTS_DIR / f"{pacian.WORK}.json").exists(),
                           reason="frozen OCR text not present")


@pytest.fixture(scope="module")
def docs():
    return pacian.build_documents()


@built
def test_the_works_build(docs):
    assert {d.author for d in docs} == {"Pacian of Barcelona"}
    assert [list(dict.fromkeys(p.chapter_label for p in d.passages)) for d in docs] == [
        ["Letter I, Of the Catholic Name", "Letter II, Concerning Novatian's Letter",
         "Letter III, Against the Treatise of the Novatians"],
        ["Paraenesis"],
        ["To the Faithful and the Catechumens"]]
    text = docs[0].passages[1].content + docs[0].passages[2].content
    assert [d.passages[-1].metadata["pages"][-1] for d in docs] == ["363", "377", "384"]
    assert "Christian is my name, but Catholic my surname." in text


@built
def test_the_text_is_clear_of_the_transcriptions_slips(docs):
    for p in (p for d in docs for p in d.passages):
        text = p.content.replace(" . . .", "")
        assert not re.search(r"^[a-z]", text, re.M), p.anchor
        assert not re.search(r"[*#|“”]|\s[,.;:?!)]|--|  |thou shall\b", text), p.anchor
        assert not re.search(r"[a-z][,.;:?!][A-Za-z]|,[.,]", text), p.anchor
        for para in p.content.split("\n\n"):
            assert para.count('"') % 2 == 0, (p.anchor, para[:60])


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "lf-pacian); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(pacian.WORK)["gate"] == "pass"
