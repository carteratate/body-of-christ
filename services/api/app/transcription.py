"""The notice on a work TheoCorpus transcribed from a scan with OCR and AI proofreading
(Carter, 21 Dec 2026), shown in the reader's overview with the book's bibliographic details.

It is driven by each document's own metadata, so it appears only where it is true:

- `metadata.transcription`: `{method: "ocr-ai-proofread", human_checked, scan_url}`. No
  notice without it, or with a method this API does not know. "Not independently verified by
  a human editor" is said only while `human_checked` is false.
- `metadata.bibliography`: the edition transcribed (`full_title`, `edition`, `place`,
  `publisher`, `year`) and `supplied_pages`, the pages the scan lacked, taken from another
  copy of the same edition: `{page, reason: blank | illegible, url}`.

The `datapipeline` adapters write both (`ingest/preuss_scans.py`).
"""
from __future__ import annotations

from typing import Any

from app.models.corpus import SuppliedPage, TranscriptionNotice

METHOD = "ocr-ai-proofread"
PREPARED = ("This digital transcription was prepared from a scanned historical edition using "
            "automated text recognition and AI-assisted proofreading.")
NOT_CHECKED = "It has not been independently verified by a human editor."
REASONS = ("blank", "illegible")


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _scan_url(value: Any) -> str | None:
    url = _text(value)
    return url if url and url.startswith("https://archive.org/details/") else None


def _edition(book: dict) -> str | None:
    """"Mariology: A Dogmatic Treatise …. Authorized English version …. St. Louis: B. Herder,
    1914." """
    imprint = ", ".join(str(part) for part in (
        ": ".join(p for p in (_text(book.get("place")), _text(book.get("publisher"))) if p),
        book.get("year")) if part)
    parts = [p for p in (_text(book.get("full_title")), _text(book.get("edition")), imprint) if p]
    return " ".join(p if p.endswith(".") else f"{p}." for p in parts) or None


def _supplied(book: dict) -> list[SuppliedPage]:
    out = []
    pages = book.get("supplied_pages")
    for entry in pages if isinstance(pages, list) else []:
        if not isinstance(entry, dict):
            continue
        page, reason = str(entry.get("page") or "").strip(), entry.get("reason")
        if page:    # a supplied page is always disclosed, with or without a reason we know
            because = (f" because the corresponding page in the primary scan was {reason}"
                       if reason in REASONS else "")
            out.append(SuppliedPage(
                text=(f"Page {page} was supplied from a second digitized copy of the same "
                      f"edition{because}."),
                url=_scan_url(entry.get("url"))))
    return out


def notice(metadata: Any) -> TranscriptionNotice | None:
    """The document's notice, or None for one whose metadata does not say it needs it."""
    if not isinstance(metadata, dict):
        return None
    made, book = metadata.get("transcription"), metadata.get("bibliography")
    if not isinstance(made, dict) or made.get("method") != METHOD:
        return None
    scan_url = _scan_url(made.get("scan_url"))
    if scan_url is None:      # the notice sends readers to the scan, so it needs one
        return None
    book = book if isinstance(book, dict) else {}
    text = PREPARED if made.get("human_checked") is True else f"{PREPARED} {NOT_CHECKED}"
    return TranscriptionNotice(text=text, scan_url=scan_url, edition=_edition(book),
                               supplied_pages=_supplied(book))
