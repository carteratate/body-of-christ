"""S. Basil's *Ascetic Works*, translated by W. K. L. Clarke (5.6a, the expansion sweep's
section 5): Translations of Christian Literature, Series I (London: S.P.C.K., 1925), pp. 55–351.

No one has typed the book, so its text is two scans' OCR of the one printing collated
(`SPCKBasil` and `asceticworksofsa0000basi`; the reader `collated` of `ocr/typed.py`, OCR work
`clarke-basil-ascetic`), and checked against the first. *The Morals* was typed from the page
images: its columns of references are beyond the OCR.

Seven documents. Those Clarke and Quasten hold genuine: *On the Judgment of God*, *Concerning
Faith*, *The Morals*, *The Longer Rules* and *The Shorter Rules*. The *Preliminary Sketch*, which
Clarke argues is Basil's and others doubt. And the four discourses on the ascetic life handed
down among them, which are not his.

A rule is a section, by the number the works are cited by ("The Shorter Rules, Rule 153"); its
title or question stands first in its text, and opens the label. Each of the Morals' rules has
its own numbered rules, and under each the places in the New Testament it rests on: Basil wrote
the passages out, and Clarke gives their references, which stand here in brackets.
Left out: the introduction, the notes, the pages of Migne in the margin, Rufinus's numbers beside
the Shorter Rules, and the variant readings under the Morals.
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
from normalize.roman import from_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "clarke-basil-ascetic"
SCAN = "SPCKBasil"
SOURCE = "church-fathers"
BASIL, NOT_BASIL = "Basil", "Pseudo-Basil"


@dataclass(frozen=True)
class Work:
    slug: str
    title: str
    genre: str
    paragraphs: int                    # in the frozen text, its headings with them
    author: str = BASIL
    rules: int = 0
    # The print's headings, each opening a section: (heading, key, label).
    parts: tuple[tuple[str, str, str], ...] = ()


WORKS = (
    Work("preliminary-sketch", "Preliminary Sketch of the Ascetic Life", "treatise", 10, parts=(
        ("PRELIMINARY SKETCH OF THE ASCETIC LIFE.", "sketch", "Discourse"),)),
    Work("ascetic-discourses", "Ascetic Discourses", "sermon", 38, NOT_BASIL, parts=(
        ("AN ASCETIC DISCOURSE BY THE SAME AUTHOR AND EXHORTATION CONCERNING RENUNCIATION OF THE "
         "WORLD AND SPIRITUAL PERFECTION.", "renunciation",
         "On Renunciation of the World and Spiritual Perfection"),
        ("DISCOURSE ON ASCETICISM. HOW THE MONK MUST BE EQUIPPED.", "asceticism",
         "On Asceticism, How the Monk Must Be Equipped"),
        ("AN ASCETIC DISCOURSE.", "ascetic-discourse", "An Ascetic Discourse"),
        ("ANOTHER ASCETIC DISCOURSE.", "another-ascetic-discourse",
         "Another Ascetic Discourse"))),
    Work("on-the-judgment-of-god", "On the Judgment of God", "treatise", 20, parts=(
        ("PRELUDE ON THE JUDGMENT OF GOD.", "prelude", "Prelude"),)),
    Work("concerning-faith", "Concerning Faith", "treatise", 18, parts=(
        ("CONCERNING FAITH.", "faith", "Statement of Faith"),)),
    Work("the-morals", "The Morals", "rule", 560, rules=80, parts=(("THE MORALS.", "", ""),)),
    Work("the-longer-rules", "The Longer Rules", "rule", 194, rules=55, parts=(
        ("THE LONGER RULES.", "", ""),)),
    Work("the-shorter-rules", "The Shorter Rules", "rule", 634, rules=313, parts=(
        ("THE SHORTER RULES.", "", ""),)),
)
_OPENS = {heading: (work, key, label) for work in WORKS for heading, key, label in work.parts}
_RULE = re.compile(r"^([IVXLC]+)\.(?: (.+))?$", re.S)
_REFERENCES = re.compile(r"^(?:[1-3] )?[A-Z][a-z]+\.? [ivxl]+\. \d[\d\sivxlA-Za-z.,;–]*$")
_ENDS = re.compile(r"[.?!:][\"')]*$")
_CAPITAL = {"god": "God", "god's": "God's", "lord": "Lord", "lord's": "Lord's",
            "christian": "Christian", "superior": "Superior", "superiors": "Superiors"}
LABEL_CHARS = 110


@dataclass
class Section:
    key: str
    label: str
    paragraphs: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)      # the page each opens on
    end: int = 0
    titled: bool = False


def sentence(title: str) -> str:
    """A title the print sets in capitals, as a sentence."""
    words = [_CAPITAL.get(re.sub(r"[^a-z']", "", w), "") for w in (w.lower() for w in title.split())]
    out = " ".join(re.sub(r"[a-z']+", known, w.lower(), count=1) if known else w.lower()
                   for w, known in zip(title.split(), words))
    return re.sub(r"(^|[.?!] )([a-z])", lambda m: m[1] + m[2].upper(), out)


def short(title: str) -> str:
    """The title for a label: whole, or to the last stop or clause that fits."""
    title = title.rstrip(".")
    if len(title) <= LABEL_CHARS:
        return title
    cut = [m.start() + (m[0][0] == "?") for m in re.finditer(r"[?,;:] | (?:and|or|but) ", title)
           if 30 <= m.start() <= LABEL_CHARS]
    return title[:cut[-1] if cut else title.rfind(" ", 0, LABEL_CHARS)].rstrip(",;: ") + " …"


def sections(data: dict) -> dict[str, list[Section]]:
    """Each work's sections, by its slug."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    out: dict[str, list[Section]] = {work.slug: [] for work in WORKS}
    counts = dict.fromkeys(out, 0)
    opened: list[str] = []
    work, here, last = None, None, 0
    for para in read_paragraphs(data):
        text, page = para.text.strip(), int(para.page)
        opens = _OPENS.get(text)
        if text[0].islower() or not _ENDS.search(text):
            raise ValueError(f"{WORK}: a paragraph cut short on p. {page}: {text[:60]!r}")
        rule = _RULE.match(text) if work and work.rules else None
        if opens or rule or text == "PREFACE.":
            if here:
                here.end = min(last, page)
        if opens:
            work, key, label = opens
            opened.append(text)
            here = Section(key, label, titled=True) if key else None
            if here:
                out[work.slug].append(here)
        elif text == "PREFACE.":
            here = Section("preface", "Preface", titled=True)
            out[work.slug].append(here)
        elif rule:
            number = from_roman(rule[1])
            due = 1 + sum(s.key != "preface" for s in out[work.slug])
            if number != due:
                raise ValueError(f"{WORK}: {work.title}: Rule {number} where {due} is due")
            here = Section(f"rule-{number}", f"Rule {number}")
            out[work.slug].append(here)
            if rule[2]:
                title = rule[2] if re.search("[a-z]", rule[2]) else sentence(rule[2])
                here.label += f", {short(title)}"
                here.paragraphs.append(title)
                here.pages.append(page)
                here.titled = True
        elif here is None:
            raise ValueError(f"{WORK}: text outside a section: {text[:60]!r}")
        elif _REFERENCES.match(text):
            if work.slug != "the-morals" or not here.paragraphs or here.paragraphs[-1][-2:] == ".)":
                raise ValueError(f"{WORK}: references under no rule: {text[:60]!r}")
            here.paragraphs[-1] += f" ({text.rstrip('.')}.)"
        else:
            here.paragraphs.append(text)
            here.pages.append(page)
        counts[work.slug] += 1
        last = ends[para.source]
        if here:
            here.end = max(page, last)
    if sorted(opened) != sorted(_OPENS):
        raise ValueError(f"{WORK}: a work's heading missing or repeated: {opened}")
    for w in WORKS:
        if w.rules and sum(s.key != "preface" for s in out[w.slug]) != w.rules:
            raise ValueError(f"{WORK}: {w.title}: not {w.rules} rules")
        if counts[w.slug] != w.paragraphs:
            raise ValueError(f"{WORK}: {w.title}: {counts[w.slug]} paragraphs, not {w.paragraphs}")
        if empty := [s.label for s in out[w.slug] if len(s.paragraphs) <= (w.rules and s.titled
                                                                          and s.key != "preface")]:
            raise ValueError(f"{WORK}: {w.title}: no text under {empty}")
    return out


def source_key(work: Work) -> str:
    return f"{SOURCE}/{SCAN}/{work.slug}"


def build_documents(data: dict | None = None) -> list[Document]:
    data = read_text(WORK) if data is None else data
    read = sections(data)
    out = []
    for work in WORKS:
        passages: list[Passage] = []
        for section in read[work.slug]:
            chapter_key = make_anchor(work.slug, section.key)
            titled = section.key.startswith("rule") and section.titled
            cut = _pieces(section.paragraphs, section.paragraphs[:1] if titled else ())
            # A rule is cited by its number; the other sections by their name.
            name = section.label.partition(",")[0] if work.rules else section.label
            base = f"{work.title}, {name}"
            pages = section.pages + [section.end]
            for n, (anchor, (first, body)) in enumerate(
                    zip(piece_anchors(chapter_key, cut), cut), 1):
                after = max(cut[n][0], first + 1) if n < len(cut) else len(section.paragraphs)
                passages.append(label_passage(Passage(
                    content=body, reference=piece_reference(base, None, None, n, len(cut)),
                    anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                    position=len(passages), unit_label=None,
                    metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
                    data["metadata"]["scan_id"]))
        out.append(Document(
            id=resolve_document_id(SOURCE, source_key(work), (SOURCE, SCAN, work.slug)),
            collection=SOURCE, title=work.title, author=work.author, year=None,
            metadata={"source": "W. K. L. Clarke's translation (The Ascetic Works of Saint Basil, "
                                "London: S.P.C.K., 1925), from two Internet Archive scans (1.2f)",
                      "source_key": source_key(work), "source_file": f"{SCAN}/",
                      "url": f"https://archive.org/details/{SCAN}",
                      "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
            passages=passages))
    return out


__all__ = ["WORK", "WORKS", "build_documents", "sections", "sentence", "short", "source_key"]
