"""The Douay-Rheims beside WEB-C (Carter, 31 Dec 2026)."""
import asyncio
import csv
import os
import re

import pytest

for _name in ("DATABASE_URL", "OPENAI_API_KEY", "QDRANT_URL", "QDRANT_API_KEY",
              "ANTHROPIC_API_KEY"):
    os.environ.setdefault(_name, "postgresql://u:p@localhost/x" if _name == "DATABASE_URL"
                          else "http://localhost")

from ingest import douay_rheims as D
from ingest.bible import Verse
from model import Document, Passage
from writers import search_writer

_vendored = os.path.isdir(D.USFM_DIR)
needs_source = pytest.mark.skipif(not _vendored, reason="engDRA USFM not vendored")


# --------------------------------------------------------------------------- units

def test_corrections_are_read_against_the_source_and_must_match_once():
    text = "in in the land of any any man"
    assert D.correct_verse("X 1:1", text, [("of any", "of many", ""), ("in in", "in Anathoth in", ""),
                                           ("", "A psalm.", "title")]) \
        == "A psalm. in Anathoth in the land of many any man"
    for bad in ("missing", "any"):      # absent; twice
        with pytest.raises(ValueError, match="matches"):
            D.correct_verse("X 1:1", text, [(bad, "x", "")])
    with pytest.raises(ValueError, match="overlap"):
        D.correct_verse("X 1:1", "a b c", [("a b", "x", ""), ("b c", "y", "")])


def _run(verses, homes, passages):
    """Group `verses` [(chapter, verse, text)], each at home in the WEB-C verse given."""
    vs = [Verse("X", *v) for v in verses]
    renders = {(v.chapter, v.verse): ((h,) if h else (), h) for v, h in zip(vs, homes)}
    ps = [D.WebPassage(f"x/{i}", None, {v: 10 for v in p}) for i, p in enumerate(passages)]
    return [(r.home, [(v.chapter, v.verse) for v in r.verses]) for r in D.group_verses(vs, renders, ps)]


def test_a_verse_only_the_douay_has_goes_with_the_one_before():
    assert _run([(1, 1, "a"), (1, 2, "b"), (1, 3, "c")], [(1, 1), None, (1, 2)],
                [[(1, 1)], [(1, 2)]]) == [(0, [(1, 1), (1, 2)]), (1, [(1, 3)])]


def test_a_passage_never_crosses_a_chapter_and_a_scrap_joins_its_neighbour():
    long = "word " * 100
    # Verse 2:1 is a scrap of the passage that stands in chapter 1: it opens the next run.
    assert _run([(1, 1, long), (2, 1, "scrap"), (2, 2, long)], [(1, 1), (1, 2), (2, 1)],
                [[(1, 1), (1, 2)], [(2, 1)]]) == [(0, [(1, 1)]), (1, [(2, 1), (2, 2)])]
    # A long run of it stands alone.
    assert _run([(1, 1, long), (2, 1, long), (2, 2, long)], [(1, 1), (1, 2), (2, 1)],
                [[(1, 1), (1, 2)], [(2, 1)]]) == [(0, [(1, 1)]), (0, [(2, 1)]), (1, [(2, 2)])]


def test_the_usual_numbers_follow_only_where_they_differ():
    assert D._with_usual("Psalms", (22, 1), (22, 6), [(23, 1), (23, 6)]) \
        == "Psalms 22:1–6 (23:1–6)"
    assert D._with_usual("Psalms", (3, 1), (3, 9), [(3, 1), (3, 8)]) == "Psalms 3:1–9"
    assert D._with_usual("Joel", (3, 1), (3, 1), [(4, 1)]) == "Joel 3:1 (4:1)"


def _doc(translation, anchors, parallel=None):
    return Document(id=translation, collection="bible", title="Genesis", translation=translation,
                    passages=[Passage(content="x", reference="r", anchor=a, chapter_key="c",
                                      chapter_label="c", position=i, id=a,
                                      metadata={"parallel": parallel} if parallel else {})
                              for i, a in enumerate(anchors)])


def test_a_linked_translation_gets_no_points_and_every_link_must_hold():
    web = _doc("WEB-C", ["genesis/1/1"])
    linked = _doc("DRA", ["dra/genesis/1/1"], ["genesis/1/1"])
    assert search_writer.has_points(web) and not search_writer.has_points(linked)
    # No embedding and no store is touched.
    assert asyncio.run(search_writer.write_document(None, linked, collection_name="c",
                                                    vectors=None)) == 0
    assert search_writer.link_problems([web, linked]) == []
    assert search_writer.link_problems([web, _doc("DRA", ["dra/x"])])[0] == "dra/x: no link"
    # A World English passage nothing renders would drop out of a Douay-Rheims search.
    assert search_writer.link_problems([_doc("WEB-C", ["genesis/1/1", "genesis/2/1"]), linked]) \
        == ["genesis/2/1: no passage of the linked translation renders it"]
    assert "genesis/9/9" in search_writer.link_problems(
        [web, _doc("DRA", ["dra/x"], ["genesis/9/9"])])[0]
    web.passages[0].searchable = False
    assert len(search_writer.link_problems([web, linked])) == 1
    assert search_writer.link_problems([web]) == []     # a build with one translation


# --------------------------------------------------------------------------- the build

@pytest.fixture(scope="module")
def web():
    import build_cache
    from ingest import bible
    return {d.title: d for d in build_cache.cached(bible.build_documents)}


@pytest.fixture(scope="module")
def built(web):
    return {d.title: d for d in D.build_documents(list(web.values()))}


def _verses(doc) -> dict[tuple[int, int], str]:
    """Each verse's text, read back out of the passages."""
    out = {}
    for p in doc.passages:
        if p.unit_label is None:
            continue
        chapter = int(p.chapter_key.rsplit("/", 1)[1])
        parts = re.split(r"\{\{v:(\d+)\}\}", p.content)
        for label, text in zip([p.unit_label, *parts[1::2]], parts[::2]):
            key = (chapter, int(label))
            assert key not in out, (doc.title, key)
            out[key] = text.strip()
    return out


@needs_source
def test_every_word_matches_the_source_read_by_a_separate_reader(built):
    """`checks.source_text.usfm_units` shares no code with the adapter's reader. A verse
    is the source's word for word and mark for mark, but for its rows in the corrections
    table, which are applied here in their own way."""
    import glob
    from checks.source_text import usfm_book_code, usfm_units

    def plain(text):
        return " ".join(text.replace("’", "'").split())

    rows = {}
    with open(D.CORRECTIONS_PATH, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.setdefault((r["book"], r["verse"]), []).append(r)
    paths = glob.glob(os.path.join(D.USFM_DIR, "*.usfm"))
    assert len(paths) == len(built) == 73
    compared = 0
    for path in paths:
        name = D.CODE_TO_BOOK[usfm_book_code(path)]
        held = _verses(built[name])
        source = {}
        for u in usfm_units(path):
            if u.region != "body":
                continue
            assert u.unit_id, (name, u.text)        # no text stands outside a verse
            _, c, v = u.unit_id.split("/")
            source[(int(c), int(v))] = " ".join(u.text.split())
        assert set(source) == set(held), name
        for (c, v), text in source.items():
            opening = ""
            tokens = text.split(" ")
            for r in rows.pop((name, f"{c}:{v}"), []):
                if r["kind"] == "title":
                    opening = r["corrected"] + " "
                    continue
                old = r["printed_in_source"].split(" ")
                at = [i for i in range(len(tokens)) if tokens[i:i + len(old)] == old]
                assert len(at) == 1, (name, c, v, old)
                # Kept as one token with blanks after it, so later rows read the source.
                tokens[at[0]:at[0] + len(old)] = ["\0" + r["corrected"]] + [None] * (len(old) - 1)
            text = opening + " ".join(t.lstrip("\0") for t in tokens if t)
            assert plain(held[(c, v)]) == plain(text), (name, c, v)
            compared += 1
    assert compared == 35_811
    assert list(rows) == [("Sirach", "prologue")]
    assert built["Sirach"].passages[0].content == rows["Sirach", "prologue"][0]["corrected"]


@needs_source
def test_every_passage_is_linked_and_every_web_c_passage_is_rendered(web, built):
    assert search_writer.link_problems([*web.values(), *built.values()]) == []
    for name, doc in built.items():
        rendered = {a for p in doc.passages for a in p.metadata["parallel"]}
        assert rendered == {p.anchor for p in web[name].passages}, name
        assert len({p.anchor for p in doc.passages}) == len(doc.passages)
        for p in doc.passages:
            assert p.anchor.startswith("dra/") and len(p.content) <= 3500, p.anchor


@needs_source
def test_known_places_line_up(built):
    def at(book, anchor):
        p = next(p for p in built[book].passages if p.anchor == anchor)
        return p.reference, p.chapter_label, p.metadata["parallel"]

    assert at("Psalms", "dra/psalms/22/1") == (
        "Psalms 22:1–6 (23:1–6)", "Psalms 22 (23)", ["psalms/23/1"])
    assert at("Psalms", "dra/psalms/9/22") == (
        "Psalms 9:22–39 (10:1–18)", "Psalms 9 (9–10)", ["psalms/10/1"])
    assert at("Joel", "dra/joel/2/28") == (
        "Joel 2:28–32 (3:1–5)", "Joel 2", ["joel/nv/3/1"])
    # Queen Esther's prayer, which the Douay-Rheims prints after the book.
    assert at("Esther", "dra/esther/14/1") == (
        "Esther 14:1–19 (4:29–47)", "Esther 14 (4)", ["esther/4/29"])
    assert at("Matthew", "dra/matthew/5/1")[2] == ["matthew/5/1"]
    psalm = next(p for p in built["Psalms"].passages if p.anchor == "dra/psalms/92/1")
    assert psalm.content.startswith("Praise in the way of a canticle, for David himself")


def test_the_published_facts_keep_the_code_search_reads():
    """The credit names the translation, which elsewhere blanks `translation`; the Bibles
    are told apart by it."""
    import registry
    works = [w for w in registry.current().works if w["source_key"].startswith("bible/DRA/")]
    assert len(works) == 73
    assert {w["translation"] for w in works} == {"DRA"}
    assert {w["card_translator"] for w in works} == {""}
    assert all(w["source_credit"].startswith("Douay-Rheims Bible") for w in works)
