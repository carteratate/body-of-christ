"""The papal adapters' builds from the real sources, one module per source
(`tests/test_encyclicals.py` has the encyclicals')."""
import os
from importlib import import_module

import pytest

import build_cache

_SOURCES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources")


def _vendored(collection: str):
    return pytest.param(collection, id=collection, marks=pytest.mark.skipif(
        not os.path.exists(os.path.join(_SOURCES, collection, "manifest.json")),
        reason=f"{collection} not vendored"))


def _documents(collection: str):
    adapter = import_module(f"ingest.{collection.replace('-', '_')}")
    return build_cache.cached(adapter.build_documents)


@pytest.mark.parametrize("collection", [_vendored("apostolic-exhortations"),
                                        _vendored("papal-documents")])
def test_all_documents_produce_passages(collection):
    docs = _documents(collection)
    assert docs
    for d in docs:
        assert d.passages, f"{d.title} produced no passages"
