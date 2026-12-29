"""What the hunter can do in the library: search, look up, browse, read and submit. Works from the saved copy, never the live site.

An excerpt-only document opens nowhere on the site but in search results, so here too: its passages can be found and read
one at a time, but not paged through or listed.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from app.citations import Citation, CitationIndex, PassageRow, resolve

from theoeval.artifacts import atomic_write_text
from theoeval.never_find import library

DEPTH, RRF_K = 100, 60     # each model's list, and the usual constant for merging lists
MOST_FINDS = 25
SNIPPET = 400
_MARKER = re.compile(r"\{\{v:\d+\}\}\s*")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "—": "-", "–": "-"})

Vectors = Callable[[str], Awaitable[Mapping[str, np.ndarray]]]


def plain(text: str) -> str:
    """One way of writing quotes, dashes, spaces and capitals, so exact words match whatever the edition's typography."""
    return " ".join(text.translate(_QUOTES).lower().split())


def tool(name: str, description: str, required: Sequence[str] = (), **properties: Any) -> dict[str, Any]:
    return {"name": name, "description": description, "inputSchema": {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}}


COLLECTIONS = ("bible", "catechism", "church-fathers", "church-law", "councils", "papal", "roman-curia", "summa", "theologians")
_IN = {"type": "array", "items": {"type": "string", "enum": list(COLLECTIONS)}, "description": "Only these collections. Leave out for all nine."}
_WORK = {"type": "string", "description": "Only this work, by its ID (W...)."}
_SKIP = {"type": "integer", "minimum": 0, "description": "Results to pass over, to see further down the same list."}
_WORDS = {"type": "string"}
TOOLS = (
    tool("search_meaning", "Search by meaning. Returns the closest passages with the start of each.", ["query"], query=_WORDS, collections=_IN, work=_WORK, skip=_SKIP),
    tool("search_words", "Find passages that hold every one of these exact words or phrases. Capitals and punctuation style do not matter.", ["phrases"],
         phrases={"type": "array", "items": _WORDS, "minItems": 1, "maxItems": 6}, collections=_IN, work=_WORK, skip=_SKIP),
    tool("look_up", "Find a passage by its reference, such as Romans 8:28; Summa Theologiae II-II, q. 83, a. 2; or Confessions, Book X, chapter 27.", ["work"],
         work={"type": "string", "description": "The work's title, or the book of the Bible."}, place={"type": "string", "description": "Where in it."}, author=_WORDS),
    tool("list_works", "List the works held, with their IDs. Give a word from the title or author to narrow the list.", [], collections=_IN, contains=_WORDS, skip=_SKIP),
    tool("list_contents", "List a work's passages in order, by reference.", ["work"], work=_WORK, skip=_SKIP),
    tool("read", "Read passages in full, with as many before and after each as you ask for.", ["ids"], ids={"type": "array", "items": _WORDS, "minItems": 1, "maxItems": 8},
         before={"type": "integer", "minimum": 0, "maximum": 5}, after={"type": "integer", "minimum": 0, "maximum": 5}),
    tool("submit", "Submit passages. Call it as you go or once at the end; up to 25 in all.", ["finds"], finds={"type": "array", "items": {
        "type": "object", "properties": {"id": _WORDS, "adds": {"type": "string", "description": "What it adds, in one sentence."},
                                         "how": {"type": "string", "description": "How you found it."}}, "required": ["id", "adds", "how"], "additionalProperties": False}}),
)


class Refused(ValueError):
    """The hunter asked for something that cannot be done; the words go back to it."""


class Library:
    """The saved copy, ready to search."""

    def __init__(self, rows: Sequence[Mapping[str, Any]], vectors: Mapping[str, np.ndarray]) -> None:
        self.rows, self.vectors = rows, vectors
        self.at = {r["id"]: n for n, r in enumerate(rows)}
        self.words = [plain(_MARKER.sub("", r["content"])) for r in rows]
        self.collection = np.asarray([r["collection"] for r in rows])
        works: dict[str, list[int]] = {}
        for n, r in enumerate(rows):
            works.setdefault(r["document_id"], []).append(n)
        self.works = [sorted(v, key=lambda n: (rows[n]["position"], rows[n]["id"])) for v in works.values()]
        self.work_of = {n: (w, k) for w, v in enumerate(self.works) for k, n in enumerate(v)}
        self.index = CitationIndex.from_rows([PassageRow(r["id"], r["document_id"], r["collection"], r["title"], r["author"] or None, r["reference"], r["chapter_label"], r["unit_label"],
                                                         access=r["reader_access"], position=r["position"], genre=r["genre"], issuer=r["issuer"]) for r in rows])

    @classmethod
    def load(cls, models: Sequence[str], home: Path | None = None) -> Library:
        with (library.folder(home) / "catalogue.jsonl").open(encoding="utf-8") as f:
            rows = [json.loads(line) for line in f]
        return cls(rows, {m: library.vectors(m, home) for m in models})


class Desk:
    """One question's hunt: the tools, what they returned, and what was submitted."""

    def __init__(self, lib: Library, shown: Sequence[str], vectors_of: Vectors, folder: Path) -> None:
        self.lib, self.shown, self.vectors_of, self.folder = lib, set(shown), vectors_of, folder
        self.finds: dict[str, dict[str, str]] = {}
        self.met: set[int] = set()  # what a search or a reference led to; nothing else of an excerpt-only work opens

    # -- names --

    @staticmethod
    def name(n: int) -> str:
        return f"P{n}"

    def number(self, name: str) -> int:
        m = re.fullmatch(r"[Pp](\d+)", name.strip())
        if not m or int(m[1]) >= len(self.lib.rows):
            raise Refused(f"{name!r} is not a passage ID")
        return int(m[1])

    def work(self, name: str) -> list[int]:
        m = re.fullmatch(r"[Ww](\d+)", name.strip())
        if not m or int(m[1]) >= len(self.lib.works):
            raise Refused(f"{name!r} is not a work ID; list_works gives them")
        return self.lib.works[int(m[1])]

    def heading(self, n: int) -> str:
        r = self.lib.rows[n]
        by = f"{r['author']}, " if r["author"] and r["author"] not in r["reference"] else ""
        title = "" if r["title"] in r["reference"] else f"{r['title']}, "
        listed = " [already on the list]" if r["id"] in self.shown else ""
        return f"{self.name(n)} | {r['collection']} | W{self.lib.work_of[n][0]} | {by}{title}{r['reference']}{listed}"

    def text(self, n: int) -> str:
        return _MARKER.sub("", self.lib.rows[n]["content"]).strip()

    def scope(self, a: Mapping[str, Any]) -> np.ndarray:
        rows = np.asarray(sorted(self.work(a["work"])) if a.get("work") else range(len(self.lib.rows)), dtype=np.int64)
        wanted = a.get("collections")
        return rows if not wanted else rows[np.isin(self.lib.collection[rows], wanted)]

    # -- tools --

    async def search_meaning(self, a: Mapping[str, Any]) -> str:
        rows, merged = self.scope(a), {}
        if not len(rows):
            return "Nothing there."
        for model, v in (await self.vectors_of(a["query"])).items():
            for place, (n, _) in enumerate(library.closest(self.lib.vectors[model], rows, v, DEPTH), 1):
                merged[n] = merged.get(n, 0.0) + 1 / (RRF_K + place)
        order = sorted(merged, key=lambda n: (-merged[n], n))
        return self.page(order, a, 12, lambda n: self.text(n)[:SNIPPET])

    async def search_words(self, a: Mapping[str, Any]) -> str:
        wanted = [w for p in a["phrases"] if (w := plain(p))]
        if not wanted:
            raise Refused("give at least one word")
        hits = [int(n) for n in self.scope(a) if all(w in self.lib.words[n] for w in wanted)]

        def around(n: int) -> str:
            at = self.lib.words[n].find(wanted[0])
            start = max(0, at - SNIPPET // 3)
            return " ".join(self.text(n).split())[start:start + SNIPPET]

        return self.page(hits, a, 12, around)

    def page(self, order: Sequence[int], a: Mapping[str, Any], size: int, words: Callable[[int], str]) -> str:
        skip = int(a.get("skip") or 0)
        here = order[skip:skip + size]
        self.met.update(here)
        if not here:
            return "Nothing found." if not skip else "Nothing further."
        rest = len(order) - skip - len(here)
        return "\n\n".join(f"{self.heading(n)}\n{words(n)}..." for n in here) + (f"\n\n{rest} more; use skip to see them." if rest > 0 else "")

    async def look_up(self, a: Mapping[str, Any]) -> str:
        got = resolve(Citation(1, a["work"], a.get("place") or None, a.get("author") or None), self.lib.index)
        here = [self.lib.at[i] for i in got.passage_ids]
        if not here:
            near = "; ".join(str(c) for c in got.candidates[:8])
            return f"Not found ({got.outcome}): {got.reason}" + (f" Could be: {near}" if near else "")
        self.met.update(here[:60])
        if len(here) > 6:
            return f"{len(here)} passages there:\n" + "\n".join(self.heading(n) for n in here[:60])
        return "\n\n".join(f"{self.heading(n)}\n{self.text(n)}" for n in here)

    async def list_works(self, a: Mapping[str, Any]) -> str:
        wanted, some = a.get("collections"), plain(a.get("contains") or "")
        rows = [(w, self.lib.rows[v[0]], len(v)) for w, v in enumerate(self.lib.works)]
        rows = [x for x in rows if (not wanted or x[1]["collection"] in wanted) and some in plain(f"{x[1]['author']} {x[1]['title']}")]
        rows.sort(key=lambda x: (x[1]["collection"], x[1]["author"], x[1]["title"]))
        skip = int(a.get("skip") or 0)
        here = rows[skip:skip + 80]
        rest = len(rows) - skip - len(here)
        return "\n".join(f"W{w} | {r['collection']} | {r['author'] or 'no author'} | {r['title']} | {n} passages" for w, r, n in here) + (
            f"\n{rest} more; use skip to see them." if rest > 0 else "") if here else "Nothing found."

    async def list_contents(self, a: Mapping[str, Any]) -> str:
        rows = self.work(a["work"])
        if self.lib.rows[rows[0]]["reader_access"] != "full":
            raise Refused("this work can only be searched, not paged through; use search_meaning or search_words with its ID")
        skip = int(a.get("skip") or 0)
        here = rows[skip:skip + 80]
        rest = len(rows) - skip - len(here)
        return "\n".join(f"{self.name(n)} | {self.lib.rows[n]['reference'] or self.lib.rows[n]['chapter_label']}" for n in here) + (f"\n{rest} more; use skip to see them." if rest > 0 else "")

    async def read(self, a: Mapping[str, Any]) -> str:
        out, seen, closed = [], set(), False
        for name in a["ids"]:
            n = self.number(name)
            w, k = self.lib.work_of[n]
            before, after = int(a.get("before") or 0), int(a.get("after") or 0)
            if self.lib.rows[n]["reader_access"] != "full" and (before or after):
                before = after = 0
                closed = True
            if self.lib.rows[n]["reader_access"] != "full" and n not in self.met:
                raise Refused(f"{name} is in a work that can only be searched; it opens once a search or a reference leads to it")
            for m in self.lib.works[w][max(0, k - before):k + after + 1]:
                if m not in seen:
                    seen.add(m)
                    out.append(f"{self.heading(m)}\n{self.text(m)}")
        return "\n\n".join(out) + ("\n\nA work that can only be searched was not opened around its passage." if closed else "")

    async def submit(self, a: Mapping[str, Any]) -> str:
        new = {}
        for f in a["finds"]:
            row = self.lib.rows[self.number(f["id"])]
            if row["id"] in self.shown:
                raise Refused(f"{f['id']} is already on the reader's list; nothing was submitted")
            new[row["id"]] = {"id": row["id"], "name": f["id"].strip().upper(), "adds": f["adds"], "how": f["how"]}
        if len(self.finds | new) > MOST_FINDS:
            raise Refused(f"that would make {len(self.finds | new)}; the most is {MOST_FINDS}. Nothing was submitted")
        self.finds |= new
        atomic_write_text(self.folder / "finds.json", json.dumps(list(self.finds.values()), indent=1, ensure_ascii=False) + "\n")
        return f"{len(self.finds)} submitted so far."

    async def call(self, name: str, a: Mapping[str, Any]) -> tuple[str, bool]:
        """(what the hunter reads, whether it went wrong). Everything is written down for the report."""
        if name not in {t["name"] for t in TOOLS}:
            return f"no tool {name!r}", True
        try:
            said, bad = await getattr(self, name)(a), False
        except Refused as exc:
            said, bad = str(exc), True
        except (KeyError, TypeError, ValueError) as exc:
            said, bad = f"the request could not be read: {exc!r}", True
        with (self.folder / "calls.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": name, "asked": dict(a), "bad": bad, "said": said}, ensure_ascii=False) + "\n")
        return said, bad


def shown_text(rows: Sequence[Mapping[str, Any]], names: Mapping[str, str]) -> str:
    """The reader's list as the hunter sees it, in the order shown."""
    return "\n\n".join(f"{names[r['chunk_id']]} | {r['collection']} | {r['author'] or r['document_title']} | {r['reference']}\n{_MARKER.sub('', r['content']).strip()}" for r in rows)
