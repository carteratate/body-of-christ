"""John of the Cross in Lewis's translation (5.6c): the adapter, `ingest/john_of_the_cross.py`.
The last tests read the frozen texts and skip without them."""
import os
import re

import pytest

from ingest import john_of_the_cross as J

ASCENT = J.TREATISES[0]


@pytest.mark.parametrize("ocr, clean", [
    ("is foolishness with God.’* He, therefore", "is foolishness with God.’ He, therefore"),
    ("cannot be a disciple’ f of Christ.", "cannot be a disciple’ of Christ."),
    ("in the presence of God.t By that action", "in the presence of God. By that action"),
    ("defiled with it.’1 He, then,", "defiled with it.’ He, then,"),
    ("‘Who will give us flesh to eat?’{ They", "‘Who will give us flesh to eat?’ They"),
    ("the wisdom~of this world", "the wisdom of this world"),
    ("the wind of his love,’+ and again", "the wind of his love,’ and again"),
    ("descend with him.’ ††‘Be not afraid", "descend with him.’ ‘Be not afraid"),
    ("all that the ___ imagination may", "all that the imagination may"),
    ("the word of His power,t—then all", "the word of His power,—then all"),
    ("in Him.’§ But", "in Him.’ But"),
])
def test_note_calls_and_specks_come_off(ocr, clean):
    assert J.strip_calls(ocr) == clean


def test_lewiss_own_section_marks_stay():
    text = "with unwonted brightness.’ iii. § 1. ‘The deep caverns’ § 2. As to the"
    assert J.strip_calls(text) == text


def test_words_that_look_like_calls_stay():
    text = "He left the house of his father, and at the foot of the mount."
    assert J.strip_calls(text) == text


def test_roman_numerals():
    assert [J.roman(n) for n in ("I", "IV", "IX", "XIV", "XL", "XLIV")] == [1, 4, 9, 14, 40, 44]


def _text(*paragraphs, continues=()):
    return [{"id": f"{k:04d}", "pages": [str(k)], "text": t, "continues": k in continues}
            for k, t in enumerate(paragraphs, 1)]


SMALL = J.Treatise("w", "scan", "work", "A Work", 1585, 2, (2, 1))


def test_chapters_take_their_title_and_run_in_order_within_each_book():
    chapters = J.chapters(SMALL, _text(
        "THE\n\nA WORK OF GOD.\n\nARGUMENT.\n\nThe argument.\n\nSTANZAS\n\nI\n\nIn an obscure night.",
        "PROLOGUE.\n\nThe prologue.\n\nBOOK I.\n\nTHE TITLE OF THE FIRST BOOK.\n\nCHAPTER I.\n\n"
        "The first title.\n\nThe first text.",
        "runs on.\n\nCHAPTER II.\n\nThe second title.\n\nSTANZA I.\n\nThe second text.",
        "BOOK II.\n\nCHAPTER I.\n\nSTANZA II.\n\nThe third text.", continues=(3,)))
    assert [(c.key, c.label, c.paragraphs) for c in chapters] == [
        ("argument", "Argument", ["The argument.", "In an obscure night."]),
        ("prologue", "Prologue", ["The prologue."]),
        ("book-1/chapter-1", "Book I, Chapter I. The first title", ["The first text. runs on."]),
        ("book-1/chapter-2", "Book I, Chapter II. The second title", ["The second text."]),
        ("book-2/chapter-1", "Book II, Chapter I", ["The third text."])]


def test_a_chapter_out_of_order_or_a_missing_one_fails():
    with pytest.raises(ValueError, match="after chapter 1"):
        J.chapters(SMALL, _text("BOOK I.\n\nCHAPTER I.\n\nT.\n\nText.\n\nCHAPTER III.\n\nT.\n\nText."))
    with pytest.raises(ValueError, match="chapters per book"):
        J.chapters(SMALL, _text("BOOK I.\n\nCHAPTER I.\n\nT.\n\nText.\n\nBOOK II.\n\nCHAPTER I.\n\nT.\n\nText."))


def test_text_outside_a_chapter_fails():
    with pytest.raises(ValueError, match="outside a chapter"):
        J.chapters(SMALL, _text("Some text before any heading."))


FLAME = J.Treatise("w", "scan", "work", "A Flame", 1585, 0, (), stanzas=2)


def test_a_stanza_commentary_opens_a_chapter_at_each_stanza():
    chapters = J.chapters(FLAME, _text(
        "A FLAME OF LOVE.\n\nPROLOGUE.\n\nThe prologue.\n\nSTANZAS.\n\nI\n\nO living Flame.",
        "II\n\nO sweet burn!\n\nEXPLANATION.\n\nThe Bride of Christ,",
        "on fire.\n\nSTANZA II.\n\nO sweet burn!\n\nEXPLANATION.\n\nWe learn here.",
        continues=(3,)))
    assert [(c.key, c.label, c.paragraphs) for c in chapters] == [
        ("prologue", "Prologue", ["The prologue."]),
        ("stanzas", "The Stanzas", ["O living Flame.", "O sweet burn!"]),
        ("stanza-1", "Stanza I", ["The Bride of Christ, on fire."]),
        ("stanza-2", "Stanza II", ["O sweet burn!", "We learn here."])]
    assert chapters[2].pages == ["2", "3"]   # its paragraph runs onto p. 3


CANTICLE = J.Treatise("w", "scan", "work", "A Canticle", 1584, 0, (), stanzas=4)


def test_introductions_pairs_and_speakers_in_a_stanza_commentary():
    chapters = J.chapters(CANTICLE, _text(
        "PROLOGUE.\n\nP.\n\nDIALOGUE BETWEEN THE SOUL AND CHRIST.\n\nI\n\nTHE BRIDE.\n\nWhere?",
        "ARGUMENT.\n\nThe argument.\n\nEXPLANATION OF THE STANZAS.\n\nINTRODUCTION.\n\nThe soul,",
        "considering.\n\nSTANZA I.\n\nTHE BRIDE.\n\nWhere?\n\nEXPLANATION.\n\nOne.",
        "STANZAS II., III.\n\nV2.\n\nV3.\n\nTwo.\n\nSTANZA III.\n\nThree.\n\nINTRODUCTION.\n\nNow."
        "\n\nSTANZA IV.\n\nV4.\n\nFour.", continues=(3,)))
    assert [(c.key, c.label, c.paragraphs) for c in chapters] == [
        ("prologue", "Prologue", ["P."]),
        ("stanzas", "The Stanzas", ["The Bride.", "Where?"]),
        ("argument", "Argument", ["The argument."]),
        ("stanza-1", "Stanza I", ["The soul, considering.", "The Bride.", "Where?", "One."]),
        ("stanza-2", "Stanzas II and III", ["V2.", "V3.", "Two."]),
        ("stanza-3", "Stanza III", ["Three."]),
        ("stanza-4", "Stanza IV", ["Now.", "V4.", "Four."])]


def test_a_speaker_is_marked_and_never_ends_a_piece():
    assert [p for p, _ in J._pieces(["x " * 1700, "The Bride.", "y " * 1700], {"The Bride."})] \
        == [0, 1]
    # A numeral and the speaker under it go on together.
    assert [p for p, _ in J._pieces(["x " * 1700, "VI", "The Bride.", "y " * 1700],
                                    {"VI", "The Bride."})] == [0, 1]
    content = "The Bride.\n\nWhere hast Thou hidden Thyself?"
    assert J._head_marks(content, {"The Bride.": 3}) == [
        {"at": 0, "end": 10, "level": 3, "role": "heading"}]


MAXIMS = J.Treatise("w", "scan", "work", "Maxims", 1591, 0, (), maxims=3, sections=2)


def test_a_book_of_maxims_opens_a_chapter_per_section_and_counts_its_maxims():
    chapters = J.chapters(MAXIMS, _text(
        "SPIRITUAL MAXIMS.\n\nPROLOGUE.\n\nO my God.\n\nI.\n\nIMITATION OF CHRIST.\n\n1. There is",
        "no progress.\n\nII.\n\nTHE THEOLOGICAL VIRTUES.\n\nFAITH.\n\n2. Faith.\n\n3. Hope.",
        continues=(2,)))
    assert [(c.key, c.label, c.paragraphs, c.heads) for c in chapters] == [
        ("prologue", "Prologue", ["O my God."], {}),
        ("section-1", "Section I. Imitation of Christ", ["1. There is no progress."], {}),
        ("section-2", "Section II. The Theological Virtues", ["Faith.", "2. Faith.", "3. Hope."],
         {"Faith.": 2})]
    with pytest.raises(ValueError, match="maxim 3 after 1"):
        J.chapters(MAXIMS, _text("PROLOGUE.\n\nP.\n\nI.\n\nA.\n\n1. A.\n\n3. C."))
    assert J._maxim_range("1. A.\n\nFaith.\n\n2. B.") == "maxims 1–2"
    assert J._maxim_range("O Lord.") is None


def test_a_stanza_out_of_order_or_a_missing_one_fails():
    with pytest.raises(ValueError, match="after stanza 1"):
        J.chapters(FLAME, _text("PROLOGUE.\n\nP.\n\nSTANZAS.\n\nV.\n\nEXPLANATION.\n\nT."
                                "\n\nSTANZA III.\n\nV.\n\nT."))
    with pytest.raises(ValueError, match="1 stanzas"):
        J.chapters(FLAME, _text("PROLOGUE.\n\nP.\n\nSTANZAS.\n\nV.\n\nEXPLANATION.\n\nT."))


# --------------------------------------------------------------------------- frozen text

FROZEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "ocr", "texts", f"{ASCENT.work}.json")
needs_text = pytest.mark.skipif(not os.path.exists(FROZEN), reason="no frozen text")


@pytest.fixture(scope="module")
def document():
    return J.build_document(ASCENT)


@needs_text
def test_the_frozen_text_passed_its_gate():
    from ocr.fixes import read_text
    assert read_text(ASCENT.work)["gate"] == "pass"


@needs_text
def test_every_chapter_is_found_in_order(document):
    keys = list(dict.fromkeys(p.chapter_key for p in document.passages))
    chapters = [f"book-{b}/chapter-{n}" for b, count in enumerate(ASCENT.chapters, 1)
                for n in range(1, count + 1)]
    assert [k.split("/", 1)[1] for k in keys] == (
        ["argument", "prologue"] + chapters[:47] + ["book-3/argument"] + chapters[47:])
    assert all(p.metadata["text_source"] == "ocr" for p in document.passages)
    assert len({p.anchor for p in document.passages}) == len(document.passages)


@needs_text
def test_no_heading_mark_or_broken_paragraph_reaches_a_passage(document):
    for p in document.passages:
        assert not re.search(r"\bCHAPTER\b|\bBOOK [IVX]+\.|\bSTANZA\b|[*†‡§¶|{}¢®©~_+%€]",
                             p.content), p.anchor
    short = [(p.anchor, q) for p in document.passages for q in p.content.split("\n\n")
             if len(q.split()) <= 14 and not re.search(r"[.?!:;”’)'\"]$", q.strip())
             and not re.fullmatch(r"[IVXL]+", q)]   # a stanza's numeral, marked as a heading
    assert short == []
    labels = {p.chapter_label for p in document.passages}
    shape = re.compile(r"^(Argument|Prologue|Book (I|II|III), (Argument|Chapter [IVXL]+(\. .+)?))$")
    assert sorted(label for label in labels if not shape.match(label)
                  or re.search(r"\. .*[A-Z]{4}|[.,]$", label)) == []
    assert "Book II, Chapter I" in labels


@needs_text
def test_a_clipped_label_leaves_the_whole_title_as_the_chapters_heading(document):
    first = {}
    for p in document.passages:
        first.setdefault(p.chapter_key, p)
    clipped = 0
    for p in first.values():
        assert len(p.chapter_label) <= 140, p.chapter_label
        # The title a clip cuts is the chapter's level-1 mark (a poem's numerals are level 2).
        marks = [m for m in (p.metadata or {}).get("headings") or [] if m["level"] == 1]
        title = p.chapter_label.split(". ", 1)[1] if ". " in p.chapter_label else ""
        if marks:
            clipped += 1
            heading = p.content[marks[0]["at"]:marks[0]["end"]]
            assert marks[0]["at"] == 0 and marks[0]["level"] == 1
            assert heading.startswith(title) and len(heading) > len(title), p.anchor
    assert clipped == 23
    assert not any((p.metadata or {}).get("headings") for p in document.passages
                   if p is not first[p.chapter_key])


@needs_text
def test_the_passage_registry_holds_exactly_the_built_anchors(document):
    """A fix or an adapter change that moves a cut must reconcile the registry in the same
    PR (`scripts/reconcile_registry.py --item 5.6c --collection medieval`)."""
    import json
    path = os.path.join(os.path.dirname(FROZEN), "..", "..", "registry", "passages", "medieval.jsonl")
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == document.id and r["status"] == "active"}
    assert active == {p.anchor for p in document.passages}


# --------------------------------------------------------------------------- the Living Flame

FLAME_TEXT = J.TREATISES[1]
needs_flame = pytest.mark.skipif(
    not os.path.exists(FROZEN.replace(ASCENT.work, FLAME_TEXT.work)), reason="no frozen text")


@pytest.fixture(scope="module")
def flame():
    return J.build_document(FLAME_TEXT)


@needs_flame
def test_the_living_flames_frozen_text_passed_its_gate():
    from ocr.fixes import read_text
    assert read_text(FLAME_TEXT.work)["gate"] == "pass"


@needs_flame
def test_the_living_flame_holds_its_prologue_poem_and_four_stanzas(flame):
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in flame.passages))
    assert keys == ["prologue", "stanzas", "stanza-1", "stanza-2", "stanza-3", "stanza-4"]
    first = {p.chapter_key.split("/", 1)[1]: p for p in reversed(flame.passages)}
    assert first["stanzas"].content.startswith("I\n\nO living Flame of Love,\nThat woundest tenderly")
    assert first["stanza-1"].content.startswith("The Bride of Christ, feeling herself all on fire")
    assert first["stanza-2"].content.startswith("O sweet burn!\nO delicious wound!")
    assert first["stanza-3"].content.startswith("O Lamps of fire,\nIn whose splendours")
    assert first["stanza-4"].content.startswith("How gently and how lovingly\n")
    assert flame.passages[-1].content.endswith("This is the reason why I quit the subject.")
    assert all(p.metadata["text_source"] == "ocr" for p in flame.passages)
    assert len({p.anchor for p in flame.passages}) == len(flame.passages)


@needs_flame
def test_no_heading_or_note_mark_reaches_a_living_flame_passage(flame):
    for p in flame.passages:
        assert not re.search(r"\bSTANZA\b|EXPLANATION\.|[*†‡¶|{}¢®©~_+%€]|§(?! \d)|[,;]t\b",
                             p.content), p.anchor
    short = [(p.anchor, q) for p in flame.passages for q in p.content.split("\n\n")
             if len(q.split()) <= 14 and not re.search(r"[.?!:;”’)'\"]$", q.strip())
             and not re.fullmatch(r"[IVXL]+", q)]   # a stanza's numeral, marked as a heading
    assert short == []


@needs_flame
def test_the_passage_registry_holds_exactly_the_living_flames_anchors(flame):
    import json
    path = os.path.join(os.path.dirname(FROZEN), "..", "..", "registry", "passages", "medieval.jsonl")
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == flame.id and r["status"] == "active"}
    assert active == {p.anchor for p in flame.passages}


# --------------------------------------------------------------------------- the Canticle

CANTICLE_TEXT = J.TREATISES[2]
needs_canticle = pytest.mark.skipif(
    not os.path.exists(FROZEN.replace(ASCENT.work, CANTICLE_TEXT.work)), reason="no frozen text")


@pytest.fixture(scope="module")
def canticle():
    return J.build_document(CANTICLE_TEXT)


@needs_canticle
def test_the_canticles_frozen_text_passed_its_gate():
    from ocr.fixes import read_text
    assert read_text(CANTICLE_TEXT.work)["gate"] == "pass"


@needs_canticle
def test_the_canticle_holds_its_forty_stanzas(canticle):
    from headings import problems
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in canticle.passages))
    numbers = [n for n in range(1, 41) if n != 21]   # XX and XXI share one chapter
    assert keys == ["prologue", "stanzas", "argument"] + [f"stanza-{n}" for n in numbers]
    labels = {p.chapter_label for p in canticle.passages}
    assert {"Stanzas XIV and XV", "Stanza XV", "Stanzas XX and XXI", "Stanza XL"} <= labels
    assert canticle.passages[-1].content.endswith(
        "together with the Father and the Holy Ghost, in saecula saeculorum.")
    for p in canticle.passages:
        assert not re.search(r"\bSTANZAS?\b|EXPLANATION\.|INTRODUCTION\.|[*†‡¶|{}¢®©~_+%€]|§(?! \d)",
                             p.content), p.anchor
        assert problems(p.content, (p.metadata or {}).get("headings")) == [], p.anchor
    short = [(p.anchor, q) for p in canticle.passages for q in p.content.split("\n\n")
             if len(q.split()) <= 14 and not re.search(r"[.?!:;”’)'\"]$", q.strip())
             and not re.fullmatch(r"[IVXL]+", q)]   # a stanza's numeral, marked as a heading
    assert short == []


@needs_canticle
def test_the_passage_registry_holds_exactly_the_canticles_anchors(canticle):
    import json
    path = os.path.join(os.path.dirname(FROZEN), "..", "..", "registry", "passages", "medieval.jsonl")
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == canticle.id and r["status"] == "active"}
    assert active == {p.anchor for p in canticle.passages}


# --------------------------------------------------------------------------- the Maxims

MAXIMS_TEXT = J.TREATISES[3]
needs_maxims = pytest.mark.skipif(
    not os.path.exists(FROZEN.replace(ASCENT.work, MAXIMS_TEXT.work)), reason="no frozen text")


@pytest.fixture(scope="module")
def maxims():
    return J.build_document(MAXIMS_TEXT)


@needs_maxims
def test_the_maxims_frozen_text_passed_its_gate():
    from ocr.fixes import read_text
    assert read_text(MAXIMS_TEXT.work)["gate"] == "pass"


@needs_maxims
def test_the_maxims_run_one_to_363_through_twelve_sections(maxims):
    from headings import problems
    numbers = [int(q.split(".", 1)[0]) for p in maxims.passages for q in p.content.split("\n\n")
               if re.match(r"\d+\. ", q)]
    assert numbers == list(range(1, 364))
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in maxims.passages))
    assert keys == ["prologue"] + [f"section-{n}" for n in range(1, 13)]
    assert maxims.metadata["genre"] == "other"
    marked = [(p.content[m["at"]:m["end"]], m["level"]) for p in maxims.passages
              for m in (p.metadata or {}).get("headings") or []]
    assert ("Fear of God.", 2) in marked and ("Poverty of Spirit.", 2) in marked
    assert len(marked) == 17      # the sub-heads under sections II, III, IV, VI, IX, X and XI
    for p in maxims.passages:
        assert not re.search(r"[*†‡¶|{}¢®©~_+%€]|\b[A-Z]{4,}\b", p.content), p.anchor
        assert problems(p.content, (p.metadata or {}).get("headings")) == [], p.anchor
        if p.chapter_key.endswith(("prologue", "section-12")):
            continue
        found = re.findall(r"(?m)^(\d+)\. ", p.content)
        span = f"maxim {found[0]}" if len(found) == 1 else f"maxims {found[0]}–{found[-1]}"
        assert p.reference.endswith(span), (p.anchor, p.reference)


@needs_maxims
def test_the_passage_registry_holds_exactly_the_maxims_anchors(maxims):
    import json
    path = os.path.join(os.path.dirname(FROZEN), "..", "..", "registry", "passages", "medieval.jsonl")
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == maxims.id and r["status"] == "active"}
    assert active == {p.anchor for p in maxims.passages}


# --------------------------------------------------------------------------- verse

# The works whose poems must show their numbers and lines, named so a missing verse entry fails.
POEMS = [i for i, t in enumerate(J.TREATISES) if t.work in (
    "lewis-ascent-of-mount-carmel", "lewis-living-flame-of-love", "lewis-spiritual-canticle",
    "lewis-dark-night-of-the-soul")]
assert len(POEMS) == 4

STANZA = J._stanza_lines([{"numeral": "II", "parts": [
    {"speaker": None, "lines": ["In darkness and obscurity,", "By the secret ladder, disguised,"]},
    {"speaker": "THE BRIDEGROOM.", "lines": ["O, happy lot!", "My house being now at rest."]}]}])


def test_verse_takes_its_printed_lines_and_its_numeral_only_where_it_opens():
    assert J._as_verse("In darkness and obscurity, By the secret ladder, disguised, O, happy "
                       "lot! My house being now at rest.", STANZA) == (
        "In darkness and obscurity,\nBy the secret ladder, disguised,\nO, happy lot!\n"
        "My house being now at rest.", "II")
    # A run of its lines quoted on their own, with the text's own punctuation.
    assert J._as_verse("O, happy lot! My house being now at rest.", STANZA) == (
        "O, happy lot!\nMy house being now at rest.", None)
    # One line alone, or prose that only begins like the stanza, stays as it is.
    assert J._as_verse("O, happy lot!", STANZA) == ("O, happy lot!", None)
    assert J._as_verse("In darkness and obscurity, the soul goes.", STANZA)[1] is None


def test_a_poem_chapter_shows_each_numeral_before_its_speaker():
    paras, heads = J.verse(["The Bride.", "In darkness and obscurity, By the secret ladder, "
                            "disguised, O, happy lot! My house being now at rest."],
                           "stanzas", STANZA)
    assert paras[:2] == ["II", "The Bride."] and heads == {"II": 2}
    assert J.verse(["O, happy lot! My house being now at rest."], "book-1/chapter-1",
                   STANZA)[1] == {}


@pytest.mark.parametrize("index", POEMS)
def test_each_poem_is_built_in_the_verse_files_lines(index):
    treatise = J.TREATISES[index]
    document = J.build_document(treatise)
    built = {tuple(" ".join(J._norm(w) for w in line.split() if J._norm(w)) for line in q.split("\n"))
             for p in document.passages for q in p.content.split("\n\n") if "\n" in q}
    numerals = [s["numeral"] for s in J.load_verse(treatise.work)]
    assert numerals == [J._numeral(n) for n in range(1, len(numerals) + 1)]
    for stanza in J.load_verse(treatise.work):
        for part in stanza["parts"]:
            if len(part["lines"]) < 2:
                continue
            lines = tuple(" ".join(J._norm(w) for w in line.split() if J._norm(w)) for line in part["lines"])
            assert lines in built, (treatise.work, stanza["numeral"])


@pytest.mark.parametrize("index", POEMS)
def test_each_poem_shows_its_numerals_in_order_as_headings(index):
    treatise = J.TREATISES[index]
    document = J.build_document(treatise)
    poem = [p for p in document.passages if p.chapter_key.rsplit("/", 1)[-1] in J._POEM_KEYS
            or "/argument" in p.chapter_key or p.chapter_key.endswith("/stanzas")]
    marked = [p.content[m["at"]:m["end"]] for p in poem
              for m in (p.metadata or {}).get("headings") or [] if m["level"] == 2]
    # The stanzas' numerals; the Dark Night's Argument also marks its own heading over its
    # prose ("Object of the Preceding Stanzas").
    marked = [h for h in marked if re.fullmatch(r"[IVXL]+", h)]
    assert marked == [s["numeral"] for s in J.load_verse(treatise.work)]


@pytest.mark.parametrize("index", [i for i, t in enumerate(J.TREATISES)
                                   if any(s.get("variants") for s in J.load_verse(t.work))])
def test_a_stanza_reprinted_in_other_words_keeps_its_printed_lines(index):
    treatise = J.TREATISES[index]
    document = J.build_document(treatise)
    built = {tuple(" ".join(J._norm(w) for w in line.split() if J._norm(w)) for line in q.split("\n"))
             for p in document.passages for q in p.content.split("\n\n") if "\n" in q}
    for stanza in J.load_verse(treatise.work):
        for variant in stanza.get("variants", []):
            lines = tuple(" ".join(J._norm(w) for w in line.split() if J._norm(w)) for line in variant)
            assert lines in built, (treatise.work, stanza["numeral"], variant[0])


# --------------------------------------------------------------------------- the Dark Night

NIGHT_TEXT = J.TREATISES[4]
needs_night = pytest.mark.skipif(
    not os.path.exists(FROZEN.replace(ASCENT.work, NIGHT_TEXT.work)), reason="no frozen text")


@pytest.fixture(scope="module")
def night():
    return J.build_document(NIGHT_TEXT)


@needs_night
def test_the_dark_nights_frozen_text_passed_its_gate():
    from ocr.fixes import read_text
    assert read_text(NIGHT_TEXT.work)["gate"] == "pass"


@needs_night
def test_the_dark_night_holds_its_argument_and_two_books(night):
    from headings import problems
    keys = list(dict.fromkeys(p.chapter_key.split("/", 1)[1] for p in night.passages))
    assert keys == (["argument", "book-1/opening"] + [f"book-1/chapter-{n}" for n in range(1, 15)]
                    + [f"book-2/chapter-{n}" for n in range(1, 26)])
    opening = next(p for p in night.passages if p.chapter_key.endswith("book-1/opening"))
    assert opening.chapter_label == "Book I. Of the Night of Sense"
    # Book II, Chapter XIV has no title: it opens on the lines of the poem it explains.
    verse = next(p for p in night.passages if p.chapter_key.endswith("book-2/chapter-14"))
    assert verse.content.startswith("O happy lot!\nForth unobserved I went,")
    # A stanza continued across a passage goes on as lines (Book II, Chapter XXV; Sol r1).
    last = next(p for p in night.passages if p.chapter_key.endswith("book-2/chapter-25"))
    assert last.content.startswith("In that happy night,\nIn secret, seen of none,\nAnd seeing "
                                   "nought myself,\nWithout other light or guide\nSave that which "
                                   "in my heart was burning.\n\n")
    # The chapters printed with no title open on the poem's lines they explain; every other
    # chapter has its title (none taken for verse).
    from ocr.fixes import read_text
    chapters = J.chapters(NIGHT_TEXT, read_text(NIGHT_TEXT.work)["passages"])
    assert [c.key for c in chapters if "chapter" in c.key and not c.title] == [
        "book-1/chapter-11", "book-2/chapter-14", "book-2/chapter-22", "book-2/chapter-24",
        "book-2/chapter-25"]
    # The Argument's heading over its prose stays, marked (Sol r1).
    marked = [(p.content[m["at"]:m["end"]], m["level"]) for p in night.passages
              for m in (p.metadata or {}).get("headings") or []]
    assert ("Object of the Preceding Stanzas", 2) in marked
    for p in night.passages:
        assert not re.search(r"[*†‡¶|{}¢®©~_+%€]|\bEXPLANATION\.", p.content), p.anchor
        assert problems(p.content, (p.metadata or {}).get("headings")) == [], p.anchor


@needs_night
def test_the_passage_registry_holds_exactly_the_dark_nights_anchors(night):
    import json
    path = os.path.join(os.path.dirname(FROZEN), "..", "..", "registry", "passages", "medieval.jsonl")
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    active = {r["anchor"] for r in rows if r["document_id"] == night.id and r["status"] == "active"}
    assert active == {p.anchor for p in night.passages}
