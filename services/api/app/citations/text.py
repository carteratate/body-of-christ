"""Small, deterministic text helpers: titles to keys, Roman numerals, number tokens."""
from __future__ import annotations

import re
import unicodedata

_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
_ROMAN_RE = re.compile(r"^(?=[mdclxvi]+$)m{0,4}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")
_STOP = {"the", "of", "st", "saint", "s", "a", "an", "and", "on", "to", "in", "de", "in"}


def fold(s: str) -> str:
    """Lowercase, accents removed, curly quotes and dashes made plain."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return (s.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
            .replace("“", '"').replace("”", '"').lower())


def title_key(s: str) -> str:
    """A title as words without punctuation or filler: "The Confessions of Saint
    Augustine" and "Confessions of St. Augustine" give the same key."""
    words = re.findall(r"[a-z0-9]+", fold(s).replace("'", ""))
    return " ".join(w for w in words if w not in _STOP)


def slug(s: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", fold(s).replace("'", "")))


def roman(s: str) -> int | None:
    """The value of a Roman numeral (any case), or None when ``s`` is not one."""
    t = s.lower().strip(".")
    if not t or not _ROMAN_RE.match(t):
        return None
    total, prev = 0, 0
    for ch in reversed(t):
        v = _ROMAN[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def number(s: str, *, allow_lower_roman: bool = True) -> int | None:
    """An Arabic or Roman number. A lowercase Roman numeral counts only when allowed (after
    a word like "book", never standing alone, where "i" or "mix" may be a word)."""
    t = s.strip().strip(".")
    if t.isdigit():
        return int(t)
    if not allow_lower_roman and t != t.upper():
        return None
    return roman(t)
