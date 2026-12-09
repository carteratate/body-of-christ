"""Numbered units: each present exactly once, none invented.

One function per numbered family, each returning a SequenceResult of unit ids. A unit id
names one unit (a verse "DAG/13/1", canon "266", article "FP_Q71"); `check_ids` groups a
result into the stable check ids that `known_defects.json` lists.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from checks.coverage import _PassageText, documents_by_file, match_key, measurable
from checks.coverage import split_sentences
from checks.source_text import PAPAL_COLLECTIONS, SourceUnit, withheld_canons
from identity import unit_anchor
from ingest.bible import moves_by_code
from ingest.papal_common import _PARTED, UNNUMBERED, is_shouting
from ingest.pieces import unit_reference
from model import Document

CCC_LAST = 2865
CANON_LAST = 1752
THML_CHAPTER_MIN_CHARS = 100
THML_CHAPTER_MIN_COVERED = 0.5
# A source paragraph number opens a section only when it advances the count by at most
# this much; lower numbers are list items or restarted note numbers.
MAX_SECTION_STEP = 3


@dataclass
class SequenceResult:
    missing: list[str] = field(default_factory=list)
    duplicated: list[str] = field(default_factory=list)
    out_of_range: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.duplicated or self.out_of_range)

    def to_json(self) -> dict:
        return {"missing": self.missing, "duplicated": self.duplicated,
                "out_of_range": self.out_of_range}


def _anchor_base(anchor: str) -> str:
    """The unit an anchor names, without its piece segment (`identity.PIECE_MARK`, 2.1)
    or a pre-2.1 split-piece suffix ("/p2", "-p2"; the Bible's "-2" is stripped by its
    caller)."""
    return re.sub(r"(?:/p\d+|-p\d+)(?:-\d+)?$", "", unit_anchor(anchor))


def _numeric_sort(ids):
    def key(s: str):
        return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]
    return sorted(set(ids), key=key)


# --------------------------------------------------------------------------- Bible

_BIBLE_REF = re.compile(r"^(?P<book>.+?) (?P<c1>\d+)(?::(?P<v1>\d+)(?:–(?:(?P<c2>\d+):)?(?P<v2>\d+))?)?$")


def bible_verses(documents: list[Document], units: list[SourceUnit]) -> SequenceResult:
    """Every USFM verse with text falls inside some passage's verse range, read from
    the passage reference ("Esther 4:4–17", "Genesis 1:1–2:3", "Psalms 23"). A prologue
    ("Sirach, Prologue") cites no verses and is measured by its sentinel. Verses are
    read under the published numbers: the USFM's, moved by `bible_versification.csv`
    where the Nova Vulgata differs (1.4b), in the USFM's order."""
    files = sorted({u.source_file for u in units})
    placed = documents_by_file("bible", documents, files)
    moves = moves_by_code()
    result = SequenceResult()
    for name in files:
        # A Psalm title's unit id ends in "/d": unnumbered, so not a verse.
        verses = [u.unit_id for u in units
                  if u.source_file == name and u.region == "body" and u.unit_id
                  and u.unit_id.rsplit("/", 1)[-1].isdigit()]
        code = verses[0].split("/")[0] if verses else ""
        if code in moves:
            verses = [_moved(v, moves[code]) for v in verses]
        order = {v: i for i, v in enumerate(verses)}
        by_chapter: dict[int, list[int]] = defaultdict(list)
        for v in verses:
            _, c, n = v.split("/")
            by_chapter[int(c)].append(int(n))
        hits: Counter = Counter()
        for doc in placed[name]:
            seen: set[str] = set()
            for p in doc.passages:
                base = _anchor_base(re.sub(r"-\d+$", "", p.anchor))
                if (base, p.reference) in seen:
                    continue
                seen.add((base, p.reference))
                if p.reference.endswith(", Prologue"):
                    continue                 # Sirach's prologue: unnumbered, no verses (1.4a)
                m = _BIBLE_REF.match(unit_reference(p.reference))
                if not m:
                    result.out_of_range.append(f"{code}:{p.reference}")
                    continue
                c1 = int(m["c1"])
                if m["v1"] is None:          # a whole chapter
                    span = [f"{code}/{c1}/{n}" for n in by_chapter.get(c1, [])]
                    if not span:
                        result.out_of_range.append(f"{code}/{c1}")
                else:
                    v1 = int(m["v1"])
                    c2 = int(m["c2"]) if m["c2"] else c1
                    v2 = int(m["v2"]) if m["v2"] else v1
                    first, last = f"{code}/{c1}/{v1}", f"{code}/{c2}/{v2}"
                    for end in (first, last):
                        if end not in order:
                            result.out_of_range.append(end)
                    if first in order and last in order:
                        span = verses[order[first]:order[last] + 1]
                    else:
                        span = [v for v in verses
                                if (c1, v1) <= tuple(map(int, v.split("/")[1:])) <= (c2, v2)]
                hits.update(span)
        result.missing += [v for v in verses if not hits[v]]
        result.duplicated += [v for v in verses if hits[v] > 1]
    return result


def _moved(unit_id: str, moves: dict[tuple[int, int], tuple[int, int]]) -> str:
    code, c, v = unit_id.split("/")
    c, v = moves.get((int(c), int(v)), (int(c), int(v)))
    return f"{code}/{c}/{v}"


# --------------------------------------------------------------------------- Catechism

_CCC_REF = re.compile(r"§(\d+)(?:–(\d+))?")


def ccc_paragraphs(documents: list[Document]) -> SequenceResult:
    """Paragraphs 1 to 2865 each present once, read from passage references
    ("CCC §1–5", "CCC §12, §14", "CCC §2267 (part 1 of 2)") and unit labels. The pieces
    of one unit each cite their own paragraphs (1.6), so a unit counts the union of its
    pieces'; a paragraph two pieces share counts once. History passages (rule F) repeat
    a paragraph on purpose and are not counted."""
    counts: Counter = Counter()
    for doc in documents:
        by_unit: dict[str, set[int]] = {}
        for p in doc.passages:
            if p.superseded_by_anchor:
                continue
            numbers = by_unit.setdefault(_anchor_base(p.anchor), set())
            for m in _CCC_REF.finditer(unit_reference(p.reference)):
                lo = int(m[1])
                hi = int(m[2]) if m[2] else lo
                numbers.update(range(lo, hi + 1))
            if p.unit_label:
                numbers.update(int(n) for n in re.findall(r"§(\d+)", p.unit_label))
        for numbers in by_unit.values():
            counts.update(numbers)
    return SequenceResult(
        missing=[str(n) for n in range(1, CCC_LAST + 1) if not counts[n]],
        duplicated=[str(n) for n in range(1, CCC_LAST + 1) if counts[n] > 1],
        out_of_range=[str(n) for n in sorted(counts) if not 1 <= n <= CCC_LAST])


# --------------------------------------------------------------------------- canons

_CANON_ANCHOR = re.compile(r"^can/(\d+)$")
# A canon heading inside a passage's text: "Can. N" at the start of a line or straight
# after a full stop, optionally behind the "n" amendment marker. Cross-references read
# "can. 1376" or "in Can. 312, §1", preceded by a word.
_CANON_HEADING = re.compile(r"(?:^|[\n.])\s*n?Can\.\s*(\d+)")


def canons(documents: list[Document]) -> SequenceResult:
    """Canons 1 to 1752 each the subject of exactly one passage anchored can/<n>, and
    no passage whose text holds another canon's "Can. <m>" heading. A canon whose
    heading sits inside another canon's passage is reported as duplicated. A canon the
    removal registry retires for having no English (rule E, 1.5b) must have no passage:
    it is not missing, and a passage for it is out of range."""
    withheld = {int(n) for n in withheld_canons()}
    anchored: Counter = Counter()
    glued: list[str] = []
    for doc in documents:
        for p in doc.passages:
            m = _CANON_ANCHOR.match(_anchor_base(p.anchor))
            own = int(m[1]) if m else None
            if own is not None:
                anchored[own] += 1
            for h in _CANON_HEADING.finditer(p.content):
                if int(h[1]) != own:
                    glued.append(h[1])
    duplicated = [str(n) for n in sorted(anchored) if anchored[n] > 1] + glued
    return SequenceResult(
        missing=[str(n) for n in range(1, CANON_LAST + 1)
                 if not anchored[n] and n not in withheld],
        duplicated=_numeric_sort(duplicated),
        out_of_range=[str(n) for n in sorted(anchored)
                      if not 1 <= n <= CANON_LAST or n in withheld])


# --------------------------------------------------------------------------- Summa

def summa_articles(documents: list[Document], units: list[SourceUnit],
                   articles: list[tuple[str, str, str, str]]) -> SequenceResult:
    """Every article in summa.xml built exactly once, and no built article the source
    lacks. `articles` is (id, part title, question title, article title) for every div4,
    for every question div3 that holds its text directly ("one article" questions such
    as FP_Q71), whose article title is "", and for the three articles R7 found inside
    another article's div (C-07), under the ids its corrections file gives them.

    A built article is the passages whose `metadata["article"]` names it (1.7): its
    objections, sed contra, answer, replies and split pieces. A source article no
    passage names is missing; one whose passages sit in more than one chapter is
    duplicated; a built article the list lacks is out of range. A question's prologue
    names no article. Repeated text inside one article is 0.1b's duplicate-text rule,
    not this check."""
    chapters: dict[str, set[str]] = defaultdict(set)
    for d in documents:
        for p in d.passages:
            article = (p.metadata or {}).get("article")
            if article:
                chapters[article].add(p.chapter_key)
    ids: Counter = Counter(a[0] for a in articles)
    result = SequenceResult()
    result.missing = [a for a in dict.fromkeys(ids) if a not in chapters]
    result.duplicated = [a for a in dict.fromkeys(ids)
                         if ids[a] > 1 or len(chapters.get(a, ())) > 1]
    result.out_of_range = sorted(a for a in chapters if a not in ids)
    return result


# A question's div id. The Prologue of I-II (FS.i.i) is a div3 holding text directly,
# but a treatise prologue, not a one-article question (1.7).
_SUMMA_QUESTION_ID = re.compile(r"^(FP|FS|SS|TP|XP|AP1|AP2)_Q\d+$")


def summa_article_list(path: str) -> list[tuple[str, str, str, str]]:
    """(id, part, question, article) for the Summa's articles, read from the ThML, and
    the three R7 split out of another article's div (C-07)."""
    from checks.source_text import _read_thml

    root = _read_thml(path)
    out = []
    for div1 in root.iter("div1"):
        part = div1.get("title") or ""
        for div3 in div1.iter("div3"):
            div4s = list(div3.iter("div4"))
            if div4s:
                out += [(d.get("id") or "", part, div3.get("title") or "", d.get("title") or "")
                        for d in div4s]
            elif _SUMMA_QUESTION_ID.match(div3.get("id") or "") and any(
                    len("".join(p.itertext()).strip()) >= THML_CHAPTER_MIN_CHARS
                    for p in div3.iter("p")):
                out.append((div3.get("id") or "", part, div3.get("title") or "", ""))
    from checks.structure import load_summa_corrections

    for art_id, facts in load_summa_corrections().get("articles", {}).items():
        if facts.get("from_div"):
            out.append((art_id, "", "", ""))
    return out


def summa_article_coverage(documents: list[Document], units: list[SourceUnit],
                           article_ids: set[str]) -> dict[str, tuple[int, int]]:
    """Body characters and covered characters per article (div4 id, or div3 id for a
    question holding its text directly), so a long article kept only in part is
    visible. Articles differ in length by two orders of magnitude, so presence alone
    says little about how much of a long one survives."""
    text = _PassageText(documents)
    texts: dict[str, list[str]] = defaultdict(list)
    for u in units:
        # Only articles: a question's introduction sits under the question's id.
        if u.region == "body" and u.unit_id in article_ids:
            texts[u.unit_id].append(u.text)
    return {art: _covered_chars(text, t) for art, t in texts.items()}


# --------------------------------------------------------------------------- § numbers

def source_section_numbers(units: list[SourceUnit]) -> list[int]:
    """The section numbers of an HTML source's body, in order. A number counts only when
    it advances the count by 1 to MAX_SECTION_STEP, or jumps further and the next number
    follows on, so list items ("1. … 2. …") inside a section and restarted note numbers
    are not read as sections."""
    raw = [int(u.unit_id) for u in units
           if u.region == "body" and u.unit_id and u.unit_id.isdigit()]
    out: list[int] = []
    last = 0
    for i, n in enumerate(raw):
        following = raw[i + 1] if i + 1 < len(raw) else None
        # A longer jump counts when the next number continues from it (a gap in the
        # source's numbering, not a stray list item).
        if last < n <= last + MAX_SECTION_STEP or (n > last and following == n + 1):
            out.append(n)
            last = n
    return out


_SECTION_REF = re.compile(r"§(\d+)\s*$")
_PART_REF = re.compile(r"^([IVXL]{1,7}), §\d+$")
_DIVISION_HEADING = re.compile(r"^([IVXL]{1,7})\.\s+[A-Z]")
# 1.3a's number fixes: numbers a source misprints, which it never prints as such, and
# (papal coverage plan, phase 2) one it lost (Ad Extremas §10).
MISPRINTED_NUMBERS = {"aeterni-patris": {21}, "humanae-vitae": {14}, "libertas": {28},
                      "mediator-dei": {106}, "menti-nostrae": {53, 54, 125},
                      "pacem-in-terris": {95}, "sacra-propediem": {2}, "ad-extremas": {10}}
# 1.1's Vatican II numbers: sections the English page numbers otherwise, which the parser
# numbers as the Latin does (Sacrosanctum Concilium's "81." for 87; Optatam Totius's "21."
# for 22, the English printing no 21).
LATIN_NUMBERS = {"vat2-sacrosanctum-concilium": {87}, "vat2-optatam-totius": {22}}
# A paragraph number inside a block, as the parser splits it: after a finished sentence, or
# after a short heading run on to it. A number after a word is a citation ("chapter 2.").
_RUN_ON_NUMBER = re.compile(
    r"(?:(?<=[.!?\"”’)\]])\s+|^(?:[A-Z][\w’'-]*\s+){1,6})(\d{1,3})\.\s+(?=[A-Z“\"])")
_CITATION_END = re.compile(r"\b(?:cf|vol|no|nos|p|pp|n|ch|chap|bk|art|can|sess|sect|cap|tit)\.$",
                           re.IGNORECASE)
_DATING_LINE = re.compile(r"^(?:Given|Done|\[?Dated|From the Vatican|From Rome)\b")
# An address or a salutation, as the parser reads a long greeting: "To examine into the
# nature …" (Mirae Caritatis §1) addresses no one.
_SALUTATION = re.compile(
    r"^To\s+(?:[A-Z]|all\b|the\b)|(?:Greetings?|Blessing|Benediction)[.!:]?$")
_SALUTED = re.compile(r"(?:Greetings?|Blessing|Benediction)[.!:]?$")
_SENTENCE_STOP = re.compile(r"[.!?][\"”’]*$")
# The length of unnumbered prose the parser reads as a first paragraph; after the
# salutation, a finished paragraph of PREFACE_MIN is one however short (Pacem in Terris).
IMPLICIT_FIRST_MIN = 200
PREFACE_MIN = 100


def _opens_with_prose(units: list[SourceUnit]) -> bool:
    """Whether unnumbered prose long enough to be a first paragraph precedes the numbers."""
    saluted = False
    greeted = False     # a salutation or an address has been read
    for u in units:
        if u.region == "body" and u.unit_id:
            return False
        if u.region != "body":
            continue
        text = u.text.strip()
        if len(u.text) > IMPLICIT_FIRST_MIN and not _SALUTATION.search(text):
            return True
        if (saluted or not greeted) and len(text) >= PREFACE_MIN \
                and _SENTENCE_STOP.search(text) and not _SALUTATION.search(text):
            return True
        saluted = bool(_SALUTED.search(text))
        greeted = greeted or bool(_SALUTATION.search(text))
    return False


def numbered_paragraphs(document: Document, units: list[SourceUnit]) -> SequenceResult:
    """The § numbers in a document's passage references match the section numbers in
    its source body: none missing, none twice, and none the source does not have.
    A built number is out of range when it is above the source's last section (which
    catches footnotes read as sections) or appears nowhere in the source body as a
    leading number (a section the adapter invented inside a gap in the numbering)."""
    slug = (document.metadata or {}).get("source_key", "").rsplit("/", 1)[-1]
    if document.collection in PAPAL_COLLECTIONS and slug in UNNUMBERED:
        # It numbers no paragraph and cites by chapter: any § reference is invented.
        return SequenceResult(out_of_range=sorted(
            {m[1] for p in document.passages
             for m in [_SECTION_REF.search(unit_reference(p.reference))] if m}))
    source = source_section_numbers(units)
    # Every leading number in the body, before source_section_numbers sets list items
    # and restarted note numbers aside: a built number found here is not invented.
    in_source = {int(u.unit_id) for u in units
                 if u.region == "body" and u.unit_id and u.unit_id.isdigit()}
    latin = LATIN_NUMBERS.get((document.metadata or {}).get("source_key", "").rsplit("/", 1)[-1],
                              set())
    in_source |= latin
    top = max(source + sorted(latin), default=0)
    # A source numbering from 2 prints its first paragraph without a number (1.3a).
    if document.collection in PAPAL_COLLECTIONS:
        if source[:1] == [2]:
            in_source.add(1)
        slug = (document.metadata or {}).get("source_key", "").rsplit("/", 1)[-1]
        in_source |= MISPRINTED_NUMBERS.get(slug, set())
        in_source |= {int(m.group(1)) for u in units if u.region == "body"
                      for text in [" ".join(u.text.split())]
                      for m in _RUN_ON_NUMBER.finditer(text)
                      if not _CITATION_END.search(text[:m.start(1)].rstrip())}
        # A site numbers the closing date; the parser joins it to the paragraph before.
        dated = {int(u.unit_id) for u in units if u.region == "body" and u.unit_id
                 and u.unit_id.isdigit() and _DATING_LINE.match(u.text.strip())
                 and len(u.text) < 300 and re.search(r"\b(?:1\d{3}|20\d{2})\b|[Pp]ontificate", u.text)}
        source = [n for n in source if n not in dated]
        # Numbers 1.3a recovers are required, not just allowed.
        gaps = {n for a, b in zip(source, source[1:]) for n in range(a + 1, b)}
        recovered = in_source & gaps
        if source[:1] == [2] and _opens_with_prose(units):
            recovered.add(1)
        source = sorted(set(source) | recovered)
    # A division that numbers from 1 again cites "II, §3" (`papal_common._PARTED`): a
    # number repeats across divisions, not within one.
    divided = slug in _PARTED
    built: dict[tuple[str, int], set[str]] = defaultdict(set)
    for p in document.passages:
        ref = unit_reference(p.reference)
        m = _SECTION_REF.search(ref)
        if m:
            label = p.unit_label or ""      # a division only where citation and label agree
            part = _PART_REF.match(label) if divided and ref.endswith(f", {label}") else None
            built[(part[1] if part else "", int(m[1]))].add(_anchor_base(p.anchor))
    if divided:     # the document, not its build or a label
        return _divided_paragraphs(built, units)
    numbers = sorted({n for _, n in built})
    return SequenceResult(
        missing=[str(n) for n in source if n not in numbers],
        duplicated=[f"{part}, {n}" if part else str(n)
                    for part, n in sorted(built, key=lambda k: (k[1], k[0]))
                    if len(built[(part, n)]) > 1],
        out_of_range=[str(n) for n in numbers if n > top or n not in in_source])


def _divided_paragraphs(built: dict[tuple[str, int], set[str]],
                        units: list[SourceUnit]) -> SequenceResult:
    """A document whose divisions each number from 1 (`papal_common._PARTED`): the source's
    (division, number) pairs, read from its "II. EXPECTATIONS …" headings, against the
    built "II, §3" references."""
    source: list[tuple[str, int]] = []
    part = ""
    for i, u in enumerate(units):
        m = _DIVISION_HEADING.match(u.text.strip())
        if m and not u.unit_id:
            # A division is a heading in capitals whose paragraphs number from 1 again, as
            # the parser reads it: Ecclesiae Sanctae's "III. Mortification (NOS. …)" is not.
            first = next((x.unit_id for x in units[i + 1:] if x.region == "body"
                          and x.unit_id and x.unit_id.isdigit()), None)
            if is_shouting(u.text) and first == "1":
                part = m[1]
        elif u.region == "body" and u.unit_id and u.unit_id.isdigit():
            source.append((part, int(u.unit_id)))

    def label(key: tuple[str, int]) -> str:
        return f"{key[0]}, {key[1]}" if key[0] else str(key[1])

    return SequenceResult(
        missing=[label(k) for k in source if k not in built],
        duplicated=[label(k) for k in sorted(built, key=lambda k: (k[1], k[0]))
                    if len(built[k]) > 1],
        out_of_range=[label(k) for k in sorted(built, key=lambda k: (k[1], k[0]))
                      if k not in source])


# --------------------------------------------------------------------------- ThML

def thml_chapters(documents: list[Document], units: list[SourceUnit],
                  editorial: set[str] = frozenset()) -> SequenceResult:
    """Every ThML div holding 100 or more characters of body text of its own is
    represented by its passages: at least THML_CHAPTER_MIN_COVERED of its measured
    characters reach one. The test is by characters, not by any one sentence, because
    divs range from a 100-character greeting to a 66,000-character work, and a long
    dropped work can share a quoted verse or two with the passages around it.
    Divs whose own text is all short sentences cannot be judged and are skipped.

    The editorial divs (`editorial`, from editorial_divs.json, with the divs inside
    them) are the reverse, and stricter: one is reported in `out_of_range` when any of
    its sentences reaches a passage, text that should not be in the corpus under rule
    G. A sentence the file also holds outside the editorial divs is not evidence: an
    editor quoting the Creed, or repeating a translator's note that the adapter prints
    inline (note leakage is measured by coverage, and 1.10b strips it)."""
    text = _PassageText(documents)
    own: dict[str, list[str]] = defaultdict(list)
    edited: dict[str, list[str]] = defaultdict(list)
    elsewhere: list[str] = []          # the file's text outside the editorial divs
    for u in units:
        parts = (u.unit_id or "").split(".")     # dotted ids: "viii.i" is inside "viii"
        owner = next((d for d in (".".join(parts[:n]) for n in range(len(parts), 0, -1))
                      if d in editorial), None) if u.unit_id else None
        if owner:
            edited[owner].append(u.text)
            continue
        elsewhere.append(u.text)
        if u.region == "body" and u.unit_id:
            own[u.unit_id].append(u.text)
    result = SequenceResult()
    if edited:
        outside = _PassageText.from_texts(elsewhere)
        for div_id, texts in edited.items():
            if any(text.find(k) is not None and outside.find(k) is None
                   for t in texts for s in split_sentences(t) if measurable(s)
                   for k in (match_key(s),)):
                result.out_of_range.append(div_id)
    for div_id, texts in own.items():
        if sum(len(" ".join(t.split())) for t in texts) < THML_CHAPTER_MIN_CHARS:
            continue
        measured, covered = _covered_chars(text, texts)
        if measured and covered < THML_CHAPTER_MIN_COVERED * measured:
            result.missing.append(div_id)
    return result


def _covered_chars(text: _PassageText, texts: list[str]) -> tuple[int, int]:
    measured = covered = 0
    for t in texts:
        for s in split_sentences(t):
            if not measurable(s):
                continue
            measured += len(s)
            if text.find(match_key(s)) is not None:
                covered += len(s)
    return measured, covered


# --------------------------------------------------------------------------- check ids

def check_ids(family: str, scope: str, result: SequenceResult) -> dict[str, list[str]]:
    """Group a result into stable check ids → the unit ids behind each. Canons, Catechism
    paragraphs, Summa articles and ThML divs are one check per unit (a div is
    "<collection>/<file>#<div id>"); Bible verses one per chapter; § numbers one per
    source file (`scope`)."""
    out: dict[str, list[str]] = defaultdict(list)
    for kind in ("missing", "duplicated", "out_of_range"):
        for unit in getattr(result, kind):
            if family in ("canons", "ccc_paragraphs", "summa_articles"):
                key = f"sequence.{family}.{kind}:{unit}"
            elif family == "bible_verses":
                key = f"sequence.{family}.{kind}:{'/'.join(unit.split('/')[:2])}"
            elif family == "thml_chapters":
                key = f"sequence.{family}.{kind}:{scope}#{unit}"
            else:
                key = f"sequence.{family}.{kind}:{scope}"
            out[key].append(unit)
    return dict(out)
