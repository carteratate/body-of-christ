"""Palladius, *The Dialogue concerning the Life of Chrysostom*, in Herbert Moore's
translation (Translations of Christian Literature, Series I; London: S.P.C.K., 1921): one
document (corpus-cleanup 5.6a, the expansion sweep's section 5). Built as the Lausiac
History was: from Roger Pearse's transcription (tertullian.org, public domain) checked
against the scan of the same printing, `thedialogueofpal00mooruoft` (`ocr/typed.py`), read
from the frozen text `ocr/texts/moore-palladius-dialogue.json`.

Each of Moore's twenty chapters is a section. The printed chapter headings ("CHAPTER I.
INTRODUCTORY") are carried by the labels ("Chapter I, Introductory") and left out of the
text; Moore's sub-headings ("The Sin of Self-seeking in Spiritual Things") and the
speakers' names ("Deac.", "Bish.") stay, as printed, and so do the words he adds in
brackets ("beyond the boundaries [of a province]"). Moore's introduction, his notes and
their calls, the margin's section numbers and his index of key-words are left out (rule G).
The printed dash, which Pearse types as hyphens, is set as one ("—"), and a possessive he
types with a space ("Chrysostom' s") is closed up. Paragraphs pack into
passages up to `MAX_CHARS`, as Cyril's do.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from identity import PIECE_MARK, anchor as make_anchor  # noqa: E402
from ingest.cyril_scans import _pieces  # noqa: E402
from ingest.cyril_vol47 import read_paragraphs  # noqa: E402
from ingest.pieces import piece_reference  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

WORK = "moore-palladius-dialogue"
SCAN = "thedialogueofpal00mooruoft"
SOURCE = "church-fathers"
SLUG = "dialogue-on-the-life-of-chrysostom"
TITLE = "Dialogue on the Life of Chrysostom"
AUTHOR = "Palladius"
YEAR = 408      # about 408 (Quasten II, Spanish, Palladius, p. 196)
CHAPTERS = 20
_CHAPTER = re.compile(r"^CHAPTER ([IVXL]+)\.\s+(.+)$")
_DASH = re.compile(r"\s*-{2,}\s*|\s+-\s+")
_SMALL = {"a", "an", "and", "at", "by", "for", "in", "of", "on", "the", "to", "with", "who",
          "is", "against"}


def _roman(s: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50}
    return sum(-values[a] if b and values[b] > values[a] else values[a]
               for a, b in zip(s, list(s[1:]) + [None]))


def _name(heading: str) -> str:
    """'THE MONKS OF NITRIA' as 'The Monks of Nitria'."""
    out = []
    for k, w in enumerate(heading.split()):
        low = w.lower()
        out.append(low if (k and low in _SMALL) or w.islower() else w.capitalize())
    return " ".join(out)


_SPACED_POSSESSIVE = re.compile(r"(\w)['’] s\b")     # Pearse's "Chrysostom' s"

# Moore's sub-headings, printed centred in italics ("An Illustration from the New
# Testament"), are whole paragraphs: short, no speaker's name, and no closing mark but
# in the one printed with a stop. A heading goes with the paragraph under it.
_SPEAKER = re.compile(r"(Deac|Bish|Episc)\.")
_CLOSED = re.compile(r"[.?:!,;—-]$")
_STOPPED_HEADINGS = frozenset({"Chrysostom as Deacon and Priest."})


def _is_heading(paragraph: str) -> bool:
    return (len(paragraph) < 100 and not _SPEAKER.match(paragraph)
            and (paragraph in _STOPPED_HEADINGS or not _CLOSED.search(paragraph)))


def _span(start: str, end: str) -> list[str]:
    if start.isdigit() and end.isdigit() and int(start) <= int(end):
        return [str(n) for n in range(int(start), int(end) + 1)]
    return list(dict.fromkeys([start, end]))


def paragraph_pages(data: dict) -> list[list[str]]:
    """The pages each paragraph runs over, in `read_paragraphs`' order: from the page it
    opens on to the one the next opens on, or to its checked passage's last page."""
    out: list[list[str]] = []
    for p in data["passages"]:
        opens = p.get("paragraph_pages") or []
        kept = [k for k, q in enumerate(p["text"].split("\n\n")) if q.strip()]
        for j, k in enumerate(kept):
            start = opens[k] if k < len(opens) else p["pages"][0]
            following = kept[j + 1] if j + 1 < len(kept) else None
            end = (opens[following] if following is not None and following < len(opens)
                   else p["pages"][-1])
            out.append(_span(start, end))
    return out


def _last_paragraph(pieces: list[tuple[int, str]], n: int, count: int) -> int:
    """The last paragraph piece `n` (from 1) holds: the one before the next piece's first,
    or its own first where the next piece goes on inside it."""
    following = pieces[n][0] if n < len(pieces) else count
    return following - 1 if following > pieces[n - 1][0] else pieces[n - 1][0]


def _clean(paragraph: str) -> str:
    return clean_text(_SPACED_POSSESSIVE.sub(r"\1's", _DASH.sub("—", paragraph)))


def _label(heading: str) -> str:
    """'THE TRIAL OF ANTONINUS----CHRYSOSTOM 'S VISIT TO EPHESUS' as 'The Trial of
    Antoninus—Chrysostom's Visit to Ephesus'."""
    heading = re.sub(r"\s+'S\b", "'S", _DASH.sub(" — ", heading))
    return _name(heading).replace(" — ", "—").replace("'S", "'s")


def source_key() -> str:
    return f"{SOURCE}/{SCAN}/{SLUG}"


def sections(data: dict) -> list[tuple[str, str, list[str], list[list[str]]]]:
    """(key, label, paragraphs, pages) of each chapter, in order; `pages` holds the pages
    each paragraph runs over, one list per paragraph."""
    out: list[tuple[str, str, list[str], list[list[str]]]] = []
    paras = read_paragraphs(data)
    spans = paragraph_pages(data)
    if len(spans) != len(paras):
        raise ValueError(f"{WORK}: {len(spans)} page spans for {len(paras)} paragraphs")
    for para, span in zip(paras, spans):
        text = para.text
        m = _CHAPTER.match(text)
        if m:
            n = _roman(m.group(1))
            if n != len(out) + 1:
                raise ValueError(f"{WORK}: Chapter {m.group(1)} out of order")
            out.append((f"chapter-{n}", f"Chapter {m.group(1)}, {_label(m.group(2))}", [], []))
            continue
        if not out:
            raise ValueError(f"{WORK}: the text opens {text[:40]!r}, not Chapter I")
        out[-1][2].append(text)
        out[-1][3].append(span)
    if len(out) != CHAPTERS:
        raise ValueError(f"{WORK}: {len(out)} chapters, not {CHAPTERS}")
    return out


def build_document(data: dict | None = None) -> Document:
    data = data if data is not None else read_text(WORK)
    did = resolve_document_id(SOURCE, source_key(), (SOURCE, SLUG))
    passages: list[Passage] = []
    for key, label, paras, pages in sections(data):
        chapter_key = make_anchor(SLUG, key)
        pieces = _pieces(paras, frozenset(p for p in paras if _is_heading(p)))
        seen: dict[int, int] = {}
        for n, (first, body) in enumerate(pieces, 1):
            last = _last_paragraph(pieces, n, len(paras))
            seen[first] = seen.get(first, 0) + 1
            anchor = chapter_key if n == 1 else (
                f"{chapter_key}{PIECE_MARK}p{first + 1}"
                + (f"-{seen[first]}" if seen[first] > 1 else ""))
            content = "\n\n".join(_clean(q) for q in body.split("\n\n"))
            passage = Passage(
                content=content,
                reference=piece_reference(f"{TITLE}, {label}", None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata={"pages": list(dict.fromkeys(
                    pg for span in pages[first:last + 1] for pg in span))})
            passages.append(label_passage(passage, data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=TITLE, author=AUTHOR, year=YEAR,
        metadata={"source": "Herbert Moore's The Dialogue of Palladius concerning the Life "
                            "of Chrysostom (London, 1921), Roger Pearse's transcription "
                            "checked against the Internet Archive scan (1.2f)",
                  "source_key": source_key(), "source_file": f"{SCAN}/",
                  "url": f"https://archive.org/details/{SCAN}",
                  "genre": "other", "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)


def build_documents() -> list[Document]:
    return [build_document()]


__all__ = ["WORK", "build_document", "build_documents", "sections"]
