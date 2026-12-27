"""S. Pacian of Barcelona, translated by C. H. Collyns (5.6a, the expansion sweep's section 5):
his extant works as *A Library of Fathers* 17 prints them after S. Cyprian's Epistles (Oxford:
John Henry Parker, 1844), pp. 317–384, from Roger Pearse's transcription checked against the
scan `epistlesofscypri00cypruoft` (`ocr/typed.py`, OCR work `lf-pacian`).

Three documents: the letters to the Novatian Sympronian (a section each), the exhortation to
penance (*Paraenesis*) and the discourse on baptism. The print numbers their paragraphs from 1
in each piece, so a piece opens where the numbers start again. A letter's greeting stays as its
first line. Left out: the editors' preface, the print's titles (the labels carry them), its page
headings, which the transcription gathers over two letters (set apart), the notes and the
scripture references in the margin. Where the print's numbers skip or repeat (Letter I has two
5s, Letter II no 4 or 6), they stay as printed.

Scripture set in italics is quoted, as in Cyril on S. John (`cyril_scans.quoted`); inside a
speech the print already quotes, with single marks. A run the transcription begins or ends a word
away from the print's is put right (`_runs`).
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces, quoted  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "lf-pacian"
SCAN = "epistlesofscypri00cypruoft"
SOURCE = "church-fathers"
AUTHOR = "Pacian of Barcelona"


@dataclass(frozen=True)
class Work:
    slug: str
    title: str
    genre: str
    # Each piece's (key, label, last paragraph number), in the print's order.
    pieces: tuple[tuple[str, str, int], ...]


WORKS = (
    Work("letters-to-sympronian", "Letters to Sympronian", "letter", (
        ("letter-1", "Letter I, Of the Catholic Name", 15),
        ("letter-2", "Letter II, Concerning Novatian's Letter", 17),
        ("letter-3", "Letter III, Against the Treatise of the Novatians", 56))),
    Work("exhortation-to-penance", "Exhortation to Penance", "treatise", (
        ("exhortation", "The Paraenesis, or Treatise of Exhortation unto Penance", 25),)),
    Work("on-baptism", "On Baptism", "sermon", (
        ("discourse", "Discourse on Baptism, to the Faithful and the Catechumens", 8),)),
)
_GREETING = re.compile(r"^Pacian (?:the Bishop )?to Sympronian his brother, greeting\.$")
_NUMBER = re.compile(r"^(\d+)\. ")


# Words the transcription's italics take in and the print sets in roman (pp. 358, 384).
_ROMAN = re.compile(r"(?<=carried about of winds)\s+we$|^us,\s+(?=forgiving us)|(?<=all sins,)\s+as$")
# The names given to Cyprian's people, in italics but no quotation.
_NAMES = "Apostaticum, Capitolinum"
# What stands between the two halves of a quotation: ", says the Apostle,".
_SPEAKER = re.compile(r"[\s,]*(?:as )?(?:he|it|the Apostle|says)\b[\w\s]*,?\s*", re.I)


def _runs(text: str, italics: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The paragraph's Scripture as the print sets it."""
    runs: list[tuple[int, int]] = []
    for s, e in italics:
        if runs and not re.search(r"\w", text[runs[-1][1]:s]):
            runs[-1] = (runs[-1][0], e)      # only a note's call parted them
            continue
        if text[s:e].strip().startswith(_NAMES):
            continue
        while m := _ROMAN.search(text[s:e]):
            s, e = (s + m.end(), e) if not m.start() else (s, s + m.start())
        if re.search(r"[,;] I $", text[:s]):  # its first word, left in roman
            s -= 2
        runs.append((s, e))
    return runs


def _halves(text: str, runs: list[tuple[int, int]]) -> set[tuple[int, int]]:
    """The one-word halves of quotations their speaker's name interrupts ("We," says the
    Apostle, "have no such custom")."""
    out = set()
    for a, b in zip(runs, runs[1:]):
        if _SPEAKER.fullmatch(text[a[1]:b[0]]) and re.search(r"sa[iy]|written", text[a[1]:b[0]]):
            out |= {x for x in (a, b) if len(text[x[0]:x[1]].split()) == 1}
    return out


def scripture(text: str, italics: list[tuple[int, int]]) -> str:
    """The paragraph with its Scripture quoted, the print's marks and spacing set as one."""
    runs = _runs(text, italics)
    # `quoted` passes over a single word and a run that ends the speech it stands in.
    for s, e in reversed(runs):
        ends = re.match(r"\.?\"", text[e:]) and text[:s].count('"') % 2 and text[s - 1] == " "
        if ends or (s, e) in _halves(text, runs):
            trail = "" if ends else re.search(r"[\s,;]*$", text[s:e])[0]
            text = f"{text[:s]}“{text[s:e - len(trail)]}”{trail}{text[e:]}"
            runs = [(a + 2 * (a > s), b + 2 * (a > s)) for a, b in runs if (a, b) != (s, e)]
    out, speech = [], False
    for ch in quoted(text, runs):
        if ch == '"':
            speech = not speech
        out.append(("'" if speech else '"') if ch in "“”" else ch)
    text = re.sub(r"\s*-{2,}\s*", "—", "".join(out))
    # The transcription leaves a space where a note's call stood.
    text = re.sub(r"(?<!\.)\s+([,;:?!)]|\.(?! \.))(?=[\s'\"]|$)", r"\1", text)
    text = re.sub(r"(\([^()\"]*\"[^()\"]*)\)\"", r'\1")', text)   # closed inside its bracket
    return re.sub(r" {2,}", " ", text).strip()


def pieces(data: dict) -> list[tuple[list[str], list[int]]]:
    """Each piece's paragraphs, with the page each opens on and the page the last ends on."""
    ends = {p["id"]: int(p["pages"][-1]) for p in data["passages"]}
    # The works after the first, by their place among the pieces: each opens a fresh page.
    fresh = {sum(len(w.pieces) for w in WORKS[:i]) for i in range(1, len(WORKS))}
    out: list[tuple[list[str], list[int]]] = []
    greeting, end = None, 0
    for para in read_paragraphs(data):
        if _GREETING.match(para.text):
            greeting = para
            continue
        if para.setting.startswith("quote"):
            continue                          # the page headings gathered over a letter
        m = _NUMBER.match(para.text)
        if m and m[1] == "1":
            if out:
                out[-1][1].append(min(end, int((greeting or para).page) - (len(out) in fresh)))
            out.append(([], []))
            if greeting:
                out[-1][0].append(greeting.text)
                out[-1][1].append(int(greeting.page))
                greeting = None
        if not m or not out or greeting:
            raise ValueError(f"{WORK}: a paragraph out of place: {para.text[:60]!r}")
        out[-1][0].append(scripture(para.text, para.italics))
        out[-1][1].append(int(para.page))
        end = ends[para.source]
    out[-1][1].append(end)
    last = [int(_NUMBER.match(paras[-1])[1]) for paras, _ in out]
    if last != [n for work in WORKS for _, _, n in work.pieces]:
        raise ValueError(f"{WORK}: pieces missing or cut short: {last}")
    return out


def source_key(work: Work) -> str:
    return f"{SOURCE}/{SCAN}/{work.slug}"


def build_documents(data: dict | None = None) -> list[Document]:
    data = data if data is not None else read_text(WORK)
    read = iter(pieces(data))
    out = []
    for work in WORKS:
        passages: list[Passage] = []
        for key, label, _ in work.pieces:
            paras, pages = next(read)
            chapter_key = make_anchor(work.slug, key)
            cut = _pieces(paras, frozenset(paras[:1]) if _GREETING.match(paras[0]) else ())
            base = f"{work.title}, {label}" if len(work.pieces) > 1 else work.title
            for n, (anchor, (first, body)) in enumerate(
                    zip(piece_anchors(chapter_key, cut), cut), 1):
                after = cut[n][0] if n < len(cut) else len(paras)
                passages.append(label_passage(Passage(
                    content=body, reference=piece_reference(base, None, None, n, len(cut)),
                    anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                    position=len(passages), unit_label=None,
                    metadata={"pages": [str(x) for x in range(pages[first], pages[after] + 1)]}),
                    data["metadata"]["scan_id"]))
        out.append(Document(
            id=resolve_document_id(SOURCE, source_key(work), (SOURCE, SCAN, work.slug)),
            collection=SOURCE, title=work.title, author=AUTHOR, year=None,
            metadata={"source": "C. H. Collyns's translation (A Library of Fathers 17, Oxford, "
                                "1844), Roger Pearse's transcription checked against the "
                                "Internet Archive scan (1.2f)",
                      "source_key": source_key(work), "source_file": f"{SCAN}/",
                      "url": f"https://archive.org/details/{SCAN}",
                      "genre": work.genre, "anchor_scheme": ANCHOR_SCHEME},
            passages=passages))
    return out


__all__ = ["WORK", "WORKS", "build_documents", "pieces", "scripture", "source_key"]
