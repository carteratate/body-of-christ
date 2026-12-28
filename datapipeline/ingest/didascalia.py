"""The *Didascalia Apostolorum*, translated from the Syriac by R. Hugh Connolly (5.6a, the
expansion sweep's section 5): Oxford, Clarendon Press, 1929, the English of pp. 2–258, from Early
Christian Writings' typed text checked against the scan `didascaliaaposto0000unse`
(`ocr/typed.py` and `ocr/ecw.py`, OCR work `connolly-didascalia`). The sweep listed Gibson's
translation of 1903; Connolly's is later, uses the Latin fragments as well, and was typed.

One document, a section for each of its twenty-six chapters, whose headings are the labels
(the two long ones, of chapters II and III, stand whole in the text and give the label their
first clause).
Funk's numbers stay in the text as Connolly prints them ("[ii. 57]"): the work is cited by them.
Left out: the introduction, the Latin on the facing pages, the notes, and Connolly's critical
signs (the words he restores stand unmarked; those he would omit keep their square brackets, and
those he supplies for the sense their round ones).

Scripture the print sets in italics is quoted, as in Cyril on S. John (`cyril_scans.quoted`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces, quoted  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "connolly-didascalia"
SCAN = "didascaliaaposto0000unse"
SOURCE = "church-fathers"
SLUG = "didascalia-apostolorum"
TITLE = "Didascalia Apostolorum"
AUTHOR = "Anonymous"
CHAPTERS = 26
# The paragraphs of each chapter of the frozen text.
PARAGRAPHS = (3, 7, 7, 5, 4, 9, 10, 4, 9, 7, 14, 5, 6, 3, 14, 4, 4, 6, 7, 10,
             19, 1, 10, 5, 4, 26)
_PRINT_TITLE = ("THE CATHOLIC DIDASCALIA", "THAT IS TEACHING",
                "OF THE TWELVE HOLY APOSTLES AND DISCIPLES OF OUR SAVIOUR")
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)$")


@dataclass
class Section:
    key: str
    label: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[tuple[int, int]] = field(default_factory=list)   # each paragraph's first, last


def clean(text: str) -> str:
    """A paragraph with its quotation marks, dashes and spacing set as one."""
    text = re.sub(r"[{}*]", "", text.translate(str.maketrans("“”‘’", "\"\"''")))
    text = re.sub(r"\s*-{2,}\s*|\s*—\s*", "—", text)
    text = re.sub(r"\s+([,;:?!)]|\.(?! ?\.))", r"\1", text)
    text = re.sub(r"\[\s*([ivx]+\.)\s*(\d+)\s*\]", r"[\1 \2]", text)      # Funk's numbers
    text = re.sub(r"(?<=[:,] ')\s+(?=\w)", "", text)
    text = re.sub(r" {2,}", " ", text).strip()
    return re.sub(r'":$', ':"', text)


def scripture(text: str, italics: list[tuple[int, int]]) -> str:
    """The paragraph with its Scripture quoted. A stop the typed page leaves in roman does not
    end a run: the print's italics go on."""
    runs: list[tuple[int, int]] = []
    for s, e in italics:
        # The typed page starts or stops a few runs a letter off, inside a word.
        while s and text[s - 1].isalnum() and text[s].isalnum():
            s -= 1
        while e < len(text) and text[e - 1].isalnum() and text[e].isalnum():
            e += 1
        while e > s and text[e - 1].isspace():
            e -= 1
        if runs and not re.search(r"\w", text[runs[-1][1]:s]):
            runs[-1] = (runs[-1][0], e)
        else:
            runs.append((s, e))
    return clean(quoted(text, [_trimmed(text, s, e) for s, e in runs]))


# Words the typed page sets in italics that the print sets in roman, before the quotation.
_NOT_QUOTED = re.compile(r"\(sic\) ?:? *|Learn, then, what saith the holy word in Wisdom ?: *")


def _trimmed(text: str, start: int, end: int) -> tuple[int, int]:
    if m := _NOT_QUOTED.match(text, start, end):
        start = m.end()
    run = text[start:end]
    if run.count("[") == run.count("]") + 1 and text[end:end + 1] == "]":
        end += 1                        # a bracket opened inside the quotation closes in it
    return start, end


def sections(data: dict) -> list[Section]:
    out: list[Section] = []
    runs_on = {p["id"] for p in data["passages"] if p.get("continues")}
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    heading = False
    before = None
    for para in read_paragraphs(data):
        text = para.text.strip()
        m = _CHAPTER.match(text)
        page = (int(para.page), ends[para.source])
        if m:
            if from_roman(m[1]) != len(out) + 1:
                raise ValueError(f"{WORK}: out of order: {text}")
            out.append(Section(f"chapter-{len(out) + 1}", f"Chapter {m[1]}"))
            heading = True
        elif heading:
            title, _, more = clean(text).rstrip(".").partition("; and that")
            out[-1].label += f", {title}"
            if more:                    # a heading too long for a label stands whole in the text
                out[-1].paragraphs.append(clean(text))
                out[-1].pages.append(page)
            heading = False
        elif not out:
            if text not in _PRINT_TITLE:
                raise ValueError(f"{WORK}: text before Chapter I: {text[:60]!r}")
        elif para.source in runs_on and before != para.source:
            out[-1].paragraphs[-1] += " " + scripture(text, para.italics)
            out[-1].pages[-1] = (out[-1].pages[-1][0], page[1])
        else:
            out[-1].paragraphs.append(scripture(text, para.italics))
            out[-1].pages.append(page)
        before = para.source
    if len(out) != CHAPTERS:
        raise ValueError(f"{WORK}: {len(out)} chapters, not {CHAPTERS}")
    return out


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def build_documents(data: dict | None = None) -> list[Document]:
    frozen = data is None
    data = read_text(WORK) if data is None else data
    read = sections(data)
    found = tuple(len(s.paragraphs) for s in read)
    if frozen and found != PARAGRAPHS:
        raise ValueError(f"{WORK}: paragraphs lost or added: {found}, not {PARAGRAPHS}")
    leaves = {int(x) for p in data["passages"] for x in p["pages"]}
    passages: list[Passage] = []
    for section in read:
        chapter_key = make_anchor(SLUG, section.key)
        cut = _pieces(section.paragraphs, ())
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            last = max(cut[n][0] - 1, first) if n < len(cut) else len(section.paragraphs) - 1
            pages = range(section.pages[first][0], section.pages[last][1] + 1)
            passages.append(label_passage(Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.label}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in pages if x in leaves]}),  # the English ones
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "R. Hugh Connolly's translation (Oxford: Clarendon Press, 1929), Early "
                            "Christian Writings' typed text checked against the Internet Archive "
                            "scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "manual", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["TITLE", "WORK", "build_documents", "clean", "sections", "source_key"]
