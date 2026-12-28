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


built = pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w in er.OCR_WORKS),
                           reason="frozen OCR texts not present")


@pytest.fixture(scope="module")
def docs():
    return er.build_documents()


@built
def test_no_stanza_is_lost(docs):
    assert len({p.anchor for d in docs for p in d.passages}) == sum(len(d.passages) for d in docs)
    # The print's stanza numbers run on: a lost stanza keeps its number, or shares its neighbour's.
    for section, last in (("bardaisan", 96), ("discourse", 55)):
        text = "\n".join(p.content for d in docs for p in d.passages
                         if p.chapter_key.endswith(section))
        numbers = [er.from_roman(n) for n in re.findall(r"^([IVXLC]+)(?: and [IVXLC]+)?(?:\.| \. \.) ", text, re.M)]
        assert numbers == sorted(set(numbers)) and numbers[0] == 1 and numbers[-1] == last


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
