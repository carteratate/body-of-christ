"""S. Ambrose's Letters, the ones NPNF's selection leaves out (5.6a, the expansion sweep's
section 5): *The Letters of S. Ambrose, Bishop of Milan*, A Library of Fathers 45 (Oxford:
James Parker, 1881), pp. 1–478, from Roger Pearse's transcription checked against the scan
`lettersofsambros45ambr` (`ocr/typed.py`, OCR work `lf-ambrose-letters`).

One translation per work (Carter, 4 Dec 2026): the corpus holds twelve letters and the
sermon against Auxentius in NPNF2-10's *Selections from the Letters*, so `HELD` and `OTHERS`
leave those out here. So does the Memorial of the pagan prefect Symmachus, which left that
volume under rule A.
Letters V and VI, which the edition prints in Latin only, are not in the transcription.

Each letter is a section, named by its number and whom it is to. Left out: the edition's
summary over each letter (set apart in the transcription as small type), its dates, and the
letters' address lines, which the labels carry. Four pieces in the collection are not
Ambrose's own letters (`OTHERS`); a passage of one names who wrote it. So does a passage of
Letters IX to XII, whose address lines say the Council of Aquileia sends them (`SENDERS`), and
the labels of XIII, XIV and XLII name the bishops who write with him.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "lf-ambrose-letters"
SCAN = "lettersofsambros45ambr"
SOURCE = "church-fathers"
SLUG = "letters"
AUTHOR = "Ambrose"
TITLE = "Letters (Library of the Fathers)"

# Held in NPNF2-10's selection.
HELD = frozenset({17, 18, 20, 21, 22, 40, 41, 51, 57, 61, 62, 63})
LATIN = frozenset({5, 6})
TO = {
    1: "the Emperor Gratian", 2: "Constantius", 3: "Felix", 4: "Felix", 7: "Justus", 8: "Justus",
    9: "the Bishops of Gaul", 10: "the Emperors Gratian, Valentinian and Theodosius",
    11: "the Emperors Gratian, Valentinian and Theodosius",
    12: "the Emperors Gratian, Valentinian and Theodosius", 13: "the Emperor Theodosius",
    14: "the Emperor Theodosius", 15: "the Bishops of Macedonia", 16: "Anysius",
    19: "Vigilius", 23: "the Bishops of Aemilia", 24: "the Emperor Valentinian",
    25: "Studius", 26: "Irenaeus", 27: "Irenaeus", 28: "Irenaeus", 29: "Irenaeus",
    30: "Irenaeus", 31: "Irenaeus", 32: "Irenaeus", 33: "Irenaeus", 34: "Horontianus",
    35: "Horontianus", 36: "Horontianus", 37: "Simplician", 38: "Simplician", 39: "Faustinus",
    42: "Pope Siricius", 43: "Horontianus", 44: "Horontianus", 45: "Sabinus", 46: "Sabinus",
    47: "Sabinus", 48: "Sabinus", 49: "Sabinus", 50: "Chromatius", 52: "Titianus",
    53: "the Emperor Theodosius", 54: "Eusebius", 55: "Eusebius", 56: "Theophilus",
    58: "Sabinus", 59: "Severus", 60: "Paternus", 64: "Irenaeus", 65: "Simplician",
    66: "Romulus", 67: "Simplician", 68: "Romulus", 69: "Irenaeus", 70: "Horontianus",
    71: "Horontianus", 72: "Constantius", 73: "Irenaeus", 74: "Irenaeus", 75: "Clementianus",
    76: "Irenaeus", 77: "Horontianus", 78: "Horontianus", 79: "Bellicius", 80: "Bellicius",
    81: "Certain of the Clergy", 82: "Marcellus", 83: "Sisinnius", 84: "Cynegius",
    85: "Siricius", 86: "Siricius", 87: "Bishops Segatius and Delphinus", 88: "Atticus",
    89: "Alypius", 90: "Antonius", 91: "Candidianus",
}
# Letters whose address line names other senders than Ambrose alone: (who the label says it
# is from, who a passage is credited to: None, Ambrose).
_COUNCIL = "Council of Aquileia"
SENDERS = {
    **{n: (f"the {_COUNCIL}", _COUNCIL) for n in (9, 10, 11, 12)},
    **{n: ("Ambrose and the Other Bishops of Italy", None) for n in (13, 14)},
    42: ("Ambrose, Sabinus, Bassanius and Others", None),
}
# The headings of the pieces that are not letters of Ambrose: (key, label, who wrote it).
# None: left out, the sermon as held in NPNF2-10's selection, the Memorial under rule A.
OTHERS = {
    "LETTER OF GRATIAN TO AMBROSE.": ("gratian", "Letter of Gratian to Ambrose", "Emperor Gratian"),
    "THE PROCEEDINGS OF THE COUNCIL OF AQUILEIA AGAINST THE HERETICS PALLADIUS AND SECUNDIANUS.":
        ("council-of-aquileia", "The Proceedings of the Council of Aquileia (381)",
         "Council of Aquileia"),
    "THE MEMORIAL OF SYMMACHUS, PREFECT OF THE CITY.": None,
    "SERMON: AGAINST AUXENTIUS ON THE GIVING UP THE BASILICAS.": None,
    "THE LETTER OF POPE SIRICIUS TO THE CHURCH OF MILAN.":
        ("siricius", "Letter of Pope Siricius to the Church of Milan", "Pope Siricius"),
    "LETTER ON THE CASE OF BONOSUS.":
        ("bonosus", "Letter on the Case of Bonosus (author unknown)", "Anonymous"),
}
# Quasten III (Spanish), Ambrose, p. 204: "la ep. 23 se considera no auténtica".
NOTES = {"letter-23": "This letter is thought not to be Ambrose's.",
         "council-of-aquileia": "Palladius and Secundianus, who speak in these Proceedings, are "
                                "the Arian bishops the Council condemned."}
# The heading of a letter Ambrose quotes in Letter XXXVII: his text, not the edition's.
QUOTED_HEADING = "CALANUS TO ALEXANDER."
_DATE = re.compile(r"\s*\[(?:before )?(?:A\. ?D\. ?)?\d{3}(?: or \d+)?(?: A\.D\.?)?\.?\]$")
# In the Proceedings the print gives each speech a line of its own, and Letters LV and LVIII
# their farewells; the transcription runs these on.
_RUN_ON = {
    "council-of-aquileia": re.compile(
        r"(?<=['\"]) (?=(?:All the Bishops|Palladius|Ambrose, Bishop,) said;)"),
    "letter-55": re.compile(r" (?=Farewell: love me)"),
    "letter-58": re.compile(r" (?=Farewell, love me)"),
}
_LETTER = re.compile(r"^LETTER ([IVXLC]+)\s*\.$")


@dataclass
class _Section:
    key: str
    label: str
    author: str | None = None
    paragraphs: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)


def tidy(text: str) -> str:
    """The transcription's spacing closed up and its dashes set as the print's."""
    text = re.sub(r"\s*-{2,}\s*", "—", text)
    text = re.sub(r"\s+([,;:.?!])(?=[\s'\"]|$)", r"\1", text)
    text = re.sub(r"(?<=[a-z][,;:])(?=['\"][A-Z])", " ", text)
    # A single mark set between spaces opens after a stop or another mark, and else closes.
    text = re.sub(r"(?<=[,;:.?!'\"]) ' (?=\w)", " '", text)
    text = re.sub(r"(?<=\w) ' (?=\w)", "' ", text)
    return re.sub(r"(?<=[a-z])- (?=[a-z])", "-", re.sub(r"\bS\.(?=[A-Z])", "S. ", text)).strip()


def opening_word(text: str) -> str:
    """The capitals of a letter's first words to normal: "1. IT was" to "1. It was",
    "1. I HAVE" to "1. I have"."""
    return re.sub(r"^((?:\d+\. )?['\"]?)(I )?([A-Z]{2,})\b",
                  lambda m: m[1] + (m[2] + m[3].lower() if m[2] else m[3].capitalize()), text)


def label(n: int, numeral: str) -> str:
    sender = f"From {SENDERS[n][0]} to" if n in SENDERS else "To"
    return f"Letter {numeral}, {sender} {TO[n]}"


def sections(data: dict) -> list[_Section]:
    out: list[_Section] = []
    here: _Section | None = None
    numbers: list[int] = []
    for p in data["passages"]:
        paras = p["text"].split("\n\n")
        settings = p.get("settings") or [""] * len(paras)
        if not len(paras) == len(settings) == len(p["paragraph_pages"]):
            raise ValueError(f"{WORK} {p['id']}: a fix changed its paragraphs")
        for k, (para, setting, page) in enumerate(zip(paras, settings, p["paragraph_pages"])):
            if k == 0 and p.get("continues") and here is not None:
                here.paragraphs[-1] += " " + tidy(para)
                continue
            if setting.startswith("quote sm"):
                continue                      # the edition's summary
            head = _DATE.sub("", para).strip()
            if (m := _LETTER.match(head)) and setting == "quote":
                n = from_roman(m[1])
                numbers.append(n)
                here = None if n in HELD | LATIN else _Section(
                    f"letter-{n}", label(n, m[1]), SENDERS.get(n, (None, None))[1])
            elif head in OTHERS and setting == "quote":
                other = OTHERS[head]
                here = _Section(*other) if other else None
            elif here is not None and head == QUOTED_HEADING:
                here.paragraphs.append("Calanus to Alexander.")
                here.pages.append(page)
            elif here is None or para.upper() == para and not para[0].isdigit():
                continue                      # a held piece, or an address line
            else:
                text = tidy(para)
                lines = _RUN_ON[here.key].split(text) if here.key in _RUN_ON else [text]
                if not here.paragraphs:
                    lines[0] = opening_word(lines[0])
                here.paragraphs += lines
                here.pages += [page] * len(lines)
                if here not in out:
                    out.append(here)
    if numbers != list(range(1, 92)):
        raise ValueError(f"{TITLE}: letters missing or out of order: {numbers}")
    return out


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SCAN, SLUG))
    passages: list[Passage] = []
    for section in sections(data):
        chapter_key = make_anchor(SLUG, section.key)
        pieces = _pieces(section.paragraphs, ())
        for n, (anchor, (first, body)) in enumerate(
                zip(piece_anchors(chapter_key, pieces), pieces), 1):
            after = pieces[n][0] if n < len(pieces) else len(section.paragraphs) - 1
            opens = [int(x) for x in section.pages[first:after + 1]]
            passages.append(label_passage(Passage(
                content=body, passage_author=section.author, note=NOTES.get(section.key),
                reference=piece_reference(f"{TITLE}, {section.label}", None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                position=len(passages), unit_label=None,
                metadata={"pages": [str(x) for x in range(min(opens), max(opens) + 1)]}),
                data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=None,   # they span his episcopate
        metadata={"source": "The Library of the Fathers translation (Oxford, 1881), Roger "
                            "Pearse's transcription checked against the Internet Archive scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "letter", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORK", "build_document", "build_documents", "sections"]
