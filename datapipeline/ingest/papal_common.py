"""The papal parser (corpus-cleanup 1.3a): one tokenizer and one document builder for the
encyclicals, apostolic exhortations and papal documents collections.

One Document per manifest entry, from vendored HTML (papalencyclicals.net's
`div.entry-content`, vatican.va's `div.documento`). `tokens` walks `p`, `li`, `h2` to `h4`
and `hr` in document order, stops at the endnotes, and types what is left: the greeting
(preamble), prose before the first number (preface), numbered paragraphs, headings and
prayers. A heading opens the section after it, and the top tier of a document's headings
are its chapters. A source that numbers nothing cites by chapter (`piece_reference`), never
by a number the parser would have to invent.

Anchors are not renumbered to match: a unit keeps the anchor its live text has (D1), and
`papal_anchors.json` lists the units whose plain anchor named something else while live.

An adapter is `build_documents(<collection>, <source directory>)` and nothing else, so
its collection stays in `document_id` and no ID moves.
"""
from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from typing import NamedTuple

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

import headings
from config import settings
from identity import anchor as make_anchor, unit_anchor
from ingest.pieces import (ORDINAL_ATTR, Segment, element_locator, name_pieces,
                           number_elements, pack_text, piece_reference, unique_unit_anchors)
from model import Document, Passage
from normalize.boilerplate import strip_boilerplate
from normalize.caps import smart_title_case
from normalize.footnotes import (drop_caller_elements, strip_bare_callers,
                                 strip_footnote_markers, strip_note_callers)
from normalize.text import clean_text, repair_sentence_joins
from registry import ANCHOR_SCHEME, drop_removed, removed_document_ids, resolve_document_id

log = logging.getLogger(__name__)

# "12. Text", "10 . Text", and "131.Later" where the source left out the space (not "1.5").
_NUM = re.compile(r"^(\d{1,4})\s*\.(?=\s|$|[^\d\s])\s*(.*)", re.DOTALL)
_UNDOTTED = re.compile(r"^(\d{1,3})\s+([A-Z“\"].*)", re.DOTALL)
_ROMAN = re.compile(r"^[IVX]+\.\s+\S")
# An article's number on its own line ("Art. 1."), heading a motu proprio's norms (5.4).
_ARTICLE = re.compile(r"^Art\.\s*\d+\.?$")
# A short line closing on a Scripture reference: a heading quoting the verse.
_CITED_LINE = re.compile(r"\([^)]*\d+:\d+[^)]*\)$")
_BARE_NUMERAL = re.compile(r"^[IVX]+\.?$")
# A Roman numeral `smart_title_case` lowered with the point after it.
_ROMAN_WORD = re.compile(r"\b(?:Ii|Iii|Iv|Vi|Vii|Viii|Ix|Xi|Xii|Xiii)\b")
# A small letter opening the words after a numeral, a dash or a quotation mark.
_WORD_OPENING = re.compile(r"(?<=\s-\s)[a-z]|(?<=[“\"])[a-z]")
_NUMERAL_OPENING = re.compile(r"^(?:[IVX]+\.|\d+\.?|Part|Chapter) [a-z]")
_LABEL_CITATION = re.compile(r"^(.*?)(\s*\([^)]*\d[^)]*\).*)?$", re.DOTALL)
_BUCKET = 20
# A number counts as the next paragraph within this step, or further when the number
# after it follows on (a gap in the source's numbering, not a stray list item).
_MAX_STEP = 5
# papalencyclicals.net page chrome (nav/footer boilerplate that pollutes the stream and
# otherwise masquerades as bold section headers).
_CHROME = re.compile(
    r"automatically notified|more information about this site|fan of our facebook"
    r"|^search tips$|^sitemap$|return to (?:the )?home|^copyright\s*©|^©\s*copyright"
    r"|^last updated\b|^the holy see$", re.IGNORECASE)
_NOTES_HEADING = re.compile(r"^(?:END)?NOTES?$|^FOOTNOTES?$|^REFERENCES:?$", re.IGNORECASE)
# The same heading run on to the end of the last paragraph.
_TRAILING_NOTES_HEADING = re.compile(r"\s*REFERENCES:?\s*$")
# A list of the document's contents printed after its text.
_CONTENTS_HEADING = re.compile(r"^(?:INDEX|CONTENTS|TABLE OF CONTENTS)$", re.IGNORECASE)
_NOTE_TARGET = re.compile(r"^_(?:ftn|edn)\d+$")
# Note 1 as "[1]", "(1)", "1.", "1 " or "1)" (Vicesimus Quintus Annus: "1) AAS 56 …").
_NOTE_ONE = re.compile(r"^\s*(?:[\[(]\s*1\s*[\])]|1\s*\.|1\s*\)|1\s)")
# Tags that sit inside a line of text, tags that break one, and tags that hold blocks.
_INLINE = ("i", "em", "b", "strong", "span", "a", "u", "sup", "sub", "br")
_BLOCKS = ("p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "div", "blockquote", "table", "hr")
_CONTAINERS = ("div", "font", "blockquote", "td", "span")
# How far after an <hr> the first note may sit.
_HR_REACH = 3
# Numbers that restart this low with entries this short are notes the source left unmarked.
_RESET_MAX = 3
_RESET_MEAN_CHARS = 150

# An unnumbered short line reads as a heading: no final punctuation, a capital first.
_HEADING_MAX = 90
_FINAL_PUNCTUATION = re.compile(r"[.!?:;,\"”’)\]…]$")
_NUMBERED_HEADING_MAX = 80
_BOLD_HEADING_MAX = 200
# As `structure.CHAPTER_SIZE_LIMIT`: no document should open with this much under one label.
_LONG_OPENING = 50_000
# Headings that name a division of the document. A document printing at least two has
# them as its chapters and every other heading opens a section inside one.
_MAJOR = re.compile(
    r"^(?:(?:CHAPTER|Chapter|PART|Part|SECTION|Section|INTRODUCTION|Introduction|CONCLUSION"
    r"|Conclusion|PREFACE|Preface|PROLOGUE|Prologue|PROEM|Proem|EPILOGUE|Epilogue)\b"
    r"|[IVXL]+\.?\s+\S|[IVXL]+$|[A-Z][a-z]+ (?:Part|Chapter)\b|(?:FIRST|SECOND|THIRD|FOURTH"
    r"|FIFTH|SIXTH) (?:PART|CHAPTER)\b)")
# A division marker with no title of its own: the next heading is its title.
_BARE_MAJOR = re.compile(
    r"^(?:(?:CHAPTER|Chapter|PART|Part|SECTION|Section)\s+\S+|[IVXL]+\.?|[A-Z][a-z]+ "
    r"(?:Part|Chapter)|(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH) (?:PART|CHAPTER))\.?:?$")
_DIVISION = re.compile(r"^(?:CHAPTER|Chapter|PART|Part)\b")
_INTRODUCTION = re.compile(r"(?:INTRODUCTION|Introduction|PREFACE|Preface|PROLOGUE|Prologue)\b")
_CONCLUSION = re.compile(r"(?:CONCLUSION|Conclusion)\b")
_PRAYER = re.compile(r"\bprayer\b", re.IGNORECASE)
# The greeting of a papal letter: its address, its salutation.
_GREETING = re.compile(
    r"^(?:To\b|Venerable\b|Beloved\b|Dearly\b|Dear\b|My (?:dear|beloved)\b|Greetings?\b|Health\b"
    r"|Clement\b|Our Greetings"
    r"|Pius\b|Gregory\b|Leo\b|Benedict\b)|(?:Greetings?|Blessing|Benediction)[.!:]?$")
# A long paragraph is a greeting only as an address or when it ends in the salutation.
# An address names whom it is to ("To Our Venerable Brethren", "To all the Patriarchs"),
# which "To examine into the nature …" (Mirae Caritatis §1) does not.
_LONG_GREETING = re.compile(
    r"^To\s+(?:[A-Z]|all\b|the\b|my\b)|(?:Greetings?|Blessing|Benediction)[.!:]?$")
_SALUTATION = re.compile(r"(?:Greetings?|Blessing|Benediction)[.!:]?$")
_PREFACE_MIN = 100
_SENTENCE_END = re.compile(r"[.!?…;:,][\"”’)]*$")
# A "[N-M]" paragraph range, which only a table of contents prints.
_CONTENTS_RANGE = re.compile(r"\[\d+\s*[-–]\s*\d+\]")
_SENTENCE_STOP = re.compile(r"[.!?][\"”’]*$")
_IMPLICIT_MIN = 200
# Text under a heading shorter than this is an epigraph, whatever follows it.
_EPIGRAPH_MAX = 200
_DATING = re.compile(r"^(?:Given\b|Done\b|\[?Dated\b|From the Vatican\b|From Rome\b|From Castel Gandolfo\b)")
# What marks a dating line as a date, in a line short enough to be one.
_DATED = re.compile(r"\b(?:1[0-9]{3}|20[0-9]{2})\b|[Pp]ontificate")
_DATE_CARD_MAX = 300
# A citation's abbreviation: the number after it is no paragraph ("see vol. 2.").
_CITATION_END = re.compile(r"\b(?:cf|vol|no|nos|p|pp|n|ch|chap|bk|art|can|sess|sect|cap|tit)\.$",
                           re.IGNORECASE)
_SIGNED = re.compile(r"^.{0,30}\b(?:Pope|PP)\.?$")
_SHORT_PASSAGE = 20
# A signature line: a pope's name.
_SIGNATURE_MAX = 40

# Where a source runs on past the end of the document (C-06). The extracts the site
# appends after the Syllabus's last proposition are not the Syllabus.
_LAST_PARAGRAPH = {"syllabus-of-errors": 80}
# Where a list ends and the document's own prose follows it, unnumbered (C-01).
_LIST_END = {"exsurge-domine": 41}
# Documents that number no paragraph: the numbers they print open their parts ("1. GENERAL
# INSTRUCTION", Miranda Prorsus) or their norms ("I. 1. By divine law", Paenitemini), so
# they are read as unnumbered and cite by chapter (papal coverage plan, phase 1).
UNNUMBERED = frozenset({"miranda-prorsus", "paenitemini", "the-ideal-film"})
# Documents whose numbered paragraphs are followed, under a heading, by norms numbered
# "n. 1—" to "n. 20—" (Indulgentiarum Doctrina): the heading that opens them. Each norm is
# a unit of its own, cited "Norm 1", and what follows the last norm (transitional norms,
# the dating) is the document's conclusion (papal coverage plan, phase 1).
_NORMS_FROM = {"indulgentiarum-doctrina": "NORMS"}
# A papal document (not Church law's) whose numbered text is followed by articles, read as
# the laws are (`tokens(articles=True)`): Vultum Dei Quaerere's "Conclusion and Regulations".
WITH_ARTICLES = frozenset({"vultum-dei-quaerere"})
_NORM = re.compile(r"^n\.\s?(\d{1,2})\s?[—–]\s*")
# A pope's signature line ("PIUS XII POPE", "PAUL VI", "PIUS PP. XI"), which closes the text
# above it. The same pattern is health_patterns.json's R9 `signature`.
_INTITULATION = re.compile(r"\bSERVANT OF THE SERVANTS OF GOD\b")
# The address a capitals masthead carries after its subject ("ENCYCLICAL OF POPE PIUS XI ON
# OPPRESSION OF THE CHURCH OF SPAIN TO THE EMINENT CARDINALS: …"): from the " TO " that
# names whom the letter is to, by a title within two words.
_MASTHEAD_ADDRESS = re.compile(
    r"\s(TO\s(?:(?:OUR|THE|HIS|ALL|THEIR)\s){0,2}(?:VENERABLE|EMINENT|BELOVED|HIS EMINENCE|"
    r"PATRIARCHS|ARCHBISHOPS|BISHOPS|CARDINALS?)\b.*)$")


def _masthead_address(text: str) -> str | None:
    """The address in a capitals masthead, or None."""
    m = _MASTHEAD_ADDRESS.search(text)
    # The older mastheads ("ENCYCLICAL OF POPE …") end with the address; a modern one sets
    # its address and subject otherwise, and prints its greeting as text.
    if not m or not is_shouting(text) or " ON " in m.group(1) \
            or "ENCYCLICAL OF POPE" not in text:
        return None
    return m.group(1).strip()
_FIRST_PAREN_CALLER = re.compile(r"\S\s?\(\d{1,2}\)")
_POPE_SIGNATURE = re.compile(r"^(?:LEO|PIUS|BENEDICT|BENEDICTUS|GREGORY|CLEMENT|JOHN|PAUL|FRANCIS|IOANNES|PAULUS)(?: [A-Z]+)*(?: PP\.)? [IVXL]+\.?(?: POPE)?$")
# A numbered part's heading in capitals, in those documents.
_PART_HEADING = re.compile(r"^\d{1,2}\.\s+[A-Z][A-Z ,'’-]+$")
# Documents whose headings are marked in their passages (#445): 5.4's additions. The rest
# of the papal collection keeps its headings unmarked until #445 marks it as a whole.
_MARKED_HEADINGS = frozenset({"amoris-laetitia", "ubicumque-et-semper"})
# Where an unnumbered document's closing formula starts after its last article (5.4):
# its opening words. It is the document's conclusion, not part of that article.
_CLOSING_FROM = {"ubicumque-et-semper": "I order that all that has been established"}
# Site text inside a document (C-05), cut from the first match to the end of its unit.
_SITE_CUT = {
    "cum-sancta-mater-ecclesia": re.compile(r"\s*Perform bulk operations\b.*$", re.DOTALL),
    "exsurge-domine": re.compile(r"\s*\{.*$", re.DOTALL),
    # The page's own source note, under the signature (papal coverage plan, phase 2).
    "allorche-fummo-chiamati": re.compile(r"\s*\*AAS 7 \(1915\) p\.375-377\.\s*$"),
    # The site's credits under the signature (papal coverage plan, phase 2b).
    "aeterna-dei-sapientia": re.compile(r"\s*LATIN TEXT: Acta Apostolicae Sedis\b.*$", re.DOTALL),
}
# Lines an editor or translator wrote about the document (C-18), never emitted.
# An editor's lead-in, not the text: "Following is the text of the joint Catholic-Orthodox
# declaration, approved by …" (the Joint Catholic–Orthodox Declaration of 1965).
_EDITORIAL = re.compile(r"Holy Father addressed|Translation by"
                        r"|^Following is the text of the joint Catholic-Orthodox declaration\b")
_ENTITY_FIXES = {"&quuot;": "”"}
# A caller set with spaces inside its brackets ("De Incarnatione Domini ( 6 ) against the
# Nestorians", Aeterna Dei Sapientia §5).
_SPACED_CALLER = re.compile(r" \( \d{1,3} \)(?=[\s.,;:])")
# The number as misprinted, which a fix replaces: "Z 1. ", "1 4. " (split by markup), "28, ".
_MISPRINTED_NUMBER = re.compile(r"^(?:[A-Z] )?\d[\d ]*[.,]\s+")
# Printed numbers that are misprints, keyed by the paragraph's opening words (as 1.1's
# section fixes are): the number the run of paragraphs leaves free for them.
_NUMBER_FIXES = {
    "aeterni-patris": {"Z 1. But": 21},
    "humanae-vitae": {"1 4. Therefore": 14},
    "libertas": {"28, The Church": 28},
    "mediator-dei": {"100. These methods": 106},
    "menti-nostrae": {"63. Still another": 53, "64. Finally, We wish": 54,
                      "126. Ordinarily": 125},
    "pacem-in-terris": {"90. In the first place": 95},
    "sacra-propediem": {"1. In the next place": 2},
    # A paragraph whose number, and its opening words, vatican.va lost (papal coverage
    # plan, phase 2): numbered as the run leaves it, its text as printed.
    "ad-extremas": {"fitting that Europeans make": 10},
}
# Documents whose text is vatican.va's translation in place of papalencyclicals.net's
# (1.3c): each unit keeps its anchor and ID where it is the same paragraph (aligned by
# `scripts/align_editions.py` and reviewed), and declares its text replaced for the release
# report's stability check. None marks every unit; a set names the units whose text changed
# where the rest of the document is the same translation.
TEXT_REPLACED = "vatican.va replaces papalencyclicals.net"
_NEW_TRANSLATION: dict[str, frozenset[str] | None] = {
    "ecclesiam-suam": None,
    "humanae-vitae": None,
    "mysterium-fidei": None,
    "pacem-in-terris": None,
    "pascendi-dominici-gregis": None,
}
# Sources that print their callers as plain numbers after a sentence.
_BARE_CALLERS = ("annus-qui-hunc", "mulieris-dignitatem")

# Sources whose HTML lost the space at each of its line ends (vatican.va's Divinum Illud
# Munus and Mirae Caritatis: "We haveseen good"). The space goes back only in the words
# `papal_spaces.json` lists, and after a comma or semicolon run into a word. Nothing else
# changes. The first two documents' words were checked against papalencyclicals.net's text
# of the same translation (1.3c); the papal coverage plan's phase 2 pages' were found as
# words the dictionary does not know that part into two it does, reviewed by hand, Latin
# and names left as printed.
_SPACES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "papal_spaces.json")
with open(_SPACES_FILE, encoding="utf-8") as _f:
    _LOST_SPACES: dict[str, dict[str, str]] = json.load(_f)
_JOINED = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_LOST_SPACE_AFTER_PUNCTUATION = re.compile(r"(?<=[a-z])([,;])(?=[A-Za-z])")

# Units whose plain anchor is taken: while live it named other text, so the unit keeps
# the anchor holding its own ID, or takes one never live (D1). Keyed by slug, then by the
# plain anchor's last part: "preamble", "preface" or the paragraph's number as a string.
_ANCHOR_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "papal_anchors.json")
with open(_ANCHOR_FILE, encoding="utf-8") as _f:
    _UNIT_ANCHORS: dict[str, dict[str, str]] = json.load(_f)


class Token(NamedTuple):
    kind: str     # preamble, preface, section, heading, epigraph, para, text, prayer, closing
    number: int | None
    text: str
    segments: list[Segment]
    part: str | None = None     # the division that numbers it from 1 again ("II")


class _Item(NamedTuple):
    el: object
    text: str
    segment: Segment


def strip_leading_caps(text: str) -> str:
    """Drop a leading run of ALL-CAPS words (a Latin incipit / title masthead that
    shares a paragraph with the greeting, e.g. 'IOANNES PAULUS PP. II EVANGELIUM
    VITAE To the Bishops…' → 'To the Bishops…'). Stops at the first word with a
    lowercase letter, so normal greetings ('To Our…', 'Venerable…') are untouched."""
    words = text.split()
    i = 0
    while i < len(words):
        letters = [c for c in words[i] if c.isalpha()]
        if letters and all(c.isupper() for c in letters):
            i += 1
        else:
            break
    return " ".join(words[i:])


def is_shouting(text: str) -> bool:
    """True for an ALL-CAPS masthead line (e.g. 'ENCYCLICAL LETTER … OF THE
    SUPREME PONTIFF …'); used to keep the document title block out of the
    preamble passage. Mixed-case greetings (~0–15% caps) are kept."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 8:
        return False
    return sum(c.isupper() for c in letters) / len(letters) >= 0.7


def _is_bold_only(p) -> bool:
    kids = [c for c in p.children if getattr(c, "name", None)]
    bare = "".join(str(c) for c in p.children if not getattr(c, "name", None)).strip()
    t = p.get_text(strip=True)
    return (len(kids) == 1 and kids[0].name in ("b", "strong")
            and not bare and len(t) >= 8 and not t.endswith(":"))


def _is_centered(p) -> bool:
    return (p.get("align") or "").lower() == "center" \
        or "center" in (p.get("style") or "").lower()


def _is_italic_only(p) -> bool:
    kids = [c for c in p.children if getattr(c, "name", None)]
    bare = "".join(str(c) for c in p.children if not getattr(c, "name", None)).strip()
    return len(kids) == 1 and kids[0].name in ("i", "em") and not bare


def _all_link(el) -> bool:
    links = sum(len(a.get_text(strip=True)) for a in el.find_all("a"))
    return links >= len(el.get_text(strip=True)) > 0


def _short_line(text: str, limit: int = _HEADING_MAX) -> bool:
    return (0 < len(text) < limit and text[:1].isupper()
            and not _FINAL_PUNCTUATION.search(text))


# --------------------------------------------------------------------------- the stream

def _main(soup):
    """The element holding the document, as `checks.source_text` reads it."""
    for selector in ("div.entry-content", "div.documento"):
        found = soup.select(selector)
        if found:
            return max(found, key=lambda e: len(e.get_text(" ", strip=True)))
    return soup.body or soup


def _number_list_items(soup) -> None:
    """List items are named apart from `number_elements`' body elements (`l<k>`, the
    item's ordinal among the file's `<li>`), so reading them moves no `e<k>` locator."""
    for k, li in enumerate(soup.find_all("li"), 1):
        li[ORDINAL_ATTR] = f"l{k}"


def _wrap_loose_text(main) -> None:
    """Text sitting directly in a container, not in a block: lxml closes a `<p>` at a
    `<center>` and leaves the rest of its text loose, and some vatican.va pages set a
    paragraph straight in a `<font>`. Each run of it becomes a paragraph (`b<k>`, its
    ordinal in the file). The `<center>`s of papalencyclicals.net, lines the site adds,
    and vatican.va's language bar go."""
    for tag in main.find_all("center", recursive=False) + main.select("div.translation-field"):
        tag.decompose()
    k = 0

    def close(run: list) -> None:
        nonlocal k
        if "".join(str(n) for n in run).strip():
            k += 1
            wrapper = run[0].wrap(Tag(name="p"))
            for node in run[1:]:
                wrapper.append(node)
            wrapper[ORDINAL_ATTR] = f"b{k}"

    for container in [main] + main.find_all(_CONTAINERS):
        if container.find_parent(["p", "li", "h2", "h3", "h4"]) is not None:
            continue
        run: list = []
        for node in list(container.children):
            if isinstance(node, Comment):
                continue
            # Inline markup holding blocks (vatican.va's `<span class="text">` around a
            # whole letter's paragraphs, Laetamur Magnopere) is a container, not text.
            if isinstance(node, NavigableString) \
                    or (node.name in _INLINE and node.find(_BLOCKS) is None) \
                    or (node.name == "font" and node.find(_BLOCKS) is None):
                run.append(node)
            else:
                close(run)
                run = []
        close(run)


def _locator(el) -> str:
    return element_locator(el) if el[ORDINAL_ATTR].isdigit() else el[ORDINAL_ATTR]


def _stream(main) -> list:
    """`p`, `li`, `h2` to `h4` and `hr` in document order, each block read once: an
    element whose ancestor is in the stream is skipped. A list item holding paragraphs is
    read through them, under their own locators."""
    out, taken = [], set()
    for el in main.find_all(["p", "li", "h2", "h3", "h4", "hr"]):
        if el.name == "li" and el.find("p") is not None:
            continue
        if id(el) in taken or any(id(parent) in taken for parent in el.parents):
            continue
        rule = el.find("hr") if el.name != "hr" else None
        if rule is not None and not el.get_text(strip=True):
            # A rule set inside inline markup (vatican.va's Quas Primas: `<i><font><hr>`),
            # which lxml moves into an empty paragraph: the rule is what the block holds.
            el = rule
        taken.add(id(el))
        out.append(el)
    return out


# A rule typed as underscores, which some pages set before the first note in its paragraph
# (Desiderio Desideravi: "_____ <br/><br/> <a name="_ftn1">[1]</a> Cf. …").
_UNDERSCORE_RULE = re.compile(r"^_{5,}$")


def _is_note_target(el) -> bool:
    first = next((c for c in el.children
                  if getattr(c, "name", None) or str(c).strip()), None)
    while first is not None and not getattr(first, "name", None) \
            and _UNDERSCORE_RULE.match(str(first).strip()):
        first = next((c for c in first.next_siblings
                      if (getattr(c, "name", None) not in (None, "br"))
                      or (not getattr(c, "name", None) and str(c).strip())), None)
    while getattr(first, "name", None) in ("sup", "font", "span", "b", "i"):
        first = next((c for c in first.children
                      if getattr(c, "name", None) or str(c).strip()), None)
    return getattr(first, "name", None) == "a" and bool(_NOTE_TARGET.match(first.get("name") or ""))


def _short_list_after(stream: list) -> bool:
    """Whether what follows is a list of short entries: notes that `<ol>` numbers."""
    entries = []
    for el in stream:
        if el.name != "li":
            break
        entries.append(len(el.get_text(" ", strip=True)))
    return bool(entries) and sum(entries) / len(entries) < _RESET_MEAN_CHARS


def _past_dating(stream: list, i: int) -> int:
    """`i`, or past the dating line a page sets after its rule, before the notes."""
    while i < len(stream) and _DATING.match(stream[i].get_text(" ", strip=True)):
        i += 1
    return i


def _notes_cut(stream: list) -> int:
    """The index in `stream` where the endnotes start, or its length. An `<hr>` counts
    only once a numbered paragraph, or on an unnumbered page a paragraph of text, has
    passed: mastheads rule themselves off too."""
    numbered = False
    prose = False       # an unnumbered page's text has begun (its masthead rules come first)
    unnumbered = not any(el.name != "hr" and _NUM.match(el.get_text(" ", strip=True))
                         for el in stream)
    for i, el in enumerate(stream):
        if el.name == "hr":
            if numbered or prose:
                following = [x for x in stream[i + 1:i + 1 + _HR_REACH] if x.name != "hr"]
                # On an unnumbered page only a first note says so: a short list after its
                # rule may be a table of contents (Evangelii Gaudium).
                if any(_NOTE_ONE.match(x.get_text(" ", strip=True)) for x in following) \
                        or (numbered and _short_list_after(stream[i + 1:])):
                    return _past_dating(stream, i + 1)
            continue
        text = el.get_text(" ", strip=True)
        if _NOTES_HEADING.match(text) or _is_note_target(el) \
                or (numbered and _CONTENTS_HEADING.match(text)):
            return i
        if _NUM.match(text):
            numbered = True
        prose = prose or (unnumbered and len(text) > _IMPLICIT_MIN)
    return len(stream)


def _chain(numbers: list[tuple[int, int]]) -> set[int]:
    """Which numbered items are the document's paragraphs: the longest strictly rising
    run through `numbers` ((index in the stream, number)), whose steps a section number
    can take. On a tie the later item wins, since a list in a section precedes the
    section's successor (… 5, list 1 to 7, 6, 7 …) and a table of contents the text."""
    best: list[int] = [1] * len(numbers)
    prior: list[int | None] = [None] * len(numbers)
    for j, (_, n) in enumerate(numbers):
        following = numbers[j + 1][1] if j + 1 < len(numbers) else None
        for i in range(j):
            m = numbers[i][1]
            if m < n and (n - m <= _MAX_STEP or following == n + 1) \
                    and best[i] + 1 >= best[j]:
                best[j], prior[j] = best[i] + 1, i
    if not best:
        return set()
    at: int | None = max(range(len(best)), key=lambda j: (best[j], j))
    chain = set()
    while at is not None:
        chain.add(numbers[at][0])
        at = prior[at]
    return chain


def _list_numbers(items: list[_Item]) -> dict[int, int]:
    """For a source that prints no numbers in its text: the numbers its `<ol>` items
    render with, honouring `start`, for the items of each list."""
    out: dict[int, int] = {}
    seen: dict[int, int] = {}
    for i, item in enumerate(items):
        if item.el.name != "li" or item.el.parent.name != "ol":
            continue
        parent = item.el.parent
        count = seen.get(id(parent), 0)
        seen[id(parent)] = count + 1
        out[i] = int(parent.get("start") or 1) + count
    return out


# A misprint that hides what a paragraph is, by document: the printed opening words and
# the words meant ("T o the eminent Cardinals", Maximam Gravissimamque, whose address the
# parser then reads as its address; papal coverage plan, phase 2).
_OPENING_FIXES = {"maximam-gravissimamque": {"T o the eminent Cardinals": "To the eminent Cardinals"}}


# A masthead a page prints in ordinary case, line by line, by document (papal coverage
# plan, phase 2): not text.
_MASTHEAD_LINES = {"drawing-new-maps-of-hope": frozenset({
    "Apostolic Letter", "of Pope Leo XIV on the occasion",
    "of the 60th Anniversary of the Conciliar Declaration", "Gravissimum educationis"})}


def _fix_numbers(items: list[_Item], slug: str | None) -> list[_Item]:
    out = []
    masthead = _MASTHEAD_LINES.get(slug, frozenset())
    for item in items:
        if item.text in masthead:
            continue
        for printed, meant in _OPENING_FIXES.get(slug, {}).items():
            if item.text.startswith(printed):
                text = meant + item.text[len(printed):]
                item = item._replace(text=text, segment=Segment(item.segment.locator, text))
        for opening, n in _NUMBER_FIXES.get(slug, {}).items():
            if item.text.startswith(opening):
                printed = _MISPRINTED_NUMBER.match(item.text)
                text = f"{n}. {item.text[printed.end() if printed else 0:]}"
                log.info("%s: %r is paragraph %d", slug, opening, n)
                item = item._replace(text=text, segment=Segment(item.segment.locator, text))
        out.append(item)
    return out


def _split_run_on(items: list[_Item], numbered: dict[int, tuple[int, str]]) -> list[_Item]:
    """A paragraph whose number sits inside the block before it ("… his mercy." <br> "37. The
    Church"): where the run of numbers has a gap, the block splits at the missing number."""
    out = list(items)
    keys = sorted(numbered)
    for a, b in reversed(list(zip(keys, keys[1:]))):
        missing = range(numbered[a][0] + 1, numbered[b][0])
        for n in reversed(missing):
            cut = re.compile(rf"(?<=[.!?\"”’)\]])\s+(?={n}\.\s+[A-Z“\"])")
            # A short head before the number is a heading run on to it.
            cut_short = re.compile(rf"^(?:[A-Z][\w’'-]*\s+){{1,6}}(?={n}\.\s+[A-Z“\"])")
            for i in range(b - 1, a - 1, -1):
                found = [x for x in cut.finditer(out[i].text)
                         if not _CITATION_END.search(out[i].text[:x.start()])]
                m = found[0] if found else cut_short.search(out[i].text)
                if m:
                    head, tail = out[i].text[:m.start()].rstrip() or out[i].text[:m.end()].rstrip(), \
                        out[i].text[m.end():]
                    loc = out[i].segment.locator
                    out[i:i + 1] = [out[i]._replace(text=head, segment=Segment(loc, head)),
                                    out[i]._replace(text=tail, segment=Segment(loc, tail))]
                    break
    return out


def _numbered(items: list[_Item]) -> dict[int, tuple[int, str]]:
    """Index in `items` to (number, text without it), for the document's paragraphs."""
    matches = {i: _NUM.match(item.text) for i, item in enumerate(items)}
    numbers = [(i, int(m.group(1))) for i, m in matches.items() if m]
    # The same number twice running is a misprint: the second continues the first. After a
    # short line, the first was a line of a table of contents.
    numbers = [x for k, x in enumerate(numbers) if k == 0 or numbers[k - 1][1] != x[1]
               or len(items[numbers[k - 1][0]].text) < _NUMBERED_HEADING_MAX]
    chain = _chain(numbers)
    if chain:
        found = {i: (int(matches[i].group(1)), matches[i].group(2).strip()) for i in chain}
        return _undotted(items, found)
    return {i: (n, items[i].text) for i, n in _list_numbers(items).items()}


def _undotted(items: list[_Item], numbered: dict[int, tuple[int, str]]) -> dict[int, tuple[int, str]]:
    """Paragraphs whose printed number lost its point ("14 If we read"), only where the
    number is the next one and the following paragraph is higher."""
    found = dict(numbered)
    for i, item in enumerate(items):
        m = _UNDOTTED.match(item.text)
        if not m or i in found:
            continue
        before = max((k for k in found if k < i), default=None)
        after = min((k for k in found if k > i), default=None)
        n = int(m.group(1))
        if before is not None and found[before][0] == n - 1 \
                and (after is None or found[after][0] > n):
            found[i] = (n, m.group(2))
    return found


def _reset_cut(items: list[_Item], numbered: dict[int, tuple[int, str]]) -> int:
    """Fallback for notes no marker announces: numbers restarting after the last paragraph
    with entries too short to be text."""
    last = max(numbered, default=-1)
    rest = [(i, _NUM.match(item.text)) for i, item in enumerate(items) if i > last]
    rest = [(i, m) for i, m in rest if m]
    if rest and int(rest[0][1].group(1)) <= _RESET_MAX:
        lengths = [len(items[i].text) for i, _ in rest]
        if sum(lengths) / len(lengths) < _RESET_MEAN_CHARS:
            return rest[0][0]
    return len(items)


def read_items(soup) -> list[_Item]:
    """The document's blocks up to its notes, callers dropped."""
    number_elements(soup)
    _number_list_items(soup)
    for tag in soup.find_all(["script", "style", "nav", "header", "footer", "form"]):
        tag.decompose()
    main = _main(soup)
    _wrap_loose_text(main)
    stream = _stream(main)
    stream = stream[:_notes_cut(stream)]
    items = []
    for el in stream:
        if el.name == "hr":
            continue
        drop_caller_elements(el)
        text = " ".join(el.get_text(" ", strip=True).split())
        if any(c.isalnum() for c in text) and not _CHROME.search(text):
            items.append(_Item(el, text, Segment(_locator(el), text)))
    return items


# --------------------------------------------------------------------------- tokens

def _is_heading(item: _Item) -> bool:
    if item.el.name in ("h2", "h3", "h4"):
        return True
    if item.el.name == "li":
        return False
    if _short_line(item.text) or _BARE_NUMERAL.match(item.text) or _is_division(item):
        return True
    if len(item.text) < _HEADING_MAX and (is_shouting(item.text)
                                          or _CITED_LINE.search(item.text)
                                          or (_is_italic_only(item.el)
                                              and not item.text.endswith("."))):
        return True
    return bool(_is_bold_only(item.el) or _ROMAN.match(item.text) or _bold_head_cited(item.el)) \
        and len(item.text) < _BOLD_HEADING_MAX


def _bold_head_cited(el) -> bool:
    """A heading in bold capitals followed by the bracketed citation it implements, not in
    bold: "<b>THE POWER OF DIOCESAN BISHOPS</b> (No. 8 of The Decree Christus Dominus)"
    (Ecclesiae Sanctae)."""
    kids = [c for c in el.children if getattr(c, "name", None) not in (None, "br")
            or str(c).strip()]
    if not kids or getattr(kids[0], "name", None) not in ("b", "strong"):
        return False
    head = kids[0].get_text(" ", strip=True)
    rest = " ".join("".join(c.get_text(" ") if getattr(c, "name", None) else str(c)
                            for c in kids[1:]).split())
    return is_shouting(head) and bool(re.fullmatch(r"\([^()]+\)", rest))


def _is_division(item: _Item) -> bool:
    """A heading naming a division of the document, set apart from the text: a heading
    whatever follows it."""
    return len(item.text) < _BOLD_HEADING_MAX and bool(_MAJOR.match(item.text)) and (
        is_shouting(item.text) or _is_bold_only(item.el) or _is_centered(item.el))


def _chapter_test(headings: list[str]):
    """Which headings are the document's chapters: its named divisions when it prints at
    least two; else its ALL-CAPS headings where lesser ones sit under them; else all."""
    divisions = [t for t in headings if _MAJOR.match(t) and not _INTRODUCTION.match(t)
                 and not _CONCLUSION.match(t)]
    if len(divisions) >= 2:
        return lambda t: bool(_MAJOR.match(t))
    caps = sum(1 for t in headings if _shouting_head(t))
    if 2 <= caps < len(headings):
        return _shouting_head
    return lambda t: True


def _shouting_head(text: str) -> bool:
    """A heading in capitals, whatever the bracketed citation after it ("THE POWER OF
    DIOCESAN BISHOPS (No. 8 of The Decree Christus Dominus)")."""
    return is_shouting(re.sub(r"\s*\([^()]*\)$", "", text))


def _closing(tail: list[_Item]) -> tuple[list[_Item], list[Token]]:
    """What follows the last numbered paragraph: lines that stay in it (dating lines and
    signatures among them), and each prayer under its heading as a token of its own. Any
    dating line after the prayers joins the last of them, the document's last passage."""
    start = next((j for j, item in enumerate(tail)
                  if _short_line(item.text) and _PRAYER.search(item.text)), len(tail))
    prayers: list[Token] = []
    for item in tail[start:]:
        if _short_line(item.text) and _PRAYER.search(item.text):
            prayers.append(Token("prayer", None, item.text, []))
        else:
            prayers[-1].segments.append(item.segment)
    return tail[:start], [t for t in prayers if t.segments]


def _body_tokens(items: list[_Item], numbered: dict[int, tuple[int, str]],
                 start: int) -> list[Token]:
    """Tokens from `start`, which leaves only headings before the first numbered
    paragraph. An item is a heading when only headings stand between it and the next
    numbered paragraph; a heading with prose after it stays in the text it sits in."""
    last = max(numbered)
    heads: set[int] = set()
    for i in range(last, start - 1, -1):
        if i not in numbered and _is_heading(items[i]) \
                and (_is_division(items[i])
                     or next(j for j in range(i + 1, last + 1) if j not in heads) in numbered):
            heads.add(i)
    is_chapter = _chapter_test([items[i].text for i in heads])
    # A document whose first division comes very late: its earlier headings are chapters too.
    first = min((i for i in heads if is_chapter(items[i].text)
                 and not _INTRODUCTION.match(items[i].text)), default=start)
    early = {i for i in heads if i < first} \
        if sum(len(items[i].text) for i in range(start, first)) > _LONG_OPENING else set()

    toks: list[Token] = []
    cur: list | None = None   # [number, [parts], [segments]]

    def flush() -> None:
        nonlocal cur
        if cur is not None:
            toks.append(Token("para", cur[0], "\n\n".join(x for x in cur[1] if x),
                              [seg for seg in cur[2] if seg.text]))
            cur = None

    i = start
    while i <= last:
        item = items[i]
        if i in numbered:
            flush()
            n, body = numbered[i]
            cur = [n, [body] if body else [], [Segment(item.segment.locator, body)]]
        elif i in heads:
            flush()
            if is_chapter(item.text) or i in early:
                label, segments = item.text, [item.segment]
                if _BARE_MAJOR.match(item.text) and i < last and i + 1 not in numbered \
                        and len(items[i + 1].text) < _BOLD_HEADING_MAX \
                        and (is_shouting(items[i + 1].text)
                             or not _SENTENCE_STOP.search(items[i + 1].text)):
                    i += 1
                    label = f"{label}: {items[i].text}"
                    segments = segments + [items[i].segment]
                toks.append(Token("section", None, label, segments))
            else:
                toks.append(Token("heading", None, item.text, [item.segment]))
        elif cur is not None:
            cur[1].append(item.text)
            cur[2].append(item.segment)
        else:                      # text under a division's heading, before any number
            toks.append(Token("epigraph", None, item.text, [item.segment]))
        i += 1
    kept, prayers = _closing(items[last + 1:])
    if cur is not None:
        cur[1] += [item.text for item in kept]
        cur[2] += [item.segment for item in kept]
    flush()
    return toks + prayers


def _norm_tokens(items: list[_Item]) -> list[Token]:
    """A heading's numbered norms (`_NORMS_FROM`): a section for the heading, a `norm`
    token per norm with the lines that continue it, and everything after the last norm
    (further headings, the dating, the signature) as the closing."""
    if not items:
        return []
    toks = [Token("section", None, items[0].text, [items[0].segment])]
    rest = items[1:]
    for i, item in enumerate(rest):
        m = _NORM.match(item.text)
        if m:
            body = item.text[m.end():]
            toks.append(Token("norm", int(m.group(1)), body,
                              [Segment(item.segment.locator, body)]))
        elif toks[-1].kind == "norm" and not _short_line(item.text):
            last = toks[-1]
            toks[-1] = last._replace(text=f"{last.text}\n\n{item.text}",
                                     segments=last.segments + [item.segment])
        else:
            tail = rest[i:]
            toks.append(Token("closing", None, "\n\n".join(x.text for x in tail),
                              [x.segment for x in tail]))
            break
    return toks


def _is_pre_heading(item: _Item) -> bool:
    text = item.text
    if _bold_head_cited(item.el):       # the heading of the first norm (Ecclesiae Sanctae)
        return True
    return ((_short_line(text) or _INTRODUCTION.match(text) is not None)
            and not _GREETING.search(text) and not _CONTENTS_RANGE.search(text)
            and (not is_shouting(text) or _MAJOR.match(text) is not None))


def _is_prose(item: _Item) -> bool:
    """Not a table of contents' line: a sentence, once any caller is off its end."""
    text = strip_note_callers(item.text).rstrip()
    return (_SENTENCE_END.search(text) is not None and not _CONTENTS_RANGE.search(text)
            and not _all_link(item.el) and (len(text) >= _PREFACE_MIN or text[:1] == '"'))


def _saluted(out: list[Token]) -> bool:
    """Whether the greeting has closed on its salutation ("… Health and Apostolic
    Benediction."): the prose after it is the text, however short (Pacem in Terris §1)."""
    last = next((t for t in reversed(out) if t.kind not in ("section", "opening-section")),
                None)
    return last is not None and last.kind == "preamble" \
        and _SALUTATION.search(last.text) is not None


def _pre_tokens(items: list[_Item], first_number: int) -> tuple[list[Token], list[_Item]]:
    """Tokens before the first printed number, and the items left over: the headings of
    the paragraph that follows. The greeting is the preamble, up to the
    first ALL-CAPS line: a shouting line is the title masthead or an embedded
    table-of-contents header (modern vatican.va docs), never greeting prose. In a document
    numbering from 2, the prose after the greeting is its unprinted §1. Other prose after
    a masthead is the preface."""
    contents = next((i for i, x in enumerate(items) if _CONTENTS_HEADING.match(x.text)), None)
    if contents is not None:
        # A table of contents runs to the heading that opens the text, if one is printed.
        tail = items[contents:]
        opening = next((k for k in range(len(tail) - 1, -1, -1)
                        if _INTRODUCTION.fullmatch(tail[k].text)), None)
        items = items[:contents] + (tail[opening:] if opening is not None else [])
    end = len(items)
    while end and _is_pre_heading(items[end - 1]):
        end -= 1
    # Two divisions running are a table of contents, not this paragraph's headings.
    if sum(1 for x in items[end:] if _DIVISION.match(x.text)) >= 2:
        last = items[-1] if _INTRODUCTION.match(items[-1].text) else None
        items, end = items[:end] + ([last] if last else []), end
    out: list[Token] = []
    para: list[_Item] = []
    prose: list[_Item] = []
    shouted = False

    def close_prose() -> None:
        if prose:
            out.append(Token("preface", None, "\n\n".join(x.text for x in prose),
                             [x.segment for x in prose]))
            prose.clear()

    for item in items[:end]:
        text = item.text
        if item.el.name in ("h2", "h3", "h4") or _EDITORIAL.search(text):
            continue
        address = _masthead_address(text) if not prose and not any(
            t.kind == "preamble" for t in out) else None
        if address and not _INTITULATION.search(text):
            # The address a capitals masthead carries is the preamble, as printed.
            out.append(Token("preamble", None, address,
                             [Segment(item.segment.locator, address)]))
            shouted = True
        elif out and out[-1].kind == "preamble" and _INTITULATION.search(out[-1].text) \
                and is_shouting(text) and _CAPS_ADDRESS.match(text):
            # The bull's address and blessing under its intitulation ("FRANCIS BISHOP OF
            # ROME SERVANT OF THE SERVANTS OF GOD", "TO ALL WHO READ THIS LETTER MAY HOPE
            # FILL YOUR HEARTS", Spes Non Confundit) are its preamble too.
            out[-1] = out[-1]._replace(text=f"{out[-1].text}\n\n{text}",
                                       segments=out[-1].segments + [item.segment])
        elif is_shouting(text) and _INTITULATION.search(text) and not prose:
            # A bull's address set in capitals ("JOHN PAUL BISHOP SERVANT OF THE SERVANTS
            # OF GOD TO ALL THE FAITHFUL … HEALTH AND THE APOSTOLIC BLESSING").
            out.append(Token("preamble", None, text, [item.segment]))
            shouted = True
        elif is_shouting(text) or _is_division(item):
            if (_INTRODUCTION.match(text) or _ROMAN.match(text) or _MAJOR.match(text)) \
                    and not _CONTENTS_RANGE.search(text):
                close_prose()
                if out and out[-1].kind == "section":   # no text of its own: a contents line
                    out.pop()
                out.append(Token("section", None, text, [item.segment]))
            shouted = True
        elif first_number == 2 and not para and next(
                (t.kind for t in reversed(out) if t.kind != "section"), None) == "preamble" \
                and _is_pre_heading(item) \
                and not _SENTENCE_STOP.search(text):
            # A heading after the greeting opens the unprinted §1's section (Grande Munus'
            # "Cyril and Methodius, Missionaries to the Slavs"), when it is the first of the
            # page's sections (`tokens` keeps it only then).
            out.append(Token("opening-section", None, text, [item.segment]))
        elif first_number == 2:
            # Prose with no greeting before it is the unprinted §1 too, however short, when
            # the page sets its address in the masthead (Deiparae Virginis Mariae).
            opens = not any(t.kind == "preamble" and not (t.text.startswith("TO ")
                                                          and is_shouting(t.text))
                            for t in out)       # a masthead's address is no greeting
            if para or (len(text) > _IMPLICIT_MIN and not _LONG_GREETING.search(text)) \
                    or ((_saluted(out) or opens) and _is_prose(item)
                        and _SENTENCE_STOP.search(text) and not _GREETING.search(text)):
                para.append(item)
            elif not _short_line(text) or _GREETING.search(text):
                out.append(Token("preamble", None, text, [item.segment]))
        elif not shouted:
            out.append(Token("preamble", None, text, [item.segment]))
        elif not prose and _GREETING.search(text) and " " in text.strip():
            # The greeting after a masthead; a lone "Blessing" is a link's label.
            out.append(Token("preamble", None, text, [item.segment]))
        elif _is_prose(item):
            prose.append(item)
    close_prose()
    rest = items[end:]
    # A contents line, when a division opens the text straight after it.
    if rest and out and out[-1].kind == "section" and _MAJOR.match(rest[0].text):
        out.pop()
    if para:
        out.append(Token("para", 1, "\n\n".join(x.text for x in para),
                         [x.segment for x in para]))
    return out, rest


_FIRST_DIVISION = re.compile(r"^I\.?\s+[-–]\s+\S")
_SECOND_DIVISION = re.compile(r"^II\.?\s+[-–]\s+\S")
# "Rome, Saint John Lateran, 28 December 2022" (Totum Amoris Est), and the pope's name alone
# under it ("FRANCIS").
_ROME_DATING = re.compile(r"^Rome, (?:Saint|St\.) ")
_LONE_NAME = re.compile(r"^[A-Z]{4,}\.?$")
_CAPS_ADDRESS = re.compile(r"^TO (?:OUR|MY|THE|ALL)\b")
# A masthead's subject after its address ("… ON MOTION PICTURES, RADIO AND TELEVISION"),
# not the occasion an address names ("… CONGRESS ON THE OCCASION OF …").
_CAPS_SUBJECT = re.compile(r" ON (?!THE OCCASION\b)")


def _unnumbered_tokens(items: list[_Item], slug: str | None = None) -> list[Token]:
    """A source with no paragraph numbers. Each `<p>` keeps the running count earlier
    builds gave it, because it is that unit's anchor; only the citation drops the number.
    Headings are sections, a masthead is skipped, and closing lines join the last text."""
    toks: list[Token] = []
    n = 0
    dated = False       # the last text ends with its dating line
    for item in items:
        text = item.text
        if item.el.name != "p":
            continue
        if not item.el[ORDINAL_ATTR].isdigit():       # loose text: no earlier build read it
            if is_shouting(text) and not _INTITULATION.search(text):
                continue        # the masthead (Scripturarum Thesaurus)
            kind = "preamble" if _GREETING.search(text) or _INTITULATION.search(text) \
                else "preface"
            toks.append(Token(kind, None, text, [item.segment]))
            continue
        opened = any(t.kind == "text" for t in toks)
        # After the greeting a heading opens the first section, though no text has come yet
        # (Grande Munus' "Cyril and Methodius, Missionaries to the Slavs").
        headed = opened or any(t.kind == "preamble" for t in toks)
        if n == 0 and _LONG_GREETING.search(text) and len(text) <= _IMPLICIT_MIN:
            # The address that opens the page ("To Cardinal Skrbensky, Archbishop of
            # Prague …", Quae Ad Nos) is the preamble; it keeps its count, so the text's
            # anchors stay. One after an earlier paragraph keeps the anchor it was built with.
            n += 1
            toks.append(Token("preamble", None, text, [item.segment]))
            continue
        if not opened and _INTITULATION.search(text) and is_shouting(text):
            # "JOHN PAUL II, BISHOP SERVANT OF THE SERVANTS OF GOD …" (Fidei Depositum)
            toks.append(Token("preamble", None, text, [item.segment]))
            continue
        if slug in _CLOSING_FROM and text.startswith(_CLOSING_FROM[slug]):
            toks.append(Token("section", None, "Conclusion", []))
        # A numbered norm that is a sentence ("I. 1. By divine law all the faithful are
        # required to do penance.") is text, not a heading (UNNUMBERED).
        if opened and (_POPE_SIGNATURE.match(text)              # "PIUS XII POPE"
                       or (dated and _LONE_NAME.match(text))):  # "FRANCIS" under the date
            last = next(i for i in range(len(toks) - 1, -1, -1) if toks[i].kind == "text")
            toks[last] = toks[last]._replace(text=f"{toks[last].text}\n\n{text}",
                                             segments=toks[last].segments + [item.segment])
            continue
        norm = slug in UNNUMBERED and _FINAL_PUNCTUATION.search(text)
        part = slug in UNNUMBERED and _PART_HEADING.match(text)        # "3. RADIO"
        # A sentence set in capitals ("IT IS A CAUSE FOR GREAT JOY THAT …", Laetamur
        # Magnopere) is text, not a heading.
        sentence = len(text) > 60 and _SENTENCE_STOP.search(text) is not None \
            and not re.search(r"\b(?:ENCYCLICAL|APOSTOLIC|LETTER)\b", text)
        if (is_shouting(text) and not sentence) or _ARTICLE.match(text) or part \
                or (_ROMAN.match(text) and len(text) < _BOLD_HEADING_MAX and not norm):
            if headed or (_FIRST_DIVISION.match(text)
                          and any(_SECOND_DIVISION.match(x.text) for x in items)):
                # Before any text, the first of a page's divisions ("I - TO THE
                # REPRESENTATIVES OF THE ITALIAN CINEMATOGRAPH INDUSTRY", The Ideal Film,
                # whose second is "II - …") opens its chapter, not the masthead.
                toks.append(Token("section", None, text, [item.segment]))
            elif is_shouting(text) and _CAPS_ADDRESS.match(text) \
                    and not _CAPS_SUBJECT.search(text):
                # The masthead's address in capitals ("TO OUR VENERABLE BROTHER CARDINAL
                # JOACHIM MEISNER …", the letter on Duns Scotus) is the preamble. It took no
                # count, so no anchor moves. A line naming its subject too ("… ON MOTION
                # PICTURES, RADIO AND TELEVISION", Miranda Prorsus) is the masthead.
                address = text.rstrip("*").rstrip()      # its note's caller (Allorché)
                toks.append(Token("preamble", None, address,
                                  [Segment(item.segment.locator, address)]))
            continue
        n += 1
        if _EDITORIAL.search(text):
            continue
        last = toks[-1] if toks and toks[-1].kind == "text" else None
        # A dating line dates ("From Rome to Bethlehem" is a heading, Scripturae Sacrae
        # Affectus).
        if ((_DATING.match(text) or _ROME_DATING.match(text)) and _DATED.search(text)) \
                or _SIGNED.match(text) \
                or (last and _short_line(text, _SIGNATURE_MAX) and item is items[-1]):
            if last:
                toks[-1] = last._replace(text=f"{last.text}\n\n{text}",
                                         segments=last.segments + [item.segment])
                dated = True
        elif (_is_bold_only(item.el) or (_is_centered(item.el) and _is_italic_only(item.el))
              or _short_line(text)) and len(text) < _BOLD_HEADING_MAX:
            if headed:          # before the greeting it is the masthead: a title, a date
                toks.append(Token("section", None, text, [item.segment]))
        else:
            toks.append(Token("text", n, text, [item.segment]))
    return toks


def _unnumbered_heading(item: _Item) -> _Item:
    """A number outside the paragraphs' run on a short line ("1. Full of Grace") numbers a
    heading, and the heading is the line without it."""
    m = _NUM.match(item.text)
    if m and item.el.name != "li" and _short_line(m.group(2).strip(), _NUMBERED_HEADING_MAX):
        text = m.group(2).strip()
        return item._replace(text=text, segment=Segment(item.segment.locator, text))
    return item


def _end_of(numbered: dict[int, tuple[int, str]], number: int | None) -> int | None:
    return next((i for i, (n, _) in sorted(numbered.items()) if n == number), None)


# A law's article, the unit it is cited by: "Art. 48 —", "Art 1.", "Article 5", "Can. 1671
# §1" (papal coverage plan, phase 3). Not an article the law quotes to amend it ("Art. 1:",
# "Art. 2.5:").
_ARTICLE_LINE = re.compile(r"^(Art\.?|Article|Can\.)\s*(\d{1,4}|[IVXL]{1,7})\b(?![\w.]*:)(?!\s+of\b)")
_LAW_DIVISION = re.compile(r"^(?:Title|Section|Chapter|Part|Appendix|Book|TITLE|SECTION|"
                           r"CHAPTER|PART|APPENDIX|BOOK|General Norms|GENERAL NORMS)\b")
_ARTICLES_MIN = 3
_TITLE_ONLY_MAX = 150
# A conclusion the law prints under its own heading (Ex Corde Ecclesiae): its paragraphs.
_CONCLUSION_HEADING = re.compile(r"^\s*CONCLUSION\b", re.IGNORECASE)
# A law that enacts a single canon (Magnum Principium's Can. 838).
_ARTICLES_MIN_FOR = {"magnum-principium": 1}
# After an instrument's last article, what continues it: a "§ 2.", a numbered or lettered
# item, a quotation, an article or canon it amends ("Art. 10.1:", "CCEO – can. 1054 §1:").
# Anything else before the dating line is the closing.
_CONTINUATION = re.compile(r"^(?:§|\d{1,3}\s*[.)°]|[a-z]\)|\(\w{1,4}\)|[“\"«‘']"
                           r"|(?:Art\.?|Article|Can\.|CCEO|CIC)\b)")   # an amended article quoted
# A law's provision numbered "1)" (Divinus Perfectionis Magister).
_PROVISION = re.compile(r"^(\d{1,2})\)\s+\S")
# An article's number and title over the canons it groups (Mitis Iudex Dominus Iesus).
_ARTICLE_TITLE = re.compile(r"^(?:Art\.?|Article)\s*\d{1,4}\s*[-–—]\s*[A-Z][^.;:]{0,80}$")
_ARTICLE_BARE = re.compile(r"(?:Art\.?|Article|Can\.)\s*\d{1,4}\.?")
# Articles numbered by a Roman numeral, standing alone ("I", "II", …: Apostolica
# Sollicitudo, which cites them as "articles V and VIII") or opening the text ("IV. § 1.
# In other cases …": Causas Matrimoniales).
_ROMAN_ARTICLE = re.compile(r"^([IVXL]{1,7})(?:$|\s?\.\s)")


def _roman(text: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50}
    total = 0
    for a, b in zip(text, text[1:] + " "):
        total += -values[a] if values.get(b, 0) > values[a] else values[a]
    return total


def tokens(soup, slug: str | None = None, articles: bool = False) -> list[Token]:
    """The document as an ordered list of tokens (see the module's docstring). `slug`
    selects the per-document ends in `_LAST_PARAGRAPH` and `_LIST_END`. With `articles`
    (Church law's legislation), a page that sets out articles ("Art. 1") from some point
    on is read as its introduction, then one `article` token per article."""
    if articles:
        _split_double_breaks(soup)
    if articles:        # an article's number set apart ("<center><i>Art. 1</i></center>",
        for el in soup.find_all("center"):          # Quaerit Semper) is the article's
            if _ARTICLE_LINE.match(el.get_text(" ", strip=True)):
                el.name = "p"
    items = _fix_numbers(read_items(soup), slug)
    if articles:
        items = _split_articles([x for x in items if not PUBLICATION_NOTE.match(x.text)])
        note = max((i for i, x in enumerate(items) if TRANSLATION_NOTE.match(x.text)),
                   default=None)
        if note is not None and any(_DATING.match(x.text) for x in items[:note]):
            items = items[:note]        # the translator's note after the text (Pastor Bonus)
        at = [i for i, x in enumerate(items) if _ARTICLE_LINE.match(x.text)]
        roman = [i for i, x in enumerate(items) if _ROMAN_ARTICLE.match(x.text)]
        parts = any(_ROMAN_ARTICLE.fullmatch(items[i].text) and i + 1 < len(items)
                    and _law_heading(items[i + 1].text) for i in roman)  # a part's number
        if len(at) < _ARTICLES_MIN and len(roman) >= _ARTICLES_MIN and not parts \
                and [_roman(_ROMAN_ARTICLE.match(items[i].text).group(1)) for i in roman] \
                == list(range(1, len(roman) + 1)):
            at = roman
        provisions = [i for i, x in enumerate(items) if _PROVISION.match(x.text)]
        if len(at) < _ARTICLES_MIN and len(provisions) >= _ARTICLES_MIN \
                and [int(_PROVISION.match(items[i].text).group(1)) for i in provisions] \
                == list(range(1, len(provisions) + 1)):
            at = provisions     # "1) It is the right of diocesan Bishops …" (Divinus
                                # Perfectionis Magister), cited "No. 1"
        if len(at) >= _ARTICLES_MIN_FOR.get(slug, _ARTICLES_MIN):
            start = at[0]
            # The sentence leading into the articles under their heading ("In the light of
            # the above, I decree and establish the following.": Vultum Dei Quaerere).
            if start > 1 and len(items[start - 1].text) < _HEADING_MAX \
                    and re.search(r"(?:following|as follows)[.:]$", items[start - 1].text) \
                    and _law_heading(items[start - 2].text):
                start -= 1
            while start and _law_heading(items[start - 1].text):    # the first heading
                start -= 1                                          # belongs to the law
            head = _parts(items[:start], slug)
            return head + _article_tokens(items[start:], roman=at == roman,
                                          provision=at == provisions)
        if sum(1 for x in items if _ROMAN_ALONE.match(x.text)) >= 2:   # its parts' numbers,
            items = [x._replace(text=x.text.rstrip("."),               # "I." "II.", head
                                segment=Segment(x.segment.locator, x.text.rstrip(".")))
                     if _ROMAN_ALONE.match(x.text) else x for x in items]  # their sections
    if slug in _PARTED:
        return _parted_tokens(items, slug)
    return _item_tokens(items, slug)


# An article run on to the sentence before it ("… we decree the following: <br><br> Art 1.").
_ARTICLE_RUN_ON = re.compile(
    r"(?<=[.:;!?\"”’)\]])\s+(?=(?:Art\.?|Article|Can\.)\s*\d{1,4}\b(?![\w.]*:)[.,]?\s)")


def _split_articles(items: list[_Item]) -> list[_Item]:
    """Each article run on inside another block becomes a block of its own."""
    out = []
    for item in items:
        loc, start = item.segment.locator, 0
        for m in [*_ARTICLE_RUN_ON.finditer(item.text), None]:
            part = item.text[start:m.start() if m else None].strip()
            out.append(item._replace(text=part, segment=Segment(loc, part))
                       if start or m else item)
            start = m.end() if m else start
    return out


# A part of a law's introduction, numbered by a Roman numeral ("I.", "II. NORMS FOR …").
_PART_LINE = re.compile(r"^([IVXL]{1,7})\.(?:\s|$)")
# A law's printed index: its heading, and the lines under it that name a part and the
# articles it holds ("Secretariat of State (art. 44-52)") or are short and unpunctuated;
# a part's bare number ("I.") ends it. checks/source_text.py reads the same lines as contents.
CONTENTS_HEADING = re.compile(r"^(?:INDEX|(?:TABLE OF )?CONTENTS)$", re.I)
_CONTENTS_ENTRY = re.compile(r"\((?:cf\.\s*)?arts?\.", re.I)
_CONTENTS_LINE_MAX = 80
_CONTENTS_STOP = re.compile(r"[.!?:;”\"]$")
_ROMAN_ALONE = re.compile(r"^[IVXL]{1,7}\.?$")


def contents_line(text: str) -> bool:
    """A line of a law's printed index, under its heading."""
    return bool(_CONTENTS_ENTRY.search(text) or (len(text) < _CONTENTS_LINE_MAX
                                                 and not _CONTENTS_STOP.search(text)))


def _without_contents(items: list[_Item]) -> list[_Item]:
    """A law's introduction without its printed index (Praedicate Evangelium's INDEX)."""
    out, contents = [], False
    for item in items:
        text = " ".join(item.text.split())
        if CONTENTS_HEADING.match(text):
            contents = True
            continue
        contents = contents and not _NUM.match(text) and contents_line(text) \
            and not is_shouting(text)
        if not contents:
            out.append(item)
    return out


def _parts(items: list[_Item], slug: str | None) -> list[Token]:
    """A law's introduction as tokens. Where it falls into parts, each numbered "I.", "II."
    and each numbering its paragraphs from 1 again (Ecclesiae Sanctae; Praedicate
    Evangelium's preamble and principles), each part is read alone and its paragraphs
    carry the part's number."""
    items = _without_contents(items)
    cuts = [i for i, x in enumerate(items)
            if _PART_LINE.match(x.text) and (_ROMAN_ALONE.match(x.text) or is_shouting(x.text))]
    parts = [items[a:b] for a, b in zip([0, *cuts], [*cuts, len(items)])]
    restarts = sum(any(_NUM.match(x.text) and int(_NUM.match(x.text).group(1)) == 1 for x in part)
                   for part in parts)
    if len(cuts) < 2 or restarts < 2:
        return _item_tokens(items, slug) if items else []
    toks = _item_tokens(parts[0], slug) if parts[0] else []
    for part in parts[1:]:
        roman = _PART_LINE.match(part[0].text).group(1)
        heads = [part[0]]
        while len(heads) < len(part) and _law_heading(part[len(heads)].text) \
                and not _NUM.match(part[len(heads)].text):
            heads.append(part[len(heads)])      # the part's title: "II." "PRINCIPLES AND …"
        toks.append(Token("section", None, " ".join(h.text for h in heads),
                          [h.segment for h in heads]))
        toks += [t._replace(part=roman) if t.kind == "para"
                 else t._replace(kind="preface") if t.kind == "preamble" else t
                 for t in _item_tokens(part[len(heads):], slug)]
    return toks


# The Pope's name under the dating line ("FRANCISCUS", "PAULUS PP. VI").
_SIGNATURE_NAME = re.compile(r"^(?:[A-Z]{3,}\s+){0,2}[A-Z]{3,}(?:\s+PP\.)?(?:\s+[IVX]+)?\.?$")
# Where a law was printed, under it ("L'Osservatore Romano, Weekly edition in English, 15
# January 2021"), and the translator's note after it; checks/source_text.py reads both as
# the site's apparatus.
PUBLICATION_NOTE = re.compile(r"^\*?\s*L['’]Osservatore Romano\s*,?\s*Weekly [Ee]dition\b")
TRANSLATION_NOTE = re.compile(r"^\s*TRANSLATION NOTE\s*$")


def signed_notes(dated: str, signed: str, text: str) -> bool:
    """A law's notes, printed straight after its dating line and the Pope's signature:
    the first note follows his name ("POPE BENEDICT XVI", "1. PIUS X, Apostolic
    Constitution …"; "FRANCIS", "[1] Cf. …"). checks/source_text.py reads them as notes."""
    return bool(_DATING.match(dated) and (_SIGNATURE_NAME.match(signed)
                                          or _POPE_SIGNATURE.match(signed))
                and _NOTE_ONE.match(text))


_SLUG_WORDS = re.compile(r"[^a-z0-9]+")
# A law's part: its bare number, then its title (Divinus Perfectionis Magister).
_NUMBERED_PART = re.compile(r"^([IVXL]{1,7}) ([A-Z].*)$")
# The Pope's name, which ends a closing ("Francis", "FRANCISCUS", "BENEDICTUS PP. XVI"): what
# follows is no longer the closing (Mitis Iudex's procedural rules).
_POPE_NAME_LINE = re.compile(r"^(?:[A-Z][a-z]+|[A-Z]{3,}(?:\s+[A-Z]{3,}){0,2})(?:\s+PP\.)?"
                             r"(?:\s+[IVX]+)?\.?$")
# The title of an instrument issued with a law, which names a later series of articles
# ("NORMS OF APPLICATION", Veritatis Gaudium), over the nearest heading ("GENERAL NORMS").
_INSTRUMENT = re.compile(r"^(?:NORMS OF|(?:PROCEDURAL )?RULES\b|REGULATIONS\b|STATUTES\b)")
# A dicastery's dating line under the norms it issued ("Rome, from the offices of the
# Congregation for Catholic Education, December 27, 2017, …").
_LAW_DATING = re.compile(r"^(?:Rome|Vatican City|Vatican),\s")
# A heading naming the articles it applies ("Teachers (Apostolic Constitution, articles
# 22-30)", Veritatis Gaudium's norms).
_SPAN_TITLE = re.compile(r"\((?:[A-Z][\w ]+, )?(?:arts?\.|articles?)\s*[\d\s,–-]+\)$")
_HEADING_SPAN_MAX = 200
_NUMBERED_TITLE = re.compile(r"^\d{1,2}\.\s+(?=\S)")


def _dated(text: str) -> bool:
    return bool((_DATING.match(text) or _LAW_DATING.match(text)) and _DATED.search(text))


def _title_only(text: str) -> bool:
    """An article that so far prints only its number and title ("Art. 19 – Compliance with
    state laws"): its text is the next paragraph."""
    return "\n\n" not in text and (bool(_ARTICLE_BARE.fullmatch(text)) or (
        len(text) < _TITLE_ONLY_MAX and not _FINAL_PUNCTUATION.search(text)))


def _signatories(closing: Token) -> int:
    """The lines a closing holds after its dating line: the dicastery's signatories."""
    lines = closing.text.split("\n\n")
    dated = next((i for i, x in enumerate(lines) if (_DATING.match(x) or _LAW_DATING.match(x))
                  and _DATED.search(x)), None)
    return len(lines) - 1 - dated if dated is not None else 0


def _law_heading(text: str) -> bool:
    """A heading between a law's articles: a line in capitals, a division ("Title I"), a
    part's number ("III."), a title naming the articles it covers, or a short line
    without final punctuation, numbered or not ("1. The Competent Forum and Tribunals")."""
    text = _NUMBERED_TITLE.sub("", text)
    return bool(is_shouting(text) or _LAW_DIVISION.match(text) or _ROMAN_ALONE.match(text)
                or (len(text) < _HEADING_SPAN_MAX and _SPAN_TITLE.search(text))
                or (_short_line(text) and not _FINAL_PUNCTUATION.search(text)))


def _split_double_breaks(soup) -> None:
    """A paragraph whose text a double line break divides ("… these norms.<br><br> We order
    that all that we have decreed …", Summorum Pontificum's Art. 12) becomes two."""
    for p in soup.find_all("p"):
        kids = list(p.children)
        cuts = []
        for i, kid in enumerate(kids):
            if getattr(kid, "name", None) != "br":
                continue
            nxt = next((k for k in kids[i + 1:] if getattr(k, "name", None) is not None
                        or str(k).strip()), None)
            if getattr(nxt, "name", None) == "br" and i not in cuts:
                cuts.append(kids.index(nxt))
        if not cuts:
            continue
        groups, current = [], []
        for i, kid in enumerate(kids):
            if i in cuts:
                groups.append(current)
                current = []
            elif getattr(kid, "name", None) != "br" or not any(
                    i + 1 == c or (i < c and all(not str(k).strip() for k in kids[i + 1:c]))
                    for c in cuts):
                current.append(kid)
        groups.append(current)
        groups = [g for g in groups if "".join(str(k) for k in g).strip()]
        if len(groups) < 2:
            continue
        previous = p
        for g in groups:
            new = soup.new_tag("p")
            for k in g:
                new.append(k.extract() if hasattr(k, "extract") else k)
            previous.insert_after(new)
            previous = new
        p.decompose()


def _article_head(text: str, roman: bool = False,
                  provision: bool = False) -> tuple[str, int, str] | None:
    """(kind, number, label) for a line opening an article: ("art", 48, "Art. 48"),
    ("can", 1671, "Can. 1671"), with `roman` ("art", 5, "Art. V"), and with `provision`
    ("no", 3, "No. 3") for "3) …"."""
    if provision:
        m = _PROVISION.match(text)
        return ("no", int(m.group(1)), f"No. {m.group(1)}") if m else None
    if roman:
        m = _ROMAN_ARTICLE.match(text)
        return ("art", _roman(m.group(1)), f"Art. {m.group(1)}") if m else None
    m = _ARTICLE_LINE.match(text)
    if not m:
        return None
    kind = "can" if m.group(1) == "Can." else "art"
    number = m.group(2)     # "Art. I -", Provida Mater Ecclesia
    return kind, int(number) if number.isdigit() else _roman(number), \
        f"{kind.capitalize()}. {number}"


def _article_tokens(items: list[_Item], roman: bool = False,
                    provision: bool = False) -> list[Token]:
    """A law's articles: an `article` token per article, holding the paragraphs that run
    on after it ("§ 1. …"), and the title after an article that prints only its number
    ("Art. 1", "Presidency and Format of the Synod Assemblies"); the headings between them
    as sections, an article's title line among them ("Art. 1 – The Competent Forum and
    Tribunals", over the canons it groups); the text under a heading before any article as
    one preface; a dating line or a signature, and what follows them until the next
    article or heading, as the closing. Where the articles number from 1 again (a
    dicastery's norms after the constitution, Veritatis Gaudium), the new series is named
    for the heading it starts under (`Token.part`)."""
    toks: list[Token] = []
    series: str | None = None
    highest: dict[str, int] = {}
    listing = False
    heads = [k for k, x in enumerate(items) if _article_head(x.text, roman, provision)]
    datings = [k for k, x in enumerate(items) if (_DATING.match(x.text)
               or _LAW_DATING.match(x.text)) and _DATED.search(x.text)]

    def final(k: int) -> bool:
        """No article between `k` and the next dating line (the instrument's last), and no
        division begun since the last article (Pastor Bonus' appendices)."""
        dated = next((d for d in datings if d > k), len(items))
        before = [h for h in heads if h < k]
        return not any(k < h < dated for h in heads) and bool(before) and not any(
            _LAW_DIVISION.match(items[i].text) for i in range(before[-1] + 1, k))
    for k, item in enumerate(items):
        text = item.text
        last = toks[-1] if toks else None
        if k > 1 and signed_notes(items[k - 2].text, items[k - 1].text, text):
            break
        head = _article_head(text, roman, provision)
        listing = last is not None and last.kind == "article" and not head \
            and last.text.rstrip().endswith(":") or (listing and not head and not (
                (_DATING.match(text) or _LAW_DATING.match(text)) and _DATED.search(text)))
        listing = listing and not (is_shouting(text) or _ROMAN_ALONE.match(text)
                                   or _LAW_DIVISION.match(text))   # a part's heading ends it
        if listing and not (_CONTINUATION.match(text) or _law_heading(text)):
            # After its colon, a list's items, or the one paragraph straight after it
            # ("… replaced by the following text:"), and no other plain paragraph.
            listing = last is not None and last.text.rstrip().endswith(":")
        if last is not None and last.kind == "closing" and item.el.find("a") is not None \
                and _POPE_NAME_LINE.match(last.text.rsplit("\n\n", 1)[-1]) \
                and " ".join(a.get_text(" ", strip=True) for a in item.el.find_all("a")) \
                == text:
            continue        # links to related documents under the signature (Magnum Principium)
        if not head and not listing and final(k) and last is not None \
                and last.kind in ("article", "preface") and not _dated(text) \
                and not _law_heading(text) and not _CONTINUATION.match(text) \
                and not (last.kind == "article" and _title_only(last.text)) \
                and not (last.kind == "preface" and _CONCLUSION_HEADING.match(next(
                    (t.text for t in reversed(toks) if t.kind == "section"), ""))):
            # After the instrument's last article (and its transitional norms), what does
            # not continue it is the closing, to the dating line and the Pope's name.
            toks.append(Token("closing", None, text, [item.segment], series))
            continue
        if listing:     # an article's list after its colon, headings and all ("The following
            toks[-1] = last._replace(text=f"{last.text}\n\n{text}",    # disciplines are
                                     segments=last.segments + [item.segment])   # obligatory:")
        elif last is not None and last.kind == "article" and _ARTICLE_BARE.fullmatch(last.text):
            toks[-1] = last._replace(text=f"{last.text}\n\n{text}",    # its number alone:
                                     segments=last.segments + [item.segment])   # holds this
        elif head and _ARTICLE_TITLE.match(text) and next(
                (x.text for x in items[k + 1:] if not _law_heading(x.text)),
                "").startswith("Can."):     # over the canons it groups, not its own text
            toks.append(Token("section", None, text, [item.segment]))
        elif head:
            if head[1] <= highest.get(head[0], 0):  # a new series: named for the heading
                headed = [t for t in reversed(toks) if t.kind == "section"      # it opens
                          and is_shouting(t.text)]                              # under
                opening = next((t for t in headed if _INSTRUMENT.match(t.text)),
                               headed[0] if headed else None)
                series = _chapter_label(opening.text) if opening else None
                highest = {}
            highest[head[0]] = head[1]
            toks.append(Token("article", head[1], text, [item.segment], series))
        elif last is not None and last.kind == "preface" and (
                _SIGNATURE_NAME.match(text) or _POPE_SIGNATURE.match(text)
                or (_DATING.match(text) and _DATED.search(text))) \
                and not _LAW_DIVISION.match(text):   # a letter or a conclusion, dated, signed
            toks[-1] = last._replace(text=f"{last.text}\n\n{text}",
                                     segments=last.segments + [item.segment])
        elif ((_DATING.match(text) or _LAW_DATING.match(text)) and _DATED.search(text)) \
                or _SIGNED.match(text) or _POPE_SIGNATURE.match(text) \
                or (last is not None and last.kind == "closing"
                    and not _POPE_NAME_LINE.match(last.text.rsplit("\n\n", 1)[-1]) and (
                    not _law_heading(text) or (_SIGNATURE_NAME.match(text)
                                               and not _LAW_DIVISION.match(text))
                    or (_signatories(last) < 2 and not is_shouting(text)))):   # signatories
            if last is not None and last.kind == "closing":
                toks[-1] = last._replace(text=f"{last.text}\n\n{text}",
                                         segments=last.segments + [item.segment])
            else:
                toks.append(Token("closing", None, text, [item.segment], series))
        elif _law_heading(text) and last is not None and last.kind == "section" \
                and (_ROMAN_ALONE.match(last.text)     # "III." "General Norms"
                     or text.upper().startswith("AND ")):   # "… CONCERNING BISHOPS" "AND THEIR …"
            toks[-1] = last._replace(text=f"{last.text} {text}",
                                     segments=last.segments + [item.segment])
        elif _law_heading(text):
            toks.append(Token("section", None, text, [item.segment], series))
        elif last is not None and last.kind in ("article", "preface"):
            toks[-1] = last._replace(text=f"{last.text}\n\n{text}",
                                     segments=last.segments + [item.segment])
        else:       # text after a heading, before any article: the heading's preface
            toks.append(Token("preface", None, text, [item.segment]))
    return toks



# Documents in divisions that each number their paragraphs from 1 again, headed "I. AIMS
# OF THE YEAR OF CONSECRATED LIFE", "II. …": each division is read alone, and its
# paragraphs are cited with its number ("II, §3").
_PARTED = frozenset({"apostolic-letter-to-all-consecrated-people-for-the-year-of-consecrated-life",
                     "ecclesiae-sanctae"})
_NUMBERED_DIVISION = re.compile(r"^([IVXL]{1,7})\.\s+\S")


def _parted_tokens(items: list[_Item], slug: str) -> list[Token]:
    # A division is a heading "II. …" in capitals whose paragraphs number from 1 again: a
    # numbered heading inside a division ("III. Mortification (NOS. 5 AND 12 OF THE DECREE
    # …)", Ecclesiae Sanctae) is its section.
    def restarts(i: int) -> bool:
        first = next((_NUM.match(x.text) for x in items[i + 1:] if _NUM.match(x.text)), None)
        return first is not None and int(first.group(1)) == 1

    cuts = [i for i, x in enumerate(items)
            if _NUMBERED_DIVISION.match(x.text) and is_shouting(x.text) and restarts(i)]
    # Before the first division: the masthead, then the greeting (the preamble) and the
    # introduction (one preface).
    intro = items[:cuts[0]]
    greeting = next((i for i, x in enumerate(intro) if _GREETING.search(x.text)), None)
    if greeting is None:
        # A letter with no greeting (Ecclesiae Sanctae, a motu proprio before its norms):
        # after its masthead, its paragraphs, dating line and signature are one preface.
        first = next(t for t in _item_tokens(intro, slug) if t.kind in ("text", "para"))
        start = next(i for i, x in enumerate(intro)
                     if x.segment.locator == first.segments[0].locator)
        rest = intro[start:]
        toks = [Token("preface", None, "\n\n".join(x.text for x in rest),
                      [x.segment for x in rest])]
    else:
        rest = intro[greeting + 1:]
        toks = [Token("preamble", None, intro[greeting].text, [intro[greeting].segment]),
                Token("preface", None, "\n\n".join(x.text for x in rest),
                      [x.segment for x in rest])]
    for a, b in zip(cuts, [*cuts[1:], len(items)]):
        part = _NUMBERED_DIVISION.match(items[a].text).group(1)
        toks.append(Token("section", None, items[a].text, [items[a].segment]))
        # The text before a division's first number ("What in particular do I expect from
        # this Year of grace …?") is its preface, not the document's preamble.
        for t in _item_tokens(items[a + 1:b], slug):
            t = t._replace(part=part) if t.kind == "para" \
                else t._replace(kind="preface") if t.kind == "preamble" else t
            if t.kind == "preface" and toks[-1].kind == "preface":
                # A division's introduction of several paragraphs is one preface.
                last = toks[-1]
                t = last._replace(text=f"{last.text}\n\n{t.text}",
                                  segments=last.segments + t.segments)
                toks[-1] = t
            else:
                toks.append(t)
    return toks


def _item_tokens(items: list[_Item], slug: str | None) -> list[Token]:
    if slug in UNNUMBERED:
        return _unnumbered_tokens(items, slug)
    numbered = _numbered(items)
    if numbered:
        items = _split_run_on(items, numbered)
        numbered = _numbered(items)
    if not numbered:
        return _unnumbered_tokens(items, slug)
    items = items[:_reset_cut(items, numbered)]
    # A site numbers the closing date as a last paragraph; it joins the one before.
    last = max(numbered)
    if len(numbered) > 1 and _DATING.match(numbered[last][1]) \
            and _DATED.search(numbered[last][1]) and len(numbered[last][1]) < _DATE_CARD_MAX:
        body = numbered.pop(last)[1]
        items[last] = items[last]._replace(text=body,
                                           segment=Segment(items[last].segment.locator, body))
    closing: list[_Item] = []
    end = _end_of(numbered, _LAST_PARAGRAPH.get(slug))
    if end is not None:
        items = items[:end + 1]
    end = _end_of(numbered, _LIST_END.get(slug))
    if end is not None:
        items, closing = items[:end + 1], items[end + 1:]
    items = [_unnumbered_heading(item) if i not in numbered else item
             for i, item in enumerate(items)]
    first = min(numbered)
    pre, kept = _pre_tokens(items[:first], numbered[first][0])
    body = items[first:]
    norms: list[_Item] = []
    if slug in _NORMS_FROM:
        at = next(j for j, item in enumerate(body) if item.text == _NORMS_FROM[slug])
        body, norms = body[:at], body[at:]
    numbered = {i - first + len(kept): v for i, v in numbered.items()}
    toks = pre + _body_tokens(kept + body, numbered, 0) + _norm_tokens(norms)
    # An opening heading is kept only on a page with further sections; alone (Rerum
    # Novarum's "Rights and Duties of Capital and Labor") it is a subtitle.
    sectioned = any(t.kind == "section" for t in toks)
    toks = [t._replace(kind="section") if t.kind == "opening-section" else t
            for t in toks if t.kind != "opening-section" or sectioned]
    if closing:
        toks.append(Token("closing", None, "\n\n".join(x.text for x in closing),
                          [x.segment for x in closing]))
    return toks


# --------------------------------------------------------------------------- building

def _label_part(part: str) -> str:
    """One part of a label in title case; a citation closing it is left as printed."""
    head, citation = _LABEL_CITATION.match(part).groups()
    head = smart_title_case(head.upper() if is_shouting(head) else head)
    return head + (citation or "")


# A printing's division word and number in capitals before a title in mixed case
# ("CHAPTER III. Of Vernacular Versions", Benziger's Officiorum ac Munerum).
_SHOUTED_DIVISION = re.compile(
    r"^(CHAPTER|ARTICLE|PART|SECTION|TITLE)(?=\s+[IVXLC\d]+\.?\s+\S*[a-z])")


def _chapter_label(text: str) -> str:
    text = clean_text(text).rstrip(" -–")
    text = _SHOUTED_DIVISION.sub(lambda m: m.group(1).capitalize(), text)
    if _ARTICLE.match(text):
        text = text.rstrip(".")
    label = ": ".join(_label_part(part) for part in text.split(": "))
    label = _ROMAN_WORD.sub(lambda m: m.group(0).upper(), label)
    label = _NUMERAL_OPENING.sub(lambda m: m.group(0)[:-1] + m.group(0)[-1].upper(), label)
    return _WORD_OPENING.sub(lambda m: m.group(0).upper(), label)


def _clean(text: str, slug: str, callers: bool = True, parens: bool = True) -> str:
    """The site's text made plain. With `callers` false (a printing, 1.3d), note callers
    are not looked for: the builder keeps a printing's notes out already, and its brackets
    are text ("AAS [39] 1947", The Catholic Mind's Menti Nostrae)."""
    for wrong, right in _ENTITY_FIXES.items():
        text = text.replace(wrong, right)
    spaces = _LOST_SPACES.get(slug)
    if spaces:
        text = _LOST_SPACE_AFTER_PUNCTUATION.sub(r"\1 ", text)
        text = _JOINED.sub(lambda m: spaces.get(m.group(0), m.group(0)), text)
    cut = _SITE_CUT.get(slug)
    if cut:
        text = cut.sub("", text)
    text = _TRAILING_NOTES_HEADING.sub("", text)
    if not callers:
        return clean_text(strip_boilerplate(text))
    text = strip_note_callers(clean_text(strip_footnote_markers(strip_boilerplate(text))), parens)
    text = _SPACED_CALLER.sub("", text)
    # A caller between two sentences ('soul?"(23) This') leaves them joined once it goes.
    text = repair_sentence_joins(text)
    return strip_bare_callers(text) if slug in _BARE_CALLERS else text


def _disambiguate_title(title: str, slug: str, year: int) -> str:
    folded = "".join(c for c in unicodedata.normalize("NFKD", title)
                     if not unicodedata.combining(c))
    base_slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")
    return title if slug == base_slug else f"{title} ({year})"


def _anchor(slug: str, part: str) -> str:
    return make_anchor(slug, _UNIT_ANCHORS.get(slug, {}).get(part, part))


class _Unit(NamedTuple):
    content: str
    pieces: list[str]
    reference: str | None
    base_anchor: str
    chapter_key: str
    chapter_label: str
    unit_label: str | None
    segments: list[Segment]
    marks: list[list[dict]] | None = None     # each piece's heading marks (#445)


def _heading_marks(content: str, held: list[Token], chapter_label: str,
                   levels: dict[str, int]) -> list[dict]:
    """The marks of the headings a unit's text opens with, one paragraph each, in order:
    a chapter's (a section token) level 1, flagged where it repeats the chapter label; an
    epigraph as one; any other heading the level `levels` gives its text, else 2."""
    paragraphs = headings.paragraphs(content)
    if len(paragraphs) <= len(held):
        raise ValueError(f"{chapter_label}: a unit holds only its headings")
    marks = []
    for (at, end), token in zip(paragraphs, held):
        text = content[at:end]
        if token.kind == "epigraph":
            marks.append(headings.mark(at, end, role=headings.EPIGRAPH))
        elif token.kind == "section":
            marks.append(headings.mark(at, end, level=1, chapter_title=headings.repeats_label(
                text, chapter_label)))
        else:
            marks.append(headings.mark(at, end, level=levels.get(token.text, 2)))
    return marks


def build_document(entry: dict, collection: str, src_dir: str) -> Document:
    path = os.path.join(src_dir, entry["file"])
    if path.endswith(".pdf"):
        # A text vatican.va publishes only as a PDF (5.4), read into the same HTML shape.
        from ingest import papal_pdf

        soup = papal_pdf.soup(path, entry["slug"])
    else:
        with open(path, "rb") as f:
            soup = BeautifulSoup(f.read(), "lxml")
    # A third tier of headings (`h4`) is marked level 3, one tier below the rest.
    levels = {" ".join(el.get_text(" ").split()): 3 for el in soup.find_all("h4")}
    toks = tokens(soup, entry["slug"], articles=entry["slug"] in WITH_ARTICLES)
    if entry["slug"] in WITH_ARTICLES and len(toks) > 1 and toks[-1].kind == "closing" \
            and toks[-2].kind == "article" and _DATING.match(toks[-1].text) \
            and len(toks[-1].text) < _DATE_CARD_MAX:
        # A papal document's dating line joins its last unit, as on every papal page
        # (1.3a): Vultum Dei Quaerere's, after Art. 14.
        last, date = toks[-2], toks[-1]
        toks = toks[:-2] + [last._replace(text=f"{last.text}\n\n{date.text}",
                                          segments=last.segments + date.segments)]
    return document_from_tokens(entry, collection, toks, heading_levels=levels)


def document_from_tokens(entry: dict, collection: str, toks: list[Token], *,
                         url: str | None = None, text_replaced: str | None = None,
                         translation: str = "", metadata: dict | None = None,
                         passage_metadata: dict | None = None,
                         callers: bool = True,
                         heading_levels: dict[str, int] | None = None,
                         source_key: str | None = None,
                         id_parts: tuple | None = None) -> Document:
    """A document from its tokens, by the rules every papal source shares. A document
    built from another edition than its manifest's page (1.3d's printings) names that
    edition's `url`, the `text_replaced` every passage declares, its `translation`, and any
    further document and passage metadata (a scanned printing's label, 1.2f), and
    `callers=False`, since its text holds no site note callers (`_clean`). A document in
    `_MARKED_HEADINGS` marks the headings each unit opens with (#445): a chapter's level
    1, any other level 2, or the level `heading_levels` gives its text. A page another
    adapter owns names its own `source_key` and the `id_parts` its new ID derives from."""
    slug, author = entry["slug"], entry["author"]
    url = url or entry["url"]
    title = _disambiguate_title(entry["title"], slug, entry["year"])
    source_key = source_key or f"{collection}/{slug}"
    did = resolve_document_id(collection, source_key, id_parts or (collection, slug))
    has_sec = any(t.kind == "section" for t in toks)
    # A page that prints no caller "(N)" under 100 prints none: its "(313)" is a year.
    parens = any(_FIRST_PAREN_CALLER.search(t.text) for t in toks)
    meta = {"pope": author, "url": url, "source_url": url, **(passage_metadata or {})}
    units: list[_Unit] = []

    def emit(content: str, ref: str | None, base_anchor: str, ckey: str, clabel: str,
             unit: str | None, segments: list[Segment], held: list[Token] = ()) -> None:
        content = _clean(content, slug, callers, parens)
        if not content:
            return
        pieces = pack_text(content, segments, settings.MAX_PASSAGE_CHARS)
        marks = None
        if slug in _MARKED_HEADINGS:
            found = _heading_marks(content, held, clabel, heading_levels or {})
            pieces = headings.hold_headings(content, pieces, found)
            marks = headings.split_marks(content, pieces, found)
        units.append(_Unit(content, pieces, ref, base_anchor, ckey, clabel, unit, segments,
                           marks))

    # A line naming only the document is its masthead (Incarnationis Mysterium).
    pre = [t for t in toks if t.kind == "preamble"
           and t.text.strip().casefold() != entry["title"].casefold()]
    opening: list[Token] = []
    if pre:
        text = "\n\n".join(t.text for t in pre).strip()
        if not _INTITULATION.search(pre[0].text) \
                and not (pre[0].text.startswith("TO ") and is_shouting(pre[0].text)):
            # an address in capitals is text
            text = strip_leading_caps(text).strip()
        if len(text) < _SHORT_PASSAGE:      # "Dear Friends," (Dilecti Amici) opens §1
            opening = [Token("heading", None, text, [s for t in pre for s in t.segments])]
        else:
            emit(text, f"{title} — Preamble", _anchor(slug, "preamble"),
                 make_anchor(slug, "preamble"), "Preamble", None,
                 [s for t in pre for s in t.segments])

    paragraphs = [t.number for t in toks if t.kind in ("para", "text")]
    bucket_range: dict[int, tuple[int, int]] = {}
    if not has_sec:
        for n in paragraphs:
            b = (n - 1) // _BUCKET
            lo, hi = bucket_range.get(b, (n, n))
            bucket_range[b] = (min(lo, n), max(hi, n))
    # With at most 20 paragraphs there is one chapter, named for the document. So too with
    # no printed numbers: a paragraph range would name numbers the source does not have.
    single = not has_sec and (len(paragraphs) <= _BUCKET
                              or not any(t.kind == "para" for t in toks))

    sec_ord = 0
    cur_key = cur_label = None
    empty_chapter = False
    pending: list[Token] = opening
    for t in toks:
        if t.kind == "section":
            label = _chapter_label(t.text)
            numbered = _NUMBERED_PART.match(t.text)
            if numbered and collection == "church-law":     # "II THE SACRED CONGREGATION …"
                label = f"{numbered[1]}. {_chapter_label(numbered[2])}"   # a law's part
            if t.part and any(u.chapter_label == label for u in units):
                label = f"{t.part}, {label}"    # a later series' "Appendix I" (a law's norms)
            if cur_key is not None and sum(
                    len(h.text) for h in pending if h.kind == "epigraph") >= _EPIGRAPH_MAX:
                # Text under a heading with no number after it, the Syllabus's section IV.
                # It is its own unit: it opens no numbered paragraph of another section.
                part = f"text-{sec_ord}"
                emit("\n\n".join(h.text for h in pending), f"{title}, {cur_label}",
                     _anchor(slug, part), cur_key, cur_label, None,
                     _with_headings(pending[:-1], pending[-1].segments))
                pending = []
            elif cur_key is not None and empty_chapter and _MAJOR.match(cur_label):
                label = f"{cur_label}: {label}"     # the division has its subsection's text
            sec_ord += 1
            cur_key = make_anchor(slug, f"sec-{sec_ord}")
            cur_label = label
            empty_chapter = True
            if t.segments:      # a label the source does not print names the chapter only
                pending.append(t)
            continue
        if t.kind in ("heading", "epigraph"):
            pending.append(t)
            continue
        if t.kind == "prayer":
            label = _chapter_label(t.text)
            k = sum(1 for u in units if "/prayer-" in u.base_anchor) + 1
            part = make_anchor(slug, f"prayer-{k}")
            emit("\n\n".join(s.text for s in t.segments), f"{title}, {label}", part, part, label,
                 None, t.segments)
            continue
        if t.kind == "norm":
            ckey, clabel = cur_key or make_anchor(slug, "sec-0"), cur_label or "Norms"
            text = "\n\n".join([h.text for h in pending] + [t.text])
            segments = _with_headings(pending, t.segments)
            held, pending = pending, []
            empty_chapter = False
            emit(text, f"{title}, Norm {t.number}", _anchor(slug, f"norm-{t.number}"), ckey,
                 clabel, f"Norm {t.number}", segments, held)
            continue
        if t.kind == "article":
            ckey, clabel = cur_key or make_anchor(slug, "sec-0"), cur_label or title
            first = t.text.split("\n\n", 1)[0]
            kind, _, label = _article_head(first) or _article_head(first, roman=True) \
                or _article_head(first, provision=True)
            text = "\n\n".join([h.text for h in pending] + [t.text])
            segments = _with_headings(pending, t.segments)
            held, pending = pending, []
            empty_chapter = False
            if t.part:      # a later series of articles (Veritatis Gaudium's norms)
                label = f"{t.part}, {label}"
                kind = f"{_SLUG_WORDS.sub('-', t.part.lower()).strip('-')}-{kind}"
            emit(text, f"{title}, {label}",
                 _anchor(slug, f"{kind}-{t.number}"), ckey,
                 clabel, label, segments, held)
            continue
        if t.kind == "closing":
            label = f"{t.part}, Conclusion" if t.part else "Conclusion"
            part = make_anchor(slug, "closing" if not t.part else
                               f"{_SLUG_WORDS.sub('-', t.part.lower()).strip('-')}-closing")
            emit(t.text, f"{title}, {label}", part, part, label, None, t.segments)
            continue
        if t.kind not in ("para", "text", "preface"):
            continue
        n = t.number
        if has_sec:
            if cur_key is None:
                cur_key, cur_label = make_anchor(slug, "sec-0"), "Introduction"
            ckey, clabel = cur_key, cur_label
        elif single:
            ckey, clabel = make_anchor(slug, "bucket-0"), title
        elif t.kind == "preface":
            ckey, clabel = make_anchor(slug, "bucket-0"), _bucket_label(*bucket_range[0])
        else:
            b = (n - 1) // _BUCKET
            ckey, clabel = make_anchor(slug, f"bucket-{b}"), _bucket_label(*bucket_range[b])
        text = "\n\n".join([h.text for h in pending] + [t.text])
        segments = _with_headings(pending, t.segments)
        held, pending = pending, []
        empty_chapter = False
        if t.kind == "preface":
            label = cur_label or "Preface"
            emit(text, f"{title}, {label}", _anchor(slug, "preface"), ckey, clabel, None, segments,
                 held)
        elif t.kind == "para" and t.part:
            emit(text, f"{title}, {t.part}, §{n}", _anchor(slug, f"{t.part.lower()}-{n}"), ckey,
                 clabel, f"{t.part}, §{n}", segments, held)
        elif t.kind == "para":
            emit(text, f"{title}, §{n}", _anchor(slug, str(n)), ckey, clabel, f"§{n}", segments,
                 held)
        else:
            emit(text, None, _anchor(slug, str(n)), ckey, clabel, None, segments, held)

    passages = _passages(units, title, meta)
    if text_replaced:
        for p in passages:
            p.metadata = {**p.metadata, "text_replaced": text_replaced}
    elif slug in _NEW_TRANSLATION:
        changed = _NEW_TRANSLATION[slug]
        for p in passages:
            if changed is None or unit_anchor(p.anchor).split("/", 1)[1] in changed:
                p.metadata = {**p.metadata, "text_replaced": TEXT_REPLACED}
    _log_short(title, passages)
    doc_meta = {"url": url, "source_url": url, "pope": author,
                "source_key": source_key, "anchor_scheme": ANCHOR_SCHEME,
                "genre": _genre(entry, source_key), **(metadata or {})}
    if entry.get("form"):
        doc_meta["form"] = entry["form"]
    return Document(id=did, collection=collection, title=title, author=author,
                    year=entry["year"], translation=translation, metadata=doc_meta,
                    passages=passages)


def _genre(entry: dict, source_key: str) -> str:
    """The manifest's genre (1.3b), which the release report shows and 2.3 copies into the
    registry. A manifest vendored before 1.3b has none: re-vendor rather than guess."""
    if not entry.get("genre"):
        raise ValueError(f"{source_key}: the manifest has no genre; run "
                         "`python3 scripts/vendor_sources.py --collection <collection>` "
                         "to copy it from papal_genres.csv")
    return entry["genre"]


def _with_headings(headings: list[Token], segments: list[Segment]) -> list[Segment]:
    """`segments` with the headings opening the first of them, so that packing never
    leaves a heading alone on a card."""
    if not headings or not segments:
        return segments
    opening = "\n\n".join([h.text for h in headings] + [segments[0].text])
    return [Segment(segments[0].locator, opening)] + segments[1:]


def _bucket_label(lo: int, hi: int) -> str:
    return f"Paragraphs {lo}–{hi}" if lo != hi else f"Paragraph {lo}"


def _passages(units: list[_Unit], title: str, meta: dict) -> list[Passage]:
    """Passages in reading order. A unit with no citation of its own (an unnumbered
    source's paragraph) cites its chapter and its place among the chapter's passages."""
    counts: dict[str, int] = {}
    for u in units:
        if u.reference is None:
            counts[u.chapter_key] = counts.get(u.chapter_key, 0) + len(u.pieces)
    seen: dict[str, int] = {}
    passages: list[Passage] = []
    anchors = unique_unit_anchors([u.base_anchor for u in units], [len(u.pieces) > 1 for u in units])
    for u, anc in zip(units, anchors):
        named = name_pieces(anc, u.content, u.pieces, u.segments)
        for k, (piece, (anchor, held)) in enumerate(zip(u.pieces, named), 1):
            if u.reference is None:
                seen[u.chapter_key] = seen.get(u.chapter_key, 0) + 1
                base = title if u.chapter_label == title else f"{title}, {u.chapter_label}"
                reference = piece_reference(base, None, None, seen[u.chapter_key],
                                            counts[u.chapter_key])
            else:
                reference = piece_reference(u.reference, None, None, k, len(u.pieces))
            passages.append(Passage(content=piece, reference=reference, anchor=anchor,
                                    chapter_key=u.chapter_key, chapter_label=u.chapter_label,
                                    position=len(passages), unit_label=u.unit_label,
                                    metadata=headings.with_headings(meta, u.marks[k - 1])
                                    if u.marks else meta,
                                    source_units=held))
    return passages


def _log_short(title: str, passages: list[Passage]) -> None:
    """A passage this short is logged: the health rule's exceptions are read from here."""
    for p in passages:
        if len(p.content) < _SHORT_PASSAGE:
            log.info("%s: %s holds %d characters", title, p.anchor, len(p.content))


def build_documents(collection: str, src_dir: str) -> list[Document]:
    """Every manifest entry but a document an open `document` removal holds (1.3d, ADR
    0001): it emits nothing, so a publish retires its rows and keeps them."""
    with open(os.path.join(src_dir, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    from ingest import papal_printings

    held = removed_document_ids()
    # A document no site page gives follows the manifest's, from its printing alone
    # (Inter Cunctas, 5.9).
    manifest = manifest + [papal_printings.entry_of(p)
                           for p in papal_printings.printed_only(collection)]
    # A document published in part from the site's page (Exsurge Domine's propositions,
    # R9) leaves out the passages an open `passage` removal holds, as a printing does, and
    # takes any passage a printing adds to it (its censure, 5.9).
    return [papal_printings.build_document(e, collection, src_dir)
            if papal_printings.printing(collection, e["slug"])
            else papal_printings.with_additions(
                drop_removed(build_document(e, collection, src_dir)), collection, e["slug"])
            for e in manifest
            if resolve_document_id(collection, f"{collection}/{e['slug']}",
                                   (collection, e["slug"])) not in held]
