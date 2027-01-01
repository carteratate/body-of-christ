"""Experiment 022: Terra is told to include every passage that directly helps, not to prefer a short list.

One change from the live site (approved by Carter with this wording, 31 Dec 2026): one sentence of the second ranking
call's instructions. It reads the same passages in the same order as in today's saved search. Everything before it is saved.
Plan and results: docs/eval/experiment-022.md.

The sentence is on the live site since 31 Dec 2026, so buying here or in ``terra_thinks``, and
rebuilding older saved lists (``fathers_room check``, ``more_room check``), need the code as it was before, commit f704ee11.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from decimal import Decimal
from unittest import mock

from theoeval.artifacts import ArtifactError
from theoeval.terra_thinks.searches import Trial

WAS = "Include every passage that earns its place, and stop there: a shorter list is better than filler."
NOW = ("Include every passage that directly helps with the question, even when the list is already good. "
       "Leave out only those that repeat the list or give mere background.")


@contextlib.contextmanager
def fuller() -> Iterator[None]:
    from app.rag.steps import arrange

    if arrange._ARRANGE_TAIL.count(WAS) != 1:
        raise ArtifactError("the live site's instructions no longer hold the sentence this experiment changes")
    with mock.patch.object(arrange, "_ARRANGE_TAIL", arrange._ARRANGE_TAIL.replace(WAS, NOW)):
        yield


FULLER_LISTS = Trial("exp022", Decimal("1.50"), "Fuller lists", "The second ranking call is told to include every passage that directly helps.", fuller,
                     lambda was, now: now["system"] != was["system"] and now["reasoning"] == was["reasoning"])
