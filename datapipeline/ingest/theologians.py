"""Theologians and spiritual writers from CCEL ThML (corpus-cleanup 5.6b, issue #207).

Each work is one vendored ThML file under `sources/theologians/` and one entry in
`WORKS`: its labels, its dates and translation, and which of the file's divs are the
author's. The file's other divs (title page, editors' introductions and prefaces, annals,
indexes) are never read, so an editor's essay cannot reach a passage by default. Inside a
chapter, rule G drops the editors' paragraphs (`_WorkEditor`), and their notes leave
the text as everywhere (`ingest.thml_doc`).

The works' own headings are chapter labels, and a heading the work prints longer than
its label stays in the text, marked through `headings.py` (#445; Carter, 23 Nov 2026):
each chapter of the Interior Castle opens with Teresa's "This chapter treats of…", her
arguments of the Life's chapters (printed together before the book) each open their
chapter, and a book's, part's or mansion's own heading opens its first chapter. Levels:
1 for a division the label names, 2 below it, 3 deeper (`headings.py`).

The documents are built under the source key `COLLECTION` (`ingest.keys.THEOLOGIANS`,
`medieval`), which `publication.py` publishes as the `theologians` collection since 5.1b.3.
The files are in `sources/theologians/`, and each document's source key is its file's
path there.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Callable

from xml.etree.ElementTree import Element      # builds an element, parses nothing


import headings
from model import Document, Work
from normalize.caps import smart_title_case
from identity import PIECE_MARK
from ingest import catena, gutenberg_text
from ingest.common import _block_text, _build_parent_map, read_thml
from ingest.keys import THEOLOGIANS
from ingest.editorial import PLAIN_CALLERS, ChapterEdit, Editor, Removed
from ingest.thml_doc import LABEL_MAX_CHARS, ChapterPlan, _clip, make_doc

# The source key these works are built under (published as `theologians`).
COLLECTION = THEOLOGIANS
SOURCE_DIR = "theologians"
_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", SOURCE_DIR)

# The Devout Life's translation as the card names it (`card_notes._TRANSLATIONS`).
ANONYMOUS_1876 = "Anonymous translation (Rivingtons, 1876)"
# Teresa's headings of the Life's chapters are not Lewis's: he left them out, following
# Bouix, and Zimmerman's introduction to the 1904 edition prints them before the book.
# The Counsels and Reminiscences are her words as others set them down.
NEWMAN = "John Henry Newman"
_NOTE_NUMBER = re.compile(r"(?<=\S)\((\d+)\)")
_NOTE_LINE = re.compile(r"^\s*(\d+)\s+(.*)$", re.S)
LAWRENCE_NOTE = ("Its Conversations are attributed to Joseph de Beaufort; the close of the "
                 "Fourth draws on other accounts.")
# The Cloud and Hilton are edited Middle English, not translations: the card says whose
# text it is.
UNDERHILL_1922 = "Edited by Evelyn Underhill (1922)"
CRESSY_1659 = "Edited by Serenus Cressy (1659)"
ART_AND_BOOK_1901 = "Art and Book Company edition (1901)"
ANONYMOUS_1852 = "Anonymous translation (Dunigan, 1852)"
ANONYMOUS_1895 = "Anonymous translation (Revell, about 1895)"
TAULER_NOTE = ("Only the volume's sermons first printed at Leipzig in 1498, with its three "
               "Instructions; its other sermons, first printed in 1521 and 1543, are of "
               "doubtful or other authorship and are left out.")
MISYN_COMPER = "Richard Misyn (1434-1435), modernized by Frances M. M. Comper (1914)"
ROLLE_NOTE = ("A modernized text of the fifteenth-century English translation; in this copy "
              "some of its archaic words are replaced by the glosses its notes print.")
GARDNER_1910 = "Edited by Edmund G. Gardner (1910)"
CELL_NOTE = ("The first treatise is an English version, with a close of its own, of Richard of "
             "Saint Victor's Benjamin Minor; the Epistle of Prayer, the Epistle of Discretion "
             "and the treatise of discerning of spirits are by the author of The Cloud of "
             "Unknowing. The extracts from Margery Kempe printed with them in 1521 are not "
             "included.")
MECHTHILD_NOTE = ("Selected passages, in this translation's order, some shortened without a "
                  "mark; their titles are the original's. The book holds only these "
                  "extracts, not the whole work.")
# The dates of Newman's texts, which their year alone would not say (5.6b).
APOLOGIA_NOTE = "First published in 1864; this is the revised text of 1865."
DEVELOPMENT_NOTE = "First published in 1845; this is the revised text of 1878."
IDEA_NOTE = ("Its discourses date from 1852; its lectures and essays on university "
             "subjects, from 1854 to 1858.")
# The Pensées' order is the editor's (5.6b): the sections, their titles and the numbers.
PENSEES_NOTE = ("Fragments left at his death in 1662, in the order and numbering of Léon "
                "Brunschvicg's edition.")
IGNATIUS_NOTE = ("Ignatius dictated it to Luis Gonçalves da Câmara, whose preface "
                 "opens it.")
THERESE_NOTE = ("Its Counsels and Reminiscences are her sayings as her novices recorded "
                "them.")
ABANDONMENT_NOTE = ("In Henri Ramière's revised edition, which arranged the treatise "
                    "into books and chapters and gave them their titles.")
MCMAHON_1884 = "Ella McMahon (1884)"
MCMAHON_1887 = "Ella McMahon (1887)"
EALES_1904 = "Samuel J. Eales (1904)"
SCUDDER_1905 = "Vida D. Scudder (1905)"
CATHERINE_LETTERS_NOTE = ("A selection of her letters, as Vida Scudder chose and translated them; "
                          "some are given in part.")
WEBB_1903 = "Clement C. J. Webb (1903)"
DEVOTIONS_NOTE = ("Webb's selection without the Proslogion, which TheoCorpus gives in "
                  "Sidney Norton Deane's translation; two of its meditations and two of its "
                  "prayers are not Anselm's.")
KNOX_1865 = "Thomas Francis Knox (1865)"
ANONYMOUS_1910 = "Anonymous translation (Burns Oates & Washbourne, about 1910)"
SUSO_LIFE_NOTE = ("Written in the third person about \"the Servitor\" and finished by its "
                  "subject late in life, partly from notes the Dominican nun Elsbeth Stagel "
                  "took of his conversations; how much is hers is disputed.")
WISDOM_NOTE = ("Translated from Cardinal Diepenbrock's German, with Walter Hilton's \"Parable "
               "of the Pilgrim\", from the Scale of Perfection in Augustine Baker's "
               "abridgement, set before it.")
# Wikisource's proofread transcription of the 1918 edition's pp. 91 and 92 (Nos. 73 and 74),
# by the revision read (`ThmlWork.supplement`; the lock's URLs).
HOPKINS_1918_PAGES = {
    "hopkins-1918/page-110.wiki": "https://en.wikisource.org/w/index.php?title=Page:Poems_of_Gerard_Manley_Hopkins,_1918.djvu/110&action=raw&oldid=6582297",
    "hopkins-1918/page-111.wiki": "https://en.wikisource.org/w/index.php?title=Page:Poems_of_Gerard_Manley_Hopkins,_1918.djvu/111&action=raw&oldid=13174676"}
UNKNOWN_EROS_NOTE = ("First published in 1877; this is the third edition (1890), to which "
                     "Patmore added Amelia and his other poems in the same verse.")
THOMPSON_SELECTED_NOTE = ("Only the six poems first collected here, after his death; the "
                          "rest of the selection is in his Poems, Sister Songs and New Poems.")
_BRACE_CALLER = re.compile(r"\{(\d+)\}")
_BRACE_NOTE = re.compile(r"^\{(\d+)\}\s*(.*)$", re.S)
HOPKINS_NOTE = ("Written between 1875 and 1889 and first published in 1918, in Robert "
                "Bridges's edition.")
HANFORD_KERSHAW_1851 = "Hanford and Kershaw (1849), revised (Baltimore, 1851)"
BROWNSON_1856 = "Henry F. Brownson (1856)"
BALMES_NOTE = ("Written in Spanish (1842–1844) and published in French at the same time; "
               "this English translation was made from the French.")
ANONYMOUS_1907 = "Anonymous translation (Christian Press Association, 1907)"
GENOA_NOTE = ("The Life was compiled after her death from the memoirs of her confessor Cattaneo "
              "Marabotto and her disciple Ettore Vernazza; the Treatise on Purgatory gathers "
              "her own teaching as they recorded it; the Spiritual Dialogue was written in the "
              "1540s by Ettore's daughter Battista Vernazza.")
LIFE_NOTE = ("Teresa's chapter headings, left out of the original translation, follow "
             "Benedict Zimmerman's 1904 edition.")


@dataclass(frozen=True)
class ThmlWork:
    file: str                  # under sources/theologians/
    url: str                   # where CCEL serves it (the rights row's source_url)
    title: str
    author: str
    year: int                  # when the author finished it
    translation: str | None    # as the card reads it after "Translated by", or whole;
                               # None for a work written in English, which
                               # joins `card_notes.WRITTEN_IN_ENGLISH`
    chapters: Callable         # root -> [(book, div, ChapterPlan)]
    genre: str                 # D5's writer value, or `other` (registry.genres)
    # Paragraph classes the work prints its own headings in (a chapter's title, Teresa's
    # chapter headings): kept in the text though they repeat a title line, and set as
    # printed (no opening-capitals change); the chapter plans mark them.
    title_classes: frozenset[str] = frozenset()
    notes: str | None = None   # the document's note (2.3's `notes`)
    # A Project Gutenberg text (`ingest.gutenberg_text`): its eBook number, recorded as
    # provenance, and how it prints its notes.
    ebook: int | None = None
    note_style: gutenberg_text.NoteStyle | None = None
    # Verse (`gutenberg_text.paragraphs`): True, a poem whose indented blocks are verse; an
    # int, the indent; a str, the heading after which every block is verse (Hopkins).
    verse: bool | int | str = False
    # Tables a Gutenberg text sets in columns: (header line, column starts), read column
    # by column (`gutenberg_text.unfold_columns`).
    columns: tuple[tuple[str, tuple[int, ...]], ...] = ()
    # Lines of a Gutenberg text read otherwise before it is cut into paragraphs (a table
    # whose heads wrap into its rows): (printed, read), `gutenberg_text.book_text`.
    book_fixes: tuple[tuple[str, str], ...] = ()
    # (pages, paragraph): Wikisource pages under sources/theologians/ of text the
    # transcription lacks, put in before that paragraph (`gutenberg_text.supplemented`).
    supplement: tuple[tuple[str, ...], str] | None = None

    def supplement_path(self, base: str = _SRC) -> tuple[tuple[str, ...], str] | None:
        """The supplement's pages under `base`, the folder the work's file is read from."""
        if self.supplement is None:
            return None
        pages, before = self.supplement
        return tuple(os.path.join(base, p) for p in pages), before

    @property
    def source_key(self) -> str:
        return f"{SOURCE_DIR}/{self.file}"


def _read_root(path: str):
    return read_thml(path, errors="strict")


def _div(root, div_id: str):
    for d in root.iter():
        if isinstance(d.tag, str) and d.tag.startswith("div") and d.get("id") == div_id:
            return d
    raise ValueError(f"no div {div_id!r}")


def _text(elem) -> str:
    return " ".join(_block_text(elem).split())


# --------------------------------------------------------------------------- Teresa

# The Interior Castle (Stanbrook, 1921): Teresa's preface, the seven mansions' chapters
# and her epilogue. Left out: the title page (i), Zimmerman's note on the edition (ii),
# his introduction (iii), his introductory note to VI, ch. iii (x.iii), the subject
# index (xiii) and CCEL's indexes (xiv).
_CASTLE_MANSIONS = ("v", "vi", "vii", "viii", "ix", "x", "xi")
_CASTLE_EDITOR_DIVS = frozenset({"x.iii"})
# "Chapter II. The Human Soul." -> "Chapter II. The Human Soul"
_CHAPTER_TITLE = re.compile(r"^Chapter ([IVXLC]+)\.\s+(.+?)\.?$")


def _castle_chapters(root):
    preface = _div(root, "iv")
    out = [(None, preface, ChapterPlan(label="Preface", headings=_castle_heading(preface)))]
    for mansion_id in _CASTLE_MANSIONS:
        mansion = _div(root, mansion_id)
        book = (mansion.get("title") or "").strip()
        # The mansion's own heading ("THE FIRST MANSIONS", `<h1>`) opens its first chapter.
        lead = ((_text(mansion.find("h1")), 1),)
        first = True
        for ch in _div2s(mansion):
            if ch.get("id") in _CASTLE_EDITOR_DIVS:
                continue
            m = _CHAPTER_TITLE.match((ch.get("title") or "").strip())
            if not m:
                raise ValueError(f"teresa-castle2.xml: unexpected chapter title "
                                 f"{ch.get('title')!r}")
            out.append((book, ch, ChapterPlan(label=f"Chapter {m.group(1)}. {m.group(2)}",
                                              headings=_castle_heading(ch),
                                              lead=lead if first else ())))
            first = False
    out.append((None, _div(root, "xii"), ChapterPlan(label="Epilogue")))
    return out


def _castle_heading(chapter) -> tuple[tuple[str, int, bool], ...]:
    """Teresa's heading of a Castle chapter ("THIS CHAPTER TREATS OF…"), or her title
    line over the preface, printed in capitals as the div's first `Centered` paragraph:
    level 2, under the chapter's label."""
    for block in chapter:
        if block.tag != "p" or not _text(block):
            continue          # an empty paragraph stands before it in VI ch. ii and IV
        return ((block.get("id"), 2, False),) if block.get("class") == "Centered" else ()
    return ()


# The Life (Lewis, 1904): Teresa's prologue and forty chapters, then the Relations she
# wrote for her confessors, which Lewis prints after them. Left out: the frontispiece and
# title page (i, ii), the contents (iii), Zimmerman's introduction (iv), Teresa's
# arguments of the chapters gathered before the book (v; each opens its chapter, level 2),
# Lewis's preface (vi), the annals (vii), the index (x) and CCEL's indexes (xi).
# A sentence's end in an argument line; "St." is not one.
_FIRST_SENTENCE = re.compile(r"(?<!\bSt)\.\s+")
_LIFE_ARGUMENT = re.compile(r"^(?:J\.H\.S\.\s*)?Chapter ([IVXLC]+)\.\s*[—-]+\s*(.+)$")


def _life_chapters(root):
    headings = _life_headings(_div(root, "v"))
    life, relations = _div(root, "viii"), _div(root, "ix")
    out = []
    for ch in _div2s(life):
        kind = (ch.get("type") or "").lower()
        if kind == "prologue":
            out.append((None, ch, ChapterPlan(label="Prologue")))
            continue
        if kind != "chapter":
            raise ValueError(f"teresa-life.xml: unexpected div {ch.get('id')!r} in the Life")
        n = (ch.get("n") or "").strip()
        argument = ch.find("argument")
        if argument is None or not n:
            raise ValueError(f"teresa-life.xml: chapter {ch.get('id')!r} has no number "
                             f"or argument")
        # The label takes the first sentence of the edition's argument line, which is
        # Lewis's; Teresa's own heading opens the chapter's text, level 2.
        subject = _FIRST_SENTENCE.split(_text(argument), 1)[0].rstrip(".")
        out.append((None, ch, ChapterPlan(label=f"Chapter {n}. {subject}",
                                          lead=((headings[n], 2),))))
    # "The Relations." (`<h2>`) opens the first of them, level 1.
    lead = ((_text(relations.find("h2")), 1),)
    for rel in _div2s(relations):
        if (rel.get("type") or "").lower() != "relation" or not rel.get("n"):
            raise ValueError(f"teresa-life.xml: unexpected div {rel.get('id')!r} in the "
                             f"Relations")
        out.append(("The Relations", rel, ChapterPlan(label=f"Relation {rel.get('n')}",
                                                      lead=lead)))
        lead = ()
    return out


def _life_headings(arguments) -> dict[str, str]:
    """Teresa's own heading of each chapter of the Life, by its Roman number, from "St.
    Teresa's Arguments of the Chapters" (div v), notes left out."""
    out = {}
    for block in arguments:
        if block.tag != "p":
            continue
        m = _LIFE_ARGUMENT.match(_text(block))
        if m:
            out[m.group(1)] = m.group(2).strip()
    if len(out) != 40:
        raise ValueError(f"teresa-life.xml: {len(out)} chapter arguments, not 40")
    return out


# What is no passage text though it stands in the author's chapters, by file: paragraphs
# by class (an editor's), which the editor drops; and divs whose own paragraphs are the
# author's headings (the Life's arguments, which open their chapters through `lead`; a
# Treatise book's title; the Devout Life's contents), which the build never reads. The
# checks' extractor (`checks.source_text.thml_units`) reads both so.
NOT_BODY_CLASSES = {"teresa-castle2.xml": {"Outline": "apparatus"},
                    # O'Conor's chapter summaries, which name the labels.
                    "ignatius-autobiography.xml": {"chapterHead": "apparatus"},
                    # The editors' summary under each chapter of Bernard's Letter LX.
                    "bernard-letters.xml": {"SectionInfo1": "apparatus"}}
HEADING_DIVS = {"teresa-life.xml": frozenset({"v"}),
                "desales-devout_life.xml": frozenset({"ii"}),
                # The Treatise's twelve book divs, ii to xiii (`_LOVE_BOOKS`).
                "desales-love.xml": frozenset({"ii", "iii", "iv", "v", "vi", "vii", "viii",
                                               "ix", "x", "xi", "xii", "xiii"})}
# Single paragraphs by id: in the Life, Báñez's signed note on the manuscript after
# Teresa's last line (ch. xl) and the transcriber's page marker "{p. 479}" (Relation XI);
# in the Castle, the printers' colophon.
# Tauler's sermons of the Leipzig edition of 1498, by div (the "Tauler" section below).
TAULER_SERMONS = ("v", "vi", "xiii", "xiv", "xvii", "xix", "xx", "xxi", "xxii", "xxiii",
                  "xxiv", "xxv", "xxvi", "xxvii", "xxviii", "xxxviii", "xxxix")
# Balmes's paragraphs in Latin or French, untranslated (rule E, 3.3): five verses and lines
# the chapters quote, and the documents the notes give in the original (Note 15's
# canons of councils, Note 28's and Note 33's authorities, Note 41's Anselm and the
# bishops' letter of the Council of Sens, …). Equal to what `checks.language.
# mostly_foreign` finds there, its æ and œ read as the corpus spells them, ae and oe, but
# for `_BALMES_KEPT` (`tests/test_theologians.py`).
_BALMES_FOREIGN = (
    491, 527, 588, 1055, 1088, 1500, 1504, 1510, 1514, 1517, 1519, 1523, 1524, 1527, 1530,
    1533, 1536, 1539, 1542, 1548, 1551, 1554, 1555, 1556, 1558, 1560, 1562, 1564,
    1571, 1574, 1577, 1583, 1588, 1592, 1595, 1602,
    1607, 1610, 1612, 1615, 1620, 1621, 1625, 1632, 1635, 1638, 1640, 1643,
    1647, 1649, 1652, 1655, 1658, 1661, 1664, 1668, 1671, 1674, 1677,
    1678, 1679, 1680, 1683, 1686, 1689, 1692, 1816, 1817, 1820, 1821, 1822, 1823,
    1824, 1826, 1829, 1832, 1833, 1834, 1835, 1837, 1838, 1841, 1843, 1884, 1886,
    1895, 1896, 1897, 1898, 1900, 1901, 1902, 1904, 1905, 1907, 1908, 1909, 1910, 1936,
    1959, 1961, 1962, 1965, 1966, 1995, 1996, 1997, 1999, 2003, 2004, 2005, 2006, 2007,
    2008, 2013, 2014, 2015, 2016, 2018, 2020, 2022,)
# And ten whole paragraphs of Latin that test reads as English, Latin's "in" being an
# English word to it ("in quo consistit, et in quo differt"): six of Note 15's canons,
# Note 31's Aquinas, Note 33's Suarez and the Council of Sens's letter to Innocent II in
# Note 41, and Note 28's "Quare octo argumentis …"; with the nine headings and Note 38's
# three citations that stood over Latin only ("DIVUS THOMAS.", "SUAREZ.", "EPISTOLA
# CCCLXX.", Anselm's titles, "(Quest. cv. 1^a 2^æ.)").
_BALMES_LATIN = (1507, 1545, 1568, 1580, 1598, 1629, 1825, 1830, 1885, 2017,
                 1883, 1894, 1899, 1903, 1906, 1958, 1960, 1964, 1994, 1998, 2002, 2012)
# Paragraphs that test reads as foreign which are kept (`checks.source_text` reads them
# as body, `KEPT_FOREIGN_PARAGRAPHS`): three that open in Balmes's English before the
# Latin they quote ("Plato also lays down various rules …", Note 16; Note 30's inscription;
# Bernard on Abelard, Note 41), their quotations with the others; and thirteen of Note
# 15's citations, which name the council or letter behind the English summary over them
# ("(Concilium Matisconense secundum, anno 585.)"), as its other citations do.
_BALMES_KEPT = (1535, 1553, 1567, 1570, 1579, 1582, 1587, 1591, 1628, 1637, 1667, 1670, 1676,
                1714, 1855, 2023)
# Fundamental Philosophy's paragraphs in Latin or French, untranslated (rule E, 3.3), by
# volume, all in Balmes's notes: in Volume I, St Thomas, Cajetan, Leibniz on God and on
# Plato, Wolff's formula and the Leibniz–Clarke correspondence on space; in Volume II,
# Buffier, Augustine's Confessions on time and Fénelon. Equal to what `checks.language.
# mostly_foreign` finds there, its æ and œ read as ae and oe, but for `_BALMES_FP_KEPT`
# (`tests/test_theologians.py`).
_BALMES_FP_FOREIGN: dict[str, tuple[int, ...]] = {
    "pg48149.txt": (
        1837, 1838, 1839, 1866, 1867, 1868, 1869, 1871, 1873, 1876, 1878, 1919, 1936, 1938,
        1940, 1942, 1944, 1946, 1951, 1953, 1954, 1955, 1957, 1958, 1959, 1961, 1962, 1963,
        1964, 1965, 1966, 1967, 1969, 1970, 1971, 1973, 1974, 1975, 1976, 1977, 1978, 1979,
        1981, 1982, 1983, 1984, 1985, 1987, 1988, 1989, 1990, 1991, 1992, 1993, 1994, 1995,
        1996, 1997, 1998, 1999, 2015, 2016, 2018, 2019, 2020),
    "pg49244.txt": (2125, 2127, 2130, 2131, 2133, 2135, 2137, 2138, 2139, 2140, 2141, 2143,
                    2149, 2150, 2152, 2155)}
# And Latin that test reads as English, Augustine's "Video igitur tempus …"; with the
# eight lines that name the speaker over each letter of Leibniz and Clarke ("Clarke
# Answered:", "Reply of Leibnitz."), which stand over French only.
_BALMES_FP_LATIN: dict[str, tuple[int, ...]] = {
    "pg48149.txt": (1950, 1952, 1956, 1960, 1968, 1972, 1980, 1986),
    "pg49244.txt": (2132,)}
# Kept, though test reads it as foreign: Note 10's sentence in Balmes's English before the
# Latin of Leibniz it quotes ("In his dissertation on the Platonic philosophy he combats
# …"), its quotation approved with the others.
_BALMES_FP_KEPT = {"pg48149.txt": (1870,)}
KEPT_FOREIGN_PARAGRAPHS = {"pg50436.txt": frozenset(f"p{k}" for k in _BALMES_KEPT),
                           **{file: frozenset(f"p{k}" for k in ks)
                              for file, ks in _BALMES_FP_KEPT.items()}}
NOT_BODY_PARAGRAPHS = {
                       # The editor's argument of the Spiritual Dialogue's three parts, set
                       # over it in the third person ("In the first part St. Catherine
                       # relates …").
                       "catherine_g-life.xml": {"v-p1": "apparatus", "v-p2": "apparatus",
                                                "v-p3": "apparatus",
                                                "vi.xvii-p11": "apparatus"},   # "THE END"
                       # Each Tauler sermon's text in Latin, its English the next paragraph (rule E,
                       # 3.3: a whole Latin paragraph goes), and the printer's line after the
                       # last Instruction.
                       "tauler-inner_way.xml": {**{f"{d}-p2": "withheld" for d in TAULER_SERMONS},
                                                "xl.iii-p6": "apparatus"},
                       # The Adornment's text in Latin ("Ecce sponsus venit, / exile [sic] obviam ei."), its
                       # English the next paragraph (rule E, 3.3: a whole Latin paragraph goes).
                       "ruysbroeck-adornment.xml": {"iv.i-p1": "withheld", "iv.i-p2": "withheld"},
                       # Misyn's colophons at the end of the Fire of Love's two books and of the
                       # Mending of Life ("Explicit liber primus Incendii Amoris …", "Thus
                       # endys the xij chapetyrs …"): the translator's, not Rolle's.
                       "rolle-fire.xml": {pid: "apparatus" for pid in (
                           "viii.i.xxx-p8", "viii.ii.xii-p12", "ix.xii-p24")},
                       "pg50436.txt": {f"p{k}": "withheld"
                                       for k in _BALMES_FOREIGN + _BALMES_LATIN},
                       **{file: {f"p{k}": "withheld"
                                 for k in _BALMES_FP_FOREIGN[file] + _BALMES_FP_LATIN[file]}
                          for file in _BALMES_FP_FOREIGN},
                       "teresa-life.xml": {"viii.xli-p58": "apparatus",
                                           "ix.xi-p12": "apparatus"},
                       # The printers' colophon after the Castle's last "Amen" ("HERE ENDS
                       # THE INTERIOR CASTLE … PRINTED BY THE BENEDICTINES OF STANBROOK").
                       "teresa-castle2.xml": {"xii-p3": "apparatus"},
                       # "THE END." after the Treatise's last chapter: the printer's.
                       "desales-love.xml": {"xiii.xiii-p17": "apparatus"},
                       # The printer's colophon after Bernard's last letter.
                       "bernard-letters.xml": {"lxix-p3": "apparatus", "lxix-p4": "apparatus"},
                       # The Story of a Soul: the editors' opening of the Counsels, their
                       # captions over letters and prayers ("(Written during her retreat
                       # …)", "Written for a Novice"), one bracketed account of the
                       # circumstances, and "END OF THE AUTOBIOGRAPHY".
                       "therese-autobio.xml": {pid: "apparatus" for pid in (
                           "xxi-p1", "xxiii.i-p1", "xxiii.ii-p1", "xxiii.iv-p1",
                           "xxiii.viii-p1", "xxix.i-p1", "xxix.iii-p1", "xxix.viii-p1",
                           "xix-p56")},
                       # O'Conor's caption over da Câmara's preface ("Preface of Father
                       # Louis Gonzalez, S.J., to the 'Acts of St. Ignatius,' …").
                       "ignatius-autobiography.xml": {"iv-p2": "apparatus"},
                       # Mullan's cross-reference in the Annotations, only his page numbers
                       # ("Consolation and desolation are spoken of on p. 170; the
                       # Additions on p. 22.").
                       "ignatius-exercises.xml": {"ix-p23": "apparatus"},
                       # After the Scale's last chapter: the printer's ending ("Thus finisheth
                       # this present book … which to me seemeth right expedient"), the 1901
                       # editor's line and Wynkyn de Worde's colophon verses ("Infinite laud
                       # with thankings manifold"), not Hilton's.
                       "hilton-ladder.xml": {f"ii_1.ii.iii.xv.ii-p{n}": "apparatus"
                                             for n in (9, 11, *range(13, 29))},
                       # "THE END" after the Pensées' last fragment: the printer's.
                       "pascal-pensees.xml": {"xv-p141": "apparatus"},
                       # "FINIS." after the Treatise's last "Amen": the printer's.
                       "hilton-treatise.xml": {"iii.xvi-p6": "apparatus"}}


def not_body(source_file: str) -> tuple[dict[str, str], frozenset[str], dict[str, str]]:
    """`NOT_BODY_CLASSES`, `HEADING_DIVS` and `NOT_BODY_PARAGRAPHS` for a source file
    named as the checks name it (`../theologians/<file>`); empty for any other file."""
    prefix = f"../{SOURCE_DIR}/"
    if not source_file.startswith(prefix):
        return {}, frozenset(), {}
    name = source_file[len(prefix):]
    return (NOT_BODY_CLASSES.get(name, {}), HEADING_DIVS.get(name, frozenset()),
            NOT_BODY_PARAGRAPHS.get(name, {}))


class _WorkEditor(Editor):
    """Rule G for these files, beyond the editors' lines `Editor` finds. The Castle's
    chapters open with Zimmerman's outline of the chapter's numbered paragraphs
    (`Outline`, "1. Plan of this book. 2. …"), which goes; Teresa's heading in capitals
    before it (`Centered`) stays, marked. In the Life, two single paragraphs go by id
    (`NOT_BODY_PARAGRAPHS`).

    The Castle also prints the first word of a chapter's first paragraph in capitals
    ("1. WHILE I was begging"), a printer's opening, which is set in normal case ("1.
    While I was begging"; "1. I HAVE known" to "1. I have known"). Two of the Life's notes are called by a bracketed number,
    which leaves with them. No paragraph of either file opens with a word that is
    capitals of its own. A caller printed as a plain digit is read without it
    (`ingest.editorial.PLAIN_CALLERS`)."""

    def __init__(self, *args, title_classes: frozenset[str] = frozenset(), **kwargs):
        super().__init__(*args, **kwargs)
        self.title_classes = title_classes

    def chapter(self, elem, label: str) -> ChapterEdit:
        edit = super().chapter(elem, label)
        for block in elem:
            # A title the work prints as the chapter's first paragraph is marked, not
            # dropped, though it repeats the label `Editor` would drop it for.
            if block.tag == "p" and edit.dropped.get(id(block)) == "heading" and (
                    block.get("class") in self.title_classes
                    or self.source_file in _YEAR_LINE_FILES
                    and _YEAR_LINE.fullmatch(_text(block))):
                del edit.dropped[id(block)]
                edit.removed = [x for x in edit.removed
                                if x.block != edit.locators[id(block)]]
        for block in elem:
            if block.tag != "p":
                continue
            if self.source_file in _SEPARATOR_FILES and _SEPARATOR.fullmatch(_text(block)):
                kind = "heading"                  # a printer's rule or omission mark
                edit.dropped[id(block)] = kind
                edit.removed.append(Removed(edit.locators[id(block)], kind, _block_text(block)))
                continue
            kind = (NOT_BODY_PARAGRAPHS.get(self.source_file, {}).get(block.get("id"))
                    or NOT_BODY_CLASSES.get(self.source_file, {}).get(block.get("class")))
            kind = {"apparatus": "summary"}.get(kind, kind)
            if kind and id(block) not in edit.dropped:
                edit.dropped[id(block)] = kind
                edit.removed.append(Removed(edit.locators[id(block)], kind, _block_text(block)))
        inner = edit.edit

        callers = f"../{SOURCE_DIR}/{self.source_file}"

        def opened(block, marked, notes):
            if self.source_file not in _AUTHOR_BRACKET_FILES or id(block) in edit.dropped:
                marked, notes = inner(block, marked, notes)
            marked = _NOTE_CALL.sub("", marked)
            marked = _GLUED_STEP.sub(r"\1 \2", marked)
            for printed, without in PLAIN_CALLERS.get((callers, block.get("id")), ()):
                marked = marked.replace(printed, without)
            for printed, read in TEXT_FIXES.get((self.source_file, block.get("id")), ()):
                marked = marked.replace(printed, read)
            for printed, read in _FILE_FIXES.get(self.source_file, ()):
                marked = marked.replace(printed, read)
            if self.source_file in _PLUS_GREEK_FILES:
                marked = _PLUS_GREEK.sub(r"\1", marked)
            marked = without_page_refs(callers, marked)
            if block.get("class") in self.title_classes:
                return marked, notes          # a title in capitals throughout stays so
            if self.source_file.endswith(".txt") \
                    or (self.source_file, block.get("id")) in _KEEP_CAPS:
                return marked, notes          # as the edition prints it
            if self.source_file in _LETTER_FILES and _SALUTATION.match(marked):
                return _SALUTATION.sub(lambda m: _title(m.group(1)) + ",—", marked,
                                       count=1), notes
            return _OPENING_CAPS.sub(_opening, marked, count=1), notes

        edit.edit = opened
        return edit


# A paragraph that is only a printer's rule or an omission mark ("* * * * * *", ". . . .
# . ."), in the files that print them between items: never text.
_SEPARATOR = re.compile(r"[*.\s\u2010]+")      # the Grammar's rules are U+2010 hyphens
_SEPARATOR_FILES = frozenset({"therese-autobio.xml"})
# A note's number printed in brackets just before the note (the Life, ch. xxvi and xxix):
# "vision.[8]" with note 8 after it. The note leaves; so does its call.
_NOTE_CALL = re.compile(r"\[\d+\](?=\u2063)")
# Words a file mistranscribes, by (file, paragraph id), each with the evidence: (as the
# file reads, as it should read). The Ninth Meditation's subject reads "upon to you"; the
# same file's contents, from the same edition, prints "open to you".
# A file's slips read as meant wherever they stand, each found by its own words: The
# Grounds of Faith's file drops the hyphen of a
# word the print breaks at a line's end ("doc" / "trine"), and misreads some words.
_FILE_FIXES = {"manning-grounds.xml": (
    ("up held", "upheld"), ("in vested", "invested"), ("Sects with out number", "Sects without number"),
    ("to be come extinct", "to become extinct"), ("definite out line", "definite outline"),
    ("is in consistent", "is inconsistent"), ("al ways", "always"), ("al ready", "already"),
    ("ever inter ceding", "ever interceding"), ("your selves", "yourselves"),
    ("being under stood", "being understood"), ("super natural", "supernatural"),
    ("doc trine", "doctrine"), ("through out all lands", "throughout all lands"),
    ("pro vided", "provided"), ("presence every where", "presence everywhere"),
    ("that no thing in it", "that nothing in it"), ("seen here after", "seen hereafter"),
    ("Eng land", "England"), ("cities over thrown", "cities overthrown"),
    ("with stood", "withstood"), ("se cure", "secure"), ("be in deed the one", "be indeed the one"),
    ("How ever", "However"), ("sub stance", "substance"), ("pro cession", "procession"),
    ("Re formation", "Reformation"), ("deter mine", "determine"), ("ap pealed", "appealed"),
    ("arch bishop", "archbishop"), ("sit ting", "sitting"), ("like wise", "likewise"),
    ("not withstanding", "notwithstanding"), ("one and change less", "one and changeless"),
    ("enthroned it self", "enthroned itself"), ("for him self", "for himself"),
    ("reach up ward", "reach upward"), ("founded up on", "founded upon"),
    ("co -extensive", "co-extensive"), ("counter signed", "countersigned"),
    ("worship riot of", "worship not of"), ("Council of Aries", "Council of Arles"),
    ("chat See", "that See"), ("the Rom n,", "the Roman,"), ("when lie teamed", "when he learned"),
    ("blind when lie came", "blind when he came"), ("Tell rue that", "Tell me that"),
    ("not yet denned", "not yet defined"), ("clinging Closely", "clinging closely"))}

TEXT_FIXES = {("desales-devout_life.xml", "iii.xvii-p2"): (("upon to you", "open to you"),),
              # The last paragraph of Mechthild's "Something of Paradise" runs into Bevan's
              # own sentence about it ("But of the heavenly Paradise Matilda only says …").
              ("pg35811.txt", "p498"): ((" But of the heavenly Paradise Matilda only says "
                                         "that it is for a time, and that it is the place "
                                         "wherein the souls who have had no purgatory await "
                                         "the Kingdom of the Lord, \"they move in sweet "
                                         "delight, as the air moves in the sunshine,\" and "
                                         "will one day have their crowns of glory, and will "
                                         "reign with Christ.", ""),),
              # Benson's Paradoxes: italic marks the transcription leaves unpaired (the
              # preface's opening one, and three in the sermons; on p51 the stray one may
              # be earlier, after "trusted", but the build keeps no italics either way).
              ("pg16309.txt", "p4"): (("_These sermons", "These sermons"),),
              ("pg16309.txt", "p51"): (("and now--_!", "and now--!"),),
              ("pg16309.txt", "p112"): (("sinners_.", "sinners."),),
              ("pg16309.txt", "p231"): (("His obedience_.", "His obedience."),),
              # The Grounds of Faith: the file's slips. "re-stale" for "re-state", the
              # epigraph's opening quotation mark, which it drops in Lectures II and III,
              # commas read as full stops, two full stops lost, "whoso" for "whose", a
              # word split ("In carnation") and stray points (";.", ".Spirit").
              ("manning-grounds.xml", "iii.ii-p2"): (("re-stale", "re-state"),),
              ("manning-grounds.xml", "iii.i-p3"): (("through whoso every", "through whose every"),),
              ("manning-grounds.xml", "iii.i-p8"): (("and yet. because", "and yet, because"),),
              ("manning-grounds.xml", "iii.i-p22"): (("convinced of it. and why", "convinced of it, and why"),),
              ("manning-grounds.xml", "iii.i-p24"): (("ministered in. cope", "ministered in cope"),),
              ("manning-grounds.xml", "iii.i-p26"): (("the stamp of God. and truth", "the stamp of God, and truth"),),
              ("manning-grounds.xml", "iii.ii-p12"): (("Enoch to Noe. and from", "Enoch to Noe, and from"),),
              ("manning-grounds.xml", "iii.iii-p2"): (("Jesus Christ;.", "Jesus Christ;"),),
              ("manning-grounds.xml", "iii.iii-p32"): (("been m the world", "been in the world"),),
              ("manning-grounds.xml", "iii.iii-p33"): (("primacy or Rome", "primacy of Rome"),
                                                       ("from the beginning Tell me",
                                                        "from the beginning. Tell me")),
              ("manning-grounds.xml", "iii.iii-p24"): (("are one. as St. Paul", "are one, as St. Paul"),
                                                       (".Spirit inwardly", "Spirit inwardly")),
              ("manning-grounds.xml", "iii.iv-p28"): (("spiritual question The", "spiritual question. The"),),
              ("manning-grounds.xml", "iii.iv-p32"): (("existence in God. and is", "existence in God, and is"),),
              ("manning-grounds.xml", "iii.iv-p36"): (("yet. in fact", "yet, in fact"),),
              ("manning-grounds.xml", "iii.iv-p44"): (("In carnation", "Incarnation"),),
              ("manning-grounds.xml", "iii.iv-p45"): (("finger of God. which", "finger of God, which"),
                                                      ("show His purpose The", "show His purpose. The")),
              ("manning-grounds.xml", "iii.ii-p1"): (("This is life", "“This is life"),),
              ("manning-grounds.xml", "iii.iii-p1"): (("This is life", "“This is life"),),
              # Benson's Lourdes: the transcriber's note on a printed "pitiê".
              ("pg18729.txt", "p153"): (("[Transcriber's Note: original had \"pitiê\"]", ""),),
              # Rickaby's Moral Philosophy: Part III's first chapter, "OF DUTIES TO GOD." in
              # the contents, printed "OF" over it.
              ("pg8103.txt", "p454"): (("OF DUTIES OF GOD.", "OF DUTIES TO GOD."),),
              # The corrections Rickaby's Addenda et Corrigenda of 1918 make by page, which
              # the file's text does not carry (Carter, 6 Dec 2026): applied wherever the
              # words they name are found (`RICKABY_CORRECTED`). "Daring", the passion,
              # becomes "recklessness" throughout p. 43 and on p. 95. p. 347's names "one
              # of these prerogatives"; the text prints "those".
              ("pg8103.txt", "p182"): (("fear and daring about", "fear and recklessness about"),
                                       ("while daring goes up", "while recklessness goes up"),
                                       ("fear and daring, with", "fear and recklessness, with")),
              ("pg8103.txt", "p191"): (("or physical desires", "or psychical desires"),),
              ("pg8103.txt", "p249"): (("would be spoiled by", "would be spoilt by"),),
              ("pg8103.txt", "p259"): (("found its ways into", "found its way into"),),
              ("pg8103.txt", "p260"): (("to incite the said appetite in its irascible part not "
                                        "to shrink from danger",
                                        "to restrain the said appetite in its irascible part "
                                        "from shrinking from danger"),),
              ("pg8103.txt", "p283"): (("cases of the others,", "cases of the other,"),),
              ("pg8103.txt", "p287"): (("Fear and Daring", "Fear and Recklessness"),),
              ("pg8103.txt", "p301"): (('"neither morning star nor evening star is so beautiful."',
                                        '"neither evening star nor morning star is so wonderful."'),),
              ("pg8103.txt", "p520"): (("To this query suffice it for the present to reply, that "
                                        "God governs us for our good; and that capital punishment "
                                        "makes for the good of the community, but never suicide. "
                                        "(c. viii., s. viii., n. 7, p. 349.)",
                                        "The reply is, that God is never willing that man should "
                                        "do an inordinate act; but suicide is an inordinate act, "
                                        "as has been shown; capital punishment is not (c. viii. "
                                        "s. viii. n. 7, p. 349)."),),
              ("pg8103.txt", "p564"): (("The Month for March, 1883;", "P.M.E., pp. 215-233;"),),
              ("pg8103.txt", "p738"): ((": but the sum total of civil power is a constant "
                                        "quantity, the same for all States.", "."),),
              ("pg8103.txt", "p750"): (("7. The smallest State in the world is the little "
                                        "republic of Andorra in the Pyrenees. Though it be a "
                                        "paradox to say it, there is as much political power in "
                                        "Andorra as in Russia,--one and the same measure of it in "
                                        "every State. In every State there is power for civil good "
                                        "to the full height of the emergencies that may arise. The "
                                        "same emergencies may arise everywhere, and everywhere "
                                        "there is full power to see that the commonwealth take no "
                                        "harm by them. What a great empire can do for this "
                                        "purpose, e.g., proclaim martial law, search houses, lay "
                                        "an embargo on the means of transport, impress soldiers, "
                                        "the same can the tiniest commonwealth do in the like "
                                        "need. And the ordinary functions of government are the "
                                        "same in both.",
                                        "7. States are living organizations and grow, and their "
                                        "powers vary with the stage of their development."),),
              ("pg8103.txt", "p751"): (("This seems at variance with", "This brings us to consider"),),
              ("pg8103.txt", "p794"): (("one of those prerogatives the sum of which, as we have "
                                        "seen, is a constant quantity everywhere, (s. iv., n. 7, "
                                        "p. 322).", "of every polity even in the most infantine "
                                        "condition."),),
              # Campion's Ten Reasons: the transcriber's note inside the Latin word the
              # translation prints in brackets.
              ("pg13133.txt", "p392"): ((" {transcribers note: the Latin is interpolated "
                                         "into the translation here}", ""),),
              # Hopkins's St. Winefred's Well, No. 58 in the edition and in Bridges's notes
              # ("58. ST. WINEFRED."), is numbered 53 in the transcription.
              ("pg22403.txt", "p359"): (("53 St. Winefred's Well", "58 St. Winefred's Well"),),
              # No. 50's Latin title (Jeremiah 12:1, Vulgate; approved by Carter, 6 Dec 2026):
              # two words the page broke at a hyphen, which the transcription keeps.
              ("pg22403.txt", "p329"): (("verum-tamen", "verumtamen"),
                                        ("prospera-tur", "prosperatur")),
              # The editors' remarks Bernard's file prints in brackets or parentheses inside
              # the text: a cross-reference, three variant readings, a "[sic]" on the
              # print's misspelling, a gloss, an alternative rendering and "cited from
              # memory" after a reference, which stays (the remark on
              # Proverbs in Letter LX is
              # made a note, `_BERNARD_BRACKET_NOTES`). The translator's supplied words in
              # brackets stay.
              ("bernard-letters.xml", "v-p10"): (("), [see below, No. 9],", "),"),),
              ("bernard-letters.xml", "viii-p3"): ((" [otherwise, for us]", ""),),
              ("bernard-letters.xml", "xxvii-p20"): ((" [restrain]", ""),),
              ("bernard-letters.xml", "xix-p6"): (("(Is. ix. 16, cited from memory)",
                                                   "(Is. ix. 16)"),),
              ("bernard-letters.xml", "xlviii-p15"): ((
                  " (colloquia: otherwise counsels, consilia )", ""),),
              ("bernard-letters.xml", "xlviii-p3"): (("suprised [sic]", "surprised"),),
              ("bernard-letters.xml", "liv-p3"): ((" [i.e., the deprivation of pleasure]", ""),),
              ("bernard-letters.xml", "lxviii-p3"): ((" [ ventre : otherwise de vulva]", ""),),
              # Scudder's omission mark opening the excerpt of Catherine's letter of 15
              # February 1380 to Raimondo (the document's note says some are given in
              # part); the cleaner would read it as a paragraph running on.
              ("pg7403.txt", "p704"): (("... I was breathless", "I was breathless"),),
              # Meditation I § III's title; the file's own div title for it reads "so
              # long as we have Him within us".
              ("anselm-devotions.xml", "iii.iii.iii-p1"): (("so long as e we", "so long as we"),),
              # The Life's chapter XLI: an asterisk after "etc." that calls no note.
              ("suso-susolife.xml", "iii.xli-p4"): ((", etc. *", ", etc."),),
              # The Gutenberg file of Gerontius prints "§" as "ß" and "ï" as "Ô" (the
              # printed "§ 1" and "Kyrie eleïson").
              **{("pg48927.txt", f"p{k}"): ((f"ß{n}", f"§ {n}"), (f"ß {n}", f"§ {n}"))
                 for k, n in ((122, 1), (142, 2), (162, 3), (179, 4), (210, 5), (273, 6),
                              (288, 7))},
              ("pg48927.txt", "p126"): (("eleÔson", "eleïson"),),
              # Two of the Soul's speeches open on an ellipsis, which cleaning would
              # join to the line before; the same mark, as one character, stays.
              ("pg48927.txt", "p211"): (("... Hark", "… Hark"),),
              ("pg48927.txt", "p285"): (("... Praise", "… Praise"),),
              # A line number the file sets on a line of its own under the Psalm's
              # eighth verse.
              ("pg48927.txt", "p299"): (("Thy servants. 890", "Thy servants."),),
              # Letter V to Céline is dated 12 March 1889 (Carmel of Lisieux, LT 85); the
              # file prints 1899, two years after her death.
              ("therese-autobio.xml", "xxii.v-p1"): (("March 12, 1899.", "March 12, 1889."),),
              # The next paragraph opens with an omission mark, ". . . I must", which
              # cleaning would fold into the date's full stop across the paragraph break.
              ("therese-autobio.xml", "xxii.v-p2"): ((". . . I must", "… I must"),),
              # A Mystery's source line, as its neighbours print it ("Ibidem" with an l).
              ("ignatius-exercises.xml", "xviii.xxxvii-p1"): (("lbidem.", "Ibidem."),),
              # Part I ch. III § 2's title; the edition's contents prints "Mary, the hope
              # of sinners".
              ("pg72411.txt", "p287"): (("HAST THE HOPE OF SINNERS.",
                                          "MARY, THE HOPE OF SINNERS."),),
              # The Little Rosary of the Immaculate Mary's versicle and response print the
              # Latin after the English: the English stays (rule E).
              # Part I ch. II § 3's incipit prints its Latin before the English, as the
              # other incipits print it on a line of its own: the English stays (rule E).
              # The Treatise's salutation, printed in capitals as a printer's opening.
              ("hilton-treatise.xml", "iii.i-p2"): (("DEAR BROTHER IN CHRIST,",
                                                     "Dear Brother in Christ,"),),
              ("pg72411.txt", "p249"): (("Dulcedo:—Sweetness.", "Sweetness."),),
              ("pg72411.txt", "p1241"): ((": Ora pro nobis, Virgo immaculata;", ";"),),
              ("pg72411.txt", "p1242"): ((": Ut digni officiamur promissionibus Christi.",
                                          "."),),
              # The Grammar of Assent's "&c;" (ch. 4 § 1), which `common._strip_tags`
              # reads as an entity and blanks once the tree escapes its "&".
              ("pg34022.txt", "p111"): (("\u201cJustum et tenacem,\u201d nay",
                                         "\u201cJustum et tenacem,\u201d &c; nay"),),
              # The Development's Chapter VIII title, "OF" in the file's "THIRD NOTE Of";
              # and its second call of note 315:3, a line after the first (the note
              # stands once, at the first).
              ("pg35110.txt", "p979"): (("THIRD NOTE Of A", "THIRD NOTE OF A"),),
              ("pg35110.txt", "p865"): (("Anastasius,[315:3]", "Anastasius,"),),
              # The CCEL file's insertions in The Everlasting Man, none in the 1925 text:
              # a title ("[Manalive]"), a gloss ("[i.e. Jesus]"), a missing letter
              # ("journalist[s]") and, after Mantalini's "demd", "(sic) [damned? dimmed?]".
              ("chesterton-everlasting.xml", "iii-p2"): ((" [Manalive]", ""),),
              ("chesterton-everlasting.xml", "iii-p3"): (("journalist[s]", "journalists"),),
              ("chesterton-everlasting.xml", "iv.i-p7"): ((" (sic) [damned? dimmed?]", ""),),
              ("chesterton-everlasting.xml", "iv.i-p13"): ((" [i.e. Jesus]", ""),),
              # Four of its paragraphs end without the full stop the 1925 text prints.
              ("chesterton-everlasting.xml", "iv.v-p9"): (("death of God and the life of man",
                                                            "death of God and the life of man."),),
              ("chesterton-everlasting.xml", "iv.vii-p12"): (("gods to destroy", "gods to destroy."),),
              ("chesterton-everlasting.xml", "iv.viii-p7"): (("love of the natural",
                                                               "love of the natural."),),
              ("chesterton-everlasting.xml", "v.vii-p57"): (("clear as crystal", "clear as crystal."),)}
# Mullan's references to pages of his edition, in the files that print them: the
# edition's, not the text. In brackets ("They sent the Angel … (p. 133)."; "(P. 154)";
# "(p. 152); and it contains"), or after a comma ("the Particular Examen, p. 21, and";
# "Sins, pp. 37, 38; then"; "etc., p. 125. Let him").
_PAGE_REF = re.compile(r"\s*\([Pp]\. \d+\)(?:;\s*)?")
# One after a sentence's full stop, with a stop of its own ("different spirits. (P. 177).").
_PAGE_REF_AFTER_STOP = re.compile(r"(?<=[.!?])\s*\([Pp]\. \d+\)\.")
_PAGE_REF_AFTER_COMMA = re.compile(r",\s*pp?\. \d+(?:,\s*\d+)*(?=[.,;])")
_PAGE_REF_FILES = frozenset({"ignatius-exercises.xml"})
# Greek the transcriber wrote in Latin letters between plus signs ("+theotokos+",
# Development): the words stay, the signs go.
_PLUS_GREEK = re.compile(r"\+([^+\s][^+]{0,40}?)\+")
_PLUS_GREEK_FILES = frozenset({"pg35110.txt"})
# Newman's works, printed with no editor: every bracket in them is his own ("It made a
# great impression here [Oxford]"), so none is cut as an editor's.
_AUTHOR_BRACKET_FILES = frozenset({"pg22088.txt", "pg35110.txt", "pg24526.txt", "pg34022.txt"})


def without_page_refs(source_file: str, text: str) -> str:
    """`text` without the edition's page references, for a file that prints them (named
    as the checks name it, `../theologians/<file>`): "(p. 152); and it" reads "and it",
    "inclusive (p. 155); and in" reads "inclusive; and in", "Examen, p. 21, and" reads
    "Examen, and", "etc., p. 125. Let" reads "etc. Let"."""
    if source_file.removeprefix(f"../{SOURCE_DIR}/") not in _PAGE_REF_FILES:
        return text
    text = _PAGE_REF_AFTER_STOP.sub("", text)
    text = _PAGE_REF.sub(lambda m: "; " if m.start() and ";" in m.group() else "", text)
    text = _PAGE_REF_AFTER_COMMA.sub("", text)
    return text.replace("etc..", "etc.")


# A numbered step run on to the sentence before it with no space ("in the Presence of
# God.2. Humble yourself", the Devout Life's meditations VII to X): the space restored.
_GLUED_STEP = re.compile(r"([a-z][.!?”])(\d{1,2}\. [A-Z])")
# The files whose letters print their salutations in capitals and date a letter by a line
# holding only its year ("1889."), which `Editor` takes for a section number.
_LETTER_FILES = frozenset({"therese-autobio.xml"})
_YEAR_LINE = re.compile(r"\d{4}\.?")
# Works whose year line (Sister Songs' preface's "1895.", under Thompson's name) stays.
_YEAR_LINE_FILES = _LETTER_FILES | {"pg1731.txt"}
# A letter's salutation printed in capitals up to its ",—" ("MY DEAR LITTLE CÉLINE,—"):
# set in title case as a whole.
_SALUTATION = re.compile(r"^([A-ZÀ-ÖØ-Þ’'][A-ZÀ-ÖØ-Þ’' ]*[A-ZÀ-ÖØ-Þ]),—")
# A printer's opening: the paragraph's first word (after its number) in capitals, or the
# word after an opening "I" ("1. I HAVE known", III ch. ii).
_OPENING_CAPS = re.compile(r"^(\s*(?:\d+\.\s+)?)(I\s+)?([A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ’']+)(?![a-zß-ÿ])")


def _opening(m: re.Match) -> str:
    word = m.group(3).lower() if m.group(2) else m.group(3).capitalize()
    return m.group(1) + (m.group(2) or "") + word



# --------------------------------------------------------------------------- de Sales

# Introduction to the Devout Life (Rivingtons, 1876): the author's preface (i.i) and the
# chapters of Parts I to V (iii to vii). Left out: the title page (i), the contents (ii),
# the subject index (viii) and CCEL's indexes (ix). The chapter titles are `<h2>` lines,
# not paragraphs, so they are labels only.
_DEVOUT_PARTS = ("iii", "iv", "v", "vi", "vii")
_PART = re.compile(r"^PART ([IVX]+)\.")
_CHAPTER = re.compile(r"^(?:CHAPTER|Chapter)\s+([IVXLC]+)\.?\s*(.*?)[\s.]*$")


def _devout_chapters(root):
    out = [(None, _div(root, "i.i"), ChapterPlan(label="Preface"))]
    for part_id in _DEVOUT_PARTS:
        part = _div(root, part_id)
        book = f"Part {_PART.match(part.get('title') or '').group(1)}"
        # The part's own heading ("PART I. COUNSELS AND PRACTICES SUITABLE…", `<h1>`)
        # opens its first chapter, level 1.
        lead = ((_text(part.find("h1")).rstrip(), 1),)
        for k, ch in enumerate(_div2s(part)):
            m = _CHAPTER.match(" ".join((ch.get("title") or "").split()))
            if not m:
                raise ValueError(f"desales-devout_life.xml: unexpected chapter title "
                                 f"{ch.get('title')!r}")
            out.append((book, ch, ChapterPlan(label=f"Chapter {m.group(1)}. {m.group(2)}",
                                              headings=_meditation_headings(ch),
                                              lead=lead if k == 0 else ())))
    return out


def _meditation_headings(chapter) -> tuple[tuple[str, int, bool], ...]:
    """The headings of one of Part I's ten meditations (chapters ix to xviii): its subject
    ("Of Creation.") as the chapter's first paragraph, level 2 under the label ("First
    Meditation"), and its parts ("Preparation.", "Considerations.", "Affections and
    Resolutions.", "Conclusion.", "The Choice."), each a paragraph in italics only, level
    3. No other chapter prints a paragraph in italics only."""
    paras = [b for b in chapter if b.tag == "p" and _text(b)]
    parts = [b for b in paras if _italic_only(b)]
    if not parts:
        return ()
    subject = paras[0]
    if _italic_only(subject) or len(_text(subject)) > 80:
        raise ValueError(f"desales-devout_life.xml: meditation {chapter.get('id')!r} opens "
                         f"with no subject line")
    return ((subject.get("id"), 2, False),) + tuple((b.get("id"), 3, False) for b in parts)


def _italic_only(block) -> bool:
    kids = list(block)
    return (len(kids) == 1 and kids[0].tag == "i" and not (block.text or "").strip()
            and not (kids[0].tail or "").strip())


# Treatise on the Love of God (Mackey, about 1884; the TAN reprint of 1997): the author's
# dedicatory prayer (i.vii), his preface (i.viii) and the chapters of Books I to XII (ii
# to xiii). Left out: the cover, frontispiece, title page and TAN's dedication page (i.i to
# i.iv), Mackey's introduction (i.v), the contents (i.vi), TAN's list of its books
# (xiii.xiv), CCEL's indexes (xiv), and "THE END." after Book XII. A book's own text is
# its title only. Each chapter prints "CHAPTER N." (`<h3>`) and then its title as its
# first paragraph, which stays in the text as a marked heading.
_LOVE_BOOKS = ("ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii")
_LOVE_EDITOR_DIVS = frozenset({"xiii.xiv"})
_LOVE_TITLES = frozenset({"subhead", "subhead1", "smallhead"})
_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")


def _love_chapters(root):
    out = [(None, _div(root, "i.vii"), ChapterPlan(label="Dedicatory Prayer")),
           (None, _div(root, "i.viii"), ChapterPlan(label="Preface"))]
    for k, book_id in enumerate(_LOVE_BOOKS):
        book_div = _div(root, book_id)
        book = f"Book {_ROMAN[k]}"
        lead = ((_book_heading(book_div), 1),)
        for j, ch in enumerate(_div2s(book_div)):
            if ch.get("id") in _LOVE_EDITOR_DIVS:
                continue
            number = ch.find("h3")
            m = _CHAPTER.match(_text(number)) if number is not None else None
            first = next((b for b in ch if b.tag == "p" and _text(b)), None)
            if not m or first is None or first.get("class") not in _LOVE_TITLES:
                raise ValueError(f"desales-love.xml: chapter {ch.get('id')!r} prints no "
                                 f"number or title")
            # The label is the printed title (CCEL's typed div titles have slips: "Died by
            # and", "Signfied"); it repeats the title only when it holds it whole.
            title = smart_title_case(_text(first).upper()).rstrip(". ")
            full = f"Chapter {m.group(1)}. {title}"
            label = _clip(full)
            out.append((book, ch, ChapterPlan(label=label,
                                              headings=((first.get("id"), 1, label == full),),
                                              lead=lead if j == 0 else ())))
    return out


def _book_heading(book) -> str:
    """A Treatise book's own heading as printed over its first chapter, one line: "BOOK I.
    CONTAINING A PREPARATION FOR THE WHOLE TREATISE." The running title "THE LOVE OF
    GOD." over Book I is not part of it."""
    lines = [_text(c) for c in book if c.tag in ("h1", "h2", "h3", "p") and _text(c)]
    lines = [t for t in lines if t != "THE LOVE OF GOD."]
    return " ".join(lines)


_HEAD_TAGS = ("h1", "h2", "h3", "h4")


def _opening_heads(div, tags=_HEAD_TAGS) -> list[str]:
    """The heading lines over a div's text (not a closing line after it, "HERE ENDS …")."""
    heads = []
    for el in div:
        if el.tag in tags and _text(el):
            heads.append(_text(el))
        elif isinstance(el.tag, str) and (_text(el) or len(el)):
            break
    return heads


def _div2s(parent):
    return [d for d in parent if isinstance(d.tag, str) and d.tag == "div2"]


# --------------------------------------------------------------------------- Julian

# Revelations of Divine Love (Warrack, 1901): the 86 chapters, the first three before the
# sixteen Revelations (i), each Revelation a div (ii to xviii, with "Anent certain points
# in the foregoing fourteen Revelations", xvi). Left out: the scribe's postscript (xix,
# not Julian's) and CCEL's indexes (xx). Each chapter's number is its label; the quoted
# subtitle under it (`<h3>`, "I saw . . . as it were in the time of His Passion") is
# Warrack's choice of Julian's words, standing in for the Sloane MS's chapter titles, so
# it is neither label nor text. A Revelation's heading names the label's book.
# Chapter numbers the file misprints, by div id, with the evidence: LXXXII is typed
# "LXXII" in its title and heading; it stands between LXXXI and LXXXIII.
_JULIAN_NUMBER_FIXES = {"xviii.xvi": "LXXXII"}
_JULIAN_PARTS = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii",
                 "xiii", "xiv", "xv", "xvi", "xvii", "xviii")


def _julian_chapters(root):
    out = []
    for part_id in _JULIAN_PARTS:
        part = _div(root, part_id)
        title = " ".join((part.get("title") or "").split())
        book = None if part_id == "i" else smart_title_case(title)
        for ch in _div2s(part):
            m = _CHAPTER.match(" ".join((ch.get("title") or "").split()))
            if not m:
                raise ValueError(f"julian-revelations.xml: unexpected chapter title "
                                 f"{ch.get('title')!r}")
            number = _JULIAN_NUMBER_FIXES.get(ch.get("id"), m.group(1))
            out.append((book, ch, ChapterPlan(label=f"Chapter {number}")))
    return out


# --------------------------------------------------------------------------- Thérèse

# The Story of a Soul (Taylor, 1912): the eleven chapters of the autobiography (ix to
# xix), the Counsels and Reminiscences (xxi; her sayings as her novices recorded them),
# her letters (xxii to xxviii) and her prayers (xxix). Left out: the electronic edition's
# note, title pages, contents and dedication (i to v, viii), Cardinal Bourne's preface
# (vi), the editors' prologue and epilogue on her family and death (vii, xx), the motto
# (xxx, a line of St John of the Cross), the table of her "days of grace" (xxxi), the
# poems (xxxii: Susan L. Emery's translation, not Taylor's, which the rights row does not
# cover) and CCEL's indexes. Chapter and letter titles are the edition's (`<h1>`-`<h3>`),
# so they are labels; each prayer's own title ("PRAYER TO OBTAIN HUMILITY") also opens
# its text, as printed, marked level 1 (not "VARIOUS PRAYERS", a group's).
_STORY = ("ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix")
_LETTERS = ("xxii", "xxiii", "xxiv", "xxv", "xxvi", "xxvii", "xxviii")
# The quotations she set over two of her Various Prayers (John 16:23, and words of Sister
# Mary of St Peter): epigraphs, marked, each kept with the prayer it opens.
_THERESE_EPIGRAPHS = {"xxix.iv": (("xxix.iv-p1", None, False), ("xxix.iv-p3", None, False)),
                      # The Joan of Arc prayer's title runs on under "PRAYER" in italics,
                      # as in the French ("Inspired by the sight of a statue …").
                      "xxix.vii": (("xxix.vii-p1", 2, False),)}
# "VARIOUS PRAYERS" names a group of two prayers, not a prayer: a label only.
_PRAYER_GROUPS = frozenset({"xxix.iv"})
# "CHAPTER I - EARLIEST MEMORIES"
_STORY_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+) - (.+)$")
# A letter div's title: its number, then perhaps a caption and a date ("II (Written
# during her retreat before receiving the habit.) January 8, 1889.").
_LETTER_TITLE = re.compile(r"^([IVXL]+)\b\s*(?:\([^)]*\)\s*)?(.*?)\.?$")


def _therese_chapters(root):
    out = []
    for cid in _STORY:
        ch = _div(root, cid)
        m = _STORY_CHAPTER.match(" ".join((ch.get("title") or "").split()))
        if not m:
            raise ValueError(f"therese-autobio.xml: unexpected chapter title "
                             f"{ch.get('title')!r}")
        out.append((None, ch, ChapterPlan(
            label=f"Chapter {m.group(1)}. {_title(m.group(2))}")))
    out.append((None, _div(root, "xxi"), ChapterPlan(label="Counsels and Reminiscences")))
    for lid in _LETTERS:
        section = _div(root, lid)
        heads = [_text(h) for h in section if h.tag in ("h1", "h2", "h3") and _text(h)]
        book = _title(_letters_heading(heads, section.get("title")))
        letters = _div2s(section)
        if not letters:                       # one letter, the section itself
            out.append((None, section, ChapterPlan(label=book)))
            continue
        for letter in letters:
            # The printed heading ("I February 21, 1888."), which carries the date the
            # div's title leaves out.
            head = letter.find("h2")
            m = _LETTER_TITLE.match(_text(head) if head is not None else
                                    " ".join((letter.get("title") or "").split()))
            date = m.group(2).strip(" .")
            out.append((book, letter, ChapterPlan(
                label=f"Letter {m.group(1)}" + (f", {date}" if date else ""))))
    for prayer in _div2s(_div(root, "xxix")):
        title = " ".join((prayer.get("title") or "").split())
        out.append(("Prayers", prayer, ChapterPlan(
            label=_title(title), headings=_THERESE_EPIGRAPHS.get(prayer.get("id"), ()),
            lead=() if prayer.get("id") in _PRAYER_GROUPS
            else ((_text(prayer.find("h2")), 1, True),))))
    return out


def _title(text: str) -> str:
    """A heading printed in capitals, or partly so ("GUÉRIN (MADAME LA NÉELE)"), in title
    case, a word after "(" capitalized."""
    out = smart_title_case(text.upper())
    return re.sub(r"\((\w)", lambda m: "(" + m.group(1).upper(), out)


def _letters_heading(heads: list[str], title: str | None) -> str:
    """A letter section's name: its own heading line naming the recipient ("LETTERS OF
    SOEUR THÉRÈSE TO HER SISTER CÉLINE"), shortened to "Letters to …", else the div's
    title."""
    named = [h for h in heads if " TO " in h.upper()] or [title or ""]
    text = named[-1]
    i = text.upper().find(" TO ")
    return "Letters" + text[i:] if text.upper().startswith("LETTERS") else text


# The Poems (Susan L. Emery, 1907): her five parts' poems (vi to x), the eight in honour of
# Joan of Arc (x.vi) named as a group. Left out: the title page, dedication, contents,
# index of dates and Emery's introduction (i to v), her note on the metres of the Eternal
# Canticle and the French editors' line on the stanza Thérèse drew (`_POEM_EDITORS`), the
# stanza numbers and printers' rules. A poem's own title is its label; a subtitle or a
# speaker's name inside it is a level-2 heading, and what it sets over its verse (a
# quotation, a dedication) an epigraph. `_POEM_FIXES` are CCEL's misreadings, read against
# the print (Internet Archive `poemsofsrteresac00thrs`), by the id of the line.
_POEM_PARTS = ("vi", "vii", "viii", "ix", "x")
_JOAN = "x.vi"
_POEM_EDITORS = ("Note. —", "The following was the stanza that was drawn")
_POEM_HEAD = "poem-head"
# What opens The Little Divine Beggar of Christmas is her stage direction.
_POEM_DIRECTIONS = frozenset({"x.iv"})
# Apostrophes CCEL's curling opened ("‘tis"), and a stop set off by a space.
_POEM_APOSTROPHE = re.compile(r"‘(?=(?:tis|twas|twill|twere|mid|midst|neath|mongst|gainst|gan)\b)",
                              re.IGNORECASE)
_POEM_SPACED_STOP = re.compile(r"(?<=\w)\s+([?!:;])")
_POEM_LABELS = {"‘Thou Hast Broken My Bonds O Lord.’": "Thou Hast Broken My Bonds, O Lord",
                "Why I Love Thee Mary.": "Why I Love Thee, Mary",
                "Prayer of a Child of a Saint.": "Prayer of the Child of a Saint",
                "Bird Cage of the Infant Jesus.": "The Bird Cage of the Infant Jesus",
                "To the Venerable Teophane Venard, Martyred.":
                    "To the Venerable Theophane Venard, Martyred"}
_POEM_FIXES = {
    "vi.ii-p2.10": ("dwelling above", "dwelling blest"), "vi.ii-p2.22": ("always", "alway"),
    "vi.ii-p2.51": ("An never", "And never"), "vi.ii-p2.55": ("has given", "have given"),
    "vi.ii-p2.151": ("will be", "shall be"), "vi.iii-p0.5": ("the start", "the star"),
    "vi.iii-p0.6": ("They countenance", "Thy countenance"), "vi.iii-p0.7": ("for me", "to me"),
    "vi.iii-p0.29": ("the divinest", "divinest"), "vi.v-p2.249": ("always", "alway"),
    "vi.v-p2.325": ("morel", "more!"),
    "vii.i-p1.12": ("cast", "east"),
    "vii.iii-p0.49": ("fail", "fall"), "vii.iii-p0.84": ("Ioved", "loved"),
    "vii.iv-p0.141": ("notthose", "not those"), "vii.iv-p0.173": ("lie wrought", "He wrought"),
    "vii.ii-p0.2": ("APOSTLE’S", "APOSTLES"), "viii.ii-p2.97": ("that it place", "that a place"),
    "ix.i-p3": ("20,1894", "20, 1894"),
    "ix.ii-p2.76": ("dose", "close"), "ix.iii-p2": ("amorus", "amorous"),
    "ix.iii-p2.52": (", ah, prove,", "."), "ix.iii-p2.94": ("Thefairest", "The fairest"),
    "ix.iii-p3.50": ("the dear", "the clear"), "ix.iii-p3.131": ("tire", "fire"),
    "x.ii-p1.9": ("wail", "wall"), "x.ii-p1.26": ("Theardent", "The ardent"),
    "x.iii-p0.25": ("Flee, from", "Flees from"),
    "x.iii-p0.114": ("openstand", "open stand,"), "x.iv-p1.31": ("Andall", "And all"),
    "x.v-p0.17": ("fies", "lies"), "x.v-p0.146": ("biest piace", "blest place"),
    "x.v-p3.21": ("attar", "altar"),
    "x.vi.iv-p0.30": ("JEANE", "JEANNE"), "x.vi.v-p0.13": ("Even in", "Ever in"),
    "x.vi.viii-p0.86": ("afid", "and"),
    # Quotation marks CCEL dropped or turned.
    "vi.ii-p2.13": ("love.", "love.”"), "vi.vi-p0.28": ("O brilliant", "“O brilliant"),
    "vi.viii-p0.51": ("alway!", "alway!”"), "vii.i-p1.42": ("Lamb “", "Lamb”"),
    "vii.iv-p0.124": ("eyes?", "eyes?”"), "viii.ii-p2": ("Happy", "“Happy"),
    "viii.iii-p4.6": ("friend! “", "friend!” "), "viii.iii-p4.42": ("Oh!", "“Oh!"),
    "viii.iii-p4.65": ("to-day’", "to-day!”"), "ix.iii-p2.55": ("Alway!", "Alway!”"),
    "x.vi.i-p0.89": ("God!", "God!”"),
    "vi.v-p2.225": ("cry: ” Soon", "cry: “Soon"), "vi.v-p2.226": ("praised! “", "praised!”"),
    # Words and marks the scan's lines and page images settle (28 Dec 2026).
    "vi.i-p0.8": ("Lord, to-day.", "Lord, to-day!"), "vi.ii-p2.74": ("beloved", "belovèd"),
    "vi.iii-p0.14": ("heart.", "heart!"), "vi.v-p2.98": ("Truth the", "Truth, the"),
    "vi.v-p2.295": ("my, heart", "my heart"), "vi.v-p2.317": ("seems’t", "seem’st"),
    "vi.vi-p0.37": ("else my", "else! my"), "vi.vi-p0.43": ("makest Thy", "makest now Thy"),
    "vi.vi-p0.45": ("heav’nly", "heavenly"), "vi.vii-p0.18": ("come I", "come!"),
    "vi.ix-p0.8": ("aspire — ,", "aspire;"), "vi.xiv-p0.18": ("to-day", "to-day;"),
    "vi.xv-p2.1": ("vi. II", "vi. 11"), "vi.xv-p2.21": ("power", "power."),
    "vi.xvi-p0.13": ("is,", "is;"), "vi.xvii-p0.15": ("great", "great;"),
    "vi.xvii-p0.16": ("sought", "sought,"), "vi.xvii-p0.17": ("wait", "wait."),
    "vi.xix-p2.10": ("found", "found;"),
    "vii.i-p1.45": ("Son, all, then", "Son, — ah, then"), "vii.iii-p0.59": ("enclothed", "enclothèd"),
    "vii.iv-p0.20": ("am 1.", "am I."), "viii.iii-p4.43": ("Cecile", "Cécile"),
    "viii.v-p0.53": ("below;", "below!"),
    "ix.ii-p2.10": ("in Heaven", "In Heaven"), "ix.ii-p2.18": ("the band", "the hand"),
    "ix.iii-p2.10": ("utterly", "utterly,"), "ix.iii-p2.112": ("And. in", "And, in"),
    "x.i-p0.40": ("thee", "thee;"), "x.i-p0.45": ("pain", "pain,"), "x.i-p0.54": ("years", "years,"),
    "x.i-p0.78": ("arms", "arms,"), "x.i-p0.88": ("rare", "rare;"), "x.i-p0.99": ("bring", "bring,"),
    "x.iii-p0.65": ("looked. the", "looked the"), "x.iii-p0.88": ("night", "night."),
    "x.iii-p0.108": ("done", "done."), "x.iii-p0.113": ("alight", "alight;"),
    "x.iv-p2.24": ("beggar He", "beggar He!"), "x.iv-p2.118": ("above", "above."),
    "x.iv-p2.119": ("Noël Noël", "Noël! Noël!"),
    "x.iv-p3.19": ("we how", "see how"), "x.v-p4.12": ("Ecstasy", "Ecstasy."),
    "x.v-p4.28": ("sword", "sword!"), "x.v-p5": ("1894 —", "1894."),
    "x.vi.i-p0.22": ("stream", "stream,"),
    "x.vi.i-p0.137": ("car.", "ear."), "x.vi.iv-p0.34": ("view", "view."),
    "x.vi.viii-p0.64": ("Glorious’", "Glorious!"),
}
# Where a page turn hid or made a stanza break, by the stanza's first line: the poem's own
# measure and the print settle them. Then two lines CCEL ran together or cut, and three
# speakers' lines it set as verse.
_POEM_JOINS = frozenset({
    "vi.xv-p2.23", "vii.iv-p0.222", "viii.v-p0.29", "viii.v-p0.66", "ix.i-p1.31", "ix.i-p2.21",
    "ix.ii-p2.58", "x.i-p0.32", "x.ii-p1.25", "x.iii-p0.35", "x.iv-p2.26", "x.iv-p2.100",
    "x.v-p0.72", "x.vi.iii-p0.27"})
_POEM_BREAKS = frozenset({
    "vi.iv-p2.22", "vi.vii-p0.32", "vi.xiv-p0.31", "vi.xv-p2.60", "vii.iv-p0.13", "vii.iv-p0.219",
    "viii.iii-p3.24", "x.v-p0.146"})
_POEM_CUT_LINE = ("viii.ii-p2.87", "Earth’s")
_POEM_RUN_ON = "vi.iv-p2.24"
_POEM_SPEAKERS = frozenset({"x.v-p4.57", "x.vi.i-p0.170"})


def _flat(elem):
    """A poem's blocks in order, out of the `<div>`s that set them in columns."""
    for child in elem:
        if child.tag == "div":
            yield from _flat(child)
        elif isinstance(child.tag, str):
            yield child


def _stanzas(blocks):
    """The blocks with their stanzas as the print divides them (`_POEM_JOINS` and the rest)."""
    out = []
    for block in blocks:
        if block.tag != "verse":
            out.append(block)
            continue
        fresh = True
        for line in list(block):
            key = line.get("id")
            if key == _POEM_RUN_ON:
                last = out[-1][-1]
                last.text = f"{(last.text or '').rstrip()} {(line.text or '').strip()}"
                continue
            if key in _POEM_SPEAKERS:
                line.tag = "p"
                line.set("class", _POEM_HEAD)
                out.append(line)
                fresh = True
                continue
            if key in _POEM_JOINS:
                fresh = False
            if fresh or key in _POEM_BREAKS:
                out.append(Element("verse", {"id": block.get("id") if fresh else key}))
                fresh = False
            out[-1].append(line)
            if key == _POEM_CUT_LINE[0]:
                head, word, rest = line.text.partition(_POEM_CUT_LINE[1])
                line.text = head.rstrip()
                second = Element("l", {"id": f"{key}b"})
                second.text = word + rest
                out[-1].append(second)
    return out


def _poem(div) -> tuple[tuple[str, int | None, bool], ...]:
    """Set one poem's div as a chapter, in place; its headings."""
    blocks, marks, begun, titled = [], [], False, False
    for block in _stanzas(_flat(div)):
        text = _text(block)
        if block.tag == "p" and block.get("class") == _POEM_HEAD:
            marks.append((block.get("id"), 2, False))
        elif block.tag in _HEAD_TAGS:
            numeral = re.fullmatch(r"(?:\d+|[IVXL]+)\.?", text)
            title = block.tag == "h2" and not numeral or (
                block.tag == "h3" and not titled and div.get("id") == "x.vi.i" and not numeral)
            if title or numeral or not text:
                titled = titled or bool(title)
                continue
            block.tag = "p"
            block.set("class", _POEM_HEAD)
            marks.append((block.get("id"), 2, False))
        elif block.tag == "verse":
            begun = True
        elif not text or _SEPARATOR.fullmatch(text) or text.startswith(_POEM_EDITORS):
            continue
        elif not begun and text.isupper():        # "WRITTEN FOR A NOVICE."
            block.set("class", _POEM_HEAD)
            marks.append((block.get("id"), 2, False))
        elif not begun and div.get("id") not in _POEM_DIRECTIONS:
            marks.append((block.get("id"), None, False))
        blocks.append(block)
    for child in list(div):
        div.remove(child)
    div.extend(blocks)
    return tuple(marks)


def _poem_chapters(root):
    fixes = dict(_POEM_FIXES)
    for elem in root.iter():
        if elem.tag == "i" and re.match(r"\w", elem.tail or ""):
            elem.tail = f" {elem.tail}"           # CCEL drops the space after italics
        for k in ("text", "tail"):
            if (value := getattr(elem, k)) and isinstance(elem.tag, str):
                value = _POEM_APOSTROPHE.sub("’", value.replace("\u00ad", ""))
                value = value.replace("Noel", "Noël")
                value = _POEM_SPACED_STOP.sub(r"\1", value)
                setattr(elem, k, re.sub(r"“\s+(?=\w)", "“", value))
        if elem.get("id") in fixes:
            printed, read = fixes.pop(elem.get("id"))
            pattern = re.compile(r"\s+".join(map(re.escape, printed.split())))
            at = next(((e, k) for e in elem.iter() for k in ("text", "tail")
                       if (e is not elem or k == "text") and pattern.search(getattr(e, k) or "")),
                      None)
            if at is None:
                raise ValueError(f"therese-poems.xml: {elem.get('id')} lacks {printed!r}")
            setattr(*at, pattern.sub(read, getattr(*at), count=1))
    if fixes:
        raise ValueError(f"therese-poems.xml: no lines {sorted(fixes)}")
    out = []
    for part in _POEM_PARTS:
        for poem in _div2s(_div(root, part)):
            joan = poem.get("id") == _JOAN
            for div in ([d for d in poem if d.tag == "div3"] if joan else [poem]):
                title = " ".join((div.get("title") or "").split())
                label = _POEM_LABELS.get(title, title.rstrip("."))
                out.append(("Poems in Honor of Jeanne D’Arc" if joan else None, div,
                            ChapterPlan(label=label, any_length=True, headings=_poem(div))))
    return out


# --------------------------------------------------------------------------- Ignatius

# The Spiritual Exercises (Mullan, 1914): the Annotations (ix), the work's own title over
# its Presupposition (x, xi), the four Weeks (xii to xv), the Contemplation to Gain Love
# (xvi), the Three Methods of Prayer (xvii), the Mysteries of the Life of Christ (xviii)
# and the Rules (xix). Left out: the title pages (i, viii), the approbations of the Latin
# texts and Paul III's brief (ii, iii), Mullan's preface and general note (iv, vi), the
# contents (v), Father Diertins's prayer (vii), the general index (xx) and CCEL's indexes.
# The headlines are the Manuscript's (Mullan supplied the few it lacks, his general note
# says), so each stays in the text, marked: a section's ("FIRST WEEK") over its first
# chapter and a chapter's own at level 1, one inside a chapter at level 2. The file sets
# one printed heading over several `<h2>`/`<h3>` lines ("THE FIRST DAY AND FIRST
# CONTEMPLATION / IT IS ON / THE INCARNATION / …"), so each run of heading lines is one
# heading; a title line with smaller lines under it ("FIRST EXERCISE" over "IT IS A
# MEDITATION …") is a title and a level-2 subtitle.
_EXERCISES = ("ix", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix")
_EXERCISES_TITLE = "x"                    # the work's title, over the Presupposition
# The class of the paragraph a run of heading lines becomes; with the file's subtitle
# paragraphs ("IT IS A MEDITATION ON THE SINS …"), titles printed in capitals.
_HEAD_CLASS = "heading-run"
_EXERCISES_TITLES = frozenset({_HEAD_CLASS, "subtitle"})
# Labels the div titles cut short ("THE SAME FOURTH DAY LET MEDITATION BE MADE ON").
_EXERCISES_LABELS = {"xiii.v": "The Fourth Day. Two Standards",
                     "xiii.vi": "The Fourth Day. Three Pairs of Men",
                     # The Ninth Apparition is printed inside the Eighth's div.
                     "xviii.xlv": "Of the Eighth and Ninth Apparitions"}
# A subtitle paragraph that is no heading: a Mystery's source line ("Ibidem.").
_EXERCISES_NOT_SUBTITLES = frozenset({"xviii.xxxvii-p1"})


def _heading_runs(div) -> list[tuple[Element, int, bool]]:
    """Replace each run of the div's own heading lines (`<h1>`-`<h4>`, the empty
    paragraphs between them passed over) with one paragraph of class `_HEAD_CLASS`, and
    return those paragraphs as (paragraph, level, opens the chapter): a run before any
    text opens it, level 1; a run after text is level 2. An opening run whose title line
    (`<h1>`, `<h2>`) has smaller lines under it is split there, the rest a subtitle."""
    out, seen_text, k = [], False, 0
    while k < len(div):
        kid = div[k]
        if kid.tag not in _HEAD_TAGS:
            seen_text = seen_text or (kid.tag == "p" and bool(_text(kid)))
            k += 1
            continue
        j = k
        while j < len(div) and (div[j].tag in _HEAD_TAGS
                                or div[j].tag == "p" and not _text(div[j])):
            j += 1
        run = [h for h in div[k:j] if h.tag in _HEAD_TAGS and _text(h)]
        groups = [run] if run else []
        if not seen_text and len(run) > 1 and run[0].tag in ("h1", "h2") \
                and run[1].tag not in ("h1", "h2"):
            groups = [run[:1], run[1:]]
        for h in [h for h in div[k:j] if h.tag in _HEAD_TAGS]:
            div.remove(h)
        for n, group in enumerate(groups):
            para = Element("p", {"id": group[0].get("id"), "class": _HEAD_CLASS})
            para.text = " ".join(_text(h) for h in group)
            div.insert(k + n, para)
            out.append((para, 2 if seen_text or n else 1, not seen_text))
        k += len(groups)
    return out


def _exercises_chapters(root):
    out, pending = [], []
    title = _div(root, _EXERCISES_TITLE)
    for part_id in _EXERCISES:
        if part_id == "xi":
            pending.append((" ".join(_text(h) for h in title
                                     if h.tag in _HEAD_TAGS and _text(h)), 1))
        _ignatius_walk(_div(root, part_id), None, None, out, pending)
    return out


def _ignatius_walk(div, book: str | None, prefix: str | None, out: list,
                   pending: list) -> None:
    """Add `div` as a chapter if it holds text of its own, then its child divs. A
    top-level div names its children's book ("First Week"); a div below a book prefixes
    its children's labels ("First Method. I. The Ten Commandments"). A div holding only
    headings passes them, as leads, to the first chapter after it."""
    runs = _heading_runs(div)
    title = " ".join((div.get("title") or "").split())
    label = _EXERCISES_LABELS.get(div.get("id")) or (
        _MINOR_WORDS.sub(lambda m: m.group().lower(), _title(title)) if title.isupper()
        else title)                                         # "I. The Ten Commandments"
    if prefix:
        label = f"{prefix}. {label}"
    own = [p for p in div if p.tag == "p" and p.get("class") != _HEAD_CLASS and _text(p)]
    if own:
        heads = [(p.get("id"), level, opens and level == 1
                  and headings.normalized(_text(p)) == headings.normalized(label))
                 for p, level, opens in runs]
        heads += [(p.get("id"), 2, False) for p in own if p.get("class") == "subtitle"
                  and p.get("id") not in _EXERCISES_NOT_SUBTITLES]
        order = {p.get("id"): n for n, p in enumerate(div) if p.tag == "p"}
        out.append((book, div, ChapterPlan(
            label=label, headings=tuple(sorted(heads, key=lambda h: order[h[0]])),
            lead=tuple(pending))))
        pending.clear()
    else:
        pending.extend((_text(p), level) for p, level, _ in runs)
    for child in div:
        if isinstance(child.tag, str) and child.tag.startswith("div"):
            if book is None:
                _ignatius_walk(child, label, None, out, pending)
            else:
                _ignatius_walk(child, book, label, out, pending)


# The Autobiography (O'Conor, 1900): the account Ignatius dictated to Luis Gonçalves da
# Câmara ("Father Louis Gonzalez"), with da Câmara's own preface (iv, "Preface of the
# Writer"). Left out: the title page and images (i, ii), O'Conor's preface (iii) and
# appendix on Jesuit education (xiii), his caption over da Câmara's preface, and CCEL's
# indexes. The eight chapters and their summaries ("HIS MILITARY LIFE—HE IS WOUNDED …",
# `chapterHead`) are O'Conor's division of a text that has none, so they are labels only,
# as are his titles over the first chapter.
_AUTOBIOGRAPHY = ("v", "vi", "vii", "viii", "ix", "x", "xi", "xii")
_CHAPTER_NUMBER = re.compile(r"^CHAPTER ([IVXL]+)$")
# Short words the title case capitalizes inside a summary ("Wounded At the Siege").
_MINOR_WORDS = re.compile(r"(?<![.:]\s)(?<=\s)(?:At|As|Into)(?=\s)")


def _autobiography_chapters(root):
    out = [(None, _div(root, "iv"), ChapterPlan(label="Preface of the Writer"))]
    for cid in _AUTOBIOGRAPHY:
        ch = _div(root, cid)
        number = next((m.group(1) for h in ch if h.tag == "h2"
                       for m in [_CHAPTER_NUMBER.match(_text(h))] if m), None)
        summary = next((_text(p) for p in ch if p.get("class") == "chapterHead"), None)
        if not number or not summary:
            raise ValueError(f"ignatius-autobiography.xml: chapter {cid!r} has no number "
                             f"or summary")
        # As many of the summary's phrases as fit a label, whole (as the Life's label
        # takes its argument's first sentence).
        label = f"Chapter {number}."
        for k, part in enumerate(summary.rstrip(". ").split("—")):
            phrase = _MINOR_WORDS.sub(lambda m: m.group().lower(), _title(part))
            longer = label + (" " if k == 0 else "—") + phrase
            if k and len(longer) > LABEL_MAX_CHARS:
                break
            label = longer
        out.append((None, ch, ChapterPlan(label=label)))
    return out

# --------------------------------------------------------------------------- Gutenberg text

# A Gutenberg work is one div of paragraphs (`ingest.gutenberg_text`), which its plan
# cuts into chapter divs at the work's own headings. A heading paragraph (printed in
# capitals, set in italics throughout, or a title line `headings.looks_like_heading`
# takes for one) stays in the text, marked: before the chapter's first text, the
# chapter's own title and any line in capitals at level 1 (with `chapter_title` where
# the label repeats it); otherwise level 2.
_ORDINALS = ("FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH",
             "NINTH", "TENTH", "ELEVENTH", "TWELFTH", "THIRTEENTH", "FOURTEENTH",
             "FIFTEENTH")
_ORDINAL = "|".join(_ORDINALS)
_HEADING_CLASS = "heading"
_TITLE_LINE_MAX = 80
# A prayer's title line ("Prayer of St. Ephrem."), a heading though it ends in a stop.
_TITLE_LINE = re.compile(rf"^Prayer (?:of|to) .{{3,{_TITLE_LINE_MAX - 10}}}$")


# Paragraphs of a Gutenberg text that are the edition's, not the work's, as ranges by the
# paragraphs that open and end them (end not included): the title page, approbation and
# publishers' or editor's preface before the work's first line, contents, indexes, the
# transcribers' notes and what follows the work (an appendix of other authors, a
# publisher's list). Two of the Apologia's ranges are Newman's but no running text:
# Note D's calendar and chronological list of English saints (tables, whose lines a
# paragraph would run together) and the Supplemental Matter (mostly others' letters
# and lists). The plans and the checks' extractor (`checks.source_text.gutenberg_units`)
# both read them.
TEXT_APPARATUS = {
    "pg72411.txt": ((None, "PROTEST OF THE AUTHOR."),
                    ("CONTENTS.", "PETITION OF THE AUTHOR TO JESUS AND MARY.")),
    "pg13871.txt": ((None, "CONVERSATIONS."),),
    "pg22088.txt": ((None, "PREFACE."), ("CONTENTS.", "MY RELIGIOUS OPINIONS."),
                    ("CALENDAR OF ENGLISH SAINTS.", "NOTE E. ON PAGE 227."),
                    ("SUPPLEMENTAL MATTER.", None)),
    "pg35110.txt": ((None, "TO THE"),
                    ("CONTENTS.", ("PART I.", "DOCTRINAL DEVELOPMENTS VIEWED IN THEMSELVES.")),
                    ("TRANSCRIBER'S NOTES:", None)),
    "pg24526.txt": ((None, "PREFACE."), ("INDEX.", None)),
    "pg34022.txt": ((None, "PART I. ASSENT AND APPREHENSION."),),
    "pg52057.txt": ((None, "Book First."), ("APPENDIX.", None)),
    "pg73661.txt": ((None, "1."), ("LIVE JESUS!", None)),
    "pg63084.txt": ((None, "Chapter I The Problem of St. Francis"),
                    ("HODDER AND STOUGHTON'S PEOPLE'S LIBRARY", None)),
    "pg76305.txt": ((None, "CHAPTER I"), ("Transcriber’s Notes", None)),
    "pg7403.txt": ((None, "TO MONNA ALESSA DEI SARACINI"),),
    # Historical Sketches I, of which the Turks are built: the title page, dedication and
    # the work's own title lines; its contents; its chronological tables, to where the
    # reading stops.
    # Benson's Paradoxes: the producer's line and the title; the preface's note on its
    # italics (the build keeps none); the contents and the repeated title before
    # "INTRODUCTORY"; and Project Gutenberg's closing line. The byline opens the preface.
    "pg16309.txt": ((None, "BY ROBERT HUGH BENSON"),
                    ("Italics have been used for all quotations, whether verbal or "
                     "substantial, from Holy Scripture and other literature_.",
                     "ROBERT HUGH BENSON HARE STREET HOUSE, BUNTINGFORD EASTER, 1913"),
                    ("CONTENTS", "INTRODUCTORY"),
                    ("End of Project Gutenberg's Paradoxes of Catholicism, by Robert Hugh "
                     "Benson", None)),
    "pg18729.txt": ((None, "PREFACE."), ("LIST OF ILLUSTRATIONS.", "I.")),
    "pg27435.txt": ((None, "PREFACE TO THE ELEVENTH EDITION."), ("INDEX.", None)),
    "pg8103.txt": ((None, "PREFACE (1905)."), ("CONTENTS.", "ADDENDA ET CORRIGENDA"),
                   ("MORAL PHILOSOPHY.", "PART I. ETHICS."), ("INDEX", None)),
    # Balmes's Fundamental Philosophy, a volume each: the title page, the contents and
    # O. A. Brownson's introduction before Book First (Book Fourth), whose heading and
    # subject stand over the book's title, repeated; the close of the volume and the
    # transcriber's notes.
    "pg48149.txt": ((None, ("BOOK FIRST.", "ON CERTAINTY.", "FUNDAMENTAL PHILOSOPHY.")),
                    ("END OF VOL. I.", None)),
    "pg49244.txt": ((None, ("BOOK FOURTH.", "ON IDEAS.", "FUNDAMENTAL PHILOSOPHY.")),
                    ("THE END.", None)),
    "pg8442.txt": ((None, "INTRODUCTION THE CATHOLIC CONSCIENCE OF HISTORY"),
                   # The book's title repeated over Chapter I.
                   ("EUROPE AND THE FAITH", "I WHAT WAS THE ROMAN EMPIRE?")),
    "pg13133.txt": ((None, "PREFACE."), ("THE END.", None)),
    "pg78085.txt": ((None, "EDITOR’S PREFACE"),
                    # The title over Chapter I, and Chapter IV's diagram of the arguments.
                    ("THE CATHOLIC CHURCH AND HISTORY", "I"),
                    ("⎧…", "We begin by defining what we mean by the words “the Church,” or "
                           "that body of pronouncement by the Church which we call “the "
                           "Faith.”")),
    "pg34855.txt": ((None, "PREFACE"), ("TABLE OF CONTENTS", "GOD'S PRESENCE")),
    "pg21859.txt": ((None, "PREFATORY NOTICE."),
                    ("THE TURKS.", ("I.", "THE MOTHER COUNTRY OF THE TURKS.")),
                    ("CHRONOLOGICAL TABLES.", None)),
    # Bevan's Matelda (1896): her own chapters around Mechthild's, which are kept: the
    # Gleanings, the run from "The Labour of the Lord" to "Something of Paradise", and the
    # Last Poem. The rest is Bevan's: her introduction to the Gleanings, her two paragraphs
    # summing up the parable of Love's handmaidens, and from her account of Mechthild's
    # death after the Last Poem to the end.
    "pg35811.txt": ((None, "How God is to be Praised for Eight Things."),
                    ("Matilda's Faith.", "The Labour of the Lord."),
                    ("The parable proceeds to relate the service of each handmaiden…",
                     "Four Things that Belong to Faith."),
                    ("The End of the Journey.", "The Last Poem."),
                    ("How did Matilda die? We know no more.…", None)),
    # Egan's 1903 edition: his front matter and introduction before the poem, and what
    # his notes after it run on into (their second paragraphs and verse quotations).
    "pg48927.txt": ((None, ("THE DREAM OF GERONTIUS", "ß1")),
                    (("or", '"I can no more; for now it comes again,"--'), None)),
    # Hopkins: Bridges's title page, dedication, sonnet to Hopkins and the transcriber's
    # notes; the Early Poems and No. 52, "Summa", written, or not shown to be written after,
    # his reception (rule A, R1 addendum); No. 67, which the edition gives in facsimile and
    # the transcription leaves out but for its first line; and Bridges's preface to his
    # notes and his notes.
    "pg22403.txt": ((None, "AUTHOR'S PREFACE"), ("EARLY POEMS", "POEMS 1876-1889"),
                    ("52 Summa", "53"), ("67 On a piece of music", "68"),
                    ("EDITOR'S NOTES", None)),
    # Thompson: each book's title page and contents (its notes are read as notes); of
    # Selected Poems, all but the six poems first collected there (the rest is printed in
    # the three books, from which Selected takes it), Meynell's note and the publisher's
    # advertisements.
    "pg1469.txt": ((None, "DEDICATION. TO WILFRID AND ALICE MEYNELL."),),
    "pg1731.txt": ((None, "PREFACE"),),
    "pg1471.txt": ((None, "DEDICATION"),),
    "pg41215.txt": ((None, "LINES"),
                    # A Counsel of Moderation and Correlated Greatness are in New Poems,
                    # the close of Ultimum and the second sonnet of The Heart.
                    ("THE WAY OF A MAID", 'From "THE VICTORIAN ODE"'),
                    ("TO THE SINKING SUN", "BUONA NOTTE"), ("ENVOY", None)),
    # Patmore: The Unknown Eros's title page and contents; Principle in Art's title page,
    # contents and the printer's "THE END".
    "pg13672.txt": ((None, "PREFACE TO THIRD EDITION."), ("CONTENTS", "THE UNKNOWN EROS")),
    "pg57192.txt": ((None, "PREFACE"), ("CONTENTS", ("I", "PRINCIPLE IN ART")),
                    ("THE END", None)),
    # Balmes: the title page; the American editor's preface and notice of the author, the
    # contents, the table of notes and the title repeated over Chapter I; and the second
    # appendix (the Latin of the passages Chapter XLIX quotes, rule E), the index
    # and the transcriber's notes.
    "pg50436.txt": ((None, "AUTHOR'S PREFACE."),
                    ("PREFACE TO THE AMERICAN EDITION.", "CHAPTER I."),
                    (("APPENDIX.", "NOTE (a), p. 289."), None)),
}


def text_apparatus(file: str, texts: list[str]) -> set[int]:
    """The indices of `texts` (a Gutenberg text's paragraphs) in `TEXT_APPARATUS`. The
    ranges are found in order, each after the last: a start of None is where the last
    range ended (the book's first paragraph for the first), an end of None the book's
    last, and a start or an end given as several paragraphs the first place they stand
    together; a start ending in "…" is the first paragraph that opens with its words.
    Paragraphs match with their whitespace folded, so the plans (which read `_text`) and
    the checks' extractor (which reads the file's own spaces, a no-break space in "St.
    Francis") find the same ones."""
    texts = [" ".join(t.split()) for t in texts]
    out: set[int] = set()
    at = 0
    for start, end in TEXT_APPARATUS.get(file, ()):
        if start is None:
            a = at
        elif isinstance(start, str) and start.endswith("…"):
            # The paragraph that opens so (a long paragraph of an editor's, named by its
            # opening words).
            a = next(k for k in range(at, len(texts)) if texts[k].startswith(start[:-1]))
        elif isinstance(start, str):
            a = texts.index(start, at)
        else:                                 # several paragraphs, where they stand together
            a = next(k for k in range(at, len(texts))
                     if tuple(texts[k:k + len(start)]) == tuple(start))
        if end is None:
            b = len(texts)
        else:
            run = (end,) if isinstance(end, str) else tuple(end)
            b = next(k for k in range(a + 1, len(texts))
                     if tuple(texts[k:k + len(run)]) == run)
        out.update(range(a, b))
        at = b
    if file in _TEXT_COMMENTARY:
        out |= _TEXT_COMMENTARY[file](texts, out)
    return out


# Gutenberg texts that print a note as a paragraph of its own under its caller's ("[1] It
# would be …", Caussade's one note by Ramière), not gathered after the text.
NOTES_IN_PLACE = frozenset({"pg52057.txt"})


def in_place_notes(texts: list[str], apparatus: set[int]) -> dict[int, str]:
    """The indices of `texts` (a work in `NOTES_IN_PLACE`) that are notes printed under
    their caller's paragraph, each with its number; paragraphs in `apparatus` are left
    alone. A note whose caller is not in the paragraph before is refused. The plans and
    the checks' extractor (`checks.source_text.gutenberg_units`) both read them."""
    out: dict[int, str] = {}
    for k, text in enumerate(texts):
        m = gutenberg_text.NOTE.match(text) if k not in apparatus else None
        if m is None:
            continue
        if k == 0 or f"[{m.group(1)}]" not in texts[k - 1]:
            raise ValueError(f"note [{m.group(1)}] not under its caller: {text[:60]!r}")
        out[k] = m.group(1)
    return out


def _notes_in_place(paras, apparatus: set[int]) -> set[int]:
    """Each note `in_place_notes` finds put back at its caller in the paragraph before as
    a `<note>`, as `gutenberg_text.read_root` puts back notes gathered after the text, so
    rule G removes and counts it the same way. Returns the note paragraphs' indices, for
    the plan to drop."""
    found = in_place_notes([_text(p) for p in paras], apparatus)
    for k, n in found.items():
        caller = paras[k - 1]
        if len(caller):
            raise ValueError(f"note [{n}]: its caller's paragraph already holds a note")
        text = caller.text
        caller.text = None
        note = gutenberg_text.NOTE.match(_text(paras[k])).group(2)
        calls = [(m.start(), m.end(), note, n) for m in gutenberg_text.CALLER.finditer(text)
                 if m.group(1) == n]
        gutenberg_text._fill(caller, text, calls)
    return set(found)


def _caps(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


@dataclass
class _Unit:
    book: str | None
    label: str
    keep: int = 0              # text paragraphs it may hold and still take the next's
    shown: bool = True         # whether the paragraph that opens it stays in the text
    paras: list = field(default_factory=list)
    heads: list = field(default_factory=list)       # (paragraph, level, text as read)
    body: int = 0              # text paragraphs so far


def _cut(paras, classify, file: str, loose: bool = True) -> list[_Unit]:
    """Cut the paragraphs into units. `classify(k, text, unit)` returns "drop" (no text:
    a repeated title, a Latin incipit), "heading" (a heading line, whatever it looks
    like), "title" (a unit's own title line, level 1 before its first text though not in
    capitals), "subheading" (one at level 2 wherever it stands), "minor" (one at level 3),
    "epigraph" (a text set under a title, marked as one), "text" (text, whatever it
    looks like), a `_Unit` the paragraph opens, or None (text, or a heading by its look).
    Without `loose`, only a line in capitals or italics is a heading by its look (the
    Newman works). A unit with no more text than its `keep` (only its headings, or a part's line of
    description) takes the headings of the unit after it instead of ending. A paragraph
    is read with `TEXT_FIXES`, as the editor reads it."""
    units: list[_Unit] = []
    for k, p in enumerate(paras):
        text = _text(p)
        for printed, read in TEXT_FIXES.get((file, p.get("id")), ()):
            text = text.replace(printed, read)
        unit = units[-1] if units else None
        # A printer's rule ("*       *       *") is no text.
        kind = classify(k, text, unit) if text and not _SEPARATOR.fullmatch(text) else "drop"
        if kind == "drop":
            continue
        if isinstance(kind, _Unit):
            if unit is not None and unit.body <= unit.keep:
                unit.book = kind.book
                unit.label = kind.label
                unit.keep = max(unit.keep, kind.keep)
            else:
                units.append(kind)
                unit = kind
            heading = True
        else:
            heading = kind in ("heading", "title", "subheading", "minor") or kind != "text" and (
                _caps(text) or p.get("class") == "italic"
                or loose and (headings.looks_like_heading(text) and len(text) <= _TITLE_LINE_MAX
                              or _TITLE_LINE.match(text) is not None))
        if unit is None:
            raise ValueError(f"text before the first chapter: {text[:60]!r}")
        if isinstance(kind, _Unit) and not kind.shown:
            continue                          # an editor's numbering, a label only
        unit.paras.append(p)
        if kind == "epigraph":                # a text set under a title, marked
            unit.heads.append((p, None, text))
            continue
        if heading:
            opening = unit.body <= unit.keep and kind not in ("subheading", "minor") and (
                _caps(text) or isinstance(kind, _Unit) or kind == "title")   # its own title
            unit.heads.append((p, 1 if opening else 3 if kind == "minor" else 2, text))
        else:
            unit.body += 1
    return units


def _text_chapters(units: list[_Unit], any_length: bool = False) -> list:
    """The units as (book, div, ChapterPlan), each a `<div1 id="u<n>">`. `any_length` is
    for a verse book, whose units can be all verse, which the builder's length test
    (paragraphs only) would read as empty."""
    out = []
    for n, unit in enumerate(units, 1):
        div = Element("div1", {"id": f"u{n}", "title": unit.label})
        for p in unit.paras:
            div.append(p)
        label = _clip(_MINOR_WORDS.sub(lambda m: m.group().lower(), unit.label))
        heads = []
        for p, level, text in unit.heads:
            p.set("class", _HEADING_CLASS)
            # A heading repeats the label only where the label shown says it whole: a
            # clipped label leaves the full title in the reader.
            said = headings.normalized(text)
            repeats = level == 1 and bool(said) and (
                headings.repeats_label(text, label)
                or headings.normalized(label).endswith(said))
            heads.append((p.get("id"), level, repeats))
        out.append((unit.book, div, ChapterPlan(label=label, headings=tuple(heads),
                                                any_length=any_length)))
    return out


def _plan_text(root, file: str, classify, loose: bool = True, any_length: bool = False) -> list:
    """The chapters of a Gutenberg text cut by `classify` (`_cut`), which is not asked about
    the paragraphs of its apparatus: they are dropped. `k` counts them all the same."""
    paras = list(root[0])
    apparatus = text_apparatus(file, [_text(p) for p in paras])
    return _text_chapters(_cut(paras, lambda k, text, unit: "drop" if k in apparatus
                               else classify(k, text, unit), file, loose=loose),
                          any_length=any_length)


# The Glories of Mary (Dunigan, 1852): the author's protest, petition, address to the
# reader, introduction and prayer for a good death; Part I on the Salve Regina (ten
# chapters, most in sections, then the saints' prayers); Part II's nine discourses on the
# feasts and dolors, the seven dolors, the virtues and the practices of devotion; then
# the examples, the novena, the meditations and the prayers. Left out: the title page,
# the archbishop's approbation, the publishers' preface to the American edition, the
# contents, the repeated "THE GLORIES OF MARY.", "END OF THE FIRST PART.", the divider
# before the examples (it names them and the meditations), each chapter's Latin line of
# the Salve Regina (rule E; the English under it heads the chapter, level 2), the notes
# (Alphonsus's sources, most in Latin: rule G keeps their count and scripture
# references) and the index.
_GLORIES_OWN = {"PROTEST OF THE AUTHOR.": None, "PETITION OF THE AUTHOR TO JESUS AND MARY.": None,
                "TO THE READER.": None, "INTRODUCTION": None,
                "PRAYER TO THE BLESSED VIRGIN TO OBTAIN A GOOD DEATH.": None,
                "SOME DEVOUT PRAYERS OF VARIOUS SAINTS TO THE HOLY MOTHER.": "Part I",
                "OF THE VIRTUES OF THE MOST HOLY MARY.": "Part II",
                "VARIOUS PRACTICES OF DEVOTION TO THE DIVINE MOTHER.": "Part II",
                "VARIOUS ADDITIONAL EXAMPLES APPERTAINING TO THE MOST HOLY MARY.": None,
                "NOVENA OF MEDITATIONS": None,
                "PRAYERS TO THE DIVINE MOTHER": None,
                "LITTLE ROSARY OF THE SEVEN DOLORS OF MARY.": None,
                "A Little Rosary of the Immaculate Mary,": None,
                "VARIOUS PRAYERS TO MARY.": None, "ACCLAMATIONS IN PRAISE OF MARY.": None}
_GLORIES_LABELS = {"INTRODUCTION": "Introduction",
                   "A Little Rosary of the Immaculate Mary,":
                       "A Little Rosary of the Immaculate Mary",
                   "NOVENA OF MEDITATIONS": "Novena of Meditations for the Purification",
                   "PRAYERS TO THE DIVINE MOTHER":
                       "Prayers to the Divine Mother for Every Day of the Week"}
# Titles inside the closing prayers that no rule above reads as headings.
_GLORIES_TITLES = {"Sweetness.", "Dedication of oneself to Mary.", "Dedication of a Family to Mary.",
                   "Another Prayer.", "Ejaculations to the Most Holy Mary.",
                   "Which is recited in some Churches."}
_GLORIES_DROP = {"THE GLORIES OF MARY.", "END OF THE FIRST PART.",
                 "MEDITATIONS FOR VARIOUS FESTIVALS, AND DIFFERENT DEVOTIONS IN HER HONOR."}
_GLORIES_PART = re.compile(r"^PART (FIRST|SECOND)\b")
_GLORIES_NUMBER = re.compile(r"^(CHAPTER|SECTION|DISCOURSE) ([IVX]+)\.$")
_GLORIES_DOLOR = re.compile(rf"^ON THE ({_ORDINAL}) DOLOR\.$")
_GLORIES_DAY = re.compile(rf"^({_ORDINAL}) DAY\.$")
_GLORIES_DEVOTION = re.compile(r"^DEVOTION ([IVX]+)\.—(.+?)\.?$|^(TENTH AND LAST DEVOTION)\.$")
_GLORIES_MEDITATION = re.compile(r"^MEDITATION(?: (FOR .+?))?\.?$")
_MEDITATIONS = "Meditations for Various Feasts of Mary"
_GLORIES_DOLORS = "REFLECTIONS ON EACH OF THE SEVEN DOLORS OF MARY IN PARTICULAR."
_WEEKDAYS = {f"{d}." for d in ("SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY",
                               "FRIDAY", "SATURDAY")}


def _glories_chapters(root):
    paras = list(root[0])
    texts = [_text(p) for p in paras]
    apparatus = text_apparatus("pg72411.txt", texts)
    divider = texts.index("VARIOUS ADDITIONAL EXAMPLES APPERTAINING TO THE MOST HOLY MARY.")
    # What a numbered heading waits for: the line after it that names it.
    state = {"part": None, "chapter": None, "virtues": False, "names": None}

    def classify(k, text, unit):
        if k in apparatus or k == divider or text in _GLORIES_DROP:
            return "drop"
        if k and texts[k - 1].startswith("CHAPTER ") and _GLORIES_NUMBER.match(texts[k - 1]):
            return "drop"                   # the Latin line of the Salve Regina
        if text in _GLORIES_OWN:
            state["part"] = _GLORIES_OWN[text]
            state["virtues"] = text.startswith("OF THE VIRTUES")
            label = _GLORIES_LABELS.get(text) or _title(text.rstrip("."))
            return _Unit(state["part"], label, keep=1 if text == "NOVENA OF MEDITATIONS" else 0)
        if m := _GLORIES_PART.match(text):
            state["part"] = "Part I" if m.group(1) == "FIRST" else "Part II"
            return _Unit(state["part"], state["part"], keep=1)
        if m := _GLORIES_NUMBER.match(text):
            kind, n = m.groups()
            if kind == "CHAPTER":
                state["chapter"] = n
                state["virtues"] = False
            state["names"] = (kind, n)
            return _Unit(state["part"], f"{kind.capitalize()} {n}")
        if text in _GLORIES_TITLES:
            return "subheading"
        if text == _GLORIES_DOLORS:
            return _Unit(state["part"], "On the Seven Dolors")
        if text in _WEEKDAYS:
            return "subheading"
        if _caps(text) and unit is not None and unit.body == 0 and state["names"] is None \
                and re.fullmatch(r"Chapter [IVX]+\. .+", unit.label):
            # A chapter without sections: its title line names it, not the Latin's English.
            unit.label = f"{unit.label.split('.')[0]}. {_title(text.rstrip('.!'))}"
            return "heading"
        if m := _GLORIES_DOLOR.match(text):
            state["names"] = ("DOLOR", m.group(1))
            return _Unit(state["part"], f"On the {m.group(1).capitalize()} Dolor")
        if m := _GLORIES_DEVOTION.match(text):
            if m.group(3):
                return _Unit(state["part"], "Tenth and Last Devotion")
            title = _title(m.group(2)).replace("“hail", "“Hail").rstrip(".”") + (
                "”" if "“" in m.group(2) else "")
            return _Unit(state["part"], f"Devotion {m.group(1)}. {title}")
        if m := _GLORIES_DAY.match(text):
            return _Unit("Novena of Meditations for the Purification",
                         f"{m.group(1).capitalize()} Day")
        if m := _GLORIES_MEDITATION.match(text):
            if m.group(1) is None:
                state["names"] = ("MEDITATION", "")
                return _Unit(_MEDITATIONS, "Meditation")
            return _Unit(_MEDITATIONS, _title(text.rstrip(".")))
        if state["names"] and unit is not None:
            kind, n = state["names"]
            state["names"] = None
            title = _title(text.rstrip(".!")) if _caps(text) else text.rstrip(".")
            if kind == "CHAPTER":
                unit.label = f"Chapter {n}. {title[0].upper()}{title[1:]}"
            elif kind == "SECTION" and state["virtues"]:
                unit.label = f"The Virtues of Mary, Section {n}. {title}"
            elif kind == "SECTION":
                unit.label = f"Chapter {state['chapter']}, Section {n}. {title}"
            elif kind == "DOLOR":
                unit.label = f"On the {n.capitalize()} Dolor. {title}"
            elif kind == "DISCOURSE":
                unit.label = f"Discourse {n}. {title}"
            elif kind == "MEDITATION":
                title = _title(text.upper().rstrip("."))
                unit.label = f"Meditation {title[0].lower()}{title[1:]}"
            return "heading"
        return None

    return _text_chapters(_cut(paras, classify, "pg72411.txt"))


# The Practice of the Presence of God (Revell, about 1895): the four Conversations, which
# are attributed to Joseph de Beaufort (the document's note says so), and the fifteen
# Letters. The Conversations' headings are Beaufort's, so they stay in the text; the
# Letters' numbers and the Eighth's caption ("(Concerning wandering thoughts in
# Prayer.)") are the editor's (the French edition orders and heads them otherwise), so
# the numbers and the "LETTERS." divider are labels only. Left out: the title page, the publishers' preface, that
# caption and the translator's four notes (rule G).
_LAWRENCE_PART = {"CONVERSATIONS.": "Conversations", "LETTERS.": "Letters"}
_LAWRENCE_UNIT = re.compile(rf"^({_ORDINAL}) (CONVERSATION|LETTER)\.$")


def _lawrence_chapters(root):
    state = {"book": None}

    def classify(k, text, unit):
        if text in _LAWRENCE_PART:
            state["book"] = _LAWRENCE_PART[text]
            # The editor's gathering of the Letters names their book, a label only.
            return _Unit(state["book"], state["book"], shown=text == "CONVERSATIONS.")
        if m := _LAWRENCE_UNIT.match(text):
            return _Unit(state["book"], f"{m.group(1).capitalize()} {m.group(2).capitalize()}",
                         shown=m.group(2) == "CONVERSATION")
        if text == "(Concerning wandering thoughts in Prayer.)":
            unit.label += ". Concerning Wandering Thoughts in Prayer"   # the editor's caption
            return "drop"
        if text.startswith("To "):
            return "text"                     # a letter's address ("To the Reverend--")
        return None

    return _plan_text(root, "pg13871.txt", classify)

# --------------------------------------------------------------------------- Newman

# Newman's Catholic works from Project Gutenberg text. Their headings are lines in
# capitals, a work's own heading forms (named below) and a section's number alone on its
# line ("2."), marked level 2; no other line is read as a heading (the Idea's dialogue,
# "T. Well, then, what is a going down?", is text). A dedication written as a letter
# stays; one set as an inscription in capitals is left out with the title page.
_SECTION_NUMBER = re.compile(r"^\d+\.$")
_CHAPTER_LINE = re.compile(r"^CHAPTER ([IVXL]+)\.$")
_DATE_LINE = re.compile(r"^(?:\[?[A-Z][a-z]+\.? \d{1,2}[.,]?\s*\d{4}\.?\]?|"
                        r"[A-Z][a-z]+,? \d{4}\.?|[A-Z]+, [A-Z][a-z]+ \d{1,2}, \d{4}\.)$")
_SALUTATION_LINE = re.compile(r"^(?:MY DEAR [A-Z ]+|Yours [a-z ]+),$")
_NEWMAN_ROMAN = r"[IVXL]+"


def _numbered(text: str) -> str | None:
    """"subheading" for a section's number alone; None otherwise."""
    return "subheading" if _SECTION_NUMBER.match(text) else None


def _caps_title(text: str) -> str:
    """A Newman heading as a label, in title case; a word after a full stop opens a
    sentence ("Christianity and Letters. A Lecture in the School of Philosophy")."""
    out = _MINOR_WORDS.sub(lambda m: m.group().lower(), _title(text.rstrip(". ")))
    return re.sub(r"(?<=\. )[a-z]", lambda m: m.group().upper(), out)


# Apologia pro Vita Sua (Longmans, 1890): the preface, the five chapters of "My Religious
# Opinions" and Notes A to G. Left out: the title page, the contents, the separators,
# Note D's calendar and chronological list of English saints (tables), and the
# Supplemental Matter and Additional Notes after the Notes (lists of letters and of
# Newman's works, letters of approbation and extracts of others' letters, not his
# writing; a question in `NEEDS-CARTER.md`). Newman's footnotes (rule G).
_APOLOGIA_NOTE = re.compile(r"^NOTE ([A-G])\. ON PAGES? [\d-]+\.$")


def _apologia_chapters(root):
    state = {"names": None, "book": None}

    def classify(k, text, unit):
        if text == "PREFACE.":
            return _Unit(None, "Preface")
        if text == "MY RELIGIOUS OPINIONS.":
            state["book"] = None
            return _Unit(None, "My Religious Opinions")
        if m := _CHAPTER_LINE.match(text):
            state["names"] = f"Chapter {m.group(1)}"
            return _Unit(state["book"], state["names"])
        if text == "NOTES.":
            state["book"] = "Notes"
            return _Unit("Notes", "Notes")
        if m := _APOLOGIA_NOTE.match(text):
            state["names"] = f"Note {m.group(1)}"
            return _Unit("Notes", state["names"])
        if state["names"] and unit is not None and _caps(text):
            unit.label = f"{state['names']}. {_caps_title(text)}"
            state["names"] = None
            return "heading"
        if text == "PROTEST.":
            return "subheading"
        if _DATE_LINE.match(text):
            return "text"
        return _numbered(text)

    return _plan_text(root, "pg22088.txt", classify, loose=False)


# An Essay on the Development of Christian Doctrine (sixth edition, the 1878 revision):
# the dedication to Wayte, the preface of 1878, the advertisement to the first edition
# with its postscript, and Parts I and II with their introduction, chapters, sections and
# conclusion (which runs on, unheaded, at the end of Chapter XII). Left out: Gutenberg's
# transcriber's notes (before the title page and after "THE END."), the title page, the
# contents, the Latin of the advertisement's motto and of the closing Nunc Dimittis (rule
# E) and Newman's footnotes (rule G). The transcriber writes Greek in Latin letters between plus
# signs ("+theotokos+"); the signs go (`_PLUS_GREEK`).
_DEV_PART = re.compile(r"^PART (I|II)\.$")
_DEV_NUMBER = re.compile(rf"^(CHAPTER|SECTION) ({_NEWMAN_ROMAN})\.$")
_DEV_UNITS = {"TO THE": "Dedication", "PREFACE TO THE EDITION OF 1878.": "Preface to the Edition of 1878",
              "ADVERTISEMENT TO THE FIRST EDITION.": "Advertisement to the First Edition",
              "POSTSCRIPT.": "Postscript", "INTRODUCTION.": "Introduction",
              "CONCLUSION.": "Conclusion"}
# A section's own headings inside a chapter, its words in italics: "§ 1. The Arians of
# the Gothic Race." and "(1.) Canon of the New Testament.", level 2.
_DEV_SUBSECTION = re.compile(r"^(?:§ \d+\.|\(\d+\.\)) [A-Z][^.]{0,60}\.$")
_DEV_DROP = {"OCULI MEI DEFECERUNT IN SALUTARE TUUM.", "THE END.",
             "NUNC DIMITTIS SERVUM TUUM, DOMINE, SECUNDUM VERBUM TUUM IN PACE: QUIA "
             "VIDERUNT OCULI MEI SALUTARE TUUM."}


def _development_chapters(root):
    state = {"book": None, "chapter": None, "names": None}

    def classify(k, text, unit):
        if text in _DEV_DROP:
            return "drop"
        if text in _DEV_UNITS:
            if text in ("INTRODUCTION.", "CONCLUSION."):
                return _Unit(state["book"], _DEV_UNITS[text])
            return _Unit(None, _DEV_UNITS[text])
        if m := _DEV_PART.match(text):
            state["book"] = f"Part {m.group(1)}"
            return _Unit(state["book"], state["book"], keep=0)
        if m := _DEV_NUMBER.match(text):
            kind, n = m.groups()
            if kind == "CHAPTER":
                state["chapter"] = n
                state["names"] = f"Chapter {n}"
            else:
                state["names"] = f"Chapter {state['chapter']}, Section {n}"
            return _Unit(state["book"], state["names"])
        if state["names"] and unit is not None and _caps(text):
            unit.label = f"{state['names']}. {_caps_title(text)}"
            state["names"] = None
            return "heading"
        if _DEV_SUBSECTION.match(text):
            return "subheading"
        if _SALUTATION_LINE.match(text) or _DATE_LINE.match(text):
            return "text"
        return _numbered(text)

    return _plan_text(root, "pg35110.txt", classify, loose=False)


# Lectures on the History of the Turks in Their Relation to Europe (1854), the first work
# of Historical Sketches I (Longmans, 1908; Project Gutenberg eBook 21859): Newman's
# prefatory notice, the nine lectures in their four parts, and his two notes after them.
# A part's number and title ("I.", "THE MOTHER COUNTRY OF THE TURKS.") lead its first
# lecture, level 1; a lecture's number and its title in italics ("LECTURE II.", "The
# Tartars.") lead it, the title as the label's ("Lecture II. The Tartars"); a section's
# number ("1.") is level 2. Left out: the volume's title page and dedication, the
# contents, the separators, the chronological tables (lists), Newman's footnotes (rule G)
# and the rest of the volume (Cicero, Apollonius, Primitive Christianity, from his
# Anglican years), which is not read (`NoteStyle.stop`).
_TURKS_PART = re.compile(rf"^({_NEWMAN_ROMAN})\.$")
_TURKS_LECTURE = re.compile(rf"^LECTURE ({_NEWMAN_ROMAN}|\d)\.$")
_TURKS_NOTE = re.compile(r"^NOTE ON PAGE (.+)\.$")
_TURKS_SECTION = re.compile(r"^\d+\.?$")


def _turks_chapters(root):
    state = {"book": None, "lecture": False, "part": False}

    def classify(k, text, unit):
        if text == "PREFATORY NOTICE.":
            return _Unit(None, "Prefatory Notice")
        if _TURKS_PART.match(text):
            state["part"] = True
            return _Unit(state["book"], "Part", keep=0)      # takes its first lecture's
        if state["part"]:
            state["part"] = False                          # the part's title, next
            state["book"] = _caps_title(text.rstrip(","))
            unit.book = state["book"]
            return "heading"
        if m := _TURKS_LECTURE.match(text):
            n = m.group(1)
            state["lecture"] = True
            return _Unit(state["book"], f"Lecture {'I' if n == '1' else n}")
        if state["lecture"] and unit is not None and unit.body == 0:
            state["lecture"] = False
            unit.label += ". " + text.rstrip(".")           # its title, in italics
            return "title"
        if m := _TURKS_NOTE.match(text):
            return _Unit(None, f"Note on Page {m.group(1).replace('ETC', 'etc.')}")
        if _TURKS_SECTION.match(text):
            return "subheading"
        return "text"

    return _plan_text(root, "pg21859.txt", classify, loose=False)


# Paradoxes of Catholicism (1913; his preface, Easter 1913): Benson's two introductory sermons and his
# eleven, the tenth, The Seven Words, in its introduction and seven Words, after his
# unheaded preface (where the sermons were preached, signed Easter 1913), labelled
# "Preface". Left out (`TEXT_APPARATUS`): the producer's line, the title page, the
# preface's note on its italics, the contents and the closing line; his four notes
# (rule G). A sermon's number and title lead it, level 1, and the texts set under
# them ("Blessed are the peacemakers …--MATT. V. 9.") are epigraphs.
_BENSON_NUMBER = re.compile(r"^([IVX]+)$")
_BENSON_INTRO = re.compile(r"^\((i{1,2})\) ([A-Z ,]+)$")
_BENSON_WORD = re.compile(r"^THE (FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH) WORD$")
# An epigraph under a title ends with its reference ("--MATT. V. 9.", "--II COR. X. 5.",
# "I TIM. I. 15.") or, a Word's, is set in italics.
_BENSON_REFERENCE = re.compile(r"(?:I{1,3} )?[A-Z]{2,}\.? [IVXLCx]+\. [\d, ]+\.$")


def _benson_chapters(root):
    paras = list(root[0])
    apparatus = text_apparatus("pg16309.txt", [_text(p) for p in paras])
    state = {"book": None, "number": None, "titled": False}

    def classify(k, text, unit):
        if k in apparatus:
            return "drop"
        if text == "BY ROBERT HUGH BENSON":          # his unheaded preface follows
            return _Unit(None, "Preface", shown=False)
        if text == "INTRODUCTORY":
            return _Unit("Introductory", "Introductory", keep=0)
        if m := _BENSON_INTRO.match(text):
            state["titled"] = True
            return _Unit("Introductory", f"({m.group(1)}) {_caps_title(m.group(2))}")
        if m := _BENSON_NUMBER.match(text):
            state["number"], state["book"] = m.group(1), None
            return _Unit(None, m.group(1))
        if state["number"] and unit is not None and unit.body == 0 and _caps(text) \
                and unit.label == state["number"]:
            title = _caps_title(text)
            if state["number"] == "X":            # The Seven Words: its parts are units
                state["book"] = f"X. {title}"
                unit.book, unit.label, unit.keep = state["book"], "Introduction", 0
            else:
                unit.label = f"{state['number']}. {title}"
            state["titled"] = True
            return "title"
        if m := _BENSON_WORD.match(text):
            state["titled"] = True
            return _Unit(state["book"], _caps_title(text))
        if state["titled"] and unit is not None and unit.body == 0 and (
                _BENSON_REFERENCE.search(text) or paras[k].get("class") == "italic"):
            return "epigraph"
        if unit is not None and unit.body == 0 and _caps(text):
            return "heading"                       # The Seven Words' 'THE "THREE HOURS"'
        state["titled"] = False
        return "text"

    return _text_chapters(_cut(paras, classify, "pg16309.txt", loose=False))


# Lourdes (Herder and Manresa Press, 1914): Benson's preface (Lent 1914) and the nine
# chapters of his account of a visit in August 1908, first printed in the Ave Maria. Left
# out (`TEXT_APPARATUS`): the title page, the nihil obstat and imprimatur, and the list
# of illustrations; his notes, printed after each chapter (rule G). A chapter is headed by
# its number alone ("I."), level 1, and labelled by it.
_LOURDES_CHAPTER = re.compile(r"^([IVX]+)\.$")


def _lourdes_chapters(root):
    def classify(k, text, unit):
        if text == "PREFACE.":
            return _Unit(None, "Preface")
        if m := _LOURDES_CHAPTER.match(text):
            return _Unit(None, m.group(1))
        return "text"

    return _plan_text(root, "pg18729.txt", classify, loose=False)


# The Faith of Our Fathers (1876; the ninety-third edition, John Murphy, 1917): the four
# prefaces, the introduction and the thirty-one chapters. Left out: the title page, the
# contents, the dedication (an inscription) and the index (`TEXT_APPARATUS`), and
# Gibbons's notes (rule G; their Scripture references kept as footnotes). A chapter's
# "Chapter I." line and the title in capitals under it lead it, level 1; the sections of
# chapters XII, XIV, XVIII and XXVI ("I. How The Popes Acquired Temporal Power.") are
# level 2. Chapter V's table of the Apostolic Church, the Catholic Church and the
# Protestant churches is set in three columns, read column by column
# (`ThmlWork.columns`): each row's three cells are paragraphs, in order; its table of the
# sects, whose rows no blank line parts, is set out row by row (`ThmlWork.book_fixes`,
# `GIBBONS_SECTS`). Chapter XXVI's
# three tables of figures (homicides, convictions, illegitimacy) are set out the same way,
# a row to a paragraph in their printed words (the convictions table's heads joined and
# "Wales" in its row); their short rows are listed in `not_headings`, and the
# illegitimacy table's caption is level 2.
_GIBBONS_UNITS = {"PREFACE TO THE ELEVENTH EDITION.": "Preface to the Eleventh Edition",
                  "PREFACE TO THE FORTY-SEVENTH EDITION.": "Preface to the Forty-Seventh Edition",
                  "PREFACE.": "Preface",
                  "PREFACE TO EIGHTY-THIRD REVISED EDITION.":
                      "Preface to Eighty-Third Revised Edition",
                  "INTRODUCTION.": "Introduction"}
# The caption over Chapter XXVI's table of illegitimacy, a heading of its own (level 2).
_GIBBONS_CAPTION = "Percentage Of Illegitimacy In Protestant And Catholic Countries Of Europe."
_GIBBONS_CHAPTER = re.compile(r"^Chapter ([IVXL]+)\.$")
_GIBBONS_SECTION = re.compile(r"^(?:I|II|III)\. [A-Z].*[.?]$")
# Chapter V's table of the sects, their places, founders, years and the authorities
# quoted: its cells wrap and its rows have no blank line between them, so `unfold_columns`
# cannot read it. Each row's cells, as printed, a row to a paragraph, parted by " — ".
GIBBONS_SECTS = (
    ('Name of         Place          Founder.        Year.     Authority\n'
     'Sect.           of                                       Quoted.\n'
     '                Origin.\n'
     'Anabaptists     Germany        Nicolas         1521      Vincent\n'
     '                               Stork                     L.\n'
     '                                                         Milner,\n'
     '                                                         “Religious\n'
     '                                                         Denominations.”\n'
     'Baptists        Rhode          Roger           1639      “The Book of\n'
     '                Island         Williams                  Religions” by\n'
     '                                                         John Hayward.\n'
     'Free-Will       New            Benj.           1780      Ibid.\n'
     'Baptists        Hampshire      Randall\n'
     'Free            New York       Benijah         Close     Rev. A. D.\n'
     'Communion                      Corp            of        Williams in\n'
     'Baptists                                       18th      “History of all\n'
     '                                               century   Denominations.”\n'
     'Seventh-Day     United         General         1833      W. B. Gillett,\n'
     'Baptists        States         Conference                Ibid.\n'
     'Campbellites,   Virginia       Alex.           1813      “Book of\n'
     'or                             Campbell                  Religions.”\n'
     'Christians\n'
     'Methodist       England        John            1739      Rev. Nathan\n'
     'Episcopal                      Wesley                    Bangs in\n'
     '                                                         “History of all\n'
     '                                                         Denominations.”\n'
     'Reformed        Vermont        Branch of       1814      Ibid.\n'
     'Methodist                      the Meth.\n'
     '                               Episcopal\n'
     '                               Church\n'
     'Methodist       New York       Do.             1820      Rev. W. M.\n'
     'Society                                                  Stilwell, Ibid.\n'
     'Methodist       Baltimore      Do.             1830      James R.\n'
     'Protestant                                               Williams, Ibid.\n'
     'True Wesleyan   New York       Delegates       1843      J. Timberman,\n'
     'Methodist                      from                      Ibid.\n'
     '                               Methodist\n'
     '                               denominations\n'
     'Presbyterian    Scotland       General         1560      John M. Krebs,\n'
     '(Old School)                   Assembly                  Ibid.\n'
     'Presbyterian    Philadelphia   General         1840      Joel Parker, D.\n'
     '(New School)                   Assembly                  D., Ibid.\n'
     'Episcopalian    England        Henry VIII      1534      Macaulay and\n'
     '                                                         other English\n'
     '                                                         Historians.\n'
     'Lutheran        Germany        Martin Luther   1524      S. S. Schmucker\n'
     '                                                         in “History of\n'
     '                                                         all\n'
     '                                                         Denominations.”\n'
     'Unitarian       Germany        Celatius        About     Alvan Lamson,\n'
     'Congrega-                                      1540      Ibid.\n'
     'tionalists\n'
     'Congrega-       England        Robert Browne   1583      E. W. Andrews,\n'
     'tionalists                                               Ibid.\n'
     'Quakers         England        George Fox      1647      English\n'
     '                                                         Historians.\n'
     'Do              America        William Penn    1681      American\n'
     '                                                         Historians.\n'
     'Catholic        Jerusalem      Jesus           33        New Testament.\n'
     'Church\n'),
    ('Name of Sect. — Place of Origin. — Founder. — Year. — Authority Quoted.\n\n'
     'Anabaptists — Germany — Nicolas Stork — 1521 — Vincent L. Milner, “Religious Denominations.”\n\n'
     'Baptists — Rhode Island — Roger Williams — 1639 — “The Book of Religions” by John Hayward.\n\n'
     'Free-Will Baptists — New Hampshire — Benj. Randall — 1780 — Ibid.\n\n'
     'Free Communion Baptists — New York — Benijah Corp — Close of 18th century — Rev. A. D. Williams in “History of all Denominations.”\n\n'
     'Seventh-Day Baptists — United States — General Conference — 1833 — W. B. Gillett, Ibid.\n\n'
     'Campbellites, or Christians — Virginia — Alex. Campbell — 1813 — “Book of Religions.”\n\n'
     'Methodist Episcopal — England — John Wesley — 1739 — Rev. Nathan Bangs in “History of all Denominations.”\n\n'
     'Reformed Methodist — Vermont — Branch of the Meth. Episcopal Church — 1814 — Ibid.\n\n'
     'Methodist Society — New York — Do. — 1820 — Rev. W. M. Stilwell, Ibid.\n\n'
     'Methodist Protestant — Baltimore — Do. — 1830 — James R. Williams, Ibid.\n\n'
     'True Wesleyan Methodist — New York — Delegates from Methodist denominations — 1843 — J. Timberman, Ibid.\n\n'
     'Presbyterian (Old School) — Scotland — General Assembly — 1560 — John M. Krebs, Ibid.\n\n'
     'Presbyterian (New School) — Philadelphia — General Assembly — 1840 — Joel Parker, D. D., Ibid.\n\n'
     'Episcopalian — England — Henry VIII — 1534 — Macaulay and other English Historians.\n\n'
     'Lutheran — Germany — Martin Luther — 1524 — S. S. Schmucker in “History of all Denominations.”\n\n'
     'Unitarian Congregationalists — Germany — Celatius — About 1540 — Alvan Lamson, Ibid.\n\n'
     'Congregationalists — England — Robert Browne — 1583 — E. W. Andrews, Ibid.\n\n'
     'Quakers — England — George Fox — 1647 — English Historians.\n\n'
     'Do — America — William Penn — 1681 — American Historians.\n\n'
     'Catholic Church — Jerusalem — Jesus — 33 — New Testament.\n'))


def _row_paragraphs(printed: str) -> tuple[str, str]:
    """A table printed a row to a line, and the same words a row to a paragraph."""
    return printed, "\n\n".join(" ".join(row.split()) for row in printed.splitlines()) + "\n"


# Chapter XXVI's list of homicides and its table of illegitimacy.
GIBBONS_HOMICIDES = _row_paragraphs(
    'Ireland: 19 homicides to the million of inhabitants\n'
    'France: 31\n'
    'England: 4\n')
GIBBONS_ILLEGITIMACY_PROTESTANT = _row_paragraphs(
    'Protestant.            Per cent.\n'
    'Holland                      4.0\n'
    'Switzerland                  5.5\n'
    'Prussia (Protestant)        10.0\n'
    'England and Wales            6.5\n'
    'Sweden and Norway            9.6\n'
    'Scotland                    10.1\n'
    'Denmark                     11.0\n'
    'German States               14.8\n'
    'Wurtemburg                  16.4\n')
GIBBONS_ILLEGITIMACY_CATHOLIC = _row_paragraphs(
    'Catholic.\n'
    'Italy                        5.1\n'
    'Spain                        5.5\n'
    'France                       7.2\n'
    'Prussia (Catholic)           6.5\n'
    'Belgium                      7.2\n'
    'Austria                     11.1\n'
    'Ireland                      3.0\n')
# A note's reference printed without its stop ("Heb. ii 11.").
GIBBONS_NOTE_266 = ("  266 Heb. ii 11.\n", "  266 Heb. ii. 11.\n")

# Chapter XXVI's table of convictions and executions: its column heads wrap over three
# lines and "Wales" falls under its row. Its printed words, a row to a paragraph.
GIBBONS_CONVICTIONS = (
    ("                     Convictions (and   Executions.\n"
     "                     sentences to\n"
     "                     death).\n"
     "1864.--France                       9             5\n"
     "1867.--England and                 27            10\n"
     "Wales\n"
     "Ireland                             3             0\n"),
    ("Convictions (and sentences to death). Executions.\n\n"
     "1864.--France 9 5\n\n"
     "1867.--England and Wales 27 10\n\n"
     "Ireland 3 0\n"))
GIBBONS_TABLE = ("Apostolic Church.         Catholic Church.          Protestant Churches.",
                 (0, 26, 52))


def _gibbons_chapters(root):
    state = {"chapter": False}

    def classify(k, text, unit):
        if text in _GIBBONS_UNITS:
            return _Unit(None, _GIBBONS_UNITS[text])
        if m := _GIBBONS_CHAPTER.match(text):
            state["chapter"] = True
            return _Unit(None, f"Chapter {m.group(1)}")
        if state["chapter"] and unit is not None and unit.body == 0:
            state["chapter"] = False
            # Each word after a dash opens a heading of its own (Chapter XIX's
            # "Grace—The Sacraments—Original Sin—…"); "Etc." keeps its point.
            title = re.sub(r"—(\w)", lambda m: "—" + m.group(1).upper(), _caps_title(text))
            unit.label += ". " + (title + "." if title.endswith(" Etc") else title)
            return "title"
        if (_GIBBONS_SECTION.match(text) and len(text) < 80) or text == _GIBBONS_CAPTION:
            return "subheading"
        return "text"

    return _plan_text(root, "pg27435.txt", classify, loose=False)


# Moral Philosophy: Ethics, Deontology and Natural Law (Stonyhurst Philosophical Series;
# the fourth edition, 1918): Rickaby's prefaces of 1905 and 1918 and the three Parts, a
# book each ("Part II. Deontology · Chapter VIII. Of the Natural Law of Conscience"), Part III
# numbering its chapters again from I. Left out (`TEXT_APPARATUS`): the title page and the
# censors', the contents and the index; Rickaby's notes (rule G). A chapter's number and its title in
# capitals lead it, level 1; its sections ("SECTION I.--Of Ends.") are level 2. Note 16's
# caller, which the transcription leaves out, is put back after the lines of Aeschylus it
# glosses, and notes 12 and 13, printed on adjacent lines, are parted
# (`ThmlWork.book_fixes`). Part III's one sentence of its own leads its first chapter, and
# its appendix, after the last chapter, is a chapter of its own (its "NOTE ON ROUSSEAU."
# level 2). The diagram in Part III, Chapter II, drawn in characters, is left out, and the
# formula under it is set as a line of text. The Addenda et Corrigenda of the 1918
# edition, printed before Part I, are a chapter of their own.
_RICKABY_PREFACES = {"PREFACE (1905).": "Preface (1905)",
                     "PREFACE TO THE FOURTH EDITION (1918)":
                         "Preface to the Fourth Edition (1918)"}
_RICKABY_PART = re.compile(r"^PART (I|II|III)\. (.+)\.$")
_RICKABY_CHAPTER = re.compile(r"^CHAPTER ([IVX]+)\.$")
# The diagram in Part III, Chapter II (an agent drawn along a line of means towards an end,
# an untoward circumstance pressing on it), drawn in characters: it cannot be set as text,
# and the paragraphs under it name each of its letters. Left out.
RICKABY_DIAGRAM = ('[Illustration:\n\n   C\n (   )\n   U\n   |\n   |\n   A-----------------------------------E(   )V\n]\n', "")
# The formula under the diagram, which the transcription sets as an illustration (and
# the reader would drop as one): "EV varies UC . AE over AU", set as a line of text.
RICKABY_FORMULA = ("[Illustration:\n              UC . AE\n  EV *varies* -------\n                AU\n]\n",
                   "EV varies (UC . AE) / AU.\n")
# Notes 12 and 13, printed on adjacent lines, are two notes.
RICKABY_NOTES_12_13 = ("[Footnote 12: Hannibal, B.C. 409, therefore not the victor of Cannae.]\n"
                       "[Footnote 13: Italics mine.]\n",
                       "[Footnote 12: Hannibal, B.C. 409, therefore not the victor of Cannae.]\n\n"
                       "[Footnote 13: Italics mine.]\n")
# The Addenda et Corrigenda entries applied to the text (`TEXT_FIXES`), by the page each
# names, which leave the chapter: the rest, his additions, stay. p. 151's rewrites a note,
# which is left out with the others, so it stays too.
RICKABY_CORRECTED = ("p. 43.", "p. 49,", "p. 79.", "p. 84,", "p. 85,", "p. 94,", "p. 95.",
                     "p. 103,", "p. 218,", "p. 237.", "p. 319,", "pp. 322-3.", "p. 323,",
                     "p. 347,")


def applied_corrigenda(file: str, texts: list[str]) -> set[int]:
    """The indices of `texts` (a Gutenberg text's paragraphs) that are Addenda et Corrigenda
    entries applied to the text (`RICKABY_CORRECTED`): left out, like the apparatus."""
    if file != "pg8103.txt":
        return set()
    start = texts.index("ADDENDA ET CORRIGENDA")
    end = texts.index("MORAL PHILOSOPHY.", start)
    return {k for k in range(start + 1, end) if texts[k].startswith(RICKABY_CORRECTED)}
RICKABY_NOTE_16 = ("  Old is this saying and old and old again.\n",
                   "  Old is this saying and old and old again. [Footnote 16]\n")


def _rickaby_chapters(root):
    paras = list(root[0])
    texts = [_text(p) for p in paras]
    apparatus = text_apparatus("pg8103.txt", texts) | applied_corrigenda("pg8103.txt", texts)
    state = {"book": None, "chapter": False}

    def classify(k, text, unit):
        if k in apparatus:
            return "drop"
        if text in _RICKABY_PREFACES:
            return _Unit(None, _RICKABY_PREFACES[text])
        if m := _RICKABY_PART.match(text):
            state["book"] = f"Part {m.group(1)}. {_caps_title(m.group(2))}"
            # Takes its first chapter's label; Part III's one sentence of its own leads
            # that chapter.
            return _Unit(state["book"], "Part", keep=1)
        if m := _RICKABY_CHAPTER.match(text):
            state["chapter"] = True
            return _Unit(state["book"], f"Chapter {m.group(1)}")
        if state["chapter"] and unit is not None and unit.body <= unit.keep:
            state["chapter"] = False
            unit.label += ". " + _caps_title(text)
            return "title"
        if text.startswith("SECTION ") and len(text) < 200:
            return "subheading"
        if text == "APPENDIX":                    # to Part III, after its last chapter
            return _Unit(state["book"], "Appendix")
        if text == "ADDENDA ET CORRIGENDA":
            return _Unit(None, "Addenda et Corrigenda")
        if text == "NOTE ON ROUSSEAU.":           # closing the Appendix
            return "subheading"
        return "text"

    return _text_chapters(_cut(paras, classify, "pg8103.txt", loose=False))


# Europe and the Faith (1920): Belloc's introduction and ten chapters. Left out
# (`TEXT_APPARATUS`): the title, its motto ("Sine auctoritate nulla vita", rule E), the
# byline and the contents; the book's title repeated over the first chapter; and his
# notes, printed inside his paragraphs ("[Footnote: …]", `NoteStyle.embedded`; rule G).
# A chapter's number and title, printed as one heading ("I WHAT WAS THE ROMAN
# EMPIRE?"), lead it, level 1; Chapter V's "THE EVIDENCE" is level 2.
_BELLOC_CHAPTER = re.compile(r"^(INTRODUCTION|[IVX]+) (.+)$")


def _belloc_chapters(root):
    def classify(k, text, unit):
        if _caps(text) and (m := _BELLOC_CHAPTER.match(text)):
            number = "Introduction" if m.group(1) == "INTRODUCTION" else m.group(1)
            # A word opening a quotation keeps its capital (III's "“Fall”").
            title = re.sub(r"“([a-z])", lambda x: "“" + x.group(1).upper(),
                           _caps_title(m.group(2)))
            return _Unit(None, f"{number}. {title}")
        if text == "THE EVIDENCE":
            return "subheading"
        return "text"

    return _plan_text(root, "pg8442.txt", classify, loose=False)


# Ten Reasons (Rationes Decem, 1581), in Joseph Rickaby's translation (his preface dated
# May 1910; the file names no publisher or year): Campion's preface, his ten Reasons and his
# conclusion. Left out (`TEXT_APPARATUS`): the title page, J. H. Pollen's introduction,
# the Latin text (rule E), Rickaby's preface, and "THE END."; Rickaby's notes (rule G),
# printed after the translation; the notes before it, Pollen's and the Latin text's, are
# not read (`NoteStyle.begin`). A Reason's number and its subject ("FIRST REASON",
# "HOLY WRIT") lead it, level 1.
_CAMPION_REASON = re.compile(rf"^({_ORDINAL}) REASON$")


def _campion_chapters(root):
    state = {"reason": False}

    def classify(k, text, unit):
        if text == "PREFACE.":
            return _Unit(None, "Preface")
        if text == "CONCLUSION":
            return _Unit(None, "Conclusion")
        if m := _CAMPION_REASON.match(text):
            state["reason"] = True
            return _Unit(None, f"{m.group(1).title()} Reason")
        if state["reason"] and unit is not None and unit.body == 0:
            state["reason"] = False
            unit.label += ". " + _caps_title(text)
            return "title"
        return "text"

    return _plan_text(root, "pg13133.txt", classify, loose=False)


# The Catholic Church and History (Macmillan, 1926; the Calvert Series, which Belloc
# edited): his editor's preface and the four chapters. Left out (`TEXT_APPARATUS`): the
# series page, the title page, the nihil obstat and imprimatur, the printing history and
# the unsigned preface, a synopsis in the third person; the title repeated over Chapter I;
# Chapter IV's diagram of the arguments, drawn with braces, which repeats the outline
# Chapter III gives in prose; and his notes, printed after the text (rule G). A chapter
# is headed by its number alone ("I"), level 1; in Chapter IV the two parts ("(I) THE
# MINOR OR MORAL ARGUMENT") are level 2 and their arguments ("(b) That the Church has
# maintained error …") level 3.
_HISTORY_CHAPTER = re.compile(r"^([IV]+)$")
_HISTORY_PARTS = ("(I) THE MINOR OR MORAL ARGUMENT", "II. THE MAJOR OR INTELLECTUAL ARGUMENT")
_HISTORY_ARGUMENTS = (
    "(a) That the Church has been historically wrong upon a number of facts: a Divine "
    "Authority would not go wrong in this fashion.",
    "(b) That the Church has maintained error after knowing it to be error: that it has lied.",
    "(c) That the Church is organised, therefore not of divine character.",
    "(a) The Protestant argument from History.",
    "(b) The Sceptical or Pagan objection from History.")


def _history_chapters(root):
    def classify(k, text, unit):
        if text == "EDITOR’S PREFACE":
            return _Unit(None, "Editor’s Preface")
        if m := _HISTORY_CHAPTER.match(text):
            return _Unit(None, m.group(1))
        if text in _HISTORY_PARTS:
            return "subheading"
        if text in _HISTORY_ARGUMENTS:
            return "minor"
        return "text"

    return _plan_text(root, "pg78085.txt", classify, loose=False)


# The Abiding Presence of the Holy Ghost in the Soul (Newman Bookshop; imprimatur 21 March
# 1918): Bede Jarrett's preface and his twenty-six short chapters, each under its own heading
# in capitals, level 1. Left out (`TEXT_APPARATUS`): the title page, the nihil obstats and
# imprimatur, the contents, and Leo XIII's encyclical on the Holy Spirit (Divinum Illud
# Munus, 1897) with its note, which the book prints first and the corpus holds from
# vatican.va (excerpt-only there). The preface's signature, place and date are text.


# The preface's signature and place, in capitals.
_JARRETT_SIGNATURE = frozenset({"BEDE JARRETT, O. P.", "THE RECTORY OF OUR LADY OF LOURDES,"})


def _jarrett_chapters(root):
    def classify(k, text, unit):
        if text == "PREFACE":
            return _Unit(None, "Preface")
        if text in _JARRETT_SIGNATURE:
            return "text"
        if _caps(text) and len(text) < 80:
            return _Unit(None, _caps_title(text))
        return "text"

    return _plan_text(root, "pg34855.txt", classify, loose=False)


# The Idea of a University (no title page in the file): the preface; the nine discourses
# of University Teaching; and University Subjects, its introductory letter, advertisement
# and ten lectures; and Newman's note on page 478. Left out: the title lines, contents,
# motto and dedication (an inscription in capitals), the index and Newman's footnotes
# (rule G). A discourse's or lecture's title is the line under its number.
_IDEA_NUMBER = re.compile(rf"^(Discourse|Lecture) ({_NEWMAN_ROMAN})\.$")
_IDEA_UNITS = {"PREFACE.": "Preface", "Introductory Letter.": "Introductory Letter",
               "Advertisement.": "Advertisement", "NOTE ON PAGE 478.": "Note on Page 478"}
# A lecture's sections: "§ 1." on a line of its own, its caption on the next ("In its
# relation to Religious Literature."), both level 2.
_IDEA_SECTION = re.compile(r"^§ \d+\.$")
# Lecture IV's dialogue and letters: its stage directions, set in italics, and the
# letters' salutations and signature, quoted in capitals, are text.
_IDEA_TEXT = {"A silence.", "A silence on both sides.", "\u201cMY DEAR SIR,", "\u201cSIR,",
              "\u201cROBERT.\u201d"}
_IDEA_BOOKS = {"UNIVERSITY TEACHING.": "University Teaching",
               "UNIVERSITY SUBJECTS, DISCUSSED IN OCCASIONAL LECTURES AND ESSAYS.":
                   "University Subjects"}


def _idea_chapters(root):
    state = {"book": None, "names": None, "caption": False}

    def classify(k, text, unit):
        if state["caption"]:
            state["caption"] = False
            return "subheading"
        if _IDEA_SECTION.match(text):
            state["caption"] = True
            return "subheading"
        if text in _IDEA_TEXT:
            return "text"
        if text in _IDEA_BOOKS:
            state["book"] = _IDEA_BOOKS[text]
            return _Unit(state["book"], state["book"])
        if text in _IDEA_UNITS:
            return _Unit(state["book"], _IDEA_UNITS[text])
        if m := _IDEA_NUMBER.match(text):
            state["names"] = f"{m.group(1)} {m.group(2)}"
            return _Unit(state["book"], state["names"])
        if state["names"] and unit is not None:
            unit.label = f"{state['names']}. {_caps_title(text.upper())}"
            state["names"] = None
            return "title"
        if _SALUTATION_LINE.match(text) or _DATE_LINE.match(text) \
                or text.startswith(("To The Right Honourable", "[November 1858.]")):
            return "text"
        return _numbered(text)

    return _plan_text(root, "pg24526.txt", classify, loose=False)


# An Essay in Aid of a Grammar of Assent (Burns, Oates, 1874): Parts I and II, their
# chapters and sections (§), and Newman's closing note. Left out: the title page, motto,
# contents and dedication (an inscription) and Newman's footnotes (rule G).
_GRAMMAR_PART = re.compile(r"^PART (I|II)\. (.+)$")
_GRAMMAR_CHAPTER = re.compile(rf"^Chapter ({_NEWMAN_ROMAN})\. (.+)$")
_GRAMMAR_SECTION = re.compile(r"^§ (\d+)\. (.+)$")


def _grammar_chapters(root):
    state = {"book": None, "chapter": None}

    def classify(k, text, unit):
        if m := _GRAMMAR_PART.match(text):
            state["book"] = f"Part {m.group(1)}"
            return _Unit(state["book"], state["book"])
        if m := _GRAMMAR_CHAPTER.match(text):
            state["chapter"] = m.group(1)
            return _Unit(state["book"], f"Chapter {m.group(1)}. {_caps_title(m.group(2))}")
        if m := _GRAMMAR_SECTION.match(text):
            return _Unit(state["book"], f"Chapter {state['chapter']}, § {m.group(1)}. "
                                        f"{_caps_title(m.group(2))}")
        if text == "NOTE.":
            return _Unit(None, "Note")
        return _numbered(text)

    return _plan_text(root, "pg34022.txt", classify, loose=False)


# --------------------------------------------------------------------------- Cloud, Hilton

# The Cloud of Unknowing (Underhill, 2nd ed., 1922, from British Museum MS. Harl. 674):
# the prayer on the prologue (iv), the prologue (v) and the 75 chapters (vii to lxxxi).
# Left out: the title page (i), Underhill's introduction and glossary (ii, iii), the
# manuscript's table of the chapters (vi, a list of the titles the chapters print) and
# CCEL's indexes. The manuscript's rubrics stay in the text, marked: the book's incipit
# and "Here Beginneth the Prologue" (`<h2>`, `<h3>` lines), each chapter's "HERE BEGINNETH
# THE FIRST CHAPTER" (level 1) and its title (`ChapterSummary`, level 1, which names the
# label). "HERE ENDETH THE CLOUD OF UNKNOWING." after the last chapter stays as text: a
# heading mark may not end a passage.
_CLOUD_CHAPTER = re.compile(r"^Chapter (\d+):")
_CLOUD_TITLES = frozenset({"ChapterSummary", "h3"})
# Paragraphs printed in capitals throughout that are no printer's opening, by (file,
# paragraph id): the Cloud's "HERE ENDETH THE CLOUD OF UNKNOWING."; The Everlasting
# Man's subtitles ("THE PLAN OF THIS BOOK", the appendices' "ON PREHISTORIC MAN").
_KEEP_CAPS = frozenset({("anonymous2-cloud.xml", "lxxxi-p13"),
                        ("chesterton-everlasting.xml", "iii-p1"),
                        ("chesterton-everlasting.xml", "vi-p1"),
                        ("chesterton-everlasting.xml", "vii-p1"),
                        ("chesterton-everlasting.xml", "v.vi-p27"),
                        ("chesterton-everlasting.xml", "v.vii-p47"),
                        # The Pensées' two fragments opening "II Macc."
                        ("pascal-pensees.xml", "xiv-p69"),
                        ("pascal-pensees.xml", "xiv-p120"),
                        # The Grounds of Faith's sections opening "II." and "III."
                        ("manning-grounds.xml", "iii.i-p11"), ("manning-grounds.xml", "iii.ii-p17"),
                        ("manning-grounds.xml", "iii.iii-p11"), ("manning-grounds.xml", "iii.iii-p19")})


def _cloud_chapters(root):
    out = []
    # The manuscript's table of the chapters, in order: each chapter's title as printed.
    table = [_text(p) for p in _div(root, "vi") if p.get("class") == "item2"]
    for div_id, label in (("iv", "Prayer on the Prologue"), ("v", "Prologue")):
        div = _div(root, div_id)
        lead = tuple((_text(h), 1) for h in div if h.tag in _HEAD_TAGS and _text(h))
        own = tuple((p.get("id"), 2, False) for p in div
                    if p.tag == "p" and p.get("class") == "h3" and _text(p))
        out.append((None, div, ChapterPlan(label=label, lead=lead, headings=own)))
    for div in root.iter("div1"):
        m = _CLOUD_CHAPTER.match(div.get("title") or "")
        if not m:
            continue
        rubric = next(_text(h) for h in div if h.tag in _HEAD_TAGS and _text(h))
        summary = next(p for p in div if p.get("class") == "ChapterSummary")
        # The file leaves chapters 56's and 66's title paragraphs empty (and gives 56 the
        # div title of 55); the manuscript's table of the chapters names them.
        title = _text(summary) or table[int(m.group(1)) - 1]
        full = f"Chapter {m.group(1)}. {' '.join(title.split()).rstrip('. ')}"
        label = _clip(full)
        heads = [(summary.get("id"), 1, label == full)] if _text(summary) else []
        out.append((None, div, ChapterPlan(label=label, lead=((rubric, 1),),
                                           headings=tuple(heads))))
    return out


# The Scale (or Ladder) of Perfection (Art and Book Company, 1901; Serenus Cressy's text of
# 1659, its publishers' note says): Books I and II, each in Parts, Chapters and sometimes
# Sections. Left out: the title page (i), the publishers' note (ii), the contents (iii),
# Dalgairns's essay on the spiritual life of mediaeval England (iv), the work's title line
# over Book I (the document's title) and CCEL's indexes. The headings are printed lines
# (`<h2>`-`<h5>`), not paragraphs, so each opens its first chapter's text, marked: the
# book's, the part's, the chapter's ("CHAPTER I: That the inward State …") and the
# section's, level 1 (`chapter_title` where the label holds the title whole). A chapter's number is its place (`n`); the file prints Book I
# Part I's seventeenth as "CHAPTER XV", which its place corrects.
# Hilton's 1901 printing cites a whole chapter in Arabic numerals and "St" without its stop
# ("1 Cor. 13.", "St Matt. 5."), which `scripture_reference(vulgate=True)` reads.
# The Pensées' notes cite "Ps. 119. 36." and "Matthew, 7:7," (scripture_notes); Webb's
# Devotions "Jerem. iii. 1." and "Cp. 1 Cor. ix. 7.".
_EDITION_REFERENCES = frozenset({"bernard-letters.xml", "hilton-ladder.xml", "hilton-treatise.xml",
                                 "pascal-pensees.xml", "anselm-devotions.xml"})
_SCALE_HEAD = re.compile(r"^(CHAPTER|SECTION) ([IVXL]+)\b:?\s*(.*)$")


def _scale_heading(h, n: str) -> tuple[str, str]:
    """A chapter's or section's printed line with its number by place, and its title."""
    text = _text(h)
    m = _SCALE_HEAD.match(text)
    if not m:
        raise ValueError(f"hilton-ladder.xml: unexpected heading {text!r}")
    kind, printed, title = m.groups()
    if printed != n.upper():
        text = f"{kind} {n.upper()}" + text[len(kind) + 1 + len(printed):]
    return text, title.rstrip(". ")


def _scale_chapters(root):
    out = []
    work = _div(root, "ii_1")
    for b, book in enumerate(_child_divs(work), 1):
        pending = [(_text(h), 1) for h in book if h.tag in _HEAD_TAGS and _text(h)]
        for part in _child_divs(book):
            pending += [(_text(h), 1) for h in part if h.tag in _HEAD_TAGS and _text(h)]
            where = f"Book {'I' * b}, Part {part.get('n').upper()}"
            for chapter in _child_divs(part):
                n = chapter.get("n")
                ch_line, ch_title = _scale_heading(chapter.find("h4"), n)
                sections = _child_divs(chapter) or _inline_sections(chapter)
                inner = chapter.find("h5")
                if sections:
                    pending.append((ch_line, 1))
                    for section in sections:
                        line, title = _scale_heading(section.find("h5"), section.get("n"))
                        full = (f"Chapter {n.upper()}, Section {section.get('n').upper()}. "
                                f"{title}")
                        label = _clip(full)
                        out.append((where, section, ChapterPlan(
                            label=label, lead=tuple(pending) + ((line, 1, label == full),))))
                        pending = []
                    continue
                if inner is not None:          # one section, printed in the chapter
                    line, title = _scale_heading(inner, "i")
                    full = f"Chapter {n.upper()}, Section I. {title}"
                    label = _clip(full)
                    lead = tuple(pending) + ((ch_line, 1), (line, 1, label == full))
                else:
                    full = f"Chapter {n.upper()}. {ch_title}"
                    label = _clip(full)
                    lead = tuple(pending) + ((ch_line, 1, label == full),)
                out.append((where, chapter, ChapterPlan(label=label, lead=lead)))
                pending = []
    return out


def _inline_sections(chapter) -> list:
    """A chapter that prints more than one section heading (`<h5>`) in its own body, with
    no section divs (Book I Part I ch. XV, Part II chs. I and II, Book II Part I ch. I),
    cut into a `<div5>` per section as the sectioned chapters have them: each from its
    heading to the next, id `<chapter id>.<n>` and its paragraphs renamed to match. A
    chapter with one section heading or none is left whole (empty list)."""
    kids = list(chapter)
    starts = [k for k, e in enumerate(kids) if e.tag == "h5" and _text(e)]
    if len(starts) < 2:
        return []
    old = chapter.get("id")
    out = []
    for n, (a, b) in enumerate(zip(starts, starts[1:] + [len(kids)])):
        sid = f"{old}.{_ROMAN[n].lower()}"
        section = Element("div5", {"id": sid, "n": _ROMAN[n].lower()})
        for e in kids[a:b]:
            chapter.remove(e)
            if e.get("id", "").startswith(old + "-"):
                e.set("id", sid + e.get("id")[len(old):])
            section.append(e)
        chapter.append(section)
        out.append(section)
    return out


def _child_divs(parent):
    return [d for d in parent if isinstance(d.tag, str) and d.tag.startswith("div")]


# Treatise Written to a Devout Man (Art and Book Company, 1901): its sixteen chapters
# (iii.i to iii.xvi). Left out: the title page (i), the contents (ii), the work's title
# and byline over Chapter I (iii's own lines) and CCEL's indexes. Each chapter's "CHAPTER
# I" line opens its text, level 1, and its title paragraph (`chtitle`) follows, level 1,
# naming the label.
def _treatise_chapters(root):
    out = []
    for chapter in _div2s(_div(root, "iii")):
        number = next(_text(h) for h in chapter if h.tag in _HEAD_TAGS and _text(h))
        m = re.fullmatch(r"CHAPTER ([IVXL]+)\.?", number)
        title = next(p for p in chapter if p.get("class") == "chtitle")
        if not m:
            raise ValueError(f"hilton-treatise.xml: unexpected heading {number!r}")
        full = f"Chapter {m.group(1)}. {_text(title).rstrip('. ')}"
        label = _clip(full)
        out.append((None, chapter, ChapterPlan(
            label=label, lead=((number, 1),),
            headings=((title.get("id"), 1, label == full),))))
    return out

# A paragraph the file closes mid-sentence: it ends on a lower-case word, a comma, a
# semicolon, a dash or the word "I", or the next part starts in lower case. A next part
# that opens with its section number ("25. The devils") is a paragraph of its own.
_OPEN_END = re.compile(r"(?:[a-z,;—-]|\bI)$")
_SECTION_START = re.compile(r"^\d+\.?\s")
# The classes a file gives its plain text paragraphs; any other class (a heading, an
# outline, a note) is never joined on.
_BODY_CLASSES = (None, "Body", "noindent")


# Files whose paragraphs split with nothing between are joined only when the second part
# runs on: Julian's lead-ins and Thérèse's addresses and signatures are lines of their own.
_RUN_ON_FILES = frozenset({"julian-revelations.xml", "therese-autobio.xml"})
# Files with no page breaks, whose paragraphs are the printed ones: nothing is rejoined
# (The Everlasting Man's four paragraphs that lack their full stop are not broken ones).
_NO_REJOIN_FILES = frozenset({"therese-poems.xml", "chesterton-everlasting.xml"})


def _rejoin_split_paragraphs(chapters, work: ThmlWork) -> int:
    """Join each paragraph of the chapters the build reads that the CCEL file splits at a
    page break (`<pb>` between two `<p>`; the Life, 25 times) back into one, so a
    sentence is not cut by a paragraph break. A paragraph the build drops by id
    (`NOT_BODY_PARAGRAPHS`) between the two parts is passed over. Returns how many were
    joined."""
    skipped = NOT_BODY_PARAGRAPHS.get(work.file, {})
    joined = 0
    for parent in chapters:
        kids = list(parent)
        k = 0
        while k < len(kids):
            first = kids[k]
            if first.tag != "p" or first.get("id") in skipped \
                    or first.get("class") == _HEAD_CLASS:
                k += 1
                continue
            j = k + 1
            while j < len(kids) and (kids[j].tag == "pb" or kids[j].get("id") in skipped):
                j += 1
            nxt = kids[j] if j < len(kids) else None
            head, tail = _text(first), _text(nxt) if nxt is not None else ""
            # Across a page break (or a dropped line) a paragraph ending mid-sentence or a
            # part starting in lower case is one paragraph; with nothing between, in the
            # files of `_RUN_ON_FILES`, only the second (an address's or a signature's
            # lines are paragraphs of their own there).
            broken = j > k + 1
            if nxt is not None and tail and not broken and work.file in _RUN_ON_FILES \
                    and not re.match(r"[a-z.,;:]", tail):
                k += 1
                continue
            if nxt is None or nxt.tag != "p" or not head or not tail \
                    or nxt.get("class") not in _BODY_CLASSES \
                    or _SECTION_START.match(tail) \
                    or not (_OPEN_END.search(head) or tail[0].islower()):
                k += 1
                continue
            _append(first, nxt)
            parent.remove(nxt)
            kids.pop(j)
            joined += 1
    return joined


# A class a file gives each line of a short verse quotation set as paragraphs (the
# Treatise's couplet from Pythagoras, II ch. xviii).
_VERSE_LINE_CLASSES = ("List7",)
# Verse lines a file sets as plain paragraphs, by `<p>` id: the Devout Life's closing
# couplet from St Francis's song (V ch. xviii).
_VERSE_LINES = {"desales-devout_life.xml": frozenset({"vii.xviii-p11", "vii.xviii-p12"}),
                # The Particular Examen's chart, a line of "G"s, one for each day.
                "ignatius-exercises.xml": frozenset(f"xii.ii-p{n}" for n in range(18, 29, 2))}
_VERSE_FILES = frozenset({"desales-love.xml", "desales-devout_life.xml",
                          "ignatius-exercises.xml"})


def _verse_blocks(chapters, work: ThmlWork) -> None:
    """Turn each verse quotation inside a chapter into a `<verse>` of `<l>` lines, which
    the builder reads as one paragraph, line by line, as it reads the Fathers' poems: a
    plain `<div>` of `<p>` lines (the Treatise's five, set as an indented block), and a
    run of `<p>` lines of a verse-line class or listed in `_VERSE_LINES`. Only the files
    in `_VERSE_FILES` print verse so."""
    if work.file not in _VERSE_FILES:
        return
    listed = _VERSE_LINES.get(work.file, frozenset())

    def is_line(block) -> bool:
        return block.tag == "p" and (block.get("class") in _VERSE_LINE_CLASSES
                                     or block.get("id") in listed)

    for chapter in chapters:
        kids = list(chapter)
        k = 0
        while k < len(kids):
            child = kids[k]
            if child.tag == "div" and all(line.tag == "p" for line in child):
                lines, run = list(child), [child]
            elif is_line(child):
                j = k
                while j < len(kids) and (is_line(kids[j]) or (
                        kids[j].tag == "p" and not _text(kids[j])
                        and j + 1 < len(kids) and is_line(kids[j + 1]))):
                    j += 1                    # an empty paragraph between lines passed over
                lines = run = kids[k:j]
            else:
                k += 1
                continue
            verse = Element("verse", {"id": child.get("id")})
            for line in lines:
                line.tag = "l"
                verse.append(line)
            verse.tail = run[-1].tail
            position = list(chapter).index(run[0])
            for gone in run:
                if gone in list(chapter):
                    chapter.remove(gone)
            chapter.insert(position, verse)
            kids = list(chapter)
            k = position + 1


def _append(first, nxt) -> None:
    """Move `nxt`'s text and children to the end of `first`, a space between."""
    text = " " + (nxt.text or "").lstrip()
    if len(first):
        first[-1].tail = (first[-1].tail or "").rstrip() + text
    else:
        first.text = (first.text or "").rstrip() + text
    first.extend(list(nxt))


# --------------------------------------------------------------------------- Caussade, de Sales, Chesterton

# Abandonment to Divine Providence (Benziger, 1887; McMahon's translation of the eighth
# French edition, as Henri Ramière revised it): its three books and their chapters. Ramière
# put the treatise in order, and the books, the chapters and their titles are his (the
# document's note says so); they are this edition's printed headings, so they stay in the
# text, marked level 1: the book's two lines ("Book First." and its title) over its first
# chapter, and each chapter's number and title. Left out: the title page, the imprimatur,
# Ramière's preface, the contents, his one note in the text (rule G keeps its count) and
# the appendix (other authors' methods and acts of abandonment, which he added).
_CAUSSADE_BOOK = re.compile(r"^Book (First|Second|Third)\.$")
def _caussade_chapters(root):
    paras = list(root[0])
    apparatus = text_apparatus("pg52057.txt", [_text(p) for p in paras])
    notes = _notes_in_place(paras, apparatus)
    state = {"book": None, "title": False}

    def classify(k, text, unit):
        if k in apparatus or k in notes:
            return "drop"
        if m := _CAUSSADE_BOOK.match(text):
            state["book"] = f"Book {'I' * (1 + ('First', 'Second', 'Third').index(m.group(1)))}"
            state["title"] = True             # the book's title line follows
            return _Unit(state["book"], state["book"])
        if m := _CHAPTER_LINE.match(text):
            state["title"] = True
            return _Unit(state["book"], f"Chapter {m.group(1)}")
        if state["title"]:
            state["title"] = False
            if unit.label.startswith("Chapter "):
                unit.label += ". " + text.rstrip(".")      # the chapter's title
            return "title"
        return "text"

    return _text_chapters(_cut(paras, classify, "pg52057.txt"))


# Maxims and Counsels of St. Francis de Sales for Every Day of the Year (Gill, 1884, second
# edition of McMahon's translation): the compiler's 401 maxims gleaned from the Saint's
# works, one chapter, each under its number ("1."), marked level 2. Left out: the title
# page, the imprimaturs, the compiler's introduction, the repeated title, the closing
# "LIVE JESUS!" and "God be Praised.", the printer's line and the transcriber's notes.
# The book prints maxims 181 and 182 again as 398 and 370; both stand as printed.
_MAXIM_NUMBER = re.compile(r"^\d{1,3}\.$")


def _maxims_chapters(root):
    paras = list(root[0])
    apparatus = text_apparatus("pg73661.txt", [_text(p) for p in paras])
    div = Element("div1", {"id": "u1", "title": "Maxims and Counsels"})
    heads = []
    for k, p in enumerate(paras):
        if k in apparatus:
            continue
        div.append(p)
        if _MAXIM_NUMBER.match(_text(p)):
            p.set("class", _HEADING_CLASS)
            heads.append((p.get("id"), 2, False))
    return [(None, div, ChapterPlan(label="Maxims and Counsels", headings=tuple(heads)))]


# St. Francis of Assisi (Hodder and Stoughton's People's Library, undated; first published
# 1923): its ten chapters, each under its heading ("Chapter I The Problem of St. Francis"),
# marked level 1. Left out: the transcriber's note, the title page, the contents and,
# after the text, the publisher's list of the library and its general preface.
_ST_FRANCIS_CHAPTER = re.compile(r"^Chapter ([IVX]+) (.+)$")


def _st_francis_chapters(root):
    def classify(k, text, unit):
        if m := _ST_FRANCIS_CHAPTER.match(text):
            return _Unit(None, f"Chapter {m.group(1)}. {m.group(2)}")
        return "text"

    return _plan_text(root, "pg63084.txt", classify)


# The Catholic Church and Conversion (Macmillan, 1926; the September 1927 printing): its
# six chapters, each under its number and title ("CHAPTER I" over "INTRODUCTORY: A NEW
# RELIGION"), both marked level 1. Left out: the Calvert Series pages, the title page,
# Hilaire Belloc's note as the series' editor, the contents, the half-title page before
# each chapter (its title again, between rules), the repeated title over the first
# chapter and the transcriber's notes.
_CONVERSION_CHAPTER = re.compile(r"^CHAPTER ([IVX]+)$")
_RULE = re.compile(r"^-{3,}$")


def _conversion_chapters(root):
    paras = list(root[0])
    texts = [_text(p) for p in paras]
    apparatus = text_apparatus("pg76305.txt", texts)

    def classify(k, text, unit):
        if k in apparatus or _RULE.match(text):
            return "drop"
        if _caps(text) and k + 1 < len(texts) and _RULE.match(texts[k + 1]):
            return "drop"                     # a half-title page: the next chapter's title
        if m := _CONVERSION_CHAPTER.match(text):
            return _Unit(None, f"Chapter {m.group(1)}")
        if unit is not None and unit.body == 0 and _caps(text):
            # The chapter's title, under its number ("Introductory: A New Religion").
            unit.label += ". " + re.sub(r"(?<=: )\w", lambda m: m.group().upper(), _title(text))
            return "heading"
        return "text"

    return _text_chapters(_cut(paras, classify, "pg76305.txt"))


# --------------------------------------------------------------------------- Balmes

# Protestantism and Catholicity Compared in Their Effects on the Civilization of Europe
# (1842–1844), in Hanford and Kershaw's translation from the French (1849) as revised for
# Murphy's Baltimore edition (second edition, 1851; Project Gutenberg eBook 50436): the
# author's preface, the seventy-three chapters, and his forty-one notes, printed after
# them, each a chapter ("Notes · Note 1"), with his appendix on Puigblanch, Villeneuve and
# Llorente, written for the French edition, among them after Note 26. A chapter's number
# and title in capitals lead it, level 1, as a note's heading ("NOTE 1, p. 26.") leads it;
# the heading over the notes leads the first; a heading inside a note ("TITLES OF THE
# POPE.") is level 2. Left out (`TEXT_APPARATUS`): the title page, the American editor's
# preface and notice of the author, the contents, the table of notes, the second appendix
# and the index; the transcriber's "[n]" and "[a]" pointing to the notes and to the second
# appendix, which the edition does not print (`NoteStyle.marks`); the footnotes ("[A]"
# to "[O]", rule G); and the Latin the notes quote, a paragraph at a time (rule E).
_BALMES_NOTE = re.compile(r"^NOTE (\d+), p\. \d+\.$")


def _balmes_title(text: str) -> str:
    """A chapter's title in capitals as a label: each part between dashes ("FANATICISM--ITS
    DEFINITION.--FANATICISM IN THE CATHOLIC CHURCH.") in title case, the dashes kept;
    "d'œil" as French prints it."""
    parts = re.split(r"(\.?--)", text.rstrip(". "))
    out = "".join(p if i % 2 else _caps_title(p) for i, p in enumerate(parts))
    return out.replace("Coup D'œil", "Coup d'œil")


def _balmes_chapters(root):
    state = {"book": None, "title": False}

    def classify(k, text, unit):
        if k + 1 in _BALMES_FOREIGN or k + 1 in _BALMES_LATIN:
            return "text"                     # withheld by the editor (rule E), unmarked
        if text == "AUTHOR'S PREFACE.":
            return _Unit(None, "Author's Preface")
        if m := _CHAPTER_LINE.match(text):
            state["title"] = True
            return _Unit(None, f"Chapter {m.group(1)}")
        if text == "NOTES.":
            state["book"] = "Notes"
            return _Unit("Notes", "Notes")                  # takes Note 1's label
        if m := _BALMES_NOTE.match(text):
            return _Unit("Notes", f"Note {m.group(1)}")
        if text == "APPENDIX.":                             # among the notes, after 26
            state["title"] = True
            return _Unit("Notes", "Appendix")
        if state["title"] and unit is not None and unit.body == 0:
            state["title"] = False
            unit.label += ". " + (_balmes_title(text) if _caps(text) else text.rstrip("."))
            return "title"
        if state["book"] and _caps(text) and len(text) < 60 and not text.endswith('"'):
            return "subheading"       # inside a note; not a letter's signature, in capitals
        return "text"

    return _plan_text(root, "pg50436.txt", classify)


# Fundamental Philosophy (Filosofía fundamental, Barcelona, 1846), in Henry F. Brownson's
# translation from the Spanish (New York, Sadlier, 1856; Project Gutenberg eBooks 48149 and
# 49244), a document a volume as printed: Books I to III, then IV to X. A Book's number
# and subject ("BOOK FIRST." "ON CERTAINTY.") lead its first chapter with that chapter's
# number and title, level 1 ("Book I. On Certainty · Chapter I. Importance and Utility of
# the Question of Certainty"); a heading in capitals inside a chapter ("FIRST
# PROPOSITION.") is level 2. Balmes's notes, printed after the volume's last chapter by
# Book and chapter ("NOTES TO BOOK FIRST." "ON CHAPTER I."), are chapters ("Notes to Book
# I · On Chapter I"; "Note to Book VIII · Note" where one stands unheaded), and his
# callers to them ("(1)") stay. Left out (`TEXT_APPARATUS`):
# the title page, the contents, O. A. Brownson's introduction, the book's title repeated
# under the first Book's heading, the volume's close and the transcriber's notes; the
# footnotes ("[1]", references, rule G); the paragraphs his notes quote untranslated
# (`_BALMES_FP_FOREIGN`, rule E), with Augustine's Latin and the speakers' lines over the
# French letters of Leibniz and Clarke (`_BALMES_FP_LATIN`).
_BALMES_FP_BOOK = re.compile(rf"^BOOK ({_ORDINAL})\.$")
_BALMES_FP_NOTES = re.compile(r"^NOTES? TO BOOK ([A-Z]+)\.$")
_BALMES_FP_ON = re.compile(r"^ON (CHAPTERS?) (.+?)\.?$")
# Volume II's rows of dots that cleaning would lose, read as ellipses (`book_fixes`): a
# run at a paragraph's end is dropped, a paragraph opening on one is joined to the one
# before, and spaced dots go. Book VIII, Chapter V's series printed in both directions
# (".......... e, d, c, b, | a, b, …"), and Chapter IX's continued to the right; the two
# quotations of Fichte in Book IX, Chapter XVIII that open on dots, the first after a
# printer's rule; Book X, Chapter VII's two terms set over two instants, a line each
# ("not-A .. A." over "M .... N.", text, though the second is in capitals); Book X,
# Chapter X's series "A. B. … F. . . . ."; and Chapter VII's series ending a sentence
# ("e.... According"), its stop kept after the ellipsis.
BALMES_FP_FIXES = (
    (".......... _e_, _d_, _c_, _b_, | _a_, _b_, _c_, _d_, _e_, ..........\n",
     "… _e_, _d_, _c_, _b_, | _a_, _b_, _c_, _d_, _e_, …\n"),
    ("Set us the series _a_, _b_, _c_, _d_, _e_, ..........\n",
     "Set us the series _a_, _b_, _c_, _d_, _e_, …\n"),
    ("supposed in the _me_....\n\n       *       *       *       *       *\n\n"
     "... \"The conception of reality",
     "supposed in the _me_ …\n\n       *       *       *       *       *\n\n"
     "… \"The conception of reality"),
    ("\n... \"If _me_ = _me_, all is supposed which is supposed in the _me_....\n",
     "\n… \"If _me_ = _me_, all is supposed which is supposed in the _me_ …\n"),
    ("  not-A .. A.\n  M .... N.\n", "  not-A … A.\n\n  M … N.\n"),
    ("B. C. D. E. F. . . . . . . . . . the motion", "B. C. D. E. F. … the motion"),
    ("_e_.... According", "_e_ …. According"))
# Volume I's "[to]", the transcriber's insertion (their notes: "The to has been added"),
# read without the transcriber's brackets.
BALMES_FP_TO = ("II. The relations of our organs [to] objects are intrinsically\n",
                "II. The relations of our organs to objects are intrinsically\n")
_BALMES_FP_FIGURE = frozenset({"not-A … A.", "M … N."})


def _balmes_fp_chapters(file: str):
    def chapters(root):
        paras = list(root[0])
        apparatus = text_apparatus(file, [_text(p) for p in paras])
        withheld = set(_BALMES_FP_FOREIGN[file] + _BALMES_FP_LATIN[file])
        state = {"book": None, "number": None, "title": False}

        def classify(k, text, unit):
            if k in apparatus or text == "FUNDAMENTAL PHILOSOPHY.":
                return "drop"
            if k + 1 in withheld:
                return "text"                 # withheld by the editor (rule E), unmarked
            if text in _BALMES_FP_FIGURE:     # Book X, Chapter VII's figure, in capitals
                return "text"
            if m := _BALMES_FP_BOOK.match(text):
                state["number"] = _ROMAN[_ORDINALS.index(m.group(1))]
                return _Unit(None, "Book")    # takes its first chapter's label
            if state["number"]:               # the Book's subject
                state["book"] = f"Book {state['number']}. {_caps_title(text.rstrip('.'))}"
                state["number"] = None
                return "heading"
            if m := _CHAPTER_LINE.match(text):
                state["title"] = True
                return _Unit(state["book"], f"Chapter {m.group(1)}")
            if m := _BALMES_FP_NOTES.match(text):
                word = text.split()[0].title()               # "Notes", or "Note" for one
                state["book"] = f"{word} to Book {_ROMAN[_ORDINALS.index(m.group(1))]}"
                return _Unit(state["book"], word)            # takes its first note's label
            if m := _BALMES_FP_ON.match(text):
                numbers = re.sub(r",? AND ", " and ", m.group(2).replace(".,", ","))
                return _Unit(state["book"], f"On {m.group(1).title()} {numbers}")
            if state["title"] and unit is not None and unit.body == 0:
                state["title"] = False
                # Book I, Chapter XIX's title is misprinted "I THINK: ITS--ANALYSIS."; its
                # label reads as the contents print it.
                unit.label += ". " + _balmes_title(text).replace(": Its--Analysis", ":--Its Analysis")
                return "title"
            return None

        return _text_chapters(_cut(paras, classify, file, loose=False))
    return chapters


# --------------------------------------------------------------------------- Hopkins

# Poems of Gerard Manley Hopkins, now first published, edited with notes by Robert Bridges
# (Humphrey Milford, 1918; Project Gutenberg eBook 22403): Hopkins's preface on his prosody,
# the Poems of 1876-1889 (Nos. 4 to 51) and the Unfinished Poems and Fragments (53 to 74;
# 73 and 74, two drafts from his papers, which the transcription lacks, are added from
# Wikisource's proofread transcription of the 1918 edition's scan, `ThmlWork.supplement`),
# each poem a chapter labelled by Bridges's number and its title, or its first line
# ("41. No worst, there is none"). A section's heading leads its first poem; a poem's
# number and title lead it, level 1, and its subtitle, a part ("PART THE FIRST") or an
# act is level 2. The poems are read as verse, a line a line (`verse` names the heading
# they start after). Left out (`TEXT_APPARATUS`): Bridges's dedication, sonnet and notes;
# the Early Poems and "Summa", written, or not shown to be written after, Hopkins's
# reception into the Church on 21 October 1866 (rule A); No. 67, given in facsimile; the
# transcriber's page numbers "(1)" to "(7)" in the preface and Bridges's two notes there ("* (*That is, the MS. …)"),
# by `NoteStyle.marks`, which spares Hopkins's own "(1) it is the rhythm …".
_HOPKINS_POEM = re.compile(r"^(\d+)(?: (.+))?$")
_HOPKINS_SECTIONS = {"POEMS 1876-1889": "Poems 1876–1889",
                     "UNFINISHED POEMS & FRAGMENTS": "Unfinished Poems and Fragments"}


def _first_line(paras, k: int) -> str:
    """An untitled poem's first line, the first of the verse at or after `k`, as its
    label, to its first stop: the printer's capitals on its opening words set as words
    ("NO worst, there is none." to "No worst, there is none"; "I WAKE and feel" to "I wake
    and feel")."""
    verse = next(p for p in paras[k:] if p.tag == "verse")
    words = re.split(r"(?<=[.!?]) ", _text(verse[0]))[0].rstrip(" .,;:!?-").split(" ")
    for i, word in enumerate(words):
        if not (len(word) > 1 and word.isupper()):
            if word != "I":
                break
            continue
        words[i] = word.capitalize() if i == 0 else word.lower()
    return " ".join(words)


def _hopkins_chapters(root):
    for elem in root[0]:
        # St. Winefred's Well's Act II and its scene, read as verse (three lines, the
        # scene in italics), are one line of the play's.
        if elem.tag == "verse" and _text(elem).startswith("Act II."):
            text = _text(elem)
            for child in list(elem):
                elem.remove(child)
            elem.tag, elem.text = "p", text
    paras = list(root[0])
    apparatus = text_apparatus("pg22403.txt", [_text(p) for p in paras])
    state = {"book": None}

    def classify(k, text, unit):
        if k in apparatus:
            return "drop"
        if text == "AUTHOR'S PREFACE":
            return _Unit(None, "Author's Preface")
        if text in _HOPKINS_SECTIONS:
            state["book"] = _HOPKINS_SECTIONS[text]
            return _Unit(state["book"], "Section")          # takes its first poem's label
        prose = paras[k].tag == "p"                # a verse block is the poem's lines
        if state["book"] and prose and (m := _HOPKINS_POEM.match(text)):
            title = m.group(2)
            nxt = paras[k + 1]
            if title is None and nxt.tag == "p" and nxt.get("class") != "italic":
                state["title"] = True           # its title is the next line (No. 28)
                return _Unit(state["book"], m.group(1))
            if title is None:                   # untitled, or No. 50's Latin title
                title = _first_line(paras, k + 1)
            elif _caps(title):
                title = _caps_title(title)
            # A title to its colon ("The Silver Jubilee: To James First Bishop of …").
            return _Unit(state["book"], f"{m.group(1)}. {title.split(':')[0].rstrip(';')}")
        if state.pop("title", False):
            unit.label += ". " + text
            return "title"
        if state["book"] and unit is not None and unit.body == 0 and prose \
                and not re.match(r"[A-Z]\. ", text):   # a speech of the play ("T. WHAT is it")
            return "subheading"                 # a subtitle, a part's or an act's line
        if state["book"] and (_caps(text) or text.startswith("Act II.")) and prose:
            return "subheading"                 # "PART THE SECOND", "THE GOLDEN ECHO"
        return "text"

    return _text_chapters(_cut(paras, classify, "pg22403.txt"), any_length=True)


# --------------------------------------------------------------------------- Thompson

# Francis Thompson's three books of poems in Burns and Oates's printings, Poems (1893; the
# 1909 printing, Project Gutenberg eBook 1469), Sister Songs (1895; the 1908 printing, eBook
# 1731) and New Poems (1897; the third edition, 1907, eBook 1471), and of Selected Poems
# (Methuen and Burns and Oates, 1908, eBook 41215) only the six poems first collected there
# after his death. Each poem is a chapter labelled by its title as the book's contents gives
# it, in its book's section ("Miscellaneous Poems · The Hound of Heaven"); a dedication and
# Thompson's preface to Sister Songs are chapters of their own. A section's heading leads its
# first poem; a poem's title leads it, level 1; a subtitle, a part ("PRELUDE.", "I."), a
# speaker ("Angels.") or an epigraph's author is level 2. The poems are read as verse, a line
# a line, after each book's first heading (`verse`); a long line the page turned over stands
# as two, as the transcriptions print it, and A Judgment in Heaven keeps Thompson's asterisks
# for the caesura. Left out: the title pages and contents (`TEXT_APPARATUS`), Thompson's notes
# and Meynell's in Selected (rule G), and the rest of Selected Poems.
_THOMPSON_SECTIONS = {
    "Love in Dian’s Lap.": "Love in Dian’s Lap", "Miscellaneous Poems.": "Miscellaneous Poems",
    "Poems on Children.": "Poems on Children", "SIGHT AND INSIGHT": "Sight and Insight",
    "A NARROW VESSEL.": "A Narrow Vessel", "MISCELLANEOUS ODES": "Miscellaneous Odes",
    "MISCELLANEOUS POEMS": "Miscellaneous Poems", "ULTIMA": "Ultima"}
# Each book's poems, by the title over each, as their contents name them.
_THOMPSON_POEMS = {
    "pg1469.txt": {
        "DEDICATION. TO WILFRID AND ALICE MEYNELL.": "Dedication",
        "I. BEFORE HER PORTRAIT IN YOUTH.": "I. Before Her Portrait in Youth",
        "II. TO A POET BREAKING SILENCE.": "II. To a Poet Breaking Silence",
        "III. “MANUS ANIMAM PINXIT.”": "III. Manus Animam Pinxit",
        "IV. A CARRIER SONG.": "IV. A Carrier-Song",
        "V. SCALA JACOBI PORTAQUE EBURNEA.": "V. Scala Jacobi Portaque Eburnea",
        "VI. GILDED GOLD.": "VI. Gilded Gold", "VII. HER PORTRAIT.": "VII. Her Portrait",
        "EPILOGUE.": "Epilogue",
        "TO THE DEAD CARDINAL OF WESTMINSTER.": "To the Dead Cardinal of Westminster",
        "A FALLEN YEW.": "A Fallen Yew", "DREAM-TRYST.": "Dream-Tryst",
        "A CORYMBUS FOR AUTUMN.": "A Corymbus for Autumn",
        "THE HOUND OF HEAVEN.": "The Hound of Heaven",
        "A JUDGMENT IN HEAVEN.": "A Judgment in Heaven", "DAISY.": "Daisy",
        "THE MAKING OF VIOLA.": "The Making of Viola",
        "TO MY GODCHILD FRANCIS M. W. M.": "To My Godchild",
        "THE POPPY. TO MONICA.": "To Poppy",
        "TO MONICA THOUGHT DYING.": "To Monica Thought Dying"},
    "pg1731.txt": {"PREFACE": "Preface",
                   # The dedication leads the poem, with its title and "The Proem".
                   "To Monica and Madeline (Sylvia) Meynell": "The Proem",
                   "Part the First": "Part the First", "Part the Second": "Part the Second",
                   "Inscription": "Inscription"},
    "pg1471.txt": {
        "DEDICATION": "Dedication", "THE MISTRESS OF VISION.": "The Mistress of Vision",
        "CONTEMPLATION": "Contemplation", "‘BY REASON OF THY LAW’": "‘By Reason of Thy Law’",
        "THE DREAD OF HEIGHT": "The Dread of Height", "ORIENT ODE": "Orient Ode",
        "NEW YEAR’S CHIMES.": "New Year’s Chimes",
        "FROM THE NIGHT OF FOREBEING AN ODE AFTER EASTER": "From the Night of Forebeing",
        "ANY SAINT": "Any Saint", "ASSUMPTA MARIA": "Assumpta Maria",
        "THE AFTER WOMAN": "The After Woman", "GRACE OF THE WAY": "Grace of the Way",
        "RETROSPECT": "Retrospect",
        "A GIRL’S SIN I.—IN HER EYES": "A Girl’s Sin—in her Eyes",
        "A GIRL’S SIN II.—IN HIS EYES": "A Girl’s Sin—in his Eyes",
        "LOVE DECLARED": "Love Declared", "THE WAY OF A MAID": "The Way of a Maid",
        "BEGINNING OF END": "Beginning of the End", "PENELOPE": "Penelope",
        "THE END OF IT": "The End of it", "EPILOGUE": "Epilogue",
        "ODE TO THE SETTING SUN": "Ode to the Setting Sun",
        "A CAPTAIN OF SONG": "A Captain of Song", "AGAINST URANIA": "Against Urania",
        "AN ANTHEM OF EARTH": "An Anthem of Earth",
        "‘EX ORE INFANTIUM’": "‘Ex Ore Infantium’", "A QUESTION": "A Question",
        "FIELD-FLOWER": "Field-flower", "THE CLOUD’S SWAN-SONG": "The Cloud’s Swan-Song",
        "TO THE SINKING SUN": "To the Sinking Sun", "GRIEF’S HARMONICS": "Grief’s Harmonics",
        "MEMORAT MEMORIA": "Memorat Memoria", "JULY FUGITIVE": "July Fugitive",
        "TO A SNOW-FLAKE": "To a Snow-flake", "NOCTURN": "Nocturn",
        "A MAY BURDEN": "A May Burden", "A DEAD ASTRONOMER": "A Dead Astronomer",
        "‘CHOSE VUE’": "‘Chose Vue’", "‘WHERETO ART THOU COME?’": "‘Whereto art thou come’",
        "HEAVEN AND HELL": "Heaven and Hell", "TO A CHILD": "To a Child", "HERMES": "Hermes",
        "HOUSE OF BONDAGE": "House of Bondage", "THE HEART": "The Heart",
        "A SUNSET": "A Sunset", "HEARD ON THE MOUNTAIN": "Heard on the Mountain",
        "LOVE’S ALMSMAN PLAINETH HIS FARE": "Love’s Almsman Plaineth his Fare",
        "A HOLOCAUST": "A Holocaust", "BENEATH A PHOTOGRAPH": "Beneath a Photograph",
        "AFTER HER GOING": "After her Going", "MY LADY THE TYRANNESS": "My Lady the Tyranness",
        "UNTO THIS LAST": "Unto this Last", "ULTIMUM": "Ultimum", "ENVOY": "Envoy"},
    "pg41215.txt": {
        "LINES": "Lines: To W.M.",
        'From "THE VICTORIAN ODE"': 'From "The Victorian Ode"', "ST MONICA": "St Monica",
        "BUONA NOTTE": "Buona Notte", "ARAB LOVE SONG": "Arab Love Song",
        "THE KINGDOM OF GOD": "The Kingdom of God"},
}
# Lines that look like headings and are text: an epigraph's author is level 2 by the rule
# below; a dedication's signature is text.
_THOMPSON_TEXT = frozenset({"F. T.", "FRANCIS THOMPSON.", "1895."})
_THOMPSON_SUBTITLES = frozenset({"Angels.", "The Proem", "SISTER SONGS An Offering to Two Sisters",
                                 "Written for the Queen's Golden Jubilee Day, 1897", "To W.M."})
# Prose the books set among the poems, which the verse reading would keep line by line,
# the transcriber's wrap a line break: New Poems' notes (under its dedication, on Heard on
# the Mountain's metre, on A May Burden's French original), its prose epigraphs (Wisdom
# over Sight and Insight, St John over The Dread of Height, A Holocaust's) and The Heart's
# subtitle, and Buona Notte's headnote's letter (the headnote's own line is one line,
# already prose). Read as paragraphs.
_THOMPSON_PROSE = ("Note.—This dedication", "(The metre of the second",
                   "NOTE. The first two stanzas", "‘Wisdom is easily seen",
                   "If ye were blind, ye should have no sin", "‘No man ever attained supreme",
                   "(To my Critic, who had objected", '"Why do you talk of never enjoying')


def _thompson_chapters(file: str):
    poems = _THOMPSON_POEMS[file]

    def chapters(root):
        for elem in root[0]:
            if elem.tag == "verse" and _text(elem).startswith(_THOMPSON_PROSE):
                text = _text(elem)
                for child in list(elem):
                    elem.remove(child)
                elem.tag, elem.text = "p", text
        paras = list(root[0])
        apparatus = text_apparatus(file, [_text(p) for p in paras])
        # Selected's six poems all stand in its Miscellaneous Poems, whose heading is
        # left out with the poems before them.
        state = {"book": "Miscellaneous Poems" if file == "pg41215.txt" else None,
                 "epilogues": 0}

        def classify(k, text, unit):
            if k in apparatus:
                return "drop"
            if text in _THOMPSON_SECTIONS:
                state["book"] = _THOMPSON_SECTIONS[text]
                # Takes its first poem's label; Sight and Insight's epigraph (a verse and its
                # source, "WISDOM, vi.") leads that poem.
                return _Unit(state["book"], "Section", keep=2)
            if text in poems and paras[k].tag == "p":
                if unit is not None and unit.label != "Section":
                    unit.keep = 0           # a section's allowance does not pass to its poems
                label = poems[text]
                if file == "pg1469.txt" and label == "Epilogue":
                    state["epilogues"] += 1          # Love in Dian's Lap's, then the Judgment's
                    label = ("Epilogue to the Poet’s Sitter" if state["epilogues"] == 1
                             else "Epilogue to A Judgment in Heaven")
                if label in ("Dedication", "Preface"):
                    state["book"] = None
                return _Unit(state["book"], label)
            if paras[k].tag == "p" and text not in _THOMPSON_TEXT and (
                    _caps(text) or _SECTION_NUMBER.match(text)   # Sister Songs' "2."
                    or paras[k].get("class") == "italic"
                    or text in _THOMPSON_SUBTITLES):
                return "subheading"
            return "text"

        return _text_chapters(_cut(paras, classify, file), any_length=True)

    return chapters


# --------------------------------------------------------------------------- Patmore

# Coventry Patmore's The Unknown Eros in its third edition (George Bell, 1890; Project
# Gutenberg eBook 13672), to which he added Amelia and his other poems in the same
# "catalectic" verse: his preface, the Proem, the odes of Books I and II, and "Amelia,
# etc.", each ode a chapter labelled by its number and title ("Book I · X. The Toys"); the
# book's title, with its motto, leads the Proem. Read as verse, a paragraph of the ode a
# block (`verse`). Patmore's three notes leave (rule G). And his essays Principle in Art
# (George Bell, 1889; eBook 57192): his preface and the twenty-five essays, each a chapter
# ("XXIV. Architectural Styles"); a number over text inside an essay is a section, level 2.
# The nine odes of 1868 (five in Book I, four in Book II) are dated 1868, as Champneys
# dates them, after his reception in 1864 (Carter, 6 Dec 2026; R1 addendum).
_PATMORE_POEM = re.compile(r"^([IVX]+)\.\s+(.+?)\.?$")
_PATMORE_SECTIONS = {"BOOK I.": "Book I", "BOOK II.": "Book II", "AMELIA, ETC.": "Amelia, etc."}
_PATMORE_AMELIA = frozenset({"AMELIA.", "L'ALLEGRO.", "REGINA COELI.", "THE OPEN SECRET.",
                             "VENUS AND DEATH.", "MIGNONNE.", "ALEXANDER AND LYCON.",
                             "SEMELE."})
_ESSAY_NUMBER = re.compile(r"^[IVX]+$")


def _patmore_title(text: str) -> str:
    """A title in capitals as a label: a word after an opening quotation mark or "L'" set
    as a word ("'IF I WERE DEAD.'" to "'If I Were Dead'", "L'Allegro"), without the stop the
    heading prints inside the quotation, as the contents prints it."""
    out = _caps_title(text.rstrip(". "))
    out = re.sub(r"(^|\s)(['‘“]|L')(\w)", lambda m: m.group(1) + m.group(2) + m.group(3).upper(),
                 out)
    return re.sub(r"[.!?]?(['’”])$", lambda m: ("!" if m.group(0).startswith("!") else "")
                  + m.group(1), out)


def _unknown_eros_chapters(root):
    paras = list(root[0])
    apparatus = text_apparatus("pg13672.txt", [_text(p) for p in paras])
    state = {"book": None}

    def classify(k, text, unit):
        if k in apparatus:
            return "drop"
        if text == "PREFACE TO THIRD EDITION.":
            return _Unit(None, "Preface to the Third Edition")
        if text == "THE UNKNOWN EROS":
            return _Unit(None, "Proem")           # the book's title and motto lead it
        if text in _PATMORE_SECTIONS:
            state["book"] = _PATMORE_SECTIONS[text]
            return _Unit(state["book"], "Section")
        if paras[k].tag == "p" and state["book"] == "Amelia, etc." and text in _PATMORE_AMELIA:
            return _Unit(state["book"], _patmore_title(text))
        if paras[k].tag == "p" and state["book"] in ("Book I", "Book II") \
                and (m := _PATMORE_POEM.match(text)):
            return _Unit(state["book"], f"{m.group(1)}. {_patmore_title(m.group(2))}")
        if text == "COVENTRY PATMORE. HASTINGS, 1890.":
            return "text"                         # the preface's signature
        if paras[k].tag == "p" and (_caps(text) and len(text) < 60):
            return "subheading"                   # "PROEM.", "A PROLOGUE."
        return "text"

    return _text_chapters(_cut(paras, classify, "pg13672.txt"), any_length=True)


def _principle_in_art_chapters(root):
    paras = list(root[0])
    texts = [_text(p) for p in paras]
    apparatus = text_apparatus("pg57192.txt", texts)
    state = {"title": False}

    def classify(k, text, unit):
        if k in apparatus:
            return "drop"
        if text == "PREFACE":
            return _Unit(None, "Preface")
        if _ESSAY_NUMBER.match(text) and k + 1 < len(texts) and _caps(texts[k + 1]) \
                and not _ESSAY_NUMBER.match(texts[k + 1]):
            state["title"] = True
            return _Unit(None, text)              # an essay: its number, then its title
        if state.pop("title", False):
            unit.label += ". " + _patmore_title(text)
            return "title"
        if _ESSAY_NUMBER.match(text):
            return "subheading"                   # a section of an essay
        return "text"

    return _text_chapters(_cut(paras, classify, "pg57192.txt"))


# --------------------------------------------------------------------------- Gerontius

# The Dream of Gerontius (1865), in Maurice Francis Egan's edition (Longmans, 1903; the
# February 1910 printing, Project Gutenberg eBook 48927): the poem's seven sections, each
# a chapter labelled by its mark ("§ 1"), the poem's title leading the first; each
# speaker's name ("GERONTIUS", "THE PRIEST", "FIRST CHOIR OF ANGELICALS") marked level 2
# over the lines it heads. The verse keeps its lines (`gutenberg_text`, `verse`), without
# the line numbers printed beside them; the Psalm the Angels sing in § 7 is set as prose
# verses, as the edition prints it. Left out: the frontispiece, title page, Newman's Latin
# dedication (rule E), Egan's introduction, his notes (rule G) and what they run on into.
# The file prints "§" as "ß" and "ï" as "Ô" (`TEXT_FIXES`).
_GERONTIUS_SECTION = re.compile(r"^§ (\d)$")
# Two page breaks the file prints as stanza breaks inside a sentence ("That masterful
# negation and collapse / Of all that makes me man", § 1; the Angel's "Softly and gently,
# dearly-ransomed soul, / In my most loving arms", § 7): each block runs on into the next.
_GERONTIUS_RUN_ON = ("p134", "p307")


def _gerontius_run_on(div):
    kids = list(div)
    for pid in _GERONTIUS_RUN_ON:
        k = next(i for i, el in enumerate(kids) if el.get("id") == pid)
        first, nxt = kids[k], kids[k + 1]
        if first.tag == "p":                 # one line, read as a paragraph
            line = Element("l")
            line.text, first.text = first.text, None
            for child in list(first):
                first.remove(child)
                line.append(child)
            first.tag = "verse"
            first.attrib.pop("class", None)
            first.append(line)
        for line in list(nxt):
            first.append(line)
        div.remove(nxt)
        kids = list(div)


def _gerontius_chapters(root):
    _gerontius_run_on(root[0])

    def classify(k, text, unit):
        if text == "THE DREAM OF GERONTIUS":
            return _Unit(None, "§ 1")             # the title leads the first section
        if m := _GERONTIUS_SECTION.match(text):
            return _Unit(None, f"§ {m.group(1)}")
        if _caps(text):
            return "subheading"                    # a speaker's name
        return "text"

    return _plan_text(root, "pg48927.txt", classify, any_length=True)
# --------------------------------------------------------------------------- Tauler

# John Tauler's sermons in Arthur Wollaston Hutton's The Inner Way (Methuen, 1901; the 1909
# edition): only those of the first printed edition (Leipzig, 1498), which scholarship holds
# to be Tauler's, and the three Instructions on confession printed with them (Vetter 58-60;
# Carter, 4 Dec 2026). Left out: the title pages, Hutton's introduction, the sermons first
# printed at Basle (1521) or Cologne (1543), I, IV to IX, XII, XIII, XV and XXVI to XXXIV
# (Sermon V is Eckhart's, VII holds an Eckhart fragment, IX and XIII are of uncertain
# authorship, the rest pseudo-Tauler; R1 addendum, 4 Dec 2026), each sermon's Latin text
# (its English follows, rule E) and the notes (rule G). Each sermon's lines ("SERMON II", its
# feast) lead it, level 1, the feast repeating the label; the edition's argument under them
# is level 2. The checks read only the divs built (`TAULER_SCOPE`).
TAULER_SCOPE = TAULER_SERMONS + ("xl",)
# Sermon XI's first note, "Matt. xi. II.", prints verse 11 as a Roman II; Sermon XIV's note
# on "God forbid that I should glory save in the Cross" cites Ephesians for Galatians vi. 14.
_TAULER_NOTE_FIXES = {"xiv-p4.1": ("Matt. xi. II.", "Matt. xi. 11."),
                      "xvii-p16.1": ("Eph. vi. 14.", "Gal. vi. 14.")}
_TAULER_HEADS = ("h2", "h3", "h4", "h5")       # a feast line is set as small as h5


def _tauler_plan(div, lead=()):
    heads = [_text(h) for h in div if h.tag in _TAULER_HEADS and _text(h)]
    number, feast = heads[0], heads[1:]
    label = _clip(". ".join([_title(number)] + [_title(f).rstrip(".") for f in feast]))
    own = tuple((h, 1, k == len(heads) - 1) for k, h in enumerate(heads))   # the last, the title
    argument = tuple((p.get("id"), 2, False) for p in div
                     if p.tag == "p" and p.get("class") == "ChapterSummary" and _text(p))
    return (None, div, ChapterPlan(label=label, lead=tuple(lead) + own, headings=argument))


def _tauler_chapters(root):
    for note in root.iter("note"):
        if fix := _TAULER_NOTE_FIXES.get(note.get("id")):
            # One paragraph, its reference split by a <scripRef>: set it whole.
            (para,) = [e for e in note if e.tag == "p"]
            if _text(para) != fix[0]:
                raise ValueError(f"tauler-inner_way.xml: note {note.get('id')} reads "
                                 f"{_text(para)!r}")
            for child in list(para):
                para.remove(child)
            para.text = fix[1]
    out = [_tauler_plan(_div(root, key)) for key in TAULER_SERMONS]
    group = _div(root, "xl")
    lead = [(h, 1) for h in (_text(e) for e in group if e.tag in _TAULER_HEADS) if h]
    for k, div in enumerate(_div2s(group)):
        out.append(_tauler_plan(div, lead if k == 0 else ()))
    return out


# --------------------------------------------------------------------------- Ruusbroec

# John of Ruusbroec's Adornment of the Spiritual Marriage (in three books), The Sparkling
# Stone and The Book of Supreme Truth, in C. A. Wynschenk Dom's translation, edited by
# Evelyn Underhill (Dent, 1916): each a work (D6), its title over its first chapter. A
# chapter's lines ("CHAPTER I", its title) lead it, level 1, the title as the label's; a
# book's lines ("HERE BEGINS", "THE FIRST BOOK") lead its first chapter, and the first book's
# prologue is the book div's own text. One chapter (Book I, IX) prints its title as a
# paragraph in capitals, marked the same. Left out: the title page, the contents, Underhill's
# introduction (`editorial_divs.json`), the Adornment's text in Latin before its English
# (rule E), the lines printed after a book's or a work's last paragraph ("The end of the
# first book", "HERE ENDS THE BOOK OF THE ADORNMENT …") and the notes (rule G). Headings
# printed between a chapter's paragraphs stay, level 2.
_RUUSBROEC_WORKS = (("iv", "The Adornment of the Spiritual Marriage"),
                    ("v", "The Sparkling Stone"), ("vi", "The Book of Supreme Truth"))
_RUUSBROEC_HEADS = ("h1", "h2", "h3")


def _ruusbroec_plan(book, div, work_key, work_label, lead=()):
    heads = _opening_heads(div, _RUUSBROEC_HEADS)
    if len(heads) == 1:
        first = next((p for p in div if p.tag == "p" and _text(p)), None)
        if first is not None and _caps(_text(first)):
            # Book I, IX prints its title as a paragraph in capitals: it leads the
            # chapter as a heading line, as the others' do.
            div.remove(first)
            heads.append(_text(first))
    number, title = heads[0], (heads[1] if len(heads) > 1 else None)
    label = _title(number.rstrip(". "))
    if title:
        label += ". " + _caps_title(title)
    own = tuple((h, 1, k == len(heads) - 1) for k, h in enumerate(heads))
    # Headings printed between the chapter's paragraphs (Book II, LXIII's "The Gift of
    # Fear" and the six after it) become paragraphs of their own, level 2; a line after the
    # last paragraph closes a book or a work ("HERE ENDS …") and goes.
    kids = list(div)
    texts = [k for k, el in enumerate(kids) if el.tag == "p" and _text(el)]
    inner = []
    for k, el in enumerate(kids):
        if el.tag in _RUUSBROEC_HEADS and _text(el) and texts and texts[0] < k < texts[-1]:
            para = Element("p", {"id": el.get("id"), "class": _HEAD_CLASS})
            para.text = _text(el)
            div.remove(el)
            div.insert(k, para)
            inner.append((el.get("id"), 2, False))
    return (book, div, ChapterPlan(label=_clip(label), lead=tuple(lead) + own,
                                   headings=tuple(inner), work_key=work_key,
                                   work_label=work_label))


def _ruusbroec_chapters(root):
    out = []
    for key, name in _RUUSBROEC_WORKS:
        work = _div(root, key)
        pending = [(h, 1) for h in _opening_heads(work, _RUUSBROEC_HEADS)]
        parts = _div2s(work)
        books = [d for d in parts if [c for c in d if isinstance(c.tag, str) and c.tag == "div3"]]
        if not books:                              # The Sparkling Stone, Supreme Truth
            for k, chapter in enumerate(parts):
                out.append(_ruusbroec_plan(None, chapter, key, name, pending if k == 0 else ()))
            continue
        for book_div in books:
            heads = _opening_heads(book_div, _RUUSBROEC_HEADS)
            book = _caps_title(next(h for h in heads if h.startswith("THE ")))
            chapters = [c for c in book_div if isinstance(c.tag, str) and c.tag == "div3"]
            if any(p.tag == "p" and _text(p) for p in book_div):
                # The first book's prologue: the book div's own text, under its lines.
                out.append((book, book_div, ChapterPlan(
                    label="Prologue", lead=tuple(pending) + tuple(
                        (h, 1, h.startswith("PROLOGUE")) for h in heads),
                    work_key=key, work_label=name)))
                pending = []
                lead_next = ()
            else:
                lead_next = tuple(pending) + tuple((h, 1) for h in heads)
                pending = []
            for k, chapter in enumerate(chapters):
                out.append(_ruusbroec_plan(book, chapter, key, name, lead_next if k == 0 else ()))
    return out


# --------------------------------------------------------------------------- Rolle

# Richard Rolle's The Fire of Love and The Mending of Life, in Richard Misyn's English of
# 1434-1435 as Frances Comper modernized it (Methuen, 1914; the 1920 edition): each a work
# (D6). The Fire of Love is Rolle's prologue and its two books, its chapters each under
# "CHAPTER I" and its rubric in capitals (the edition's ChapterSummary), both level 1, the
# rubric as the label's title; the edition's title lines lead the prologue and the first
# chapter of each work. Left out: the title page, Comper's introduction, abbreviations and
# prefaces, the Office of Rolle (its Legenda and Miracles, the Hampole nuns' liturgy for
# him, not his), Misyn's prologue (the translator's), Comper's notes, bibliography and
# glossary at the end (`editorial_divs.json`) and the notes (rule G).
def _rolle_plan(book, div, key, name, lead=()):
    heads = _opening_heads(div)
    title_p = next((p for p in div if p.tag == "p" and _text(p)), None)
    if title_p is None or not _caps(_text(title_p)):
        title_p = None
    label = _title(heads[-1].rstrip(". "))
    if title_p is not None:
        label += ". " + _caps_title(_text(title_p).rstrip(". "))
    own = tuple((h, 1, title_p is None and k == len(heads) - 1) for k, h in enumerate(heads))
    return (book, div, ChapterPlan(
        label=_clip(label), lead=tuple(lead) + own, work_key=key, work_label=name,
        headings=((title_p.get("id"), 1, True),) if title_p is not None else ()))


def _rolle_chapters(root):
    out = []
    # The Fire of Love: Rolle's prologue (the edition's title over Misyn's and Rolle's
    # prologues leads it), then the two books.
    title = [(h, 1) for h in _opening_heads(_div(root, "vii"))]
    prologue = _div(root, "vii.ii")
    out.append((None, prologue, ChapterPlan(
        label="Prologue", lead=tuple(title) + tuple(
            (h, 1, True) for h in _opening_heads(prologue)),
        work_key="viii", work_label="The Fire of Love")))
    fire = _div(root, "viii")
    pending = [(h, 1) for h in _opening_heads(fire)]
    for book_div in _div2s(fire):
        heads = _opening_heads(book_div)
        book = _title(heads[0].rstrip(". "))
        lead = pending + [(h, 1) for h in heads]
        pending = []
        for k, chapter in enumerate(d for d in book_div if isinstance(d.tag, str)
                                    and d.tag == "div3"):
            out.append(_rolle_plan(book, chapter, "viii", "The Fire of Love",
                                   lead if k == 0 else ()))
    mending = _div(root, "ix")
    lead = [(h, 1) for h in _opening_heads(mending)]
    # Comper's notes, bibliography and glossary stand in the last div after the twelve
    # chapters ("Notes", ix.xiii; `editorial_divs.json`).
    chapters = [d for d in _div2s(mending) if (d.get("title") or "").startswith("CHAPTER")]
    for k, chapter in enumerate(chapters):
        out.append(_rolle_plan(None, chapter, "ix", "The Mending of Life",
                               lead if k == 0 else ()))
    return out


# --------------------------------------------------------------------------- The Cell of Self-Knowledge

# The Cell of Self-Knowledge: the seven treatises Henry Pepwell printed in 1521, in Edmund
# G. Gardner's edition (Chatto & Windus, 1910). Six are built, each a work (D6) credited as
# Gardner and later scholarship hold: Benjamin, an English version of Richard of Saint
# Victor's Benjamin Minor with a close of the translator's own (anonymous, as the Cloud's
# author is), in its ten chapters; Catherine of Siena's Divers Doctrines (from Raymond of
# Capua's Life, by way of Caxton); Walter Hilton's Song of Angels; and the Epistle of
# Prayer, the Epistle of Discretion and the treatise Of Discerning of Spirits, by the author
# of The Cloud of Unknowing. Each piece's title line leads it, level 1, and Pepwell's rubric
# under it ("HERE FOLLOWETH …") is level 2; Benjamin's chapters are each under "CAPITULUM I"
# and their title in capitals. Left out: the title page, Gardner's introduction, the third
# treatise (the extracts from Margery Kempe; the spec leaves them out), the index of names,
# CCEL's indexes (the checks read only the divs built, `CELL_SCOPE`) and Gardner's notes
# (rule G).
CELL_SCOPE = ("iii", "iv", "vi", "vii", "viii", "ix")
_CELL_HEADS = ("h2", "h3")


def _cell_heads(div) -> list[str]:
    heads = []
    for el in div:
        if el.tag in _CELL_HEADS and _text(el):
            heads.append(_text(el))
        elif el.tag == "p" and not _text(el):
            continue                                  # a page break's empty paragraph
        elif isinstance(el.tag, str) and (_text(el) or len(el)):
            break
    return heads


def _cell_titles(div) -> list:
    """The capitals paragraphs under a div's heading lines: a chapter's title, a rubric."""
    out = []
    for el in div:
        if el.tag in _CELL_HEADS or (el.tag == "p" and not _text(el)):
            continue
        if el.tag == "p" and el.get("class") == "Centered" and _caps(_text(el)):
            out.append(el)
            continue
        break
    return out


def _cell_chapters(root):
    out = []
    for key in CELL_SCOPE:
        work = _div(root, key)
        heads = _cell_heads(work)
        name = _caps_title(re.sub(r"^[IVX]+\. ", "", work.get("title").strip()))
        chapters = _div2s(work)
        if not chapters:
            rubric = _cell_titles(work)
            out.append((None, work, ChapterPlan(
                label=_clip(name), lead=tuple((h, 1, True) for h in heads),
                headings=tuple((p.get("id"), 2, False) for p in rubric), work_key=key)))
            continue
        # Benjamin's prologue is the treatise div's own text, under its title and "THE
        # PROLOGUE" (a heading after an empty paragraph, so read from all the div's lines).
        own_heads = [_text(h) for h in work if h.tag in _CELL_HEADS and _text(h)]
        out.append((None, work, ChapterPlan(
            label="Prologue", work_key=key, work_label=name,
            lead=tuple((h, 1, h == own_heads[-1]) for h in own_heads))))
        for chapter in chapters:
            own = _cell_heads(chapter)
            title = _cell_titles(chapter)
            label = _title(own[0])
            if title:
                label += ". " + _caps_title(_text(title[0]))
            out.append((None, chapter, ChapterPlan(
                label=_clip(label), work_key=key, work_label=name,
                lead=tuple((h, 1, not title) for h in own),
                headings=tuple((p.get("id"), 1, True) for p in title[:1]))))
    return out


# --------------------------------------------------------------------------- Mechthild

# Mechthild of Magdeburg's The Flowing Light of the Godhead, the extracts Frances Bevan
# translated in Matelda and the Cloister of Hellfde (Nisbet, 1896; Project Gutenberg eBook
# 35811): only her selections from Mechthild's book (`TEXT_APPARATUS`), each a chapter under
# its title, which Bevan took from the original, marked level 1. The verse keeps its lines
# (`verse=2`: Bevan indents it two spaces and centres her titles further in). Left out:
# Bevan's own chapters on Helfta, the Beguines and Mechthild's life (which quote her), her
# introduction to the Gleanings, her notes and the printer's lines.
_DOTS = re.compile(r"^[.\s]+$")
_PAGE_WIDTH = 72


def _mechthild_chapters(root):
    titles = _centred_titles(os.path.join(_SRC, "pg35811.txt"))
    # A wrapped title is read as two lines of verse: it is one title line.
    for k, el in enumerate(list(root[0])):
        if el.tag == "verse" and " ".join(_text(line) for line in el) in titles:
            para = Element("p", {"id": el.get("id")})
            para.text = " ".join(_text(line) for line in el)
            root[0].remove(el)
            root[0].insert(k, para)
    paras = list(root[0])
    texts = [_text(p) for p in paras]
    apparatus = text_apparatus("pg35811.txt", texts)

    def classify(k, text, unit):
        if k in apparatus or _DOTS.match(text):
            return "drop"
        if text in titles:
            return _Unit(None, text.rstrip("."))
        return "text"

    return _text_chapters(_cut(paras, classify, "pg35811.txt",
                                                       loose=False), any_length=True)


def _centred_titles(path) -> set[str]:
    """The book's titles: the blocks centred `gutenberg_text.TITLE_INDENT` in, as read."""
    with open(path, encoding="utf-8", newline="") as f:
        raw = gutenberg_text.book_text(f.read().replace("\r\n", "\n"))
    out = set()
    for block in re.split(r"\n[ \t]*\n", raw):
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        indents = [len(x) - len(x.lstrip(" ")) for x in lines]
        # A long title is centred less far in: one line, its margins equal on the page's
        # 72 columns ("      How the Soul receiveth God, and how God receiveth the Soul.").
        centred = (len(lines) == 1 and indents[0] >= 2 and len(lines[0]) - indents[0] >= 40
                   and abs((_PAGE_WIDTH - len(lines[0])) - indents[0]) <= 3)
        # A title wrapped onto a centred second line ("How the Soul praises God for Seven
        # Things, and God praiseth the / Soul who loves Him."): a long first line with no
        # closing stop, a second centred further in and ending the sentence.
        wrapped = (len(lines) == 2 and 2 <= indents[0] < gutenberg_text.TITLE_INDENT
                   and len(lines[0].strip()) >= 55 and not lines[0].rstrip().endswith((".", ",", ";", ":"))
                   and indents[1] >= gutenberg_text.TITLE_INDENT and lines[1].endswith("."))
        if lines and (min(indents) >= gutenberg_text.TITLE_INDENT or centred or wrapped):
            out.add(gutenberg_text.ITALIC.sub(r"\1", " ".join(x.strip() for x in lines)))
    return out


# --------------------------------------------------------------------------- Catena Aurea

# Aquinas's Catena Aurea on Matthew and Mark (the Oxford translation, 1841-1842; CCEL's
# "tr. William Whiston" is a metadata error, R6): each Gospel chapter (div2) a reader
# chapter, its passages each one Father's consecutive quotations on one verse
# (`ingest.catena`), the Gospel verse they comment on opening the first, marked level 1.
# Left out: the title page, CCEL's index, the Oxford editors' notes and references in
# brackets (rule G; their Scripture references kept as footnotes) and the quotations rule
# A excludes (`catena.EXCLUDED`). Each chapter's div is replaced in the tree by one div per
# passage, under the chapter's id, so its paragraphs keep their ids; the passage's author
# and verse ride in its plan and become `passage_author` and `unit_label`
# (`_catena_finish`).
OXFORD_CATENA = "Oxford translation, edited by John Henry Newman (1842)"


def _catena_paragraph(para: catena.Para):
    p = Element("p", {"id": para.pid})
    last = None
    for kind, text in para.pieces:
        if kind == "note":
            last = Element("note")
            last.text = text.strip()
            p.append(last)
        elif last is None:
            p.text = (p.text or "") + text
        else:
            last.tail = (last.tail or "") + text
    p.text = (p.text or "").lstrip()
    return p


def _catena_chapters(root):
    out = []
    for book in root.iter("div1"):
        for div in [d for d in book if d.tag == "div2"]:
            groups = catena.read_chapter(div)
            label = " ".join((div.get("title") or "").split())
            ch = div.get("id")
            position = list(book).index(div)
            book.remove(div)
            for k, group in enumerate(groups):
                elem = Element("div2", {"id": ch})
                for para in group.lemma + group.paras:
                    elem.append(_catena_paragraph(para))
                first = (group.lemma or group.paras)[0].pid
                plan = ChapterPlan(
                    label=label, anchor=f"{ch}/{first.removeprefix(ch + '-')}",
                    any_length=True,
                    headings=tuple((lemma.pid, 1, False) for lemma in group.lemma),
                    meta={"catena_author": group.author, "catena_verse": group.verse})
                book.insert(position + k, elem)
                out.append((None, elem, plan))
    return out


def _catena_finish(doc: Document) -> Document:
    """Each passage's quoted author and verse, out of its metadata: `passage_author`,
    `unit_label` ("Ver. 1") and its reference, which cites the verse and the Father
    ("Catena Aurea: Gospel of Matthew, Chapter 1, Ver. 1, Jerome"), numbered where one
    Father comes twice on a verse ("Rabanus Maurus (2)"), a split piece's part after."""
    seen: dict[str, list[str]] = {}
    for p in doc.passages:
        meta = dict(p.metadata or {})
        p.passage_author = meta.pop("catena_author")
        p.unit_label = meta.pop("catena_verse")
        p.metadata = meta
        base = f"{doc.title}, {p.chapter_label}"
        cite = ", ".join(x for x in (base, p.unit_label, p.passage_author) if x)
        group = p.anchor.split(PIECE_MARK)[0]
        groups = seen.setdefault(cite, [])
        if group not in groups:
            groups.append(group)
        n = groups.index(group) + 1
        if not p.reference.startswith(base):
            raise ValueError(f"{doc.title}: reference {p.reference!r}")
        p.reference = f"{cite}{f' ({n})' if n > 1 else ''}{p.reference[len(base):]}"
    return doc


# --------------------------------------------------------------------------- Manning

# The Grounds of Faith (1852; the ninth edition, Burns & Oates, after 1875): its four
# lectures (iii.i to iii.iv). Left out: the title page and contents (i, ii), the
# printer's "THE END" and CCEL's indexes (iv). Each lecture's lines stay in the text, marked: "LECTURE I." and its title
# at level 1 (the title repeats the label), and its text, St John xvii. 3, under them as an
# epigraph with its reference. Manning's notes go (rule G); their Scripture references
# are kept as footnotes.
_MANNING_LECTURE = re.compile(r"^LECTURE ([IV]+)\.$")


def _grounds_chapters(root):
    out = []
    for lecture in _div2s(_div(root, "iii")):
        heads = [_text(h) for h in lecture if h.tag in _HEAD_TAGS and _text(h)]
        m = _MANNING_LECTURE.match(heads[0]) if heads else None
        # The printer's "THE END" closes the last lecture, a heading of its own: not
        # Manning's, and not a heading the text keeps.
        if heads[3:] == ["THE END"]:
            heads = heads[:3]
        if not m or len(heads) != 3:
            raise ValueError(f"manning-grounds.xml: unexpected heads {heads!r}")
        label = f"Lecture {m.group(1)}. {_title(heads[1]).rstrip('.')}"
        text = next(p for p in lecture if p.tag == "p")
        out.append((None, lecture, ChapterPlan(
            label=label, lead=((heads[0], 1), (heads[1], 1, True), (heads[2], None)),
            headings=((text.get("id"), None, False),))))
    return out


# --------------------------------------------------------------------------- Pascal, Chesterton

# Pensées (Trotter, 1910, the Harvard Classics text): the fourteen sections of
# Brunschvicg's arrangement (ii to xv), each fragment opening with his number ("233.").
# The sections and their titles are the editor's, so they are labels only ("Section III.
# Of the Necessity of the Wager"). Left out: the title page (i), the notes (rule G; the
# editor's translations and sources of Pascal's quotations) and CCEL's index. R1: the
# Pensées were never on the Index; only Voltaire's annotated edition was (1789), and this
# text carries none of his notes.
_PENSEES_SECTION = re.compile(r"^SECTION ([IVX]+): (.+)$")
# Four of the file's notes cite the wrong verse, by note id: "He hath not dealt so with
# any nation" is Ps. 147:20, "overcome evil with good" Rom. 12:21, "Jesus went forth"
# (Pascal's "Processit (John)") John 18:4, and "these three agree in one" 1 John 5:8.
_PENSEES_NOTE_FIXES = {"xiii-p90.1": ("Ps. 167:20", "Ps. 147:20"),
                       "xv-p97.1": ("Rom. 12:2", "Rom. 12:21"),
                       "viii-p303.2": ("Matt. 18:2", "John 18:4"),
                       "xv-p36.2": ("John 5:7", "1 John 5:8")}


def _pensees_chapters(root):
    for note in root.iter("note"):
        if fix := _PENSEES_NOTE_FIXES.get(note.get("id")):
            nodes = [e for e in note.iter() if e.text and fix[0] in e.text]
            if len(nodes) != 1:
                raise ValueError(f"pascal-pensees.xml: note {note.get('id')} has no {fix[0]!r}")
            nodes[0].text = nodes[0].text.replace(fix[0], fix[1], 1)
    out = []
    for div in root.iter("div1"):
        m = _PENSEES_SECTION.match(" ".join((div.get("title") or "").split()))
        if m:
            out.append((None, div, ChapterPlan(
                label=f"Section {m.group(1)}. {_title(m.group(2))}")))
    return out


# The Everlasting Man (1925): the prefatory note (ii), the introduction (iii), Parts I and
# II (iv, v) and the two appendices (vi, vii). Left out: the title page (i). Chesterton's
# headings stay in the text, marked level 1: the part's two lines over its first chapter,
# each chapter's ("I. THE MAN IN THE CAVE"), and the introduction's and appendices' title
# lines with the subtitle paragraph under them ("THE PLAN OF THIS BOOK"). The file's
# "PREPATORY NOTE" and "THE STRANGEST STORY IN THE WORD" read as the book prints them.
# The file runs Part II's sixth chapter ("VI", "THE FIVE DEATHS OF THE FAITH") and the
# Conclusion ("CONCLUSION", "THE SUMMARY OF THIS BOOK") into the fifth's div, printing
# their headings as paragraphs; each is cut out as a chapter of its own
# (`_everlasting_split`), its heading paragraphs marked.
_EVERLASTING_HEADS = {"PREPATORY NOTE": "PREFATORY NOTE",
                      "III. THE STRANGEST STORY IN THE WORD":
                          "III. THE STRANGEST STORY IN THE WORLD"}
_EVERLASTING_CHAPTER = re.compile(r"^([IVX]+)\. (.+)$")
# (first heading paragraph, new div id, label) for each chapter inside Part II ch. V.
_EVERLASTING_INNER = (("v.v-p26", "v.vi", "Chapter VI. The Five Deaths of the Faith"),
                      ("v.v-p46", "v.vii", "Conclusion. The Summary of This Book"))


def _everlasting_split(part, chapter) -> list:
    """The chapters the file runs into Part II's fifth (`_EVERLASTING_INNER`), each moved
    from its first heading paragraph on into a `<div2>` of its own after it in the part,
    its paragraphs renamed to match: (div, label)."""
    kids = list(chapter)
    ids = [e.get("id") for e in kids]
    starts = [ids.index(first) for first, _, _ in _EVERLASTING_INNER]
    old = chapter.get("id")
    out = []
    for (_, new, label), a, b in zip(_EVERLASTING_INNER, starts, starts[1:] + [len(kids)]):
        div = Element("div2", {"id": new})
        for e in kids[a:b]:
            chapter.remove(e)
            if e.get("id", "").startswith(old + "-"):
                e.set("id", new + e.get("id")[len(old):])
            div.append(e)
        part.append(div)
        out.append((div, label))
    return out


# Swinburne's two stanzas in Part II ch. III, which the file sets side by side, a row of
# both to a paragraph and the columns parted by tabs: read column by column into one verse
# block, eight lines.
_EVERLASTING_COLUMNS = ("v.iii-p2", "v.iii-p3", "v.iii-p4", "v.iii-p5")


def _everlasting_columns(chapter) -> None:
    rows = [next(p for p in chapter if p.get("id") == i) for i in _EVERLASTING_COLUMNS]
    cells = [re.split(r"\t+", "".join(p.itertext()).strip()) for p in rows]
    if any(len(c) != 2 for c in cells):
        raise ValueError("chesterton-everlasting.xml: Swinburne's columns are not two")
    verse = Element("verse", {"id": _EVERLASTING_COLUMNS[0]})
    for text in [c[0] for c in cells] + [c[1] for c in cells]:
        line = Element("l")
        line.text = " ".join(text.split())
        verse.append(line)
    verse.tail = rows[-1].tail
    position = list(chapter).index(rows[0])
    for row in rows:
        chapter.remove(row)
    chapter.insert(position, verse)


def _everlasting_heads(div) -> list[str]:
    return [_EVERLASTING_HEADS.get(_text(h), _text(h))
            for h in div if h.tag in _HEAD_TAGS and _text(h)]


def _everlasting_titled(root, div_id: str, label: str):
    """The introduction or an appendix: its title line, and the subtitle paragraph under
    it, which the label carries ("Introduction. The Plan of This Book")."""
    div = _div(root, div_id)
    first = next(p for p in div if p.tag == "p")
    return (None, div, ChapterPlan(label=_clip(f"{label}. {_title(_text(first))}"),
                                   lead=((_everlasting_heads(div)[0], 1),),
                                   headings=((first.get("id"), 1, True),)))


def _everlasting_chapters(root):
    note = _div(root, "ii")
    out = [(None, note, ChapterPlan(label="Prefatory Note",
                                    lead=((_everlasting_heads(note)[0], 1, True),))),
           _everlasting_titled(root, "iii", "Introduction")]
    for part in (_div(root, "iv"), _div(root, "v")):
        book = f"Part {_text(part.find('h2')).split()[-1]}"
        pending = [(h, 1) for h in _everlasting_heads(part)]
        for chapter in _div2s(part):
            head = _everlasting_heads(chapter)[0]
            m = _EVERLASTING_CHAPTER.match(head)
            # The label is the heading's number and title: it repeats the heading.
            out.append((book, chapter, ChapterPlan(
                label=_clip(f"Chapter {m.group(1)}. {_title(m.group(2))}"),
                lead=tuple(pending) + ((head, 1, True),))))
            pending = []
    part = _div(root, "v")
    _everlasting_columns(_div(root, "v.iii"))
    for div, label in _everlasting_split(part, _div(root, "v.v")):
        # Its first heading line ("VI", which the editor would read as a bare number)
        # opens it as a printed heading line does; the title paragraph under it stays.
        line, title = list(div)[:2]
        div.remove(line)
        out.append((None if label.startswith("Conclusion") else "Part II", div,
                    ChapterPlan(label=label, lead=((_text(line), 1),),
                                headings=((title.get("id"), 1, True),))))
    out += [_everlasting_titled(root, "vi", "Appendix I"),
            _everlasting_titled(root, "vii", "Appendix II")]
    return out

# --------------------------------------------------------------------------- Bernard

# Some Letters of Saint Bernard (Eales, John Hodges, 1904): its sixty-six letters, each
# under the two lines the edition prints over it, marked level 1: the number and date
# ("LETTER II (A.D. 1126)") and the address ("To the Monk Adam"). Letter LX, the treatise
# against Abaelard's errors, is its greeting and nine chapters, each under its "CHAPTER I"
# line; the editors' summary under each chapter goes (`NOT_BODY_CLASSES`). Each letter is
# a work (D6), as the Fathers' letters are; Letter XXXIV is Hildebert of Lavardin's to
# Bernard, and its work is credited to him. Left out: the title page (i), Gasquet's
# address to the reader (ii), the contents (iii), the note
# before the treatise (lxiii.i), the editors' notes (rule G; those inside the address
# lines leave with them uncounted) and CCEL's indexes. The file prints Letter LXV's number
# as "XLV"; its place reads.
_BERNARD_LETTER = re.compile(r"^Letter\s+([IVXL]+)\b")
_BERNARD_NUMBER = re.compile(r"^LETTER [IVXL]+")
# The file's address line for Letter IX leaves its bracket open.
_BERNARD_HEAD_FIXES = {"To Ardutio (or Ardutius, Bishop Elect of Geneva":
                       "To Ardutio (or Ardutius), Bishop Elect of Geneva"}
_BERNARD_TREATISE = "lxiii"
# Letter XV prints its address again as its first paragraph, with a note: that paragraph
# is the heading, in place of the `<h3>` line, so its note is read and counted.
_BERNARD_ADDRESS_PARAGRAPHS = {"xviii": "xviii-p2"}
_BERNARD_ADDRESS_CLASS = "bernard-address"
# An editor's remark printed in brackets in the text, around a Scripture reference, by
# the reference's id: it is made a `<note>`, so rule G takes it out, counts it and keeps
# its reference as a footnote ("[Prov. xxv. 2. But the sense of the text is the reverse
# of this.]", Letter LX).
_BERNARD_BRACKET_NOTES = frozenset({"lxiii.ii.viii-p3.1"})


def _bracket_note(p, ref) -> None:
    """The bracketed remark around `ref` (a `<scripRef>` child of `p`) as a `<note>`."""
    at = list(p).index(ref)
    before = p.text if at == 0 else p[at - 1].tail
    if not before.rstrip().endswith("[") or "]" not in (ref.tail or ""):
        raise ValueError(f"{ref.get('id')}: no bracket around it")
    before = before.rstrip()[:-1].rstrip()
    if at == 0:
        p.text = before
    else:
        p[at - 1].tail = before
    remark, rest = ref.tail.split("]", 1)
    note = Element("note", {"n": "remark", "id": ref.get("id") + "-note"})
    body = Element("p", {"id": ref.get("id") + "-note-p"})
    body.text = " ".join((_text(ref) + remark).split())
    note.append(body)
    note.tail = rest
    p.remove(ref)
    p.insert(at, note)


def _bernard_heads(div) -> list[str]:
    """A div's heading lines, a line break inside one read as a space ("Geoffrey,
    Bishop of Chartres")."""
    out = []
    for h in div:
        if h.tag in _HEAD_TAGS:
            for br in h.iter("br"):
                br.tail = " " + (br.tail or "")
            if _text(h):
                out.append(_BERNARD_HEAD_FIXES.get(_text(h), _text(h)))
    return out


def _bernard_letter(div, number: str) -> tuple[str, tuple]:
    """A letter's label, the heading lines that lead it and the heading paragraphs it
    prints, the number read from its place."""
    first, *rest = _bernard_heads(div)
    first = _BERNARD_NUMBER.sub(f"LETTER {number}", first)
    address = rest[0].rstrip(".,") if rest else None
    full = f"Letter {number}. {address}" if address else f"Letter {number}"
    label = _clip(full)
    repeats = bool(rest) and (headings.repeats_label(address, label)
                              or headings.normalized(label).endswith(
                                  headings.normalized(address)))
    own = _BERNARD_ADDRESS_PARAGRAPHS.get(div.get("id"))
    if own:
        next(p for p in div if p.get("id") == own).set("class", _BERNARD_ADDRESS_CLASS)
        return label, ((first, 1),), ((own, 1, repeats),)
    lead = ((first, 1),) + (((rest[0], 1, repeats),) if rest else ())
    return label, lead, ()


def _bernard_chapters(root):
    for p in root.iter("p"):
        for ref in [r for r in p if r.get("id") in _BERNARD_BRACKET_NOTES]:
            _bracket_note(p, ref)
    out = []
    for div in root.iter("div1"):
        m = _BERNARD_LETTER.match(div.get("title") or "")
        if not m:
            continue
        number = m.group(1)
        if div.get("id") == _BERNARD_TREATISE:
            letter = next(d for d in div if d.tag == "div2" and _bernard_heads(d)
                          and _bernard_heads(d)[0].startswith("LETTER"))
            label, lead, own = _bernard_letter(letter, number)
            key = letter.get("id")
            out.append((None, letter, ChapterPlan(label=label, lead=lead, headings=own,
                                                  work_key=key)))
            for chapter in (d for d in letter if isinstance(d.tag, str) and d.tag == "div3"):
                head = _bernard_heads(chapter)[0]
                out.append((f"Letter {number}", chapter, ChapterPlan(
                    label=_title(head), lead=((head, 1, True),), work_key=key)))
            continue
        label, lead, own = _bernard_letter(div, number)
        out.append((None, div, ChapterPlan(label=label, lead=lead, headings=own,
                                           work_key=div.get("id"))))
    return out




# --------------------------------------------------------------------------- Catherine of Siena

# Letters of Catherine Benincasa (Scudder, Saint Catherine of Siena as Seen in Her Letters,
# 1905): the seventy letters, or parts of letters, Scudder chose, in her order, each under
# its heading ("TO GREGORY XI"), marked level 1. Her eight sections ("LETTERS TO FLORENCE")
# are books over the letters her contents indents under them, their headings marked
# level 1 over the first. A heading may stand over several letters (two to Benincasa,
# three to Neri, four to Stefano Maconi), so each letter is labelled by its place ("Letter
# 23. To Gregory XI"). Left out: the title pages, her contents and table of persons, her
# introduction, the two tables of events, the "LETTERS" divider and her commentary: every
# paragraph between a heading and the letter it heads (her notes on the letter, the
# verses she sets over it, the old edition's rubric she quotes), `_catherine_commentary`.
_CATHERINE_OPENING = re.compile(r"^In the name of Jesus Christ crucified and of sweet Mary:$",
                                re.I)
# A letter Scudder gives from its middle, under its heading with no commentary.
_CATHERINE_AT_ONCE = frozenset({"TO DANIELLA OF ORVIETO CLOTHED WITH THE HABIT OF ST. DOMINIC"})
# Her sections, each with the number of headings her contents indents under it.
_CATHERINE_SECTIONS = {
    "LETTERS ON THE CONSECRATED LIFE": 3, "LETTERS IN RESPONSE TO CERTAIN CRITICISMS": 2,
    "LETTERS TO FLORENCE": 2, "LETTERS WRITTEN FROM ROCCA D'ORCIA": 3,
    "TO HER SPIRITUAL CHILDREN IN SIENA": 2, "LETTERS ANNOUNCING PEACE": 2,
    "TO CERTAIN HOLY HERMITS WHO HAD BEEN INVITED TO ROME BY THE POPE": 3,
    "LETTERS DESCRIBING THE EXPERIENCE PRECEDING DEATH": 2}


def _catherine_starts(text: str) -> bool:
    """Whether a paragraph begins a letter: its opening line, its salutation ("I
    Catherine, servant and slave …") or an excerpt's leading ellipsis."""
    return (_CATHERINE_OPENING.match(text) is not None or text.startswith(("...", "…"))
            or "I Catherine" in text[:250])


def _catherine_roles(texts: list[str], apparatus: set[int]) -> dict[int, str]:
    """Each paragraph after the front matter by its role: "head" (a heading line),
    "commentary" (Scudder's, between a heading and its letter), "start" (a letter's first
    paragraph) or "letter"."""
    out: dict[int, str] = {}
    state, head = "commentary", None
    for k, text in enumerate(texts):
        if k in apparatus:
            continue
        if _caps(text):
            out[k], state, head = "head", "commentary", text
            continue
        if state == "commentary" and (_catherine_starts(text) or head in _CATHERINE_AT_ONCE):
            out[k], state = "start", "letter"
        elif state == "letter" and _CATHERINE_OPENING.match(text):
            out[k] = "start"
        else:
            out[k] = state
        head = None
    return out


def _catherine_commentary(texts: list[str], apparatus: set[int]) -> set[int]:
    """Scudder's commentary paragraphs, for `text_apparatus`."""
    return {k for k, role in _catherine_roles(texts, apparatus).items()
            if role == "commentary"}


_TEXT_COMMENTARY: dict[str, Callable[[list[str], set[int]], set[int]]] = {
    "pg7403.txt": _catherine_commentary}


_ITALIAN_PARTICLE = re.compile(r"(?<=\s)(?:Di|Dei|Del|Della|Da)(?=\s)")


def _catherine_title(heading: str) -> str:
    """A heading line as a label, with Italian names' particles in lower case ("Neri di
    Landoccio dei Pagliaresi", "Rocca d'Orcia"); a heading's second line ("AND TO MASTER
    JOHN III. …") goes on in lower case."""
    out = _title(heading)
    out = _ITALIAN_PARTICLE.sub(lambda m: m.group().lower(), out)
    out = re.sub(r"\bD'(\w)", lambda m: "d'" + m.group(1).upper(), out)
    return re.sub(r"^And\b", "and", out)


def _catherine_letters_chapters(root):
    paras = list(root[0])
    texts = [_text(p) for p in paras]
    apparatus = text_apparatus("pg7403.txt", texts)
    roles = _catherine_roles(texts, apparatus)
    units: list[_Unit] = []
    book, left = None, 0              # the section and its headings still to come
    pending: list = []                # heading lines waiting for their letter
    title = None
    for k, p in enumerate(paras):
        role = roles.get(k)
        if role is None or role == "commentary":
            continue
        text = texts[k]
        if role == "head":
            if text in _CATHERINE_SECTIONS:
                book, left = _catherine_title(text), _CATHERINE_SECTIONS[text]
                pending.append((p, 1, text))
            elif pending and pending[-1][2] not in _CATHERINE_SECTIONS:
                pending.append((p, 1, text))          # a heading over two or three lines
                title += " " + _catherine_title(text)
            else:
                if left == 0:
                    book = None
                left -= 1
                pending.append((p, 1, text))
                # "LETTERS TO NERI …", over three letters, labels each "To Neri …".
                title = _catherine_title(re.sub(r"^LETTERS (?=TO )", "", text))
            continue
        if role == "start":
            unit = _Unit(book, f"Letter {len(units) + 1}. {title}")
            for head, level, said in pending:
                unit.paras.append(head)
                unit.heads.append((head, level, said))
            pending = []
            units.append(unit)
        units[-1].paras.append(p)
    return _text_chapters(units)

# --------------------------------------------------------------------------- Anselm

# The Devotions of Saint Anselm (Webb, Methuen, 1903): Anselm's preface to his meditations
# and prayers (iii.ii), four Meditations (iii.iii to iii.vi; the first in fourteen
# sections), four Prayers (iii.vii) and five Letters of Spiritual Counsel (iii.viii). Each
# piece is a work (D6). Each prints a number line ("MEDITATION II", "I"), which leads it,
# and a title paragraph (centred, or hanging), marked level 1; Meditation I's title and the Prayers'
# and Letters' group lines lead their first piece. Left out: the title page and contents
# (i, ii.i), Webb's introduction (ii.ii), the Proslogion (iii.i; TheoCorpus gives it in
# Deane's translation, one translation per work, Carter 4 Dec 2026), Webb's note before
# the letters (iii.viii.i), his notes (rule G) and CCEL's indexes. Webb translated from
# Gerberon's edition, which prints pieces under Anselm's name that Schmitt's critical
# edition does not admit: Meditations I and III and Prayers I and II are credited to
# Pseudo-Anselm (R1 addendum, 4 Dec 2026; Carter, 4 Dec 2026).
# A piece's title paragraph: centred, or set hanging where it runs over lines.
_DEVOTIONS_TITLES = frozenset({"center", "hang1"})
_DEVOTIONS_PSEUDO = ("iii.iii", "iii.v", "iii.vii.i", "iii.vii.ii")
# The divs the Devotions' document is built from; the checks' extractor reads only these
# (`checks.source_text.VOLUME_SCOPE`), so the Proslogion left out is not counted missing.
DEVOTIONS_SCOPE = ("iii.ii", "iii.iii", "iii.iv", "iii.v", "iii.vi", "iii.vii", "iii.viii")


# Heading lines that are not the work's: Webb's note's, and the printer's at the end.
_DEVOTIONS_NOT_HEADS = frozenset({"INTRODUCTORY NOTE", "PRINTED BY TURNBULL AND SPEARS, EDINBURGH"})


def _devotions_heads(div) -> list[str]:
    return [_text(h) for h in div if h.tag in _HEAD_TAGS and _text(h)
            and _text(h) not in _DEVOTIONS_NOT_HEADS]


def _devotions_title(div):
    return next((p for p in div if p.tag == "p" and p.get("class") in _DEVOTIONS_TITLES), None)


def _devotions_piece(div, book, lead=()):
    """A piece under its number line (leading it) and its title (marked), labelled by
    both as printed ("II. To Herlivin, Gondulf, and Maurice, …")."""
    title = _devotions_title(div)
    heads = tuple((h, 1) for h in _devotions_heads(div))
    number = _title(heads[0][0].rstrip(".")) if heads else ""     # "Meditation II"
    # The title as the text reads it, with the file's slips corrected (TEXT_FIXES).
    printed = _text(title) if title is not None else ""
    for wrong, right in TEXT_FIXES.get(("anselm-devotions.xml",
                                        title.get("id") if title is not None else ""), ()):
        printed = printed.replace(wrong, right)
    full = f"{number}. {printed.rstrip('.')}" if number else printed.rstrip(".")
    label = _clip(full)
    own = ()
    if title is not None:
        # The title repeats the label only where the label shown says it whole.
        own = ((title.get("id"), 1, headings.repeats_label(printed, label)
                or headings.normalized(label).endswith(headings.normalized(printed))),)
    return (book, div, ChapterPlan(label=label, lead=tuple(lead) + heads,
                                   headings=own, work_key=div.get("id")))


def _devotions_chapters(root):
    out = []
    preface = _div(root, "iii.ii")
    out.append((None, preface, ChapterPlan(
        label="Preface to the Meditations and Prayers",
        lead=tuple((h, 1, True) for h in _devotions_heads(preface)),
        work_key="iii.ii")))
    for div_id in ("iii.iii", "iii.iv", "iii.v", "iii.vi"):
        meditation = _div(root, div_id)
        number = _devotions_heads(meditation)[0].rstrip(".").title()   # "Meditation II"
        sections = _div2s(meditation) or [d for d in meditation
                                          if isinstance(d.tag, str) and d.tag == "div3"]
        if not sections:
            out.append(_devotions_piece(meditation, None))
            continue
        # Meditation I: its number and title lead its first section; each section is
        # labelled by its own title under the meditation's; the work takes the
        # meditation's title (`_WORK_TITLES`).
        title = _devotions_title(meditation)
        lead = ((_devotions_heads(meditation)[0], 1), (_text(title), 1))
        for k, section in enumerate(sections):
            book, div, plan = _devotions_piece(section, number, lead if k == 0 else ())
            out.append((book, div, ChapterPlan(label=plan.label, lead=plan.lead,
                                               headings=plan.headings, work_key=div_id)))
    for group, book in (("iii.vii", "Prayers"), ("iii.viii", "Letters of Spiritual Counsel")):
        parent = _div(root, group)
        divs = [d for d in parent if isinstance(d.tag, str) and d.tag == "div3"]
        pieces = [d for d in divs if (d.get("title") or "").strip() != "Introductory Note."]
        # The group's line ("PRAYERS OF ST ANSELM"; the Letters' stands in Webb's note's
        # div) leads its first piece.
        lead = tuple((h, 1) for d in [parent] + [d for d in divs if d not in pieces]
                     for h in _devotions_heads(d))
        for k, piece in enumerate(pieces):
            out.append(_devotions_piece(piece, book, lead if k == 0 else ()))
    return out
# --------------------------------------------------------------------------- Suso

# Henry Suso's Little Book of Eternal Wisdom (Burns Oates & Washbourne, imprimatur 1910;
# anonymous, from Diepenbrock's German) and his Life by Himself (Knox, 1865, from
# Diepenbrock's edition). Each chapter's heading lines (`<h2>`, `<h3>`: "CHAPTER I.", its
# title) lead it, marked level 1, the title repeating the label; a part's or book's lines
# lead its first chapter. The Little Book's pieces are works (D6): Walter Hilton's
# "Parable of the Pilgrim" (in Augustine Baker's abridgement), which the volume sets
# before the book, credited to him; Suso's preface and the book's three parts, the third
# the Hundred Meditations. Left out: the title pages, C. H. McKenna's foreword, the
# translator's note and preface, the contents, the notes (rule G) and CCEL's indexes.
# The Life's chapter LIII stands inside chapter LII's div; it is cut out at its heading.
# R1 addendum (4 Dec 2026): Suso's authorship, Stagel's disputed share and rule A.
_SUSO_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.?\s*(.*)$")


def _suso_label(heads: list[str]) -> str:
    """"Chapter I. How Some Persons …" from the chapter's lines, or its one line."""
    m = _SUSO_CHAPTER.match(heads[0]) if heads else None
    # The number and title on two lines, or on one ("CHAPTER VIII. AN EXPLANATION …").
    named = m and (m.group(2) or len(heads) > 1)
    title = _title(m.group(2) or heads[1] if named else heads[0]).rstrip(".")
    # Title case lowers a leading minor word and the word after a dash ("on the …").
    title = re.sub(r"(^|\.—|“)(\w)", lambda x: x.group(1) + x.group(2).upper(), title)
    return _clip(f"Chapter {m.group(1)}. {title}" if named else title)


def _suso_plan(book, div, lead=(), work_key=None):
    heads = _opening_heads(div)
    label = _suso_label(heads)
    # The title line repeats the label; a Scripture line set under it ("As the eagle …")
    # is an epigraph.
    own = tuple((h, None) if h[:1] in "\"“" else
                (h, 1, headings.normalized(label).endswith(headings.normalized(h)))
                for h in heads)
    return (book, div, ChapterPlan(label=label, lead=tuple(lead) + own,
                                   work_key=work_key))


# Scripture notes as the editions meant them, by note id (what the note prints, the
# reference it stands for). The Little Book's: a verse whose book the sentence names
# ("the Book of Wisdom", "viii.2"), the Vulgate's "Jeremias", a misprinted psalm ("Praise
# the Lord, O my soul, in my life I will praise the Lord" is Ps. cxlv. 2, the Vulgate's
# verse 1 being its title, printed "cxiv. i.") and a verse printed as a Roman "i.". The Life's: Knox's note on the Latin
# reading of John i. 3–4, whose reference follows the Latin it explains.
_SUSO_NOTE_FIXES = {"suso-wisdom.xml": {"iv.i-p1.1": ("viii.2", "Wisd. viii. 2"),
                                        "iv.xvi-p1.1": ("Jeremias xxix. 11", "Jer. xxix. 11"),
                                        "v.v-p1.1": ("Psalm cxiv. i.", "Psalm cxlv. 2."),
                                        "v.v-p6.1": ("Psalm xxxii. i.", "Psalm xxxii. 1.")},
                    "suso-susolife.xml": {"iii.lv-p3.1": ("(Joan. i. 3, 4)", "John i. 3, 4.")}}


def _suso_notes(root, file):
    """A fixed note keeps only its reference; the rest of it goes, as rule G's do."""
    for note in root.iter("note"):
        if fix := _SUSO_NOTE_FIXES[file].get(note.get("id")):
            paras = [e for e in note if e.tag == "p"]
            if not paras or fix[0] not in _text(paras[0]):
                raise ValueError(f"{file}: note {note.get('id')} has no {fix[0]!r}")
            for para in paras[1:]:
                note.remove(para)
            for child in list(paras[0]):
                paras[0].remove(child)
            paras[0].text = fix[1]


def _wisdom_chapters(root):
    _suso_notes(root, "suso-wisdom.xml")
    # The preface ends on a rubric ("Here ends the Preface, and follows") that runs into
    # the book's title, its own div: both lead the first part.
    preface = _div(root, "ii.iv")
    rubric = next(p for p in preface if p.get("id") == "ii.iv-p8")
    preface.remove(rubric)
    out = [_suso_plan(None, _div(root, "ii.ii"), work_key="ii.ii"),
           _suso_plan(None, preface, work_key="ii.iv")]
    title = [(_text(rubric), 2)] + [(h, 1) for h in _opening_heads(_div(root, "iii"))]
    for key, book in (("iv", "Part I"), ("v", "Part II"), ("vi", "Part III")):
        part = _div(root, key)
        lead = (title if key == "iv" else []) + [(h, 1) for h in _opening_heads(part)]
        # The third part's two title lines printed as paragraphs ("ONE HUNDRED
        # MEDITATIONS AND PRAYERS," "COMPRISED IN FEW WORDS.").
        lead += [(_text(p), 2) for p in part if p.tag == "p" and _text(p)]
        for k, chapter in enumerate(_div2s(part)):
            out.append(_suso_plan(book, chapter, lead if k == 0 else (), work_key=key))
    return out


def _susolife_chapters(root):
    _suso_notes(root, "suso-susolife.xml")
    out = [_suso_plan(None, _div(root, "ii.iii"))]
    life = _div(root, "iii")
    lead = [(h, 1) for h in _opening_heads(life)]
    for k, chapter in enumerate(_div2s(life)):
        # A second chapter printed inside this one's div (LIII inside LII): its heading
        # lines and what follows go to a div of their own.
        starts = [i for i, el in enumerate(chapter) if el.tag in _HEAD_TAGS
                  and _SUSO_CHAPTER.match(_text(el))][1:]
        if starts:
            second = Element("div2", {"id": chapter.get("id") + "-b"})
            for el in list(chapter)[starts[0]:]:
                chapter.remove(el)
                second.append(el)
            out.append(_suso_plan(None, chapter, lead if k == 0 else ()))
            out.append(_suso_plan(None, second))
            continue
        out.append(_suso_plan(None, chapter, lead if k == 0 else ()))
    return out



# --------------------------------------------------------------------------- Catherine of Genoa

# Life and Doctrine of Saint Catherine of Genoa ("translated from the Italian", Christian
# Press Association, New York, 1907): the Life (iv), the Spiritual Dialogue in three parts
# (v) and the Treatise on Purgatory (vi), each a work (D6) credited as modern scholarship
# holds (R1 addendum, 4 Dec 2026): the Life to Cattaneo Marabotto and Ettore Vernazza, from
# whose memoirs it was compiled; the Dialogue to Battista Vernazza, who wrote it in the
# 1540s; the Treatise to Catherine, her teaching as they recorded it. Each chapter's
# "CHAPTER I" line leads it and its printed rubric is marked level 1; a part's title line
# leads its first chapter, and the Treatise's argument under its title is marked level 2.
# Left out: the title page (ii), the American editor's introduction (iii), the editor's
# argument over the Dialogue (`NOT_BODY_PARAGRAPHS`), the notes (rule G; Scripture
# references, kept as footnotes) and CCEL's indexes.
_GENOA_RUBRIC = "ChapterSummary"
# The file's "CHAPTER XLL", between XL and XLII, read as XLI.
_GENOA_NUMBER_FIXES = {"iv.xl": "CHAPTER XLI"}
_GENOA_WORKS = (("iv", "Life", "Cattaneo Marabotto and Ettore Vernazza"),
                ("v", "Spiritual Dialogue", "Battista Vernazza"),
                ("vi", "Treatise on Purgatory", "Catherine of Genoa"))


def _genoa_heads(div) -> list[str]:
    return [_text(h) for h in div if h.tag in _HEAD_TAGS and _text(h)]


def _genoa_rubrics(div) -> list:
    return [p for p in div if p.tag == "p" and p.get("class") == _GENOA_RUBRIC and _text(p)]


def _genoa_chapters(root):
    out = []
    for key, name, _ in _GENOA_WORKS:
        work = _div(root, key)
        # The part's title line, and the Treatise's argument under it (level 2), lead its
        # first chapter.
        pending = [(h, 1) for h in _genoa_heads(work)] + [(_text(p), 2)
                                                          for p in _genoa_rubrics(work)]
        groups = _div2s(work)
        for n, group in enumerate(groups):
            chapters = [d for d in group if isinstance(d.tag, str) and d.tag == "div3"]
            book = name
            if chapters:                          # a part of the Dialogue
                # Named by its place: the file heads the second "SPIRITUAL DIALOGUES PART
                # SECOND".
                part = ("First Part", "Second Part", "Third Part")[n]
                book = f"{name} · {part}"
                pending += [(h, 1) for h in _genoa_heads(group)]
                pending += [(_text(p), 2) for p in _genoa_rubrics(group)]
            for chapter in chapters or [group]:
                number = _GENOA_NUMBER_FIXES.get(chapter.get("id"), _genoa_heads(chapter)[0])
                rubric = (_genoa_rubrics(chapter) or [None])[0]
                full = f"{_title(number)}. {_text(rubric).rstrip('. ')}" \
                    if rubric is not None else _title(number)
                label = _clip(full)
                own = []
                if rubric is not None:
                    own.append((rubric.get("id"), 1,
                                headings.normalized(label).endswith(
                                    headings.normalized(_text(rubric)))))
                out.append((book, chapter, ChapterPlan(
                    label=label, lead=tuple(pending) + ((number, 1),),
                    headings=tuple(own), work_key=key)))
                pending = []
    return out

def _gutenberg(n: int, **facts) -> ThmlWork:
    """Project Gutenberg's eBook `n` (`ingest.gutenberg_text`)."""
    return ThmlWork(file=f"pg{n}.txt", ebook=n, title_classes=frozenset({_HEADING_CLASS}),
                    url=f"https://www.gutenberg.org/cache/epub/{n}/pg{n}.txt", **facts)


WORKS: tuple[ThmlWork, ...] = (
    ThmlWork(file="teresa-castle2.xml", url="https://ccel.org/ccel/t/teresa/castle2.xml",
             title="The Interior Castle", author="Teresa of Avila", year=1577,
             translation="Benedictines of Stanbrook (1921)", chapters=_castle_chapters,
             genre="treatise", title_classes=frozenset({"Centered"})),
    ThmlWork(file="teresa-life.xml", url="https://ccel.org/ccel/t/teresa/life.xml",
             title="The Life of St. Teresa of Jesus", author="Teresa of Avila", year=1565,
             translation="David Lewis (1904)", chapters=_life_chapters, genre="other",
             notes=LIFE_NOTE),
    # The 1876 translation names no translator (R6, the rights row).
    ThmlWork(file="desales-devout_life.xml",
             url="https://ccel.org/ccel/d/desales/devout_life.xml",
             title="Introduction to the Devout Life", author="Francis de Sales", year=1609,
             translation=ANONYMOUS_1876, chapters=_devout_chapters, genre="manual"),
    ThmlWork(file="desales-love.xml", url="https://ccel.org/ccel/d/desales/love.xml",
             title="Treatise on the Love of God", author="Francis de Sales", year=1616,
             translation="Henry Benedict Mackey (1884)", chapters=_love_chapters,
             genre="treatise",
             title_classes=_LOVE_TITLES),
    ThmlWork(file="julian-revelations.xml", url="https://ccel.org/ccel/j/julian/revelations.xml",
             title="Revelations of Divine Love", author="Julian of Norwich", year=1393,
             translation="Grace Warrack (1901)", chapters=_julian_chapters,
             genre="treatise"),
    ThmlWork(file="therese-autobio.xml", url="https://ccel.org/ccel/t/therese/autobio.xml",
             title="The Story of a Soul", author="Thérèse of Lisieux", year=1897,
             translation="T. N. Taylor (1912)", chapters=_therese_chapters, genre="other",
             notes=THERESE_NOTE),
    ThmlWork(file="therese-poems.xml", url="https://ccel.org/ccel/t/therese/poems.xml",
             title="Poems of Sister Teresa", author="Thérèse of Lisieux", year=1897,
             translation="Susan L. Emery (1907)", chapters=_poem_chapters, genre="poem",
             title_classes=frozenset({_POEM_HEAD})),
    ThmlWork(file="ignatius-exercises.xml", url="https://ccel.org/ccel/i/ignatius/exercises.xml",
             title="The Spiritual Exercises of St. Ignatius of Loyola",
             author="Ignatius of Loyola", year=1548,
             translation="Elder Mullan (1914)", chapters=_exercises_chapters,
             genre="manual", title_classes=_EXERCISES_TITLES),
    ThmlWork(file="ignatius-autobiography.xml",
             url="https://ccel.org/ccel/i/ignatius/autobiography.xml",
             title="The Autobiography of St. Ignatius", author="Ignatius of Loyola", year=1555,
             translation="J. F. X. O'Conor (1900)", chapters=_autobiography_chapters,
             genre="other", notes=IGNATIUS_NOTE),
    ThmlWork(file="anselm-devotions.xml", url="https://ccel.org/ccel/a/anselm/devotions.xml",
             title="The Devotions of Saint Anselm", author="Anselm", year=1109,
             translation=WEBB_1903, chapters=_devotions_chapters, genre="other",
             title_classes=_DEVOTIONS_TITLES, notes=DEVOTIONS_NOTE),
    ThmlWork(file="catherine_g-life.xml", url="https://ccel.org/ccel/c/catherine_g/life.xml",
             title="Life and Doctrine of Saint Catherine of Genoa", author="Catherine of Genoa",
             year=1551, translation=ANONYMOUS_1907, chapters=_genoa_chapters, genre="other",
             title_classes=frozenset({_GENOA_RUBRIC}), notes=GENOA_NOTE),
    ThmlWork(file="bernard-letters.xml", url="https://ccel.org/ccel/b/bernard/letters.xml",
             title="Some Letters of Saint Bernard", author="Bernard of Clairvaux", year=1153,
             translation=EALES_1904, chapters=_bernard_chapters, genre="letter",
             title_classes=frozenset({_BERNARD_ADDRESS_CLASS})),
    ThmlWork(file="suso-wisdom.xml", url="https://ccel.org/ccel/s/suso/wisdom.xml",
             title="A Little Book of Eternal Wisdom", author="Henry Suso", year=1328,
             translation=ANONYMOUS_1910, chapters=_wisdom_chapters, genre="other",
             notes=WISDOM_NOTE),
    ThmlWork(file="suso-susolife.xml", url="https://ccel.org/ccel/s/suso/susolife.xml",
             title="The Life of Blessed Henry Suso by Himself", author="Henry Suso",
             year=1362, translation=KNOX_1865, chapters=_susolife_chapters, genre="other",
             notes=SUSO_LIFE_NOTE),
    ThmlWork(file="tauler-inner_way.xml", url="https://ccel.org/ccel/t/tauler/inner_way.xml",
             title="The Inner Way", author="John Tauler", year=1361,
             translation="Arthur Wollaston Hutton (1901)", chapters=_tauler_chapters,
             genre="sermon", notes=TAULER_NOTE),
    ThmlWork(file="ruysbroeck-adornment.xml",
             url="https://ccel.org/ccel/r/ruysbroeck/adornment.xml",
             title="The Adornment of the Spiritual Marriage, The Sparkling Stone, The Book of "
                   "Supreme Truth", author="John of Ruusbroec", year=1381,
             translation="C. A. Wynschenk Dom (1916)", chapters=_ruusbroec_chapters,
             genre="treatise", title_classes=frozenset({_HEAD_CLASS})),
    ThmlWork(file="rolle-fire.xml", url="https://ccel.org/ccel/r/rolle/fire.xml",
             title="The Fire of Love and The Mending of Life", author="Richard Rolle",
             year=1349, translation=MISYN_COMPER, chapters=_rolle_chapters,
             genre="treatise", notes=ROLLE_NOTE,
             title_classes=frozenset({"ChapterSummary", "Centered"})),
    ThmlWork(file="gardner-cell.xml", url="https://ccel.org/ccel/g/gardner/cell.xml",
             title="The Cell of Self-Knowledge", author="Anonymous", year=1521,
             translation=GARDNER_1910, chapters=_cell_chapters, genre="other",
             notes=CELL_NOTE, title_classes=frozenset({"Centered"})),
    _gutenberg(72411, title="The Glories of Mary", author="Alphonsus Liguori", year=1750,
               translation=ANONYMOUS_1852, chapters=_glories_chapters, genre="treatise",
               note_style=gutenberg_text.NoteStyle(heading="FOOTNOTES")),
    _gutenberg(13871, title="The Practice of the Presence of God", author="Brother Lawrence",
               year=1692, translation=ANONYMOUS_1895, chapters=_lawrence_chapters,
               genre="other",
               note_style=gutenberg_text.NoteStyle(heading="NOTES:"), notes=LAWRENCE_NOTE),
    # Newman's Catholic works (Gutenberg text), each printing its notes its own way.
    _gutenberg(22088, title="Apologia pro Vita Sua", author=NEWMAN, year=1864,
               translation=None, chapters=_apologia_chapters, genre="other",
               note_style=gutenberg_text.NoteStyle(
                   caller=re.compile(r"\[(\d+)\]"), note=re.compile(r"^\[(\d+)\]\s*(.*)$", re.S),
                   inline=True), notes=APOLOGIA_NOTE),
    _gutenberg(35110, title="An Essay on the Development of Christian Doctrine", author=NEWMAN,
               year=1878, translation=None, chapters=_development_chapters, genre="treatise",
               note_style=gutenberg_text.NoteStyle(
                   caller=re.compile(r"\[([\divxlc]+[:-]\d+)\]"),
                   note=re.compile(r"^\[([\divxlc]+[:-]\d+)\]\s*(.*)$", re.S),
                   heading="FOOTNOTES:", repeated=True), notes=DEVELOPMENT_NOTE),
    _gutenberg(24526, title="The Idea of a University", author=NEWMAN, year=1852,
               translation=None, chapters=_idea_chapters, genre="other", notes=IDEA_NOTE,
               note_style=gutenberg_text.NoteStyle(caller=_NOTE_NUMBER, note=_NOTE_LINE,
                                                   heading="FOOTNOTES")),
    _gutenberg(34022, title="An Essay in Aid of a Grammar of Assent", author=NEWMAN, year=1870,
               translation=None, chapters=_grammar_chapters, genre="treatise",
               note_style=gutenberg_text.NoteStyle(caller=_NOTE_NUMBER, note=_NOTE_LINE,
                                                   heading="FOOTNOTES")),
    _gutenberg(52057, title="Abandonment, or Absolute Surrender to Divine Providence",
               author="Jean-Pierre de Caussade", year=1751, translation=MCMAHON_1887,
               chapters=_caussade_chapters, genre="treatise",
               notes=ABANDONMENT_NOTE),
    _gutenberg(73661, title="Maxims and Counsels of St. Francis de Sales",
               author="Francis de Sales", year=1622, translation=MCMAHON_1884,
               chapters=_maxims_chapters, genre="other"),
    _gutenberg(63084, title="St. Francis of Assisi", author="G. K. Chesterton", year=1923,
               translation=None, chapters=_st_francis_chapters, genre="other"),
    _gutenberg(21859, title="Lectures on the History of the Turks in Their Relation to Europe",
               author=NEWMAN, year=1854, translation=None, chapters=_turks_chapters,
               genre="other",
               note_style=gutenberg_text.NoteStyle(
                   heading="FOOTNOTES:", repeated=True,
                   stop="PERSONAL AND LITERARY CHARACTER OF CICERO.")),
    # Benson was received in 1903; he preached these in 1912-1913 (his preface, Easter
    # 1913). He wrote in English: no translation.
    _gutenberg(16309, title="Paradoxes of Catholicism", author="Robert Hugh Benson", year=1913,
               translation=None, chapters=_benson_chapters, genre="sermon",
               note_style=gutenberg_text.NoteStyle(
                   note=re.compile(r"^\[Footnote (\d+): (.*?)\]$", re.S), inline=True)),
    # Benson visited Lourdes in 1908, a Catholic since 1903; the book is of 1914. He wrote
    # in English: no translation.
    _gutenberg(18729, title="Lourdes", author="Robert Hugh Benson", year=1914, translation=None,
               chapters=_lourdes_chapters, genre="other",
               note_style=gutenberg_text.NoteStyle(heading="FOOTNOTES:", repeated=True)),
    # Gibbons wrote in English (first edition December 1876): no translation.
    _gutenberg(27435, title="The Faith of Our Fathers", author="James Gibbons", year=1876,
               translation=None, chapters=_gibbons_chapters, genre="other",
               note_style=gutenberg_text.NoteStyle(caller=_NOTE_NUMBER, note=_NOTE_LINE,
                                                   heading="FOOTNOTES"),
               columns=(GIBBONS_TABLE,), book_fixes=(GIBBONS_SECTS, GIBBONS_HOMICIDES, GIBBONS_CONVICTIONS,
                           GIBBONS_ILLEGITIMACY_PROTESTANT, GIBBONS_ILLEGITIMACY_CATHOLIC,
                           GIBBONS_NOTE_266)),
    # Rickaby, a Jesuit, wrote in English (1892; the fourth edition, 1918): no translation.
    _gutenberg(8103, title="Moral Philosophy: Ethics, Deontology and Natural Law",
               author="Joseph Rickaby", year=1892, translation=None,
               chapters=_rickaby_chapters, genre="manual",
               note_style=gutenberg_text.NoteStyle(
                   caller=re.compile(r"\[Footnote (\d+)\]"),
                   note=re.compile(r"^\[Footnote (\d+): (.*?)\]$", re.S), inline=True),
               book_fixes=(RICKABY_NOTES_12_13, RICKABY_NOTE_16, RICKABY_DIAGRAM,
                           RICKABY_FORMULA)),
    # Belloc, a Catholic from birth, wrote in English: no translation.
    _gutenberg(8442, title="Europe and the Faith", author="Hilaire Belloc", year=1920,
               translation=None, chapters=_belloc_chapters, genre="other",
               note_style=gutenberg_text.NoteStyle(
                   embedded=re.compile(r"\s?\[Footnote: (.*?)\]", re.S))),
    # Campion wrote the Rationes Decem in 1581, the year he was martyred.
    _gutenberg(13133, title="Ten Reasons", author="Edmund Campion", year=1581,
               translation="Joseph Rickaby (1910)", chapters=_campion_chapters,
               genre="treatise",
               note_style=gutenberg_text.NoteStyle(
                   note=re.compile(r"^\[Footnote (\d+): (.*?)\]$", re.S), inline=True,
                   begin="TRANSLATOR'S PREFACE.")),
    # Belloc, a Catholic from birth, wrote in English: no translation.
    _gutenberg(78085, title="The Catholic Church and History", author="Hilaire Belloc", year=1926,
               translation=None, chapters=_history_chapters, genre="other",
               note_style=gutenberg_text.NoteStyle(
                   heading="FOOTNOTES", end=re.compile(r"^Transcriber’s Note$"))),
    _gutenberg(34855, title="The Abiding Presence of the Holy Ghost in the Soul", author="Bede Jarrett",
               year=1918, translation=None, chapters=_jarrett_chapters, genre="other"),
    _gutenberg(48927, title="The Dream of Gerontius", author="John Henry Newman", year=1865,
               translation=None, chapters=_gerontius_chapters, genre="poem",
               note_style=gutenberg_text.NoteStyle(inline=True), verse=True),
    _gutenberg(35811, title="The Flowing Light of the Godhead (selections)",
               author="Mechthild of Magdeburg", year=1282, translation="Frances Bevan (1896)",
               chapters=_mechthild_chapters, genre="other", notes=MECHTHILD_NOTE,
               note_style=gutenberg_text.NoteStyle(inline=True), verse=2),
    _gutenberg(76305, title="The Catholic Church and Conversion", author="G. K. Chesterton",
               year=1926, translation=None, chapters=_conversion_chapters, genre="other"),
    _gutenberg(7403, title="Letters of Catherine Benincasa", author="Catherine of Siena", year=1380,
               translation=SCUDDER_1905, chapters=_catherine_letters_chapters, genre="letter",
               notes=CATHERINE_LETTERS_NOTE),
    _gutenberg(13672, title="The Unknown Eros", author="Coventry Patmore", year=1877, translation=None,
               chapters=_unknown_eros_chapters, genre="poem", notes=UNKNOWN_EROS_NOTE,
               verse="PROEM.",
               note_style=gutenberg_text.NoteStyle(caller=_BRACE_CALLER, note=_BRACE_NOTE,
                                                   heading="NOTES.")),
    _gutenberg(57192, title="Principle in Art", author="Coventry Patmore", year=1889, translation=None,
               chapters=_principle_in_art_chapters, genre="other",
               verse=True),                      # its quotations of verse are indented
    # Thompson's notes
    # are called by their page number in braces ("{55}"), Meynell's in Selected by a letter.
    _gutenberg(1469, title="Poems", author="Francis Thompson", year=1893, translation=None,
               chapters=_thompson_chapters("pg1469.txt"), genre="poem",
               verse="DEDICATION. TO WILFRID AND ALICE MEYNELL.",
               note_style=gutenberg_text.NoteStyle(caller=_BRACE_CALLER, note=_BRACE_NOTE,
                                                   heading="FOOTNOTES")),
    _gutenberg(1731, title="Sister Songs: An Offering to Two Sisters", author="Francis Thompson",
               year=1895, translation=None, chapters=_thompson_chapters("pg1731.txt"),
               genre="poem",
               verse="The Proem"),
    _gutenberg(1471, title="New Poems", author="Francis Thompson", year=1897, translation=None,
               chapters=_thompson_chapters("pg1471.txt"), genre="poem",
               verse="DEDICATION",
               note_style=gutenberg_text.NoteStyle(caller=_BRACE_CALLER, note=_BRACE_NOTE,
                                                   heading="FOOTNOTES")),
    _gutenberg(41215, title="Selected Poems of Francis Thompson", author="Francis Thompson", year=1908,
               translation=None, chapters=_thompson_chapters("pg41215.txt"), genre="poem",
               notes=THOMPSON_SELECTED_NOTE,
               verse='DEDICATION OF "POEMS"',
               note_style=gutenberg_text.NoteStyle(
                   caller=re.compile(r"\[([A-Z])\]"), note=re.compile(r"^\[([A-Z])\]\s*(.*)$", re.S),
                   inline=True)),
    _gutenberg(22403, title="Poems of Gerard Manley Hopkins", author="Gerard Manley Hopkins",
               year=1889, translation=None, chapters=_hopkins_chapters, genre="poem",
               notes=HOPKINS_NOTE,
               verse="(7) EARLY POEMS",
               # Nos. 73 and 74, which the transcription lacks, from the 1918 scan (Carter,
               # 6 Dec 2026), before Bridges's notes.
               supplement=(tuple(HOPKINS_1918_PAGES), "EDITOR'S NOTES"),
               note_style=gutenberg_text.NoteStyle(
                   marks=re.compile(r"\([1-7]\) ?+(?![Ii]t )|\* \(\*[^)]*\)"))),
    _gutenberg(50436, title="Protestantism and Catholicity Compared in Their Effects on the "
                     "Civilization of Europe",
               author="Jaime Balmes", year=1844, translation=HANFORD_KERSHAW_1851,
               chapters=_balmes_chapters, genre="treatise",
               notes=BALMES_NOTE,
               note_style=gutenberg_text.NoteStyle(
                   caller=re.compile(r"\[([A-Z])\]"), note=re.compile(r"^\[([A-Z])\]\s*(.*)$", re.S),
                   inline=True, marks=re.compile(r"\s*\[(?:\d+|[a-z])\]"))),
    # Balmes's Fundamental Philosophy in Brownson's English from the Spanish (1856), a
    # volume each, as Project Gutenberg prints them.
    *(_gutenberg(n, title=f"Fundamental Philosophy, Volume {v}", author="Jaime Balmes", year=1846,
               translation=BROWNSON_1856, chapters=_balmes_fp_chapters(f"pg{n}.txt"),
               genre="treatise",
               note_style=gutenberg_text.NoteStyle(inline=True), book_fixes=fixes)
      for n, v, fixes in ((48149, "I", (BALMES_FP_TO,)), (49244, "II", BALMES_FP_FIXES))),
    ThmlWork(file="anonymous2-cloud.xml", url="https://ccel.org/ccel/a/anonymous2/cloud.xml",
             title="The Cloud of Unknowing", author="Anonymous", year=1375,
             translation=UNDERHILL_1922, chapters=_cloud_chapters, genre="treatise",
             title_classes=_CLOUD_TITLES),
    ThmlWork(file="hilton-ladder.xml", url="https://ccel.org/ccel/h/hilton/ladder.xml",
             title="The Scale (or Ladder) of Perfection", author="Walter Hilton", year=1390,
             translation=CRESSY_1659, chapters=_scale_chapters, genre="treatise"),
    ThmlWork(file="hilton-treatise.xml", url="https://ccel.org/ccel/h/hilton/treatise.xml",
             title="Treatise Written to a Devout Man", author="Walter Hilton", year=1385,
             translation=ART_AND_BOOK_1901, chapters=_treatise_chapters, genre="treatise",
             title_classes=frozenset({"chtitle"})),
    ThmlWork(file="pascal-pensees.xml", url="https://ccel.org/ccel/p/pascal/pensees.xml",
             title="Pensées", author="Blaise Pascal", year=1662,
             translation="W. F. Trotter (1910)", chapters=_pensees_chapters, genre="other",
             notes=PENSEES_NOTE),
    ThmlWork(file="chesterton-everlasting.xml",
             url="https://ccel.org/ccel/c/chesterton/everlasting.xml",
             title="The Everlasting Man", author="G. K. Chesterton", year=1925,
             translation=None, chapters=_everlasting_chapters, genre="other"),   # apologetics
    # Manning gave the lectures in 1852, as a Catholic (received 1851); the file is the
    # ninth edition. He wrote in English: no translation.
    ThmlWork(file="manning-grounds.xml", url="https://ccel.org/ccel/m/manning_henry/grounds.xml",
             title="The Grounds of Faith", author="Henry Edward Manning", year=1852,
             translation=None, chapters=_grounds_chapters, genre="other"),   # lectures
    # Aquinas compiled the Matthew in 1262-1264 and the Mark about 1265.
    ThmlWork(file="aquinas-catena1.xml", url="https://ccel.org/ccel/a/aquinas/catena1.xml",
             title="Catena Aurea: Gospel of Matthew", author="Thomas Aquinas (compiler)",
             year=1264, translation=OXFORD_CATENA, chapters=_catena_chapters,
             genre="commentary"),
    ThmlWork(file="aquinas-catena2.xml", url="https://ccel.org/ccel/a/aquinas/catena2.xml",
             title="Catena Aurea: Gospel of Mark", author="Thomas Aquinas (compiler)",
             year=1265, translation=OXFORD_CATENA, chapters=_catena_chapters,
             genre="commentary"),
)


def _works(chapters, work: ThmlWork) -> list[Work] | None:
    """The works (D6) a plan's chapters belong to, in order, each titled by `_WORK_TITLES`,
    else its plan's `work_label` (Ruusbroec's three), else its first chapter's label, and
    credited to the document's author unless `_WORK_AUTHORS` names another, a "Pseudo-"
    author's work marked pseudonymous. None where no chapter has one."""
    out: dict[str, Work] = {}
    for _, _, plan in chapters:
        key = getattr(plan, "work_key", None)
        if key and key not in out:
            author = _WORK_AUTHORS.get((work.file, key), work.author)
            out[key] = Work(work_key=key, ordinal=len(out) + 1,
                            title=_WORK_TITLES.get((work.file, key), plan.work_label or plan.label),
                            author=author,
                            certainty="pseudonymous" if author.startswith("Pseudo-") else None)
    return list(out.values()) or None


# Works by another writer inside a document, by (file, work key): Hildebert of Lavardin's
# letter to Bernard (Letter XXXIV; R1 addendum, 3 Dec 2026), Hilton's Parable before Suso's
# Little Book, and the four pieces of the Devotions Schmitt's critical edition does not
# admit as Anselm's, and the three parts of Catherine of Genoa's Life and Doctrine.
_WORK_AUTHORS = {("bernard-letters.xml", "xxxvii"): "Hildebert of Lavardin",
                 ("suso-wisdom.xml", "ii.ii"): "Walter Hilton",
                 # The Cell of Self-Knowledge's second and fourth treatises.
                 ("gardner-cell.xml", "iv"): "Catherine of Siena",
                 ("gardner-cell.xml", "vi"): "Walter Hilton",
                 **{("anselm-devotions.xml", key): "Pseudo-Anselm" for key in _DEVOTIONS_PSEUDO},
                 **{("catherine_g-life.xml", key): who for key, _, who in _GENOA_WORKS}}
# A work's title where its first chapter's label is not it (a work in sections, or a
# label clipped; the Little Book's preface and parts).
_WORK_TITLES = {("suso-wisdom.xml", "ii.iv"): "Preface",
                ("suso-wisdom.xml", "iv"): "Part I", ("suso-wisdom.xml", "v"): "Part II",
                ("suso-wisdom.xml", "vi"): "Part III. One Hundred Meditations and Prayers",
                ("anselm-devotions.xml", "iii.iii"):
                "Meditation I. Concerning the Dignity and the Misery of Human Nature",
                # Meditation III's label is clipped; its work keeps the title whole.
                ("anselm-devotions.xml", "iii.v"):
                "Meditation III. To encourage the spirit not to fall into despair, since if we truly repent, we shall without doubt find mercy for all our sins",
                **{("catherine_g-life.xml", key): name for key, name, _ in _GENOA_WORKS}}


def build_work(work: ThmlWork) -> Document:
    path = os.path.join(_SRC, work.file)
    root = (gutenberg_text.read_root(path, work.note_style, work.verse, work.columns,
                                     work.book_fixes, work.supplement_path()) if work.ebook
            else _read_root(path))
    chapters = work.chapters(root)
    _verse_blocks([div for _, div, _ in chapters], work)
    # A Gutenberg paragraph is the printed one; a Catena passage is one Father's already;
    # the files in `_NO_REJOIN_FILES` print each paragraph whole.
    if (not work.ebook and work.file not in catena.FILES
            and work.file not in _NO_REJOIN_FILES):
        _rejoin_split_paragraphs([div for _, div, _ in chapters], work)
    parent_map = _build_parent_map(root)
    editor = _WorkEditor(work.file, work.source_key, parent_map,
                         title_classes=work.title_classes)
    doc = make_doc(collection=COLLECTION, filename=f"../{SOURCE_DIR}/{work.file}",
                   author=work.author, title=work.title,
                   chapters=chapters, source_key=work.source_key,
                   year=work.year, editor=editor, works=_works(chapters, work),
                   vulgate_references=bool(work.ebook) or work.file in _EDITION_REFERENCES,
                   extra_meta={"source_url": work.url,
                               **({"gutenberg_ebook": work.ebook} if work.ebook else {})})
    if doc is None:
        raise ValueError(f"{work.file}: no passages")
    doc.translation = work.translation
    doc.notes = work.notes
    return _catena_finish(doc) if work.file in catena.FILES else doc


def genre(source_key: str) -> str | None:
    """A work's genre by its source key (2.3's `document_facts`); None for another key."""
    return next((w.genre for w in WORKS if w.source_key == source_key), None)


def build_documents() -> list[Document]:
    return [build_work(w) for w in WORKS]
