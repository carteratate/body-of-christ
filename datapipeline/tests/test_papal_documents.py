"""The papal adapters' builds from the real sources, one module per source
(`tests/test_encyclicals.py` has the encyclicals')."""
import os
from importlib import import_module

import pytest

import build_cache

_SOURCES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources")


def _vendored(collection: str, *count):
    return pytest.param(collection, *count, id=collection, marks=pytest.mark.skipif(
        not os.path.exists(os.path.join(_SOURCES, collection, "manifest.json")),
        reason=f"{collection} not vendored"))


def _documents(collection: str):
    adapter = import_module(f"ingest.{collection.replace('-', '_')}")
    return build_cache.cached(adapter.build_documents)


# 73: 64 from the manifest, Inter Cunctas from its printing (5.9), and 8 from Benziger's
# 1903 printing.
@pytest.mark.parametrize("collection, count", [_vendored("apostolic-exhortations", 33),
                                               _vendored("papal-documents", 73)])
def test_all_documents_produce_passages(collection, count):
    docs = _documents(collection)
    assert len(docs) == count
    for d in docs:
        assert d.passages, f"{d.title} produced no passages"


@pytest.mark.parametrize("collection", [_vendored("apostolic-exhortations"),
                                        _vendored("papal-documents")])
def test_collection_name(collection):
    for d in _documents(collection):
        assert d.collection == collection


@pytest.mark.parametrize("collection", [_vendored("apostolic-exhortations"),
                                        _vendored("papal-documents")])
def test_no_duplicate_anchors(collection):
    for d in _documents(collection):
        anchors = [p.anchor for p in d.passages]
        assert len(anchors) == len(set(anchors)), f"dup anchors in {d.title}"
