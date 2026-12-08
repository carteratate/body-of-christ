"""Louis of Granada's *The Sinner's Guide* from its scanned edition (5.6c): the adapter,
`ingest/granada_scans.py`. The last test reads the frozen text and skips without it."""
import pytest

from headings import problems
from ingest import granada_scans as G
from ocr.fixes import TEXTS_DIR


def _data(*paragraphs, continues=()):
    return {"work": G.WORK, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _book():
    return _data(
        ["THE SINNER’S GUIDE.", "CHAPTER I.",
         "THE FIRST MOTIVE WHICH OBLIGES US TO PRACTISE VIRTUE: HIS BEING.",
         "Two things, Christian reader,* particularly excite the will. “ Who is like to God ? ” "
         "‘ It is false ’; and the death-"],
        ["bed of the just, and a con-"],
        ["tinuance.", "CHAPTER II.", "REMEDIES AGAINST PRIDE.", "SECTION I.",
         "General Remedies.", "We have already called — pride the root.", "SECTION II.",
         "Against the unjust Detention of Another’s Goods.", "Text."],
        continues={2, 3})


def test_the_chapters_and_their_sections():
    trace = []
    first, second = G.sections(_book(), trace, chapters=2)
    assert (first.key, first.label) == (
        "chapter-1", "Chapter I: The First Motive Which Obliges Us to Practise Virtue: His Being")
    assert first.heads == {"Chapter I": 1,
                           "The First Motive Which Obliges Us to Practise Virtue: His Being": 2}
    # The book's title over Chapter I is left out.
    assert trace[0][2] == "dropped"
    # The call mark comes off, curly quotation marks close up, a word the book hyphenates
    # keeps its hyphen across passages and a line-end break is joined.
    assert first.paragraphs[-1] == ("Two things, Christian reader, particularly excite the will. "
                                    "“Who is like to God ?” ‘It is false’; and the death-bed of "
                                    "the just, and a continuance.")
    # A section's two printed lines make one level-3 heading inside its chapter.
    assert [h for h, v in second.heads.items() if v == 3] == [
        "Section I: General Remedies",
        "Section II: Against the unjust Detention of Another’s Goods"]
    assert "We have already called—pride the root." in second.paragraphs


def test_a_chapter_out_of_order_is_refused():
    data = _data(["CHAPTER II.", "TITLE.", "Text."])
    with pytest.raises(ValueError, match="after chapter 0"):
        G.sections(data, chapters=1)


def test_a_section_out_of_order_is_refused():
    data = _data(["CHAPTER I.", "TITLE.", "SECTION II.", "Title.", "Text."])
    with pytest.raises(ValueError, match="section 0"):
        G.sections(data, chapters=1)


@pytest.mark.skipif(not (TEXTS_DIR / f"{G.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_the_sinners_guide_builds_from_its_checked_text():
    doc = G.build_document()
    assert doc.author == "Louis of Granada" and doc.title == "The Sinner's Guide"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert len(labels) == 48
    assert labels[0].startswith("Chapter I: The First Motive Which Obliges Us")
    assert labels[-1] == "Chapter XLVIII: The Courage Necessary in the Practice of Virtue"
    text = "\n\n".join(p.content for p in doc.passages)
    assert "SINNER’S GUIDE" not in text and "Gregory" not in text[:2000]
    for word in ("breast-plates", "death-bed", "vain-glory"):
        assert word in text
    sections = sum(1 for p in doc.passages for h in p.metadata.get("headings", [])
                   if h.get("level") == 3)
    assert sections == 37   # Chapters XXX–XXXII two each, XXXVII four, XL eleven, XLII ten, XLV four, XLVIII two
    assert all(page for p in doc.passages for page in p.metadata["pages"])
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡", "§")), p.anchor
