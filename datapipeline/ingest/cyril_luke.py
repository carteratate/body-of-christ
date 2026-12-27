"""S. Cyril of Alexandria's Commentary upon the Gospel according to S. Luke, translated by
Robert Payne Smith from the Syriac (two parts, Oxford, 1859): one document (corpus-cleanup
5.6a, the expansion sweep's section 5).

The text is Roger Pearse's transcription (tertullian.org, public domain), which modernises
the translator's English from about p. 300 on ("you" for "thee", "Holy Spirit" for "Holy
Ghost"). It was put back to the print from the OCR of three scans of the edition, and
checked against the scans of the two parts (`ocr/typed.py`); it is read from the frozen
texts `ocr/texts/payne-smith-cyril-luke-1.json` and `-2.json`, in order.

The commentary is 156 sermons. Each is a section, labelled with the verses it expounds
("Sermon LXXXI: Luke 11:19–26"). Where the Syriac is lost the translator prints the
extracts Cardinal Mai and Cramer published from the Greek catenae, with the few sermons'
fragments the Syriac keeps among them. Those runs have no sermon of their own: they are
sections by the Gospel's chapter, "(fragments)" (Luke 1, 4 to 6, 13:11–20 and the close).
The words heading a fragment ("FROM SERMON XXI. Explanation of what follows.") stay as
headings; a full sermon's own number goes to its label.

The verses set out over a sermon or a part of it are epigraphs (#445), with their numbers.
Left out (rule G): the title, the manuscripts' shelf-marks, the margin's notes of source
("From Mai.", "From the Syriac."), Pearse's notes in brackets on where the Syriac breaks
off, the scribe's colophon after Sermon LXXX and "PRAISE GOD.". A row of asterisks, the
translator's sign for words lost, is set as three. The dash Pearse types as hyphens is set
as one, and a sermon's first word, printed in capitals, as an ordinary word.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import AUTHOR, SOURCE, _pieces, _volume_runs  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman, to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORKS = ("payne-smith-cyril-luke-1", "payne-smith-cyril-luke-2")
SCANS = ("commentaryluke01cyriuoft", "commentaryuponth02cyriuoft")
SLUG = "commentary-on-luke"
TITLE = "Commentary upon the Gospel according to S. Luke"
YEAR = 430
LAST_SERMON = 153     # the last whole one; the Syriac's list has three more
EPIGRAPH = "epigraph"

_SERMON = re.compile(r"^SERMONS? ([IVXLC]+)(?:(?: AND |[-–])([IVXLC]+))?\.(?: (.+))?$", re.S)
_FROM_SERMON = re.compile(r"^FROM (?:SERMON [IVXL]+|THE SAME SERMON)\.")
_VERSES = re.compile(r"^(?:cc?\. ?)?(\d+): ?(\d+)((?: ?[-–] ?(?:\d+:)?\d+)?(?:, ?\d+)*)"
                     r"(?: \.\.\. (\d+):(\d+)-(\d+)|; (\d+):(\d+)-(\d+))?\.?(?=\s|$) ?")
_SOURCE = re.compile(r"\[(?:from|From) (?:Mai|the Syriac|Cod\.)[^\]]*\]\s*")
_NOTE = re.compile(r"\s*\[(?:Sermon 98 restarts here|the remainder is lost|The Syriac recommences"
                   r"|The first half of this Sermon has not survived[^\]]*)\]\s*")
_STARS = re.compile(r"(?:\*\s*){2,}")
_DROPPED = re.compile(
    r"^(?:COMMENTARY OF S\. CYRIL,|PATRIARCH OF ALEXANDRIA,|UPON|THE GOSPEL OF ST\. LUKE\.|-+|"
    r"[Ff]rom the Syriac[.,] MS\. ?[\d,]+\.?|PRAISE GOD\.|\[Here the Syriac: finally stops .*|"
    r"The fragments that follow are taken from Mai, .*|"
    r"Here ends the first portion of the Explanation of the Evangelist Luke, .*|"
    r"Blessed be God for ever; and praised be His Name for generations\.|"
    r"Glory be to the Father, and to the Son, .* Amen and Amen\.)$", re.S)
_FIRST = '"From S. Cyril\'s Commentary upon the Gospel of St. Luke, Sermon the First."'
_LAST_FRAGMENTS = "Fragments of sermons CLIV, CLV and CLVI."
# Verses the transcription gives no number, set out over a part of a sermon.
UNNUMBERED = ("Love your enemies.",
              "Behold there was a woman, which had a spirit of infirmity eighteen years.",
              "And the ruler of the synagogue answered, being indignant,",
              "Thou hypocrite! does not each one of you on the sabbath")
_LOST_97_98 = "Behold there was a woman, which had a spirit of infirmity"
_OCCASION = re.compile(r"^(?:Fit to be read|FIT TO BE READ|THIS (?:HOMILY|EXPOSITION)|This Exposition|"
                       r"THE SAME SUBJECT|UPON THE SAME|The same subject)", re.S)


@dataclass
class _Section:
    key: str
    label: str
    paragraphs: list[str] = field(default_factory=list)
    volumes: list[int] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)   # the page each paragraph opens on
    heads: dict[str, object] = field(default_factory=dict)
    verses: list[tuple[int, int]] = field(default_factory=list)
    fragments: bool = False


def verses_of(text: str) -> tuple[list[tuple[int, int]], str, str] | None:
    """(every (chapter, verse) named, the reference as printed, the words after it)."""
    m = _VERSES.match(text)
    if not m:
        return None
    chapter = int(m.group(1))
    named = [(chapter, int(m.group(2)))]
    for c, v in re.findall(r"(?:(\d+):)?(\d+)", m.group(3) or ""):
        chapter = int(c) if c else chapter
        named.append((chapter, int(v)))
    for k in (4, 7):
        if m.group(k):
            c = int(m.group(k))
            named += [(c, int(m.group(k + 1))), (c, int(m.group(k + 2)))]
    printed = re.sub(r"^cc?\. ?", "", m.group(0).strip().rstrip("."))
    printed = re.sub(r"(?<=\d) ?- ?(?=\d)", "–", re.sub(r"(?<=\d): (?=\d)", ":", printed))
    return named, printed.replace(",", ", ").replace(",  ", ", "), text[m.end():].strip()


def span_label(verses: list[tuple[int, int]]) -> str:
    """'11:19–26', '19:45–20:8' of the verses a section sets out."""
    lo, hi = min(verses), max(verses)
    if lo == hi:
        return f"{lo[0]}:{lo[1]}"
    return f"{lo[0]}:{lo[1]}–{hi[1]}" if lo[0] == hi[0] else f"{lo[0]}:{lo[1]}–{hi[0]}:{hi[1]}"


_OPENING_WORD = re.compile(r"^(\"?)([A-Z][A-Z'-]*)(,?) (?=(\S+))")


def opening_word(text: str) -> str:
    """'THE very wise Paul' as 'The very wise Paul', 'I HEAR one' as 'I hear one'."""
    m = _OPENING_WORD.match(text)
    if not m:
        return text
    word, rest = m.group(2), text[m.end():]
    if len(word) == 1:       # "I HEAR one", "A SHIP is"
        second = re.match(r"[A-Z]{2,}\b", rest)
        return f"{m.group(1)}{word}{m.group(3)} {rest[:second.end()].lower()}{rest[second.end():]}" \
            if second else text
    if word == "GOD" or not re.match(r"[A-Z'-]{2,}\b", rest):
        return f"{m.group(1)}{word[0]}{word[1:].lower()}{m.group(3)} {rest}"
    return text


def _occasion(text: str) -> str:
    """'FIT TO BE READ AT THE COMMEMORATIONS OF THE APOSTLES.' in ordinary letters."""
    text = text[0].upper() + text[1:].lower()
    for name in ("God", "Apostles", "Hosannas", "Thursday", "Mystery"):
        text = re.sub(rf"\b{name}\b", name, text, flags=re.I)
    return text


def tidy(text: str) -> str:
    text = _SOURCE.sub("", text)
    text = _NOTE.sub(" ", text).strip()
    text = _STARS.sub("* * * ", text)
    text = re.sub(r"\* \* \* (?=[:,.])", "* * *", text)
    text = re.sub(r" *-{2,} *", "—", text)
    text = _quote_marks(text)
    text = re.sub(r"\[([^\[\]]*?) \]", r"[\1]", text)
    return clean_text(text)


def _quote_marks(text: str) -> str:
    """An opening quotation mark typed with a space after it ('saying, " Blessed') set
    against its word, and one typed as two apostrophes ("heaven.''") or twice as one."""
    text = text.replace("''", '"').replace('""', '"')
    return re.sub(r'(^|[\s(—])" (?=[\w\'])', r'\1"', text)


def paragraphs_of(data: dict) -> list:
    """The volume's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it. `read_paragraphs` leaves the join to each adapter."""
    opens = {p["id"] for p in data["passages"] if p.get("continues")}
    out: list = []
    for para in read_paragraphs(data):
        if para.source in opens and out:
            opens.discard(para.source)            # only its first paragraph
            out[-1].text += " " + para.text
        else:
            out.append(para)
    return out


def sections(texts: list[dict] | None = None) -> list[_Section]:
    texts = texts if texts is not None else [read_text(w) for w in WORKS]
    out = [_Section("luke-1", "", fragments=True)]
    chapter = 1

    def opened(section: _Section) -> _Section:
        out.append(section)
        return section

    here = out[0]
    for volume, data in enumerate(texts, 1):
        for para in paragraphs_of(data):
            text = re.sub(r"^\(6:24\) ", "", para.text.strip())
            page = f"{to_roman(volume)}.{para.page}"
            if _DROPPED.match(text):
                continue
            if _SOURCE.match(text) and out[-1].key == "sermon-12":
                here = opened(_Section(f"luke-{chapter}", "", fragments=True))
            head: object = None
            m = _SERMON.match(text)
            verse = verses_of(text)
            if text == _FIRST:
                here, text = opened(_Section("sermon-1", "Sermon I")), ""
            elif text == _LAST_FRAGMENTS:
                here, text = opened(_Section("sermons-154-156", "Sermons CLIV–CLVI",
                                             fragments=True)), ""
            elif text.startswith(_LOST_97_98):
                here = opened(_Section("sermons-97-98", "Sermons XCVII and XCVIII",
                                       verses=[(13, 11), (13, 20)], fragments=True))
                head = EPIGRAPH
            elif m and m.group(1) == "XXIX":     # one leaf of the Syriac, among the fragments
                head = 3
            elif m:
                first, last = from_roman(m.group(1)), m.group(2)
                numbers = f"{first}" + (f"-{from_roman(last)}" if last else "")
                joined = ("" if not last else " and " + last if from_roman(last) == first + 1
                          else "–" + last)
                label = f"Sermon{'s' if last else ''} {m.group(1)}{joined}"
                rest = (m.group(3) or "").strip()
                here = opened(_Section(("sermons-" if last else "sermon-") + numbers, label,
                                       fragments=rest == "(fragments)"))
                text, head = ("", None) if rest == "(fragments)" else (rest, 3)
            elif _FROM_SERMON.match(text):
                head = 3
            elif _OCCASION.match(text) and len(text) < 160:
                head = 3
            elif verse:
                named, printed, words = verse
                # A run of fragments is cut where the Gospel's chapter changes.
                if here.fragments and here.key.startswith("luke-") and named[0][0] != chapter:
                    before = here
                    here = opened(_Section(f"luke-{named[0][0]}", "", fragments=True))
                    while before.paragraphs and before.paragraphs[-1] in before.heads:
                        moved = before.paragraphs.pop()
                        here.paragraphs.insert(0, moved)
                        here.volumes.insert(0, before.volumes.pop())
                        here.pages.insert(0, before.pages.pop())
                        here.heads[moved] = before.heads[moved]
                chapter = named[0][0]
                here.verses += named
                text = f"{printed}. {words}" if words else ""
                head = EPIGRAPH
            elif text.startswith(UNNUMBERED):
                head = EPIGRAPH
            if not text:
                continue
            text = tidy(text) if head else opening_word(tidy(text))
            if head == 3 and _OCCASION.match(text):
                text = _occasion(text)
            if not text or text == "* * *" and here.paragraphs[-1:] == ["* * *"]:
                continue
            if head:
                here.heads[text] = head
            here.paragraphs.append(text)
            here.volumes.append(volume)
            here.pages.append(page)
    before: _Section | None = None
    for s in out:
        if s.label and not s.verses and before is not None:
            s.verses, tail = before.verses, ", continued"
        else:
            tail = ""
        span = f"Luke {span_label(s.verses)}{tail}"
        s.label = (f"{s.label}: {span}" if s.label else span) + (" (fragments)" if s.fragments else "")
        before = s
    whole = [int(n) for s in out for n in re.findall(r"\d+", s.key) if s.key.startswith("sermon-")]
    if whole != sorted(set(whole)) or whole[-1:] != [LAST_SERMON]:
        raise ValueError(f"{TITLE}: the sermons are out of order: {whole}")
    return out


def _pages(section: _Section, first: int, after: int) -> list[str]:
    """The pages a passage's paragraphs open on, and the ones between."""
    volume = to_roman(section.volumes[first])
    opens = [int(p.split(".")[1]) for p, v in zip(section.pages[first:after + 1],
             section.volumes[first:after + 1]) if v == section.volumes[first]]
    return [f"{volume}.{n}" for n in range(min(opens), max(opens) + 1)]


def source_key() -> str:
    return f"{SOURCE}/{SCANS[0]}/{SLUG}"


def build_document(texts: list[dict] | None = None) -> Document:
    texts = texts if texts is not None else [read_text(w) for w in WORKS]
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for section in sections(texts):
        chapter_key = make_anchor(SLUG, section.key)
        pieces = []
        for lo, hi in _volume_runs(section.volumes):
            pieces += [(lo + first, text)
                       for first, text in _pieces(section.paragraphs[lo:hi], section.heads)]
        for n, (anchor, (first, body)) in enumerate(
                zip(piece_anchors(chapter_key, pieces), pieces), 1):
            marks = [mark(a, b, role=EPIGRAPH) if section.heads[body[a:b]] == EPIGRAPH
                     else mark(a, b, level=section.heads[body[a:b]])
                     for a, b in paragraphs(body) if body[a:b] in section.heads]
            passage = Passage(
                content=body,
                reference=piece_reference(f"{TITLE}, {section.label}", None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": _pages(
                    section, first,
                    pieces[n][0] if n < len(pieces) else len(section.paragraphs) - 1)}, marks))
            passages.append(label_passage(
                passage, texts[section.volumes[first] - 1]["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": "Robert Payne Smith's translation from the Syriac (Oxford, 1859), "
                            "Roger Pearse's transcription put back to the print and checked "
                            "against the Internet Archive scans (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCANS[0]}/",
                  "url": f"https://archive.org/details/{SCANS[0]}",
                  "genre": "commentary", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORKS", "build_document", "build_documents", "sections"]
