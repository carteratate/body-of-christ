"""Where a passage was lost in the site's own search, from the saved run of the live steps. Asks nothing of anyone."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from theoeval.artifacts import ArtifactError
from theoeval.more_ways import STRAIGHT, naming, reach

RATED_OUT = 0.30  # the site drops what the first ranking call scores lower
NEVER, UNREAD, NOT_PASSED, RATED_LOW, OFF_SHORTLIST, LEFT_OUT, SHOWN = STEPS = (
    "never found", "found, but Cohere never read it", "Cohere read it but did not pass it on", "Luna rated it too low", "near-duplicate or outside the 30", "Terra left it out", "shown")


def ratings(run: Mapping[str, Any]) -> dict[str, float]:
    """The first ranking call's score for every passage it read."""
    order = run["card_orders"][0]
    got = {int(r["position"]): float(r["score"]) for r in json.loads(run["calls"][0]["text"])["results"]}
    if set(got) != set(range(len(order))):
        raise ArtifactError(f"{run['key']}: the first ranking call did not score every card once")
    return {i: got[n] for n, i in enumerate(order)}


def where(run: Mapping[str, Any], ids: Iterable[str], raw: Iterable[str] = ()) -> dict[str, str]:
    """The step each passage last reached. ``raw``: what the separate searches returned before they were merged and trimmed."""
    if len(run["card_orders"]) != 2:
        raise ArtifactError(f"{run['key']}: {len(run['card_orders'])} ranking calls saved, not 2")
    rated, shown, shortlist = ratings(run), {c["chunk_id"] for c in run["shown"]}, set(run["card_orders"][1])
    sent = {i for c in run["cohere"] for i in run["candidates"][c["collection"]][: c["documents"]]}
    found = {i for v in run["candidates"].values() for i in v} | set(raw)

    def step(i: str) -> str:
        if i in shown:
            return SHOWN
        if i in shortlist:
            return LEFT_OUT
        if i in rated:
            return RATED_LOW if rated[i] < RATED_OUT else OFF_SHORTLIST
        if i in sent:
            return NOT_PASSED
        return UNREAD if i in found else NEVER

    return {i: step(i) for i in ids}


async def of(key: str, ids: Iterable[str], home: Path | None = None) -> dict[str, str]:
    """Runs the free keyword search again, since only its counts were saved; it needs the site's clients open."""
    run = reach.saved(STRAIGHT, key, True, home)
    if run is None:
        raise ArtifactError(f"{key}: the site's own search is not saved")
    raw = {i for v in naming.today(key, home)["lists"].values() for i, _ in v}
    words = await reach.keyword_rows(run["question"], run["collections"], 5)
    return where(run, ids, raw | {str(r["id"]) for v in words.values() for r in v})
