"""The Catechism of Pius X: the Compendium of Christian Doctrine he prescribed in 1905, in the
English of Monsignor John Hagan.

Hagan printed it in pieces inside *A Compendium of Catechetical Instruction* (4 volumes, New York:
Benziger, 1928), each set of questions before the instructions that explain it. His
preface is dated 1911; the 1928 printing has his note on the Code of Canon Law of 1917. Only the
catechism's own pages are read, from four frozen OCR texts, `ocr/texts/hagan-pius-x-catechism-1`
to `-4`, and its questions on the gifts of the Holy Ghost, which stand in a note under an
instruction (volume 1, p. 261). That book leaves out what the original has on the feasts, the
history of religion, the daily prayers and civil marriage.

The questions bear no numbers. `CHAPTERS` names each set in the order printed, with the headings
that stand over it; a heading it does not hold, or one out of its place, is refused. A passage
holds whole questions of one chapter, as the Baltimore Catechism's do (`baltimore_catechism.pack`).
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import headings  # noqa: E402
from identity import anchor as make_anchor  # noqa: E402
from ingest.baltimore_catechism import Chapter, Unit, pack  # noqa: E402
from ingest.scan_text import read_paragraphs  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# The OCR work of each volume, and its Internet Archive scan.
VOLUMES = {
    "hagan-pius-x-catechism-1": "compendiumofcate0001revm_202603",
    "hagan-pius-x-catechism-2": "compendiumofcate0002revm_20260323_0047",
    "hagan-pius-x-catechism-3": "compendiumofcate0003revm",
    "hagan-pius-x-catechism-4": "compendiumofcate0004revm",
}
SOURCE_KEY = "catechism/catechism-of-pius-x"
TITLE = "Catechism of Pius X"
YEAR = 1905
QUESTIONS = 922
NOTE = ("Catechism of Pius X, a historical catechism (1905); for current teaching and Church law "
        "see the Catechism of the Catholic Church")

_CREED = "Article of the Creed"
# Each chapter's label, and the headings printed over it.
CHAPTERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Preliminary Lesson, Christian Doctrine and Its Principal Parts",
     ("PRELIMINARY LESSON", "ON CHRISTIAN DOCTRINE AND ITS PRINCIPAL PARTS")),
    ("The Creed in General",
     ("THE SYMBOL OF THE APOSTLES, COMMONLY CALLED THE", "CREED", "THE CREED IN GENERAL")),
    (f"First {_CREED}, God the Father Almighty",
     ("THE FIRST ARTICLE OF THE CREED", "1. GOD THE FATHER ALMIGHTY")),
    (f"First {_CREED}, Creation",
     ("THE FIRST ARTICLE OF THE CREED—Continued", "2. ON THE CREATION")),
    (f"First {_CREED}, The Angels", ("3. THE ANGELS",)),
    (f"First {_CREED}, Man", ("4. MAN",)),
    (f"Second {_CREED}", ("THE SECOND ARTICLE OF THE CREED",)),
    (f"Third {_CREED}", ("THE THIRD ARTICLE OF THE CREED",)),
    (f"Fourth {_CREED}", ("THE FOURTH ARTICLE OF THE CREED",)),
    (f"Fifth {_CREED}", ("THE FIFTH ARTICLE OF THE CREED",)),
    (f"Sixth {_CREED}", ("THE SIXTH ARTICLE OF THE CREED",)),
    (f"Seventh {_CREED}", ("THE SEVENTH ARTICLE OF THE CREED",)),
    (f"Eighth {_CREED}", ("THE EIGHTH ARTICLE OF THE CREED",)),
    ("The Gifts of the Holy Ghost", ("THE GIFTS OF THE HOLY GHOST",)),
    (f"Ninth {_CREED}, The Church in General",
     ("THE NINTH ARTICLE OF THE CREED", "1. THE CHURCH IN GENERAL")),
    (f"Ninth {_CREED}, The Church in Particular", ("2. THE CHURCH IN PARTICULAR",)),
    (f"Ninth {_CREED}, The Church Teaching and the Church Taught",
     ("3. THE CHURCH TEACHING AND THE CHURCH TAUGHT",)),
    (f"Ninth {_CREED}, The Pope and the Bishops", ("4. THE POPE AND THE BISHOPS",)),
    (f"Ninth {_CREED}, The Communion of Saints",
     ("THE NINTH ARTICLE OF THE CREED—Continued", "I. THE COMMUNION OF SAINTS")),
    (f"Ninth {_CREED}, Those Outside the Communion of Saints",
     ("II. THOSE OUTSIDE THE COMMUNION OF SAINTS",)),
    (f"Tenth {_CREED}", ("THE TENTH ARTICLE OF THE CREED",)),
    (f"Eleventh {_CREED}", ("THE ELEVENTH ARTICLE OF THE CREED",)),
    (f"Twelfth {_CREED}", ("THE TWELFTH ARTICLE OF THE CREED",)),
    ("The Sacraments in General, Their Nature",
     ("THE SACRAMENTS IN GENERAL", "1. NATURE OF THE SACRAMENTS")),
    ("The Sacraments in General, Grace",
     ("2. THE PRINCIPAL EFFECT OF THE SACRAMENTS, I.E., GRACE",)),
    ("The Sacraments in General, The Character Some Impress",
     ("3. THE CHARACTER IMPRESSED BY SOME OF THE SACRAMENTS",)),
    ("Baptism, Its Nature and Effects", ("BAPTISM", "1. NATURE AND EFFECTS OF BAPTISM")),
    ("Baptism, Its Minister", ("2. MINISTER OF BAPTISM",)),
    ("Baptism, The Rite and the Adult’s Disposition",
     ("3. THE RITE OF BAPTISM AND THE DISPOSITION OF THE ADULT WHO RECEIVES IT",)),
    ("Baptism, Its Necessity and Obligations",
     ("4. NECESSITY OF BAPTISM AND OBLIGATIONS OF THE BAPTIZED",)),
    ("Baptism, Names and Sponsors", ("5. NAMES AND SPONSORS",)),
    ("Chrism or Confirmation", ("CHRISM OR CONFIRMATION",)),
    ("The Blessed Eucharist, The Real Presence",
     ("THE BLESSED EUCHARIST", "1. THE NATURE OF THIS SACRAMENT—THE REAL PRESENCE")),
    ("The Blessed Eucharist, Its Institution and Effects",
     ("THE BLESSED EUCHARIST—(continued)",
      "2. THE INSTITUTION AND EFFECTS OF THE SACRAMENT OF THE EUCHARIST")),
    ("The Blessed Eucharist, The Dispositions for Communion",
     ("3. THE DISPOSITIONS NECESSARY TO RECEIVE HOLY COMMUNION WORTHILY",)),
    ("The Blessed Eucharist, The Way to Go to Communion", ("4. THE WAY TO GO TO COMMUNION",)),
    ("The Blessed Eucharist, The Precept of Communion", ("5. THE PRECEPT OF HOLY COMMUNION",)),
    ("The Holy Sacrifice of the Mass, Its Essence, Institution and Ends",
     ("THE HOLY SACRIFICE OF THE MASS",
      "1. THE ESSENCE, INSTITUTION AND ENDS OF THE HOLY SACRIFICE OF THE MASS")),
    ("The Holy Sacrifice of the Mass, The Way to Assist at It",
     ("2. THE WAY TO ASSIST AT HOLY MASS",)),
    ("Penance in General", ("THE SACRAMENT OF PENANCE", "1. PENANCE IN GENERAL")),
    ("Penance, Its Effects and Necessity",
     ("2. THE EFFECTS AND THE NECESSITY OF THE SACRAMENT OF PENANCE, AND THE DISPOSITIONS TO "
      "RECEIVE IT PROPERLY.",)),
    ("Penance, Examination of Conscience",
     ("THE SACRAMENT OF PENANCE—Continued", "3. EXAMINATION OF CONSCIENCE")),
    ("Penance, Sorrow", ("4. SORROW",)),
    ("Penance, Resolution of Sinning No More", ("5. RESOLUTION OF SINNING NO MORE",)),
    ("Penance, The Accusation of Sins to the Confessor",
     ("THE SACRAMENT OF PENANCE—(continued)", "6. THE ACCUSATION OF SINS TO THE CONFESSOR")),
    ("Penance, How to Make a Confession", ("7. HOW TO MAKE A CONFESSION",)),
    ("Penance, Absolution", ("8. ABSOLUTION",)),
    ("Penance, Satisfaction or Penance",
     ("THE SACRAMENT OF PENANCE—concluded", "9. SATISFACTION OR PENANCE")),
    ("Penance, Indulgences", ("10. INDULGENCES",)),
    ("Extreme Unction", ("THE SACRAMENT OF EXTREME UNCTION",)),
    ("Holy Orders", ("THE SACRAMENT OF HOLY ORDERS",)),
    ("Matrimony, Its Nature",
     ("THE SACRAMENT OF MATRIMONY", "1. NATURE OF THE SACRAMENT OF MATRIMONY")),
    ("Matrimony, Minister, Rite, Dispositions", ("2. MINISTER.—RITE.—DISPOSITIONS.",)),
    ("Matrimony, Conditions and Impediments", ("3. CONDITIONS AND IMPEDIMENTS",)),
    ("The Commandments of God in General",
     ("ON THE COMMANDMENTS OF GOD AND OF THE CHURCH", "THE COMMANDMENTS OF GOD IN GENERAL")),
    ("The First Commandment", ("ON THE COMMANDMENTS REGARDING GOD", "THE FIRST COMMANDMENT")),
    ("The Second Commandment", ("THE SECOND COMMANDMENT",)),
    ("The Third Commandment", ("THE THIRD COMMANDMENT",)),
    ("The Fourth Commandment, I", ("THE FOURTH COMMANDMENT", "(I)")),
    ("The Fourth Commandment, II", ("THE FOURTH COMMANDMENT—continued", "(II)")),
    ("The Fifth Commandment", ("THE FIFTH COMMANDMENT",)),
    ("The Sixth and Ninth Commandments", ("THE SIXTH AND NINTH COMMANDMENTS",)),
    ("The Seventh Commandment, I", ("THE SEVENTH COMMANDMENT—I.",)),
    ("The Seventh Commandment, II", ("THE SEVENTH COMMANDMENT—II",)),
    ("The Eighth Commandment", ("THE EIGHTH COMMANDMENT",)),
    ("The Tenth Commandment", ("THE TENTH COMMANDMENT.",)),
    ("The Precepts of the Church in General",
     ("CHAPTER XIII", "THE PRECEPTS OF THE CHURCH", "1.—THE PRECEPTS OF THE CHURCH IN GENERAL")),
    ("The First Precept of the Church", ("2.—THE FIRST PRECEPT OF THE CHURCH",)),
    ("The Second Precept of the Church", ("3.—THE SECOND PRECEPT OF THE CHURCH",)),
    ("The Third Precept of the Church", ("4.—THE THIRD PRECEPT OF THE CHURCH",)),
    ("The Fourth Precept of the Church", ("5.—THE FOURTH PRECEPT OF THE CHURCH",)),
    ("The Fifth Precept of the Church", ("6.—THE FIFTH PRECEPT OF THE CHURCH",)),
    ("Prayer in General", ("PRAYER IN GENERAL",)),
    ("The Lord’s Prayer in General",
     ("THE LORD’S PRAYER", "1. THE LORD’S PRAYER IN GENERAL")),
    *((f"The Lord’s Prayer, {nth} Petition",
       ("THE LORD’S PRAYER—Continued", f"{n}. THE {nth.upper()} PETITION"))
      for n, nth in enumerate(
          ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh"), 2)),
    ("The Hail Mary", ("THE HAIL MARY",)),
    ("The Virtues, Faith", ("ON THE VIRTUES AND VICES", "CHAPTER I", "ON FAITH")),
    ("The Virtues, Hope", ("CHAPTER II", "HOPE")),
    ("The Virtues, Charity", ("CHAPTER III", "CHARITY")),
    ("Actual Sin", ("CHAPTER IV", "ON ACTUAL SIN")),
    ("The Vices", ("CHAPTER V", "THE VICES")),
    ("The Beatitudes", ("CHAPTER VI", "ON THE BEATITUDES")),
)
_HEADING = re.compile(r"[^a-z]+(?:—(?:Continued|\(?continued\)?|concluded))?")


def chapters(volumes: list[dict]) -> list[tuple[Chapter, str]]:
    """The chapters with their questions, and the scan each is printed in. Refuses headings other
    than `CHAPTERS` gives, in its order, and text under no question; a question with no answer or
    an answer with no question."""
    expected = [(label, head) for label, heads in CHAPTERS for head in heads]
    out: list[tuple[Chapter, str]] = []
    at = 0
    for data in volumes:
        for para in read_paragraphs(data):
            text = para.text
            if _HEADING.fullmatch(text):
                if at == len(expected) or expected[at][1] != text:
                    raise ValueError(f"pius x: heading {text!r} where {expected[at:at + 1]} "
                                     "belongs")
                label = expected[at][0]
                if not out or out[-1][0].label != label:
                    out.append((Chapter(make_anchor(label), label, label),
                                data["metadata"]["scan_id"]))
                at += 1
            elif text.startswith("Q. "):
                out[-1][0].units.append(Unit(None, [text], list(para.pages)))
            else:
                unit = out[-1][0].units[-1]
                if text.startswith("A. ") != (len(unit.paragraphs) == 1):
                    raise ValueError(f"pius x: not one answer to {unit.paragraphs[0]!r}: "
                                     f"{text[:60]!r}")
                unit.paragraphs.append(text)
                unit.pages += [page for page in para.pages if page not in unit.pages]
    if at != len(expected):
        raise ValueError(f"pius x: no heading {expected[at][1]!r}")
    for unit in (u for chapter, _ in out for u in chapter.units):
        if len(unit.paragraphs) < 2:
            raise ValueError(f"pius x: nothing under {unit.paragraphs[0]!r}")
    return out


def build_document(volumes: list[dict] | None = None) -> Document:
    did = resolve_document_id("catechism", SOURCE_KEY, ("catechism", "catechism-of-pius-x"))
    passages: list[Passage] = []
    for chapter, scan in chapters(volumes or [read_text(work) for work in VOLUMES]):
        groups = pack(chapter.units)
        for n, units in enumerate(groups, 1):
            content = "\n\n".join(clean_text(q) for unit in units for q in unit.paragraphs)
            titles = {clean_text(unit.paragraphs[0]) for unit in units}
            marks = [headings.mark(a, b, level=3) for a, b in headings.paragraphs(content)
                     if content[a:b] in titles]
            part = f"{n} of {len(groups)}" if len(groups) > 1 else None
            passage = Passage(
                content=content,
                reference=", ".join(p for p in (TITLE, chapter.short, part) if p),
                anchor=make_anchor(chapter.key, n),
                chapter_key=make_anchor("catechism-of-pius-x", chapter.key),
                chapter_label=chapter.label, position=len(passages),
                metadata=headings.with_headings(
                    {"pages": list(dict.fromkeys(pg for u in units for pg in u.pages))}, marks))
            passages.append(label_passage(passage, scan))
    return Document(
        id=did, collection="catechism", title=TITLE, author=None, year=YEAR, notes=NOTE,
        metadata={"source": "The Compendium of Christian Doctrine prescribed by Pius X in 1905, "
                            "translated by John Hagan, as printed in A Compendium of Catechetical "
                            "Instruction (New York: Benziger Brothers, 1928), Internet Archive "
                            "scans, OCR checked against the page images (5.6c)",
                  "source_key": SOURCE_KEY,
                  "source_file": f"{VOLUMES['hagan-pius-x-catechism-1']}/",
                  "url": f"https://archive.org/details/{VOLUMES['hagan-pius-x-catechism-1']}",
                  "anchor_scheme": ANCHOR_SCHEME},
        passages=passages)
