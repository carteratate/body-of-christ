"""St. Alphonsus Liguori's *Preparation for Death* from its scanned edition (5.6c): the
adapter, `ingest/liguori_scans.py`. The last test reads the frozen text and skips without
it."""
import pytest

from headings import EPIGRAPH, problems
from ingest import liguori_scans as L
from ocr.fixes import TEXTS_DIR


def _data(*paragraphs, continues=()):
    return {"work": L.WORK, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _book():
    return _data(
        ["OBJECT OF THE WORK.", "NECESSARY TO BE READ.", "Some persons asked me to write."],
        ["ST ALPHONSUS M. LIGUORI'S PREPARATION FOR DEATH.", "FIRST CONSIDERATION.",
         "PICTURE OF A MAN WHO IS BUT A SHORT TIME GONE TO ETERNITY.",
         '"Dust thou art, and into dust thou shalt return." — Gen. iii. 19.',
         "FIRST POINT.", 'Consider that " worms shall be thy covering," and con-'],
        ["tinue.", "Affections and Prayers.", "My God, I love thee.", "SECOND POINT.", "Text."],
        continues={3})


def test_the_object_and_the_considerations():
    trace = []
    obj, first = L.sections(_book(), trace, considerations=1)
    assert (obj.key, obj.label) == ("object-of-the-work", "Object of the Work")
    assert obj.heads == {"Object of the Work": 1, "Necessary to Be Read": 2}
    assert (first.key, first.label) == (
        "consideration-1",
        "First Consideration: Picture of a Man Who Is But a Short Time Gone to Eternity")
    assert first.heads["First Consideration"] == 1
    assert first.heads['"Dust thou art, and into dust thou shalt return." — Gen. iii. 19.'] \
        == EPIGRAPH
    assert first.heads["First Point"] == first.heads["Affections and Prayers"] == 3
    # The book's title over the First Consideration is left out; quotation marks close up
    # and a word broken across passages is joined.
    assert any(role == "dropped" for _, _, role in trace)
    assert 'Consider that "worms shall be thy covering," and continue.' in first.paragraphs


@pytest.mark.parametrize("ocr, clean", [
    # A single mark beside a double one (a quotation inside a quotation) closes or opens.
    ("""he says, " 'Eye hath not seen.' " And""", """he says, "'Eye hath not seen.'" And"""),
    ("""he says, " 'Whither shall I fly? ' " And""", """he says, "'Whither shall I fly?'" And"""),
])
def test_quotation_marks_inside_quotations(ocr, clean):
    assert L._close_up(ocr) == clean


def test_the_pieces_after_the_considerations():
    data = _data(["FIRST CONSIDERATION.", "TITLE.", "FIRST POINT.", "Text.",
                  "END OF THE PREPARATION FOR DEATH.", "PROTESTATION OF DEATH.",
                  "My God, prostrate in thy presence.",
                  "Prayer to be said every Day for a good Death.", "O Lord Jesus Christ.",
                  "MOTIVES AND AFFECTIONS TO BE SUGGESTED TO THE DYING.",
                  "Taken from St. Liguori's Instructions for assisting the Dying.",
                  "I. — Affections of Confidence.", "Behold, my Jesus."])
    trace = []
    _, protestation, motives = L.sections(data, trace, considerations=1)
    assert protestation.heads == {"Protestation of Death": 1,
                                  "Prayer to be said every Day for a good Death": 2}
    assert motives.label == "Motives and Affections to Be Suggested to the Dying"
    assert motives.heads["I. Affections of Confidence"] == 2
    assert "END OF THE PREPARATION FOR DEATH." in [t for _, t, r in trace if r == "dropped"]


def test_a_consideration_out_of_order_is_refused():
    with pytest.raises(ValueError, match="after consideration 0"):
        L.sections(_data(["SECOND CONSIDERATION.", "TITLE.", "Text."]), considerations=1)


@pytest.mark.skipif(not (TEXTS_DIR / f"{L.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_preparation_for_death_builds_from_its_checked_text():
    doc = L.build_document()
    assert doc.author == "Alphonsus Liguori" and doc.title == "Preparation for Death"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels[0] == "Object of the Work" and len(labels) == 1 + 36 + 7
    assert labels[36].startswith("Thirty-sixth Consideration")
    assert labels[-1] == "Motives and Affections to Be Suggested to the Dying"
    text = "\n\n".join(p.content for p in doc.passages)
    assert "LIGUORI'S" not in text and "END OF THE PREPARATION" not in text
    assert all(page for p in doc.passages for page in p.metadata["pages"])
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡")), p.anchor
    assert "parol. i. § 6." in text
