"""Reading a place in a work: the same parser reads a passage's reference and a citation.

Three schemes:

- ``summa``: part, question, article and section ("II-II, q. 83, a. 2, ad 1").
- ``bible``: chapter and verses ("6:8", "6:8-10", "2").
- ``outline``: everything else, as numbered steps ("Book XIX, chapter 13", "§2559",
  "Can. 519", "Letter CXXXIII", "III, 4"). Each step is (kind, low, high); a step with no
  word before its number has kind None and matches any kind.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.citations.text import fold, number

# --- outline -----------------------------------------------------------------------------

KINDS: dict[str, str] = {}
for _canon, _words in {
    "para": ("§§", "§", "para", "paras", "paragraph", "paragraphs", "n", "nn", "no", "nos", "number"),
    "art": ("art", "arts", "article", "articles"),
    "can": ("can", "cann", "canon", "canons"),
    "book": ("book", "books", "bk", "lib", "liber"),
    "chapter": ("chapter", "chapters", "ch", "chap", "cap", "caput"),
    "section": ("section", "sections", "sec", "sect"),
    "letter": ("letter", "letters", "ep", "epist", "epistle", "epistles", "epistola"),
    "homily": ("homily", "homilies", "hom"),
    "sermon": ("sermon", "sermons", "serm"),
    "ben": ("ben",),  # the Benedictine (standard) number of Augustine's sermons: "Sermon LXXI (Ben. 121)"
    "psalm": ("psalm", "ps"),
    "tome": ("tome", "tomus"),
    "session": ("session", "sess"),
    "part": ("part", "pars"),
    "question": ("question", "q", "qu", "quaest"),
    "lecture": ("lecture", "lect"),
    "tractate": ("tractate", "tract", "tr"),
    "discourse": ("discourse", "disc"),
    "oration": ("oration", "orat"),
    "treatise": ("treatise",),
    "verse": ("ver", "verse", "verses", "vv"),  # never a bare "v": "V.1" is book five
    "mansion": ("mansion", "mansions"),
}.items():
    for _w in _words:
        KINDS[_w] = _canon

# Kinds that number the same divisions: "§54" cites what a translation calls "Section 54".
SAME: dict[str, str] = {"section": "para"}


def canon(kind: str) -> str:
    return SAME.get(kind, kind)
# Kinds that number a document's paragraphs, whatever a translation calls them: a citation
# using one the work does not ("art. 8" where Lumen Gentium has §8) is read as a bare number.
PARAGRAPH_KINDS = frozenset({"para", "art", "section"})

_NUM = r"(?:\d+|[ivxlcdm]+|[IVXLCDM]+)"
_RANGE = rf"({_NUM})(?:\s*[-–]\s*({_NUM}))?"
# A kind word, then a dot, space or digit, then the number: "VI" is six, never "v. I".
_WORD_STEP = re.compile(rf"(§§|§|\b[a-z]+)(?:\.\s*|\s+|(?=\d)){_RANGE}\b", re.I)
_BARE_STEP = re.compile(rf"(?<![\w§]){_RANGE}(?![\w])")
PART_OF = re.compile(r"\(part \d+ of \d+\)", re.I)
UNSUPPORTED = re.compile(r"\b(PL|PG|CSEL|CCSL|CCL|SC|GCS|PLS|Migne|p|pp|col|cols|fol|folio)\b\.?\s*\d", re.I)

Step = tuple[str | None, int, int]


def outline(locator: str) -> tuple[Step, ...]:
    """The numbered steps of a place, in order. Words that are not a known kind are
    skipped ("Letter CXXXIII · To Ctesiphon" is (letter, 133, 133)); a number after one is
    a bare step only when it is Arabic or an uppercase Roman numeral."""
    s = PART_OF.sub(" ", locator).replace("·", ",")
    out: list[tuple[int, Step]] = []
    taken: list[tuple[int, int]] = []
    for m in _WORD_STEP.finditer(s):
        word = m.group(1).lower()
        kind = KINDS.get(word)
        if kind is None:
            continue
        if kind in _LETTERED_KINDS and any(t and t.isalpha() and len(t) == 1 and t.upper() not in "IVX"
                                           for t in (m.group(2), m.group(3))):
            continue  # "Section C", "Part B": a letter, not a numeral ("Homily L" is fifty)
        lo = number(m.group(2))
        hi = number(m.group(3)) if m.group(3) else lo
        if lo is None or hi is None:
            continue
        out.append((m.start(), (kind, lo, max(lo, hi))))
        taken.append((m.start(), m.end()))
    for m in _BARE_STEP.finditer(s):
        if any(a <= m.start() < b for a, b in taken):
            continue
        lo = number(m.group(1), allow_lower_roman=False)
        hi = number(m.group(2), allow_lower_roman=False) if m.group(2) else lo
        if lo is None or hi is None or not _numeral_ok(m.group(1), s, m) or (
                m.group(2) and not _numeral_ok(m.group(2), s, m)):
            continue
        out.append((m.start(), (None, lo, max(lo, hi))))
    return tuple(step for _, step in sorted(out))


# Divisions that are lettered as often as numbered: one letter after them is not a numeral.
_LETTERED_KINDS = frozenset({"section", "para", "part", "art", "can"})


def _numeral_ok(token: str, s: str, m: re.Match) -> bool:
    """A one-letter Roman numeral counts only as I, V or X standing beside punctuation ("Book
    V,", "I."): "Ms C", "Appendix D", "L. 233" and the pronoun "I" are not numbers."""
    if not token.isalpha() or len(token) > 1:
        return True
    return token.upper() in "IVX" and _alone(s, m)


def _alone(s: str, m: re.Match) -> bool:
    """A lone "I" counts as a number only beside punctuation or a number ("Book I,"), not as
    the pronoun in a heading ("I answer that")."""
    after = s[m.end():m.end() + 2]
    return not after.strip() or after.strip()[0] in ",.;:)–-·"


def steps_text(steps: tuple[Step, ...]) -> str:
    return ", ".join(f"{k or '#'} {lo}" + (f"-{hi}" if hi != lo else "") for k, lo, hi in steps)


def step_matches(c: Step, p: Step, *, bare_passage: bool = False) -> bool:
    """A cited step meets a passage's step when the kinds agree and the numbers overlap. A
    bare cited number meets any kind; a named one ("Homily 13") meets a bare passage number
    only when the passage names no kinds at all ("III, 4"), so the "13" of "Homily XLIX ·
    Matt. XIV. 13" is never taken for a homily."""
    ck, clo, chi = c
    pk, plo, phi = p
    ck, pk = (canon(ck) if ck else None), (canon(pk) if pk else None)
    if ck is not None and (ck != pk if pk is not None else not bare_passage):
        return False
    return plo <= clo and chi <= phi or clo <= plo <= chi or clo <= phi <= chi


def match_outline(cited: tuple[Step, ...], passage: tuple[Step, ...]) -> int | None:
    """The index in ``passage`` of the last step the citation met, when every cited step
    meets a passage step in order; else None."""
    i = 0
    last = None
    bare = all(k is None for k, _, _ in passage)
    for j, c in enumerate(cited):
        # A bare leading number ("III.22", "53") is the passage's first division, never a
        # number further in ("Homily XLIX · Matt. XIV. 53").
        if j == 0 and c[0] is None:
            if not passage or not step_matches(c, passage[0], bare_passage=bare):
                return None
            last, i = 0, 1
            continue
        while i < len(passage) and not step_matches(c, passage[i], bare_passage=bare):
            i += 1
        if i == len(passage):
            return None
        last = i
        i += 1
    return last


# --- Summa -------------------------------------------------------------------------------

SUMMA_PARTS = ("I", "I-II", "II-II", "III", "Suppl.")
_PART_WORDS = [
    (r"(?:ii-ii|ii\.ii|iia[- ]?iiae|2a[- ]?2ae|2\.2|ii\s*-\s*ii(?:ae)?|secunda secundae|second part of the second part)",
     "II-II"),
    (r"(?:i-ii|i\.ii|ia[- ]?iiae|1a[- ]?2ae|1\.2|i\s*-\s*ii(?:ae)?|prima secundae|first part of the second part)", "I-II"),
    (r"(?:suppl(?:ement(?:um)?)?\.?|supplement|xp)", "Suppl."),
    (r"(?:iii[a]?|3a|tertia(?: pars)?|third part)", "III"),
    (r"(?:i[a]?|1a|prima(?: pars)?|first part)", "I"),
]
# A reply to an objection, in any of its forms ("ad 2", "Reply Obj. 2", "reply to objection 2",
# "resp. ad 2", "ad obj. 2"): read before anything else, since it holds "obj" and "resp".
_REPLY = re.compile(r"\b(?:(?:reply|rep|resp(?:onse)?|answer)\.?(?:\s+to)?\s*(?:ad\s*)?(?:obj(?:ection)?\.?)?|ad\s*(?:obj(?:ection)?\.?)?)"
                    r"\s*(\d+)", re.I)
_SECTION = re.compile(r"\b(?:(?:obj(?:ection)?|arg)\.?\s*(\d+)"
                      r"|(sed contra|on the contrary)|(co\.?|corpus|respondeo|resp\.?|i answer that)|(prologue|prol\.?))", re.I)


@dataclass(frozen=True)
class SummaPlace:
    part: str | None
    question: int | None
    article: int | None
    section: str | None  # "obj 2", "sed contra", "co", "ad 2"

    def text(self) -> str:
        bits = [self.part or "?"]
        if self.question is not None:
            bits.append(f"q. {self.question}")
        if self.article is not None:
            bits.append(f"a. {self.article}")
        if self.section:
            bits.append(self.section)
        return ", ".join(bits)


def summa(locator: str) -> SummaPlace | None:
    """A Summa place, or None when no question can be read. Accepts "II-II, q. 83, a. 2,
    ad 1", "ST I-II 90.1", "Ia IIae q.90 a.1 co.", "1a2ae q90 a1", "III q. 60"."""
    s = fold(locator)
    s = re.sub(r"\b(summa theologiae|summa theologica|summa|s\.?\s*th\.?|st)\b", " ", s)
    reply = _REPLY.search(s)  # first: "i answer that" must not read as the First Part
    sec = reply or _SECTION.search(s)
    if sec:
        s = s[:sec.start()] + " " + s[sec.end():]
    part = None
    for pat, name in _PART_WORDS:
        m = re.search(rf"(?<![a-z0-9]){pat}(?![a-z0-9])", s)
        if m:
            part = name
            s = s[:m.start()] + " " + s[m.end():]
            break
    q = re.search(r"\bq(?:u(?:aestio|estion)?)?\.?\s*(\d+)", s)
    a = re.search(r"\b(?:a(?:rt(?:icle|iculus)?)?)\.?\s*(\d+)", s)
    question = int(q.group(1)) if q else None
    article = int(a.group(1)) if a else None
    if question is None:  # compact "90.1" or "90, 1"
        m = re.search(r"(\d+)\s*[.,]\s*(\d+)", s) or re.search(r"(\d+)", s)
        if m:
            question = int(m.group(1))
            article = int(m.group(2)) if m.lastindex and m.lastindex >= 2 else article
    if question is None:
        return None
    section = None
    if reply:
        section = f"ad {reply.group(1)}"
    elif sec:
        if sec.group(1):
            section = f"obj {sec.group(1)}"
        elif sec.group(2):
            section = "sed contra"
        elif sec.group(3):
            section = "co"
        elif sec.group(4):
            section = "prologue"
    return SummaPlace(part, question, article, section)


# --- Bible -------------------------------------------------------------------------------

_CV = re.compile(r"(\d+)\s*(?::\s*(\d+)(?:\s*[-–]\s*(?:(\d+)\s*:\s*)?(\d+))?)?(?:\s*[-–]\s*(\d+)(?!\s*:))?")


@dataclass(frozen=True)
class BiblePlace:
    chapter: int
    chapter_end: int
    verse: int | None       # None: the whole chapter(s)
    verse_end: int | None

    def text(self) -> str:
        if self.verse is None:
            return f"{self.chapter}" + (f"-{self.chapter_end}" if self.chapter_end != self.chapter else "")
        end = (f"-{self.chapter_end}:{self.verse_end}" if self.chapter_end != self.chapter
               else (f"-{self.verse_end}" if self.verse_end != self.verse else ""))
        return f"{self.chapter}:{self.verse}{end}"

    def covers(self, c: int, v: int | None) -> bool:
        if not (self.chapter <= c <= self.chapter_end):
            return False
        if v is None or self.verse is None:
            return True
        start = (self.chapter, self.verse)
        end = (self.chapter_end, self.verse_end if self.verse_end is not None else 10**6)
        return start <= (c, v) <= end

    def overlaps(self, other: BiblePlace) -> bool:
        def span(p: BiblePlace) -> tuple[tuple[int, int], tuple[int, int]]:
            return ((p.chapter, p.verse or 0),
                    (p.chapter_end, p.verse_end if p.verse_end is not None else 10**6))
        a0, a1 = span(self)
        b0, b1 = span(other)
        return a0 <= b1 and b0 <= a1


def bible(locator: str) -> BiblePlace | None:
    """"6:8", "6:8-10", "6:8–7:2", "16.18", "2", "2-3". The place must open the locator:
    a Roman or lettered chapter ("v. 3", "xvi. 18", "C:1") is not read, never guessed."""
    text = locator
    if re.match(r"\s*\d+\s*\.\s*\d", locator):  # "16.18" is 16:18, "5.3-7.29" is 5:3-7:29
        text = re.sub(r"(\d+)\s*\.\s*(?=\d)", r"\1:", locator)
    m = _CV.match(text.strip())
    if not m:
        return None
    c = int(m.group(1))
    if m.group(2) is None:
        end = int(m.group(5)) if m.group(5) else c
        return BiblePlace(c, max(c, end), None, None)
    v = int(m.group(2))
    if m.group(4) is None:
        return BiblePlace(c, c, v, v)
    c_end = int(m.group(3)) if m.group(3) else c
    return BiblePlace(c, c_end, v, int(m.group(4)))
