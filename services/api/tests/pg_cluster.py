"""A throwaway local PostgreSQL cluster for tests that must run real SQL.

Skips the calling test when initdb/pg_ctl/psql are unavailable or when running as
root, so the suite still passes on machines without a local PostgreSQL install. CI sets
REQUIRE_LOCAL_POSTGRES, which turns those skips into failures.
"""

import atexit
import contextlib
import functools
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import asyncpg
import pytest

from app.db import _init_connection

MIGRATIONS = Path(__file__).parents[3] / "supabase/migrations"

# The corpus tables as production has them, reduced to the columns the reader and the
# outline migrations touch (0004, 0008, 0013), a table that references documents the
# way reading_progress does (0027), and the Supabase roles the migrations revoke from.
# `content` defaults to '' only so structural fixtures can omit it.
CORPUS_SCHEMA = """
    CREATE ROLE anon NOLOGIN;
    CREATE ROLE authenticated NOLOGIN;
    CREATE TABLE documents (
        id uuid PRIMARY KEY,
        collection text NOT NULL,
        title text NOT NULL,
        author text,
        year int,
        translation text,
        metadata jsonb
    );
    CREATE TABLE chunks (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        content text NOT NULL DEFAULT '',
        position int NOT NULL,
        reference text,
        anchor text,
        chapter_key text,
        chapter_label text,
        unit_label text,
        annotation jsonb,
        UNIQUE (document_id, position)
    );
    CREATE TABLE reading_progress (
        user_id uuid NOT NULL,
        document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        chapter_key text NOT NULL,
        PRIMARY KEY (user_id, document_id)
    );
"""


def _run(args: list[str]) -> None:
    result = subprocess.run(args, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


@dataclass(frozen=True)
class Cluster:
    socket: Path

    def psql_args(self) -> list[str]:
        return ["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1",
                "-U", "postgres", "-h", str(self.socket), "-d", "postgres"]

    def sql(self, source: str) -> list[list[str]]:
        """Run SQL; return the last statement's rows as lists of strings."""
        result = subprocess.run(
            [*self.psql_args(), "-A", "-t", "-F", "|"],
            input=source, capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stderr
        return [line.split("|") for line in result.stdout.splitlines() if line]

    __call__ = sql

    def migrate(self, *names: str) -> None:
        """Apply migration files, each in its own transaction, as Supabase does."""
        for name in names:
            result = subprocess.run(
                [*self.psql_args(), "--single-transaction"],
                input=(MIGRATIONS / name).read_text(), capture_output=True, text=True,
                timeout=30,
            )
            assert result.returncode == 0, result.stderr


def postgres_unavailable(reason: str) -> None:
    """Skips the test, or fails it where REQUIRE_LOCAL_POSTGRES is set (CI), so a runner
    without PostgreSQL cannot quietly skip the real-SQL tests."""
    if os.environ.get("REQUIRE_LOCAL_POSTGRES"):
        pytest.fail(f"{reason}, and REQUIRE_LOCAL_POSTGRES is set", pytrace=False)
    pytest.skip(reason)


def _short_tmp() -> str:
    # macOS limits Unix socket paths, so pytest's nested temp path is too long.
    return "/private/tmp" if Path("/private/tmp").is_dir() else "/tmp"


@functools.cache
def _initdb_template() -> Path:
    """One initdb per test process; each cluster starts from a copy of it. initdb is
    about 0.6 s and the copy about 0.1 s, and the API suite starts ~270 clusters."""
    directory = Path(tempfile.mkdtemp(prefix="tc-initdb-", dir=_short_tmp()))
    atexit.register(shutil.rmtree, directory, ignore_errors=True)
    data = directory / "data"
    _run(["initdb", "-D", str(data), "-U", "postgres", "-A", "trust", "--no-instructions"])
    return data


@contextlib.contextmanager
def local_cluster(prefix: str) -> Iterator[Cluster]:
    if os.geteuid() == 0:
        postgres_unavailable("initdb cannot run as root")
    if not all(shutil.which(command) for command in ("initdb", "pg_ctl", "psql")):
        postgres_unavailable("local PostgreSQL tools are unavailable")

    with tempfile.TemporaryDirectory(prefix=prefix, dir=_short_tmp()) as directory:
        root = Path(directory)
        data = root / "data"
        socket = root / "socket"
        socket.mkdir()
        shutil.copytree(_initdb_template(), data)  # keeps the 0700 mode PostgreSQL requires
        _run(["pg_ctl", "-D", str(data), "-o",
              f"-c listen_addresses='' -c unix_socket_directories='{socket}' -c fsync=off",
              "-l", str(root / "server.log"), "-w", "start"])
        try:
            yield Cluster(socket=socket)
        finally:
            _run(["pg_ctl", "-D", str(data), "-m", "immediate", "-w", "stop"])


@contextlib.asynccontextmanager
async def pool_on(cluster: Cluster, *modules: str, max_size: int = 3):
    """An asyncpg pool on `cluster`, set up as the API's own, which `get_pool` returns in
    each of `modules`."""
    pool = await asyncpg.create_pool(
        host=str(cluster.socket), user="postgres", database="postgres",
        min_size=1, max_size=max_size, statement_cache_size=0, init=_init_connection,
    )
    try:
        with contextlib.ExitStack() as stack:
            for module in modules:
                stack.enter_context(patch(f"{module}.get_pool", return_value=pool))
            yield pool
    finally:
        await pool.close()
