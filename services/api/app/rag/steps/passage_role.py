"""Whether a passage's unit label is worth showing a model, and why.

`unit_label` names a passage's role inside its document. For the Summa that role can
INVERT the passage's meaning — 10,517 chunks (39.3% of the collection) are objections
Aquinas states in order to REFUTE — so every model that reads a passage needs it: both
rerankers, and the explanation model that writes the prose a user actually reads.

Every caller needs the same decision, which is why it lives here rather than being
re-implemented in each: `rerank_docs` (Cohere document + listwise card),
`steps.explain` and the eval judge (`compare/judge.py`).

A passage can also carry `voice = "rejected"` (corpus cleanup 2.4d): it states a
position its own document rejects, such as a condemned proposition or an opponent's
speech. Those callers add `rejected_note` to that passage, and `REJECTED_INSTRUCTION`
to the prompt once when any passage in the request has it. With no rejected passage
every prompt is exactly what it was before the field existed.

A second voice, `condemned` (5.6a, Carter 9 Dec 2026): a document by a writer the Church
condemned that a history quotes as a record, not to refute it (Arius's letter to Eusebius
of Nicomedia in Socrates). It gets its own note and instruction the same way. Callers use
`voice_note` and `voice_instructions`, which cover both voices; with no condemned passage
they return exactly what `rejected_note` and `REJECTED_INSTRUCTION` do.
"""
from __future__ import annotations

from collections.abc import Iterable

REJECTED = "rejected"

# Given to a model once per request, only when at least one passage in it is rejected.
REJECTED_INSTRUCTION = (
    "REJECTED POSITIONS: a passage with a line beginning 'Rejected position' states a "
    "view its own document rejects: a condemned proposition, an opponent's argument, a "
    "letter a council condemned. The label in brackets says whose position it is. Never "
    "present such a passage as the teaching of its document, its author or the Church. "
    "It can still be what the question asks for, such as what was condemned or what an "
    "opponent argued; say whose position it is and that the document rejects it."
)


CONDEMNED = "condemned"

# Given once per request, only when at least one passage in it is condemned.
CONDEMNED_INSTRUCTION = (
    "CONDEMNED WRITERS' DOCUMENTS: a passage with a line beginning 'Condemned writer's "
    "document' is a document by a writer the Church condemned, quoted by a history as a "
    "historical record. The label in brackets names the document. Never present it as the "
    "teaching of the history, its author or the Church. It can still be what the question "
    "asks for, such as what Arius wrote; say whose document it is and that the history "
    "records it."
)


_INSTRUCTIONS = ((REJECTED, REJECTED_INSTRUCTION), (CONDEMNED, CONDEMNED_INSTRUCTION))


def display_role(unit_label: str | None, reference: str | None) -> str | None:
    """The role worth adding to a passage header, or None to add nothing.

    Suppressed when the reference already contains the label, which is not cosmetic
    dedup. Measured against the live corpus (2026-08-20): 16,730 of the 16,829
    labelled non-Summa chunks repeat their label in the reference — "Code of Canon
    Law, Can. 33" alongside `unit_label="Can. 33"` — so emitting it would add noise to
    the one field a model reads for provenance, and would hand it a bare locator right
    after telling it that some roles invert a passage's meaning.

    The remaining 99 are Bible chunks whose label is a bare ordinal ("1") the reference
    ("Baruch 6") does not contain; those still emit, which is harmless because the
    prompts carve locators out explicitly.

    The case this exists for always passes through: 0 of 26,750 Summa references
    contain their dialectical part, because a Summa reference names the article's
    QUESTION ("Article 6 - Whether it is lawful to kill the innocent?") and never
    which side of it the passage argues.
    """
    if not unit_label:
        return None
    if reference and unit_label in reference:
        return None
    return unit_label


def rejected_note(voice: str | None, unit_label: str | None) -> str | None:
    """The fixed line a model sees for a rejected passage, or None for any other.

    Built from the label even when `display_role` suppresses it, so the line always
    says whose position it is.
    """
    if voice != REJECTED:
        return None
    label = f" ({unit_label})" if unit_label else ""
    return f"Rejected position{label}: the document states this in order to reject it."


def condemned_note(voice: str | None, unit_label: str | None) -> str | None:
    """The fixed line a model sees for a condemned passage, or None for any other."""
    if voice != CONDEMNED:
        return None
    label = f" ({unit_label})" if unit_label else ""
    return (f"Condemned writer's document{label}: a document by a writer the Church "
            "condemned, quoted as a historical record; never present it as the teaching "
            "of the history, its author or the Church.")


def voice_note(voice: str | None, unit_label: str | None) -> str | None:
    """The fixed line for a passage in either voice, or None for a passage in neither."""
    return rejected_note(voice, unit_label) or condemned_note(voice, unit_label)


def any_rejected(chunks: Iterable) -> bool:
    """Whether a request needs `REJECTED_INSTRUCTION`."""
    return any(getattr(chunk, "voice", None) == REJECTED for chunk in chunks)


def voice_instructions(chunks: Iterable) -> str | None:
    """The instructions a request needs for the voices its passages carry, rejected
    first, or None when no passage carries one."""
    voices = {getattr(chunk, "voice", None) for chunk in chunks}
    parts = [text for voice, text in _INSTRUCTIONS if voice in voices]
    return "\n\n".join(parts) if parts else None


def instruction_for(voice: str | None) -> str | None:
    """The instruction for one passage's voice, or None."""
    return dict(_INSTRUCTIONS).get(voice) if voice else None
