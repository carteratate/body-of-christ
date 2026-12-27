import dataclasses

import pytest
from pipeline import (
    resolve_stages, validate_dependencies, estimate_enrich_cost,
    execution_plan, PipelineError,
)


def test_resolve_all_is_dependency_ordered():
    order = resolve_stages(["all"])
    assert order.index("parse") < order.index("enrich") < order.index("embed")
    assert "reader" not in order


def test_reader_stage_is_retired_and_points_at_publish_py():
    """It cleared and rewrote a live collection (2.2w, D2)."""
    with pytest.raises(PipelineError, match="publish.py stage"):
        resolve_stages(["reader"])


def test_resolve_unknown_stage_raises():
    with pytest.raises(PipelineError):
        resolve_stages(["frobnicate"])


def test_estimate_enrich_cost_uses_constants():
    est = estimate_enrich_cost(1000)
    assert est["usd"] > 0
    assert est["input_tokens"] > 0 and est["output_tokens"] > 0


class _CacheNoEnrich:
    def get_collection_status(self, c): return None


def test_validate_embed_before_enrich_raises(tmp_path):
    with pytest.raises(PipelineError):
        validate_dependencies("bible", "embed", _CacheNoEnrich())


def test_execution_plan_only_expands_requested_stages():
    plan = execution_plan(["enrich", "embed"], ["bible", "summa"])
    assert plan == [("enrich", "bible"), ("embed", "bible"),
                    ("enrich", "summa"), ("embed", "summa")]


def _lock_remote(monkeypatch):
    """Remote targets, an empty lock whatever the shipped file holds, and no network."""
    import asyncpg
    import publish_lock
    import writers.qdrant

    monkeypatch.setattr(publish_lock, "settings_targets", lambda: publish_lock.WriteTargets(
        "postgresql://u:p@db.example.supabase.co/postgres", "https://q.example.qdrant.io"))
    monkeypatch.setattr(publish_lock, "load_lock",
                        lambda path=None: publish_lock.PublishLock(reason="test", entries=()))

    def no_network(*args, **kwargs):
        raise AssertionError("the lock must refuse before any network call")

    monkeypatch.setattr(asyncpg, "create_pool", no_network)
    monkeypatch.setattr(writers.qdrant, "get_client", no_network)


def _main_exit(argv):
    from pipeline import main

    with pytest.raises(SystemExit) as raised:
        main(argv)
    return raised.value.code


def test_enrich_stage_is_refused_while_locked(monkeypatch, capsys):
    _lock_remote(monkeypatch)
    assert _main_exit(["--stage", "enrich", "--collection", "medieval", "--yes",
                       "--release", "test-release-never-approved"]) == 2
    assert "locked" in capsys.readouterr().err


def test_embed_stage_is_refused_while_locked(monkeypatch, capsys):
    _lock_remote(monkeypatch)
    assert _main_exit(["--stage", "embed", "--collection", "medieval"]) == 2
    assert "locked" in capsys.readouterr().err


def test_embed_stage_needs_the_write_collection(monkeypatch):
    import argparse
    from dataclasses import replace
    import publish_lock
    import writers.qdrant as qd
    from pipeline import _guard_live_writes

    monkeypatch.setattr(publish_lock, "settings_targets", lambda: publish_lock.WriteTargets(
        "postgresql://u@127.0.0.1/postgres", "http://127.0.0.1:1"))
    monkeypatch.setattr(qd, "settings", replace(qd.settings, QDRANT_WRITE_COLLECTION=None))
    args = argparse.Namespace(sample=None, collection="medieval", release=None)
    with pytest.raises(SystemExit, match="QDRANT_WRITE_COLLECTION"):
        _guard_live_writes(args, ["embed"])
    _guard_live_writes(args, ["enrich"])


def test_sample_enrich_writes_only_samples_and_needs_no_entry(monkeypatch):
    import argparse
    from pipeline import _guard_live_writes

    _lock_remote(monkeypatch)
    args = argparse.Namespace(sample=3, collection="medieval", release=None)
    _guard_live_writes(args, ["enrich"])


def _health_stubs(monkeypatch, bad: set[str]):
    """Two collections whose build is clean unless named in `bad`, no lock, and
    stage runners that record what they would write."""
    import pipeline
    import stages.parse
    from model import Document, Passage

    def build(collection):
        content = " " if collection in bad else "Clean text of a passage."
        return lambda: [Document(id=f"doc-{collection}", collection=collection, title="T", passages=[
            Passage(content=content, reference="r", anchor="a", chapter_key="c",
                    chapter_label="C", position=0)])]
    writes = []

    async def record(collection, docs, res, **kwargs):
        writes.append(collection)
    monkeypatch.setattr(stages.parse, "BUILDERS",
                        {c: build(c) for c in ("medieval", "summa")})
    monkeypatch.setattr(pipeline, "_guard_live_writes", lambda args, stages: None)
    monkeypatch.setattr(pipeline, "validate_dependencies", lambda *args, **kwargs: None)
    monkeypatch.setattr(pipeline._Resources, "cache", lambda self: None)
    for name in ("_run_embed", "_run_enrich"):
        monkeypatch.setattr(pipeline, name, record)
    return writes


def _run(argv):
    import asyncio
    import pipeline
    asyncio.run(pipeline._main(pipeline._parse_args(argv)))


@pytest.mark.parametrize("stage", ["embed", "enrich"])
def test_publishing_stages_refuse_health_block_violations(monkeypatch, stage):
    """The 0.1b block rules run on parsed documents before an embed or full
    enrich run touches the stores."""
    writes = _health_stubs(monkeypatch, bad={"medieval"})
    argv = ["--stage", stage, "--collection", "medieval"] + (["--yes"] * (stage == "enrich"))
    with pytest.raises(ValueError, match="REFUSING: 1 health block-rule violations"):
        _run(argv)
    assert writes == []


def test_collection_all_checks_every_collection_before_any_write(monkeypatch):
    writes = _health_stubs(monkeypatch, bad={"summa"})
    with pytest.raises(ValueError, match="REFUSING: .* in 'summa'"):
        _run(["--stage", "embed", "--collection", "all"])
    assert writes == []
    writes = _health_stubs(monkeypatch, bad=set())
    _run(["--stage", "embed", "--collection", "all"])
    assert writes == ["medieval", "summa"]


def test_dry_run_of_a_publishing_stage_runs_the_health_rules(monkeypatch):
    _health_stubs(monkeypatch, bad={"medieval"})
    with pytest.raises(ValueError, match="REFUSING"):
        _run(["--stage", "embed", "--collection", "medieval", "--dry-run"])
    _run(["--stage", "embed", "--collection", "summa", "--dry-run"])


def test_health_refusal_exits_2_with_a_message(monkeypatch, capsys):
    _health_stubs(monkeypatch, bad={"medieval"})
    assert _main_exit(["--stage", "embed", "--collection", "medieval"]) == 2
    assert "pipeline: REFUSING: 1 health" in capsys.readouterr().err


def test_declining_the_cost_stops_the_whole_run(monkeypatch, capsys):
    """Answering N must not reach the next collection's prompt or a later stage."""
    import pipeline

    run_enrich = pipeline._run_enrich
    writes = _health_stubs(monkeypatch, bad=set())
    monkeypatch.setattr(pipeline, "_run_enrich", run_enrich)
    monkeypatch.setattr(pipeline, "settings", dataclasses.replace(
        pipeline.settings, ANTHROPIC_API_KEY="k"))
    asked = []

    def answer(prompt):
        asked.append(prompt)
        return "n"
    monkeypatch.setattr("builtins.input", answer)
    assert _main_exit(["--stages", "enrich,embed", "--collection", "all"]) == 1
    assert len(asked) == 1 and writes == []
    printed = capsys.readouterr()
    assert "enrich medieval: 1 chunks in 1 documents" in printed.out
    assert "the run stops here" in printed.err


def test_dry_run_estimates_every_collection(monkeypatch, capsys):
    _health_stubs(monkeypatch, bad=set())
    _run(["--stage", "enrich", "--collection", "all", "--dry-run"])
    out = capsys.readouterr().out
    assert "enrich medieval: 1 chunks" in out and "enrich summa: 1 chunks" in out


def test_pipeline_covers_the_collections_a_publish_writes():
    import publication
    from stages.parse import BUILDERS

    assert BUILDERS is publication.SOURCE_ADAPTERS
    assert {"papal", "church-law", "roman-curia", "theologians"} <= set(BUILDERS)


def test_failed_passages_are_reported_and_the_run_exits_1(monkeypatch, capsys):
    import pipeline
    import stages.enrich
    import stages.enrich_io
    from enrichment.client import Usage

    run_enrich = pipeline._run_enrich
    _health_stubs(monkeypatch, bad=set())
    monkeypatch.setattr(pipeline, "_run_enrich", run_enrich)
    monkeypatch.setattr(pipeline, "settings", dataclasses.replace(
        pipeline.settings, ANTHROPIC_API_KEY="k"))
    ran = []

    async def enrich(docs, collection, deps, **kwargs):
        ran.append(collection)
        failed = [("id-1", "On Loving God, I")] if collection == "medieval" else []
        return stages.enrich.EnrichStats(processed=1, from_cache=0, usage=Usage(0, 0),
                                         failed=failed)

    async def pool(self):
        return None
    monkeypatch.setattr(stages.enrich, "enrich_collection", enrich)
    monkeypatch.setattr(stages.enrich_io, "make_annotation_writer", lambda pool: None)
    monkeypatch.setattr(pipeline._Resources, "pool", pool)
    monkeypatch.setattr("enrichment.backup.Backup", lambda path: None)
    assert _main_exit(["--stage", "enrich", "--collection", "all", "--yes"]) == 1
    printed = capsys.readouterr()
    assert ran == ["medieval", "summa"]             # one bad passage does not stop the rest
    assert "enrich medieval: 1 failed" in printed.out and "On Loving God, I" in printed.out
    assert "medieval" in printed.err and "summa" not in printed.err


@pytest.mark.parametrize("sample", ["-1", "0"])
def test_a_sample_must_be_positive(sample):
    """-1 took every passage but the last, with no cost prompt. Parsing only: nothing runs."""
    from pipeline import _parse_args

    with pytest.raises(SystemExit):
        _parse_args([f"--sample={sample}"])
    assert _parse_args(["--sample=3"]).sample == 3
