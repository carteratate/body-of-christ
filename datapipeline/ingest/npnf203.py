"""NPNF2-03 (1892): Jerome's and Gennadius's Lives of Illustrious Men, Jerome's Apology against
Rufinus, and Pope Anastasius's letter on Rufinus (5.6a, the expansion sweep's section 5;
Carter, 8 Dec 2026).

Rufinus's works are read too, those written before 401 (`RUFINUS`): R1's method, his
communion ending with Pope Anastasius I's letter of 401 (Carter, 9 Dec 2026; Decision log
"Rule A: Rufinus, Socrates, Sozomen and Theodoret (5.6a)"). Each opens with the editor's
account of its date and occasion, which goes (`EDITOR_BLOCKS`), as does the editor's
preface to the Creed, with the Creed of Aquileia he sets out in Latin and English. The works
are read through `ingest.church_fathers.NPNF_WORKS` with `style="npnf203"`.

How the volume prints a chapter's head: in the Lives, a "Chapter I." line over the entry
(the writer's name opens its first sentence and stays); over a work, its number and title
lines and a rule line. In the Apology, each chapter's title is the editor's summary (the
label carries it, as in ANF III), and the editor's matter opening each book goes
(`SKIP`): Book I's date line, account of the documents and chapter summaries, Book II's
"Summary of the Chapters", Book III's preface and summaries. Over the letter, the editor's
paragraph on its date and occasion goes (`EDITOR_BLOCKS`; rule G).
"""
from __future__ import annotations

import re

from ingest.common import direct_blocks
from ingest.quoted_documents import Head, Quote, QuotedDocuments
from ingest.quoted_documents import text as _text

FILE = "npnf203.xml"

# The works read, by div: (title, author).
WORKS = (
    ("v.iii", "Lives of Illustrious Men", "Jerome"),
    # Gennadius's continuation, titled so the two works do not share a title.
    ("v.iv", "Lives of Illustrious Men, Continued from Jerome", "Gennadius of Marseilles"),
    ("vi.x", "Letter to John of Jerusalem concerning Rufinus", "Pope Anastasius I"),
    ("vi.xii", "Apology against Rufinus", "Jerome"),
)
# Rufinus's works before 401 (Quasten, Patrología III, pp. 294-298): (div, title, year).
RUFINUS = (
    ("vi.v", "Preface to the Translation of Pamphilus's Defence of Origen", 397),
    ("vi.vi", "On the Adulteration of the Works of Origen", 397),
    ("vi.vii", "Preface to the Translation of Origen's First Principles", 398),
    ("vi.viii", "Preface to Book III of Origen's First Principles", 398),
    ("vi.ix", "Apology to Anastasius", 400),
    ("vi.xiii", "A Commentary on the Apostles' Creed", 400),
    ("vi.xv", "Preface to the Translation of the Sayings of Xystus", 400),
)
# Theodoret's works (Carter, 9 Dec 2026): the History, the Eranistes and the letters
# before the Ephesus dossier: (div, title). Letters are works of the document.
THEODORET = (
    ("iv.viii", "The Ecclesiastical History of Theodoret"),
    ("iv.ix", "Eranistes"),
    ("iv.x", "Letters of Theodoret"),
)
# Left out of Theodoret: the Counter-statements to Cyril's anathemas (iv.vii) and Cyril's
# anathemas the volume prints before them (iv.vi), and the Ephesus dossier that closes the
# letters, printed CL to CLXXXI (divs iv.x.cli to iv.x.clxxxii), the writings against
# Ephesus that Constantinople II condemned (rule A). Divs iv.x.cxlix and iv.x.cl are the
# editor's notes on letters CXLVIII and CXLIX that the volume does not print (rule G).
THEODORET_SKIP = frozenset({"iv.x.cxlix", "iv.x.cl"}
                           | {f"iv.x.{n}" for n in (
                               "cli clii cliii cliv clv clvi clvii clviii clix clx clxi "
                               "clxii clxiii clxiv clxv clxvi clxvii clxviii clxix clxx "
                               "clxxi clxxii clxxiii clxxiv clxxv clxxvi clxxvii clxxviii "
                               "clxxix clxxx clxxxi clxxxii").split()})


def _roman(n: int) -> str:
    out = ""
    for value, letters in ((100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"),
                           (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + letters, n - value
    return out


# Theodoret's works as the checks read them (`checks.source_text`): the History, the
# Eranistes, and the letters before the dossier but for the editor's two notes.
THEODORET_SOURCE_DIVS = ("iv.viii", "iv.ix") + tuple(
    d for d in (f"iv.x.{_roman(n)}" for n in range(1, 151)) if d not in THEODORET_SKIP)
# Left out under rule A, written after 401 (Quasten): the preface to the Benedictions of
# the Patriarchs (vi.iii, vi.iv; 408), the Apology against Jerome (vi.xi; 401), the preface
# to the Recognitions (vi.xiv; 406), the two books added to Eusebius's History (vi.xvi;
# 402-403), the prefaces to Origen on Psalms 36 to 38 (vi.xvii; 401), on Romans (vi.xviii,
# vi.xix; about 406) and on Numbers (vi.xx; about 410).
# The editor's matter opening each book of the Apology, and the list of authors over
# Gennadius's work, which the volume says is "in a few mss. only" (not his).
SKIP = frozenset({"vi.xii.i.i", "vi.xii.ii.i", "vi.xii.iii.i", "v.iv.i",
                  # The editor's preface to the Creed, with the Creed of Aquileia.
                  "vi.xiii.i"})
# The editor's paragraph over Anastasius's letter (its date and occasion).
EDITOR_BLOCKS = frozenset({"vi.x-p4",
                           # Over each of Rufinus's works, the editor's account of it.
                           "vi.v-p3", "vi.v-p6", "vi.vi-p7", "vi.vii-p5", "vi.viii-p3",
                           "vi.ix-p5", "vi.xv-p3"})
# Head lines: a work's number, title and rule lines, a "Preface." or "Chapter I." line.
LINE_CLASSES = frozenset({"c27", "c45", "c23", "c46", "c65", "c8", "c2",
                          # Over Rufinus's works: title, "otherwise", rule and date lines.
                          "c49", "c68", "c41", "c56", "c69",
                          # Theodoret's Letter CXXX alone sets its number line in c61.
                          "c61"})
# Over Theodoret's first letter, only there: the collection's title lines and the letter's
# number line (c48 is also the class of Rufinus's salutation to Apronianus, which is text).
_LETTER_LINE_CLASSES = frozenset({"c34", "c48"})
# "Chapter I." alone (the Lives, the Apology), or with its title ("Chapter II.—List of the
# Principal Bishops", Theodoret's History).
_CHAPTER = re.compile(r"^Chapter\s+([IVXLC]+|\d+)\.?(?:\s*—.*)?$")
# Theodoret's letters: "IV. Festal.", "CXIII. (a).From Pope Leo to Theodoret."
_LETTER = re.compile(r"^([IVXLC]+)\.\s*(\(a\))?")


def _carried(elem, parent) -> int:
    count = 0
    for c in (parent if parent is not None else [elem]):
        if c.get("type") != elem.get("type"):
            continue
        n = (c.get("n") or "").strip()
        count = int(n) if n.isdigit() else count + 1
        if c is elem:
            break
    return count


_REPEATED_NUMBER = re.compile(r"^Secti?(?:on|no)\s+\d+\.?\s*")
_RUFINUS_TITLES = {div: title for div, title, _ in RUFINUS if div != "vi.xiii"}


def head(elem, parent_map) -> Head:
    """The number, title and head lines of a chapter of NPNF2-03's works read here."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines, notes = [], [b for b in blocks if b.get("id") in EDITOR_BLOCKS]
    for b in blocks:
        if b.get("id") in EDITOR_BLOCKS:
            continue
        if b.get("class") not in LINE_CLASSES and not (
                b.get("class") in _LETTER_LINE_CLASSES
                and (elem.get("id") or "").startswith("iv.x.")):
            break
        lines.append(b)
    title = " ".join((elem.get("title") or "").split()).rstrip(" .")
    number = None
    n = (elem.get("n") or "").strip()
    parent = parent_map.get(elem)
    if elem.get("type") in ("Chapter", "Section"):
        # The Apology's chapters and the Creed's sections carry a number only here and
        # there: each without one follows the last numbered before it (Book II prints its
        # chapters 26 to 32 only as an editor's note, so the div after them is numbered 33).
        number = f"{elem.get('type')} {n or _carried(elem, parent)}"
        # Many of the Creed's div titles repeat the number ("Section 4. I Believe…", once
        # misspelt "Sectino 27"); the label prints it once.
        title = _REPEATED_NUMBER.sub("", title)
    if elem.get("id") in _RUFINUS_TITLES:
        # A short work of Rufinus's is one passage or a few under one head: the label is
        # the work's title, not the volume's heading ("Translation of Pamphilus' Defence
        # of Origen", which reads as Pamphilus's own text).
        title = _RUFINUS_TITLES[elem.get("id")]
    for b in lines:
        if (m := _CHAPTER.match(_text(b))):
            number = f"Chapter {m.group(1)}"
        elif elem.get("type") == "Letter" and (m := _LETTER.match(_text(b))):
            number = f"Letter {m.group(1)}" + (f" {m.group(2)}" if m.group(2) else "")
    # Theodoret's prologue: "Prologue.--Design of the History".
    title = title.replace(".--", ". ")
    over = " ".join((parent.get("title") or "").split()).rstrip(" .") if parent is not None else ""
    if number and over.startswith("Book "):
        number = f"{over}, {number}"
    elif number is None and over.startswith("Book ") and title.startswith("Prologue"):
        number = over
    if elem.get("type") in ("Dialogue", "Demonstration"):
        # The Eranistes: only the first dialogue and demonstration carry their number.
        number = f"{elem.get('type')} {_ROMAN[_carried(elem, parent)]}"
    return Head(number, title, lines, notes)


_ROMAN = {1: "I", 2: "II", 3: "III"}


# ------------------------------------------------------------------ quoted documents

# The documents Theodoret quotes whole (5.6a, 10 Dec 2026; Carter, 9 Dec 2026: "Credit every
# quoted document to its writer"), read chapter by chapter: in the History the letters,
# synodal letters and creeds, and in the Eranistes the Fathers' words quoted in the speeches
# and each dialogue's florilegium, every testimony with its printed heading lines. Left out,
# on NPNF2-02's bar, quotations of one sentence inside the narrative or a speech (Gregory of
# Nazianzus and Flavian in Dialogue I). A document under a heading the volume prints
# ("Synodical Epistle.") takes it as a head line. A title the Eranistes repeats is numbered through
# the document ("(2)"), so each work's is its own. Voices: a document by a writer rule A leaves out that
# Theodoret records is condemned: Arius, Eusebius of Nicomedia, the creed of Nike and the
# Constantinople synod of 360 against Aetius, Eusebius of Caesarea (Decision log "Eusebius's
# letter on Nicaea (5.6a)"), and in the Eranistes Apollinaris, whom Theodoret cites as a
# witness the Eranistes' own side concedes, not to refute him. Not voiced: Eusebius of Emesa,
# whom Theodoret calls an Arian but no Church act names.
QUOTES: tuple[Quote, ...] = (
# The History.
    Quote('iv.viii.i.iv', 'p2', 'p86', 'Alexander of Alexandria', 'Letter of Alexander of Alexandria to Alexander of Constantinople'),
    Quote('iv.viii.i.v', 'p2', 'p4', 'Arius', 'Letter of Arius to Eusebius of Nicomedia', voice='condemned'),
    Quote('iv.viii.i.vi', 'p2', 'p10', 'Eusebius of Nicomedia', 'Letter of Eusebius of Nicomedia to Paulinus of Tyre', voice='condemned'),
    Quote('iv.viii.i.viii', 'p4', 'p4', 'Eustathius of Antioch', 'Extract from Eustathius of Antioch on the Council of Nicaea'),
    Quote('iv.viii.i.viii', 'p8', 'p26', 'Athanasius of Alexandria', 'Extract from the Letter of Athanasius to the Africans on the Nicene Terms'),
    Quote('iv.viii.i.ix', 'p4', 'p9', 'Council of Nicaea', 'Synodal Letter of the Council of Nicaea to the Church of Alexandria', heads=('p4',)),
    Quote('iv.viii.i.x', 'p3', 'p6', 'Constantine I', 'Letter of Constantine I to the Churches on the Council of Nicaea'),
    Quote('iv.viii.i.xii', 'p3', 'p22', 'Eusebius of Caesarea', 'Letter of Eusebius of Caesarea to His Church on the Council of Nicaea', voice='condemned', heads=('p3',)),
    Quote('iv.viii.i.xiii', 'p5', 'p5', 'Eusebius of Caesarea', 'Extract from the Life of Constantine by Eusebius of Caesarea on the Council of Nicaea', voice='condemned'),
    Quote('iv.viii.i.xiii', 'p7', 'p7', 'Eusebius of Caesarea', 'Extract from the Life of Constantine by Eusebius of Caesarea on the Return of the Bishops', voice='condemned'),
    Quote('iv.viii.i.xiv', 'p6', 'p6', 'Athanasius of Alexandria', 'Extract from the Letter of Athanasius on the Death of Arius'),
    Quote('iv.viii.i.xv', 'p3', 'p4', 'Constantine I', 'Letter of Constantine I to Eusebius of Caesarea on the Building of Churches'),
    Quote('iv.viii.i.xvi', 'p2', 'p3', 'Constantine I', 'Letter of Constantine I to Eusebius of Caesarea on Copies of the Holy Scriptures'),
    Quote('iv.viii.i.xvii', 'p2', 'p4', 'Constantine I', 'Letter of Constantine I to Macarius of Jerusalem on the Church of the Holy Sepulchre'),
    Quote('iv.viii.i.xx', 'p2', 'p8', 'Constantine I', 'Letter of Constantine I to the Nicomedians against Eusebius and Theognis'),
    Quote('iv.viii.i.xxv', 'p3', 'p16', 'Constantine I', 'Letter of Constantine I to Shapur II, King of Persia, on the Christians'),
    Quote('iv.viii.i.xxvi', 'p7', 'p8', 'Constantine I', 'Letter of Constantine I to the Church of Alexandria (Closing Portion)', heads=('p7',)),
    Quote('iv.viii.i.xxviii', 'p3', 'p9', 'Constantine I', 'Letter of Constantine I to the Council of Tyre'),
    Quote('iv.viii.ii.i', 'p5', 'p7', 'Constantine II', 'Letter of Constantine II to the Church of Alexandria on the Return of Athanasius', heads=('p5',)),
    Quote('iv.viii.ii.vi', 'p6', 'p54', 'Council of Sardica', 'Synodal Letter of the Council of Sardica to All Bishops', heads=('p6',)),
    Quote('iv.viii.ii.ix', 'p4', 'p5', 'Constantius II', 'Letter of Constantius II to Athanasius Inviting His Return'),
    Quote('iv.viii.ii.x', 'p4', 'p4', 'Athanasius of Alexandria', 'Extract from the Defence of His Flight by Athanasius on the Attack on the Church', starts='“Let the circumstances of my retreat be investigated,'),
    Quote('iv.viii.ii.xi', 'p7', 'p10', 'Athanasius of Alexandria', 'Extract from Athanasius on the Persecution under George of Alexandria'),
    Quote('iv.viii.ii.xi', 'p14', 'p14', 'Athanasius of Alexandria', 'Extract from the Letter of Athanasius to the Virgins', starts='“Let none of you be grieved although these impious heretics'),
    Quote('iv.viii.ii.xii', 'p4', 'p4', 'Athanasius of Alexandria', 'Extract from the Defence of His Flight by Athanasius on the Exiled Bishops', starts='“Who,” he writes, “can narrate such atrocities'),
    Quote('iv.viii.ii.xii', 'p12', 'p12', 'Athanasius of Alexandria', 'Extract from the Defence of His Flight by Athanasius on the Plots of the Arians', starts='“Did any one,” said he, “whom they persecuted'),
    Quote('iv.viii.ii.xiii', 'p3', 'p31', 'Anonymous', 'Record of the Conference between Liberius and Constantius II'),
    Quote('iv.viii.ii.xv', 'p7', 'p15', 'Council of Ariminum', 'First Letter of the Council of Ariminum to Constantius II', heads=('p7',)),
    Quote('iv.viii.ii.xv', 'p17', 'p19', 'Council of Ariminum', 'Second Letter of the Council of Ariminum to Constantius II', heads=('p17',)),
    Quote('iv.viii.ii.xvi', 'p6', 'p7', 'Council of Nike (359)', 'Creed of the Synod of Nike in Thrace', voice='condemned', heads=('p6',)),
    Quote('iv.viii.ii.xvii', 'p8', 'p16', 'Council of Rome (c. 371)', 'Synodal Letter of Damasus I and the Synod of Rome to the Bishops of Illyricum'),
    Quote('iv.viii.ii.xviii', 'p2', 'p6', 'Athanasius of Alexandria', 'Extract from the Letter of Athanasius to the Africans on the Council of Ariminum', starts='“Under these circumstances who will tolerate any mention', ends='that it is wrong to attribute Substance or Essence to God.'),
    Quote('iv.viii.ii.xxiv', 'p3', 'p12', 'Council of Constantinople (360)', 'Synodal Letter of the Council of Constantinople (360) to George of Alexandria against Aetius', voice='condemned', heads=('p3',)),
    Quote('iv.viii.iv.iii', 'p2', 'p8', 'Athanasius of Alexandria', 'Synodal Letter of Athanasius and the Synod of Alexandria (363) to Jovian'),
    Quote('iv.viii.iv.vii', 'p5', 'p24', 'Valentinian I, Valens and Gratian', 'Letter of Valentinian I, Valens and Gratian to the Bishops of Asia and Phrygia on the Homoousion', starts='The mighty emperors, ever august, augustly victorious,'),
    Quote('iv.viii.iv.viii', 'p2', 'p16', 'Council of Illyricum (c. 375)', 'Synodal Letter of the Council of Illyricum to the Bishops of Asia and Phrygia'),
    Quote('iv.viii.iv.xix', 'p2', 'p42', 'Peter II of Alexandria', 'Letter of Peter II of Alexandria on the Persecution under Lucius (Extracts)'),
    Quote('iv.viii.v.ix', 'p2', 'p14', 'Council of Constantinople (382)', 'Synodal Letter of the Council of Constantinople (382) to Damasus and the Western Bishops'),
    Quote('iv.viii.v.x', 'p3', 'p7', 'Damasus I', 'Letter of Damasus I to the Eastern Bishops against Apollinaris and Timothy', heads=('p3',)),
    Quote('iv.viii.v.xi', 'p3', 'p30', 'Damasus I', 'Tome of Damasus: Confession of Faith Sent to Paulinus'),
    Quote('iv.viii.v.xv', 'p2', 'p2', 'Theodosius I', 'Letter of Theodosius I to Valentinian II', starts='You must not be astonished if to you has come panic'),
# The Eranistes: the quotations in the speeches, then each dialogue's florilegium.
    Quote('iv.ix.ii', 'p384', 'p384', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus', starts='“The expression of John', ends='that He is said to have been made flesh.”'),
    Quote('iv.ix.ii', 'p395', 'p395', 'Ambrose', 'Ambrose, On the Incarnation of the Lord, against the Apollinarians', starts='“It is written that the Word was made flesh.'),
    Quote('iv.ix.ii', 'p399', 'p399', 'Gelasius of Caesarea', 'Gelasius of Caesarea, Homily on the Festival of the Epiphany', starts='“Learn the truth from the words of John the Fisherman'),
    Quote('iv.ix.ii', 'p406', 'p406', 'John Chrysostom', 'John Chrysostom, Testimony', starts='“When you hear that the Word was made flesh'),
    Quote('iv.ix.ii', 'p412', 'p412', 'Severian of Gabala', 'Severian of Gabala, Testimony'),
    Quote('iv.ix.ii', 'p418', 'p420', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Smyrnaeans', heads=('p418', 'p419'), head_starts='Testimony of Saint Ignatius'),
    Quote('iv.ix.ii', 'p424', 'p425', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Smyrnaeans (2)', heads=('p424',)),
    Quote('iv.ix.ii', 'p427', 'p428', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Smyrnaeans (3)', heads=('p427',)),
    Quote('iv.ix.ii', 'p431', 'p432', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Ephesians', heads=('p431',)),
    Quote('iv.ix.ii', 'p435', 'p436', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Ephesians (2)', heads=('p435',)),
    Quote('iv.ix.ii', 'p438', 'p439', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Ephesians (3)', heads=('p438',)),
    Quote('iv.ix.ii', 'p441', 'p442', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Trallians', heads=('p441',)),
    Quote('iv.ix.ii', 'p444', 'p445', 'Irenaeus', 'Irenaeus, Against Heresies, Book III', heads=('p444',)),
    Quote('iv.ix.ii', 'p448', 'p449', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (2)', heads=('p448',)),
    Quote('iv.ix.ii', 'p451', 'p452', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (3)', heads=('p451',)),
    Quote('iv.ix.ii', 'p454', 'p455', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (4)', heads=('p454',)),
    Quote('iv.ix.ii', 'p463', 'p464', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (5)', heads=('p463',)),
    Quote('iv.ix.ii', 'p467', 'p468', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (6)', heads=('p467',)),
    Quote('iv.ix.ii', 'p471', 'p472', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (7)', heads=('p471',)),
    Quote('iv.ix.ii', 'p475', 'p477', 'Hippolytus', 'Hippolytus, Discourse on “The Lord Is My Shepherd”', heads=('p475',)),
    Quote('iv.ix.ii', 'p479', 'p480', 'Hippolytus', 'Hippolytus, Discourse on Elkanah and Hannah', heads=('p479',)),
    Quote('iv.ix.ii', 'p481', 'p482', 'Hippolytus', 'Hippolytus, Discourse on Elkanah and Hannah (2)', heads=('p481',)),
    Quote('iv.ix.ii', 'p483', 'p484', 'Hippolytus', 'Hippolytus, Discourse on Elkanah and Hannah (3)', heads=('p483',)),
    Quote('iv.ix.ii', 'p485', 'p487', 'Hippolytus', 'Hippolytus, Discourse on the Beginning of Isaiah', heads=('p485',)),
    Quote('iv.ix.ii', 'p488', 'p490', 'Methodius of Olympus', 'Methodius of Olympus, Discourse on the Martyrs', heads=('p488',)),
    Quote('iv.ix.ii', 'p491', 'p492', 'Eustathius of Antioch', 'Eustathius of Antioch, Interpretation of Psalm XVI', heads=('p491',)),
    Quote('iv.ix.ii', 'p493', 'p494', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Soul', heads=('p493',)),
    Quote('iv.ix.ii', 'p495', 'p496', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Soul (2)', heads=('p495',)),
    Quote('iv.ix.ii', 'p497', 'p498', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Soul (3)', heads=('p497',)),
    Quote('iv.ix.ii', 'p500', 'p502', 'Eustathius of Antioch', 'Eustathius of Antioch, Sermon on “The Lord Created Me in the Beginning of His Way”', heads=('p500',)),
    Quote('iv.ix.ii', 'p503', 'p504', 'Eustathius of Antioch', 'Eustathius of Antioch, Sermon on “The Lord Created Me in the Beginning of His Way” (2)', heads=('p503',)),
    Quote('iv.ix.ii', 'p506', 'p507', 'Eustathius of Antioch', 'Eustathius of Antioch, Sermon on “The Lord Created Me in the Beginning of His Way” (3)', heads=('p506',)),
    Quote('iv.ix.ii', 'p508', 'p509', 'Eustathius of Antioch', 'Eustathius of Antioch, Interpretation of Psalm XCII', heads=('p508',)),
    Quote('iv.ix.ii', 'p510', 'p511', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Defence of Dionysius', heads=('p510',)),
    Quote('iv.ix.ii', 'p514', 'p515', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Defence of Dionysius (2)', heads=('p514',)),
    Quote('iv.ix.ii', 'p516', 'p517', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Oration on the Faith', heads=('p516',)),
    Quote('iv.ix.ii', 'p520', 'p521', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Oration on the Faith (2)', heads=('p520',)),
    Quote('iv.ix.ii', 'p523', 'p524', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Oration on the Faith (3)', heads=('p523',)),
    Quote('iv.ix.ii', 'p530', 'p531', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (2)', heads=('p530',)),
    Quote('iv.ix.ii', 'p534', 'p536', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (3)', heads=('p534',)),
    Quote('iv.ix.ii', 'p537', 'p538', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (4)', heads=('p537',)),
    Quote('iv.ix.ii', 'p540', 'p542', 'Basil of Caesarea', 'Basil of Caesarea, Interpretation of Psalm LX', heads=('p540', 'p541')),
    Quote('iv.ix.ii', 'p544', 'p545', 'Basil of Caesarea', 'Basil of Caesarea, On the Holy Spirit, to Amphilochius', heads=('p544',)),
    Quote('iv.ix.ii', 'p548', 'p549', 'Gregory of Nazianzus', 'Gregory of Nazianzus, First Letter to Cledonius', heads=('p548',)),
    Quote('iv.ix.ii', 'p555', 'p556', 'Gregory of Nazianzus', 'Gregory of Nazianzus, First Letter to Cledonius (2)', heads=('p555',)),
    Quote('iv.ix.ii', 'p559', 'p560', 'Gregory of Nyssa', 'Gregory of Nyssa, Sermon on Abraham', heads=('p559',)),
    Quote('iv.ix.ii', 'p564', 'p565', 'Gregory of Nyssa', 'Gregory of Nyssa, On the Perfection of Life', heads=('p564',)),
    Quote('iv.ix.ii', 'p567', 'p568', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius', heads=('p567',)),
    Quote('iv.ix.ii', 'p570', 'p571', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius (2)', heads=('p570',)),
    Quote('iv.ix.ii', 'p572', 'p573', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius (3)', heads=('p572',)),
    Quote('iv.ix.ii', 'p576', 'p577', 'Gregory of Nyssa', 'Gregory of Nyssa, First Discourse on the Beatitudes', heads=('p576',)),
    Quote('iv.ix.ii', 'p580', 'p581', 'Flavian of Antioch', 'Flavian of Antioch, Sermon on John the Baptist', heads=('p580',)),
    Quote('iv.ix.ii', 'p582', 'p583', 'Flavian of Antioch', 'Flavian of Antioch, On “The Spirit of the Lord Is upon Me”', heads=('p582',)),
    Quote('iv.ix.ii', 'p586', 'p588', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “My Father Is Greater than I”', heads=('p586',)),
    Quote('iv.ix.ii', 'p589', 'p591', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “The Son Can Do Nothing of Himself”', heads=('p589',)),
    Quote('iv.ix.ii', 'p594', 'p595', 'John Chrysostom', 'John Chrysostom, Speech after the Gothic Envoy Had Spoken', heads=('p594',)),
    Quote('iv.ix.ii', 'p596', 'p598', 'John Chrysostom', 'John Chrysostom, Discourse on the Festival of the Nativity', heads=('p596',)),
    Quote('iv.ix.ii', 'p602', 'p602', 'John Chrysostom', 'John Chrysostom, Discourse on the Festival of the Nativity (2)', starts='“And we assert that when the divine Word'),
    Quote('iv.ix.ii', 'p603', 'p604', 'John Chrysostom', 'John Chrysostom, Oration on the Lowly Words and Deeds of Christ', heads=('p603',)),
    Quote('iv.ix.ii', 'p611', 'p612', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary', voice='condemned', heads=('p611',)),
    Quote('iv.ix.ii', 'p613', 'p614', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (2)', voice='condemned', heads=('p613',)),
    Quote('iv.ix.ii', 'p615', 'p616', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (3)', voice='condemned', heads=('p615',)),
    Quote('iv.ix.ii', 'p617', 'p617', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (4)', voice='condemned', starts='“To be made flesh is to be made empty'),
    Quote('iv.ix.ii', 'p619', 'p619', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Little Work on the Faith', voice='condemned', starts='“We then believe that he was made flesh', ends='but in the spirit God.”'),
    Quote('iv.ix.ii', 'p619', 'p619', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony', voice='condemned', starts='“We confess the Son of God to have been made the Son of man'),
    Quote('iv.ix.iii', 'p648', 'p649', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Smyrnaeans (4)', starts='“I acknowledge and believe Him', heads=('p648',), opening='p649'),
    Quote('iv.ix.iii', 'p652', 'p653', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Smyrnaeans (5)', heads=('p652',)),
    Quote('iv.ix.iii', 'p654', 'p656', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (8)', heads=('p654', 'p655')),
    Quote('iv.ix.iii', 'p657', 'p658', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (9)', heads=('p657',)),
    Quote('iv.ix.iii', 'p660', 'p661', 'Irenaeus', 'Irenaeus, Against Heresies, Book IV', heads=('p660',)),
    Quote('iv.ix.iii', 'p663', 'p664', 'Irenaeus', 'Irenaeus, Against Heresies, Book IV (2)', heads=('p663',)),
    Quote('iv.ix.iii', 'p666', 'p667', 'Irenaeus', 'Irenaeus, Against Heresies, Book IV (3)', heads=('p666',)),
    Quote('iv.ix.iii', 'p668', 'p669', 'Irenaeus', 'Irenaeus, Against Heresies, Book V', heads=('p668',)),
    Quote('iv.ix.iii', 'p670', 'p672', 'Hippolytus', 'Hippolytus, On the Distribution of the Talents', heads=('p670',)),
    Quote('iv.ix.iii', 'p673', 'p675', 'Hippolytus', 'Hippolytus, Letter to a Certain Queen', heads=('p673',)),
    Quote('iv.ix.iii', 'p678', 'p679', 'Hippolytus', 'Hippolytus, Discourse on Elkanah and Hannah (4)', heads=('p678',)),
    Quote('iv.ix.iii', 'p681', 'p683', 'Hippolytus', 'Hippolytus, On the Great Psalm', heads=('p681',)),
    Quote('iv.ix.iii', 'p684', 'p685', 'Hippolytus', 'Hippolytus, On the Great Psalm (2)', heads=('p684',)),
    Quote('iv.ix.iii', 'p686', 'p687', 'Hippolytus', 'Hippolytus, On the Great Psalm (3)', heads=('p686',)),
    Quote('iv.ix.iii', 'p688', 'p689', 'Hippolytus', 'Hippolytus, Interpretation of Psalm II', heads=('p688',)),
    Quote('iv.ix.iii', 'p691', 'p692', 'Hippolytus', 'Hippolytus, On Psalm XXIV', heads=('p691',)),
    Quote('iv.ix.iii', 'p694', 'p696', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Titles of the Psalms', heads=('p694', 'p695')),
    Quote('iv.ix.iii', 'p697', 'p698', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Soul (4)', heads=('p697',)),
    Quote('iv.ix.iii', 'p699', 'p701', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Formed Me in the Beginning of His Ways”', heads=('p699',)),
    Quote('iv.ix.iii', 'p705', 'p706', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Formed Me in the Beginning of His Ways” (2)', heads=('p705',)),
    Quote('iv.ix.iii', 'p708', 'p709', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Formed Me in the Beginning of His Ways” (3)', heads=('p708',)),
    Quote('iv.ix.iii', 'p712', 'p715', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Second Discourse against Heresies', heads=('p712', 'p713')),
    Quote('iv.ix.iii', 'p716', 'p717', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (5)', heads=('p716',)),
    Quote('iv.ix.iii', 'p718', 'p719', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (6)', heads=('p718',)),
    Quote('iv.ix.iii', 'p720', 'p721', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Longer Discourse on the Faith', heads=('p720',)),
    Quote('iv.ix.iii', 'p727', 'p728', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Against the Arians', heads=('p727',)),
    Quote('iv.ix.iii', 'p730', 'p731', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Against the Arians (2)', heads=('p730',)),
    Quote('iv.ix.iii', 'p733', 'p734', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Against the Arians (3)', heads=('p733',)),
    Quote('iv.ix.iii', 'p735', 'p742', 'Ambrose', 'Ambrose, Exposition of the Faith', heads=('p735', 'p736')),
    Quote('iv.ix.iii', 'p743', 'p745', 'Ambrose', 'Ambrose, Testimony', heads=('p743',)),
    Quote('iv.ix.iii', 'p747', 'p749', 'Ambrose', 'Ambrose, Letter to the Emperor Gratian', heads=('p747',)),
    Quote('iv.ix.iii', 'p750', 'p752', 'Ambrose', 'Ambrose, Letter to the Emperor Gratian (2)', heads=('p750',)),
    Quote('iv.ix.iii', 'p755', 'p757', 'Ambrose', 'Ambrose, Testimony (2)', heads=('p755',)),
    Quote('iv.ix.iii', 'p759', 'p761', 'Ambrose', 'Ambrose, On the Incarnation of the Lord, against the Apollinarians (2)', heads=('p759',)),
    Quote('iv.ix.iii', 'p762', 'p763', 'Ambrose', 'Ambrose, On the Incarnation of the Lord, against the Apollinarians (3)', heads=('p762',)),
    Quote('iv.ix.iii', 'p764', 'p766', 'Ambrose', 'Ambrose, Against Apollinarius', heads=('p764',)),
    Quote('iv.ix.iii', 'p769', 'p771', 'Ambrose', 'Ambrose, Against Apollinarius (2)', heads=('p769',)),
    Quote('iv.ix.iii', 'p776', 'p778', 'Basil of Caesarea', 'Basil of Caesarea, Homily on Thanksgiving', heads=('p776', 'p777')),
    Quote('iv.ix.iii', 'p779', 'p780', 'Basil of Caesarea', 'Basil of Caesarea, Against Eunomius', heads=('p779',)),
    Quote('iv.ix.iii', 'p782', 'p787', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Discourse on the New Sunday', heads=('p782', 'p783')),
    Quote('iv.ix.iii', 'p789', 'p790', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Letter to Cledonius', heads=('p789',)),
    Quote('iv.ix.iii', 'p792', 'p793', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Letter to Cledonius (2)', heads=('p792',)),
    Quote('iv.ix.iii', 'p794', 'p795', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Second Discourse on the Son', heads=('p794',)),
    Quote('iv.ix.iii', 'p796', 'p797', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Discourse on the Theophany', heads=('p796',)),
    Quote('iv.ix.iii', 'p798', 'p799', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Discourse on the Theophany (2)', heads=('p798',)),
    Quote('iv.ix.iii', 'p800', 'p801', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Second Discourse on the Son (2)', heads=('p800',)),
    Quote('iv.ix.iii', 'p804', 'p805', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Second Discourse on the Son (3)', heads=('p804',)),
    Quote('iv.ix.iii', 'p807', 'p808', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Second Discourse on the Son (4)', heads=('p807',)),
    Quote('iv.ix.iii', 'p809', 'p811', 'Gregory of Nyssa', 'Gregory of Nyssa, Catechetical Discourse', heads=('p809', 'p810')),
    Quote('iv.ix.iii', 'p812', 'p813', 'Gregory of Nyssa', 'Gregory of Nyssa, Catechetical Discourse (2)', heads=('p812',)),
    Quote('iv.ix.iii', 'p814', 'p815', 'Gregory of Nyssa', 'Gregory of Nyssa, Catechetical Discourse (3)', heads=('p814',)),
    Quote('iv.ix.iii', 'p816', 'p817', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius (4)', heads=('p816',)),
    Quote('iv.ix.iii', 'p822', 'p823', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius (5)', heads=('p822',)),
    Quote('iv.ix.iii', 'p827', 'p830', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “My Father Is Greater than I” (2)', heads=('p827', 'p828')),
    Quote('iv.ix.iii', 'p831', 'p833', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “The Son Can Do Nothing of Himself” (2)', heads=('p831',)),
    Quote('iv.ix.iii', 'p835', 'p836', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “The Son Can Do Nothing of Himself” (3)', heads=('p835',)),
    Quote('iv.ix.iii', 'p838', 'p840', 'Theophilus of Alexandria', 'Theophilus of Alexandria, Against Origen', heads=('p838', 'p839')),
    Quote('iv.ix.iii', 'p841', 'p842', 'Theophilus of Alexandria', 'Theophilus of Alexandria, Against Origen (2)', heads=('p841',)),
    Quote('iv.ix.iii', 'p849', 'p851', 'John Chrysostom', 'John Chrysostom, Discourse Held in the Great Church', heads=('p849', 'p850')),
    Quote('iv.ix.iii', 'p852', 'p853', 'John Chrysostom', 'John Chrysostom, On the Beginning of Psalm XLII', heads=('p852',)),
    Quote('iv.ix.iii', 'p856', 'p857', 'John Chrysostom', 'John Chrysostom, On the Division of Tongues', heads=('p856',)),
    Quote('iv.ix.iii', 'p859', 'p860', 'John Chrysostom', 'John Chrysostom, Dogmatic Oration on the Lowly Words and Deeds of Christ', heads=('p859',)),
    Quote('iv.ix.iii', 'p862', 'p863', 'John Chrysostom', 'John Chrysostom, Against Those Who Say That Demons Rule Human Affairs', heads=('p862',)),
    Quote('iv.ix.iii', 'p864', 'p865', 'John Chrysostom', 'John Chrysostom, Against Those Who Say That Demons Rule Human Affairs (2)', heads=('p864',)),
    Quote('iv.ix.iii', 'p867', 'p868', 'John Chrysostom', 'John Chrysostom, Third Oration against the Jews', heads=('p867',)),
    Quote('iv.ix.iii', 'p869', 'p870', 'John Chrysostom', 'John Chrysostom, Discourse on the Ascension', heads=('p869',)),
    Quote('iv.ix.iii', 'p871', 'p872', 'John Chrysostom', 'John Chrysostom, Interpretation of the Epistle to the Ephesians', heads=('p871',)),
    Quote('iv.ix.iii', 'p873', 'p874', 'John Chrysostom', 'John Chrysostom, Interpretation of the Epistle to the Ephesians (2)', heads=('p873',)),
    Quote('iv.ix.iii', 'p875', 'p876', 'John Chrysostom', 'John Chrysostom, Interpretation of the Epistle to the Ephesians (3)', heads=('p875',)),
    Quote('iv.ix.iii', 'p878', 'p879', 'John Chrysostom', 'John Chrysostom, On the Gospel according to St. John', heads=('p878',)),
    Quote('iv.ix.iii', 'p882', 'p883', 'John Chrysostom', 'John Chrysostom, On the Gospel according to St. Matthew', heads=('p882',)),
    Quote('iv.ix.iii', 'p884', 'p885', 'John Chrysostom', 'John Chrysostom, On the Ascension of Christ', heads=('p884',)),
    Quote('iv.ix.iii', 'p886', 'p887', 'John Chrysostom', 'John Chrysostom, On the Ascension of Christ (2)', heads=('p886',)),
    Quote('iv.ix.iii', 'p890', 'p891', 'John Chrysostom', 'John Chrysostom, On the Ascension of Christ (3)', heads=('p890',)),
    Quote('iv.ix.iii', 'p892', 'p894', 'Flavian of Antioch', 'Flavian of Antioch, On the Gospel according to St. Luke', heads=('p892', 'p893')),
    Quote('iv.ix.iii', 'p895', 'p896', 'Flavian of Antioch', 'Flavian of Antioch, On the Theophany', heads=('p895',)),
    Quote('iv.ix.iii', 'p898', 'p901', 'Cyril of Jerusalem', 'Cyril of Jerusalem, Fourth Catechetical Oration, on the Ten Dogmas', heads=('p898', 'p899', 'p900')),
    Quote('iv.ix.iii', 'p905', 'p907', 'Antiochus of Ptolemais', 'Antiochus of Ptolemais, Testimony', heads=('p905',)),
    Quote('iv.ix.iii', 'p908', 'p910', 'Hilary of Poitiers', 'Hilary of Poitiers, On the Trinity, Book IX', heads=('p908',)),
    Quote('iv.ix.iii', 'p912', 'p915', 'Hilary of Poitiers', 'Hilary of Poitiers, On the Trinity, Book IX (2)', heads=('p912',)),
    Quote('iv.ix.iii', 'p916', 'p917', 'Hilary of Poitiers', 'Hilary of Poitiers, On the Trinity, Book IX (3)', heads=('p916',)),
    Quote('iv.ix.iii', 'p919', 'p921', 'Augustine', 'Augustine, Letter to Volusianus', heads=('p919', 'p920')),
    Quote('iv.ix.iii', 'p922', 'p924', 'Augustine', 'Augustine, Exposition of the Gospel according to John', heads=('p922',)),
    Quote('iv.ix.iii', 'p925', 'p926', 'Augustine', 'Augustine, Exposition of the Faith', heads=('p925',)),
    Quote('iv.ix.iii', 'p928', 'p931', 'Severian of Gabala', 'Severian of Gabala, On the Nativity of Christ', heads=('p928', 'p930')),
    Quote('iv.ix.iii', 'p932', 'p935', 'Atticus of Constantinople', 'Atticus of Constantinople, Letter to Eupsychius', heads=('p932', 'p934')),
    Quote('iv.ix.iii', 'p936', 'p939', 'Cyril of Alexandria', 'Cyril of Alexandria, Letter to Nestorius', heads=('p936', 'p937')),
    Quote('iv.ix.iii', 'p940', 'p942', 'Cyril of Alexandria', 'Cyril of Alexandria, Letter against the Orientals', heads=('p940',)),
    Quote('iv.ix.iii', 'p945', 'p946', 'Cyril of Alexandria', 'Cyril of Alexandria, Testimony', heads=('p945',)),
    Quote('iv.ix.iii', 'p947', 'p948', 'Cyril of Alexandria', 'Cyril of Alexandria, Testimony (2)', heads=('p947',)),
    Quote('iv.ix.iii', 'p951', 'p952', 'Cyril of Alexandria', 'Cyril of Alexandria, Interpretation of the Epistle to the Hebrews', heads=('p951',)),
    Quote('iv.ix.iii', 'p953', 'p954', 'Cyril of Alexandria', 'Cyril of Alexandria, Interpretation of the Epistle to the Hebrews (2)', heads=('p953',)),
    Quote('iv.ix.iii', 'p955', 'p956', 'Cyril of Alexandria', 'Cyril of Alexandria, Commentaries', heads=('p955',)),
    Quote('iv.ix.iii', 'p958', 'p959', 'Cyril of Alexandria', 'Cyril of Alexandria, On the Incarnation (Scholia)', heads=('p958',)),
    Quote('iv.ix.iii', 'p960', 'p961', 'Cyril of Alexandria', 'Cyril of Alexandria, Commentaries (2)', heads=('p960',)),
    Quote('iv.ix.iii', 'p966', 'p968', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (5)', voice='condemned', heads=('p966', 'p967')),
    Quote('iv.ix.iii', 'p969', 'p970', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (6)', voice='condemned', heads=('p969',)),
    Quote('iv.ix.iii', 'p971', 'p972', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (2)', voice='condemned', heads=('p971',)),
    Quote('iv.ix.iii', 'p973', 'p974', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (3)', voice='condemned', heads=('p973',)),
    Quote('iv.ix.iii', 'p975', 'p976', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (4)', voice='condemned', heads=('p975',)),
    Quote('iv.ix.iii', 'p977', 'p978', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (5)', voice='condemned', heads=('p977',)),
    Quote('iv.ix.iii', 'p979', 'p980', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (6)', voice='condemned', heads=('p979',)),
    Quote('iv.ix.iii', 'p982', 'p983', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (7)', voice='condemned', heads=('p982',)),
    Quote('iv.ix.iii', 'p984', 'p985', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (8)', voice='condemned', heads=('p984',)),
    Quote('iv.ix.iii', 'p986', 'p987', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (9)', voice='condemned', heads=('p986',)),
    Quote('iv.ix.iii', 'p988', 'p989', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (10)', voice='condemned', heads=('p988',)),
    Quote('iv.ix.iii', 'p990', 'p991', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (11)', voice='condemned', heads=('p990',)),
    Quote('iv.ix.iii', 'p992', 'p993', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Little Book on the Incarnation', voice='condemned', heads=('p992',)),
    Quote('iv.ix.iii', 'p997', 'p998', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Little Book on the Incarnation (2)', voice='condemned', heads=('p997',)),
    Quote('iv.ix.iii', 'p1001', 'p1002', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Little Book on the Incarnation (3)', voice='condemned', heads=('p1001',)),
    Quote('iv.ix.iii', 'p1004', 'p1005', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Little Book on the Incarnation (4)', voice='condemned', heads=('p1004',)),
    Quote('iv.ix.iii', 'p1006', 'p1007', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Little Book on the Incarnation (5)', voice='condemned', heads=('p1006',)),
    Quote('iv.ix.iv', 'p591', 'p593', 'Ignatius of Antioch', 'Ignatius of Antioch, Epistle to the Smyrnaeans (6)', heads=('p591', 'p592')),
    Quote('iv.ix.iv', 'p595', 'p597', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (10)', heads=('p595', 'p596')),
    Quote('iv.ix.iv', 'p603', 'p604', 'Irenaeus', 'Irenaeus, Against Heresies, Book III (11)', heads=('p603',)),
    Quote('iv.ix.iv', 'p605', 'p606', 'Irenaeus', 'Irenaeus, Against Heresies, Book V (2)', heads=('p605',)),
    Quote('iv.ix.iv', 'p607', 'p609', 'Hippolytus', 'Hippolytus, Letter to a Certain Queen (2)', heads=('p607', 'p608')),
    Quote('iv.ix.iv', 'p613', 'p614', 'Hippolytus', 'Hippolytus, Letter to a Certain Queen (3)', heads=('p613',)),
    Quote('iv.ix.iv', 'p615', 'p616', 'Hippolytus', 'Hippolytus, Discourse on the Two Thieves', heads=('p615',)),
    Quote('iv.ix.iv', 'p617', 'p618', 'Hippolytus', 'Hippolytus, Discourse on the Two Thieves (2)', heads=('p617',)),
    Quote('iv.ix.iv', 'p620', 'p621', 'Hippolytus', 'Hippolytus, Discourse on the Two Thieves (3)', heads=('p620',)),
    Quote('iv.ix.iv', 'p622', 'p624', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Soul (5)', heads=('p622', 'p623')),
    Quote('iv.ix.iv', 'p625', 'p626', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Soul (6)', heads=('p625',)),
    Quote('iv.ix.iv', 'p627', 'p629', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways”', heads=('p627',)),
    Quote('iv.ix.iv', 'p632', 'p633', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (2)', heads=('p632',)),
    Quote('iv.ix.iv', 'p635', 'p636', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (3)', heads=('p635',)),
    Quote('iv.ix.iv', 'p637', 'p638', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (4)', heads=('p637',)),
    Quote('iv.ix.iv', 'p640', 'p641', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (5)', heads=('p640',)),
    Quote('iv.ix.iv', 'p643', 'p644', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (6)', heads=('p643',)),
    Quote('iv.ix.iv', 'p645', 'p646', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (7)', heads=('p645',)),
    Quote('iv.ix.iv', 'p647', 'p648', 'Eustathius of Antioch', 'Eustathius of Antioch, Discourse on “The Lord Created Me in the Beginning of His Ways” (8)', heads=('p647',)),
    Quote('iv.ix.iv', 'p649', 'p650', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Titles of the Psalms of Degrees', heads=('p649',)),
    Quote('iv.ix.iv', 'p651', 'p652', 'Eustathius of Antioch', 'Eustathius of Antioch, On the Titles of the Psalms of Degrees (2)', heads=('p651',)),
    Quote('iv.ix.iv', 'p653', 'p654', 'Eustathius of Antioch', 'Eustathius of Antioch, Interpretation of Psalm XCII (2)', heads=('p653',)),
    Quote('iv.ix.iv', 'p657', 'p659', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (7)', heads=('p657', 'p658')),
    Quote('iv.ix.iv', 'p660', 'p661', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (8)', heads=('p660',)),
    Quote('iv.ix.iv', 'p662', 'p663', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Letter to Epictetus (9)', heads=('p662',)),
    Quote('iv.ix.iv', 'p664', 'p665', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Discourse on the Faith', heads=('p664',)),
    Quote('iv.ix.iv', 'p670', 'p671', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Discourse on the Faith (2)', heads=('p670',)),
    Quote('iv.ix.iv', 'p673', 'p674', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Discourse on the Faith (3)', heads=('p673',)),
    Quote('iv.ix.iv', 'p675', 'p676', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Greater Discourse on the Faith (4)', heads=('p675',)),
    Quote('iv.ix.iv', 'p678', 'p679', 'Athanasius of Alexandria', 'Athanasius of Alexandria, Discourse against the Arians', heads=('p678',)),
    Quote('iv.ix.iv', 'p683', 'p684', 'Athanasius of Alexandria', 'Athanasius of Alexandria, On the Incarnation', heads=('p683',)),
    Quote('iv.ix.iv', 'p685', 'p686', 'Athanasius of Alexandria', 'Athanasius of Alexandria, On the Incarnation (2)', heads=('p685',)),
    Quote('iv.ix.iv', 'p687', 'p688', 'Athanasius of Alexandria', 'Athanasius of Alexandria, On the Incarnation (3)', heads=('p687',)),
    Quote('iv.ix.iv', 'p690', 'p692', 'Athanasius of Alexandria', 'Athanasius of Alexandria, On the Incarnation (4)', heads=('p690',)),
    Quote('iv.ix.iv', 'p694', 'p696', 'Damasus I', 'Damasus I, Testimony', heads=('p694',)),
    Quote('iv.ix.iv', 'p697', 'p699', 'Ambrose', 'Ambrose, On the Catholic Faith', heads=('p697', 'p698')),
    Quote('iv.ix.iv', 'p700', 'p701', 'Ambrose', 'Ambrose, On the Catholic Faith (2)', heads=('p700',)),
    Quote('iv.ix.iv', 'p703', 'p704', 'Basil of Caesarea', 'Basil of Caesarea, Testimony', heads=('p703',)),
    Quote('iv.ix.iv', 'p707', 'p709', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Letter to Nectarius', heads=('p707', 'p708')),
    Quote('iv.ix.iv', 'p710', 'p711', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Letter to Nectarius (2)', heads=('p710',)),
    Quote('iv.ix.iv', 'p712', 'p713', 'Gregory of Nazianzus', 'Gregory of Nazianzus, First Letter to Cledonius (3)', heads=('p712',)),
    Quote('iv.ix.iv', 'p714', 'p715', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Discourse on the Son', heads=('p714',)),
    Quote('iv.ix.iv', 'p717', 'p718', 'Gregory of Nazianzus', 'Gregory of Nazianzus, Easter Discourse', heads=('p717',)),
    Quote('iv.ix.iv', 'p720', 'p722', 'Gregory of Nyssa', 'Gregory of Nyssa, Catechetical Oration', heads=('p720', 'p721')),
    Quote('iv.ix.iv', 'p723', 'p724', 'Gregory of Nyssa', 'Gregory of Nyssa, Catechetical Oration (2)', heads=('p723',)),
    Quote('iv.ix.iv', 'p725', 'p726', 'Gregory of Nyssa', 'Gregory of Nyssa, Catechetical Oration (3)', heads=('p725',)),
    Quote('iv.ix.iv', 'p727', 'p728', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius (6)', heads=('p727',)),
    Quote('iv.ix.iv', 'p729', 'p730', 'Gregory of Nyssa', 'Gregory of Nyssa, Against Eunomius (7)', heads=('p729',)),
    Quote('iv.ix.iv', 'p731', 'p734', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “Verily, Verily, I Say unto You, He That Heareth My Word”', heads=('p731', 'p732')),
    Quote('iv.ix.iv', 'p735', 'p737', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “My Father Is Greater than I” (3)', heads=('p735',)),
    Quote('iv.ix.iv', 'p738', 'p740', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “If It Be Possible, Let This Cup Pass from Me”', heads=('p738',)),
    Quote('iv.ix.iv', 'p741', 'p742', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse against the Arians', heads=('p741',)),
    Quote('iv.ix.iv', 'p743', 'p744', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse concerning the Son', heads=('p743',)),
    Quote('iv.ix.iv', 'p748', 'p750', 'Amphilochius of Iconium', 'Amphilochius of Iconium, Discourse on “The Son Can Do Nothing of Himself” (4)', heads=('p748',)),
    Quote('iv.ix.iv', 'p752', 'p754', 'Flavian of Antioch', 'Flavian of Antioch, On Easter Day', heads=('p752', 'p753')),
    Quote('iv.ix.iv', 'p755', 'p756', 'Flavian of Antioch', 'Flavian of Antioch, On Judas the Traitor', heads=('p755',)),
    Quote('iv.ix.iv', 'p758', 'p760', 'Theophilus of Alexandria', 'Theophilus of Alexandria, Festal Letters', heads=('p758', 'p759')),
    Quote('iv.ix.iv', 'p762', 'p763', 'Gelasius of Caesarea', 'Gelasius of Caesarea, Testimony', heads=('p762',)),
    Quote('iv.ix.iv', 'p764', 'p767', 'John Chrysostom', 'John Chrysostom, Discourse on “My Father Worketh Hitherto, and I Work”', heads=('p764', 'p765')),
    Quote('iv.ix.iv', 'p770', 'p771', 'John Chrysostom', 'John Chrysostom, Discourse on “My Father Worketh Hitherto, and I Work” (2)', heads=('p770',)),
    Quote('iv.ix.iv', 'p774', 'p775', 'John Chrysostom', 'John Chrysostom, Discourse on the Lowly Words and Deeds of Christ', heads=('p774',)),
    Quote('iv.ix.iv', 'p777', 'p778', 'John Chrysostom', 'John Chrysostom, Discourse on the Lowly Words and Deeds of Christ (2)', heads=('p777',)),
    Quote('iv.ix.iv', 'p779', 'p780', 'John Chrysostom', 'John Chrysostom, Discourse on the Lowly Words and Deeds of Christ (3)', heads=('p779',)),
    Quote('iv.ix.iv', 'p781', 'p783', 'Severian of Gabala', 'Severian of Gabala, Discourse on the Seals', heads=('p781', 'p782')),
    Quote('iv.ix.iv', 'p787', 'p789', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (7)', voice='condemned', heads=('p787', 'p788')),
    Quote('iv.ix.iv', 'p790', 'p791', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (8)', voice='condemned', heads=('p790',)),
    Quote('iv.ix.iv', 'p792', 'p793', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Summary (9)', voice='condemned', heads=('p792',)),
    Quote('iv.ix.iv', 'p794', 'p795', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (12)', voice='condemned', heads=('p794',)),
    Quote('iv.ix.iv', 'p796', 'p797', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (13)', voice='condemned', heads=('p796',)),
    Quote('iv.ix.iv', 'p798', 'p799', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Testimony (14)', voice='condemned', heads=('p798',)),
    Quote('iv.ix.iv', 'p800', 'p801', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Tract concerning the Faith', voice='condemned', heads=('p800',)),
    Quote('iv.ix.iv', 'p802', 'p803', 'Apollinaris of Laodicea', 'Apollinaris of Laodicea, Tract on the Incarnation', voice='condemned', heads=('p802',)),
    Quote('iv.ix.iv', 'p814', 'p817', 'Eusebius of Emesa', 'Eusebius of Emesa, Testimony', heads=('p814',)),
    Quote('iv.ix.iv', 'p823', 'p824', 'Eusebius of Emesa', 'Eusebius of Emesa, Testimony (2)', heads=('p823',)),
)

# Flat ids (`QuotedDocuments(flat=True)`): the florilegia put scores of testimonies in one
# dialogue, and nested ids would pass the 200-character work key.
_DOCUMENTS = QuotedDocuments(head, flat=True)
HEADS = _DOCUMENTS.heads
PARTS = _DOCUMENTS.parts
CONTINUES = _DOCUMENTS.continues


def prepare(root, parent_map) -> None:
    """Cut Theodoret's chapters at the documents they quote (`ingest.quoted_documents`)."""
    _DOCUMENTS.prepare(root, parent_map, QUOTES)
