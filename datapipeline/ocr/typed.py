"""A scanned work built from a typed transcription of the same printing, checked against
the scan (5.6c, Cyril on S. John: Carter, 5 Dec 2026).

Where someone has already typed a scanned edition (Roger Pearse's transcriptions of the
Library of the Fathers), the passages' text is the transcription, not the OCR. The
transcription has its own slips, so it is compared word by word with the scan's OCR of
the same pages (`compare`): every disagreement the OCR does not explain as its own misreading
is settled from the page image, as a tracked fix where the transcription is wrong, or in
`ocr/works/<work>.settled.json` where it is right. The gate then runs as for any scanned
work, and it refuses the work while a disagreement is unsettled.

A work names its transcription in its config:

    "typed": {"reader": "pearse", "files": ["church-fathers/pearse-cyril/....htm", ...],
              "volume": 1}

`volume` is the printed volume the work's `pages` belong to, where the files run on from
one volume into the next.

The reader `lectionary` reads Lectionary Central's transcriptions (Gregory's Morals on Job,
5.6a; `ocr/lectionary.py`), which carry no page markers: each paragraph's page comes from
aligning its words with the scan's OCR, so the config's `leaf_pages` range must cover the
files' text.

The reader `ecw` reads Early Christian Writings' text of Connolly's Didascalia (5.6a;
`ocr/ecw.py`), which gives the print's page numbers in brackets.

The reader `collated` reads a text made by collating two scans' OCR of one printing (Basil's
*Ascetic Works*, 5.6a): paragraphs with blank lines between them, and "[[14]]" where page 14
opens.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from normalize.roman import from_roman
from ocr.work import PASSAGE_WORDS, SOURCES, WORKS_DIR, OcrPassage, WorkDir, group_passages
from ocr.words import english_words, fold

PEARSE = "pearse"
LECTIONARY = "lectionary"     # Lectionary Central (ocr/lectionary.py)
ECW = "ecw"                   # Early Christian Writings (ocr/ecw.py)
COLLATED = "collated"       # two scans of one printing, collated
COLLATED_VERSE = "collated-verse"     # the same, a stanza's lines kept


@dataclass(frozen=True)
class TypedSource:
    reader: str
    files: tuple[str, ...]
    volume: int = 1
    # Where each page's text starts. By default after his "[Translated by …]" line, or one
    # block before his first page marker (the title line it sits on). "after-heading": after
    # the page's last heading or set-apart summary before that marker, for pages whose
    # first paragraph opens before any marker (Chrysostom's Discourses on Lazarus, II).
    # "after-rule": after the last rule before that marker, for pages where the rule closes
    # his list of contents and the headings after it are the print's (Cyril on S. Luke).
    # "own-page": from his "[Translated by …]" line, where a file does not open on the page
    # the one before it ended on (Pacian).
    start: str = ""
    # Pages whose marker the transcription lacks: how the first paragraph opening on the page
    # begins, and the page. The paragraph before it runs on to that page, and those after it
    # stay there up to the next marker.
    unmarked: dict[str, str] = field(default_factory=dict)
    # Elements left out, as a CSS selector: the print's marginal headings, which the
    # transcription sets in tables or small type beside the text (Ephraim).
    left_out: str = ""
    # Text left out, as a regular expression: the manuscript's pages, set in brackets.
    marks: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "TypedSource":
        return cls(d["reader"], tuple(d["files"]), d.get("volume", 1), d.get("start", ""),
                   d.get("unmarked", {}), d.get("left_out", ""), d.get("marks", ""))


@dataclass
class TypedParagraph:
    text: str
    volume: int
    pages: list[str] = field(default_factory=list)   # the printed pages it runs over
    continues: bool = False
    # Its runs in italics, as (start, end) in `text`.
    italics: list[tuple[int, int]] = field(default_factory=list)
    # How the transcription sets it apart: "" for the text, else its blockquote and class
    # ("quote", "quote small"): an extract quoted at length, a summary, a source line.
    setting: str = ""


# Pearse's page marker: `<span class=pb>|12</span>`, or `|vol2. p.1` where a file runs on
# into the next volume.
_MARKER = re.compile(r"^\|\s*(?:vol\.?\s*(\d+)\.?\s*p\.?\s*)?([0-9ivxlc]+)\s*$", re.I)
# Paragraphs wholly in square brackets are Pearse's own ("[Introduction]", "[Translated by
# P. E. Pusey]", "[End of the ninth book.]", "[Blank page]"): the printing has none.
_BRACKETED = re.compile(r"^\[[^\[\]]*\]$")
# The line closing each book (left out like the running titles), and the printer's imprint.
_PEARSE_LINES = re.compile(r"^(Cyril Arch-Bishop of Alexandria on the Gospel according to "
                           r"John, Book [IVXL]+\.|PRINTED BY THE SOCIETY OF THE HOLY TRINITY\b.*)$")
_BLOCKS = ("p", "h1", "h2", "h3", "h4", "hr")


def _marker(el, before: str | None = None) -> tuple[int | None, str] | None:
    """The volume and page of a marker, a page in Roman numerals as a number. `before` is
    the page before it: one transcription writes "lx" to "lxix" for pages xl to xlix.
    (Up to two pages on: its next file may open a page without a marker.)"""
    m = _MARKER.match(el.get_text().strip())
    if not m:
        return None
    page = m.group(2)
    if not page.isdigit():
        number = from_roman(page.upper())
        if before and before.isdigit() and number - 20 - int(before) in (1, 2):
            number -= 20
        page = str(number)
    return int(m.group(1)) if m.group(1) else None, page


def read_pearse(path: Path, volume: int = 1, page: str | None = None, start_at: str = "",
                left_out: str = "") -> tuple[list[TypedParagraph], int, str | None]:
    """One of Pearse's pages as paragraphs, each with the printed pages it runs over.
    The text runs to the first rule after his last page marker; after it come the running
    titles, the notes and his own matter. Note calls are dropped, and so are his bracketed
    lines. Returns the volume and page reached, for the next file."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(path.read_bytes(), "lxml")
    came = page                    # the page the file before this one ended on
    for sup in soup.find_all("sup"):
        for node in sup.find_all("span", class_="pb"):   # a page marker caught in a note call
            sup.insert_before(node.extract())
        sup.decompose()
    for el in soup.select(left_out) if left_out else ():
        marked = el.find_all("span", class_="pb")
        after = None if el.find_parent("p") else el.find_next_sibling("p")
        for node in reversed(marked) if after else marked:   # beside a paragraph, or before one
            after.insert(0, node.extract()) if after else el.insert_before(node.extract())
        el.decompose()
    markers = soup.find_all("span", class_="pb")
    if not markers:
        raise ValueError(f"{path.name}: no page markers")
    blocks = [el for el in soup.find_all(_BLOCKS)
              if el.name == "hr" or not el.find_parent("p")]
    # From his "[Translated by ...]" line, or where there is none, from the first marker.
    start = next((i for i, el in enumerate(blocks)
                  if el.name == "p" and el.get_text().strip().startswith("[Translated by")),
                 None)
    if start is not None and start_at == "own-page":
        page = None                # text before the first marker is on the page before it
    if start is None:
        first_marked = next(i for i, el in enumerate(blocks) if el.find("span", class_="pb"))
    if start is None and start_at == "after-heading":
        start = max((i for i, el in enumerate(blocks[:first_marked])
                     if el.name in ("h1", "h2", "h3", "h4") or el.find_parent("blockquote")),
                    default=first_marked - 1)
        page = None                # text before the first marker is on the page before it
    if start is None and start_at == "after-rule":
        start = max((i for i, el in enumerate(blocks[:first_marked]) if el.name == "hr"),
                    default=None)
        if start is None:
            raise ValueError("start is after-rule, but no rule comes before the first page marker")
        page = None
    if start is None:
        start = first_marked - 1
    last = markers[-1]
    end = next(i for i, el in enumerate(blocks)
               if el.name == "hr" and last in el.find_all_previous("span", class_="pb", limit=1)
               and i > start)
    # A page marker set before the start line ("|237" over the title) gives the page.
    for el in blocks[:start + 1]:
        for node in el.find_all("span", class_="pb"):
            vol, page = _marker(node, page or came) or (None, page)
            volume = vol or volume
    out: list[TypedParagraph] = []
    for el in blocks[start + 1:end]:
        if el.name == "hr":
            continue
        pages: list[str | None] = []
        parts: list[str] = []
        flags: list[bool] = []     # each part in italics or not
        for node in el.descendants:
            if getattr(node, "name", None) == "span" and "pb" in (node.get("class") or []):
                vol, page = _marker(node, page or came) or (None, page)
                volume = vol or volume
            elif isinstance(node, str) and not _in_marker(node):
                parts.append(str(node))
                flags.append(_in_italics(node, el))
                if node.strip() and (not pages or pages[-1] != page):
                    pages.append(page)
        text, italics = _normalized(parts, flags)
        if not text or _BRACKETED.match(text) or _PEARSE_LINES.match(text):
            continue
        setting = ""
        if el.find_parent("blockquote"):
            setting = " ".join(["quote", *(el.get("class") or [])])
        out.append(TypedParagraph(text, volume, pages, italics=italics, setting=setting))
    # Text before the first file's first marker is on the page before it.
    first = _marker(markers[0], came)[1]
    for para in out:
        if None in para.pages:
            para.pages = [str(int(first) - 1) if p is None else p for p in para.pages]
    return out, volume, page


def _in_italics(node, block) -> bool:
    for a in node.parents:
        if a is block:
            return False
        if getattr(a, "name", None) in ("i", "em"):
            return True
    return False


def _normalized(parts: list[str], flags: list[bool]) -> tuple[str, list[tuple[int, int]]]:
    """The paragraph's text, its spaces closed up, and its runs in italics as (start, end)
    in that text: neighbouring italic parts with only spaces between them make one run,
    and a run's spaces at either end are not in it."""
    chars: list[tuple[str, bool]] = []
    for part, italic in zip(parts, flags):
        for ch in part.replace("\xa0", " "):
            if ch.isspace():
                if chars and chars[-1][0] != " ":
                    chars.append((" ", italic))
            else:
                chars.append((ch, italic))
    while chars and chars[-1][0] == " ":
        chars.pop()
    text = "".join(c for c, _ in chars)
    runs: list[tuple[int, int]] = []
    k = 0
    while k < len(chars):
        if chars[k][1] and chars[k][0] != " ":
            start = end = k
            while k < len(chars) and (chars[k][1] or chars[k][0] == " "):
                if chars[k][0] != " ":
                    end = k
                k += 1
            runs.append((start, end + 1))
        else:
            k += 1
    return text, runs


def _without(text: str, italics: list[tuple[int, int]], pattern: str
             ) -> tuple[str, list[tuple[int, int]]]:
    """The paragraph without what `pattern` matches, its spaces closed up again."""
    parts, flags, at = [], [], 0
    cuts = [m.span() for m in re.finditer(pattern, text)]
    if not cuts:
        return text, italics
    for i, ch in enumerate(text):
        while at < len(cuts) and i >= cuts[at][1]:
            at += 1
        if at == len(cuts) or i < cuts[at][0]:
            parts.append(ch)
            flags.append(any(s <= i < e for s, e in italics))
    return _normalized(parts, flags)


def _in_marker(node) -> bool:
    return any(getattr(a, "name", None) == "span" and "pb" in (a.get("class") or [])
               for a in node.parents)


def read_typed(source: TypedSource, sources: Path, config) -> list[TypedParagraph]:
    if source.reader == LECTIONARY:
        return read_lectionary_typed(source, sources, config)
    if source.reader == ECW:
        from ocr.ecw import read_ecw

        return [TypedParagraph(text, source.volume, pages, italics=italics)
                for rel in source.files
                for text, pages, italics in read_ecw(
                    sources / rel, int(config.pages[0]), source.unmarked)]
    if source.reader in (COLLATED, COLLATED_VERSE):
        return [para for rel in source.files
                for para in read_collated(sources / rel, source.volume,
                                          verse=source.reader == COLLATED_VERSE)]
    if source.reader != PEARSE:
        raise ValueError(f"no reader {source.reader!r}")
    out: list[TypedParagraph] = []
    volume, page = 1, None
    for rel in source.files:
        paras, volume, page = read_pearse(sources / rel, volume, page, source.start,
                                          source.left_out)
        out += paras
    if source.marks:
        for para in out:
            para.text, para.italics = _without(para.text, para.italics, source.marks)
        out = [para for para in out if para.text]
    for opening, page in source.unmarked.items():
        (at,) = [i for i, para in enumerate(out) if para.text.startswith(opening)]
        before = out[at - 1].pages[-1]
        for para in out[at:]:   # and those after it, up to the next marker
            if para.pages[0] != before:
                break
            para.pages[0] = page
            if len(para.pages) > 1:
                break
        out[at - 1].pages.append(page)
    return out


_TURN = re.compile(r"\[\[(\d+)\]\]\s?")


def read_collated(path: Path, volume: int = 1, verse: bool = False) -> list[TypedParagraph]:
    """The file's paragraphs, each with the printed pages it runs over; `verse` keeps their
    line breaks. A page number out of order stops the read."""
    out, page = [], None
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        pages: list[str] = []
        turns = list(_TURN.finditer(block))
        if page is None and not (turns and turns[0].start() == 0):
            raise ValueError(f"{path.name}: the text opens on no page")
        if not (turns and turns[0].start() == 0):
            pages.append(page)
        for turn in turns:
            if page is not None and int(turn[1]) <= int(page):
                raise ValueError(f"{path.name}: page {turn[1]} after page {page}")
            page = turn[1]
            pages.append(page)
        lines = [" ".join(line.split()) for line in _TURN.sub("", block).split("\n")]
        out.append(TypedParagraph(("\n" if verse else " ").join(filter(None, lines)), volume, pages))
    return out


def read_lectionary_typed(source: TypedSource, sources: Path, config) -> list[TypedParagraph]:
    """Lectionary Central's pages (`ocr/lectionary.py`), each paragraph given the printed
    pages its words fall on in the scan."""
    from ocr.lectionary import assign_pages, ocr_words, read_lectionary
    from ocr.pages import read_djvu_xml

    page_of_leaf = {int(leaf): page for leaf, page in config.leaf_pages.items()}
    leaves = range(min(page_of_leaf), max(page_of_leaf) + 1)
    pages = [p for p in read_djvu_xml(sources / config.djvu_xml, leaves)
             if p.leaf in page_of_leaf]
    ocr = ocr_words(pages, page_of_leaf)
    out: list[TypedParagraph] = []
    at = 0
    for rel in source.files:
        paras = read_lectionary(sources / rel)
        found, at = assign_pages([text for text, _ in paras], ocr, at)
        out += [TypedParagraph(text, source.volume, pages, italics=italics)
                for (text, italics), pages in zip(paras, found)]
    return out


def _in_pages(page: str | None, pages: tuple[str, str]) -> bool:
    return page is not None and page.isdigit() and int(pages[0]) <= int(page) <= int(pages[1])


def build_typed(workdir: WorkDir, sources: Path = SOURCES) -> int:
    """Write the work's passages from its transcription, with the scan's OCR of the same
    pages as `raw_ocr`. Returns the number of passages."""
    import tempfile

    from ocr.furniture import clean_work

    config = workdir.config
    source = TypedSource.from_dict(config.typed)
    if any(p.correction.status != "pending" for p in workdir.passages()):
        raise RuntimeError(f"{config.work}: passages already corrected")
    paras = [p for p in read_typed(source, sources, config)
             if p.volume == source.volume and _in_pages(p.pages[0], config.pages)]
    leaf_of = {page: int(leaf) for leaf, page in config.leaf_pages.items()}
    for para in paras:
        para.pages = _facing(para.pages, leaf_of)
    # The scan's OCR, cleaned as for any scanned work, aside.
    with tempfile.TemporaryDirectory() as tmp:
        ocr = WorkDir(config, root=Path(tmp))
        clean_work(ocr, sources)
        ocr_passages = ocr.passages()
        cleanup = ocr.cleanup()
    groups = group_passages(paras, PASSAGE_WORDS)
    texts = ["\n\n".join(para.text for para in group) for group in groups]
    raws = align_ocr(texts, "\n\n".join(o.cleaned for o in ocr_passages))
    passages = []
    for i, (group, text, raw) in enumerate(zip(groups, texts, raws), 1):
        pages = sorted({p for para in group for p in para.pages if _in_pages(p, config.pages)},
                       key=int)
        passages.append(OcrPassage(
            id=f"{i:04d}", leaves=[leaf_of[p] for p in pages], pages=pages, raw_ocr=raw,
            cleaned=text, cut=False, italics=_joined_spans(group),
            settings=[para.setting for para in group]
            if any(para.setting for para in group) else None,
            paragraph_pages=[para.pages[0] for para in group]))
    workdir.save_passages(passages)
    workdir.save_cleanup({**cleanup, "typed": {"reader": source.reader,
                                               "files": list(source.files),
                                               "paragraphs": len(paras)}})
    return len(passages)


def _facing(pages: list[str], leaf_of: dict[str, int]) -> list[str]:
    """The page before a file's first marker is taken to be the number before it. Where the
    translation faces its original, that is the original's page: one page further back."""
    return [p if p in leaf_of or str(int(p) - 1) not in leaf_of else str(int(p) - 1)
            for p in pages]


def _joined_spans(group: list[TypedParagraph]) -> list[list[int]]:
    """The paragraphs' italic runs as offsets in their text joined by blank lines."""
    out, at = [], 0
    for para in group:
        out += [[at + s, at + e] for s, e in para.italics]
        at += len(para.text) + 2
    return out


def align_ocr(texts: list[str], ocr: str, k: int = 6) -> list[str]:
    """Each passage's stretch of the OCR. The two are aligned on the runs of `k` words that
    occur once in each, kept in order (the longest such chain); a passage's stretch runs
    from where the chain puts its first word to where it puts the next passage's first
    (the last passage's, to where it puts its last word)."""
    from bisect import bisect_left, bisect_right

    words = _tokens(ocr)
    ocr_f = [t[0] for t in words]
    own: list[str] = []
    bounds = []
    for text in texts:
        start = len(own)
        own += [t[0] for t in _tokens(text)]
        bounds.append((start, len(own)))

    def unique_grams(seq: list[str]) -> dict[tuple, int]:
        seen: dict[tuple, int] = {}
        for i in range(len(seq) - k + 1):
            g = tuple(seq[i:i + k])
            seen[g] = -1 if g in seen else i
        return {g: i for g, i in seen.items() if i >= 0}

    ga, gb = unique_grams(own), unique_grams(ocr_f)
    pairs = sorted((i, gb[g]) for g, i in ga.items() if g in gb)
    # The longest chain of pairs rising in both texts.
    tails: list[int] = []
    tail_at: list[int] = []
    prev = [-1] * len(pairs)
    for n, (_, j) in enumerate(pairs):
        x = bisect_left(tails, j)
        if x == len(tails):
            tails.append(j)
            tail_at.append(n)
        else:
            tails[x], tail_at[x] = j, n
        prev[n] = tail_at[x - 1] if x else -1
    chain = []
    n = tail_at[-1] if tail_at else -1
    while n >= 0:
        chain.append(pairs[n])
        n = prev[n]
    chain.reverse()
    ai = [i for i, _ in chain]

    def to_ocr(i: int, after: bool) -> int:
        """Where the OCR has typed word `i`, by the nearest anchor on the given side."""
        if not chain:
            return 0
        x = bisect_right(ai, i) - 1 if not after else bisect_left(ai, i)
        x = min(max(x, 0), len(chain) - 1)
        ci, cj = chain[x]
        return min(max(cj + (i - ci), 0), len(words))

    # Each passage's stretch runs from where its first word falls to where the next
    # passage's does, so every OCR word between the two belongs to exactly one passage.
    def next_anchor(i: int) -> int:
        """Where the OCR has the first anchor at or after typed word `i`."""
        x = bisect_left(ai, i)
        return chain[x][1] if chain and x < len(chain) else len(words)

    # A start projected from the anchor before it never passes the anchor after it.
    los = [min(to_ocr(start, False), next_anchor(start)) if end > start else None
           for start, end in bounds]
    # A start projected from an anchor never falls before the one before it.
    floor = 0
    for k, lo in enumerate(los):
        if lo is not None:
            los[k] = floor = max(lo, floor)
    out = []
    for k, (start, end) in enumerate(bounds):
        if los[k] is None:
            out.append("")
            continue
        nxt = next((x for x in los[k + 1:] if x is not None), None)
        lo = los[k]
        hi = nxt if nxt is not None else min(to_ocr(end - 1, True) + 1, len(words))
        out.append(ocr[words[lo][1]:words[hi - 1][2]] if hi > lo else "")
    return out


# --- comparison ------------------------------------------------------------------

@dataclass
class Disagreement:
    passage: str
    typed: str        # the transcription's words, as in the passage
    ocr: str          # the OCR's words at the same place
    context: str      # the passage's text around it
    page: str | None
    at: int = -1      # where `typed` stands in the passage's text
    before: str = ""  # the passage's words just before it, which place it

    @property
    def pair(self) -> tuple[str, str, str]:
        return (self.passage, self.typed, self.ocr)


def _tokens(text: str) -> list[tuple[str, int, int]]:
    return [(fold(m.group()), m.start(), m.end())
            for m in re.finditer(r"[^\W\d_]+(?:['’][^\W\d_]+)*|\d+", text)]


def _split_by_marks(typed: str, ocr_words: list[str], names: frozenset[str]) -> bool:
    """The OCR's words spell `typed` once its marks are left out: numbers, short or
    unrecognized tokens between the pieces."""
    at = 0
    for w in ocr_words:
        if at < len(typed) and typed.startswith(w, at):
            at += len(w)
        elif not (w.isdigit() or len(w) <= 3 or not _known(w, names)):
            return False
    return bool(typed) and at == len(typed)


def _known(word: str, names: frozenset[str]) -> bool:
    return word.isdigit() or word in english_words() or word in names or _archaic(word)


def _archaic(word: str) -> bool:
    """The older verb forms the word list lacks: "believeth", "glorifieth", "killest",
    "guidedst", stemmed back to a listed word."""
    words_ = english_words()
    for end in ("eth", "est", "edst", "st", "th"):
        if word.endswith(end) and len(word) > len(end) + 2:
            stem = word[:-len(end)]
            if {stem, stem + "e", stem[:-1] if stem[-1:] == stem[-2:-1] else "",
                    stem[:-1] + "y" if stem.endswith("i") else ""} & words_:
                return True
    return False


# Letters this kind of OCR takes for others: a word the OCR reads with these swapped is
# its misreading, unless the transcription's word is itself rare (its own slip, "tho").
_CONFUSED = {frozenset(p) for p in (
    ("b", "h"), ("e", "o"), ("e", "c"), ("c", "o"), ("w", "iv"), ("w", "vv"), ("m", "in"),
    ("m", "rn"), ("h", "li"), ("n", "u"), ("i", "l"), ("l", "1"), ("i", "1"), ("o", "0"),
    ("t", "l"), ("f", "t"), ("s", "8"), ("a", "o"), ("a", "e"), ("n", "ri"), ("h", "k"),
    ("d", "cl"), ("y", "v"), ("ii", "u"), ("ae", "se"), ("ae", "as"), ("ae", "\u00e6"),
    ("fi", "h"), ("rn", "in"), ("r", "i"), ("u", "ii"), ("tt", "ft"), ("f", "s"),
)}
# How often a word must occur in the work for a confusable reading of it to be the OCR's.
COMMON = 5


def _looks_like(typed: str, ocr: str) -> bool:
    """Whether the OCR's word shares most of its letters with the transcription's, as a
    misreading does ("things" read "tilings"); "dead" and "alive" do not."""
    return SequenceMatcher(None, typed, ocr, autojunk=False).ratio() >= 0.5


def _confusable(typed: str, ocr: str) -> bool:
    sm = SequenceMatcher(None, typed, ocr, autojunk=False)
    swaps = [(typed[i1:i2], ocr[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes()
             if tag != "equal"]
    return bool(swaps) and all(frozenset((a, b)) in _CONFUSED for a, b in swaps)


def disagreements(passage: OcrPassage, names: frozenset[str] = frozenset(),
                  counts: Counter | None = None,
                  attested: frozenset[str] = frozenset(),
                  first: bool = True, last: bool = True) -> list[Disagreement]:
    """Where the passage's text and the scan's OCR of its pages differ in a way the OCR does
    not explain as its own misreading: the OCR reads other real words there, or the text's
    own word is not a word. The OCR's words before the work's first passage and after its
    last (`first`, `last`) are ignored; between passages `align_ocr` gives each stretch of
    the OCR to one passage, so words the transcription leaves out at a passage's end are
    listed. Numbers and short tokens only the OCR has (margin references, note calls) are
    ignored.
    `counts` are the transcription's word counts, for telling the OCR's confusions from its
    own; `attested`, the words the OCR reads somewhere in the work (names, rare words)."""
    counts = Counter(counts or {})
    text = passage.text
    a = _tokens(text)
    b = _tokens(passage.raw_ocr)
    sm = SequenceMatcher(None, [t[0] for t in a], [t[0] for t in b], autojunk=False)
    ops = sm.get_opcodes()
    # The OCR before the work's text and after it (front matter, the end of a volume).
    while first and ops and ops[0][0] == "insert":
        ops.pop(0)
    while last and ops and ops[-1][0] == "insert":
        ops.pop()
    out = []
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        typed = [t[0] for t in a[i1:i2]]
        ocr_words = [t[0] for t in b[j1:j2]]
        # Joined or split words ("to-day" / "today") are no difference, nor are the
        # margin's marks the OCR read into the middle of a word ("con V tends").
        # Words the transcription runs together ("thetruth") are its slips.
        if all(_known(w, names) or counts[w] >= COMMON for w in typed) and (
                "".join(typed) == "".join(ocr_words)
                or _split_by_marks("".join(typed), ocr_words, names)):
            continue
        ocr_ok = bool(ocr_words) and all(_known(w, names) for w in ocr_words)
        if not typed:
            # Only the OCR has words here: the margin's references, a note's mark, or a
            # word the transcription left out.
            if _CLOSING.search(" ".join(ocr_words)):
                continue
            if not ocr_ok or any(w.isdigit() for w in ocr_words) or all(
                    len(w) <= 2 or w in _MARGIN or _ROMAN.match(w) for w in ocr_words):
                continue
        elif not ocr_words:
            # Only the transcription has them: the verses' numbers and "I", which the OCR
            # reads as marks, or words the OCR lost.
            if all(w.isdigit() or len(w) == 1 for w in typed):
                continue
        else:
            # The two read differently. Where the OCR's reading is no word, it misread a word
            # the transcription has, as words go or as the work spells it elsewhere
            # ("believeth" read "helieveth").
            if not ocr_ok and all(_known(w, names) or w in attested or counts[w] >= COMMON
                                  for w in typed):
                continue
            # Two real words are a disagreement ("like" against "unlike", "mortal" against
            # "immortal"), unless the transcription's word is a common one and the OCR's
            # differs from it only in letters this OCR takes for others ("be" read "he"),
            # or is one the work hardly uses, shares most of its letters ("things" read
            # "tilings", "was" read "teas") and is no part of it. A rare word of the transcription's
            # may be its own slip ("tho" for "the"), so it stays.
            if ocr_ok and len(typed) == len(ocr_words) and all(
                    t == o or (counts[t] >= COMMON and (
                        _confusable(t, o)
                        # A rare word, unless it is the transcription's word with a
                        # part of two letters or more added ("mortal" against
                        # "immortal"); a letter lost or a mark added is the OCR's.
                        or (counts[o] < COMMON and _looks_like(t, o)
                            and not (t in o and len(o) - len(t) >= 2))))
                    for t, o in zip(typed, ocr_words)):
                continue
            # Margin matter or a note's mark read into the line beside a word the
            # transcription has ("we" read "Supra if e", "is" read "if 5").
            if all(_known(w, names) or counts[w] >= COMMON for w in typed) and any(
                    w.isdigit() or w in _MARGIN for w in ocr_words) \
                    and not any(w.isdigit() for w in typed):
                continue
            # A common word the OCR broke into pieces with marks ("and" read "a 7 id").
            joined = "".join(w for w in ocr_words if not w.isdigit())
            if len(ocr_words) > len(typed) and all(counts[w] >= COMMON for w in typed) \
                    and SequenceMatcher(None, "".join(typed), joined).ratio() >= 0.75:
                continue
        start = a[i1][1] if i1 < len(a) else len(text)
        end = a[i2 - 1][2] if i2 > i1 else start
        lo, hi = max(0, start - 60), min(len(text), end + 60)
        ocr_text = " ".join(passage.raw_ocr[t[1]:t[2]] for t in b[j1:j2])
        out.append(Disagreement(
            passage.id, text[start:end], ocr_text, text[lo:hi].replace("\n", " "),
            _page_at(passage, start), start, _before(text, start)))
    return out


# The margin's words: abbreviated books of Scripture and the editor's cross-references.
_MARGIN = frozenset("""supra infra ib ibid cf ver chap ch book bk ps prov rom luke matt mark
john gen ex exod lev num deut is isa jer ezek dan hos joel amos mic hab zech mal cor gal eph
phil col thess tim tit heb pet rev apoc sam kings chron neh esth eccl cant wisd ecclus bar
macc acts lxx comp see above below vol p pp intro genesis exodus leviticus numbers
deuteronomy joshua judges ruth samuel chronicles ezra nehemiah esther job psalm psalms
proverbs ecclesiastes canticles song wisdom ecclesiasticus isaiah jeremiah lamentations
baruch ezekiel daniel hosea joel obadiah jonah micah nahum habakkuk zephaniah haggai
zechariah malachi maccabees tobit judith matthew romans corinthians galatians ephesians
philippians colossians thessalonians timothy titus philemon hebrews james peter jude
revelation apocalypse books matth wis reg eccles deut dent heb""".split())
# The lines that close a book ("Cyril Arch-Bishop of Alexandria on the Gospel according to
# John, Book I.", "End of the tenth book."): left out with the running titles.
_CLOSING = re.compile(r"\b(end o[fr] the \w+ book|cyril arch ?bishop of alexandria on the gospel)",
                      re.I)
_ROMAN = re.compile(r"^[ivxlcdm]+$")


def _before(text: str, at: int, words: int = 4) -> str:
    """The `words` words before `at`, which tell one place of a pair from another."""
    return " ".join(text[:at].split()[-words:])


def _page_at(passage: OcrPassage, offset: int) -> str | None:
    """The page the paragraph holding `offset` of the passage's text opens on, or the
    passage's first where its paragraphs' pages are not recorded."""
    opens = passage.text_paragraph_pages or passage.paragraph_pages or []
    paragraph = passage.text.count("\n\n", 0, offset)
    if paragraph < len(opens):
        return opens[paragraph]
    return passage.pages[0] if passage.pages else None


def read_settled(work: str, works_dir: Path | None = None) -> list[dict]:
    path = (works_dir or WORKS_DIR) / f"{work}.settled.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def unsettled(workdir: WorkDir, works_dir: Path | None = None) -> list[Disagreement]:
    """The disagreements no fix has removed and `<work>.settled.json` does not settle. A
    settled entry is `{"passage", "typed", "ocr", "why"}`, with `"before"`, the words just
    before the place (or the last of them), where the passage holds the same pair more than once: the page reads
    as the transcription. Each entry settles one place."""
    entries: dict[tuple, list[dict]] = {}
    for e in read_settled(workdir.config.work, works_dir):
        entries.setdefault((e["passage"], e["typed"], e["ocr"]), []).append(e)
    names = frozenset(fold(n) for n in workdir.config.names)
    passages = workdir.passages()
    counts = Counter(t[0] for p in passages for t in _tokens(p.text))
    attested = frozenset(t[0] for p in passages for t in _tokens(p.raw_ocr))
    found = [d for k, p in enumerate(passages)
             for d in disagreements(p, names, counts, attested, first=k == 0,
                                    last=k == len(passages) - 1)]
    out = []
    # An entry naming its place settles that place; one without settles the first place
    # of its pair that no other entry names.
    def names_it(e: dict, d: Disagreement) -> bool:
        return "before" in e and d.before.endswith(e["before"])

    for d in sorted(found, key=lambda d: not any(
            names_it(e, d) for e in entries.get(d.pair, []))):
        pool = entries.get(d.pair, [])
        e = next((e for e in pool if names_it(e, d)), None) \
            or next((e for e in pool if "before" not in e), None)
        if e is None:
            out.append(d)
        else:
            pool.remove(e)
    return sorted(out, key=lambda d: (d.passage, d.at))


def write_compare(workdir: WorkDir, works_dir: Path | None = None) -> tuple[Path, int]:
    """`compare.json` and `compare.md` in the work directory: each unsettled disagreement
    with its passage, page, scan image and the text around it."""
    from dataclasses import asdict

    if not workdir.passages():
        raise RuntimeError(f"{workdir.config.work}: no passages; run `python3 -m ocr typed` first")
    open_ = unsettled(workdir, works_dir)
    leaves = {p.id: p.leaves for p in workdir.passages()}
    workdir._write("compare.json", [asdict(d) for d in open_])
    lines = [f"# {workdir.config.title}: transcription against the OCR", "",
             f"{len(open_)} unsettled disagreements. Settle each from the page image: a fix "
             f"in `{workdir.config.work}.fixes.json` where the transcription is wrong, an "
             f"entry in `{workdir.config.work}.settled.json` where it is right.", ""]
    for d in open_:
        links = " ".join(f"[n{x}]({workdir.config.scan_url(x)})" for x in leaves[d.passage])
        lines += [f"- `{d.passage}` p. {d.page} {links}: typed **{d.typed or '(nothing)'}** / "
                  f"OCR **{d.ocr or '(nothing)'}** — …{d.context}…"]
    path = workdir.file("compare.md")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, len(open_)
