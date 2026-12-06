"""NPNF2-06 (Fremantle, 1893): Jerome's letters, treatises and prefaces (5.6a part 2).

Fremantle opens every letter, treatise and preface with his own summary of it, and for many
letters and prefaces gives only that summary ("An explanation of the ten names given to
God…"): those hold no text of Jerome's and are not read (rule G). In the rest, his
paragraphs before the text are cut as editor's notes; a salutation ("Jerome to the most
blessed pope Theophilus.") is the letter's own and opens its text. The treatises are cut
into their numbered chapters ("1.", "2.", …), each a chapter of the reader.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from ingest.common import direct_blocks

FILE = "npnf206.xml"

# Letters whose only text is Fremantle's summary of a letter the volume does not translate
# (or, Letter XCII, his epitome of it), by div.
SUMMARY_ONLY = frozenset({
    "v.XVIII", "v.XIX", "v.XX", "v.XXI", "v.XXV", "v.XXVI", "v.XXVIII", "v.XXIX",
    "v.XXX", "v.XXXIV", "v.XXXVI", "v.XXXVII", "v.LVI", "v.LIX", "v.LXIV", "v.LXV",
    "v.LXVII", "v.LXXII", "v.LXXIII", "v.LXXIV", "v.LXXVIII", "v.XCIII", "v.XCIV",
    "v.XCVI", "v.XCVIII", "v.C", "v.CI", "v.CII", "v.CIII", "v.CIV", "v.CV", "v.CVI",
    "v.CX", "v.CXI", "v.CXII", "v.CXV", "v.CXVI", "v.CXIX", "v.CXX", "v.CXXI",
    "v.CXXIX", "v.CXXXI", "v.CXXXII", "v.CXXXIV", "v.CXL", "v.CXLI", "v.CXLII",
    "v.CXLIII", "v.CXLVIII", "v.CXLIX", "v.CL", "v.XCII"})

# The paragraph each translated letter's own text opens with, by div ("p5" is "<div>-p5");
# what stands before it, other than the title line, is Fremantle's (checked by hand, 5 Dec
# 2026). A letter not listed opens at its first paragraph after the summary.
TEXT_STARTS = {
    "v.I": "p5", "v.II": "p3", "v.III": "p4", "v.IV": "p3", "v.V": "p3", "v.VI": "p3",
    "v.VII": "p4", "v.VIII": "p3", "v.IX": "p3", "v.X": "p4", "v.XI": "p3", "v.XII":
    "p3", "v.XIII": "p3", "v.XIV": "p5", "v.XV": "p3", "v.XVI": "p3", "v.XVII": "p3",
    "v.XXII": "p3", "v.XXIII": "p3", "v.XXIV": "p3", "v.XXVII": "p3", "v.XXXI": "p3",
    "v.XXXII": "p3", "v.XXXIII": "p3", "v.XXXV": "p3", "v.XXXVIII": "p3", "v.XXXIX":
    "p3", "v.XL": "p3", "v.XLI": "p4", "v.XLII": "p4", "v.XLIII": "p3", "v.XLIV": "p3",
    "v.XLV": "p3", "v.XLVI": "p3", "v.XLVII": "p4", "v.XLVIII": "p3", "v.XLIX": "p3",
    "v.L": "p3", "v.LI": "p5", "v.LII": "p3", "v.LIII": "p3", "v.LIV": "p3", "v.LV":
    "p3", "v.LVII": "p4", "v.LVIII": "p3", "v.LX": "p3", "v.LXI": "p3", "v.LXII": "p3",
    "v.LXIII": "p3", "v.LXVI": "p3", "v.LXVIII": "p3", "v.LXIX": "p3", "v.LXX": "p3",
    "v.LXXI": "p4", "v.LXXV": "p3", "v.LXXVI": "p3", "v.LXXVII": "p3", "v.LXXIX": "p3",
    "v.LXXX": "p3", "v.LXXXI": "p3", "v.LXXXII": "p3", "v.LXXXIII": "p3", "v.LXXXIV":
    "p3", "v.LXXXV": "p3", "v.LXXXVI": "p3", "v.LXXXVII": "p3", "v.LXXXVIII": "p3",
    "v.LXXXIX": "p3", "v.XC": "p3", "v.XCI": "p3", "v.XCV": "p3", "v.XCVII": "p3",
    "v.XCIX": "p3", "v.CVII": "p3", "v.CVIII": "p3", "v.CIX": "p4", "v.CXIII": "p3",
    "v.CXIV": "p3", "v.CXVII": "p6", "v.CXVIII": "p3", "v.CXXII": "p3", "v.CXXIII":
    "p3", "v.CXXIV": "p3", "v.CXXV": "p3", "v.CXXVI": "p3", "v.CXXVII": "p3",
    "v.CXXVIII": "p3", "v.CXXX": "p3", "v.CXXXIII": "p3", "v.CXXXV": "p3", "v.CXXXVI":
    "p3", "v.CXXXVII": "p3", "v.CXXXVIII": "p3", "v.CXXXIX": "p3", "v.CXLIV": "p3",
    "v.CXLV": "p3", "v.CXLVI": "p4", "v.CXLVII": "p3"}

# The treatises, by div, cut into chapters at their numbered paragraphs; a book's chapters
# are labelled with the book.
TREATISES = ("vi.i", "vi.ii", "vi.iii", "vi.iv", "vi.v", "vi.vi.I", "vi.vi.II", "vi.vii",
             "vi.viii", "vi.ix.i", "vi.ix.I_1", "vi.ix.II", "vi.ix.III")
# Where a treatise's own text starts, where Fremantle's analysis before it is numbered too
# (his list of Scripture references over Book II of the Dialogue Against the Pelagians).
TREATISE_STARTS = {"vi.v": "p12", "vi.vi.I": "p10", "vi.ix.II": "p37"}
BOOKS = {"vi.vi.I": "Book I", "vi.vi.II": "Book II", "vi.ix.i": "Prologue",
         "vi.ix.I_1": "Book I", "vi.ix.II": "Book II", "vi.ix.III": "Book III"}

# Title lines, rule lines and the "Book I." / "Prologue." / "Introduction." lines: the label
# says them.
_LINE = re.compile(r"^(?:Letter [CLXVI]+\..*|Book [IVX]+\.?|Prologue\.|Introduction\.|"
                   r"Treatises\.|The Letters of St\. Jerome\.|[—_\-\s]+)$")
_LINE_CLASSES = frozenset({"c2", "c15", "c20", "c26", "c30", "c32", "c37", "c44", "c46",
                           "c47"})
_NUMBERED = re.compile(r"^(\d+)\.\s?")


@dataclass
class Head:
    """What a chapter prints over its text: lines (dropped; the label says them) and
    Fremantle's notes (dropped, rule G), and its label."""
    number: str | None
    title: str
    lines: list = field(default_factory=list)
    notes: list = field(default_factory=list)


HEADS: dict[str, Head] = {}


def _text(block) -> str:
    return " ".join("".join(t for t in _texts(block)).split())


def _texts(e):
    if e.tag == "note":
        return
    if e.text:
        yield e.text
    for c in e:
        yield from _texts(c)
        if c.tail:
            yield c.tail


def _is_line(block) -> bool:
    return (block.get("class") in _LINE_CLASSES or bool(_LINE.match(_text(block)))
            or block.get("id") in LINES)


def _split_head(blocks, start) -> tuple[list, list]:
    """The lines and Fremantle's notes among `blocks` before index `start`."""
    lines = [b for b in blocks[:start] if _is_line(b)]
    return lines, [b for b in blocks[:start] if not _is_line(b)]


def letter_head(elem) -> Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    first = TEXT_STARTS.get(elem.get("id"))
    ids = [b.get("id") for b in blocks]
    if first is not None:
        start = ids.index(f"{elem.get('id')}-{first}")
    else:
        # The first paragraph after the title lines and the summary.
        start = next(k for k, b in enumerate(blocks) if not _is_line(b)) + 1
    lines, notes = _split_head(blocks, start)
    lines += [b for b in blocks[start:] if b.get("id") in LINES]
    title = " ".join((elem.get("title") or "").split()).rstrip(" .")
    return Head(f"Letter {elem.get('n')}", title, lines, notes)


def _chapter_div(elem, first_id: str) -> Element:
    """A chapter div holding `elem`'s paragraphs from `first_id` on."""
    blocks = list(elem)
    at = [b.get("id") for b in blocks].index(first_id)
    div = Element(elem.tag, {"id": f"{elem.get('id')}/ch-{first_id.rsplit('-', 1)[1]}"})
    for b in blocks[at:]:
        elem.remove(b)
        div.append(b)
    return div


def prepare(root, parent_map) -> None:
    """Cut each treatise (or book) into its numbered chapters, each a chapter div inside it,
    and record every chapter's head in HEADS."""
    HEADS.clear()
    PARTS.clear()
    CONTINUES.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    editor = _editor_ids(divs)
    # Each quoted run's paragraphs, in the order printed, before any cutting.
    runs = []
    for q in QUOTES:
        ids = [b.get("id") for b in direct_blocks(divs[q.div])]
        runs.append((q, ids[ids.index(f"{q.div}-{q.first}"):ids.index(f"{q.div}-{q.last}") + 1]))
    for div_id in TREATISES:
        elem = divs[div_id]
        blocks = [b for b in direct_blocks(elem) if _text(b)]
        cuts, last = [], None
        first = TREATISE_STARTS.get(div_id)
        begun = first is None
        for b in blocks:
            begun = begun or b.get("id") == f"{div_id}-{first}"
            if b.get("id") in EXTRA_CHAPTERS:
                cuts.append((b, EXTRA_CHAPTERS[b.get("id")]))
                last = EXTRA_CHAPTERS[b.get("id")]
                continue
            m = _NUMBERED.match(_text(b))
            if not (begun and m) or b.get("id") in editor:
                continue
            # The next chapter's number, allowing the edition's gaps (the Luciferians skip
            # 3 and 4); a number in the text that is not (a verse cited at the head of a
            # paragraph) is not a chapter.
            number = int(m.group(1))
            if last is None or last < number <= last + 3:
                cuts.append((b, number))
                last = number
        if not cuts:
            raise ValueError(f"{div_id}: no numbered chapter")
        start = blocks.index(cuts[0][0])
        lines, notes = _split_head(blocks, start)
        book = BOOKS.get(div_id)
        chapters = []
        for b, n in reversed(cuts):
            chapter = _chapter_div(elem, b.get("id"))
            parent_map[chapter] = elem
            chapters.insert(0, (chapter, n))
        # What stands before chapter 1 (the title lines and Fremantle's introduction) opens
        # chapter 1's div, as its head.
        first = chapters[0][0]
        for b in reversed(list(elem)):
            elem.remove(b)
            first.insert(0, b)
        for chapter, n in chapters:
            elem.append(chapter)
            divs[chapter.get("id")] = chapter
            label = f"Chapter {n}" if book is None else f"{book}, Chapter {n}"
            own = chapter is first
            HEADS[chapter.get("id")] = Head(label, "", lines if own else [],
                                           notes if own else [])
    for q, ids in runs:
        # A run that crosses a chapter's start is cut chapter by chapter.
        groups = []
        for pid in ids:
            holder = next(e.get("id") for e in divs.values()
                          if any(b.get("id") == pid for b in list(e)))
            if groups and groups[-1][0] == holder:
                groups[-1][1].append(pid)
            else:
                groups.append((holder, [pid]))
        for k, (_, part) in enumerate(groups):
            title = q.title if k == 0 else f"{q.title}, continued"
            _cut_quote(Quote(q.div, part[0].rsplit("-", 1)[1], part[-1].rsplit("-", 1)[1],
                             q.writer, title, q.rejected), divs, parent_map)
    # Fremantle's synopsis paragraphs, wherever the cutting left them, are his notes.
    for div_id, head in HEADS.items():
        div = next(e for e in root.iter() if e.get("id") == div_id)
        head.notes += [b for b in direct_blocks(div) if b.get("id") in editor
                       and b not in head.notes]


def _editor_ids(divs) -> frozenset[str]:
    out = set()
    for div_id, first, last in EDITOR_RUNS:
        ids = [b.get("id") for b in direct_blocks(divs[div_id])]
        out.update(ids[ids.index(f"{div_id}-{first}"):ids.index(f"{div_id}-{last}") + 1])
    return frozenset(out)


def _cut_quote(q: Quote, divs, parent_map) -> None:
    """Make a quoted run a chapter div of its own, after the part of its letter or chapter
    before it, with the rest after it in a continuation div."""
    first_id, last_id = f"{q.div}-{q.first}", f"{q.div}-{q.last}"
    # The div holding the run now: the letter itself, or the treatise chapter it fell in.
    container = next(e for e in divs.values()
                     if any(b.get("id") == first_id for b in list(e)))
    cid = container.get("id")
    if cid not in HEADS:                    # a letter: its head before it is cut
        HEADS[cid] = letter_head(container)
    head = HEADS[cid]
    blocks = list(container)
    ids = [b.get("id") for b in blocks]
    start, end = ids.index(first_id), ids.index(last_id)
    # A quotation that opens its chapter (Helvidius's first argument is chapter 3) makes
    # the chapter itself the quoted work, under its number.
    opens = not any(_text(b) for b in blocks[:start]
                    if b not in head.lines and b not in head.notes)
    piece = container if opens else Element(container.tag, {"id": f"{cid}/q-{q.first}"})
    rest = Element(container.tag, {"id": f"{cid}/after-{q.last}"})
    if not opens:
        for b in blocks[start:end + 1]:
            container.remove(b)
            piece.append(b)
    for b in blocks[end + 1:]:
        container.remove(b)
        rest.append(b)
    parent = parent_map[container]
    at = list(parent).index(container)
    if not opens:
        parent.insert(at + 1, piece)
        parent_map[piece] = parent
        at += 1
        HEADS[piece.get("id")] = Head(None, q.title)
    PARTS[piece.get("id")] = q
    CONTINUES[piece.get("id")] = CONTINUES.get(cid, cid)
    if any(_text(b) for b in rest):
        parent.insert(at + 1, rest)
        parent_map[rest] = parent
        # The letter or chapter it continues, and how many times it has been continued.
        origin = CONTINUES.get(cid, cid)
        CONTINUES[rest.get("id")] = origin
        own = HEADS[origin]
        n = sum(1 for k, v in CONTINUES.items() if v == origin and k not in PARTS)
        again = "continued" if n == 1 else f"continued ({n})"
        HEADS[rest.get("id")] = (Head(own.number, f"{own.title}, {again}") if own.title
                                 else Head(f"{own.number}, {again}", ""))
        divs[rest.get("id")] = rest
    divs[piece.get("id")] = piece


# ------------------------------------------------------------------ the prefaces

# Fremantle's paragraphs in the prefaces: his summaries in their own classes and in italics,
# and five in the text's class (his bracketed note on the Chronicle's tables, his close of
# the Gospels' preface, and his heads over Galatians).
_PREFACE_EDITOR_CLASSES = frozenset({"c21", "c29", "c50", "c51", "c53", "c54", "c55", "c57",
                                     "c58", "c59"})
_PREFACE_EDITOR = frozenset({"vii.ii.i-p12", "vii.ii.viii-p10", "vii.iv.iv-p2", "vii.iv.iv-p3",
                             "vii.iv.iv-p4", "vii.iv.iv-p5"})
# The prefaces read, each a chapter, by div: its label. The rest hold only Fremantle's
# summaries (or, the three introductions, his own essays) and are not read.
PREFACES = {
    "vii.ii.i": "Preface to the Chronicle of Eusebius",
    "vii.ii.ii": "Preface to Origen's Homilies on the Song of Songs",
    "vii.ii.iii": "Preface to the Book on Hebrew Names",
    "vii.ii.iv": "Preface to the Book on the Sites and Names of Hebrew Places",
    "vii.ii.v": "Preface to the Book of Hebrew Questions",
    "vii.ii.vi": "Preface to the Commentary on Ecclesiastes",
    "vii.ii.viii": "Preface to the Four Gospels",
    "vii.iii.iv": "Preface to the Books of Samuel and Kings",
    "vii.iii.vi": "Preface to Ezra and Nehemiah",
    "vii.iii.viii": "Preface to Job",
    "vii.iii.x": "Preface to Proverbs, Ecclesiastes and the Song of Songs",
    "vii.iii.xiii": "Preface to Daniel",
    "vii.iii.xviii": "Preface to the Psalms",
    "vii.iv.ii": "Preface to the Commentary on Matthew",
    "vii.iv.iii": "Preface to Origen's Homilies on Luke",
    "vii.iv.iv": "Prefaces to the Commentary on Galatians",
    "vii.iv.ix": "Preface to the Commentary on Jeremiah",
    "vii.iv.x": "Prefaces to the Commentary on Ezekiel",
    "vii.iv.xii": "Prefaces to the Commentaries on the Minor Prophets",
}


def _italic(block) -> bool:
    text = _text(block)
    italic = " ".join(" ".join(i.itertext()) for i in block.iter("i"))
    return len(" ".join(italic.split())) >= 0.8 * len(text)


def preface_head(elem) -> Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines = [b for b in blocks if _is_line(b)]
    notes = [b for b in blocks if b not in lines and b.get("id") not in PREFACE_TEXT
             and (b.get("class") in _PREFACE_EDITOR_CLASSES or _italic(b)
                  or b.get("id") in _PREFACE_EDITOR)]
    return Head(None, PREFACES[elem.get("id")], lines, notes)


def _roman(n: int) -> str:
    out = ""
    for value, numeral in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + numeral, n - value
    return out


# The preface divs not read: the general introduction and every preface not in PREFACES.
PREFACE_SKIP = frozenset({"vii.i"} | {
    f"vii.{part}.{_roman(k)}" for part, count in (("ii", 8), ("iii", 20), ("iv", 12))
    for k in range(1, count + 1)} - set(PREFACES))


# ------------------------------------------------------------------ quoted writers

@dataclass
class Quote:
    """A run of whole paragraphs of another writer's words, quoted by Jerome (first to last,
    ids without the div's prefix), credited to `writer` under `title`. `rejected` is the
    label of words quoted to be refuted (Carter, 5 Dec 2026): Jovinian, Helvidius and
    Origen. A paragraph counts when it is mostly the writer's words; quotations inside
    Jerome's own sentences stay his."""
    div: str
    first: str
    last: str
    writer: str
    title: str
    rejected: str | None = None


QUOTES = (
    # Letter CXXIV: Origen's words, not Jerome's report of them (sections 2, 4 and 13,
    # p8, p22, p53, are his, with the quotations inside his sentences).
    Quote("v.CXXIV", "p18", "p18", "Origen", "Origen, from the First Principles",
          rejected="Origen's teaching, which Jerome condemns"),
    Quote("v.CXXIV", "p24", "p50", "Origen", "Origen, from the First Principles (2)",
          rejected="Origen's teaching, which Jerome condemns"),
    Quote("v.CXXIV", "p57", "p59", "Origen", "Origen, from the First Principles (3)",
          rejected="Origen's teaching, which Jerome condemns"),
    Quote("vi.v", "p15", "p15", "Helvidius",
          "Helvidius's first argument, from Matthew 1",
          rejected="Helvidius's argument, which Jerome refutes"),
    Quote("vi.v", "p48", "p48", "Helvidius",
          "Helvidius's anticipated reply on 'knew her not till'",
          rejected="Helvidius's argument, which Jerome refutes"),
    Quote("vi.v", "p61", "p61", "Helvidius",
          "Helvidius's proof texts for the brethren of the Lord",
          rejected="Helvidius's argument, which Jerome refutes"),
    Quote("vi.vi.I", "p24", "p24", "Jovinian",
          "Jovinian's introduction to his second book",
          rejected="Jovinian's teaching, which Jerome refutes"),
    Quote("vi.vi.I", "p32", "p35", "Jovinian",
          "Jovinian's four propositions",
          rejected="Jovinian's teaching, which Jerome refutes"),
    Quote("vi.vi.I", "p43", "p43", "Jovinian",
          "Jovinian's case for marriage from Scripture, and his inference",
          rejected="Jovinian's teaching, which Jerome refutes"),
    Quote("vi.vi.II", "p7", "p7", "Jovinian",
          "Jovinian's second proposition: the baptized cannot be tempted",
          rejected="Jovinian's teaching, which Jerome refutes"),
    Quote("vi.vi.II", "p77", "p77", "Jovinian",
          "Jovinian on food: all creatures were made for man's use",
          rejected="Jovinian's teaching, which Jerome refutes"),
    Quote("vi.vi.II", "p214", "p225", "Jovinian",
          "Jovinian's fourth proposition: one reward for all the saved",
          rejected="Jovinian's teaching, which Jerome refutes"),
    Quote("vi.viii", "p60", "p60", "John of Jerusalem",
          "John's apology: on the creation, the soul and the angels"),
    Quote("vi.viii", "p80", "p80", "John of Jerusalem",
          "John's apology: on the resurrection of the body"),
    Quote("vi.viii", "p89", "p89", "Origen",
          "Origen on the resurrection body (the seed and the spiritual body)",
          rejected="Origen's teaching, which Jerome condemns"),
    Quote("vi.viii", "p182", "p182", "John of Jerusalem",
          "John's letter: the ordination of Paulinianus"),
)

# Fremantle's synopsis inside the Dialogue Against the Pelagians, which stands in for most
# of Book II and the end of Book I (rule G), by (div, first, last).
EDITOR_RUNS = (
    ("vi.ix.I_1", "p250", "p290"),
    ("vi.ix.II", "p2", "p36"),
    ("vi.ix.II", "p42", "p200"),
    ("vi.ix.II", "p211", "p221"),
    ("vi.ix.II", "p225", "p253"),
)
# Chapters of Book II whose numbered paragraph is Fremantle's: Jerome's text there opens
# at these paragraphs, by id: the chapter's number.
EXTRA_CHAPTERS = {"vi.ix.II-p201": 24, "vi.ix.II-p222": 25, "vi.ix.II-p254": 30}

# The quoted runs made chapters by `prepare`, by chapter div id; and the letter or chapter
# each piece was cut from.
PARTS: dict[str, Quote] = {}
CONTINUES: dict[str, str] = {}


# Words of writers who were not Christians, quoted in Jerome's support, cut (rule A; Carter,
# 5 Dec 2026): Theophrastus's Golden Book on Marriage in Against Jovinianus I 47, and
# Seneca's extract in I 49. By paragraph id: (the first words, the last words or None for
# the paragraph's end). Jerome's sentences around them stay.
PAGAN_CUTS = {
    "vi.vi.I-p422": (("\u201cBut all these conditions are seldom satisfied in marriage.", None),),
    "vi.vi.I-p453": (("\u201cThe love of beauty is the forgetting of reason",
                      "at last hates itself.\u201d"),
                     # Seneca's words again, reported without quotation marks.
                     ("What shall I say, says Seneca,", "the authority of a husband?")),
}
# Fremantle's lead over a translated extract, cut up to the extract's first words, by
# paragraph id (the Ezra and Nehemiah preface: his summary, then Jerome's words).
EDITOR_LEADS = {"vii.iii.vi-p2": "\u201cThe serpent may hiss"}
# Paragraphs of the prefaces that are Jerome's though printed in Fremantle's classes or in
# italics (the Ezra and Nehemiah extract).
PREFACE_TEXT = frozenset({"vii.iii.vi-p2", "vii.iii.vi-p3", "vii.iii.vi-p4"})
# Fremantle's heading inside a letter's text: "The Letter." in Letter CXVII.
LINES = frozenset({"v.CXVII-p10"})
