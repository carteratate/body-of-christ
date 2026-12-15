"""Church Fathers ingestion — one Document per (father, work).

Parses each ANF/NPNF ThML volume into per-work documents with the correct
Church Father as author (not the series editor) and the specific work title.
Works nest to variable depth (work→chapter or work→book→chapter); book-structured
works (City of God, Against Heresies, …) stay ONE document, with the book carried
into the chapter label and metadata (flat sections for now; richer book→chapter
navigation can be layered on later without re-ingesting).

1.8c fixes what the ANF volumes' layout gets wrong: container names taken for authors,
the greetings printed above a letter's first chapter, the two Ignatian recensions printed
side by side, the commentators printed inside Peter of Alexandria's canons, Asterius
Urbanus's text held directly in its work div, and the works inside one document (D6).
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field, replace
from glob import glob
from xml.etree.ElementTree import Element, tostring

import defusedxml.ElementTree as ET

from model import Document, Work
from registry import drop_removed, removed_document_ids
from normalize.caps import smart_title_case
from normalize.text import fold_ligatures
from ingest.common import (_block_text, _build_parent_map, _cf_skippable, _strip_tags,
                           direct_blocks, iter_chapters)
from ingest.editorial import (PLAIN_CALLERS, RULE_LINE, Editor, Removed, _cut_brackets, _norm,
                               _record, span_sha1, strip_editorial_lines)
from ingest.editorial_keep import QuoteEdit, kept_quotes
from ingest import anf03, bede, irenaeus, npnf110, npnf202, npnf203, npnf204, npnf205, npnf206, npnf209, npnf211, stromata_chadwick
from ingest.thml_doc import (LABEL_MAX_CHARS, ChapterPlan, _chapter_label, _clip,
                             distinct_titles, make_doc)

_SRC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "church-fathers")
_SINGLE_AUTHOR = {"confessions.xml": "Augustine"}
_AUGUSTINE_FILES = {"city-of-god.xml", "on-the-holy-trinity.xml"}

# ------------------------------------------------------------------ 1.8b: NPNF Augustine

# The treatise volume whose div2s are each a work: "Doctrinal Treatises" and "Moral
# Treatises" split into their 16 works, the one exception to D6 (Carter, 4 Nov 2026).
# The registry pins On the Holy Trinity and On Continence to the two volumes' IDs.
_WORK_PER_DIV2 = frozenset({"on-the-holy-trinity.xml"})

# ------------------------------------------------------------------ 1.8d: On the Incarnation

# Volumes only some works of which are emitted, by file: {work div id: author}. NPNF2-04's
# On the Incarnation is Robertson's translation, which replaces Lawson's (1.8d); the rest of
# the volume (Against the Heathen, the anti-Arian works) is 5.6a's. The registry keeps the
# work's document ID. `checks.source_text.VOLUME_SCOPE` names the same divs.
VOLUME_WORKS = {"npnf204.xml": {"vii.ii": "Athanasius"}}

# ------------------------------------------------------------------ 1 Clement, complete

# A work an ANF volume prints again in a fuller text, which replaces the earlier volume's,
# by (file, div): the work it replaces, as (file, div), the author and the title the
# registry keeps. ANF I's 1 Clement (Roberts and Donaldson, from the Alexandrian
# manuscript) breaks off in chapter 57 and numbers the letter's last two chapters LVIII and
# LIX; ANF IX reprints the translation completed and revised by John Keith from the
# manuscript Bryennios found, chapters I to LXV (Carter, 4 Dec 2026). The document keeps
# its ID; its old passages redirect (`scripts/clement_registry.py`).
REPLACING_WORKS = {
    ("anf09.xml", "xii.iv"): (("apostolic fathers.xml", "ii.ii"), "Clement of Rome",
                              "First Epistle to the Corinthians"),
}
# The chapters each replacing work must build, in order, so a text that lost one (a
# CCEL change, a bad edit) is refused before it can replace a live document.
_REPLACING_CHAPTERS = {("anf09.xml", "xii.iv"): 65}
_REPLACED_WORKS = frozenset(old for old, _, _ in REPLACING_WORKS.values())
# "§1. " at the head of a section: before Robertson's italic analytical heading, or, in §5,
# which prints none, before the author's text.
_SECTION_NUMBER = re.compile(r"^\s*§\s*(\d+)\.\s*")

# ------------------------------------------------------------------ 5.6a: NPNF additions


@dataclass(frozen=True)
class NpnfWork:
    """One work an NPNF volume adds (5.6a): its div1, author and title. Only these divs
    of the volume are read, so its title pages, prolegomena and indexes stay out (rule G).
    `skip` names the editors' divs inside the work: an introduction, a translator's
    preface, a note on letters the volume does not translate, and a letter whose only
    text is the translator's bracketed summary of it. `letters` makes each div2 a work of
    the document (D6), as Cyprian's Epistles are."""
    div: str
    author: str
    title: str
    skip: frozenset[str] = frozenset()
    letters: bool = False
    # How the volume prints a chapter's head (`_HEADS`): Basil's "Chapter I." and title,
    # Cyril's lectures with their Scripture reading, Gregory's orations under the editor's
    # notes, Gregory's letters under "Ep. N." and the editor's dating.
    style: str = "basil"
    # Each chapter a work of the document, titled by its number (Gregory's orations, D6).
    works: bool = False
    # Chapters that are a work of their own inside the document, by first chapter div:
    # {div: (work key, title)}; a later chapter belongs to the last work opened (Cyril's
    # Mystagogical Lectures, whose authorship is disputed apart from the rest).
    groups: tuple = ()


# NPNF1-09's editors' divs inside its works: each title page and introduction, and the
# Benedictine preface to the Homilies on the Statues.
_NPNF109_SKIP = frozenset({
    *(f"{div}.i" for div in ("iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii",
                             "xiv", "xv", "xvi", "xvii", "xviii", "xix")),
    *(f"{div}.ii" for div in ("iv", "v", "vi", "vii", "viii", "x", "xv", "xvi", "xvii",
                              "xviii")),
    "xix.ii"})

# Basil's letters that NPNF2-08 summarizes in brackets instead of translating ("[A short
# letter of introduction.]") or prints by their title line alone (Letters 166 and 323 to
# 325), by div id, and the note on Letters 361 to 365, which it does not translate
# (ix.ccclvi).
_BASIL_SUMMARIES = frozenset(f"ix.{n}" for n in (
    "clxvii", "cccxxi", "cccxxii", "cccxxiii", "ccxcvii", "ccxcviii", "ccxcix", "ccci", "cccii", "ccciii", "cccv", "cccvi", "cccviii",
    "cccix", "cccx", "cccxi", "cccxii", "cccxiii", "cccxiv", "cccxv", "cccxvi", "cccxvii",
    "cccxviii", "cccxix", "cccxx", "cccxxiv", "cccxxv", "cccxxvi", "cccxxvii", "cccxxviii",
    "ccclvi"))
# NPNF2-07's editors' divs inside its works: title pages, Gifford's preface and
# introduction, the Prolegomena, the introduction to the Theological Orations, the
# introduction to the letters' first division, and three letters listed again in a later
# division with only the editor's pointer to where they are printed (Letters XLII, CCII
# and CXXV).
_NPNF207_SKIP = frozenset({"ii.i", "ii.ii", "ii.iii", "iii.i", "iii.ii", "iii.xii", "iv.i",
                           "iv.ii.i", "iv.iv.iii.i", "iv.iv.vi.vi", "iv.iv.ix.iv"})
# NPNF2-10's editors' divs inside its works: each work's introduction (and De Fide's
# preface and prefatory note), the editor's note on penitential discipline after
# Concerning Repentance (iv.vi.iii.xii), and his account of the Altar of Victory that opens
# the letters (v.i).
_NPNF210_SKIP = frozenset({"iv.i.i", "iv.ii.i", "iv.iii.i", "iv.iv.i", "iv.iv.ii", "iv.v.i",
                           "iv.vi.i", "iv.vi.iii.xii", "iv.vii.i", "iv.viii.i", "v.i"})
# Leo's letters that NPNF2-12 gives only as Feltoe's summary ("(Congratulating him on being
# present at the synod of Ephesus.)", or in brackets, as the "Second Tome", Letter CLXV,
# whose text he leaves to the Councils), or by a pointer to another letter ("See Letter
# CLVIII."), or only his note on it ("Much shorter than, but to nearly the same effect as,
# xxxi."), by div id. The two divs that print several letters' numbers (CXXI and CXXII;
# LXII to LXIV) are summaries too.
_LEO_SUMMARIES = frozenset(f"ii.iv.{n}" for n in (
    "ii", "iii", "v", "viii", "xi", "xiii", "xxv", "xxx", "xxxvi", "xli", "xlvi", "xlvii",
    "xlviii", "xlix", "l", "li", "liii", "liv", "lvii", "lviii", "lix", "lx", "lxv",
    "lxvi", "lxvii", "lxviii", "lxix", "lxx", "lxxi", "lxxii", "lxxiii", "lxxvi",
    "lxxviii", "lxxix", "lxxxi", "lxxxii", "lxxxiv", "lxxxv", "lxxxvi", "lxxxvii",
    "lxxxix", "xci", "xcii", "xciv", "xcv", "xcvii", "xcviii", "cii", "cv", "cvi",
    "cvii", "cix", "cx", "cxi", "cxiii", "cxvi", "cxix", "cxx", "cxxi", "cxxii",
    "cxxiv", "cxxv", "cxxvi", "cxxvii", "cxxviii", "cxxix", "cxxx", "cxxxi", "cxxxii",
    "cxxxiv", "cxxxv", "cxxxvi", "cxxxvii", "cxxxviii", "cxxxix", "cxl", "cxli",
    "cxlii", "cxliii", "cxliv", "cxlv", "cxlvi", "cxlvii", "cxlviii", "cxlix", "cli",
    "cliv", "clv", "clvii", "clix", "clxii", "clxiv", "clxvi", "clxvii"))
# Gregory's Register letters that NPNF2-13 gives by a pointer to an identical one ("For
# the rest of this epistle see preceding Epistle IX."), and NPNF2-13's editors' divs
# (title page, Barmby's literature list and his notes to the Pastoral Rule and Register).
_NPNF213_SKIP = frozenset({"ii.i", "ii.ii", "ii.iii", "ii.iv", "ii.ix.vii"})
# Augustine's letters that NPNF1-01 gives only as the translator's summary ("A short
# letter to Paulinus and Therasia repeating the request…", "Omitted, as only a fragment
# of the text of the letter is preserved"), by div id: their text is the editor's. Letter
# CCXXXVII is his account of the letter with extracts of the hymn it answers; LVI and
# LVII are printed as one line saying they are omitted.
_AUGUSTINE_LETTER_SUMMARIES = frozenset({"LVI", *(f"vii.1.{n}" for n in (
    "XII", "XXIV", "XXXII", "XLV", "XLIX", "LII", "LXX", "LXXX", "XCIV", "CCXXXVII"))})
# NPNF1-04's editors' divs inside its works: each title page, the argument or preface
# (On Two Souls and the Fundamental Epistle print their title over chapter 1 instead).
_NPNF104_SKIP = frozenset({
    "iv.iv.i", "iv.iv.ii", "iv.v.i", "iv.v.ii", "iv.vi.i", "iv.vii.i", "iv.viii.i",
    "iv.ix.i", "iv.ix.ii", "iv.x.i", "iv.x.ii", "v.iv.i", "v.iv.ii", "v.v.i", "v.v.ii",
    "v.vi.i", "v.vi.ii"})
# The books of On Baptism and the Answer to Petilian, each a work (D6): {work div: ((first
# chapter div, (work key, title)), …)}.
_NPNF104_BOOKS = {
    "v.iv": tuple((f"v.iv.{d}", (f"v.iv.{d}", f"Book {n}")) for n, d in (
        ("I", "iii"), ("II", "iv"), ("III", "v"), ("IV", "vi"), ("V", "vii"), ("VI", "viii"),
        ("VII", "ix"))),
    "v.v": tuple((f"v.v.{d}", (f"v.v.{d}", f"Book {n}")) for n, d in (
        ("I", "iii"), ("II", "iv"), ("III", "v")))}
# NPNF1-05's editors' divs inside its works: each title page, the extract from the
# Retractations (whose text `ingest.editorial_keep` keeps), the editors' notes, prefaces,
# advertisements, arguments and abstract, and the notes before On Marriage and
# Concupiscence II (whose two quotations of Augustine are kept too).
_NPNF105_SKIP = frozenset({
    *(f"{d}.i" for d in ("x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix",
                         "xx", "xxi")), "xxi.iii.i",
    *(f"{d}.ii" for d in ("x", "xi", "xii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx")),
    "xii.iii", "xiii.ii", "xiv.iii", "xvi.iii", "xvii.iii",
    "xi.iii", "xii.iv", "xiii.iii", "xiv.iv", "xx.iii", "xvi.vi.i"})
# (Grace and Free Will's "Abstract" div holds its chapters: its own lines are the head.)
# The books of NPNF1-05's works in several books, each a work (D6).
_NPNF105_BOOKS = {
    "x": (("x.iii", ("x.iii", "Book I")), ("x.iv", ("x.iv", "Book II")),
          ("x.v", ("x.v", "Book III"))),
    "xv": (("xv.iii", ("xv.iii", "Book I, On the Grace of Christ")),
           ("xv.iv", ("xv.iv", "Book II, On Original Sin"))),
    "xvi": (("xvi.v", ("xvi.v", "Book I")), ("xvi.vi.ii", ("xvi.vi", "Book II"))),
    "xvii": tuple((f"xvii.{d}", (f"xvii.{d}", f"Book {n}"))
                  for d, n in (("iv", "I"), ("v", "II"), ("vi", "III"), ("vii", "IV"))),
    "xviii": tuple((f"xviii.{d}", (f"xviii.{d}", f"Book {n}"))
                   for d, n in (("iii", "I"), ("iv", "II"), ("v", "III"), ("vi", "IV")))}
# NPNF1-07's Homilies on 1 John: the title page and the editor's introduction are not read,
# nor the editors' appendix of passages from Augustine's other works on verses of the
# Epistle (iv.xiv to iv.xix).
_NPNF107_HOMILIES_SKIP = frozenset({"iv.i", "iv.ii", "iv.xiv", "iv.xv", "iv.xvi", "iv.xvii",
                                    "iv.xviii", "iv.xix"})
NPNF_WORKS = {
    "npnf207.xml": (
        NpnfWork("ii", "Cyril of Jerusalem", "Catechetical Lectures", skip=_NPNF207_SKIP,
                 style="lectures",
                 groups=(("ii.iv", ("ii.iv", "Lectures to the Candidates for Baptism")),
                         ("ii.xxiii", ("ii.xxiii", "Mystagogical Lectures")))),
        NpnfWork("iii", "Gregory of Nazianzus", "Select Orations", skip=_NPNF207_SKIP,
                 style="orations", works=True),
        NpnfWork("iv", "Gregory of Nazianzus", "Select Letters", skip=_NPNF207_SKIP,
                 letters=True, style="letters207"),
    ),
    # NPNF2-05 (5.6a part 2): Gregory of Nyssa. The editors' introductions, notes,
    # arguments and summaries over a work are their own divs and are not read; the title
    # pages and prolegomena stand outside the works.
    "npnf205.xml": (
        NpnfWork("viii.i", "Gregory of Nyssa", "Against Eunomius", style="nyssa",
                 groups=(("viii.i.i", ("viii.i.i", "Letter I")),
                         ("viii.i.ii", ("viii.i.ii", "Letter II")),
                         # Book I's first section opens the treatise.
                         ("viii.i.iii.i", ("viii.i.iii", "Against Eunomius")))),
        NpnfWork("viii.ii", "Gregory of Nyssa", "Answer to Eunomius' Second Book",
                 skip=frozenset({"viii.ii.i"}), style="nyssa"),
        NpnfWork("viii.iii", "Gregory of Nyssa",
                 "On the Holy Spirit, Against the Followers of Macedonius", style="nyssa"),
        NpnfWork("viii.iv", "Gregory of Nyssa", "On the Holy Trinity, to Eustathius",
                 style="nyssa"),
        NpnfWork("viii.v", "Gregory of Nyssa", "On \u201cNot Three Gods,\u201d to Ablabius",
                 style="nyssa"),
        NpnfWork("viii.vi", "Gregory of Nyssa", "On the Faith, to Simplicius", style="nyssa"),
        NpnfWork("ix.ii", "Gregory of Nyssa", "On Virginity", skip=frozenset({"ix.ii.i"}),
                 style="nyssa"),
        NpnfWork("ix.iii", "Gregory of Nyssa", "On Infants' Early Deaths", style="nyssa"),
        NpnfWork("ix.iv", "Gregory of Nyssa", "On Pilgrimages", style="nyssa"),
        NpnfWork("x.ii", "Gregory of Nyssa", "On the Making of Man",
                 skip=frozenset({"x.ii.i"}), style="nyssa"),
        NpnfWork("x.iii", "Gregory of Nyssa", "On the Soul and the Resurrection",
                 skip=frozenset({"x.iii.i"}), style="nyssa"),
        NpnfWork("xi.ii", "Gregory of Nyssa", "The Great Catechism",
                 skip=frozenset({"xi.ii.i"}), style="nyssa"),
        NpnfWork("xii.ii", "Gregory of Nyssa", "Funeral Oration on Meletius", style="nyssa"),
        NpnfWork("xii.iii", "Gregory of Nyssa", "On the Baptism of Christ", style="nyssa"),
        NpnfWork("xiii", "Gregory of Nyssa", "Letters of Gregory of Nyssa",
                 skip=frozenset({"xiii.i"}), letters=True, style="nyssa"),
    ),
    "npnf208.xml": (
        NpnfWork("vii", "Basil", "On the Holy Spirit", skip=frozenset({"vii.i"})),
        NpnfWork("viii", "Basil", "The Hexaemeron", skip=frozenset({"viii.i"})),
        NpnfWork("ix", "Basil", "Letters", skip=frozenset({"ix.i"}) | _BASIL_SUMMARIES,
                 letters=True),
    ),
    # Ambrose's works keep NPNF2-10's own titles where Basil's would be the same ("Three
    # Books on the Holy Spirit", "Selections from the Letters"), so neither is renamed.
    "npnf210.xml": tuple(
        NpnfWork(div, "Ambrose", title, skip=_NPNF210_SKIP, style="ambrose",
                 letters=div == "v")
        for div, title in (("iv.i", "On the Duties of the Clergy"),
                           ("iv.ii", "Three Books on the Holy Spirit"),
                           ("iv.iii", "On the Decease of His Brother Satyrus"),
                           ("iv.iv", "Exposition of the Christian Faith"),
                           ("iv.v", "On the Mysteries"),
                           ("iv.vi", "Concerning Repentance"),
                           # Its printed title with its dedication, which stands alone
                           # in Book I's div above the chapters.
                           ("iv.vii", "Concerning Virgins, to Marcellina, His Sister"),
                           ("iv.viii", "Concerning Widows"),
                           ("v", "Selections from the Letters"))),
    "npnf212.xml": (
        # Named for him here, so Basil's Letters keep their title (`distinct_titles`).
        NpnfWork("ii.iv", "Leo the Great", "Letters of Leo the Great", skip=_LEO_SUMMARIES,
                 letters=True, style="leo"),
        NpnfWork("ii.v", "Leo the Great", "Sermons", style="leo", works=True),
        # Barmby's preface on the title (iii.iv.i) is the editor's.
        NpnfWork("iii.iv", "Gregory the Great", "The Book of Pastoral Rule",
                 skip=frozenset({"iii.iv.i"}), style="pastoral"),
        NpnfWork("iii.v", "Gregory the Great", "Register of Letters, Books I to VIII",
                 letters=True, style="register"),
    ),
    # 5.6a part 2: Jerome (Fremantle, 1893). The letters Fremantle only summarises are not
    # read (`npnf206.SUMMARY_ONLY`); his prolegomena and prefaces are not either.
    npnf206.FILE: (
        NpnfWork("v", "Jerome", "Letters of Jerome", skip=npnf206.SUMMARY_ONLY, letters=True,
                 style="jerome"),
        *(NpnfWork(div, "Jerome", title, style="jerome") for div, title in (
            ("vi.i", "The Life of Paulus the First Hermit"),
            ("vi.ii", "The Life of S. Hilarion"),
            ("vi.iii", "The Life of Malchus, the Captive Monk"),
            ("vi.iv", "The Dialogue Against the Luciferians"),
            ("vi.v", "The Perpetual Virginity of Blessed Mary"),
            ("vi.vi", "Against Jovinianus"),
            ("vi.vii", "Against Vigilantius"),
            ("vi.viii", "To Pammachius Against John of Jerusalem"),
            ("vi.ix", "Against the Pelagians"))),
        NpnfWork("vii", "Jerome", "Prefaces", skip=npnf206.PREFACE_SKIP, style="jerome"),
    ),
    # 5.6a part 2: Hilary of Poitiers and John of Damascus. The editors' introductions
    # (ii.iii, ii.iv.i, ii.v.i, ii.vi.i) and Lequien's prologue (iii.iii) are not read.
    npnf209.FILE: (
        NpnfWork("ii.iv.ii", "Hilary of Poitiers", "De Synodis", style="hilary"),
        NpnfWork("ii.v.ii", "Hilary of Poitiers", "De Trinitate", style="hilary"),
        NpnfWork("ii.vi.ii", "Hilary of Poitiers", "Homilies on the Psalms", style="hilary"),
        NpnfWork("iii.iv", "John of Damascus", "An Exact Exposition of the Orthodox Faith",
                 style="hilary"),
    ),
    # 5.6a part 2: Vincent of Lérins and John Cassian (NPNF2-11, 1894). The editors'
    # introduction to the Commonitory and their three appendices, Gibson's prolegomena, and
    # Roberts's account of Sulpicius's life and writings (ii.i) are not read.
    npnf211.FILE: (
        # Sulpicius Severus (Roberts's translation): the Life of St. Martin, the three
        # letters, the Dialogues and the Sacred History. The seven doubtful letters are
        # Pseudo-Sulpicius; the two to Claudia, Pelagius's and his circle's, are built to be
        # left out whole (`scripts/npnf_registry.EXCLUDED_DOCUMENTS`; Carter, 7 Dec 2026).
        # Roberts's account of the life and writings (ii.i) is not read.
        NpnfWork("ii.ii", "Sulpicius Severus", "The Life of St. Martin", style="cassian"),
        NpnfWork("ii.iii", "Sulpicius Severus", "Letters of Sulpicius Severus", letters=True,
                 style="cassian"),
        NpnfWork("ii.iv", "Sulpicius Severus", "Dialogues", style="cassian",
                 groups=npnf211.DIALOGUE_GROUPS),
        NpnfWork("ii.v", "Pseudo-Sulpicius Severus", "Letters Attributed to Sulpicius Severus",
                 skip=frozenset({"ii.v.i", "ii.v.ii"}), letters=True, style="cassian"),
        NpnfWork("ii.v.i", "Pseudo-Sulpicius Severus",
                 "A Letter to His Sister Claudia, Concerning the Last Judgment", style="cassian"),
        # Pelagius's, among his certain works (Quasten, after Greshake): credited to him.
        NpnfWork("ii.v.ii", "Pelagius",
                 "A Letter to His Sister Claudia, Concerning Virginity", style="cassian"),
        NpnfWork("ii.vi", "Sulpicius Severus", "The Sacred History", style="cassian"),
        NpnfWork("iii", "Vincent of Lérins", "The Commonitory",
                 skip=frozenset({"iii.i", "iii.xxxv", "iii.xxxvi", "iii.xxxvii"}),
                 style="cassian"),
        NpnfWork(npnf211.INSTITUTES, "John Cassian", "The Institutes",
                 skip=npnf211.OMITTED_DIVS, style="cassian"),
        NpnfWork(npnf211.CONFERENCES, "John Cassian", "The Conferences",
                 skip=npnf211.OMITTED_DIVS, style="cassian",
                 groups=npnf211.CONFERENCE_GROUPS),
        NpnfWork(npnf211.INCARNATION, "John Cassian",
                 "On the Incarnation of the Lord, Against Nestorius", style="cassian"),
    ),
    "npnf213.xml": (
        NpnfWork("ii", "Gregory the Great", "Register of Letters, Books IX to XIV",
                 skip=_NPNF213_SKIP, letters=True, style="register"),
        # 5.6a part 2: Ephrem and Aphrahat (Gwynn, 1898). Each part's title page is the
        # editor's; so are the two Nisibene "hymns" whose only text is his bracketed note
        # on the hymns the manuscript lacks (iii.iv.ix, iii.iv.xxiii).
        NpnfWork("iii.iv", "Ephrem the Syrian", "The Nisibene Hymns",
                 skip=frozenset({"iii.iv.i", "iii.iv.ix", "iii.iv.xxiii"}), style="ephrem"),
        NpnfWork("iii.v", "Ephrem the Syrian", "Hymns on the Nativity",
                 skip=frozenset({"iii.v.i"}), style="ephrem"),
        # Hymns I to XII are disputed and XIII to XV not Ephrem's (Carter, 5 Dec 2026):
        # each set a work of its own.
        NpnfWork("iii.vi", "Ephrem the Syrian", "Hymns for the Feast of the Epiphany",
                 skip=frozenset({"iii.vi.i"}), style="ephrem",
                 groups=(("iii.vi.ii", ("iii.vi.ii", "Hymns I to XII")),
                         ("iii.vi.xiv", ("iii.vi.xiv", "Hymns XIII to XV")))),
        NpnfWork("iii.vii", "Ephrem the Syrian", "The Pearl: Seven Hymns on the Faith",
                 skip=frozenset({"iii.vii.i"}), style="ephrem"),
        NpnfWork("iii.viii", "Ephrem the Syrian", "Three Homilies",
                 skip=frozenset({"iii.viii.i"}), style="ephrem", works=True),
        NpnfWork("iii.ix", "Aphrahat", "Select Demonstrations",
                 skip=frozenset({"iii.ix.i"}), style="ephrem", works=True),
    ),
    # Parker's Dionysius (1897, 1899): the four treatises and the letters. Parker's
    # prefaces stand in the work divs themselves, outside any chapter; his note on Divine
    # Names (i.ii.xiv), the Syriac liturgy he appends, his essay on genuineness and the
    # appendices are not read. The letters keep the volume's title, so Basil's "Letters"
    # is not renamed.
    # NPNF2-02 (5.6a, from the expansion sweep's section 5): the Ecclesiastical Histories of
    # Socrates and Sozomen (`ingest.npnf202`).
    npnf202.FILE: tuple(NpnfWork(div, author, title, skip=npnf202.SKIP, style="npnf202")
                        for div, title, author in npnf202.WORKS),
    # ANF IX (1896): two of its remains (5.6a, from the expansion sweep's section 5), each
    # printed as one div after the editors' title page and introduction, which are not
    # read. Aristides's Apology is built from the Syriac only: the Greek beside it is the
    # text as reworked in the romance of Barlaam and Joasaph, one copy kept (provisional,
    # 7 Dec 2026, as for NPNF2-13's hymn printed twice).
    "anf09.xml": (
        NpnfWork("xiii", "Aristides", "The Apology of Aristides the Philosopher",
                 skip=frozenset({"xiii.i", "xiii.ii", "xiii.iii"}), style="anf09"),
        NpnfWork("xiv", "Anonymous", "The Passion of the Scillitan Martyrs",
                 skip=frozenset({"xiv.i", "xiv.ii"}), style="anf09"),
    ),
    # ANF III (5.6a, from the expansion sweep's section 5): Tertullian's works of his
    # Catholic years and the Passion of Perpetua and Felicitas (`ingest.anf03`).
    anf03.FILE: tuple(NpnfWork(div, author, title, skip=anf03.SKIP, style="anf03",
                               groups=anf03.GROUPS.get(div, ()))
                      for div, title, author in anf03.WORKS),
    # Bede's Ecclesiastical History in A. M. Sellar's revision of Giles (1907; 5.6a, from the
    # expansion sweep's section 5): the five books (`v`), each chapter a div; the editor's
    # preface, introduction and life of Bede are outside it. CCEL's copy does not print
    # Bede's own preface, the dedication to King Ceolwulf.
    # Irenaeus's Demonstration of the Apostolic Preaching in J. Armitage Robinson's
    # translation from the Armenian (SPCK, 1920; 5.6a, from the expansion sweep's section
    # 5): the text (`iv`), one chapter of his hundred numbered sections; Robinson's preface
    # and introduction and the indexes are outside it.
    "irenaeus-demonstr.xml": (NpnfWork("iv", "Irenaeus",
                                       "The Demonstration of the Apostolic Preaching",
                                       style="irenaeus"),),
    "bede-history.xml": (NpnfWork("v", "Bede", "The Ecclesiastical History of the English Nation",
                                  style="bede"),),
    # NPNF2-03 (5.6a, from the expansion sweep's section 5): Jerome's and Gennadius's Lives
    # of Illustrious Men, Jerome's Apology against Rufinus and Pope Anastasius's letter on
    # Rufinus (`ingest.npnf203`); Theodoret and Rufinus wait for Carter's rule A call.
    npnf203.FILE: tuple(NpnfWork(div, author, title, skip=npnf203.SKIP, style="npnf203")
                        for div, title, author in npnf203.WORKS)
    + tuple(NpnfWork(div, "Rufinus of Aquileia", title, skip=npnf203.SKIP, style="npnf203")
            for div, title, _ in npnf203.RUFINUS)
    + tuple(NpnfWork(div, "Theodoret of Cyrus", title, skip=npnf203.SKIP | npnf203.THEODORET_SKIP,
                     style="npnf203", letters=div == "iv.x")
            for div, title in npnf203.THEODORET),
    "dionysius-works.xml": tuple(
        NpnfWork(div, "Pseudo-Dionysius", title, skip=frozenset({"i.ii.xiv"}),
                 style="dionysius", letters=div == "i.iv")
        for div, title in (("i.ii", "On the Divine Names"), ("i.iii", "The Mystic Theology"),
                           ("i.iv", "Letters of Dionysius the Areopagite"),
                           ("iii.ii", "On the Heavenly Hierarchy"),
                           ("iii.iii", "On the Ecclesiastical Hierarchy"))),
    # NPNF1-09: each work is a div1 whose first div2 is its title page and, mostly, the
    # next its translator's introduction (`_NPNF109_SKIP`); Schaff's prolegomena, the
    # Benedictine preface to the Statues and the indexes are not read. Titles are the
    # volume's, tidied (CCEL's "Matt. xxvi. 19" for verse 39 is left out of the title).
    "npnf109.xml": tuple(
        NpnfWork(div, "John Chrysostom", title, skip=_NPNF109_SKIP, style="chrysostom",
                 letters=div in ("xvii", "xviii"), works=div in ("vii", "ix", "x", "xv", "xix"))
        for div, title in (
            ("iv", "Treatise Concerning the Christian Priesthood"),
            ("v", "An Exhortation to Theodore After His Fall"),
            ("vi", "Letter to a Young Widow"),
            ("vii", "Homilies on S. Ignatius and S. Babylas"),
            ("viii", "Homily Concerning Lowliness of Mind"),
            ("ix", "Instructions to Catechumens"),
            ("x", "Three Homilies Concerning the Power of Demons"),
            ("xi", "Homily on the Passage \u201cFather, If It Be Possible, Let This Cup Pass "
                   "from Me,\u201d and Against Marcionists and Manich\u00e6ans"),
            ("xii", "Homily on the Paralytic Let Down Through the Roof, and Concerning the "
                    "Equality of the Divine Father and the Son"),
            ("xiii", "Homily to Those Who Had Not Attended the Assembly"),
            ("xiv", "Homily Against Publishing the Errors of the Brethren, and Uttering "
                    "Imprecations upon Enemies"),
            ("xv", "Two Homilies on Eutropius"),
            ("xvi", "A Treatise to Prove that No One Can Harm the Man Who Does Not Injure "
                    "Himself"),
            ("xvii", "Letters to Olympias"),
            ("xviii", "Correspondence with Innocent, Bishop of Rome"),
            ("xix", "The Homilies on the Statues to the People of Antioch"))),
    # NPNF1-10: the ninety homilies on Matthew in one div, each homily a work. The Oxford
    # edition's title page, Marriott's preface to it and Riddle's introductory essay are
    # not read.
    # CCEL's transcription lacks Homilies LIII, LIV, LVIII and LXXIX, and numbers its divs
    # as if it did not; the printed number lines are read.
    "npnf110.xml": (
        NpnfWork("iii", "John Chrysostom", "Homilies on the Gospel of Saint Matthew",
                 skip=frozenset({"iii.i", "iii.ii", "iii.iii"}), style="homilies", works=True),
    ),
    # NPNF1-11: the fifty-five homilies on Acts and the thirty-two on Romans, with "The
    # Argument", Chrysostom's opening homily on Romans; Marriott's Oxford preface to
    # Romans (vii.i), Romans' title page (the own text of vii) and the volume's title pages
    # and prefaces outside these divs are not read.
    "npnf111.xml": (
        NpnfWork("vi", "John Chrysostom", "Homilies on the Acts of the Apostles",
                 style="homilies", works=True),
        NpnfWork("vii", "John Chrysostom", "Homilies on the Epistle to the Romans",
                 skip=frozenset({"vii.i"}), style="homilies", works=True),
    ),
    # NPNF1-12: the forty-four homilies on First Corinthians, opened by Chrysostom's
    # "Argument", and the thirty on Second Corinthians; the volume's title pages and the
    # Oxford and American prefaces (iii) are not read.
    "npnf112.xml": (
        NpnfWork("iv", "John Chrysostom", "Homilies on the First Epistle to the Corinthians",
                 style="homilies", works=True),
        NpnfWork("v", "John Chrysostom", "Homilies on the Second Epistle to the Corinthians",
                 style="homilies", works=True),
    ),
    # NPNF1-13: the commentary on Galatians and the homilies on Ephesians to Philemon, ten
    # works, with Chrysostom's own arguments and introductory discourse before some; the
    # title pages, prefaces and Broadus's essay "St. Chrysostom as a Homilist" (signed
    # J.A.B.) are not read.
    "npnf113.xml": (
        NpnfWork("iii.iii", "John Chrysostom", "Commentary on the Epistle to the Galatians",
                 style="homilies", works=True),
        NpnfWork("iii.iv", "John Chrysostom", "Homilies on the Epistle to the Ephesians",
                 style="homilies", works=True),
        NpnfWork("iv.iii", "John Chrysostom", "Homilies on the Epistle to the Philippians",
                 style="homilies", works=True),
        NpnfWork("iv.iv", "John Chrysostom", "Homilies on the Epistle to the Colossians",
                 style="homilies", works=True),
        NpnfWork("iv.v", "John Chrysostom", "Homilies on the First Epistle to the Thessalonians",
                 style="homilies", works=True),
        NpnfWork("iv.vi", "John Chrysostom", "Homilies on the Second Epistle to the Thessalonians",
                 style="homilies", works=True),
        NpnfWork("v.iii", "John Chrysostom", "Homilies on the First Epistle to Timothy",
                 style="homilies", works=True),
        NpnfWork("v.iv", "John Chrysostom", "Homilies on the Second Epistle to Timothy",
                 style="homilies", works=True),
        NpnfWork("v.v", "John Chrysostom", "Homilies on the Epistle to Titus",
                 style="homilies", works=True),
        NpnfWork("v.vi", "John Chrysostom", "Homilies on the Epistle to Philemon",
                 style="homilies", works=True),
    ),
    # NPNF1-14: the eighty-eight homilies on John, the first Chrysostom's own preface, and
    # the thirty-four on Hebrews, opened by his "Argument"; the editors' preface to John
    # (iv.ii), the American reviser's introduction to Hebrews (v.iii), the title pages and
    # the comparative table of editions are not read.
    "npnf114.xml": (
        NpnfWork("iv", "John Chrysostom", "Homilies on the Gospel of Saint John",
                 skip=frozenset({"iv.i", "iv.ii"}), style="homilies", works=True),
        NpnfWork("v", "John Chrysostom", "Homilies on the Epistle to the Hebrews",
                 skip=frozenset({"v.i", "v.ii", "v.iii"}), style="homilies", works=True),
    ),
    # NPNF1-01: Cunningham's Letters of Augustine (1886). The Confessions before them are
    # Pilkington's, not read: Pusey's are in the corpus (Carter, 5 Dec 2026).
    "npnf101.xml": (
        NpnfWork("vii.1", "Augustine", "Letters of Augustine",
                 skip=_AUGUSTINE_LETTER_SUMMARIES, letters=True, style="augustine-letters"),
    ),
    # NPNF1-04: Augustine's anti-Manichaean and anti-Donatist works. Each work's title page,
    # the editors' argument or preface (and the volume's essays) are not read.
    "npnf104.xml": tuple(
        NpnfWork(div, "Augustine", title, skip=_NPNF104_SKIP, style="augustine-treatise",
                 groups=_NPNF104_BOOKS.get(div, ()))
        for div, title in (
            ("iv.iv", "On the Morals of the Catholic Church"),
            ("iv.v", "On the Morals of the Manichaeans"),
            ("iv.vi", "On Two Souls, Against the Manichaeans"),
            ("iv.vii", "Acts or Disputation Against Fortunatus the Manichaean"),
            ("iv.viii", "Against the Epistle of Manichaeus Called Fundamental"),
            ("iv.ix", "Reply to Faustus the Manichaean"),
            ("iv.x", "Concerning the Nature of Good, Against the Manichaeans"),
            ("v.iv", "On Baptism, Against the Donatists"),
            ("v.v", "Answer to the Letters of Petilian, the Donatist"),
            ("v.vi", "The Correction of the Donatists"))),
    # NPNF1-05: Augustine's anti-Pelagian works. The Gift of Perseverance, which the volume
    # prints as the second book of the Predestination of the Saints, is a document of its
    # own, as Augustine wrote it.
    "npnf105.xml": tuple(
        NpnfWork(div, "Augustine", title, skip=_NPNF105_SKIP, style="augustine-treatise",
                 groups=_NPNF105_BOOKS.get(div, ()))
        for div, title in (
            ("x", "On the Merits and Forgiveness of Sins, and on the Baptism of Infants"),
            ("xi", "On the Spirit and the Letter"),
            ("xii", "On Nature and Grace"),
            ("xiii", "On Man\u2019s Perfection in Righteousness"),
            ("xiv", "On the Proceedings of Pelagius"),
            ("xv", "On the Grace of Christ, and on Original Sin"),
            ("xvi", "On Marriage and Concupiscence"),
            ("xvii", "On the Soul and Its Origin"),
            ("xviii", "Against Two Letters of the Pelagians"),
            ("xix", "On Grace and Free Will"),
            ("xx", "On Rebuke and Grace"),
            ("xxi.ii", "On the Predestination of the Saints"),
            ("xxi.iii", "On the Gift of Perseverance"))),
    # NPNF1-06: the Sermon on the Mount and the Harmony of the Gospels (books, each a work),
    # and the Sermons on Selected Lessons of the New Testament (each sermon a work).
    "npnf106.xml": (
        NpnfWork("v", "Augustine", "Our Lord\u2019s Sermon on the Mount", skip=frozenset({"v.i"}),
                 style="augustine-treatise",
                 groups=(("v.ii", ("v.ii", "Book I")), ("v.iii", ("v.iii", "Book II")))),
        NpnfWork("vi", "Augustine", "The Harmony of the Gospels",
                 skip=frozenset({"vi.i", "vi.ii", "vi.iii"}), style="augustine-treatise",
                 groups=tuple((f"vi.{d}", (f"vi.{d}", f"Book {n}"))
                              for d, n in (("iv", "I"), ("v", "II"), ("vi", "III"),
                                           ("vii", "IV")))),
        NpnfWork("vii", "Augustine", "Sermons on Selected Lessons of the New Testament",
                 skip=frozenset({"vii.i", "vii.ii"}), style="augustine-sermons", works=True)),
    # NPNF1-07: the Tractates on John and the Homilies on 1 John (each a work, read as
    # homilies), and the two books of the Soliloquies (each a work).
    "npnf107.xml": (
        NpnfWork("iii", "Augustine", "Lectures or Tractates on the Gospel According to St. John",
                 skip=frozenset({"iii.i"}), style="homilies", works=True),
        NpnfWork("iv", "Augustine", "Ten Homilies on the First Epistle of John",
                 skip=_NPNF107_HOMILIES_SKIP, style="homilies", works=True),
        NpnfWork("v", "Augustine", "Soliloquies", skip=frozenset({"v.i", "v.ii"}),
                 style="homilies", works=True)),
    # NPNF1-08: the Expositions on the Psalms, Coxe's condensation of the Oxford
    # translation; each psalm a work, and each part of Psalm CXIX.
    "npnf108.xml": (
        NpnfWork("ii", "Augustine", "Expositions on the Book of Psalms",
                 skip=frozenset({"ii.i", "ii.ii", "ii.iii"}), style="augustine-psalms",
                 works=True),),
    # NPNF2-04 beside On the Incarnation (`VOLUME_WORKS`): Athanasius's other works, and
    # the documents by others the volume prints with them (`ingest.npnf204`). The Four
    # Discourses are one document, each Discourse a work.
    npnf204.FILE: tuple(
        NpnfWork(w.div, w.author, w.title, skip=w.skip, style="athanasius",
                 letters=w.kind == "letters",
                 groups=tuple((div, (div, title)) for div, title in
                              ((f"{d}.i", t) for d, t in npnf204.DISCOURSES))
                 if w.kind == "discourses" else ())
        for w in npnf204.WORKS),
}
# Works inside a document another author wrote (`NpnfWork.groups`), by work key: the
# Fourth Discourse, which Quasten does not give to Athanasius; NPNF2-13's Epiphany hymns
# XIII to XV, dialogue poems none give Ephrem (Brock, Brief Guide; Carter, 5 Dec 2026).
_GROUP_AUTHORS = {**anf03.GROUP_AUTHORS, "xxi.ii.vi.i": "Pseudo-Athanasius", "iii.vi.xiv": "Pseudo-Ephrem",
                  # NPNF2-05: Peter of Sebaste's reply to Gregory, before Against Eunomius.
                  "viii.i.ii": "Peter of Sebaste"}
# A letter part of which is another writer's, cut into a work of its own at the paragraph
# that opens that part, by (file, letter div): (first paragraph id, the part's label).
# Letter 197's second section, on the relics of Dionysius of Milan, is not Basil's
# (Cavallin 1945, in Quasten; Fedwick 1981, "De reliquis Dionysii").
_LETTER_PARTS = {("npnf208.xml", "ix.cxcviii"): ("ix.cxcviii-p9", "Section 2"),
                 # Gregory's Register II, 41: some manuscripts give the letter in another
                 # form, with a paper on monasteries' privileges, which Barmby prints after
                 # it under a note (cut, rule G).
                 ("npnf212.xml", "iii.v.ii.xxii"): ("iii.v.ii.xxii-p6", "Second version")}
_LETTER_PARTS[("npnf101.xml", "vii.1.CCL")] = ("vii.1.CCL-p14", "Fragment to Classicianus")
# Parts addressed to someone else than the letter they follow: labelled by their own
# address alone, not under the letter's ("To Auxilius").
_ADDRESSED_PARTS = frozenset({("npnf101.xml", "vii.1.CCL")})
# The headings inside such a part, by paragraph id: level. The paper the second version of
# Register II, 41 appends opens "Of the privileges of Monasteries."
_PART_HEADINGS = {"iii.v.ii.xxii-p8": 2}
# Letters in a collection that another writer sent, by (file, letter div): the sender,
# from the letter's title line, as 1.8c credits Cyprian's correspondents ("Antipater to
# Basil."). 3.2's labels (`attributions`) add the rest.

_NPNF_SENDERS = {
    # NPNF2-13: the inquirer's letter Aphrahat's Demonstrations answer.
    ("npnf213.xml", "iii.ix.ii"): "Anonymous",
    # NPNF2-06: the letters to Jerome and others that the volume translates.
    **{("npnf206.xml", f"v.{n}"): sender for n, sender in (
        ("XXXV", "Damasus I"),
        ("LI", "Epiphanius of Salamis"), ("LXXX", "Rufinus of Aquileia"),
        ("LXXXIII", "Pammachius and Oceanus"), ("LXXXVII", "Theophilus of Alexandria"),
        ("LXXXIX", "Theophilus of Alexandria"), ("XC", "Theophilus of Alexandria"),
        ("XCI", "Epiphanius of Salamis"), ("XCV", "Anastasius I"),
        ("CXIII", "Theophilus of Alexandria"), ("CXXXV", "Innocent I"),
        ("CXXXVI", "Innocent I"), ("CXXXVII", "Innocent I"), ("CXLIV", "Augustine"))},
    # NPNF1-01: the Christians' letters to Augustine his collection keeps (Carter, 5 Dec
    # 2026); the four pagans' leave under rule A (`scripts/npnf_registry.EXCLUDED`).
    **{("npnf101.xml", f"vii.1.{n}"): sender for n, sender in (
        ("V", "Nebridius"), ("VI", "Nebridius"), ("VIII", "Nebridius"),
        ("XXV", "Paulinus of Nola and Therasia"), ("XXX", "Paulinus of Nola and Therasia"),
        ("XXXIX", "Jerome"), ("XLVI", "Publicola"), ("LXVIII", "Jerome"),
        ("LXXII", "Jerome"), ("LXXV", "Jerome"), ("LXXXI", "Jerome"),
        ("CXVII", "Dioscorus"), ("CXXIII", "Jerome"), ("CXXXVI", "Marcellinus"),
        ("CLVIII", "Evodius of Uzalis"), ("CLXIII", "Evodius of Uzalis"),
        ("CLXV", "Jerome"), ("CLXXII", "Jerome"), ("CXCV", "Jerome"),
        ("CCI", "Honorius and Theodosius II"), ("CCII", "Jerome"))},
    ("npnf208.xml", "ix.clxxxviii"): "Antipater",
    # NPNF2-03: Leo's letter to Theodoret, printed as his CXIII (a).
    ("npnf203.xml", "iv.x.cxiv"): "Leo the Great",
    # NPNF1-09: Innocent I's two letters in the correspondence with Chrysostom.
    ("npnf109.xml", "xviii.v"): "Innocent I", ("npnf109.xml", "xviii.vi"): "Innocent I",
    # NPNF2-12: the letters to Leo his collection keeps, and two to Gregory in his Register.
    **{("npnf212.xml", div): sender for div, sender in (
        ("ii.iv.xxi", "Eutyches"), ("ii.iv.xxii", "Flavian of Constantinople"),
        ("ii.iv.xxvi", "Flavian of Constantinople"), ("ii.iv.lii", "Theodoret of Cyrus"),
        ("ii.iv.lv", "Galla Placidia"), ("ii.iv.lxiii", "Ceretius, Salonius and Veranus"),
        ("ii.iv.xciii", "Council of Chalcedon"), ("ii.iv.xcvi", "Anatolius of Constantinople"),
        ("iii.v.ii.xxx", "Licinianus of Cartagena"), ("iii.v.iii.xxix", "John of Ravenna"))},
    # NPNF2-13: three letters to Gregory.
    **{("npnf213.xml", div): sender for div, sender in (
        ("ii.v.xxx", "Recared"), ("ii.v.lx", "Columbanus"), ("ii.x.vii", "Felix of Messana"))},
    # The Memorial of the prefect Symmachus, among Ambrose's letters (rule A takes it
    # out: he was not a Christian).
    ("npnf210.xml", "v.iii"): "Symmachus",
}
# The line over a chapter, homily or letter that numbers it: "Chapter I.", "Homily IX.",
# "Letter CCCLX.".
# Rule E (3.3's way): paragraphs a translator left in Greek, cut from the chapter, by
# (file, chapter div): the sha1 of each (`editorial.span_sha1`), never its text. Letter 125
# quotes the Creed of Nicaea, which NPNF2-08 prints in Greek with the editor's brackets
# marking the Constantinopolitan creed's wording; the letter's English stays.
NOT_ENGLISH = {("npnf208.xml", "ix.cxxvi"): frozenset({
    "ea0d9b08b078984a3e8f0dbecea96054280e7a02", "e40f497fe5532ff2912ab84a5903489ff1b484c6",
    "fa01c65840b37a60b4f216538a3382742ad5287b", "17b2e62402c4a612c300a7955db433d313d45a91",
    "fbaa9a65ac57db6ed2d4cf0bf0de1379b03bf538", "dff9be04901f0d288ba214de3e9316fa4dc8859e",
    "d0bebb268f8129d0195001f0966b1e21a4021cbf", "143dd979110a5557598a3cde26f6bb0823b886f5"}),
    # NPNF2-11: the opening of Conference II, Chapter XXIII, which Gibson leaves in Latin
    # ("It has been thought best to leave the first part of the following chapter
    # untranslated"); the chapter's English text after it stays.
    ("npnf211.xml", "iv.iv.iii.xxiii"): frozenset({"c46a1857b3c573ea9f302fe8e5038778a898d056"})}
# Jackson's comparisons with the English Bibles inside a quotation ("[A.V., of]", "[lxx.,
# known]"): the editor's, as `editorial.EDITOR_BRACKET`'s are. Supplied words ("[the
# Spirit]") and the passages Newman's version marks in brackets (Letters 2, 71, 203, 204)
# are the translation's and stay.
# Volumes whose every bracket is the editor's: Sellar's Bede, whose notes ("[Editor's note:
# …]"), dates ("[601 A.D.]"), cross-references ("[I, 23.]") and glosses ("[Constantine the
# Great]") are set in the text in brackets (rule G).
_ALL_BRACKETS_EDITORIAL = frozenset({"bede-history.xml"})
# An editor's note the transcription opens with "[" and never closes, by the words it ends
# on: Sellar's note on Armorica runs into Bede's sentence in CCEL's copy, which reads "They
# possessed" where Sellar prints "from Armorica, possessed themselves".
# Volumes whose editor also sets notes in parentheses: Sellar's "(Note: St. Martin was
# regarded…)", nested parentheses and all, and his "(see III,3)" and "(ie Paul)" in the list
# of Bede's works (V 24); rule G.
_NOTE_PARENS_FILES = frozenset({"bede-history.xml"})
_NOTE_PAREN_OPEN = re.compile(r" ?\((?=Note:|see [IVX]|ie )")


def _cut_note_parens(text: str) -> tuple[str, list[str]]:
    """`text` without the editor's notes in parentheses (`_NOTE_PARENS_FILES`), each cut to
    its balancing ")" with the space before it, and the spans cut."""
    spans: list[str] = []
    while (m := _NOTE_PAREN_OPEN.search(text)):
        depth, end = 0, None
        for k in range(m.end() - 1, len(text)):
            depth += (text[k] == "(") - (text[k] == ")")
            if depth == 0:
                end = k + 1
                break
        if end is None:
            raise ValueError(f"unclosed editor's note: {text[m.start():m.start() + 60]!r}")
        spans.append(text[m.start():end].strip())
        text = text[:m.start()] + text[end:]
    return text, spans


_UNCLOSED_BRACKETS = {("bede-history.xml", "v.i.i-p2"): "in possession in Britain before them. They",
                      # His cross-reference "[V, 23.]", its close read as "1".
                      ("bede-history.xml", "v.v.xxiii-p51"): "[V, 23.1"}
_NPNF_EDITOR_BRACKET = re.compile(r"\bA\.\s?V\.|\blxx\b", re.IGNORECASE)
# The editors' notes in brackets inside a paragraph: Barmby's pointers to the Pastoral Rule
# ("[See Reg. Past., Pt. II. ch. 6…]") and his notes on the manuscripts ("[N.B. This date is
# absent…]", "[al., … So Bede.]"), and Feltoe's to the editors' chapters ("[as we said
# above, chap. viii.]"). Their glosses ("[i.e. monks of St. Theodore]") and supplied words
# stay, as Jackson's do.
# An editor's bracketed pointer whose Scripture reference stays, by (file, paragraph id):
# (the span as printed, what stays), replaced before the shared bracket rule
# (`editorial.EDITOR_BRACKET`) would cut it whole.
_NPNF_KEPT_REFERENCES = {
    # NPNF1-01, Letter XCII: the reading Augustine's argument rests on ("if He were
    # inaccessible… it would not be said"), which the shared rule would cut for its
    # "translated by"; it stays, in parentheses.
    ("npnf101.xml", "vii.1.XCII-p10"): (
        ("[translated by Aug., \u201cDraw near unto Him, and be enlightened\u201d]",
         "(translated by Aug., \u201cDraw near unto Him, and be enlightened\u201d)"),),
    # Letter LXXXVIII: the translator's gloss on the date of Anulinus's report, which the
    # shared rule would cut for its "a.d."; it stays, in parentheses.
    ("npnf101.xml", "vii.1.LXXXVIII-p14"): (("[i.e. April 15, a.d. 313]",
                                             "(i.e. April 15, a.d. 313)"),),
    ("npnf113.xml", "iv.iii.vi-p14"): (("[comp. Philip. iv. 5.]", "(Philip. iv. 5.)"),),
    # The Septuagint's numbering beside four psalms Chrysostom quotes in its wording
    # (NPNF1-14, Hebrews XXI), bracketed by the editor; the brackets go.
    ("npnf114.xml", "v.xxv-p46"): (("[LXX. lxxxix. 10]", "LXX. lxxxix. 10"),
                                   ("[LXX. xlviii. 8]", "LXX. xlviii. 8"),
                                   ("[LXX. 6]", "LXX. 6"),
                                   ("[LXX. Ps. xciv.]", "LXX. Ps. xciv.")),
}
# Brackets the NPNF rule would cut that stay, by (file, paragraph id): in NPNF1-01, the
# Septuagint's "holiness", which Augustine expounds, and a supplied referent ("they [the
# LXX.]").
_NPNF_KEPT_BRACKETS = {
    ("npnf101.xml", "vii.1.LV-p155"): ("[holiness, LXX.]",),
    ("npnf101.xml", "vii.1.XXVIII-p8"): ("[the LXX.]",)}
_NPNF_NOTE_BRACKET = re.compile(r"^\[(?:See |N\.B\.|A long passage|al\.,|as we said above"
                                r"|Other signatures\]|Also\]$"
                                # NPNF2-05's editor in Gregory's Letter XIII (Pasquali 18).
                                r"|What follows is unintelligible"
                                # NPNF2-09: Hilary's Latin word beside the rendering.
                                r"|substantia\b"
                                # NPNF2-06: Fremantle's references to Migne's numbering.
                                r"|In Migne, \d+\.\])")
# The same comparison printed in parentheses, by (file, paragraph id): the span as printed.
_NPNF_EDITOR_SPANS = {
    # NPNF1-06: the translator's source line under a verse Augustine quotes in the Harmony
    # of the Gospels I ("—Virgil's Aeneid, viii. 320–324, Conington's trans."), each its own
    # paragraph; the Sermons give the same as notes.
    **{("npnf106.xml", pid): (line,) for pid, line in (
        ("vi.iv.xxiii-p4", "\u2014Virgil\u2019s Eclogues, iii. v. 60;"),
        ("vi.iv.xxiii-p10", "\u2014Virgil\u2019s Georgics, ii. 325."),
        ("vi.iv.xxiii-p22", "\u2014Eclogue, ix. ver. 47."),
        ("vi.iv.xxiii-p38", "\u2014Virgil\u2019s \u00c6neid, viii. 320\u2013324, Conington\u2019s trans."),
        ("vi.iv.xxx-p8", "\u2014Lucan, Book ii. towards the end."))},
    ("npnf208.xml", "vii.vi-p56"): (" (A.V., “of” instead of “through a woman”)",),
    # The translator's source line under Gregory's quotation of Homer (Letter V).
    ("npnf207.xml", "iv.iii.iv-p6"): ("—Od. viii. 492.",),
    # Barmby's reading from Bede, in Augustine's tenth question (Register XI, 64).
    ("npnf213.xml", "ii.vii.xxx-p54"): (" (ministerium: in Bede, mysterium)",),
    # NPNF1-11, Acts Homily XLIX: the Authorized Version's rendering after a reference
    # whose parenthesis the transcription closes too early.
    ("npnf111.xml", "vi.xlix-p17"): (" “A man and a wife that agree together.” E.V.)",),
    # NPNF1-01: a Benedictine chapter number printed inside Augustine's sentence (Letter
    # CXXX), and the English Version's rendering beside two verses he quotes.
    ("npnf101.xml", "vii.1.CXXX-p55"): ("Chap. VII.—",),
    ("npnf101.xml", "vii.1.CXXX-p51"): (" [contentment in English version]",),
    ("npnf101.xml", "vii.1.XCIII-p37"): (" [cut off, E.V.]",),
    # The editor's labels on a letter's closing lines ("(In another hand.)", "(As a
    # postscript.)"); the lines stay.
    ("npnf101.xml", "vii.1.XCV-p35"): (" (This sentence is added by another hand.)",),
    ("npnf101.xml", "vii.1.CXXXI-p10"): ("(In another hand.) ",),
    ("npnf101.xml", "vii.1.CXLVI-p5"): ("(In another hand) ",),
    ("npnf101.xml", "vii.1.CLXXII-p9"): ("(As a postscript.) ",),
    ("npnf101.xml", "vii.1.CCI-p6"): ("(In another hand.) ",),
    # The bracket the editor's line over the fragment annexed to Letter CCL opens.
    ("npnf101.xml", "vii.1.CCL-p14"): ("]",)}
_NPNF_NUMBER = re.compile(r"^(Chapter|Homily|Letter) ([IVXLC]+)\.$")
_CANONICA = re.compile(r"^\(?Canonica \w+\.?\)?$")
# NPNF2-07: Cyril's number lines ("Lecture IV.", "FIRST CATECHETICAL LECTURE"), Gregory's
# ("Oration II."), and a letter's "Ep. CCII." wherever its head line prints it.
_LECTURE_NUMBER = re.compile(r"^(?:Lecture ([IVXLC]+)\.|(FIRST) CATECHETICAL LECTURE)$")
_ORATION_NUMBER = re.compile(r"^Oration ([IVXLC]+)\.$")
_EP = re.compile(r"\bEp\. ([CLXVI]+)\b")
# A paragraph that numbers itself: Gregory's sections ("I.") and Cyril's ("1.").
_NUMBERED = re.compile(r"^(?:\d+|[IVXLC]+)\.\s")
# Oration XXXI prints no number line over its title.
_ORATION_FIX = {("npnf207.xml", "iii.xvii"): "XXXI"}
# The classes NPNF2-07 prints Cyril's Scripture reading in, under each lecture's title.
_READING_CLASSES = frozenset({"c41", "c42", "c43", "c44"})
# Cyril's own headings inside a lecture ("I. Of God." in Lecture IV), level 2.
_LECTURE_HEADING_CLASS = "c40"
# Letters whose "Ep. N." line prints the wrong number: the letter to Gregory of Nyssa on
# his teaching rhetoric is Gregory's Letter XI, though NPNF2-07 prints "Ep. I." over it
# (a second "Letter I", beside the first letter to Basil).
_LETTER_FIX = {("npnf207.xml", "iv.iv.ii.i"): "XI"}
# Gregory's letters without an address line: the division they stand in names it.
_LETTER_ADDRESS = {("npnf207.xml", "iv.iii"): "To Basil"}
# A chapter whose end is the editor's, from this paragraph on: Gifford's appendix to
# Lecture IX, variant readings from a homily printed under Basil's name, and Parker's
# matter in Dionysius.
_NPNF_TAILS = {("npnf207.xml", "ii.xiii"): "ii.xiii-p86",
               # Parker's close to the Ecclesiastical Hierarchy, signed and dated, and his
               # life of Titus after Letter VIII (its caption is cut as a head line).
               ("dionysius-works.xml", "iii.iii.vii"): "iii.iii.vii-p36",
               ("dionysius-works.xml", "i.iv.viii"): "i.iv.viii-p19",
               # The edition's "Thanks be to God." after Hebrews XXXIV's "Amen." (NPNF1-14).
               ("npnf114.xml", "v.xxxviii"): "v.xxxviii-p76",
               # The Continuation of Bede after the History's closing prayer, with the
               # editor's note over it: annals by a later hand.
               ("bede-history.xml", "v.v.xxiii"): "v.v.xxiii-p88",
               # Robinson's "Additional Note" after the Demonstration's last section, on
               # the Patrologia Orientalis edition of 1919, and his note on p. 78 (rule G).
               ("irenaeus-demonstr.xml", "iv"): "iv-p106"}

# ------------------------------------------------------------------ 1.8c: names

# Authors where the ANF div1 title is a container's name, by (file, div1 id). A callable
# takes the work div. The registry keeps every document ID through the relabel.
_AUTHOR_FIX = {
    ("third-century.xml", "iii"): "Tertullian",                # "Tertullian: Part Fourth."
    ("third-century-2.xml", "vii"): "Anonymous",               # "Appendix." (3.2 labels it)
    ("third-century-3.xml", "iv"): "Dionysius of Alexandria",  # "Dionysius."
    ("third-century-3.xml", "vi"): lambda work: _work_title(work),  # "Anatolius and Minor Writers."
    ("second-century.xml", "ii"): "Hermas",                    # "THE PASTOR OF HERMAS"
}
# Titles by (file, work div id).
_TITLE_FIX = {
    ("second-century.xml", "ii.ii"): "The Shepherd: Visions",
    ("second-century.xml", "ii.iii"): "The Shepherd: Commandments",
    ("second-century.xml", "ii.iv"): "The Shepherd: Similitudes",
    ("third-century-3.xml", "ix.iv"): "The Canonical Epistle",
}
_SPELLING = {"Pierus of Alexandria": "Pierius of Alexandria"}

# ------------------------------------------------------------------ 1.8c: greetings

# A work div whose own paragraphs, above its first chapter, are not an opening to emit:
# the text of Lactantius's fragments waits for 5.6a with the other whole works (1.8e,
# Decision log "Whole Fathers works").
_ROOT_TEXT_LATER = frozenset({("third-fourth-century.xml", "iii.vi")})
# "Ignatius, who is also called Theophorus, to the Church which is at Ephesus";
# "Polycarp, and the presbyters with him, to the Church"; "to her who has obtained mercy".
_SALUTATION = re.compile(r"^[A-Z][^.;:]*?,? to (?:the |her |him |[A-Z])")

# ------------------------------------------------------------------ 1.8c: Ignatius

# The seven genuine letters print the shorter recension and the longer side by side: in
# each unit (the greeting and each chapter) the first paragraph is the shorter, the second
# the longer. Only the shorter is emitted; the longer is removed under rule B (D11).
_RECENSIONS = frozenset(("apostolic fathers.xml", f"v.{n}")
                        for n in ("ii", "iii", "iv", "v", "vi", "vii", "viii"))
_RECENSION_SUFFIX = ": Shorter and Longer Versions"
# Units printing one paragraph, by the ANF01 print page: Ephesians prints chapter XX
# twice (the shorter in the left column, p. 58, the longer in the right), and CCEL kept
# only the left column of Romans X (p. 78), which ends "(that is, on the twenty-third day
# of August). … Amen."
_RECENSION_OVERRIDE = {"v.ii.xx": "short", "v.ii.xxi": "long", "v.v.x": "short"}

# ------------------------------------------------------------------ 1.8c: Peter

# Peter of Alexandria's canons, each followed by Balsamon's and Zonaras's commentary.
_COMMENTARY = frozenset({("third-century-3.xml", "ix.iv")})
_COMMENTATORS = ("Balsamon", "Zonaras")
# The editor's heading over the canons, at the top of Canon I.
_CANONS_HEADING = "The Canons of the Blessed Peter"

# ------------------------------------------------------------------ 1.8c: whole works

# Works whose text sits directly in the work div, with no chapter divs: their paragraphs
# are cut at the headings into chapters. 1.8e decides which others join (Carter: none
# before Phase 4).
_WHOLE_WORK_DIVS = frozenset({("third-fourth-century.xml", "v.ii")})
_HEADINGS = frozenset(f"h{n}" for n in range(1, 7))

# ------------------------------------------------------------------ 1.8c: works (D6)

# Container documents, by (file, work div id): the div level that is each work.
_CONTAINERS = {
    ("third-century-3.xml", "iii.iii"): 3,      # Gregory, "Acknowledged Writings"
    ("third-century-3.xml", "iii.iv"): 3,       # Gregory, "Dubious or Spurious Writings"
    ("third-century-2.xml", "iii.iv"): 4,       # Hippolytus, under Part I and Part II
    ("third-century-2.xml", "iii.v"): 3,        # Appendix to the Works of Hippolytus
    ("third-century-2.xml", "iv.iv"): 3,        # Cyprian's Epistles: each letter
    ("third-century-2.xml", "iv.v"): 3,         # The Treatises of Cyprian
    ("third-century-2.xml", "iv.vii"): 3,       # Treatises Attributed to Cyprian
    ("third-fourth-century.xml", "iii.vi"): 3,  # Fragments of Lactantius
}
# Cyprian's Epistles: the letters written by others (C-02), by div id, as (sender,
# recipient), from each letter's title line and greeting. Epistle XXX, Novatian's for
# the Roman clergy, is credited to no one here: 3.1 removes it under rule A.
_LETTER_SENDERS = {
    "iv.iv.ii": ("The Roman clergy", "the clergy of Carthage"),
    "iv.iv.xvi": ("The confessors", "Cyprian"),
    "iv.iv.xviii": ("Caldonius", "Cyprian"),
    "iv.iv.xx": ("Celerinus", "Lucian"),
    "iv.iv.xxi": ("Lucian", "Celerinus"),
    "iv.iv.xxv": ("Moyses, Maximus, Nicostratus and the other confessors", "Cyprian"),
    "iv.iv.xxix": ("The presbyters and deacons at Rome", "Cyprian"),
    "iv.iv.xxxviii": ("Caldonius, Herculanus and others", "Cyprian"),
    "iv.iv.xlv": ("Pope Cornelius", "Cyprian"),
    "iv.iv.xlvii": ("Pope Cornelius", "Cyprian"),
    "iv.iv.xlix": ("Maximus, Urbanus, Sidonius and Macharius", "Cyprian"),
    "iv.iv.lxxiv": ("Firmilian of Caesarea", "Cyprian"),
    "iv.iv.lxxvii": ("Nemesianus, Dativus, Felix and Victor", "Cyprian"),
    "iv.iv.lxxviii": ("Lucius and the brethren with him", "Cyprian"),
    "iv.iv.lxxix": ("Felix, Jader, Polianus and the martyrs at the mines", "Cyprian"),
}
# Epistle XXX: written by Novatian for the Roman clergy, credited to no one (above).
_UNCREDITED_LETTERS = frozenset({"iv.iv.xxx"})
# A work inside a document that is otherwise one work (C-15), by (file, document div):
# {work div: (title, label prefix, chapter label)}. The div is the work's own chapter, or
# holds its chapters. A chapter label of None keeps the chapter's own. 3.2 adds the
# Apostolic Canons, the canons at the end of Constitutions Book VIII (D10), and the
# Muratorian Fragment, printed as section III of Caius's fragments.
_EMBEDDED_WORKS = {
    ("third-fourth-century.xml", "iii.ii"): {
        "iii.ii.viii": ("Epitome of the Divine Institutes", "Epitome", None)},
    ("third-fourth-century.xml", "ix.ix"): {
        "ix.ix.vi": ("The Apostolic Canons", None, "Canons")},
    ("third-century-2.xml", "v.iii"): {
        "v.iii.iii": ("The Muratorian Fragment", None, None)},
}
# Works inside a container that share a title with another there, by work div id:
# Hippolytus's second set of Psalms fragments (from de Magistris) prints "On the Psalms."
# as the first does.
_WORK_TITLE_FIX = {"iii.iv.i.xiv": "On the Psalms: Further Fragments"}
# Book divs whose title omits the word "Book" (On the Apparel of Women prints "II").
_BOOK_FIX = {("third-century.xml", "iii.iii.ii"): "Book II"}


def _strip_doctype(xml: str) -> str:
    return re.sub(r"<!DOCTYPE[^>]*(?:>|\[.*?\]>)", "", xml, flags=re.DOTALL)


def _read_root(path: str):
    with open(path, encoding="utf-8", errors="replace") as f:
        return ET.fromstring(_strip_doctype(f.read()))


def _source_key(filename, work=None) -> str:
    return f"church-fathers/{filename}" + (f"#{work.get('id')}" if work is not None else "")


# Volumes whose notes print Scripture in their own forms, by (file, work div prefix): the
# edition `scripture_notes.scripture_reference` reads them as.
# NPNF2-09's notes (Hilary's and John of Damascus's: "Isai. liii. 8.", "Hebr. i. 3.", "St.
# Matt.", "Ib.") read in Gwynn's forms, which name the same books, and NPNF2-05's (Gregory
# of Nyssa's: "S. John", "Cf. S. Matt.", "Philip.") in Fremantle's (Carter, 7 Dec 2026).
# NPNF2-11's notes ("S. Matt. v. 8.", "Ib.") print Scripture as NPNF2-06's do, and a
# psalm with both its numbers ("Ps. cxviii. (cxix.) 83").
_REFERENCE_FORMS = {("npnf213.xml", "iii."): "gwynn", ("npnf206.xml", ""): "fremantle",
                    ("npnf209.xml", ""): "gwynn", ("npnf205.xml", ""): "fremantle",
                    ("npnf211.xml", ""): "gibson"}


_IBID = re.compile(r"^\s*ib(?:id)?\b", re.IGNORECASE)
_PASSAGE = re.compile(r"^(?P<book>.+?)\s(?P<chapter>\d+)\.(?P<verses>\d.*)$")


def resolve_ibid(filename, root) -> None:
    """In the works whose notes are read in an edition's forms (`_REFERENCE_FORMS`), a
    Scripture reference printed "Ib." or "Ibid." is written out from its tag's passage
    ("Ib. ii. 38" tagged Dan. 2.38 reads "Dan. ii. 38"), so the footnote names its book."""
    prefixes = [prefix for name, prefix in _REFERENCE_FORMS if name == filename]
    if not prefixes:
        return
    for note in root.iter("note"):
        if not any((note.get("id") or "").startswith(p) for p in prefixes):
            continue
        for ref in note.iter("scripRef"):
            m = _PASSAGE.match(ref.get("passage") or "")
            if m is None or not _IBID.match("".join(ref.itertext())):
                continue
            for child in list(ref):
                ref.remove(child)
            ref.text = (f"{m.group('book')} {_roman_lower(int(m.group('chapter')))}. "
                        f"{m.group('verses')}")


def reference_forms(filename: str, div: str | None) -> str | bool:
    """The edition whose Scripture forms a work's notes are read in, or False."""
    return next((f for (name, prefix), f in _REFERENCE_FORMS.items()
                 if name == filename and (div or "").startswith(prefix)), False)


def _make_doc(filename, author, title, chapters, work=None, editor=None, works=None):
    """`work` is the div holding the work when the file holds several."""
    forms = reference_forms(filename, work.get("id") if work is not None else "")
    return make_doc(collection="church-fathers", filename=filename, author=author,
                    title=title, chapters=chapters, source_key=_source_key(filename, work),
                    editor=editor, works=works, vulgate_references=forms)


def _work_title(div) -> str:
    title = fold_ligatures(smart_title_case((div.get("title") or "").strip()).rstrip(" ."))
    return _SPELLING.get(title, title)


# ------------------------------------------------------------------ paragraph selection

def recension_blocks(unit) -> tuple[list, list]:
    """A recension unit's (shorter, longer) paragraphs."""
    blocks = [b for b in direct_blocks(unit) if _block_text(b)]
    which = _RECENSION_OVERRIDE.get(unit.get("id"))
    if which == "short":
        return blocks, []
    if which == "long":
        return [], blocks
    if len(blocks) != 2:
        raise ValueError(f"recension unit {unit.get('id')} has {len(blocks)} paragraphs")
    return blocks[:1], blocks[1:]


def _commentator(block) -> bool:
    lead = next(iter(block), None)
    return (lead is not None and lead.tag == "span" and lead.get("class") == "sc"
            and (lead.text or "").strip() in _COMMENTATORS)


def commentary_blocks(canon) -> tuple[list, list]:
    """A canon's (Peter's, the commentators') paragraphs: the commentary starts at the
    first paragraph led by "Balsamon" or "Zonaras" in small capitals. The editor's
    heading over the canons, at the top of the first, is Peter's neither (rule G)."""
    blocks = direct_blocks(canon)
    at = next((k for k, b in enumerate(blocks) if _commentator(b)), len(blocks))
    own = [b for b in blocks[:at] if not _block_text(b).startswith(_CANONS_HEADING)]
    return own, blocks[at:]


def canons_heading(canon) -> list:
    return [b for b in direct_blocks(canon) if _block_text(b).startswith(_CANONS_HEADING)]


class _FathersEditor(Editor):
    """Rule G (1.8a), and, in the works that need it, only the paragraphs that are the
    work's own text (1.8c): the shorter Ignatian recension, Peter's canons without their
    commentators."""

    def __init__(self, source_file, source_key, parent_map, keep=None):
        super().__init__(source_file, source_key, parent_map)
        self.keep = keep

    def chapter(self, elem, label):
        edit = super().chapter(elem, label)
        if self.keep is None:
            return edit
        kept = {id(b) for b in self.keep(elem)}
        inner = edit.edit

        def own_only(block, marked, notes):
            if id(block) not in kept:
                return "", []
            return inner(block, marked, notes)

        edit.edit = own_only
        return edit


# ------------------------------------------------------------------ chapters

def _opening(filename, work):
    """The work div's own paragraphs above its first chapter, as an opening unit: a
    letter's greeting ("Salutation") or an address ("Opening"). None when the div holds
    none or only title lines. The caller asks only for a work with chapters: a work whose
    text is all in its own div is a whole work (1.8e)."""
    if (filename, work.get("id")) in _ROOT_TEXT_LATER:
        return None
    blocks = direct_blocks(work)
    if not blocks:
        return None
    if (filename, work.get("id")) in _RECENSIONS:
        blocks = recension_blocks(work)[0]
    text = strip_editorial_lines([t for b in blocks if (t := _block_text(b))],
                                 titles=(work.get("title") or "",))
    if not text:
        return None
    kind = "salutation" if _SALUTATION.match(text[0][:200]) else "opening"
    return (None, work, ChapterPlan(label=kind.title(), anchor=f"{work.get('id')}/{kind}",
                                    any_length=True))


def _heading_label(text: str) -> str:
    """"i. the exordium" -> "I. The Exordium"; "iv" -> "IV"."""
    m = re.match(r"^([ivxlc]+)\b\.?\s*(.*)$", text, re.IGNORECASE)
    if not m:
        return smart_title_case(text.upper())
    rest = smart_title_case(m.group(2).upper()) if m.group(2) else ""
    return f"{m.group(1).upper()}. {rest}" if rest else m.group(1).upper()


def _sections(work, parent_map) -> list:
    """A whole work's direct paragraphs cut at its headings, each run under a heading as
    a chapter div `<work id>/<numeral or slug>` titled by the heading."""
    from identity import slugify

    out = []
    current = None
    for child in work:
        if not isinstance(child.tag, str):
            continue
        if child.tag in _HEADINGS:
            text = " ".join(_strip_tags(tostring(child, encoding="unicode")).split())
            text = text.rstrip(".").strip()
            m = re.match(r"^([ivxlc]+)\b", text, re.IGNORECASE)
            name = m.group(1).lower() if m else slugify(text)[:40]
            current = Element("div3", {"id": f"{work.get('id')}/{name}", "title": text})
            parent_map[current] = work
            out.append(current)
        elif child.tag in ("p", "verse") and current is not None:
            current.append(child)
    return out


def _work_of(elem, root, level: int, parent_map):
    """The div at `level` under `root` that holds `elem` (itself included), or None."""
    cur = elem
    while cur is not None and cur is not root:
        if cur.tag == f"div{level}":
            return cur
        cur = parent_map.get(cur)
    return None


def _container_work(div, ordinal: int) -> Work:
    key = div.get("id")
    sender = _LETTER_SENDERS.get(key)
    if sender:
        return Work(work_key=key, ordinal=ordinal, title=f"{sender[0]}, to {sender[1]}",
                    author=sender[0])
    if key.startswith("iv.iv.") and div.get("shorttitle"):      # one of Cyprian's letters
        return Work(work_key=key, ordinal=ordinal, title=smart_title_case(div.get("shorttitle")),
                    author=None if key in _UNCREDITED_LETTERS else "Cyprian")
    return Work(work_key=key, ordinal=ordinal,
                title=_WORK_TITLE_FIX.get(key) or _work_title(div))


def _anf_chapters(filename, work, parent_map, editor):
    """(chapters with their plans, works) for one ANF work div."""
    key = (filename, work.get("id"))
    if key in _WHOLE_WORK_DIVS:
        # Its child divs are the editor's (Asterius's Elucidation): skipped, and so
        # recorded for the removal registry (1.8a). Any other would be text lost.
        for div in work:
            if isinstance(div.tag, str) and div.tag.startswith("div") and not editor.skip(div):
                raise ValueError(f"{filename}#{div.get('id')}: a whole work's child div "
                                 "that is not an editor's")
        sections = [s for s in _sections(work, parent_map) if not editor.skip(s)]
        return [(None, s, ChapterPlan(label=_heading_label(s.get("title"))))
                for s in sections], []
    chapters = []
    works: dict[str, Work] = {}
    level = _CONTAINERS.get(key)
    embedded = _EMBEDDED_WORKS.get(key, {})
    for book, elem in iter_chapters(work, parent_map, editor.skip):
        parent = parent_map.get(elem)
        book = book or (_BOOK_FIX.get((filename, parent.get("id"))) if parent is not None
                        else None)
        plan = ChapterPlan()
        if key in _RECENSIONS:
            plan = ChapterPlan(anchor=f"{elem.get('id')}/short")
        elif level:
            w = _work_of(elem, work, level, parent_map)
            if w is not None:
                if w.get("id") not in works:
                    works[w.get("id")] = _container_work(w, len(works) + 1)
                # The label names the work, unless the chapter's own label already does.
                prefix = works[w.get("id")].title
                if _chapter_label(elem).casefold() == prefix.casefold():
                    prefix = None
                plan = ChapterPlan(work_key=w.get("id"), work_label=prefix)
        else:
            div = elem.get("id", "")
            holder = next((k for k in embedded if div == k or div.startswith(k + ".")),
                          None)
            if holder:
                title, prefix, own = embedded[holder]
                if holder not in works:
                    works[holder] = Work(work_key=holder, ordinal=len(works) + 1,
                                         title=title)
                label = own or re.sub(r"^(?:The )?Preface$", "Preface",
                                      re.sub(r"^Chap\. ", "Chapter ", _chapter_label(elem)))
                plan = ChapterPlan(label=label, work_key=holder, work_label=prefix,
                                   cites=title)
        chapters.append((book, elem, plan))
    opening = _opening(filename, work) if chapters else None
    if opening:
        chapters.insert(0, opening)
    return chapters, list(works.values())


def _keeper(key):
    if key in _RECENSIONS:
        return lambda unit: recension_blocks(unit)[0]
    if key in _COMMENTARY:
        return lambda canon: commentary_blocks(canon)[0]
    return None


def _anf_document(filename, father, work, parent_map, d1):
    """One ANF work's document, or None when it is an editor's or holds no text."""
    key = (filename, work.get("id"))
    if key in _REPLACED_WORKS:
        return None                      # built from the volume that replaces it
    editor = _FathersEditor(filename, _source_key(filename, work), parent_map,
                            keep=_keeper(key))
    if editor.skip(work):
        return None
    fix = _AUTHOR_FIX.get((filename, d1.get("id")))
    author = fix(work) if callable(fix) else fix or father
    title = _TITLE_FIX.get(key) or _work_title(work) or father
    if key in _RECENSIONS:
        title = title.removesuffix(_RECENSION_SUFFIX)
    chapters, works = _anf_chapters(filename, work, parent_map, editor)
    return _make_doc(filename, author, title, chapters, work=work, editor=editor,
                     works=works)


def _replacing_document(filename, work, author, title, parent_map):
    """A `REPLACING_WORKS` work's document, read as an ANF work; refused unless it builds
    exactly the chapters `_REPLACING_CHAPTERS` names."""
    key = (filename, work.get("id"))
    editor = _FathersEditor(filename, _source_key(filename, work), parent_map,
                            keep=_keeper(key))
    chapters, works = _anf_chapters(filename, work, parent_map, editor)
    d = _make_doc(filename, author, title, chapters, work=work, editor=editor, works=works)
    expected = [f"{key[1]}.{_roman_lower(n)}" for n in range(1, _REPLACING_CHAPTERS[key] + 1)]
    built = list(dict.fromkeys(p.chapter_key for p in d.passages)) if d else []
    if built != expected:
        raise ValueError(f"{filename}#{key[1]}: builds {len(built)} chapters, not "
                         f"{expected[0]} to {expected[-1]}")
    return d


def _roman_lower(n: int) -> str:
    out = ""
    for value, numeral in ((100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"),
                           (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + numeral, n - value
    return out


# ------------------------------------------------------------------ On the Incarnation (1.8d)

class _SectionEditor(Editor):
    """Rule G for a work printed in numbered sections, each opening with the translator's
    analytical heading: "§1. Introductory.—The subject of this treatise…" in Robertson's On
    the Incarnation, his summary, not the author's (R6). The heading paragraph goes as a
    `section-summary`, recorded for the removal registry. A section that prints none (§5)
    loses only its "§5." number, a heading the label repeats."""

    def chapter(self, elem, label):
        return self._sectioned(super().chapter(elem, label), elem, label)

    def _sectioned(self, edit, elem, label):
        """`edit` with the section's heading or number taken out; its `again()` (the
        audit's fresh edit, `tests/test_editorial.py`) takes out the same."""
        plain = edit.again
        edit.again = lambda: self._sectioned(plain(), elem, label)
        n = int(label.removeprefix("Section "))
        lead = next(b for b in direct_blocks(elem)
                    if _block_text(b) and id(b) not in edit.dropped)
        text = _block_text(lead)
        m = _SECTION_NUMBER.match(text)
        if m is None or int(m.group(1)) != n:
            raise ValueError(f"{elem.get('id')}: does not open with §{n}")
        locator = edit.locators[id(lead)]
        if _norm(text[m.end():]) == _norm(elem.get("title") or ""):
            edit.dropped[id(lead)] = "section-summary"
            edit.removed.append(Removed(locator, "section-summary", text))
            return edit
        inner, cut = edit.edit, []

        def without_number(block, marked, notes):
            marked, notes = inner(block, marked, notes)
            if block is lead:
                number = _SECTION_NUMBER.match(marked)
                if not cut:
                    cut.append(number.group(0))
                    edit.removed.append(Removed(locator, "heading", number.group(0).strip()))
                marked = marked[number.end():]
            return marked, notes

        edit.edit = without_number
        return edit


def _section_chapters(work) -> list:
    """The work's sections, labelled "Section 1" to "Section N" in order."""
    sections = [d for d in work if isinstance(d.tag, str) and d.tag.startswith("div")]
    if any(direct_blocks(work)) or any(not direct_blocks(d) for d in sections):
        raise ValueError(f"{work.get('id')}: text outside its sections")
    return [(None, d, ChapterPlan(label=f"Section {k}")) for k, d in enumerate(sections, 1)]


def is_volume_work(document: Document) -> bool:
    """Whether a document is one `VOLUME_WORKS` builds (1.8d's On the Incarnation) or a
    `REPLACING_WORKS` text (ANF IX's 1 Clement), not one of the NPNF additions beside it in
    the same volume."""
    file, _, div = document.metadata["source_key"].split("/", 1)[1].partition("#")
    return div in VOLUME_WORKS.get(file, {}) or (file, div) in REPLACING_WORKS or any(
        old == (file, div) for old, _, _ in REPLACING_WORKS.values())


def _volume_documents(filename, root, parent_map) -> list[Document]:
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    docs = []
    for work_id, author in VOLUME_WORKS[filename].items():
        work = divs[work_id]
        editor = _SectionEditor(filename, _source_key(filename, work), parent_map)
        d = _make_doc(filename, author, _work_title(work), _section_chapters(work),
                      work=work, editor=editor)
        if d:
            docs.append(d)
    return docs


# ------------------------------------------------------------------ 5.6a: NPNF additions

class _NpnfEditor(Editor):
    """Rule G for a work an NPNF volume adds (5.6a): the work's `skip` divs, and in each
    chapter the editors' head lines over the text (`_npnf_head`: "Chapter I.", "Homily
    I.", "Letter VIII." and the title under it), which the chapter label carries instead
    (Decision log "Editors' chapter titles in passage text"). They count as heading lines,
    a letter's title line too, since its label names it."""

    def __init__(self, source_file, source_key, parent_map, skip, style="basil"):
        super().__init__(source_file, source_key, parent_map)
        self.skips = skip
        self.style = style
        # Augustine's own words the editors quote in a div `skip` takes out (1.8b's rule,
        # `ingest.editorial_keep`), by the quotation's chapter anchor.
        self.quotes = {}

    def skip(self, elem) -> bool:
        if elem.get("id") in self.skips:
            _record(self.source_key, elem.get("id"), (elem.get("title") or "").strip())
            return True
        return super().skip(elem)

    def chapter(self, elem, label):
        quote = self.quotes.get(elem.get("id"))
        if quote is not None:
            return QuoteEdit(quote)
        return self._headed(super().chapter(elem, label), elem)

    def _headed(self, edit, elem):
        """`edit` with the chapter's head lines dropped as heading lines; its `again()`
        (the audit's fresh edit) drops the same."""
        plain = edit.again
        edit.again = lambda: self._headed(plain(), elem)
        head = (_HEADS[self.style](self.source_file, elem, self.parent_map)
                if elem.get("id") not in _PART_DIVS else _Head(None, "", []))
        for r in edit.removed:
            if r.kind == "letter-title":
                r.kind = "heading"
        for k, kind in edit.dropped.items():
            if kind == "letter-title":
                edit.dropped[k] = "heading"
        # A salutation the volume prints in its head style is the letter's own words,
        # though it reads as the letter's title: it stays (`_NPNF_CASED`).
        for b in direct_blocks(elem):
            if (self.source_file, b.get("id")) in _NPNF_CASED and id(b) in edit.dropped:
                del edit.dropped[id(b)]
                edit.removed = [r for r in edit.removed
                                if r.block != edit.locators[id(b)]]
        cut = ([(b, "heading") for b in head.lines] + [(b, "editor-note") for b in head.notes]
               + [(b, "section-summary") for b in head.summaries] + head.cut)
        tail = _NPNF_TAILS.get((self.source_file, elem.get("id")))
        blocks = direct_blocks(elem)
        if tail is not None:
            at = [b.get("id") for b in blocks].index(tail)
            cut += [(b, "editor-note") for b in blocks[at:] if _block_text(b)]
        if self.style != "basil":
            # Rule lines between sections ("______"), the editor's typography.
            cut += [(b, "heading") for b in blocks if RULE_LINE.match(_block_text(b) or "x")]
        if self.style == "letters207":
            # A paragraph wholly in parentheses is the editor's in Gregory's letters, at
            # their end too ("(We insert here the three letters to Eusebius…)").
            cut += [(b, "editor-note") for b in blocks
                    if (t := _text(b)).startswith("(") and t.endswith(")")]
        for b, kind in cut:
            if id(b) not in edit.dropped:
                edit.dropped[id(b)] = kind
                edit.removed.append(Removed(edit.locators[id(b)], kind, _block_text(b)))
        greek = NOT_ENGLISH.get((self.source_file, elem.get("id")), frozenset())
        found = set()
        for b in direct_blocks(elem):
            key = span_sha1(_block_text(b))
            if key in greek:
                found.add(key)
                edit.dropped[id(b)] = "not-english"
                edit.removed.append(Removed(edit.locators[id(b)], "not-english",
                                            _block_text(b)))
        if found != greek:
            raise ValueError(f"{elem.get('id')}: rule-E paragraphs not found: "
                             f"{sorted(greek - found)}")
        inner, read = edit.edit, set()

        def without_comparisons(block, marked, notes):
            for printed, kept in _NPNF_KEPT_REFERENCES.get(
                    (self.source_file, block.get("id")), ()):
                if marked.count(printed) != 1:
                    raise ValueError(f"{block.get('id')}: {printed!r} is not printed once")
                marked = marked.replace(printed, kept)
                dropped = _words_of(printed)
                for w in _words_of(kept):
                    dropped.remove(w)
                if dropped and id(block) not in read:
                    edit.removed.append(Removed(edit.locators[id(block)], "bracket",
                                                " ".join(dropped)))
            marked, notes = inner(block, marked, notes)
            cased = _NPNF_CASED.get((self.source_file, block.get("id")))
            if cased is not None:
                if " ".join(marked.split()).lower() != cased.lower():
                    raise ValueError(f"{block.get('id')}: not {cased!r}: {marked!r}")
                marked = cased
            for span in _NPNF_EDITOR_SPANS.get((self.source_file, block.get("id")), ()):
                if marked.count(span) != 1:
                    raise ValueError(f"{block.get('id')}: {span!r} is not printed once")
                marked = marked.replace(span, "")
                if id(block) not in read:
                    edit.removed.append(Removed(edit.locators[id(block)], "bracket",
                                                span.strip()))
            spans = [(first, last, "rule-a-pagan") for first, last in
                     npnf206.PAGAN_CUTS.get(block.get("id"), ())] \
                if self.source_file == npnf206.FILE else []
            if self.source_file == npnf206.FILE and block.get("id") in npnf206.EDITOR_LEADS:
                spans.append((None, npnf206.EDITOR_LEADS[block.get("id")], "editor-note"))
            for first, last, kind in spans:
                # Theophrastus's and Seneca's words, quoted in Jerome's support (rule A,
                # Carter 5 Dec 2026), from their first words to their last (or the end);
                # or Fremantle's lead before an extract, up to its first words.
                if kind == "editor-note":
                    at, stop = 0, marked.index(last)
                else:
                    at = marked.index(first)
                    stop = marked.index(last, at) + len(last) if last else len(marked)
                gone = marked[at:stop]
                # The notes in the words cut go with them.
                before = marked[:at].count("\u2063")
                notes = notes[:before] + notes[before + gone.count("\u2063"):]
                if id(block) not in read:
                    edit.removed.append(Removed(edit.locators[id(block)], kind,
                                                " ".join(gone.replace("\u2063", "").split())))
                marked = (marked[:at].rstrip() + " " + marked[stop:].lstrip()).strip()
            marks = npnf204.MARKS.get(block.get("id")) if self.source_file == npnf204.FILE \
                else None
            if marks is not None:
                # Robertson's asterisks and list numbers among Letter XLVI's subscriptions.
                found = marks.findall(marked)
                marked = marks.sub("", marked)
                if found and id(block) not in read:
                    edit.removed.append(Removed(edit.locators[id(block)], "bracket",
                                                " ".join(f.strip() for f in found)))
            if self.source_file == npnf204.FILE and block.get("id") in npnf204.OPENINGS:
                # A Festal Letter known by its opening words: the head line before them goes
                # (with any note in it), the quoted words stay.
                at = marked.index("\u2018")
                head, marked = marked[:at], marked[at:]
                notes = notes[head.count("\u2063"):]
                if id(block) not in read:
                    edit.removed.append(Removed(edit.locators[id(block)], "heading",
                                                " ".join(head.replace("\u2063", "").split())))
            if self.source_file in _BRACKETED_SECTIONS:
                marked = _BRACKETED_SECTION.sub(r"\1.", marked)
            if self.source_file == "npnf105.xml":
                # The Benedictine chapter number printed where a chapter begins inside a
                # paragraph ("to be here implied. [XIV.] Now when he says"); the editors'.
                found = _NPNF105_INLINE_CHAPTER.findall(marked)
                marked = _NPNF105_INLINE_CHAPTER.sub("", marked)
                if found and id(block) not in read:
                    edit.removed.append(Removed(edit.locators[id(block)], "bracket",
                                                " ".join(f.strip() for f in found)))
            if self.style == "augustine-treatise":
                # The editors' chapter number printed before a chapter's first section
                # ("Chapter 2.—4. Petilianus said:"); the label carries it.
                m = _TREATISE_NUMBER_PREFIX.match(marked)
                if m:
                    marked = marked[m.end():]
                    if id(block) not in read:
                        edit.removed.append(Removed(edit.locators[id(block)], "heading",
                                                    m.group(0).strip()))
            if self.source_file in _ORDER_MARKED and (block.get("id") or "").startswith(
                    _ORDER_MARKED[self.source_file]):
                out, spans, cuts = _cut_order_marks(marked)
                if id(block) not in read:
                    edit.removed += [Removed(edit.locators[id(block)], "order-mark", t)
                                     for t in spans]
                if cuts:
                    marks = [k for k, c in enumerate(marked) if c == "\u2063"]
                    notes = [n for n, at in zip(notes, marks)
                             if not any(a <= at < b for a, b in cuts)]
                marked = out
            listed = _LISTED_NOTES.get((self.source_file, block.get("id")))
            if listed:
                out, spans, cuts = _cut_listed(marked, listed, _LISTED_USED,
                                               block.get("id"))
                if id(block) not in read:
                    edit.removed += [Removed(edit.locators[id(block)], "bracket", t)
                                     for t in spans]
                if cuts:
                    marks = [k for k, c in enumerate(marked) if c == "\u2063"]
                    notes = [n for n, at in zip(notes, marks)
                             if not any(a <= at < b for a, b in cuts)]
                marked = out
            # Note callers the transcription prints as plain figures (`PLAIN_CALLERS`).
            for printed, without in PLAIN_CALLERS.get((self.source_file, block.get("id")), ()):
                if self.source_file == "confessions.xml":
                    break        # the Confessions' own editor applies its callers
                if " ".join(marked.split()).count(printed) != 1:
                    raise ValueError(f"{block.get('id')}: {printed!r} is not printed once")
                marked = re.sub(r"\s+".join(map(re.escape, printed.split())) + (r"\s" if printed.endswith(" ") else ""),
                                without, marked, count=1)
                # Recorded once, though the block is read again (paragraph_segments).
                # The figure alone ("Utta,2" printed, "Utta," kept: "2").
                kept = os.path.commonprefix([printed.strip(), without.strip()])
                for g in [printed.strip()[len(kept):]] if printed.strip() != kept else []:
                    r = Removed(edit.locators[id(block)], "note-caller", g)
                    if r not in edit.removed:
                        edit.removed.append(r)
            if self.source_file in _NOTE_PARENS_FILES:
                marked, spans = _cut_note_parens(marked)
                if spans and id(block) not in read:
                    edit.removed += [Removed(edit.locators[id(block)], "bracket", t)
                                     for t in spans]
            if "[" not in marked:
                read.add(id(block))
                return marked, notes
            close = _UNCLOSED_BRACKETS.get((self.source_file, block.get("id")))
            if close:
                if marked.count(close) != 1:
                    raise ValueError(f"{block.get('id')}: {close!r} not once in the text")
                marked = marked.replace(close, close + "]")
            kept = _NPNF_KEPT_BRACKETS.get((self.source_file, block.get("id")), ())
            out, spans, cuts = _cut_brackets(
                marked, lambda span: " ".join(span.split()) not in kept and bool(
                    self.source_file in _ALL_BRACKETS_EDITORIAL
                    or _NPNF_EDITOR_BRACKET.search(span) or _NPNF_NOTE_BRACKET.match(span)))
            if id(block) not in read:           # paragraph_segments reads it again
                read.add(id(block))
                edit.removed += [Removed(edit.locators[id(block)], "bracket", t)
                                 for t in spans]
            if cuts:
                marks = [k for k, c in enumerate(marked) if c == "\u2063"]
                notes = [n for n, at in zip(notes, marks)
                         if not any(a <= at < b for a, b in cuts)]
            return out, notes

        edit.edit = without_comparisons
        return edit


# The classes of an NPNF volume's body paragraphs; a chapter's head is every paragraph
# from its number line to the first of them.
_NPNF_BODY_CLASSES = frozenset({"c20", "c21"})
# Chapter divs made by `_letter_part`, which print no head.
_PART_DIVS: set[str] = set()


@dataclass
class _Head:
    """What a chapter prints over its text, as one volume's head reader reads it."""
    number: str | None                  # the label's number: "Chapter V", "Letter CCII"
    title: str                          # the label's title, as printed
    lines: list                         # number and title lines, dropped (the label says them)
    notes: list = field(default_factory=list)       # the editor's notes, dropped (rule G)
    epigraphs: list = field(default_factory=list)   # Cyril's Scripture reading, kept, marked
    headings: list = field(default_factory=list)    # (paragraph, level): the work's own
    summaries: list = field(default_factory=list)   # a translator's section summaries, dropped
    cut: list = field(default_factory=list)         # (paragraph, kind): text rule A cuts


def _basil_head(filename, elem, parent_map=None) -> _Head:
    kind, n, title, head = _npnf_head(elem)
    return _Head(f"{kind} {n}", title, head)


def _text(block) -> str:
    return " ".join(_block_text(block).split())


def _attr_title(elem) -> str:
    return " ".join((elem.get("title") or "").split()).rstrip(" .")


def _lecture_head(filename, elem, parent_map=None) -> _Head:
    """A lecture's head is everything above its first paragraph of text: the title page
    lines of the series (the Procatechesis, the Mystagogical Lectures), the number line,
    the title, and the Scripture reading Cyril set for it, which stays as an epigraph. His
    own headings inside the lecture stay too, level 2."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    start = next((k for k, b in enumerate(blocks) if b.get("class") in (None, "c23")), None)
    if start is None:
        raise ValueError(f"{elem.get('id')}: no text")
    number, lines, readings = None, [], []
    for b in blocks[:start]:
        t = _text(b)
        m = _LECTURE_NUMBER.match(t)
        if m:
            number = f"Lecture {m.group(1) or 'I'}"
        if b.get("class") in _READING_CLASSES or (b.get("class") == "Centered"
                                                   and t.startswith("With a ")):
            readings.append(b)
        else:
            lines.append(b)
    headings = [(b, 2) for b in blocks[start:] if b.get("class") == _LECTURE_HEADING_CLASS]
    return _Head(number, _attr_title(elem), lines, epigraphs=readings, headings=headings)


def _oration_head(filename, elem, parent_map=None) -> _Head:
    """An oration's head runs to its first numbered section ("I.", "1."). Above it, the
    lines up to the number and the title lines under it go to the label; the rest is the
    editor's: his introduction, his dating and his analysis of the oration."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    start = next(k for k, b in enumerate(blocks)
                 if b.get("class") in (None, "c23") and _NUMBERED.match(_text(b)))
    head = blocks[:start]
    at = next((k for k, b in enumerate(head) if _ORATION_NUMBER.match(_text(b))), None)
    if at is None:
        n, at = _ORATION_FIX[(filename, elem.get("id"))], -1
    else:
        n = _ORATION_NUMBER.match(_text(head[at])).group(1)
    lines, notes, titles = list(head[:at + 1]), [], True
    for b in head[at + 1:]:
        t = _text(b)
        titles = titles and len(t) < 200 and not t.startswith("(") \
            and "a.d." not in t.lower() and not re.match(r"(?:Delivered|Preached) ", t)
        (lines if titles else notes).append(b)
    # "Introduction to Oration II." and its text stand above the number line.
    notes += [b for b in head[:at + 1] if len(_text(b)) >= 200]
    lines = [b for b in lines if b not in notes]
    return _Head(f"Oration {n}", _attr_title(elem), lines, notes)


def _letter207_head(filename, elem, parent_map=None) -> _Head:
    """A letter's head in NPNF2-07: the division and section heads over the first letter
    of each, the "Ep. N." line (with its address, or after it), and the editor's notes in
    parentheses, which date the letter or say what it answers."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines, notes, number, address = [], [], None, None
    k = 0
    while k < len(blocks):
        b, t = blocks[k], _text(blocks[k])
        ep = _EP.search(t) if len(t) < 200 and (
            b.get("class") == "c42" or t.startswith("Ep.") or "(Ep." in t) else None
        if ep:
            number = number or ep.group(1)
            rest = re.sub(r"\(?\bEp\. [CLXVI]+\.?\)?|\(About a\.d\. \d+\)\.?|\band [CLXVI]+\.",
                          "", t).strip(" .")
            address = address or rest or None
            lines.append(b)
        elif t.startswith("(") and t.endswith(")"):
            notes.append(b)
        elif b.get("class") in ("c39", "c27", "c57", "c5", "c56") and len(t) < 200:
            lines.append(b)
        else:
            break
        k += 1
    number = _LETTER_FIX.get((filename, elem.get("id")), number)
    if number is None:
        raise ValueError(f"{elem.get('id')}: no Ep. line")
    if address is None:
        title = _attr_title(elem)
        parent = elem
        while address is None and parent is not None:
            parent = parent_map.get(parent)
            if parent is None:
                break
            address = _LETTER_ADDRESS.get((filename, parent.get("id")))
            if address is None and _attr_title(parent).startswith("To "):
                address = _attr_title(parent)
        if address is None and not re.fullmatch(r"Letter [CLXVI]+", title):
            address = title
    return _Head(f"Letter {number}", address or "", lines, notes)


def _npnf_head(elem) -> tuple[str, str, str, list]:
    """("Letter", "VIII", the title as printed, the head's paragraphs): the lines over a
    chapter, homily or letter that number and title it, as the volume prints them. The
    title comes from the printed line, not the div's title attribute, which CCEL garbled
    in places ("That v: not found “of whom”…")."""
    blocks = direct_blocks(elem)
    at = next((k for k, b in enumerate(blocks) if _NPNF_NUMBER.match(_block_text(b))), None)
    if at is None:
        raise ValueError(f"{elem.get('id')}: no number line")
    kind, n = _NPNF_NUMBER.match(_block_text(blocks[at])).groups()
    end = next((k for k in range(at + 1, len(blocks))
                if blocks[k].get("class") in _NPNF_BODY_CLASSES), len(blocks))
    head = blocks[at:end]
    # The first canonical letters print the canonists' name over their address line
    # ("(Canonica Prima.)"); the address is the title.
    titles = [t for b in head[1:] if (t := " ".join(_block_text(b).split()))
              and not _CANONICA.match(t)]
    if not titles or at != 0 or len(head) > 3:
        raise ValueError(f"{elem.get('id')}: a head of {len(head)} lines, titled {titles}")
    return kind, n, titles[0].rstrip(" ."), head


# NPNF2-10 (Ambrose): the editors' summary printed under each chapter's (or letter's)
# head, after Hurter's edition ("The Prefaces and Summaries of Contents are based on
# those in Father Hurter's Edition"), not Ambrose's (rule G). The heads themselves are
# <h3>/<h4> lines, outside the text.
_AMBROSE_SUMMARY_CLASSES = frozenset({"c32", "c31"})
_AMBROSE_NUMBER = re.compile(
    r"^(Chapter [IVXLC]+|Prologue|Preface|Introduction|Book [IVXLC]+)\.?\s*(.*)$")
_AMBROSE_LETTER = re.compile(r"^(?:Epistle|Letter) ([IVXLC]+)[.:]\s*(.*)$")
_AMBROSE_BOOK = re.compile(r"^Book ([IVXLC]+)\.")


def _ambrose_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's, book's or letter's head in NPNF2-10: its number and title, from the
    div's title (the volume prints them as heading elements, outside the text), the
    book it stands in, and the editors' summary under it, cut."""
    title = _attr_title(elem)
    notes = [b for b in direct_blocks(elem) if b.get("class") in _AMBROSE_SUMMARY_CLASSES]
    m = _AMBROSE_LETTER.match(title)
    if m:
        return _Head(f"Letter {m.group(1)}", m.group(2).rstrip(" ."), [], notes)
    m = _AMBROSE_NUMBER.match(title)
    if m is None:                           # the Sermon against Auxentius, among the letters
        return _Head(title, "", [], notes)
    number, rest = m.group(1), m.group(2).rstrip(" .")
    parent = (parent_map or {}).get(elem)
    book = _AMBROSE_BOOK.match(_attr_title(parent) + ".") if parent is not None else None
    if book and not number.startswith("Book"):
        number = f"Book {book.group(1)}, {number}"
    return _Head(number, rest, [], notes)


# NPNF2-12: Leo's "Letter I." or "Sermon I." and the address or title under it.
_LEO_NUMBER = re.compile(r"^(Letter|Sermon) ([IVXLC]+)\.$")
# Where a Leo div's own letter starts, when the div opens with Feltoe's summary of the
# letters around it (Letters LV to LVIII: four summarized, LVI printed).
_LEO_FROM = {("npnf212.xml", "ii.iv.lv"): "ii.iv.lv-p7"}
# The classes Feltoe prints the editors' chapter summaries in ("I. Through the negligence
# of the authorities…", "He thanks him for his information…"): the Ballerini's and
# Quesnel's, not Leo's (rule G). Leo's salutations and the questions Rusticus put to him
# (Letter CLXVII) are printed in the same classes, and stay.
_LEO_SUMMARY_CLASSES = frozenset({"c27", "c30", "c31", "c33"})
# A salutation in parentheses is Leo's own only when it opens with his name (Letter CLIX);
# "(To Marcian Augustus, about…)" is Feltoe's summary (Letter CIV).
_LEO_SALUTATION = re.compile(r"^(?:\(?Leo\b|To )")
_LEO_QUESTION = re.compile(r"^Question [IVXL]+\.")


def _wholly_editorial(t: str) -> bool:
    """A paragraph that is all the editor's summary: in parentheses or brackets."""
    t = t.rstrip(".")
    return (t.startswith("(") and t.endswith(")")) or (t.startswith("[") and t.endswith("]"))


def _leo_head(filename, elem, parent_map=None) -> _Head:
    """A letter's or sermon's head in NPNF2-12's Leo: the series lines over the first
    ("Letters.", a rule), "Letter N." or "Sermon N.", and the address or title. The
    editors' chapter summaries and Feltoe's summaries in parentheses, wherever they
    stand, are notes (rule G)."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    start = _LEO_FROM.get((filename, elem.get("id")))
    k0 = [b.get("id") for b in blocks].index(start) if start else 0
    at = next((k for k in range(k0, len(blocks)) if _LEO_NUMBER.match(_text(blocks[k]))),
              None)
    if at is None:
        raise ValueError(f"{elem.get('id')}: no number line")
    kind, n = _LEO_NUMBER.match(_text(blocks[at])).groups()
    # Feltoe's pointer to another volume ("(See vol. iii. of this Series, p. 293.)") and a
    # period inside the closing quotation mark are not the title's.
    title = re.sub(r"\s*\(See vol\. [^)]*\)$", "", _attr_title(elem))
    title = re.sub(r"\.(”)$", r"\1", title).rstrip(" .")
    lines = blocks[:at + 1]
    if at + 1 < len(blocks) and blocks[at + 1].get("class") in ("c26", "c32"):
        lines.append(blocks[at + 1])
    rest = blocks[len(lines):]
    notes = [b for b in rest if (b.get("class") in _LEO_SUMMARY_CLASSES
                                 or _wholly_editorial(_text(b)))
             and not _LEO_SALUTATION.match(_text(b)) and not _LEO_QUESTION.match(_text(b))]
    headings = [(b, 2) for b in rest if _LEO_QUESTION.match(_text(b))]
    if start:
        notes = blocks[:k0] + notes
        lines = [b for b in lines if b not in notes]
        title = _text(blocks[at + 1]).strip("().") if at + 1 < len(blocks) else title
    return _Head(f"{kind} {n}", title, lines, notes, headings=headings)


# NPNF2-12: the Pastoral Rule's four Parts, by div.
_PASTORAL_PARTS = {"iii.iv.ii": "I", "iii.iv.iii": "II", "iii.iv.iv": "III", "iii.iv.v": "IV"}
_PASTORAL_LINE_CLASSES = frozenset({"c25", "c23", "c37", "c39", "Centered"})
_CHAPTER_LINE = re.compile(r"^(?:Chapter ([IVXLC]+)|Prologue)\.$")


def _pastoral_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in the Pastoral Rule: the book's title lines over the first, the
    Part's number and title over each Part's first, "Chapter N." and the chapter's title.
    Gregory's letter to John that opens the book stays, and so does his own list heading
    in Part III ("Differently to be admonished are these that follow:—")."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines, number, after_number = [], None, False
    for b in blocks:
        t = _text(b)
        m = _CHAPTER_LINE.match(t)
        if m:
            number = f"Chapter {m.group(1)}" if m.group(1) else "Prologue"
            after_number = True
        elif b.get("class") in _PASTORAL_LINE_CLASSES or (after_number
                                                          and b.get("class") == "c30"):
            after_number = False
        else:
            break
        lines.append(b)
    part = _PASTORAL_PARTS.get(elem.get("id")) or _PASTORAL_PARTS[parent_map[elem].get("id")]
    title = "" if number == "Prologue" else _attr_title(elem)
    if number is None and elem.get("id") != "iii.iv.v":
        number = _attr_title(elem)
        title = ""
    label = f"Part {part}, {number}" if number else f"Part {part}"
    return _Head(label, title, lines)


_EPISTLE = re.compile(r"^Epistle ([IVXLC]+)\.?$")
_BOOK = re.compile(r"^Book ([IVXLC]+)\b")
# The Register's first book prints its number on the letter's head, not on its div, whose
# title is the indiction line.
_REGISTER_BOOKS = {("npnf212.xml", "iii.v.i"): "I"}
# The headings of the Book of Answers (Book XI, 64): Augustine of Canterbury's questions
# and requests, and the answers and grant that follow each ("Augustine's first question",
# "Answer of the blessed pope Gregory."), level 2.
_AUGUSTINE_QUESTION = re.compile(r"^(?:Augustine[’']s (?:\w+ )?(?:question|request)|Answer of "
                                 r"(?:Saint|the blessed) [Pp]ope Gregory|Answer of Saint "
                                 r"Gregory|The grant of Gregory)\b")
# A manuscript's title line over a letter ("Here begins the epistle of the blessed
# Gregory…"), which the label's address says (Book XI, 64).
_INCIPIT = re.compile(r"^Here (?:begins|follows) the (?i:epistle)\b")


def _register_head(filename, elem, parent_map=None) -> _Head:
    """A letter's head in Gregory's Register (NPNF2-12 and NPNF2-13): the Register's and
    the Book's lines over the first letter of each Book, with the Book's indiction line,
    "Epistle N." and the address. Gregory's own salutation under it stays."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    at = next((k for k, b in enumerate(blocks) if _EPISTLE.match(_text(b))), None)
    if at is None:
        raise ValueError(f"{elem.get('id')}: no Epistle line")
    n = _EPISTLE.match(_text(blocks[at])).group(1)
    lines = blocks[:at + 2]
    while len(lines) < len(blocks) and _INCIPIT.match(_text(blocks[len(lines)])):
        lines.append(blocks[len(lines)])
    parent = parent_map[elem]
    book = _REGISTER_BOOKS.get((filename, parent.get("id")))
    if book is None:
        m = _BOOK.match(_attr_title(parent))
        if m is None:
            raise ValueError(f"{elem.get('id')}: no Book")
        book = m.group(1)
    headings = [(b, 2) for b in blocks if _AUGUSTINE_QUESTION.match(_text(b))]
    # Barmby's notes in brackets inside a letter: a manuscript's dating, a pointer to the
    # same words in another letter (rule G).
    notes = [b for b in blocks[len(lines):] if _wholly_editorial(_text(b))]
    return _Head(f"Book {book}, Letter {n}", _attr_title(elem), lines, notes,
                 headings=headings)


# Parker's Dionysius: the section numbers ("SECTION I.") and the colophon ("End of
# Dionysius the Areopagite…"), class `center`, and each letter's title line, class
# `letter`, are head lines (the label says the letter's number and address). A chapter's
# subject (class `subject`) is its title, for the label; the Ecclesiastical Hierarchy
# divides its chapters into the rite and its contemplation under several subjects ("II.
# Mysterion of Illumination.", "III. Contemplation."), which stay as its headings.
_DIONYSIUS_LINE_CLASSES = frozenset({"center", "letter"})
_DIONYSIUS_DIVISION = re.compile(r"[IVX]+\.\s")
_DIONYSIUS_SUBJECTS = frozenset({"iii.ii.xv-p1"})    # Heavenly Hierarchy XV, unclassed
_CAPUT = re.compile(r"^Caput ([IVXLC]+)$", re.IGNORECASE)
_DIONYSIUS_LETTER = re.compile(r"^Letter ([IVXLC]+)\.\s*(.*)$")


# The volumes whose chapters are cut at the documents they quote (`ingest.quoted_documents`).
_HISTORY_QUOTES = {"npnf202": npnf202, "npnf203": npnf203}


def _npnf202_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-02 (`ingest.npnf202.head`), or as `npnf202.prepare` set
    it for a chapter cut at a quoted document."""
    h = npnf202.HEADS.get(elem.get("id")) or npnf202.head(elem, parent_map)
    return _Head(h.number, h.title, list(h.lines), list(h.notes))


# ANF IX's single-div works: the lines over the text (the work's title, the editors'
# "Translated from the Syriac.", a rule line, the Syriac's "Aristedes." line), which the
# label carries; the text starts at the first paragraph in another class.
_ANF09_LINE_CLASSES = frozenset({"c11", "c42", "Centered", "c24"})
_ANF09_TITLES = {"xiii.iv": "The Apology, Translated from the Syriac",
                 "xiv.iii": "The Record of the Trial"}


def _anf09_head(filename, elem, parent_map=None) -> _Head:
    lines = []
    for b in direct_blocks(elem):
        if b.get("class") not in _ANF09_LINE_CLASSES:
            break
        lines.append(b)
    return _Head(None, _ANF09_TITLES[elem.get("id")], lines)


def _anf03_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in ANF III (`ingest.anf03.head`)."""
    h = anf03.head(elem, parent_map)
    return _Head(h.number, h.title, list(h.lines), list(h.notes))


_BEDE_CHAPTER = re.compile(r"^CHAP\.\s*([IVXLC ]+)\.\s*(.*)$")
_BEDE_DATE = re.compile(r"\s*\[[^\]]*\]\s*$")


def _irenaeus_head(filename, elem, parent_map=None) -> _Head:
    """The Demonstration's one chapter: the title Robinson sets over the text in two `h2`
    lines ("THE DEMONSTRATION OF THE" / "APOSTOLIC PREACHING"), dropped (the label says it)."""
    lines = [b for b in direct_blocks(elem) if b.tag == "h2"]
    return _Head(None, "The Demonstration of the Apostolic Preaching", lines)


def _bede_head(filename, elem, parent_map=None) -> _Head:
    """A chapter of Bede's History: its number and title from the `h3` ("CHAP. III. How
    Claudius…"; the div's title is clipped), without the date the editor adds in brackets
    ("[54 BCE]", rule G), after its book ("Book I, Chapter III")."""
    h3 = elem.find("h3")
    head = " ".join("".join(h3.itertext()).split()) if h3 is not None else _attr_title(elem)
    if head == "PREFACE":
        return _Head(None, "Preface", [])      # Bede's, to King Ceolwulf (`ingest.bede`)
    m = _BEDE_CHAPTER.match(head)
    if m is None:
        raise ValueError(f"{elem.get('id')}: no chapter in {head!r}")
    title = _BEDE_DATE.sub("", m.group(2)).rstrip(" .")
    parent = (parent_map or {}).get(elem)
    book = _attr_title(parent) if parent is not None else ""
    number = f"Chapter {m.group(1).replace(' ', '')}"
    return _Head(f"{book}, {number}" if book.startswith("Book") else number, title, [])




def _npnf203_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-03 (`ingest.npnf203.head`), or as `npnf203.prepare` set
    it for a chapter of Theodoret's cut at a quoted document."""
    h = npnf203.HEADS.get(elem.get("id")) or npnf203.head(elem, parent_map)
    return _Head(h.number, h.title, list(h.lines), list(h.notes))


def _dionysius_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines = [b for b in blocks if b.get("class") in _DIONYSIUS_LINE_CLASSES]
    # The salutation to Timothy is printed as a subject over the Ecclesiastical Hierarchy;
    # it stays as text.
    subjects = [b for b in blocks if (b.get("class") == "subject"
                                      or b.get("id") in _DIONYSIUS_SUBJECTS)
                and not _text(b).lower().startswith("to my fellow presbyter")]
    title = _attr_title(elem)
    m = _DIONYSIUS_LETTER.match(title)
    if m:
        return _Head(f"Letter {m.group(1)}", m.group(2).rstrip(" ."), lines)
    m = _CAPUT.match(title)
    if m is None:
        raise ValueError(f"{elem.get('id')}: no Caput in {title!r}")
    number = f"Chapter {m.group(1).upper()}"
    # The subject a chapter opens with is the label's title, unless the label would clip it
    # or it numbers the first of the chapter's divisions (the Ecclesiastical Hierarchy's
    # "I. Concerning…", "II. Mysterion…", "III. Contemplation."). Every other subject,
    # such as the captions over Hierotheus's hymns in Divine Names II and IV, stays in the
    # text, marked.
    if subjects and (len(subjects) == 1 or subjects[0] is blocks[0]):
        title = _text(subjects[0]).rstrip(" .")
        if len(title) <= LABEL_MAX_CHARS and not _DIONYSIUS_DIVISION.match(title):
            return _Head(number, title, lines + subjects[:1],
                         headings=[(b, 2) for b in subjects[1:]])
    return _Head(number, "", lines, headings=[(b, 2) for b in subjects])
# NPNF1-09 (Chrysostom): over each chapter the work's running title (c29), rule lines
# (c33) and the printed number or title line (c32, with c40 continuing an address); the
# label says them, from the div's title. The line under them (c35, c38) is the homily's
# transmitted title, the label's title when it fits (else kept, marked), unless it is a
# salutation, which stays as text. Over the Homilies on the Statues those lines are the
# Benedictine editors' arguments ("This Homily is intended to shew…", "The Argument."),
# and go (rule G), as does Stephens's note over the letter to the presbyters of Antioch.
_CHRYSOSTOM_LINE_CLASSES = frozenset({"c29", "c32", "c33", "c40", "c50"})
_CHRYSOSTOM_TITLE_CLASSES = frozenset({"c35", "c38"})
_CHRYSOSTOM_NOTES = frozenset({"xvii.viii-p1"})
_CHRYSOSTOM_COUNTED = frozenset({"xvii"})          # the letters to Olympias
# Salutations the volume prints in its head style (c32, small capitals): the letters'
# own words, so they stay as text (Decision log "Editors' chapter titles in passage
# text" moves only editors' titles), in the case the small capitals stand for.
_NPNF_CASED = {("npnf109.xml", k): v for k, v in (
    ("xviii.iv-p1", "To Innocent, bishop of Rome, greeting in the Lord."),
    ("xviii.v-p1", "To the beloved brother John, Innocent."),
    ("xviii.vi-p1", "Innocent, bishop, to presbyters and deacons, and to all the clergy and "
                    "people of the church of Constantinople, the brethren beloved who are "
                    "subject to the bishop John, greeting."))} | {
    # NPNF2-05: the address lines of Gregory's letter to Peter and Peter's reply, before
    # Against Eunomius, from which CCEL took the divs' titles.
    ("npnf205.xml", "viii.i.i-p3"): "Gregory to his brother Peter, Bishop of Sebasteia.",
    ("npnf205.xml", "viii.i.ii-p2"): "To his most pious brother Gregory. Peter greeting in "
                                     "the Lord."}
# Transmitted titles the volume prints in a body paragraph's class (the Instructions).
_CHRYSOSTOM_TITLES = frozenset({"ix.ii-p4", "ix.iii-p2"})
_CHRYSOSTOM_NUMBER = re.compile(r"^(Book|Letter|Homily) ([IVXLC]+)\.?\s*(.*)$")


def _chrysostom_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    start = next((k for k, b in enumerate(blocks) if b.get("class") in ("c9", "c10")
                  and b.get("id") not in _CHRYSOSTOM_NOTES | _CHRYSOSTOM_TITLES), None)
    if start is None:
        raise ValueError(f"{elem.get('id')}: no text")
    arguments = (elem.get("id") or "").startswith("xix.")
    lines, notes, subtitle = [], [], None
    for b in blocks[:start]:
        if b.get("id") in _CHRYSOSTOM_NOTES:
            notes.append(b)
        elif (filename, b.get("id")) in _NPNF_CASED:
            continue
        elif b.get("class") in _CHRYSOSTOM_LINE_CLASSES:
            (notes if arguments and b.get("class") == "c40" else lines).append(b)
        elif b.get("class") in _CHRYSOSTOM_TITLE_CLASSES or b.get("id") in _CHRYSOSTOM_TITLES:
            if arguments:
                notes.append(b)
            elif "greeting" not in _text(b).lower() and subtitle is None:
                subtitle = b
        else:
            raise ValueError(f"{elem.get('id')}: an unread head line {_text(b)[:60]!r}")
    title = _attr_title(elem)
    m = _CHRYSOSTOM_NUMBER.match(title)
    # An unnumbered piece (the Eulogy of Ignatius) is named by its title, which then
    # serves as its number: the work's title and the label. The letters to Olympias,
    # four of them printed "To Olympias", are numbered by their place in the volume's
    # selection, in arabic so as not to pass for an edition's numbers.
    if m is None and (elem.get("id") or "").split(".")[0] in _CHRYSOSTOM_COUNTED:
        siblings = [c for c in parent_map[elem] if c.get("id") and c.tag.startswith("div")
                    and c.get("id") not in _NPNF109_SKIP]
        number, title = f"Letter {siblings.index(elem) + 1}", title
    else:
        number, title = (f"{m.group(1)} {m.group(2)}", m.group(3).rstrip(" .")) if m \
            else (title, "")
    if arguments:
        return _Head(number, "", lines, notes)
    if subtitle is not None:
        printed = _text(subtitle).rstrip(" .")
        if len(printed) <= LABEL_MAX_CHARS:
            # The transmitted title is the label's title; an unnumbered piece's div title
            # says the same again, so it is not the number.
            return _Head(number if m else None, printed, lines + [subtitle], notes)
        return _Head(number, title, lines, notes, headings=[(subtitle, 2)])
    return _Head(number, title, lines, notes)


# NPNF1-10 on (Chrysostom's exegetical homilies): over each homily the series' running
# title (on the first), the printed number line ("Homily II."), the reference (c47, "Matt.
# I. 1.") and the Gospel text the homily expounds (c48, c53, c58, c59). The number and
# reference make the label; the Gospel text is the homily's own reading, kept as an
# epigraph, as Cyril's lectures keep theirs.
# "Homily II."; the commentary on Galatians numbers its chapters "Chapter II." (NPNF1-13).
# NPNF1-07: Augustine's "Tractate I." on John, "Homily I." on 1 John, "Book I." of the
# Soliloquies.
_HOMILY_NUMBER = re.compile(r"^(Homily|Chapter|Tractate|Book) ([IVXLC]+)\.?$")
# The reference line, whatever the volume's class for it: "Matt. I. 1.", "Acts I. 12",
# "Rom. I. 1, 2".
# A reference may name a chapter alone ("John xiii", NPNF1-14 Homily LXXI).
_HOMILY_REFERENCE = re.compile(r"^(?:(?:[1-3] )?[A-Z][a-z]+\.? (?:[IVXLC]+|[ivxlc]+)(?:\. \d|$)"
                               r"|(?:Chapter [IVXLC]+\. )?Verses? \d"
                               # NPNF1-07's Tractates: "Chapter I. 6–14", "On the same passage."
                               r"|Chapter [IVXLC]+\. \d|(?i:(?:again )?on the same passage))")
# Each volume's classes for the Gospel or Epistle text a homily expounds.
_HOMILY_READING_CLASSES = {"npnf110.xml": frozenset({"c48", "c53", "c58", "c59"}),
                           "npnf111.xml": frozenset({"c34", "c36"}),
                           "npnf112.xml": frozenset({"c27", "c28"}),
                           "npnf113.xml": frozenset({"c29", "c30", "Normal"}),
                           "npnf114.xml": frozenset({"c36", "c37", "c38", "c39"}),
                           "npnf107.xml": frozenset({"c37"})}
# Each volume's classes for the homily's text, the first of which ends the head.
_HOMILY_BODY_CLASSES = {"npnf112.xml": frozenset({"c19", "c24"}),
                        "npnf113.xml": frozenset({"c14", "c15"}),
                        "npnf114.xml": frozenset({"c17", "c18"}),
                        "npnf107.xml": frozenset({"c31", None})}
_HOMILY_BODY_DEFAULT = frozenset({"c12", "c13"})
# A reading set in the body's class (NPNF1-07's Homily IV on 1 John: its lesson).
_HOMILY_READING_IDS = {"npnf107.xml": frozenset({"iv.vii-p3"})}
_HOMILY_EDITOR_NOTES = {"npnf107.xml": frozenset({"iv.xiii-p69", "iv.xiii-p70"})}


def _homily_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    body = _HOMILY_BODY_CLASSES.get(filename, _HOMILY_BODY_DEFAULT)
    start = next((k for k, b in enumerate(blocks) if b.get("class") in body
                  and b.get("id") not in _HOMILY_READING_IDS.get(filename, ())), None)
    if start is None:
        raise ValueError(f"{elem.get('id')}: no text")
    # The editors' note closing a homily, with its rule line (NPNF1-07's Homily X: "[The
    # remainder of the Homily is wanting in all the manuscripts…]").
    cut = [(b, "editor-note") for b in blocks
           if b.get("id") in _HOMILY_EDITOR_NOTES.get(filename, ())]
    number, reference, lines, readings = None, "", [], []
    for b in blocks[:start]:
        m = _HOMILY_NUMBER.match(_text(b))
        if m and number is not None and not reference:
            # A second number line is the reference (NPNF1-07's Tractate XLIV: "Chapter IX.").
            reference = _text(b).rstrip(" .")
            lines.append(b)
        elif m:
            number = f"{m.group(1)} {m.group(2)}"
            lines.append(b)
        elif not reference and _HOMILY_REFERENCE.match(_text(b)):
            reference = _text(b).rstrip(" .")
            lines.append(b)
        elif b.get("class") in _HOMILY_READING_CLASSES[filename] \
                or b.get("id") in _HOMILY_READING_IDS.get(filename, ()):
            readings.append(b)
        else:
            lines.append(b)          # the series' running title, over the first homily
    if number is None:
        # Chrysostom's opening homilies on Romans and First Corinthians, "The Argument",
        # have no number; the printed title (the div's) is the label, after the series'
        # running title.
        if not elem.get("title", "").startswith(("The Argument", "Argument",
                                                 "Introductory Discourse", "The Prologue")):
            raise ValueError(f"{elem.get('id')}: no number line")
        return _Head(_attr_title(elem), "", lines)
    # A homily printed without its reference line (LXXIV) takes the div's ("Matthew
    # XXIII. 29, 30."), in the printed form.
    title = _attr_title(elem)
    # A homily that is its series' argument prints "Argument." where the reference stands
    # (2 Thessalonians, Homily I: NPNF1-13).
    # John's first homily is his preface, printing "Preface." there (NPNF1-14).
    # NPNF1-07 prints "on the same passage." in small capitals: the label gives it a capital.
    reference = reference[:1].upper() + reference[1:]
    reference = reference or next((_text(b).rstrip(" .") for b in lines
                                   if _text(b).rstrip(" .") in ("Argument", "Preface")), "")
    if not reference and title.startswith("Matthew "):
        reference = "Matt. " + title[len("Matthew "):]
    return _Head(number, reference, lines, epigraphs=readings, cut=cut)


# NPNF2-13 (Ephrem, Aphrahat): over each hymn, homily or Demonstration the part's running
# title, a rule line, the number line and the title line (the label says them, from the
# div's title and number). Two parenthetical lines are Gwynn's cross-references to
# another hymn, which go (rule G).
_EPHREM_LINE_CLASSES = frozenset({"c8", "c16", "c21", "c30", "c37", "c52", "c53", "c54",
                                  "Centered"})
_EPHREM_NOTES = frozenset({"iii.v.xiv-p2", "iii.vi.iii-p2"})
_EPHREM_HYMN = re.compile(r"^Hymn ([IVXLC]+)\.?\s*(.*)$")


def _ephrem_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    notes = [b for b in blocks if b.get("id") in _EPHREM_NOTES]
    lines = [b for b in blocks if b.get("class") in _EPHREM_LINE_CLASSES and b not in notes]
    title = _attr_title(elem)
    m = _EPHREM_HYMN.match(title)
    if m:
        # Its title, when the div's title lacks it, from the title line under the number
        # (Epiphany XIV's "Hymn concerning our Lord and John.").
        own = [_text(b).strip("() .") for b in lines if b.get("class") in ("c30", "c52")]
        return _Head(f"Hymn {m.group(1)}", m.group(2).rstrip(" .") or (own[0] if own else ""),
                     lines, notes=notes)
    if elem.get("type") == "Demonstration":
        # Its number from the line over it ("Demonstration VI.—Of Monks."): the div of
        # Demonstration VI carries none.
        number = next(m.group(1) for b in lines
                      if (m := re.match(r"Demonstration ([IVXLC]+)\.", _text(b))))
        return _Head(f"Demonstration {number}", title, lines, notes=notes)
    # A homily, or the inquirer's letter: its title is its name.
    return _Head(title, "", lines, notes=notes)


# NPNF1-01's Letters of Augustine: the head over each letter is "Letter N." (class c41)
# and the Benedictine dating "(a.d. 386.)", with the division heads and the editor's
# introduction over the first letter of each division. Augustine's salutation under it
# ("To Hermogenianus Augustin Sends Greeting.") is the letter's own and stays; where the
# editor printed a title in its place, that goes (`_AUGUSTINE_LETTER_TITLES`). The
# Benedictine chapter lines ("Chap. I.", and in Letter VII with the editor's summary)
# go wherever they stand.
_AUGUSTINE_LETTER_NUMBER = re.compile(r"^Letter ([CDLXVI]+)\.$")
_AUGUSTINE_DATE = re.compile(r"^\([^()]*a\.d\.[^()]*\)\.?$")
_AUGUSTINE_CHAPTER = re.compile(r"^Chap\. [IVXLC]+\.(?:—[A-Z].*)?$")
# The editor's titles printed where a salutation stands, by paragraph.
_AUGUSTINE_LETTER_TITLES = frozenset(f"vii.1.{p}" for p in (
    "XXIX-p3",          # "A Letter from the Presbyter of the District of Hippo to Alypius…"
    "CXLVIII-p3",       # "A Letter of Instructions (Commonitorium)…"
    "CLXVI-p3",         # "A Treatise on the Origin of the Human Soul, Addressed to Jerome."
    "CCXI-p3",          # "In This Letter Augustin Rebukes the Nuns…"
    "CCXIII-p3",        # "Record, Prepared by St. Augustin, of the Proceedings…"
    "CXXIII-p3",        # "[From Jerome to Augustin.]"
    "LXVI-p3",          # "Addressed, Without Salutation, to Crispinus…"
    "CLXVII-p3",        # "From Augustin to Jerome on James II. 10."
    "CXVII-p3",         # "From Dioscorus to Augustin."
    "CXVIII-p3"))       # "Augustin to Dioscorus."
# The editor's notes inside a letter, by paragraph: what the letter answers or how it is
# styled ("Jerome's answer to Letters XXVIII., XL., and LXXI."), its place ("(Enclosed in
# the Foregoing Letter.)"), the summary over Letters LI and XXX, "(No salutation at the
# beginning of the letter.)", his omission in Letter XXXVI, and "(Cætera desunt.)".
_AUGUSTINE_LETTER_NOTES = frozenset(f"vii.1.{p}" for p in (
    "XXX-p3", "XXXV-p3", "XXXVI-p27", "XXXVI-p28", "XLVI-p3", "LI-p3", "LI-p4", "LIV-p2",
    "LV-p2", "LXXV-p3", "LXXIX-p3", "LXXXII-p3", "CXI-p2", "CXVI-p2", "CLI-p24",
    # His pointer to Letter CLXXXV in the Anti-Donatist Writings, and his line over the
    # fragment annexed to Letter CCL ("[Annexed to this letter is a fragment…").
    "CLXXX-p19", "CCL-p13"))


def _augustine_letter_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    at = next((k for k, b in enumerate(blocks) if _AUGUSTINE_LETTER_NUMBER.match(_text(b))),
              None)
    if at is None:
        raise ValueError(f"{elem.get('id')}: no number line")
    lines = blocks[:at + 1]
    notes = [b for b in blocks[at + 1:]
             if b.get("id") in _AUGUSTINE_LETTER_NOTES or _AUGUSTINE_DATE.match(_text(b))]
    lines += [b for b in blocks[at + 1:] if b.get("id") in _AUGUSTINE_LETTER_TITLES
              or _AUGUSTINE_CHAPTER.match(_text(b))]
    title = " ".join(_attr_title(elem).split())
    return _Head(f"Letter {_AUGUSTINE_LETTER_NUMBER.match(_text(blocks[at])).group(1)}",
                 title[:1].upper() + title[1:], lines, notes)


# NPNF1-04's treatises: the work's title lines over its first chapter (On Two Souls, the
# Fundamental Epistle), a book's number line and the editor's summary of it (Faustus's
# books, the books of On Baptism and Against Petilian), and the editors' chapter titles
# ("Chapter 1.—How the Pretensions…"), which the label carries. Fortunatus's Acts print
# the record's own narrative in the same class as Faustus's summaries, and keep it.
_TREATISE_HEAD_CLASSES = frozenset({"c34", "c28", "c15", "c9", "c36", "c35", "c25", "c1",
                                    "c38", "c39", "c59", "c62"})
_TREATISE_CHAPTER = re.compile(r"^Chapter (\d+)\.\s*—\s*(.*)$")
_TREATISE_NUMBER_PREFIX = re.compile(r"^\s*Chapter\.?\s*\d+\.?\s*—\s*")
_TREATISE_BOOK = re.compile(r"^Book ([IVXLC]+)\.$")


# NPNF1-05 prints its heads in classes that mean different things in different works (a
# book's summary in one is a letter's salutation in another), so its head is every line
# before the first paragraph of the text, by the classes the text is printed in, and the
# salutations of Augustine's own named here.
_NPNF105_BODY_CLASSES = frozenset({None, "c27", "c8", "c52", "c53", "c54"})
_NPNF105_SALUTATIONS = frozenset({
    "x.v-p4",            # "To his beloved son Marcellinus, Augustin sends greeting"
    "xiii.iv-p1",        # "Augustin to his holy brethren … Eutropius and Paulus"
    "xvi.iv-p5",         # to Count Valerius
    "xix.iii.i-p3", "xix.iii.ii-p3"})    # to Valentinus
_NPNF105_SEE = re.compile(r"\.?\s*\(See [^()]*\)\.?\s*$")
# "Chapter 11 [X.]—…", "Chapter 2. [II.]—…", "Chapter 52 [XXVII. And XXVIII.]—…".
_NPNF105_CHAPTER = re.compile(r"^Chapter ([0-9IVXLC]+)\.?(?: \[[^\]]+\])?\.?\s*(?:—\s*(.*))?$")


def _npnf105_head(elem) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    head = []
    for b in blocks:
        if b.get("class") in _NPNF105_BODY_CLASSES or b.get("id") in _NPNF105_SALUTATIONS:
            break
        head.append(b)
    number, title = None, ""
    lines, cut = [], []
    whole = len(head) == len(blocks)        # a book's div: its title lines and summary only
    for b in head:
        m = _NPNF105_CHAPTER.match(_text(b))
        if m and b.get("class") == "c46":
            number, title = f"Chapter {m.group(1)}", (m.group(2) or "").rstrip(" .")
            # The editors' cross-reference after a title ("His Second Error. (See Above in
            # Book I. 26 [XVI.].)") goes; the label keeps the title.
            title = _NPNF105_SEE.sub("", title).rstrip(" .")
            lines.append(b)
        elif whole or len(_text(b)) >= 80:
            cut.append((b, "summary"))      # the editor's summary of a book or work
        else:
            lines.append(b)
    if number is None:
        number, title = None, _attr_title(elem)
    # An editors' chapter title printed inside a div, where the next chapter begins without
    # a div of its own (Proceedings of Pelagius, chapter 21).
    lines += [b for b in blocks[len(head):] if b.get("class") == "c46"
              and _NPNF105_CHAPTER.match(_text(b))]
    return _Head(number, title, lines, cut=cut)


# NPNF1-06's Sermon on the Mount and Harmony of the Gospels: a book's div prints the work's
# running title, "Book I." and the editor's summary of the book; a chapter's div opens with
# the editors' chapter line ("Chapter I." or "Chapter I.—On the Authority of the Gospels."),
# which the label carries.
_NPNF106_HEAD_CLASSES = frozenset({"c18", "c20", "c32", "c33", "c38", "c39"})
_NPNF106_CHAPTER = re.compile(r"^Chapter ([IVXLC]+)\.?\s*(?:—\s*(.*))?$")


def _npnf106_head(elem) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    head = []
    for b in blocks:
        if b.get("class") not in _NPNF106_HEAD_CLASSES:
            break
        head.append(b)
    whole = len(head) == len(blocks)        # a book's div: its title lines and summary only
    number, title, lines, cut = None, "", [], []
    for b in head:
        m = _NPNF106_CHAPTER.match(_text(b))
        if m and b.get("class") == "c39":
            number, title = f"Chapter {m.group(1)}", (m.group(2) or "").rstrip(" .")
            lines.append(b)
        elif b.get("class") == "c38" or (whole and len(_text(b)) >= 80):
            cut.append((b, "summary"))      # the editor's summary of a book
        else:
            lines.append(b)
    if number is None:
        # A book's div holds no text of its own; its title (the Sermon on the Mount's
        # "Explanation of the first part…") is the editors' summary line, recorded as such.
        number, title = None, "" if whole else _attr_title(elem)
    return _Head(number, title, lines, cut=cut)


# NPNF1-06's Sermons on Selected Lessons: over each, "Sermon I." (c33), the Benedictine
# number in brackets ("[LI. Benedictine Edition.]", "[LII. Ben.]"), the editors' title from
# the lesson (the label carries it) and, over a few, the Benedictines' note of where it was
# preached ("Delivered at the Table of St. Cyprian…"); over the first, the section's running
# title. All go. The label is the sermon's title; its work is "Sermon I (Ben. 51)", the
# number scholars cite with it.
_SERMON_HEAD_CLASSES = frozenset({"c18", "c20", "c33", "c1", "c38", "c55", "c56", "c58",
                                  "c64", "c65", "c66", "c67"})
_SERMON_NUMBER = re.compile(r"^Sermon ([IVXLC]+)\.?$")
_SERMON_BENEDICTINE = re.compile(r"^\[([IVXLC]+)\.\s*Ben(?:\.|edictine Edition\.)\]$")
_SERMON_TITLE_CLASSES = frozenset({"c38", "c55", "c56", "c58"})
# The volume prints the Benedictine sermons 51 to 147 in order: Sermon N is Ben. N + 50. One
# bracket misprints it: Sermon LXII, on the great supper (Luke xiv. 16), is Ben. 112, not
# "[XCII. Ben.]", which is Sermon XLII's.
_SERMON_BENEDICTINE_MISPRINTS = {"vii.lxiv": 92}


def _roman_value(numeral: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    total = 0
    for a, b in zip(numeral, numeral[1:] + " "):
        total += -values[a] if values.get(b, 0) > values[a] else values[a]
    return total


def _augustine_sermon_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    head = []
    for b in blocks:
        if b.get("class") not in _SERMON_HEAD_CLASSES:
            break
        head.append(b)
    number = benedictine = None
    title = ""
    for b in head:
        t = _text(b)
        if _SERMON_NUMBER.match(t):
            number = f"Sermon {_SERMON_NUMBER.match(t).group(1)}"
        elif _SERMON_BENEDICTINE.match(t):
            benedictine = _roman_value(_SERMON_BENEDICTINE.match(t).group(1))
        elif b.get("class") in _SERMON_TITLE_CLASSES and not title:
            title = t.rstrip(" .")
    if number is None or benedictine is None:
        raise ValueError(f"{elem.get('id')}: no sermon number or Benedictine number")
    expected = _roman_value(number.split()[1]) + 50
    if benedictine != expected and _SERMON_BENEDICTINE_MISPRINTS.get(elem.get("id")) \
            != benedictine:
        raise ValueError(f"{elem.get('id')}: {number} printed as Ben. {benedictine}, "
                         f"not {expected}")
    return _Head(f"{number} (Ben. {expected})", title, head)


# NPNF1-08's Expositions on the Psalms: over each, "Psalm I." (and over the first the
# series' running title and a rule), then the psalm's title from Scripture, which the
# editors print with their notes ("To the end, a psalm of David."); all go, and the label is
# the psalm's number. Psalm CXIX (Lat. CXVIII) is expounded in sermons by its Hebrew
# letters ("Aleph.", "Beth."), each a work of its own after Augustine's Preface.
_PSALM_BODY_CLASSES = frozenset({"c26", None})
# Augustine's prayer "which he was wont to use after his Sermons", printed after Psalm CL
# under the editors' heading and rubric: a work of its own (`_npnf108_repairs`).
_PSALM_PRAYER = ("ii.CL", "ii.CL-p26", "ii.CL.prayer")
_PSALM_NUMBERED = re.compile(r"^\d+\. ")
_PSALM_NUMBER = re.compile(r"^Psalm ([IVXLC]+)\b")
# A psalm's div ("ii.XIII", "ii.I_1"): its number is the div's. The printed line can be
# wrong (Psalm XIII's reads "Psalm XII.", the Vulgate's number).
_PSALM_DIV = re.compile(r"^ii\.([IVXLC]+)(?:_1)?$")
_PSALM_PARTS = "ii.CXIX."
# Psalms XXXVII, XLIX and LIX are expounded in sermons preached at different times, printed
# as parts ("ii.XXXVII.2", "On the Second Part of the Psalm. Preached at another time.").
_PSALM_PART_DIV = re.compile(r"^ii\.([IVXLC]+)\.(\d+)$")


def _psalm_body_block(b) -> bool:
    """Augustine's text: the volume's body classes, or a numbered paragraph in another
    class (Psalm LXVI's first, c33)."""
    return b.get("class") in _PSALM_BODY_CLASSES or bool(_PSALM_NUMBERED.match(_text(b)))


def _augustine_psalm_head(filename, elem, parent_map=None) -> _Head:
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    start = next((k for k, b in enumerate(blocks) if _psalm_body_block(b)), None)
    if start is None:
        raise ValueError(f"{elem.get('id')}: no text")
    head = blocks[:start]
    number, letter = None, None
    for b in head:
        m = _PSALM_NUMBER.match(_text(b))
        if m:
            number = f"Psalm {m.group(1)}"
        elif b.get("class") in ("c36", "c37"):
            letter = _text(b).rstrip(" .")
    if _PSALM_DIV.match(elem.get("id", "")):
        number = f"Psalm {_PSALM_DIV.match(elem.get('id')).group(1)}"
    elif elem.get("id") == _PSALM_PRAYER[2]:
        number = _attr_title(elem)
    if elem.get("id", "").startswith(_PSALM_PARTS):
        number = f"Psalm CXIX, {letter or _attr_title(elem)}"
    elif _PSALM_PART_DIV.match(elem.get("id", "")):
        m = _PSALM_PART_DIV.match(elem.get("id", ""))
        number = f"Psalm {m.group(1)}, Part {m.group(2)}"
    if number is None:
        raise ValueError(f"{elem.get('id')}: no psalm number")
    return _Head(number, "", head)


def _augustine_treatise_head(filename, elem, parent_map=None) -> _Head:
    if filename == "npnf105.xml":
        return _npnf105_head(elem)
    if filename == "npnf106.xml":
        return _npnf106_head(elem)
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    narrative = elem.get("id", "").startswith("iv.vii.")
    lines, cut, number, title = [], [], None, ""
    for b in blocks:
        t, cls = _text(b), b.get("class")
        if cls not in _TREATISE_HEAD_CLASSES or (narrative and cls == "c39"):
            break
        m = _TREATISE_CHAPTER.match(t)
        if cls == "c38" and m:
            number, title = f"Chapter {m.group(1)}", m.group(2).rstrip(" .")
            lines.append(b)
        elif _TREATISE_BOOK.match(t):
            number = f"Book {_TREATISE_BOOK.match(t).group(1)}"
            lines.append(b)
        elif cls in ("c39", "c59", "c62"):
            cut.append((b, "summary"))  # the editor's summary of a book
        else:
            lines.append(b)
    if number is None:
        attr = _attr_title(elem)
        m = re.match(r"^Chapter (\d+)$", attr)
        number, title = (f"Chapter {m.group(1)}", "") if m else (None, attr)
    return _Head(number, title, lines, cut=cut)


# NPNF1-04's opponents quoted at length inside Augustine's own paragraphs: Mani's letters in
# the Fundamental Epistle and Concerning the Nature of Good, Petilian's letters and the
# Donatist council of Bagai in Against Petilian I and III (an interrupted quotation, "And
# where," he says, "is the word…", is one span, the "he says" with it), and the Council of
# Carthage's record and Cyprian's address opening it (On Baptism II, III and VI). Each
# quotation of 150 characters or more is cut out into
# a paragraph of its own (Carter, 6 Dec 2026), credited to its speaker, by (paragraph, its
# first words, its last words, speaker, the name a label gives him); a paragraph's
# quotations are listed in reading order. A "he says" inside a quotation stays with it;
# a lead-in before it stays Augustine's. The pieces of a paragraph after its first are
# `<paragraph>b`, `<paragraph>c`, …. Short phrases worked into his sentences, Scripture,
# Cyprian's letters as On Baptism II-V weave them into Augustine's argument, Augustine's
# re-quotations of words already credited in an earlier part (Carter, 6 Dec 2026),
# Augustine quoting his own earlier letter, and his reports of what Petilian says ("He
# says that I slide…") stay his.
_MANI = ("Mani", "Mani's letter")
_PETILIAN = ("Petilian the Donatist", "Petilian")
# The Donatist council of Bagai (394), whose sentence on the followers of Maximianus
# Against Petilian I quotes.
_BAGAI = ("Donatist Council of Bagai", "Council of Bagai")
_NPNF104_QUOTATIONS = (
    ("iv.viii.xii-p2", '12. "These,"', 'abide in everlasting life."', *_MANI),
    ("iv.viii.xii-p3", '13. "May the peace,"', 'obedience to the divine precepts."', *_MANI),
    ("iv.viii.xiii-p2", '14. "Of that matter,"', 'remained liable to corruption and death."',
     *_MANI),
    ("iv.viii.xiii-p3", '15. "Accordingly,"', 'nature of light from that of darkness."', *_MANI),
    ("iv.viii.xiv-p2", '16. "In the beginning,', 'can ever move or disturb them."', *_MANI),
    ("iv.viii.xvi-p2", '"In one direction on the border',
     'the five natures of the pestiferous land."', *_MANI),
    # Concerning the Nature of Good quotes the Fundamental Epistle and the Thesaurus.
    ("iv.x.xliv-p2", '"But the Father of the most blessed light',
     'would enjoy perpetual rest."', *_MANI),
    ("iv.x.xliv-p2", '"Those souls shall adhere', 'by their own deserts."', *_MANI),
    ("iv.x.xlvi-p2", '"Then the blessed Father', 'with all the races of darkness"', *_MANI),
    ("iv.x.xlviii-p2", '"Therefore with wicked inventions', 'so to speak, of a full orb."',
     *_MANI),
    # On Baptism II prints the Council's record, its preface with Cyprian's address; III
    # quotes the address again, and VI opens with it.
    ("v.iv.iv.ii-p1", '"When, on the calends of September,', 'of judging of our acts therein.\u2019"',
     "Council of Carthage (256)", "Council of Carthage"),
    ("v.iv.v.iii-p1", '"Ye have heard,"', 'he had received instruction."',
     "Cyprian of Carthage", "Cyprian of Carthage"),
    ("v.iv.viii.vi-p1", '"Ye have read,"', 'judging of our actions."',
     "Cyprian of Carthage", "Cyprian of Carthage"),
    ('v.v.iii.x-p1', '"Seeing that the', 'find so much as burial."', *_BAGAI),
    ('v.v.iii.xvi-p1', '"That man is', 'joined himself to a traditor."', *_PETILIAN),
    ('v.v.iii.xix-p1', '"Because the enfolding', 'into the members of serpents"', *_BAGAI),
    ('v.v.v.xiv-p2', '"Let those men', 'the water wherein they washed;"', *_PETILIAN),
    ('v.v.v.xxi-p4', '"What is that what if?', 'of whom your poet says\u2019\u2014', *_PETILIAN),
    ('v.v.v.xxi-p5', '\u2018What if I now', 'if the sky should fall?\u2019"', *_PETILIAN),
    ('v.v.v.xxii-p1', '"But,', 'I bind and convince you."', *_PETILIAN),
    ('v.v.v.xxvii-p1', '"But let us', 'have imagined what was probable."', *_PETILIAN),
    ('v.v.v.xxvii-p1', '"Who is the', 'to be examined by him."', *_PETILIAN),
    ('v.v.v.xxxi-p1', '"And where,', 'receives not faith but guilt."', *_PETILIAN),
    ('v.v.v.xxxv-p3', '"since both prophets', 'believe with a good conscience?"', *_PETILIAN),
    ('v.v.v.xxxvi-p1', '"Yet you obstinately', 'criminals whom we justly condemned."', *_PETILIAN),
    ('v.v.v.xxxvi-p1', '"Although this,', 'those whom we cast out."', *_PETILIAN),
    ('v.v.v.li-p1', '"This assertion is', 'in the name of C\u00e6cilianus."', *_PETILIAN),
    ('v.v.v.lii-p1', '"Where is now', 'the root of the Christian."', *_PETILIAN),
    ('v.v.v.liii-p1', '"He who said,', 'confirmed what we had done?\u2019"', *_PETILIAN),
    ('v.v.v.liv-p1', '"For to reconsider,', 'in whom ye have believed?"', *_PETILIAN))
# NPNF1-05: the Pelagians' words the anti-Pelagian works quote at length to answer them,
# by the same rule (Carter, 6 Dec 2026), Vincentius Victor's included (7 Dec 2026).
_PELAGIUS = ("Pelagius", "Pelagius")
_CAELESTIUS = ("Caelestius", "Caelestius")
_JULIAN = ("Julian of Eclanum", "Julian")
_VICTOR = ("Vincentius Victor", "Vincentius Victor")
# The letter Julian and the Pelagian bishops with him sent to Thessalonica, which Against
# Two Letters II-IV answers: "not of Julian's alone, but common to him with several bishops".
_BISHOPS = ("Julian of Eclanum and the Pelagian bishops", "the Pelagian bishops")
_NPNF105_QUOTATIONS = (
    ('x.v.ii-p2', '“But they who deny the transmission of', 'than they had previously perished by one.’”', *_PELAGIUS),
    ('x.v.v-p2', '“Then they contend, if baptism cleanses away', 'own sins, should impute to him another’s.”', *_PELAGIUS),
    ('xii.xii-p2', '“We are treating,” says he, “of possibility', 'be a very serious and extraordinary process.”', *_PELAGIUS),
    ('xii.xii-p2', '“I once more repeat my position: I', 'not about what is, and is not.”', *_PELAGIUS),
    ('xii.xii-p2', '“No man indeed is clean from pollution;', 'anything else, they are free from blame.”', *_PELAGIUS),
    ('xii.xv-p2', '“I thank you for your kindness, because', 'not possible for a condition to be.”', *_PELAGIUS),
    ('xii.xv-p2', '“Now, is it I that reject grace,', 'means through which the thing is accomplished?”', *_PELAGIUS),
    ('xii.xv-p2', '“Whether he confesses it to be by', 'without sin,—every one acknowledges the thing itself.”', *_PELAGIUS),
    ('xii.xvi-p2', '“If I were to say, man is', 'when I acknowledged the very offices themselves?”', *_PELAGIUS),
    ('xii.xx-p2', '“as if it were written by way', 'the tongue than to subjugate wild beasts.”', *_PELAGIUS),
    ('xii.xxv-p2', '“We have,” he says, “first of all', 'but the doing of a wrongful deed.”', *_PELAGIUS),
    ('xii.xxvii-p2', '“Why seek Him? They are whole for', 'reason, for he did not sin afterwards.”', *_PELAGIUS),
    ('xii.xxvii-p2', '“As to his posterity also,” says he,', 'did, since he neglected to fulfil one,”', *_PELAGIUS),
    ('xii.xxxiii-p3', '“God, no doubt, applies His mercy even', 'should be a cause for such necessity.”', *_PELAGIUS),
    ('xii.xxxiii-p3', '“But just in the same way it', 'man who is sound to be wounded.”', *_PELAGIUS),
    ('xii.xxxvii-p2', '“To sin,” says he, “is quite as', 'any sin without the designation of pride.”', *_PELAGIUS),
    ('xii.xxxvii-p2', '“Every sin,” says he, “if I mistake', 'Pride is the beginning of all sin.”', *_PELAGIUS),
    ('xii.xxxviii-p2', '“Then again, how can one be subjected', 'it is voluntary, it can be avoided.”', *_PELAGIUS),
    ('xii.xlvi-p2', '“who not only lived without sin, but', 'whom the Virgin Mary was espoused, John.”', *_PELAGIUS),
    ('xii.xlvi-p2', '“Deborah, Anna the mother of Samuel, Judith,', 'her piety had no sin in it.”', *_PELAGIUS),
    ('xii.xlvii-p2', '“This,” says he, “might be rightly asked', 'perceived that they had sinned in anything.”', *_PELAGIUS),
    ('xii.xlviii-p2', '“But, granted that it has sometimes abstained,', 'him who had not yet committed sin?”', *_PELAGIUS),
    ('xii.xlviii-p2', '“It is certain,” says he, “that in', 'let us deem it wicked to add.”', *_PELAGIUS),
    ('xii.lii-p2', '“There can be no doubt,” he says,', 'cleansed in the washing of His baptism.”', *_PELAGIUS),
    ('xii.liii-p2', '“Well, be it so,” says he, “I', 'on what they are able to be.”', *_PELAGIUS),
    ('xii.lv-p2', '“as far as the present question is', 'have the ability to be such persons;”', *_PELAGIUS),
    ('xii.lvi-p2', '“But you will tell me this is', 'man is able to be without sin.”', *_PELAGIUS),
    ('xii.lvi-p2', '“What blindness of ignorance,” he exclaims, “what', 'hears ought to be attributed to God!”', *_PELAGIUS),
    ('xii.lvii-p2', '“Now, when it is said,” he says,', 'is deemed especially to belong to God?”', *_PELAGIUS),
    ('xii.lvii-p2', '“That this may become still plainer, we', 'will as in the necessity of nature.”', *_PELAGIUS),
    ('xii.lvii-p2', '“Take,” says he, “for instance, my ability', 'function of speaking is to be performed.”', *_PELAGIUS),
    ('xii.lix-p2', '“We may perceive,” says he, “the same', 'power, but lies in a natural necessity.”', *_PELAGIUS),
    ('xii.lx-p2', '“In like manner, touching the possibility of', 'to avoid sin is not of us.”', *_PELAGIUS),
    ('xii.lxi-p2', '“Inasmuch as, however, it is not of', 'power to be unable to avoid sin.”', *_PELAGIUS),
    ('xii.lxiii-p2', '“The actual capacity of not sinning lies', 'belong in an especial manner to God?”', *_PELAGIUS),
    ('xii.lxiv-p2', '“How can it be that in the', '‘But ye are not in the flesh.’”', *_PELAGIUS),
    ('xii.lxvii-p2', '“If, therefore, both the spirit is good,', 'things should be contrary to one another?”', *_PELAGIUS),
    ('xii.lxviii-p2', '“But why,” he asks, “should I so', 'himself,—if indeed even they say so much.”', *_PELAGIUS),
    ('xii.lxx-p2', '“As we remarked, the passage in which', 'but to the works of the flesh.”', *_PELAGIUS),
    ('xiii.v-p2', '“First of all,” says he, “he must', 'what cannot in any way be avoided.”', *_CAELESTIUS),
    ('xiii.vii-p2', '“Again we must ask,” he says, “what', 'be without that which can be avoided.”', *_CAELESTIUS),
    ('xiii.viii-p2', '“We must ask, again,” he says, “What', 'is an act, it can be avoided.”', *_CAELESTIUS),
    ('xiii.ix-p2', '“We must again,” he says, “inquire whether', 'obligation is not more than his ability.”', *_CAELESTIUS),
    ('xiii.x-p2', '“Again,” he says, “we have to inquire', 'commanded which cannot at all be done?”', *_CAELESTIUS),
    ('xiii.xi-p2', '“The next question we shall have to', 'he has no doubt about God’s wishing?”', *_CAELESTIUS),
    ('xiii.xii-p2', '“Again, this question must be asked,” he', 'one which should be in accordance therewith.”', *_CAELESTIUS),
    ('xiii.xiii-p2', '“The next question we shall require to', 'with sin and cannot be without sin.”', *_CAELESTIUS),
    ('xiii.xiv-p2', '“Since God made man good,” he says,', 'made so, and commanded to act so!”', *_CAELESTIUS),
    ('xiii.xv-p2', '“The next question which must be put,”', 'as do all those which are commanded?”', *_CAELESTIUS),
    ('xiii.xvi-p2', '“Again the question arises,” he says, “how', 'can very easily be changed by will.”', *_CAELESTIUS),
    ('xiii.xvii-p2', '“The next question we have to ask,”', 'that which he is unable to be?”', *_CAELESTIUS),
    ('xiii.xviii-p2', '“Again the question must be asked,” he', 'all sin is evil who can gainsay?”', *_CAELESTIUS),
    ('xiii.xix-p2', '“And this, moreover, has to be said,”', 'any man that which cannot be avoided?”', *_CAELESTIUS),
    ('xiii.xx-p2', '“Show me the man who is without', 'fault, if you cannot be without sin?’”', *_CAELESTIUS),
    ('xiii.xx-p2', '“Are you yourself without sin, who say', 'I am unable to be without sin?’”', *_CAELESTIUS),
    ('xiii.xxvii-p2', '“For,” says he, “there are passages of', 'of only one day upon the earth.’”', *_CAELESTIUS),
    ('xiii.xlvii-p2', '“If any one say, ‘May it possibly', 'does so will, therefore it is possible.’”', *_CAELESTIUS),
    ('xiv.vi-p2', '“I certainly used the words, but not', 'hath given them a law for help’”', *_PELAGIUS),
    ('xiv.ix-p2', '“This I stated in the interest of', 'under the direction of a free will.”', *_PELAGIUS),
    ('xiv.xvii-p2', '“This can be proved by the Scriptures:', 'receive the kingdom of the Most. High.’”', *_PELAGIUS),
    ('xiv.xx-p2', '“We asserted that a man could be', 'we at any time said such things.”', *_PELAGIUS),
    ('xiv.xxviii-p2', '“Concerning a man’s being able indeed to', 'hold, or have ever held, these opinions.”', *_PELAGIUS),
    ('xiv.xxxii-p2', '“It has,” says he, “been asserted by', 'purity the Lord wishes her to continue.”', *_PELAGIUS),
    ('xiv.xxxiii-p2', '“This they have set down as my', '‘I have no commandment of the Lord.’”', *_PELAGIUS),
    ('xiv.xxxiv-p2', '“Whether these are really the opinions of', 'anathematize every one who does entertain them.”', *_PELAGIUS),
    ('xiv.xxxvi-p2', '“We have certainly said so much; but', 'He conferred them on the Apostle Paul.”', *_PELAGIUS),
    ('xiv.xlvii-p2', '“I say again, that these opinions, even', 'different from her, let him be anathema.”', *_PELAGIUS),
    ('xiv.lviii-p2', '“By the sentence of fourteen bishops our', 'set which was conspiring together for evil.”', *_PELAGIUS),
    ('xv.iii.ii-p2', '“I anathematize the man who either thinks', 'endeavour to disannul it deserve everlasting punishment.”', *_PELAGIUS),
    ('xv.iii.v-p2', '“We distinguish,” says he, “three things, arranging', 'solely about that which may possibly be.”', *_PELAGIUS),
    ('xv.iii.viii-p2', '“We are supposed by very ignorant persons', 'required to do by their free will.”', *_PELAGIUS),
    ('xv.iii.viii-p2', '“God helps us,” says he, “by His', 'manifold and ineffable gift of heavenly grace.”', *_PELAGIUS),
    ('xv.iii.xi-p2', '“He works in us to will what', 'persuades us to everything which is good.”', *_PELAGIUS),
    ('xv.iii.xix-p2', '“Now,” says he, “we have implanted in', 'bristling with the thorny thickets of vices.”', *_PELAGIUS),
    ('xv.iii.xxiii-p2', '“He shows us how we ought to', 'Ghost more easily withstand the evil spirit.”', *_PELAGIUS),
    ('xv.iii.xxiii-p2', '“Whether these are the opinions of Cœlestius', 'anathematize every one who does entertain them.”', *_PELAGIUS),
    ('xv.iii.xxiv-p2', '“The man,” says he, “who hastens to', 'else than by his freedom of will.”', *_PELAGIUS),
    ('xv.iii.xxiv-p2', '“Whosoever makes a right use of this”', 'that He turneth it whithersoever He willeth.’”', *_PELAGIUS),
    ('xv.iii.xxix-p2', '“But while we have within us a', 'further defended by His own daily help.”', *_PELAGIUS),
    ('xv.iii.xxxiii-p2', '“See,” he says, “how this epistle will', 'good works always assisted by divine help.”', *_PELAGIUS),
    ('xv.iii.xxxiii-p2', '“Now this power of free will we', 'Christians alone is it assisted by grace.”', *_PELAGIUS),
    ('xv.iii.xxxiv-p2', '“Those deserve judgment and condemnation, because, although', 'the Lord’s grace, and keep His commandments.”', *_PELAGIUS),
    ('xv.iii.xxxviii-p2', '“Let them read,” says he, “the epistle', 'any good thing at all without God.”', *_PELAGIUS),
    ('xv.iii.xxxix-p2', '“Let them also read,” says he, “my', 'help of God with man’s free will.”', *_PELAGIUS),
    ('xv.iii.xl-p2', '“Let them read moreover” says he, “what', 'to add the help of God’s grace.”', *_PELAGIUS),
    ('xv.iii.xl-p2', '“Let us apply ourselves with all earnestness', 'the mother’s faith and her daughter’s merit”', *_PELAGIUS),
    ('xv.iii.xli-p2', '“Now, if even without God men show', 'assisted by the help of divine grace.”', *_PELAGIUS),
    ('xv.iii.xlii-p2', '“Now, if even before the law, as', 'example encouraged to the perfection of righteousness!”', *_PELAGIUS),
    ('xv.iii.xlii-p2', '“Better than they were even who lived', 'evermore warmed with the virtues of both.”', *_PELAGIUS),
    ('xv.iii.xliii-p2', '“Now that which you wish us to', 'overcomes the evil custom of their sins.”', *_PELAGIUS),
    ('xv.iii.xlv-p2', '“Let them also read,” says he, “my', 'and sincerely both free will and grace.”', *_PELAGIUS),
    ('xv.iii.xlvii-p2', '“The blessed Bishop Ambrose,” says he, “in', 'purity of his understanding of the Scriptures.”', *_PELAGIUS),
    ('xv.iv.iii-p2', '‘I said that I was in doubt', 'even appointed presbyters in the Catholic Church.’', *_CAELESTIUS),
    ('xv.iv.iii-p2', '‘As touching the transmission of sin, I', 'be baptized. What else does he want?’', *_CAELESTIUS),
    ('xv.iv.v-p2', '“That infants, however, ought to be baptized', 'be conferred by the gift of grace.”', *_CAELESTIUS),
    ('xv.iv.vi-p2', '“That infants, however, must be baptized for', 'that it has been committed by man.”', *_CAELESTIUS),
    ('xv.iv.xiv-p2', '“Everything good, and everything evil, on account', 'is in man which God has formed.”', *_PELAGIUS),
    ('xv.iv.xx-p2', '“Who indeed is so unacquainted with Gospel', 'and to be born again in Christ?”', *_PELAGIUS),
    ('xv.iv.xxvi-p2', '“If, indeed, any questions have arisen beyond', 'it may be corrected by your sentence.”', *_CAELESTIUS),
    ('xv.iv.xxx-p2', '“For then,” say they, “the Creator was', 'the malady at its most desperate development.”', *_PELAGIUS),
    ('xvi.vi.viii-p2', '“The teachers of our day, most holy', 'a vain panic into a real destruction.”', *_JULIAN),
    ('xvi.vi.xiii-p2', '“God,” says he, “who had framed Adam', 'is the mother of all who live.”', *_JULIAN),
    ('xvi.vi.xiii-p2', '“By that primitive name,” says he, “He', 'fruitful, and multiply, and replenish the earth.’”', *_JULIAN),
    ('xvi.vi.xiii-p2', '“God, therefore, who created them male and', 'that power which He used in creation.”', *_JULIAN),
    ('xvi.vi.xiii-p2', '“If, then, offspring comes only through sex,', 'that fecundity is rightly attributed to God?”', *_JULIAN),
    ('xvi.vi.xiv-p2', '“You now who say, ‘We do not', 'the very reason why matrimony was instituted.”', *_JULIAN),
    ('xvi.vi.xvii-p2', '“But God,” says he, “has divided in', 'whom first came the creation of bodies.”', *_JULIAN),
    ('xvi.vi.xvii-p2', '“it is impossible for evil fruits to', 'maintain, held in possession by the devil.”', *_JULIAN),
    ('xvi.vi.xviii-p2', '“But when the man knew his wife', 'to his having been received from God.”', *_JULIAN),
    ('xvi.vi.xx-p2', '“After a while the divine Scripture says', 'that the sexual union was His appointment.”', *_JULIAN),
    ('xvi.vi.xxii-p2', '“Now that pleasure, which you would have', 'fruitful, and multiply, and replenish the earth.’”', *_JULIAN),
    ('xvi.vi.xxiv-p2', '“Now you have certainly defined as naturally', 'is conferred by God as a gift.”', *_JULIAN),
    ('xvi.vi.xxvi-p2', '“This sexual connection of bodies,” he says,', 'even a great gift to pious men.”', *_JULIAN),
    ('xvi.vi.xxvii-p2', '“If, indeed, you were to affirm that', 'He vouchsafes to make the human being.”', *_JULIAN),
    ('xvi.vi.xxviii-p2', '“This likewise,” says he, “is confirmed by', 'Abimelech, and his wife, and his maid-servants.’”', *_JULIAN),
    ('xvi.vi.xxviii-p2', '“God,” he says, “at the prayer of', 'whatever as the consequence of free will.”', *_JULIAN),
    ('xvi.vi.xxxv-p2', '“That children, however, who are conceived in', 'set aside by so many prior admissions?”', *_JULIAN),
    ('xvi.vi.xxxix-p2', '“By your new mode of controversy,” says', 'a great good and a great evil.”', *_JULIAN),
    ('xvi.vi.xl-p2', '“You conclude that a human being, if', 'original sin is actually derived from marriage.”', *_JULIAN),
    ('xvi.vi.xli-p2', '“It is true,” he goes on to', 'his perverse use of the divine appointment.”', *_JULIAN),
    ('xvi.vi.xlii-p2', '“Certainly if evil is contracted from marriage,', 'their fruit is proved to be innocent.”', *_JULIAN),
    ('xvi.vi.xlv-p2', '“Through what,” says he, “is sin found', 'that original sin is derived from them.”', *_JULIAN),
    ('xvi.vi.xlviii-p2', '“He sins not who is born; he', 'through which you pretend that sin entered?”', *_JULIAN),
    ('xvi.vi.l-p2', '“In a single man rightly is the', 'completely a Manichean who maintains original sin.”', *_JULIAN),
    ('xvi.vi.liv-p2', '“Therefore that marriage which might have been', 'to be called a pest, not matrimony.”', *_JULIAN),
    ('xvi.vi.lvi-p2', '“You assert that they, indeed, who have', 'Creator of the men who actually exist.”', *_JULIAN),
    ('xvi.vi.lviii-p2', '“If, before sin, God created a source', 'and that without Him nothing was made.”', *_JULIAN),
    ('xvii.iv.vi-p2', '“Through the flesh the soul fitly recovers', 'which it had deserved to be polluted.”', *_VICTOR),
    ('xvii.iv.vii-p2', '“Why, they ask, did God', 'which could not have been sinful?”', *_VICTOR),
    ('xvii.iv.viii-p2', '“If the soul deserved to be sinful', 'even as it was unable to be.”', *_VICTOR),
    ('xvii.iv.ix-p2', '“There are other opprobrious expressions underlying the', 'again and again dashed amongst enormous rocks.”', *_VICTOR),
    ('xvii.iv.xiii-p2', '“The souls which baptism does not cleanse,', 'and with the hope of eternal happiness.”', *_VICTOR),
    ('xvii.iv.xxvi-p2', '“But understand,” he says, “what it is', 'He who gives is Himself ever existent.”', *_VICTOR),
    ('xvii.iv.xxviii-p2', '“But the apostle, by saying, ‘And He', 'their origin, and the body to propagation.”', *_VICTOR),
    ('xvii.v.viii-p2', '“Is it,” asks he, “because the soul', 'which is also fitted for wearing clothes.”', *_VICTOR),
    ('xvii.v.viii-p2', '“Now what do we suppose the occupier', 'which it undoubtedly conceives the craving itself.”', *_VICTOR),
    ('xvii.v.xi-p2', '“You will not have it,” he says,', 'whereby it had deserved to be polluted.”', *_VICTOR),
    ('xvii.v.xiii-p2', '“In this place I do not offer', 'short time, he fulfilled a long time.”', *_VICTOR),
    ('xvii.v.xiv-p2', '“I would be bold to say”—such are', 'by grace has been prepared for him.”', *_VICTOR),
    ('xvii.v.xv-p2', '“Now it is,” says he; “on this', 'by the guilt of their forbidden conduct.”', *_VICTOR),
    ('xvii.v.xvi-p2', '“Or if any one is perhaps reluctant', 'effect of the divine compassion and fore-knowledge.”', *_VICTOR),
    ('xvii.vi.iv-p2', '“But,” you say, “when we inflate a', 'us without the least diminution of ourselves.”', *_VICTOR),
    ('xvii.vi.iv-p2', '“Is this inflation of the bag a', 'breath remaining in us notwithstanding the process.”', *_VICTOR),
    ('xvii.vi.vii-p2', '“Elisha breathed into the face of the', 'of the dead and he lived again.”', *_VICTOR),
    ('xvii.vii.ii-p2', '“I know,” you say, “many men of', 'subject, or prohibit himself from acquiring any!”', *_VICTOR),
    ('xvii.vii.xx-p2', '“And as the substance congealed, which was', 'after the likeness of its outer man.”', *_VICTOR),
    ('xvii.vii.xx-p2', '“God’s breath, therefore, made the soul; yea,', 'own body, and conformed to its image.”', *_VICTOR),
    ('xvii.vii.xxi-p2', '“If the soul is incorporeal, what was', 'Abraham, who had died so long before?”', *_VICTOR),
    ('xvii.vii.xxvii-p2', '“when the limbs of the body are', 'with the wound inflicted on the body,”', *_VICTOR),
    ('xvii.vii.xxxvii-p2', '“This soul,” you say, “which has its', 'is the soul’s wisdom and sense—is another.”', *_VICTOR),
    ('xviii.iii.iv-p2', '“Those Manicheans say,” says he, “with whom', 'sin by the necessity of their flesh.”', *_JULIAN),
    ('xviii.iii.ix-p2', '“They say also,” he says, “that those', 'by way of hostility to the truth.”', *_JULIAN),
    ('xviii.iii.x-p2', '“They say also,” says he, “that sexual', 'And this, without any ambiguity, is Manicheism.”', *_JULIAN),
    ('xviii.iii.xii-p2', '“They say,” says he, “that the saints', 'were seized by death in their guilt.”', *_JULIAN),
    ('xviii.iii.xxvi-p2', '“They also say,” says he, “that baptism', 'sins are retained in the evil flesh.”', *_JULIAN),
    ('xviii.iii.xxix-p2', '“In opposition to these things,” he says,', 'confirmed by the authority of all Scriptures.”', *_JULIAN),
    ('xviii.iii.xxx-p2', '“We say,” says he, “that that marriage', 'fornicators and adulterers are to be condemned.”', *_JULIAN),
    ('xviii.iii.xxxvi-p2', '“We maintain,” says he, “that men are', 'incited by the suggestions of the devil.”', *_JULIAN),
    ('xviii.iii.xxxix-p2', '“We say,” says he, “that the saints', 'we nevertheless know to have amended themselves.”', *_JULIAN),
    ('xviii.iii.xl-p2', '“We confess that the grace of Christ', 'baptized people ought not to be baptized.”', *_JULIAN),
    ('xviii.iii.xlii-p2', '“Let no one therefore seduce you, nor', 'are Manicheans, and abstain from their company;”', *_JULIAN),
    ('xviii.iv.v-p2', '“That, driven by the fear of a', 'that the nature of men is evil.”', *_BISHOPS),
    ('xviii.iv.x-p2', '“Under the name,” say they, “of grace,', 'evil nor to lay hold of good.”', *_BISHOPS),
    ('xviii.iv.x-p2', '“We confess,” say they, that baptism is', 'is no acceptance of persons with God.”', *_BISHOPS),
    ('xviii.v.ii-p2', '“that we say that the law of', 'might become the cause of greater sin.”', *_BISHOPS),
    ('xviii.v.iv-p2', '“They assert,” say they, “that baptism, moreover,', 'the world, that is, of the devil.”', *_BISHOPS),
    ('xviii.v.xiv-p2', '“that all the apostles or prophets are', 'some goodness in comparison with criminal men.”', *_BISHOPS),
    ('xviii.v.xvii-p2', '“that we say that after the resurrection', 'of God, which they would not here;”', *_BISHOPS),
    ('xviii.vi.ii-p2', '“That God is the Maker of all', 'not from nature, but from the will.”', *_BISHOPS),
    ('xviii.vi.ii-p2', '“that they say that baptism is necessary', 'in the laver of regeneration.”', *_BISHOPS),
    ('xviii.vi.ii-p2', '“that nothing of evil passed from Adam', 'of merits which arises from human liberty.”', *_BISHOPS),
    ('xviii.vi.ii-p5', '“that the old law was, according to', 'the saints, life eternal could be conferred.”', *_BISHOPS),
    ('xviii.vi.ii-p6', '“that free will has not perished,', 'no acceptance of persons with God.”', *_BISHOPS),
    ('xviii.vi.ii-p8', '“that baptism perfectly renews men, inasmuch as', 'he has done, whether good or evil.’”', *_BISHOPS),
    ('xviii.vi.xx-p2', '“throughout nearly the whole of the West', 'subscription is extorted to confirm this dogma,”', *_BISHOPS),
)
# NPNF1-06: Maximinus the Arian bishop, whose words Sermon XC (Ben. 140) answers (Carter,
# 7 Dec 2026). The pagans', heretics' and Arians' objections the volume reports without a
# name stay Augustine's, and so do the pagan authors he cites as witnesses (Cicero,
# Sallust, Virgil; Carter, 7 Dec 2026).
_NPNF106_QUOTATIONS = (
    ("vii.xcii-p13", "\u201cFor this reason was it said,",
     "for the Apostles too are one with the Father and the Son.\u201d",
     "Maximinus the Arian", "Maximinus"),)
_QUOTATIONS = {"npnf104.xml": _NPNF104_QUOTATIONS, "npnf105.xml": _NPNF105_QUOTATIONS,
               "npnf106.xml": _NPNF106_QUOTATIONS}
# The pieces `_split_quotations` cut out, by paragraph id: (speaker, label name).
_QUOTED_IDS: dict[str, tuple[str, str]] = {}


# NPNF1-04: the opponents whose words Augustine's works print paragraph by paragraph to
# answer them (Carter, 5 Dec 2026: credited to them, with the rejected voice), by the work
# or book div whose chapters hold them: (the paragraph that opens their words, their name
# or None to take it from the match, the name a label gives them, and whether their words
# run on over the next paragraphs until "Augustin replied"). A run of Augustine's own
# text ends at the next of their paragraphs; the record's narrative stays Augustine's.
_SPEAKER_OPENING = r"^(?:Chapter\.?\s*\d+\.?\s*—\s*)?(?:\d+\.\s*)?"
_NPNF104_SPEAKERS = {
    "iv.vii": (re.compile(_SPEAKER_OPENING + r"Fortunatus\s*said\s*:"),
               "Fortunatus the Manichaean", "Fortunatus", False),
    "iv.ix": (re.compile(_SPEAKER_OPENING + r"Faustus said\s*:"),
              "Faustus the Manichaean", "Faustus", True),
    # Book II quotes Petilian's letter section by section, the first after "In the very
    # beginning of the letter".
    "v.v.iv": (re.compile(_SPEAKER_OPENING + r"(?:In the very beginning of the letter )?"
                                             r"Petilianus said\s*:"),
               "Petilian the Donatist", "Petilian", False),
    # Only the quotations `_QUOTATIONS` cuts out (Mani's; Petilian's in Book III).
    "iv.viii": (None, None, None, False),
    "iv.x": (None, None, None, False),
    "v.iv.iv": (None, None, None, False),
    "v.iv.v": (None, None, None, False),
    "v.v.iii": (None, None, None, False),
    "v.v.v": (None, None, None, False),
    # The Council of Carthage's sentences (On Baptism, Books VI and VII): "Caecilius of
    # Bilta said:", "The elder Felix of Migirpa said:", "Also another Felix of Ammacura
    # said:", "Demetrius of the Lesser Leptis said:", "Dativus of Badiæ said \"…".
    **{div: (re.compile(_SPEAKER_OPENING + r"(?:Likewise |Also |And )?(?:[Aa]nother )?"
                        r"(?:The elder )?(?P<who>[A-Z][a-zæ]+(?: [A-Z][a-zæ]+)? (?:of|from) "
                        r"(?:the )?[A-Z][\w æ]+?)\s+said\s*(?::|(?=\"))"), None, None, False)
       for div in ("v.iv.viii", "v.iv.ix")}}
# NPNF1-05: only the quotations `_QUOTATIONS` cuts out, in every work.
_NPNF105_SPEAKERS = {w.div: (None, None, None, False) for w in NPNF_WORKS["npnf105.xml"]}
_AUGUSTINE_SPEAKS = re.compile(_SPEAKER_OPENING + r"Augustine?\s*(?:said|says|replied|replies"
                               r"|answered|answers)\b")
_SECTION = re.compile(_SPEAKER_OPENING.replace("(?:\\d+\\.\\s*)?", "") + r"(\d+)\.\s")


def _slice_block(elem, a: int, b: int, new_id: str):
    """A copy of paragraph `elem` holding only characters [a, b) of its text (notes and
    inline elements included in the count), with id `new_id`."""
    def cut(node, a, b):
        out = Element(node.tag, dict(node.attrib))
        pos, last = 0, None

        def take(text):
            nonlocal pos
            text = text or ""
            piece = text[max(a - pos, 0):max(b - pos, 0)] if pos < b and pos + len(text) > a \
                else ""
            pos += len(text)
            return piece

        out.text = take(node.text)
        for child in node:
            length = len("".join(child.itertext()))
            if pos < b and pos + length > a:
                sub = cut(child, a - pos, b - pos)
                sub.tail = None
                out.append(sub)
                last = sub
            pos += length
            tail = take(child.tail)
            if last is None:
                out.text = (out.text or "") + tail
            else:
                last.tail = (last.tail or "") + tail
        return out
    piece = cut(elem, a, b)
    piece.set("id", new_id)
    piece.tail = elem.tail
    return piece


_NUMBER_ONLY = re.compile(r"^\s*(?:Chapter\.?\s*\d+\.?\s*—\s*)?(?:(?:\d+|[IVXLC]+)\.)?\s*$")
# Closing marks a quotation's last words stop short of.
_CLOSING_ONLY = re.compile(r"^[\s”’\"'.,;:!?)\]]+$")
# NPNF1-05: Augustine's lead-in that opens a paragraph before a quotation, or links two
# quotations of one speaker ("He says:", "And he adds the names of some women,—"), goes
# with the quotation, as "Faustus said:" does; a sentence of his own does not.
_LEAD_IN_FILES = frozenset({"npnf105.xml"})
# A lead-in names the speaking or writing; "Observe, indeed, how cautiously he expresses
# himself:" is Augustine's remark on it and stays his.
_SAYING = re.compile(r"\b(?:say|says|said|saying|writes|writing|declare|declares|stated|"
                     r"remark|adds|enumerates|words)\b")
_LEAD_IN_MAX = 60
# Lead-ins that are Augustine's remark on the words, though they name the saying: "Well,
# but what does he mean when he says:" (Nature and Grace 38), "they conceal themselves,
# saying" (Against Two Letters IV.2).
_NOT_LEAD_INS = frozenset({"xii.xxxviii-p2", "xviii.vi.ii-p8"})


def _note_spans(p) -> list[tuple[int, int]]:
    """Where each note of paragraph `p` lies in its text (`itertext`, notes included)."""
    spans, pos = [], 0

    def walk(node):
        nonlocal pos
        pos += len(node.text or "")
        for child in node:
            if child.tag == "note":
                length = len("".join(child.itertext()))
                spans.append((pos, pos + length))
                pos += length
            else:
                walk(child)
            pos += len(child.tail or "")
    walk(p)
    return spans


def _split_quotations(filename, root, parent_map) -> None:
    """Cut the volume's `_QUOTATIONS` out of their paragraphs, in place, and record the
    pieces in `_QUOTED_IDS`."""
    _QUOTED_IDS.clear()
    blocks = {e.get("id"): e for e in root.iter("p") if e.get("id")}
    by_paragraph: dict[str, list] = {}
    for pid, first, last, speaker, short in _QUOTATIONS.get(filename, ()):
        by_paragraph.setdefault(pid, []).append((first, last, (speaker, short)))
    for pid, quotes in by_paragraph.items():
        p = blocks[pid]
        text = "".join(p.itertext())
        spans, at = [], 0
        for first, last, who in quotes:
            m1 = re.compile(r"\s+".join(map(re.escape, first.split()))).search(text, at)
            m2 = m1 and re.compile(r"\s+".join(map(re.escape, last.split()))).search(
                text, m1.end())
            if not (m1 and m2):
                raise ValueError(f"{pid}: the quotation {first!r} … {last!r} is not printed")
            end = m2.end()
            # A question mark printed after the closing quotation mark closes Augustine's
            # question about it; it goes with the quotation, not alone into the next piece.
            if text[end:end + 1] in ("?", "!"):
                end += 1
            # A note called right after the quotation annotates it: it goes with it.
            for start, stop in _note_spans(p):
                if start >= end and not text[end:start].strip():
                    end = stop
            start = m1.start()
            # A quotation that opens its paragraph after the section number only takes
            # the number with it ("36. \"And where,\" he says, …"), as the label shows.
            if _NUMBER_ONLY.match(text[at:start]):
                start = at
            spans.append((start, end, who))
            at = end
        # Closing marks left after a quotation's last words go with it.
        for k, (a, b, who) in enumerate(spans):
            stop = spans[k + 1][0] if k + 1 < len(spans) else len(text)
            if b < stop and _CLOSING_ONLY.match(text[b:stop]):
                spans[k] = (a, stop, who)
        if filename in _LEAD_IN_FILES and pid not in _NOT_LEAD_INS:
            joined = []
            for a, b, who in spans:
                before = joined[-1][1] if joined else 0
                gap = text[before:a]
                # Not a sentence of his own ("Mark also what follows."), which stays his.
                if gap.strip() and len(gap.strip()) <= _LEAD_IN_MAX \
                        and _SAYING.search(gap) \
                        and not gap.strip().endswith((".", "?", "!")) and (
                        not joined or joined[-1][2] == who):
                    if joined:
                        joined[-1] = (joined[-1][0], b, who)
                        continue
                    a = before
                joined.append((a, b, who))
            spans = joined
        bounds = sorted({0, len(text)} | {x for a, b, _ in spans for x in (a, b)})
        pieces = [(x, y) for x, y in zip(bounds, bounds[1:]) if text[x:y].strip()]
        parent = parent_map[p]
        where = list(parent).index(p)
        parent.remove(p)
        for k, (x, y) in enumerate(pieces):
            piece = _slice_block(p, x, y, pid if k == 0 else pid + "bcdefghijklmn"[k - 1])
            # A piece opens without the space between it and the piece before.
            if piece.text:
                piece.text = piece.text.lstrip()
            parent.insert(where + k, piece)
            parent_map[piece] = parent
            who = next((w for a, b, w in spans if (a, b) == (x, y)), None)
            if who is not None:
                _QUOTED_IDS[piece.get("id")] = who


def _speakers_of(filename, div_id):
    speakers = {"npnf104.xml": _NPNF104_SPEAKERS, "npnf105.xml": _NPNF105_SPEAKERS,
                "npnf106.xml": {"vii.xcii": (None, None, None, False)}}
    if filename not in speakers:
        return None
    return next((v for k, v in speakers[filename].items()
                 if div_id == k or div_id.startswith(k + ".")), None)


def _ascii_ae(name: str) -> str:
    return name.replace("æ", "ae").replace("Æ", "Ae")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z]+", "-", unicodedata.normalize("NFKD", name.lower())
                  .encode("ascii", "ignore").decode()).strip("-")


def _speaker_runs(filename, elem, head, parent_map):
    """`elem` split where the speaker changes: (chapter div, speaker or None for
    Augustine's own text, the label's suffix). The first part is `elem` itself, holding
    its head lines; later parts are divs of their own, `<elem id>/from-<paragraph>`."""
    pattern, name, short, runs_on = _speakers_of(filename, elem.get("id"))
    blocks = direct_blocks(elem)
    cut = {id(b) for b in head.lines + head.notes} | {id(b) for b, _ in head.cut}
    runs: list[list] = []                   # [speaker, short name, [blocks]]
    current = None
    for b in blocks:
        t = _text(b)
        if id(b) in cut or not t:
            if runs:
                runs[-1][2].append(b)
            continue
        quoted = _QUOTED_IDS.get(b.get("id"))
        m = pattern.match(t) if pattern is not None and quoted is None else None
        if quoted is not None and current is not None and current[0] == quoted[0] \
                and _QUOTED_IDS.get(current[2][-1].get("id")) == quoted:
            # A quotation going on into the next paragraph (§25's verse) stays one part.
            current[2].append(b)
        elif quoted is not None or m:
            who, short_name = quoted or (name or _ascii_ae(m.group("who")), None)
            current = [who, short_name or short or who, [b]]
            runs.append(current)
        elif current is not None and current[0] is not None and runs_on \
                and not _AUGUSTINE_SPEAKS.match(t):
            current[2].append(b)
        elif current is not None and current[0] is None:
            current[2].append(b)
        else:
            current = [None, None, [b]]
            runs.append(current)
    if not runs:
        return [(elem, None, "")]
    # Head lines before the first run stay with it, in `elem`.
    out, last, seen = [], None, {}
    for k, (who, short_name, run) in enumerate(runs):
        first = next(b for b in run if _text(b) and id(b) not in cut)
        m = _SECTION.match(_text(first))
        if k == 0:
            part = elem
            suffix = f" · {short_name}" if who else ""
        else:
            part = Element(elem.tag, {"id": f"{elem.get('id')}/from-"
                                            f"{first.get('id').rsplit('-', 1)[1]}",
                                      "title": elem.get("title") or ""})
            for b in run:
                elem.remove(b)
                part.append(b)
            parent_map[part] = parent_map.get(elem)
            _PART_DIVS.add(part.get("id"))
            where = f", section {m.group(1)}" if m else \
                (f", after section {last}" if last else ", continued")
            # Pieces cut from one paragraph share their place: numbered, so every
            # reference stays unique ("after section 64 (2)").
            seen[where] = seen.get(where, 0) + 1
            if seen[where] > 1:
                where += f" ({seen[where]})"
            suffix = where + (f" · {short_name}" if who else "")
        for b in run:
            n = _SECTION.match(_text(b) or "")
            if n:
                last = n.group(1)
        out.append((part, who, suffix))
    return out


def _athanasius_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-04, as `ingest.npnf204.prepare` worked it out."""
    h = npnf204.HEADS[elem.get("id")]
    cut = [(b, "rule-a-quotation") for b in direct_blocks(elem) if b.get("id") in npnf204.CUT]
    return _Head(h.number, h.title, list(h.lines), list(h.notes), list(h.epigraphs),
                 list(h.headings), list(h.summaries), cut)


def _nyssa_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-05 (`ingest.npnf205`)."""
    h = npnf205.head(elem, parent_map)
    return _Head(h.number, h.title, list(h.lines), list(h.notes))


def _hilary_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-09 (`ingest.npnf209`)."""
    h = npnf209.head(elem)
    cut = [(b, "rule-a-quotation") for b in direct_blocks(elem) if b.get("id") in npnf209.CUT]
    return _Head(h.number, h.title, list(h.lines), list(h.notes), headings=list(h.headings),
                 cut=cut)


def _cassian_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-11 (`ingest.npnf211.head`)."""
    h = npnf211.head(elem, parent_map)
    return _Head(h.number, h.title, list(h.lines), list(h.notes))


def _jerome_head(filename, elem, parent_map=None) -> _Head:
    """A chapter's head in NPNF2-06: a treatise's chapter as `ingest.npnf206.prepare` cut
    it, or a letter."""
    h = npnf206.HEADS.get(elem.get("id")) or (
        npnf206.preface_head(elem) if elem.get("id") in npnf206.PREFACES
        else npnf206.letter_head(elem))
    return _Head(h.number, h.title, list(h.lines), list(h.notes))


_HEADS = {"cassian": _cassian_head, "nyssa": _nyssa_head, "hilary": _hilary_head, "jerome": _jerome_head, "ephrem": _ephrem_head, "athanasius": _athanasius_head, "basil": _basil_head, "lectures": _lecture_head, "orations": _oration_head,
          "letters207": _letter207_head, "ambrose": _ambrose_head, "leo": _leo_head,
          "pastoral": _pastoral_head, "register": _register_head,
          "chrysostom": _chrysostom_head, "dionysius": _dionysius_head, "anf09": _anf09_head, "anf03": _anf03_head, "bede": _bede_head, "irenaeus": _irenaeus_head, "npnf203": _npnf203_head, "npnf202": _npnf202_head,
          "homilies": _homily_head, "augustine-letters": _augustine_letter_head,
          "augustine-treatise": _augustine_treatise_head,
          "augustine-sermons": _augustine_sermon_head,
          "augustine-psalms": _augustine_psalm_head}


def _letter_part(filename, letter, parent_map):
    """The part of `letter` another writer wrote, or another version of it
    (`_LETTER_PARTS`), moved out of it into a chapter div of its own, `<letter>/<n>`, or
    None."""
    part = _LETTER_PARTS.get((filename, letter.get("id")))
    if part is None:
        return None
    first, label = part
    blocks = direct_blocks(letter)
    ids = [b.get("id") for b in blocks]
    if first not in ids:
        raise ValueError(f"{letter.get('id')}: {first} is not one of its paragraphs")
    n = label.split()[-1]
    chapter = Element(letter.tag, {"id": f"{letter.get('id')}/{n}", "title": label})
    for b in blocks[ids.index(first):]:
        letter.remove(b)
        chapter.append(b)
    parent_map[chapter] = parent_map.get(letter)
    _PART_DIVS.add(chapter.get("id"))
    return chapter, label


# The volumes whose quoted writers are cut into works of their own, by head style: the
# module whose `prepare` cut them (`PARTS`, `CONTINUES`, `HEADS`).
_QUOTING = {"jerome": npnf206, "cassian": npnf211}


def _npnf_document(filename, w: NpnfWork, work, parent_map):
    editor = _NpnfEditor(filename, _source_key(filename, work), parent_map, w.skip, w.style)
    groups = dict(w.groups)
    chapters, works = [], []
    group = None
    # NPNF2-04: the work each letter's own text belongs to, by the letter's div, as (work
    # key, label, number), when a document by another writer opens the letter's div.
    letter_works: dict[str, tuple[str, str, str]] = {}
    # The work of each letter number given so far, for NPNF2-04's fragments.
    letter_keys: dict[str, str] = {}
    items = list(iter_chapters(work, parent_map, editor.skip, front_matter=lambda title: False))
    divs = {e.get("id"): e for e in work.iter() if e.get("id")}
    quotes = [q for q in kept_quotes(filename) if q.div in divs]
    editor.quotes = {q.anchor: q for q in quotes}
    order = {e.get("id"): k for k, e in enumerate(work.iter()) if e.get("id")}
    if w.style in ("athanasius", "nyssa", "npnf203", "irenaeus") and any(c.tag in ("p", "verse")
                                                            for c in work):
        # NPNF2-04, NPNF2-05 and NPNF2-03 print some works as one div: its own text is the
        # first chapter.
        items.insert(0, (None, work))
    pending = sorted(quotes, key=lambda q: order[q.div])
    for _, elem in items:
        # A kept quotation stands in its editor's div's place, before the chapters after it.
        while pending and order[pending[0].div] < order.get(elem.get("id"), -1):
            quote = pending.pop(0)
            chapters.append(_quote_chapter(quote, divs[quote.div], parent_map))
        head = _HEADS[w.style](filename, elem, parent_map)
        title = _clip(head.title)
        # The work's own headings stay in the text, marked (#452): Cyril's reading as an
        # epigraph, his headings inside a lecture at their level.
        marks = tuple([(b.get("id"), None, False) for b in head.epigraphs]
                      + [(b.get("id"), level, False) for b, level in head.headings])
        if elem.get("id") in groups:
            group = groups[elem.get("id")]
            works.append(Work(work_key=group[0], ordinal=len(works) + 1, title=group[1],
                              author=_GROUP_AUTHORS.get(group[0], w.author)))
        eid = elem.get("id")
        if w.style == "nyssa" and eid in npnf205.PARTS:
            # A run of another writer's words Gregory quotes: a work of its own (D6),
            # labelled with the section it stands in.
            q = npnf205.PARTS[eid]
            works.append(Work(work_key=eid, ordinal=len(works) + 1, title=q.title,
                              author=q.writer))
            chapters.append((None, elem, ChapterPlan(
                label=_clip(q.title), work_key=eid, work_label=head.number,
                any_length=True, headings=marks)))
            continue
        quoting = _QUOTING.get(w.style)
        if quoting is not None and eid in quoting.PARTS:
            # A run of another writer's words the work quotes: a work of its own (D6).
            q = quoting.PARTS[eid]
            works.append(Work(work_key=eid, ordinal=len(works) + 1, title=q.title,
                              author=q.writer))
            origin = quoting.HEADS[quoting.CONTINUES[eid]]
            chapters.append((None, elem, ChapterPlan(
                label=_clip(q.title), work_key=eid, work_label=origin.number,
                any_length=True, headings=marks)))
            continue
        if quoting is not None and eid in quoting.CONTINUES:
            # The author's text resuming after it: the letter's work, or the chapter again.
            if w.letters:
                chapters.append((None, elem, ChapterPlan(
                    label=title, work_key=quoting.CONTINUES[eid], work_label=head.number,
                    any_length=True, headings=marks)))
            else:
                chapters.append((None, elem, ChapterPlan(
                    label=f"{head.number}. {title}" if title else head.number,
                    any_length=True, headings=marks)))
            continue
        if w.style == "hilary" and eid in npnf209.PARTS:
            # A document by another writer Hilary quotes: a work of its own (D6), labelled
            # with the section it stands in.
            q, run = npnf209.PARTS[eid], npnf209.RUNS[eid]
            if run == eid:
                works.append(Work(work_key=eid, ordinal=len(works) + 1, title=q.title,
                                  author=q.writer, year=q.year, date_display=q.date,
                                  notes=q.note))
            chapters.append((None, elem, ChapterPlan(
                label=_clip(q.title), work_key=run,
                work_label=npnf209.HEADS[npnf209.CONTINUES[eid]].number,
                any_length=True, headings=marks)))
            continue
        if (history := _HISTORY_QUOTES.get(w.style)) and eid in history.PARTS:
            # A document the history quotes (NPNF2-02, and Theodoret in NPNF2-03): a work
            # of its own (D6), labelled with the chapter it stands in.
            q = history.PARTS[eid]
            works.append(Work(work_key=eid, ordinal=len(works) + 1, title=q.title,
                              author=q.writer, notes=q.note))
            chapters.append((None, elem, ChapterPlan(
                label=_clip(q.title), work_key=eid, work_label=head.number,
                any_length=True, headings=marks)))
            continue
        if w.style == "athanasius" and eid in npnf204.PARTS:
            # A document by another writer the work quotes: a work of its own (D6).
            doc = npnf204.PARTS[eid]
            year, shown = npnf204.date_of(eid) or (None, None)
            works.append(Work(work_key=eid, ordinal=len(works) + 1, title=doc.title,
                              author=doc.writer, year=year, date_display=shown))
            # Inside a letter (Jovian's to Athanasius, a passage of the Life of Pachomius
            # over a letter to Orsisius), the label names the letter it stands in.
            letter = npnf204.HEADS[npnf204.CONTINUES.get(eid, eid)].letter if w.letters \
                else None
            chapters.append((None, elem, ChapterPlan(
                label=_clip(doc.title), work_key=eid,
                work_label=letter[0] if letter else doc.section,
                any_length=True, headings=marks)))
            continue
        if w.style == "athanasius" and w.letters and eid in npnf204.CONTINUES:
            # The letter's own text after a document inside it: the letter's work.
            letter = npnf204.CONTINUES[eid]
            if letter not in letter_works:
                number, own = npnf204.HEADS[letter].letter
                works.append(Work(work_key=eid, ordinal=len(works) + 1, title=number,
                                  author=w.author))
                letter_works[letter] = (eid, _clip(own) or number, number)
            key, label, number = letter_works[letter]
            chapters.append((None, elem, ChapterPlan(
                label=label, work_key=key, work_label=number if label != number else None,
                any_length=True, headings=marks)))
            continue
        if w.style == "athanasius" and w.letters:
            letter_works[eid] = (eid, title or head.number, head.number)
        if w.works and _speakers_of(filename, eid):
            # A sermon that quotes an opponent at length (NPNF1-06's Sermon XC): his words
            # are a work of their own inside it.
            works.append(Work(work_key=eid, ordinal=len(works) + 1, title=head.number,
                              author=w.author))
            for part, speaker, suffix in _speaker_runs(filename, elem, head, parent_map):
                key = eid
                if speaker is not None:
                    key = f"{w.div}/{_slug(speaker)}"
                    if key not in {wk.work_key for wk in works}:
                        works.append(Work(work_key=key, ordinal=len(works) + 1,
                                          title=speaker, author=speaker))
                chapters.append((None, part, ChapterPlan(
                    label=(title or head.number) + suffix, work_key=key,
                    work_label=head.number if title else None, any_length=True,
                    headings=marks if part is elem else ())))
            continue
        if w.works:
            works.append(Work(work_key=elem.get("id"), ordinal=len(works) + 1,
                              title=head.number,
                              author=_NPNF_SENDERS.get((filename, elem.get("id")),
                                                       w.author)))
            # A piece with no title of its own (the Homilies on the Statues) is labelled
            # by its number alone.
            chapters.append((None, elem, ChapterPlan(
                label=title or head.number, work_key=elem.get("id"),
                work_label=head.number if title else None, headings=marks)))
            continue
        if not w.letters and w.style == "augustine-treatise" and _speakers_of(filename, eid):
            label = f"{head.number}. {title}" if head.number and title \
                else head.number or title
            # A book's div that opens straight into Augustine's letter (NPNF1-05's Merits
            # III, the Soul II) is labelled by its book alone, not "Book III · Book III".
            prefix = group[1] if group and group[1] != label else None
            for part, speaker, suffix in _speaker_runs(filename, elem, head, parent_map):
                key = group[0] if group else None
                if speaker is not None:
                    key = f"{w.div}/{_slug(speaker)}"
                    if key not in {wk.work_key for wk in works}:
                        works.append(Work(work_key=key, ordinal=len(works) + 1,
                                          title=speaker, author=speaker))
                chapters.append((None, part, ChapterPlan(
                    label=label + suffix, work_key=key, work_label=prefix, any_length=True,
                    headings=marks if part is elem else ())))
            continue
        if not w.letters:
            label = f"{head.number}. {title}" if head.number and title \
                else head.number or title
            # NPNF2-04's Discourses name their Discourse in the label, as a book does.
            prefix = group[1] if group and w.style in ("athanasius", "augustine-treatise") \
                else None
            # NPNF2-04 keeps a short chapter: Athanasius's line between two documents he
            # quotes ("Thus wrote the Council of Rome by Julius…") is his text. So is a
            # historian's line after one in NPNF2-02 ("Such was the emperor's letter.").
            chapters.append((None, elem, ChapterPlan(
                label=label, work_key=group[0] if group else None, work_label=prefix,
                any_length=w.style == "athanasius"
                or (w.style in _HISTORY_QUOTES and eid in _HISTORY_QUOTES[w.style].CONTINUES),
                headings=marks)))
            continue
        number = head.number
        part = _letter_part(filename, elem, parent_map)
        key = elem.get("id")
        if w.style == "athanasius" and number in letter_keys:
            # NPNF2-04's "Another Fragment." of the Festal Letter before it: the same letter.
            key = letter_keys[number]
        else:
            works.append(Work(work_key=key, ordinal=len(works) + 1, title=number,
                              author=_NPNF_SENDERS.get((filename, elem.get("id")), w.author)))
            letter_keys[number] = key
        # A piece with no address (Ambrose's Sermon against Auxentius) is labelled by its
        # title alone.
        chapters.append((None, elem, ChapterPlan(label=title or number, work_key=key,
                                                 work_label=number if title else None,
                                                 any_length=True,
                                                 headings=marks)))
        if part is not None:
            div, label = part
            works.append(Work(work_key=div.get("id"), ordinal=len(works) + 1,
                              title=f"{number}, {label}", author=w.author))
            chapters.append((None, div, ChapterPlan(
                label=label if (filename, elem.get("id")) in _ADDRESSED_PARTS
                else f"{title}: {label}", work_key=div.get("id"), work_label=number,
                any_length=True, headings=tuple(
                    (b.get("id"), _PART_HEADINGS[b.get("id")], False)
                    for b in direct_blocks(div) if b.get("id") in _PART_HEADINGS))))
    chapters += [_quote_chapter(q, divs[q.div], parent_map) for q in pending]
    return _make_doc(filename, w.author, w.title, chapters, work=work, editor=editor,
                     works=works)


# A work's own line the volume prints inside an editor's div that is skipped, moved to
# the front of the chapter it heads: Lowliness of Mind's transmitted title stands in
# NPNF1-09's introduction div, after the head lines and before Stephens's introduction.
_NPNF_CARRIED = {"npnf109.xml": (("viii.ii-p4", "viii.iii"),),
                 # Augustine's salutation opening Against Petilian I, printed in the
                 # book's div under the editor's summary.
                 "npnf104.xml": (("v.v.iii-p3", "v.v.iii.i"),)}


# NPNF1-11's editors print their notes inline in parentheses: readings of the editions and
# manuscripts ("Edd. τούτους", "3 mss. omit…"), cross-references ("supra, p. 83, note
# 4."), the Authorized Version's wording ("A.V. duty") and citations of other authors.
# They go under rule G, by an explicit list reviewed note by note (`npnf111_notes.json`;
# Carter, 3 Dec 2026), each keeping the translator's gloss, reference or Greek word it
# begins with, if any ("(i.e. sacraments, see p. 225, note 3)" becomes "(i.e.
# sacraments)"). The translators' own glosses ("i.e. of Baptism", "or Author") stay.
_LISTED_NOTES_FILES = {"npnf111.xml": "npnf111_notes.json", "npnf112.xml": "npnf112_notes.json",
                       "npnf113.xml": "npnf113_notes.json", "npnf114.xml": "npnf114_notes.json"}
# Volumes that print the Benedictine section numbers in brackets ("[2.] And…"), read as
# the other volumes print them ("2. And…").
_BRACKETED_SECTIONS = frozenset({"npnf112.xml", "npnf114.xml",
                                 # The Commonitory's sections, "[1.]" to "[87.]".
                                 "npnf211.xml"})
_BRACKETED_SECTION = re.compile(r"\[(\d+)\.?\]")
# NPNF1-05's Benedictine chapter numbers inside the text, with the space after them.
_NPNF105_INLINE_CHAPTER = re.compile(r"(?:(?<=\s)|^)\[[IVXLC]+\.(?: [Aa]nd [IVXLC]+\.)?\]\s*")
# The Oxford translators of the homilies on Acts mark with letters, "(a)" to "(p)", the
# order in which the misplaced parts lie in the manuscripts, and label the recapitulation
# of the reading ("(Recapitulation.)", "(Recapitulation of v. 22–31)"), their own words
# by their preface; both go (rule G), in the Acts divs (`vi.`).
_ORDER_MARKED = {"npnf111.xml": "vi."}
_ORDER_MARK = re.compile(r"\((?:[a-p]|Recapitulation[^()]*)\)")
_RECAP_REFERENCE = re.compile(r"\((Recapitulation(?: of|,|\.)? )(?=[iv]*\.? ?\d)")


def _cut_order_marks(text: str) -> tuple[str, list[str], list[tuple[int, int]]]:
    pieces, removed, cuts, last = [], [], [], 0
    for m in _ORDER_MARK.finditer(text):
        start, end = m.span()
        reference = _RECAP_REFERENCE.match(m.group(0))
        if reference:
            # "(Recapitulation, v. 4–6.)": the label goes, the reference stays, "(v. 4–6.)".
            cut_end = start + reference.end(1)
            pieces.append(text[last:start + 1])
            last = cut_end
            removed.append(reference.group(1).strip(" ,.("))
            cuts.append((start + 1, cut_end))
            continue
        # One space goes with the mark, from whichever side has it; where the source
        # runs the mark into the next word ("then (c)if"), the space before stays.
        if start > last and text[start - 1] == " " and (end == len(text) or text[end] == " "):
            start -= 1
        elif end < len(text) and text[end] == " ":
            end += 1
        pieces.append(text[last:start])
        last = end
        removed.append(m.group(0)[1:-1])
        cuts.append((start, end))
    pieces.append(text[last:])
    return "".join(pieces), removed, cuts


def _listed_notes() -> dict:
    """{(file, paragraph): [(printed, kept), …]} from each volume's list."""
    out: dict = {}
    for filename, name in _LISTED_NOTES_FILES.items():
        with open(os.path.join(os.path.dirname(__file__), name), encoding="utf-8") as f:
            for n in json.load(f)["notes"]:
                out.setdefault((filename, n["paragraph"]), []).append((n["printed"], n["kept"]))
    return out


_LISTED_NOTES = _listed_notes()
_LISTED_USED: set[tuple[str, str]] = set()


def _cut_listed(text: str, entries, used: set,
                paragraph: str = "") -> tuple[str, list[str], list[tuple[int, int]]]:
    """`text` with each listed note (`printed`) replaced by what stays of it (`kept`, ""
    or part of the note: the gloss, reference or Greek word it begins with, or a Scripture
    reference without the editor's "see"); the words each drops, and the ranges of `text`
    replaced. A note may hold invisible note marks; `printed` is matched without them.
    Raises unless each is printed once. Each entry used goes into `used`, as
    (paragraph, printed)."""
    spans = []
    for printed, kept in entries:
        pattern = "\u2063?".join(re.escape(c) for c in printed)
        found = list(re.finditer(pattern, text))
        if len(found) != 1:
            raise ValueError(f"{printed!r} is printed {len(found)} times, not once")
        spans.append((found[0].start(), found[0].end(), kept))
        used.add((paragraph, printed))
    pieces, removed, cuts, last = [], [], [], 0
    for start, end, kept in sorted(spans):
        pieces += [text[last:start], kept]
        last = end
        dropped = list(_words_of(text[start:end].replace("\u2063", "")))
        for w in _words_of(kept):
            dropped.remove(w)
        removed.append(" ".join(dropped))
        cuts.append((start, end))
    pieces.append(text[last:])
    return "".join(pieces), removed, cuts


def _words_of(text: str) -> list[str]:
    return re.findall(r"\w+", text)


# Volumes whose transcription dropped the space before an opening quotation mark.
_LOST_QUOTE_SPACE_FILES = frozenset({"npnf106.xml", "npnf107.xml"})
_LOST_QUOTE_SPACE = re.compile(r"([,;:!?])\u201c(?=[A-Za-z])")
# NPNF1-08 prints the space after the mark instead ("For Peter saith,\u201c We too have").
_MISPLACED_QUOTE_SPACE_FILES = frozenset({"npnf108.xml"})
_MISPLACED_QUOTE_SPACE = re.compile(r"([^\s\u2014])\u201c (?=[A-Za-z])")
_MISPLACED_QUOTE_AFTER_DASH = re.compile(r"\u2014\u201c (?=[A-Za-z])")
# Volumes whose transcription dropped the space a footnote stood before ("require<note>…
# </note>the aid", "redemption,”<note>…</note>and adoption"): NPNF1-10, in about 1,400
# places.
_LOST_QUOTE_SPACE = re.compile(r"([,;:!?])\u201c(?=[A-Za-z])")
_SPACED_SUBTREES = {"npnf213.xml": ("iii",)}
_SPACED_NOTES = frozenset({"npnf101.xml", "npnf104.xml", "npnf105.xml", "npnf106.xml", "npnf107.xml", "npnf110.xml", "npnf111.xml", "npnf113.xml",
                           "npnf206.xml", "npnf209.xml"})
# A space goes back between a word, a closing quotation mark or parenthesis, or clause
# punctuation before the note and a word, an opening quotation mark or a parenthesis after
# it; a note before a closing mark (")", "”", ";", a dash) stays against it, as printed.
_GLUED_COUNT = re.compile(r"([^\W\d_])(\d+ ?mss?\.)")
_COUNT_START = re.compile(r"\d+ ?mss?\.")
_COUNT_ALONE = re.compile(r"\d+ ?$")


def _count_starts(element, following) -> bool:
    """Whether the element's tail opens with a manuscript count, its "mss." in the tail
    or in the next element ("ἄλλοι</span>2 <span>mss.</span>")."""
    if _COUNT_START.match(element.tail):
        return True
    return bool(_COUNT_ALONE.match(element.tail) and following is not None
                and "".join(following.itertext()).startswith("ms"))


_NOTE_BEFORE = ",;:.?!)\u201d\u2019"
_NOTE_AFTER = "\u201c\u2018("


# NPNF1-08, Coxe's condensation of the Expositions: where he cut Augustine's text, his
# notes quote some of it. Augustine's Preface to Psalm CXIX (Lat. CXVIII) and the openings
# of three sermons stay as his (1.8b's rule; Carter, 7 Dec 2026, Decision log "Coxe's notes
# in the Expositions on the Psalms"): each note's paragraph, without the editor's lead-in
# and "—C.]", becomes the Preface's own div at the head of Psalm CXIX, or the first
# paragraph of its psalm. Other notes go, as footnotes do. (note paragraph, the editor's
# words before Augustine's, his after them, the Preface's div or None, and the stop the
# sentence takes back where Coxe printed it inside his reference: "veil” [2 Cor. iii. 6.]".)
_PSALM_NOTE_QUOTES = (
    ("ii.CXIX.i-p2", " Lat. CXVIII. [The author says: \u201cPreface.\u2014", "\u201d\u2014C.]",
     "ii.CXIX", ""),
    ("ii.XLVI-p2", " Lat. XLV. [In his exordium the Saint recurs to his favourite idea as follows: "
     "\u201c", "\u201d [2 Cor. iii. 6.]\u2014C.]", None, "."),
    ("ii.LXXXI-p2", " Lat. LXXX. A Sermon to the people of Carthage. [He makes this preface: \u201c",
     "\u201d\u2014C.]", None, ""),
    ("ii.CXXXIX-p2", " Lat. CXXXVIII. Sermon to the people. [The author says: \u201c",
     "\u201d\u2014C.]", None, ""))


_PSALM_NOTE_REFERENCE = re.compile(r"\s*\[[^\[\]]*\d[^\[\]]*\]")
# A footnote's number printed outside its note ("the XIVth[4899]", Psalm CVIII).
_PSALM_STRAY_CALLER = re.compile(r"\[\d+\]")


def _npnf108_repairs(root) -> None:
    parents = {c: p for p in root.iter() for c in p}
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    for pid, opening, closing, preface_div, stop in _PSALM_NOTE_QUOTES:
        p = ids.get(pid)
        if p is None or parents[p].tag != "note":
            continue                            # already lifted
        text = "".join(p.itertext())
        if not text.startswith(opening) or not text.rstrip().endswith(closing):
            raise ValueError(f"{pid}: Augustine's words are not printed as expected")
        lifted = Element("p", {"id": pid})
        # Coxe's bracketed Scripture references inside the quotation ("[Matt. xxvii. 33]")
        # are his, as the one after it is.
        lifted.text = _PSALM_NOTE_REFERENCE.sub(
            "", text[len(opening):len(text.rstrip()) - len(closing)]) + stop
        note = parents[p]
        holder = parents[note]
        kids = list(holder)
        k = kids.index(note)
        if note.tail:
            if k:
                kids[k - 1].tail = (kids[k - 1].tail or "") + note.tail
            else:
                holder.text = (holder.text or "") + note.tail
        holder.remove(note)
        if preface_div is not None:
            div = Element("div3", {"id": f"{preface_div}.preface", "title": "Preface"})
            div.append(lifted)
            ids[preface_div].insert(0, div)
        else:
            # The psalm's own first paragraph, before the first it prints.
            line = holder
            while parents[line].tag == "p" or parents[line].tag == "span":
                line = parents[line]
            psalm = parents[line]
            blocks = list(psalm)
            first = next(k for k, b in enumerate(blocks) if b.tag == "p"
                         and _psalm_body_block(b))
            psalm.insert(first, lifted)
    for sup in root.iter("sup"):
        if sup.text and _PSALM_STRAY_CALLER.search(sup.text):
            sup.text = _PSALM_STRAY_CALLER.sub("", sup.text)
    psalm, start, prayer_id = _PSALM_PRAYER
    if prayer_id not in ids and start in ids:
        div = ids[psalm]
        blocks = list(div)
        at = blocks.index(ids[start])
        prayer = Element("div2", {"id": prayer_id, "title": "Prayer of St. Augustin"})
        for b in blocks[at:]:
            div.remove(b)
            prayer.append(b)
        outer = parents[div]
        outer.insert(list(outer).index(div) + 1, prayer)


def space_notes(filename, root) -> None:
    """Put back the space a footnote stands in for where a volume's transcription lost it
    (`_NOTE_BEFORE`, `_NOTE_AFTER`), so stripping the note does not run the words
    together, and the space before a manuscript count run into the word before it
    ("ἄλλοι2 mss."). Only for `_SPACED_NOTES`.

    Also lifts Augustine's words out of the NPNF1-08 notes that print them, and gives his
    closing prayer a div of its own (`_npnf108_repairs`), since the checks read the volume
    through this too."""
    if filename == "npnf108.xml":
        _npnf108_repairs(root)
    if filename in _SPACED_SUBTREES:
        # Only some works of the volume (NPNF2-13's Ephrem and Aphrahat; Gregory's letters
        # in it keep their text as built).
        for sub in [e for e in root.iter() if e.get("id") in _SPACED_SUBTREES[filename]]:
            _space_notes_in(sub)
        return
    if filename not in _SPACED_NOTES:
        return
    _space_notes_in(root)


def _space_notes_in(root) -> None:
    for element in root.iter():
        for attr in ("text", "tail"):
            value = getattr(element, attr)
            if value and _GLUED_COUNT.search(value):
                setattr(element, attr, _GLUED_COUNT.sub(r"\1 \2", value))
    for parent in root.iter():
        children = list(parent)
        for k, element in enumerate(children):
            following = children[k + 1] if k + 1 < len(children) else None
            if (element.tail and _count_starts(element, following)
                    and "".join(element.itertext())[-1:].isalpha()):
                element.tail = " " + element.tail
    for parent in root.iter():
        children = list(parent)
        before = parent.text or ""
        for k, child in enumerate(children):
            if child.tag == "note":
                # The text on either side, inside a neighbouring element if need be
                # ("…and gave</i><note>…</note><i>it to the disciples").
                after = child.tail or ("".join(children[k + 1].itertext())
                                       if k + 1 < len(children) else "")
                last, first = before[-1:], after[:1]
                if ((last.isalpha() or (last and last in _NOTE_BEFORE))
                        and (first.isalpha() or (first and first in _NOTE_AFTER))):
                    child.tail = " " + (child.tail or "")
                before = child.tail or before
            else:
                before = child.tail or "".join(child.itertext()) or before


def _npnf_documents(filename, root, parent_map) -> list[Document]:
    space_notes(filename, root)
    if filename == "npnf108.xml":
        # The repairs moved paragraphs and made divs: the map must follow them.
        parent_map.clear()
        parent_map.update({c: p for p in root.iter() for c in p})
    resolve_ibid(filename, root)
    if filename == "npnf105.xml":
        # The first word of a treatise, set in its own style, run into the next word
        # ("<span>However</span>absorbing", On the Merits I.1).
        for e in root.iter("span"):
            if e.get("class") == "c16" and len((e.text or "").strip()) > 1 \
                    and (e.text or "").strip().isalpha() and (e.tail or "")[:1].islower():
                e.tail = " " + e.tail
    if filename == "npnf106.xml":
        # The space the transcription lost after an exclamation (Harmony I.23, "upon the
        # earth!and let them").
        for e in root.iter("p"):
            if e.get("id") == "vi.iv.xxiii-p23" and e.text and "earth!and" in e.text:
                e.text = e.text.replace("earth!and", "earth! and")
    if filename in _LOST_QUOTE_SPACE_FILES:
        # The space lost before an opening quotation mark (NPNF1-06: "the clause,\u201cas was
        # supposed", nine places, seven of them in sermon titles: "Matt. xv. 21,\u201cJesus
        # went out"; NPNF1-07: "says he,\u201cwe be beside").
        for e in root.iter():
            for attr in ("text", "tail"):
                value = getattr(e, attr)
                if value and "\u201c" in value:
                    setattr(e, attr, _LOST_QUOTE_SPACE.sub(r"\1 " + "\u201c", value))
    if filename in _MISPLACED_QUOTE_SPACE_FILES:
        for e in root.iter():
            for attr in ("text", "tail"):
                value = getattr(e, attr)
                if value and "\u201c " in value:
                    value = _MISPLACED_QUOTE_SPACE.sub(r"\1 " + "\u201c", value)
                    setattr(e, attr, _MISPLACED_QUOTE_AFTER_DASH.sub("\u2014\u201c", value))
    if filename in _QUOTATIONS:
        _split_quotations(filename, root, parent_map)
    if filename == "npnf104.xml":
        # The space the transcription lost between a speaker's name, set in another style,
        # and "said" (Fortunatus's Acts: "<span>Fortunatus</span>said:"), and after an
        # italic question ("<i> wittingly?</i>so", Against Petilian III §36).
        for e in root.iter("i"):
            if (e.text or "").rstrip().endswith("?") and (e.tail or "")[:1].isalpha():
                e.tail = " " + e.tail
        for e in root.iter("span"):
            if (e.text or "").strip() in ("Fortunatus", "Augustin") \
                    and (e.tail or "").startswith("said"):
                e.tail = " " + e.tail
    if filename == npnf204.FILE:
        npnf204.prepare(root, parent_map)
    if filename == npnf202.FILE:
        npnf202.prepare(root, parent_map)
    if filename == npnf203.FILE:
        npnf203.prepare(root, parent_map)
    if filename == npnf205.FILE:
        npnf205.prepare(root, parent_map)
    if filename == npnf206.FILE:
        npnf206.prepare(root, parent_map)
    if filename == npnf209.FILE:
        npnf209.prepare(root, parent_map)
    if filename == npnf110.FILE:
        # Homilies LIII, LIV, LVIII and LXXIX, whose openings CCEL lost (5.6a part 3).
        npnf110.prepare(root, parent_map)
    if filename == npnf211.FILE:
        npnf211.prepare(root, parent_map)
    if filename == irenaeus.FILE:
        irenaeus.prepare(root, parent_map)
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    listed = {(paragraph, printed) for (f, paragraph), entries in _LISTED_NOTES.items()
              if f == filename for printed, _ in entries}
    _LISTED_USED.difference_update(listed)
    for block, chapter in _NPNF_CARRIED.get(filename, ()):
        parent = parent_map[divs[block]]
        parent.remove(divs[block])
        divs[chapter].insert(0, divs[block])
        parent_map[divs[block]] = divs[chapter]
    documents = [d for w in NPNF_WORKS[filename]
                 if (d := _npnf_document(filename, w, divs[w.div], parent_map))]
    if listed - _LISTED_USED:
        raise ValueError(f"{filename}: listed notes never met (a wrong paragraph?): "
                         f"{sorted(listed - _LISTED_USED)[:5]}")
    if filename == npnf110.FILE:
        documents = [npnf110.label_scanned(d) for d in documents]
    return documents


# ------------------------------------------------------------------ NPNF Augustine (1.8b)

def _npnf_front_matter(title: str) -> bool:
    """Front matter, except a "Preface": in these volumes that is Augustine's own (City
    of God V to VII, On Christian Doctrine); the translators' are `Editor.skip`'s."""
    return _cf_skippable(title) and title.strip().rstrip(".").lower() != "preface"


class _AugustineEditor(Editor):
    """Rule G for an NPNF Augustine work, and the quotations of Augustine kept from the
    editors' matter it skips (`ingest.editorial_keep`)."""

    def __init__(self, source_file, source_key, parent_map, quotes):
        super().__init__(source_file, source_key, parent_map, book_text=True)
        self.quotes = {q.anchor: q for q in quotes}

    def chapter(self, elem, label):
        quote = self.quotes.get(elem.get("id"))
        return QuoteEdit(quote) if quote else super().chapter(elem, label)


def _quote_chapter(quote, div, parent_map):
    """A kept quotation as a chapter div of its own, `<div>/<slug>`, holding the
    paragraphs it spans."""
    blocks = direct_blocks(div)
    ids = [b.get("id") for b in blocks]
    chapter = Element("div4", {"id": quote.anchor, "title": quote.label})
    for b in blocks[ids.index(quote.first):ids.index(quote.last) + 1]:
        chapter.append(b)
    parent_map[chapter] = div
    quoted_in = (div.get("title") or "").strip().rstrip(".").replace("’", "'").lower()
    return (None, chapter, ChapterPlan(label=quote.label, any_length=True,
                                       meta={"from": quote.source, "quoted_in": quoted_in}))


def _augustine_document(filename, work, parent_map):
    """One NPNF Augustine work: City of God, On Christian Doctrine, or one of the 16
    treatises. Author Augustine; the editors' matter goes (rule G), Augustine's prefaces
    and the quotations of him in it stay."""
    source_key = _source_key(filename, work)
    divs = {e.get("id"): e for e in work.iter() if e.get("id")}
    quotes = [q for q in kept_quotes(filename) if q.div in divs]
    editor = _AugustineEditor(filename, source_key, parent_map, quotes)
    if direct_blocks(work):
        editor.title_page(work)
    order = {id(e): k for k, e in enumerate(work.iter())}
    chapters = [(order[id(elem)], 0, (book, elem)) for book, elem in
                iter_chapters(work, parent_map, editor.skip, front_matter=_npnf_front_matter)]
    chapters += [(order[id(divs[q.div])], k, _quote_chapter(q, divs[q.div], parent_map))
                 for k, q in enumerate(quotes, 1)]
    title = smart_title_case((work.get("title") or "").strip())
    return _make_doc(filename, "Augustine", title, [c for *_, c in sorted(chapters)],
                     work=work, editor=editor)


class _CallerEditor:
    """Takes the Confessions' four plain-digit footnote callers out (1.8b); nothing else."""

    def chapter(self, elem, label):
        return self

    label_title = None

    def edit(self, block, marked, notes):
        for printed, without in PLAIN_CALLERS.get(("confessions.xml", block.get("id")), ()):
            if marked.count(printed) != 1:
                raise ValueError(f"{block.get('id')}: {printed!r} is not printed once")
            marked = marked.replace(printed, without)
        return marked, notes


def build_documents(path: str) -> list[Document]:
    filename = os.path.basename(path)
    if filename == "summa.xml":
        return []
    root = _read_root(path)
    parent_map = _build_parent_map(root)
    docs: list[Document] = []
    if filename == bede.FILE:
        # The preface and the two chapters CCEL's copy lacks, from Gutenberg's text.
        bede.prepare(root, parent_map, os.path.dirname(path))

    if filename in VOLUME_WORKS:
        docs = _volume_documents(filename, root, parent_map)
        if filename in NPNF_WORKS:
            docs += _npnf_documents(filename, root, parent_map)
        return docs
    for (new_file, _), ((old_file, div), _, _) in REPLACING_WORKS.items():
        if old_file == filename and not os.path.exists(
                os.path.join(os.path.dirname(path), new_file)):
            raise FileNotFoundError(f"{filename}#{div} is built from {new_file}, which is "
                                    "not in the sources")
    replacing = [(div, author, title) for (f, div), (_, author, title)
                 in REPLACING_WORKS.items() if f == filename]
    if replacing:
        divs = {e.get("id"): e for e in root.iter() if e.get("id")}
        docs = [d for div, author, title in replacing
                if (d := _replacing_document(filename, divs[div], author, title,
                                             parent_map))]
        # ANF IX also adds works of its own (`NPNF_WORKS`).
        if filename in NPNF_WORKS:
            docs += _npnf_documents(filename, root, parent_map)
        return docs
    if filename in NPNF_WORKS:
        return _npnf_documents(filename, root, parent_map)
    single = _SINGLE_AUTHOR.get(filename)
    if single:
        title = smart_title_case((root.findtext(".//DC.Title") or "Unknown").strip())
        chapters = list(iter_chapters(root, parent_map))
        editor = _CallerEditor() if filename == "confessions.xml" else None
        d = _make_doc(filename, single, title, chapters, editor=editor)
        if d:
            docs.append(d)
        return docs

    div1s = [d for d in root.iter("div1") if not _cf_skippable(d.get("title") or "")]
    if filename in _AUGUSTINE_FILES:
        # div1 = work, or in the treatise volume div2 = work (1.8b); author Augustine.
        works = ([w for d1 in div1s for w in d1.findall("div2")
                  if not _cf_skippable(w.get("title") or "")]
                 if filename in _WORK_PER_DIV2 else div1s)
        for w in works:
            d = _augustine_document(filename, w, parent_map)
            if d:
                docs.append(d)
    else:
        # Multi-author volume: div1 = father, div2 = work (else father itself is the work).
        # These are the ANF volumes, where rule G takes the editors' matter out (1.8a).
        for d1 in div1s:
            father = smart_title_case((d1.get("title") or "").strip())
            editor = Editor(filename, _source_key(filename, d1), parent_map)
            if editor.skip(d1):
                continue
            works = [w for w in d1.iter("div2") if not _cf_skippable(w.get("title") or "")]
            for w in works or [d1]:
                d = _anf_document(filename, father, w, parent_map, d1)
                if d:
                    docs.append(d)
    return docs


# ------------------------------------------------------------------ 3.3: rule E

# Paragraphs the ANF translators left in Latin inside passages that are otherwise English,
# by (document ID, passage anchor): the sha1 of each paragraph (`editorial.span_sha1`),
# never its text. They are cut and the passage keeps its ID (Carter, 14 Nov 2026); each
# has a `span` entry in the removal registry. The wholly Latin passages are `passage`
# entries, which `build_all` skips through `registry.drop_removed`, as the papal adapters
# do, so the release report's raw build agrees with the stage.
NON_ENGLISH_PARAGRAPHS = {
    ("96584290-90c2-50bc-9d3d-c353b8969e1f", "vi.iii.ii.x"):
        frozenset({"1028a38462d03a8677a6d83b71afffc696f2af6a"}),
    ("96584290-90c2-50bc-9d3d-c353b8969e1f", "vi.iii.ii.x/from-p30"):
        frozenset({"33b265ad15540da891491b2b4cb3b47488fbd422"}),
    ("f913305f-b259-578b-a5ca-532fac927aab", "iii.iv.xiii"):
        frozenset({"0e4c520e29733fbcd27902da4661a375fd97d8c3"}),
}
# The works that lose passages to rule E and keep the rest: the Instructor, the Divine
# Institutes and On the Workmanship of God (3.3's note, approved 14 Nov 2026). The
# Stromata left the list when Book III came back in Chadwick's English (#399).
NON_ENGLISH_OMITTED = frozenset({
    "96584290-90c2-50bc-9d3d-c353b8969e1f", "9e03c96d-8295-5e5e-a4d3-3570ddcf0415",
    "f913305f-b259-578b-a5ca-532fac927aab"})
NON_ENGLISH_NOTE = ("Some passages are omitted: the translators left them in Latin and no "
                    "public-domain English translation exists.")


def _without_paragraphs(passage, cut: frozenset[str]):
    """The passage without the paragraphs whose sha1 is in `cut`. Each must be found, so
    a source change that moves one fails the build instead of leaving Latin in place.
    A split piece's `source_units` and its footnotes' offsets move with the text they
    point at; a unit that opens a cut paragraph, or a note placed in one, is dropped and
    the notes left are renumbered."""
    parts = passage.content.split("\n\n")
    found = {span_sha1(p) for p in parts} & cut
    if found != cut:
        raise ValueError(f"{passage.anchor}: rule-E paragraphs not found: "
                         f"{sorted(cut - found)}")
    kept, spans, starts, at = [], [], [], 0   # spans: (start, end) of each cut
    for p in parts:
        end = at + len(p)
        starts.append(at)
        if span_sha1(p) in cut:
            spans.append((at, min(end + 2, len(passage.content))))
        else:
            kept.append(p)
        at = end + 2

    def moved(offset: int) -> int:
        return offset - sum(end - start for start, end in spans if offset >= end)

    # A unit's offset is measured before the text is cleaned, so it lands near, not on,
    # the start of its paragraph: it belongs to the paragraph whose start is nearest.
    # One in a cut paragraph has no text left in the piece; the rest move to the start
    # of their paragraph in the new text.
    units = []
    for loc, off in passage.source_units:
        start = min(starts, key=lambda a: abs(a - off))
        if not any(a == start for a, _ in spans):
            units.append((loc, moved(start)))
    units = tuple(units)
    metadata = passage.metadata
    if metadata and metadata.get("footnotes"):
        # A note sits after the character at `at`; one inside a cut paragraph goes with it.
        notes = [n for n in metadata["footnotes"]
                 if not any(start < n["at"] <= end for start, end in spans)]
        metadata = {**metadata, "footnotes": [
            {**n, "n": i, "at": moved(n["at"])} for i, n in enumerate(notes, 1)]}
        if not metadata["footnotes"]:
            del metadata["footnotes"]
    return replace(passage, content="\n\n".join(kept), source_units=units,
                   metadata=metadata)


def _rule_e(document: Document) -> Document:
    passages = [_without_paragraphs(p, NON_ENGLISH_PARAGRAPHS[(document.id, p.anchor)])
                if (document.id, p.anchor) in NON_ENGLISH_PARAGRAPHS else p
                for p in document.passages]
    if document.id in NON_ENGLISH_OMITTED:
        if document.notes:
            raise ValueError(f"{document.title} already has notes")
        return replace(document, passages=passages, notes=NON_ENGLISH_NOTE)
    return replace(document, passages=passages)


def _without_empty_works(document: Document) -> Document:
    """An NPNF addition (5.6a) without the works whose passages the removal registry
    retires (rule A's letters), so the reader's list of works names only what it holds.
    The registry keeps their rows; documents built before 5.6a are left as published."""
    if (document.metadata or {}).get("source_file") not in NPNF_WORKS:
        return document
    used = {p.work_key for p in document.passages}
    return replace(document, works=[w for w in document.works if w.work_key in used])


def build_all() -> list[Document]:
    docs: list[Document] = []
    for path in sorted(glob(os.path.join(_SRC_DIR, "*.xml"))):
        if path.endswith(".Zone.Identifier"):
            continue
        docs.extend(build_documents(path))
    # A work an open `document` removal retires (rules A to C, 3.1) emits nothing, and a
    # unit a `passage` removal retires is skipped, as the papal adapters do: the adapter
    # asks the registry, never an author or title.
    held = removed_document_ids()
    # Stromata III, which ANF left in Latin, is read from Chadwick's English (#399).
    docs = [_without_empty_works(drop_removed(_rule_e(stromata_chadwick.restore(d))))
            for d in distinct_titles(docs) if d.id not in held]
    built = {(d.id, p.anchor) for d in docs for p in d.passages}
    missing = sorted(set(NON_ENGLISH_PARAGRAPHS) - built)
    if missing:
        raise ValueError(f"rule-E passages not built: {missing}")
    return docs
