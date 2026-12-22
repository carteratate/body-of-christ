"""The notice on a work transcribed from a scan (`app/transcription.py`)."""
import pytest

from app import transcription
from app.models.documents import DocumentResponse

BOOK = {"full_title": "Mariology: A Dogmatic Treatise", "edition": "Authorized English version",
        "place": "St. Louis", "publisher": "B. Herder", "year": 1914}
MADE = {"method": "ocr-ai-proofread", "human_checked": False,
        "scan_url": "https://archive.org/details/mariologydogmati00pohl"}


def test_the_notice_names_the_process_the_edition_and_the_scan():
    notice = transcription.notice({"transcription": MADE, "bibliography": BOOK})
    assert notice.text == (
        "This digital transcription was prepared from a scanned historical edition using "
        "automated text recognition and AI-assisted proofreading. It has not been "
        "independently verified by a human editor.")
    assert notice.scan_url == MADE["scan_url"]
    assert notice.edition == ("Mariology: A Dogmatic Treatise. Authorized English version. "
                              "St. Louis: B. Herder, 1914.")
    assert notice.supplied_pages == []


def test_a_page_from_a_second_copy_is_named():
    pages = [{"page": "2", "scan": "x", "leaf": 10, "reason": "blank",
              "url": "https://archive.org/details/x/page/n10"},
             {"page": 58, "reason": "illegible", "url": "javascript:alert(1)"},
             {"page": "9", "reason": "eaten"}, {"reason": "blank"}, "junk"]
    notice = transcription.notice({"transcription": MADE,
                                   "bibliography": {**BOOK, "supplied_pages": pages}})
    assert [(p.text, p.url) for p in notice.supplied_pages] == [
        ("Page 2 was supplied from a second digitized copy of the same edition because the "
         "corresponding page in the primary scan was blank.",
         "https://archive.org/details/x/page/n10"),
        ("Page 58 was supplied from a second digitized copy of the same edition because the "
         "corresponding page in the primary scan was illegible.", None),
        ("Page 9 was supplied from a second digitized copy of the same edition.", None)]


def test_a_human_check_drops_only_the_sentence_that_would_be_false():
    notice = transcription.notice({"transcription": {**MADE, "human_checked": True}})
    assert notice.text == transcription.PREPARED
    assert notice.edition is None


@pytest.mark.parametrize("metadata", [
    None, "text", {}, {"text_source": "ocr"}, {"bibliography": BOOK}, {"transcription": "yes"},
    {"transcription": {**MADE, "method": "typed"}},
    {"transcription": {**MADE, "scan_url": "https://example.com/scan"}},
    {"transcription": {**MADE, "scan_url": None}},
])
def test_no_notice_where_the_metadata_does_not_ask_for_one(metadata):
    assert transcription.notice(metadata) is None


def test_a_document_without_a_notice_keeps_its_fields():
    doc = DocumentResponse(id="d", collection="papal", title="T", chunk_count=1)
    assert doc.transcription_notice is None
