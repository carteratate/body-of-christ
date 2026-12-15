"""NPNF2-02 (1890): the Ecclesiastical Histories of Socrates Scholasticus and Sozomen (5.6a, the
expansion sweep's section 5; Carter, 9 Dec 2026: neither is named by any Church act, so
both are included; Decision log "Rule A: Rufinus, Socrates, Sozomen and Theodoret (5.6a)").

Two documents, each read through `ingest.church_fathers.NPNF_WORKS` with
`style="npnf202"`: Socrates's seven books, and Sozomen's address to Theodosius and his nine
books. The editors' title pages, prefatory notes and introductions, Valesius's remarks and
the memoir of Sozomen are not read (`SKIP`; rule G).

How the volume prints a chapter's head: a "Chapter II.—By what Means…" line, over the first
chapter of a book a "Book II." line, and over the first of all the history's title lines
("The / ECCLESIASTICAL HISTORY, / BY / SOCRATES SCHOLASTICUS."). Every head line leaves the
text; the chapter's title, from its div, goes to the label with the book ("Book I, Chapter
II. By what Means the Emperor Constantine became a Christian"). The words in brackets are
the translator's, supplied to complete the sense, and stay.

The histories quote many documents whole: emperors' letters, synodal letters, creeds.
Under Carter's decision of 9 Dec 2026 each is credited to its writer (`QUOTES`): the
document becomes a chapter of its own and a work with that writer as author (D6), as in
NPNF2-04. A document by a writer the Church condemned that the historian records carries
the condemned voice, and one he quotes to refute it the rejected voice, both through
`registry/rejected_voice_ranges.json`; `Quote.voice` says which.
"""
from __future__ import annotations

import re

from ingest.common import direct_blocks
from ingest.quoted_documents import Head, Quote, QuotedDocuments
from ingest.quoted_documents import text as _text

FILE = "npnf202.xml"

# The works read, by div: (title, author).
WORKS = (
    ("ii", "The Ecclesiastical History of Socrates Scholasticus", "Socrates Scholasticus"),
    ("iii", "The Ecclesiastical History of Sozomen", "Sozomen"),
)
# The editors' matter inside each history's div.
SKIP = frozenset({"ii.i", "ii.ii", "ii.iii", "iii.i", "iii.ii", "iii.iii", "iii.iv"})
# Head lines: the history's title lines and rules (c31, c17), "Book II." (c31), the
# chapter line (c32), and the address's title and rule (c23, c2).
LINE_CLASSES = frozenset({"c31", "c17", "c32", "c23", "c2"})
_CHAPTER = re.compile(r"^Chapter\s+([IVXLC]+)\.?")


# The documents each history quotes, in reading order (5.6a, 9 Dec 2026; read chapter by
# chapter, Hartranft's own list of Sozomen's documents checked against). Voices: a document
# by a writer rule A leaves out that the history records is condemned (Eusebius of Caesarea
# among them: rule A leaves him out, Decision log "Eusebius's letter on Nicaea (5.6a)"); one it quotes to
# refute is rejected (Libanius's praise of Julian, the Macedonians' answer). Not voiced, on
# precedent: emperors' letters (Julian's included; NPNF2-04), Ursacius and Valens's letters
# of 347 (as NPNF2-04 credits the same letters), the Macedonian deputies' Nicene confession
# Liberius accepted, and the canon of Antioch Socrates cites (Chalcedon received the
# canons). Socrates's quotation of Acts 15 and the oracle found at Chalcedon stay his text.
# The same council's two creeds of 341 carry a note, not a voice: the council is not
# condemned, and its creeds are the ones Hilary defends (Carter, 13 Dec 2026, confirming
# these calls).
ANTIOCH_341 = "Quoted by Socrates; not a creed the Church adopted."
QUOTES: tuple[Quote, ...] = (
    # ---------------------------------------------------------------- Socrates
    Quote('ii.iv.vi', 'p4', 'p9', 'Alexander of Alexandria', 'Encyclical Letter of Alexander of Alexandria to the Bishops of the Catholic Church'),
    Quote('ii.iv.vii', 'p4', 'p10', 'Constantine I', 'Letter of Constantine to Alexander and Arius'),
    Quote('ii.iv.viii', 'p7', 'p7', 'Eusebius of Caesarea', 'Eusebius of Caesarea on the Bishops Assembled at Nicaea, from His Life of Constantine', voice="condemned"),
    Quote('ii.iv.viii', 'p20', 'p20', 'Eusebius of Caesarea', 'Eusebius of Caesarea on the Emperor at the Council, from His Life of Constantine', voice="condemned"),
    Quote('ii.iv.viii', 'p24', 'p24', 'Council of Nicaea', 'Creed of the Council of Nicaea (325)'),
    Quote('ii.iv.viii', 'p30', 'p41', 'Eusebius of Caesarea', 'Letter of Eusebius of Caesarea to His Church on the Creed of Nicaea', voice="condemned"),
    Quote('ii.iv.ix', 'p2', 'p4', 'Council of Nicaea', 'Synodal Letter of the Council of Nicaea to the Church of Alexandria'),
    Quote('ii.iv.ix', 'p9', 'p9', 'Constantine I', 'Letter of Constantine to the Catholic Church of the Alexandrians'),
    Quote('ii.iv.ix', 'p13', 'p13', 'Constantine I', 'Edict of Constantine against Arius, to the Bishops and People'),
    Quote('ii.iv.ix', 'p15', 'p20', 'Constantine I', 'Letter of Constantine to the Churches on the Council of Nicaea and Easter', heads=('p15',)),
    Quote('ii.iv.ix', 'p21', 'p24', 'Constantine I', 'Letter of Constantine to Eusebius of Caesarea on the Building of Churches', heads=('p21',)),
    Quote('ii.iv.ix', 'p27', 'p28', 'Constantine I', 'Letter of Constantine to Eusebius of Caesarea on Fifty Copies of the Scriptures'),
    Quote('ii.iv.ix', 'p30', 'p32', 'Constantine I', 'Letter of Constantine to Macarius of Jerusalem on the Church of the Holy Sepulchre', heads=('p30',)),
    Quote('ii.iv.xiv', 'p4', 'p4', 'Eusebius of Nicomedia and Theognis of Nicaea', 'Recantation of Eusebius of Nicomedia and Theognis of Nicaea', voice="condemned"),
    Quote('ii.iv.xxv', 'p4', 'p5', 'Constantine I', 'Letter of Constantine to Arius summoning him to court'),
    Quote('ii.iv.xxvi', 'p3', 'p7', 'Arius and Euzoius', 'Confession of Faith of Arius and Euzoius to Constantine', voice="condemned"),
    Quote('ii.iv.xxvii', 'p3', 'p3', 'Constantine I', 'Letter of Constantine to Athanasius Threatening Deposition'),
    Quote('ii.iv.xxxiv', 'p2', 'p3', 'Constantine I', 'Letter of Constantine to the Bishops Convened at Tyre'),
    Quote('ii.v.iii', 'p2', 'p3', 'Constantine II', 'Letter of Constantine Caesar to the Church of Alexandria on the Return of Athanasius'),
    Quote('ii.v.x', 'p4', 'p4', 'Council of Antioch (341)', 'First Creed of the Council of Antioch (341)', note=ANTIOCH_341),
    Quote('ii.v.x', 'p7', 'p7', 'Council of Antioch (341)', 'Second Creed of the Council of Antioch (341), the Dedication Creed', note=ANTIOCH_341),
    Quote('ii.v.xviii', 'p5', 'p5', 'Council of Antioch (342)', 'Fourth Creed of Antioch, Presented to Constans', voice="condemned"),
    Quote('ii.v.xix', 'p5', 'p14', 'Council of Antioch (344)', 'The Long Creed (Macrostich)', voice="condemned"),
    Quote('ii.v.xxi', 'p7', 'p7', 'Eusebius of Caesarea', 'Eusebius of Caesarea against Marcellus, from the Ecclesiastical Theology, Book I', voice="condemned"),
    Quote('ii.v.xxi', 'p11', 'p11', 'Eusebius of Caesarea', 'Eusebius of Caesarea against Marcellus, from the Ecclesiastical Theology, Book III', voice="condemned"),
    Quote('ii.v.xxii', 'p5', 'p5', 'Constans', 'Letter of Constans to Constantius on the Restoration of Athanasius and Paul'),
    Quote('ii.v.xxiii', 'p5', 'p6', 'Constantius II', 'First Letter of Constantius II to Athanasius'),
    Quote('ii.v.xxiii', 'p7', 'p9', 'Constantius II', 'Second Letter of Constantius II to Athanasius', heads=('p7',)),
    Quote('ii.v.xxiii', 'p11', 'p13', 'Constantius II', 'Third Letter of Constantius II to Athanasius', heads=('p11',)),
    Quote('ii.v.xxiii', 'p17', 'p18', 'Julius I', 'Letter of Julius I to the Clergy and People of Alexandria on the Return of Athanasius'),
    Quote('ii.v.xxiii', 'p23', 'p24', 'Constantius II', 'Letter of Constantius II to the Bishops and Presbyters of the Catholic Church in behalf of Athanasius'),
    Quote('ii.v.xxiii', 'p25', 'p28', 'Constantius II', 'Letter of Constantius II to the People of the Catholic Church at Alexandria', heads=('p25',)),
    Quote('ii.v.xxiii', 'p31', 'p32', 'Constantius II', 'Letter of Constantius to Nestorius, Prefect of Egypt'),
    Quote('ii.v.xxviii', 'p4', 'p4', 'Athanasius of Alexandria', 'Athanasius on the Violence of George at Alexandria, from His Defence of His Flight'),
    Quote('ii.v.xxx', 'p5', 'p5', 'Council of Sirmium (351)', 'First Creed of Sirmium (351)', voice="condemned"),
    Quote('ii.v.xxx', 'p19', 'p20', 'Council of Sirmium (357)', 'Second Creed of Sirmium (357), the Blasphemy of Sirmium', voice="condemned"),
    Quote('ii.v.xxxvii', 'p7', 'p10', 'Council of Sirmium (359)', 'The Dated Creed of Sirmium (359)', voice="condemned"),
    Quote('ii.v.xxxvii', 'p15', 'p15', 'Athanasius of Alexandria', 'Athanasius on the Dated Creed, from His Letter on the Councils'),
    Quote('ii.v.xxxvii', 'p23', 'p31', 'Council of Ariminum', 'Synodal Letter of the Council of Ariminum (359) to Constantius II'),
    Quote('ii.v.xxxvii', 'p34', 'p35', 'Constantius II', 'Letter of Constantius II to the Bishops Convened at Ariminum'),
    Quote('ii.v.xxxvii', 'p38', 'p38', 'Council of Ariminum', 'Reply of the Council of Ariminum (359) to Constantius II'),
    Quote('ii.v.xl', 'p3', 'p6', 'Acacius of Caesarea', 'Creed of Acacius at the Council of Seleucia (359)', voice="condemned"),
    Quote('ii.v.xli', 'p8', 'p8', 'Council of Constantinople (360)', 'Creed of the Council of Constantinople (360)', voice="condemned"),
    Quote('ii.vi.iii', 'p3', 'p5', 'Julian', 'Letter of Julian to the Citizens of Alexandria on the Murder of George'),
    Quote('ii.vi.viii', 'p2', 'p2', 'Athanasius of Alexandria', 'Athanasius, from His Defence of His Flight', starts='See the daring enormities of the impious persons'),
    Quote('ii.vi.x', 'p2', 'p2', 'Sophronius of Pompeiopolis', 'Answer of the Macedonians through Sophronius of Pompeiopolis', voice="rejected", starts='Those in the West'),
    Quote('ii.vi.xxiii', 'p2', 'p2', 'Libanius', "Libanius on Julian's Books against the Christians, from His Funeral Oration", voice="rejected", ends='seeing that he has been excelled by his son!'),
    Quote('ii.vi.xxiii', 'p8', 'p8', 'Gregory of Nazianzus', 'Gregory of Nazianzus on Julian, from His Second Oration against Julian'),
    Quote('ii.vi.xxv', 'p4', 'p5', 'Council of Antioch (363)', 'Synodal Letter of the Council of Antioch (363) to Jovian accepting the Nicene Creed'),
    Quote('ii.vii.xii', 'p4', 'p15', 'Eustathius of Sebaste, Silvanus of Tarsus and Theophilus of Castabala', 'Letter of Eustathius, Silvanus and Theophilus to Pope Liberius (Their Confession of the Nicene Faith)'),
    Quote('ii.vii.xii', 'p18', 'p19', 'Liberius', 'Letter of Liberius to the Macedonian Bishops of the East'),
    Quote('ii.vii.xxiii', 'p13', 'p13', 'Evagrius Ponticus', 'Evagrius Ponticus, from the Practicus and the Gnosticus', voice="condemned"),
    Quote('ii.viii.xxiii', 'p18', 'p18', 'Constantine I', "Letter of Constantine to the Churches on Easter, from Eusebius's Life of Constantine"),
    Quote('ii.ix.xv', 'p4', 'p4', 'John Chrysostom', 'Message of John Chrysostom to Epiphanius on his uncanonical acts'),
    Quote('ii.x.xxv', 'p6', 'p7', 'Atticus of Constantinople', 'Letter of Atticus of Constantinople to Calliopius, Presbyter of Nicaea'),
    Quote('ii.x.xxxii', 'p11', 'p11', 'Eusebius of Caesarea', 'Eusebius of Caesarea on the God-Bearing Virgin, from His Life of Constantine', voice="condemned"),
    Quote('ii.x.xxxvi', 'p5', 'p5', 'Council of Antioch (341)', 'Canon 18 of the Council of Antioch (341)'),
    # ---------------------------------------------------------------- Sozomen
    Quote('iii.vi.xix', 'p4', 'p4', 'Constantine I', 'Address of Constantine at the Opening of the Council of Nicaea', starts='I give thanks to God for all things', ends='and envied our good estate.'),
    Quote('iii.vii.xvi', 'p2', 'p2', 'Eusebius of Nicomedia and Theognis of Nicaea', 'Retractation of Eusebius of Nicomedia and Theognis of Nicaea', voice="condemned", starts='Although we have been condemned without a trial', ends='what is agreeable to you concerning us.'),
    Quote('iii.vii.xvii', 'p2', 'p2', 'Apollinaris of Laodicea', 'Apollinaris on the Election of Athanasius', voice="condemned", starts='In all these matters much disturbance was excited', ends='would be called to the conflict.'),
    Quote('iii.vii.xxii', 'p2', 'p2', 'Constantine I', 'Letter of Constantine to Athanasius, on Admitting All Who Wish to Enter the Church', starts='As you are now acquainted with my will', ends='and shall transfer you to some other place.'),
    Quote('iii.vii.xxvii', 'p5', 'p10', 'Arius and Euzoius', 'Letter of Arius and Euzoius to Constantine (Their Confession of Faith)', voice="condemned", starts='Arius and Euzoïus, presbyters, to Constantine'),
    Quote('iii.vii.xxviii', 'p4', 'p4', 'Constantine I', 'Letter of Constantine to the Synod of Tyre'),
    Quote('iii.vii.xxx', 'p2', 'p2', 'Athanasius of Alexandria', 'Athanasius on the Death of Arius, from His Letter to the Bishops of Egypt and Libya', ends='this was the mode of the death of Arius.'),
    Quote('iii.viii.ii', 'p4', 'p6', 'Constantine II', 'Letter of Constantine Caesar to the Church of Alexandria on the Return of Athanasius'),
    Quote('iii.viii.xxii', 'p2', 'p4', 'Council of Jerusalem (346)', 'Letter of the Synod of Jerusalem to Egypt, Libya and Alexandria on the Return of Athanasius'),
    Quote('iii.viii.xxiii', 'p4', 'p6', 'Ursacius and Valens', 'Letter of Ursacius and Valens to Julius'),
    Quote('iii.viii.xxiv', 'p2', 'p4', 'Ursacius and Valens', 'Letter of Ursacius and Valens to Athanasius'),
    Quote('iii.ix.xiii', 'p4', 'p5', 'George of Laodicea', 'Letter of George of Laodicea against Eudoxius and Aetius', voice="condemned", ends='the city of Antioch is lost to you.'),
    Quote('iii.ix.xiv', 'p2', 'p4', 'Constantius II', 'Letter of Constantius to the Church of Antioch against Eudoxius and Aetius'),
    Quote('iii.ix.xviii', 'p5', 'p8', 'Council of Ariminum (359)', 'Letter of the Council of Ariminum to Constantius'),
    Quote('iii.x.xvi', 'p5', 'p22', 'Julian', 'Letter of Julian to Arsacius, High-Priest of Galatia'),
    Quote('iii.xi.i', 'p8', 'p10', 'Libanius', 'Libanius on the Death of Julian, from His Funeral Oration', starts='You desire to know by whom the emperor was slain'),
    Quote('iii.xi.iv', 'p9', 'p11', 'Council of Antioch (363)', 'Letter of the Synod of Antioch to Jovian'),
    Quote('iii.xi.xi', 'p2', 'p5', 'Eustathius of Sebaste, Silvanus of Tarsus and Theophilus of Castabala', 'Letter of Eustathius, Silvanus and Theophilus to Pope Liberius (Their Confession of the Nicene Faith)'),
    Quote('iii.xi.xxiii', 'p11', 'p20', 'Council of Rome (c. 371)', 'Letter of Damasus and the Roman Synod to the Bishops of Illyricum'),
    Quote('iii.xi.xxvii', 'p2', 'p2', 'Gregory of Nazianzus', 'Letter of Gregory of Nazianzus to Nectarius on the Apollinarians', starts='Eunomius, who is a constant source of trouble among us', ends='propounded by these heretics.'),
    Quote('iii.xiii.xxvi', 'p5', 'p6', 'Innocent I', 'Letter of Innocent to John Chrysostom'),
    Quote('iii.xiii.xxvi', 'p7', 'p12', 'Innocent I', 'Letter of Innocent to the Clergy and People of Constantinople'),
)


def head(elem, parent_map) -> Head:
    """The number, title and head lines of a chapter of NPNF2-02."""
    blocks = [b for b in direct_blocks(elem) if _text(b)]
    lines = []
    for b in blocks:
        if b.get("class") not in LINE_CLASSES:
            break
        lines.append(b)
    title = " ".join((elem.get("title") or "").split()).rstrip(" .")
    number = None
    for b in lines:
        if b.get("class") == "c32" and (m := _CHAPTER.match(_text(b))):
            number = f"Chapter {m.group(1)}"
    if number is None and elem.get("type") == "Chapter" and elem.get("n"):
        number = f"Chapter {elem.get('n').strip()}"
    parent = parent_map.get(elem)
    over = " ".join((parent.get("title") or "").split()).rstrip(" .") if parent is not None else ""
    if number and over.startswith("Book "):
        number = f"{over}, {number}"
    elif number is None and over.startswith("Book "):
        number = over  # the Introduction over Socrates's Books V and VI
    return Head(number, title, lines, [])


# ------------------------------------------------------------------ quoted documents

_DOCUMENTS = QuotedDocuments(head)
HEADS = _DOCUMENTS.heads
ORIGINS = _DOCUMENTS.origins
PARTS = _DOCUMENTS.parts
CONTINUES = _DOCUMENTS.continues


def prepare(root, parent_map) -> None:
    """Cut each chapter at the documents it quotes (`ingest.quoted_documents`)."""
    _DOCUMENTS.prepare(root, parent_map, QUOTES)
