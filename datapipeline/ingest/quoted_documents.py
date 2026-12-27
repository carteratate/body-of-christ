"""Documents a work quotes whole, cut out as chapters of their own (5.6a).

The church historians (Socrates, Sozomen, Theodoret) quote emperors' letters, synodal
letters and creeds whole, and Theodoret's Eranistes closes each dialogue with a florilegium
of testimonies from the Fathers. Under Carter's decision of 9 Dec 2026 each such document is
credited to its writer: it becomes a chapter div of its own, which `ingest.church_fathers`
makes a work with that writer as author (D6), and the work's text after it goes into a
continuation div that keeps the chapter's title (", continued").

A volume keeps one `QuotedDocuments` and calls `prepare` from `church_fathers._read_root`'s
hook for its file; `heads`, `parts` and `continues` are then read by the volume's head
reader and by `church_fathers` (`ingest.npnf202`, `ingest.npnf203`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from ingest.thml_doc import LABEL_MAX_CHARS


@dataclass(frozen=True)
class Quote:
    """A document a work quotes, in chapter div `div` from paragraph `first` to `last`
    (ids without the div's prefix, "p13"), credited to `writer` under `title`. `voice` is
    None, "condemned" (a condemned writer's document the work records) or "rejected" (one
    it quotes to refute)."""
    div: str
    first: str
    last: str
    writer: str
    title: str
    voice: str | None = None
    # Where the document starts inside `first`, when the author's lead-in opens that
    # paragraph ("…in the following words:"), and ends inside `last`, when his comment
    # follows in it: the document's first and last words. The paragraph is split there.
    starts: str | None = None
    ends: str | None = None
    # Heading paragraphs over the document that the volume prints ("Testimony of Saint
    # Ignatius…", "From the letter to the Smyrnæans:—"): they go with it and leave the text
    # as head lines, the label carrying what they say. `first` is then the first of them.
    # `head_starts` splits the first heading off the speech it ends ("Orth.—Hear them now…
    # Testimony of Saint Ignatius").
    heads: tuple[str, ...] = ()
    head_starts: str | None = None
    # The paragraph `starts` is in, when it is not `first` (a document under headings).
    opening: str | None = None
    # The work's card note (`Work.notes`), for a creed the Church did not adopt that is not
    # voiced: Antioch's of 341 in Socrates (Carter, 13 Dec 2026, as for Hilary's De Synodis).
    note: str | None = None


@dataclass
class Head:
    """What a chapter prints over its text, as one volume's head reader reads it."""
    number: str | None                  # the label's number: "Chapter V", "Letter CCII"
    title: str                          # the label's title, as printed
    lines: list = field(default_factory=list)       # number and title lines, dropped (the label says them)
    notes: list = field(default_factory=list)       # the editor's notes, dropped (rule G)
    epigraphs: list = field(default_factory=list)   # Cyril's Scripture reading, kept, marked
    headings: list = field(default_factory=list)    # (paragraph, level): the work's own
    summaries: list = field(default_factory=list)   # a translator's section summaries, dropped
    cut: list = field(default_factory=list)         # (paragraph, kind): text rule A cuts
    # A letter's own number and title, from its head line, though a document by another
    # writer opens its div (NPNF2-04's Letter to Jovian opens with Jovian's letter).
    letter: tuple[str, str] | None = None


def _texts(e):
    if e.tag == "note":
        return
    if e.text:
        yield e.text
    for c in e:
        yield from _texts(c)
        if c.tail:
            yield c.tail


def text(block) -> str:
    """A block's text without its notes, whitespace collapsed."""
    return " ".join("".join(_texts(block)).split())


def attr_title(elem) -> str:
    return " ".join((elem.get("title") or "").split()).rstrip(" .")


def chapter_div(elem, first_id: str, prefix: str) -> Element:
    """A chapter div holding `elem`'s paragraphs from `first_id` on, taken out of it and named
    for the paragraph it opens at: "<div>/<prefix>-p17"."""
    blocks = list(elem)
    at = [b.get("id") for b in blocks].index(first_id)
    div = Element(elem.tag, {"id": f"{elem.get('id')}/{prefix}-{first_id.rsplit('-', 1)[1]}"})
    for b in blocks[at:]:
        elem.remove(b)
        div.append(b)
    return div


def holder(divs: dict, pid: str) -> str:
    """The id of the div that holds the paragraph `pid` now."""
    return next(e.get("id") for e in divs.values() if any(b.get("id") == pid for b in list(e)))


def runs_by_holder(divs: dict, ids: list[str]) -> list[list[str]]:
    """The paragraphs `ids`, in order, grouped into the runs one div holds."""
    groups: list[tuple[str, list[str]]] = []
    for pid in ids:
        at = holder(divs, pid)
        if groups and groups[-1][0] == at:
            groups[-1][1].append(pid)
        else:
            groups.append((at, [pid]))
    return [run for _, run in groups]


# Words a cut title should not end on ("…not being received by Athanasius, the").
_DANGLING = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "by", "with", "for",
             "from", "at", "as", "his", "her", "their", "its", "who", "which", "that",
             "but", "nor", "being", "was", "were", "had", "having", "is"}


def fit(own: Head, again: str) -> str:
    """The chapter's title cut so that the label of its continuation keeps ", continued":
    the label is clipped at `thml_doc.LABEL_MAX_CHARS`, and many of these titles are long."""
    room = LABEL_MAX_CHARS - len(f"{own.number}. " if own.number else "") - len(f", {again}")
    if len(own.title) <= room:
        return own.title
    words = own.title[:room + 1].split()[:-1]
    while words and (words[-1].rstrip(",;:.—-").lower() in _DANGLING or not
                     words[-1].strip(",;:.—-")):
        words.pop()
    return " ".join(words).rstrip(" ,;:.—-")


def split_run(container, start: int, end: int, opens: bool, piece_id: str, rest_id: str,
              parent_map):
    """Move the blocks `start` to `end` of a chapter div into a div of their own after it,
    and the blocks after them into another: (the run's div, the rest's div, the run's index
    in the parent). A run that `opens` its chapter keeps the chapter's div. The caller inserts
    the rest where it holds text."""
    blocks = list(container)
    piece = container if opens else Element(container.tag, {"id": piece_id})
    rest = Element(container.tag, {"id": rest_id})
    if not opens:
        for b in blocks[start:end + 1]:
            container.remove(b)
            piece.append(b)
    for b in blocks[end + 1:]:
        container.remove(b)
        rest.append(b)
    parent = parent_map[container]
    at = list(parent).index(container)
    if not opens:
        parent.insert(at + 1, piece)
        parent_map[piece] = parent
        at += 1
    return piece, rest, at


def _words(phrase: str):
    return re.compile(r"\s+".join(map(re.escape, phrase.split())))


class QuotedDocuments:
    """The cut documents of one volume. `head(elem, parent_map)` is the volume's reader of
    a chapter's number, title and head lines; after `prepare`, `heads` holds the head of
    every div it made or changed, `parts` the quote behind each document's div, and
    `continues` each document's and continuation's original chapter."""

    def __init__(self, head, flat: bool = False):
        self.head = head
        # Ids for the cut divs from the original chapter ("<chapter>/q-p12",
        # "<chapter>/after-p20"), not from the div last cut, whose id they would extend
        # (NPNF2-02 keeps its nested ids, all short).
        self.flat = flat
        self.heads: dict[str, Head] = {}
        self.origins: dict[str, Head] = {}
        self.parts: dict[str, Quote] = {}
        self.continues: dict[str, str] = {}
        # A paragraph a document started or ended inside: the id of the piece after the
        # cut, where a later document in it is looked for.
        self._rest: dict[str, str] = {}

    def prepare(self, root, parent_map, quotes) -> None:
        """Cut each chapter at the documents it quotes: each document a chapter div of its
        own after the chapter's text before it, the text after it in a continuation div."""
        for d in (self.heads, self.origins, self.parts, self.continues, self._rest):
            d.clear()
        divs = {e.get("id"): e for e in root.iter() if e.get("id")}
        for q in quotes:
            self._cut_quote(self._split(q, divs, parent_map), divs, parent_map)

    def _split(self, q: Quote, divs, parent_map) -> Quote:
        """`q` with its first and last paragraphs split where the document starts and ends
        inside them; the document's pieces take the ids "<pid>b" (a start) and the comment
        after it "<pid>z"."""
        from ingest.church_fathers import _slice_block    # here: church_fathers imports us

        def current(pid: str) -> str:
            while f"{q.div}-{pid}" in self._rest:
                pid = self._rest[f"{q.div}-{pid}"]
            return pid

        first, last = current(q.first), current(q.last)
        heads = [current(h) for h in q.heads]

        def cut(pid: str, at_start: bool, phrase: str) -> str:
            full = f"{q.div}-{pid}"
            p = divs.get(full)
            if p is None:
                raise ValueError(f"{q.title}: {full} is not in the volume")
            whole = "".join(p.itertext())
            m = _words(phrase).search(whole)
            if m is None:
                raise ValueError(f"{q.title}: {phrase!r} is not printed in {full}")
            at = m.start() if at_start else m.end()
            if at_start and whole[:at].rstrip().endswith(("‘", "“", '"', "'")):
                at = len(whole[:at].rstrip()) - 1   # the opening quotation mark goes with it
            if not at_start:
                while at < len(whole) and whole[at] in "’”\"'":
                    at += 1                          # and the closing one
            if not whole[:at].strip() or not whole[at:].strip():
                return pid                           # nothing to split off
            parent = parent_map[p]
            if p not in list(parent):
                # Moved into a document's or a continuation's div by an earlier cut (the
                # parent map keeps the chapter, which the rest of the build reads).
                parent = next(e for e in divs.values() if p in list(e))
            where = list(parent).index(p)
            parent.remove(p)
            a = _slice_block(p, 0, at, full)
            b = _slice_block(p, at, len(whole), full + ("b" if at_start else "z"))
            if b.text:
                b.text = b.text.lstrip()
            for k, piece in enumerate((a, b)):
                parent.insert(where + k, piece)
                parent_map[piece] = parent
                divs[piece.get("id")] = piece
            # Where a later document in this paragraph is to be looked for: after this one.
            self._rest[full] = pid + ("b" if at_start else "z")
            return pid + ("b" if at_start else "")

        if q.head_starts:
            if not heads or heads[0] != first:
                raise ValueError(f"{q.title}: head_starts needs the first heading as `first`")
            heads[0] = first = cut(first, True, q.head_starts)
        if q.starts:
            if q.heads and not q.opening:
                raise ValueError(f"{q.title}: a document under headings needs `opening` "
                                 "for its `starts`")
            own = current(q.opening or q.first)
            split = cut(own, True, q.starts)
            if q.heads and split != own:
                heads.append(own)                    # the words before it are a heading too
            if first == own:
                first = split
            if last == own:
                last = split
        if q.ends:
            last = cut(last, False, q.ends)
        return Quote(q.div, first, last, q.writer, q.title, q.voice, heads=tuple(heads),
                     note=q.note)

    def _cut_quote(self, q: Quote, divs, parent_map) -> None:
        heads, origins, continues = self.heads, self.origins, self.continues
        first_id, last_id = f"{q.div}-{q.first}", f"{q.div}-{q.last}"
        container = next((e for e in divs.values()
                          if any(b.get("id") == first_id for b in list(e))), None)
        if container is None:
            raise ValueError(f"{q.title}: {first_id} is not in the volume")
        cid = container.get("id")
        if cid not in heads:
            heads[cid] = origins[cid] = self.head(container, parent_map)
        # The chapter's own head, kept apart: when a document opens the chapter, its piece
        # keeps the chapter's id and heads[cid] becomes the document's head.
        own = origins[continues.get(cid, cid)]
        blocks = list(container)
        ids = [b.get("id") for b in blocks]
        if last_id not in ids:
            raise ValueError(f"{q.title}: {last_id} is not in {cid} after {first_id}")
        start, end = ids.index(first_id), ids.index(last_id)
        if end < start:
            raise ValueError(f"{q.title}: {last_id} comes before {first_id}")
        # A document that opens its chapter (only head lines before it) makes the chapter
        # itself the document.
        lines = heads[cid].lines          # this div's own head lines (none in a continuation)
        opens = not any(text(b) for b in blocks[:start]
                        if b.tag == "p" and b not in lines)
        base = continues.get(cid, cid) if self.flat else cid
        parent = parent_map[container]
        piece, rest, at = split_run(container, start, end, opens, f"{base}/q-{q.first}",
                                    f"{base}/after-{q.last}", parent_map)
        printed = [b for b in blocks[start:end + 1]
                   if b.get("id") in {f"{q.div}-{h}" for h in q.heads}]
        heads[piece.get("id")] = Head(own.number, q.title,
                                      (list(lines) if opens else []) + printed, [])
        self.parts[piece.get("id")] = q
        continues[piece.get("id")] = continues.get(cid, cid)
        divs[piece.get("id")] = piece
        if any(b.tag == "p" and text(b) for b in rest):
            parent.insert(at + 1, rest)
            parent_map[rest] = parent
            origin = continues.get(cid, cid)
            continues[rest.get("id")] = origin
            n = sum(1 for k, v in continues.items() if v == origin and k not in self.parts)
            again = "continued" if n == 1 else f"continued ({n})"
            heads[rest.get("id")] = Head(own.number, f"{fit(own, again)}, {again}"
                                         if own.title else again, [], [])
            divs[rest.get("id")] = rest
