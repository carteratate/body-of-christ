"""Whole works the Ante-Nicene Fathers volumes print without chapter divs (corpus-cleanup
1.8e, added under 5.6a; Carter, 4 Nov and 28 Dec 2026): fifteen documents.

CCEL's ThML holds each work's text directly in its div, so `ingest.church_fathers`, which
reads chapters, never built them. Here each work is cut into chapters by what its print
gives, and `thml_doc.make_doc` builds the document as it does the volumes' other works:

- by its numbered paragraphs ("II. Perhaps the reason of salvation…") or its headings
  (Second Clement's chapters, the liturgies' parts);
- one chapter, cut at paragraphs, where it prints neither;
- the verse appended to Tertullian's works, printed one line a paragraph, as verse, its
  strophes the print's, without the line numbers.

Left out (rule G): title, credit and rule lines, the editors' prefaces and notes, the
divs of elucidations. The translators' own bracketed words stay.

`_FIXES` corrects CCEL's misreadings, found by comparing each work's words with the Internet
Archive's scans of the same printing (`antenicenefather02robeuoft`, 04 to 07; for the poems,
three more copies of vol. IV). The print's own oddities stay ("in the holy of Thy Church").

Ruled out, of the works 1.8e lists (each keeps its `known_defects.json` entry): the Nicene
Creed (the Councils hold it) and Dionysius of Rome against the Sabellians (Athanasius quotes
the whole fragment in De Decretis, where it is credited to Dionysius), since a work is kept in
one translation; the "Acts and Records" of the baptism controversy, one late sentence among
the editors' pointers to other pages; and the four "Fragments of Lactantius", a paragraph on the
emotions and three remarks later writers report (the volume's two poems are built already).
"""
from __future__ import annotations

import os
import re
from copy import deepcopy
from dataclasses import dataclass
from xml.etree.ElementTree import Element

from ingest.common import _block_text, direct_blocks, read_thml
from ingest.thml_doc import ChapterPlan, make_doc
from model import Document
from normalize.roman import to_roman

SOURCE = "church-fathers"
_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "sources", SOURCE)
ANF2, ANF4, ANF5 = "second-century.xml", "third-century.xml", "third-century-2.xml"
ANF6, ANF7 = "third-century-3.xml", "third-fourth-century.xml"


@dataclass(frozen=True)
class Whole:
    """One work: its file and div, title and author, how it is cut (`cut`), and what the
    cut must find, so a text that lost a chapter is refused.

    `first` is the text the work opens with: every block before it is the editors' (title
    lines, prefaces). `last` is the first block after the work, if any."""
    file: str
    div: str
    title: str
    author: str
    cut: str                     # "numbered", "whole", "headings", "verse"
    first: str
    label: str                   # "Section {}" for numbered, the chapter's label for whole
    chapters: int = 1
    last: str | None = None


LITURGY_OF_THE_APOSTLES = "xii.iv"

# CCEL's misreadings, each found exactly once in its div: (what CCEL has, what the print has).
# In the poems, "so" and "as" at a line's end are the print's line numbers 50, 150 and 25.
_FIXES: dict[str, tuple[tuple[str, str], ...]] = {
    f"{ANF2}#vi.v": (("tax-gathers", "tax-gatherers"),),
    f"{ANF5}#iv.iii": (("needful then are", "needful men are"),),
    f"{ANF6}#xi.iv": (("often beard", "often heard"),),
    f"{ANF6}#xi.viii": (("anal also", "and also"), ("The must holy", "The most holy")),
    f"{ANF6}#ix.iii": (
        ("minds. surrounded", "minds, surrounded"), ("shouldest. pardon", "shouldest pardon"),
        ("treachery of Arias", "treachery of Arius"), ("another clement", "another element"),
        ("have begin to say", "have begun to say"), ("after their readiness", "after their madness"),
        ("under taken", "undertaken")),
    f"{ANF7}#x.iii": (("works of men’s hand", "works of men’s hands"),
                      ("home,", "home, ")),
    f"{ANF7}#xii.ii": (
        ("hollowed and glorified", "hallowed and glorified"),
        ("hollowed and blessed", "hallowed and blessed"),
        ("hollowed be Thy name", "hallowed be Thy name"),
        ("as at merciful father", "as a merciful father")),
    f"{ANF7}#xii.iii": (("hollowed lips", "hallowed lips"),),
    f"{ANF7}#{LITURGY_OF_THE_APOSTLES}": (
        ("cross an his forehead", "cross on his forehead"), ("renowed", "renowned"), ("Matthew", "Matthew,")),
    f"{ANF4}#iii.xi": (
        ("conscious that He spare", "conscious that He spares"), ("are dyed so", "are dyed"),
        ("marriages commit", "marriages commixt"), ("light’s wrecks", "light’s wreckt"),
        ("and raves", "and laves"), ("Why, hath not", "Why, hath not God"),
        ("then—night", "than—night"), ("of the wife", "of thy wife"),
        ("new-fumed", "new-turned"), ("Are drops into", "Are dropt into"),
        ("in runners full", "in runnels full"), ("When press with", "When prest with"),
        ("empty hope, so ye, so", "empty hope, so ye,"), (", who hath works", ", who hath created works"),
        ("truly vanquish,", "truly vanquisht,"), ("greater mortal need", "greater mortal needs"),
        ("305 Ill’s cause", "305 Ill’s caused"), ("and sworn", "and swoln"),
        ("a man, and head", "a man, and heal"), ("giants’sacrilegious", "giants’ sacrilegious"),
        ("second crown, so", "second crown,"), ("bandits’slaughter", "bandits’ slaughter"),
        ("For his Lord’s was", "For his Lord’s sake; was"), ("one dove", "one love"),
        ("new convenant", "new covenant"), ("a place, includes as", "a place, includes"),
        ("fathers’sins", "fathers’ sins"), ("lambs’skins", "lambs’ skins"),
        ("Here are so", "Here are"), ("can suede", "can suade"), ("saints’rest", "saints’ rest")),
}
# Second Clement's chapter titles (the editor's, as the volume prints 1 Clement's), whose
# lines CCEL sets in small capitals and so in lower case.
CLEMENT_TITLES = (
    "We Ought to Think Highly of Christ",
    "The Church, Formerly Barren, Is Now Fruitful",
    "The Duty of Confessing Christ",
    "True Confession of Christ",
    "This World Should Be Despised",
    "The Present and Future Worlds Are Enemies to Each Other",
    "We Must Strive in Order to Be Crowned",
    "The Necessity of Repentance While We Are on Earth",
    "We Shall Be Judged in the Flesh",
    "Vice Is to Be Forsaken, and Virtue Followed",
    "We Ought to Serve God, Trusting in His Promises",
    "We Are Constantly to Look for the Kingdom of God",
    "Disobedience Causeth God's Name to Be Blasphemed",
    "The Living Church Is the Body of Christ",
    "Faith and Love the Proper Return to God",
    "The Excellence of Almsgiving",
    "The Danger of Impenitence",
    "The Preacher Confesseth His Own Sinfulness",
    "He Justifieth His Exhortation",
    "Concluding Word of Consolation. Doxology")

WORKS = (
    Whole(ANF2, "vi.v", "Who Is the Rich Man That Shall Be Saved?", "Clement of Alexandria",
          "numbered", "I. Those who bestow laudatory addresses", "Section {}", 42),
    Whole(ANF5, "iv.iii", "The Life and Passion of Cyprian, Bishop and Martyr",
          "Pontius the Deacon", "numbered", "1. Although Cyprian", "Section {}", 19),
    Whole(ANF6, "xi.iv", "Concerning Free-Will", "Methodius", "whole",
          "Orthodoxus. The old man of Ithaca", "The Dialogue"),
    Whole(ANF6, "xi.viii", "Oration Concerning Simeon and Anna", "Pseudo-Methodius",
          "numbered", "I. Although I have before", "Section {}", 14),
    Whole(ANF6, "ix.iii", "The Genuine Acts of Peter of Alexandria", "Anonymous", "whole",
          "Were all the limbs of my body", "The Acts", last="The Rest is Wanting."),
    Whole(ANF6, "v.iv", "Narrative of Events Happening in Persia on the Birth of Christ",
          "Pseudo-Julius Africanus", "whole", "Christ first of all became known from Persia",
          "The Narrative"),
    Whole(ANF6, "v.vi", "The Passion of St. Symphorosa and Her Seven Sons", "Anonymous",
          "whole", "1. When Adrian had built a palace", "The Passion"),
    Whole(ANF4, "vi.vi", "A Letter to Origen About the History of Susanna",
          "Julius Africanus", "whole", "Greeting, my lord and son", "The Letter"),
    Whole(ANF4, "iii.xi", "Poems Formerly Ascribed to Tertullian", "Anonymous", "verse",
          "After the living, aye", "", 10),
    Whole(ANF7, "vi.i", "On the Creation of the World", "Victorinus", "whole",
          "To me, as I meditate", "The Fragment"),
    Whole(ANF7, "iv.i", "On Easter", "Venantius Fortunatus", "whole",
          "The seasons blush varied", "The Poem", last="General Note."),
    Whole(ANF7, "x.iii", "The Second Epistle of Clement", "Anonymous", "headings",
          "Brethren, it is fitting", "Chapter {}", 20),
    Whole(ANF7, "xii.ii", "The Divine Liturgy of James", "Anonymous", "headings",
          "The Priest.", "", 3),
    Whole(ANF7, "xii.iii", "The Divine Liturgy of Mark", "Anonymous", "headings",
          "The Priest.", "", 4),
    Whole(ANF7, LITURGY_OF_THE_APOSTLES, "The Liturgy of the Blessed Apostles", "Anonymous", "whole",
          "I. First: Glory to God", "The Liturgy"),
)

_NUMBERED = re.compile(r"^(?P<n>[IVXL]+|\d+)\.? ")
_HEADS = frozenset(f"h{n}" for n in range(1, 7))
_VERSE_NUMBER = re.compile(r"^\s*\d+\s+")
# Verse lines that open a strophe in the print (the others run on), by class.
_STROPHE = frozenset({"c44", "c45", "c49", "c50", "c51", "c19"})
_RULE = re.compile(r"^[—\-\s]*$")
# Where the two manuscripts of Second Clement meet the print breaks a sentence in two.
_SEAM = ("[The newly recovered portion follows: ]—", "neither male nor female,” this …",
         "… meaneth,")


def _divs(root) -> dict[str, Element]:
    return {e.get("id"): e for e in root.iter()
            if isinstance(e.tag, str) and e.get("id") and e.tag.startswith("div")}


def _corrected(w: Whole, div) -> Element:
    """The div with `_FIXES` made, notes left alone, each row of bullets (words the print
    leaves out) as the ellipsis the volumes use, and a stop after a prayer's number set
    without one ("I O Sovereign Lord")."""
    div = deepcopy(div)
    in_notes = {id(e) for note in div.iter("note") for e in note.iter()}
    slots = [(e, k) for e in div.iter() if isinstance(e.tag, str) for k in ("text", "tail")
             if getattr(e, k) and (id(e) not in in_notes or (e.tag == "note" and k == "tail"))]
    for now, read in _FIXES.get(f"{w.file}#{w.div}", ()):
        pattern = re.compile(r"\s+".join(map(re.escape, now.split())))
        hits = [(e, k) for e, k in slots for _ in pattern.findall(getattr(e, k))]
        if len(hits) != 1:
            raise ValueError(f"{w.file}#{w.div}: {now!r} found {len(hits)} times")
        e, k = hits[0]
        setattr(e, k, pattern.sub(read, getattr(e, k)))
    for e, k in slots:
        setattr(e, k, re.sub(r"•(?:\s*•)+", "…", getattr(e, k)))
        if (k == "text" and e.tag == "span" and re.fullmatch(r"[IVXL]+", e.text)
                and re.match(r"\s+[A-Z]", e.tail or "")):
            e.text += "."
    return div


def _is_number(text: str, n: int) -> bool:
    m = _NUMBERED.match(text)
    return bool(m) and m["n"] in (str(n), to_roman(n))


def _body(w: Whole, div) -> list[Element]:
    """The work's own children, from its first words to its last."""
    kids = [k for k in div if isinstance(k.tag, str) and not k.tag.startswith("div")]
    start = next((i for i, k in enumerate(kids)
                  if k.tag == "p" and _block_text(k).startswith(w.first)), None)
    if start is None:
        raise ValueError(f"{w.file}#{w.div}: does not open {w.first!r}")
    end = len(kids)
    if w.last is not None:
        end = next((i for i, k in enumerate(kids) if i > start
                    and " ".join("".join(k.itertext()).split()).startswith(w.last)), None)
        if end is None:
            raise ValueError(f"{w.file}#{w.div}: {w.last!r} not found")
    return kids[start:end]


def _chapter(div_id: str, name: str, blocks) -> Element:
    out = Element("div3", {"id": f"{div_id}/{name}" if name else div_id})
    out.extend(b for b in blocks if b.tag == "verse" or _block_text(b))
    return out


def _numbered(w: Whole, div):
    chapters: list[list[Element]] = []
    for block in _body(w, div):
        if block.tag != "p":
            continue
        if _is_number(_block_text(block), len(chapters) + 1):
            chapters.append([])
        chapters[-1].append(block)
    return [(w.label.format(n), _chapter(w.div, str(n), c)) for n, c in enumerate(chapters, 1)]


# Verse quoted in prose, one paragraph a line in the ThML: its first and last paragraphs.
_QUOTED_VERSE = {"xi.iv": ("“As when two adverse", "High curled"),
                 "ix.iii": ("“Quid non mortalia", "Auri sacra fames")}


def _whole(w: Whole, div):
    blocks = [b for b in _body(w, div) if b.tag in ("p", "h5") and _block_text(b)]
    for b in blocks:
        if b.tag == "h5":                             # "The Creed.", said at this point
            b.tag, b.text = "p", b.text.title()
    if w.div in _QUOTED_VERSE:
        first, last = _QUOTED_VERSE[w.div]
        i = next(k for k, b in enumerate(blocks) if _block_text(b).startswith(first))
        j = next(k for k, b in enumerate(blocks) if _block_text(b).startswith(last))
        verse = Element("verse", {"id": blocks[i].get("id")})
        for b in blocks[i:j + 1]:
            line = deepcopy(b)
            line.tag = "l"
            verse.append(line)
        blocks[i:j + 1] = [verse]
    if w.div == LITURGY_OF_THE_APOSTLES:
        blocks = _rubrics(blocks)
    return [(w.label, _chapter(w.div, "", blocks))]


def _clement_seam(blocks: list[Element]) -> list[Element]:
    """The sentence of chapter XII that the older manuscript breaks off and the newer
    finishes, in one paragraph, without the editors' line between them."""
    line, before, after = _SEAM
    texts = [_block_text(b) for b in blocks]
    seam = [i for i, t in enumerate(texts) if t == line]
    if not seam:
        return blocks
    i = seam[0]
    j = next(k for k in range(i + 1, len(texts)) if texts[k])
    k = next(k for k in range(i - 1, -1, -1) if texts[k])
    if not texts[k].endswith(before) or not texts[j].startswith(after):
        raise ValueError("Second Clement XII: the seam between the manuscripts moved")
    head, tail = deepcopy(blocks[k]), deepcopy(blocks[j])
    _swap(head, re.compile(r"\s*…\s*$"), "", last=True)
    _swap(tail, re.compile(r"^\s*…\s*"), "")
    return blocks[:k] + [_joined(head, tail)] + blocks[j + 1:]


def _joined(first: Element, second: Element, between: str = " ") -> Element:
    """Two paragraphs as one, notes and all, under the first's id."""
    head, tail = deepcopy(first), deepcopy(second)
    lead = between + (tail.text or "").lstrip()
    if len(head):
        head[-1].tail = (head[-1].tail or "").rstrip() + lead
    else:
        head.text = (head.text or "").rstrip() + lead
    head.extend(tail)
    return head


def _rubrics(blocks: list[Element]) -> list[Element]:
    """A liturgy's paragraphs with each rubric ("The Priest.", "(Aloud.)"), which the print
    sets on a line of its own, opening the words it introduces, so no cut parts them.
    "(Thrice.)" closes the words before it."""
    out: list[Element] = []
    held: Element | None = None
    for b in blocks:
        if _block_text(b) == "(Thrice.)" and out and held is None:
            out[-1] = _joined(out[-1], b)
            continue
        rubric = b.get("class") == "Heading7"
        whole = b if held is None else _joined(held, b)
        held = whole if rubric else None
        if not rubric:
            out.append(whole)
    return out if held is None else [*out, held]


def _swap(block, pattern, to: str, last: bool = False) -> None:
    if last and len(block):
        block[-1].tail = pattern.sub(to, block[-1].tail or "")
    else:
        block.text = pattern.sub(to, block.text or "")


def _headed(w: Whole, div):
    """Chapters at the work's headings; the head lines leave the text."""
    chapters: list[list[Element]] = [[]]
    names: list[str] = [""]
    for child in _body(w, div):
        if child.tag in _HEADS:
            text = " ".join(_block_text(child).split()).strip(" .")
            if chapters[-1]:
                chapters.append([])
                names.append(text)
            else:                                   # "III." over "The Anaphora."
                names[-1] = f"{names[-1]}. {text}"
        elif child.tag == "p" and _block_text(child):
            chapters[-1].append(child)
    if w.div == "x.iii":
        chapters = [_clement_seam(c) for c in chapters]
        labels = [f"Chapter {to_roman(n)}: {t}" for n, t in enumerate(CLEMENT_TITLES, 1)]
    else:
        chapters = [_rubrics(c) for c in chapters]
        labels = [f"Part {to_roman(n)}" for n in range(1, len(chapters) + 1)]
        if w.div == "xii.ii" and names[2:] == ["III. The Anaphora"]:
            labels[2] = "Part III. The Anaphora"
    if len(labels) != len(chapters):
        raise ValueError(f"{w.file}#{w.div}: {len(chapters)} chapters, not {len(labels)}")
    return [(label, _chapter(w.div, str(n), c))
            for n, (label, c) in enumerate(zip(labels, chapters), 1)]


def _unnumber(line: Element) -> None:
    """Take the print's line number ("270 United both in…") off the front of a line."""
    if (line.text or "").strip():
        line.text = _VERSE_NUMBER.sub("", line.text)
        return
    for child in line:
        if child.tag == "note":
            continue
        if (child.text or "").strip() or len(child):
            _unnumber(child)
            return
        if (child.tail or "").strip():
            child.tail = _VERSE_NUMBER.sub("", child.tail)
            return


def _verse(lines: list[Element], key: str) -> list[Element]:
    """Paragraphs of one line each, as `verse` blocks, one a strophe."""
    out: list[Element] = []
    for p in lines:
        if out and (p.get("class") not in _STROPHE or len(out[-1]) == 1):
            verse = out[-1]
        else:
            verse = Element("verse", {"id": f"{p.get('id')}"})
            out.append(verse)
        line = deepcopy(p)
        line.tag = "l"
        line.attrib.clear()
        _unnumber(line)
        if not _block_text(p):
            raise ValueError(f"{key}: an empty line")
        verse.append(line)
    return out


_POEMS = (
    ("iii.xi.i", "1. A Strain of Jonah the Prophet.", "A Strain of Jonah the Prophet"),
    ("iii.xi.ii", "2. A Strain of Sodom.", "A Strain of Sodom"),
    ("iii.xi.iii", "3. Genesis.", "Genesis"),
    ("iii.xi.iv", "4. A Strain of the Judgment of the Lord.",
     "A Strain of the Judgment of the Lord"),
    ("iii.xi.v.i", "Part I.—Of the Divine Unity.", "Reply to Marcion, Book I, Part I"),
    ("iii.xi.v.i", "Part II.—Of the Resurrection of the Flesh.",
     "Reply to Marcion, Book I, Part II"),
    ("iii.xi.v.ii", "Book II.—", "Reply to Marcion, Book II"),
    ("iii.xi.v.iii", "Book III.—", "Reply to Marcion, Book III"),
    ("iii.xi.v.iv", "Book IV.—", "Reply to Marcion, Book IV"),
    ("iii.xi.v.v", "Book V.—", "Reply to Marcion, Book V"),
)
_POEM_TITLES = {"Reply to Marcion, Book I, Part I": "Of the Divine Unity",
                "Reply to Marcion, Book I, Part II": "Of the Resurrection of the Flesh",
                "Reply to Marcion, Book II": "Of the Harmony of the Old and New Laws",
                "Reply to Marcion, Book III":
                    "Of the Harmony of the Fathers of the Old and New Testaments",
                "Reply to Marcion, Book IV": "Of Marcion's Antitheses",
                "Reply to Marcion, Book V": "General Reply to Sundry of Marcion's Heresies"}
_CREDIT = "(Author Uncertain.)"
_HEAD_CLASSES = frozenset({"c26", "c31", "c48"})


def _poems(w: Whole, div):
    divs = _divs(div)
    out = []
    for key, head, label in _POEMS:
        blocks = direct_blocks(divs[key])
        at = [i for i, b in enumerate(blocks) if _block_text(b).startswith(head)]
        if len(at) != 1:
            raise ValueError(f"{w.file}#{key}: {head!r} found {len(at)} times")
        lines: list[Element] = []
        for b in blocks[at[0] + 1:]:
            text = _block_text(b)
            if text == _CREDIT or _RULE.match(text):
                continue
            if b.get("class") in _HEAD_CLASSES:       # Book I's second part
                break
            lines.append(b)
        name = key.removeprefix(f"{w.div}.") + ("-2" if "Part II" in head else "")
        title = _POEM_TITLES.get(label)
        out.append((f"{label}. {title}" if title else label,
                    _chapter(w.div, name, _verse(lines, key))))
    return out


_CUTS = {"numbered": _numbered, "whole": _whole, "headings": _headed, "verse": _poems}


def source_key(w: Whole) -> str:
    """As `ingest.church_fathers` names a work of these volumes."""
    return f"{SOURCE}/{w.file}#{w.div}"


def build_work(w: Whole, div) -> Document:
    chapters = _CUTS[w.cut](w, _corrected(w, div))
    if len(chapters) != w.chapters:
        raise ValueError(f"{w.file}#{w.div}: {len(chapters)} chapters, not {w.chapters}")
    return make_doc(collection=SOURCE, filename=w.file, author=w.author, title=w.title,
                    chapters=[(None, elem, ChapterPlan(label=label, any_length=True))
                              for label, elem in chapters],
                    source_key=source_key(w))


def build_documents(src: str = _SRC) -> list[Document]:
    roots = {f: _divs(read_thml(os.path.join(src, f))) for f in {w.file for w in WORKS}}
    return [build_work(w, roots[w.file][w.div]) for w in WORKS]


__all__ = ["WORKS", "build_documents", "source_key"]
