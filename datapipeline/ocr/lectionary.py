"""Lectionary Central's typed Moralia (5.6a, Gregory the Great's *Morals on the Book of
Job*): the Library of the Fathers' translation (Oxford: Parker, 1844–1850), typed by the
site from the printed volumes, one page per book (lectionarycentral.com/GregoryMoralia/).

The pages carry no page markers, so a paragraph's printed pages are found by aligning its
words with the scan's OCR (`assign_pages`): the transcription follows the print word for
word (97.6% of Book I's words match the OCR in order), so a word takes the page of the
OCR word it matches, and an unmatched word the page of the last match before it.

The pages are a Word export: a `<p>` per run of lines and a blank `<p>` between
paragraphs. What the print sets in its outer margin the site sets inline in square
brackets: the scripture references ("[Job 1, 1]"), the chapter numerals ("[ii]", mostly on a
line of their own), the Vulgate cues ("[so Vulg.]"), the translator's Latin ("[ verbum ]")
and the calls of the Epistle's notes ("[a]"); every bracket goes. A numeral on its own line
cuts the paragraph it stands beside, where the print runs on ("...to drink with them.
Greater wealth usually becomes..."), so the two halves are joined again unless the second
opens a numbered section. The headings of the senses ("HISTORICAL INTERPRETATION.",
"[MORAL INTERPRETATION]") are the site's own, which the print does not have, and go.

Each page's text runs from its title line ("THE EPISTLE, Wherein he explains...", "BOOK
I.") to the link to the next page ("BOOK II"; after the last book, "Moralia Index") or the
translator's notes ("[a] Leander, who is honoured..."; "____ Note from §. 74 above:"),
whichever comes first.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path

_TITLE = re.compile(r"^(BOOK [IVXL]+\.|THE (EPISTLE|PREFACE),)")
_NEXT = re.compile(r"^(BOOK [IVXL ]+|Moralia Index)$")
_NOTE = re.compile(r"^\[[a-z]\] (?!\[)|^_+ Note from ")
_NUMERAL = re.compile(r"^\[[ivxlc]+\]$")
_LEADING_NUMERAL = re.compile(r"^\[[ivxlc]+\]\s+(?=\[)")
# The site's spellings vary ("INTEPRETATION", "INTERPRETATON").
_HEADING = re.compile(r"^\[?[A-Z ]+ INTE[A-Z]*ON\.?\]?$")
_SECTION = re.compile(r"^\d+\s?\.")


def _groups(html: bytes) -> list[list[tuple[str, bool]]]:
    """The page's blank-separated runs of text, each as its (text, in italics) parts."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    groups: list[list[tuple[str, bool]]] = [[]]
    for p in soup.find_all("p"):
        parts = [(str(s), s.find_parent(["i", "em"]) is not None)
                 for s in p.find_all(string=True)]
        if not "".join(t for t, _ in parts).replace("\xa0", " ").strip():
            if groups[-1]:
                groups.append([])
            continue
        if groups[-1]:
            groups[-1].append((" ", False))
        groups[-1] += parts
    return [g for g in groups if g]


def _plain(group: list[tuple[str, bool]]) -> str:
    return " ".join("".join(t for t, _ in group).replace("\xa0", " ").split())


def _cleaned(group: list[tuple[str, bool]]) -> tuple[str, list[tuple[int, int]]]:
    """The group's text without its brackets, spaces closed up, and its runs in italics."""
    chars: list[tuple[str, bool]] = []
    depth = 0
    for text, italic in group:
        for ch in text.replace("\xa0", " "):
            if ch == "[":
                depth += 1
            elif ch == "]" and depth:
                depth -= 1
            elif not depth:
                chars.append((" " if ch.isspace() else ch, italic))
    if depth:
        # An unclosed bracket would swallow the rest of the paragraph silently.
        raise ValueError(f"an unclosed '[' in {_plain(group)[:80]!r}")
    out: list[tuple[str, bool]] = []
    for ch, italic in chars:
        if ch == " " and (not out or out[-1][0] == " "):
            continue
        # No space before a mark the bracket stood in front of ("Job [Job 1, 1] ." -> "Job.").
        if ch in ",.;:?!" and out and out[-1][0] == " ":
            out.pop()
        out.append((ch, italic))
    while out and out[-1][0] == " ":
        out.pop()
    text = "".join(c for c, _ in out)
    runs: list[tuple[int, int]] = []
    k = 0
    while k < len(out):
        if out[k][1] and out[k][0] != " ":
            start = end = k
            while k < len(out) and (out[k][1] or out[k][0] == " "):
                if out[k][0] != " ":
                    end = k
                k += 1
            runs.append((start, end + 1))
        else:
            k += 1
    return text, runs


def read_lectionary(path: Path) -> list[tuple[str, list[tuple[int, int]]]]:
    """One of the site's pages as paragraphs: (text, its runs in italics)."""
    groups = _groups(path.read_bytes())
    plain = [_plain(g) for g in groups]
    start = next(i for i, t in enumerate(plain) if _TITLE.match(t))
    end = next((i for i in range(start + 1, len(plain))
                if _NEXT.match(plain[i]) or _NOTE.match(plain[i])), len(plain))
    out: list[tuple[str, list[tuple[int, int]]]] = []
    joined = False
    for group, text in zip(groups[start:end], plain[start:end]):
        if _NUMERAL.match(text):
            joined = True
            continue
        if _HEADING.match(_LEADING_NUMERAL.sub("", text)):
            continue
        cleaned, italics = _cleaned(group)
        if not cleaned:
            continue
        if joined and out and not _SECTION.match(cleaned):
            prev, prev_italics = out[-1]
            at = len(prev) + 1
            out[-1] = (prev + " " + cleaned, prev_italics + [(s + at, e + at) for s, e in italics])
        else:
            out.append((cleaned, italics))
        joined = False
    return out


def _norm(word: str) -> str:
    return re.sub(r"[^a-z]", "", word.lower())


def ocr_words(pages: list, page_of_leaf: dict[int, str]) -> list[tuple[str, str]]:
    """The scan's words in reading order, each with its printed page, letters only and in
    lower case; words with no letters are left out."""
    out = []
    for page in pages:
        for line in page.lines:
            for word in line.text.split():
                if _norm(word):
                    out.append((_norm(word), page_of_leaf[page.leaf]))
    return out


def assign_pages(paragraphs: list[str], ocr: list[tuple[str, str]], start: int = 0
                 ) -> tuple[list[list[str]], int]:
    """The printed pages each paragraph runs over, by aligning its words with the OCR's
    from `start` on (a window twice their length, and the margins' words besides), and
    where in the OCR the alignment stopped, for the next page of the site. A word that
    matches nothing (or only by itself) takes the page of the last word that did."""
    words = [(i, _norm(w)) for i, p in enumerate(paragraphs) for w in p.split()]
    words = [(i, w) for i, w in words if w]
    window = ocr[start:start + 2 * len(words) + 2000]
    matcher = SequenceMatcher(None, [w for _, w in words], [w for w, _ in window],
                              autojunk=False)
    page_of: list[str | None] = [None] * len(words)
    end = start
    # Runs of three words or more only: a lone "the" can match anywhere in the window.
    for a, b, size in matcher.get_matching_blocks():
        if size >= 3:
            for k in range(size):
                page_of[a + k] = window[b + k][1]
            end = start + b + size
    out: list[list[str]] = [[] for _ in paragraphs]
    last = window[0][1] if window else None
    for (i, _), page in zip(words, page_of):
        last = page or last
        if last is not None and (not out[i] or out[i][-1] != last):
            out[i].append(last)
    for i, pages in enumerate(out):
        if not pages:        # a paragraph with no letters: the page of the one before
            out[i] = [out[i - 1][-1]] if i and out[i - 1] else ([last] if last else [])
    return out, end
