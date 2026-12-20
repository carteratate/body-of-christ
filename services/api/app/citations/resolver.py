"""The deterministic citation resolver (#728): a proposed citation to the corpus's passages.

``CitationIndex.from_rows`` groups passage rows into works (one per document) and reads
each row's place once. ``resolve`` finds the work, reads the cited place in the work's
scheme, and returns a ``Resolution`` with one outcome from ``model.OUTCOMES``. Nothing
here calls a model, the database or the network, and the same rows and citation always
give the same answer.

An unresolved citation is never assumed to be invented: a work the corpus does not hold
may be real (``not_found`` says so), a missing homily of a held collection is a
``corpus_gap``, and a verse in another numbering is an ``edition_mismatch``.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.citations import bible as bib
from app.citations import locators as loc
from app.citations.model import RESOLVER_VERSION, Citation, IneligibleReason, PassageRow, Resolution
from app.citations.text import fold, number, slug, title_key

# A citation naming a work with no place resolves to the whole work only when it is short.
WHOLE_WORK_MAX = 3
MAX_CANDIDATES = 10

# Common Latin titles of works the corpus holds under English titles (title keys).
LATIN: dict[str, str] = {
    "civitate dei": "city god", "confessiones": "confessions augustine", "trinitate": "holy trinity",
    "doctrina christiana": "christian doctrine", "enchiridion": "enchiridion",
    "incarnatione verbi": "incarnation word", "adversus haereses": "against heresies",
    "contra faustum": "reply faustus manichaean", "imitatione christi": "imitation christ",
    "consolatione philosophiae": "consolation philosophy", "cur deus homo": "cur deus homo",
}
SPECIAL: dict[str, tuple[str, ...]] = {
    "summa": ("summa", "summa theologiae", "summa theologica", "st", "s th", "sth"),
    "ccc": ("ccc", "catechism", "catechism catholic church"),
    "cic": ("cic", "code canon law", "canon law", "codex iuris canonici", "cic 1983"),
}


@dataclass(frozen=True)
class Work:
    key: str
    title: str
    author: str | None
    collection: str
    scheme: str                       # "summa" | "bible" | "outline"
    rows: tuple[PassageRow, ...]      # reading order
    places: tuple[object, ...]        # per row: SummaPlace | BiblePlace | outline steps | None
    names: frozenset[str]             # title keys a citation may use
    labels: tuple[str, ...] = ()      # per row: the place's words as a title key, parts dropped


def _scheme(collection: str, title: str) -> str:
    if collection == "summa":
        return "summa"
    if collection == "bible":
        return "bible"
    return "outline"


def _key(collection: str, title: str) -> str:
    if collection == "summa":
        return "summa"
    if collection == "catechism" and fold(title).startswith("catechism of the catholic church"):
        return "ccc"
    if collection == "bible":
        return "bible/" + slug(title)
    if fold(title).startswith("code of canon law"):
        return "cic"
    return f"{collection}/{slug(title)}"


def _place_text(row: PassageRow) -> str:
    """The reference without the work's title: "Summa Theologiae II-II, q. 83" -> "II-II, q.
    83"; "CCC §27-30" -> "§27-30"; "Augustine — City of God, Book XVI" -> "Book XVI"."""
    ref = row.reference
    i = ref.find(row.title)
    rest = ref[i + len(row.title):] if i >= 0 else re.sub(r"^(CCC|Code of Canon Law)\b", "", ref)
    return rest.lstrip(" ,.:;—-–")


def _label(text: str) -> str:
    return title_key(loc.PART_OF.sub(" ", text))


def _parse(scheme: str, text: str) -> object:
    if scheme == "summa":
        return loc.summa(text.split(":")[0])
    if scheme == "bible":
        return loc.bible(text) if text else loc.BiblePlace(1, 10**6, None, None)
    return loc.outline(text)


class CitationIndex:
    """The works the resolver can resolve into, built deterministically from passage rows."""

    def __init__(self, works: Sequence[Work], version: str):
        self.works: dict[str, Work] = {w.key: w for w in works}
        self.version = version
        self._by_name: dict[str, list[str]] = defaultdict(list)
        for w in works:
            for n in w.names:
                self._by_name[n].append(w.key)

    @classmethod
    def from_rows(cls, rows: Iterable[PassageRow]) -> CitationIndex:
        by_doc: dict[str, list[PassageRow]] = defaultdict(list)
        for r in rows:
            by_doc[r.document_id].append(r)
        digest = hashlib.sha256(RESOLVER_VERSION.encode())
        drafts = []
        for doc_id in sorted(by_doc):
            rs = sorted(by_doc[doc_id], key=lambda r: (r.position, r.passage_id))
            first = rs[0]
            for r in rs:
                digest.update("\x1f".join((r.passage_id, r.document_id, r.collection, r.title, r.author or "",
                                           r.reference, str(r.position), str(r.searchable), str(r.retired),
                                           str(r.document_retired))).encode() + b"\x1e")
            drafts.append((first, rs))
        keys: dict[str, int] = defaultdict(int)
        for first, _ in drafts:
            keys[_key(first.collection, first.title)] += 1
        works = []
        for first, rs in drafts:
            key = _key(first.collection, first.title)
            if keys[key] > 1:
                key = f"{key}--{slug(first.author or first.document_id)}"
            scheme = _scheme(first.collection, first.title)
            names = {title_key(first.title)}
            special = SPECIAL.get(key.split("--")[0])
            if special:
                names |= {title_key(n) for n in special}
            if scheme == "bible":
                names |= {k for k, b in bib.ALIASES.items() if b == first.title}
            places = [_parse(scheme, _place_text(r)) for r in rs]
            if scheme == "outline":
                # A work stored one document per book ("Against Heresies: Book III") carries
                # the book onto each passage, so "Book III, chapter 22" finds its chapter.
                head = loc.outline(first.title)[:1]
                if head and head[0][0] is not None and head[0][1] == head[0][2]:
                    places = [head + p if isinstance(p, tuple) and not any(k == head[0][0] for k, _, _ in p) else p
                              for p in places]
            works.append(Work(key=key, title=first.title, author=first.author, collection=first.collection,
                              scheme=scheme, rows=tuple(rs), places=tuple(places),
                              names=frozenset(n for n in names if n),
                              labels=tuple(_label(_place_text(r)) for r in rs)))
        return cls(works, f"{RESOLVER_VERSION}:{digest.hexdigest()[:16]}")

    # -- finding the work --

    def candidates(self, citation: Citation) -> list[Work]:
        if citation.work in self.works:
            return [self.works[citation.work]]
        raw = re.sub(r"[^a-z0-9 ]", "", fold(citation.work)).strip()
        for key, names in SPECIAL.items():
            if raw in names and key in self.works:
                return [self.works[key]]
        k = title_key(citation.work)
        if not self._by_name.get(k):  # a held title wins over the Latin table ("De Trinitate" is Hilary's)
            k = next((v for lat, v in LATIN.items() if k == lat or k.endswith(" " + lat) or k.startswith(lat + " ")), k)
        found = list(dict.fromkeys(self._by_name.get(k, [])))
        if not found and k:
            pat = re.compile(rf"(?:^| ){re.escape(k)}(?: |$)")
            found = [w.key for w in self.works.values()
                     if pat.search(title_key(w.title)) or (len(title_key(w.title).split()) >= 2
                                                           and re.search(rf"(?:^| ){re.escape(title_key(w.title))}(?: |$)", k))]
        works = [self.works[x] for x in found]
        if citation.author and len(works) > 1:
            want = set(title_key(citation.author).split())
            by_author = [w for w in works if want & set(title_key(w.author or "").split())]
            works = by_author or works
        return works


def _eligibility(rows: Sequence[PassageRow], scope: frozenset[str] | None) -> tuple[list[str], dict[str, IneligibleReason]]:
    ok, bad = [], {}
    for r in rows:
        reason: IneligibleReason | None = (
            "retired" if r.retired else "document_retired" if r.document_retired
            else "unsearchable" if not r.searchable
            else "out_of_scope" if scope is not None and r.collection not in scope else None)
        if reason is None:
            ok.append(r.passage_id)
        else:
            bad[r.passage_id] = reason
    return ok, bad


@dataclass(frozen=True)
class _Found:
    rows: tuple[PassageRow, ...]
    outcome: str = "resolved"
    reason: str = ""
    candidates: tuple[str, ...] = ()
    locator_norm: str | None = None


def _in_work(work: Work, citation: Citation) -> _Found:
    locator = (citation.locator or "").strip()
    if locator and loc.UNSUPPORTED.search(locator):
        return _Found((), "unsupported_form", f"'{locator}' is an edition's page or column, not a place in the text")
    if work.scheme == "summa":
        return _summa(work, locator or citation.work)
    if work.scheme == "bible":
        return _bible(work, citation, locator)
    if not locator:
        if len(work.rows) <= WHOLE_WORK_MAX:
            return _Found(work.rows, reason=f"the whole of {work.title}, which is short")
        return _Found((), "unsupported_form", f"names the whole of {work.title} ({len(work.rows)} passages), not a place in it")
    return _outline(work, locator)


def _summa(work: Work, locator: str) -> _Found:
    place = loc.summa(locator)
    if place is None:
        return _Found((), "unsupported_form", f"no question number could be read in '{locator}'")
    hits = [r for r, p in zip(work.rows, work.places, strict=True)
            if isinstance(p, loc.SummaPlace) and p.question == place.question
            and (place.part is None or p.part == place.part)
            and (place.article is None or p.article == place.article)
            and (place.section is None or p.section == place.section)]
    norm = place.text()
    if not hits:
        same_q = any(isinstance(p, loc.SummaPlace) and p.question == place.question
                     and (place.part is None or p.part == place.part) for p in work.places)
        what = "no such article or section" if same_q else "no such question"
        return _Found((), "not_found", f"{norm}: {what} in the Summa", locator_norm=norm)
    parts = sorted({p.part for r, p in zip(work.rows, work.places, strict=True)
                    if r in hits and isinstance(p, loc.SummaPlace)}, key=lambda x: loc.SUMMA_PARTS.index(x))
    if place.part is None and len(parts) > 1:
        return _Found((), "ambiguous", f"q. {place.question} exists in {len(parts)} parts of the Summa",
                      candidates=tuple(f"summa {pt}, q. {place.question}" + (f", a. {place.article}" if place.article else "")
                                       for pt in parts), locator_norm=norm)
    return _Found(tuple(hits), reason=norm, locator_norm=norm)


def _bible(work: Work, citation: Citation, locator: str) -> _Found:
    place = loc.bible(locator)
    if place is None:
        return _Found((), "unsupported_form", f"no chapter could be read in '{locator}'")
    norm = f"{work.title} {place.text()}"
    hint = fold(" ".join(x for x in (citation.locator, citation.raw, citation.work) if x))
    if work.title == "Psalms" and any(re.search(rf"\b{h}\b", hint) for h in bib.VULGATE_HINTS):
        mapped = bib.vulgate_psalm(place.chapter)
        target = loc.BiblePlace(mapped[0], mapped[-1], place.verse, place.verse_end if len(mapped) == 1 else None)
        hits = _bible_hits(work, target)
        if hits:
            return _Found(hits, "edition_mismatch",
                          f"Psalm {place.chapter} in the Greek and Latin numbering is Psalm "
                          f"{'-'.join(map(str, mapped))} in this Bible", locator_norm=f"Psalms {target.text()}")
    hits = _bible_hits(work, place)
    if hits:
        return _Found(hits, reason=norm, locator_norm=norm)
    if place.verse is not None:
        m = bib.map_versification(work.title, place.chapter, place.verse)
        if m is not None:
            target = loc.BiblePlace(m[0], m[0], m[1], m[1] + ((place.verse_end or place.verse) - place.verse))
            hits = _bible_hits(work, target)
            if hits:
                return _Found(hits, "edition_mismatch",
                              f"{work.title} {place.text()} in the common English numbering is "
                              f"{work.title} {target.text()} in this Bible", locator_norm=f"{work.title} {target.text()}")
    chapters = [p.chapter_end for p in work.places if isinstance(p, loc.BiblePlace)]
    if chapters and place.chapter > max(chapters):
        return _Found((), "not_found", f"{work.title} has {max(chapters)} chapters", locator_norm=norm)
    return _Found((), "not_found", f"no verse {place.text()} in {work.title}", locator_norm=norm)


def _bible_hits(work: Work, place: loc.BiblePlace) -> tuple[PassageRow, ...]:
    return tuple(r for r, p in zip(work.rows, work.places, strict=True)
                 if isinstance(p, loc.BiblePlace) and p.overlaps(place))


def _by_label(work: Work, locator: str) -> _Found | None:
    """A place named in words ("Prologue", "Letter to Pope Celestine"): the passages whose
    place begins with those words. None when no passage does."""
    want = _label(locator)
    if not want or want.replace(" ", "").isdigit():
        return None
    groups: dict[str, list[PassageRow]] = {}
    for r, lab in zip(work.rows, work.labels, strict=True):
        if lab == want or lab.startswith(want + " "):
            groups.setdefault(lab, []).append(r)
    if not groups:
        return None
    if len(groups) > 1 and want not in groups:
        return _Found((), "ambiguous", f"'{locator}' fits {len(groups)} places in {work.title}",
                      candidates=tuple(list(groups)[:MAX_CANDIDATES]), locator_norm=want)
    return _Found(tuple(groups.get(want) or next(iter(groups.values()))), reason=want, locator_norm=want)


def _residual_words(locator: str) -> set[str]:
    """The words of a place that are neither a division's kind nor a number."""
    out = set()
    for w in _label(locator).split():
        if w in loc.KINDS or number(w) is not None:
            continue
        out.add(w)
    return out


def _outline(work: Work, locator: str) -> _Found:
    cited = loc.outline(locator)
    if not cited:
        return _by_label(work, locator) or _Found((), "unsupported_form",
                                                   f"no section number could be read in '{locator}'")
    norm = loc.steps_text(cited)
    hits, paths = [], []
    for r, steps in zip(work.rows, work.places, strict=True):
        if not isinstance(steps, tuple):
            continue
        last = loc.match_outline(cited, steps)
        if last is not None:
            hits.append(r)
            paths.append(steps[:last + 1])
    words = _residual_words(locator)
    if words and hits:  # "Part I · Introduction": the words narrow what the numbers found
        label = {r.passage_id: lab for r, lab in zip(work.rows, work.labels, strict=True)}
        named = [i for i, r in enumerate(hits) if words <= set(label[r.passage_id].split())]
        if named:
            hits, paths = [hits[i] for i in named], [paths[i] for i in named]
    exact = [i for i, path in enumerate(paths) if all(any(c[1:] == s[1:] for s in path) for c in cited)]
    if exact and len(exact) < len(hits):  # "Ver. 1-6" means that passage, not one that touches verse 6
        hits, paths = [hits[i] for i in exact], [paths[i] for i in exact]
    if hits:
        distinct = list(dict.fromkeys(paths))
        if len(distinct) > 1 and len({p[:-1] for p in distinct}) > 1:
            return _Found((), "ambiguous", f"'{locator}' fits {len(distinct)} places in {work.title}",
                          candidates=tuple(loc.steps_text(p) for p in distinct[:MAX_CANDIDATES]), locator_norm=norm)
        return _Found(tuple(hits), reason=norm, locator_norm=norm)
    if (named := _by_label(work, locator)) is not None:
        return named
    kind, n, _ = cited[0]
    known = sorted({lo for steps in work.places if isinstance(steps, tuple)
                    for k, lo, _hi in steps if k == kind or kind is None})
    if kind is not None and known and known[0] < n < known[-1] and n not in known:
        return _Found((), "corpus_gap", f"{work.title} in the corpus has {kind} {known[0]} to {known[-1]} "
                                        f"but not {kind} {n}", locator_norm=norm)
    return _Found((), "not_found", f"no {norm} in {work.title}", locator_norm=norm)


def resolve(citation: Citation, index: CitationIndex, *, scope: frozenset[str] | None = None) -> Resolution:
    """One citation to passages, deterministically. ``scope`` is the search's collections:
    a passage outside it is reported ineligible ("out_of_scope"), never returned."""
    work_text = citation.work
    if bib.book(work_text) is None and fold(work_text).strip() in ("bible", "scripture", "holy bible", "sacred scripture"):
        m = re.match(r"\s*((?:[1-4]\s*)?[A-Za-z][A-Za-z .]*?)\.?\s+(\d.*)$", citation.locator or "")
        if m and bib.book(m.group(1)):
            citation = Citation(citation.rank, m.group(1), m.group(2), citation.author, citation.raw)
    works = index.candidates(citation)
    if not works and bib.book(citation.work):
        works = index.candidates(Citation(citation.rank, bib.book(citation.work) or "", citation.locator))
    if not works:
        return Resolution("not_found", f"no work in the corpus matches '{citation.work}'"
                          + (f" by {citation.author}" if citation.author else "")
                          + ": it may be a work the corpus does not hold, or one that does not exist",
                          version=index.version)
    if len(works) > 1:
        found = [(w, _in_work(w, citation)) for w in works]
        hits = [(w, f) for w, f in found if f.rows]
        if len(hits) != 1:
            return Resolution("ambiguous", f"'{citation.work}' fits {len(works)} works",
                              candidates=tuple(w.key for w in works[:MAX_CANDIDATES]), version=index.version)
        work, f = hits[0]
    else:
        work, f = works[0], _in_work(works[0], citation)
    collections = {r.passage_id: r.collection for r in f.rows}
    if not f.rows:
        return Resolution(f.outcome, f.reason, work_key=work.key, candidates=f.candidates,  # type: ignore[arg-type]
                          locator_norm=f.locator_norm, version=index.version)
    ok, bad = _eligibility(f.rows, scope)
    if not ok:
        return Resolution("ineligible", f"{f.reason}: every passage found may not be shown",
                          ineligible=bad, collections=collections, work_key=work.key,
                          locator_norm=f.locator_norm, version=index.version)
    return Resolution(f.outcome, f.reason, passage_ids=tuple(ok), ineligible=bad,  # type: ignore[arg-type]
                      collections=collections, work_key=work.key, locator_norm=f.locator_norm,
                      version=index.version)


# --- exact-reference questions ------------------------------------------------------------

_BIBLE_Q = re.compile(r"^\s*((?:[1-4]|i{1,3}|iv)?\s*[A-Za-z][A-Za-z ]*?)\.?\s+(\d+(?:\s*:\s*\d+)?(?:\s*[-–]\s*\d+(?:\s*:\s*\d+)?)?)\s*$", re.I)
_CCC_Q = re.compile(r"^\s*(?:ccc|catechism(?: of the catholic church)?)\s*,?\s*(?:§§?|para\.?|n\.?|no\.?)?\s*(\d+(?:\s*[-–]\s*\d+)?)\s*$", re.I)
_CIC_Q = re.compile(r"^\s*(?:cic|code of canon law)?\s*,?\s*(?:can\.?|canon)\s*(\d+)\s*$", re.I)
_SUMMA_Q = re.compile(r"^\s*(?:summa theologiae|summa theologica|summa|st|s\.\s*th\.)\b[\s,]*(.+)$", re.I)


def parse_reference(question: str, index: CitationIndex) -> Citation | None:
    """The citation a question consists of, when the whole question is one reference
    ("Romans 8:28", "Summa Theologiae I, q. 2, a. 3", "CCC 2559", "Can. 1055", "City of
    God, Book XIX, chapter 13"); None for anything else, whether or not it resolves."""
    q = question.strip().rstrip("?.")
    if m := _CCC_Q.match(q):
        return Citation(1, "ccc", m.group(1), raw=question)
    if m := _CIC_Q.match(q):
        return Citation(1, "cic", f"Can. {m.group(1)}", raw=question)
    if (m := _SUMMA_Q.match(q)) and loc.summa(m.group(1)) is not None and re.search(r"\d", m.group(1)):
        if re.fullmatch(r"[\sIVXivx\-.,:;0-9a-z]*", fold(m.group(1))) and len(m.group(1)) <= 60:
            return Citation(1, "summa", m.group(1), raw=question)
    if (m := _BIBLE_Q.match(q)) and bib.book(m.group(1)):
        return Citation(1, bib.book(m.group(1)) or "", m.group(2), raw=question)
    # "<work title>, <place>" for a work the index holds
    best = None
    for w in index.works.values():
        for name in (w.title,):
            if fold(q).startswith(fold(name)) and (best is None or len(name) > len(best[1])):
                best = (w, name)
    if best:
        rest = q[len(best[1]):].lstrip(" ,:;—-–")
        if rest and loc.outline(rest) and len(re.sub(r"[\s,.;:·§]+", " ", rest).split()) <= 8 and not re.search(
                r"\b(what|why|how|who|does|is|are|say|said|teach)\b", fold(rest)):
            return Citation(1, best[0].key, rest, raw=question)
    return None


def is_exact_reference(question: str, index: CitationIndex) -> bool:
    return parse_reference(question, index) is not None
