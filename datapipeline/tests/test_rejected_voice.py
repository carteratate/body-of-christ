"""Rejected-voice ranges (corpus-cleanup 3.4): the tracked ranges file, the registry rows it
generates, and the `roles.rejected_voice` check, on made-up documents. The check on the
real build is in tests/source_checks/test_rejected_voice_sources.py."""
import re
from collections import Counter

import pytest

import registry
from checks import content
from ingest import npnf202, npnf203, npnf204, npnf205, npnf206, npnf209
from model import Document, Passage
from registry import rejected_voice as rv
from scripts import rejected_voice_rows as rows_script

DOC = "doc-1"


def _p(anchor, unit_label=None, voice=None):
    return Passage(content="Some words.", reference=anchor, anchor=anchor, chapter_key="ch",
                   chapter_label="Chapter", position=0, unit_label=unit_label, voice=voice)


def _doc(*passages, collection="encyclicals", doc_id=DOC):
    for i, p in enumerate(passages):
        p.position = i
    return Document(id=doc_id, collection=collection, title="A Document",
                    passages=list(passages))


def _range(first, last, label="Condemned proposition {n} (A List)", collection="encyclicals",
           doc_id=DOC):
    return rv.Range(collection=collection, document_id=doc_id, title="A Document",
                    first_anchor=first, last_anchor=last, label=label, basis="An act.")


@pytest.fixture(scope="module")
def shipped():
    return registry.load_registry()


@pytest.fixture(scope="module")
def ranges():
    return rv.load_ranges()


# --------------------------------------------------------------------------- tracked files

def test_ranges_file_is_valid(ranges, shipped):
    assert rv.validate(ranges, shipped.works) == []


def test_every_rejected_row_sits_in_a_listed_document_under_its_label(ranges, shipped):
    """Every registry row with the role is in a document the ranges list, and its label is
    one of that document's label patterns (the Summa's objections take the role from the
    adapter, not from a row)."""
    patterns = {}
    for r in ranges:
        text = re.escape(r.label).replace(re.escape("{n}"), r"\d+")
        patterns.setdefault(r.document_id, []).append(re.compile(f"^{text}$"))
    wrong = [(row["document_id"], row["anchor"], row.get("unit_label"))
             for row in shipped.passages if row.get("voice") in rv.RANGE_VOICES
             and not any(p.match(row.get("unit_label") or "")
                         for p in patterns.get(row["document_id"], []))]
    assert wrong == []


def test_each_range_ends_on_rows_that_carry_the_role(ranges, shipped):
    for r in ranges:
        for anchor in (r.first_anchor, r.last_anchor):
            row = shipped.row_by_anchor.get((r.document_id, anchor))
            assert row is not None and row["status"] == "active", anchor
            assert row.get("voice") == r.voice, anchor


def _npnf204(ranges):
    # The documents Athanasius quotes to refute, each at the chapter the build cuts for it.
    return ({(r.first_anchor, r.label) for r in ranges},
            {(f"{div}/part-{doc.first}", doc.rejected)
             for div, docs in npnf204.DOCUMENTS.items() for doc in docs if doc.rejected})


def _npnf202(ranges):
    # A rejected range has a label of its own; a condemned one is named by its document.
    voiced = [q for q in npnf202.QUOTES if q.voice]
    return ((Counter(r.voice for r in ranges),
             Counter(r.label for r in ranges if r.voice == "condemned")),
            (Counter(q.voice for q in voiced),
             Counter(q.title for q in voiced if q.voice == "condemned")))


def _npnf203(ranges):
    return (Counter((r.label, r.voice) for r in ranges),
            Counter((q.title, q.voice) for q in npnf203.QUOTES if q.voice))


def _labels(adapter):
    # As sets: a quotation the build cuts in two has a range for each piece.
    return lambda ranges: ({r.label for r in ranges},
                           {q.rejected for q in adapter.QUOTES if q.rejected})


@pytest.mark.parametrize("volume, compared", [
    ("npnf202", _npnf202), ("npnf203", _npnf203), ("npnf204", _npnf204),
    ("npnf205", _labels(npnf205)), ("npnf206", _labels(npnf206)), ("npnf209", _labels(npnf209)),
])
def test_every_refuted_or_condemned_quotation_has_its_range(volume, compared, ranges, shipped):
    """A quotation the volume's adapter marks as refuted or condemned is a range of
    `registry/rejected_voice_ranges.json`, and no other range names the volume's documents:
    `roles.rejected_voice` checks only from the ranges to the build."""
    ids = {w["document_id"] for w in shipped.works
           if (w["source_key"] or "").startswith(f"church-fathers/{volume}.xml#")}
    listed, marked = compared([r for r in ranges if r.document_id in ids])
    assert marked and listed == marked


# --------------------------------------------------------------------------- ranges

def test_label_takes_the_number_ending_the_unit_anchor():
    r = _range("list/1", "list/9")
    assert r.label_for(_p("list/10")) == "Condemned proposition 10 (A List)"
    assert r.label_for(_p("list/10/from-p2")) == "Condemned proposition 10 (A List)"
    assert _range("a", "b", label="Plain").label_for(_p("x")) == "Plain"
    with pytest.raises(ValueError):
        r.label_for(_p("list/intro"))


def test_validate_names_each_problem():
    works = [{"document_id": DOC, "collection": "encyclicals"}]
    assert rv.validate([_range("a", "b")], works) == []
    assert rv.validate([_range("a", "b", collection="councils")], works) \
        == [f"A Document a: document {DOC} is not in councils"]
    assert rv.validate([_range("a", "b", label="Article {k}")], works) \
        == ["A Document a: label 'Article {k}' holds a placeholder other than {n}"]
    assert rv.validate([rv.Range("encyclicals", DOC, "A Document", "a", "b", "L", "")],
                       works) == ["A Document a: no basis"]
    unsorted = [_range("a", "b", doc_id="z"), _range("a", "b")]
    assert "not sorted" in rv.validate(unsorted, works + [
        {"document_id": "z", "collection": "encyclicals"}])[0]


def test_expand_follows_reading_order_not_anchor_order():
    d = _doc(_p("x/2"), _p("x/10"), _p("x/note"), _p("x/3"))
    assert [p.anchor for p in rv.expand(d, _range("x/10", "x/3"))] == ["x/10", "x/note", "x/3"]
    with pytest.raises(ValueError, match="comes before"):
        rv.expand(d, _range("x/3", "x/10"))
    with pytest.raises(ValueError, match="not in the build"):
        rv.expand(d, _range("x/1", "x/3"))


def test_two_ranges_may_not_share_a_passage():
    d = _doc(_p("x/1"), _p("x/2"), _p("x/3"))
    with pytest.raises(ValueError, match="two ranges"):
        rv.voiced([d], [_range("x/1", "x/2"), _range("x/2", "x/3")])


# --------------------------------------------------------------------------- the check

def test_check_passes_a_marked_range_and_a_summa_objection():
    label = "Condemned proposition {n} (A List)"
    d = _doc(_p("x/1", "Condemned proposition 1 (A List)", "rejected"),
             _p("x/2", "Condemned proposition 2 (A List)", "rejected"), _p("x/note"))
    assert rv.check("encyclicals", [d], [_range("x/1", "x/2", label)]) == {}
    summa = _doc(_p("q/1/p1", "Objection 1", "rejected"), _p("q/1/p2", "On the contrary"),
                 collection="summa")
    assert rv.check("summa", [summa], []) == {}
    # Cyril's quotations of Nestorius and Theodore (LFC 47) are marked by their adapter.
    nestorius = _doc(_p("five-tomes-against-nestorius/tome-1/p3", None, "rejected"),
                     collection="church-fathers", doc_id=sorted(rv.ADAPTER_MARKED)[0])
    assert rv.check("church-fathers", [nestorius], []) == {}


def test_check_fails_each_wrong_passage():
    d = _doc(_p("x/1", "Condemned proposition 1 (A List)"),
             _p("x/2", "§2", "rejected"),
             _p("x/note", None, "rejected"))
    units = rv.check("encyclicals", [d], [_range("x/1", "x/2")])["roles.rejected_voice:encyclicals"]
    assert units == [f"{DOC}#x/1: no rejected voice",
                     f"{DOC}#x/2: label '§2', not 'Condemned proposition 2 (A List)'",
                     f"{DOC}#x/note: rejected voice outside every range"]


def test_check_fails_a_range_that_does_not_resolve():
    d = _doc(_p("x/1"))
    assert rv.check("encyclicals", [d], [_range("x/1", "x/9")]) == {
        "roles.rejected_voice:encyclicals": ["A Document: anchor x/9 is not in the build"]}
    assert rv.check("encyclicals", [], [_range("x/1", "x/9")]) == {
        "roles.rejected_voice:encyclicals": [f"{DOC}: A Document is not in the build"]}
    assert rv.check("councils", [], [_range("x/1", "x/9")]) == {}


def test_a_non_summa_objection_label_is_not_excused():
    d = _doc(_p("x/1", "Objection 1", "rejected"), collection="church-fathers")
    assert rv.check("church-fathers", [d], []) == {
        "roles.rejected_voice:church-fathers": [f"{DOC}#x/1: rejected voice outside every range"]}


def test_content_run_applies_the_registry_overrides(monkeypatch):
    """The check reads the documents as the stage writes them: a row's role and label
    reach a passage the adapter left bare."""
    r = _range("x/1", "x/1", label="Plain")
    bare = _doc(_p("x/1"))
    assert content.rejected_voice("encyclicals", [bare], [r]) != {}
    marked = registry.WorkRegistry(passages=[{"document_id": DOC, "anchor": "x/1",
                                              "passage_id": "p", "voice": "rejected",
                                              "unit_label": "Plain"}])
    previous = registry.activate(marked)
    try:
        assert content.rejected_voice("encyclicals", [bare], [r]) == {}
    finally:
        registry.activate(previous)


# --------------------------------------------------------------------------- generator

def _row(anchor, **extra):
    return {"passage_id": anchor, "document_id": DOC, "anchor": anchor, "status": "active",
            **extra}


def test_generator_sets_role_and_label_and_counts_changes():
    rows = [_row("x/1"), _row("x/2", voice="rejected", note="A note."), _row("x/3"),
            _row("x/4", voice="rejected", unit_label="L2")]
    wanted = {(DOC, "x/1"): ("condemned", "L1"), (DOC, "x/2"): (rv.VOICE, "L2"),
              (DOC, "x/4"): (rv.VOICE, "L2")}
    out, changed = rows_script.updated_rows(rows, wanted, {DOC})
    assert changed == 2
    assert out[0] == _row("x/1", voice="condemned", unit_label="L1")
    assert out[1] == _row("x/2", voice="rejected", note="A note.", unit_label="L2")
    assert out[2] == _row("x/3")


def test_generator_refuses_a_missing_row_and_a_stray_role():
    with pytest.raises(ValueError, match="no registry row"):
        rows_script.updated_rows([_row("x/1")], {(DOC, "x/2"): (rv.VOICE, "L")}, {DOC})
    with pytest.raises(ValueError, match="outside every range"):
        rows_script.updated_rows([_row("x/1", voice="rejected")], {}, {DOC})
    with pytest.raises(ValueError, match="outside every range"):
        rows_script.updated_rows([_row("x/1", voice="condemned")], {}, {DOC})
    out, changed = rows_script.updated_rows([_row("x/1", voice="rejected")], {}, {"other"})
    assert changed == 0


# --------------------------------------------------------------------------- condemned (5.6a)
def _condemned(first, last, label="Letter of Arius to Eusebius of Nicomedia"):
    return rv.Range(collection="church-fathers", document_id=DOC, title="A History",
                    first_anchor=first, last_anchor=last, label=label, basis="Recorded.",
                    voice="condemned")


def test_a_range_may_carry_the_condemned_voice():
    label = "Letter of Arius to Eusebius of Nicomedia"
    d = _doc(_p("h/1"), _p("h/2", label, "condemned"), _p("h/3"), collection="church-fathers")
    assert rv.check("church-fathers", [d], [_condemned("h/2", "h/2")]) == {}
    # The wrong voice in the range, and the voice outside every range, both fail.
    wrong = _doc(_p("h/1", None, "condemned"), _p("h/2", label, "rejected"),
                 collection="church-fathers")
    units = rv.check("church-fathers", [wrong], [_condemned("h/2", "h/2")])[
        "roles.rejected_voice:church-fathers"]
    assert units == [f"{DOC}#h/1: condemned voice outside every range",
                     f"{DOC}#h/2: no condemned voice"]
    assert rv.validate([rv.Range("church-fathers", DOC, "A", "a", "b", "L", "B", "heretic")],
                       [{"document_id": DOC, "collection": "church-fathers"}]) == [
        "A a: voice 'heretic'"]
