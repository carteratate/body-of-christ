"""Medieval theology ingestion (dual pipeline).

Reads vendored CCEL ThML from sources/medieval/ and builds one Document per
(author, work) via the shared ThML helper. Anselm's basic_works.xml is
multi-work / single-author (each div1 is a work).

Rule G runs here as in the Fathers (1.9): an `ingest.editorial.Editor` skips the
editors' divs (Boethius's note on the translation, editorial note and chronological
table, the Imitation's foreword) and edits each chapter.
"""
from __future__ import annotations

import json
import os
import re

import defusedxml.ElementTree as ET

from model import Document, Work
from normalize.caps import smart_title_case
from ingest.common import _block_text, _build_parent_map, _cf_skippable, iter_chapters
from ingest.editorial import ChapterEdit, Editor, Removed
from ingest.keys import THEOLOGIANS as COLLECTION
from ingest.thml_doc import ChapterPlan, distinct_titles, make_doc

_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "medieval")

# Anselm's three works are one source file with one manifest year (1099); each carries
# its own (the plan, 1.9). The Proslogium's year is a range, shown as `date_display`.
_WORK_YEARS = {"Monologium": 1076, "Proslogium": 1077, "Anselm's Cur Deus Homo": 1098}
_WORK_DATES = {"Proslogium": "1077 to 1078"}
# The Appendix of Anselm's file (div v), built as its own document (5.6b; Carter, 4 Nov
# 2026): Gaunilo's "In Behalf of the Fool" (v.i) and Anselm's reply, "Anselm's
# Apologetic" (v.ii), each a work (D6) under its author. Gaunilo replied to the
# Proslogium soon after it (1077 to 1078), and Anselm answered him (R1 addendum, 4 Dec
# 2026).
_GAUNILO_DIV = "v"
_GAUNILO_WORKS = (("v.i", "In Behalf of the Fool", "Gaunilo"),
                  ("v.ii", "Anselm's Apologetic", "Anselm"))
# Each work's printed title lines, by paragraph id: "IN BEHALF OF THE FOOL." over "AN
# ANSWER TO THE ARGUMENT OF ANSELM IN THE PROSLOGIUM." and "BY GAUNILON, A MONK OF
# MARMOUTIER."; "ANSELM'S APOLOGETIC." over "IN REPLY TO GAUNILON'S ANSWER …".
_GAUNILO_HEADS = {"v.i": ("v.i-p1", "v.i-p2", "v.i-p3"), "v.ii": ("v.ii-p1", "v.ii-p2")}
# The source's work titles that are not the work's title.
_WORK_TITLES = {"Anselm's Cur Deus Homo": "Cur Deus Homo"}

# The translations the source files leave unnamed or misname (1.9): Boethius's is
# Cooper's, not H. R. James's (the plan's correction note); On Loving God's is van
# Allen's (R5, Decision log "On Loving God translation").
_TRANSLATIONS = {
    "consolation-of-philosophy.xml": {
        "translator": "W. V. Cooper",
        "edition": "J. M. Dent and Company, London, 1902",
    },
    "on-loving-god.xml": {
        "translator": "William Harman van Allen",
        "edition": "Caldey Abbey, Tenby, 1909",
        "credit_line": "Translated by William Harman van Allen (1909). Sourced via CCEL.org",
    },
}

# Chapter titles the vendored file mistranscribes, by (file, div id): the 1909 printing
# of On Loving God reads "loves Self for Self's sake", capitals and all (R5).
_LABELS = {
    ("on-loving-god.xml", "x"):
        "Chapter VIII. Of the first degree of love: wherein man loves Self for Self's sake",
}


def _read_root(path: str):
    with open(path, encoding="utf-8", errors="replace") as f:
        xml = f.read()
    xml = re.sub(r"<!DOCTYPE[^>]*(?:>|\[.*?\]>)", "", xml, flags=re.DOTALL)
    return ET.fromstring(xml)


def _anselm_front_matter(title: str) -> bool:
    """Front matter inside Anselm's works: a work's "Preface" is Anselm's own and stays."""
    t = (title or "").strip().lower()
    return t != "preface" and _cf_skippable(t)


class _MedievalEditor(Editor):
    """Rule G for a medieval work. A preface of Anselm's opens with the editor's summary
    of the work ("In this brief work the author aims at…", class `SectionInfo`), which
    leaves the text; his chapters' `SectionInfo` lines are his own capitula and stay.
    A title line the Appendix's plan marks (`_GAUNILO_HEADS`) stays, though it repeats
    the label `Editor` would drop it for."""

    def chapter(self, elem, label: str) -> ChapterEdit:
        edit = super().chapter(elem, label)
        kept = {pid for heads in _GAUNILO_HEADS.values() for pid in heads}
        for block in elem:
            if block.get("id") in kept and edit.dropped.get(id(block)) == "heading":
                del edit.dropped[id(block)]
                edit.removed = [x for x in edit.removed
                                if x.block != edit.locators[id(block)]]
        if (elem.get("title") or "").strip().lower() == "preface":
            for block in elem:
                if block.tag == "p" and block.get("class") == "SectionInfo":
                    edit.dropped[id(block)] = "summary"
                    edit.removed.append(Removed(edit.locators[id(block)], "summary",
                                                _block_text(block)))
        return edit


def _plan(filename: str, elem, imitation: bool) -> ChapterPlan:
    label = _LABELS.get((filename, elem.get("id")))
    title = (elem.get("title") or "").strip()
    if label is None and imitation and title \
            and (elem.get("type") or "").strip().lower() == "chapter":
        # The Imitation's chapters are titled; a long short title would otherwise give
        # "Chapter 1" (Book I's first, "Imitating Christ and Despising All Vanities…").
        label = smart_title_case(title)
    return ChapterPlan(label=label)


def _chapters(filename: str, work, parent_map, editor: Editor, front_matter=_cf_skippable):
    imitation = filename == "imitation-of-christ.xml"
    return [(book, elem, _plan(filename, elem, imitation)) for book, elem in
            iter_chapters(work, parent_map, editor.skip, front_matter=front_matter)]


def build_documents() -> list[Document]:
    with open(os.path.join(_SRC, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    docs: list[Document] = []
    for entry in manifest:
        filename = entry["file"]
        path = os.path.join(_SRC, filename)
        root = _read_root(path)
        parent_map = _build_parent_map(root)
        author, year = entry["author"], entry["year"]
        extra = {"source_url": entry["url"], **_TRANSLATIONS.get(filename, {})}
        if entry.get("fix_author"):
            # Multi-work single-author file (Anselm): each work is a div1 marked
            # type="Book"; front-matter (Title Page, Introduction, Appendix,
            # Indexes) is unmarked and excluded. Fall back to the front-matter
            # filter if a file marks no works.
            works = [d for d in root.iter("div1")
                     if (d.get("type") or "").strip().lower() == "book"]
            if not works:
                works = [d for d in root.iter("div1")
                         if not _cf_skippable(d.get("title") or "")]
            for d1 in works:
                source_title = smart_title_case((d1.get("title") or "").strip())
                work = _WORK_TITLES.get(source_title, source_title) or entry["title"]
                source_key = f"medieval/{filename}#{d1.get('id')}"
                editor = _MedievalEditor(filename, source_key, parent_map)
                d = make_doc(collection=COLLECTION, filename=filename, author=author,
                             title=work,
                             chapters=_chapters(filename, d1, parent_map, editor,
                                                _anselm_front_matter),
                             source_key=source_key,
                             year=_WORK_YEARS.get(source_title, year), extra_meta=extra,
                             editor=editor)
                if d:
                    d.date_display = _WORK_DATES.get(source_title)
                    docs.append(d)
            d = _gaunilo(filename, root, parent_map, author, extra)
            if d:
                docs.append(d)
        else:
            source_key = f"medieval/{filename}"
            editor = _MedievalEditor(filename, source_key, parent_map)
            d = make_doc(collection=COLLECTION, filename=filename, author=author,
                         title=entry["title"],
                         chapters=_chapters(filename, root, parent_map, editor),
                         source_key=source_key, year=year, extra_meta=extra, editor=editor)
            if d:
                d.translation = _translation(filename)
                docs.append(d)
    return distinct_titles(docs)


def _gaunilo(filename: str, root, parent_map, author: str, extra: dict) -> Document | None:
    """The Appendix's two works as one document, "In Behalf of the Fool" by Gaunilo with
    Anselm's reply; None for a file with no such Appendix."""
    div = next((d for d in root.iter("div1") if d.get("id") == _GAUNILO_DIV
                and (d.get("title") or "").strip().lower() == "appendix"), None)
    if div is None:
        return None
    source_key = f"medieval/{filename}#{_GAUNILO_DIV}"
    editor = _MedievalEditor(filename, source_key, parent_map)

    def work_of(elem) -> str:
        key = elem.get("id")
        return next(w for w, _, _ in _GAUNILO_WORKS if key == w or key.startswith(w + "."))

    titles = {w: title for w, title, _ in _GAUNILO_WORKS}
    chapters = []
    for _, elem, plan in _chapters(filename, div, parent_map, editor, _anselm_front_matter):
        key = work_of(elem)
        if elem.get("id") == key:
            # The work's own opening: its printed title lines, marked (the title level 1,
            # the lines under it level 2), labelled by the work's title.
            heads = _GAUNILO_HEADS[key]
            chapters.append((None, elem, ChapterPlan(
                label=titles[key], work_key=key,
                headings=tuple((pid, 1 if k == 0 else 2, k == 0)
                               for k, pid in enumerate(heads)))))
        else:
            # A chapter of the reply, under its "CHAPTER I." line, marked.
            head = next(" ".join(_block_text(h).split()) for h in elem
                        if h.tag in ("h2", "h3", "h4"))
            chapters.append((titles[key], elem, ChapterPlan(
                work_key=key, lead=((head, 1, True),))))
    works = [Work(work_key=w, ordinal=n, title=title, author=who)
             for n, (w, title, who) in enumerate(_GAUNILO_WORKS, 1)]
    return make_doc(collection=COLLECTION, filename=filename, author="Gaunilo",
                    title="In Behalf of the Fool", chapters=chapters,
                    source_key=source_key, year=1078, extra_meta=extra, editor=editor,
                    works=works)


def _translation(filename: str) -> str:
    t = _TRANSLATIONS.get(filename)
    return f"{t['translator']} ({t['edition']})" if t else ""
