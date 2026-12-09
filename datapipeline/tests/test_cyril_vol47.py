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
    for d in docs.values():
        assert len({p.anchor for p in d.passages}) == len(d.passages)
        for p in d.passages:
            assert not problems(p.content, (p.metadata or {}).get("headings", []))
            assert p.content.count("“") == p.content.count("”"), p.anchor
            assert not re.search(r'"“|”"|“"|"”', p.content), p.anchor
    # Scholion 1 opens with its title, on p. 185.
    first = docs["Scholia on the Incarnation of the Only-Begotten"].passages[0]
    assert first.content.startswith("1. What is Christ?\n\nThe name Christ")
    # Its title repeats the section's label, and is marked so (H8).
    assert first.metadata["headings"][0] == {"at": 0, "end": 18, "level": 1,
                                             "role": "heading", "chapter_title": True}
    # Each source of the fragments opens on its own page.
    fragments = v.sections(v.FRAGMENTS)
    assert [(s.key, s.pages[0]) for s in fragments] == [
        (key, page) for page, key, _ in v.FRAGMENT_SOURCES]
    # Theodore's words are set apart whole, each extract its own passage, from Cyril's
    # replies; the stray mark in 'God's the "Word' (p. 344) ends nothing.
    passages = docs["Fragments against Diodore of Tarsus, Theodore of Mopsuestia and the "
                    "Synousiasts"].passages
    [natures] = [p for p in passages if "God's the \"Word have not" in p.content]
    assert natures.voice == "rejected"
    assert natures.content.endswith("Let us confess the natures and not deny the economies.\"")
    [again] = [p for p in passages if "he said again" in p.content]
    assert again.voice == "rejected" and again.content.startswith("Then going on a little")
    # Each heading keeps its mark, the ellipsis-led catena line after "20." (p. 330) too.
    [twenty] = [p for p in passages if p.anchor.endswith("against-diodore/from-p58")]
    marked = [twenty.content[h["at"]:h["end"]] for h in twenty.metadata["headings"]]
    assert marked[:2] == ["20.", "… what wise Cyril put forth against Diodore and wrote thus,"]
    # Theodore's words Cyril quotes inside his own paragraph (p. 360) are set apart, under
    # the line naming them; a speaker line ("THEODORE.") never ends a passage.
    [baptized] = [p for p in passages if "But this testimony we found not" in p.content]
    assert baptized.voice == "rejected" and baptized.content.startswith("\"But this testimony")
    [lead_in] = [p for p in passages if p.content.endswith("the same Theodore again said,")]
    assert lead_in.voice is None and lead_in.content.startswith("S. CYRIL.")
    # Diodore's words are set apart from Cyril's replies (pp. 330–333).
    diodore = [p for p in passages if "DIODORE. \"" in p.content]
    assert len(diodore) == 5 and all(p.voice == "rejected" for p in diodore)
    # And his words opening straight under the catena's line citing them (pp. 331–332).
    for words in ("\"For the Godhead did not immediately", "\"The Perfect Likeness of God"):
        [p] = [p for p in passages if words in p.content]
        assert p.voice == "rejected" and "CYRIL." not in p.content
    assert not any("\n\nCYRIL. " in p.content for p in diodore)
    # The rubric over each work's opening words is a heading, not a quotation.
    assert sum(p.content[h["at"]:h["end"]] in ("of which the beginning is", "which begins")
               for p in passages for h in p.metadata.get("headings", [])) == 4
    assert not any(v._SPEAKER.match(p.content.split("\n\n")[-1]) for p in passages)
    # The last part of That Christ is One ends on the work's last page.
    assert [s.label for s in v.sections(v.CHRIST_IS_ONE)][-1] == "pp. 303–319"
    tomes = docs["Five Tomes against Nestorius"].passages
    assert sum(p.voice == "rejected" for p in tomes) == 45


def test_the_check_page_sees_a_passage_as_the_build_sets_it():
    from ocr.fixes import read_text
    data = read_text(v.NESTORIUS.work)
    views = {p["id"]: v.reader_view(data, p["id"]) for p in data["passages"]}
    roles = [role for view in views.values() for _, role in view]
    # The Tomes' summaries are left out, Nestorius's words set apart as rejected.
    assert roles.count("dropped") == 5 and roles.count("rejected") == 45
    assert all(views.values())
    assert any("“" in text for view in views.values() for text, role in view if role == "text")
