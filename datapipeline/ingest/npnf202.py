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
from dataclasses import dataclass, field

from xml.etree.ElementTree import Element

from ingest.common import direct_blocks
from ingest.thml_doc import LABEL_MAX_CHARS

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


@dataclass(frozen=True)
class Quote:
    """A document a history quotes, in chapter div `div` from paragraph `first` to `last`
    (ids without the div's prefix, "p13"), credited to `writer` under `title`. `voice` is
    None, "condemned" (a condemned writer's document the history records) or "rejected"
    (one it quotes to refute)."""
    div: str
    first: str
    last: str
    writer: str
    title: str
    voice: str | None = None
    # Where the document starts inside `first`, when the historian's lead-in opens that
    # paragraph ("…in the following words:"), and ends inside `last`, when his comment
    # follows in it: the document's first and last words. The paragraph is split there.
    starts: str | None = None
    ends: str | None = None
    # The work's card note (`Work.notes`), for a creed the Church did not adopt that is not
    # voiced: Antioch's of 341 (Carter, 13 Dec 2026, as for Hilary's De Synodis).
    note: str | None = None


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
    Quote('ii.iv.ix', 'p17', 'p20', 'Constantine I', 'Letter of Constantine to the Churches on the Council of Nicaea and Easter'),
    Quote('ii.iv.ix', 'p23', 'p24', 'Constantine I', 'Letter of Constantine to Eusebius of Caesarea on the Building of Churches'),
    Quote('ii.iv.ix', 'p27', 'p28', 'Constantine I', 'Letter of Constantine to Eusebius of Caesarea on Fifty Copies of the Scriptures'),
    Quote('ii.iv.ix', 'p32', 'p32', 'Constantine I', 'Letter of Constantine to Macarius of Jerusalem on the Church of the Holy Sepulchre'),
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
    Quote('ii.v.xxiii', 'p8', 'p9', 'Constantius II', 'Second Letter of Constantius II to Athanasius'),
    Quote('ii.v.xxiii', 'p12', 'p13', 'Constantius II', 'Third Letter of Constantius II to Athanasius'),
    Quote('ii.v.xxiii', 'p17', 'p18', 'Julius I', 'Letter of Julius I to the Clergy and People of Alexandria on the Return of Athanasius'),
    Quote('ii.v.xxiii', 'p23', 'p24', 'Constantius II', 'Letter of Constantius II to the Bishops and Presbyters of the Catholic Church in behalf of Athanasius'),
    Quote('ii.v.xxiii', 'p27', 'p28', 'Constantius II', 'Letter of Constantius II to the People of the Catholic Church at Alexandria'),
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


@dataclass
class Head:
    number: str | None
    title: str
    lines: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def _texts(e):
    if e.tag == "note":
        return
    if e.text:
        yield e.text
    for c in e:
        yield from _texts(c)
        if c.tail:
            yield c.tail


def _text(block) -> str:
    return " ".join("".join(_texts(block)).split())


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

def _fit(own: Head, again: str) -> str:
    """The chapter's title cut so that the label of its continuation keeps ", continued":
    the label is clipped at `thml_doc.LABEL_MAX_CHARS`, and many of these titles are long."""
    room = LABEL_MAX_CHARS - len(f"{own.number}. " if own.number else "") - len(f", {again}")
    if len(own.title) <= room:
        return own.title
    words = own.title[:room + 1].split()[:-1]
    while words and (words[-1].rstrip(",;:.—-").lower() in _DANGLING or not
                     words[-1].strip(",;:.—-")):
        words.pop()
    return " ".join(words).rstrip(" ,;:.—-")


# Words a cut title should not end on ("…not being received by Athanasius, the").
_DANGLING = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "by", "with", "for",
             "from", "at", "as", "his", "her", "their", "its", "who", "which", "that",
             "but", "nor", "being", "was", "were", "had", "having", "is"}


HEADS: dict[str, Head] = {}
ORIGINS: dict[str, Head] = {}
PARTS: dict[str, Quote] = {}
CONTINUES: dict[str, str] = {}


def prepare(root, parent_map) -> None:
    """Cut each chapter at the documents it quotes: each document a chapter div of its own
    after the chapter's text before it, the text after it in a continuation div."""
    HEADS.clear()
    ORIGINS.clear()
    PARTS.clear()
    CONTINUES.clear()
    divs = {e.get("id"): e for e in root.iter() if e.get("id")}
    for q in QUOTES:
        _cut_quote(_split(q, divs, parent_map), divs, parent_map)


def _words(phrase: str):
    return re.compile(r"\s+".join(map(re.escape, phrase.split())))


def _split(q: Quote, divs, parent_map) -> Quote:
    """`q` with its first and last paragraphs split where the document starts and ends
    inside them; the document's pieces take the ids "<pid>b" (a start) and the comment
    after it "<pid>z"."""
    from ingest.church_fathers import _slice_block    # here: church_fathers imports us
    first, last = q.first, q.last

    def cut(pid: str, at_start: bool, phrase: str) -> str:
        full = f"{q.div}-{pid}"
        p = divs.get(full)
        if p is None:
            raise ValueError(f"{q.title}: {full} is not in the volume")
        text = "".join(p.itertext())
        m = _words(phrase).search(text)
        if m is None:
            raise ValueError(f"{q.title}: {phrase!r} is not printed in {full}")
        at = m.start() if at_start else m.end()
        if at_start and text[:at].rstrip().endswith(("‘", "“", '"', "'")):
            at = len(text[:at].rstrip()) - 1   # the opening quotation mark goes with it
        if not at_start:
            while at < len(text) and text[at] in "’”\"'":
                at += 1                          # and the closing one
        if not text[:at].strip() or not text[at:].strip():
            return pid                           # nothing to split off
        parent = parent_map[p]
        where = list(parent).index(p)
        parent.remove(p)
        own = "b" if at_start else ""
        a = _slice_block(p, 0, at, full if at_start else full)
        b = _slice_block(p, at, len(text), full + ("b" if at_start else "z"))
        if b.text:
            b.text = b.text.lstrip()
        for k, piece in enumerate((a, b)):
            parent.insert(where + k, piece)
            parent_map[piece] = parent
            divs[piece.get("id")] = piece
        return pid + own

    if q.starts:
        first = cut(first, True, q.starts)
        if q.last == q.first:
            last = first
    if q.ends:
        last = cut(last, False, q.ends)
    return Quote(q.div, first, last, q.writer, q.title, q.voice, note=q.note)


def _cut_quote(q: Quote, divs, parent_map) -> None:
    first_id, last_id = f"{q.div}-{q.first}", f"{q.div}-{q.last}"
    container = next((e for e in divs.values()
                      if any(b.get("id") == first_id for b in list(e))), None)
    if container is None:
        raise ValueError(f"{q.title}: {first_id} is not in the volume")
    cid = container.get("id")
    if cid not in HEADS:
        HEADS[cid] = ORIGINS[cid] = head(container, parent_map)
    # The chapter's own head, kept apart: when a document opens the chapter, its piece
    # keeps the chapter's id and HEADS[cid] becomes the document's head.
    own = ORIGINS[CONTINUES.get(cid, cid)]
    blocks = list(container)
    ids = [b.get("id") for b in blocks]
    if last_id not in ids:
        raise ValueError(f"{q.title}: {last_id} is not in {cid} after {first_id}")
    start, end = ids.index(first_id), ids.index(last_id)
    if end < start:
        raise ValueError(f"{q.title}: {last_id} comes before {first_id}")
    # A document that opens its chapter (only head lines before it) makes the chapter
    # itself the document.
    lines = HEADS[cid].lines          # this div's own head lines (none in a continuation)
    opens = not any(_text(b) for b in blocks[:start]
                    if b.tag == "p" and b not in lines)
    piece = container if opens else Element(container.tag, {"id": f"{cid}/q-{q.first}"})
    rest = Element(container.tag, {"id": f"{cid}/after-{q.last}"})
    if not opens:
        for b in blocks[start:end + 1]:
            container.remove(b)
            piece.append(b)
    for b in blocks[end + 1:]:
        container.remove(b)
        rest.append(b)
    parent = parent_map[container]
    at = list(parent).index(container)
    if not opens:
        parent.insert(at + 1, piece)
        parent_map[piece] = parent
        at += 1
    HEADS[piece.get("id")] = Head(own.number, q.title, list(lines) if opens else [], [])
    PARTS[piece.get("id")] = q
    CONTINUES[piece.get("id")] = CONTINUES.get(cid, cid)
    divs[piece.get("id")] = piece
    if any(b.tag == "p" and _text(b) for b in rest):
        parent.insert(at + 1, rest)
        parent_map[rest] = parent
        origin = CONTINUES.get(cid, cid)
        CONTINUES[rest.get("id")] = origin
        n = sum(1 for k, v in CONTINUES.items() if v == origin and k not in PARTS)
        again = "continued" if n == 1 else f"continued ({n})"
        HEADS[rest.get("id")] = Head(own.number, f"{_fit(own, again)}, {again}" if own.title
                                     else again, [], [])
        divs[rest.get("id")] = rest
