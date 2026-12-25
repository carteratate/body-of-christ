"""The collection keys 5.1b.3 renamed, where the publish tools still meet them: a snapshot
filed under either key, a source published in part, and a release staged under old keys."""
from __future__ import annotations

import json


def test_the_live_snapshot_reads_a_publish_under_either_key(tmp_path):
    """A release report reads the live rows a publish covers whichever key they are
    filed under: an old key's rows for a publish of the old key (a release staged
    before 5.1b.3 merged) and of its new key, and only those."""
    import gzip

    from checks.health import SNAPSHOT_FILE, load_snapshot

    rows = [{"id": "p1", "document_id": "unregistered-1", "collection": "medieval", "title": "T",
             "anchor": "a", "position": 0, "content": "x"},
            {"id": "p2", "document_id": "unregistered-2", "collection": "summa", "title": "S",
             "anchor": "a", "position": 0, "content": "y"}]
    with gzip.open(tmp_path / SNAPSHOT_FILE, "wt", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    for published in (("medieval",), ("theologians",)):
        assert {c: [d.id for d in ds] for c, ds in load_snapshot(
            str(tmp_path), None, published=published).items()} == {"medieval": ["unregistered-1"]}
    assert load_snapshot(str(tmp_path), None, published=("papal",)) == {}


def test_a_source_published_in_part_is_checked_whole(monkeypatch):
    """After 5.1b.3 the medieval source feeds `theologians` and Boethius `church-fathers`.
    A release staging one of them has its coverage checks see the other part as built,
    and never a document of a collection it stages, so a dropped one stays missing."""
    import publication
    from model import Document
    from release import staged

    boethius = Document(id=publication.BOETHIUS_DOCUMENT_ID, collection="medieval", title="B")
    anselm = Document(id="anselm", collection="medieval", title="A")
    monkeypatch.setitem(publication.SOURCE_BUILDS, "medieval", lambda: [boethius, anselm])
    assert staged._whole_sources(("church-fathers", "medieval"), ["church-fathers"]) == {
        "medieval": [anselm]}
    assert staged._whole_sources(("medieval",), ["theologians"]) == {"medieval": [boethius]}
    assert staged._whole_sources(("church-fathers", "medieval"),
                                 ["church-fathers", "theologians"]) == {}
    assert staged._whole_sources(("encyclicals",), ["papal"]) == {}
    assert staged._whole_sources(("medieval",), ["medieval"]) == {}


def test_coverage_checks_judge_the_staged_documents_and_build_only_the_rest():
    from model import Document
    from release.report import with_supplement

    staged = Document(id="boethius", collection="medieval", title="Staged copy")
    rebuilt = Document(id="boethius", collection="medieval", title="Rebuilt copy")
    anselm = Document(id="anselm", collection="medieval", title="Proslogium")
    out = with_supplement({"medieval": [staged]}, {"medieval": [rebuilt, anselm]})
    assert [d.title for d in out["medieval"]] == ["Staged copy", "Proslogium"]
    assert with_supplement({"summa": []}, {}) == {"summa": []}


def test_a_release_of_all_old_keys_asks_for_the_all_entry(monkeypatch):
    import publication
    import publish

    asked = []
    monkeypatch.setattr(publication, "publish_lock_guard",
                        lambda step, lock_path=None: lambda c, r: asked.append(c))
    # The ten keys an `all` release staged before 5.1b.3 records (republish-2026-10's),
    # written out: the sources have grown since (5.4's church-law).
    old_all = ["apostolic-exhortations", "bible", "canon-law", "catechism",
               "church-fathers", "councils", "encyclicals", "medieval", "papal-documents",
               "summa"]
    publish.guard_publish("rollback", old_all, "old-all")
    publish.guard_publish("rollback", sorted(publication.SOURCE_BUILDS), "sources-all")
    publish.guard_publish("rollback", sorted(publication.SOURCE_ADAPTERS), "new-all")
    publish.guard_publish("rollback", ["papal"], "one")
    assert asked == ["all", "all", "all", "papal"]
