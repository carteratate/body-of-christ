"""Joseph Pohle's Dogmatic Theology (twelve volumes) and Antony Koch's Handbook of Moral
Theology (five), in Arthur Preuss's English versions (St. Louis: B. Herder, 1911 to 1928),
read from their scans (corpus-cleanup 5.6c): one document and one PR per volume.

Each volume is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the volume's Internet Archive scan with the
`notes-in-two-columns` layout, and its tracked fixes settle against the page images. Left
out (rule G): the contents, the index, every page-foot note, the figures and marks that
call them (taken off here), and Preuss's "Readings" lists (Carter, 9 Dec 2026), the
bibliographies he sets in small type at the end of a chapter, section or article, which
are left out here by their opening word. Every passage carries the scanned-text label
(`ocr.label`).

A volume's headings come from its outline, `ingest/preuss_outline/<work>.json`, read as
`alphonsus_scans` reads its outlines (`drop`, `group`, `section`, `head`): the build walks
the text and the outline together and refuses a heading out of place. Pohle divides a
volume into Parts, Chapters, Sections and Articles; a heading with text under it before the
next heading is a section, the reader's unit, and one whose first line under it is another
heading is a group. Koch divides his first volume into an Introduction and a treatise on
morality, whose chapters are numbered apart. `draft_outline` writes a first outline from
the frozen text by those rules; the committed outline is checked by hand.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.alphonsus_scans import _BOOKS, _MARKERS, _ROMAN as _CHAPTER  # noqa: E402
from ingest.alphonsus_scans import _pieces, _Para, read_paragraphs, sections  # noqa: E402
from ingest.teresa_scans import strip_marks  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from ingest.thml_doc import _clip as clip_label  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
POHLE = "Joseph Pohle, adapted by Arthur Preuss"
KOCH = "Antony Koch, adapted by Arthur Preuss"
OUTLINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preuss_outline")


@dataclass(frozen=True)
class Imprint:
    """What the scanned edition's title page and its verso print, kept in the document's
    `metadata.bibliography` (Carter, 21 Dec 2026)."""
    full_title: str
    edition: str               # the title page's own statement of the version
    copyright: int
    imprimatur: str
    nihil_obstat: str | None = None
    publisher: str = "B. Herder"
    # Pages the scan lacks, taken from another copy of the same edition: (printed page,
    # the other copy's Internet Archive item, its leaf, why).
    supplied: tuple[tuple[str, str, int, str], ...] = ()


@dataclass(frozen=True)
class Volume:
    work: str            # the OCR work (`ocr/works/<work>.json`) and its outline's name
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str           # the short title readers see; the full one is the imprint's
    author: str
    year: int            # the year of the English edition the scan prints
    series: str          # "Dogmatic Theology, vol. I"
    imprint: Imprint
    genre: str = "treatise"
    adaptation: str = "authorized English version by Arthur Preuss"   # how `source` names Preuss's part
    first_published: int | None = None   # the document's date when the scanned edition is a
    #                                      later one (Carter, 14 Dec 2026); else `year`

    @property
    def date(self) -> int:
        return self.first_published or self.year

    @property
    def source(self) -> str:
        author = self.author.split(",")[0]
        # A volume whose full title opens with its series' name says it once.
        named = self.imprint.full_title.startswith(self.series.rsplit(",", 1)[0])
        series = "" if named else f", {self.series}"
        return (f"{self.imprint.full_title}, by {author}, {self.adaptation}{series} "
                f"(St. Louis: {self.imprint.publisher}, {self.year}), Internet Archive scan, "
                "OCR checked against the page images (1.2f)")


GOD = Volume("preuss-pohle-1-god", "V01GodHisKnowability", "god-knowability-essence-attributes",
             "God", POHLE, 1911, "Dogmatic Theology, vol. I",
             Imprint("God: His Knowability, Essence, and Attributes",
                     "Authorized English version with some abridgement and added references",
                     copyright=1911, nihil_obstat="14 Dec. 1910",
                     imprimatur="15 Dec. 1910"))

TRINITY = Volume("preuss-pohle-2-trinity", "divinetrinitydog00pohluoft", "divine-trinity",
                 "The Divine Trinity", POHLE, 1912, "Dogmatic Theology, vol. II",
                 Imprint("The Divine Trinity: A Dogmatic Treatise",
                         "Authorized English version with some abridgment and numerous "
                         "additional references", copyright=1911,
                         nihil_obstat="10 Nov. 1911", imprimatur="13 Nov. 1911"))

AUTHOR = Volume("preuss-pohle-3-author-of-nature", "GodTheAuthorOfNature",
                "god-author-nature-supernatural", "God, the Author of Nature and the Supernatural",
                POHLE, 1916, "Dogmatic Theology, vol. III",
                Imprint("God the Author of Nature and the Supernatural (De Deo Creante et "
                        "Elevante): A Dogmatic Treatise",
                        "Authorized English version (based on the fifth German edition and "
                        "compared with the sixth), with some abridgement and many additional "
                        "references; second edition", copyright=1912,
                        nihil_obstat="20 Oct. 1915", imprimatur="24 Oct. 1915"),
                first_published=1912)

CHRISTOLOGY = Volume("preuss-pohle-4-christology", "christology00pohluoft", "christology",
                     "Christology", POHLE, 1916, "Dogmatic Theology, vol. IV",
                     Imprint("Christology: A Dogmatic Treatise on the Incarnation",
                             "Authorized English version (based on the fifth German edition "
                             "and compared with the sixth), with some abridgment and numerous "
                             "additional references; second edition", copyright=1913,
                             nihil_obstat="3 Nov. 1915", imprimatur="3 Nov. 1915"),
                     first_published=1913)

# Dated 1914, its title page's year (Carter, 22 Dec 2026). Copyright, nihil obstat and
# imprimatur are 1913, and Preuss's own notes conflict: the Mariology (1914), p. 2, cites it as
# "St. Louis 1913", the Grace (1915), p. 153, as "St. Louis 1914".
SOTERIOLOGY = Volume("preuss-pohle-5-soteriology", "soteriology00pohluoft", "soteriology",
                     "Soteriology", POHLE, 1914, "Dogmatic Theology, vol. V",
                     Imprint("Soteriology: A Dogmatic Treatise on the Redemption",
                             "Authorized English version, based on the fifth German edition, "
                             "with some abridgement and added references", copyright=1913,
                             nihil_obstat="25 Sept. 1913", imprimatur="26 Sept. 1913"))

MARIOLOGY = Volume("preuss-pohle-6-mariology", "mariologydogmati00pohl", "mariology",
                   "Mariology", POHLE, 1914, "Dogmatic Theology, vol. VI",
                   Imprint("Mariology: A Dogmatic Treatise on the Blessed Virgin Mary, Mother "
                           "of God, with an Appendix on the Worship of the Saints, Relics, "
                           "and Images",
                           "Authorized English version, based on the fifth German edition, "
                           "with some abridgement and added references", copyright=1914,
                           nihil_obstat="3 Jan. 1914", imprimatur="4 Jan. 1914",
                           # Both copies compared, 21 Dec 2026: the same title page, edition
                           # statement, publisher, imprimatur, copyright and contents, the
                           # same pp. 3 and 4, and p. 2's notes 1 and 2 lead to p. 4's note 3.
                           supplied=(("2", "mariologydogmati00pohl_0", 10, "blank"),)))

# The first edition: no edition statement, title page 1915, copyright 1914.
GRACE = Volume("preuss-pohle-7-grace", "graceactualhabit07pohl", "grace-actual-habitual",
               "Grace, Actual and Habitual", POHLE, 1915, "Dogmatic Theology, vol. VII",
               Imprint("Grace, Actual and Habitual: A Dogmatic Treatise",
                       "Authorized English version, based on the fifth German edition, with "
                       "some abridgement and additional references", copyright=1914,
                       nihil_obstat="21 Nov. 1914", imprimatur="23 Nov. 1914"))

# The first edition: no edition statement, title page and copyright both 1915.
SACRAMENTS_1 = Volume("preuss-pohle-8-sacraments-1", "sacramentsdogmat01pohluoft",
                      "sacraments-general-baptism-confirmation",
                      "The Sacraments: In General, Baptism, Confirmation", POHLE, 1915,
                      "Dogmatic Theology, vol. VIII",
                      Imprint("The Sacraments: A Dogmatic Treatise, Volume I: The Sacraments in "
                              "General, Baptism, Confirmation",
                              "Authorized English version, based on the fifth German edition, "
                              "with some abridgment and additional references", copyright=1915,
                              nihil_obstat="3 Nov. 1915", imprimatur="3 Nov. 1915"))

# The second edition. Dated by the first edition's title page, 1916, which is its copyright
# too (Internet Archive sacramentsdogmat02pohl_0, leaves n6 and n7: nihil obstat 18 May and
# imprimatur 19 May 1916).
SACRAMENTS_2 = Volume("preuss-pohle-9-sacraments-2", "sacramentsdogmat02pohluoft",
                      "sacraments-holy-eucharist", "The Sacraments: The Holy Eucharist",
                      POHLE, 1917, "Dogmatic Theology, vol. IX",
                      Imprint("The Sacraments: A Dogmatic Treatise, Volume II: The Holy "
                              "Eucharist",
                              "Adapted and edited by Arthur Preuss; second, revised edition",
                              copyright=1916, nihil_obstat="13 Sept. 1917",
                              imprimatur="15 Sept. 1917", publisher="B. Herder Book Co.",
                              # Both copies compared, 22 Dec 2026: the same title page, edition
                              # statement, publisher, imprimatur, copyright and pages around it.
                              supplied=(("58", "thesacraments02pohluoft", 69, "illegible"),)),
                      adaptation="adapted and edited by Arthur Preuss",
                      first_published=1916)

# The second edition. Dated by the first edition's title page, 1917, which is its copyright
# too (Internet Archive sacramentsdogmat03pohl_1, leaves n6 and n7: nihil obstat 9 Jan. and
# imprimatur 11 Jan. 1917); the third edition's verso (sacramentsdogmat03pohl_0, leaf n5)
# lists "First edition, 1917; Second edition, 1918".
SACRAMENTS_3 = Volume("preuss-pohle-10-sacraments-3", "sacramentsdogmat03pohluoft",
                      "sacraments-penance", "The Sacraments: Penance",
                      POHLE, 1918, "Dogmatic Theology, vol. X",
                      Imprint("The Sacraments: A Dogmatic Treatise, Volume III: Penance",
                              "Adapted and edited by Arthur Preuss; second, revised edition",
                              copyright=1917, nihil_obstat="15 Nov. 1917",
                              imprimatur="16 Nov. 1917", publisher="B. Herder Book Co."),
                      adaptation="adapted and edited by Arthur Preuss",
                      first_published=1917)

# The second edition. Dated by the first edition's title page, 1917, which is its copyright
# too (Internet Archive sacramentsdogmat04pohl_1, leaves n6 and n7: nihil obstat 3 Apr. and
# imprimatur 10 Apr. 1917); the third edition's verso (sacramentsdogmat04pohl_0, leaf n7)
# lists "First Edition, 1917, Second Edition, 1918".
SACRAMENTS_4 = Volume("preuss-pohle-11-sacraments-4", "sacramentsdogmat04pohluoft",
                      "sacraments-extreme-unction-holy-orders-matrimony",
                      "The Sacraments: Extreme Unction, Holy Orders, Matrimony",
                      POHLE, 1918, "Dogmatic Theology, vol. XI",
                      Imprint("The Sacraments: A Dogmatic Treatise, Volume IV: Extreme Unction, "
                              "Holy Orders, Matrimony",
                              "Adapted and edited by Arthur Preuss; second, revised edition",
                              copyright=1917, nihil_obstat="2 Apr. 1918",
                              imprimatur="3 Apr. 1918", publisher="B. Herder Book Co."),
                      adaptation="adapted and edited by Arthur Preuss",
                      first_published=1917)

# The second edition. Dated by the first edition's title page, 1917, which is its copyright
# too (Internet Archive V12Eschatology, leaves n7 and n8: nihil obstat 9 Apr. and imprimatur
# 10 Apr. 1917); the third edition's verso (eschatologyorcat00pohl, leaf n5) lists "First
# Edition, 1917, Second Edition, 1918, Third Edition, 1920". The editor's Acknowledgment
# after the last Readings list (p. 160) is dropped in the outline.
ESCHATOLOGY = Volume("preuss-pohle-12-eschatology", "eschatology00pohluoft", "eschatology",
                     "Eschatology", POHLE, 1918, "Dogmatic Theology, vol. XII",
                     Imprint("Eschatology, or The Catholic Doctrine of the Last Things: A "
                             "Dogmatic Treatise",
                             "Adapted and edited by Arthur Preuss; second, revised edition",
                             copyright=1917, nihil_obstat="17 May 1918",
                             imprimatur="18 May 1918", publisher="B. Herder Book Co."),
                     adaptation="adapted and edited by Arthur Preuss",
                     first_published=1917)

# Koch's Handbook of Moral Theology, for students: a manual, as his "Lehrbuch" is. No title
# page of it seen calls it an authorized English version, as Pohle's first editions do.
# Vol. I is the third edition, whose verso (leaf 9) lists "First Edition, 1918, Second
# Edition, 1919, Third Edition, 1925". Dated by the first edition's title page, 1918
# (Internet Archive handbookofmoralt01kochuoft, leaves n8 and n9: "Adapted and Edited by
# Arthur Preuss", nihil obstat 17 May and imprimatur 18 May 1918).
MORAL_INTRODUCTION = Volume(
    "preuss-koch-1-introduction", "moraltheology01kochuoft",
    "moral-theology-introduction-morality", "Moral Theology: Introduction and Morality",
    KOCH, 1925, "A Handbook of Moral Theology, vol. I",
    Imprint("A Handbook of Moral Theology, Volume I: Introduction: Definition, Scope, Object, "
            "Sources, Methods, History, and Literature of Moral Theology; Morality, Its "
            "Subject, Norm, and Object",
            "Based on the “Lehrbuch der Moraltheologie” of the late Antony Koch, D.D., "
            "Professor in the University of Tübingen, by Arthur Preuss; third, revised edition",
            copyright=1918, nihil_obstat="28 June 1925", imprimatur="28 June 1925",
            publisher="B. Herder Book Co."),
    genre="manual", adaptation="adapted and edited by Arthur Preuss", first_published=1918)

# The third edition. Its verso (leaf 9) lists "First Edition, 1918, Second Edition, 1919,
# Third Edition, 1928", but the first edition's title page and copyright are 1919 (Internet
# Archive AHandbookOfMoralTheologyV2, leaves n9 and n10: "Adapted and Edited by Arthur
# Preuss", nihil obstat 1 Nov. and imprimatur 2 Nov. 1918), and the second's verso
# (handbookofmoralt0002koch, leaf n9) lists "First Edition, January, 1919, Second Edition,
# March, 1919". Dated 1919.
MORAL_SIN = Volume(
    "preuss-koch-2-sin", "moraltheology02kochuoft", "moral-theology-sin-means-of-grace",
    "Moral Theology: Sin and the Means of Grace", KOCH, 1928,
    "A Handbook of Moral Theology, vol. II",
    Imprint("A Handbook of Moral Theology, Volume II: Sin and the Means of Grace",
            "Based on the “Lehrbuch der Moraltheologie” of the late Antony Koch, D.D., "
            "Professor of Theology in the University of Tübingen, by Arthur Preuss; third, "
            "revised edition",
            copyright=1919, nihil_obstat="11 Jan. 1928", imprimatur="14 Jan. 1928",
            publisher="B. Herder Book Co."),
    genre="manual", adaptation="adapted and edited by Arthur Preuss", first_published=1919)

# The third edition. Its verso (leaf 7) lists "First Edition, 1919, Second Edition, 1920, Third
# Edition, 1926". Dated by the first edition's title page, 1919, which is its copyright too
# (Internet Archive AHandbookOfMoralTheologyV3, leaves n5 and n6: "Adapted and Edited by
# Arthur Preuss", nihil obstat 14 Oct. and imprimatur 20 Oct. 1919).
MORAL_SELF = Volume(
    "preuss-koch-3-duties-to-self", "moraltheology03kochuoft", "moral-theology-duties-to-himself",
    "Moral Theology: Man's Duties to Himself", KOCH, 1926,
    "A Handbook of Moral Theology, vol. III",
    Imprint("A Handbook of Moral Theology, Volume III: Man's Duties to Himself",
            "Based on the “Lehrbuch der Moraltheologie” of the late Antony Koch, D.D., "
            "Professor of Theology in the University of Tübingen, by Arthur Preuss; third, "
            "revised edition",
            copyright=1919, nihil_obstat="28 Aug. 1926", imprimatur="30 Aug. 1926",
            publisher="B. Herder Book Co."),
    genre="manual", adaptation="adapted and edited by Arthur Preuss", first_published=1919)

# The second, revised edition: title page (leaf 8) and copyright (leaf 9) 1921; its verso lists
# no earlier edition. The first came out in the spring of 1921: Preuss's own Fortnightly Review
# lists it among the new books in its issue of 15 April 1921 (Internet Archive
# fortnightlyrevie28stlo), and the Ecclesiastical Review for May 1921 reviews it as "St. Louis,
# Mo.: B. Herder Book Co. 1921". No copy of it is open. The third (1928) is open:
# handbookofmoralt0000arth_p6h3.
MORAL_GOD = Volume(
    "preuss-koch-4-duties-to-god", "handbookofmoralt0004koch", "moral-theology-duties-to-god",
    "Moral Theology: Man's Duties to God", KOCH, 1921,
    "A Handbook of Moral Theology, vol. IV",
    Imprint("A Handbook of Moral Theology, Volume IV: Man's Duties to God",
            "Adapted and edited by Arthur Preuss; second revised edition",
            copyright=1921, nihil_obstat="24 Oct. 1921", imprimatur="27 Oct. 1921",
            publisher="B. Herder Book Co."),
    genre="manual", adaptation="adapted and edited by Arthur Preuss")

# The first edition: title page (leaf 6) and copyright (leaf 7) 1924. The scan first planned was
# the second edition's, bwb_C0-BOH-771_5; docs/research/R6-editions.md says why it is not read.
MORAL_FELLOWMEN = Volume(
    "preuss-koch-5-duties-to-fellowmen", "bwb_S0-EJP-278", "moral-theology-duties-to-fellowmen",
    "Moral Theology: Man's Duties to His Fellowmen", KOCH, 1924,
    "A Handbook of Moral Theology, vol. V",
    Imprint("A Handbook of Moral Theology, Volume V: Man's Duties to His Fellowmen",
            "Adapted and edited by Arthur Preuss",
            copyright=1924, nihil_obstat="26 Dec. 1923", imprimatur="27 Dec. 1923",
            publisher="B. Herder Book Co."),
    genre="manual", adaptation="adapted and edited by Arthur Preuss")

VOLUMES = (GOD, TRINITY, AUTHOR, CHRISTOLOGY, SOTERIOLOGY, MARIOLOGY, GRACE, SACRAMENTS_1,
           SACRAMENTS_2, SACRAMENTS_3, SACRAMENTS_4, ESCHATOLOGY, MORAL_INTRODUCTION,
           MORAL_SIN, MORAL_SELF, MORAL_GOD, MORAL_FELLOWMEN)

# A saint's name with its sentence as far as the name. The stop of "St." reads as a sentence's
# end to the splitter, and a cut inside a kept span moves to the span's start: so the span opens
# with the sentence, and the passage ends at the real stop before it. A sentence may follow a
# bracket (".)"), and the stop of "(Cfr. St. Thomas" is an abbreviation's too.
_SAINT = re.compile(r"""(?:(?:(?<=[.!?] )|(?<=[.!?]["”’')] ))(?<!\b[Cc]fr\. )"""
                    r"""(?:[^.!?\n]|(?<=\b[Cc]fr)\.){1,400}?)?\bS[ts]\. \S+"""
                    r"""(?:[^.!?\n]{0,200}?\bS[ts]\. \S+)*""")

# A "Readings" list opens with its word, the general list of a chapter with "General".
_READINGS = re.compile(r"^(?:GENERAL |SPECIAL )?READINGS?\s*[:.;]?\s*[—-]", re.IGNORECASE)


def is_readings(text: str) -> bool:
    return bool(_READINGS.match(text))


def kept_paragraphs(data: dict) -> list[_Para]:
    """The volume's paragraphs as `alphonsus_scans.read_paragraphs` reads them (a paragraph
    cut by a page joined whole), less the Readings lists."""
    return [p for p in read_paragraphs(data) if not is_readings(p.text)]


# --- Note calls ----------------------------------------------------------------------
# Pohle numbers his notes by chapter, up to three figures, and Preuss's added notes take a
# letter ("33a"). A call is set close after a word or its punctuation ("world.33a",
# "am.”1"), or after a year's or a verse's figure and its stop ("A. D. 675.11"), but not
# inside a number ("2,500") or as a ratio's second term ("99:1"). A word with accented
# Latin letters ("intelligentiâ86") or a Greek word ("ὀνόματι10") takes its call too.
_WORD_OR_STOP = (r"[A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u00ff\u0100-\u017e"
                 r"\u0370-\u03ff\u1f00-\u1fff.,;:!?'’”\")\]]")
_CALL = re.compile(rf"(?<={_WORD_OR_STOP})(?!(?<=\d,)\d{{3}}(?!\d))(?<!\d\.\d)(?<!\d:)"
                   r"\d{1,3}[a-d]?(?=[\s.,;:!?'’”\")\]—]|$)")
# ... or, as the OCR read it, set off by a space ("Nyssa 12a repeats"), before a space, a
# dash or a bracket. A figure in a reference stays (`_keeps`); each volume's test pins every
# spaced figure this weighs, both those it takes off and those it keeps.
_SPACED_CALL = re.compile(rf"(?<={_WORD_OR_STOP}) \d{{1,3}}[a-d]?(?=[ —)]|$)")
# Pohle cites Scripture by Roman chapter and figure verse ("Rom. I, 18 sqq.", "1 Cor. II,
# 7"), and the councils and the schoolmen by their own markers ("prop. 23", "qu. 2").
# A book's number is followed by the book and a chapter ("1 John II, 3", "1 Cor. XI", "1 John
# 3"), so a figure before a name is a call ("formed man.” 8 John of Damascus"), and so is
# one past the highest book number ("but of God.” 48 John III, 5").
_NUMBERED_BOOK = re.compile(
    r" (?:Cor|Tim|Thess|Kings|Pet|Mach|John|Ioa|Io|Par|Paral|Esdr|Sam|Chron|Reg)\b\.? "
    r"(?:[IVXL]+\b|\d)")
_AFTER = re.compile(r"(?i) (?:sqq?\b|f\.|ff\.|vols?\b|and \d|and [IVX]+\b|or \d|[-–=×]\s?\d|times\b"
                    r"|of (?:whose|which|whom|them)\b|(?-i:[AP]\. ?M\.))")
_PREUSS_MARKERS = _MARKERS | frozenset(
    "prop qu disp sess can tr ed th thes vol cfr verse vers".split())
# Words a date or a count follows: "A.D. 250", "about 360", "born about 160", "+ 1600",
# a council's "Canon 3" or "canon 3", the book's own divisions ("(Article 1)", "Chapters 8 to
# 10"), a condemned proposition's number ("the proposition (No. 73) of Baius", "numbers 15 to
# 22"), and a birth year ("Tertullian of Carthage (b. 160)").
_BEFORE = frozenset(
    "A.D. about born circa c. ca. + † verse year died as by of after than in = Sent., figure number "
    "Canon canon Article Articles Chapter Chapters No. numbers b.".split())
# A note's number never reaches this; a figure past it is a year, a page or a count.
_LARGEST_CALL = 299
_LARGEST_BOOK = 4      # "4 Kings"


def _keeps(text: str, at: int) -> bool:
    """Whether the spaced figure at `at` is a number the text means: a verse after a
    chapter's numeral and comma ("XIII, 1"), one before "sq." or "sqq.", a count ("101 of
    whose propositions"), an hour ("Prime to 6 A. M."), a book's number ("1 Cor."), or a
    figure after a book, a reference's marker or another figure."""
    figure = re.match(r" (\d{1,3})[a-d]?", text[at:])
    if int(figure.group(1)) > _LARGEST_CALL:
        return True
    end = figure.end() + at
    after = text[end:]
    if _AFTER.match(after) or (_NUMBERED_BOOK.match(after)
                               and int(figure.group(1)) <= _LARGEST_BOOK):
        return True
    before = re.split(r"[\s(—\[\"']", text[:at].rstrip())
    word = before[-1]
    if re.fullmatch(r"\d+,", word) or word in _BEFORE:
        return True
    if word in ("and", "or", "to") and len(before) > 1 and re.fullmatch(r"\d+", before[-2]):
        return True       # "thes. 6 and 7"
    if word.endswith(",") and (bare := word[:-1]) and _CHAPTER.match(bare):
        return True       # "XIII, 1", "(I, 20)": a chapter's numeral, I included
    if word.endswith(".") and (bare := word[:-1]):
        if bare in _BOOKS and len(before) > 1 and before[-2] == "St.":
            return False
        return ((bare != "I" and bool(_CHAPTER.match(bare))) or bare in _BOOKS
                or bare.lower() in _PREUSS_MARKERS)
    return False


# A section sign before its figure is the text's ("can. 1058, § 1"; "adopted in §2"), not one
# of the note marks `strip_marks` takes off. It is held aside while those go.
_SECTION_SIGN = re.compile(r"§(?=§? ?\d)")
_HELD_SIGN = "\ue000"
# Nor is the "t" of "can't" a dagger read as a letter after a closing quote.
_CONTRACTION = re.compile(r"(?<=n)’t\b")
_HELD_CONTRACTION = "\ue001"


def strip_calls(text: str) -> str:
    text = _CALL.sub("", text)
    text = _SPACED_CALL.sub(lambda m: m.group() if _keeps(text, m.start()) else "", text)
    text = _SECTION_SIGN.sub(_HELD_SIGN, re.sub(r"[ ]{2,}", " ", text))
    text = _CONTRACTION.sub(_HELD_CONTRACTION, text)
    return strip_marks(text).replace(_HELD_SIGN, "§").replace(_HELD_CONTRACTION, "’t")


def load_outline(work: str) -> list[dict]:
    with open(os.path.join(OUTLINE_DIR, f"{work}.json"), encoding="utf-8") as f:
        return json.load(f)


# --- A first outline from the frozen text -----------------------------------------------

_LEVELS = {"PART": 1, "CHAPTER": 2, "SECTION": 3, "ARTICLE": 4}
_NUMERAL = re.compile(r"^(PART|CHAPTER|SECTION|ARTICLE) ([IVXL]+|\d+)$")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


def _number(numeral: str) -> int:
    if numeral.isdigit():
        return int(numeral)
    values = [_ROMAN[c] for c in numeral]
    return sum(-v if i + 1 < len(values) and v < values[i + 1] else v
               for i, v in enumerate(values))


def _capitals(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters) and len(text) < 200


def _title_case(text: str) -> str:
    """A heading set in capitals, as a label reads it ("THE IDEA OF GOD NOT INBORN" →
    "The Idea of God Not Inborn")."""
    small = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on",
             "or", "the", "to", "with", "its", "his", "her", "their"}
    words = text.lower().split(" ")
    out = []
    for i, w in enumerate(words):
        if i and w in small:
            out.append(w)
        else:
            out.append(re.sub(r"[a-z]", lambda m: m.group().upper(), w, count=1))
    return " ".join(out)


def draft_outline(data: dict, front: list[tuple[str, str]] = ()) -> list[dict]:
    """A first outline of a volume. A numeral line ("ARTICLE
    2") and the paragraphs in capitals after it are one heading; `front` names the
    volume's other headings in capitals, each as (its paragraph, its section key), which
    open a section of their own (the General Introduction, Prefatory Remarks). A heading
    with text under it is a section, one followed by another heading a group. Other
    paragraphs in capitals stay text: check them."""
    paras = [p.text for p in kept_paragraphs(data)]
    front_keys = dict(front)
    entries: list[dict] = []
    path: dict[int, str] = {}
    k = 0
    while k < len(paras):
        text = paras[k]
        m = _NUMERAL.match(text)
        if m or text in front_keys:
            title = []
            j = k + 1
            while m and j < len(paras) and _capitals(paras[j]) and not _NUMERAL.match(paras[j]):
                title.append(paras[j])
                j += 1
            if m:
                kind, numeral = m.groups()
                level = _LEVELS[kind]
                for deeper in [lv for lv in path if lv >= level]:
                    del path[deeper]
                path[level] = f"{kind.lower()}-{_number(numeral)}"
                key = "/".join(path[lv] for lv in sorted(path))
                name = f"{kind.title()} {numeral}"
                show = [name, *(_title_case(t) for t in title)]
                printed = [text, *title]
            else:
                level, key = 1, front_keys[text]
                path.clear()
                name = _title_case(text)
                show, printed = [name], [text]
            nxt = paras[j] if j < len(paras) else ""
            heading_next = bool(_NUMERAL.match(nxt))
            parent = max((e for e in entries if key.startswith(e["key"] + "/")),
                         key=lambda e: len(e["key"]), default=None)
            short = f"{parent['short']}, {name}" if parent else name
            label = f"{short}: {show[1]}" if len(show) > 1 else short
            entries.append({"kind": "group" if heading_next else "section", "level": min(level, 3),
                            "key": key, "label": label, "short": short,
                            "paras": printed, "show": show})
            k = j
            continue
        k += 1
    for e in entries:
        if e["kind"] == "group":
            del e["label"], e["short"]
    return entries


# --- The build ---------------------------------------------------------------------------

def bibliography(volume: Volume) -> dict:
    """The edition transcribed, as `metadata.bibliography` keeps it: the title readers see
    is short, so the full one is here, with the dates the document's own year is read from."""
    imprint = volume.imprint
    out = {"full_title": imprint.full_title, "author": volume.author.split(",")[0],
           "adaptor": "Arthur Preuss", "series": volume.series, "edition": imprint.edition,
           "place": "St. Louis", "publisher": imprint.publisher, "year": volume.year,
           "copyright": imprint.copyright, "nihil_obstat": imprint.nihil_obstat,
           "imprimatur": imprint.imprimatur}
    if imprint.supplied:
        out["supplied_pages"] = [
            {"page": page, "scan": scan, "leaf": leaf, "reason": reason,
             "url": f"https://archive.org/details/{scan}/page/n{leaf}"}
            for page, scan, leaf, reason in imprint.supplied]
    return out


def source_key(volume: Volume) -> str:
    return f"theologians/{volume.scan}/{volume.slug}"


def build_document(volume: Volume, data: dict | None = None,
                   outline: list[dict] | None = None) -> Document:
    data = data if data is not None else read_text(volume.work)
    outline = outline if outline is not None else load_outline(volume.work)
    did = resolve_document_id(SOURCE, source_key(volume), (SOURCE, volume.slug))
    passages: list[Passage] = []
    for section in sections(volume, data, outline, paras=kept_paragraphs(data),
                            calls=strip_calls):
        chapter_key = make_anchor(volume.slug, *section.key.split("/"))
        heads = {clean_text(section.paragraphs[j]): lv for j, lv in section.heads.items()}
        pieces = _pieces(section.paragraphs, frozenset(section.heads), _SAINT)
        label = clip_label(section.label)
        seen: dict[int, int] = {}
        for n, (first, body) in enumerate(pieces, 1):
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if n == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            marks = [mark(a, b, level=heads[content[a:b]])
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{volume.title}, {section.short}",
                                          None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks))
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=volume.title, author=volume.author, year=volume.date,
        metadata={"source": volume.source, "source_key": source_key(volume),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{volume.scan}/",
                  "url": f"https://archive.org/details/{volume.scan}",
                  "genre": volume.genre, "anchor_scheme": ANCHOR_SCHEME,
                  "bibliography": bibliography(volume)},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document(v) for v in VOLUMES]
