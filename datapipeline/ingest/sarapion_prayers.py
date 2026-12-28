"""*Bishop Sarapion's Prayer-Book*, translated by John Wordsworth, second edition, revised (London:
SPCK, 1923; 5.6a, the expansion sweep's section 5), pp. 60-93, read from the scan
`bishopsarapionsp0000john` (OCR work `wordsworth-sarapion`). The sweep names the first edition, of
1899; Wordsworth corrected the second.

One document, a section for each of its thirty prayers, as the book numbers them. A prayer opens with its title and the headings the translator supplies in
square brackets; his English words in round brackets are kept. Left out: the introduction, the
notes, and, inside the prayers, the Greek words, literal renderings and Scripture references he puts
in round brackets.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "wordsworth-sarapion"
SCAN = "bishopsarapionsp0000john"
SOURCE = "church-fathers"
SLUG = "prayer-book"
TITLE = "Bishop Sarapion's Prayer-Book"
AUTHOR = "Sarapion of Thmuis"
COUNT = 30              # its prayers
PARAGRAPHS = 48         # their paragraphs, without the headings
HEADINGS = 28           # the headings over them, their titles aside
# The pages of the print that open with a paragraph: the one before it ends on the page before.
TOPS = (62, 64, 65, 74, 75, 79, 84, 85, 92)
# The supplied headings that say what follows a prayer; the others open the next.
_CLOSES = ("[DISMISSAL OF THE FAITHFUL.]", "[THE HAND-WASHING AND THE PEACE?]",
           "[THE OFFERTORY DOUBTLESS FOLLOWED HERE.]")
_GROUP = re.compile(r"^[IV]+\. (?:\(\d+—\d+\) )?[A-Z -]+\.$")
_PRAYER = re.compile(r"^(\d+)\. ([A-Z].*)\.$")
_SUPPLIED = re.compile(r"^\[[A-Z][^\]]*\]$")
# Slips: figures and stray marks, Greek, a space before a stop or none after one, a word cut at
# a hyphen.
_SLIP = re.compile(r"\d|[{}*/\\^•_|<>⟦⟧¿†]|[Ͱ-Ͽἀ-῿]| [,;:?!.—]|  |[a-z][,;:!?][A-Za-z]"
                   r"|\w-(?:\s|$)|[,;:]{2}")


@dataclass
class Prayer:
    number: int
    title: str
    heads: list[str]                                    # the headings and the title it opens with
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    ends: list[int] = field(default_factory=list)       # and the page each ends on


def prayers(data: dict) -> list[Prayer]:
    """The thirty prayers; raises unless every one is there, in order, with its paragraphs."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: list[Prayer] = []
    waiting: list[tuple[str, int]] = []
    body = last = 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        if m := _PRAYER.match(text):
            if int(m[1]) != len(out) + 1:
                raise ValueError(f"{WORK}: prayer {m[1]} where {len(out) + 1} is due")
            waiting.append((text, page))
            out.append(Prayer(int(m[1]), m[2], [t for t, _ in waiting],
                              [t for t, _ in waiting], [p for _, p in waiting]))
            waiting = []
        elif text in _CLOSES or out and len(out[-1].paragraphs) == len(out[-1].heads) and _SUPPLIED.match(text):
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
        elif _GROUP.match(text) or _SUPPLIED.match(text):
            waiting.append((text, page))
        else:
            if slip := _SLIP.search(text):
                raise ValueError(f"{WORK}: a slip on p. {page}: {text[max(0, slip.start() - 20):slip.end() + 20]!r}")
            if not out or not text.endswith("."):
                raise ValueError(f"{WORK}: a paragraph out of place or cut short on p. {page}: {text[:60]!r}")
            for head, at in waiting:                    # a heading inside a prayer
                out[-1].paragraphs.append(head)
                out[-1].pages.append(at)
            waiting = []
            out[-1].paragraphs.append(text)
            out[-1].pages.append(page)
            body += 1
        last = max(page, ends[para.source])
    counts = len(out), body, sum(len(p.paragraphs) for p in out) - body - len(out)
    if waiting or counts != (COUNT, PARAGRAPHS, HEADINGS):
        raise ValueError(f"{WORK}: prayers, paragraphs and headings {counts}, not {(COUNT, PARAGRAPHS, HEADINGS)}")
    if lost := set(_CLOSES) - {text for prayer in out for text in prayer.paragraphs[len(prayer.heads):]}:
        raise ValueError(f"{WORK}: no heading {sorted(lost)} at a prayer's end")
    # A paragraph ends where the next one opens, or on the page before if that is at a page's top.
    opens = [page for prayer in out for page in prayer.pages]
    ends_on = [after - (after in TOPS and after > page) for page, after in zip(opens, opens[1:])] + [last]
    for prayer in out:
        prayer.ends = [ends_on.pop(0) for _ in prayer.pages]
    return out


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    source_key = f"{SOURCE}/{SCAN}/{SLUG}"
    passages: list[Passage] = []
    for prayer in prayers(data):
        name = f"Prayer {prayer.number}"
        chapter_key = make_anchor(SLUG, f"prayer-{prayer.number}")
        cut = _pieces(prayer.paragraphs, [*prayer.heads, *(p for p in prayer.paragraphs if _SUPPLIED.match(p))])
        for n, (anchor, (first, body)) in enumerate(zip(piece_anchors(chapter_key, cut), cut), 1):
            after = cut[n][0] if n < len(cut) else len(prayer.paragraphs)
            passages.append(label_passage(Passage(
                content=body, reference=piece_reference(f"{TITLE}, {name}", None, None, n, len(cut)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=f"{name}, {prayer.title}",
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(prayer.pages[first], prayer.ends[after - 1] + 1)]}),
                data["metadata"]["scan_id"]))
    return [Document(
        id=resolve_document_id(SOURCE, source_key, (SOURCE, SCAN, SLUG)),
        collection=SOURCE, title=TITLE, author=AUTHOR, year=None,
        metadata={"source": "Bishop Sarapion's Prayer-Book, translated by John Wordsworth, second "
                            "edition, revised (London: Society for Promoting Christian Knowledge, 1923), "
                            "an Internet Archive scan (1.2f)",
                  "source_key": source_key, "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "manual", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)]


__all__ = ["WORK", "build_documents", "prayers"]
