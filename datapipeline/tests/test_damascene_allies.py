"""John Damascene in Allies's translation (5.6a, `ingest/damascene_allies.py`)."""
from __future__ import annotations

import re

import pytest

from headings import problems
from ingest import damascene_allies as d


@pytest.fixture(scope="module")
def docs():
    return {b.slug: d.build_document(b) for b in d.BOOKS}


def test_greek_in_brackets_goes_and_english_stays():
    assert d._strip_greek("a spirit (ψυχή), how much") == "a spirit, how much"
    assert d._strip_greek("the substances (ova-iai) and orders") == "the substances and orders"
    assert d._strip_greek("my readers (Secnroral MOW), and") == "my readers, and"
    assert d._strip_greek("the bishop (Trarapwv), on") == "the bishop, on"
    for kept in ("Denis (the Carthusian) says", "St Denis (Blessed Denis) says", "(in order)",
                 "Jesus (Jesus is interpreted Saviour)", "(2 lines) (24)."):
        assert d._strip_greek(kept) == kept
    assert d._greek_paragraph("aprov, rrjv eavTTJs airap-^v e/c r&v G&V ayvwv cuyudrwp")
    assert d._greek_paragraph("πολιτικὴ εὐπραγία; 17 5£")
    assert not d._greek_paragraph("Bostris.")
    assert not d._greek_paragraph("1st Point. — What is an Image?")


def test_documents_build_whole_and_well_formed(docs):
    images = docs[d.IMAGES.slug]
    sermons = docs[d.ASSUMPTION.slug]
    assert [p.chapter_label for p in images.passages][0] == "Part I"
    assert {p.chapter_key.split("/", 1)[1] for p in images.passages} == {
        "part-1", "part-1/testimonies", "part-2", "part-2/testimonies", "part-3",
        "part-3/testimonies"}
    assert {p.chapter_label for p in sermons.passages} == {"Sermon I", "Sermon II", "Sermon III"}
    for doc in docs.values():
        assert len({p.anchor for p in doc.passages}) == len(doc.passages)
        for p in doc.passages:
            assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
            # No page furniture, note calls, the translator's note or the Greek.
            assert not re.search(r"[*†‡]|ST JOHN DAMASCENE|TREATISE ON IMAGES|A few Testimonies"
                                 r"|[Ͱ-Ͽἀ-῿]", p.content), p.anchor
            assert "SERMON" not in p.content and "PART I" not in p.content
            # Nor the OCR's reading of Greek: its marks, a capital or a figure inside a word.
            assert not re.search(r"[/\\<>^$£{}|&]|[a-z][A-Z]|\w\(", p.content), p.anchor
            assert not [w for w in re.findall(r"\b\w*(?:[^\W\d_]\d|\d[^\W\d_])\w*\b", p.content)
                        if not re.fullmatch(r"\d+(st|nd|rd|th)", w)], p.anchor
    assert images.passages[0].content.startswith("WITH the ever-present conviction")
    assert sermons.passages[0].content.startswith("THE memory of the just")


def test_testimonies_are_works_of_their_writers(docs):
    images = docs[d.IMAGES.slug]
    works = {w.work_key: w for w in images.works}
    built = [t for part in d.TESTIMONIES.values() for t in part if t.writer]
    assert len(works) == len(built) == 63
    by_title = {w.title: w for w in works.values()}
    assert by_title["St Denis the Areopagite. From his Letter to Bishop Titus."].author == \
        "Pseudo-Dionysius"
    hundred = next(w for t, w in by_title.items() if t.startswith("St Athanasius, from the Hundred"))
    assert (hundred.author, hundred.certainty) == ("Pseudo-Athanasius", "pseudonymous")
    isaias = by_title["St Basil, from his ' Commentary on Isaias.'"]
    assert (isaias.author, isaias.certainty) == ("Basil", "disputed")
    # Every passage of a testimony is its writer's alone; Damascene's are no work's.
    for p in images.passages:
        if p.work_key:
            assert p.work_key in works
            assert not p.content.startswith("Commentary.")
    commentary = [p for p in images.passages if "Commentary. —" in p.content]
    assert commentary and all(p.work_key is None for p in commentary)


def test_rule_a_writers_are_not_built_and_the_held_ones_are(docs):
    text = "\n".join(p.content for p in docs[d.IMAGES.slug].passages)
    titles = " ".join(w.title for w in docs[d.IMAGES.slug].works)
    authors = {w.author for w in docs[d.IMAGES.slug].works}
    # Eusebius is out under rule A, his quotation with its heading.
    assert "Eusebius" not in titles
    assert "Hence, even now the inhabitants cherish the place" not in text
    # Socrates and Theodoret, held until Carter's call (9 Dec 2026), are built.
    assert {"Socrates Scholasticus", "Theodoret of Cyrus"} <= authors
    assert "After this the Emperor Constantine, being most zealous" in text
    assert "It is superfluous to speak of Italy" in text
    skipped = []
    d.sections(d.IMAGES, skipped=skipped)
    assert len(skipped) == 1 and skipped[0][0].writer is None
