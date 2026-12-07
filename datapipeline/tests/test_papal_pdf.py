"""A papal document published only as a PDF: Amoris Laetitia (corpus-cleanup 5.4, #203).

The source checks' sentence coverage does not measure it (`checks.source_text`); these
tests check the reading instead, against the booklet's own index and its run of numbers.
"""
import json
import os
import re
import sys

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
os.environ.setdefault("QDRANT_URL", "http://localhost")
os.environ.setdefault("QDRANT_API_KEY", "x")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

import headings
from ingest import papal_common, papal_pdf

_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources",
                    "apostolic-exhortations")
_PDF = os.path.join(_SRC, "amoris-laetitia.pdf")
needs_pdf = pytest.mark.skipif(not os.path.exists(_PDF), reason="the PDF is not vendored")

# The chapters' opening paragraphs, as the booklet's index prints them ("[8]", "[31]" …).
CHAPTER_OPENINGS = [8, 31, 58, 89, 165, 199, 259, 291, 313]


@pytest.fixture(scope="module")
def blocks():
    return papal_pdf.blocks(_PDF, papal_pdf.AMORIS_LAETITIA)


@pytest.fixture(scope="module")
def text():
    """The text as the parser reads it, line-end hyphens decided."""
    from bs4 import BeautifulSoup

    html = papal_pdf.html_text(_PDF, papal_pdf.AMORIS_LAETITIA)
    return "\n".join(el.get_text() for el in BeautifulSoup(html, "lxml").find_all(True)
                     if el.name in ("p", "h2", "h3", "h4"))


@pytest.fixture(scope="module")
def document():
    with open(os.path.join(_SRC, "manifest.json"), encoding="utf-8") as f:
        entry = next(e for e in json.load(f) if e["slug"] == "amoris-laetitia")
    return papal_common.build_document(entry, "apostolic-exhortations", _SRC)


def _index_headings() -> list[str]:
    """The section headings the booklet's index lists after its text, without their
    paragraph ranges and page numbers."""
    lines = papal_pdf.read_lines(_PDF, papal_pdf.AMORIS_LAETITIA.first_page)
    start = next(i for i, ln in enumerate(lines) if ln.text.strip() == "INDEX")
    entries, current = [], ""
    for ln in lines[start + 1:]:
        text = papal_pdf._joined(ln.text.strip(), papal_pdf.AMORIS_LAETITIA)
        if re.fullmatch(r"\d+", text):
            continue                       # a page number
        current = f"{current} {text}".strip()
        if re.search(r"\[\d+(?:-\d+)?\]", current):
            entries.append(re.sub(r"^Chapter \w+ ", "", re.sub(r"\s*\[.*$", "", current)))
            current = ""
    return entries


@needs_pdf
def test_every_numbered_paragraph_in_order(blocks):
    numbers = [int(m[1]) for b in blocks if b.tag == "p"
               if (m := re.match(r"(\d+)\. ", b.text()))]
    assert numbers == list(range(1, 326))


@needs_pdf
def test_headings_are_the_index(blocks):
    # The index lists the introduction ("The Joy of Love"), each chapter's title and every
    # heading inside a chapter, in order.
    index = [h.replace("VOCA-TION", "VOCATION") for h in _index_headings()]
    read = []
    for b in blocks:
        if b.tag == "h2" and not b.text().startswith("CHAPTER "):
            read.append(b.text())
        elif b.tag in ("h3", "h4"):
            read.append(b.text())
    assert index[0] == "The Joy of Love"           # §§1-7 have no heading in the text
    assert [h.casefold() for h in index[1:]] == [h.casefold() for h in read]
    assert sum(b.tag == "h2" and b.text().startswith("CHAPTER ") for b in blocks) == 9


@needs_pdf
def test_no_note_page_number_or_caller_reaches_the_text(text):
    assert "AAS" not in text and "Ibid." not in text       # the notes at a page's foot
    # A caller left after a word or its punctuation (a verse is "Jn 16:13").
    assert not re.search(r"[a-z”’.,;]\d{1,3}\b", text)
    assert "INDEX" not in text and "VATICAN PRESS" not in text


@needs_pdf
def test_line_end_hyphens(text):
    for compound in papal_pdf.AMORIS_LAETITIA.compounds:
        assert compound in text
    assert "deepest mystery" in text and "deep-est" not in text
    assert "­" not in text and "￾" not in text
    assert "kerygma" in text and "almsgiving" in text


@needs_pdf
def test_a_line_the_text_layer_runs_into_a_note_or_splits_at_a_caller(text):
    """A line ending in a broken word that the text layer runs on into the note below it
    is kept, and the note left out; a line split at a note caller is one line, whatever
    the next line's run-on (pp. 24, 37, 120 of the booklet)."""
    assert "many of today’s problems have arisen because of feminine emancipation" in text
    assert "there is a part of us that resists real human growth, and any moment" in text
    assert "John Paul II, Catechesis (22 October 1980), 5:" not in text
    assert "analytic and diversified approach”. Several decades ago, the Spanish bishops" in text


@needs_pdf
def test_the_document(document):
    assert (document.title, document.year, document.metadata["genre"]) == (
        "Amoris Laetitia", 2016, "apostolic-exhortation")
    paragraphs = [p for p in document.passages if p.unit_label]
    assert [p.unit_label for p in paragraphs] == [f"§{n}" for n in range(1, 326)]
    chapters = {}
    for p in document.passages:
        chapters.setdefault(p.chapter_key, p)
    assert [p.unit_label for p in chapters.values()] == \
        ["§1"] + [f"§{n}" for n in CHAPTER_OPENINGS] + [None]
    assert document.passages[-1].chapter_label == "Prayer to the Holy Family"
    assert document.passages[-1].content.endswith("the fourth of my Pontificate.")


@needs_pdf
def test_headings_marked(document):
    for p in document.passages:
        assert headings.problems(p.content, (p.metadata or {}).get("headings")) == [], p.anchor
    by = {p.unit_label: p for p in document.passages}
    marks = by["§8"].metadata["headings"]
    assert marks == [{"at": 0, "end": 37, "level": 1, "role": "heading",
                      "chapter_title": True}]
    assert by["§9"].metadata["headings"][0]["level"] == 2     # "You and your wife"
    assert by["§91"].metadata["headings"][0]["level"] == 3    # "Love is patient"


def test_a_pdf_with_no_layout_stops_the_build(tmp_path):
    with pytest.raises(ValueError, match="needs its layout"):
        papal_pdf.soup(str(tmp_path / "x.pdf"), "evangelii-gaudium")


def test_unmarked_documents_keep_their_metadata():
    # Only 5.4's two additions mark headings; the rest of the papal collection waits for
    # #445 (`papal_common._MARKED_HEADINGS`).
    assert papal_common._MARKED_HEADINGS == {"amoris-laetitia", "ubicumque-et-semper"}


# ---------------------------------------------------------------- Vultum Dei Quaerere

_VDQ_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "papal-documents")
_VDQ = os.path.join(_VDQ_SRC, "vultum-dei-quaerere.pdf")
needs_vdq = pytest.mark.skipif(not os.path.exists(_VDQ), reason="the PDF is not vendored")


@pytest.fixture(scope="module")
def vdq():
    with open(os.path.join(_VDQ_SRC, "manifest.json"), encoding="utf-8") as f:
        entry = next(e for e in json.load(f) if e["slug"] == "vultum-dei-quaerere")
    return papal_common.build_document(entry, "papal-documents", _VDQ_SRC)


@needs_vdq
def test_vultum_dei_quaerere_reads_its_paragraphs_headings_and_articles(vdq):
    """Its 37 paragraphs, then the "Conclusion and Regulations" in 14 articles, read as the
    laws' articles are (`papal_common.WITH_ARTICLES`); the headings in small capitals the
    text layer loses letters of, restored as printed (`Layout.restored`)."""
    labels = [p.unit_label for p in vdq.passages if p.unit_label]
    assert list(dict.fromkeys(labels)) == [f"§{n}" for n in range(1, 38)] + [
        f"Art. {n}" for n in range(1, 15)]
    chapters = list(dict.fromkeys(p.chapter_label for p in vdq.passages))
    assert chapters[:6] == [
        "Introduction", "Esteem, praise and thanksgiving for consecrated life and cloistered "
        "contemplative life", "The Church’s accompaniment and guidance",
        "Essential elements of the contemplative life",
        "Matters calling for discernment and renewed norms", "Formation"]
    assert "The witness offered by nuns" in chapters
    assert chapters[-2:] == ["Conclusion and Regulations", "Final Provision"]   # the date joins Art. 14
    assert vdq.passages[0].content.startswith("Seeking the face of God has always")
    assert vdq.passages[-1].content.endswith("the fourth of my Pontificate.")
    text = "\n".join(p.content for p in vdq.passages)
    assert "VATICAN PRESS" not in text and "AAS" not in text and "­" not in text
    # No caller left after a word or its punctuation (a verse is "Lk 2:19.51").
    assert not re.search(r"(?<!\d)[a-z”’.,;]\d{1,3}\b", text)


@needs_vdq
def test_vultum_dei_quaerere_as_the_booklet_prints_it(vdq):
    """Transcribed from the booklet's pages, not from the reading: paragraph breaks, the
    subheads over Nos. 16 and 19, the line at the foot of p. 4 the text layer runs into a
    note, and Art. 1's numbered and dashed items."""
    by = {}
    for p in vdq.passages:
        by.setdefault(p.unit_label, []).append(p)
    first = "\n\n".join(p.content for p in by["§1"])
    assert [x[:20] for x in first.split("\n\n")] == [
        "Seeking the face of ", "Saint Augustine eloq", "In seeking God, we q",
        "Through Baptism, eve"]
    assert "have a special meaning for all consecrated persons. This is particularly the case " \
        "for contemplatives." in " ".join(p.content for p in by["§3"])
    assert "the future restoration of all things in Christ" in " ".join(
        p.content for p in by["§2"])
    assert by["§16"][0].chapter_label == "Prayer"
    assert by["§19"][0].chapter_label == "The centrality of the word of God"
    art1 = "\n\n".join(p.content for p in by["Art. 1"]).split("\n\n")
    assert [x[:24] for x in art1[1:]] == [
        "1. Those canons of the C", "2. and, more specificall", "– the Apostolic Constitu",
        "– the Instruction Inter ", "– the Instruction Verbi "]


@needs_vdq
def test_vultum_dei_quaerere_every_printed_paragraph_reaches_the_text(vdq):
    """The source checks' coverage does not read a PDF: every paragraph of the reading
    reaches a passage, whole."""
    from bs4 import BeautifulSoup

    layout = papal_pdf.LAYOUTS["vultum-dei-quaerere"]
    html = papal_pdf.html_text(_VDQ, layout)
    def words(t: str) -> str:
        return " ".join(re.findall(r"\w+", t))

    text = words(" ".join(p.content for p in vdq.passages))
    for el in BeautifulSoup(html, "lxml").find_all("p"):
        para = words(re.sub(r"^\d{1,2}\.\s", "", el.get_text()))
        assert para in text, para[:60]
