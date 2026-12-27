"""Bible book names and the numbering schemes a citation may use.

The corpus's Bible (WEB-C) numbers the Psalms as the Hebrew text does and follows the Nova
Vulgata for a few books (``VERSIFICATION``). A citation in another numbering resolves to
the corpus's place as an ``edition_mismatch``.
"""
from __future__ import annotations

import re

from app.citations.text import title_key

# Book title in the corpus -> the other names and abbreviations a citation may use.
BOOKS: dict[str, tuple[str, ...]] = {
    "Genesis": ("gen", "gn", "ge"), "Exodus": ("exod", "ex", "exo"), "Leviticus": ("lev", "lv"),
    "Numbers": ("num", "nm", "nb"), "Deuteronomy": ("deut", "dt", "deu"), "Joshua": ("josh", "jos"),  # never "jo": that is John
    "Judges": ("judg", "jdg", "jgs", "jg"), "Ruth": ("ru", "rth"), "1 Samuel": ("1 sam", "1 sm", "1 kingdoms"),
    "2 Samuel": ("2 sam", "2 sm", "2 kingdoms"), "1 Kings": ("1 kgs", "1 ki", "3 kingdoms"),
    "2 Kings": ("2 kgs", "2 ki", "4 kingdoms"), "1 Chronicles": ("1 chr", "1 chron", "1 paralipomenon"),
    "2 Chronicles": ("2 chr", "2 chron", "2 paralipomenon"), "Ezra": ("ezr", "1 esdras"),
    "Nehemiah": ("neh", "2 esdras"), "Tobit": ("tob", "tb", "tobias"), "Judith": ("jdt", "jth"),
    "Esther": ("esth", "est"), "1 Maccabees": ("1 macc", "1 mc", "1 mac"), "2 Maccabees": ("2 macc", "2 mc", "2 mac"),
    "Job": ("jb",), "Psalms": ("ps", "pss", "psalm", "psa", "psalter"), "Proverbs": ("prov", "prv", "pr"),
    "Ecclesiastes": ("eccl", "eccles", "ecc", "qoheleth", "qoh"),
    "Song of Solomon": ("song", "sg", "song of songs", "canticle of canticles", "cant", "canticles"),
    "Wisdom": ("wis", "ws", "wisdom of solomon"), "Sirach": ("sir", "ecclesiasticus", "ecclus"),
    "Isaiah": ("isa", "is"), "Jeremiah": ("jer",), "Lamentations": ("lam",), "Baruch": ("bar",),
    "Ezekiel": ("ezek", "ez", "eze"), "Daniel": ("dan", "dn"), "Hosea": ("hos", "osee"), "Joel": ("jl",),
    "Amos": ("am",), "Obadiah": ("obad", "ob", "abdias"), "Jonah": ("jon", "jonas"), "Micah": ("mic", "mi"),
    "Nahum": ("nah", "na"), "Habakkuk": ("hab", "hb"), "Zephaniah": ("zeph", "zep", "sophonias"),
    "Haggai": ("hag", "hg", "aggeus"), "Zechariah": ("zech", "zec", "zach", "zacharias"),
    "Malachi": ("mal", "malachias"), "Matthew": ("matt", "mt"), "Mark": ("mk", "mar", "mrk"),
    "Luke": ("lk", "luk"), "John": ("jn", "joh", "jhn"), "Acts": ("acts of the apostles", "ac"),
    "Romans": ("rom", "rm"), "1 Corinthians": ("1 cor", "1 co"), "2 Corinthians": ("2 cor", "2 co"),
    "Galatians": ("gal",), "Ephesians": ("eph",), "Philippians": ("phil", "php", "phlp"),
    "Colossians": ("col",), "1 Thessalonians": ("1 thess", "1 thes", "1 th"),
    "2 Thessalonians": ("2 thess", "2 thes", "2 th"), "1 Timothy": ("1 tim", "1 tm"),
    "2 Timothy": ("2 tim", "2 tm"), "Titus": ("tit", "ti"), "Philemon": ("phlm", "philem", "phm"),
    "Hebrews": ("heb",), "James": ("jas", "jm"), "1 Peter": ("1 pet", "1 pt"), "2 Peter": ("2 pet", "2 pt"),
    "1 John": ("1 jn", "1 jo", "1 joh"), "2 John": ("2 jn", "2 jo"), "3 John": ("3 jn", "3 jo"),
    "Jude": ("jud",), "Revelation": ("rev", "rv", "apocalypse", "apoc", "revelations"),
}


def _variants(name: str) -> set[str]:
    k = title_key(name)
    out = {k}
    for roman_n, n in (("i ", "1 "), ("ii ", "2 "), ("iii ", "3 "), ("iv ", "4 ")):
        if k.startswith(n):
            out.add(roman_n + k[len(n):])                      # "i cor"
            out.add(n.strip() + k[len(n):].replace(" ", ""))   # "1cor"
    return out


ALIASES: dict[str, str] = {}
for _book, _names in BOOKS.items():
    for _n in (_book, *_names):
        for _v in _variants(_n):
            ALIASES.setdefault(_v, _book)


# Long forms of a book's name: "The First Letter of Saint Paul to the Corinthians",
# "Epistle of James", "Gospel according to Saint John", "Book of Genesis".
_ORDINAL = {"first": "1", "second": "2", "third": "3", "i": "1", "ii": "2", "iii": "3", "1": "1", "2": "2", "3": "3"}
_LONG = (  # on title keys, where "the", "of", "to" and "saint" are already gone
    re.compile(r"^(?:(first|second|third|i{1,3}|[123]) )?(?:epistle|letter)s?(?: paul(?: apostle)?)? (.+)$"),
    re.compile(r"^(?:holy )?gospel (?:according )?(.+)$"),
    re.compile(r"^(?:book|prophecy|prophet) (.+)$"),
    re.compile(r"^(first|second|third) (.+)$"),  # "First Corinthians"
)


def book(name: str) -> str | None:
    """The corpus title of the book a citation names, or None."""
    k = title_key(name.rstrip("."))
    found = ALIASES.get(k) or ALIASES.get(k.replace(" ", ""))
    if found or not k:
        return found
    spaced = " ".join(re.findall(r"[a-z0-9]+", k.replace("'", "")))
    for pat in _LONG:
        if m := pat.match(spaced):
            ordinal, rest = (m.group(1), m.group(2)) if pat.groups == 2 else (None, m.group(1))
            cand = f"{_ORDINAL[ordinal]} {rest}" if ordinal else rest
            if hit := ALIASES.get(cand) or ALIASES.get(cand.replace(" ", "")):
                return hit
    return None


# Rows of datapipeline/bible_versification.csv: (book, source range, target range). The
# source is the common English numbering; the target is the corpus's (Nova Vulgata).
# ``test_versification_matches_the_datapipeline`` keeps this copy in step.
VERSIFICATION: tuple[tuple[str, str, str], ...] = (
    ("Joel", "2:28-2:32", "3:1-3:5"), ("Joel", "3:1-3:21", "4:1-4:21"),
    ("Jonah", "1:17-1:17", "2:1-2:1"), ("Jonah", "2:1-2:10", "2:2-2:11"),
    ("Malachi", "4:1-4:6", "3:19-3:24"), ("Romans", "14:24-14:26", "16:25-16:27"),
    ("Daniel", "4:1-4:3", "3:98-3:100"), ("Daniel", "4:4-4:37", "4:1-4:34"),
    ("Daniel", "5:31-5:31", "6:1-6:1"), ("Daniel", "6:1-6:28", "6:2-6:29"),
    ("Hosea", "1:10-1:11", "2:1-2:2"), ("Hosea", "2:1-2:23", "2:3-2:25"),
    ("Hosea", "11:12-11:12", "12:1-12:1"), ("Hosea", "12:1-12:14", "12:2-12:15"),
    ("Hosea", "13:16-13:16", "14:1-14:1"), ("Hosea", "14:1-14:9", "14:2-14:10"),
)


def _cv(s: str) -> tuple[int, int]:
    c, v = s.split(":")
    return int(c), int(v)


def map_versification(book_title: str, chapter: int, verse: int) -> tuple[int, int] | None:
    """The corpus's (chapter, verse) for a verse given in the common English numbering, when
    the two differ; None when they agree."""
    for b, src, dst in VERSIFICATION:
        if b != book_title:
            continue
        lo, hi = (_cv(x) for x in src.split("-"))
        if lo <= (chapter, verse) <= hi and lo[0] == hi[0]:
            t0 = _cv(dst.split("-")[0])
            return t0[0], t0[1] + (verse - lo[1])
    return None


def vulgate_psalm(n: int) -> tuple[int, ...]:
    """The Hebrew-numbered psalm(s) for a psalm numbered as in the Septuagint and Vulgate
    (Douay-Rheims and most Fathers)."""
    if n <= 8 or n >= 148:
        return (n,)
    if n == 9:
        return (9, 10)
    if 10 <= n <= 112:
        return (n + 1,)
    if n == 113:
        return (114, 115)
    if n in (114, 115):
        return (116,)
    if 116 <= n <= 145:
        return (n + 1,)
    return (147,)  # 146 and 147


# The Vulgate verses that open each Hebrew psalm of a psalm the Vulgate joins or splits:
# Vulgate psalm -> ((first Vulgate verse, Hebrew psalm, Hebrew verse of that first verse), ...).
# Editions number psalms 115 and 147 two ways: from 1, or continuing the psalm before them
# (the Douay-Rheims: 115 from verse 10, 147 from verse 12). Both are read. Only 115:10 is
# in both, and it is read as the continued number.
_SPLITS: dict[int, tuple[tuple[int, int, int], ...]] = {
    9: ((1, 9, 1), (22, 10, 1)), 113: ((1, 114, 1), (9, 115, 1)),
    114: ((1, 116, 1),), 115: ((1, 116, 10), (10, 116, 10)), 146: ((1, 147, 1),), 147: ((1, 147, 12), (12, 147, 12)),
}


def vulgate_psalm_verse(n: int, verse: int) -> tuple[int, int]:
    """The Hebrew psalm and verse for a verse numbered as in the Vulgate. Verse numbers can
    still differ by one where a title counts as a verse; the psalm is what this guarantees."""
    for first, ps, v0 in reversed(_SPLITS.get(n, ())):
        if verse >= first:
            return ps, v0 + verse - first
    return vulgate_psalm(n)[0], verse


# A Greek or Latin numbering named for the cited number itself: "50 (Vulgate)", "LXX 50",
# "Vulg. 50:3". A number in parentheses beside it ("22:1 (LXX 21)") is the other numbering,
# not this one, so it does not count.
VULGATE_FORM = re.compile(r"^\s*(?:vulg(?:ate)?|lxx|septuagint|douay(?:-rheims)?)\.?\s+(?=\d)"
                          r"|\(\s*(?:vulg(?:ate)?|lxx|septuagint|douay(?:-rheims)?|dr)\.?\s*\)"
                          r"|(?<=\d)\s+(?:vulg(?:ate)?|lxx|septuagint|douay(?:-rheims)?|dr)\.?\s*$", re.I)
# A psalm cited with both numbers: "50 (51)", "22 [23]", "50/51", "50 (Heb. 51)", "109 (110):1".
BOTH_NUMBERS = re.compile(r"^\s*(\d+)\s*(?:\(|\[|/)\s*(?:heb(?:rew)?\.?\s*)?(\d+)\s*[)\]]?\s*(.*)$", re.I)
