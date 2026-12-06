"""An on-disk cache of collection builds, shared by every worktree on a machine.

Building a collection from `sources/` takes seconds to minutes (the Bible about three),
and the test suite builds most of them, often in several modules. `cached(fn, *args)`
returns what `fn(*args)` returns, from a pickle when an identical call was made before
with the same inputs, and stores it otherwise.

**The key.** A call is identified by `fn`'s module and name and its arguments. Its inputs
are hashed into the key:

- the code: every datapipeline module `fn`'s module imports, directly or not (found by
  reading the import statements, lazy imports inside functions included);
- the data: every file in `datapipeline/` that is not Python, a test, a source or a known
  non-input (registry, rights inventory, normalisation tables, OCR texts, the dependency
  lock), so a registry change rebuilds everything;
- the sources: each `sources/<dir>/` the build opened or listed when it was last stored
  (recorded with an audit hook, and kept in an index beside the entries), whole, and any
  path passed as an argument, by content. A change to one collection's sources rebuilds
  only the builds that read it. A source file read by C code (a PDF through pdfium) is
  covered because its directory's manifest or listing is read through Python;
- any other file the build opened outside the Python installation (an OCR text kept
  outside the repository);
- the work registry adapters resolve against: the tracked one (its files are data), or,
  when a test activates another, a digest of that registry's contents;
- the Python version and the cache format.

Code and loaded data are judged as the process holds them: the code digest is taken once
per process (it runs the modules it imported), and once a data file changes under a
running process, its calls build without the cache for the rest of the process (it may
hold the old registry), even if the file changes back.

An entry is stored only if none of its inputs was written while the build ran (a source
re-vendored from another worktree mid-build): its output might predate the write.

The recorded inputs are those of the last build: a build that starts reading a new
source directory does so because its code or data changed, which changes the key.

A call is never cached inside `ingest.editorial.recording()`, whose log a cached result
would leave empty: those builds run afresh.

**Storage.** `~/.cache/theocorpus-builds/` (or `$THEOCORPUS_BUILD_CACHE_DIR`), outside
the repository so worktrees share it. Entries are written to a temporary file and renamed,
under a per-key file lock, so concurrent workers and worktrees build each entry once and
never read a partial one. The cache keeps at most `$THEOCORPUS_BUILD_CACHE_MAX_GB` (10)
and drops the least recently used entries beyond it.

`THEOCORPUS_NO_BUILD_CACHE=1` turns it off: every call builds, nothing is read or written.

Only pure calls belong here: a build whose result depends on monkeypatched state, or
whose side effects a test checks, must call the builder directly.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import pickle
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")

FORMAT = 1
DATAPIPELINE = Path(__file__).resolve().parent
SOURCES = DATAPIPELINE / "sources"

DISABLE_ENV = "THEOCORPUS_NO_BUILD_CACHE"
DIR_ENV = "THEOCORPUS_BUILD_CACHE_DIR"
MAX_GB_ENV = "THEOCORPUS_BUILD_CACHE_MAX_GB"

# Not inputs to a build: tooling, docs, publish bookkeeping, generated output.
_SKIPPED_DIRS = {"sources", "tests", "releases", "samples", "scripts", ".venv", "ocr_work",
                 "__pycache__", ".pytest_cache", ".ruff_cache"}
_SKIPPED_FILES = {"PUBLISH_LOCK.json", "source_lock.json", "pytest.ini", "requirements.txt", ".env",
                  ".gitignore"}
_SKIPPED_SUFFIXES = {".py", ".pyc", ".md", ".db", ".db-journal", ".db-wal", ".db-shm"}
# Source directories that are staging areas, never read by a build.
_SKIPPED_SOURCES = {"_incoming"}


def enabled() -> bool:
    return os.environ.get(DISABLE_ENV, "") not in ("1", "true", "yes")


_active = threading.local()


@contextlib.contextmanager
def active():
    """Within this block `publication.SOURCE_BUILDS` (and every collection build made
    through it) reads and fills the cache. Outside it, as in a publish, it builds."""
    previous = getattr(_active, "on", False)
    _active.on = True
    try:
        yield
    finally:
        _active.on = previous


def is_active() -> bool:
    return getattr(_active, "on", False)


def source_builds(collections: Iterable[str]) -> dict[str, list]:
    """`{c: SOURCE_BUILDS[c]() for c in collections}`, each adapter through the cache."""
    from publication import SOURCE_BUILDS

    with active():
        return {c: SOURCE_BUILDS[c]() for c in collections}


def cache_dir() -> Path:
    configured = os.environ.get(DIR_ENV)
    if configured:
        return Path(configured)
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return Path(base) / "theocorpus-builds"


# --------------------------------------------------------------------------- file digests

_RECENT_NS = 2_000_000_000   # a file written this recently may still be changing
# A file's time comes from a coarser clock than time_ns(): a write just after a build
# starts can carry a stamp up to this much earlier.
_CLOCK_SLACK_NS = 2_000_000_000

class _DigestMemo:
    """sha256 of files, remembered across runs by (size, mtime, ctime, inode).

    Reading the 0.9 GB of sources on every run would cost seconds; a stat costs
    microseconds. A file changed within the last two seconds is never remembered, so a
    rewrite inside one timestamp tick cannot hide behind an old digest."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded: dict[str, dict] = {}
        self._dirty: set[str] = set()

    def _shard(self, path: str) -> str:
        top = os.path.dirname(path)
        return hashlib.sha256(top.encode()).hexdigest()[:16]

    def _table(self, shard: str) -> dict:
        if shard not in self._loaded:
            try:
                with open(cache_dir() / "digests" / f"{shard}.json", encoding="utf-8") as f:
                    self._loaded[shard] = json.load(f)
            except (OSError, ValueError):
                self._loaded[shard] = {}
        return self._loaded[shard]

    def digest(self, path: str, st: os.stat_result | None = None) -> str:
        st = st or os.stat(path)
        stamp = [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino]
        shard = self._shard(path)
        with self._lock:
            row = self._table(shard).get(path)
            if row and row[0] == stamp:
                return row[1]
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        value = h.hexdigest()
        if time.time_ns() - max(st.st_mtime_ns, st.st_ctime_ns) > _RECENT_NS:
            with self._lock:
                self._table(shard)[path] = [stamp, value]
                self._dirty.add(shard)
        return value

    def flush(self) -> None:
        with self._lock:
            for shard in self._dirty:
                _atomic_write(cache_dir() / "digests" / f"{shard}.json",
                              json.dumps(self._table(shard)).encode())
            self._dirty.clear()


_digests = _DigestMemo()


def _tree_digest(root: Path, skip_dirs: Iterable[str] = ()) -> str:
    """Digest of every file under `root`: relative paths, in order, and their contents.
    A missing root has its own digest, so creating it changes the key."""
    skip = set(skip_dirs)
    h = hashlib.sha256()
    if root.is_file():
        h.update(b"file\0" + _digests.digest(str(root.resolve())).encode())
        return h.hexdigest()
    if not root.is_dir():
        return hashlib.sha256(b"missing\0" + str(root).encode()).hexdigest()
    real = os.path.realpath(root)
    for dirpath, dirnames, filenames in os.walk(real, followlinks=True):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, real)
            try:
                st = os.stat(path)
            except OSError:
                continue
            h.update(rel.encode() + b"\0" + _digests.digest(path, st).encode() + b"\n")
    return h.hexdigest()


# --------------------------------------------------------------------------- code closure

def _module_file(name: str) -> Path | None:
    """The datapipeline file for module `name`, or None for anything outside it."""
    parts = name.split(".")
    base = DATAPIPELINE.joinpath(*parts)
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate
    return None


def _imports(path: Path, module: str) -> set[str]:
    """Every module name `path` may import, at any depth of its code."""
    tree = ast.parse(path.read_bytes(), str(path))
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".") if package else []
                base_parts = base_parts[:len(base_parts) - (node.level - 1)]
                base = ".".join(base_parts + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            if base:
                names.add(base)
            names.update(f"{base}.{a.name}" if base else a.name for a in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # import_module("ingest." + name) and f"ingest.{name}" are resolved by
            # including the package; a literal module path is followed as it is.
            if node.value.startswith(("ingest.", "normalize.", "checks.")):
                names.add(node.value.rstrip("."))
    # Every parent package runs on import.
    for name in list(names):
        parts = name.split(".")
        names.update(".".join(parts[:i]) for i in range(1, len(parts)))
    return names


_DYNAMIC_PACKAGES = ("ingest", "normalize", "checks")


def _package_modules(name: str) -> set[str]:
    folder = DATAPIPELINE.joinpath(*name.split("."))
    if not (folder / "__init__.py").is_file():
        return set()
    return {f"{name}.{p.stem}" for p in folder.glob("*.py") if p.stem != "__init__"}


_closure_memo: dict[str, tuple[str, tuple[Path, ...]]] = {}
# When this process started importing datapipeline code (the test suite imports this
# module from its root conftest, before any adapter). A module file written later may
# be loaded in either version.
_PROCESS_START_NS = time.time_ns()


_environment_memo: list[str] = []


def _environment() -> str:
    """The installed distributions and their versions (a worktree's venv can differ from
    the lock: another lxml parses differently)."""
    if not _environment_memo:
        from importlib import metadata

        names = sorted(f"{d.metadata['Name']}=={d.version}" for d in metadata.distributions())
        _environment_memo.append(hashlib.sha256("\n".join(names).encode()).hexdigest())
    return _environment_memo[0]


def _code_module(fn: Callable) -> str | None:
    """The datapipeline module name of the file `fn` is defined in, from the file itself
    (pytest may import a test module under another name). None outside datapipeline/."""
    module = sys.modules.get(fn.__module__)
    source = getattr(module, "__file__", None)
    if not source:
        return None
    try:
        rel = Path(source).resolve().relative_to(DATAPIPELINE.resolve())
    except ValueError:
        return None
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    name = ".".join(parts)
    return name if name and _module_file(name) is not None else None


def _code_module_or_raise(fn: Callable) -> str:
    name = _code_module(fn)
    if name is None:
        raise ValueError(f"build_cache cannot find {fn.__module__}'s file in datapipeline/")
    return name


def _closure(module: str) -> tuple[str, tuple[Path, ...]]:
    """(digest, files) of `module` and every datapipeline module it imports.
    A module that imports by name at run time (`import_module(f"ingest.{x}")`) brings in
    every module of the adapter packages, so whichever it picks is covered."""
    if module in _closure_memo:
        return _closure_memo[module]
    seen: dict[str, Path] = {}
    # The module and its packages, whose __init__ runs first on import.
    parts = module.split(".")
    pending = [".".join(parts[:i]) for i in range(1, len(parts) + 1)]
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        path = _module_file(name)
        if path is None:
            continue
        seen[name] = path
        found = _imports(path, name)
        text = path.read_text(encoding="utf-8")
        if "import_module(" in text or "__import__(" in text:
            for package in _DYNAMIC_PACKAGES:
                found |= _package_modules(package)
        pending.extend(found - seen.keys())
    h = hashlib.sha256()
    for name in sorted(seen):
        h.update(name.encode() + b"\0" + hashlib.sha256(seen[name].read_bytes()).digest())
    _closure_memo[module] = (h.hexdigest(), tuple(seen[name] for name in sorted(seen)))
    return _closure_memo[module]


def _code_moved(module: str) -> bool:
    """True if a file of `module`'s closure was written after this process started
    importing: it may run either version. Checked afresh on every call (stats only)."""
    for path in _closure(module)[1]:
        try:
            st = path.stat()
        except OSError:
            return True
        if max(st.st_mtime_ns, st.st_ctime_ns) >= _PROCESS_START_NS:
            return True
    return False


# --------------------------------------------------------------------------- data and sources

def _data_files() -> list[str]:
    """Every non-Python input file in datapipeline/ (registry, inventories, tables)."""
    found = []
    for dirpath, dirnames, filenames in os.walk(DATAPIPELINE):
        rel_dir = os.path.relpath(dirpath, DATAPIPELINE)
        dirnames[:] = sorted(d for d in dirnames
                             if not (rel_dir == "." and d in _SKIPPED_DIRS)
                             and d not in {"__pycache__", ".pytest_cache"})
        for name in sorted(filenames):
            if name in _SKIPPED_FILES or os.path.splitext(name)[1] in _SKIPPED_SUFFIXES:
                continue
            path = os.path.join(dirpath, name)
            if not os.path.islink(path) and os.path.isfile(path):
                found.append(path)
    return found


def _data_digest() -> str:
    """Rehashed on every lookup (by stat, through the digest memo), so a data file
    changed within a run changes the key."""
    h = hashlib.sha256()
    for path in _data_files():
        rel = os.path.relpath(path, DATAPIPELINE)
        h.update(rel.encode() + b"\0" + _digests.digest(path).encode() + b"\n")
    return h.hexdigest()


def _is_data_file(real: str) -> bool:
    """True for a file `_data_digest` covers."""
    try:
        rel = os.path.relpath(real, DATAPIPELINE)
    except ValueError:
        return False
    parts = rel.split(os.sep)
    if parts[0] == ".." or parts[0] in _SKIPPED_DIRS or "__pycache__" in parts:
        return False
    name = parts[-1]
    return name not in _SKIPPED_FILES and os.path.splitext(name)[1] not in _SKIPPED_SUFFIXES


_roots_memo: dict[str, list[tuple[str, str]]] = {}


def _source_roots() -> list[tuple[str, str]]:
    """(path prefix, source directory) for each directory in sources/, as written and as
    resolved: `sources/` may be a symlink to the main checkout's, or hold symlinks."""
    base = os.path.abspath(SOURCES)
    if base not in _roots_memo:
        roots = []
        try:
            names = [e.name for e in os.scandir(base) if e.is_dir()]
        except OSError:
            names = []
        for name in names:
            path = os.path.join(base, name)
            roots += [(path, name), (os.path.realpath(path), name)]
        _roots_memo[base] = roots
    return _roots_memo[base]


def _source_location(value: str) -> tuple[str, str] | None:
    """(source directory, path relative to sources/) of a path under sources/."""
    for candidate in (os.path.abspath(value), os.path.realpath(value)):
        for prefix, name in _source_roots():
            if candidate == prefix or candidate.startswith(prefix + os.sep):
                rel = os.path.relpath(candidate, prefix)
                return name, name if rel == "." else os.path.join(name, rel)
    return None


def _source_dirs_in_path(value: str) -> set[str]:
    """The source directory a path lies in, if any."""
    location = _source_location(value)
    return {location[0]} if location else set()


def _source_digest(name: str) -> str:
    return _tree_digest(SOURCES / name)


def _changed_since(started_ns: int, roots: Iterable[str]) -> bool:
    """True if a file or directory under `roots` was written at or after `started_ns`
    (a directory's own times change when an entry is added or removed)."""
    def written(path: str) -> bool:
        try:
            stats = (os.lstat(path), os.stat(path))   # a symlink retargeted, or its target
        except OSError:
            return True
        return any(max(st.st_mtime_ns, st.st_ctime_ns) >= started_ns for st in stats)

    for root in roots:
        if not os.path.isdir(root):
            if written(root):
                return True
            continue
        for dirpath, _, filenames in os.walk(root, followlinks=True):
            if written(dirpath) or any(written(os.path.join(dirpath, f)) for f in filenames):
                return True
    return False


# --------------------------------------------------------------------------- read recording

_recording = threading.local()
_hook_installed = False


def _audit(event: str, args: tuple) -> None:
    seen = getattr(_recording, "paths", None)
    if seen is None or event not in ("open", "os.listdir", "os.scandir") or not args:
        return
    target = args[0]
    if isinstance(target, (str, bytes, os.PathLike)):
        try:
            seen.add(os.path.abspath(os.fsdecode(target)))
        except (TypeError, ValueError):
            pass


def _install_hook() -> None:
    global _hook_installed
    if not _hook_installed:
        sys.addaudithook(_audit)
        _hook_installed = True


def _outside_inputs(paths: Iterable[str]) -> tuple[set[str], set[str]]:
    """(source directories, other files) among the paths a build opened that the code
    and data digests do not already cover. A source is keyed by its whole directory, so
    a file read by C code (a PDF through pdfium) is covered by the manifest or listing
    of the same directory."""
    dirs: set[str] = set()
    files: set[str] = set()
    ignored = tuple({os.path.realpath(p) + os.sep for p in
                     (sys.prefix, sys.base_prefix, sys.exec_prefix, str(cache_dir()))})
    for path in paths:
        if path.endswith((".py", ".pyc")) or path.startswith(("/proc/", "/dev/", "/sys/")):
            continue
        in_sources = _source_dirs_in_path(path)
        if in_sources:
            dirs |= in_sources
            continue
        real = os.path.realpath(path)
        if real.startswith(ignored) or "site-packages" in real or not os.path.isfile(real):
            continue
        if _is_data_file(real):
            continue
        files.add(os.path.abspath(path))
    return dirs - _SKIPPED_SOURCES, files


# --------------------------------------------------------------------------- arguments

class Content:
    """An argument keyed by its contents (a digest of its pickle) and passed to the
    builder unwrapped: `cached(report.run, documents_by_collection=Content(built))`."""

    def __init__(self, value: Any) -> None:
        self.value = value
        self._digest: str | None = None

    @property
    def digest(self) -> str:
        """Computed only when a key is built (never with the cache off)."""
        if self._digest is None:
            self._digest = hashlib.sha256(
                pickle.dumps(self.value, protocol=pickle.HIGHEST_PROTOCOL)).hexdigest()
        return self._digest


def _unwrap(value: Any) -> Any:
    return value.value if isinstance(value, Content) else value


def _call(fn: Callable[..., T], args: tuple, kwargs: dict) -> T:
    return fn(*[_unwrap(a) for a in args], **{k: _unwrap(v) for k, v in kwargs.items()})


def _canonical(value: Any) -> Any:
    """A stable, worktree-independent form of an argument, with the content digest of
    any path it names."""
    if isinstance(value, Content):
        return ["content", value.digest]
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if isinstance(value, str):
        if os.path.exists(value):
            location = _source_location(value)
            if location:
                # A source is keyed by its path in sources/; its directory's digest is in
                # the key through the recorded inputs.
                return ["source", location[1].replace(os.sep, "/")]
            real = os.path.realpath(value)
            try:
                rel = os.path.relpath(real, DATAPIPELINE)
            except ValueError:
                rel = real
            shown = rel if not rel.startswith("..") else real
            return ["path", shown.replace(os.sep, "/"), _tree_digest(Path(real))]
        return value
    if isinstance(value, (int, float, bool, type(None))):
        return value
    if isinstance(value, (list, tuple)):
        return [type(value).__name__, [_canonical(v) for v in value]]
    if isinstance(value, dict):
        return ["dict", sorted([str(k), _canonical(v)] for k, v in value.items())]
    if isinstance(value, (set, frozenset)):
        return ["set", sorted(json.dumps(_canonical(v)) for v in value)]
    raise TypeError(f"build_cache cannot key an argument of type {type(value).__name__}")


def _path_source_dirs(value: Any) -> set[str]:
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if isinstance(value, str) and os.path.exists(value):
        return _source_dirs_in_path(value)
    if isinstance(value, (list, tuple, set, frozenset)):
        return set().union(*(_path_source_dirs(v) for v in value)) if value else set()
    if isinstance(value, dict):
        return set().union(*(_path_source_dirs(v) for v in value.values())) if value else set()
    return set()


# --------------------------------------------------------------------------- the registry

_default_registry: object | None = None


def _registry_key() -> str:
    """"tracked" while adapters resolve against the registry loaded from its files (whose
    files the data digest covers); otherwise a digest of the active registry's contents,
    so a build under another registry (the Fathers without 3.1's removals) is its own
    entry."""
    global _default_registry
    import dataclasses

    import registry

    current = registry._current
    if current is None:
        _default_registry = registry.current()
        return "tracked"
    if current is _default_registry:
        return "tracked"
    if _default_registry is None and current == registry.load_registry():
        _default_registry = current
        return "tracked"
    fields = tuple(getattr(current, f.name) for f in dataclasses.fields(current))
    return hashlib.sha256(pickle.dumps(fields, protocol=pickle.HIGHEST_PROTOCOL)).hexdigest()


def _observed() -> bool:
    """True while something records what a build does as it runs (the editorial log of
    `ingest.editorial.recording()`): a cached result would leave it empty."""
    editorial = sys.modules.get("ingest.editorial")
    return editorial is not None and getattr(editorial, "_log", None) is not None


# --------------------------------------------------------------------------- the cache

def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def call_identity(fn: Callable, args: tuple, kwargs: dict) -> dict:
    name = fn.__qualname__
    if "<" in name:
        raise ValueError(f"build_cache needs a module-level function, not {name}")
    return {"module": fn.__module__, "name": name,
            "args": _canonical(list(args)), "kwargs": _canonical(dict(kwargs))}


_loaded_data: dict[str, str] = {}   # datapipeline → the data digest this process first saw
_data_moved_under: set[str] = set()  # datapipelines whose data changed under this process


def _data_moved(data: str) -> bool:
    """True once a data file has changed since this process first looked, for the rest
    of the process: what it loaded (the registry, the broken-word table) may be either
    version, so neither its output nor the cache's is known to match. It builds and
    stores nothing, even if the files change back."""
    where = str(DATAPIPELINE)
    if where in _data_moved_under:
        return True
    if _loaded_data.setdefault(where, data) != data:
        _data_moved_under.add(where)
        return True
    return False


def base_key(fn: Callable, args: tuple = (), kwargs: dict | None = None,
             data: str | None = None) -> str:
    """The key of the call, its code and the datapipeline data files; the sources and
    other files the build opens are added by `full_key`."""
    payload = {
        "format": FORMAT,
        "python": sys.version,
        "call": call_identity(fn, args, kwargs or {}),
        "code": _closure(_code_module_or_raise(fn))[0],
        "environment": _environment(),
        "data": data or _data_digest(),
        "registry": _registry_key(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def full_key(base: str, inputs: dict) -> str:
    """`base` with the digests of the source directories and files a build opened."""
    h = hashlib.sha256(base.encode())
    for name in sorted(inputs.get("sources", ())):
        h.update(b"\0source:" + name.encode() + b"=" + _source_digest(name).encode())
    for path in sorted(inputs.get("files", ())):
        h.update(b"\0file:" + path.encode() + b"=" + _tree_digest(Path(path)).encode())
    return h.hexdigest()


def _path_args(value: Any) -> list[str]:
    """The existing paths among the arguments."""
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if isinstance(value, str):
        return [value] if os.path.exists(value) else []
    if isinstance(value, (list, tuple, set, frozenset)):
        return [p for v in value for p in _path_args(v)]
    if isinstance(value, dict):
        return [p for v in value.values() for p in _path_args(v)]
    return []


def _paths(k: str) -> tuple[Path, Path]:
    root = cache_dir() / "entries"
    return root / f"{k}.pickle", root / f"{k}.lock"


def _index_path(base: str) -> Path:
    return cache_dir() / "index" / f"{base}.json"


def _read_index(base: str) -> dict:
    try:
        with open(_index_path(base), encoding="utf-8") as f:
            data = json.load(f)
        return {"sources": list(data["sources"]), "files": list(data["files"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"sources": [], "files": []}


def key(fn: Callable, *args: Any, **kwargs: Any) -> str:
    """The key `cached(fn, *args, **kwargs)` looks up: the call, its code, the data
    files, and the inputs its last build was seen to open."""
    base = base_key(fn, args, kwargs)
    return full_key(base, _read_index(base))


def _load(path: Path) -> Any:
    with open(path, "rb") as f:
        value = pickle.load(f)
    try:
        os.utime(path)  # most recently used, for _prune
    except OSError:
        pass
    return value


def _try_load(path: Path) -> tuple[bool, Any]:
    try:
        if not path.is_file():
            return False, None
        return True, _load(path)
    except Exception:  # unreadable, corrupt or incompatible: build instead
        return False, None


def _note_inputs(inputs: dict) -> None:
    """Inside an enclosing cached build, count a cache hit's inputs as read by it."""
    outer = getattr(_recording, "paths", None)
    if outer is not None:
        outer.update(str(SOURCES / name) for name in inputs["sources"])
        outer.update(inputs["files"])


def cached(fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """`fn(*args, **kwargs)`, from the cache when none of its inputs changed. Whatever
    goes wrong with the cache itself (no module file to hash, an unwritable directory),
    the call builds."""
    module = _code_module(fn)
    if not enabled() or _observed() or module is None or _code_moved(module):
        # The last case: its code changed after this process started, so the process may
        # run the old version while the files hash to the new one.
        return _call(fn, args, kwargs)
    from filelock import FileLock

    try:
        data = _data_digest()
        if _data_moved(data):
            return _call(fn, args, kwargs)
        base = base_key(fn, args, kwargs, data=data)
        inputs = _read_index(base)
        path, _ = _paths(full_key(base, inputs))
    except OSError:   # an input vanished while it was hashed
        return _call(fn, args, kwargs)
    _, lock_path = _paths(base)
    hit, value = _try_load(path)
    if hit:
        _note_inputs(inputs)
        return value
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        # One lock per call, not per key: the key may grow by the inputs the build opens.
        lock = FileLock(str(lock_path))
        lock.acquire()
    except OSError:
        return _call(fn, args, kwargs)
    try:
        try:
            # Changed while this call waited for the lock.
            if _data_moved(_data_digest()) or _code_moved(module):
                return _call(fn, args, kwargs)
            inputs = _read_index(base)
            path, _ = _paths(full_key(base, inputs))
        except OSError:
            return _call(fn, args, kwargs)
        hit, value = _try_load(path)
        if hit:
            _note_inputs(inputs)
            return value
        value = _build_and_store(base, inputs, fn, args, kwargs)
    finally:
        lock.release()
    try:
        _digests.flush()
    except OSError:
        pass
    _prune()
    return value


def _build_and_store(base: str, inputs: dict, fn: Callable[..., T], args: tuple,
                     kwargs: dict) -> T:
    """Build, recording what the build opens; store the result unless an input changed
    while it ran. A failed store leaves the result returned, not raised."""
    _install_hook()
    outer = getattr(_recording, "paths", None)
    _recording.paths = set()
    started_ns = time.time_ns() - _CLOCK_SLACK_NS
    try:
        value = _call(fn, args, kwargs)
        opened = _recording.paths
    finally:
        _recording.paths = outer
    if outer is not None:
        outer.update(opened)
    sources, files = _outside_inputs(opened)
    sources |= _path_source_dirs([list(args), kwargs])
    seen = {"sources": sorted(sources), "files": sorted(files)}
    # An input written while the build ran (a source re-vendored from another worktree)
    # may or may not be in its output: store nothing rather than file that output under
    # the new digests. Hash first, then check: a write after the hash leaves the key
    # describing what the build read; a write before it is caught by the check (or, for
    # a data file added or removed, by the data digest).
    try:
        path, _ = _paths(full_key(base, seen))
        roots = [str(SOURCES / name) for name in seen["sources"]] + seen["files"] \
            + _path_args([list(args), kwargs]) + _data_files()
        if _changed_since(started_ns, roots) or _data_moved(_data_digest()) \
                or _code_moved(_code_module_or_raise(fn)):
            return value
    except OSError:   # an input vanished while it was hashed: store nothing
        return value
    try:
        if seen != inputs:
            _atomic_write(_index_path(base), json.dumps(seen).encode())
        _atomic_write(path, pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL))
    except OSError:
        pass
    return value


def note_loaded_data() -> None:
    """Take this process's data baseline now, before adapters load any data (the test
    suite calls it when its root conftest is imported)."""
    if enabled():
        _data_moved(_data_digest())


def reset_memos() -> None:
    """Forget the digests computed in this process (tests that change files call it)."""
    _closure_memo.clear()
    _roots_memo.clear()
    _loaded_data.clear()
    _data_moved_under.clear()


def _prune() -> None:
    """Drop the least recently used entries beyond the size limit."""
    try:
        limit = float(os.environ.get(MAX_GB_ENV, "10")) * 1024 ** 3
    except ValueError:
        return
    root = cache_dir() / "entries"
    entries = []
    try:
        for e in os.scandir(root):
            if e.name.endswith(".pickle"):
                st = e.stat()
                entries.append((st.st_mtime, st.st_size, e.path))
    except OSError:
        return
    total = sum(size for _, size, _ in entries)
    for _, size, path in sorted(entries):
        if total <= limit:
            break
        try:
            os.unlink(path)
            total -= size
        except OSError:
            pass
