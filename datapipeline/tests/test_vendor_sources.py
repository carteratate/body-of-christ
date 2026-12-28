"""scripts/vendor_sources.py when a download fails (no network, a temporary sources tree)."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import httpx
import pytest

import source_lock
import vendor_sources as V


@pytest.fixture
def web(tmp_path, monkeypatch):
    """A site whose pages are `web.pages` ({url: bytes}); any other URL answers 404."""
    class Web:
        pages: dict[str, bytes] = {}
        sources = tmp_path / "sources"
        asked: list[str] = []

        def run(self, collection, *flags):
            """The exit status of one run."""
            self.asked.clear()
            V._failed.clear()       # each run is its own process
            monkeypatch.setattr(sys, "argv", ["vendor_sources.py", "--collection", collection, *flags])
            try:
                V.main()
            except SystemExit as exc:
                return exc.code
            return 0

        def manifest(self, collection, name="manifest.json"):
            return json.loads((self.sources / collection / name).read_text())

    web = Web()

    def answer(request):
        url = str(request.url)
        web.asked.append(url)
        return httpx.Response(200, content=web.pages[url]) if url in web.pages else httpx.Response(404)

    monkeypatch.setattr(V, "_client", lambda: httpx.Client(transport=httpx.MockTransport(answer)))
    monkeypatch.setattr(V, "_SOURCES", str(web.sources))
    monkeypatch.setattr(V, "_DELAY", 0)
    monkeypatch.setattr(source_lock, "SOURCES", Path(web.sources))
    monkeypatch.setattr(source_lock, "LOCK_PATH", tmp_path / "source_lock.json")
    return web


TWO = [("Humani Generis", "Pope Pius XII", 1950, "https://www.vatican.va/hg.html"),
       ("Vix Pervenit", "Pope Benedict XIV", 1745, "https://example.org/vix.htm")]


@pytest.fixture
def two_encyclicals(web, monkeypatch):
    monkeypatch.setitem(V.VENDORS, "encyclicals", lambda force: V._vendor_papal("encyclicals", TWO, force))
    web.pages = {TWO[0][3]: b"<p>one</p>", TWO[1][3]: b"<p>two</p>"}
    assert web.run("encyclicals") == 0
    return web


def test_a_failed_refresh_keeps_the_entry_and_exits_nonzero(two_encyclicals, capsys):
    web = two_encyclicals
    before = web.manifest("encyclicals")
    lock = source_lock.LOCK_PATH.read_text()
    assert len(before) == 2
    del web.pages[TWO[1][3]]
    assert web.run("encyclicals", "--force") == 1
    assert web.manifest("encyclicals") == before
    assert source_lock.LOCK_PATH.read_text() == lock
    assert (web.sources / "encyclicals" / "vix-pervenit.html").read_bytes() == b"<p>two</p>"
    assert TWO[1][3] in capsys.readouterr().err.split("FAILED")[1]


def test_a_successful_refresh_beside_a_failure_is_recorded(two_encyclicals):
    web = two_encyclicals
    before = web.manifest("encyclicals")
    web.pages = {TWO[0][3]: b"<p>one, corrected</p>"}
    assert web.run("encyclicals", "--force") == 1
    after = web.manifest("encyclicals")
    assert after[1] == before[1]
    assert after[0]["bytes"] == len(b"<p>one, corrected</p>")


def test_a_first_download_that_fails_has_no_entry_but_exits_nonzero(web, monkeypatch):
    monkeypatch.setitem(V.VENDORS, "encyclicals", lambda force: V._vendor_papal("encyclicals", TWO, force))
    web.pages = {TWO[0][3]: b"<p>one</p>"}
    assert web.run("encyclicals") == 1
    assert [e["slug"] for e in web.manifest("encyclicals")] == ["humani-generis"]


@pytest.mark.parametrize("collection, listed, rows", [
    ("medieval", "MEDIEVAL", [{"url": "https://example.org/a.xml", "title": "A", "author": "Anselm", "year": 1099}]),
    ("church-fathers", "CHURCH_FATHERS", [{"url": "https://example.org/a.xml", "title": "A", "file": "a.xml"}]),
    ("roman-curia", "ROMAN_CURIA", [("A", "ddf", 2000, "instruction", "https://example.org/a.html")]),
    ("councils", "COUNCILS", [("Nicaea I", 325, "https://example.org/n.htm")]),
    ("councils", "VATICAN_II", [("Lumen Gentium", "constitution", 1964, "https://example.org/lg.html")]),
])
def test_every_collection_keeps_a_failed_documents_entry(web, monkeypatch, collection, listed, rows):
    for name in ("MEDIEVAL", "CHURCH_FATHERS", "ROMAN_CURIA", "COUNCILS", "VATICAN_II"):
        monkeypatch.setattr(V, name, rows if name == listed else [])
    [url] = [cell for row in rows for cell in (row.values() if isinstance(row, dict) else row)
             if str(cell).startswith("https://")]
    web.pages = {url: b"<p>text</p>"}
    assert web.run(collection) == 0
    before = web.manifest(collection)
    assert len(before) == 1
    web.pages = {}
    assert web.run(collection, "--force") == 1
    assert web.manifest(collection) == before


# ── Canon law ────────────────────────────────────────────────────────────────

def _index(*pages):
    return "".join(f'<a href="/archive/cod-iuris-canonici/eng/documents/{p}">x</a>' for p in pages).encode()


CANON = "http://www.vatican.va/archive/cod-iuris-canonici/eng/documents/"
P1, P2 = "cic_lib1-cann1-6_en.html", "cic_lib1-cann7-22_en.html"


@pytest.fixture
def canon(web, monkeypatch):
    monkeypatch.setattr(V, "_vendor_canon_overrides", lambda *a: None)
    web.pages = {V._CANON_INDEX: _index(P1), CANON + P1: b"1", CANON + P2: b"2"}
    assert web.run("canon-law") == 0
    return web


def test_canon_law_reads_the_index_whose_hash_it_records(canon):
    """46-b2: without --force the saved index is kept, so the page list must be its."""
    before = canon.manifest("canon-law", "pages.json")
    canon.pages[V._CANON_INDEX] = _index(P1, P2)
    assert canon.run("canon-law") == 0
    assert canon.manifest("canon-law", "pages.json") == before
    assert canon.asked == []

    assert canon.run("canon-law", "--force") == 0
    index, *pages = canon.manifest("canon-law", "pages.json")
    assert index["bytes"] == len(_index(P1, P2))
    assert [p["file"] for p in pages] == [P1, P2]


def test_canon_law_failures_keep_what_was_there(canon):
    before = canon.manifest("canon-law", "pages.json")
    del canon.pages[CANON + P1]
    assert canon.run("canon-law", "--force") == 1
    assert canon.manifest("canon-law", "pages.json") == before
    canon.pages = {}
    assert canon.run("canon-law", "--force") == 1
    assert canon.manifest("canon-law", "pages.json") == before
