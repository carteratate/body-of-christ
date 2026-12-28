"""Boethius's Theological Tractates, Stewart and Rand (5.6a, `ingest/boethius_tractates.py`)."""
from __future__ import annotations

import os
import re

import pytest

from ingest import boethius_tractates as b

pytestmark = [
    pytest.mark.sources,
    pytest.mark.skipif(not os.path.exists(b._SRC),
                       reason="Boethius's Gutenberg text not vendored"),
]


@pytest.fixture(scope="module")
def docs():
    return {d.metadata["source_key"].split("#")[1]: d for d in b.build_documents()}


def test_english_only_without_notes_or_markup(docs):
    text = "\n".join(p.content for d in docs.values() for p in d.passages)
    # No Latin, no editors' notes or callers, no title blocks, no transcription marks.
    assert "Investigatam diutissime quaestionem" not in text
    assert "codices optimi" not in text and "Cf. the discussion of human" not in text
    assert not re.search(r"\[|\]|_|--", text)
    assert "ILLUSTRIOUS ORDER" not in text and "Most honourable" not in text
    # Boethius's Greek terms stay, in Latin letters, without the "[Greek: …]" markup.
    assert "what the Greeks call hupostasis" in text
    assert "the few—I may say with no one but yourself" in text
    # Line-end compounds and dashes join without a space.
    assert "God-man" in text and "health-giving" in text and "a thing—the thing" in text
    assert not re.search(r"\w- \w|— ", text)


def test_every_english_paragraph_is_read(docs):
    """Each indented paragraph between the first tractate and the Consolation that is not
    a note, a numeral or a title line is in the build."""
    lines = b.book_lines(open(b._SRC, encoding="utf-8").read())
    first = b._index(lines, b.TRACTATES[0].latin)
    end = b._index(lines, b._AFTER, first)
    # A long paragraph may be cut across two passages, so compare the whole text.
    built = " ".join(" ".join(p.content.split()) for d in docs.values() for p in d.passages)
    english = [block for block in b._blocks(lines[first:end])
               if all(line.startswith("  ") for line in block)
               and not b.NOTE.match(block[0].strip())]
    body = [b._text(block) for block in english
            if " ".join(block) != " ".join(block).upper()]
    assert len(body) == 87     # 173 indented paragraphs, less 59 notes and 27 head lines
    assert all(" ".join(t.split()) in built for t in body)
