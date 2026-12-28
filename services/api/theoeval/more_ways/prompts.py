"""The two prompts, word for word as Carter approved them, and how their answers are read."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from app.citations import Citation
from app.citations.catalogue import CONVENTIONS

NAME_HEAD = """You help a search engine over a library of Catholic texts. Given a question, name the passages most worth reading to investigate it.

Name real passages you know, by their exact place. Choose ones that meet the heart of the question: where it is best argued, explained, decided or shown. Include a less famous passage when it answers better than the well-known one. Do not name a passage only because it shares a word with the question.

Name up to {each} passages for each collection listed below, best first. Name fewer, or none, when you are unsure of the place or nothing there really helps. If the question names a work or author, start there. When two passages make the same point, name only the better one.

Give the work's usual English title, its author if it has one, and the smallest place that holds the whole point: a few verses, one article, one chapter.

How to cite each collection:
"""
NAME_TAIL = """Answer with JSON only: {"citations": [{"work": "...", "locator": "...", "author": "..."}]}"""
# The catalogue's line for the Catechism points at a list of parts this prompt does not carry.
_LINES = {**CONVENTIONS, "catechism": CONVENTIONS["catechism"].replace("other catechisms by their title and a part listed below", "other catechisms by their title and part")}

ANGLES = """You help a search engine over a library of Catholic texts: Scripture, catechisms, councils, popes, Church law, the Church Fathers, Thomas Aquinas, and later theologians and spiritual writers.

The library is already being searched with the question itself. Write three more searches that would find worthwhile passages the question's own words would miss.

First work out what this person needs to understand. Then choose the three most useful angles that differ from each other, such as:
- the principle underneath the question;
- the reason or distinction that settles it;
- the strongest objection or the opposite case;
- an event, person or image that shows it;
- what it asks of someone in practice.

Write each as one plain statement of 12 to 30 words, saying what a helpful passage would say. Use words that an older religious text might use. Keep names and terms from the question that matter. Do not name a source the question does not mention. The three must not repeat one another.

Answer with JSON only: {"searches": ["...", "...", "..."]}"""

_TEXT = {"type": "string"}
NAME_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["citations"],
    "properties": {"citations": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["work", "locator", "author"],
        "properties": {"work": _TEXT, "locator": _TEXT, "author": _TEXT}}}}}
ANGLES_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["searches"],
    "properties": {"searches": {"type": "array", "items": _TEXT, "minItems": 3, "maxItems": 3}}}


def each(collections: Sequence[str]) -> int:
    """How many passages may be named for one collection."""
    return 8 if len(collections) == 1 else 4 if len(collections) <= 3 else 2


def naming(collections: Sequence[str], works: str = "") -> str:
    """The naming prompt; ``works`` is the list of works held, for the option that sees it."""
    lines = "\n".join(_LINES[c] for c in collections)
    return NAME_HEAD.replace("{each}", str(each(collections))) + lines + "\n\n" + (works.strip() + "\n\n" if works else "") + NAME_TAIL


def works_held(catalogue: str) -> str:
    """The catalogue's list of works, without its own instructions."""
    start = catalogue.index("# Works held")
    return catalogue[start:]


def read_names(text: str) -> list[Citation]:
    out = []
    for item in json.loads(text)["citations"]:
        work, locator, author = (str(item.get(k) or "").strip() for k in ("work", "locator", "author"))
        if work:
            out.append(Citation(len(out) + 1, work, locator or None, author or None, json.dumps(item, ensure_ascii=False)))
    return out


def read_angles(text: str) -> list[str]:
    got = [s.strip() for s in json.loads(text)["searches"] if s.strip()]
    if len(got) != 3:
        raise ValueError(f"{len(got)} searches, not three")
    return got
