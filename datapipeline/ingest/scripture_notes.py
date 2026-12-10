"""Scripture references in translators' notes (1.10b).

ANF and NPNF translators mark which verse a Father quotes with a note such as
"Matt. xxiv. 15." Those references are kept as the passage's footnotes, as the
Catechism's are (#279); every other note is editor material and stays out (rule G,
as Carter revised it on 31 Oct 2026). A note that opens with a reference and goes on
to a remark ("Ps. xxxiv. 8, where Clem. has read…") keeps the reference only.
"""
from __future__ import annotations

import re

# Book names as the ANF and NPNF notes print them (measured on the vendored sources), and
# Schaff's "Coloss." (1.2d).
_BOOKS = (
    "Genesis|Gen|Exodus|Exod|Ex|Leviticus|Levit|Lev|Numbers|Numb|Num|Deuteronomy|Deut|"
    "Joshua|Josh|Judges|Judg|Ruth|Samuel|Sam|Kings|Chronicles|Chron|Ezra|Nehemiah|Neh|"
    "Esdras|Esdr|Tobit|Tob|Judith|Esther|Esth|Maccabees|Macc|Mac|Job|Psalms|Psalm|Ps|"
    "Proverbs|Prov|Ecclesiastes|Eccles|Eccl|Song of Solomon|Song of Sol|Canticles|Cant|"
    "Wisdom of Solomon|Wisdom of Sol|Wisd\\. of Solom|Wisd\\. of Sol|Wisd\\. Solom|"
    "Wisdom|Wisd|Wis|Ecclesiasticus|Ecclus|Sirach|Isaiah|Isa|Is|Jeremiah|Jer|"
    "Lamentations|Lam|Baruch|Bar|Ezekiel|Ezek|Daniel|Dan|Hosea|Hos|Joel|Amos|Obadiah|Obad|"
    "Jonah|Jon|Micah|Mic|Nahum|Nah|Habakkuk|Habak|Hab|Zephaniah|Zeph|Sophon|Haggai|Hagg|"
    "Hag|Zechariah|Zech|Malachi|Mal|Matthew|Matt|Mark|Luke|John|Acts of Apostles|Acts|"
    "Romans|Rom|Corinthians|Cor|Galatians|Gal|Ephesians|Ephes|Eph|Philippians|Philipp|Phil|"
    "Colossians|Coloss|Col|Thessalonians|Thess|Timothy|Tim|Titus|Tit|Philemon|Philem|"
    "Hebrews|Heb|James|Jas|Peter|Pet|Jude|Revelation|Rev|Apocalypse|Apoc"
)
_BOOK = rf"(?:(?:[1-4]|I{{1,3}})\s?)?(?:St\.\s)?(?:{_BOOKS})\.?"
_ROMAN = r"[ivxlc]+"
_VERSES = r"\d+(?:\s?[-–]\s?\d+)?(?:\s?f{1,2}\.?)?"
# A further verse, never the number of a book that follows ("16, 1 Cor. vi. 19").
_MORE_VERSES = rf"(?:\s?,\s?(?!(?:[1-4])\s?(?:{_BOOKS})\b){_VERSES})*"
# "xxiv. 15", "xxiv. 15–17", "xxiv. 15, 17", "cxxxvii." (a whole chapter), and the
# Arabic form some volumes use ("17:21", "17:21-23").
_CHAPTER_VERSES = (rf"(?:{_ROMAN}\.(?:\s?{_VERSES}{_MORE_VERSES})?"
                   rf"|\d+:{_VERSES}{_MORE_VERSES})")
_TAG = r"(?:\s?\((?:LXX|Sept|Vulg)\.?\)|,\s?(?:LXX|Sept|Vulg)\.?)?"
_ONE = rf"(?:{_BOOK}\s{_CHAPTER_VERSES}|{_CHAPTER_VERSES}|ver\.\s{_VERSES}){_TAG}"
_LEAD = r"(?:(?:Cf|Comp|Compare|See|Vid)\.?\s)?"
_REFERENCE = re.compile(rf"^\[?{_LEAD}{_BOOK}\s{_CHAPTER_VERSES}{_TAG}"
                        rf"(?:\s?(?:;|,|:|and)\s?{_LEAD}{_ONE})*")

# The Vulgate's names as the Gutenberg editions print them (5.6b: the Glories of Mary's
# "Joan. xix. 26.", "Eccli. xxiv. 19."; measured on the vendored files), and a chapter
# set off by a comma (Brother Lawrence's "Gal. i, 10; Eph. vi, 5, 6.", the Glories'
# "Cant. 6, 9."); and Hilton's 1901 printing's forms: a whole chapter in Arabic numerals,
# ending the note or before another book, "St" or "S." without the usual stop, and its
# own names ("1 Cor. 13.", "St Matt. 5.", "1 St John 4:1.", "S. Matt. 5.", "Jerem. 9.",
# "Osee 2.", "Cantic. 1.", "Ezec. 33."; Newman's Turks' "Isai. xli. 25"); and the
# Pensées' (Harvard Classics, 1910): an Arabic
# chapter and verse parted by a stop ("Ps. 119. 36.", "Prov. 26. 4-5.") and a comma after
# the book ("Matthew, 7:7,"). Read only for the works that ask for them (`vulgate=True`),
# so no other collection's footnotes change.
# Gibbons's Faith of Our Fathers (1917) numbers a book with a dotted Roman numeral
# ("II. Cor. iv. 17.", "III. Kings xiv. 19.", "IV. Kings v.") and uses the Douay names
# ("II. Paralip. vii. 15.", "Josue xvii. 1.", "Tobias xii. 12.", "Zach. i. 12.",
# "Malach. ii. 7.", "Revel. v. 8.").
_VULGATE_BOOKS = ("Joan|Psal|Luc|Eccli|Matth|Mach|Zacc|Thren|Thr|Ezech|Jac|Sap|Colos|"
                  "Jerem|Osee|Ga|Cantic|Ezec|Isai|Paralip|Josue|Tobias|Zach|Malachy|Malach|"
                  "Revel")
_V_BOOK = (rf"(?:(?:[1-4]|(?:IV|I{{1,3}})\.?)\s?)?(?:St\.?\s|S\.\s)?"
           rf"(?:{_VULGATE_BOOKS}|{_BOOKS})\.?")
# "l. 1, c. 10" is a book and chapter of another work ("Rev. l. 1, c. 10": St Bridget's
# Revelations, liber 1, caput 10), not chapter fifty ("Psal. l. 19" is).
_V_CHAPTER_VERSES = (rf"(?:(?!l\.\s?\d+[.,]\s?c\.){_ROMAN}[.,](?:\s?{_VERSES}{_MORE_VERSES})?"
                     rf"|\d+[:,]\s?{_VERSES}{_MORE_VERSES}|\d+\.\s{_VERSES}(?=\.|$)"
                     rf"|\d+(?=\.?$|\s?[;,]\s?(?:[1-4]\s)?[A-Z]))")
_V_ONE = rf"(?:{_V_BOOK}\s{_V_CHAPTER_VERSES}|{_V_CHAPTER_VERSES}|ver\.\s{_VERSES}){_TAG}"
# Webb's Devotions (1903) also open a note with "Cp." ("Cp. 1 Cor. ix. 7.").
_V_LEAD = r"(?:(?:Cf|Comp|Compare|Cp|See|Vid)\.?\s)?"
# A further reference may follow ", and" (Gibbons's "I. Cor. x. 16, and xi. 23-29.").
_VULGATE_REFERENCE = re.compile(rf"^\[?{_V_LEAD}{_V_BOOK},?\s{_V_CHAPTER_VERSES}{_TAG}"
                                rf"(?:\s?(?:;|,\s?and|,|:|and)\s?{_V_LEAD}{_V_ONE})*")


# Editions that abbreviate some books their own way (5.6a part 2), read only for their
# works (`vulgate=<edition>`), so no other volume's footnotes change: Gwynn's NPNF2-13
# ("Mat. xxv. 40", "Hebr. x. 31", "Ez. xiii. 10", "1 Kin. xi. 1–4"; "Psa." where its tag
# writes out an "Ib.") and Fremantle's
# NPNF2-06 ("Joh. iv. 14", "Nu. xxi. 9", "Phi. iii. 19", "1 Th. v. 17", "Psa. cxxxvii. 3",
# "2 Chr. xx. 5", "Jud. vi. 37", "Jerem. ii. 32", "Ph. iv. 18", "Ecc. xi. 2").
_EDITION_BOOKS = {
    "gwynn": "Mat|Hebr|Ez|Jos|Kin|Maccab|Isai|Zach|Am|Psa",
    "fremantle": "Joh|Nu|Philip|Phi|Th|Psa|Chr|Jud|Am|Jerem|Ph|Ecc",
    # Gibson's NPNF2-11 (Cassian) abbreviates as Fremantle does, and gives a psalm's
    # Hebrew number after the Vulgate's ("Ps. cxviii. (cxix.) 83"), read with its verses.
    "gibson": "Joh|Nu|Philip|Phi|Th|Psa|Chr|Jud|Am|Jerem|Ph|Ecc",
}
# Editions that print a psalm's second number in parentheses before its verses.
_DOUBLE_NUMBERS = frozenset({"gibson"})


def _edition_reference(books: str, double: bool = False,
                       abbreviated_alone: bool = False) -> re.Pattern:
    # "S. Matt." as well as "St. Matt."; verses parted by full stops ("Eph. ii. 4. 5.") and
    # a following "sq." or "sqq." ("2 Kings xxiii. 29 sq."); and references joined by a
    # full stop, ", and" or a bare space before the next book ("Matt. xvii. 19, and xxi.
    # 21", "Is. lx. 1. Comp. Luke xvi. 6", "xxiii. 29 sq. 2 Chron. xxxv. 20 sq.").
    book = rf"(?:(?:[1-4]|I{{1,3}})\s?)?(?:St\.\s|S\.\s)?(?:{books}|{_BOOKS})\.?"
    # "ib." for the book just named, after a reference only ("Job xvi. 19; ib. xvi. 20"):
    # a note that opens with it names no book and stays out.
    later = rf"(?:{book}|ib\.|Ib\.|ibid\.|Ibid\.)"
    # Fremantle's "Cp." before a reference and ", Vulgate." after one.
    lead = r"(?:(?:[Cc]f|[Cc]omp|[Cc]ompare|Cp|[Ss]ee|Vid)\.?\s|e\.\s?[gq]\.\s)?"
    tag = rf"(?:,\s?Vulgate|\s?\(Vulgate\)|{_TAG[3:-2]})?"
    verses = (rf"{_VERSES}(?:\.\s\d+(?=\.|$|\s?[;,:]))*{_MORE_VERSES}"
              r"(?:\s?,?\s?sqq?\.)?")
    # Chapters listed whole ("1 Sam. xxiii, xxiv.").
    # A one-chapter book cited by verse alone ("Philem. 12.", "Jude 5.").
    second = rf"(?:\s?\({_ROMAN}\.?\))?" if double else ""
    chapter = (rf"(?:{_ROMAN}(?:,\s?{_ROMAN})+\.|{_ROMAN}\.{second}(?:\s?{verses})?|\d+:{verses}"
               r"|\d+(?:\s?[-–]\s?\d+)?(?=\.?$|\s?[;,:]))")
    one = rf"(?:{later}\s{chapter}|{chapter}|ver\.\s{_VERSES}){tag}"
    # A book named without a chapter ("1 Esdr.", "Deut."): an abbreviation, not a book's
    # name written out, which is a translator's gloss ("Chronicles." for Paraleipomena).
    # (Gwynn's forms, read for NPNF2-09 too; Fremantle's keep a name written out.)
    short = (r"(?=(?:(?:[1-4]|I{1,3})\s?)?(?:St\.\s|S\.\s)?[A-Z][a-z]{0,5}\.?$)"
             if abbreviated_alone else "")
    alone = rf"{short}{book}(?=\.?$)"
    # "see c. 64" after a reference points to a chapter of the work itself, not Scripture.
    further = (r"(?:\s?(?:;|,\s?and|,|:|and|\.)\s?|\s(?=(?:[1-4]\s?)?(?:S\.\s|St\.\s)?[A-Z]))"
               r"(?![Ss]ee\sc\.\s?\d)")
    return re.compile(rf"^\[?{lead}(?:{alone}|{book}\s{chapter}{tag}"
                      rf"(?:{further}{lead}{one})*)")


_EDITION_REFERENCES = {k: _edition_reference(v, double=k in _DOUBLE_NUMBERS,
                                             abbreviated_alone=k == "gwynn")
                       for k, v in _EDITION_BOOKS.items()}


def scripture_reference(note: str, vulgate: bool | str = False) -> str | None:
    """The scripture reference a translator's note opens with, as printed, or None when
    the note is not a scripture reference. With `vulgate`, the Vulgate's book names and a
    chapter set off by a comma are read too; with an edition's name (`_EDITION_BOOKS`),
    that edition's names."""
    text = " ".join(note.split())
    if isinstance(vulgate, str):
        # These editions' notes print a space before a full stop ("1 Esdr .", "ib . xvi").
        text = re.sub(r"\s+\.", ".", text)
    pattern = (_EDITION_REFERENCES[vulgate] if isinstance(vulgate, str)
               else _VULGATE_REFERENCE if vulgate else _REFERENCE)
    m = pattern.match(text)
    if not m:
        return None
    ref = m.group(0).rstrip(" ,;").lstrip("[")
    rest = text[m.end():]
    # "Ps. xliii. 20 (LXX.)." keeps its tag; anything after the reference is a remark.
    if rest[:1] not in ("", ".", " ", ",", ";", ":", "]", ")"):
        return None
    return ref if ref.endswith(".") else ref + "."
