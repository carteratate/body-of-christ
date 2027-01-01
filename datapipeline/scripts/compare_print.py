"""Compare a text copied from a website with scans of the printed edition, word by word.

    python scripts/compare_print.py SOURCE SCAN_djvu.txt [SCAN_djvu.txt ...] --out places.json

A website's copy has words mistyped, lines skipped and lines copied twice, and most such
slips pass a spell check ("shall god into life everlasting", "To commit sin is lawful").
Only the printed book shows them. SOURCE is the vendored ThML, HTML or text file; each
SCAN is the OCR text of a printing of the same translation (archive.org's `_djvu.txt`).
Two scans or more are best: one scan's misreadings are then outvoted by the others.

Each paragraph of the source is found in each scan by the runs of four words they share, and
aligned there. A place is reported where no scan that covers it has our words. Citations,
editors' bracketed notes, page heads and spelling (honour, honor) are left out of the
comparison. `votes` counts the scans that agree on the reading given; `scans` those that
cover the place. The list still holds OCR noise and wording the publisher revised: each
place is judged by reading it, and settled from the page image before a text is changed.
Small words count: a lost "to" or "is" is as much a slip as a lost line.

What it cannot see: a changed word at the very start or end of a paragraph (a scan's own page
matter stands there), and paragraphs under eight words or found in no scan, which it counts.

Record the result in `checks/print_comparison.json`, which `tests/test_print_comparison.py`
requires for every source of this kind. Reads files only.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

_NOTE = re.compile(r"\[\*[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\]")
_PARENTHESIS = re.compile(r"\([^()]{1,90}\)")
_ROMAN = re.compile(r"[ivxlc]{2,}|[ivxlc]", re.IGNORECASE)
_PAGE_HEAD = re.compile(r"^\s*\d+\s*$|^\W*[A-Z ,’'.:\-]{12,}\W*$")
_WORD = re.compile(r"[^\s—\-]+(?:-[^\s—\-]+)*")
# Spellings that differ between printings, folded to one form before two readings are held
# to differ: "honour", "honor"; "baptise", "baptize"; "centre", "center"; "fulness". Never so
# widely that two real words meet ("four" and "for", "good" and "God", "holly" and "holy").
_SPELLING = tuple((re.compile(old), new) for old, new in (
    (r"ae|oe(?!s?$)", "e"), (r"(?<=[a-z]{2})our(?!s?$)|(?<=[a-z]{3})our(?=s?$)", "or"),
    (r"dgement", "dgment"), (r"ence(?=s?$)", "ense"), (r"^shew", "show"), (r"behove", "behoove"),
    (r"burthen", "burden"), (r"xion(?=s?$)", "ction"), (r"(?<=[iy])z(?=e|i|a)", "s"),
    (r"(?<=[^aeiou])re$", "er"), (r"full(?=ness)", "ful"), (r"(ski|wi)ll(?=ful)", r"\1l"),
    (r"(trave|counse|enro|marve|quarre)ll", r"\1l")))
_LEAD = 60          # words of the scan read before and after the place a paragraph is found
_LONGEST = 60       # words a scan may have more than ours before the place is marked `long`
_COMMON = 12        # a run of four words found more often than this places nothing


def _norm(word: str) -> str:
    word = word.lower().replace("æ", "ae").replace("œ", "oe").replace("é", "e").replace("ë", "e")
    return re.sub(r"[^a-z]", "", word)


def _is_citation(match: re.Match) -> bool:
    inner = match[0][1:-1]
    words = re.findall(r"[A-Za-z]+", inner)
    return (bool(re.search(r"\d", inner)) or any(_ROMAN.fullmatch(w) for w in words)
            or (len(words) < 5 and "." in inner))


def words_of(text: str) -> list[str]:
    """The words of a text, without citations or editors' notes."""
    text = _PARENTHESIS.sub(lambda m: " " if _is_citation(m) else m[0], _NOTE.sub(" ", text))
    return [w for w in (_norm(m[0]) for m in _WORD.finditer(text)) if w]


def scan_words(text: str) -> list[str]:
    lines = [line for line in text.split("\n") if not _PAGE_HEAD.search(line)]
    joined = re.sub(r"[-¬]\s*\n\s*", "", "\n".join(lines))
    return words_of(" ".join(joined.split()))


def source_paragraphs(path: Path) -> list[tuple[str, str]]:
    """(id, text) of each paragraph: a ThML or HTML file's <p>, a text file's blocks."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".txt":
        blocks = [(str(n), b) for n, b in enumerate(re.split(r"\n\s*\n", raw), 1)]
    else:
        raw = re.sub(r"<note\b[^>]*?(?<!/)>.*?</note>", " ", raw, flags=re.DOTALL)
        found = re.finditer(r"<p\b((?:[^>]*[^/>])?)>(.*?)(?=</p>|<p\b)", raw, re.DOTALL | re.IGNORECASE)
        blocks = []
        for n, m in enumerate(found, 1):
            name = re.search(r'\bid="([^"]+)"', m[1])
            blocks.append((name[1] if name else str(n),
                           html.unescape(re.sub(r"<[^>]+>", "", m[2]))))
    return [(name, " ".join(text.split())) for name, text in blocks if text.strip()]


def same_reading(a: str, b: str) -> bool:
    return _fold(a) == _fold(b)


def _fold(reading: str) -> str:
    for old, new in _SPELLING:
        reading = " ".join(old.sub(new, word) for word in reading.split())
    return reading.replace(" ", "")


@dataclass
class Scan:
    words: list[str]

    def __post_init__(self) -> None:
        self.runs: dict[tuple[str, ...], list[int]] = defaultdict(list)
        for i in range(len(self.words) - 3):
            self.runs[tuple(self.words[i:i + 4])].append(i)

    def align(self, ours: list[str]) -> tuple[list[tuple[int, int, str]], int, int] | None:
        """Where this scan differs from `ours` [(from, to, its words)], and the part of
        `ours` it covers; None when the paragraph is not found in it."""
        at: Counter[int] = Counter()
        for i in range(len(ours) - 3):
            hits = self.runs.get(tuple(ours[i:i + 4]), ())
            if len(hits) <= _COMMON:
                at.update((j - i) // 40 for j in hits)
        if not at:
            return None
        k = max(at, key=lambda b: at[b] + at.get(b + 1, 0))
        if at[k] + at.get(k + 1, 0) + at.get(k - 1, 0) < max(3, len(ours) * .3):
            return None
        start = max(0, k * 40 - _LEAD)
        here = self.words[start:k * 40 + len(ours) + len(ours) // 4 + 160]
        ops = SequenceMatcher(None, ours, here, autojunk=False).get_opcodes()
        matched = [op for op in ops if op[0] == "equal" and op[2] - op[1] > 1]
        if not matched:
            return None
        low, high = matched[0][1], matched[-1][2]
        # What a scan has before our first matched word or after the last is its own page.
        return ([(i1, i2, " ".join(here[j1:j2])) for tag, i1, i2, j1, j2 in ops
                 if tag != "equal" and low <= i1 < high and low < i2 <= high], low, high)


def places(paragraphs: list[tuple[str, str]], scans: dict[str, Scan]) -> tuple[list[dict], int, int]:
    """Every place where no scan has our words, how many paragraphs no scan holds, and how
    many are too short to place. Where the scans have a long run more than ours, lost text or
    a page's other matter, the place is marked `long`."""
    out: list[dict] = []
    unplaced = short = 0
    for name, text in paragraphs:
        ours = words_of(text)
        if len(ours) < 8:
            short += 1
            continue
        found = {k: a for k, s in scans.items() if (a := s.align(ours)) is not None}
        if not found:
            unplaced += 1
            continue
        spans: list[list[int]] = []
        for i1, i2 in sorted((o[0], o[1]) for ops, _, _ in found.values() for o in ops):
            if spans and i1 <= spans[-1][1]:
                spans[-1][1] = max(i2, spans[-1][1])
            else:
                spans.append([i1, i2])
        for low, high in spans:
            left, right = max(0, low - 1), min(len(ours), high + 1)
            readings = []
            for ops, first, last in found.values():
                if low < first or high > last:
                    continue
                words, i = [], left
                for i1, i2, theirs in ops:
                    if i1 >= left and i2 <= right:
                        words += ours[i:i1] + theirs.split()
                        i = i2
                words += ours[i:right]
                readings.append(" ".join(words))
            mine = " ".join(ours[left:right])
            near = [r for r in readings if len(r.split()) <= right - left + _LONGEST]
            far = not near
            readings = near or readings
            if not readings or any(same_reading(mine, r) for r in readings):
                continue
            best, votes = Counter(_fold(r) for r in readings).most_common(1)[0]
            out.append({
                "paragraph": name, "votes": votes, "scans": len(readings),
                "ours": f"{' '.join(ours[max(0, low - 8):low])} [{' '.join(ours[low:high])}] "
                        f"{' '.join(ours[high:high + 8])}",
                "print": next(r for r in readings if _fold(r) == best)} | ({"long": True} if far else {}))
    return out, unplaced, short


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("scans", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    paragraphs = source_paragraphs(args.source)
    scans = {str(p): Scan(scan_words(p.read_text(encoding="utf-8", errors="replace")))
             for p in args.scans}
    found, unplaced, short = places(paragraphs, scans)
    args.out.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    agreed = sum(p["votes"] > 1 for p in found)
    print(f"{len(paragraphs)} paragraphs, {unplaced} found in no scan, {short} too short "
          f"to place; {len(found)} places where "
          f"no scan has our words, {agreed} of them read alike in two scans or more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
