"""Which passages each account has just been shown, for a day, in this process.

Saving a passage checks the account's stored searches. This covers results on screen that
are not stored: the search could not be saved, or the reader has since deleted it. A
restart forgets them, which matters only for those two cases."""
from __future__ import annotations

import time
import uuid
from collections import OrderedDict
from collections.abc import Iterable

_KEPT_SECONDS = 24 * 3600.0
# About 5,000 searches' passages and 30 MB; the oldest go first.
_MOST_KEPT = 100_000

_shown: OrderedDict[tuple[bytes, bytes], float] = OrderedDict()  # oldest first


def _key(user_id: str, chunk_id: str) -> tuple[bytes, bytes]:
    return uuid.UUID(str(user_id)).bytes, uuid.UUID(str(chunk_id)).bytes


def remember(user_id: str, chunk_ids: Iterable[str]) -> None:
    now = time.monotonic()
    for chunk_id in chunk_ids:
        key = _key(user_id, chunk_id)
        _shown[key] = now
        _shown.move_to_end(key)
    while _shown and (len(_shown) > _MOST_KEPT
                      or now - next(iter(_shown.values())) > _KEPT_SECONDS):
        _shown.popitem(last=False)


def was_shown(user_id: str, chunk_id: str) -> bool:
    at = _shown.get(_key(user_id, chunk_id))
    return at is not None and time.monotonic() - at <= _KEPT_SECONDS
