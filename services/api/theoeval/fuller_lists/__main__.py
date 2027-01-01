"""Experiment 022's commands, and with ``narrow`` first Experiment 023's on narrow searches, in order. Only ``buy`` spends money, at OpenAI.

    python -m theoeval.fuller_lists buy --paid --cap USD --authorized-by WHO  Terra's new lists, 45 questions
    python -m theoeval.fuller_lists lists                                     the lists side by side, and the judging still to do
    python -m theoeval.fuller_lists read --json PATH                          the results, and what the rule says

``python -m theoeval.fathers_room check`` first: it rebuilds today's lists. The library is the live one: set QDRANT_READ_COLLECTION=chunks_live.
"""

from __future__ import annotations

import sys
from typing import Any

from theoeval.terra_thinks.__main__ import main


def _wide() -> Any:
    from theoeval.fuller_lists import FULLER_LISTS

    return FULLER_LISTS


def _narrow() -> Any:
    from theoeval.fuller_lists.checks import NARROW

    return NARROW


if __name__ == "__main__":
    narrow = sys.argv[1:2] == ["narrow"]
    sys.exit(main(sys.argv[1 + narrow :], which=_narrow if narrow else _wide, prog="python -m theoeval.fuller_lists", doc=__doc__))
