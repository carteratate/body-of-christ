"""St John Damascene on Holy Images, followed by Three Sermons on the Assumption, translated
by Mary H. Allies (London: Thomas Baker, 1898): two documents (corpus-cleanup 5.6a, the
expansion sweep's section 5; Carter approved the download on 8 Dec 2026).

The text is the Internet Archive scan `stjohndamasceneo00alliuoft`, cleaned, corrected and
checked under 1.2f (`ocr/works/allies-damascene-*.json`; Carter's check, 8 Dec 2026), read
from the frozen texts `ocr/texts/allies-damascene-images.json` and `-assumption.json`.

- *Apologia against Those Who Decry Holy Images*: Parts I to III, each a section, with
  its florilegium ("Testimony of Ancient Fathers in Favour of Images") a section after it.
  The parts' headings and the book's title over Part I go to the labels.
- *Three Sermons on the Assumption*: a section per sermon, its two heading lines to the
  label.

Each testimony in the florilegia is the quoted writer's words, a work of its own in the
document (D6) credited to that writer (Carter, 8 Dec 2026), as the writers Gregory of Nyssa,
Jerome and Hilary quote are; Damascene's "Commentary" after it is his. `TESTIMONIES` lists
them in the order printed: the opening of the heading, how many paragraphs the heading
and the quotation run to, and whose words they are. Writers the corpus leaves out under
rule A are not built: Eusebius of Caesarea (Nicaea II; Decision log "Eusebius's letter on
Nicaea"). Socrates and Theodoret, held until Carter's rule A call on them, are built
(Carter, 9 Dec 2026: Socrates in communion; Theodoret's works kept but for his writings
against Cyril's Twelve Chapters, which this is not).

Left out: running heads, page numbers and the notes at the foot of the page (in the OCR's
clean-up), the translator's preface and the index (outside the pages read), the
translator's note listing the testimonies she left out (`_SUPPRESSED`), the Greek words
she gives in brackets after an English one, and a few notes in Greek the clean-up kept as
paragraphs (rule E; `_greek`).

A passage is paragraphs packed up to `MAX_CHARS`, as for the Library of the Fathers; a
testimony is never packed with Damascene's words. Every passage carries the scanned-text
label (`ocr.label`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from model import Document, Passage, Work  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from ocr.words import is_known, words  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

SOURCE = "church-fathers"
AUTHOR = "John of Damascus"
SCAN = "stjohndamasceneo00alliuoft"
TRANSLATION = "Mary H. Allies (1898)"


@dataclass(frozen=True)
class Book:
    work: str        # the OCR work
    slug: str
    title: str
    year: int        # `document_facts.py` holds the dates and their sources
    date_display: str
    genre: str


IMAGES = Book("allies-damascene-images", "apologia-against-those-who-decry-holy-images",
              "Apologia against Those Who Decry Holy Images", 730, "726 to 730",
              "treatise")
ASSUMPTION = Book("allies-damascene-assumption", "three-sermons-on-the-assumption",
                  "Three Sermons on the Assumption", 727, "about 727", "sermon")
BOOKS = (IMAGES, ASSUMPTION)


@dataclass(frozen=True)
class Testimony:
    opens: str              # the heading's first words, as the frozen text prints them
    heads: int              # paragraphs the heading runs to
    body: int               # paragraphs of the quotation
    writer: str | None      # None: not built (out under rule A)
    certainty: str = "genuine"
    note: str | None = None


PSEUDO_DIONYSIUS = "Pseudo-Dionysius"
BASIL = "Basil"
NYSSA = "Gregory of Nyssa"
CHRYSOSTOM = "John Chrysostom"
LEONTIUS = "Leontius of Neapolis"
SEVERIAN = "Severian of Gabala"
ANASTASIUS_ANTIOCH = "Anastasius I of Antioch"
CYRIL = "Cyril of Alexandria"
# Damascene ascribes these to Athanasius; standard scholarship does not (rule B).
PSEUDO_ATHANASIUS = "Pseudo-Athanasius"
ANONYMOUS = "Anonymous"
ISAIAH_NOTE = ("Damascene quotes it as Basil's; the Commentary on Isaiah is among the works "
               "whose authorship scholars dispute.")
QUESTIONS_NOTE = ("Damascene quotes it as Athanasius's; the Questions to Antiochus the Duke "
                  "are not his.")

# Part I's florilegium.
PART_1 = (
    Testimony("St Denis the Areopagite. From his Letter", 2, 1, PSEUDO_DIONYSIUS, "pseudonymous"),
    Testimony("The Same, ' On the Names of God", 1, 1, PSEUDO_DIONYSIUS, "pseudonymous"),
    Testimony("The Same, on the ' Ecclesiastical Hierarchy", 1, 2, PSEUDO_DIONYSIUS, "pseudonymous"),
    Testimony("St Basil's Sermon on the Martyr St Barlam", 3, 1, BASIL),
    Testimony("From the same, from the Thirty Chapters", 3, 1, BASIL),
    Testimony("From St Basil's Sermon on St Gordion.", 1, 1, BASIL),
    Testimony("The same, on the Martyr St Gordion.", 1, 1, BASIL),
    Testimony("The same, at the end.", 1, 1, BASIL),
    Testimony("Testimony of the same, from his Sermon on the", 2, 3, BASIL),
    Testimony("St Basil.", 1, 1, BASIL),
    Testimony("St Gregory of Nyssa, from the ' Structure of", 2, 1, NYSSA),
    Testimony("The same, Fifth Chapter.", 1, 1, NYSSA),
    Testimony("The same, from his Sermon at Constantinople", 3, 1, NYSSA),
    Testimony("Leo Bishop of Neapolis in Cyprus. From", 4, 1, LEONTIUS),
    Testimony("From the same.", 1, 3, LEONTIUS),
    Testimony("Severianus, Bishop of the Gabali, on the De", 2, 2, SEVERIAN),
    Testimony("Taken word for word from the Life of St John", 2, 2, ANONYMOUS, "anonymous"),
)
# Part II's.
PART_2 = (
    Testimony("St John Chrysostom. From His ' Commentary", 2, 1, CHRYSOSTOM),
    Testimony("The same, from his Sermon to St Meletius,", 4, 1, CHRYSOSTOM),
    # The record of Maximus's dispute with Bishop Theodosius, written by his disciples.
    Testimony("St Maximus, Philosopher and Confessor. From", 2, 1, ANONYMOUS, "anonymous"),
    Testimony("Blessed Anastasius, Archbishop of Theopolis,", 3, 1, ANASTASIUS_ANTIOCH),
)
# Part III's.
PART_3 = (
    Testimony("St Denis, Bishop of Athens, from his letter to", 2, 1, PSEUDO_DIONYSIUS, "pseudonymous"),
    Testimony("The same, from his Homily on the Eccle", 2, 1, PSEUDO_DIONYSIUS, "pseudonymous"),
    Testimony("St Basil, from his Homily on the Forty", 2, 1, BASIL),
    Testimony("The same, on the Thirty Chapters on the", 2, 1, BASIL),
    Testimony("St John Chrysostom, from his ' Commentary on", 2, 1, CHRYSOSTOM),
    Testimony("From the Spiritual History of Theodore, Bishop", 3, 1, "Theodoret of Cyrus"),
    Testimony("St Basil, from his ' Commentary on Isaias.", 1, 1, BASIL, "disputed", ISAIAH_NOTE),
    Testimony("The same.", 1, 1, BASIL, "disputed", ISAIAH_NOTE),
    Testimony("St Athanasius, from the Hundred Chapters", 4, 1, PSEUDO_ATHANASIUS, "pseudonymous",
              QUESTIONS_NOTE),
    Testimony("St John Chrysostom, on the ' Third Psalm, on", 2, 1, CHRYSOSTOM),
    Testimony("St Cyril of Alexandria, from his ' Address to", 2, 1, CYRIL),
    Testimony("The same, from his ' Treasures", 1, 1, CYRIL),
    Testimony("The same, from his Poem, on the ' Revelation", 3, 1, CYRIL),
    Testimony("St Gregory of Nazianzen, from His Sermon", 2, 1, "Gregory of Nazianzus"),
    Testimony("St Chrysostom,from his Third ' Commentary on", 2, 1, CHRYSOSTOM),
    Testimony("The same, from his ' Commentary on the", 2, 1, CHRYSOSTOM),
    Testimony("Eusebius Pamphilius, from the Fifth Book", 3, 1, None,
              note="rule A: Eusebius of Caesarea, as for his letter on Nicaea"),
    Testimony("John of Antioch, also called Malala, from his", 4, 2, "John Malalas"),
    Testimony("From the ' Ecclesiastical History of Socrates", 3, 1, "Socrates Scholasticus"),
    Testimony("Stephen Bostrenus, against the Jews", 2, 1, "Stephen of Bostra"),
    Testimony("The same.", 1, 1, "Stephen of Bostra"),
    Testimony("St Leontius of Naples, in Cyprus, against the", 2, 1, LEONTIUS),
    Testimony("The same, from the 3rd Book.", 1, 1, LEONTIUS),
    Testimony("The same.", 1, 1, LEONTIUS),
    Testimony("The same.", 1, 1, LEONTIUS),
    Testimony("The same.", 1, 1, LEONTIUS),
    Testimony("The same.", 1, 2, LEONTIUS),
    Testimony("Saint Athanasius against the Arians.", 2, 1, "Athanasius"),
    Testimony("The same, to Antiochus the Ruler.", 1, 1, PSEUDO_ATHANASIUS, "pseudonymous",
              QUESTIONS_NOTE),
    Testimony("St Ambrose of Milan, to the Emperor Gratian", 3, 1, "Ambrose"),
    Testimony("St Cyril of Jerusalem, twelfth Instruction.", 1, 1, "Cyril of Jerusalem"),
    Testimony("St John Chrysostom, on the Machabees.", 1, 1, CHRYSOSTOM),
    Testimony("The same, against Julian the Apostate.", 2, 1, CHRYSOSTOM),
    Testimony("The same, on the Piscina.", 1, 1, CHRYSOSTOM),
    Testimony("Severianus of the Gabali, on the Cross.", 1, 1, SEVERIAN),
    Testimony("Jerome, Priest of Jerusalem, on the Holy", 2, 2, "Jerome of Jerusalem"),
    Testimony("Simeon of Mount Thaumastus on Images.", 1, 1, "Simeon Stylites the Younger"),
    # Allies prints "Athanasius"; the Greek has Anastasius of Antioch (Theopolis), as in
    # Part II.
    Testimony("Athanasius, Archbishop of Antioch, to Simeon,", 2, 1, ANASTASIUS_ANTIOCH),
    Testimony("The same. — 3rd Homily.", 1, 1, ANASTASIUS_ANTIOCH),
    Testimony("St Athanasius of Mount Sinai on the New", 2, 1, "Anastasius of Sinai"),
    Testimony("From the Life of the Abbot Daniel, on Eulogius", 2, 1, ANONYMOUS, "anonymous"),
    Testimony("From the Life of St Mary of Egypt.", 1, 4, ANONYMOUS, "anonymous"),
    Testimony("St Methodius, Bishop of the Patari", 2, 1, "Methodius of Olympus"),
)
TESTIMONIES = {1: PART_1, 2: PART_2, 3: PART_3}

# Headings inside Part III's text (Damascene's own), each over one or more paragraphs.
PART_HEADINGS = (("1st Point. — What is an Image?", 1),
                 ("2nd Point. — For what purpose the Image is made.", 1),
                 ("3rd Point. — How many kinds of Images there are.", 1),
                 ("Fourth Chapter. What an Image is, what it", 3),
                 ("Who first made an Image.", 1),
                 ("On Adoration. What is Adoration?", 1),
                 ("On the kinds of Adoration.", 1),
                 ("What we find worshipped in Scripture, and", 3))

MAX_CHARS = 3500
SHORT = 160
_PART = re.compile(r"^PART (I{1,3})\b")
_FLORILEGIUM = re.compile(r"^(AUTHENTIC )?TESTIMONY OF ANCIENT")
_TITLE = re.compile(r"^(APOLOGIA OF ST JOHN DAMASCENE AGAINST|THOSE WHO DECRY HOLY IMAGES\.)$")
_SERMON = re.compile(r"^SERMON (I{1,3})\.?$")
_SERMON_TITLE = re.compile(r"^ON THE ASSUMPTION\b")
# The translator's note listing the testimonies she left out (p. 115): its opening and its
# numbered items, each ending with the testimony's number in brackets.
_SUPPRESSED = re.compile(r"^(?:\* ?)?A few Testimonies have been suppressed|^\d+\. .*\(\d+\)\.?$")
# Words a heading's line breaks split, where the print hyphenates or the OCR dropped it.
_HEADING_JOINS = {"Eccle siastical": "Ecclesiastical", "accord ing": "according",
                  "Con- stantine": "Constantine"}
_PARENS = re.compile(r" ?\(([^()]{1,90})\)")
_GREEK = re.compile(r"[Ͱ-Ͽἀ-῿]")


_OCR_MARKS = re.compile(r"[/\\<>^$£{}|&?!]|[^\W\d_]\d|\d[^\W\d_]")


def _garbled(token: str) -> bool:
    """A token as the OCR reads Greek: its marks, a capital or figure inside a word."""
    return bool(re.search(r"[/\\<>^$£{}|&\]\[]|[a-z][A-Z]|[^\W\d_]\d|\d[^\W\d_]|\w[?!(]\w", token))


def _mostly_foreign(text: str) -> bool:
    """Under half the words English (names count as English)."""
    ws = words(text)
    return bool(ws) and sum(is_known(w) or w[0].isupper() for w in ws) * 2 < len(ws)


def _greek(text: str) -> bool:
    """Words in brackets that are the Greek, read as Greek or as the OCR's guess at it
    ("OeoroKov", "rpaire fat", "Trarapwv"): Greek letters, the OCR's marks or a figure inside
    a word, a word in capitals, a word not in the word list that is in lower case, has a
    capital inside it or stands alone, or under half the words English. A name ("Blessed
    Denis") and English ("in order", "2 lines") are not."""
    if _GREEK.search(text) or _OCR_MARKS.search(text):
        return True
    ws = words(text)
    if not ws:
        return False
    unknown = [w for w in ws if not is_known(w)]
    if any(len(w) > 1 and w.isupper() for w in ws):
        return True
    if any(w[0].islower() or any(c.isupper() for c in w[1:]) for w in unknown):
        return True
    if len(ws) == 1 and unknown:
        return True
    # ... or a word broken by the OCR's hyphens and apostrophes ("I'xoo-Taoreo-f").
    if any(_garbled(t) for t in text.split()) or re.search(r"[a-z]-[A-Z]|'[a-z]+-", text):
        return True
    return _mostly_foreign(text)


def _strip_greek(text: str) -> str:
    return _PARENS.sub(lambda m: "" if _greek(m.group(1)) else m.group(), text)


def _greek_paragraph(text: str) -> bool:
    """A note in Greek the clean-up kept as a paragraph: Greek letters, or four words or more
    with under half of them English or a quarter as the OCR reads Greek (a heading line
    naming a see, "Bostris.", is not one)."""
    tokens = text.split()
    return len(text) < 300 and (bool(_GREEK.search(text)) or len(tokens) >= 4 and (
        _mostly_foreign(text) or sum(map(_garbled, tokens)) * 4 >= len(tokens)))


@dataclass
class _Para:
    text: str
    pages: list[str]
    work: str | None = None      # the testimony's work key; None for Damascene's words
    level: int | None = None     # a heading's level


@dataclass
class _Section:
    key: str
    label: str
    paras: list[_Para] = field(default_factory=list)


def read_paragraphs(data: dict) -> list[_Para]:
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(p["text"].split("\n\n")):
            if not q.strip():
                continue
            # A passage whose first paragraph runs on from the passage before (`continues`).
            if k == 0 and p.get("continues") and out:
                out[-1].text = f"{out[-1].text} {q.strip()}"
                out[-1].pages = sorted(set(out[-1].pages) | set(p["pages"]), key=int)
                continue
            out.append(_Para(q.strip(), p["pages"]))
    return out


def _joined(paras: list[_Para]) -> str:
    text = " ".join(p.text for p in paras)
    for split, whole in _HEADING_JOINS.items():
        text = text.replace(split, whole)
    return text


def _take_heading(paras: list[_Para], i: int, n: int, level: int, work: str | None) -> _Para:
    pages = sorted({pg for p in paras[i:i + n] for pg in p.pages}, key=int)
    return _Para(_joined(paras[i:i + n]), pages, work, level)


def _florilegium(paras: list[_Para], part: int, works: list[Work],
                 skipped: list[tuple[Testimony, str]]) -> list[_Para]:
    """The florilegium's paragraphs with each testimony's marked as its work's; a
    testimony not built is taken out. Raises when the text and `TESTIMONIES` disagree."""
    table = list(TESTIMONIES[part])
    out: list[_Para] = []
    i = 0
    while i < len(paras):
        if table and paras[i].text.startswith(table[0].opens):
            t = table.pop(0)
            key = f"part-{part}-testimony-{len(TESTIMONIES[part]) - len(table)}"
            heading = _take_heading(paras, i, t.heads, 3, key)
            body = paras[i + t.heads:i + t.heads + t.body]
            if len(body) < t.body:
                raise ValueError(f"Part {part}: testimony {t.opens!r} runs past the florilegium")
            i += t.heads + t.body
            if t.writer is None:
                skipped.append((t, heading.text))
                continue
            works.append(Work(work_key=key, ordinal=len(works) + 1, title=heading.text,
                              author=t.writer, certainty=t.certainty,
                              attribution_note=t.note))
            out.append(heading)
            out += [_Para(p.text, p.pages, key) for p in body]
            continue
        out.append(paras[i])
        i += 1
    if table:
        raise ValueError(f"Part {part}: testimony {table[0].opens!r} not found")
    return out


def sections(book: Book, data: dict | None = None, works: list[Work] | None = None,
             skipped: list | None = None) -> list[_Section]:
    data = data if data is not None else read_text(book.work)
    works = works if works is not None else []
    skipped = skipped if skipped is not None else []
    paras = []
    for p in read_paragraphs(data):
        if _SUPPRESSED.match(p.text) or _greek_paragraph(p.text):
            continue
        p.text = _strip_greek(p.text).strip()
        if p.text:
            paras.append(p)
    out: list[_Section] = []
    if book is ASSUMPTION:
        for p in paras:
            if (m := _SERMON.match(p.text)):
                out.append(_Section(f"sermon-{len(m.group(1))}", f"Sermon {m.group(1)}"))
            elif not _SERMON_TITLE.match(p.text):
                out[-1].paras.append(p)
        return out
    parts: list[tuple[int, list[_Para]]] = []
    for p in paras:
        if (m := _PART.match(p.text)):
            parts.append((len(m.group(1)), []))
        elif not _TITLE.match(p.text):
            parts[-1][1].append(p)
    for part, ps in parts:
        numeral = "I" * part
        start = next(k for k, p in enumerate(ps) if _FLORILEGIUM.match(p.text))
        text = ps[:start]
        if part == 3:
            text = _mark_headings(text)
        out.append(_Section(f"part-{part}", f"Part {numeral}", text))
        # The florilegium's own two heading lines go to its label.
        flor = _florilegium(ps[start + 2:], part, works, skipped)
        out.append(_Section(f"part-{part}/testimonies", f"Part {numeral}, Testimony of the Fathers",
                            flor))
    return out


def _mark_headings(paras: list[_Para]) -> list[_Para]:
    out, table, i = [], list(PART_HEADINGS), 0
    while i < len(paras):
        if table and paras[i].text.startswith(table[0][0]):
            _, n = table.pop(0)
            out.append(_take_heading(paras, i, n, 2, None))
            i += n
            continue
        out.append(paras[i])
        i += 1
    if table:
        raise ValueError(f"Part III: heading {table[0][0]!r} not found")
    return out


def source_key(book: Book) -> str:
    return f"{SOURCE}/{SCAN}/{book.slug}"


def _runs(paras: list[_Para]) -> list[tuple[int, int]]:
    """(start, end) of each run of paragraphs of one work (or of Damascene's words)."""
    runs, start = [], 0
    for k in range(1, len(paras) + 1):
        if k == len(paras) or paras[k].work != paras[start].work:
            runs.append((start, k))
            start = k
    return runs


def build_document(book: Book, data: dict | None = None) -> Document:
    data = data if data is not None else read_text(book.work)
    did = resolve_document_id(SOURCE, source_key(book), (SOURCE, book.slug))
    works: list[Work] = []
    passages: list[Passage] = []
    for section in sections(book, data, works):
        chapter_key = make_anchor(book.slug, *section.key.split("/"))
        texts = [p.text for p in section.paras]
        heads = {clean_text(p.text).strip(): p.level for p in section.paras if p.level}
        held = {p.text for p in section.paras if p.level or len(p.text) < SHORT}
        pieces = []
        for lo, hi in _runs(section.paras):
            pieces += [(lo + first, text) for first, text in _pieces(texts[lo:hi], held)]
        seen: dict[int, int] = {}
        for k, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if k == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            marks = [mark(a, b, level=heads[content[a:b]])
                     for a, b in paragraphs(content) if content[a:b] in heads]
            n = len(body.split("\n\n"))
            pages = sorted({pg for p in section.paras[first:first + n] for pg in p.pages}, key=int)
            reference = piece_reference(f"{book.title}, {section.label}", None, None,
                                        k, len(pieces))
            passage = Passage(
                content=content, reference=reference, anchor=anchor,
                chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": pages}, marks),
                work_key=section.paras[first].work)
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=book.title, author=AUTHOR, year=book.year,
        translation=TRANSLATION,
        metadata={"source": "St John Damascene on Holy Images, translated by Mary H. Allies "
                            "(London, 1898), from the Internet Archive scan (1.2f)",
                  "source_key": source_key(book),
                  "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": book.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, works=works)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    book = next(b for b in BOOKS if b.work == data["work"])
    source = next(p for p in data["passages"] if p["id"] == passage_id)
    mine = {q.strip() for q in source["text"].split("\n\n")}
    out = []
    for section in sections(book, data):
        for p in section.paras:
            if p.text in mine or any(p.text.startswith(q) for q in mine):
                out.append((clean_text(p.text), "heading" if p.level else
                            "quoted" if p.work else "text"))
    return out


def build_documents() -> list[Document]:
    return [build_document(b) for b in BOOKS]


__all__ = ["BOOKS", "TESTIMONIES", "build_document", "build_documents", "sections"]
