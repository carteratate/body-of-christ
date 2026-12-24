"""A content-addressed cache of stage results, keyed by stage fingerprint.

``$THEOEVAL_HOME/cache/<stage>/<key[:2]>/<key>.json``, outside Git like runs. An entry
is written once, atomically, and never changed: a second write of a different value under
the same key is refused, because the key says the inputs were identical. A stale entry
needs no cleanup: changed inputs make a different key, so it is simply never read again.

An entry keeps the inputs its key was built from, and a read checks that they rebuild the
key, so a hand-edited or mis-filed entry is refused rather than served.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError, _inside_git, atomic_write_text, default_home
from theoeval.suites.fingerprints import _canonical, stage_fingerprint


def _named_corpus(stage: str, inputs: Mapping[str, Any]) -> bool:
    """Whether a capture's inputs say which corpus it read. One that does not is never served
    or stored: it would stand in for a search of any other unnamed corpus."""
    from theoeval.suites.plan import unresolved

    if stage not in ("retrieval", "discards"):
        return True
    corpus = _canonical(inputs["corpus"])
    return isinstance(corpus, dict) and not unresolved(corpus)


class CacheError(RuntimeError):
    pass


class StageCache:
    def __init__(self, home: Path | None = None) -> None:
        root = (home or default_home()).resolve()
        repo = _inside_git(root)
        if repo is not None:
            raise ArtifactError(f"the cache stays outside Git; {root} is inside {repo}")
        self.root = root / "cache"

    def _path(self, stage: str, key: str) -> Path:
        if len(key) != 64 or not all(ch in "0123456789abcdef" for ch in key):
            raise CacheError(f"bad cache key {key!r}")
        return self.root / stage / key[:2] / f"{key}.json"

    def get(self, stage: str, inputs: Mapping[str, Any]) -> Any | None:
        key = stage_fingerprint(stage, inputs)
        path = self._path(stage, key)
        if not path.exists() or not _named_corpus(stage, inputs):
            return None
        try:
            entry = json.loads(path.read_text("utf-8"))
        except json.JSONDecodeError as exc:
            raise CacheError(f"cache entry {path} is damaged: {exc}") from exc
        if entry.get("stage") != stage or entry.get("key") != key or stage_fingerprint(stage, entry["inputs"]) != key:
            raise CacheError(f"cache entry {path} does not match its key")
        return entry["value"]

    def discard(self, stage: str, inputs: Mapping[str, Any]) -> None:
        """Move a damaged or doubtful entry aside (``<key>.json.damaged``, kept to look at), so the
        stage can be bought and stored again. Entries are never changed in place."""
        path = self._path(stage, stage_fingerprint(stage, inputs))
        if path.exists():
            path.replace(path.with_name(path.name + ".damaged"))

    def put(self, stage: str, inputs: Mapping[str, Any], value: Any) -> str:
        key = stage_fingerprint(stage, inputs)
        if not _named_corpus(stage, inputs):
            raise CacheError("a retrieval capture that does not name its corpus is not cached")
        path = self._path(stage, key)
        entry = {"stage": stage, "key": key, "inputs": _canonical(dict(inputs)), "value": value}
        if path.exists():
            if json.loads(path.read_text("utf-8"))["value"] != json.loads(json.dumps(value)):
                raise CacheError(f"cache entry {key} exists with a different value; entries never change")
            return key
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps(entry, sort_keys=True) + "\n")
        return key

    def keys(self, stage: str) -> frozenset[str]:
        base = self.root / stage
        return frozenset(p.stem for p in base.glob("*/*.json")) if base.exists() else frozenset()
