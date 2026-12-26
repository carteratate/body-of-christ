"""The run-directory layout: where a run's records live and how they are written.

    $THEOEVAL_HOME/runs/<run_id>/       (default ~/.local/share/theoeval; never inside Git)
        manifest.json                   written once, atomically
        attempts.jsonl                  append-only
        passages.jsonl                  append-only
        stage_events.jsonl              append-only
        provider_spans.jsonl            append-only
        judgments.jsonl                 append-only
        derived/<name>.jsonl            recomputable (scores per profile); replaced atomically
        derived/frozen_pool.json        the frozen pool the stored scores used (theoeval score)
        tables/                         reserved for Parquet exports (DuckDB), step 1

Append-only files get one validated record per line, flushed and fsynced, so a crash loses
at most the line being written. The reader skips a final line with no newline and reports
it as torn; the next append cuts it off before writing. A bad line anywhere else is
corruption and raises. Records are validated on write and on read,
so a file never holds something the schema refuses.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import ValidationError

from theoeval.records import (
    SchemaVersionError,
    Attempt,
    Case,
    Judgment,
    Manifest,
    Passage,
    ProviderSpan,
    Record,
    StageEvent,
)

R = TypeVar("R", bound=Record)

APPEND_ONLY: dict[type[Record], str] = {
    Case: "cases.jsonl",  # the cases the run searched, as it read them (step 2D)
    Attempt: "attempts.jsonl",
    Passage: "passages.jsonl",
    StageEvent: "stage_events.jsonl",
    ProviderSpan: "provider_spans.jsonl",
    Judgment: "judgments.jsonl",
}


class ArtifactError(RuntimeError):
    pass


def register_append_only(kind: type[Record], filename: str) -> None:
    """Let a workstream's own record type live in a run directory (the judge queue's jobs
    and events). The file name must be new, flat and ``.jsonl``."""
    if "/" in filename or not filename.endswith(".jsonl"):
        raise ArtifactError(f"bad append-only file name {filename!r}")
    taken = {v: k for k, v in APPEND_ONLY.items()}
    if taken.get(filename, kind) is not kind:
        raise ArtifactError(f"{filename} already holds {taken[filename].__name__}")
    APPEND_ONLY[kind] = filename


_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")


def check_version(raw: object, kind: type[Record]) -> None:
    """Refuse a stored record from another schema version before validating it, so the
    caller gets SchemaVersionError ("needs a migration or a newer reader"), never the
    corruption error a damaged line gets."""
    if not isinstance(raw, dict) or "v" not in raw:
        raise SchemaVersionError(f"stored {kind.KIND} record has no schema version")
    if type(raw["v"]) is not int or raw["v"] != kind.VERSION:
        raise SchemaVersionError(f"{kind.KIND} record has schema version {raw['v']}; this code reads {kind.VERSION}")


def default_home() -> Path:
    env = os.environ.get("THEOEVAL_HOME")
    return Path(env) if env else Path.home() / ".local" / "share" / "theoeval"


def _inside_git(path: Path) -> Path | None:
    for parent in (path, *path.parents):
        if (parent / ".git").exists():
            return parent
    return None


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_jsonl_lines(path: Path, records: Iterable[Record]) -> None:
    """Replace a whole JSONL file atomically (derived outputs, fixture files)."""
    atomic_write_text(path, "".join(r.model_dump_json() + "\n" for r in records))


@dataclass
class ReadResult:
    records: list
    torn_tail: bool = False


def read_jsonl(path: Path, kind: type[R]) -> ReadResult:
    """Read and validate a JSONL file of ``kind``; tolerate only a torn final line."""
    if not path.exists():
        return ReadResult([])
    raw = path.read_text(encoding="utf-8")
    lines = raw.split("\n")
    complete_tail = raw.endswith("\n") or raw == ""
    out: list[R] = []
    torn = False
    for i, line in enumerate(lines):
        last = i == len(lines) - 1
        if not line:
            if last:
                continue  # the empty segment after the final newline
            raise ArtifactError(f"{path}:{i + 1}: blank line; append never writes one")
        if last and not complete_tail:
            # No newline: the write never finished, even if what is there parses. The next
            # append cuts it (_drop_torn_tail), so reading it would report a record that
            # later disappears.
            torn = True
            break
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as e:
            raise ArtifactError(f"{path}:{i + 1}: {e}") from e
        check_version(raw, kind)
        try:
            out.append(kind.model_validate(raw, context={"stored": True}))
        except ValidationError as e:
            raise ArtifactError(f"{path}:{i + 1}: {e}") from e
    return ReadResult(out, torn)


def _drop_torn_tail(f) -> None:
    """Cut a file back to its last newline, removing a line a crash left half-written.

    Without this the next append would glue a whole record onto the fragment, and the
    joined line, no longer last, would make every later read fail. A complete record that
    lost only its newline is cut too: the reader skips a torn tail, so it was never read.
    """
    f.seek(0, os.SEEK_END)
    size = f.tell()
    if size == 0:
        return
    pos, chunk = size, 4096
    while pos > 0:
        start = max(0, pos - chunk)
        f.seek(start)
        block = f.read(pos - start)
        i = block.rfind(b"\n")
        if i != -1:
            end = start + i + 1
            break
        pos = start
    else:
        end = 0
    if end != size:
        f.truncate(end)
    f.seek(0, os.SEEK_END)


def latest_attempts(attempts: Iterable[Attempt]) -> list[Attempt]:
    """The last record of each attempt, in first-seen order. An attempt is appended when it
    starts ("running", with any reservation) and again when it ends; scoring, reliability
    and spend all read only its last record."""
    last: dict[str, Attempt] = {}
    for a in attempts:
        last[a.attempt_id] = a
    return list(last.values())


def safe_home(home: Path | None, what: str) -> Path:
    """The evaluation home, refused when it is inside a Git checkout. ``what`` starts the
    message, e.g. "runs stay"."""
    root = (home or default_home()).resolve()
    repo = _inside_git(root)
    if repo is not None:
        raise ArtifactError(f"{what} outside Git; {root} is inside {repo}")
    return root


def git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).parent).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


@dataclass
class RunDir:
    """One run's directory. Create it with :meth:`create`, reopen it with :meth:`open`."""

    path: Path

    @staticmethod
    def _root(home: Path | None, run_id: str) -> Path:
        if not _RUN_ID.match(run_id):
            raise ArtifactError(f"bad run id {run_id!r}")
        return safe_home(home, "runs stay")

    @classmethod
    def create(cls, manifest: Manifest, home: Path | None = None) -> RunDir:
        path = cls._root(home, manifest.run_id) / "runs" / manifest.run_id
        if path.exists():
            raise ArtifactError(f"run {manifest.run_id} already exists; runs are immutable")
        path.mkdir(parents=True)
        atomic_write_text(path / "manifest.json", manifest.model_dump_json(indent=2) + "\n")
        return cls(path)

    @classmethod
    def open(cls, run_id: str, home: Path | None = None) -> RunDir:
        path = cls._root(home, run_id) / "runs" / run_id
        if not (path / "manifest.json").exists():
            raise ArtifactError(f"no run {run_id} under {path.parent}")
        return cls(path)

    def manifest(self) -> Manifest:
        raw = json.loads((self.path / "manifest.json").read_text("utf-8"))
        check_version(raw, Manifest)
        return Manifest.model_validate(raw, context={"stored": True})

    def append(self, record: Record) -> None:
        self.append_all([record])

    def append_all(self, records: Sequence[Record]) -> None:
        """Append records of one kind with one flush: thousands at once stay quick."""
        if not records:
            return
        kinds = {type(r) for r in records}
        name = APPEND_ONLY.get(type(records[0]))
        if name is None or len(kinds) != 1:
            raise ArtifactError(f"{'/'.join(k.__name__ for k in kinds)} is not an append-only record kind")
        line = "".join(type(r).model_validate(r.model_dump()).model_dump_json() + "\n" for r in records).encode("utf-8")
        path = self.path / name
        with open(path, "a+b") as f:
            # Concurrent workers append to one file; cutting a torn tail must not race a
            # whole record another process is writing.
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                _drop_torn_tail(f)
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)

    def read(self, kind: type[R]) -> ReadResult:
        name = APPEND_ONLY.get(kind)
        if name is None:
            raise ArtifactError(f"{kind.__name__} is not an append-only record")
        return read_jsonl(self.path / name, kind)

    def iter(self, kind: type[R]) -> Iterator[R]:
        yield from self.read(kind).records

    def write_derived(self, name: str, records: Iterable[Record]) -> None:
        if "/" in name or name.startswith("."):
            raise ArtifactError(f"bad derived name {name!r}")
        write_jsonl_lines(self.path / "derived" / f"{name}.jsonl", records)
