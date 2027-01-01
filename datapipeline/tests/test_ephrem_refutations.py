"""S. Ephrem's Prose Refutations and On Virginity (Mitchell, 1912 and 1921), 5.6a."""
import copy

import pytest

from ingest import ephrem_refutations as er
from normalize.roman import to_roman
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
            paras += [s.head, *body.split("\n\n"),
                      *(f"{to_roman(n)}. A stanza." for n in range(1, s.stanzas + 1)),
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


def test_a_missing_section_stops_the_build():
    with pytest.raises(ValueError, match="sections missing: ..marcion-2"):
        er.sections(_data(skip="marcion-2"))


def test_a_row_of_asterisks_becomes_the_dots_of_a_loss():
    body = "A first.\n\n* * * * * * *\n\nA second . . .\n\n* * * * * * *\n\nA third."
    content = er.build_documents(_data(mani=body))[0].passages[-1].content
    assert content == "A first. . . .\n\nA second . . .\n\nA third."


built = pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w in er.OCR_WORKS),
                           reason="frozen OCR texts not present")


@built
def test_lost_text_stops_the_build(monkeypatch):
    texts = {w: read_text(w) for w in er.OCR_WORKS}
    er.build_documents()
    for work, lost, message in (("mitchell-ephraim-2", "\n\nXL.", "stanzas lost"),
                                ("mitchell-ephraim-1", "\n\nFor loose dust", "paragraphs lost")):
        cut = copy.deepcopy(texts)
        p = next(p for p in cut[work]["passages"] if lost in p["text"])
        p["text"] = p["text"].replace(lost, " ", 1)
        monkeypatch.setattr(er, "read_text", cut.get)
        with pytest.raises(ValueError, match=message):
            er.build_documents()


@built
def test_the_editors_own_corrections_are_in():
    # Volume II, pp. 235-237, corrects volume I: "denied" was a misreading of "devised".
    text = "\n".join(p.content for p in er.build_documents()[0].passages)
    assert "who devised many things which are foreign to the teaching of the Prophets" in text
    assert "those who transgress the Commandment when they know the Commandment" in text


@built
@pytest.mark.xfail(strict=True, reason="the samples wait for Carter's check (ocr serve); drop "
                   "this mark when the texts are refrozen at pass")
def test_the_texts_passed_their_gate():
    assert all(read_text(w)["gate"] == "pass" for w in er.OCR_WORKS)
