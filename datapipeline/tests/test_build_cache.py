"""The on-disk build cache (`build_cache`): its key follows the sources, the adapter and
the code it imports, and the data files, and nothing else; the switch turns it off."""
import importlib
import os
import sys
import textwrap
import time

import pytest

import build_cache


@pytest.fixture()
def world(tmp_path, monkeypatch):
    """A datapipeline of its own: an adapter package, a helper, a data file, two source
    directories, and an empty cache."""
    root = tmp_path / "dp"
    (root / "fakeingest").mkdir(parents=True)
    (root / "fakeingest" / "__init__.py").write_text("")
    (root / "fakehelper.py").write_text("def shout(s):\n    return s.upper()\n")
    (root / "fakeingest" / "adapter.py").write_text(textwrap.dedent("""\
        import os
        from fakehelper import shout

        SOURCES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources")
        CALLS = []

        def build_documents(name="alpha"):
            CALLS.append(name)
            folder = os.path.join(SOURCES, name)
            return [shout(open(os.path.join(folder, f)).read()) for f in sorted(os.listdir(folder))]
        """))
    (root / "table.json").write_text("{}")
    for name in ("alpha", "beta"):
        (root / "sources" / name).mkdir(parents=True)
        (root / "sources" / name / "a.txt").write_text(f"{name} text")
    monkeypatch.setattr(build_cache, "DATAPIPELINE", root)
    monkeypatch.setattr(build_cache, "SOURCES", root / "sources")
    # The world's files were written a moment ago; real sources are older than a build.
    monkeypatch.setattr(build_cache, "_CLOCK_SLACK_NS", 0)
    # The fake modules were written before "this process" started importing them.
    monkeypatch.setattr(build_cache, "_PROCESS_START_NS", time.time_ns())
    # Its own data baseline, so reset_memos() leaves this worker's real one alone.
    monkeypatch.setattr(build_cache, "_loaded_data", {})
    monkeypatch.setattr(build_cache, "_data_moved_under", set())
    monkeypatch.setenv(build_cache.DIR_ENV, str(tmp_path / "cache"))
    monkeypatch.delenv(build_cache.DISABLE_ENV, raising=False)
    monkeypatch.syspath_prepend(str(root))
    for name in ("fakeingest.adapter", "fakeingest", "fakehelper"):
        sys.modules.pop(name, None)
    build_cache.reset_memos()
    yield root
    for name in ("fakeingest.adapter", "fakeingest", "fakehelper"):
        sys.modules.pop(name, None)
    build_cache.reset_memos()


def _adapter():
    return importlib.import_module("fakeingest.adapter")


def _key(fn, *args):
    build_cache.reset_memos()
    return build_cache.key(fn, *args)


def test_a_second_call_is_read_from_the_cache(world):
    adapter = _adapter()
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert adapter.CALLS == ["alpha"]


def test_the_key_changes_when_a_source_file_changes(world):
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)  # records that it reads sources/alpha
    before = _key(adapter.build_documents)
    (world / "sources" / "alpha" / "a.txt").write_text("alpha changed")
    assert _key(adapter.build_documents) != before
    build_cache.reset_memos()
    assert build_cache.cached(adapter.build_documents) == ["ALPHA CHANGED"]
    assert adapter.CALLS == ["alpha", "alpha"]


def test_a_new_source_file_changes_the_key(world):
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    before = _key(adapter.build_documents)
    (world / "sources" / "alpha" / "b.txt").write_text("more")
    assert _key(adapter.build_documents) != before


def test_another_collections_sources_leave_the_key_alone(world):
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    before = _key(adapter.build_documents)
    (world / "sources" / "beta" / "a.txt").write_text("beta changed")
    assert _key(adapter.build_documents) == before
    build_cache.reset_memos()
    build_cache.cached(adapter.build_documents)
    assert adapter.CALLS == ["alpha"]


def test_the_key_changes_when_the_adapter_changes(world):
    adapter = _adapter()
    before = _key(adapter.build_documents)
    path = world / "fakeingest" / "adapter.py"
    path.write_text(path.read_text() + "\n# a change\n")
    assert _key(adapter.build_documents) != before


def test_the_key_changes_when_code_the_adapter_imports_changes(world):
    adapter = _adapter()
    before = _key(adapter.build_documents)
    (world / "fakehelper.py").write_text("def shout(s):\n    return s.upper() + '!'\n")
    assert _key(adapter.build_documents) != before


def test_the_key_changes_when_a_data_file_changes(world):
    adapter = _adapter()
    before = _key(adapter.build_documents)
    (world / "table.json").write_text('{"a": 1}')
    assert _key(adapter.build_documents) != before


def test_the_arguments_are_part_of_the_key(world):
    adapter = _adapter()
    assert build_cache.cached(adapter.build_documents, "beta") == ["BETA TEXT"]
    assert build_cache.cached(adapter.build_documents, "alpha") == ["ALPHA TEXT"]
    assert _key(adapter.build_documents, "beta") != _key(adapter.build_documents, "alpha")


def test_a_path_argument_is_keyed_by_its_content(world, tmp_path):
    adapter = _adapter()
    fixture = tmp_path / "fixture.xml"
    fixture.write_text("<a/>")
    before = _key(adapter.build_documents, str(fixture))
    fixture.write_text("<b/>")
    assert _key(adapter.build_documents, str(fixture)) != before


def test_the_switch_turns_the_cache_off(world, monkeypatch):
    monkeypatch.setenv(build_cache.DISABLE_ENV, "1")
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    build_cache.cached(adapter.build_documents)
    assert adapter.CALLS == ["alpha", "alpha"]
    assert not os.path.exists(os.environ[build_cache.DIR_ENV])


def test_another_registry_is_its_own_entry(world):
    import registry

    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    tracked = _key(adapter.build_documents)
    previous = registry.activate(registry.WorkRegistry([], [], []))
    try:
        other = _key(adapter.build_documents)
        build_cache.cached(adapter.build_documents)
        build_cache.cached(adapter.build_documents)
        registry.current().removals.append({"id": "x"})   # changed in place
        changed = _key(adapter.build_documents)
    finally:
        registry.activate(previous)
    build_cache.cached(adapter.build_documents)
    assert len({tracked, other, changed}) == 3
    assert adapter.CALLS == ["alpha", "alpha"]


def test_a_lambda_cannot_be_keyed(world):
    with pytest.raises(ValueError):
        build_cache.call_identity(lambda: 1, (), {})


def test_a_corrupt_entry_is_rebuilt(world):
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    entries = build_cache.cache_dir() / "entries"
    for p in entries.glob("*.pickle"):
        p.write_bytes(b"not a pickle")
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert adapter.CALLS == ["alpha", "alpha"]


def test_a_build_under_the_editorial_log_runs_afresh(world):
    from ingest import editorial

    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    with editorial.recording():
        build_cache.cached(adapter.build_documents)
    assert adapter.CALLS == ["alpha", "alpha"]


def test_a_source_argument_is_named_by_its_place_in_sources(world, tmp_path, monkeypatch):
    """Worktrees whose sources/ resolve to different places share an entry."""
    adapter = _adapter()
    here = _key(adapter.build_documents, str(world / "sources" / "beta"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "sources").symlink_to(world / "sources")
    monkeypatch.setattr(build_cache, "SOURCES", elsewhere / "sources")
    assert _key(adapter.build_documents, str(elsewhere / "sources" / "beta")) == here


def test_a_source_changed_in_the_same_process_rebuilds(world):
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    (world / "sources" / "alpha" / "a.txt").write_text("alpha changed")
    assert build_cache.cached(adapter.build_documents) == ["ALPHA CHANGED"]
    assert adapter.CALLS == ["alpha", "alpha"]


def test_a_source_written_during_the_build_is_not_stored(world, monkeypatch):
    """The output may predate the write, so filing it under the new digest would be
    stale; nothing is stored and the next call builds again."""
    adapter = _adapter()
    original = adapter.build_documents

    def build_while_revendoring():
        out = original()
        time.sleep(0.05)   # past the file clock's granularity
        (world / "sources" / "alpha" / "a.txt").write_text("alpha re-vendored")
        return out

    build_while_revendoring.__qualname__ = "build_documents"
    build_while_revendoring.__module__ = adapter.__name__
    assert build_cache.cached(build_while_revendoring) == ["ALPHA TEXT"]
    assert not list((build_cache.cache_dir() / "entries").glob("*.pickle"))
    assert build_cache.cached(adapter.build_documents) == ["ALPHA RE-VENDORED"]


def test_a_data_file_changed_under_a_running_process_bypasses_the_cache(world):
    """The process may hold the old data (the registry is loaded once): it builds, and
    stores nothing under the new digest."""
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    (world / "table.json").write_text('{"a": 1}')
    build_cache.cached(adapter.build_documents)
    build_cache.cached(adapter.build_documents)
    assert adapter.CALLS == ["alpha", "alpha", "alpha"]
    assert len(list((build_cache.cache_dir() / "entries").glob("*.pickle"))) == 1


def test_the_bypass_lasts_even_when_the_data_changes_back(world):
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)
    (world / "table.json").write_text('{"a": 1}')
    build_cache.cached(adapter.build_documents)
    (world / "table.json").write_text("{}")
    build_cache.cached(adapter.build_documents)
    assert adapter.CALLS == ["alpha", "alpha", "alpha"]


def test_data_changed_while_waiting_for_the_lock_stores_nothing(world, monkeypatch):
    adapter = _adapter()
    import filelock

    real = filelock.FileLock

    class EditWhileWaiting(real):
        def acquire(self, *args, **kwargs):
            (world / "table.json").write_text('{"edited": true}')
            return super().acquire(*args, **kwargs)

    monkeypatch.setattr(filelock, "FileLock", EditWhileWaiting)
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert not list((build_cache.cache_dir() / "entries").glob("*.pickle"))


def test_a_function_outside_datapipeline_builds_uncached(world, tmp_path, monkeypatch):
    """No module file to hash means no key: the call builds, and nothing is stored."""
    (tmp_path / "elsewhere_mod.py").write_text("CALLS = []\ndef build():\n    CALLS.append(1)\n    return 1\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    mod = importlib.import_module("elsewhere_mod")
    try:
        build_cache.cached(mod.build)
        build_cache.cached(mod.build)
    finally:
        sys.modules.pop("elsewhere_mod", None)
    assert mod.CALLS == [1, 1]


def test_a_test_module_imported_under_another_name_is_hashed_from_its_file(world):
    adapter = _adapter()
    sys.modules["dp.fakeingest.adapter"] = adapter     # as pytest's rootdir naming would
    try:
        adapter.build_documents.__module__ = "dp.fakeingest.adapter"
        assert build_cache._code_module(adapter.build_documents) == "fakeingest.adapter"
    finally:
        adapter.build_documents.__module__ = "fakeingest.adapter"
        del sys.modules["dp.fakeingest.adapter"]


def test_an_unwritable_cache_still_builds(world, monkeypatch, tmp_path):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("")
    monkeypatch.setenv(build_cache.DIR_ENV, str(blocker / "cache"))
    adapter = _adapter()
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert adapter.CALLS == ["alpha", "alpha"]



def test_note_loaded_data_takes_a_baseline_only_when_the_cache_is_on(world, monkeypatch):
    build_cache.note_loaded_data()
    assert str(world) in build_cache._loaded_data
    build_cache._loaded_data.clear()
    monkeypatch.setenv(build_cache.DISABLE_ENV, "1")
    build_cache.note_loaded_data()
    assert build_cache._loaded_data == {}


def test_an_adapter_edited_after_the_process_started_builds_uncached(world):
    """The process may run the version it imported while the file hashes to the new one."""
    adapter = _adapter()
    path = world / "fakeingest" / "adapter.py"
    time.sleep(0.05)   # past the file clock's granularity
    path.write_text(path.read_text() + "\n# edited mid-run\n")
    build_cache.reset_memos()
    build_cache.cached(adapter.build_documents)
    build_cache.cached(adapter.build_documents)
    assert adapter.CALLS == ["alpha", "alpha"]
    assert not list((build_cache.cache_dir() / "entries").glob("*.pickle"))


def test_a_content_argument_is_keyed_by_its_contents_and_passed_unwrapped(world):
    adapter = _adapter()
    assert build_cache.cached(adapter.build_documents, build_cache.Content("beta")) == ["BETA TEXT"]
    assert _key(adapter.build_documents, build_cache.Content("beta")) \
        != _key(adapter.build_documents, build_cache.Content("alpha"))


def test_a_helper_edited_after_its_closure_was_hashed_builds_uncached(world):
    """The digest is kept per process; the file times are checked on every call."""
    adapter = _adapter()
    build_cache.cached(adapter.build_documents)              # hashes the closure
    time.sleep(0.05)
    (world / "fakehelper.py").write_text("def shout(s):\n    return s.upper() + '!'\n")
    (world / "sources" / "alpha" / "a.txt").write_text("alpha changed")   # forces a miss
    build_cache.cached(adapter.build_documents)
    assert len(list((build_cache.cache_dir() / "entries").glob("*.pickle"))) == 1


def test_a_disabled_cache_never_pickles_a_content_argument(world, monkeypatch):
    monkeypatch.setenv(build_cache.DISABLE_ENV, "1")

    class Unpicklable:
        def __reduce__(self):
            raise AssertionError("pickled")

    adapter = _adapter()
    content = build_cache.Content(Unpicklable())
    monkeypatch.setattr(adapter, "build_documents", lambda value: "built")
    assert build_cache.cached(adapter.build_documents, content) == "built"


def test_the_builders_own_package_is_part_of_the_key(world):
    adapter = _adapter()
    before = _key(adapter.build_documents)
    (world / "fakeingest" / "__init__.py").write_text("SETTING = 1\n")
    assert _key(adapter.build_documents) != before


def test_an_input_vanishing_while_it_is_hashed_builds_instead(world, monkeypatch):
    adapter = _adapter()

    def vanished(*args, **kwargs):
        raise FileNotFoundError("removed between stat and open")

    monkeypatch.setattr(build_cache._digests, "digest", vanished)
    assert build_cache.cached(adapter.build_documents) == ["ALPHA TEXT"]
    assert adapter.CALLS == ["alpha"]
