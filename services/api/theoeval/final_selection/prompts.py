"""The two ranking prompts Experiment 006 compares.

``production`` is whatever ``app/rag/steps/llm_rerank/listwise.py`` sends today, untouched.
``holistic-v1`` is the experiment's one alternative. It was written before any result was
seen and is never edited: a change is a new version with its own name. It keeps
production's instructions on reading cards, safety, attribution, roles, rejected voices
and the answer format word for word; what differs is the purpose stated first and how a
score is reached.

What production's prompt allows for variety is at most 0.05 off a repeated passage, never
across a band. ``holistic-v1`` replaces that with judging the selection as a whole. Both
use 0.30 for the same thing, whether a passage gives real help, so which passages may be
shown does not depend on a taste for variety.
"""

from __future__ import annotations

import contextlib
import difflib
from collections.abc import Iterator, Sequence
from typing import Any
from unittest import mock

from theoeval.hashing import sha256

PRODUCTION = "production"
HOLISTIC = "holistic-v1"
PROMPTS = (PRODUCTION, HOLISTIC)

_PURPOSE = """Help the reader investigate this question for themselves. Prioritize passages that directly illuminate the question while also identifying valuable perspectives, qualifications and sources the reader might otherwise never encounter. Consider what each additional passage contributes to the selection as a whole. Allow multiple passages from the same source when each makes a substantial, distinct contribution. Never sacrifice substantive relevance merely to achieve variety.

"""

_HOLISTIC_TAIL = """Your scores decide the reader's selection. Passages are shown in score order, highest first. A passage under 0.30 is never shown, and room runs out at about 25 passages, often sooner. The reader attends most to the first few and may stop there. A score is therefore a passage's priority within this selection, not a mark given to it in isolation.

Step 1. Judge how much real help each passage gives with the question, by itself:

- 0.90–1.00: direct, substantial evidence answering the question or a central premise or distinction.
- 0.70–<0.90: clearly useful evidence addressing a significant part, argument, qualification, or application.
- 0.50–<0.70: useful partial evidence with material gaps.
- 0.30–<0.50: limited but real help, including indirect evidence or background clarifying a relevant point.
- 0.00–<0.30: no meaningful help, including mere thematic similarity, misleading keyword overlap, or evidence that fails the requested attribution.

Apply these anchors consistently across the pool; do not elevate the best of a weak pool.

Step 2. Look at the pool as a whole and ask what each passage adds to the passages you would place above it:

- A direct, substantive answer is worth most, and the clearest and fullest one belongs first.
- A passage that reasons differently, adds a needed qualification, answers a real difficulty, or shows how the teaching is lived adds more than another statement of what is already said well.
- A strong but less obvious source, one the reader would be unlikely to find alone, deserves its place when it truly illuminates the question.
- Scripture, authoritative teaching, historical witnesses, theologians and practical counsel do different work. Bring in each kind where it helps with this question, not to complete a list. Broad coverage of sources is valuable for a broad or disputed question and artificial for a narrow one.
- Independent witnesses to the same teaching are valuable when the question turns on agreement, history, reception or development. Otherwise the best one or two are enough.
- When one work or author treats the question best, several of its passages may stand together, each earning its place by a substantial, distinct contribution. For a narrow question, one source may be all the reader needs.
- Repetition costs the reader attention. A passage that says what a better placed one already says belongs well below it, however relevant it is alone.

Step 3. Set the final scores so that their order is the order in which this reader should meet the passages. Start from Step 1 and move a passage up or down as far as its contribution justifies, across the ranges above where needed. Hold to three limits. Never raise to 0.30 or more a passage that gives no meaningful help. Keep at 0.30 or more a passage that gives real help, even when it repeats others: place it low instead. Never place a weaker passage above a clearly more helpful one for the sake of variety alone. Use the decimals you need to state the order; tie only passages you would truly place side by side.

Return only the schema's JSON object with a "results" array: exactly one entry per input card, in unchanged positional order. Each entry contains only its unchanged integer "position" and a finite numeric "score" in [0,1]. Do not sort, omit, combine, or add entries; include no explanations or other fields."""


def holistic_system(pool: Sequence[Any]) -> str:
    """``holistic-v1`` for this pool, with production's rejected-voice instruction in
    production's place when a card needs it."""
    from app.rag.steps.llm_rerank.listwise import _LISTWISE_SYSTEM_HEAD
    from app.rag.steps.passage_role import voice_instructions

    voice = voice_instructions(list(pool))
    return _PURPOSE + _LISTWISE_SYSTEM_HEAD + (f"{voice}\n\n" if voice else "") + _HOLISTIC_TAIL


def system_for(prompt: str, pool: Sequence[Any]) -> str:
    from app.rag.steps.llm_rerank import listwise

    if prompt == PRODUCTION:
        return listwise.system_prompt(list(pool))
    if prompt == HOLISTIC:
        return holistic_system(pool)
    raise ValueError(f"no ranking prompt {prompt!r}; known: {PROMPTS}")


@contextlib.contextmanager
def using(prompt: str) -> Iterator[None]:
    """Run production's listwise step with ``prompt``, in this process only."""
    from app.rag.steps.llm_rerank import listwise

    if prompt == PRODUCTION:
        yield
        return
    system_for(prompt, ())  # refuses an unknown name
    with mock.patch.object(listwise, "system_prompt", lambda pool: system_for(prompt, pool)):
        yield


def versions() -> dict[str, dict[str, Any]]:
    """Each prompt's text without any rejected-voice instruction, and its hash."""
    out = {}
    for name in PROMPTS:
        text = system_for(name, ())
        out[name] = {"text": text, "sha256": sha256(text), "words": len(text.split())}
    return out


def diff() -> list[str]:
    """What changes from production's prompt to the experiment's, line by line."""
    a, b = (system_for(p, ()).splitlines() for p in PROMPTS)
    return list(difflib.unified_diff(a, b, PRODUCTION, HOLISTIC, lineterm="", n=1))
