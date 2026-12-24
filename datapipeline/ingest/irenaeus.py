"""Irenaeus's Demonstration of the Apostolic Preaching, J. Armitage Robinson's translation
from the Armenian (SPCK, Translations of Christian Literature, 1920), as CCEL transcribes it
(`irenaeus-demonstr.xml`; 5.6a, from the expansion sweep's section 5). Read through
`church_fathers.NPNF_WORKS` (style "irenaeus"): the text only, the hundred numbered
sections in one chapter, as the book prints them; Robinson's preface, introduction,
notes, "Additional Note" and indexes are not read (rule G).

CCEL's transcription was read against three scans of the 1920 printing (Internet Archive
`stirenusdemons00irenuoft`, `demonstrationofa00iren`, `StIrenaeus`), word by word. Where all
three scans agree against it, the print is followed (`prepare`):

- `FIXES`: words it misread or dropped ("any Lord" for "my Lord", "tithe" for "time",
  "that they should longer be able" for "should no longer"), and note marks it set as
  words ("the flesh a that was");
- `SECTION_NUMBERS`: the sixteen section numbers it left off ("2." to "98.");
- `MARGIN_REFERENCES`: the Scripture references the book prints in its margin, which it
  set into the sentences in parentheses ("(Acts vii. 3)").

Its American spelling ("labor", "Counselor") and its modern forms of a few old ones
("forgot" for "forgat", "bore" for "bare", "show" for "shew") are kept, as for CCEL's
other volumes.
"""
from __future__ import annotations

import re

FILE = "irenaeus-demonstr.xml"

# (paragraph id, as CCEL prints it, as the book prints it): each must occur once in the
# paragraph's text outside its notes.
FIXES = (
    ("iv-p5", "in its all", "in us all"),
    ("iv-p6", "in a new way a upon", "in a new way upon"),
    ("iv-p8", "fromh", "from"),
    ("iv-p21", "Apostate: a but", "Apostate: but"),
    ("iv-p28", "should longer", "should no longer"),
    ("iv-p29", "process of tithe", "process of time"),
    ("iv-p43", "And his our Lord", "And this our Lord"),
    ("iv-p43", "the flesh a that", "the flesh that"),
    ("iv-p44", "believe not God", "believe not in God"),
    ("iv-p51", "how in very truth", "now in very truth"),
    ("iv-p53", "said unto any Lord", "said unto my Lord"),
    ("iv-p53", "on any right hand", "on my right hand"),
    ("iv-p53", "in gloriousness", "ingloriousness"),
    ("iv-p54", "Thou art any Son", "Thou art my Son"),
    ("iv-p56", "son is servant", "son is the servant"),
    ("iv-p70", "corneth", "cometh"),
    ("iv-p72", "in me the eyes", "in mist the eyes"),
    ("iv-p73", "other seen", "other men"),
    ("iv-p85", "upon any vesture", "upon my vesture"),
    ("iv-p87", "in any thirst", "in my thirst"),
    ("iv-p67", "62.Wherefore", "62. Wherefore"),
    ("iv-p88", "among then", "among them"),
    ("iv-p92", "all the hangeth", "all the law hangeth"),
    ("iv-p102", "path filled", "hath filled"),
    ("iv-p105", "they. accept", "they accept"),
    # Found in review: a word CCEL added (Robinson's introduction quotes the line as the
    # scans read it), and four compounds CCEL split, one with a stray space.
    ("iv-p50", "who has said", "who said"),
    ("iv-p37", "first formed", "first-formed"),
    ("iv-p44", "god fearing", "godfearing"),
    ("iv-p92", "much speaking", "much-speaking"),
    ("iv-p102", "four- footed", "four-footed"),
)

# The numbers the book prints at the head of these sections, by paragraph.
SECTION_NUMBERS = {
    "iv-p2": 2, "iv-p4": 4, "iv-p6": 6, "iv-p7": 7, "iv-p15": 12, "iv-p26": 21,
    "iv-p30": 25, "iv-p35": 30, "iv-p36": 31, "iv-p44": 39, "iv-p80": 75, "iv-p84": 79,
    "iv-p86": 81, "iv-p92": 87, "iv-p101": 96, "iv-p103": 98,
}

# The book's margin references CCEL set in parentheses inside the text, by paragraph.
MARGIN_REFERENCES = {
    "iv-p29": ("(Acts vii. 3)", "(Rom. iv. 3)"),
    "iv-p40": ("(cf. Rom. iv. 3)",),
    "iv-p50": ("(Acts vii. 49)",),
    "iv-p52": ("(Ps. xlv. 6 f.)",),
    "iv-p68": ("(Micah v. 2)",),
    "iv-p70": ("(Isa. lxii. 11, Zech. ix. 9)",),
    "iv-p72": ("(Isa. liii. 4)",),
    "iv-p79": ("(Cf. Acts iv 25 ff.)",),
    "iv-p84": ("(Ps. cxix 120; xxii. 16.)",),
    "iv-p86": ("(Zech. xi. 13)",),
    "iv-p87": ("(Cf. Joh. xix. 29)",),
    "iv-p88": ("(Ps. lxviii 17)",),
    "iv-p91": ("(Isa. lii. 7)",),
    "iv-p92": ("(Cf. Isa. x. 23)",),
    "iv-p98": ("(Hos. ii. 23, i. 10)",),
    "iv-p100": ("(Cf. Rom. x. 19)", "(Cf. Rom xiii. 10)"),
}


def _runs(p):
    """The paragraph's text pieces outside its notes, as (element, attribute) pairs."""
    out = []

    def walk(e):
        if e.tag == "note":
            return
        out.append((e, "text"))
        for c in e:
            walk(c)
            out.append((c, "tail"))
    walk(p)
    return out


def _replace(p, old: str, new: str, *, space: bool = False) -> None:
    """Replace `old` (whitespace-insensitive; with `space`, also the spaces before it) once
    in the paragraph's text outside its notes. A match across pieces is cut from each, and
    `new` goes where it starts."""
    runs = _runs(p)
    texts = [getattr(e, a) or "" for e, a in runs]
    pattern = re.compile((r"\s*" if space else "") + r"\s+".join(map(re.escape, old.split())))
    found = list(pattern.finditer("".join(texts)))
    if len(found) != 1:
        raise ValueError(f"{p.get('id')}: {old!r} found {len(found)} times")
    start, end = found[0].span()
    at = 0
    for (e, a), t in zip(runs, texts):
        lo, hi = at, at + len(t)
        at = hi
        if hi <= start or lo >= end:
            continue
        head = t[:start - lo] if start > lo else ""
        tail = t[end - lo:] if end < hi else ""
        setattr(e, a, head + (new if lo <= start else "") + tail)


def prepare(root, parent_map) -> None:
    """Follow the print where CCEL's transcription departs from it (module docstring)."""
    paragraphs = {p.get("id"): p for p in root.iter("p") if p.get("id")}
    for pid, old, new in FIXES:
        _replace(paragraphs[pid], old, new)
    for pid, refs in MARGIN_REFERENCES.items():
        for ref in refs:
            _replace(paragraphs[pid], ref, "", space=True)
    for pid, number in SECTION_NUMBERS.items():
        p = paragraphs[pid]
        if re.match(r"\s*\d+\.", "".join(p.itertext())):
            raise ValueError(f"{pid} already opens with a number")
        p.text = f"{number}. " + (p.text or "").lstrip()
