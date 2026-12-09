"""St. Louis-Marie Grignion de Montfort's *True Devotion to the Blessed Virgin* from its
scanned edition (5.6c): the adapter, `ingest/montfort_scans.py`. The last test reads the frozen
text and skips without it."""
import pytest

from headings import problems
from ingest import montfort_scans as M
from ocr.fixes import TEXTS_DIR


def _data(*paragraphs, continues=()):
    return {"work": M.WORK, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _book():
    return _data(
        ["INTRODUCTION.", "It is by the most holy Virgin Mary.*",
         "TRUE DEVOTION TO THE BLESSED VIRGIN.", "PART I.", "ON DEVOTION TO OUR LADY.",
         "I. EXCELLENCE AND NECESSITY OF DEVOTION.", "I avow, with all the Church, that the "
         "“ Hail Mary ” is"],
        ["said every day.", "1. On False Devotions to our Lady.", "I. She loves them.",
         "PART II.", "ON THE PERFECT CONSECRATION.", "There are several ways.",
         "I. IN WHAT CONSISTS THE CONSECRATION.", "All our perfection.",
         "MANNER OF PRACTISING THIS DEVOTION, WHEN WE GO TO HOLY COMMUNION.", "Before.",
         "THE END."],
        continues={2})


def test_the_introduction_parts_and_chapters():
    trace = []
    intro, first, preliminary, second = M.sections(_book(), trace, chapters=(1, 1))
    assert [s.key for s in (intro, first, preliminary, second)] == [
        "introduction", "part-1/chapter-1", "part-2/preliminary", "part-2/chapter-1"]
    assert first.label == "Part I, Chapter I: Excellence and Necessity of Devotion"
    assert first.heads == {"Part I": 1, "On Devotion to Our Lady": 1,
                           "I. Excellence and Necessity of Devotion": 2,
                           "1. On False Devotions to our Lady": 3}
    # A numbered paragraph in a chapter is text, not a chapter.
    assert "I. She loves them." in first.paragraphs
    assert preliminary.label == "Part II: Preliminary Observations"
    assert second.heads["Manner of Practising This Devotion, When We Go to Holy Communion"] == 3
    # The book's title and "THE END." are left out; a note mark comes off; quotation marks
    # close up and a paragraph across passages is joined.
    assert [t for _, t, r in trace if r == "dropped"] == [
        "TRUE DEVOTION TO THE BLESSED VIRGIN.", "THE END."]
    assert "It is by the most holy Virgin Mary." in intro.paragraphs
    assert ("I avow, with all the Church, that the “Hail Mary” is said every day."
            in first.paragraphs)


def test_a_chapter_out_of_order_is_refused():
    data = _data(["INTRODUCTION.", "Text.", "PART I.", "TITLE.", "II. TITLE.", "Text."])
    with pytest.raises(ValueError, match="after Part 1, chapter 0"):
        M.sections(data, chapters=(1,))


@pytest.mark.skipif(not (TEXTS_DIR / f"{M.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_true_devotion_builds_from_its_checked_text():
    doc = M.build_document()
    assert doc.author == "Louis-Marie Grignion de Montfort"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Introduction" and len(labels) == 1 + 2 + 1 + 4
    assert labels[3] == "Part II: Preliminary Observations"
    text = "\n\n".join(p.content for p in doc.passages)
    assert "TRUE DEVOTION TO" not in text and "THE END" not in text and "Google" not in text
    assert all(page for p in doc.passages for page in p.metadata["pages"])
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡")), p.anchor
