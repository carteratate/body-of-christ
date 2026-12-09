"""Bede's Ecclesiastical History (Sellar, 1907): the parts CCEL's copy lacks (5.6a; Carter,
9 Dec 2026).

CCEL's `bede-history.xml` prints neither Bede's preface (his dedication to King Ceolwulf)
nor Book I, chapter 7 (the passion of St Alban) nor Book V, chapter 6 (Herebald); its divs
skip from VI to VIII. Project Gutenberg's text of the same translation (eBook #38326,
`bede-gutenberg-38326.html`, Sellar's revision of Giles) has all three. `prepare` reads
them from it and sets each into the ThML tree as a chapter div in its place, so they are
built with the rest: the preface opens the History, before Book I.

From the Gutenberg text: each paragraph and quoted verse, without its note calls (`<a>` to Sellar's notes,
rule G) and its page markers ("[pg 015]"); the chapter's title from its heading.
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET

from lxml import etree, html

FILE = "bede-history.xml"
GUTENBERG = "bede-gutenberg-38326.html"

# (div id to make, title, heading the Gutenberg text prints, CCEL div it goes after, or the
# book div it opens).
PARTS = (
    ("v.preface", "Preface", "Preface", None, "v"),
    ("v.i.ch7", "VII. The Passion of St. Alban and his companions",
     "Chap. VII. The Passion of St. Alban", "v.i.vi", None),
    ("v.v.ch6", "VI. How, both by his prayers and blessing, he recalled from death one of "
                "his clerks", "Chap. VI. How, both by his prayers and blessing", "v.v.v", None),
)
_PAGE = re.compile(r"\s*\[pg\s+\d+\]\s*")


def _text(e) -> str:
    """A paragraph's text without note calls and page markers."""
    e = etree.fromstring(html.tostring(e))
    for a in e.iter("a"):
        tail = a.tail or ""
        parent = a.getparent()
        prev = a.getprevious()
        if prev is not None:
            prev.tail = (prev.tail or "") + tail
        else:
            parent.text = (parent.text or "") + tail
        parent.remove(a)
    for s in list(e.iter("span")):
        if _PAGE.fullmatch((s.text or "")) and not len(s):
            tail = s.tail or ""
            parent, prev = s.getparent(), s.getprevious()
            if prev is not None:
                prev.tail = (prev.tail or "") + " " + tail
            else:
                parent.text = (parent.text or "") + " " + tail
            parent.remove(s)
    return " ".join(_PAGE.sub(" ", "".join(e.itertext())).split())


def read_parts(path: str) -> dict[str, list[str]]:
    """Each part's paragraphs, by the div id it is given, from the Gutenberg text."""
    body = html.parse(path).getroot().body
    # Headings, paragraphs and verse (a quoted line group, `div.tei-lg`), in order.
    blocks = [e for e in body.iter("h1", "h2", "h3", "p", "div")
              if e.tag != "div" or "tei-lg" in (e.get("class") or "")]
    out: dict[str, list[str]] = {}
    for div_id, _, heading, _, _ in PARTS:
        start = next((k for k, e in enumerate(blocks) if e.tag in ("h1", "h2", "h3")
                      and " ".join(e.text_content().split()).startswith(heading)
                      and (div_id != "v.preface" or k + 1 < len(blocks)
                           and "Ceolwulf" in blocks[k + 1].text_content())), None)
        if start is None:
            raise ValueError(f"{GUTENBERG}: no heading {heading!r}")
        paras = []
        for e in blocks[start + 1:]:
            if e.tag in ("h1", "h2", "h3"):
                break
            if (t := _text(e)):
                paras.append(t)
        if not paras:
            raise ValueError(f"{GUTENBERG}: nothing under {heading!r}")
        out[div_id] = paras
    return out


def prepare(root, parent_map, folder: str) -> None:
    """Set the three parts into CCEL's tree, each a chapter div with its paragraphs."""
    parts = read_parts(os.path.join(folder, GUTENBERG))
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    for div_id, title, _, after, opens in PARTS:
        div = ET.Element("div3", id=div_id, title=title)
        head = ET.SubElement(div, "h3", id=f"{div_id}-p0.1")
        head.text = "PREFACE" if div_id == "v.preface" else f"CHAP. {title}"
        for k, text in enumerate(parts[div_id], 1):
            p = ET.SubElement(div, "p", id=f"{div_id}-p{k}")
            p.text = text
        if opens:
            parent = divs[opens]
            first = next(c for c in parent if str(c.tag).startswith("div"))
            parent.insert(list(parent).index(first), div)
        else:
            parent = parent_map[divs[after]]
            parent.insert(list(parent).index(divs[after]) + 1, div)
        parent_map[div] = parent
        for c in div:
            parent_map[c] = div
