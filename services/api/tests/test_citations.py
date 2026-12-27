"""The citation resolver (#728): every outcome, each scheme, determinism and isolation.

The rows are written by hand in the corpus's own reference forms (checked against the
release snapshots of Oct-Dec 2026); they carry no passage text.
"""
from __future__ import annotations

import csv
import random
import subprocess
import sys
from pathlib import Path

import pytest

from app.citations import OUTCOMES, Citation, CitationIndex, PassageRow, is_exact_reference, parse_reference, resolve
from app.citations import bible as bib
from app.citations.locators import outline, summa

_n = 0


def row(collection, title, reference, author=None, **kw):
    global _n
    _n += 1
    doc = kw.pop("document_id", f"doc:{collection}:{title}")
    return PassageRow(passage_id=kw.pop("passage_id", f"p{_n:04d}"), document_id=doc, collection=collection,
                      title=title, author=author, reference=reference, position=kw.pop("position", _n), **kw)


ROWS = [
    # Summa: four sections of II-II q. 83 a. 2, and I q. 2 a. 3, and a q. 2 a. 3 in I-II.
    *(row("summa", "Summa Theologiae", f"Summa Theologiae II-II, q. 83, a. 2, {s}: Whether it is becoming to pray?",
          "Thomas Aquinas", passage_id=f"st-ii-ii-83-2-{i}") for i, s in enumerate(["obj. 1", "sed contra", "co.", "ad 1"])),
    row("summa", "Summa Theologiae", "Summa Theologiae I, q. 2, a. 3, co.: Whether God exists?", "Thomas Aquinas",
        passage_id="st-i-2-3-co"),
    row("summa", "Summa Theologiae", "Summa Theologiae I-II, q. 2, a. 3, co.: Whether man's happiness consists in fame?",
        "Thomas Aquinas", passage_id="st-i-ii-2-3-co"),
    # The Catechism, in its grouped paragraphs.
    row("catechism", "Catechism of the Catholic Church", "CCC §2558–2565", passage_id="ccc-2558"),
    row("catechism", "Catechism of the Catholic Church", "CCC §1030–1032", passage_id="ccc-1030"),
    row("catechism", "Catechism of the Council of Trent", "Roman Catechism, Lord's Prayer, First Petition",
        passage_id="roman-cat-1"),
    # The Bible: Romans 8 in two passages; Joel in the Nova Vulgata numbering; Psalm 51 (Hebrew numbering).
    row("bible", "Romans", "Romans 8:18–30", passage_id="rom-8-18"),
    row("bible", "Romans", "Romans 8:31–39", passage_id="rom-8-31"),
    row("bible", "Joel", "Joel 2:18–27", passage_id="joel-2-18"),
    row("bible", "Joel", "Joel 3:1–5", passage_id="joel-3-1"),
    row("bible", "Psalms", "Psalms 51", passage_id="ps-51"),
    row("bible", "Psalms", "Psalms 150", passage_id="ps-150"),
    # Letters by two authors; City of God in books and chapters, one chapter in two parts.
    row("church-fathers", "Letters of Augustine", "Letters of Augustine, Letter CXXX · To Proba (part 1 of 2)", "Augustine",
        passage_id="aug-130a"),
    row("church-fathers", "Letters of Augustine", "Letters of Augustine, Letter CXXX · To Proba (part 2 of 2)", "Augustine",
        passage_id="aug-130b"),
    row("church-fathers", "Letters of Jerome", "Letters of Jerome, Letter XXII · To Eustochium", "Jerome",
        passage_id="jer-22"),
    row("church-fathers", "City of God", "City of God, Book XIX · Chapter 13", "Augustine", passage_id="cog-19-13"),
    row("church-fathers", "City of God", "City of God, Book I · Chapter 3", "Augustine", passage_id="cog-1-3"),
    row("church-fathers", "City of God", "City of God, Book II · Chapter 3", "Augustine", passage_id="cog-2-3"),
    row("church-fathers", "City of God", "City of God, Book XXII · Chapter 30", "Augustine", passage_id="cog-22-30"),
    # Chrysostom's homilies on Matthew with LIII missing (a corpus gap) between LII and LIV.
    *(row("church-fathers", "Homilies on the Gospel of Saint Matthew",
          f"Homilies on the Gospel of Saint Matthew, Homily {r} · Matt. XV. {i}", "John Chrysostom", passage_id=f"chm-{r}")
      for i, r in enumerate(["LII", "LIV", "XC"])),
    # A work stored one document per book.
    row("church-fathers", "Against Heresies: Book III", "Against Heresies: Book III, Chapter XXII (part 1 of 2)", "Irenaeus",
        passage_id="ah-3-22"),
    row("church-fathers", "Against Heresies: Book IV", "Against Heresies: Book IV, Chapter XXII", "Irenaeus",
        passage_id="ah-4-22"),
    row("church-fathers", "On the Incarnation of the Word", "On the Incarnation of the Word, Section 54", "Athanasius",
        passage_id="inc-54"),
    row("church-fathers", "Epistle to Diognetus", "Epistle to Diognetus, Chapter V", "Mathetes", passage_id="diog-5"),
    row("councils", "Council of Ephesus", "Council of Ephesus, Letter to Pope Celestine (part 1 of 2)", passage_id="eph-cel-1"),
    row("councils", "Council of Ephesus", "Council of Ephesus, Letter to Pope Celestine (part 2 of 2)", passage_id="eph-cel-2"),
    row("councils", "Council of Ephesus", "Council of Ephesus, Canon VII", passage_id="eph-can-7"),
    row("summa", "Summa Theologiae", "Summa Theologiae I-II, q. 90, prologue", "Thomas Aquinas", passage_id="st-i-ii-90-prol"),
    row("summa", "Summa Theologiae", "Summa Theologiae I-II, q. 90, a. 1, co.: Whether law is something pertaining to reason?",
        "Thomas Aquinas", passage_id="st-i-ii-90-1-co"),
    row("church-fathers", "Epistle to Diognetus", "Epistle to Diognetus, Chapter VI", "Mathetes", passage_id="diog-6"),
    # Review r1: same-titled works by other authors, a generic-titled work, more psalms, a
    # work divided coarser than its standard citations, a council with two decrees.
    row("church-fathers", "Letters", "Letters, Letter XXII · To the Brethren", "Basil", passage_id="basil-22"),
    row("church-fathers", "On the Spirit and the Letter", "On the Spirit and the Letter, Chapter 12", "Augustine",
        passage_id="spirit-letter-12"),
    row("bible", "Psalms", "Psalms 22", passage_id="ps-22"),
    row("bible", "Psalms", "Psalms 10", passage_id="ps-10"),
    row("theologians", "The Interior Castle", "The Interior Castle, The Seventh Mansions · Chapter I", "Teresa of Avila",
        passage_id="castle-7-1"),
    row("councils", "Council of Trent", "Council of Trent, Session 13, Decree on the Eucharist, Chapter IV",
        passage_id="trent-13-euch-4"),
    row("councils", "Council of Trent", "Council of Trent, Session 13, Decree on Reformation, Chapter IV",
        passage_id="trent-13-ref-4"),
    # Review r2: Fathers' letters named like Bible books, and a Retractations row.
    row("bible", "Romans", "Romans 4:1–25", passage_id="rom-4"),
    row("bible", "1 Corinthians", "1 Corinthians 13:1–13", passage_id="1cor-13"),
    row("church-fathers", "Epistle to the Romans", "Epistle to the Romans, Chapter IV", "Ignatius",
        passage_id="ign-rom-4"),
    row("church-fathers", "First Epistle to the Corinthians", "First Epistle to the Corinthians, Chapter XIII",
        "Clement of Rome", passage_id="clem-13"),
    row("church-fathers", "On the Holy Trinity", "On the Holy Trinity, Retractations II.15", "Augustine",
        passage_id="trin-retr"),
    row("church-fathers", "On the Holy Trinity", "On the Holy Trinity, Book II · Chapter 15", "Augustine",
        passage_id="trin-2-15"),
    # Fresh review: same numbers under different headings or kinds, same titles by year,
    # authors sharing a name, two numberings of Augustine's sermons.
    row("theologians", "The Story of a Soul", "The Story of a Soul, Chapter IX. The Night of the Soul",
        "Thérèse of Lisieux", passage_id="soul-9"),
    row("theologians", "The Story of a Soul", "The Story of a Soul, Letters to Her Sister Céline · Letter IX",
        "Thérèse of Lisieux", passage_id="soul-letter-9"),
    row("church-fathers", "To His Wife", "To His Wife, Chapter II", "Tertullian", passage_id="wife-2"),
    row("church-fathers", "To His Wife", "To His Wife, Book II · Chapter I", "Tertullian", passage_id="wife-b2-1"),
    row("theologians", "The Interior Castle", "The Interior Castle, The Sixth Mansions · Chapter VII",
        "Teresa of Avila", passage_id="castle-6-7"),
    row("encyclicals", "Quanta Cura", "Quanta Cura, §3", "Pope Benedict XIV", passage_id="qc-1741-3"),
    row("papal", "Quanta Cura (1864)", "Quanta Cura (1864), §3", "Pope Pius IX", passage_id="qc-1864-3"),
    row("church-fathers", "Letters of Gregory of Nyssa", "Letters of Gregory of Nyssa, Letter II", "Gregory of Nyssa",
        passage_id="nyssa-2"),
    row("church-fathers", "Letters of Gregory the Great", "Letters of Gregory the Great, Letter II",
        "Gregory the Great", passage_id="greg-2"),
    row("church-fathers", "Sermons on Selected Lessons of the New Testament",
        "Sermons on Selected Lessons of the New Testament, Sermon XXI (Ben. 71)", "Augustine", passage_id="aug-s21"),
    row("church-fathers", "Sermons on Selected Lessons of the New Testament",
        "Sermons on Selected Lessons of the New Testament, Sermon LXXI (Ben. 121)", "Augustine", passage_id="aug-s71"),
    # Fresh review r2: Catena excerpts numbered per commentator; Cyprian's ANF numbering.
    row("theologians", "Catena Aurea: Gospel of Mark", "Catena Aurea: Gospel of Mark, Chapter 16, Ver. 1–8, Bede",
        "Thomas Aquinas", passage_id="cat-16-1-bede"),
    row("theologians", "Catena Aurea: Gospel of Mark",
        "Catena Aurea: Gospel of Mark, Chapter 16, Ver. 1–8, Gregory the Great (2)", "Thomas Aquinas",
        passage_id="cat-16-1-greg"),
    row("theologians", "Catena Aurea: Gospel of Mark",
        "Catena Aurea: Gospel of Mark, Chapter 16, Ver. 14–18, Gregory the Great (5)", "Thomas Aquinas",
        passage_id="cat-16-14-greg5"),
    row("church-fathers", "The Epistles of Cyprian", "The Epistles of Cyprian, Epistle LXII", "Cyprian",
        passage_id="cyp-62"),
    # Church law, councils and papal documents.
    row("church-law", "Code of Canon Law (1983)", "Code of Canon Law, Can. 1055", passage_id="can-1055"),
    row("councils", "Council of Trent", "Council of Trent, Session 6, Decree on Reformation, Chapter IV", passage_id="trent-6-4"),
    row("councils", "Lumen Gentium", "Lumen Gentium, §8", passage_id="lg-8"),
    row("councils", "Lumen Gentium", "Lumen Gentium, §9", passage_id="lg-9"),
    row("councils", "Lumen Gentium", "Lumen Gentium, §10", passage_id="lg-10"),
    row("councils", "Lumen Gentium", "Lumen Gentium, §52", passage_id="lg-52"),
    row("councils", "Lumen Gentium", "Lumen Gentium, §53", passage_id="lg-53"),
    row("councils", "Lumen Gentium", "Lumen Gentium, Preliminary Note of Explanation, 1", passage_id="lg-note-1"),
    row("papal", "Rerum Novarum", "Rerum Novarum, §15", "Pope Leo XIII", passage_id="rn-15"),
    # Rows that may not be shown.
    row("papal", "Rerum Novarum", "Rerum Novarum, §16", "Pope Leo XIII", passage_id="rn-16-retired", retired=True),
    row("papal", "Rerum Novarum", "Rerum Novarum, §17", "Pope Leo XIII", passage_id="rn-17-unsearchable", searchable=False),
]


@pytest.fixture(scope="module")
def index():
    return CitationIndex.from_rows(ROWS)


def r(index, work, locator=None, author=None, **kw):
    return resolve(Citation(1, work, locator, author), index, **kw)


# --- resolved, in each scheme -----------------------------------------------------------


@pytest.mark.parametrize("work, locator, author, expected", [
    ("summa", "II-II, q. 83, a. 2, ad 1", None, ("st-ii-ii-83-2-3",)),
    ("Summa Theologiae", "IIa IIae q. 83 a. 2", None, tuple(f"st-ii-ii-83-2-{i}" for i in range(4))),
    ("ST", "II-II 83.2 co.", None, ("st-ii-ii-83-2-2",)),
    ("summa", "2a2ae q83 a2 sed contra", None, ("st-ii-ii-83-2-1",)),
    ("summa", "I, q. 2, a. 3, I answer that", None, ("st-i-2-3-co",)),
    ("ccc", "2559", None, ("ccc-2558",)),
    ("Catechism of the Catholic Church", "§1031", None, ("ccc-1030",)),
    ("Romans", "8:28", None, ("rom-8-18",)),
    ("Rom", "8:28-35", None, ("rom-8-18", "rom-8-31")),
    ("Bible", "Rom. 8:31", None, ("rom-8-31",)),
    ("Letters", "Letter 130", "Augustine", ("aug-130a", "aug-130b")),
    ("City of God", "Book XIX, chapter 13", None, ("cog-19-13",)),
    ("De Civitate Dei", "XIX.13", "Augustine", ("cog-19-13",)),
    ("Against Heresies", "Book III, chapter 22", "Irenaeus", ("ah-3-22",)),
    ("On the Incarnation of the Word", "§54", None, ("inc-54",)),
    ("Epistle to Diognetus", None, None, ("diog-5", "diog-6")),
    ("Code of Canon Law", "Can. 1055", None, ("can-1055",)),
    ("cic", "1055", None, ("can-1055",)),
    ("Council of Trent", "Session 6, Chapter 4", None, ("trent-6-4",)),
    ("Lumen Gentium", "n. 8", None, ("lg-8",)),
    ("Rerum Novarum", "15", "Leo XIII", ("rn-15",)),
    ("Council of Ephesus", "Letter to Pope Celestine", None, ("eph-cel-1", "eph-cel-2")),
    ("summa", "I-II, q. 90, prologue", None, ("st-i-ii-90-prol",)),
    ("summa", "I-II q. 90", None, ("st-i-ii-90-prol", "st-i-ii-90-1-co")),
])
def test_resolves_in_each_scheme(index, work, locator, author, expected):
    res = r(index, work, locator, author)
    assert res.outcome == "resolved", res
    assert res.passage_ids == expected
    assert set(res.collections) >= set(expected)


# --- the other outcomes -----------------------------------------------------------------


def test_ambiguous_names_its_candidates(index):
    res = r(index, "summa", "q. 2, a. 3")  # no part: I and I-II both have one
    assert res.outcome == "ambiguous" and set(res.candidates) == {"summa I, q. 2, a. 3", "summa I-II, q. 2, a. 3"}
    res = r(index, "City of God", "chapter 3")  # which book?
    assert res.outcome == "ambiguous" and res.candidates == ("book 1, chapter 3", "book 2, chapter 3")
    res = r(index, "Against Heresies", "chapter 22")  # which book's document?
    assert res.outcome == "ambiguous" and len(res.candidates) == 2


def test_unsupported_forms(index):
    assert r(index, "City of God", "PL 41, 640").outcome == "unsupported_form"
    assert r(index, "City of God", None).outcome == "unsupported_form"  # a whole long work, not a place
    assert r(index, "summa", "Treatise on Law").outcome == "unsupported_form"
    assert r(index, "City of God", "the part about the two cities").outcome == "unsupported_form"


def test_edition_and_numbering_mismatches_resolve_to_the_mapped_place(index):
    res = r(index, "Joel", "2:28")  # common English numbering; the corpus follows the Nova Vulgata
    assert res.outcome == "edition_mismatch" and res.passage_ids == ("joel-3-1",) and "3:1" in res.reason
    res = r(index, "Psalms", "50 (Vulgate)")  # the Fathers' Miserere
    assert res.outcome == "edition_mismatch" and res.passage_ids == ("ps-51",)
    assert r(index, "Joel", "2:20").outcome == "resolved"  # agrees in both numberings


def test_a_missing_part_of_a_held_work_is_a_corpus_gap_not_an_invention(index):
    res = r(index, "Homilies on the Gospel of Saint Matthew", "Homily 53")
    assert res.outcome == "corpus_gap" and "homily 52 to 90 but not homily 53" in res.reason
    assert r(index, "Homilies on the Gospel of Saint Matthew", "Homily 95").outcome == "not_found"


def test_not_found_never_calls_a_missing_work_invented(index):
    res = r(index, "De Musica", "Book VI", "Augustine")
    assert res.outcome == "not_found" and "may be a work the corpus does not hold" in res.reason
    assert r(index, "Psalms", "151").outcome == "not_found"
    assert r(index, "summa", "I, q. 2, a. 9").outcome == "not_found"


def test_ineligible_and_out_of_scope_hits_are_reported_not_returned(index):
    res = r(index, "Rerum Novarum", "16")
    assert res.outcome == "ineligible" and res.ineligible == {"rn-16-retired": "retired"} and not res.passage_ids
    assert r(index, "Rerum Novarum", "17").ineligible == {"rn-17-unsearchable": "unsearchable"}
    res = r(index, "Rerum Novarum", "15-17")
    assert res.outcome == "resolved" and res.passage_ids == ("rn-15",)
    assert res.ineligible == {"rn-16-retired": "retired", "rn-17-unsearchable": "unsearchable"}
    res = r(index, "Romans", "8:28", scope=frozenset({"catechism"}))
    assert res.outcome == "ineligible" and res.ineligible == {"rom-8-18": "out_of_scope"}
    assert res.collections == {"rom-8-18": "bible"}


def test_every_outcome_is_reachable(index):
    seen = {r(index, *args).outcome for args in [
        ("ccc", "2559"), ("summa", "q. 2, a. 3"), ("City of God", "PL 41, 640"), ("Joel", "2:28"),
        ("Homilies on the Gospel of Saint Matthew", "Homily 53"), ("De Musica", "Book VI"), ("Rerum Novarum", "16")]}
    assert seen == set(OUTCOMES) - {"other"}


# --- exact-reference questions -----------------------------------------------------------


@pytest.mark.parametrize("question, work, locator", [
    ("Romans 8:28", "Romans", "8:28"),
    ("Rom 8:31-35", "Romans", "8:31-35"),
    ("Summa Theologiae I, q. 2, a. 3", "summa", "I, q. 2, a. 3"),
    ("CCC 2559", "ccc", "2559"),
    ("Can. 1055", "cic", "Can. 1055"),
    ("City of God, Book XIX, chapter 13", "church-fathers/city-of-god", "Book XIX, chapter 13"),
])
def test_a_question_that_is_a_reference_parses(index, question, work, locator):
    c = parse_reference(question, index)
    assert c is not None and (c.work, c.locator, c.raw) == (work, locator, question)
    assert is_exact_reference(question, index)
    assert resolve(c, index).outcome == "resolved"


@pytest.mark.parametrize("question", [
    "Why do I need to pray if God already knows what I need?", "icons", "indulgences",
    "What does Augustine say in City of God about peace?", "In the Confessions, why does Augustine steal pears?",
])
def test_an_ordinary_question_is_not_a_reference(index, question):
    assert parse_reference(question, index) is None


# --- determinism, versions and isolation --------------------------------------------------


def test_the_index_is_deterministic_and_versioned():
    shuffled = ROWS[:]
    random.Random(7).shuffle(shuffled)
    a, b = CitationIndex.from_rows(ROWS), CitationIndex.from_rows(shuffled)
    assert a.version == b.version and a.version.startswith("citations-v1:")
    assert a.works.keys() == b.works.keys()
    changed = CitationIndex.from_rows([*ROWS[:-1], row("papal", "Rerum Novarum", "Rerum Novarum, §18")])
    assert changed.version != a.version
    for c in [Citation(1, "ccc", "2559"), Citation(1, "City of God", "chapter 3"), Citation(1, "Joel", "2:28")]:
        assert resolve(c, a) == resolve(c, b)


def test_the_resolver_imports_no_database_network_or_model_client():
    code = ("import sys, app.citations; bad = [m for m in sys.modules if m.split('.')[0] in "
            "('asyncpg', 'httpx', 'requests', 'anthropic', 'openai', 'cohere', 'qdrant_client', 'socket_io') "
            "or m in ('app.db', 'app.config')]; print(bad); sys.exit(1 if bad else 0)")
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_versification_matches_the_datapipeline():
    path = Path(__file__).parents[3] / "datapipeline" / "bible_versification.csv"
    with path.open(encoding="utf-8") as f:
        rows = tuple((x["book"], x["source"], x["target"]) for x in csv.DictReader(f))
    assert rows == bib.VERSIFICATION


def test_vulgate_psalms_map_to_the_hebrew_numbering():
    assert bib.vulgate_psalm(50) == (51,) and bib.vulgate_psalm(9) == (9, 10) and bib.vulgate_psalm(113) == (114, 115)
    assert bib.vulgate_psalm(115) == (116,) and bib.vulgate_psalm(147) == (147,) and bib.vulgate_psalm(150) == (150,)


def test_locator_readers():
    assert outline("Letter CXXXIII · To Ctesiphon (part 13 of 13)") == (("letter", 133, 133),)
    assert outline("III, 4") == ((None, 3, 3), (None, 4, 4))
    assert outline("Tome II, §§1–10") == (("tome", 2, 2), ("para", 1, 10))
    assert outline("VI, 4") == ((None, 6, 6), (None, 4, 4)) and outline("Lourdes, VI") == ((None, 6, 6),)
    assert outline("q83") == (("question", 83, 83),) and outline("Can.519") == (("can", 519, 519),)
    assert summa("III q. 60").part == "III" and summa("I-II q. 3").part == "I-II"
    assert summa("q. 2 a. 3 I answer that").part is None


def test_snapshot_rows_take_each_documents_newest_snapshot(tmp_path):
    import gzip
    import json

    from theoeval.citation_rows import from_snapshot_dirs

    def snap(name, docs, chunks, gz):
        d = tmp_path / name
        d.mkdir()
        if gz:
            with gzip.open(d / "documents.jsonl.gz", "wt") as f:
                f.writelines(json.dumps(x) + "\n" for x in docs)
            with gzip.open(d / "chunks.jsonl.gz", "wt") as f:
                f.writelines(json.dumps(x) + "\n" for x in chunks)
        else:
            (d / "documents.jsonl").write_text("".join(json.dumps(x) + "\n" for x in docs))
            with gzip.open(d / "passages.jsonl.gz", "wt") as f:
                f.writelines(json.dumps(x) + "\n" for x in chunks)
        return d

    doc = {"id": "d1", "collection": "papal", "title": "Rerum Novarum", "author": "None", "retired_at": None,
           "reader_access": "excerpt", "genre": "encyclical", "issuer": "None"}
    old = snap("full", [doc], [{"id": "c1", "document_id": "d1", "reference": "Rerum Novarum, §1", "position": 1}], gz=False)
    new = snap("batch", [doc], [{"id": "c2", "document_id": "d1", "reference": "Rerum Novarum, §2", "position": 1,
                                 "searchable": "False", "superseded_by": "c9"}], gz=True)
    rows = from_snapshot_dirs([old, new])
    assert [(r.passage_id, r.author, r.searchable, r.retired, r.access, r.genre, r.issuer, r.scope_fields_known)
            for r in rows] == [("c2", None, False, True, "excerpt", "encyclical", None, True)]
    bare = {k: v for k, v in doc.items() if k not in ("genre", "issuer")}
    full = snap("full-only", [{**bare, "id": "d2"}], [{"id": "c3", "document_id": "d2", "reference": "x"}], gz=False)
    (row,) = from_snapshot_dirs([full])
    assert (row.genre, row.issuer, row.scope_fields_known) == (None, None, False)


# --- review r1: wrong passages must never come back as resolved --------------------------


def test_the_cited_author_decides_even_when_one_title_matches(index):
    from app.citations.resolver import author_matches

    assert r(index, "Letters", "22", "Jerome").passage_ids == ("jer-22",)  # "Letters" alone is Basil's
    assert r(index, "Letters", "Letter 22", "Basil").passage_ids == ("basil-22",)
    res = r(index, "Letters", "Letter 22", "Ambrose")
    assert res.outcome == "not_found" and "Letters by Basil" in res.reason and not res.passage_ids
    assert not author_matches("Leo the Great", "Gregory the Great")
    assert not author_matches("Cyril of Alexandria", "Cyril of Jerusalem")
    assert author_matches("Augustine of Hippo", "Augustine") and author_matches("Chrysostom", "John Chrysostom")
    assert author_matches("Pope Leo XIII", "Leo XIII") and author_matches("Anyone", None)


def test_a_one_word_title_never_matches_a_title_it_does_not_open(index):
    for work, locator, author in [("Letter", "12", "Augustine"), ("Homily", "1", None), ("Spirit", "12", None)]:
        assert r(index, work, locator, author).outcome != "resolved"
    assert r(index, "Spirit and the Letter", "12").passage_ids == ("spirit-letter-12",)


def test_only_a_numbering_named_for_the_cited_number_renumbers_a_psalm(index):
    assert r(index, "Psalms", "22:1 (LXX 21)").passage_ids == ("ps-22",)  # the Hebrew number is cited
    assert resolve(Citation(1, "Psalms", "51", raw="Psalm 51 (Latin: Miserere)"), index).passage_ids == ("ps-51",)
    assert resolve(Citation(1, "Psalms", "22", raw="Dr. Hahn on Psalm 22"), index).passage_ids == ("ps-22",)
    for loc_ in ("LXX 50", "50 (Vulgate)", "Vulg. 50:3"):
        res = r(index, "Psalms", loc_)
        assert res.outcome == "edition_mismatch" and res.passage_ids == ("ps-51",), loc_
    assert r(index, "Psalms", "9:25 (Vulgate)").passage_ids == ("ps-10",)  # Vulgate 9:22-39 is Hebrew 10
    # Psalms 115 and 147, numbered from 1 and (Douay-Rheims) from where the last one ended.
    assert [bib.vulgate_psalm_verse(115, v) for v in (1, 9, 10, 12, 19)] == [
        (116, 10), (116, 18), (116, 10), (116, 12), (116, 19)]
    assert [bib.vulgate_psalm_verse(147, v) for v in (1, 9, 12, 20)] == [
        (147, 12), (147, 20), (147, 12), (147, 20)]
    assert bib.vulgate_psalm_verse(9, 25) == (10, 4) and bib.vulgate_psalm_verse(113, 10) == (115, 2)


def test_a_finer_number_than_the_edition_divides_resolves_to_the_enclosing_place(index):
    res = r(index, "Against Heresies", "III.22.4", "Irenaeus")
    assert res.outcome == "edition_mismatch" and res.passage_ids == ("ah-3-22",) and "does not divide" in res.reason
    assert r(index, "City of God", "XIX.13.2").passage_ids == ("cog-19-13",)
    # The chapter level exists in book XIX, so a missing chapter is not the whole book.
    assert r(index, "City of God", "Book XIX, chapter 14").outcome == "not_found"


def test_several_works_none_holding_the_place_is_not_ambiguous(index):
    res = r(index, "Against Heresies", "Book II, chapter 3")
    assert res.outcome == "not_found" and len(res.candidates) == 2


def test_kinds_the_work_does_not_number(index):
    assert r(index, "Lumen Gentium", "art. 8").passage_ids == ("lg-8",)  # paragraphs by another name
    assert r(index, "Interior Castle", "Mansion 7").outcome == "unsupported_form"
    assert r(index, "Interior Castle", "Seventh Mansions").passage_ids == ("castle-7-1",)


def test_a_bare_number_is_the_first_division(index):
    assert r(index, "Homilies on the Gospel of Saint Matthew", "15").outcome != "resolved"  # not "Matt. XV."
    assert r(index, "Homilies on the Gospel of Saint Matthew", "53").outcome == "corpus_gap"
    assert r(index, "Homilies on the Gospel of Saint Matthew", "54").passage_ids == ("chm-LIV",)


def test_the_same_numbers_under_two_headings_are_ambiguous(index):
    res = r(index, "Council of Trent", "Session 13, Chapter 4")
    assert res.outcome == "ambiguous" and len(res.candidates) == 2
    assert r(index, "Council of Trent", "Session 13, Decree on Reformation, Chapter 4").passage_ids == ("trent-13-ref-4",)


@pytest.mark.parametrize("question", ["St Thomas Aquinas on the 5 ways", "Summa on the 7 sacraments",
                                      "ST I 2 3 and grace"])
def test_a_question_about_the_summa_is_not_a_summa_reference(index, question):
    assert parse_reference(question, index) is None


@pytest.mark.parametrize("question", ["ST I-II 90.1", "Summa Theologiae III, q. 60, a. 1", "Summa, q. 2"])
def test_summa_references_parse(index, question):
    c = parse_reference(question, index)
    assert c is not None and c.work == "summa"


# --- review r2 ---------------------------------------------------------------------------


def test_a_fathers_letter_named_like_a_bible_book_is_his_letter(index):
    assert r(index, "Romans", "4", "Ignatius").passage_ids == ("ign-rom-4",)
    assert r(index, "Letter to the Romans", "4", "Ignatius").passage_ids == ("ign-rom-4",)
    assert r(index, "1 Corinthians", "13", "Clement of Rome").passage_ids == ("clem-13",)
    assert r(index, "Romans", "4:3", "Paul").passage_ids == ("rom-4",)  # Scripture's own author
    assert r(index, "Romans", "4:3").passage_ids == ("rom-4",)
    # A commentary is never picked by a bare book name, and the Bible is not the Father's text.
    assert r(index, "Matthew", "5", "John Chrysostom").outcome == "not_found"


def test_a_numbered_book_and_chapter_beat_a_heading_of_bare_numbers(index):
    assert r(index, "On the Holy Trinity", "2.15").passage_ids == ("trin-2-15",)
    assert r(index, "De Trinitate", "II.15", "Augustine").passage_ids == ("trin-2-15",)


def test_a_numbering_tag_on_the_work_and_a_misattributed_standard_work(index):
    assert r(index, "Psalms (Vulgate)", "50").passage_ids == ("ps-51",)
    res = r(index, "Summa Theologiae", "II-II, q. 83, a. 2", "Bonaventure")
    assert res.outcome == "not_found" and "Thomas Aquinas" in res.reason
    assert r(index, "Summa Theologiae", "II-II, q. 83, a. 2, co.", "Aquinas").outcome == "resolved"


# --- review r3 ---------------------------------------------------------------------------


@pytest.mark.parametrize("work, locator, expected", [
    ("Letter to the Romans", "8:28", ("rom-8-18",)),
    ("Epistle to the Romans", "4:3", ("rom-4",)),
    ("The First Epistle of Saint Paul to the Corinthians", "13", ("1cor-13",)),  # the Bible's, not Clement's
])
def test_a_bible_book_by_its_long_name_is_the_bible(index, work, locator, expected):
    res = r(index, work, locator)
    assert res.passage_ids == expected and "clem-13" not in res.passage_ids and "ign-rom-4" not in res.passage_ids
    assert bib.book(work) in ("Romans", "1 Corinthians")


def test_chapter_and_verse_never_fall_back_to_a_chapter_of_another_work(index):
    # Ignatius has a chapter IV; "4:3" is Scripture's form, so it is not that chapter.
    assert r(index, "Epistle to the Romans", "4:3", "Ignatius").outcome == "not_found"


def test_a_roman_five_is_never_a_verse(index):
    assert outline("V.9") == ((None, 5, 5), (None, 9, 9)) and outline("Book V") == (("book", 5, 5),)
    assert outline("vv. 3-5") == (("verse", 3, 5),) and outline("ver. 3") == (("verse", 3, 3),)


# --- fresh review: model-style citations --------------------------------------------------


def test_a_fathers_or_popes_name_is_not_a_biblical_author(index):
    from app.citations.resolver import is_biblical_author

    assert r(index, "Romans", "4", "John Chrysostom").outcome == "not_found"
    assert r(index, "Romans", "8:28", "Pope Paul VI").outcome == "not_found"
    assert is_biblical_author("St. Paul the Apostle") and is_biblical_author("John the Evangelist")
    assert not is_biblical_author("John Paul II") and not is_biblical_author("Peter Chrysologus")


def test_capital_initials_are_not_a_bible_book_without_chapter_and_verse(index):
    assert r(index, "RM", "2").outcome == "ambiguous"  # Redemptoris Missio as much as Romans
    assert r(index, "RM", "8:28").passage_ids == ("rom-8-18",)
    assert bib.book("Jo") is None  # never Joshua


@pytest.mark.parametrize("locator", ["viii. 28", "VIII, 28", "C:1"])
def test_a_bible_place_must_open_with_its_chapter_number(index, locator):
    assert r(index, "Rom", locator).outcome == "unsupported_form"


def test_psalms_cited_in_both_numberings_and_a_dotted_verse(index):
    for loc_ in ("50 (51)", "50 [51]", "50/51", "50 (Heb. 51)"):
        assert r(index, "Ps", loc_).passage_ids == ("ps-51",), loc_
    for loc_ in ("50 Vulgate", "50 DR"):
        res = r(index, "Ps", loc_)
        assert res.outcome == "edition_mismatch" and res.passage_ids == ("ps-51",), loc_
    assert r(index, "Rom", "8.28").passage_ids == ("rom-8-18",)


def test_a_commentary_title_never_resolves_to_the_text_it_comments_on(index):
    for work in ("Commentary on Romans", "Homilies on Romans", "Sermons on Romans"):
        assert r(index, work, "8").outcome != "resolved", work


def test_one_number_under_different_kinds_or_headings(index):
    assert r(index, "Story of a Soul", "9").passage_ids == ("soul-9",)  # never Letter IX under its heading
    assert r(index, "To His Wife", "2").outcome == "ambiguous"  # Chapter II or Book II


def test_a_bare_number_never_lands_under_another_heading(index):
    assert r(index, "Interior Castle", "VII.1").outcome != "resolved"  # not the Sixth Mansions' chapter VII
    assert r(index, "Interior Castle", "VII.1").passage_ids == ()


def test_same_title_by_year_and_shared_author_names_are_ambiguous(index):
    assert r(index, "Quanta Cura", "3").outcome == "ambiguous"
    assert r(index, "Quanta Cura", "3", "Pius IX").passage_ids == ("qc-1864-3",)
    assert r(index, "Letters", "2", "Gregory").outcome == "ambiguous"
    assert r(index, "Letters", "2", "Gregory the Great").passage_ids == ("greg-2",)
    assert r(index, "Letters", "2").outcome == "ambiguous"  # many works are someone's letters


def test_augustines_sermons_in_two_numberings(index):
    assert r(index, "Sermons", "Sermon 71", "Augustine").outcome == "ambiguous"  # Ben. 71 or the translation's 71
    assert r(index, "Sermons", "Ben. 71", "Augustine").passage_ids == ("aug-s21",)
    assert r(index, "Sermons", "Sermon 121", "Augustine").passage_ids == ("aug-s71",)  # Ben. 121, no other 121


def test_summa_dotted_parts_and_single_letters():
    assert summa("I.II q. 94 a. 2").part == "I-II" and summa("II.II q. 83").part == "II-II"
    assert outline("Ms C") == () and outline("Section C") == () and outline("L. 233") == ((None, 233, 233),)
    assert outline("Homily L") == (("homily", 50, 50),)


# --- fresh review r2 ----------------------------------------------------------------------


@pytest.mark.parametrize("locator", ["II-II, q. 83, a. 2, Reply Obj. 1", "II-II q. 83 a. 2 reply to obj. 1",
                                     "II-II q. 83 a. 2, ad obj. 1", "II-II q. 83 a. 2 resp. ad 1",
                                     "II-II q. 83 a. 2, response to objection 1", "II-II q. 83 a. 2, ad 1"])
def test_every_form_of_a_reply_is_the_reply(index, locator):
    assert r(index, "summa", locator).passage_ids == ("st-ii-ii-83-2-3",)


def test_an_objection_and_the_body_are_still_themselves(index):
    assert r(index, "summa", "II-II q. 83 a. 2, obj. 1").passage_ids == ("st-ii-ii-83-2-0",)
    assert r(index, "summa", "II-II q. 83 a. 2, resp.").passage_ids == ("st-ii-ii-83-2-2",)


@pytest.mark.parametrize("locator", ["16.5", "16:5", "16, 5", "ch. 16, v. 5"])
def test_a_catena_verse_is_its_verse_range_never_an_excerpt_counter(index, locator):
    assert r(index, "Catena Aurea: Gospel of Mark", locator).passage_ids == ("cat-16-1-bede", "cat-16-1-greg")


def test_cyprians_letters_need_the_numbering_named(index):
    res = r(index, "Epistles", "62", "Cyprian")
    assert res.outcome == "ambiguous" and "Hartel" in res.reason
    assert r(index, "Epistles", "ANF 62", "Cyprian").passage_ids == ("cyp-62",)


def test_dotted_bible_ranges_span_chapters(index):
    assert set(r(index, "Rom", "4.3-8.30").passage_ids) == {"rom-4", "rom-8-18"}  # fixture positions follow creation order


def test_a_lone_roman_numeral_is_not_a_paragraph_of_a_paragraph_numbered_work(index):
    # Fresh review r3: "Centesimus Annus IV" is chapter IV (§§30-43), not §4.
    res = r(index, "Rerum Novarum", "XV")
    assert res.outcome == "ambiguous" and not res.passage_ids
    assert r(index, "Rerum Novarum", "15").passage_ids == ("rn-15",)
    assert r(index, "Rerum Novarum", "§15").passage_ids == ("rn-15",)


def test_a_lone_roman_numeral_in_a_mostly_paragraph_work_is_not_a_paragraph(index):
    # Fresh review r4: Lumen Gentium's few bare-numbered notes must not let "VIII" (the chapter
    # on Mary) read as §8.
    assert r(index, "Lumen Gentium", "VIII").outcome == "ambiguous"
    assert r(index, "Lumen Gentium", "8").passage_ids == ("lg-8",)


def test_a_superseded_exact_match_does_not_hide_the_current_text():
    # #729 suite: CCC 2267's current text is in §2263-2267; the 1997 §2267 is unsearchable.
    rows = [row("catechism", "Catechism of the Catholic Church", "CCC §2263–2267", passage_id="ccc-2263"),
            row("catechism", "Catechism of the Catholic Church", "CCC §2267 (1997 text, in force until 2 August 2018)",
                passage_id="ccc-2267-1997", searchable=False)]
    res = resolve(Citation(1, "ccc", "2267"), CitationIndex.from_rows(rows))
    assert res.outcome == "resolved" and res.passage_ids == ("ccc-2263",)
    assert res.ineligible == {"ccc-2267-1997": "unsearchable"}


def test_a_dead_exact_match_gives_way_only_to_a_passage_holding_the_whole_place():
    # #729 review: a live neighbour that merely overlaps the range is not the cited place.
    rows = [row("catechism", "Catechism of the Catholic Church", "CCC §2807–2814", passage_id="ccc-2807-dead",
                searchable=False),
            row("catechism", "Catechism of the Catholic Church", "CCC §2814–2815", passage_id="ccc-2814")]
    res = resolve(Citation(1, "ccc", "2807-2814"), CitationIndex.from_rows(rows))
    assert res.outcome == "ineligible" and not res.passage_ids


@pytest.mark.parametrize("locator, section", [
    ("III, q. 85, a. 1 (contrition)", None),
    ("I-II, Question 14 - Of Counsel, Which Precedes Choice, Article 1", None),
    ("I q2 a3 respect", None),
    ("I, q. 2, a. 3, co.", "co"), ("I q. 2 a. 3 corpus", "co"), ("I q. 2 a. 3 resp.", "co"),
    ("I q. 2 a. 3 respondeo", "co"), ("I q. 2 a. 3 response", "co"), ("I q. 2 prol.", "prologue"),
    ("I-II q.90 a.4 corp.", "co"), ("I-II q.90 a.4 corp. art.", "co"), ("I q. 2 a. 3 cor.", "co"),
    ("I q. 2 a. 3 respond.", "co"), ("I q. 2 prologus", "prologue"), ("I q. 2 prolog.", "prologue"),
])
def test_only_a_whole_word_names_a_section_of_an_article(locator, section):
    assert summa(locator).section == section


def test_a_vulgate_verse_past_the_end_of_its_psalm_never_falls_back_to_another_psalm():
    index = CitationIndex.from_rows([
        row("bible", "Psalms", f"Psalms {verses}", passage_id=f"psalm-{verses.split(':')[0]}")
        for verses in ("50:1–23", "51:1–19", "52:1–9")])
    for locator, passage in [("50:3", "psalm-51"), ("50:20", "psalm-51"), ("50:21", "psalm-51"),
                             ("51:11", "psalm-52")]:
        res = r(index, "Psalms", f"{locator} (Vulgate)")
        assert (res.outcome, res.passage_ids) == ("edition_mismatch", (passage,)), locator
    res = r(index, "Psalms", "50:23 (Vulgate)")  # the Vulgate psalm ends at 21
    assert res.outcome == "not_found" and not res.passage_ids
