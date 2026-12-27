"""S. Cyril of Alexandria in the Library of the Fathers, vol. 47 (Oxford, 1881), translated
by P. E. Pusey: four documents (corpus-cleanup 5.6c; Carter, 5 Dec 2026), each from Roger
Pearse's transcription checked against the scan `fivetomesagainst47cyri` (`ocr/typed.py`),
read from the frozen texts `ocr/texts/lof-cyril-47-*.json`:

- the Five Tomes against Nestorius (pp. 1–184): a section per Tome, found by the
  translator's summary at its head, which is left out (rule G), and cut at Cyril's
  numbered sections ("§3.") where a Tome runs past `MAX_SECTION_CHARS`;
- the Scholia on the Incarnation (pp. 185–236): a section per numbered scholion
  ("2. How we must understand Emmanuel."), its title a level-1 heading that repeats the
  section's label (`chapter_title`);
- That Christ is One (pp. 237–319): the dialogue with Hermias, cut at its speakers' turns
  into sections by length, labelled by their pages; the summary at its head left out;
- the fragments against Diodore, Theodore and the Synousiasts (pp. 320–377): a section
  per work they come from, each fragment's number a level-2 heading and the catena's line
  naming its source ("The same from the first book against Theodore."), its speaker lines
  ("THEODORE.", "S. CYRIL.") and the rubric over each work's opening words ("of which the
  beginning is") level-3 ones.

The words of Nestorius, Diodore and Theodore that Cyril quotes are the positions he
rejects (Carter, 5 Dec 2026): each extract is a passage of its own with `voice`
"rejected", as the Summa's objections are. Nestorius's are set apart in the print (the
transcription's blockquotes); Diodore's open "DIODORE. \"…", or with a quotation mark
under the catena's line citing them; Theodore's open with a quotation mark, under the line
naming them, or follow Cyril's own "…the same Theodore
again said," in one paragraph (p. 360). Where Cyril answers in the same paragraph, the
extract ends at its closing mark. Scripture set in italics is quoted, as in the
Commentary on S. John (`cyril_scans.quoted`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import AUTHOR, MAX_SECTION_CHARS, SOURCE, SHORT, _pieces, quoted  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import to_roman  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

SCAN = "fivetomesagainst47cyri"
REJECTED = "rejected"


@dataclass(frozen=True)
class Treatise:
    work: str        # the OCR work
    slug: str
    title: str
    year: int | None     # Quasten's (Spanish ed., II pp. 136–138); That Christ is One undated
    genre: str = "treatise"


NESTORIUS = Treatise("lof-cyril-47-nestorius", "five-tomes-against-nestorius",
                     "Five Tomes against Nestorius", 430)
SCHOLIA = Treatise("lof-cyril-47-scholia", "scholia-on-the-incarnation",
                   "Scholia on the Incarnation of the Only-Begotten", 431)
CHRIST_IS_ONE = Treatise("lof-cyril-47-christ-is-one", "that-christ-is-one",
                         "That Christ is One", None)
FRAGMENTS = Treatise("lof-cyril-47-fragments", "against-diodore-and-theodore",
                     "Fragments against Diodore of Tarsus, Theodore of Mopsuestia and the "
                     "Synousiasts", 438)
TREATISES = (NESTORIUS, SCHOLIA, CHRIST_IS_ONE, FRAGMENTS)

# The fragments' sources, by the printed page each opens on.
FRAGMENT_SOURCES = (
    ("320", "against-diodore", "Against Diodore of Tarsus"),
    ("337", "against-theodore-1", "Against Theodore of Mopsuestia, Book I"),
    ("350", "against-theodore-2", "Against Theodore of Mopsuestia, Book II"),
    ("363", "against-the-synousiasts", "Against the Synousiasts"),
)

_SECTION = re.compile(r"^§(\d+)\. ")
_NUMBER = re.compile(r"^(\d+)\.$")
_EDITORS = re.compile(r"^\[[^\[\]]*\]$")
_SCHOLION = re.compile(r"^(\d+)\. (.+)$")
# The catena's speaker lines, set as text ("THEODORE.", "S. CYRIL."): headings.
_SPEAKER = re.compile(r"^(?:S\. )?(?:CYRIL|THEODORE|DIODORE)\.$")
# A line naming Theodore's words, then the words, in one paragraph (p. 360: "the same
# Theodore again said, \"But this testimony…\"").
_NAMED = re.compile(r"^(.{0,200}?\bTheodore\b.{0,100}?\b(?:said|says|saith|writes|wrote),) (?=[\"“])")
# Theodore's words in the fragments: a paragraph opening with a quotation mark, or with
# his name before it ("Theodore. \"But yea…", "The words of Theodore. \"What is man…").
_THEODORE = re.compile(r"^(?:(?:The words of )?Theodore\. )?[\"“]")
# Diodore's words in the fragments against him: "DIODORE. \"For while the Lord…\"" (p. 330).
_DIODORE = re.compile(r"^DIODORE\. [\"“]")
# The rubric over each source's opening words (its incipit): a heading, not a quotation.
_RUBRIC = re.compile(r"^(?:of which the beginning is|which begins)$")
# A speaker line naming Cyril: his words follow, never an extract of another's.
_CYRIL = re.compile(r"^(?:S\. )?CYRIL\.$")


@dataclass
class _Para:
    text: str
    page: str
    setting: str = ""
    italics: list[tuple[int, int]] = field(default_factory=list)  # (start, end) in text
    source: str = ""    # the id of the checked passage it comes from


@dataclass
class _Section:
    key: str
    label: str
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[str, int] = field(default_factory=dict)
    rejected: set[str] = field(default_factory=set)
    pages: list[str] = field(default_factory=list)
    sources: list[_Para] = field(default_factory=list)   # each paragraph's, in step

    def add(self, para: _Para, text: str | None = None) -> None:
        self.paragraphs.append(text if text is not None else para.text)
        self.sources.append(para)
        if para.page not in self.pages:
            self.pages.append(para.page)


def read_paragraphs(data: dict) -> list[_Para]:
    """The work's paragraphs in order; a passage that opens inside the paragraph before it
    (`continues`) is joined to it."""
    out: list[_Para] = []
    for p in data["passages"]:
        spans = [tuple(span) for span in p.get("italics", [])]
        settings = p.get("settings") or []
        opens = p.get("paragraph_pages") or []
        at = 0
        # Settings and pages go by paragraph, as the frozen text splits them.
        for k, q in enumerate(p["text"].split("\n\n")):
            body = q.strip()
            start = at + len(q) - len(q.lstrip())
            at += len(q) + 2
            if not body:
                continue
            mine = [(max(s, start) - start, min(e, start + len(body)) - start)
                    for s, e in spans if s < start + len(body) and e > start]
            mine = [m for m in mine if m[1] > m[0]]
            if k == 0 and p.get("continues") and out:
                shift = len(out[-1].text) + 1
                out[-1].text += " " + body
                out[-1].italics += [(s + shift, e + shift) for s, e in mine]
                continue
            out.append(_Para(body, opens[k] if k < len(opens) else p["pages"][0],
                             settings[k] if k < len(settings) else "", mine, p.get("id", "")))
    return out


def _split_theodore(text: str) -> tuple[str, str | None]:
    """Theodore's words, and Cyril's answer where it follows in the same paragraph: the
    extract ends at the closing mark that answers its opening one."""
    opening = text.index('"') if '"' in text[:40] else text.index("“")
    close = text.find('"' if text[opening] == '"' else "”", opening + 1)
    while close >= 0:
        rest = text[close + 1:].strip()
        # A closing mark follows a word, not a space (the transcription's stray mark in
        # 'what are God's the "Word have not', p. 344, opens nothing and closes nothing).
        if not text[close - 1].isspace() and (
                not rest or (rest[:1].isupper() or rest[:1] in "'‘\"“") and len(rest) > 20):
            break
        close = text.find(text[close], close + 1)
    if close < 0 or not text[close + 1:].strip():
        return text, None
    return text[:close + 1].strip(), text[close + 1:].strip()


def sections(treatise: Treatise, data: dict | None = None,
             dropped: list[_Para] | None = None,
             paras: list[_Para] | None = None) -> list[_Section]:
    """The work's sections; `dropped`, where given, gets each paragraph the build leaves out."""
    data = data if data is not None else read_text(treatise.work)
    if paras is None:
        paras = read_paragraphs(data)
    dropped = dropped if dropped is not None else []
    out: list[_Section] = []
    if treatise is NESTORIUS:
        tome = 0
        for para in paras:
            if para.setting == "quote small":      # a Tome's summary: a Tome opens
                tome += 1
                out.append(_Section(f"tome-{tome}", f"Tome {to_roman(tome)}"))
                dropped.append(para)
                continue
            section = out[-1]
            m = _SECTION.match(para.text)
            if m and len("\n\n".join(section.paragraphs)) > MAX_SECTION_CHARS:
                section = _Section(f"tome-{tome}/s{m.group(1)}", f"Tome {to_roman(tome)}")
                out.append(section)
            text = quoted(para.text, para.italics)
            if para.setting == "quote":
                section.rejected.add(text)
            section.add(para, text)
        if tome != 5:
            raise ValueError(f"{treatise.title}: {tome} Tomes read, the work has five")
        _label_sections(out)
    elif treatise is SCHOLIA:
        for para in paras:
            m = _SCHOLION.match(para.text)
            # A scholion's title is set apart, or is the next number (the transcription
            # sets 26's as text).
            if m and (para.setting == "quote" or int(m.group(1)) == len(out) + 1):
                out.append(_Section(f"scholion-{m.group(1)}", para.text))
                out[-1].heads[para.text] = 1     # the scholion's title (`chapter_title`)
                out[-1].add(para)
                continue
            if not out:
                raise ValueError(f"{treatise.title}: text before the first scholion's title")
            out[-1].add(para, quoted(para.text, para.italics))
        numbers = [int(s.key.split("-")[1]) for s in out]
        if numbers != list(range(1, len(numbers) + 1)):
            raise ValueError(f"{treatise.title}: scholia numbered {numbers}")
    elif treatise is CHRIST_IS_ONE:
        for para in paras:
            if para.setting == "quote":            # the summary at its head
                dropped.append(para)
                continue
            if not out or (len("\n\n".join(out[-1].paragraphs)) > MAX_SECTION_CHARS
                           and para.text.startswith("A.")):
                out.append(_Section(f"part-{len(out) + 1}", ""))
            out[-1].add(para, quoted(para.text, para.italics))
        # A part ends where its last paragraph does: on its passage's last page, or on the
        # page the next part opens on, whichever comes first.
        last = {p.get("id", ""): p["pages"][-1] for p in data["passages"]}
        for s, after in zip(out, out[1:] + [None]):
            end = int(last.get(s.sources[-1].source, s.pages[-1]))
            if after is not None:
                end = min(end, int(after.pages[0]))
            s.label = f"pp. {s.pages[0]}–{max(end, int(s.pages[-1]))}"
    else:
        sources = list(FRAGMENT_SOURCES)
        for para in paras:
            while sources and int(para.page) >= int(sources[0][0]):
                _, key, label = sources.pop(0)
                out.append(_Section(key, label))
            section = out[-1]
            if _EDITORS.match(para.text):     # the editors' bracketed line (p. 340)
                dropped.append(para)
                continue
            if _NUMBER.match(para.text):
                section.heads[para.text] = 2
                section.add(para)
            elif para.setting.startswith("quote") or _SPEAKER.match(para.text) \
                    or _RUBRIC.match(para.text):
                section.heads[para.text] = 3
                section.add(para)
            elif (section.key.startswith("against-theodore") and _THEODORE.match(para.text)
                  or section.key == "against-diodore" and (
                      _DIODORE.match(para.text)
                      # or his words opening straight under the catena's line citing
                      # them ("and again citing Diodore who says,", pp. 331–332)
                      or para.text[:1] in "\"“" and section.paragraphs
                      and section.paragraphs[-1] in section.heads
                      and not _CYRIL.match(section.paragraphs[-1]))):
                words, answer = _split_theodore(quoted(para.text, para.italics))
                section.rejected.add(words)
                section.add(para, words)
                if answer:
                    section.add(para, answer)
            elif section.key.startswith("against-theodore") and _NAMED.match(
                    text := quoted(para.text, para.italics)) and text.rstrip()[-1:] in "\"”":
                naming = _NAMED.match(text).group(1)
                section.add(para, naming)
                words = text[len(naming):].strip()
                section.rejected.add(words)
                section.add(para, words)
            else:
                section.add(para, quoted(para.text, para.italics))
        # A source's first heading printed on the page before it opens (its "1.") goes
        # with it.
        for before, after in zip(out, out[1:]):
            while before.paragraphs and before.paragraphs[-1] in before.heads:
                text = before.paragraphs.pop()
                after.paragraphs.insert(0, text)
                after.sources.insert(0, before.sources.pop())
                after.heads[text] = before.heads.pop(text)
        if [s.key for s in out] != [k for _, k, _ in FRAGMENT_SOURCES]:
            raise ValueError(f"{treatise.title}: sources read {[s.key for s in out]}")
    return [s for s in out if s.paragraphs]


def _label_sections(out: list[_Section]) -> None:
    """A Tome cut at its sections is labelled by the sections each part holds."""
    shared = {s.label for s in out if sum(o.label == s.label for o in out) > 1}
    for s in out:
        numbers = [int(m.group(1)) for m in (_SECTION.match(q) for q in s.paragraphs) if m]
        if numbers and s.label in shared:
            span = f"§{numbers[0]}" if len(numbers) == 1 else f"§§{numbers[0]}–{numbers[-1]}"
            s.label = f"{s.label}, {span}"


def _runs(section: _Section) -> list[tuple[int, int, bool]]:
    """(start, end, rejected) of each run of paragraphs that is all Cyril's or all a
    rejected extract: an extract is never packed with Cyril's words."""
    paras = section.paragraphs
    rejected = [q in section.rejected for q in paras]
    # The heading over an extract (the catena's line naming it) opens the extract's run,
    # even straight after another extract ("he said again").
    opens = set()
    for k in range(len(paras) - 2, -1, -1):
        # Not Cyril's speaker line: his words follow it (p. 360).
        if paras[k] in section.heads and rejected[k + 1] and not _CYRIL.match(paras[k]):
            rejected[k] = True
            opens.add(k)
    opens = {k for k in opens if k - 1 not in opens}   # headings over it open it together
    runs, start = [], 0
    for k in range(1, len(paras) + 1):
        if k == len(paras) or rejected[k] != rejected[start] or k in opens:
            runs.append((start, k, rejected[start]))
            start = k
    return runs


def source_key(treatise: Treatise) -> str:
    return f"{SOURCE}/{SCAN}/{treatise.slug}"


def build_document(treatise: Treatise, data: dict | None = None) -> Document:
    data = data if data is not None else read_text(treatise.work)
    did = resolve_document_id(SOURCE, source_key(treatise), (SOURCE, treatise.slug))
    passages: list[Passage] = []
    for section in sections(treatise, data):
        chapter_key = make_anchor(treatise.slug, *section.key.split("/"))
        # Headings as the passage's text sets them, once clean_text has normalized it.
        heads = {clean_text(k).strip(): level for k, level in section.heads.items()}
        held = set(section.heads) | {q for q in section.paragraphs if len(q) < SHORT
                                     and q not in section.rejected}
        pieces: list[tuple[int, str, bool]] = []
        for lo, hi, rejected in _runs(section):
            pieces += [(lo + first, text, rejected)
                       for first, text in _pieces(section.paragraphs[lo:hi], held)]
        anchors = piece_anchors(chapter_key, pieces)
        for k, (anchor, (first, body, rejected)) in enumerate(zip(anchors, pieces), 1):
            # Each paragraph cleaned alone, so no heading runs into its neighbour (p. 330).
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            # A scholion's title repeats its section's label: `chapter_title` (H8).
            marks = [mark(a, b, level=heads[content[a:b]],
                          chapter_title=heads[content[a:b]] == 1
                          and content[a:b] == clean_text(section.label).strip())
                     for a, b in paragraphs(content) if content[a:b] in heads]
            reference = piece_reference(f"{treatise.title}, {section.label}", None, None,
                                        k, len(pieces))
            passage = Passage(
                content=content, reference=reference, anchor=anchor,
                chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks),
                voice=REJECTED if rejected else None)
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=treatise.title, author=AUTHOR, year=treatise.year,
        metadata={"source": "Library of the Fathers 47 (Oxford, 1881), Roger Pearse's "
                            "transcription checked against the Internet Archive scan (1.2f)",
                  "source_key": source_key(treatise),
                  "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": treatise.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f): each of its
    paragraphs with its role (text, heading, rejected, or dropped)."""
    treatise = next(t for t in TREATISES if t.work == data["work"])
    dropped: list[_Para] = []
    out: list[tuple[int, str, str]] = []
    paras = read_paragraphs(data)
    order = {id(p): k for k, p in enumerate(paras)}
    for section in sections(treatise, data, dropped, paras):
        rejected = [False] * len(section.paragraphs)
        for lo, hi, r in _runs(section):
            rejected[lo:hi] = [r] * (hi - lo)
        for k, (para, text) in enumerate(zip(section.sources, section.paragraphs)):
            if para.source == passage_id:
                role = "heading" if text in section.heads else "rejected" if rejected[k] else "text"
                out.append((order[id(para)], clean_text(text), role))
    out += [(order[id(p)], clean_text(p.text), "dropped") for p in dropped if p.source == passage_id]
    return [(text, role) for _, text, role in sorted(out, key=lambda e: e[0])]


def build_documents() -> list[Document]:
    return [build_document(t) for t in TREATISES]
