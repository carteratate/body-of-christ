"""St. Alphonsus Liguori's *Preparation for Death; or, Considerations on the Eternal Maxims*,
read from its 1854 Boston translation ("translated from the Italian by a Catholic
clergyman", eighth edition, Thomas Sweeney; corpus-cleanup 5.6c).

The work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the edition's Internet Archive scan. The title page, the
approbation, the dedication and the contents are outside the pages it reads, and the few
page-foot notes are kept apart by the clean-up (rule G). Every passage carries the
scanned-text label (`ocr.label`).

Liguori's Object of the Work ("OBJECT OF THE WORK." / "NECESSARY TO BE READ.") opens the
book. The book's title over the First Consideration ("ST ALPHONSUS M. LIGUORI'S PREPARATION
FOR DEATH.") is left out. Then come thirty-six Considerations, each "FIRST CONSIDERATION.",
its title in capitals and a Scripture text under it, then three Points ("FIRST POINT."), each
followed by its "Affections and Prayers.": the reader shows "First Consideration" (level 1),
the title in title case (level 2), the Scripture text as an epigraph, and each Point and each
"Affections and Prayers" at level 3. Then "END OF THE PREPARATION FOR DEATH." (left out) and
seven pieces, each its own section headed by its title (`PIECES`): the Protestation of Death
(with its "Prayer to be said every Day for a good Death", level 2), the Preparation for Death,
A Christian in his Last Agony, the Acts to be made at Death, Sighs after the Land of Bliss, On
the Science of the Saints, and the Motives and Affections to be suggested to the Dying, whose
numbered heads ("I. — Affections of Confidence.") are level 2 and a bare "Affections." under
one of them level 3. A section of the
reader is the Object of the Work, a Consideration or one of those pieces.

Quotation marks are printed straight (`"` and `'`) and closed up to the words they enclose by
reading them in order, as Bellarmine's are (`bellarmine_scans`); a row of printed dots marking
an omission is kept as " … ".
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import EPIGRAPH, mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.teresa_scans import _MARKS, MAX_CHARS, _mark, _title  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Alphonsus Liguori"

WORK = "sweeney-liguori-preparation-for-death"
SCAN = "preparationforde00ligu"
SLUG = "preparation-for-death"
TITLE = "Preparation for Death"
YEAR = 1758
GENRE = "treatise"
CONSIDERATIONS = 36
SOURCE_LINE = ("Preparation for Death; or, Considerations on the Eternal Maxims, by St. Alphonsus "
               "M. Liguori, translated from the Italian by a Catholic clergyman, 8th edition "
               "(Boston: Thomas Sweeney, 1854), Internet Archive scan, OCR checked against the "
               "page images (1.2f)")

_ORDINALS = ["FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH",
             "NINTH", "TENTH", "ELEVENTH", "TWELFTH", "THIRTEENTH", "FOURTEENTH", "FIFTEENTH",
             "SIXTEENTH", "SEVENTEENTH", "EIGHTEENTH", "NINETEENTH", "TWENTIETH"]


def ordinal(word: str) -> int | None:
    """1 for "FIRST", 36 for "THIRTY-SIXTH"; None for anything else."""
    word = word.upper()
    if word in _ORDINALS:
        return _ORDINALS.index(word) + 1
    for tens, base in (("TWENTY-", 20), ("THIRTY-", 30)):
        if word.startswith(tens) and word[len(tens):] in _ORDINALS[:9]:
            return base + _ORDINALS.index(word[len(tens):]) + 1
    if word == "THIRTIETH":
        return 30
    return None


_OBJECT = re.compile(r"^OBJECT OF THE WORK\.?$")
_OBJECT_SUB = re.compile(r"^NECESSARY TO BE READ\.?$")
_BOOK_TITLE = re.compile(r"^ST\.? ALPHONSUS M\. LIGUORI[’']S PREPARATION FOR DEATH\.?$")
_CONSIDERATION = re.compile(r"^([A-Z-]+) CONSIDERATION\.?$")
_POINT = re.compile(r"^(FIRST|SECOND|THIRD) POINT\.?$")
_AFFECTIONS = re.compile(r"^Affections(?: and Prayers)?\.?$")
# The close of the Considerations ("END OF THE PREPARATION FOR DEATH."), left out.
_END = re.compile(r"^END OF THE PREPARATION FOR DEATH\.?$")
# The pieces printed after the Considerations, each a section of its own.
PIECES = {
    "PROTESTATION OF DEATH": "protestation-of-death",
    "PREPARATION FOR DEATH": "preparation-for-death",
    "A CHRISTIAN IN HIS LAST AGONY ADDRESSING JESUS ON THE CROSS": "last-agony",
    "ACTS TO BE MADE AT DEATH": "acts-at-death",
    "SIGHS AFTER THE LAND OF BLISS": "sighs-after-bliss",
    "ON THE SCIENCE OF THE SAINTS": "science-of-the-saints",
    "MOTIVES AND AFFECTIONS TO BE SUGGESTED TO THE DYING": "motives-for-the-dying",
}
# Inside a piece: an italic sub-head ("Prayer to be said every Day for a good Death.") and
# the numbered heads of the Motives ("I. — Affections of Confidence.").
_PRAYER_HEAD = re.compile(r"^Prayer to be said every Day for a good Death\.?$")
_NUMBERED = re.compile(r"^([IVX]+)\.\s*—\s*(.+?)\.?$")
# The italic line under the Motives' title, naming where they are taken from.
_TAKEN_FROM = re.compile(r"^Taken from St\. Liguori[’']s Instructions")

# A note call: a mark (*, †) set after a word, which `_MARKS` takes off; a section sign
# ("parol. i. § 6.") is the text's own.
_CALL_MARKS = re.compile(_MARKS.pattern.replace("§", ""))


def strip_calls(text: str) -> str:
    return re.sub(r"[ ]{2,}", " ", _CALL_MARKS.sub(_mark, text)).strip()


def _close_marks(text: str, quote: str) -> str:
    """One kind of quotation mark closed up to the words it encloses, read in order through
    the paragraph (as `bellarmine_scans._close_marks`): a mark glued to the word after it (or
    after a dash or bracket) opens; one glued to the word before it (or before a dash or
    closing bracket), or standing before a stop, closes; a mark inside a word is an
    apostrophe. A mark set off by spaces on both sides opens after a colon or when no
    quotation is open, and otherwise closes."""
    out: list[str] = []
    open_ = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch != quote:
            out.append(ch)
            i += 1
            continue
        before = text[i - 1] if i else " "
        after = text[i + 1] if i + 1 < len(text) else " "
        # A mark of the other kind beside it counts as a space ('utter.'" , ' "eye').
        other = "'" if quote == '"' else '"'
        loose_before = before in " —([" + other or i == 0
        loose_after = after in " —)" + other or i + 1 == len(text)
        if not loose_before and not loose_after:
            opens = None
        elif loose_before and not loose_after:
            opens = after not in ",.;:?!)"
        elif not loose_before:
            opens = False
        else:
            prev = "".join(out).rstrip(" ")[-1:]
            nxt = text[i + 1:].lstrip(" ")[:1]
            opens = ((prev == ":" and (not open_ or not nxt.islower())) or not open_
                     or (prev in ",;" and nxt.isupper()))
        if opens is None:
            out.append(ch)
        elif opens:
            out.append(ch)
            while i + 1 < len(text) and text[i + 1] == " ":
                i += 1
            open_ = True
        else:
            if before == " ":
                while out and out[-1] == " ":
                    out.pop()
            out.append(ch)
            open_ = False
        i += 1
    return "".join(out)


def _close_up(text: str) -> str:
    text = re.sub(r"[ ]*—[ ]*", " — ", text)
    return _close_marks(_close_marks(text, '"'), "'")


# A printed row of dots marking words left out ("die; .... but"), kept as an ellipsis: the
# text cleaner would take a long run of dots for a leader and drop it.
_OMISSION = re.compile(r"[ ]*\.{4,}[ ]*")


def _text(para_text: str) -> str:
    return _close_up(strip_calls(_OMISSION.sub(" … ", para_text)))


@dataclass
class _Para:
    text: str
    pages: list[str]
    source: str
    also: list[str] = field(default_factory=list)

    def from_passage(self, passage_id: str) -> bool:
        return passage_id == self.source or passage_id in self.also


@dataclass
class _Section:
    key: str
    label: str
    short: str
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[str, int | str] = field(default_factory=dict)
    pages: list[str] = field(default_factory=list)

    def add(self, para: _Para, text: str, level: int | str | None = None) -> None:
        self.paragraphs.append(text)
        if level:
            self.heads[text] = level
        for page in para.pages:
            if page and page not in self.pages:
                self.pages.append(page)


# Words the printer broke at a real hyphen across two passages, kept hyphenated.
_HYPHENATED: frozenset[str] = frozenset()


def _join(paragraph: str, rest: str) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke
    across them is joined whole."""
    if (re.search(r"[a-z]-$", paragraph) and rest[:1].islower()
            or re.search(r"[A-Z]-$", paragraph) and rest[:2].isupper()):
        word = (re.search(r"[A-Za-z]+-$", paragraph).group().lower()
                + re.match(r"[A-Za-z]+", rest).group().lower())
        if word in _HYPHENATED:
            return paragraph + rest
        return paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(data: dict) -> list[_Para]:
    """The work's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it. A passage left empty has none."""
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not q:
                continue
            if k == 0 and p.get("continues") and out:
                out[-1].text = _join(out[-1].text, q)
                out[-1].also.append(p["id"])
                out[-1].pages += [pg for pg in p["pages"] if pg not in out[-1].pages]
                continue
            out.append(_Para(q, list(p["pages"]), p["id"]))
    return out


def _is_scripture(text: str) -> bool:
    """A Scripture text under a Consideration's title: a quotation and its reference
    (`"Dust thou art …" — Gen. iii. 19.`)."""
    return text[:1] in "\"'" and " — " in text and len(text) < 600


def sections(data: dict, trace: list[tuple[_Para, str, str]] | None = None,
             considerations: int = CONSIDERATIONS) -> list[_Section]:
    """The Object of the Work and the Considerations, in order. `trace`, where given, gets
    each paragraph as the build sets it: (the paragraph read, its text, its role)."""
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[_Section] = []
    number = 0
    point = 0
    k = 0
    while k < len(paras):
        para = paras[k]
        plain = strip_calls(para.text)
        if _OBJECT.match(plain) and not out:
            section = _Section("object-of-the-work", "Object of the Work", "Object of the Work")
            out.append(section)
            section.add(para, "Object of the Work", 1)
            trace.append((para, "Object of the Work", "heading"))
        elif _OBJECT_SUB.match(plain) and len(out) == 1 and number == 0:
            out[-1].add(para, "Necessary to Be Read", 2)
            trace.append((para, "Necessary to Be Read", "heading"))
        elif _BOOK_TITLE.match(plain) and number == 0:
            trace.append((para, para.text, "dropped"))
        elif (m := _CONSIDERATION.match(plain)) and ordinal(m.group(1)) is not None:
            if ordinal(m.group(1)) != number + 1 or k + 1 >= len(paras):
                raise ValueError(f"{TITLE}: {plain!r} after consideration {number}")
            number += 1
            point = 0
            raw = _text(paras[k + 1].text)
            title = (_title(raw) if raw.isupper() else raw).rstrip(".")
            where = f"{_title(m.group(1).lower())} Consideration"
            section = _Section(f"consideration-{number}", f"{where}: {title}", where)
            out.append(section)
            section.add(para, where, 1)
            section.add(paras[k + 1], title, 2)
            trace += [(para, where, "heading"), (paras[k + 1], title, "heading")]
            k += 1
            while k + 1 < len(paras) and _is_scripture(_text(paras[k + 1].text)):
                k += 1
                text = _text(paras[k].text)
                section.add(paras[k], text, EPIGRAPH)
                trace.append((paras[k], text, "epigraph"))
        elif (m := _POINT.match(plain)) and number:
            if ordinal(m.group(1)) != point + 1:
                raise ValueError(f"{TITLE}: {plain!r} after consideration {number}, "
                                 f"point {point}")
            point += 1
            text = f"{_title(m.group(1).lower())} Point"
            out[-1].add(para, text, 3)
            trace.append((para, text, "heading"))
        elif number == considerations and _END.match(plain):
            trace.append((para, para.text, "dropped"))
        elif number == considerations and (slug := PIECES.get(plain.rstrip("."))):
            label = _title(plain.rstrip("."))
            section = _Section(slug, label, label)
            out.append(section)
            section.add(para, label, 1)
            trace.append((para, label, "heading"))
        elif number == considerations and out[-1].key in PIECES.values() and (
                _PRAYER_HEAD.match(plain) or _NUMBERED.match(plain)):
            text = plain.rstrip(".")
            if m := _NUMBERED.match(plain):
                text = f"{m.group(1)}. {m.group(2)}"
            out[-1].add(para, text, 2)
            trace.append((para, text, "heading"))
        elif number == considerations and _TAKEN_FROM.match(plain):
            text = _text(para.text)
            out[-1].add(para, text, EPIGRAPH)
            trace.append((para, text, "epigraph"))
        elif _AFFECTIONS.match(plain) and number:
            text = plain.rstrip(".")
            out[-1].add(para, text, 3)
            trace.append((para, text, "heading"))
        else:
            if not out:
                raise ValueError(f"{TITLE}: text before the Object of the Work: "
                                 f"{para.text[:60]!r}")
            text = _text(para.text)
            out[-1].add(para, text)
            trace.append((para, text, "text"))
        k += 1
    if number != considerations:
        raise ValueError(f"{TITLE}: {number} considerations, the book has {considerations}")
    if empty := [s.key for s in out if all(q in s.heads for q in s.paragraphs)]:
        raise ValueError(f"{TITLE}: sections with no text: {empty}")
    return out


def _pieces(paragraphs: list[str], heads: frozenset[str]) -> list[tuple[int, str]]:
    """Paragraphs packed up to `MAX_CHARS`, a longer one cut on its own; headings never stand
    alone: those ending a piece go on with the text under them."""
    out: list[tuple[int, str]] = []
    current: list[str] = []
    first = 0
    for i, para in enumerate(paragraphs):
        if current and len("\n\n".join(current + [para])) > MAX_CHARS:
            held = []
            while current and current[-1] in heads:
                held.insert(0, current.pop())
            if current:
                out.append((first, "\n\n".join(current)))
            current, first = held, i - len(held)
        if not current:
            first = i
        current.append(para)
    if current:
        out.append((first, "\n\n".join(current)))
    pieces: list[tuple[int, str]] = []
    for first, text in out:
        pieces += [(first, t) for t in split_display_passage(text, MAX_CHARS)]
    return pieces


def source_key() -> str:
    return f"theologians/{SCAN}/{SLUG}"


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, section.key)
        heads = {clean_text(t).strip(): v for t, v in section.heads.items()}
        pieces = _pieces(section.paragraphs, frozenset(section.heads))
        label = clip_label(section.label)
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            # A level-1 heading that is its section's label (the Object of the Work, the
            # pieces after the Considerations) says so (H8).
            marks = [mark(a, b, role=EPIGRAPH) if heads[content[a:b]] == EPIGRAPH
                     else mark(a, b, level=heads[content[a:b]],
                               chapter_title=(heads[content[a:b]] == 1
                                              and content[a:b] == section.label))
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{TITLE}, {section.short}", None, None, k,
                                          len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": SOURCE_LINE, "source_key": source_key(),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": GENRE, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    trace: list[tuple[_Para, str, str]] = []
    sections(data, trace)
    return [(clean_text(text), role) for para, text, role in trace
            if para.from_passage(passage_id)]


def build_documents() -> list[Document]:
    return [build_document()]
