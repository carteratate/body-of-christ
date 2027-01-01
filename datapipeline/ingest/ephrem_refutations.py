"""S. Ephrem's *Prose Refutations of Mani, Marcion, and Bardaisan*, translated by C. W.
Mitchell (5.6a, the expansion sweep's section 5): volume I (London: Williams and Norgate,
1912), the five Discourses to Hypatius, and volume II (1921, completed by A. A. Bevan and
F. C. Burkitt), the discourses against Bardaisan, Marcion and Mani, from Roger Pearse's
transcription checked against the scans `proserefutations01ephruoft` and `cu31924092341670`
(`ocr/typed.py`, OCR works `mitchell-ephraim-1` and `-2`).

Two documents: the refutations, a section to each discourse in the print's order, and the
discourse on virginity that volume II prints among them, which refutes nobody. Left out: the
introductions, Burkitt's essay, the notes, the side headings and the palimpsest's page and line
numbers in the margin, the titles and "End of ..." lines (the labels carry them), and the
editors' line that Against Mani breaks off.

The one manuscript is a palimpsest, washed and written over, and much of volume II is lost.
The editors' marks stay: dots where words are lost, square brackets round words they restored,
round ones round words the translator supplied. A row of asterisks, a longer loss, becomes the
same dots, at the end of the paragraph before it, or before a discourse's first words where
its opening is lost.

Volume II ends with the editors' corrections to volume I's translation (pp. 235-237); the
frozen text of volume I holds them, each a tracked fix.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.roman import from_roman  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

OCR_WORKS = ("mitchell-ephraim-1", "mitchell-ephraim-2")
SCANS = ("proserefutations01ephruoft", "cu31924092341670")
SOURCE = "church-fathers"
AUTHOR = "Ephrem the Syrian"


@dataclass(frozen=True)
class Section:
    volume: int          # 1 or 2
    head: str            # the print's title line that opens it, in capitals
    key: str
    label: str
    stanzas: int = 0     # the number of its last stanza, where the print numbers them


@dataclass(frozen=True)
class Work:
    slug: str
    title: str
    genre: str
    sections: tuple[Section, ...]


WORKS = (
    Work("prose-refutations", "Prose Refutations of Mani, Marcion, and Bardaisan", "treatise", (
        Section(1, "THE FIRST AGAINST THE FALSE TEACHERS", "hypatius-1",
                "First Discourse to Hypatius, Against the False Teachers"),
        Section(1, "THE SECOND (DISCOURSE) TO HYPATIUS AGAINST MANI AND MARCION AND BARDAISAN",
                "hypatius-2",
                "Second Discourse to Hypatius, Against Mani and Marcion and Bardaisan"),
        Section(1, "THE THIRD DISCOURSE AGAINST THE TEACHINGS", "hypatius-3",
                "Third Discourse to Hypatius, Against the Teachings"),
        Section(1, "THE FOURTH DISCOURSE AGAINST FALSE TEACHINGS.", "hypatius-4",
                "Fourth Discourse to Hypatius, Against False Teachings"),
        Section(1, "THE FIFTH DISCOURSE AGAINST THE FALSE TEACHINGS.", "hypatius-5",
                "Fifth Discourse to Hypatius, Against the False Teachings"),
        Section(2, "AGAINST BARDAISAN'S \"DOMNUS.\"", "domnus",
                "Against Bardaisan's Discourse \"Of Domnus\""),
        Section(2, "AGAINST MARCION I.", "marcion-1", "First Discourse Against Marcion"),
        Section(2, "AGAINST MARCION II.", "marcion-2", "Second Discourse Against Marcion"),
        Section(2, "AGAINST MARCION III.", "marcion-3", "Third Discourse Against Marcion"),
        Section(2, "AGAINST BARDAISAN.", "bardaisan", "Discourse Against Bardaisan", 96),
        Section(2, "AGAINST MANI.", "mani", "Discourse Against Mani"))),
    Work("on-virginity", "Discourse on Virginity", "sermon", (
        Section(2, "ON VIRGINITY.", "discourse", "Stanzas I–LV", 55),)),
)
_GAP = re.compile(r"\s*(?:\*\s*){5,}")
_STANZA = re.compile(r"^([IVXLC]+)(?: and ([IVXLC]+))?(?:\.| \. \. \.)(?= |$)")
# The paragraphs of each section of the frozen texts, in the order of WORKS.
PARAGRAPHS = (52, 41, 43, 42, 70, 56, 40, 15, 16, 94, 44, 55)
_NOT_PRESERVED = "The end of this Discourse is not preserved"


def _quotes(text: str) -> str:
    """Quotation marks the transcription left standing between spaces, put on their words."""
    out: list[str] = []
    is_open = {"'": False, '"': False}
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in is_open:
            before = text[i - 1] if i else " "
            after = text[i + 1] if i + 1 < n else " "
            if before.isalnum() and after.isalnum():
                pass                                      # an apostrophe
            elif before == " " and (after == " " or not after.isalnum()):
                closes = is_open[ch] or text[i + 1:i + 3].lstrip()[:1] in tuple(",;:?!)")
                if closes or after != " ":                # it closes the words before it
                    if closes and out and out[-1] == " ":
                        out.pop()
                    is_open[ch] = not closes
                else:                                     # it opens the words after it
                    is_open[ch] = True
                    out.append(ch)
                    i += 2
                    continue
            elif before in " ([—" or not i:
                is_open[ch] = True
            else:
                is_open[ch] = False
        out.append(ch)
        i += 1
    return "".join(out)


def clean(text: str) -> str:
    """A paragraph with its dashes, dots and spacing set as one, and a longer loss (a row of
    asterisks) as the dots of a shorter one."""
    text = _GAP.sub(" . . . ", text)
    text = re.sub(r"\s*-{2,}\s*", "—", text)
    text = re.sub(r"\.{3,}", lambda m: " ".join(m[0]), text)
    text = re.sub(r"(?<=\w)(?=\. \. \.)", " ", text)
    text = _quotes(re.sub(r"\s+", " ", text).strip())
    text = re.sub(r"(?<!\.) +([,;:?!]|\.(?! \.))", r"\1", text)
    text = re.sub(r"(\. \. \.)(?:[ —]+\. \. \.)+(?! ?\.)", r"\1", text)
    text = re.sub(r" ?— ?", "—", text)
    text = re.sub(r"\. \. \. (?=[\],?!])", ". . .", text.replace("[ . . .", "[. . ."))
    text = re.sub(r"(?<=etc\.) (?=[?!,;])", "", text)
    return re.sub(r"—(?=\. \.)", "— ", re.sub(r"(?<=\. \.)—", " —", text)).strip()


def _opening(text: str) -> str:
    """A discourse's first word, set in capitals by the print ("LOOK at", "I. PUT off")."""
    return re.sub(r"^((?:I\. )?)(I )?([A-Z])([A-Z]+)\b",
                  lambda m: (m[1] + (m[2] or "") + (m[3].lower() if m[2] else m[3])
                             + m[4].lower()), text)


def sections(texts: list[dict]) -> dict[str, tuple[list[str], list[int]]]:
    """Each section's paragraphs, with the page each opens on and the page the last ends on."""
    out: dict[str, tuple[list[str], list[int]]] = {}
    for volume, data in enumerate(texts, 1):
        heads = {s.head: s for w in WORKS for s in w.sections if s.volume == volume}
        ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
        now: tuple[list[str], list[int]] | None = None
        end, lost = 0, False
        for para in read_paragraphs(data):
            text = para.text.strip()
            if text in heads:
                if now:
                    now[1].append(max(now[1][-1], min(end, int(para.page))))
                now = out[heads[text].key] = ([], [])
                continue
            if (text.isupper() and not _GAP.search(text)) or text.startswith(_NOT_PRESERVED):
                continue
            if now is None:
                raise ValueError(f"{OCR_WORKS[volume - 1]}: text before the first head: {text[:60]!r}")
            end = ends[para.source]
            if _GAP.fullmatch(text):
                if not now[0]:
                    lost = True
                elif not now[0][-1].endswith(". . ."):
                    now[0][-1] += " . . ."
                continue
            text = clean(text)
            now[0].append(text if now[0] or lost else _opening(text))
            if lost:
                now[0][-1], lost = f". . . {text}", False
            now[1].append(int(para.page))
        assert now
        now[1].append(end)
    missing = [s.key for w in WORKS for s in w.sections if s.key not in out]
    if missing:
        raise ValueError(f"sections missing: {missing}")
    for section in (s for w in WORKS for s in w.sections if s.stanzas):
        read = [from_roman(n) for p in out[section.key][0] if (m := _STANZA.match(p))
                for n in m.groups() if n]
        if read != list(range(1, section.stanzas + 1)):
            lacking = sorted(set(range(1, section.stanzas + 1)) - set(read))
            raise ValueError(f"{section.key}: stanzas lost or out of order: {lacking or read}")
    return out


def source_key(work: Work) -> str:
    return f"{SOURCE}/{SCANS[work.sections[0].volume - 1]}/{work.slug}"


def build_documents(texts: list[dict] | None = None) -> list[Document]:
    frozen = texts is None
    texts = [read_text(w) for w in OCR_WORKS] if texts is None else texts
    read = sections(texts)
    found = tuple(len(read[s.key][0]) for w in WORKS for s in w.sections)
    if frozen and found != PARAGRAPHS:
        raise ValueError(f"paragraphs lost or added: {found}, not {PARAGRAPHS}")
    out = []
    for work in WORKS:
        passages: list[Passage] = []
        for section in work.sections:
            paras, pages = read[section.key]
            chapter_key = make_anchor(work.slug, section.key)
            cut = _pieces(paras, ())
            base = f"{work.title}, {section.label}"
            for n, (anchor, (first, body)) in enumerate(
                    zip(piece_anchors(chapter_key, cut), cut), 1):
                after = max(cut[n][0], first + 1) if n < len(cut) else len(paras)
                passages.append(label_passage(Passage(
                    content=body, reference=piece_reference(base, None, None, n, len(cut)),
                    anchor=anchor, chapter_key=chapter_key, chapter_label=section.label,
                    position=len(passages), unit_label=None,
                    metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
                    texts[section.volume - 1]["metadata"]["scan_id"]))
        scan = SCANS[work.sections[0].volume - 1]
        out.append(Document(
            id=resolve_document_id(SOURCE, source_key(work), (SOURCE, scan, work.slug)),
            collection=SOURCE, title=work.title, author=AUTHOR, year=None,
            metadata={"source": "C. W. Mitchell's translation (London, 1912 and 1921, vol. II "
                                "completed by A. A. Bevan and F. C. Burkitt), Roger Pearse's "
                                "transcription checked against the Internet Archive scans (1.2f)",
                      "source_key": source_key(work), "source_file": f"{scan}/",
                      "url": f"https://archive.org/details/{scan}",
                      "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
            passages=passages))
    return out


__all__ = ["OCR_WORKS", "WORKS", "build_documents", "clean", "sections", "source_key"]
