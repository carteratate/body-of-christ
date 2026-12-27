"""scripts/npnf110_split_registry.py, on a small registry written to a temporary folder."""
import os
import sys
from dataclasses import replace
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import pytest

import identity
import npnf110_split_registry as split
import registry
from identity import PIECE_MARK

DOC = split.DOCUMENT_ID
OLD = [f"iii.LII{PIECE_MARK}p{n}" for n in (1, 76)]


def _passage(chapter, locator, label):
    return SimpleNamespace(anchor=f"{chapter}{PIECE_MARK}{locator}", chapter_key=chapter,
                           chapter_label=label, source_units=((locator, "text"),))


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Two live passages of Homily LII; the build now holds the second's text under LIII."""
    current = registry.current()
    other = dict(current.redirects[0], added_by="other")
    reg = replace(current, works=[w for w in current.works if w["document_id"] == DOC],
                  passages=[{"document_id": DOC, "passage_id": identity.passage_id(DOC, a),
                             "anchor": a, "status": "active"} for a in OLD],
                  redirects=[other])
    folder = tmp_path / "registry"
    folder.mkdir()
    written = []

    def write(r):
        written.append(r)
        registry.write_registry(r, str(folder))

    # Not CCEL's paragraph numbers: `_holder` looks for the old locator in the built units.
    doc = SimpleNamespace(passages=[
        _passage("iii.LII", "p1", "Homily LII · Matthew XV"),
        _passage("iii.homily-LIII", "p76", "Homily LIII · Matthew XV")])
    monkeypatch.setattr(split, "build", lambda: doc)
    state = SimpleNamespace(reg=reg, written=written, folder=folder)
    monkeypatch.setattr(split, "registry", SimpleNamespace(
        current=lambda: state.reg, write_registry=write, WorkRegistry=registry.WorkRegistry))
    return state


def test_a_second_run_changes_nothing(world):
    assert split.main([]) == 0
    [first] = world.written
    assert [r["status"] for r in first.passages] == ["active", "redirected"]
    assert [r["old_anchor"] for r in first.redirects if r["added_by"] == split.ITEM] == [OLD[1]]
    files = {p: p.read_bytes() for p in world.folder.rglob("*") if p.is_file()}

    world.reg = first
    rows, redirects = split.plan(first, split.build())
    assert (rows, redirects) == (first.passages, first.redirects)
    assert split.main([]) == 0
    assert world.written == [first]
    assert {p: p.read_bytes() for p in world.folder.rglob("*") if p.is_file()} == files


def test_the_tracked_registry_is_left_as_it_is():
    """The live registry's 26 redirects survive a rerun, whatever the build holds."""
    reg = registry.current()
    rows, redirects = split.plan(reg, SimpleNamespace(
        passages=[SimpleNamespace(anchor=r["anchor"]) for r in reg.passages
                  if r["document_id"] == DOC and r["status"] == "active"]))
    assert rows == reg.passages and redirects == reg.redirects
