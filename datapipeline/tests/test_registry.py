"""The work registry (corpus-cleanup 2.1): frozen IDs, structural anchors, split pieces,
redirects, removals and the shared definitions Phase 1 adapters use."""
import copy
import json
import os
import re
import sys

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
os.environ.setdefault("QDRANT_URL", "http://localhost:6333")
os.environ.setdefault("QDRANT_API_KEY", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402

import identity  # noqa: E402
import registry  # noqa: E402
from ingest import summa  # noqa: E402
from ingest.pieces import Segment, name_pieces  # noqa: E402
from model import Document, Passage, Work  # noqa: E402
from registry import genres  # noqa: E402
from release import remap as R  # noqa: E402

TODAY = "2026-10-30"
COLLECTION = "church-fathers"


@pytest.fixture(scope="module")
def shipped():
    return registry.load_registry()


# --------------------------------------------------------------------------- helpers

def work(source_key="church-fathers/vol.xml#ii", document_id=None, **changes):
    entry = registry.work_entry(collection=COLLECTION, source_key=source_key,
                                document_id=document_id or identity.document_id(source_key),
                                title="A Work", author="An Author", frozen_on=TODAY)
    entry.update(changes)
    return entry


def row(document_id, anchor, passage_id=None, status="active", live_anchor=None, **extra):
    out = {"passage_id": passage_id or identity.passage_id(document_id, live_anchor or anchor),
           "document_id": document_id, "anchor": anchor,
           "live_anchor": live_anchor or anchor, "status": status, "frozen_on": TODAY,
           "work_key": None}
    out.update(extra)
    return out


def removal(entry_id="rm-0001", **changes):
    w = work()
    out = {"id": entry_id, "scope": "passage", "collection": COLLECTION,
           "document_id": w["document_id"], "anchor": "ii.i",
           "passage_id": identity.passage_id(w["document_id"], "ii.i"),
           "reason": "rule-g-editorial", "detail": "An editor's note.",
           "tombstone": "This passage was an editor's note.", "church_act": None,
           "span": None, "judgment": None, "added_by": "1.8a", "added_on": TODAY}
    out.update(changes)
    return out


def valid_registry(**parts) -> registry.WorkRegistry:
    w = work()
    base = {"works": [w], "passages": [row(w["document_id"], "ii.i")], "redirects": [],
            "removals": []}
    base.update(parts)
    return registry.WorkRegistry(base["works"], base["passages"], base["redirects"],
                                 base["removals"])


def passage(anchor, content="text", position=0, **fields):
    return Passage(content=content, reference="ref", anchor=anchor, chapter_key="ii",
                   chapter_label="II", position=position, **fields)


def document(passages, document_id=None):
    return Document(id=document_id or work()["document_id"], collection=COLLECTION,
                    title="A Work", passages=passages)


def cut(unit, paragraphs, boundaries):
    """A unit of numbered paragraphs (`p1`, `p2`, ...) cut into pieces before the given
    paragraph indexes: the pieces as the adapters name them."""
    text = "\n\n".join(paragraphs)
    segments = [Segment(f"p{i + 1}", t) for i, t in enumerate(paragraphs)]
    pieces, start = [], 0
    for b in boundaries + [len(paragraphs)]:
        pieces.append("\n\n".join(paragraphs[start:b]))
        start = b
    named = name_pieces(unit, text, pieces, segments)
    return [passage(a, c, k, source_units=u) for k, (c, (a, u)) in enumerate(zip(pieces, named))]


PARAGRAPHS = [f"Paragraph {n} says something particular about the subject {n}." for n in
              ("one", "two", "three", "four", "five", "six")]


# --------------------------------------------------------------------------- the shipped files

def test_registry_has_421_entries_and_unique_ids(shipped):
    # 421 frozen by 2.1 on 30 Oct 2026; works registered later are new documents (1.8b's
    # 14 treatises split out of the two Augustine volumes).
    assert len([w for w in shipped.works if w["frozen_on"] == "2026-10-30"]) == 421
    n = len(shipped.works)
    assert len({w["document_id"] for w in shipped.works}) == n
    assert len({(w["collection"], w["source_key"]) for w in shipped.works}) == n
    assert len({w["work_id"] for w in shipped.works}) == n


def test_registry_is_sorted_and_stable(shipped, tmp_path):
    assert registry.validate(shipped) == []
    registry.write_registry(shipped, str(tmp_path))
    for name in (registry.WORKS_FILE, registry.REDIRECTS_FILE, registry.REMOVALS_FILE):
        with open(os.path.join(registry.REGISTRY_DIR, name), encoding="utf-8") as a, \
                open(tmp_path / name, encoding="utf-8") as b:
            assert a.read() == b.read(), name


def test_passage_registry_is_sorted_and_stable(shipped, tmp_path):
    registry.write_registry(shipped, str(tmp_path))
    folder = os.path.join(registry.REGISTRY_DIR, registry.PASSAGES_DIR)
    names = sorted(os.listdir(folder))
    assert names == sorted(os.listdir(tmp_path / registry.PASSAGES_DIR))
    for name in names:
        with open(os.path.join(folder, name), encoding="utf-8") as a, \
                open(tmp_path / registry.PASSAGES_DIR / name, encoding="utf-8") as b:
            assert a.read() == b.read(), name


def test_new_unit_gets_computed_id_that_collides_with_no_frozen_id(shipped):
    # The ID any row's anchor would compute belongs to no other row, so a new unit can
    # never take a frozen passage's ID.
    owner = {r["passage_id"]: (r["document_id"], r["anchor"]) for r in shipped.passages}
    for r in shipped.passages:
        computed = identity.passage_id(r["document_id"], r["anchor"])
        assert computed not in owner or owner[computed] == (r["document_id"], r["anchor"])
    assert all(r["live_anchor"] for r in shipped.passages)
    reg = valid_registry()
    rec = registry.reconcile(reg, [document([passage("ii.i"), passage("ii.ix", position=1)])],
                             item="test", today=TODAY)
    new = next(r for r in rec.rows if r["anchor"] == "ii.ix")
    assert new["passage_id"] == identity.passage_id(work()["document_id"], "ii.ix")
    assert new["passage_id"] not in reg.frozen_ids and rec.problems == []


def test_a_redirect_into_another_unit_is_left_alone():
    # A rebuilt source names a piece's new home by hand (1.2e); the piece rule cannot.
    w = work()
    old = row(w["document_id"], "ii.i/from-p3", status="redirected")
    new = row(w["document_id"], "canon/7")
    redirect = {"document_id": w["document_id"], "old_passage_id": old["passage_id"],
                "old_anchor": old["anchor"], "new_passage_id": new["passage_id"],
                "new_anchor": new["anchor"], "kind": "merged", "reason": "r", "added_by": "x"}
    reg = valid_registry(passages=[old, new], redirects=[redirect])
    rec = registry.reconcile(reg, [document([passage("canon/7")])], item="test", today=TODAY)
    assert rec.problems == [] and rec.redirects == [redirect]


def test_a_redirect_named_by_hand_inside_a_rebuilt_sources_unit_stays():
    # A new source numbers its blocks afresh (1.3c's vatican.va pages): the old piece's
    # locator is in no built piece, so the piece rule cannot place it, and the redirect
    # a person named stands while its target is built.
    w = work()
    old = row(w["document_id"], "ii.i/from-p3", status="redirected")
    unit = row(w["document_id"], "ii.i")
    later = row(w["document_id"], "ii.i/from-e9")
    redirect = {"document_id": w["document_id"], "old_passage_id": old["passage_id"],
                "old_anchor": old["anchor"], "new_passage_id": unit["passage_id"],
                "new_anchor": "ii.i", "kind": "merged", "reason": "r", "added_by": "x"}
    reg = valid_registry(passages=[old, unit, later], redirects=[redirect])
    built = [passage("ii.i", source_units=(("e8", 0),)),
             passage("ii.i/from-e9", position=1, source_units=(("e9", 0),))]
    rec = registry.reconcile(reg, [document(built)], item="test", today=TODAY)
    assert rec.problems == [] and rec.redirects == [redirect]


# --------------------------------------------------------------------------- document IDs

def test_frozen_id_wins_over_label_derived_id():
    w = work()
    reg = valid_registry(works=[w])
    # The work is relabeled: its label-derived ID would change, the frozen one does not.
    got = registry.resolve_document_id(COLLECTION, w["source_key"],
                                       (COLLECTION, "A Corrected Author", "A Work"), reg)
    assert got == w["document_id"]
    assert got != identity.document_id(COLLECTION, "A Corrected Author", "A Work")


def test_unregistered_work_falls_back_to_identity_document_id():
    reg = valid_registry()
    parts = (COLLECTION, "New Author", "New Work")
    assert registry.resolve_document_id(COLLECTION, "church-fathers/new.xml#iv", parts, reg) \
        == identity.document_id(*parts)
    entry = registry.register_new_work(
        reg, Document(id=identity.document_id(*parts), collection=COLLECTION,
                      title="New Work", metadata={"source_key": "church-fathers/new.xml#iv"}),
        TODAY)
    assert entry["work_id"] == "church-fathers/new/iv"
    assert registry.frozen_document_id(COLLECTION, "church-fathers/new.xml#iv", reg) \
        == identity.document_id(*parts)


def test_two_source_keys_cannot_share_an_id():
    a = work("church-fathers/vol.xml#ii")
    b = work("church-fathers/vol.xml#iii", document_id=a["document_id"])
    problems = registry.validate(valid_registry(works=[a, b], passages=[]))
    assert any("duplicate document_id" in p for p in problems)


def test_rule_a_fields_validate():
    good = {"issuer": "Pope Cornelius's Roman synod", "date": "0251-01-01",
            "act": "excommunication", "effect": "condemn", "citation": "https://example.org"}
    w = work(rule_a={**work()["rule_a"], "applies": True, "communion_start": "0230-01-01",
                     "church_acts": [good], "decision": "exclude"})
    assert registry.validate(valid_registry(works=[w])) == []
    for bad in ({"church_acts": [{**good, "effect": "praise"}]},
                {"church_acts": [{**good, "citation": None}]},
                {"church_acts": [{**good, "date": "251"}]},
                {"communion_end": "about 235"},
                {"decision": "maybe"}):
        w = work(rule_a={**work()["rule_a"], **bad})
        assert registry.validate(valid_registry(works=[w])), bad


def test_attribution_fields_validate():
    judgment = {"source_file": "anf01.xml", "element_id": "ii.iv-p1",
                "quote": "Its genuineness is doubtful.", "verdict": "dubious",
                "overridden_by_plan": False}
    w = work(attribution={**work()["attribution"], "certainty": "pseudonymous",
                          "editorial_judgments": [judgment]})
    assert registry.validate(valid_registry(works=[w])) == []
    for bad in ({"certainty": "probable"},
                {"editorial_judgments": [{**judgment, "verdict": "forged"}]},
                {"editorial_judgments": [{**judgment, "element_id": None}]}):
        w = work(attribution={**work()["attribution"], **bad})
        assert registry.validate(valid_registry(works=[w])), bad


# --------------------------------------------------------------------------- passage IDs

def test_frozen_passage_id_survives_anchor_change():
    w = work()
    frozen = row(w["document_id"], "ii.i", live_anchor="some-work/chapter-1")
    reg = valid_registry(passages=[frozen])
    # The unit's anchor is rebuilt from structure: the registry still names its ID.
    assert registry.resolve_passage_id(w["document_id"], "ii.i", reg) == \
        identity.passage_id(w["document_id"], "some-work/chapter-1")
    # A later label fix edits the row's anchor and keeps the ID; no redirect is needed.
    frozen["anchor"] = "ii.i.a"
    reg = valid_registry(passages=[frozen])
    assert registry.resolve_passage_id(w["document_id"], "ii.i.a", reg) == frozen["passage_id"]


def test_registry_override_wins_over_adapter_fields():
    w = work()
    reg = valid_registry(passages=[row(w["document_id"], "ii.i", searchable=False,
                                       language="la", passage_author="Chrysostom",
                                       unit_label="Condemned proposition 10",
                                       note="A reader note.")])
    got = registry.apply_overrides(document([passage("ii.i", searchable=True)]), reg)
    p = got.passages[0]
    assert (p.searchable, p.language, p.passage_author, p.unit_label) == \
        (False, "la", "Chrysostom", "Condemned proposition 10")
    assert p.note == "A reader note."


def test_voice_values_validate():
    w = work()
    assert registry.validate(valid_registry(
        passages=[row(w["document_id"], "ii.i", voice="rejected")])) == []
    assert registry.validate(valid_registry(
        passages=[row(w["document_id"], "ii.i", voice="objection")]))
    assert registry.validate(valid_registry(
        passages=[row(w["document_id"], "ii.i", voice="condemned")])) == []
    assert registry.VOICES == ("rejected", "condemned")


def test_registry_voice_override_wins():
    w = work()
    reg = valid_registry(passages=[row(w["document_id"], "ii.i", voice="rejected")])
    assert registry.apply_overrides(document([passage("ii.i")]), reg).passages[0].voice \
        == "rejected"


def test_history_passage_shape():
    current = passage("can/295")
    history = passage("can/295/history-1983", position=1, searchable=False,
                      superseded_by_anchor="can/295")
    assert registry.history_problems(document([current, history])) == []
    for bad in (passage("can/295/history-1983", searchable=True, superseded_by_anchor="can/295"),
                passage("can/295/old", searchable=False, superseded_by_anchor="can/295"),
                passage("can/296/history-1983", searchable=False,
                        superseded_by_anchor="can/296"),
                passage("can/295/history-1983", searchable=False)):
        assert registry.history_problems(document([current, bad])), bad.anchor


# --------------------------------------------------------------------------- the work model

def test_forms_are_their_own_vocabulary():
    assert genres.PAPAL_FORMS == ("bull", "brief")
    assert not set(genres.PAPAL_FORMS) & set(genres.ALL_GENRES)


def test_genre_values_are_lowercase_hyphenated_and_unique():
    assert len(genres.ALL_GENRES) == len(set(genres.ALL_GENRES))
    assert all(re.fullmatch(r"[a-z]+(-[a-z]+)*", g) for g in genres.ALL_GENRES)
    assert genres.ALL_GENRES.count("commentary") == 1
    assert genres.OTHER in genres.ALL_GENRES
    for group in (genres.PAPAL_GENRES, genres.CURIA_GENRES,
                  genres.CATECHISM_AND_LAW_GENRES, genres.WRITER_GENRES):
        assert set(group) <= set(genres.ALL_GENRES)


def _container():
    w = work(works=[{"work_key": "letter-1", "ordinal": 1, "title": "Letter 1",
                     "author": "Firmilian", "certainty": "genuine", "attribution_note": None,
                     "notes": None, "date_display": None, "year": None, "genre": "letter",
                     "clavis_ref": None}])
    return w


def test_passage_work_key_names_a_work_of_its_document():
    w = _container()
    assert registry.validate(valid_registry(
        works=[w], passages=[row(w["document_id"], "ii.i", work_key="letter-1")])) == []
    assert any("names no work" in p for p in registry.validate(valid_registry(
        works=[w], passages=[row(w["document_id"], "ii.i", work_key="letter-2")])))
    assert Work(work_key="letter-1", ordinal=1, title="Letter 1").genre is None


def test_every_work_has_a_passage():
    w = _container()
    assert any("has no passage" in p for p in registry.validate(valid_registry(
        works=[w], passages=[row(w["document_id"], "ii.i")])))


# --------------------------------------------------------------------------- redirects and removals

def test_redirect_kinds_are_remap_words():
    assert registry.REDIRECT_KINDS == R.REDIRECT_KINDS
    w = work()
    rows = [row(w["document_id"], "ii.i"),
            row(w["document_id"], "ii.x", passage_id="a", status="redirected")]
    redirect = {"document_id": w["document_id"], "old_passage_id": "a", "old_anchor": "ii.x",
                "new_passage_id": rows[0]["passage_id"], "new_anchor": "ii.i", "kind": "merged",
                "reason": "test", "added_by": "test"}
    assert registry.validate(valid_registry(passages=rows, redirects=[redirect])) == []
    assert registry.validate(valid_registry(passages=rows,
                                            redirects=[{**redirect, "kind": "same"}]))


def test_removal_entries_validate():
    w = work()
    rows = [row(w["document_id"], "ii.i", status="retired")]
    assert registry.validate(valid_registry(passages=rows, removals=[removal()])) == []
    for bad in ({"scope": "chapter"}, {"reason": "heresy"}, {"tombstone": None},
                {"tombstone": "x" * registry.TOMBSTONE_MAX},
                {"scope": "span", "span": {"sha1": "0", "excerpt": "x"}},
                {"reason": "rule-a", "church_act": None},
                {"passage_id": identity.passage_id(w["document_id"], "ii.ix")}):
        assert registry.validate(valid_registry(passages=rows,
                                                removals=[removal(**bad)])), bad
    document_scope = removal(scope="document", anchor=None, passage_id=None)
    assert registry.validate(valid_registry(removals=[document_scope])) == []


def test_rule_b_removal_may_rest_on_scholarship():
    """A rule-B removal needs no Church act when its detail states the scholarly basis
    (Carter, 11 Nov 2026), and its tombstone then renders no Church act. Rule A still
    needs its act or its stated basis."""
    import retirements

    w = work()
    rows = [row(w["document_id"], "ii.i", status="retired")]
    basis = ("The long recension: its compiler is judged heterodox by the majority of "
             "standard scholarship.")
    entry = removal(reason="rule-b", detail=basis)
    assert registry.validate(valid_registry(passages=rows, removals=[entry])) == []
    for bad in ({"detail": "The long recension."}, {"detail": None},
                {"reason": "rule-a", "detail": basis}):  # scholarship is not rule A's
        problems = registry.validate(valid_registry(passages=rows,
                                                    removals=[removal(**{**entry, **bad})]))
        assert any("Church act" in p for p in problems), bad
    row_ = retirements.tombstone(entry, entity="passage", id=entry["passage_id"],
                                 document_id=w["document_id"], snapshot={}, release="r",
                                 at=None)
    assert row_["church_act"] is None and row_["rule"] == "B"


def test_rule_a_removal_may_rest_on_dating_or_testimony():
    """A rule-A removal with no Church act names its basis in its detail: the named
    chronology, the testimony of the Fathers, or that the author was not a Christian
    (Carter, 15 Nov 2026). Its tombstone then renders no Church act."""
    import retirements

    w = work()
    rows = [row(w["document_id"], "ii.i", status="retired")]
    for basis in ("Not shown to date before his break by the named chronology (Quasten).",
                  "Left the Church, on the testimony of the Fathers (Irenaeus).",
                  "Its author was not a Christian (van Oort 2012)."):
        entry = removal(reason="rule-a", detail=basis)
        assert registry.validate(valid_registry(passages=rows, removals=[entry])) == []
        row_ = retirements.tombstone(entry, entity="passage", id=entry["passage_id"],
                                     document_id=w["document_id"], snapshot={},
                                     release="r", at=None)
        assert row_["church_act"] is None and row_["rule"] == "A"
    for bad in ("Tertullian.", None, "The majority of standard scholarship."):
        problems = registry.validate(valid_registry(
            passages=rows, removals=[removal(reason="rule-a", detail=bad)]))
        assert any("Church act" in p for p in problems), bad


def test_removal_entry_needs_anchor_not_position():
    w = work()
    entry = removal(anchor=None)
    entry["position"] = 3
    problems = registry.validate(valid_registry(
        passages=[row(w["document_id"], "ii.i", status="retired")], removals=[entry]))
    assert any("never a position" in p for p in problems)
    assert any("needs an anchor" in p for p in problems)


def test_no_anchor_is_both_retired_and_a_redirect_target():
    w = work()
    rows = [row(w["document_id"], "ii.i", status="retired"),
            row(w["document_id"], "ii.x", passage_id="a", status="redirected")]
    redirect = {"document_id": w["document_id"], "old_passage_id": "a", "old_anchor": "ii.x",
                "new_passage_id": rows[0]["passage_id"], "new_anchor": "ii.i",
                "kind": "merged", "reason": "test", "added_by": "test"}
    problems = registry.validate(valid_registry(passages=rows, redirects=[redirect],
                                                removals=[removal()]))
    assert any("also a redirect target" in p for p in problems)


def test_rolled_back_reason_is_rejected_in_removals_file():
    w = work()
    problems = registry.validate(valid_registry(
        passages=[row(w["document_id"], "ii.i", status="retired")],
        removals=[removal(reason=registry.ROLLED_BACK)]))
    assert any("only by rollback" in p for p in problems)


def test_closed_entry_is_kept_and_ignored_by_writer():
    w = work()
    closed = removal(closed_by="1.8d", closed_on=TODAY)
    reg = valid_registry(passages=[row(w["document_id"], "ii.i")], removals=[closed])
    assert registry.validate(reg) == []
    assert reg.removals == [closed] and registry.open_removals(reg) == []
    # The release report applies only open entries: the passage, still built, is fine.
    old = [R.OldPassage(closed["passage_id"], w["document_id"], COLLECTION, "ii.i", "ii", "r",
                        0, "text")]
    result = R.remap(old, [document([passage("ii.i")])],
                     R.Registry(removals=reg.removals))
    assert not [f for f in result.failures if f.check == "bad_removal"]


# --------------------------------------------------------------------------- split pieces

def test_first_piece_takes_the_unit_anchor():
    pieces = cut("ii.i", PARAGRAPHS, [2, 4])
    assert [p.anchor for p in pieces] == ["ii.i", "ii.i/from-p3", "ii.i/from-p5"]
    assert pieces[1].source_units == (("p3", 0), ("p4", len(PARAGRAPHS[2]) + 2))


def test_later_piece_anchor_names_its_first_source_unit():
    w = work()
    first = cut("ii.i", PARAGRAPHS, [2, 4])
    reg = valid_registry(passages=[row(w["document_id"], p.anchor) for p in first])
    ids = {p.anchor: registry.resolve_passage_id(w["document_id"], p.anchor, reg) for p in first}
    # Cut differently: p3 no longer opens a piece, p5 still does.
    rec = registry.reconcile(reg, [document(cut("ii.i", PARAGRAPHS, [1, 4]))],
                             item="test", today=TODAY)
    rows = {r["anchor"]: r for r in rec.rows}
    assert rows["ii.i/from-p5"]["passage_id"] == ids["ii.i/from-p5"]
    assert rows["ii.i/from-p5"]["status"] == "active"
    assert rows["ii.i/from-p3"]["status"] == "redirected"
    [redirect] = rec.redirects
    assert (redirect["old_passage_id"], redirect["new_anchor"], redirect["kind"]) == \
        (ids["ii.i/from-p3"], "ii.i/from-p2", "merged")
    assert rec.problems == []


def test_first_piece_of_newly_split_unit_keeps_unit_id():
    w = work()
    reg = valid_registry(passages=[row(w["document_id"], "ii.i")])
    rec = registry.reconcile(reg, [document(cut("ii.i", PARAGRAPHS, [3]))],
                             item="test", today=TODAY)
    rows = {r["anchor"]: r for r in rec.rows}
    assert rows["ii.i"]["passage_id"] == identity.passage_id(w["document_id"], "ii.i")
    assert rows["ii.i/from-p4"]["passage_id"] == \
        identity.passage_id(w["document_id"], "ii.i/from-p4")
    assert rec.redirects == [] and rec.problems == []


def test_piece_cut_inside_a_long_paragraph_adds_k():
    long = " ".join(f"Sentence {k} of a long paragraph." for k in range(60))
    paragraphs = ["A short opening paragraph.", long]
    text = "\n\n".join(paragraphs)
    third = len(long) // 3
    i = text.index(". ", len(paragraphs[0]) + third) + 2
    j = text.index(". ", len(paragraphs[0]) + 2 * third) + 2
    pieces = [text[:i].strip(), text[i:j].strip(), text[j:].strip()]
    named = name_pieces("ii.i", text, pieces, [Segment("p1", paragraphs[0]),
                                                Segment("p2", long)])
    assert [a for a, _ in named] == ["ii.i", "ii.i/from-p2-2", "ii.i/from-p2-3"]
    assert named[1][1][0] == ("p2", 0)


def test_vanished_cut_in_a_paragraph_two_pieces_hold_is_left_to_a_person():
    # One long paragraph cut in three, then in two: `/from-p1-3` vanished, and both
    # remaining pieces hold p1, so no redirect target is guessed.
    w = work()
    long = " ".join(f"Sentence {k} of a long paragraph." for k in range(90))
    text = long

    def cuts(n):
        bounds = [text.index(". ", len(text) * k // n) + 2 for k in range(1, n)]
        pieces = [text[a:b].strip() for a, b in zip([0] + bounds, bounds + [len(text)])]
        named = name_pieces("ii", text, pieces, [Segment("p1", long)])
        return [passage(a, c, k, source_units=u) for k, (c, (a, u)) in enumerate(zip(pieces, named))]

    three = cuts(3)
    assert [p.anchor for p in three] == ["ii", "ii/from-p1-2", "ii/from-p1-3"]
    reg = valid_registry(passages=[row(w["document_id"], p.anchor) for p in three])
    rec = registry.reconcile(reg, [document(cuts(2))], item="test", today=TODAY)
    assert rec.redirects == []
    assert any("ii/from-p1-3" in p for p in rec.problems)

    # A settle names the holder (here, by the vanished piece's last words); a later run
    # without one keeps that redirect while its target still holds p1.
    tail = three[2].content[-40:]
    settled = registry.reconcile(
        reg, [document(cuts(2))], item="test", today=TODAY,
        settle=lambda pid, candidates: next(c for c in candidates if tail in c.content))
    assert settled.problems == []
    [redirect] = settled.redirects
    assert (redirect["old_anchor"], redirect["new_anchor"]) == ("ii/from-p1-3", "ii/from-p1-2")
    after = registry.WorkRegistry(reg.works, settled.rows, settled.redirects, [])
    assert registry.validate(after) == []
    again = registry.reconcile(after, [document(cuts(2))], item="later", today=TODAY)
    assert again.problems == [] and again.redirects == settled.redirects
    # A settle that names no candidate settles nothing.
    unsettled = registry.reconcile(reg, [document(cuts(2))], item="test", today=TODAY,
                                   settle=lambda pid, candidates: None)
    assert any("ii/from-p1-3" in p for p in unsettled.problems)


def test_piece_whose_text_moved_takes_a_new_id_and_redirects_its_old_one():
    # A cut counted inside one long paragraph keeps its anchor while its text moves:
    # `moved` names the piece that now holds the old text; the old ID follows it.
    w = work()
    long = " ".join(f"Sentence {k} of a long paragraph." for k in range(90))

    def cuts(fractions):
        bounds = [long.index(". ", int(len(long) * f)) + 2 for f in fractions]
        pieces = [long[a:b].strip() for a, b in zip([0] + bounds, bounds + [len(long)])]
        named = name_pieces("ii", long, pieces, [Segment("p1", long)])
        return [passage(a, c, k, source_units=u)
                for k, (c, (a, u)) in enumerate(zip(pieces, named))]

    before = cuts([0.5, 0.75])
    reg = valid_registry(passages=[row(w["document_id"], p.anchor) for p in before])
    old = {p.anchor: registry.resolve_passage_id(w["document_id"], p.anchor, reg)
           for p in before}
    old_text = {old[p.anchor]: p.content for p in before}
    after = cuts([0.2, 0.4])
    assert [p.anchor for p in after] == [p.anchor for p in before]

    def moved(pid, p, d):
        opening = old_text[pid][:30]
        if opening in p.content:
            return None
        return next(q for q in d.passages if opening in q.content)

    rec = registry.reconcile(reg, [document(after)], item="1.10b", today=TODAY, moved=moved)
    assert rec.problems == []
    rows = {r["passage_id"]: r for r in rec.rows}
    moved_rows = [r for r in rec.rows if registry.MOVED_MARK in r["anchor"]]
    # p1-2's opening now lies in p1-3; p1-3's opening is still its own.
    assert [r["passage_id"] for r in moved_rows] == [old["ii/from-p1-2"]]
    assert all(r["status"] == "redirected" for r in moved_rows)
    for r in rec.redirects:
        assert r["kind"] == "moved" and old_text[r["old_passage_id"]][:30] in \
            next(p.content for p in after if p.anchor == r["new_anchor"])
    reg2 = registry.WorkRegistry(reg.works, rec.rows, rec.redirects, [])
    assert registry.validate(reg2) == []
    assert registry.resolve_passage_id(w["document_id"], "ii/from-p1-3", reg2) == \
        old["ii/from-p1-3"]
    new_id = registry.resolve_passage_id(w["document_id"], "ii/from-p1-2", reg2)
    assert new_id not in old.values() and rows[new_id]["status"] == "active"
    [redirect] = rec.redirects
    assert (redirect["old_anchor"], redirect["new_passage_id"]) == \
        ("ii/from-p1-2", old["ii/from-p1-3"])
    # A later run without `moved` keeps every redirect where it was.
    again = registry.reconcile(reg2, [document(after)], item="later", today=TODAY)
    assert again.problems == [] and again.redirects == rec.redirects


def test_kept_text_entries_validate():
    w = work()
    entry = {"passage_id": identity.passage_id(w["document_id"], "ii.i"),
             "document_id": w["document_id"], "anchor": "ii.i", "reason": "reviewed",
             "added_by": "1.10b"}
    ok = registry.WorkRegistry([w], [row(w["document_id"], "ii.i")], [], [], [entry])
    assert registry.validate(ok) == []
    for bad in ({"reason": ""}, {"anchor": "ii.ix"}, {"passage_id": "nope"}):
        reg = registry.WorkRegistry([w], [row(w["document_id"], "ii.i")], [], [],
                                    [{**entry, **bad}])
        assert registry.validate(reg), bad


def test_kept_text_declares_a_low_score_in_the_release_report():
    w = work()
    pid = identity.passage_id(w["document_id"], "ii.i")
    old = [R.OldPassage(pid, w["document_id"], COLLECTION, "ii.i", "ii", "ref", 0,
                        " ".join(PARAGRAPHS))]
    new = [document([passage("ii.i", "Something else entirely, said at some length here "
                                     "so that nothing of the old text is left in it.")])]
    plain = R.remap(old, new, R.Registry(per_piece=True))
    assert [f.check for f in plain.failures] == ["stability"]
    kept = R.remap(old, new, R.Registry(per_piece=True, kept_text={pid: "reviewed"}))
    assert kept.failures == []
    assert [r["reason"] for r in kept.replacements] == ["reviewed"]


def test_redirect_follows_its_target_through_a_later_merge():
    # p5's piece merges into p3's, then p3's into the first piece: the first redirect
    # must end at the active holder, not at the now-redirected p3 piece.
    w = work()
    start = valid_registry(passages=[row(w["document_id"], p.anchor)
                                     for p in cut("ii.i", PARAGRAPHS, [2, 4])])
    first = registry.reconcile(start, [document(cut("ii.i", PARAGRAPHS, [2]))],
                               item="a", today=TODAY)
    reg = registry.WorkRegistry(start.works, first.rows, first.redirects, [])
    assert registry.validate(reg) == []
    second = registry.reconcile(reg, [document(cut("ii.i", PARAGRAPHS, []))],
                                item="b", today=TODAY)
    reg = registry.WorkRegistry(start.works, second.rows, second.redirects, [])
    assert second.problems == [] and registry.validate(reg) == []
    assert {r["new_anchor"] for r in second.redirects} == {"ii.i"}


def test_redirect_is_recomputed_when_a_piece_reappears():
    # p5's piece merges into p3's, both merge into the whole unit, then p3's piece
    # reappears holding p3 to p6: p5's redirect must follow it there.
    w = work()
    start = valid_registry(passages=[row(w["document_id"], p.anchor)
                                     for p in cut("ii.i", PARAGRAPHS, [2, 4])])
    reg = start
    for item, bounds in (("a", [2]), ("b", []), ("c", [2])):
        rec = registry.reconcile(reg, [document(cut("ii.i", PARAGRAPHS, bounds))],
                                 item=item, today=TODAY)
        reg = registry.WorkRegistry(start.works, rec.rows, rec.redirects, [])
        assert rec.problems == [] and registry.validate(reg) == [], item
    [p5] = [r for r in reg.redirects if r["old_anchor"] == "ii.i/from-p5"
            and not r.get("closed_by")]
    assert p5["new_anchor"] == "ii.i/from-p3"


def test_piece_created_redirected_and_reappearing_reclaims_its_id():
    w = work()
    start = valid_registry(passages=[row(w["document_id"], "ii.i")])
    created = registry.reconcile(start, [document(cut("ii.i", PARAGRAPHS, [3]))],
                                 item="1.10b", today=TODAY)
    piece_id = next(r["passage_id"] for r in created.rows if r["anchor"] == "ii.i/from-p4")
    reg = registry.WorkRegistry(start.works, created.rows, created.redirects, [])
    redirected = registry.reconcile(reg, [document(cut("ii.i", PARAGRAPHS, [2]))],
                                    item="1.8a", today=TODAY)
    reg = registry.WorkRegistry(start.works, redirected.rows, redirected.redirects, [])
    assert next(r for r in reg.passages if r["passage_id"] == piece_id)["status"] == "redirected"
    assert registry.validate(reg) == []
    reopened = registry.reconcile(reg, [document(cut("ii.i", PARAGRAPHS, [3]))],
                                  item="1.10c", today=TODAY)
    reg = registry.WorkRegistry(start.works, reopened.rows, reopened.redirects, [])
    again = next(r for r in reg.passages if r["anchor"] == "ii.i/from-p4")
    assert (again["passage_id"], again["status"]) == (piece_id, "active")
    closed = next(r for r in reg.redirects if r["old_passage_id"] == piece_id)
    assert (closed["closed_by"], closed["closed_on"]) == ("1.10c", TODAY)
    assert registry.validate(reg) == []
    assert registry.resolve_passage_id(w["document_id"], "ii.i/from-p4", reg) == piece_id
    # The release report ignores the closed redirect, so reusing the anchor is no failure.
    old = [R.OldPassage(piece_id, w["document_id"], COLLECTION, "ii.i/from-p4", "ii", "ref",
                        1, "\n\n".join(PARAGRAPHS[3:]))]
    built = document(cut("ii.i", PARAGRAPHS, [3]))
    open_only = [r for r in reg.redirects if not r.get("closed_by")]
    result = R.remap(old, [built], R.Registry(redirects=open_only),
                     passage_id=lambda d, p: registry.resolve_passage_id(d.id, p.anchor, reg))
    assert result.rows[0].outcome == "same"
    assert not [f for f in result.failures if f.check in ("anchor_reuse", "bad_redirect")]


# --------------------------------------------------------------------------- Summa anchors

_ARTICLE = """<ThML><ThML.body><div1 title="FIRST PART" id="FP">
<div3 title="QUESTION 1" id="FP_Q1"><div4 title="Whether it is so?" id="FP_Q1_A1">
<p id="FP_Q1_A1-p1"><b>Objection 1:</b> It seems that it is not so, for the reason given.</p>
<p id="FP_Q1_A1-p2"><b>{second}:</b> Further, another reason is given for the opposite view.</p>
<p id="FP_Q1_A1-p3"><b>On the contrary,</b> Augustine says that it is so.</p>
<p id="FP_Q1_A1-p4"><b>I answer that,</b> It is so, as the argument shows at some length.</p>
<p id="FP_Q1_A1-p5"><b>Reply to Objection 1:</b> The reason does not follow.</p>
</div4></div3></div1></ThML.body></ThML>"""


def _summa(tmp_path, second):
    path = tmp_path / f"summa-{second.replace(' ', '')}.xml"
    path.write_text(_ARTICLE.format(second=second), encoding="utf-8")
    return summa.build_document(str(path))


def test_summa_anchor_is_source_paragraph_id(tmp_path):
    right = _summa(tmp_path, "Objection 2")
    wrong = _summa(tmp_path, "Reply to Objection 3")      # a wrong bold label (C-04)
    assert [p.anchor for p in right.passages] == [
        "summa/FP_Q1_A1/p1", "summa/FP_Q1_A1/p2", "summa/FP_Q1_A1/p3", "summa/FP_Q1_A1/p4",
        "summa/FP_Q1_A1/p5"]
    assert [p.anchor for p in wrong.passages] == [p.anchor for p in right.passages]
    assert [p.unit_label for p in wrong.passages] != [p.unit_label for p in right.passages]
    assert right.metadata["source_key"] == "summa"


def test_summa_adapter_builds_no_anchor_from_a_label():
    with open(summa.__file__, encoding="utf-8") as f:
        source = f.read()
    assert not re.search(r"anchor\s*=\s*[^\n]*(unit_label|label|a_title)", source)


def test_second_summa_part_in_one_paragraph_takes_2(tmp_path):
    """A part opens inside a paragraph only where R7's corrections file says so
    (`parts`, as in I q.108 a.8); it takes the paragraph's anchor plus `-2`."""
    text = _ARTICLE.format(second="Objection 2").replace(
        '</p>\n<p id="FP_Q1_A1-p3"><b>On the contrary,</b>', " On the contrary,")
    path = tmp_path / "summa-merged.xml"
    path.write_text(text, encoding="utf-8")
    assert len(summa.build_document(str(path)).passages) == 4   # a phrase opens nothing
    parts = [{"opens_with": "Objection 2:", "role": "objection"},
             {"opens_with": "On the contrary,", "role": "sed-contra", "anchor_suffix": "-2"}]
    corrections = {"paragraphs": {"FP_Q1_A1-p2": {"parts": parts}}, "articles": {}}
    anchors = [p.anchor for p in summa.build_document(str(path), corrections).passages]
    assert anchors[1:3] == ["summa/FP_Q1_A1/p2", "summa/FP_Q1_A1/p2-2"]


def test_shipped_registry_counts_every_snapshot_document(shipped):
    index = json.load(open(os.path.join(os.path.dirname(registry.REGISTRY_DIR), "releases",
                                        "snapshots.json"), encoding="utf-8"))
    latest = max(index["snapshots"], key=lambda s: s["date"])
    # The works the snapshot holds: those registered after it are new documents.
    assert latest["tables"]["documents"] == len(
        [w for w in shipped.works if w["frozen_on"] <= latest["date"]])
    redirected = [r for r in shipped.passages if r["status"] == "redirected"]
    assert len(redirected) == len(registry.open_redirects(shipped))
    assert len(shipped.passages) >= latest["tables"]["chunks"]


def test_redirect_rows_must_agree_with_the_passage_registry():
    w = work()
    target = row(w["document_id"], "ii.i")
    old = row(w["document_id"], "ii.x", passage_id="a", status="redirected")
    redirect = {"document_id": w["document_id"], "old_passage_id": "a", "old_anchor": "ii.x",
                "new_passage_id": target["passage_id"], "new_anchor": "ii.i", "kind": "merged",
                "reason": "test", "added_by": "test"}
    assert registry.validate(valid_registry(passages=[target, old], redirects=[redirect])) == []
    for rows, redirects in (
            ([target, {**old, "status": "active"}], [redirect]),             # row not redirected
            ([target, old], [{**redirect, "new_anchor": "ii.ix"}]),          # wrong target anchor
            ([{**target, "status": "retired"}, old], [redirect]),            # target not active
            ([target, old], [redirect, {**redirect, "old_anchor": "ii.y"}])):  # two open
        assert registry.validate(valid_registry(passages=rows, redirects=redirects))


def test_retired_passage_is_matched_to_redirect_targets_by_id():
    # A removal names the live anchor, a redirect the current one; they can differ.
    w = work()
    retired = row(w["document_id"], "ii.i", status="retired", live_anchor="old/chapter-1")
    old = row(w["document_id"], "ii.x", passage_id="a", status="redirected")
    redirect = {"document_id": w["document_id"], "old_passage_id": "a", "old_anchor": "ii.x",
                "new_passage_id": retired["passage_id"], "new_anchor": "ii.i",
                "kind": "merged", "reason": "test", "added_by": "test"}
    entry = removal(anchor="old/chapter-1", passage_id=retired["passage_id"])
    problems = registry.validate(valid_registry(passages=[retired, old], redirects=[redirect],
                                                removals=[entry]))
    assert any("also a redirect target" in p for p in problems)


def test_work_registry_is_independent_copy():
    reg = valid_registry()
    snapshot = copy.deepcopy(reg.passages)
    registry.reconcile(reg, [document([passage("ii.i"), passage("ii.ix", position=1)])],
                       item="test", today=TODAY)
    assert reg.passages == snapshot


def test_a_held_documents_removal_outranks_its_redirects_at_stage():
    """A held document keeps its open redirects for its return (1.3d, ADR 0001); while it
    is held, the stage tombstones every passage it had, a redirected one included."""
    from datetime import datetime, timezone

    import retirements

    w = work()
    old = row(w["document_id"], "ii.x", passage_id="a", status="redirected")
    target = row(w["document_id"], "ii.i")
    redirect = {"document_id": w["document_id"], "old_passage_id": "a", "old_anchor": "ii.x",
                "new_passage_id": target["passage_id"], "new_anchor": "ii.i",
                "kind": "merged", "reason": "test", "added_by": "test"}
    held = removal(scope="document", anchor=None, passage_id=None,
                   reason="awaiting-permission", tombstone="Held.")
    reg = valid_registry(passages=[target, old], redirects=[redirect], removals=[held])
    live = [retirements.LivePassage(pid, w["document_id"], COLLECTION, anchor, "ii", "II",
                                    "ref", n, "A Work", "An Author")
            for n, (pid, anchor) in enumerate((("a", "ii.x"), (target["passage_id"], "ii.i")))]
    out = retirements.compute(live, [retirements.LiveDocument(w["document_id"], COLLECTION,
                                                              "A Work", "An Author")],
                              [], reg, release="r", at=datetime.now(timezone.utc))
    assert out.problems == [] and out.redirects == []
    assert sorted(t["id"] for t in out.tombstones) == sorted(
        ["a", target["passage_id"], w["document_id"]])


def _moved_passage_stage(live_anchor_redirects=()):
    """A passage an earlier publish moved from document A (anchor `a/1`) to B (`b/1`):
    live in B, its registry row in B with the live anchor it had in A."""
    from datetime import datetime, timezone

    import retirements

    a, b = work(source_key="church-fathers/vol.xml#a"), work(source_key="church-fathers/vol.xml#b")
    moved = row(b["document_id"], "b/1", live_anchor="a/1")
    reg = valid_registry(works=[a, b], passages=[moved])
    live = [retirements.LivePassage(moved["passage_id"], b["document_id"], COLLECTION, "b/1",
                                    "ii", "II", "ref", 0, "B", "An Author")]
    staged = [document([passage("b/1", id=moved["passage_id"])], document_id=b["document_id"])]
    out = retirements.compute(live, [retirements.LiveDocument(b["document_id"], COLLECTION,
                                                              "B", "An Author")],
                              staged, reg, release="r", at=datetime.now(timezone.utc),
                              live_anchor_redirects=live_anchor_redirects)
    return a, b, [r for r in out.redirects if r["entity"] == "anchor"]


def test_a_restage_keeps_a_moved_passages_old_document():
    """#439: the publish that moved the passage wrote the redirect from A; a later stage
    reads the passage in B, and must keep A as the old document, not write `a/1` under B."""
    import retirements

    a, b, _ = _moved_passage_stage()
    a, b, redirects = _moved_passage_stage(
        [retirements.LiveAnchorRedirect(a["document_id"], "a/1", b["document_id"])])
    assert [(r["old_document_id"], r["old_anchor"], r["new_document_id"], r["new_anchor"])
            for r in redirects] == [(a["document_id"], "a/1", b["document_id"], "b/1")]


def test_without_a_live_redirect_the_old_document_is_the_live_one():
    """With no live redirect to follow, the old document stays the one the passage is live
    in, as before #439 (the first publish of a move reads the passage in its old document)."""
    _, b, redirects = _moved_passage_stage()
    assert [(r["old_document_id"], r["old_anchor"]) for r in redirects] == [
        (b["document_id"], "a/1")]


def test_every_work_inside_a_document_has_a_title():
    # staging.document_works.title is NOT NULL: an untitled work stops a stage partway
    # (batch 15, 15 Dec 2026: Theodoret's Letter CXXX, whose number line the adapter missed).
    with open(os.path.join(os.path.dirname(registry.__file__), "works.json")) as f:
        entries = json.load(f)
    untitled = [(entry["title"], w["work_key"]) for entry in entries
                for w in entry.get("works") or [] if not w.get("title")]
    assert untitled == []
