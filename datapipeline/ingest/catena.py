"""Aquinas's Catena Aurea on Matthew and Mark (corpus cleanup 5.6b, #207), from CCEL
ThML (the Oxford translation, 1841-1842, edited by Newman).

The Catena is a chain of quotations from the Fathers on each verse of a Gospel. Each
quotation opens with the name Aquinas gives its author, as the Oxford translation prints
it ("Chrys., Hom. in Matt., Hom. ii:", "Rabanus:", "Gloss. ord.:"), and a paragraph with
no name continues the quotation before it. Each quotation is attributed to the Father
quoted (Decision log "Catena Aurea"): the name leaves the text and becomes the passage's
`passage_author` (2.2a), so a card reads "Chrysostom, quoted in Aquinas's Catena Aurea".
A passage holds one Father's consecutive quotations on one verse, never two Fathers.

This module reads a paragraph's author (`AUTHORS`, the abbreviation table) and the text
a passage keeps of it (`read`), for the adapter (`ingest.theologians`) and the checks'
extractor (`checks.source_text`) alike.
"""
from __future__ import annotations

import re

FILES = frozenset({"aquinas-catena1.xml", "aquinas-catena2.xml"})

# Quotations rule A leaves out (Decided by Carter on 5 Oct 2026, accepting R1:
# `registry/rule_a_R1.json`): the Opus imperfectum in Matthaeum, an Arian commentary the
# Catena credits to Chrysostom; Origen, condemned by name (Constantinople II, 553);
# Theophylact, a Byzantine archbishop writing after 1054; and Josephus, no Christian.
OPUS_IMPERFECTUM = "Pseudo-Chrysostom (Opus imperfectum)"
ORIGEN = "Origen"
THEOPHYLACT = "Theophylact"
JOSEPHUS = "Josephus"
# Held out until Carter decides (`NEEDS-CARTER.md`): Eusebius, whom Nicaea II calls "a
# patron of the heresy of Arius" (Session VI) without anathematizing him, and "Theod.",
# whom the Oxford editors could not find ("non occ.") and who may be Theodore of
# Mopsuestia, condemned by name at Constantinople II.
EUSEBIUS = "Eusebius of Caesarea"
THEODORE = "Theodore (unidentified)"
# Mark's "Pseudo-Chrys." is not the Opus imperfectum, which comments on Matthew only: the
# Oxford editors trace it to Victor of Antioch's catena on Mark ("Vict. Ant. e Cat. in
# Marc."). Carter's 5 Oct decision leaves it out with the Opus imperfectum (R1 counted it
# so); it stays out, under its own name, until he decides again (NEEDS-CARTER).
VICTOR_OF_ANTIOCH = "Pseudo-Chrysostom (Victor of Antioch's catena on Mark)"
EXCLUDED = frozenset({OPUS_IMPERFECTUM, ORIGEN, THEOPHYLACT, JOSEPHUS, EUSEBIUS, THEODORE,
                      VICTOR_OF_ANTIOCH})

# The names the Oxford translation prints, as their label begins, -> the author a card
# shows: the name the label gives (its first element), not the editors' identification
# after it, which is their note ("Severianus, ap. Chrysologum", "Ambrose, Ambrosiaster",
# "Chrys., Vict. Ant."). Its misprints ("Chyrs.", "Psuedo-Chrys.", "Theophlyact",
# "Origin") read as the names they misspell.
AUTHORS: dict[str, str] = {
    "Pseudo-Chrys": OPUS_IMPERFECTUM, "Pseudo-Chyrs": OPUS_IMPERFECTUM,
    "Psuedo-Chrys": OPUS_IMPERFECTUM,
    "Chrysostom": "Chrysostom", "Chrys": "Chrysostom", "Chyrs": "Chrysostom",
    "Chrysologus": "Peter Chrysologus", "Chrysol": "Peter Chrysologus",
    "Severianus": "Severian of Gabala",
    "Pseudo-Augustine": "Pseudo-Augustine", "Pseudo-Aug": "Pseudo-Augustine",
    "Psuedo-Aug": "Pseudo-Augustine",
    "Augustine": "Augustine", "Aug": "Augustine",
    "Pseudo-Jerome": "Pseudo-Jerome", "Jerome": "Jerome",
    "Pseudo-Origen": "Pseudo-Origen", "Origen": ORIGEN, "Origin": ORIGEN,
    "Pseudo-Athan": "Pseudo-Athanasius",
    "Pseudo-Dionysius": "Pseudo-Dionysius", "Dionysius": "Pseudo-Dionysius",
    "Dionys": "Pseudo-Dionysius",
    "Remigius": "Remigius of Auxerre", "Remig": "Remigius of Auxerre",
    "Hilary": "Hilary of Poitiers", "Hil": "Hilary of Poitiers",
    "Rabanus": "Rabanus Maurus", "Raban": "Rabanus Maurus",
    "Gregory Nyss": "Gregory of Nyssa", "Greg. Nyss": "Gregory of Nyssa",
    "Gregory": "Gregory the Great", "Greg": "Gregory the Great",
    "Gloss. ord": "Glossa Ordinaria", "Gloss. Ordinaria": "Glossa Ordinaria",
    "Gloss. interlin": "Glossa Interlinearis", "Gloss": "The Gloss",
    "Ambrosiaster": "Ambrosiaster", "Ambrose": "Ambrose",
    "Leo": "Leo the Great", "Bede": "Bede", "Cyprian": "Cyprian",
    "Cassian": "John Cassian", "Haymo": "Haymo of Auxerre",
    "Cyril of Alexandria": "Cyril of Alexandria", "Cyril": "Cyril of Alexandria",
    "Isidore": "Isidore of Seville", "Isid": "Isidore of Seville",
    "Theodotus": "Theodotus of Ancyra",
    "Damascenus": "John of Damascus", "Damasc": "John of Damascus",
    "Damas": "John of Damascus",
    "Gennadius": "Gennadius of Marseilles", "Maximus": "Maximus of Turin",
    "Nemesius": "Nemesius of Emesa", "Petrus Alfonsus": "Petrus Alfonsi",
    "Paschasius": "Paschasius Radbertus", "Lanfranc": "Lanfranc", "Anselm": "Anselm",
    "The Council of Ephesus": "Council of Ephesus",
    "Second Council of Constantinople": "Second Council of Constantinople",
    "Theophylact": THEOPHYLACT, "Theophlyact": THEOPHYLACT, "Theophyact": THEOPHYLACT,
    "Theod": THEODORE, "Titus": "Titus of Bostra",
    "Josephus": JOSEPHUS, "Euseb": EUSEBIUS,
}
_KEYS = sorted(AUTHORS, key=len, reverse=True)
_NAMES = "|".join(re.escape(k) for k in _KEYS)
# A name, then the source the Oxford editors give for it ("Hom. in Matt., Hom. ii"),
# then a colon: "Chrys., Hom. in Matt., Hom. ii: Or he therefore …". A name with no
# source may end in a semicolon or a closing quote, as the file sometimes prints it
# ("Chrys.; That", "Pseudo-Jerome; Or", "Chrys.” Because").
# Case is not significant: the file prints some names in capitals ("HILARY; Or").
# The source ends at a colon before a space or a stop, not inside a reference it holds
# ("Jerome, Hosea 6:5: This text"); a stop the file prints after the colon goes with it
# ("Chrys.:. This was", "Hilary:; The").
_LABEL = re.compile(rf"^({_NAMES})\b\.?(?:(?P<source>(?:[^:]|:(?![\s.;])){{0,160}}?)\s*:(?=[\s.;]|$)"
                    rf"|\s*[;\u201d])[\s.;]*", re.IGNORECASE)
_BY_CASE = {k.casefold(): v for k, v in AUTHORS.items()}
# A second quotation's name inside a paragraph, after a sentence end: "… the whole.
# Theophylact: And when he has sold it …". Only with its colon, so Contra Faustum's
# speakers ("Augustine; Matthew does no more …") stay in the text.
_INNER = re.compile(rf"(?<=[.?!\u201d\u2019])\s+(?=(?:{_NAMES})\b\.?[^:\n]{{0,160}}?\s*:\s)")
# The same name straight after an editor's note that follows a sentence end: "Peter.”
# [John 1:42] Chrys.: And pursuing …".
_INNER_AFTER_NOTE = re.compile(rf"^\s*(?=(?:{_NAMES})\b\.?[^:\n]{{0,160}}?\s*:\s)")
_SENTENCE_END = re.compile(r"[.?!\u201d\u2019]\s*$")


# A name alone, which an editor's note follows in place of the colon ("Cyril [ed. note:
# … ]", "Gloss [ed. note …]").
_NAME_ONLY = re.compile(r"^(" + "|".join(re.escape(k) for k in _KEYS) + r")\b\.?\s*$",
                        re.IGNORECASE)


def label(text: str) -> tuple[str, int] | None:
    """The author a paragraph's opening name gives, and where its own text starts; None
    for a paragraph that continues the quotation before it."""
    m = _LABEL.match(text)
    if not m:
        return None
    return _BY_CASE[m.group(1).casefold()], m.end()


# --------------------------------------------------------------------------- reading

from dataclasses import dataclass, field  # noqa: E402

# Text the file breaks, by paragraph id: (as the file reads, as it should read). A page
# marker left in a Mark paragraph; a name in Matthew 25 printed with a comma for its colon.
TEXT_FIXES = {"iii.xi-p34": (("[p 223\u201d /&gt; ", ""),),
              "ii.xxv-p14": (("Chrys., Hom. lxxviii, In", "Chrys., Hom. lxxviii: In"),),
              "ii.i-p96": (("Remig. Christ is also Booz", "Remig.: Christ is also Booz"),),
              "ii.xviii-p161": (("Chrys. That none", "Chrys.: That none"),),
              # Two sources ending in a semicolon for their colon.
              "ii.i-p331": (("Jerome, in Isa 7:14; Since", "Jerome, in Isa 7:14: Since"),),
              "ii.i-p341": (("Jerome, in Isa 7:14; The LXX", "Jerome, in Isa 7:14: The LXX"),),
              # A name, then its source after a second colon.
              "ii.vi-p320": (("Chrys.: Hom., xxii:", "Chrys., Hom., xxii:"),),
              "iii.i-p12": (("Jerome: Hierom. ad Pammach, Epist 57:",
                             "Jerome, Hierom. ad Pammach, Epist 57:"),),
              "ii.xxvi-p104": (("REMIG. But", "REMIG.: But"),),
              "ii.xx-p84": (("City of God, xviii, 49 In His", "City of God, xviii, 49: In His"),),
              # An editor's note in Matthew 1 the file never closes; it ends after the
              # Hebrew.
              "ii.i-p100": (("Lofty from \u05e8\u05d5\u05bc\u05dd, for",
                             "Lofty from \u05e8\u05d5\u05bc\u05dd] for"),),
              # Another: the editor's etymology ends at the reference, and his "as if from"
              # after Remigius's "satiety" is his too.
              "ii.i-p136": (("Gen 21:28-31. \u201csatiety\u201d as if from \u05e9\u05c2\u05d1\u05e2,",
                             "Gen 21:28-31.] \u201csatiety\u201d [as if from \u05e9\u05c2\u05d1\u05e2,]"),),
              # Verse numbers the file misprints: "l." and "3l." for 1 and 31, a comma or
              # no stop after the number, and "[30]", which would read as a note.
              **{f"ii.{c}-p1": (("l. ", "1. "),) for c in ("xiv", "xvii", "xviii", "xix",
                                                           "xxi", "xxiv")},
              "ii.xiii-p158": (("3l. ", "31. "),),
              "ii.xii-p71": (("21, And", "21. And"),),
              "ii.xiii-p159": (("32, Which", "32. Which"),),
              "ii.xv-p164": (("33, And", "33. And"),),
              "ii.xxiv-p191": (("[30] ", "30. "),),
              "ii.xxvii-p299": (("65 Pilate", "65. Pilate"),),
              "ii.xxvii-p300": (("66 So", "66. So"),),
              # A reference at the end of a bracketed passage, its own bracket lost.
              "ii.xxvi-p220": (("praise the Lord.\u201d Ps 22:26]",
                                "praise the Lord.\u201d [Ps 22:26]]"),)}
# A Gospel verse heading its quotations: "Ver. 1. The book of the generation …", or in
# the last chapters of Matthew a run of numbered lines ("1. “Then shall …", "2. And
# five of them …").
_VERSE = re.compile(r"^(?:Ver\.\s?)?(\d+)(?:\s?[-–]\s?(\d+))?[.:]\s")


def _verse_label(lemma: list) -> str | None:
    numbers = []
    for para in lemma:
        m = _VERSE.match(para.text)
        if m:
            numbers += [m.group(1)] + ([m.group(2)] if m.group(2) else [])
    if not numbers:
        return None
    return f"Ver. {numbers[0]}" if numbers[0] == numbers[-1] else \
        f"Ver. {numbers[0]}\u2013{numbers[-1]}"


@dataclass
class Para:
    """One paragraph as a passage keeps it: its id and class, and its text as pieces,
    ("text", …) or ("note", …) in order (the Oxford editors' bracketed notes and
    references, rule G)."""
    pid: str
    cls: str | None
    pieces: list = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(t for kind, t in self.pieces if kind == "text").strip()

    @property
    def notes(self) -> list[str]:
        return [t.strip() for kind, t in self.pieces if kind == "note" and t.strip()]


@dataclass
class Group:
    """A passage's worth of a chapter: one author's consecutive quotations on one verse,
    after the verse it opens with, if any."""
    author: str
    verse: str | None
    lemma: list
    paras: list[Para] = field(default_factory=list)


# An editor's note, which a bracket opening so always is: "[ed. note: …]", "[margin note:
# …]", "[marg. note …]".
_EDITORS_NOTE = re.compile(r"^\s*(?:ed\.?|editor'?s?|marg(?:in)?\.?)\s*note", re.IGNORECASE)


def _flat(p) -> str:
    return " ".join("".join(p.itertext()).split())


def _pieces(paras, labelled_at) -> list[Para]:
    """The paragraphs with their brackets read: a bracket that opens with a name, or
    straight after one, is Catena text the editors bracketed (passages not in the early
    editions; its brackets go); any other is an editor's note, which may hold brackets of
    its own and run on over paragraphs (a paragraph wholly inside one is no text)."""
    out: list[Para] = []
    in_note = kept = False
    depth = 0
    for p in paras:
        text = _flat(p)
        for printed, read in TEXT_FIXES.get(p.get("id"), ()):
            text = text.replace(printed, read)
        para = Para(p.get("id"), _cls(p))
        buf, k = "", 0
        while k < len(text):
            c = text[k]
            if in_note:
                if c == "]" and depth == 0:
                    para.pieces.append(("note", buf))
                    buf, in_note = "", False
                else:
                    depth += {"[": 1, "]": -1}.get(c, 0)
                    buf += c
            elif c == "[":
                head = "".join(t for kind, t in para.pieces if kind == "text") + buf
                after_name = (named := labelled_at(head.lstrip() + "\0")) is not None \
                    and named >= len(head.lstrip())
                if not kept and not _EDITORS_NOTE.match(text[k + 1:]) \
                        and (labelled_at(text[k + 1:]) is not None or after_name):
                    kept = True
                else:
                    para.pieces.append(("text", buf))
                    buf, in_note = "", True
            elif c == "]" and kept:
                kept = False
            else:
                buf += c
            k += 1
        para.pieces.append(("note" if in_note else "text", buf))
        if in_note:
            buf = ""
        out.append(para)
    return out


def _strip(para: Para, n: int) -> None:
    """Take the first n characters of the paragraph's text away (its name and source)."""
    joined = "".join(t for kind, t in para.pieces if kind == "text")
    lead = len(joined) - len(joined.lstrip())
    n += lead
    pieces = []
    for kind, t in para.pieces:
        if kind == "text" and n:
            cut = min(n, len(t))
            t, n = t[cut:], n - cut
        pieces.append((kind, t))
    para.pieces = pieces


# Quotations the file classes as verse text (Mark 11 and 15).
_NOT_VERSES = frozenset({"iii.xi-p11", "iii.xv-p57"})


def _cls(p) -> str | None:
    """A paragraph's class as read: "scripture" for a verse, "normal" for a quotation,
    which a paragraph with no class is too (Matthew's quotations that open a section
    after a rule)."""
    if p.get("id") in _NOT_VERSES or p.get("class") is None:
        return "normal"
    return p.get("class")


# Which of two Fathers of one name a quotation is, by paragraph id: the letters "Epist.
# lib. iv. 166" are Isidore of Pelusium's (Isidore of Seville left no such collection).
_AUTHOR_BY_PARAGRAPH = {"ii.i-p34": "Isidore of Pelusium"}
# A paragraph with no name straight after a verse continues the Father before the verse
# only where listed (Matthew 1, after verses 6-8, the Gloss's count of the generations);
# any other stops the build.
_CONTINUES_ACROSS_VERSE = frozenset({"ii.i-p110"})
# Contra Faustum's speaker lines (Matthew 5), which open with Augustine's name and keep
# it: Augustine answers Faustus, whose words he quotes, all under Augustine's name.
_SPEAKERS = frozenset({"ii.v-p199", "ii.v-p201", "ii.v-p206"})


def _name(para: Para) -> str | None:
    """The author the paragraph's opening name gives, the name and source taken out of
    its text (a speaker's left in); None for a paragraph that continues."""
    named = label(para.text)
    head = [t for kind, t in para.pieces[:2]]
    if not named and len(para.pieces) > 1 and para.pieces[1][0] == "note" \
            and (m := _NAME_ONLY.match(head[0].strip())):
        named = _BY_CASE[m.group(1).casefold()], len(head[0].strip())
    if not named:
        return None
    if para.pid not in _SPEAKERS:
        _strip(para, named[1])
    return _AUTHOR_BY_PARAGRAPH.get(para.pid, named[0])


def _split(para: Para) -> list[Para]:
    """The paragraph cut before each second quotation's name in it (`_INNER`): the
    parts after the first take ids `<id>.2`, `<id>.3`."""
    parts = [Para(para.pid, para.cls)]
    for k, (kind, text) in enumerate(para.pieces):
        if kind != "text":
            parts[-1].pieces.append((kind, text))
            continue
        before = "".join(t for kd, t in para.pieces[:k] if kd == "text")
        if k and para.pieces[k - 1][0] == "note" and _SENTENCE_END.search(before) \
                and (m := _INNER_AFTER_NOTE.match(text)):
            parts.append(Para(f"{para.pid}.{len(parts) + 1}", para.cls))
            text = text[m.end():]
        at = 0
        for m in _INNER.finditer(text):
            parts[-1].pieces.append(("text", text[at:m.start()]))
            parts.append(Para(f"{para.pid}.{len(parts) + 1}", para.cls))
            at = m.end()
        parts[-1].pieces.append(("text", text[at:]))
    return parts


def _authored(div) -> list[tuple[Para, str | None]]:
    """A Gospel chapter's verses and quotations in order, each quotation with the author
    its own name gives (None where it continues the one before)."""
    paras = [p for p in div if p.tag == "p" and _cls(p) in ("normal", "scripture")]
    mark = (div.get("id") or "").startswith("iii.")
    out = []
    for para in _pieces(paras, lambda rest: (label(rest) or (None, None))[1]):
        if para.cls == "scripture":
            out.append((para, None))
            continue
        first = _name(para)
        parts = _split(para)
        named = [(parts[0], first)] + [(part, _name(part)) for part in parts[1:]]
        out += [(part, VICTOR_OF_ANTIOCH if mark and who == OPUS_IMPERFECTUM else who)
                for part, who in named]
    return out


def read_chapter(div) -> list[Group]:
    """A Gospel chapter's passages. A paragraph with no name continues the quotation
    before it, across a verse; a paragraph of an editor's note alone gives its note to
    the one before; an excluded author's quotations, notes and all, are left out, and a
    verse whose quotations are all left out (or which ends a chapter with none) heads no
    passage."""
    groups: list[Group] = []
    author, verse, lemma = None, None, []
    current: Group | None = None
    missing = []
    last_scripture = False
    pending: list[str] = []            # an editor's note after a verse, for what follows
    for para, named in _authored(div):
        if para.cls == "scripture":
            if not last_scripture:
                lemma, verse = [], None
            last_scripture = True
            lemma.append(para)
            verse = _verse_label(lemma) or verse
            current = None
            continue
        if last_scripture and not named and para.text \
                and para.pid not in _CONTINUES_ACROSS_VERSE:
            missing.append(para.pid)
        last_scripture = False
        author = named or author
        if author is None:
            missing.append(para.pid)
            continue
        if author in EXCLUDED:
            current = None
            continue
        if not para.text:
            if para.notes:                 # an editor's note alone
                target = current.paras[-1] if current and current.paras else None
                if target is not None:
                    target.pieces += [("note", n) for n in para.notes]
                else:
                    pending += para.notes
            continue
        if current is None or current.author != author:
            current = Group(author, verse, lemma)
            lemma = []
            groups.append(current)
        if pending:
            para.pieces = [("note", n) for n in pending] + para.pieces
            pending = []
        current.paras.append(para)
    if missing:
        raise ValueError(f"catena: no author for {', '.join(missing)}")
    return groups


def source_paragraphs(div) -> list[tuple[str, str, list[str], str]]:
    """A Gospel chapter's paragraphs as the checks read them (`checks.source_text`):
    (id, the text a passage keeps of it, its editor's notes, region): "body" for a verse
    or a kept quotation, "excluded" for a quotation rule A leaves out."""
    out = []
    author = None
    for para, named in _authored(div):
        author = named or author
        region = "excluded" if para.cls == "normal" and author in EXCLUDED else "body"
        out.append((para.pid, para.text, para.notes, region))
    return out
