"""1.10a on the vendored sources: joined sentences spaced, trailing periods and ligatures
gone from labels, and every reviewed broken word mended."""
import json
import re

import pytest

from normalize.text import BROKEN_WORDS_PATH
from tests.source_checks.conftest import needs_sources

pytestmark = [pytest.mark.sources, needs_sources]

JOIN = re.compile(r"[a-z][.?!;:][”\"’)]?[A-Z][a-z]|[.;:]§")
ADDRESS = re.compile(r"://|www\.|@")
LIGATURE = re.compile("[æœÆŒ]")
with open(BROKEN_WORDS_PATH, encoding="utf-8") as f:
    BROKEN = json.load(f)


def _passages(built):
    for collection, documents in built.items():
        for d in documents:
            for p in d.passages:
                yield collection, d, p


def test_no_sentence_joins_outside_addresses(built):
    joins = [(c, p.anchor, tok) for c, _, p in _passages(built) for tok in p.content.split()
             if JOIN.search(tok) and not ADDRESS.search(tok)]
    assert joins == []


def test_no_trailing_periods_in_thml_authors_or_titles(built):
    labels = [(c, d.author, d.title) for c in ("church-fathers", "medieval")
              for d in built[c] if (d.author or "").endswith(".") or d.title.endswith(".")]
    assert labels == []


def test_no_ligatures_in_labels(built):
    hits = [(c, p.anchor) for c, d, p in _passages(built)
            if LIGATURE.search(" ".join((d.author or "", d.title, p.chapter_label,
                                         p.reference)))]
    assert hits == []


def test_every_reviewed_broken_word_is_mended(built):
    broken = re.compile(rf"(?<![A-Za-z])(?:{'|'.join(re.escape(e['broken']) for e in BROKEN)})"
                        r"(?![A-Za-z])")
    assert [(c, p.anchor, m.group()) for c, _, p in _passages(built)
            for m in broken.finditer(p.content)] == []
