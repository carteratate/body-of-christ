"""NPNF2-04, Athanasius (Robertson, 1892): the works 5.6a adds beside On the Incarnation
(corpus-cleanup 5.6a, #205), read by `ingest.church_fathers` through `NPNF_WORKS`.

The volume prints each work under its translator's apparatus, which rule G takes out:

- the running title over a work's first chapter, its rule lines, and the Part lines of the
  longer works (heading lines; the label carries them);
- Robertson's and Newman's analytical summary of each section ("§1. Introduction:—The
  purpose of the book…", "16. Secession of the Easterns at Sardica."), as On the
  Incarnation's are (1.8d): a section's label is "Section N";
- Newman's chapter titles ("Chapter VI.—Authorities in Support of the Council.
  Theognostus;…"), whose title moves into the label (Decision log "Editors' chapter titles
  in passage text") and whose italic summary goes;
- the captions over the documents the works quote ("The Letter of Julius.").

The works quote many documents by other writers. Under Carter's decision of 3 Dec 2026
(Decision log "Documents quoted in Athanasius's works (5.6a)") each is credited to its
writer (`DOCUMENTS`): the document becomes a chapter of its own, at its first paragraph,
and a work of the document with that writer as author. Those whose writers rule A leaves
out and that Athanasius quotes to refute them (Arius, the Arian councils' creeds) carry
the rejected voice through `registry/rejected_voice_ranges.json`; the emperors' letters
stay, credited (Carter, 3 Dec 2026); the quotation of a writer rule A leaves out that
Athanasius makes in his support (Origen in De Decretis 27) is cut (`CUT`).

`prepare` makes those chapters and the sections of the works that number them only in
the summaries, and works out each chapter's head (`Head`) before the build; the adapter's
head reader (`church_fathers._athanasius_head`) reads it back.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from ingest.common import _block_text, direct_blocks

FILE = "npnf204.xml"


@dataclass(frozen=True)
class AthWork:
    """One work: its div (the div2 under the volume's div1, so Robertson's introduction
    beside it is not read), title, author and how it prints its chapters (`kind`):

    - "sections": each chapter div is one section, headed by its number and summary;
    - "inline": the sections are numbered only in summaries inside a chapter div, so the
      div is cut at each into a chapter of its own;
    - "chapters": Newman's "Chapter N.—Title." heads;
    - "parts": Part divs whose body numbers its own sections, the summaries between them
      cut;
    - "antony": the Life of Antony, labelled by its chapter titles;
    - "discourses": the Four Discourses, Newman's chapters in I to III and §§ sections in
      IV, each Discourse a work of the document;
    - "letters": a collection, each letter a work (D6);
    - "plain": a single text under its title lines."""
    div: str
    title: str
    author: str
    kind: str
    skip: frozenset[str] = frozenset()


# The works in the volume's order. Their titles are the volume's, from the div1 heads
# without the Latin; the Discourses' is the series title the volume prints over Discourse
# I, and the personal letters carry Athanasius's name so that Basil's keep "Letters".
WORKS = (
    AthWork("vi.ii", "Against the Heathen", "Athanasius", "sections"),
    # Alexander's encyclical: the corpus holds it from ANF vol. 6 (Hawkins), so this copy
    # is built only to be recorded as a duplicate (Carter, 3 Dec 2026).
    AthWork("viii.ii", "Deposition of Arius", "Alexander of Alexandria", "plain"),
    # Eusebius of Caesarea's letter to his church: built only to be recorded as left out
    # under rule A (Carter, 3 Dec 2026), as his Catena quotations are.
    AthWork("ix.ii", "Letter of Eusebius of Caesarea to the People of His Diocese",
            "Eusebius of Caesarea", "plain"),
    AthWork("x.ii", "Statement of Faith", "Pseudo-Athanasius", "plain"),
    AthWork("xi.ii", "On Luke X. 22", "Athanasius", "sections"),
    AthWork("xii.ii", "Encyclical Letter", "Athanasius", "sections"),
    AthWork("xiii.ii", "Defence Against the Arians", "Athanasius", "chapters"),
    AthWork("xiv.ii", "Defence of the Nicene Definition", "Athanasius", "chapters"),
    AthWork("xv.ii", "Defence of Dionysius", "Athanasius", "inline"),
    # The table of contents (xvi.ii.i) is Robertson's.
    AthWork("xvi.ii", "Life of Antony", "Athanasius", "antony",
            skip=frozenset({"xvi.ii.i"})),
    AthWork("xvii.ii", "Circular to the Bishops of Egypt and Libya", "Athanasius", "inline"),
    AthWork("xviii.ii", "Apology to the Emperor Constantius", "Athanasius", "sections"),
    AthWork("xix.ii", "Defence of His Flight", "Athanasius", "sections"),
    AthWork("xx.ii", "History of the Arians", "Athanasius", "parts"),
    # Newman's Excursus B and Robertson's Excursus C, between the Discourses.
    AthWork("xxi.ii", "Four Discourses Against the Arians", "Athanasius", "discourses",
            skip=frozenset({"xxi.ii.ii", "xxi.ii.v"})),
    AthWork("xxii.ii", "On the Councils of Ariminum and Seleucia", "Athanasius", "parts"),
    AthWork("xxiii.ii", "Synodal Letter to the People of Antioch", "Athanasius", "inline"),
    AthWork("xxiv.ii", "Synodal Letter to the Bishops of Africa", "Athanasius", "inline"),
    AthWork("xxv.ii.ii", "The Historia Acephala", "Anonymous", "plain"),
    AthWork("xxv.iii.ii", "Index to the Festal Letters", "Anonymous", "plain"),
    AthWork("xxv.iii.iii", "Festal Letters", "Athanasius", "letters"),
    # Robertson's memorandum on other letters ascribed to Athanasius (xxv.iii.iv.xx).
    AthWork("xxv.iii.iv", "Letters of Athanasius", "Athanasius", "letters",
            skip=frozenset({"xxv.iii.iv.xx"})),
)
DIVS = tuple(w.div for w in WORKS)

# The Discourses, each a work of the document, by its div.
DISCOURSES = (("xxi.ii.i", "Discourse I"), ("xxi.ii.iii", "Discourse II"),
              ("xxi.ii.iv", "Discourse III"), ("xxi.ii.vi", "Discourse IV"))


@dataclass(frozen=True)
class Doc:
    """A document a work quotes, from its first paragraph to its last (ids without the
    chapter's prefix, "p17"), credited to `writer` under `title`. `rejected` is the label
    of a document Athanasius quotes to refute it, whose writer rule A leaves out."""
    first: str
    last: str
    writer: str
    title: str
    rejected: str | None = None
    # The section number the work prints over the document, for its label.
    section: str | None = None


_COUNCIL_EGYPT = "Council of Alexandria (338)"
_SARDICA = "Council of Sardica"
_ARIMINUM = "Council of Ariminum"
# The documents each chapter div quotes, in order. A run of Athanasius's own text
# between two of them is his (a chapter of its own when a document precedes it).
DOCUMENTS: dict[str, tuple[Doc, ...]] = {
    # ------------------------------------------------ Defence Against the Arians
    "xiii.ii.i.i": (
        Doc("p17", "p100", _COUNCIL_EGYPT, "Encyclical Letter of the Council of Egypt"),),
    "xiii.ii.i.ii": (
        Doc("p8", "p83", "Julius I", "The Letter of Julius"),),
    "xiii.ii.i.iii": (
        Doc("p13", "p29", _SARDICA, "Letter of the Council of Sardica to the Church of "
                                    "Alexandria"),
        Doc("p31", "p41", _SARDICA, "Letter of the Council of Sardica to the Bishops of "
                                    "Egypt and Libya"),
        Doc("p43", "p75", _SARDICA, "Encyclical Letter of the Council of Sardica"),),
    "xiii.ii.i.iv": (
        Doc("p3", "p3", "Constantius II", "First Letter of Constantius to Athanasius"),
        Doc("p5", "p6", "Constantius II", "Second Letter of Constantius to Athanasius"),
        Doc("p8", "p9", "Constantius II", "Third Letter of Constantius to Athanasius"),
        Doc("p13", "p17", "Julius I", "Letter of Julius to the Church of Alexandria"),
        Doc("p22", "p23", "Constantius II", "Letter of Constantius to the Bishops and "
                                            "Presbyters"),
        Doc("p25", "p27", "Constantius II", "Letter of Constantius to the People of "
                                            "Alexandria"),
        Doc("p30", "p32", "Constantius II", "Letter of Constantius to Nestorius"),
        Doc("p35", "p36", "Council of Jerusalem (346)", "Letter of the Council of "
                                                       "Jerusalem (346)"),
        Doc("p45", "p51", "Ursacius and Valens", "Letter of Ursacius and Valens to Julius"),
        Doc("p52", "p53", "Ursacius and Valens", "Letter of Ursacius and Valens to "
                                                 "Athanasius"),),
    "xiii.ii.ii.i": (
        Doc("p12", "p13", "Constantine I", "Part of a Letter from the Emperor Constantine"),
        Doc("p20", "p23", "Constantine I", "Letter of Constantine to the People of "
                                           "Alexandria"),
        Doc("p28", "p31", "Ischyras", "Statement of Ischyras"),
        Doc("p37", "p39", "Alexander of Thessalonica", "Letter of Alexander"),
        Doc("p43", "p47", "Pinnes", "Letter of Pinnes"),
        Doc("p49", "p53", "Constantine I", "Letter of Constantine to Athanasius"),
        Doc("p55", "p60", "Arsenius", "Letter of Arsenius"),
        Doc("p62", "p63", "Constantine I", "Letter of Constantine to John"),),
    "xiii.ii.ii.ii": (
        Doc("p6", "p20", "Meletius of Lycopolis", "Schedule Presented by Meletius to "
                                                  "Alexander"),
        Doc("p27", "p31", "Clergy of Alexandria", "Letter of the Clergy of Alexandria"),
        # The clergy's letter runs to its close in §75 and its signatures.
        Doc("p33", "p42", "Clergy of the Mareotis", "Letter of the Clergy of the "
                                                    "Mareotis to the Council"),
        Doc("p44", "p47", "Clergy of the Mareotis", "Letter of the Clergy of the "
                                                    "Mareotis to the Prefect"),
        Doc("p52", "p53", "Bishops of Egypt", "Letter of the Bishops of Egypt to the "
                                              "Council of Tyre"),
        Doc("p56", "p58", "Bishops of Egypt", "Letter of the Bishops of Egypt to Count "
                                              "Dionysius"),
        Doc("p59", "p61", "Bishops of Egypt", "Another Letter of the Bishops of Egypt to "
                                              "Count Dionysius"),
        Doc("p65", "p66", "Alexander of Thessalonica", "Letter of Alexander to Count "
                                                       "Dionysius"),
        Doc("p70", "p70", "Count Dionysius", "Letter of Count Dionysius"),
        Doc("p82", "p83", "Council of Jerusalem (335)", "Letter of the Council of "
                                                        "Jerusalem (335)",
            rejected="The Council of Jerusalem's letter receiving Arius, exposed by "
                     "Athanasius"),
        Doc("p91", "p94", "Flavius Hemerius", "The Letter of the Receiver-General"),
        Doc("p98", "p103", "Constantine I", "Letter of Constantine to the Council of "
                                            "Tyre"),
        Doc("p108", "p110", "Constantine II", "Letter of Constantine Caesar to the People "
                                              "of Alexandria"),),
    # ------------------------------------------------ Defence of Dionysius
    # Two paragraphs that are Dionysius's words, from his Refutation and Defence, with only
    # Athanasius's "And after a little he goes on" between the extracts.
    "xv.ii": (Doc("p39", "p39", "Dionysius of Alexandria", "Dionysius of Alexandria, from "
                                                          "His Refutation and Defence"),
              Doc("p43", "p43", "Dionysius of Alexandria", "Dionysius of Alexandria, from "
                                                          "His Refutation and Defence, on "
                                                          "the Trinity")),
    # ------------------------------------------------ Defence of the Nicene Definition
    "xiv.ii.vi": (
        Doc("p4", "p4", "Theognostus", "Theognostus on the Essence of the Son"),
        Doc("p10", "p10", "Dionysius of Alexandria", "Dionysius of Alexandria, from His "
                                                     "Refutation and Defence"),
        Doc("p13", "p13", "Dionysius of Rome", "Dionysius of Rome, Against the "
                                               "Sabellians"),),
    # ------------------------------------------------ Apology to the Emperor Constantius
    "xviii.ii.xxiii": (Doc("p3", "p6", "Constantius II", "Letter of Constantius to "
                                                         "Athanasius"),),
    "xviii.ii.xxx": (Doc("p2", "p3", "Constantius II", "Letter of Constantius to the "
                                                       "Alexandrians"),),
    "xviii.ii.xxxi": (Doc("p3", "p4", "Constantius II", "Letter of Constantius to Aezanes "
                                                        "and Sazanes"),),
    # ------------------------------------------------ History of the Arians
    "xx.ii.i": (Doc("p41", "p42", "Constantine II", "Letter of Constantine Caesar to the "
                                                    "People of Alexandria"),),
    "xx.ii.iii": (
        Doc("p50", "p51", "Constantius II", "Letter of Constantius to the Bishops and "
                                            "Clergy"),
        Doc("p53", "p55", "Constantius II", "Letter of Constantius to the People of "
                                            "Alexandria"),
        Doc("p57", "p59", "Constantius II", "Letter of Constantius to Nestorius"),
        Doc("p63", "p64", "Constantius II", "Letter of Constantius to Athanasius"),
        Doc("p75", "p77", "Ursacius and Valens", "Letter of Ursacius and Valens to Julius"),
        Doc("p79", "p81", "Ursacius and Valens", "Letter of Ursacius and Valens to "
                                                 "Athanasius"),),
    "xx.ii.vi": (Doc("p13", "p14", "Hosius of Cordova", "Letter of Hosius to Constantius"),),
    "xx.ii.viii": (Doc("p121", "p138", "People of the Church of Alexandria",
                       "The Second Protest of the People of Alexandria"),),
    # ------------------------------------------------ Four Discourses
    "xxi.ii.i.ii": (Doc("p3", "p9", "Arius", "The Opening of the Thalia",
                        rejected="Arius's Thalia, refuted by Athanasius"),),
    # ------------------------------------------------ On the Councils of Ariminum and Seleucia
    "xxii.ii.i": (
        Doc("p38", "p44", "Council of Sirmium (359)", "The Dated Creed of Sirmium",
            rejected="The Dated Creed of Sirmium (359), which Athanasius rejects"),
        Doc("p50", "p50", _ARIMINUM, "Letter of the Council of Ariminum to Constantius",
            section="Section 10"),
        Doc("p58", "p59", _ARIMINUM, "Decree of the Council of Ariminum",
            section="Section 11"),),
    "xxii.ii.ii": (
        Doc("p5", "p6", "Arius", "Blasphemies of Arius, from the Thalia",
            rejected="Arius's Thalia, refuted by Athanasius"),
        Doc("p14", "p16", "Arius", "Letter of Arius and His Fellows to Alexander",
            rejected="Arius's confession to Alexander, refuted by Athanasius"),
        Doc("p32", "p34", "Asterius the Sophist", "From the Treatise of Asterius, on the "
                                                  "Power and Wisdom of God",
            rejected="Asterius's teaching, refuted by Athanasius"),
        Doc("p36", "p36", "Asterius the Sophist", "From the Treatise of Asterius, on the "
                                                  "Son as One among Many",
            rejected="Asterius's teaching, refuted by Athanasius"),
        Doc("p43", "p43", "Council of Jerusalem (335)", "Letter of the Council of "
                                                        "Jerusalem (335)",
            rejected="The Council of Jerusalem's letter receiving Arius, which Athanasius "
                     "rejects"),
        Doc("p48", "p52", "Council of Antioch (341)", "First Creed of the Dedication "
                                                      "Council at Antioch",
            rejected="A creed of the Arian party (Antioch, 341), which Athanasius rejects"),
        Doc("p54", "p63", "Council of Antioch (341)", "Second Creed of the Dedication "
                                                      "Council at Antioch",
            rejected="A creed of the Arian party (Antioch, 341), which Athanasius rejects"),
        Doc("p69", "p74", "Theophronius of Tyana", "Creed of Theophronius",
            rejected="A creed of the Arian party (Antioch, 341), which Athanasius rejects"),
        Doc("p79", "p84", "Council of Antioch (341)", "Fourth Creed of Antioch",
            rejected="A creed of the Arian party (Antioch, 341), which Athanasius rejects"),
        Doc("p88", "p118", "Council of Antioch (344)", "The Long Creed (Macrostich)",
            rejected="A creed of the Arian party (Antioch, 344), which Athanasius rejects"),
        Doc("p123", "p168", "Council of Sirmium (351)", "First Creed of Sirmium",
            rejected="A creed of the Arian party (Sirmium, 351), which Athanasius rejects"),
        Doc("p171", "p175", "Council of Sirmium (357)", "Second Creed of Sirmium",
            rejected="A creed of the Arian party (Sirmium, 357), which Athanasius rejects"),
        Doc("p180", "p186", "Acacius of Caesarea and his party", "Creed of the Acacians at "
                                                                 "Seleucia",
            rejected="A creed of the Arian party (Seleucia, 359), which Athanasius rejects"),
        Doc("p189", "p194", "Council of Constantinople (360)", "Creed of Constantinople",
            rejected="A creed of the Arian party (Constantinople, 360), which Athanasius "
                     "rejects"),),
    "xxii.ii.iii": (
        Doc("p45", "p45", "Dionysius of Alexandria", "Dionysius of Alexandria, from His "
                                                     "Refutation and Defence"),
        Doc("p96", "p99", "Constantius II", "Letter of Constantius to the Council of "
                                            "Ariminum"),
        Doc("p101", "p102", _ARIMINUM, "Reply of the Council of Ariminum to Constantius"),),
    # ------------------------------------------------ Synodal Letter to the People of Antioch
    "xxiii.ii": (
        Doc("p56", "p56", "Eusebius of Vercelli", "Subscription of Eusebius of Vercelli"),
        Doc("p57", "p57", "Asterius of Petra", "Subscription of Asterius"),
        # Paulinus's statement, closed by Karterius's own subscription ("I Karterius pray
        # for your health").
        Doc("p60", "p60", "Paulinus of Antioch and Karterius", "Subscriptions of Paulinus "
                                                               "and Karterius"),),
    # ------------------------------------------------ Letters of Athanasius
    # The Historia Acephala: the Anomoean exposition the chronicler quotes and condemns.
    "xxv.ii.ii": (Doc("p51", "p55", "Patricius and Aetius", "Exposition of Patricius and Aetius",
                      rejected="The Anomoean exposition of Patricius and Aetius, which the "
                               "chronicle condemns"),),
    "xxv.iii.iv.xi": (
        Doc("p2", "p4", "Jovian", "Letter of the Emperor Jovian to Athanasius"),
        Doc("p23", "p35", "Anonymous", "The Arians' Petitions to Jovian",
            rejected="The Arians' petitions to Jovian against Athanasius, which the "
                     "emperor rebuffs"),),
    # Letter XLVI, from Sardica: the bishops' subscriptions after Athanasius's letter.
    # The bishops, and two Roman presbyters and a deacon, sign in their own names.
    "xxv.iii.iv.i": (Doc("p10", "p12", "Signatories at Sardica", "Subscriptions of the "
                                                                 "Signatories at Sardica"),),
    "xxv.iii.iv.xii": (Doc("p3", "p3", "Anonymous", "From the Life of Pachomius"),),
    "xxv.iii.iv.xiii": (Doc("p2", "p2", "Anonymous", "From the Life of Pachomius"),),
}


# Each quoted document's date, as Athanasius's account or the document itself gives it
# (Quasten, Patrología II, pp. 38-40, for the dossier's order), by (chapter div, first
# paragraph): (year, as shown). A card shows its work's date, so a document never takes
# the date of the work that quotes it.
_TYRE = (335, "335")
DATES = {
    # Defence Against the Arians
    ("xiii.ii.i.i", "p17"): (338, "338"),
    ("xiii.ii.i.ii", "p8"): (341, "341"),
    **{("xiii.ii.i.iii", f): (343, "343") for f in ("p13", "p31", "p43")},
    **{("xiii.ii.i.iv", f): (None, "after 343") for f in ("p3", "p5", "p8")},
    **{("xiii.ii.i.iv", f): (346, "346") for f in ("p13", "p22", "p25", "p30", "p35")},
    **{("xiii.ii.i.iv", f): (347, "347") for f in ("p45", "p52")},
    **{("xiii.ii.ii.i", f): (331, "c. 331 to 335")
       for f in ("p12", "p20", "p28", "p37", "p43", "p49", "p55", "p62")},
    ("xiii.ii.ii.ii", "p6"): (None, "after 325"),
    **{("xiii.ii.ii.ii", f): _TYRE
       for f in ("p27", "p33", "p44", "p52", "p56", "p59", "p65", "p70", "p82", "p98")},
    # Hemerius's letter: its "Augusti and Cæsars" make 337 the earliest likely date
    # (Robertson's note on it).
    ("xiii.ii.ii.ii", "p91"): (337, "337 or later"),
    ("xiii.ii.ii.ii", "p108"): (337, "337"),
    # De Decretis
    **{("xiv.ii.vi", f): (None, "3rd century") for f in ("p4", "p10", "p13")},
    # Apology to Constantius
    ("xviii.ii.xxiii", "p3"): (350, "350"),
    ("xviii.ii.xxx", "p2"): (356, "356"),
    ("xviii.ii.xxxi", "p3"): (356, "356"),
    # History of the Arians
    ("xx.ii.i", "p41"): (337, "337"),
    **{("xx.ii.iii", f): (346, "346") for f in ("p50", "p53", "p57")},
    ("xx.ii.iii", "p63"): (350, "350"),
    **{("xx.ii.iii", f): (347, "347") for f in ("p75", "p79")},
    ("xx.ii.vi", "p13"): (356, "c. 356"),
    ("xx.ii.viii", "p121"): (356, "356"),
    # The Thalia and Arius's letter, before Nicaea; Asterius, before the Dedication
    ("xxi.ii.i.ii", "p3"): (None, "before 325"),
    # De Synodis
    ("xxii.ii.i", "p38"): (359, "359"),
    **{("xxii.ii.i", f): (359, "359") for f in ("p50", "p58")},
    **{("xxii.ii.ii", f): (None, "before 325") for f in ("p5", "p14")},
    **{("xxii.ii.ii", f): (None, "before 341") for f in ("p32", "p36")},
    ("xxii.ii.ii", "p43"): _TYRE,
    **{("xxii.ii.ii", f): (341, "341") for f in ("p48", "p54", "p69", "p79")},
    ("xxii.ii.ii", "p88"): (344, "344"),
    ("xxii.ii.ii", "p123"): (351, "351"),
    ("xxii.ii.ii", "p171"): (357, "357"),
    ("xxii.ii.ii", "p180"): (359, "359"),
    ("xxii.ii.ii", "p189"): (360, "360"),
    ("xxii.ii.iii", "p45"): (None, "3rd century"),
    **{("xv.ii", f): (None, "3rd century") for f in ("p39", "p43")},
    **{("xxii.ii.iii", f): (359, "359") for f in ("p96", "p101")},
    # The Tome
    **{("xxiii.ii", f): (362, "362") for f in ("p56", "p57", "p60")},
    # The Historia Acephala's exposition: no source dates it; Aetius died c. 367.
    ("xxv.ii.ii", "p51"): (None, "4th century"),
    # The Letter to Jovian
    **{("xxv.iii.iv.xi", f): (363, "363") for f in ("p2", "p23")},
    ("xxv.iii.iv.i", "p10"): (343, "343"),
}


def date_of(chapter: str) -> tuple[int | None, str] | None:
    """The date of the quoted document `prepare` made chapter `chapter` for, or None."""
    doc = PARTS.get(chapter)
    if doc is None:
        return None
    return DATES.get((CONTINUES.get(chapter, chapter), doc.first))


# The editor's markers in Letter XLVI's subscriptions: his asterisks over the names that
# also sign the council's letter, and his numbers from the list of Sardica's bishops ("Liodorus
# (26)"), by paragraph id (his note at xxv.iii.iv.i-p10 explains them). The names stay.
MARKS = {"xxv.iii.iv.i-p12": re.compile(r"\*| \(\d{1,3}\)")}

# Paragraphs cut under rule A, by chapter div: a writer rule A leaves out, quoted in
# Athanasius's support (Carter, 3 Dec 2026), and the line between the quotations that
# only joins them. Each is recorded as a span of the removal registry.
CUT = frozenset({"xiv.ii.vi-p29", "xiv.ii.vi-p30", "xiv.ii.vi-p31"})



@dataclass
class Head:
    """What a chapter prints over its text, and its label."""
    number: str | None
    title: str
    lines: list = field(default_factory=list)       # heading lines, dropped
    notes: list = field(default_factory=list)       # the editors' notes, dropped (rule G)
    summaries: list = field(default_factory=list)   # section summaries, dropped (rule G)
    headings: list = field(default_factory=list)    # (paragraph, level): kept, marked
    epigraphs: list = field(default_factory=list)
    # A letter's own number and title, from its head line, though a document by another
    # writer opens its div (the Letter to Jovian opens with Jovian's letter).
    letter: tuple[str, str] | None = None


# The (number, title) labels given so far in the work being prepared.
_USED: set[tuple] = set()
# Prepared by `prepare`, by chapter div id.
HEADS: dict[str, Head] = {}
# The chapter divs made for a quoted document: id -> the Doc.
PARTS: dict[str, Doc] = {}
# The chapter div each made chapter continues (its letter or section), by id.
CONTINUES: dict[str, str] = {}

# Paragraph classes of the volume's running titles, rule lines and Part lines.
_LINE_CLASSES = frozenset({"c9", "c2", "c76", "c81", "c98", "c25", "c101", "c102", "c73"})
# A section's summary: "§1. …", "§§1–5. …", "§§6, 7. …", "2. …", "49 and 50. …".
_SECTION = re.compile(r"^(§{0,2})\s*(\d+)((?:\s*(?:,|and|–|-)\s*\d+)*)\.\s+\S")
_CHAPTER = re.compile(r"^Chapter ([IVXLC]+)\.?(?:—|$)")
# Captions over the documents the works quote (the editors'): "The Letter of Julius.",
# "Another Letter.", "Translation from the Latin.".
_CAPTION_CLASSES = frozenset({"c80", "c82", "c90", "c103", "c14", "c147"})


def _text(block) -> str:
    return " ".join(_block_text(block).split())


def _section_number(text: str) -> str | None:
    """"Section 2", "Sections 6 and 7", "Sections 1–5" from a summary line, or None."""
    m = _SECTION.match(text)
    if m is None:
        return None
    numbers = re.findall(r"\d+", m.group(2) + m.group(3))
    if len(numbers) == 1:
        return f"Section {numbers[0]}"
    if re.search(r"[–-]", m.group(3)):
        return f"Sections {numbers[0]}–{numbers[-1]}"
    return f"Sections {', '.join(numbers[:-1])} and {numbers[-1]}"


# Section numbers the volume misprints, by div: Defence of His Flight prints "6." over
# section 16.
SECTION_FIX = {"xix.ii.xvi": "Section 16"}
# Sections the Circular to the Bishops of Egypt opens without a summary, its number printed
# at the head of the paragraph ("3. And although…"), by paragraph id.
SECTION_STARTS = {"xvii.ii.i-p19": "Section 3", "xvii.ii.i-p50": "Section 6"}


def _italic_share(block) -> float:
    """How much of a paragraph's text (notes left out) is set in italics."""
    def text(e, italic=False):
        if e.tag == "note":
            return 0, 0
        it = italic or e.tag == "i"
        n = len(e.text or "")
        total, slanted = n, n if it else 0
        for c in e:
            a, b = text(c, it)
            total, slanted = total + a, slanted + b
            tail = len(c.tail or "")
            total, slanted = total + tail, slanted + (tail if it else 0)
        return total, slanted
    total, slanted = text(block)
    return slanted / total if total else 0.0


def _summary(block, classes) -> bool:
    """A section's summary line: a paragraph in one of `classes` that opens with its
    number, the summary set in italics; a long one (Against the Heathen 16, the Fourth
    Discourse's) is mostly italics, where a text paragraph that opens with its number is
    not."""
    t = _text(block)
    return (block.get("class") in classes and _SECTION.match(t) is not None
            and block.find(".//i") is not None
            and (len(t) < 300 or _italic_share(block) >= 0.6))


def _chapter_div(elem, first_id: str) -> Element:
    """A chapter div holding `elem`'s paragraphs from `first_id` on, inserted after it."""
    blocks = list(elem)
    ids = [b.get("id") for b in blocks]
    at = ids.index(first_id)
    # Named for the paragraph it opens at, "<div>/part-p17" ("/p17" would read as a split
    # piece's name).
    div = Element(elem.tag, {"id": f"{elem.get('id')}/part-{first_id.rsplit('-', 1)[1]}"})
    for b in blocks[at:]:
        elem.remove(b)
        div.append(b)
    return div


def prepare(root, parent_map) -> None:
    """Cut the volume's chapter divs at each quoted document and, in the "inline" works,
    at each section, and work out every chapter's head (`HEADS`)."""
    _last_letter[:] = []
    HEADS.clear()
    PARTS.clear()
    CONTINUES.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    for w in WORKS:
        work = divs[w.div]
        for elem in [e for e in work.iter() if isinstance(e.tag, str)
                     and e.tag.startswith("div") and _own(e)]:
            if any(elem.get("id") == s or elem.get("id", "").startswith(s + ".")
                   for s in w.skip):
                continue
            _cut(w, elem, parent_map)
        _USED.clear()


def _own(elem) -> bool:
    return any(c.tag in ("p", "verse") for c in elem)


def _cut(w: AthWork, elem, parent_map) -> None:
    """Cut one chapter div at its documents and (inline works) sections, in order, and
    record each resulting chapter's head."""
    div_id = elem.get("id")
    prefix = div_id + "-"
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    local = {b.get("id")[len(prefix):]: b for b in blocks if b.get("id", "").startswith(prefix)}
    # Cut points: (paragraph, what starts there).
    cuts: list[tuple[str, object]] = []
    for d in DOCUMENTS.get(div_id, ()):
        if d.first not in local or d.last not in local:
            raise ValueError(f"{div_id}: {d.title}: {d.first}..{d.last} not its paragraphs")
        cuts.append((d.first, d))
        after = _after(blocks, local[d.last])
        if after is not None:
            cuts.append((after.get("id")[len(prefix):], "own"))
    if w.kind == "inline":
        for b in blocks:
            if _role(w, b) == "summary" or b.get("id") in SECTION_STARTS:
                cuts.append((b.get("id")[len(prefix):], "section"))
    order = {b.get("id")[len(prefix):]: k for k, b in enumerate(blocks)}
    cuts = sorted({c[0]: c for c in cuts}.values(), key=lambda c: order[c[0]])
    # Athanasius's text after a document, or a section, opens a chapter only when it holds
    # text of his, not just an editor's line left to cut (De Synodis's close; a section of
    # the Defence of Dionysius whose summary a quoted extract follows at once).
    ends = [order[c[0]] for c in cuts[1:]] + [len(blocks)]
    cuts = [c for c, end in zip(cuts, ends)
            if isinstance(c[1], Doc) or any(_body(w, b) for b in blocks[order[c[0]]:end])]
    # The first run stays in the div itself; when it holds no text of its own (only head
    # lines), the first cut's chapter starts there instead.
    first_kind: object = "own"
    if cuts and not any(_body(w, b) for b in blocks[:order[cuts[0][0]]]):
        first_kind = cuts.pop(0)[1]
    # A work printed as one div keeps the chapters cut from it inside it, after its text,
    # so they stay in the work; a chapter div's go beside it.
    whole = div_id == w.div
    parent = elem if whole else parent_map[elem]
    chapters = [(elem, first_kind)]
    for first, kind in reversed(cuts):
        div = _chapter_div(elem, prefix + first)
        parent_map[div] = parent
        chapters.insert(1, (div, kind))
    at = len(list(elem)) - 1 if whole else list(parent).index(elem)
    for k, (div, _) in enumerate(chapters[1:], 1):
        parent.insert(at + k, div)
    current = None          # the head Athanasius's own text continues under
    for div, kind in chapters:
        if isinstance(kind, Doc):
            PARTS[div.get("id")] = kind
        if div is not elem:
            CONTINUES[div.get("id")] = div_id
        head = _head(w, div, kind)
        if not isinstance(kind, Doc) and (kind == "section" or current is None):
            current = head
        elif kind == "own" and div is not elem and head.number is None and current:
            # His text resumed after a document: the chapter's label, marked by the section
            # it resumes at where its first paragraph prints the number ("from section 54"),
            # else as continued, so no two chapters share a reference.
            first = next((_text(b) for b in direct_blocks(div) if _body(w, b)), "")
            m = re.match(r"^(\d+)\.\s", first)
            head.number = current.number
            head.title = (current.title or "") + (f", from section {m.group(1)}" if m
                                                   else ", continued")
            if not current.title:
                head.title = head.title.lstrip(", ")
            n, title = 2, head.title
            while (head.number, head.title) in _USED:
                head.title, n = f"{title} ({n})", n + 1
        _USED.add((head.number, head.title))
        HEADS[div.get("id")] = head


def _after(blocks, last):
    at = blocks.index(last)
    return blocks[at + 1] if at + 1 < len(blocks) else None


# The classes the volume prints text in: the authors' and the documents' paragraphs,
# their verse, the creeds, the lists of signatures.
_BODY_CLASSES = frozenset({None, "c11", "c12", "c41", "c45", "c48", "c49", "c71", "c83", "c84",
                           "c85", "c86", "c87", "c88", "c89", "c104", "c115", "c116"})
# Paragraphs that are the editors' though printed in a text class, by id: Robertson's
# summary at the head of each Part of De Synodis, and his note closing it.
EDITOR_NOTES = frozenset({"xxii.ii.i-p4", "xxii.ii.ii-p2", "xxii.ii.iii-p2",
                          "xxii.ii.iii-p103", "xxii.ii.iii-p104", "xxii.ii.iii-p105"})
# Lines a work prints over a text that are its own, kept and marked (level 2): the title
# of the first Festal Letter, and the Syriac collector's note over the fourth.
HEADINGS = {"xxv.iii.iii.i-p3": 2, "xxv.iii.iii.iv-p2": 2,
            # The Defence of Dionysius's transmitted title, over its first section.
            "xv.ii-p3": 2,
            # The record of the Arians' petitions to Jovian: its own headings.
            "xxv.iii.iv.xi-p25": 2, "xxv.iii.iv.xi-p27": 2, "xxv.iii.iv.xi-p29": 2}
# The Circular to the Bishops of Egypt prints its section summaries in a text class.
_TEXT_CLASS_SUMMARIES = frozenset({"xvii.ii"})
# Head lines printed in a text class, by id: the editors' captions over the documents
# (De Synodis's "Interpretation of the Letter", the Deposition's "A Copy."), and the
# Letter to Jovian's inner title and appendix line.
LINES = frozenset({"viii.ii-p3", "viii.ii-p7", "ix.ii-p3", "ix.ii-p14", "xiii.ii.i.i-p3",
                   # The editors' captions over Ursacius and Valens's letter to Julius and
                   # over Hemerius's, printed in a text class.
                   "xiii.ii.i.iv-p45", "xiii.ii.ii.ii-p91",
                   "xxv.iii.iv.xi-p2",
                   "xxii.ii.iii-p96", "xxv.iii.iv.xi-p5", "xxv.iii.iv.xi-p22",
                   # The captions over the Council of Ariminum's letter and decree, with
                   # De Synodis's section numbers 10 and 11: the chapter labels carry them.
                   "xxii.ii.i-p48", "xxii.ii.i-p56",
                   # The Historia Acephala's caption over the exposition it quotes.
                   "xxv.ii.ii-p49"})
# Festal Letters known only by their opening words, which the head line quotes ("…of which
# the commencement is, ‘Again the season of the day of the living Passover.’"): the head
# line stays for those words, and only what precedes them is cut, by paragraph id
# (`church_fathers._NpnfEditor`).
OPENINGS = frozenset({"xxv.iii.iii.xix-p1", "xxv.iii.iii.xxii-p1", "xxv.iii.iii.xxix-p1"})
# A letter's head line: "Letter I.—For 329. …", "From Letter XXII.—(For 350.)", "*XII.—…",
# "Letter XLVI.—Letter to the Mareotis from Sardica, a.d. 343–4.", "Another Fragment."
_LETTER = re.compile(r"^(?:From )?(?:Letter |\*)([IVXLC]+)\.—\s*(.*)$")
_FRAGMENT = re.compile(r"^Another Fragment\.?$")
# A part line over a Part's first chapter: "Part I.", "Part II. History of Arian Opinions."
_PART = re.compile(r"^Part ([IVXLC]+)\.")


def _body(w: AthWork, block) -> bool:
    """Whether a paragraph is text (the author's or a document's), not a head line."""
    return _role(w, block) == "body"


def _role(w: AthWork, block) -> str:
    """What a paragraph is: "line" (a head line, dropped), "note" (the editors', dropped),
    "summary" (a section's summary, dropped), "chapter" (Newman's chapter line), "letter"
    (a letter's head line), "heading" (kept, marked) or "body". Raises on a class it does
    not know, so every kind of paragraph the volume prints is decided here."""
    t = _text(block)
    cls = block.get("class")
    pid = block.get("id")
    if pid in EDITOR_NOTES:
        return "note"
    if pid in HEADINGS:
        return "heading"
    if pid in LINES or cls == "c2" or re.fullmatch(r"[—_\-\s]+", t):
        return "line"
    if cls in _LINE_CLASSES:
        return "line"
    if w.kind == "letters" and (_LETTER.match(t) or _FRAGMENT.match(t)) and len(t) < 300:
        return "letter"
    if _CHAPTER.match(t) and cls in ("c41", "c88"):
        return "chapter"
    if _summary(block, {"c41", "c80", "c88", "c107", "c108"}
                | ({"c11"} if w.div in _TEXT_CLASS_SUMMARIES else set())):
        return "summary"
    if cls in _CAPTION_CLASSES and len(t) < 160:
        return "line"
    if cls in _BODY_CLASSES:
        return "body"
    raise ValueError(f"{pid}: an unread paragraph ({cls}) {t[:60]!r}")


# Newman's chapter titles that print no short title in small capitals before the italic
# summary, by div: the summary's own opening.
CHAPTER_TITLE_FIX = {"xiv.ii.iii": "Two Senses of the Word Son"}


def _chapter_title(block, div_id: str) -> str:
    """The title of Newman's chapter line, without "Chapter N.—" and the italic summary
    after it: "Chapter VI.—Authorities in Support of the Council. Theognostus; …" ->
    "Authorities in Support of the Council"."""
    if div_id in CHAPTER_TITLE_FIX:
        return CHAPTER_TITLE_FIX[div_id]
    parts = [block.text or ""]
    for child in block:
        if child.tag == "i":
            break
        if child.tag != "note":
            parts.append("".join(child.itertext()))
        parts.append(child.tail or "")
    text = " ".join("".join(parts).split())
    text = re.sub(r"^Chapter [IVXLC]+\.?\s*—\s*", "", text).strip(" .")
    if not text:
        italic = block.find("i")
        text = " ".join("".join(italic.itertext()).split()).strip(" .") if italic is not None \
            else ""
    return text


def _letter_title(text: str) -> str:
    """"Letter to the Mareotis from Sardica, a.d. 343–4." -> "To the Mareotis from
    Sardica"; "For 329. Easter-day xi Pharmuthi; …" -> "For 329"; "(For 350.)" -> "For
    350"."""
    t = text.strip()
    m = re.match(r"^\(?(?:Probably )?[Ff]or (\d+)(?: A\.D\.| a\.d\.)?\.?\)?", t)
    if m:
        rest = t[m.end():].strip(" .")
        return f"For {m.group(1)}" + (f". {rest}" if rest.startswith("To ") else "")
    t = re.sub(r"^Letter to ", "To ", t)
    t = re.sub(r"[.,]?\s*\(?(?:Written )?(?:before |about )?(?:A\.D\.|a\.d\.)?\s*\d{3}"
               r"(?:[–-]\d+)?(?: or \d+)?(?: A\.D\.| a\.d\.)?\)?\.?$", "", t)
    return t.strip(" .")


# The letter a Festal Letter fragment printed only as "Another Fragment." belongs to: the
# last letter numbered before it (`prepare` resets it per work).
_last_letter: list = []
# The title a Festal Letter carries under its date, where it prints one worth a label.
LETTER_TITLES = {"xxv.iii.iii.xxv": "Of the particular books and their number, which are "
                                    "accepted by the Church"}
# A work's first section, printed with no summary, by its div.
FIRST_SECTION = {"xxiii.ii": "Section 1"}


def _head(w: AthWork, div, kind) -> Head:
    """The head of one chapter div: its label (`number`, `title`) and what it drops."""
    blocks = [b for b in direct_blocks(div) if _text(b)]
    div_id = div.get("id")
    head = Head(None, "")
    if isinstance(kind, Doc):
        head.title = kind.title
    for k, b in enumerate(blocks):
        role = _role(w, b)
        t = _text(b)
        if role == "line":
            m = _PART.match(t)
            if m and w.kind == "parts" and not isinstance(kind, Doc):
                head.number = f"Part {m.group(1)}"
            head.lines.append(b)
        elif role == "note":
            head.notes.append(b)
        elif role == "heading":
            head.headings.append((b, HEADINGS[b.get("id")]))
        elif role == "letter":
            m = _LETTER.match(t)
            if m:
                head.number = f"Letter {m.group(1)}"
                _last_letter[:] = [head.number, 1]
                title = _letter_title(m.group(2))
                if t.startswith("From "):
                    title = "Fragment" + (f", {title[0].lower()}{title[1:]}" if title else "")
                if div_id in LETTER_TITLES:
                    title = f"{title}. {LETTER_TITLES[div_id]}"
                head.letter = (head.number, title)
                head.title = head.title or title
                if b.get("id") in OPENINGS:
                    continue            # its opening words stay; the rest is cut as a span
            else:
                # "Another Fragment." of the letter before it: its second, third…
                _last_letter[1] += 1
                head.number = _last_letter[0]
                head.title = head.title or ("Second", "Third", "Fourth")[_last_letter[1] - 2] \
                    + " fragment"
            head.lines.append(b)
        elif role == "chapter":
            if w.kind in ("chapters", "discourses"):
                head.number = f"Chapter {_CHAPTER.match(t).group(1)}"
                head.title = head.title or _chapter_title(b, div_id)
            head.lines.append(b)
        elif role == "summary":
            number = SECTION_FIX.get(div_id) or _section_number(t)
            if head.number is None and w.kind != "parts" and not isinstance(kind, Doc) \
                    and not any(_body(w, x) for x in blocks[:k]):
                head.number = number
            head.summaries.append(b)
    if isinstance(kind, Doc):
        return head
    title = " ".join((div.get("title") or "").split()).rstrip(" .")
    if w.kind == "parts" and head.number:
        head.title = title
    elif w.kind in ("sections", "inline") and head.number is None:
        head.number = FIRST_SECTION.get(div_id) or SECTION_STARTS.get(
            div_id.replace("/part-", "-")) or (
            title if re.fullmatch(r"Section \d+", title) else None)
    elif w.kind == "plain" and div_id == w.div:
        head.title = w.title
    elif w.kind in ("antony", "chapters") and not head.number and not head.title:
        head.title = title
    if w.kind == "sections" and head.number and re.fullmatch(r"Section \d+", head.number) \
            and div.get("n") and head.number != f"Section {div.get('n')}":
        raise ValueError(f"{div_id}: {head.number}, but the div is section {div.get('n')}")
    return head
