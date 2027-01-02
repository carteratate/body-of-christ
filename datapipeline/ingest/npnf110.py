"""NPNF1-10 (1888), Chrysostom's Homilies on Matthew: Homilies LIII, LIV, LVIII and LXXIX
put back in their places (5.6a part 3; Carter, 8 Dec 2026, Decision log "Matthew's four
homilies: CCEL's lost pages, not lost homilies").

CCEL's transcription did not lose these four homilies: it lost the pages where they begin
(and LIII's last pages), and runs the text on under the homily before each. Its div for
Homily LII holds LII, most of LIII and nearly all of LIV; its Homily LVII holds LVII (less a
page) and most of LVIII; its Homily LXXVIII holds LXXVIII and most of LXXIX. Each loss falls
between a footnote's call and the text after it, and the note there is spliced from two
pages. `prepare` puts the volume right before it is built, from the Toronto copy of the same
printing, `selectlibraryofn10auguuoft`, read through the OCR tool:

- each CCEL paragraph a loss runs through is cut at that note, which goes: each of the five
  is spliced from two pages' notes. The notes of the pages lost go with them, as the scan's
  own notes are left out (the editors' notes are counted, never shown);
- what the scan has there goes in between: the end of LII, LVII's lost page and its end,
  and the end of LXXVIII (`ocr/texts/npnf110-matthew-gaps.json`), and LIII's last pages,
  and the openings of LVIII and LXXIX (`ocr/texts/npnf110-matthew-four.json`); its first
  paragraph runs on from CCEL's, and its last runs into CCEL's where CCEL's text resumes;
- the four homilies become divs of their own, as CCEL sets the others (`iii.homily-LIII`:
  CCEL numbers its divs as if they did not exist, and div `iii.LIII` is Homily LV), each with
  its number line, its reference and the Scripture reading set over it, from the scan; the
  CCEL paragraphs that are theirs move into them, renamed into the div
  (`iii.homily-LIII-p76`), and the scan's paragraphs are `-s1`, `-s2`, ...

The homilies reader builds them as it builds the rest. Passages holding the scan's text
carry its OCR label (`label_scanned`). The scan's straight quotation marks are set curly,
as CCEL's text has them, each double mark taken as opening or closing in turn through the
paragraph (the space the OCR read inside one goes), and a single one as opening only
before a word it does not end.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree.ElementTree import Element

from ingest.cyril_vol47 import read_paragraphs
from model import Document
from normalize.text import clean_text
from ocr.fixes import read_text
from ocr.label import label_passage

FILE = "npnf110.xml"
WORK = "npnf110-matthew-four"
GAPS_WORK = "npnf110-matthew-gaps"
SCAN = "selectlibraryofn10auguuoft"
DIV = "iii"
# Each homily: its number, its unit in the four homilies' frozen text, its reference.
HOMILIES = (("LIII", "homily-53", "Matt. XV. 32."), ("LIV", "homily-54", "Matt. XVI. 13."),
            ("LVIII", "homily-58", "Matt. XVII. 22, 23."),
            ("LXXIX", "homily-79", "Matt. XXV. 31-41."))
# The reference a heading misprints, read as the reading it heads gives it: Homily LIV's
# reading is Matt. xvi. 13 ("Caesarea Philippi"), headed "Matt. XIV. 13." on p. 332;
# NPNF1-08's misprinted Psalm XIII is labelled rightly the same way.
_NUMBER = re.compile(r"^HOMILY ([IVXL]+)\.$")
_REFERENCE = re.compile(r"^Matt\. [IVXL]+\. [\d, —–-]+\.$")
NUMBER_CLASS, REFERENCE_CLASS, READING_CLASS, BODY_CLASS = "c24", "c47", "c53", "c13"

def chapter_key(number: str) -> str:
    return f"{DIV}.homily-{number}"


def _curly(paragraph: str) -> str:
    """The paragraph with curly quotation marks for the OCR's straight ones. Where the
    double marks pair up, they open and close in turn; where one is left over (a quotation
    running on from the paragraph before, or on into the next), each is read by its
    neighbours, and in turn only where a space stands on both sides. The space the OCR
    read inside a mark goes."""
    doubles = [m.start() for m in re.finditer(r'"', paragraph)]
    paired = len(doubles) % 2 == 0
    out, opening, last = [], True, 0
    for at in doubles:
        out.append(paragraph[last:at])
        before = paragraph[at - 1] if at else ""
        after = paragraph[at + 1] if at + 1 < len(paragraph) else ""
        if not paired:
            if at == 0 or before in "([—":
                opening = True
            elif before != " " and before:
                opening = False
            elif after and after != " ":
                opening = True
        if opening:
            out.append("“")
            last = at + 1
            while last < len(paragraph) and paragraph[last] == " ":
                last += 1
        else:
            out[-1] = out[-1].rstrip(" ")
            out.append("”")
            last = at + 1
        opening = not opening
    out.append(paragraph[last:])
    text = "".join(out)
    return re.sub(r"(?:(?<=^)|(?<=[\s“(\[—]))'(?=\w)", "‘", text).replace("'", "’")


def units(data: dict) -> dict[str, list[str]]:
    """Each unit's paragraphs in a frozen text, cleaned and with curly quotation marks; a
    passage that opens inside the paragraph before it (the proofread's `continues`) runs
    on from it."""
    continuing = {p["id"] for p in data["passages"] if p.get("continues")}
    out: dict[str, list[str]] = {}
    previous = ""
    for para in read_paragraphs(data):
        paras = out.setdefault(re.sub(r"-\d{2}$", "", para.source), [])
        # The OCR's closing double mark read as two single ones.
        text = para.text.replace("''", '"')
        if para.source != previous and para.source in continuing and paras:
            # A word the line broke runs on whole ("atone-" / "ment").
            if re.search(r"[a-z]-$", paras[-1]) and text[:1].islower():
                paras[-1] = paras[-1][:-1] + text
            else:
                paras[-1] = f"{paras[-1]} {text}"
        else:
            # A unit's first passage that continues runs on from CCEL's text (`prepare`).
            paras.append(text)
        previous = para.source
    return {unit: [_curly(clean_text(t)) for t in paras] for unit, paras in out.items()}


def _homily(four: dict, unit: str, number: str) -> tuple[str, list[str]]:
    """A homily's reading and its body paragraphs in the four homilies' text."""
    paras = four[unit]
    m = _NUMBER.match(paras[0])
    if not m or m.group(1) != number or not _REFERENCE.match(paras[1]):
        raise ValueError(f"{WORK}: {unit} opens {paras[:2]!r}, not Homily {number}")
    return paras[2], paras[3:]


def _until(paras: list[str], words: str) -> tuple[list[str], str]:
    """The paragraphs before the one holding `words`, and that one's text before them."""
    for k, text in enumerate(paras):
        if words in text:
            return paras[:k], text[:text.index(words)].rstrip()
    raise ValueError(f"the scan's text has no {words!r}")


def _after(paras: list[str], words: str) -> tuple[str, list[str]]:
    """The text after `words` in the paragraph holding them, and the paragraphs after it."""
    for k, text in enumerate(paras):
        if words in text:
            return text[text.index(words) + len(words):].strip(), paras[k + 1:]
    raise ValueError(f"the scan's text has no {words!r}")


# --------------------------------------------------------------------------- the XML

@dataclass
class _Tail:
    """What follows a cut note in a CCEL paragraph: its tail text and later elements."""
    text: str
    children: list


def _cut(p: Element, note_id: str) -> _Tail:
    """Cut `p` at its note `note_id`: the note goes; what followed it is returned."""
    kids = list(p)
    at = next((k for k, c in enumerate(kids) if c.get("id") == note_id), None)
    if at is None or kids[at].tag != "note":
        raise ValueError(f"{p.get('id')}: no note {note_id}")
    note = kids[at]
    tail = _Tail(note.tail or "", kids[at + 1:])
    for c in kids[at + 1:]:
        p.remove(c)
    note.tail = None
    p.remove(note)
    return tail


def _append(p: Element, text: str) -> None:
    kids = list(p)
    if kids:
        kids[-1].tail = (kids[-1].tail or "").rstrip() + " " + text
    else:
        p.text = (p.text or "").rstrip() + " " + text


def _p(pid: str, text: str, cls: str = BODY_CLASS) -> Element:
    e = Element("p", {"class": cls, "id": pid})
    e.text = text
    return e


def _join(pid: str, before: str, tail: _Tail) -> Element:
    """A paragraph whose start is the scan's (`before`) and whose rest is CCEL's, after a
    cut note."""
    e = _p(pid, f"{before} {tail.text.lstrip()}".strip())
    for c in tail.children:
        e.append(c)
    return e


class _Div:
    """A homily's new div, filled in reading order."""

    def __init__(self, number: str, reference: str, reading: str):
        self.key = chapter_key(number)
        self.el = Element("div2", {"type": "Homily", "n": number, "id": self.key,
                                   "title": reference.replace("Matt.", "Matthew"),
                                   "shorttitle": f"Homily {number}"})
        self.scanned: set[str] = {"s1"}
        self.k = 0
        self.el.append(_p(f"{self.key}-h1", f"Homily {number}.", NUMBER_CLASS))
        self.el.append(_p(f"{self.key}-h2", reference, REFERENCE_CLASS))
        self.add(reading, READING_CLASS)

    def add(self, text: str, cls: str = BODY_CLASS) -> Element:
        self.k += 1
        e = _p(f"{self.key}-s{self.k}", text, cls)
        self.scanned.add(f"s{self.k}")
        self.el.append(e)
        return e

    def join(self, before: str, tail: _Tail) -> None:
        self.k += 1
        self.scanned.add(f"s{self.k}")
        self.el.append(_join(f"{self.key}-s{self.k}", before, tail))

    def move(self, blocks: list, source: Element) -> None:
        """CCEL's blocks, moved here and renamed into this div."""
        old = source.get("id")
        for b in blocks:
            source.remove(b)
            pid = b.get("id") or ""
            if pid.startswith(old + "-"):
                b.set("id", f"{self.key}-{pid[len(old) + 1:]}")
            self.el.append(b)


def _insert_after(div: Element, block: Element, new: list) -> None:
    at = list(div).index(block) + 1
    for k, e in enumerate(new):
        div.insert(at + k, e)


# Passages holding the scan's text, by chapter: the paragraphs (locators) it is in.
SCANNED: dict[str, set[str]] = {}
# The words `print_wording` put back in the other homilies, from another scan of the edition:
# its new paragraphs, and the two of ours that took words without a new one.
_RESTORED = re.compile(r"-s\d+$")
_RESTORED_IN = {"iii.IV_1": "p88", "iii.XXV": "p60"}
RESTORED_SCAN = "nicenepostnicene0010unse_i7n8"


def _scan_paragraphs(div: Element, after: Element, texts: list[str], start: int) -> list:
    """The scan's paragraphs, set after `after` in `div` as `-s<start>`, `-s<start+1>`..."""
    key = div.get("id")
    new = [_p(f"{key}-s{start + k}", t) for k, t in enumerate(texts)]
    _insert_after(div, after, new)
    SCANNED.setdefault(key, set()).update(f"s{start + k}" for k in range(len(texts)))
    return new


def prepare(root, parent_map, four: dict | None = None, gaps: dict | None = None) -> None:
    """Put Homilies LIII, LIV, LVIII and LXXIX back in their places (the module's
    docstring). Runs once on a tree; a second run changes nothing."""
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    if chapter_key("LIII") in ids:
        return
    four = four if four is not None else units(read_text(WORK))
    gaps = gaps if gaps is not None else units(read_text(GAPS_WORK))
    SCANNED.clear()
    refs = {n: r for n, _, r in HOMILIES}
    new_divs: list[tuple[Element, list[_Div]]] = []

    # CCEL's Homily LII: LII, then LIII's text from its first paragraph, then LIV's.
    lii, p74, p154 = ids["iii.LII"], ids["iii.LII-p74"], ids["iii.LII-p154"]
    tail = _cut(p74, "iii.LII-p74.1")      # LIII's note, then its reading's end
    if "faint in the" not in "".join("".join(c.itertext()) for c in tail.children):
        raise ValueError("iii.LII-p74: CCEL's text after the cut is not LIII's reading")
    end = gaps["lii-end"]
    _append(p74, end[0])
    SCANNED["iii.LII"] = {"p74"}
    _scan_paragraphs(lii, p74, end[1:], 1)
    kids = list(lii)
    first, last = kids.index(ids["iii.LII-p76"]), kids.index(p154)
    reading, body = _homily(four, "homily-53", "LIII")
    liii = _Div("LIII", refs["LIII"], reading)
    liii.move(kids[first:last + 1], lii)
    if _cut(p154, "iii.LII-p154.1").text.strip():   # spliced: LIII's and LIV's
        raise ValueError("iii.LII-p154: text after the cut note")
    rest, more = _after(body, "want of faith;")
    _append(p154, rest)
    liii.scanned.add("p154")
    for t in more:
        liii.add(t)
    reading, _ = _homily(four, "homily-54", "LIV")
    liv = _Div("LIV", refs["LIV"], reading)
    liv.move(list(lii)[list(lii).index(ids["iii.LII-p156"]):], lii)
    new_divs.append((lii, [liii, liv]))

    # CCEL's Homily LVII: a page lost inside it, then its end lost and LVIII's opening.
    lv, p74, p85 = ids["iii.LV"], ids["iii.LV-p74"], ids["iii.LV-p85"]
    tail = _cut(p74, "iii.LV-p75.4")       # spliced: "the Element" and "led away"'s
    middle = gaps["lvii-middle"]
    if len(middle) < 2 or not tail.text.lstrip().startswith("by wine"):
        raise ValueError("iii.LV-p74: the lost page does not fit")
    _append(p74, middle[0])
    SCANNED["iii.LV"] = {"p74"}
    made = _scan_paragraphs(lv, p74, middle[1:-1], 1)
    joined = _join(f"iii.LV-s{len(middle) - 1}", middle[-1], tail)
    _insert_after(lv, made[-1] if made else p74, [joined])
    SCANNED["iii.LV"].add(f"s{len(middle) - 1}")
    tail = _cut(p85, "iii.LV-p85.1")       # spliced: LVII's note and LVIII's
    if not tail.text.lstrip().startswith("revealed to Peter"):
        raise ValueError("iii.LV-p85: CCEL's text after the cut is not LVIII's")
    end = gaps["lvii-end"]
    _append(p85, end[0])
    SCANNED["iii.LV"].add("p85")
    made = _scan_paragraphs(lv, p85, end[1:], len(middle))
    reading, body = _homily(four, "homily-58", "LVIII")
    lviii = _Div("LVIII", refs["LVIII"], reading)
    before, prefix = _until(body, "revealed to Peter")
    for t in before:
        lviii.add(t)
    lviii.join(prefix, tail)
    kids = list(lv)
    lviii.move(kids[kids.index(made[-1] if made else p85) + 1:], lv)
    new_divs.append((lv, [lviii]))

    # CCEL's Homily LXXVIII: its end lost and LXXIX's opening.
    lxxv, p56 = ids["iii.LXXV"], ids["iii.LXXV-p56"]
    tail = _cut(p56, "iii.LXXV-p56.1")     # spliced from both homilies' notes
    if not tail.text.lstrip().startswith("the other sheep"):
        raise ValueError("iii.LXXV-p56: CCEL's text after the cut is not LXXIX's")
    end = gaps["lxxviii-end"]
    _append(p56, end[0])
    SCANNED["iii.LXXV"] = {"p56"}
    made = _scan_paragraphs(lxxv, p56, end[1:], 1)
    reading, body = _homily(four, "homily-79", "LXXIX")
    lxxix = _Div("LXXIX", refs["LXXIX"], reading)
    before, prefix = _until(body, "the other sheep")
    for t in before:
        lxxix.add(t)
    lxxix.join(prefix, tail)
    kids = list(lxxv)
    lxxix.move(kids[kids.index(made[-1] if made else p56) + 1:], lxxv)
    new_divs.append((lxxv, [lxxix]))

    for source, divs in new_divs:
        holder = parent_map[source]
        at = list(holder).index(source) + 1
        for k, d in enumerate(divs):
            holder.insert(at + k, d.el)
            SCANNED[d.key] = d.scanned
    parent_map.clear()
    parent_map.update({c: p for p in root.iter() for c in p})


def label_scanned(document: Document) -> Document:
    """The OCR label on each passage holding the scan's text (`SCANNED`, and the paragraphs
    `print_wording` put back in the other homilies)."""
    for p in document.passages:
        mine = SCANNED.get(p.chapter_key, set())
        locators = [locator for locator, _ in (p.source_units or ())]
        if any(x in mine for x in locators):
            label_passage(p, SCAN)
        elif any(_RESTORED.search(x) or x == _RESTORED_IN.get(p.chapter_key) for x in locators):
            label_passage(p, RESTORED_SCAN)
    return document
