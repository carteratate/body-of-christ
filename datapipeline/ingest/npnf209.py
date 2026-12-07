"""NPNF2-09 (1899): Hilary of Poitiers and John of Damascus (5.6a part 2).

Hilary's De Synodis and the twelve books of De Trinitate are cut into their numbered
sections ("1.", "2.", …), each a chapter of the reader ("Section 4", "Book I, Section 4");
the section the text opens with unnumbered is the first. The homilies on the Psalms are a
chapter each. John of Damascus's Exposition of the Orthodox Faith keeps its chapter divs,
labelled from their head lines ("Chapter I.—That the Deity is incomprehensible…"). The
editors' introductions and Lequien's prologue are separate divs and are not read.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from ingest.common import direct_blocks

FILE = "npnf209.xml"

# The works cut into sections, by div: the book their labels name, if any.
SECTIONED = {"ii.iv.ii": None,
             **{f"ii.v.ii.{r}": f"Book {r.upper()}"
                for r in ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
                          "xi", "xii")}}

# Head lines: rule lines, "Book I.", "Psalm I.", "Chapter I.—…" (the label says them).
_LINE = re.compile(r"^(?:Book [IVXL]+\.|Psalm [IVXLC]+\.|Chapter [IVXLC]+\.?\s*—.*|"
                   r"An Exact Exposition of the Orthodox Faith\.|De Synodis.*|De Trinitate.*|"
                   r"[—_\-\s]+)$")
_LINE_CLASSES = frozenset({"c2", "c5", "c17", "c26", "c33", "c36", "c38"})
_NUMBERED = re.compile(r"^(\d+)\.\s?")
_CHAPTER = re.compile(r"^Chapter ([IVXLC]+)\.?\s*—\s*(.*?)\.?$")


@dataclass
class Head:
    number: str | None
    title: str
    lines: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    headings: list = field(default_factory=list)    # (paragraph, level), kept and marked


HEADS: dict[str, Head] = {}


def _texts(e):
    if e.tag == "note":
        return
    if e.text:
        yield e.text
    for c in e:
        yield from _texts(c)
        if c.tail:
            yield c.tail


def _text(block) -> str:
    return " ".join("".join(_texts(block)).split())


def _is_line(block) -> bool:
    return block.get("class") in _LINE_CLASSES or bool(_LINE.match(_text(block)))


def _chapter_div(elem, first_id: str) -> Element:
    blocks = list(elem)
    at = [b.get("id") for b in blocks].index(first_id)
    div = Element(elem.tag, {"id": f"{elem.get('id')}/s-{first_id.rsplit('-', 1)[1]}"})
    for b in blocks[at:]:
        elem.remove(b)
        div.append(b)
    return div


def prepare(root, parent_map) -> None:
    """Cut each sectioned work at its numbered paragraphs and record every chapter's head."""
    HEADS.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    for div_id, book in SECTIONED.items():
        elem = divs[div_id]
        blocks = [b for b in direct_blocks(elem) if _text(b)]
        cuts, last = [], None
        for b in blocks:
            m = _NUMBERED.match(_text(b))
            if not m or _is_line(b):
                continue
            number = int(m.group(1))
            if last is None or last < number <= last + 3:
                cuts.append((b, number))
                last = number
        if not cuts:
            raise ValueError(f"{div_id}: no numbered section")
        body_before = [b for b in blocks[:blocks.index(cuts[0][0])] if not _is_line(b)]
        chapters = []
        for b, n in reversed(cuts):
            chapter = _chapter_div(elem, b.get("id"))
            parent_map[chapter] = elem
            chapters.insert(0, (chapter, n))
        if body_before:
            # The section the text opens with unnumbered (De Synodis's address and §1).
            first = Element(elem.tag, {"id": f"{div_id}/s-open"})
            for b in list(elem):
                elem.remove(b)
                first.append(b)
            parent_map[first] = elem
            chapters.insert(0, (first, cuts[0][1] - 1))
        else:
            head_blocks = list(elem)
            for b in reversed(head_blocks):
                elem.remove(b)
                chapters[0][0].insert(0, b)
        for chapter, n in chapters:
            elem.append(chapter)
            label = f"Section {n}" if book is None else f"{book}, Section {n}"
            own = [b for b in direct_blocks(chapter) if _text(b) and _is_line(b)]
            HEADS[chapter.get("id")] = Head(label, "", own)
    PARTS.clear()
    CONTINUES.clear()
    RUNS.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    # The transcription loses a space at the italics: after "Blasphemia" in Hilary's
    # caption over it, and before "Thou hast made" in De Trinitate III 22.
    for pid, start in ((f"{_SYN}-p17", "composed"), ("ii.v.ii.iii-p37", "Thou hast made")):
        for i in divs[pid].iter("i"):
            if (i.text or "").startswith(start):
                i.text = " " + i.text
    for q in QUOTES:
        # The work's paragraphs in reading order, wherever its sections now hold them.
        ids = [b.get("id") for e in root.iter() if e.tag.startswith("div")
               for b in direct_blocks(e) if (b.get("id") or "").startswith(f"{q.div}-p")]
        run = ids[ids.index(f"{q.div}-{q.first}"):ids.index(f"{q.div}-{q.last}") + 1]
        # A run that crosses a section's start is cut section by section.
        groups = []
        for pid in run:
            holder = _holder(divs, pid)
            if groups and groups[-1][0] == holder:
                groups[-1][1].append(pid)
            else:
                groups.append((holder, [pid]))
        first = None
        for k, (_, part) in enumerate(groups):
            title = q.title if k == 0 else f"{q.title}, continued"
            first = _cut_quote(Quote(q.div, part[0].rsplit("-", 1)[1], part[-1].rsplit("-", 1)[1],
                             q.writer, title, q.rejected, q.year, q.date,
                             q.caption if k == 0 else None, q.note), divs, parent_map,
                               first)

    # A section that is all cut text (De Synodis 34, the Philippopolis creed) joins the
    # section before it, so the cut stands inside a chapter that has text.
    for div_id in [k for k in HEADS if k.startswith(f"{_SYN}/")]:
        elem = divs.get(div_id)
        if elem is None:
            continue
        text = [b for b in direct_blocks(elem) if _text(b)]
        if text and all(b.get("id") in CUT for b in text):
            parent = parent_map[elem]
            kids = list(parent)
            before = kids[kids.index(elem) - 1]
            for b in list(elem):
                elem.remove(b)
                before.append(b)
                if b in HEADS[div_id].lines:
                    HEADS[before.get("id")].lines.append(b)
            parent.remove(elem)
            del HEADS[div_id]


def _holder(divs, pid):
    return next(e.get("id") for e in divs.values() if any(b.get("id") == pid for b in list(e)))


def _cut_quote(q: "Quote", divs, parent_map, run: str | None = None) -> str:
    """Make a quoted run a chapter div of its own, after the part of its section before it,
    with the rest of the section after it in a continuation div. A caption over the run
    (Hilary's "A copy of the creed …") opens it, kept as its heading. `run` is the
    first piece of a quotation cut across sections, whose work this piece continues;
    the piece's id is returned."""
    first_id, last_id = f"{q.div}-{q.first}", f"{q.div}-{q.last}"
    cid = _holder(divs, first_id)
    container = divs[cid]
    head = HEADS.get(cid) or head_of(container)
    HEADS[cid] = head
    blocks = list(container)
    ids = [b.get("id") for b in blocks]
    start, end = ids.index(first_id), ids.index(last_id)
    caption = None
    if q.caption:
        caption = divs[_holder(divs, f"{q.div}-{q.caption}")]
        caption = next(b for b in caption if b.get("id") == f"{q.div}-{q.caption}")
    opens = not any(_text(b) for b in blocks[:start] if b not in head.lines)
    piece = container if opens else Element(container.tag, {"id": f"{cid}/q-{q.first}"})
    rest = Element(container.tag, {"id": f"{cid}/after-{q.last}"})
    if not opens:
        for b in blocks[start:end + 1]:
            container.remove(b)
            piece.append(b)
    for b in blocks[end + 1:]:
        container.remove(b)
        rest.append(b)
    if caption is not None:
        for e in divs.values():
            if caption in list(e):
                e.remove(caption)
                break
        for h in HEADS.values():
            if caption in h.lines:
                h.lines.remove(caption)
        piece.insert(0, caption)
    parent = parent_map[container]
    at = list(parent).index(container)
    if not opens:
        parent.insert(at + 1, piece)
        parent_map[piece] = parent
        at += 1
    HEADS[piece.get("id")] = Head(head.number if opens else None, q.title,
                                  headings=[(caption, 3)] if caption is not None else [])
    PARTS[piece.get("id")] = q
    RUNS[piece.get("id")] = run or piece.get("id")
    CONTINUES[piece.get("id")] = CONTINUES.get(cid, cid)
    if any(_text(b) for b in rest):
        parent.insert(at + 1, rest)
        parent_map[rest] = parent
        origin = CONTINUES.get(cid, cid)
        CONTINUES[rest.get("id")] = origin
        n = sum(1 for k, v in CONTINUES.items() if v == origin and k not in PARTS)
        again = "continued" if n == 1 else f"continued ({n})"
        HEADS[rest.get("id")] = Head(f"{HEADS[origin].number}, {again}", "")
        divs[rest.get("id")] = rest
    divs[piece.get("id")] = piece
    return run or piece.get("id")


def head(elem) -> Head:
    """A chapter's head: a section `prepare` cut, a homily, or a chapter of the Exposition."""
    if elem.get("id") in HEADS:
        return HEADS[elem.get("id")]
    return head_of(elem)


def head_of(elem) -> Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines = [b for b in blocks if _is_line(b)]
    # The homilies' titles print both psalm numbers with stops: "Psalm LIII. (LIV.)".
    title = re.sub(r"\.(?=\s*\(|\))", "",
                   " ".join((elem.get("title") or "").split()).rstrip(" ."))
    # The Exposition numbers its chapters afresh in each book: the label names the book.
    book = re.match(r"^iii\.iv\.([ivx]+)\.", elem.get("id") or "")
    for b in lines:
        m = _CHAPTER.match(_text(b))
        if m:
            number = f"Chapter {m.group(1)}"
            if book:
                number = f"Book {book.group(1).upper()}, {number}"
            # A heading inside the chapter (III, 8's "In reply to those who ask whether the
            # two natures…") is the Exposition's own: kept and marked.
            inner = [x for x in lines if x is not b and x.get("class") == "c33"
                     and not _CHAPTER.match(_text(x))]
            return Head(number, m.group(2).rstrip(" ."), [x for x in lines if x not in inner],
                        headings=[(x, 2) for x in inner])
    return Head(None, title, lines)


# ------------------------------------------------------------------ quoted documents

@dataclass(frozen=True)
class Quote:
    """A run of whole paragraphs of another writer's words Hilary quotes (first to last,
    ids without the div's prefix), credited to `writer` under `title`, dated `year`
    (`date` as shown). `rejected` is the label of words he quotes to condemn them (the
    Blasphemy of Sirmium, Arius's letter); the creeds he quotes and defends are credited to
    their councils without it (Carter, 6 Dec 2026). A paragraph counts when it is mostly
    the writer's words. `caption` is Hilary's line over the run, which becomes its head."""
    div: str
    first: str
    last: str
    writer: str
    title: str
    rejected: str | None = None
    year: int | None = None
    date: str | None = None
    caption: str | None = None
    note: str | None = None


# The creeds Hilary quotes and defends that the Church did not adopt (Carter, 6 Dec 2026).
DEFENDED = "Quoted and defended by Hilary; not a creed the Church adopted."
_SYN = "ii.iv.ii"
_ANCYRA = ("Council of Ancyra (358)", 358, "358")
_SIRMIUM = ("Council of Sirmium (351)", 351, "351")
_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII",
          "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII", "XXIV",
          "XXV", "XXVI", "XXVII")
_BLASPHEMY = "The Blasphemy of Sirmium, which Hilary condemns"
_ARIUS = "Arius's teaching, which Hilary condemns"
# De Synodis's anathemas of Ancyra, each followed by Hilary's comment (§§12 to 25), and the
# anathemas of Sirmium (351) he quotes again one by one with his comment (§§39 to 61).
_ANCYRA_ANATHEMAS = ("p26", "p28", "p32", "p34", "p37", "p41", "p46", "p48", "p51", "p55",
                     "p58", "p60")
_SIRMIUM_AGAIN = ("p124", "p126", "p127", "p129", "p131", "p133", "p135", "p137", "p139",
                  "p141", "p143", "p146", "p149", "p151", "p153", "p155", "p158", "p161",
                  "p163", "p165", "p168", "p170", "p172", "p175", "p177", "p179", "p181")

QUOTES = (
    Quote(_SYN, "p18", "p21", "Synod of Sirmium (357)", "The Blasphemy of Sirmium",
          rejected=_BLASPHEMY, year=357, date="357", caption="p17"),
    *(Quote(_SYN, p, p, _ANCYRA[0], f"Anathema {_ROMAN[k]} of the Council of Ancyra",
            year=_ANCYRA[1], date=_ANCYRA[2], note=DEFENDED) for k, p in enumerate(_ANCYRA_ANATHEMAS)),
    Quote(_SYN, "p67", "p73", "Council of Antioch (341)", "The Creed of the Dedication "
          "Council of Antioch", year=341, date="341", caption="p65", note=DEFENDED),
    Quote(_SYN, "p88", "p122", _SIRMIUM[0], "The Creed of Sirmium against Photinus",
          year=_SIRMIUM[1], date=_SIRMIUM[2], caption="p87", note=DEFENDED),
    *(Quote(_SYN, p, p, _SIRMIUM[0], f"Anathema {_ROMAN[k]} of Sirmium, again",
            year=_SIRMIUM[1], date=_SIRMIUM[2], note=DEFENDED) for k, p in enumerate(_SIRMIUM_AGAIN)),
    Quote(_SYN, "p218", "p221", "Council of Nicaea (325)", "The Creed of Nicaea",
          year=325, date="325"),
    # De Trinitate IV 12 and 13, and VI 5 and 6: Arius's letter to Alexander.
    Quote("ii.v.ii.iv", "p44", "p46", "Arius", "Arius's letter to Alexander",
          rejected=_ARIUS, year=320, date="c. 320"),
    Quote("ii.v.ii.vi", "p8", "p9", "Arius", "Arius's letter to Alexander, again",
          rejected=_ARIUS, year=320, date="c. 320"),
)
# The creed of the Eastern bishops at Philippopolis (343), with Hilary's caption over it,
# cut under rule A: the Council of Sardica condemned their leaders by name, and Hilary quotes
# it in his support (Carter, 6 Dec 2026). His comment on it (§§35 to 37) stays.
CUT = frozenset({f"{_SYN}-p{n}" for n in range(77, 84)})

# The quoted runs made chapters, by chapter div id; and the section each was cut from.
PARTS: dict[str, Quote] = {}
CONTINUES: dict[str, str] = {}
# Each piece's first piece: a quotation cut across sections is one work (Carter: one work
# per creed).
RUNS: dict[str, str] = {}
