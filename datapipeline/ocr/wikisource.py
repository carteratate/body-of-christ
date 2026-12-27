"""Wikisource's typed text of a printed book, one wikitext file per chapter (5.6a, the
*Fifty Spiritual Homilies* of S. Macarius the Egyptian: A. J. Mason's translation, S.P.C.K.,
1921; en.wikisource.org/wiki/Fifty_spiritual_homilies_of_St._Macarius_the_Egyptian).

The pages carry no page markers, no notes and no calls of notes; a paragraph's printed
pages are found by aligning its words with the scan's OCR (`ocr.lectionary.assign_pages`).
A file is the site's `{{header ...}}`, then the homily's title and the summary printed under
it, in a centring template or bare ("{{c|{{larger|HOMILY V}}", "''A great difference...''}}"),
then its paragraphs, a blank line between them. The square brackets in the text are the
book's own (words Mason adds: "[ask him]") and stay.
"""
from __future__ import annotations

import re
from pathlib import Path

_HEADER = re.compile(r"\A\{\{header\n.*?\n\}\}\n", re.S)
_TITLE = re.compile(r"^HOMILY [IVXL]+\.?$")
# The first section's "1." is typed "I." in some files.
_FIRST = re.compile(r"^I\. (?=[A-Z])")


def _italics(text: str) -> tuple[str, list[tuple[int, int]]]:
    """The text without its '' marks, and the runs they set in italics."""
    parts = text.split("''")
    if len(parts) % 2 == 0:
        raise ValueError(f"an unpaired '' in {text[:80]!r}")
    out, runs = "", []
    for k, part in enumerate(parts):
        if k % 2 and part:
            runs.append((len(out), len(out) + len(part)))
        out += part
    return out, runs


def read_wikisource(path: Path) -> list[tuple[str, list[tuple[int, int]]]]:
    """One of the site's files as paragraphs: (text, its runs in italics). The first is
    the title, the second the summary."""
    raw = path.read_text(encoding="utf-8")
    body, n = _HEADER.subn("", raw)
    if n != 1:
        raise ValueError(f"{path.name}: no header template")
    body = body.replace("{{c|", "").replace("{{larger|", "").replace("}}", "")
    if re.search(r"[{}<>|]|\[\[|\]\]", body):
        raise ValueError(f"{path.name}: markup this reader does not know")
    out = []
    for block in re.split(r"\n\s*\n", body):
        text = " ".join(block.split())
        if text:
            out.append(_italics(text))
    if len(out) < 3 or not _TITLE.match(out[0][0]):
        raise ValueError(f"{path.name}: does not open with a homily's title and summary")
    text, runs = out[2]
    if _FIRST.match(text):       # "I." and "1." are as long, so the runs hold
        out[2] = ("1" + text[1:], runs)
    return out
