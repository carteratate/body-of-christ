"""Early Christian Writings' typed text of Connolly's Didascalia Apostolorum (5.6a), a reader
for `ocr/typed.py`.

The page gives Connolly's English whole, with his page numbers in double brackets ("[[14]]").
Taken out: those, the pages of Lagarde's Syriac ("(p. 7)", which Connolly prints in the line),
and the Scripture references the typist set in brackets, which the print has at the foot of the
page. Funk's section numbers ("[ii. 57]") are the print's and stay, set one way.

The typed page also holds stray question marks, where a space or one of Connolly's daggers
(round words he thinks the Syriac mistook) was lost: after a stop, before a small letter, or
closing a pair that opens on a word. They go; a question keeps its own, and the comparison with
the scan settles any left in doubt.
"""
from __future__ import annotations

import re
from pathlib import Path

_START = "THE CATHOLIC DIDASCALIA"
_PAGE = re.compile(r"\[\[(\d+)\]\]")
_LAGARDE = re.compile(r"\(p[.,;]*\s*;?\s*\d+\??\)")
_FUNK = re.compile(r"\[\s*([ivx]+)\.?\s*(\d+|I)\.?\s*\]")
_BRACKET = re.compile(r"\[([^\[\]]*)\]")
_REFERENCE = re.compile(r"\d|^ref\. ?\?$|^Agraphon$")


def _drops(text: str) -> list[tuple[int, int]]:
    """What the print's text does not have, as (start, end) in `text`."""
    out = [m.span() for p in (_PAGE, _LAGARDE) for m in p.finditer(text)]
    out += [(m.end() - 2, m.end() - 1) for m in _FUNK.finditer(text) if m[0][-2] == "."]
    blank = _PAGE.sub(lambda m: " " * len(m[0]), text)
    out += [m.span() for m in _BRACKET.finditer(blank)
            if _REFERENCE.search(m[1]) and not _FUNK.fullmatch(m[0])]
    out += [m.span() for m in re.finditer(
        r"(?<=[:;.,\]])\s*\?+|(?<=[.,]')\s*\?+|\?+(?=\s?[a-z])|(?<=\?)\s?\?+|(?<=\?')\s?\?+"
        r"|^\s*\?+|(?<=\bthe )\?(?= )", blank)]
    # The Septuagint's verse numbers, set small in the print: "4And say", " 18 Come".
    out += [m.span() for m in re.finditer(r"(?<![\d(\[.])(?<!p\. )\b\d{1,2}\s?(?=[A-Za-z]{1,})", blank)]
    # A pair of daggers: the closing mark, where the opening one stood on a word.
    for m in re.finditer(r"(?:^|(?<=[\s(]))\?(?=\w)([^?]{1,160}?)(\?)", blank):
        out.append(m.span(2))
    return out


def read_ecw(path: Path, first_page: int, unmarked: dict[str, str] | None = None,
             ) -> list[tuple[str, list[str], list[tuple[int, int]]]]:
    """Each paragraph's text, the printed pages it runs over, and its runs in italics.

    `unmarked` gives the pages the typed page has no number for, or a wrong one, by the words
    they open with; each must be found once."""
    from bs4 import BeautifulSoup

    from ocr.typed import _in_italics, _normalized

    soup = BeautifulSoup(path.read_bytes().decode("utf-8"), "lxml")
    blocks = [p for p in soup.find_all("p") if "MsoNormal" in " ".join(p.get("class") or [])]
    opens = {re.compile(r"\s+".join(map(re.escape, words.split())) + r"(?!\w)"): int(n)
             for words, n in (unmarked or {}).items()}
    found = dict.fromkeys(opens, 0)
    page, out, started = first_page, [], False
    for el in blocks:
        chars, flags = "", []
        for node in el.descendants:
            if isinstance(node, str):
                chars += str(node)
                flags += [_in_italics(node, el)] * len(node)
        flat = re.sub(r"\s", " ", chars)
        started = started or _START in flat
        if not started:
            continue
        gone = [False] * len(flat)
        for start, end in _drops(flat):
            gone[start:end] = [True] * (end - start)
        turns = {m.end(): int(m[1]) for m in _PAGE.finditer(flat)}
        for words, number in opens.items():
            at = [m.start() for m in words.finditer(flat)]
            found[words] += len(at)
            # Its own number, where it gives a wrong one just before them, goes.
            turns = {i: n for i, n in turns.items() if not any(0 <= a - i <= 1 for a in at)}
            turns.update(dict.fromkeys(at, number))
        pages: list[str] = []
        for i, ch in enumerate(flat):
            page = turns.get(i, page)
            if not gone[i] and not ch.isspace() and (not pages or pages[-1] != str(page)):
                pages.append(str(page))
        # A dropped mark leaves a space, which `_normalized` closes up.
        text, italics = _normalized([" " if g else c for c, g in zip(flat, gone)], flags)
        text = re.sub(r"(?<=\[iii\. )I(?=\])", "1", text)
        if text:
            out.append((text, pages, italics))
        page = max([page, *turns.values()])
    if lost := [words.pattern for words, times in found.items() if times != 1]:
        raise ValueError(f"{path}: a page's opening words not found once: {lost}")
    return out


__all__ = ["read_ecw"]
