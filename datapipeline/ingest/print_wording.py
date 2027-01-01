"""Slips in a website's copy of a book, put right from the printed edition.

CCEL's files were typed or read by machine from printed books, and carry slips that pass a
spell check: a word mistyped into another real word, a line skipped or copied twice
(docs/research/R11-ccel-wording.md). `print_wording/<folder>/<file>.json` holds the
corrections of one source file, each with the printed volume (archive.org's item) and page
image it rests on. They are made as the file is read (`ingest.common.read_thml`), so that
every adapter and every check sees the same words, and the vendored file stays as it came.

A fix's `find` stands exactly once in the paragraph's XML, its footnotes left out, and no fix
touches an id: every passage keeps its anchor. A source that changed under a fix
stops the build.

Text the copy lost may run over the print's paragraphs: each `¶` in a `replace` ends our
paragraph and begins another, `<id>-s1`, `<id>-s2`, ... (`-s` for the scan it was read
from, as `npnf110` names them); what was left of ours ends the last of them.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "print_wording")
_PARAGRAPH = re.compile(r'<p\b[^>]*?\bid="([^"]+)"[^>]*?(?<!/)>(.*?)</p>', re.DOTALL)
_BREAK = re.compile(r"\s*¶\s*")
_NOTE = re.compile(r"<note\b[^>]*?(?<!/)>.*?</note>", re.DOTALL)


@lru_cache(maxsize=None)
def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fixes_for(source_path: str) -> list[dict]:
    """The corrections of a source file, by its folder and name under `sources/`."""
    folder, name = os.path.split(os.path.abspath(source_path))
    path = os.path.join(FOLDER, os.path.basename(folder), os.path.splitext(name)[0] + ".json")
    return _load(path)["fixes"] if os.path.exists(path) else []


def correct(xml: str, fixes: list[dict], name: str = "") -> str:
    """The file's text with every fix made."""
    if not fixes:
        return xml
    wanted: dict[str, list[dict]] = {}
    for fix in fixes:
        wanted.setdefault(fix["paragraph"], []).append(fix)
    edits: list[tuple[int, int, str]] = []
    for m in _paragraphs(xml):
        for fix in wanted.pop(m[1], ()):
            edits.append(_edit(m, fix, name))
    if wanted:
        raise ValueError(f"{name}: print wording for paragraphs the source lacks: {sorted(wanted)}")
    edits.sort()
    for (_, end, _), (start, _, what) in zip(edits, edits[1:]):
        if start < end:
            raise ValueError(f"{name}: two print-wording fixes overlap at {what!r}")
    out, at = [], 0
    for start, end, replace in edits:
        out += [xml[at:start], replace]
        at = end
    return "".join(out) + xml[at:]


def _paragraphs(xml: str):
    """Each `<p>` with an id and its text. Notes hold paragraphs of their own, so they are
    blanked (to the same length) while the paragraphs are found."""
    return _PARAGRAPH.finditer(_NOTE.sub(lambda n: "\0" * len(n[0]), xml))


def _edit(m: re.Match, fix: dict, name: str) -> tuple[int, int, str]:
    if m[2].count(fix["find"]) != 1:
        raise ValueError(f"{name}: {m[1]}: {fix['find']!r} not found exactly once")
    start = m.start(2) + m[2].index(fix["find"])
    return start, start + len(fix["find"]), _paragraphs_in(m, fix["replace"])


def _paragraphs_in(m: re.Match, text: str) -> str:
    first, *rest = _BREAK.split(text)
    opening = m[0][:m.start(2) - m.start()]
    return first + "".join(
        "</p>\n" + opening.replace(f'id="{m[1]}"', f'id="{m[1]}-s{n}"') + part
        for n, part in enumerate(rest, 1))
