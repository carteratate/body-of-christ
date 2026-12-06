"""S. Cyril's works in the Library of the Fathers 47 (5.6c, `ingest/cyril_vol47.py`)."""
from __future__ import annotations

import re

from headings import problems
from ingest import cyril_vol47 as v


def test_paragraphs_take_their_own_italics_and_settings():
    text = "Tome I.\n\nHe saith, the Word was made flesh, and dwelt.\n\nNestorius says this."
    s = text.index("the Word")
    data = {"passages": [{"pages": ["4"], "text": text, "settings": ["quote small", "", "quote"],
                          "italics": [[s, s + len("the Word was made flesh")]]}]}
    paras = v.read_paragraphs(data)
    assert [p.setting for p in paras] == ["quote small", "", "quote"]
    assert paras[0].italics == [] and paras[2].italics == []
    s0, e0 = paras[1].italics[0]
    assert paras[1].text[s0:e0] == "the Word was made flesh"


def test_theodores_words_end_at_the_mark_that_closes_them():
    words, answer = v._split_theodore(
        '"The Word dwelt in the man as in a temple." Thus he; but we say the Word was made flesh.')
    assert words == '"The Word dwelt in the man as in a temple."'
    assert answer == "Thus he; but we say the Word was made flesh."
    assert v._split_theodore('"He was assumed, and dwelt."') == ('"He was assumed, and dwelt."', None)


def test_the_four_works_build_from_the_checked_texts():
    docs = {d.title: d for d in v.build_documents()}
    counts = {t: len(d.passages) for t, d in docs.items()}
    assert sum(counts.values()) == 321
    rejected = {t: sum(p.voice == "rejected" for p in d.passages) for t, d in docs.items()}
    assert rejected["Five Tomes against Nestorius"] > 0
    assert rejected["That Christ is One"] == 0
    for d in docs.values():
        assert len({p.anchor for p in d.passages}) == len(d.passages)
        for p in d.passages:
            assert not problems(p.content, (p.metadata or {}).get("headings", []))
            assert p.content.count("“") == p.content.count("”"), p.anchor
            assert not re.search(r'"“|”"|“"|"”', p.content), p.anchor
