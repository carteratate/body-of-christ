"""S. Ephrem's Prose Refutations and On Virginity (Mitchell, 1912 and 1921), 5.6a."""
import re

import pytest

from ingest import ephrem_refutations as er
from ocr.fixes import TEXTS_DIR, read_text


def _data(skip=None, **bodies):
    """The two volumes' texts, a head and a paragraph to each section; `bodies` by section key."""
    out = []
    for volume in (1, 2):
        paras = [] if volume == 2 else ["A VOLUME OF"]
        for s in sorted((s for w in er.WORKS for s in w.sections if s.volume == volume),
                        key=lambda s: ("on-virginity" if s.key == "discourse" else "") + s.key):
            if s.key == skip:
                continue
            body = bodies.get(s.key.replace("-", "_"), "LOOK at this.")
            roman = {96: "XCVI", 55: "LV"}.get(s.stanzas)
            paras += [s.head, *body.split("\n\n"), *([f"{roman}. The last."] if roman else []),
                      "END OF DISCOURSE."]
        paras.append(er._NOT_PRESERVED + " in the Palimpsest.")
        out.append({"metadata": {"scan_id": er.SCANS[volume - 1]}, "passages": [
            {"id": f"{i:04}", "text": t, "settings": [""], "pages": [str(i), str(i + 1)],
             "paragraph_pages": [str(i)]} for i, t in enumerate(paras, 1)]})
    return out


def test_two_documents_a_section_to_each_discourse():
    refutations, virginity = er.build_documents(_data())
    assert [p.chapter_label for p in refutations.passages] == [
        s.label for s in er.WORKS[0].sections]
    assert refutations.passages[0].reference == (
        "Prose Refutations of Mani, Marcion, and Bardaisan, First Discourse to Hypatius, "
        "Against the False Teachers")
    assert refutations.passages[0].content == "Look at this."
    assert virginity.passages[0].reference == "Discourse on Virginity, Stanzas I–LV"


def test_a_missing_section_or_stanza_stops_the_build():
    with pytest.raises(ValueError, match="sections missing: ..marcion-2"):
        er.build_documents(_data(skip="marcion-2"))
    texts = _data()
    last = next(p for p in texts[1]["passages"] if p["text"].startswith("XCVI."))
    last["text"] = "XCV. The last."
    with pytest.raises(ValueError, match="ends at stanza XCV, not 96"):
        er.build_documents(texts)


def test_a_row_of_asterisks_becomes_the_dots_of_a_loss():
    body = "A first.\n\n* * * * * * *\n\nA second . . .\n\n* * * * * * *\n\nA third."
    content = er.build_documents(_data(mani=body))[0].passages[-1].content
    assert content == "A first. . . .\n\nA second . . .\n\nA third."


@pytest.mark.parametrize("raw,want", [
    ("the colour (?) \" . . . \" and time and place . . .", "the colour (?)\" . . . \"and time and place . . ."),
    ("one . . . ' unless' they were ; and", "one . . . 'unless' they were; and"),
    ("the ' mixture ' arranged ?", "the 'mixture' arranged?"),
    ("until I pay Thee their price ' ? And", "until I pay Thee their price'? And"),
    ("not when . . . --the eloquent ... to run,--but", "not when . . . —the eloquent . . . to run,—but"),
    ("XXVII. * * * * * * *", "XXVII . . . ."),
])
def test_clean(raw, want):
    assert er.clean(raw.replace("the colour (?) \"", "\"the colour (?) \"")) == (
        want if "colour" not in raw else '"' + want)


@pytest.mark.parametrize("raw,want", [
    ("LOOK at this", "Look at this"), ("I DESIRE to utter", "I desire to utter"),
    ("I. PUT off, O Body", "I. Put off, O Body"), ("I. BARDAISAN, lo", "I. Bardaisan, lo"),
    ("To the true Scriptures", "To the true Scriptures")])
def test_opening(raw, want):
    assert er._opening(raw) == want


built = pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w in er.OCR_WORKS),
                           reason="frozen OCR texts not present")


@pytest.fixture(scope="module")
def docs():
    return er.build_documents()


@built
def test_the_works_build(docs):
    assert [(d.title, d.author) for d in docs] == [
        ("Prose Refutations of Mani, Marcion, and Bardaisan", "Ephrem the Syrian"),
        ("Discourse on Virginity", "Ephrem the Syrian")]
    assert len({p.anchor for d in docs for p in d.passages}) == sum(len(d.passages) for d in docs)
    # The print's stanza numbers run on: a lost stanza keeps its number, or shares its neighbour's.
    for section, last in (("bardaisan", 96), ("discourse", 55)):
        text = "\n".join(p.content for d in docs for p in d.passages
                         if p.chapter_key.endswith(section))
        numbers = [er.from_roman(n) for n in re.findall(r"^([IVXLC]+)(?: and [IVXLC]+)?(?:\.| \. \.) ", text, re.M)]
        assert numbers == sorted(set(numbers)) and numbers[0] == 1 and numbers[-1] == last


@built
def test_the_text_is_clear_of_the_transcriptions_slips(docs):
    for p in (p for d in docs for p in d.passages):
        text = p.content.replace(" . . .", "").replace(". . .", "")
        assert not re.search(r"[*#|{}&~“”]| [,;:?!]|--|\b0\b", text), p.anchor
        assert not re.search(r"[a-z][,.;:?!][A-Za-z]|,[.,]|\s['\"]\s", text.replace("i.e.", "")), p.anchor
        assert not re.search(r"\[(?:Ov|P|Cf|L|l)\b\.?|\bp\. \d|END OF|\bl\. \d", text), p.anchor
        assert "  " not in p.content, p.anchor
        assert p.content.count("[") == p.content.count("]"), p.anchor


@built
def test_the_greek_is_greek(docs):
    text = "\n".join(p.content for p in docs[0].passages)
    for word in ("σώματα", "ἀσώματα", "τὸ τριχῆ διάστατον", "Ἡλιοδρόμος", "ἐπιφάνεια", "διαθήκη"):
        assert word in text


@built
@pytest.mark.xfail(strict=True, reason="the samples wait for Carter's check (ocr serve); drop "
                   "this mark when the texts are refrozen at pass")
def test_the_texts_passed_their_gate():
    assert all(read_text(w)["gate"] == "pass" for w in er.OCR_WORKS)
