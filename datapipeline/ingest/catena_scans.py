"""Aquinas's Catena Aurea on St. Luke and St. John, read from the Oxford translation's scanned
volumes (corpus-cleanup 5.6c). Luke is volume III: Part I (pp. 1–384) from the first edition
(Oxford: John Henry Parker, 1843), Part II (pp. 385–795) from the second (1865), as the
Internet Archive copy binds them. John is volume IV (1845). Each is a `Work` below; what
differs between them (names, margin credits, the Gospel lines John prints without a name) is
data on it, and the cut is one.

The work is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the scan. Its proofreaders set each Gospel verse as its own
paragraph opening with its number ("1. Forasmuch as many …"), and each quotation as its own
paragraph opening with the Father's name as printed ("Bede.", "Ambrose;", "Greg. Naz.", "Tit.
Bost."); a paragraph with no name continues the quotation before it. Left out (rule G): the
editors' Preface, the Advertisement, Part II's title page and the Errata (outside the pages
read), the running heads, the references in the margin and the notes at the foot of the page
(kept apart by the clean-up), and the volume's title over the commentary ("COMMENTARY ON THE
GOSPEL ACCORDING TO ST. LUKE.").

The passages are cut as Matthew's and Mark's are (`ingest.catena`, `theologians._catena_*`):
a section of the reader is Aquinas's Preface or a Gospel chapter ("Chapter 1"); a passage holds
one Father's consecutive quotations on one verse, the verses they follow opening the first,
marked level 1. The name leaves the text and becomes the passage's `passage_author`, the verse
its `unit_label` ("Ver. 1–4"), and the reference cites both ("Catena Aurea: Gospel of Luke,
Chapter 1, Ver. 1–4, Bede"). The quotations rule A leaves out (`catena.EXCLUDED`: Origen,
Theophylact, Eusebius, "Theod.", Josephus) are left out with their paragraphs, and a verse
whose quotations are all left out heads no passage. Aquinas's own words in the Preface, before
the first name, are credited to the work's author, and so is the one paragraph John prints
with no name in the text or the margin (p. 580).
"""
from __future__ import annotations

import os
import difflib
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest import catena  # noqa: E402
from ingest.common import split_display_passage  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.teresa_scans import MAX_CHARS  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
AUTHOR = "Thomas Aquinas (compiler)"

PSEUDO_CHRYSOSTOM = "Pseudo-Chrysostom"
PHOTIUS = "Photius"
_SHARED = {k: v for k, v in catena.AUTHORS.items() if v != catena.OPUS_IMPERFECTUM}


@dataclass(frozen=True)
class Work:
    """One Gospel's catena from its scan, and what its print needs."""
    work: str  # the OCR work (`ocr/works/<work>.json`)
    scan: str
    slug: str
    title: str
    gospel: str  # as the heads print it: "LUKE"
    year: int
    chapters: int
    source_line: str
    # The names this volume prints beyond Matthew's and Mark's, or reads otherwise.
    names: dict[str, str]
    # Unnamed quotations the margin credits: (OCR passage, opening words) -> author; None is
    # a paragraph neither text nor margin names, credited to Aquinas, as the work's own words.
    margin_authors: dict[tuple[str, str], str | None] = field(default_factory=dict)
    excluded: frozenset[str] = catena.EXCLUDED
    # Words the printer broke at a real hyphen across two passages, kept hyphenated.
    hyphenated: frozenset[str] = frozenset()
    # John prints a verse's words again, as a paragraph of their own with no number and no
    # name, before the quotations on them (and once a verse again with its number, p. 473).
    # Such a paragraph, whose words are all words of a verse the chapter has printed, is a
    # lemma heading over the next quotation, not the quotation before it continued.
    repeats_verses: bool = False
    genre: str = "commentary"

    @property
    def authors(self) -> dict[str, str]:
        return {**_SHARED, **self.names}


LUKE = Work(
    work="oxford-catena-luke", scan="catenaaureacomme03thom", slug="catena-luke",
    title="Catena Aurea: Gospel of Luke", gospel="LUKE", year=1266, chapters=24,
    source_line=(
        "Catena Aurea: Commentary on the Four Gospels, collected out of the Works of the "
        "Fathers by S. Thomas Aquinas, vol. III, St. Luke, Oxford translation edited by "
        "John Henry Newman: Part I (Oxford: John Henry Parker, 1843), Part II (2nd "
        "edition, 1865), Internet Archive scan, OCR checked against the page images (1.2f)"),
    names={
        "Greek Expositor": "Greek Expositor", "Greek Ex": "Greek Expositor",
        "Pseudo-Basil": "Pseudo-Basil", "Basil": "Basil the Great",
        "Athanasius": "Athanasius", "Athanas": "Athanasius", "Athan": "Athanasius",
        "Greg. Naz": "Gregory of Nazianzus",
        "Titus Bostrensis": "Titus of Bostra", "Titus Bost": "Titus of Bostra",
        "Titus Bos": "Titus of Bostra", "Tit. Bost": "Titus of Bostra",
        "Tit. Bos": "Titus of Bostra",
        "Cyril of Jerus": "Cyril of Jerusalem",
        "Epiphanius": "Epiphanius of Salamis", "Epiphan": "Epiphanius of Salamis",
        "Epiph": "Epiphanius of Salamis",
        # The margins cite Maximus's exposition of the Lord's Prayer ("Max. in Orat.", p. 391):
        # the Confessor, from the Greek catenae, not Matthew's Maximus of Turin.
        "Maximus": "Maximus the Confessor", "Maxim": "Maximus the Confessor",
        "Max": "Maximus the Confessor",
        # Luke's Isidore is the letter-writer of Pelusium throughout ("Isid. Pel.", "Isid. l.
        # Ep." in the margins); Isidore of Seville left no such letters.
        "Isidore Peleus": "Isidore of Pelusium", "Isid. Peleus": "Isidore of Pelusium",
        "Isid. Pel": "Isidore of Pelusium", "Isidore": "Isidore of Pelusium",
        "Isid": "Isidore of Pelusium",
        "Dionysius Ar": "Pseudo-Dionysius",
        "Clem. Alex": "Clement of Alexandria", "Dion. Alex": "Dionysius of Alexandria",
        "Damascene": "John of Damascus",
        "Theophyl": catena.THEOPHYLACT, "Orig": catena.ORIGEN, "Eusebius": catena.EUSEBIUS,
        # Luke's Pseudo-Chrys. is not the Opus imperfectum, which comments on Matthew only:
        # the margins cite spurious homilies ("Hom. de cæco et Zacchæo").
        "Pseudo-Chrys": PSEUDO_CHRYSOSTOM,
    },
    # p. 28, after Luke 1:30-33, "Photius." in the margin: Photius, deposed and condemned by
    # the Fourth Council of Constantinople (869-870), is left out with the Catena's other
    # excluded authors (provisional, for Carter). p. 514, after Ambrose, "Greg. Hom. 36."
    # (Gregory's homily on the great supper): Gregory's.
    margin_authors={("0037", "When the angel saw that she was troubled"): PHOTIUS,
                    ("0693", "Because then the proud refuse to come"): "Gregory the Great"},
    excluded=catena.EXCLUDED | {PHOTIUS},
    hyphenated=frozenset({"faint-hearted", "first-born", "mouth-piece", "new-born"}),
)
JOHN = Work(
    work="oxford-catena-john", scan="catenaaureacomme04thom", slug="catena-john",
    title="Catena Aurea: Gospel of John", gospel="JOHN", year=1268, chapters=21,
    source_line=(
        "Catena Aurea: Commentary on the Four Gospels, collected out of the Works of the "
        "Fathers by S. Thomas Aquinas, vol. IV, St. John, Oxford translation edited by "
        "John Henry Newman (Oxford: John Henry Parker; London: J. G. F. and J. Rivington, "
        "1845), Internet Archive scan, OCR checked against the page images (1.2f)"),
    names={
        "Alcuin": "Alcuin of York", "Didymus": "Didymus the Blind",
        "Basil": "Basil the Great",
        # A council's acts quoted like a Father ("Ex Gestis Concilii Ephesini;", p. 6).
        "Ex Gestis Concilii Ephesini": "Council of Ephesus",
        "Ex Gestis Conc. Eph": "Council of Ephesus",
        "Theophyl": catena.THEOPHYLACT, "Orig": catena.ORIGEN,
    },
    # p. 580, after John 19:23-24, a paragraph with no name in the text or the margin
    # (provisional, for Carter: it reads as Augustine's).
    # p. 623, a lemma ("He saith to him again the second time …") that runs on into
    # commentary with no name, the margin citing Augustine's Tractates ("Tract. cxxii."):
    # Augustine's (provisional).
    margin_authors={("0784", "On Pilate giving sentence, the soldiers"): None,
                    ("0841", "He saith to him again the second time"): "Augustine"},
    hyphenated=frozenset({"vain-glory"}),
    repeats_verses=True,
)
WORKS = {w.work: w for w in (LUKE, JOHN)}


def _words(text: str) -> list[str]:
    """A text's words, lower case, for finding a verse's words again."""
    return re.findall(r"[a-z]+", text.lower())


def _repeats(text: list[str], printed: list[str]) -> bool:
    """Whether a paragraph is a Gospel line printed again: at most 45 words, at least four
    fifths of them, in order, words of the chapter's verses. The Catena quotes its lemma in
    the Vulgate's words, which the verses' English does not always match ("And he said, I am
    not." for "And he saith, I am not."), and a Father's paraphrase carries words of his own."""
    if not 2 <= len(text) <= 45 or not printed:
        return False
    match = difflib.SequenceMatcher(None, text, printed, autojunk=False)
    return sum(b.size for b in match.get_matching_blocks()) >= 0.8 * len(text)

# Luke's names, kept for callers that read them from the module.
WORK, SCAN, SLUG, TITLE, YEAR, GENRE, CHAPTERS = (
    LUKE.work, LUKE.scan, LUKE.slug, LUKE.title, LUKE.year, LUKE.genre, LUKE.chapters)
SOURCE_LINE, AUTHORS, EXCLUDED = LUKE.source_line, LUKE.authors, LUKE.excluded


@dataclass(frozen=True)
class _Patterns:
    by_case: dict[str, str]
    label: re.Pattern
    inner: re.Pattern
    preface: re.Pattern
    commentary: re.Pattern


_PATTERNS: dict[str, _Patterns] = {}


def _patterns(w: Work) -> _Patterns:
    if w.work not in _PATTERNS:
        names = "|".join(re.escape(k) for k in sorted(w.authors, key=len, reverse=True))
        _PATTERNS[w.work] = _Patterns(
            by_case={k.casefold(): v for k, v in w.authors.items()},
            # A quotation's name, then its stop: "Bede.", "Ambrose;", "Bede:", "Greg. Naz.",
            # "Maximus ;". "Id." is the author before. Case is not significant ("BEDE.").
            label=re.compile(rf"^(?:({names})|(Id))\s?[.;:]\s*", re.IGNORECASE),
            # A second quotation's name inside a paragraph, after a sentence end ("… the mount
            # of Olives. Cyril. By day …"), set as a paragraph of its own.
            inner=re.compile(rf"(?<=[.?!\"”’])\s+(?=(?:{names})[.;:]\s+[A-Z“\"‘])"),
            preface=re.compile(rf"^PREFACE TO THE GOSPEL ACCORDING TO ST\. {w.gospel}\.?$"),
            commentary=re.compile(
                rf"^COMMENTARY ON THE GOSPEL ACCORDING TO ST\. {w.gospel}\.?$"))
    return _PATTERNS[w.work]


# A Gospel verse: its number, a stop the print sometimes lacks ("24 And to offer"), and its
# text; "Ver. 1." once. John opens a verse the lemma before broke off with a dash ("32. —and
# no man receiveth his testimony.").
_VERSE = re.compile(r"^(?:Ver\.\s?)?(\d+)(?:\s?[-–]\s?(\d+))?[.,:]?\s+"
                    r"(?=[A-Z“\"‘'(]|—\s?[A-Za-z])")
_CHAPTER = re.compile(r"^CHAP\. ([IVXL]+)\.?$")


@dataclass
class _Para:
    text: str
    pages: list[str]
    source: str
    also: list[str] = field(default_factory=list)
    # Its place among the paragraphs that open in `source` (1, 2, …), after the inner-name
    # cuts: with `source`, it names the passage's anchor, so an attribution ruling that
    # regroups paragraphs leaves the other anchors as they are.
    n: int = 0

    def from_passage(self, passage_id: str) -> bool:
        return passage_id == self.source or passage_id in self.also


def _join(paragraph: str, rest: str, hyphenated: frozenset[str] = frozenset()) -> str:
    """A paragraph and its continuation in the next passage; a word the printer broke
    across them is joined whole, unless it is one of `hyphenated`."""
    if re.search(r"[A-Za-z]-$", paragraph) and rest[:1].islower():
        word = (re.search(r"[A-Za-z]+-$", paragraph).group().lower()
                + re.match(r"[A-Za-z]+", rest).group().lower())
        return paragraph + rest if word in hyphenated else paragraph[:-1] + rest
    return f"{paragraph} {rest}"


def read_paragraphs(data: dict, w: Work = LUKE) -> list[_Para]:
    """The work's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it, and a paragraph holding a second quotation's name is cut
    before it."""
    out: list[_Para] = []
    for p in data["passages"]:
        for k, q in enumerate(t.strip() for t in p["text"].split("\n\n")):
            if not q:
                continue
            if k == 0 and p.get("continues") and out:
                out[-1].text = _join(out[-1].text, q, w.hyphenated)
                out[-1].also.append(p["id"])
                out[-1].pages += [pg for pg in p["pages"] if pg not in out[-1].pages]
                continue
            out.append(_Para(q, list(p["pages"]), p["id"]))
    split: list[_Para] = []
    for para in out:
        for k, part in enumerate(_patterns(w).inner.split(para.text)):
            split.append(_Para(part, para.pages, para.source, para.also) if k else para)
            if k == 0:
                para.text = part
    counts: dict[str, int] = {}
    for para in split:
        counts[para.source] = para.n = counts.get(para.source, 0) + 1
    return split


def _close_up(text: str) -> str:
    """The OCR's space inside an opening quotation mark closed up (' " man,"' → ' "man,"')."""
    text = re.sub(r'(^|[\s(])" (?=\w)', r'\1"', text)
    return re.sub(r"[ ]{2,}", " ", text).strip()


def label(text: str, previous: str | None, w: Work = LUKE) -> tuple[str, int] | None:
    """The author a paragraph's opening name gives, and where its own text starts; None for
    a paragraph that continues the quotation before it. "Id." is `previous`."""
    pat = _patterns(w)
    m = pat.label.match(text)
    if not m:
        return None
    if m.group(2):
        if previous is None:
            raise ValueError(f"{w.title}: 'Id.' with no author before it: {text[:60]!r}")
        return previous, m.end()
    return pat.by_case[m.group(1).casefold()], m.end()


@dataclass
class Group:
    """A passage's worth of a section: one author's consecutive quotations on one verse,
    after the verses it opens with, if any. `author` None is Aquinas's own words."""
    author: str | None
    verse: str | None
    lemma: list[tuple[_Para, str]]
    paras: list[tuple[_Para, str]] = field(default_factory=list)


@dataclass
class Section:
    key: str
    label: str
    groups: list[Group] = field(default_factory=list)


def _verse_label(numbers: list[str]) -> str | None:
    if not numbers:
        return None
    return f"Ver. {numbers[0]}" if numbers[0] == numbers[-1] else \
        f"Ver. {numbers[0]}–{numbers[-1]}"


def sections(data: dict, trace: list[tuple[_Para, str, str]] | None = None,
             chapters: int | None = None, w: Work | None = None) -> list[Section]:
    """Aquinas's Preface and the Gospel's chapters, in order, each its groups. `trace`, where
    given, gets each paragraph as the build sets it: (the paragraph read, its text, its role:
    text, heading or dropped), a quotation's text after its author in brackets."""
    w = w or WORKS.get(data.get("work"), LUKE)
    chapters = chapters if chapters is not None else w.chapters
    pat = _patterns(w)
    trace = trace if trace is not None else []
    out: list[Section] = []
    author: str | None = None
    lemma: list[tuple[_Para, str]] = []
    numbers: list[str] = []
    current: Group | None = None
    last_verse = False
    chapter = chapter_verse = 0
    printed: list[str] = []  # the words of the chapter's verses so far (`repeats_verses`)
    for para in read_paragraphs(data, w):
        text = _close_up(para.text)
        if pat.preface.match(text) and not out:
            out.append(Section("preface", "Preface"))
            lemma = [(para, f"Preface to the Gospel according to St. {w.gospel.title()}")]
            numbers = []
            trace.append((para, lemma[0][1], "heading"))
            continue
        if pat.commentary.match(text):
            trace.append((para, para.text, "dropped"))
            continue
        if m := _CHAPTER.match(text):
            if from_roman(m.group(1)) != chapter + 1:
                raise ValueError(f"{w.title}: {text!r} after chapter {chapter}")
            chapter += 1
            out.append(Section(f"chapter-{chapter}", f"Chapter {chapter}"))
            author, lemma, numbers, current, last_verse = None, [], [], None, False
            chapter_verse, printed = 0, []
            trace.append((para, para.text, "dropped"))
            continue
        if not out:
            raise ValueError(f"{w.title}: text before the first section: {text[:60]!r}")
        m = _VERSE.match(text) if chapter else None
        # A verse's words printed again (with or without its number) before the quotations
        # on them: a lemma heading, which moves no verse number.
        if (w.repeats_verses and chapter and (not m or int(m.group(1)) <= chapter_verse)
                and not label(text, author, w)
                and not any(para.source == source and text.startswith(start)
                            for source, start in w.margin_authors)
                and _repeats(_words(text[m.end():] if m else text), printed)):
            if not last_verse:
                lemma = []
            last_verse = True
            lemma.append((para, text))
            trace.append((para, text, "heading"))
            current = None
            continue
        if m:
            if not last_verse:
                lemma, numbers = [], []
            last_verse = True
            if numbers and int(m.group(1)) <= int(numbers[-1]) or (
                    int(m.group(1)) < chapter_verse):
                raise ValueError(f"{w.title}, chapter {chapter}: verse {m.group(1)} after "
                                 f"{numbers[-1] if numbers else chapter_verse}: {text[:60]!r}")
            numbers += [m.group(1)] + ([m.group(2)] if m.group(2) else [])
            chapter_verse = int(numbers[-1])
            printed += _words(text[m.end():])
            lemma.append((para, text))
            trace.append((para, text, "heading"))
            current = None
            continue
        # A chapter opens on verse 1, which the print sets without its number (Luke 24).
        if chapter and not out[-1].groups and not lemma and not label(text, author, w):
            numbers, last_verse = ["1"], True
            lemma.append((para, text))
            trace.append((para, text, "heading"))
            continue
        named = label(text, author, w)
        credited = [who for (source, start), who in w.margin_authors.items()
                     if para.source == source and text.startswith(start)]
        margin = credited[0] if credited else None
        if last_verse and not named and not credited:
            raise ValueError(f"{w.title}, chapter {chapter}: no author after the verses: "
                             f"{text[:60]!r}")
        last_verse = False
        if credited:
            named = (margin, 0)
        if named:
            author, text = named[0], text[named[1]:]
        if author in w.excluded:
            current = None
            trace.append((para, f"[{author}] {text}", "dropped"))
            continue
        if current is None or current.author != author:
            current = Group(author, _verse_label(numbers), lemma)
            lemma = []
            out[-1].groups.append(current)
        current.paras.append((para, text))
        trace.append((para, f"[{author or AUTHOR}] {text}", "text"))
    if chapter != chapters:
        raise ValueError(f"{w.title}: {chapter} chapters, the Gospel has {chapters}")
    if empty := [s.key for s in out if not s.groups]:
        raise ValueError(f"{w.title}: sections with no passages: {empty}")
    return out


def source_key(w: Work = LUKE) -> str:
    return f"theologians/{w.scan}/{w.slug}"


def build_document(data: dict | None = None, w: Work = LUKE) -> Document:
    data = data if data is not None else read_text(w.work)
    did = resolve_document_id(SOURCE, source_key(w), (SOURCE, w.slug))
    passages: list[Passage] = []
    for section in sections(data, w=w):
        chapter_key = make_anchor(w.slug, section.key)
        seen: dict[str, int] = {}
        for g, group in enumerate(section.groups, 1):
            heads = [clean_text(t) for _, t in group.lemma]
            body = heads + [clean_text(t) for _, t in group.paras]
            pages = list(dict.fromkeys(pg for p, _ in group.lemma + group.paras for pg in p.pages))
            pieces = split_display_passage("\n\n".join(body), MAX_CHARS)
            base = f"{w.title}, {section.label}"
            cite = ", ".join(x for x in (base, group.verse, group.author) if x)
            seen[cite] = seen.get(cite, 0) + 1
            cite += f" ({seen[cite]})" if seen[cite] > 1 else ""
            first = (group.lemma + group.paras)[0][0]
            unit = (chapter_key if g == 1
                    else make_anchor(w.slug, section.key, f"{first.source}-{first.n}"))
            joined, cursor, named = "\n\n".join(body), 0, {}
            for k, content in enumerate(pieces, 1):
                # A later piece is named by the paragraph its opening falls in, numbered on
                # a repeat (a cut inside one paragraph), as the other scan adapters do.
                found = joined.find(content[:80], cursor)
                if found < 0:
                    raise ValueError(f"{cite}: piece {k} not found in its group")
                cursor = found + 1
                at = joined.count("\n\n", 0, found) + 1
                named[at] = named.get(at, 0) + 1
                suffix = f"p{at}" + (f"-{named[at]}" if named[at] > 1 else "")
                anchor = unit if k == 1 else f"{unit}{PIECE_MARK}{suffix}"
                marks = [mark(a, b, level=1) for a, b in paragraphs(content)
                         if content[a:b] in heads]
                passage = Passage(
                    content=content,
                    reference=piece_reference(cite, None, None, k, len(pieces)),
                    anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                    position=len(passages), unit_label=group.verse,
                    passage_author=group.author,
                    metadata=with_headings({"pages": pages}, marks))
                passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=w.title, author=AUTHOR, year=w.year,
        metadata={"source": w.source_line, "source_key": source_key(w),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{w.scan}/",
                  "url": f"https://archive.org/details/{w.scan}",
                  "genre": w.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f): each quotation
    after the author it is credited to, in brackets."""
    trace: list[tuple[_Para, str, str]] = []
    sections(data, trace)  # the work is the one `data` names
    return [(clean_text(text), role) for para, text, role in trace
            if para.from_passage(passage_id)]


def build_documents() -> list[Document]:
    return [build_document(w=w) for w in WORKS.values()]
