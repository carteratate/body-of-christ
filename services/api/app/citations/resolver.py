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

# Other names for titles the corpus holds (title keys): Latin titles, and English titles of
# works held under a Latin one. A name may mean several works: the author then decides.
OTHER_NAMES: dict[str, tuple[str, ...]] = {
    "civitate dei": ("city god",), "confessiones": ("confessions augustine",),
    "trinitate": ("holy trinity",), "trinity": ("holy trinity", "trinitate"), "holy trinity": ("trinitate",),
    "doctrina christiana": ("christian doctrine",), "incarnatione verbi": ("incarnation word",),
    "adversus haereses": ("against heresies",), "contra faustum": ("reply faustus manichaean",),
    "imitatione christi": ("imitation christ",), "consolatione philosophiae": ("consolation philosophy",),
    "confessions": ("confessions augustine",), "epistles": ("letters",), "epistulae": ("letters",),
    "epistolae": ("letters",), "sermones": ("sermons",), "trent": ("council trent",),
}
# Words an author's name shares with other authors' names: never enough to tell them apart.
_AUTHOR_FILLER = {"pope", "bishop", "blessed", "doctor", "father", "fr", "abbot", "deacon", "priest"}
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


def _scheme(collection: str) -> str:
    return collection if collection in ("summa", "bible") else "outline"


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


# The Catena Aurea numbers each commentator's excerpts: "Chapter 16, Ver. 14–18, Gregory the
# Great (5)". The counter is not a place.
_EXCERPT = re.compile(r"\s\(\d+\)\s*$")
# Works whose translation numbers its parts differently from the editions people cite: a
# bare number there is ambiguous unless the citation names the translation's numbering.
NUMBERING_RISK: dict[str, tuple[str, re.Pattern[str]]] = {
    "church-fathers/the-epistles-of-cyprian": (
        "Cyprian's letters are numbered one way in this translation (ANF, after the Oxford edition) and "
        "another in modern editions (Hartel): cite the ANF number with 'ANF'", re.compile(r"\b(ANF|Oxford)\b", re.I)),
}


def _place_text(row: PassageRow) -> str:
    """The reference without the work's title: "Summa Theologiae II-II, q. 83" -> "II-II, q.
    83"; "CCC §27-30" -> "§27-30"; "Augustine — City of God, Book XVI" -> "Book XVI"."""
    ref = _EXCERPT.sub("", row.reference)
    i = ref.find(row.title)
    rest = ref[i + len(row.title):] if i >= 0 else re.sub(r"^(CCC|Code of Canon Law)\b", "", ref)
    return rest.lstrip(" ,.:;—-–")


def _label(text: str) -> str:
    return title_key(loc.PART_OF.sub(" ", text))


# A label segment that is the scripture a homily treats ("Homily XLIX · Matt. XIV. 13",
# "Homily I · Rom. I. 1, 2"): the text's place, not a division of the work.
_SCRIPTURE_SEGMENT = re.compile(r"^((?:[1-3] )?[A-Z][a-z]+)\.?\s+[IVXLCivxlc\d]+\b")


def _without_scripture(text: str) -> str:
    parts = text.split(" · ")
    kept = [p for i, p in enumerate(parts)
            if i == 0 or not ((m := _SCRIPTURE_SEGMENT.match(p.strip())) and bib.book(m.group(1)))]
    return " · ".join(kept)


def _parse(scheme: str, text: str) -> object:
    if scheme == "summa":
        return loc.summa(text.split(":")[0])
    if scheme == "bible":
        return loc.bible(text) if text else loc.BiblePlace(1, 10**6, None, None)
    return loc.outline(_without_scripture(text))


_NOT_A_NAME = frozenset({"apostle", "evangelist", "prophet", "king", "the", "holy"})


def is_biblical_author(name: str | None) -> bool:
    """Whether a cited author is one of Scripture's own (Paul, St. Paul the Apostle, John
    the Evangelist), every word of the name, so John Chrysostom and Pope Paul VI are not."""
    words = _author_words(name) - _NOT_A_NAME
    return bool(words) and words <= _BIBLICAL_AUTHORS


def _author_words(name: str | None) -> frozenset[str]:
    return frozenset(w for w in title_key(name or "").split() if w not in _AUTHOR_FILLER)


def author_matches(cited: str, held: str | None) -> bool:
    """Whether a cited author names the work's author: one name's words contain the other's
    ("Augustine" and "Augustine of Hippo"; "Chrysostom" and "John Chrysostom"), so "Leo the
    Great" never matches "Gregory the Great". A work with no author matches anyone."""
    a, b = _author_words(cited), _author_words(held)
    if not b or not a:
        return True
    return a <= b or b <= a


# Words a cited title may leave out of the held one: "Homilies on John" for "Homilies on
# the Gospel of Saint John", never for "Ten Homilies on the First Epistle of John".
_TITLE_FILLER = frozenset({"gospel", "blessed", "holy", "apostle", "according", "sermons", "book", "books",
                           "epistle", "epistles"})
# Titles that comment on another text: a bare book name never picks one ("Matthew 5" by
# Chrysostom is his comment on Matthew 5, not his fifth homily).
_COMMENTARY_WORDS = frozenset({"homilies", "homily", "commentary", "commentaries", "sermons", "tractates",
                               "lectures", "exposition", "expositions", "catena", "notes", "questions", "on"})
# Authors of Scripture: a citation of a Bible book by one of them is the Bible.
_BIBLICAL_AUTHORS = frozenset({"paul", "peter", "john", "james", "jude", "moses", "david", "solomon", "luke",
                               "mark", "matthew", "isaiah", "jeremiah", "ezekiel", "daniel", "apostle",
                               "evangelist", "psalmist", "prophet"})


# Words that name a kind of work, not a work: one of them alone never picks a title.
_GENERIC_TITLE_WORDS = frozenset({"epistle", "epistles", "homily", "homilies", "sermon", "sermons", "book",
                                  "books", "treatise", "letter", "letters", "life", "first", "second", "third"})


def _same_words(key: str) -> str:
    """A title key with "letter" and "epistle" made one word, as translations use both."""
    same = {"letter": "epistle", "letters": "epistles", "1": "first", "2": "second", "3": "third"}
    return " ".join(same.get(w, w) for w in key.split())


def _in_order(want: list[str], have: list[str]) -> bool:
    """``want`` is ``have`` with only filler words left out, in the same order."""
    i = 0
    for w in have:
        if i < len(want) and w == want[i]:
            i += 1
        elif w not in _TITLE_FILLER:
            return False
    return i == len(want)


@dataclass(frozen=True)
class WorkMatch:
    works: tuple[Work, ...]           # the works the citation may mean, author checked
    by_title: tuple[Work, ...] = ()   # works the title alone matched, before the author check
    unsure: str | None = None         # why the works found cannot be told apart by the citation


class CitationIndex:
    """The works the resolver can resolve into, built deterministically from passage rows."""

    def __init__(self, works: Sequence[Work], version: str):
        self.works: dict[str, Work] = {w.key: w for w in works}
        self.version = version
        self._by_name: dict[str, list[str]] = defaultdict(list)
        for w in works:
            for n in w.names:
                self._by_name[n].append(w.key)
        self._authors: tuple[str, ...] = tuple(sorted({w.author for w in works if w.author}))
        self._title_keys: tuple[tuple[str, str, re.Pattern[str]], ...] = tuple(
            (w.key, tk, re.compile(rf"(?:^| ){re.escape(tk)}(?: |$)")) for w in works if (tk := _same_words(title_key(w.title))))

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
            scheme = _scheme(first.collection)
            names = {title_key(first.title)}
            special = SPECIAL.get(key.split("--")[0])
            if special:  # never a key of two letters or fewer: "S. Th." keys to "th"
                names |= {tk for n in special if len(tk := title_key(n)) > 2}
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

    def find(self, citation: Citation) -> WorkMatch:
        """The works a citation names. In order, stopping at the first that leaves a work
        after the author check: a work key; the exact title (or a standard name for the
        Summa, Catechism or Code); another name for it (OTHER_NAMES); then a looser title
        match: the cited words inside a title, when they are two or more words or open it
        ("Letters" for "Letters of Jerome", never "Letter" for "The Spirit and the Letter")."""
        # A cited author rules out the Bible unless it is Scripture's own (Paul, John), and an
        # author the corpus holds rules out every work with no author: "Romans" by Ignatius is
        # his letter; "Romans" by John Chrysostom is neither Scripture nor a guess.
        held = bool(citation.author) and any(author_matches(citation.author, a) for a in self._authors)
        biblical = is_biblical_author(citation.author)

        def fits(w: Work) -> bool:
            if not citation.author:
                return True
            if w.scheme == "bible":
                return biblical
            return author_matches(citation.author, w.author) and (w.author is not None or not held)

        def direct(w: Work) -> WorkMatch:
            return WorkMatch((w,)) if fits(w) else WorkMatch((), (w,))

        if citation.work in self.works:
            return direct(self.works[citation.work])
        raw = re.sub(r"[^a-z0-9 ]", "", fold(citation.work)).strip()
        for key, names in SPECIAL.items():
            if raw in names and key in self.works:
                return direct(self.works[key])
        k = title_key(citation.work)
        if not k:
            return WorkMatch(())
        tried: list[Work] = []

        def keep(keys: Iterable[str]) -> tuple[Work, ...] | None:
            ws = [self.works[x] for x in dict.fromkeys(keys) if self.works[x] not in tried]
            tried.extend(ws)
            return tuple(w for w in ws if fits(w)) or None

        by_author = bool(citation.author)
        stages = [
            lambda: self._by_name.get(k, []),
            lambda: [x for alt in OTHER_NAMES.get(k, ()) for x in self._by_name.get(alt, [])],
            lambda: self._loose(k, by_author),
            lambda: [x for alt in OTHER_NAMES.get(k, ()) for x in self._loose(alt, by_author)],
        ]
        for stage in stages:
            if (found := keep(stage())) is not None:
                return WorkMatch(found, tuple(tried), self._unsure(citation, k, found))
        return WorkMatch((), tuple(tried))

    def _unsure(self, citation: Citation, k: str, found: tuple[Work, ...]) -> str | None:
        """Why a match that looks single cannot be trusted: the same title with a year
        ("Quanta Cura" and "Quanta Cura (1864)"); a one-word title other works also carry,
        with no author ("Letters", "Apology"); an author's name several held authors share
        ("Gregory")."""
        mine = {w.key for w in found}
        if all(w.scheme == "bible" for w in found):
            return None  # a Bible book named exactly is the Bible; a Father's letter needs its author
        same = [key for key, tk, _ in self._title_keys
                if key not in mine and re.fullmatch(rf"{re.escape(k)} \d{{4}}", tk)]
        if same and not citation.author:
            return f"other works are also titled '{citation.work}' ({', '.join(same[:3])}): name the author"
        if len(k.split()) == 1 and not citation.author and k not in OTHER_NAMES:  # an alias decides ("Trent")
            word = _same_words(k)
            others = [key for key, tk, _ in self._title_keys if word in tk.split() and key not in mine]
            if others:
                return f"'{citation.work}' is part of {len(others) + len(found)} titles: name the author or the full title"
        if citation.author and len(k.split()) == 1:
            authors = [a for a in self._authors if author_matches(citation.author, a)]
            if len(authors) > 1:
                return f"'{citation.author}' could be {', '.join(authors[:4])}: name the author in full"
        return None

    def _loose(self, k: str, by_author: bool) -> list[str]:
        """Titles the cited words sit inside (two or more words), or open: one word opens a
        title only when an author is cited ("Letters" by Jerome for "Letters of Jerome";
        never "Faith" alone for "The Faith of Our Fathers")."""
        k = _same_words(k)
        words = k.split()
        inside = re.compile(rf"(?:^| ){re.escape(k)}(?: |$)")
        out = []
        for key, tk, whole in self._title_keys:
            if len(words) >= 2 and inside.search(tk):
                out.append(key)
            elif tk.startswith(k + " ") and (len(words) >= 2 or by_author):
                out.append(key)
            elif (by_author and len(words) == 1 and k not in _GENERIC_TITLE_WORDS and tk.split()[-1] == k
                  and not set(tk.split()) & _COMMENTARY_WORDS):
                out.append(key)  # "Smyrnaeans" or "Romans" by Ignatius: the author decides
            elif (len(tk.split()) >= 2 and whole.search(k) and self.works[key].scheme != "bible"
                  and not (set(words) - set(tk.split())) & _COMMENTARY_WORDS):
                # the cited name holds the whole title: "Augustine's City of God"; never
                # "Commentary on 1 Corinthians" for the letter it comments on
                out.append(key)
            elif len(words) >= 2 and _in_order(words, tk.split()):
                out.append(key)  # "Homilies on John": "Homilies on the Gospel of Saint John"
        return out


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
    if work.key in NUMBERING_RISK:  # "ANF 62": the tag names the numbering, not a place
        if re.search(r"\bHartel\b", " ".join(x for x in (locator, citation.raw or "") if x), re.I):
            return _Found((), "unsupported_form", f"{work.title} in this corpus follows the ANF (Oxford) numbering; "
                                                  "a Hartel number is not mapped to it: cite the ANF number")
        locator = NUMBERING_RISK[work.key][1].sub(" ", locator).strip()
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
    hits, parts_hit = [], set()
    for r, p in zip(work.rows, work.places, strict=True):
        if (isinstance(p, loc.SummaPlace) and p.question == place.question
                and (place.part is None or p.part == place.part)
                and (place.article is None or p.article == place.article)
                and (place.section is None or p.section == place.section)):
            hits.append(r)
            parts_hit.add(p.part)
    norm = place.text()
    if not hits:
        same_q = any(isinstance(p, loc.SummaPlace) and p.question == place.question
                     and (place.part is None or p.part == place.part) for p in work.places)
        what = "no such article or section" if same_q else "no such question"
        return _Found((), "not_found", f"{norm}: {what} in the Summa", locator_norm=norm)
    parts = sorted((x for x in parts_hit if x), key=loc.SUMMA_PARTS.index)
    if place.part is None and len(parts) > 1:
        return _Found((), "ambiguous", f"q. {place.question} exists in {len(parts)} parts of the Summa",
                      candidates=tuple(f"summa {pt}, q. {place.question}" + (f", a. {place.article}" if place.article else "")
                                       for pt in parts), locator_norm=norm)
    return _Found(tuple(hits), reason=norm, locator_norm=norm)


def _bible(work: Work, citation: Citation, locator: str) -> _Found:
    vulgate = work.title == "Psalms" and bool(bib.VULGATE_FORM.search(locator))
    locator = bib.VULGATE_FORM.sub(" ", locator).strip()
    if work.title == "Psalms" and (both := bib.BOTH_NUMBERS.match(locator)):
        a, b, rest = int(both.group(1)), int(both.group(2)), both.group(3).lstrip(":")
        if b in bib.vulgate_psalm(a) and a not in bib.vulgate_psalm(b):
            hebrew = b
        elif a in bib.vulgate_psalm(b) and b not in bib.vulgate_psalm(a):
            hebrew = a
        else:
            return _Found((), "unsupported_form", f"Psalm '{locator}': the two numbers are not one psalm in "
                                                  "the two numberings")
        target = loc.bible(f"{hebrew}:{rest}" if rest.strip() else str(hebrew))
        hits = _bible_hits(work, target) if target else ()
        if hits and target:
            return _Found(hits, reason=f"Psalm {hebrew} in this Bible's (Hebrew) numbering, cited with its "
                                       "Greek and Latin number", locator_norm=f"Psalms {target.text()}")
        return _Found((), "not_found", f"no Psalm {hebrew} {rest} in this Bible", locator_norm=f"Psalms {hebrew}")
    place = loc.bible(locator)
    if place is None:
        return _Found((), "unsupported_form", f"no chapter could be read in '{locator}'")
    norm = f"{work.title} {place.text()}"
    if vulgate:
        mapped = bib.vulgate_psalm(place.chapter)
        if place.verse is None or place.chapter != place.chapter_end:
            target = loc.BiblePlace(mapped[0], mapped[-1], None, None)
        else:
            ps, v = bib.vulgate_psalm_verse(place.chapter, place.verse)
            ps_end, v_end = bib.vulgate_psalm_verse(place.chapter, place.verse_end or place.verse)
            target = loc.BiblePlace(ps, ps_end, v, v_end)
            mapped = tuple(dict.fromkeys((ps, ps_end)))
        hits = _bible_hits(work, target)
        if not hits and target.verse is not None and mapped == (target.chapter,):
            # The Vulgate counts a title as one or two verses, so its last verses run past
            # the end of the psalm here.
            for title in (1, 2):
                shifted = loc.BiblePlace(target.chapter, target.chapter, target.verse - title,
                                         (target.verse_end or target.verse) - title)
                if hits := _bible_hits(work, shifted):
                    target = shifted
                    break
        if hits:
            return _Found(hits, "edition_mismatch",
                          f"Psalm {place.chapter} in the Greek and Latin numbering is Psalm "
                          f"{'-'.join(map(str, mapped))} in this Bible", locator_norm=f"Psalms {target.text()}")
        # Never the same number in this Bible's own numbering: that is another psalm.
        return _Found((), "not_found", f"no Psalm {target.text()} in this Bible, for {place.text()} in the "
                                       "Greek and Latin numbering", locator_norm=f"Psalms {target.text()}")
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


def _to_last_number(label: str) -> str:
    """A label up to its last number: the words that name a place ("session 13 decree
    reformation chapter iv"), without a tail after it (a Catena excerpt's commentator)."""
    words = label.split()
    last = max((i for i, w in enumerate(words) if w.isdigit() or number(w) is not None), default=-1)
    return " ".join(words[:last + 1])


def _head(label: str) -> tuple[str, ...]:
    """The words of a place's label before its first number: "sixth mansions chapter" in
    "The Sixth Mansions · Chapter VII", "book" in "Book XIX · Chapter 13"."""
    out = []
    for w in label.split():
        if w.isdigit() or number(w) is not None:
            break
        out.append(w)
    return tuple(out)


def _residual_words(locator: str) -> set[str]:
    """The words of a place that are neither a division's kind nor a number."""
    out = set()
    for w in _label(locator).split():
        if w in loc.KINDS or number(w) is not None:
            continue
        out.add(w)
    return out


def _mostly_paragraphs(work: Work) -> bool:
    """Whether the work's main numbering is paragraphs or canons: at least four in five of its
    numbered places open with one (Lumen Gentium's §§, beside its bare-numbered notes)."""
    opens = [steps[0][0] for steps in work.places if isinstance(steps, tuple) and steps]
    para = sum(1 for k in opens if k is not None and loc.canon(k) in loc.PARAGRAPH_KINDS | {"can"})
    return bool(opens) and para * 5 >= len(opens) * 4


def _kinds(work: Work) -> tuple[set[str], str | None]:
    """The kinds of division the work numbers, and the one most passages start with."""
    seen: set[str] = set()
    first: dict[str, int] = defaultdict(int)  # canonical kind -> passages it opens
    for steps in work.places:
        if isinstance(steps, tuple) and steps:
            seen |= {loc.canon(k) for k, _, _ in steps if k is not None}
            if (opening := steps[0][0]) is not None:
                first[loc.canon(opening)] += 1
    return seen, (max(sorted(first), key=first.__getitem__) if first else None)


def _match(work: Work, cited: tuple[loc.Step, ...], locator: str) -> tuple[_Found, bool]:
    """The passages a numbered place names, and whether each was matched down to its last
    step (the citation is as fine as the passages are divided)."""
    norm = loc.steps_text(cited)
    hits, paths, deepest = [], [], []
    words = _residual_words(locator)
    # A purely numeric citation's bare first number never lands under a named heading.
    bare_first = bool(cited) and cited[0][0] is None and not words
    for r, steps, lab in zip(work.rows, work.places, work.labels, strict=True):
        if not isinstance(steps, tuple):
            continue
        if bare_first and not set(_head(lab)) <= set(loc.KINDS):
            continue  # a bare "VII.2" never lands under a named heading ("The Sixth Mansions · Chapter VII")
        last = loc.match_outline(cited, steps)
        if last is not None:
            hits.append(r)
            paths.append(steps[:last + 1])
            deepest.append(last == len(steps) - 1)
    label = {r.passage_id: lab for r, lab in zip(work.rows, work.labels, strict=True)}
    if words and hits:  # "Part I · Introduction": the words must be in the place found
        named = [i for i, r in enumerate(hits) if words <= set(label[r.passage_id].split())]
        hits, paths, deepest = [hits[i] for i in named], [paths[i] for i in named], [deepest[i] for i in named]
    named_kinds = [i for i, path in enumerate(paths) if any(k is not None for k, _, _ in path)]
    if named_kinds and len(named_kinds) < len(hits):  # "2.15": Book II, chapter 15, not "Retractations II.15"
        hits, paths, deepest = [hits[i] for i in named_kinds], [paths[i] for i in named_kinds], \
            [deepest[i] for i in named_kinds]
    exact = [i for i, path in enumerate(paths) if all(any(c[1:] == s[1:] for s in path) for c in cited)]
    # An exact match search never shows does not outrank a live passage that holds the whole
    # place: "CCC 2267" is the current text in §2263-2267, not the superseded 1997 §2267. A
    # live passage that only overlaps the place ("§2814-2815" for "§2807-2814") never does.
    if exact and not any(hits[i].eligible for i in exact):
        holding = [i for i, (h, path) in enumerate(zip(hits, paths, strict=True))
                   if h.eligible and all(any(st[1] <= c[1] and c[2] <= st[2] for st in path) for c in cited)]
        if holding:
            exact = sorted({*holding, *exact})  # the dead ones stay, to be reported as not shown
    if exact and len(exact) < len(hits):  # "Ver. 1-6" means that passage, not one that touches verse 6
        hits, paths, deepest = [hits[i] for i in exact], [paths[i] for i in exact], [deepest[i] for i in exact]
    if not hits:
        return _Found((), "not_found", f"no {norm} in {work.title}", locator_norm=norm), False
    distinct = list(dict.fromkeys(paths))
    shapes = {tuple(loc.canon(k) if k else None for k, _, _ in p) for p in distinct}
    head_set = {_head(label[r.passage_id]) for r in hits}
    if len(shapes) > 1 or (len(head_set) > 1 and not words):
        # Different kinds of division ("Chapter IX" and "Letter IX") or different headings
        # ("Dei Filius, Chapter IV" and "Pastor Aeternus, Chapter IV") under one number.
        named = {_head(label[r.passage_id]): label[r.passage_id] for r in hits}
        return _Found((), "ambiguous", f"'{locator}' fits {max(len(shapes), len(head_set))} different places in "
                                       f"{work.title}", candidates=tuple(list(named.values())[:MAX_CANDIDATES]),
                      locator_norm=norm), False
    if len(distinct) > 1 and len({p[:-1] for p in distinct}) > 1:
        return _Found((), "ambiguous", f"'{locator}' fits {len(distinct)} places in {work.title}",
                      candidates=tuple(loc.steps_text(p) for p in distinct[:MAX_CANDIDATES]), locator_norm=norm), False
    if all(deepest):
        # The same numbers under different headings ("Session 13 ... Chapter IV" of two decrees).
        heads: dict[frozenset[str], str] = {}
        for r in hits:
            heads.setdefault(frozenset(_residual_words(_to_last_number(label[r.passage_id]))), label[r.passage_id])
        if len(heads) > 1 and not words:
            return _Found((), "ambiguous", f"'{locator}' fits {len(heads)} differently named places in {work.title}",
                          candidates=tuple(list(heads.values())[:MAX_CANDIDATES]), locator_norm=norm), True
    return _Found(tuple(hits), reason=norm, locator_norm=norm), all(deepest)


def _two_numberings(work: Work, step: loc.Step, locator: str) -> _Found:
    """A sermon number where the work carries both the translation's numbering and the
    standard (Benedictine) one. "Sermon 71" usually means Ben. 71: it resolves when both
    readings give the same passages, or when only the standard one is held; otherwise it is
    ambiguous, never the translation's sermon of that number by default."""
    _, lo, hi = step
    std, _ = _match(work, (("ben", lo, hi),), locator)
    own, _ = _match(work, (("sermon", lo, hi),), locator)
    if std.rows and (not own.rows or set(own.rows) == set(std.rows)):
        return _Found(std.rows, reason=f"Sermon {lo} in the standard (Benedictine) numbering",
                      locator_norm=f"ben {lo}")
    if own.rows or std.rows:
        return _Found((), "ambiguous", f"'{locator}' is Ben. {lo} in the standard numbering, not held here, and "
                                       f"Sermon {lo} of this translation is a different sermon" if not std.rows else
                      f"'{locator}' names two sermons: Ben. {lo} and this translation's Sermon {lo}",
                      candidates=tuple(c for c, f in ((f"ben {lo}", std), (f"sermon {lo}", own)) if f.rows),
                      locator_norm=f"ben {lo}")
    return _Found((), "not_found", f"no sermon {lo} in {work.title} in either numbering", locator_norm=f"ben {lo}")


def _outline(work: Work, locator: str) -> _Found:
    cited = loc.outline(locator)
    if not cited:
        return _by_label(work, locator) or _Found((), "unsupported_form",
                                                   f"no section number could be read in '{locator}'")
    kinds, top = _kinds(work)
    if not kinds and not any(isinstance(p, tuple) and p for p in work.places):
        return _by_label(work, locator) or _Found(
            (), "unsupported_form", f"{work.title} in this corpus does not number its divisions: "
                                    "a part can be cited by its heading", locator_norm=loc.steps_text(cited))
    # A paragraph-like kind the work does not use ("art. 8" where it has §8) is read as a bare
    # number; any other kind it never numbers ("Mansion 7") cannot be found by number.
    missing = [k for k, _, _ in cited if k is not None and loc.canon(k) not in kinds]
    if any(k not in loc.PARAGRAPH_KINDS for k in missing):
        return _by_label(work, locator) or _Found(
            (), "unsupported_form", f"{work.title} in this corpus does not number its {missing[0]}s: a part can "
                                    "be cited by its heading or by the divisions it numbers", locator_norm=loc.steps_text(cited))
    cited = tuple((None if k in missing else k, lo, hi) for k, lo, hi in cited)
    norm = loc.steps_text(cited)
    # A lone Roman numeral ("Centesimus Annus IV") names a chapter or part. A work numbered
    # only by paragraphs (§4) has no such division here: reading it as §4 would be wrong.
    if re.fullmatch(r"\s*[IVXLC]+\.?\s*", locator) and _mostly_paragraphs(work):
        return _by_label(work, locator) or _Found(
            (), "ambiguous", f"'{locator.strip()}' reads as a chapter or part, but {work.title} in this corpus "
                             "numbers its paragraphs or canons, not its chapters: cite that number", locator_norm=norm)
    if "ben" in kinds and len(cited) == 1 and cited[0][0] in (None, "sermon"):
        return _two_numberings(work, cited[0], locator)
    found, _ = _match(work, cited, locator)
    if found.rows or found.outcome == "ambiguous":
        return found
    # Finer than this edition divides ("Confessions 10.27.38" where the corpus stops at
    # book 10, chapter 27): the enclosing place, when nothing inside it is numbered further.
    # Never for chapter:verse, which is Scripture's form, not a division of this work.
    for n in range(len(cited) - 1, 0, -1) if not re.fullmatch(r"\s*\d+\s*:\s*\d+.*", locator) else ():
        if n < 2 and all(k is None for k, _, _ in cited[:n]):
            break  # one bare number ("I" of "I.9") could be any level: no guess
        coarse, deepest = _match(work, cited[:n], loc.steps_text(cited[:n]))
        if coarse.rows:
            if deepest:
                return _Found(coarse.rows, "edition_mismatch",
                              f"{loc.steps_text(cited[:n])} of {work.title}: this edition does not divide it "
                              f"further, so {norm} is inside these passages", locator_norm=coarse.locator_norm)
            break
    if (named := _by_label(work, locator)) is not None:
        return named
    kind, n, _ = cited[0]
    kind = loc.canon(kind) if kind is not None else top
    known = sorted({lo for steps in work.places if isinstance(steps, tuple) and steps
                    for k, lo, _hi in steps[:1]
                    if (k is None and kind is None) or (k is not None and loc.canon(k) == kind)})
    if known and known[0] < n < known[-1] and n not in known:
        what = kind or "number"
        return _Found((), "corpus_gap", f"{work.title} in the corpus has {what} {known[0]} to {known[-1]} "
                                        f"but not {what} {n}", locator_norm=norm)
    return _Found((), "not_found", f"no {norm} in {work.title}", locator_norm=norm)


# When several works fit and none holds the place, the first of these that one of them gives.
_FAILURE_ORDER = ("ambiguous", "corpus_gap", "edition_mismatch", "not_found", "unsupported_form", "other")


def resolve(citation: Citation, index: CitationIndex, *, scope: frozenset[str] | None = None) -> Resolution:
    """One citation to passages, deterministically. ``scope`` is the search's collections:
    a passage outside it is reported ineligible ("out_of_scope"), never returned."""
    work_text = citation.work
    if bib.book(work_text) is None and fold(work_text).strip() in ("bible", "scripture", "holy bible", "sacred scripture"):
        m = re.match(r"\s*((?:[1-4]\s*)?[A-Za-z][A-Za-z .]*?)\.?\s+(\d.*)$", citation.locator or "")
        if m and bib.book(m.group(1)):
            citation = Citation(citation.rank, m.group(1), m.group(2), citation.author, citation.raw)
    if bib.VULGATE_FORM.search(citation.work):  # "Psalms (Vulgate)": the numbering goes with the place
        citation = Citation(citation.rank, bib.VULGATE_FORM.sub(" ", citation.work).strip(),
                            f"{citation.locator or ''} (Vulgate)".strip(), citation.author, citation.raw)
    # An initialism in capitals ("NA 2", "RM 2", "GE 2") is a Church document as often as a
    # Bible book: it counts as one only with chapter and verse.
    initialism = re.fullmatch(r"[A-Z]{2,3}", citation.work.strip()) is not None and ":" not in (citation.locator or "")
    scripture = (book := bib.book(citation.work)) is not None and not initialism and (
        not citation.author or is_biblical_author(citation.author))
    # A Bible book named with no author, or by its own author, is the Bible, even when a
    # Father's letter or a commentary shares the name ("Letter to the Romans 8:28").
    match = index.find(Citation(citation.rank, book, citation.locator, None, citation.raw)) \
        if scripture and book else WorkMatch(())
    if not match.works:
        match = index.find(citation)
    if initialism and any(w.scheme == "bible" for w in match.works):
        return Resolution("ambiguous", f"'{citation.work}' may be a Bible book or a document's initials: cite "
                                       "chapter and verse, or the document's title", version=index.version)
    if match.unsure:
        return Resolution("ambiguous", match.unsure, candidates=tuple(w.key for w in match.works[:MAX_CANDIDATES]),
                          version=index.version)
    works: tuple[Work, ...] = match.works
    if not works:
        if match.by_title:
            held = "; ".join(f"{w.title} by {w.author or 'an unnamed author'}" for w in match.by_title[:3])
            return Resolution("not_found", f"the corpus holds {held}, not '{citation.work}' by {citation.author}: "
                                           "it may be a work the corpus does not hold, or a wrong attribution",
                              candidates=tuple(w.key for w in match.by_title[:MAX_CANDIDATES]), version=index.version)
        return Resolution("not_found", f"no work in the corpus matches '{citation.work}'"
                          + (f" by {citation.author}" if citation.author else "")
                          + ": it may be a work the corpus does not hold, or one that does not exist",
                          version=index.version)
    if len(works) > 1:
        found = [(w, _in_work(w, citation)) for w in works]
        hits = [(w, f) for w, f in found if f.rows]
        authors = {w.author for w in works}
        if len(hits) > 1 or (hits and len(authors) > 1):
            # Several authors' works fit the title: which holds the place does not say which
            # was meant. One author's works (a work stored one book per document) can decide.
            return Resolution("ambiguous", f"'{citation.work}' fits {len(works)} works by "
                                           f"{len(authors)} author(s); name the author or the full title",
                              candidates=tuple(w.key for w in works[:MAX_CANDIDATES]), version=index.version)
        if not hits:  # none holds the place: the most telling failure among them
            work, f = min(found, key=lambda wf: _FAILURE_ORDER.index(wf[1].outcome)
                          if wf[1].outcome in _FAILURE_ORDER else len(_FAILURE_ORDER))
            if f.outcome == "ambiguous":
                return Resolution("ambiguous", f.reason, work_key=work.key, candidates=f.candidates,
                                  locator_norm=f.locator_norm, version=index.version)
            others = ", ".join(w.key for w, _ in found[:MAX_CANDIDATES])
            return Resolution(f.outcome, f"{f.reason} (checked {len(found)} works named '{citation.work}': {others})",  # type: ignore[arg-type]
                              work_key=work.key, candidates=tuple(w.key for w, _ in found[:MAX_CANDIDATES]),
                              locator_norm=f.locator_norm, version=index.version)
        work, f = hits[0]
    else:
        work = next(iter(works))
        f = _in_work(work, citation)
    if f.rows and (risk := NUMBERING_RISK.get(work.key)) and not risk[1].search(
            " ".join(x for x in (citation.locator, citation.raw, citation.work) if x)):
        return Resolution("ambiguous", risk[0], work_key=work.key, locator_norm=f.locator_norm, version=index.version)
    collections = {r.passage_id: r.collection for r in f.rows}
    if not f.rows and not citation.author and (other := _alias_holding(index, citation, work)) is not None:
        # "De Trinitate XV.2": the work titled exactly so (Hilary's) has no book XV; the work the
        # Latin title also names (Augustine's On the Holy Trinity) does. Either may be meant.
        return Resolution("ambiguous", f"'{citation.work}' is the title of {work.title} ({work.author or 'no author'}), "
                                       f"which has no {f.locator_norm or citation.locator}, and also names "
                                       f"{other.title} ({other.author or 'no author'}), which does: name the author",
                          candidates=(work.key, other.key), version=index.version)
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


def _alias_holding(index: CitationIndex, citation: Citation, work: Work) -> Work | None:
    """Another held work an alias of the cited title names, when it holds the cited place."""
    k = title_key(citation.work)
    for alt in OTHER_NAMES.get(k, ()):
        for key in index._by_name.get(alt, []):
            other = index.works[key]
            if other.key != work.key and _in_work(other, citation).rows:
                return other
    return None


# --- exact-reference questions ------------------------------------------------------------

_BIBLE_Q = re.compile(r"^\s*((?:[1-4]|i{1,3}|iv)?\s*[A-Za-z][A-Za-z ]*?)\.?\s+(\d+(?:\s*:\s*\d+)?(?:\s*[-–]\s*\d+(?:\s*:\s*\d+)?)?)\s*$", re.I)
_CCC_Q = re.compile(r"^\s*(?:ccc|catechism(?: of the catholic church)?)\s*,?\s*(?:§§?|para\.?|n\.?|no\.?)?\s*(\d+(?:\s*[-–]\s*\d+)?)\s*$", re.I)
_CIC_Q = re.compile(r"^\s*(?:cic|code of canon law)?\s*,?\s*(?:can\.?|canon)\s*(\d+)\s*$", re.I)
_SUMMA_Q = re.compile(r"^\s*(?:summa theologiae|summa theologica|summa|st|s\.\s*th\.)\b[\s,]*(.+)$", re.I)
# The whole rest of an exact Summa reference: an optional part, then "q. N" (with article and
# section) or the compact "N.N"; nothing else.
_SUMMA_PLACE = re.compile(
    r"(?:(?:i-ii|i-iiae|ia-?iiae|1a-?2ae|ii-ii|ii-iiae|iia-?iiae|2a-?2ae|iii|iiia|3a|ia|1a|i|suppl\.?)[\s,]+)?"
    r"(?:q\.?\s*\d+(?:[\s,]+a\.?\s*\d+)?(?:[\s,]+(?:co\.?|ad\s*\d+|obj\.?\s*\d+|sed contra|prologue))?"
    r"|\d+\s*\.\s*\d+(?:\s*\.\s*\d+)?)")


def parse_reference(question: str, index: CitationIndex) -> Citation | None:
    """The citation a question consists of, when the whole question is one reference
    ("Romans 8:28", "Summa Theologiae I, q. 2, a. 3", "CCC 2559", "Can. 1055", "City of
    God, Book XIX, chapter 13"); None for anything else, whether or not it resolves."""
    q = question.strip().rstrip("?.")
    if m := _CCC_Q.match(q):
        return Citation(1, "ccc", m.group(1), raw=question)
    if m := _CIC_Q.match(q):
        return Citation(1, "cic", f"Can. {m.group(1)}", raw=question)
    if (m := _SUMMA_Q.match(q)) and _SUMMA_PLACE.fullmatch(fold(m.group(1)).strip(" ,.;:")):
        return Citation(1, "summa", m.group(1), raw=question)
    if (m := _BIBLE_Q.match(q)) and bib.book(m.group(1)):
        return Citation(1, bib.book(m.group(1)) or "", m.group(2), raw=question)
    # "<work title>, <place>" for a work the index holds
    best = max((w for w in index.works.values() if fold(q).startswith(fold(w.title))),
               key=lambda w: len(w.title), default=None)
    if best:
        rest = q[len(best.title):].lstrip(" ,:;—-–")
        if rest and loc.outline(rest) and len(re.sub(r"[\s,.;:·§]+", " ", rest).split()) <= 8 and not re.search(
                r"\b(what|why|how|who|does|is|are|say|said|teach)\b", fold(rest)):
            return Citation(1, best.key, rest, raw=question)
    return None


def is_exact_reference(question: str, index: CitationIndex) -> bool:
    return parse_reference(question, index) is not None
