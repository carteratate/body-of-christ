"""Boethius's Theological Tractates, Stewart and Rand (5.6a, `ingest/boethius_tractates.py`)."""
from __future__ import annotations

import os
import re

import pytest

from ingest import boethius_tractates as b
from ingest.cyril_scans import MAX_CHARS

pytestmark = [
    pytest.mark.sources,
    pytest.mark.skipif(not os.path.exists(b._SRC),
                       reason="Boethius's Gutenberg text not vendored"),
]


@pytest.fixture(scope="module")
def docs():
    return {d.metadata["source_key"].split("#")[1]: d for d in b.build_documents()}


def test_five_tractates_in_order_with_their_chapters(docs):
    assert list(docs) == [t.slug for t in b.TRACTATES]
    assert all(d.author == "Boethius" and d.collection == "church-fathers"
               for d in docs.values())
    labels = {k: list(dict.fromkeys(p.chapter_label for p in d.passages))
              for k, d in docs.items()}
    assert labels["trinity"] == (
        ["Preface: To his father-in-law, Quintus Aurelius Memmius Symmachus"]
        + [f"Chapter {n}" for n in ("I", "II", "III", "IV", "V", "VI")])
    assert labels["eutyches-nestorius"] == (
        ["Preface: To his saintly master and reverend father John the Deacon, his son "
         "Boethius"]
        + [f"Chapter {n}" for n in ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")])
    for k in ("father-son-spirit", "how-substances-are-good", "catholic-faith"):
        assert labels[k] == [docs[k].title]
    assert docs["trinity"].passages[0].content.startswith(
        "I have long pondered this problem with such mind as I have")
    assert docs["catholic-faith"].passages[0].content.startswith(
        "The Christian Faith is proclaimed by the authority of the New Testament")
    assert docs["eutyches-nestorius"].passages[-1].content.endswith(
        "which the Unchangeable Good and Cause of all Good indites.")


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


def test_passages_fit_a_card(docs):
    for d in docs.values():
        assert [p.position for p in d.passages] == list(range(len(d.passages)))
        assert len({p.anchor for p in d.passages}) == len(d.passages)
        # The cut keeps sentences whole, so a piece may run a little past the target.
        assert all(len(p.content) <= 1.2 * MAX_CHARS for p in d.passages)
