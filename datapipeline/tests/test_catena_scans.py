"""Aquinas's Catena Aurea on St. Luke and St. John from their scanned Oxford volumes (5.6c):
the adapter, `ingest/catena_scans.py`. The last tests read the frozen texts and skip without
them."""
import pytest

from headings import problems
from ingest import catena_scans as C
from ocr.fixes import TEXTS_DIR


def _data(*paragraphs, continues=(), work=C.WORK):
    return {"work": work, "metadata": {"scan_id": "scan"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _book():
    return _data(
        ["PREFACE TO THE GOSPEL ACCORDING TO ST. LUKE.", "Among those mysteries.",
         "Augustine; St. Luke seems.", "Id. His style.", "Origen; Left out.",
         "COMMENTARY ON THE GOSPEL ACCORDING TO ST. LUKE.", "CHAP. I.",
         "1. Forasmuch as many.", "2. Even as they.", "Eusebius; Left out too.",
         "Ambrose; For as many.", "Bede. The many who are mentioned, he reckons"],
        ["not by their number.", "Greg. Naz. Gregory's words. Tit. Bost. Titus's words.",
         "3. It seemed good.", "BEDE: More.", "CHAP. II.", "Now upon the first day.",
         "2. And they found.", "Pseudo-Chrys. A homily."],
        continues={2})


def test_preface_chapters_groups_and_authors():
    trace = []
    preface, one, two = C.sections(_book(), trace, chapters=2)
    assert [s.label for s in (preface, one, two)] == ["Preface", "Chapter 1", "Chapter 2"]
    # Aquinas's own words open the Preface under its heading; "Id." is the author before;
    # Origen and Eusebius are left out.
    assert [(g.author, [t for _, t in g.paras]) for g in preface.groups] == [
        (None, ["Among those mysteries."]),
        ("Augustine", ["St. Luke seems.", "His style."])]
    # The verses open the first kept group; a paragraph across passages is joined; a second
    # name inside a paragraph starts a group of its own.
    ambrose, bede, naz, titus, bede2 = one.groups
    assert (ambrose.author, ambrose.verse) == ("Ambrose", "Ver. 1–2")
    assert [t for _, t in ambrose.lemma] == ["1. Forasmuch as many.", "2. Even as they."]
    assert [t for _, t in bede.paras] == ["The many who are mentioned, he reckons not by "
                                          "their number."]
    assert (naz.author, titus.author) == ("Gregory of Nazianzus", "Titus of Bostra")
    assert (bede2.author, bede2.verse) == ("Bede", "Ver. 3")
    # A chapter's first verse printed without its number; Luke's Pseudo-Chrys. is kept.
    assert two.groups[0].verse == "Ver. 1–2"
    assert two.groups[0].author == C.PSEUDO_CHRYSOSTOM
    dropped = [t for _, t, r in trace if r == "dropped"]
    assert dropped[0] == "[Origen] Left out." and "CHAP. I." in dropped


def test_an_unnamed_paragraph_after_verses_is_refused():
    data = _data(["PREFACE TO THE GOSPEL ACCORDING TO ST. LUKE.", "Words.", "CHAP. I.",
                  "1. Forasmuch.", "Bede. Words.", "2. Even.", "No name here."])
    with pytest.raises(ValueError, match="no author after the verses"):
        C.sections(data, chapters=1)


def test_john_sets_a_verse_printed_again_as_a_heading():
    data = _data(["COMMENTARY ON THE GOSPEL ACCORDING TO ST. JOHN.", "CHAP. I.",
                  "1. And they asked him, What then? Art thou Elias? And he saith, I am not.",
                  "2. Then said they unto him, Who art thou?",
                  "Aug. A quotation on the verses.",
                  # The Vulgate's words for verse 1 again, with no number and no name.
                  "And he said, I am not.", "Chrys. On that line.",
                  # A Father's paraphrase carries words of his own: his quotation continued.
                  "And he said he was not Elias, meaning in person, though in spirit.",
                  "32. —and no man receiveth his testimony.", "Alcuin. On the dash verse.",
                  "On Pilate giving sentence, the soldiers did it."],
                 work=C.JOHN.work)
    john = C.Work(**{**C.JOHN.__dict__, "margin_authors": {
        ("0001", "On Pilate giving sentence"): None}})
    trace = []
    (one,) = C.sections(data, trace, chapters=1, w=john)
    assert [(g.author, g.verse, [t for _, t in g.lemma]) for g in one.groups] == [
        ("Augustine", "Ver. 1–2", [
            "1. And they asked him, What then? Art thou Elias? And he saith, I am not.",
            "2. Then said they unto him, Who art thou?"]),
        ("Chrysostom", "Ver. 1–2", ["And he said, I am not."]),
        ("Alcuin of York", "Ver. 32", ["32. —and no man receiveth his testimony."]),
        (None, "Ver. 32", [])]
    assert [t for _, t in one.groups[1].paras][-1].startswith("And he said he was not Elias")


@pytest.mark.skipif(not (TEXTS_DIR / f"{C.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_luke_builds_from_its_checked_text():
    doc = C.build_document()
    assert doc.author == "Thomas Aquinas (compiler)"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels == ["Preface"] + [f"Chapter {n}" for n in range(1, 25)]
    authors = {p.passage_author for p in doc.passages}
    assert not authors & C.EXCLUDED
    assert C.PSEUDO_CHRYSOSTOM in authors and "Isidore of Pelusium" in authors
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert p.reference.startswith(f"{C.TITLE}, {p.chapter_label}")
    # The p. 514 paragraph the margin gives to Gregory.
    assert any(p.passage_author == "Gregory the Great"
               and p.content.startswith("Because then the proud refuse to come")
               for p in doc.passages)


@pytest.mark.skipif(not (TEXTS_DIR / f"{C.JOHN.work}.json").exists(),
                    reason="frozen OCR text not present")
def test_john_builds_from_its_checked_text():
    doc = C.build_document(w=C.JOHN)
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert labels == [f"Chapter {n}" for n in range(1, 22)]
    authors = {p.passage_author for p in doc.passages}
    assert not authors & C.JOHN.excluded
    assert {"Alcuin of York", "Didymus the Blind", "Council of Ephesus"} <= authors
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert p.reference.startswith(f"{C.JOHN.title}, {p.chapter_label}")
    # p. 623's paragraph the margin gives to Augustine.
    assert any(p.passage_author == "Augustine"
               and "He saith to him again the second time" in p.content
               for p in doc.passages)


@pytest.mark.skipif(not (TEXTS_DIR / f"{C.WORK}.json").exists(),
                    reason="frozen OCR text not present")
def test_luke_frozen_text_passed_its_gate():
    # Carter's check of the 20-passage sample, all matching (14 Dec 2026).
    from ocr.fixes import read_text
    assert read_text(C.WORK)["gate"] == "pass"
