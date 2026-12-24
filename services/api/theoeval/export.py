"""Export a run's records to Parquet tables, queried locally with DuckDB.

    <run>/tables/manifest.parquet  arms.parquet  attempts.parquet  passages.parquet
                 stage_events.parquet  provider_spans.parquet  judgments.parquet  scores.parquet
                 export.json        what was exported, from which record versions, row counts

The JSONL records stay the source of truth; the tables are derived and replaced whole
(written to a sibling directory, then swapped in), so re-exporting is always safe.

Column types come from each record's schema, so an empty table still has its columns:
text and literals are VARCHAR, ints BIGINT, floats DOUBLE, bools BOOLEAN, datetimes
TIMESTAMPTZ, dollars DECIMAL(38,12) (a per-token price survives). Nested values (dicts, tuples, sub-records) are VARCHAR
holding JSON. ``attempts`` holds each attempt's last record only (``latest_attempts``), the
one every reader uses. ``scores`` holds every ``derived/scores-*.jsonl``.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import types
import typing
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, get_args, get_origin

import duckdb
from pydantic import BaseModel

from theoeval.artifacts import RunDir, latest_attempts, read_jsonl
from theoeval.records import (
    ArmConfig,
    Attempt,
    Case,
    Judgment,
    Manifest,
    Passage,
    ProviderSpan,
    Record,
    Score,
    StageEvent,
)

EXPORT_VERSION = 1
TABLES: dict[str, type[BaseModel]] = {
    "manifest": Manifest,
    "arms": ArmConfig,
    "cases": Case,
    "attempts": Attempt,
    "passages": Passage,
    "stage_events": StageEvent,
    "provider_spans": ProviderSpan,
    "judgments": Judgment,
    "scores": Score,
}


def _duck_type(annotation: Any) -> str:
    origin = get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in get_args(annotation) if a is not type(None)]
        if len(args) == 1:
            return _duck_type(args[0])
        return "VARCHAR" if all(_duck_type(a) == "VARCHAR" for a in args) else "JSON"
    if origin is Literal:
        return "VARCHAR"
    if annotation is str:
        return "VARCHAR"
    if annotation is bool:
        return "BOOLEAN"
    if annotation is int:
        return "BIGINT"
    if annotation is float:
        return "DOUBLE"
    if annotation is datetime:
        return "TIMESTAMPTZ"
    if annotation is Decimal:
        return "DECIMAL(38,12)"
    return "JSON"


def connect() -> duckdb.DuckDBPyConnection:
    """An in-memory DuckDB that never fetches an extension: parquet and json are built in,
    and anything else must fail rather than download."""
    return duckdb.connect(config={"autoinstall_known_extensions": False, "autoload_known_extensions": False})


def sql_path(path: Path) -> str:
    """A path as a SQL string literal (COPY and read_parquet take no bound parameters)."""
    return "'" + str(path).replace("'", "''") + "'"


def columns(model: type[BaseModel]) -> dict[str, str]:
    """Column name -> DuckDB type; ``JSON`` columns are stored as VARCHAR holding JSON."""
    return {name: _duck_type(f.annotation) for name, f in model.model_fields.items()}


def _row(record: BaseModel, cols: dict[str, str]) -> dict[str, Any]:
    raw = record.model_dump(mode="json")
    return {k: (json.dumps(v) if cols[k] == "JSON" and v is not None else v) for k, v in raw.items()}


def _write_table(con: duckdb.DuckDBPyConnection, name: str, model: type[BaseModel], rows: list[BaseModel],
                 out: Path, scratch: Path) -> None:
    cols = columns(model)
    sql_cols = {k: ("VARCHAR" if t == "JSON" else t) for k, t in cols.items()}
    con.execute(f"CREATE TABLE {name} ({', '.join(f'{k} {t}' for k, t in sql_cols.items())})")
    if rows:
        src = scratch / f"{name}.jsonl"
        src.write_text("".join(json.dumps(_row(r, cols)) + "\n" for r in rows), "utf-8")
        spec = "{" + ", ".join(f"'{k}': '{t}'" for k, t in sql_cols.items()) + "}"
        con.execute(f"INSERT INTO {name} SELECT * FROM read_json(?, format='newline_delimited', columns={spec})",
                    [str(src)])
    con.execute(f"COPY {name} TO {sql_path(out / (name + '.parquet'))} (FORMAT parquet)")


def export_run(rd: RunDir) -> Path:
    manifest = rd.manifest()
    tables: dict[str, list[BaseModel]] = {
        "manifest": [manifest],
        "arms": list(manifest.arms),
        "cases": list(rd.iter(Case)),
        "attempts": latest_attempts(rd.iter(Attempt)),
        "passages": list(rd.iter(Passage)),
        "stage_events": list(rd.iter(StageEvent)),
        "provider_spans": list(rd.iter(ProviderSpan)),
        "judgments": list(rd.iter(Judgment)),
        "scores": [s for p in sorted((rd.path / "derived").glob("scores-*.jsonl")) for s in read_jsonl(p, Score).records],
    }
    final = rd.path / "tables"
    _sweep(rd.path)
    staging = Path(tempfile.mkdtemp(dir=rd.path, prefix=".tables.new."))
    try:
        with tempfile.TemporaryDirectory() as scratch:
            con = connect()
            try:
                for name, model in TABLES.items():
                    _write_table(con, name, model, tables[name], staging, Path(scratch))
            finally:
                con.close()
        meta = {
            "export_version": EXPORT_VERSION,
            "run_id": manifest.run_id,
            "exported_at": datetime.now(UTC).isoformat(),
            "record_versions": {n: m.VERSION for n, m in TABLES.items() if issubclass(m, Record)},
            "rows": {n: len(r) for n, r in tables.items()},
        }
        (staging / "export.json").write_text(json.dumps(meta, indent=2) + "\n", "utf-8")
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    _swap(staging, final)
    return final


def _swap(staging: Path, final: Path) -> None:
    """Put ``staging`` in place of ``final``. Two renames: if the second fails the previous
    export is renamed back, so ``tables/`` is never left missing. Readers may see a 404 for
    the instant between the renames; the dashboard's next request finds the new tables."""
    old = None
    if final.exists():
        old = final.with_name(f".tables.old.{datetime.now(UTC).strftime('%Y%m%d%H%M%S%f')}")
        final.rename(old)
    try:
        staging.rename(final)
    except BaseException:
        if old is not None:
            old.rename(final)
        shutil.rmtree(staging, ignore_errors=True)
        raise
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)


def _sweep(run: Path) -> None:
    """Remove what an export killed mid-way left behind; restore tables/ if a swap died
    between its renames."""
    final = run / "tables"
    olds = sorted(run.glob(".tables.old.*"))
    if not final.exists() and olds:
        olds.pop().rename(final)
    for p in [*olds, *run.glob(".tables.new.*")]:
        shutil.rmtree(p, ignore_errors=True)
