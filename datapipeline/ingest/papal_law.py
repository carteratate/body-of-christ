"""The popes' laws in Church law: the papal coverage plan's phase 3
(docs/corpus-cleanup/papal-coverage-plan.md, section 1's "Legislation for Church law").

Source: each law's English page on vatican.va, vendored in `sources/papal-law/` with its
manifest (`scripts/vendor_sources.py --collection papal-law`). The directory is no
collection's: the documents publish in Church law beside the Code and Universi Dominici
Gregis (`publication.SOURCE_BUILDS["church-law"]`), registered under that key.

Each page is read by the papal parser (`ingest/papal_common.py`) with `articles`: a law's
introduction is read as any papal document's, then each article is one passage ("Art. 12",
"Can. 1671", "Art. V"), the headings between them its chapters. A text that is no longer
law (a law another replaced, or one abrogated) is history (rule F, D5): every passage has
`searchable = False`, and the registry points the document at the law that replaced it
(`superseded_by`, `superseded_note`; `scripts/papal_coverage_registry.py`).
"""
from __future__ import annotations

import json
import os

from bs4 import BeautifulSoup

from ingest import papal_common
from model import Document

COLLECTION = "church-law"
SOURCE_DIR = "papal-law"
_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sources",
                    SOURCE_DIR)

# History documents, by manifest slug: the slug of the law that replaced each (None where
# the corpus holds no successor), and the label the reader shows with it.
HISTORY: dict[str, tuple[str | None, str]] = {
    "apostolica-sollicitudo": (
        "episcopalis-communio",
        "Superseded text, kept as history: Episcopalis Communio (2018) now governs the "
        "Synod of Bishops."),
    "causas-matrimoniales": (
        "mitis-iudex-dominus-iesus",
        "Superseded text, kept as history: Mitis Iudex Dominus Iesus (2015) reformed the "
        "process for declaring a marriage null."),
    "sapientia-christiana": (
        "veritatis-gaudium",
        "Superseded text, kept as history: Veritatis Gaudium (2017) now governs "
        "ecclesiastical universities and faculties."),
    "pastor-bonus": (
        "praedicate-evangelium",
        "Superseded text, kept as history: Praedicate Evangelium (2022) now governs the "
        "Roman Curia."),
    "ecclesia-dei": (
        None,
        "Superseded text, kept as history: the Pontifical Commission Ecclesia Dei it "
        "established was suppressed in 2019."),
    "sacramentorum-sanctitatis-tutela": (
        None,
        "Superseded text, kept as history: the norms it promulgated were revised in 2010 "
        "and 2021."),
    "summorum-pontificum": (
        "traditionis-custodes",
        "Superseded text, kept as history: Traditionis Custodes (2021) abrogated it."),
    "vos-estis-lux-mundi-2019": (
        "vos-estis-lux-mundi",
        "Superseded text, kept as history: the definitive text of 2023 replaced these "
        "norms, given for three years ad experimentum."),
}


def manifest() -> list[dict]:
    with open(os.path.join(_SRC, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def build_document(entry: dict) -> Document:
    with open(os.path.join(_SRC, entry["file"]), "rb") as f:
        soup = BeautifulSoup(f.read(), "lxml")
    toks = papal_common.tokens(soup, entry["slug"], articles=True)
    doc = papal_common.document_from_tokens(
        entry, COLLECTION, toks, metadata={"source_file": f"../{SOURCE_DIR}/{entry['file']}"})
    if entry["slug"] in HISTORY:
        for p in doc.passages:
            p.searchable = False
    return doc


def build_documents() -> list[Document]:
    return [build_document(e) for e in manifest()]
