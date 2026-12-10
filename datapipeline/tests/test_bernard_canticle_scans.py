"""St. Bernard's Sermons on the Canticle from the Mount Melleray scans (5.6c): the adapter,
`ingest/bernard_canticle_scans.py`. The last test reads the frozen text and skips without it."""
import dataclasses

import pytest

from headings import problems
from ingest import bernard_canticle_scans as B
from ocr.fixes import TEXTS_DIR

W = B.CANTICLE


def _volume(work, *paragraphs, continues=()):
    """A frozen volume of one passage per paragraph group."""
    return {"work": work, "metadata": {"scan_id": f"scan-{work}"},
            "passages": [{"id": f"{k:04d}", "pages": [str(k)], "text": "\n\n".join(group),
                          **({"continues": True} if k in continues else {})}
                         for k, group in enumerate(paragraphs, 1)]}


def _two_volumes():
    one = _volume(W.works[0],
                  ["ON THE CANTICLE OF CANTICLES.", "SERMON I.",
                   'On the Meaning of the Title: "Solomon\'s Canticle of Canticles."',
                   "You, my brethren, require instruction different from that which would pre-"],
                  ["eminence suit people living in the world."],
                  ["SERMON II", "On the Incarnation of Christ, announced by"],
                  ["Patriarchs and Prophets.", '" Let Him kiss me with the kiss of His Mouth."',
                   '" Let Him kiss me." It is more usual, my brethren, — to begin.*'],
                  continues={2, 4})
    two = _volume(W.works[1],
                  ["ST. BERNARD'S SERMONS ON THE CANTICLE OF CANTICLES.", "SERMON III.",
                   "On the twofold Beauty of the Soul.",
                   '" Behold thou art fair, O My love. " Behold thou art fair, my Beloved."',
                   "How beautiful, my brethren!"],
                  ["PREFACE TO SERMONS LXV. AND LXVI.", "Letter of Eberwin, Provost of Steinfeld.",
                   "Eberwin, the humble Provost, to his reverend Lord."],
                  ["SERMON IV.", "On the Doctrines of Heretics.", "Catch us the little foxes."])
    return one, two


def test_each_sermon_is_a_section_with_its_heads():
    trace = []
    sections = B.sections(dataclasses.replace(W, sermons=4), list(_two_volumes()), trace)
    assert [s.number for s in sections] == [1, 2, 3, 4]
    first, second, third, fourth = sections
    assert first.heads == {"SERMON I.": 1,
                           'On the Meaning of the Title: "Solomon\'s Canticle of Canticles."': 2}
    # A word the printer broke across passages is joined, keeping a hyphen it prints.
    assert first.paragraphs[-1].endswith("would pre-eminence suit people living in the world.")
    # A title that runs on into the next passage is joined before the heads are read; the
    # verse under it is an epigraph, closed up to its words; the repeat that opens the text
    # is text, and the dash and the note call are set as printed.
    assert second.title == "On the Incarnation of Christ, announced by Patriarchs and Prophets"
    assert second.heads['"Let Him kiss me with the kiss of His Mouth."'] == B.EPIGRAPH
    assert second.paragraphs[-1] == '"Let Him kiss me." It is more usual, my brethren,—to begin.'
    # Two verses in one paragraph make one epigraph.
    assert third.heads['"Behold thou art fair, O My love. "Behold thou art fair, my Beloved."'] \
        == B.EPIGRAPH
    # Eberwin's letter is left out, up to the next sermon; a sermon with no verse has none.
    assert third.paragraphs[-1] == "How beautiful, my brethren!"
    assert B.EPIGRAPH not in fourth.heads.values()
    assert fourth.pages == ["II.3"]
    dropped = [text for _, text, role in trace if role == "dropped"]
    assert dropped == ["ON THE CANTICLE OF CANTICLES.",
                       "ST. BERNARD'S SERMONS ON THE CANTICLE OF CANTICLES.",
                       "PREFACE TO SERMONS LXV. AND LXVI.",
                       "Letter of Eberwin, Provost of Steinfeld.",
                       "Eberwin, the humble Provost, to his reverend Lord."]


@pytest.mark.parametrize("n, numeral", [(4, "IV"), (9, "IX"), (44, "XLIV"), (49, "XLIX"),
                                        (86, "LXXXVI"), (90, "XC")])
def test_numerals_run_past_forty(n, numeral):
    assert B._numeral(n) == numeral and B.roman(numeral) == n


def test_a_sermon_out_of_order_is_refused():
    one = _volume(W.works[0], ["SERMON I.", "Title.", "Text."], ["SERMON III.", "Title.", "Text."])
    with pytest.raises(ValueError, match="after sermon 1"):
        B.sections(dataclasses.replace(W, sermons=2), [one, _volume(W.works[1], [])])


@pytest.mark.parametrize("text, verse", [
    ('"Thy name is as oil poured out."', True),
    ('"As a lily among thorns. " As the apple-tree among the trees of the wood."', True),
    ('"Thy neck (is) as jewels." It is more usual, my brethren, to wear them."', False),
    ("Catch us the little foxes.", False),
])
def test_a_verse_is_a_paragraph_of_quotation(text, verse):
    assert B._is_verse(text) is verse


def test_quotation_marks_close_up_where_they_pair():
    assert B._close_up('he says, " not in learned words," and " We speak "—such') \
        == 'he says, "not in learned words," and "We speak"—such'
    # Where they do not pair, only a mark that plainly opens is closed up.
    assert B._close_up('greater than " any') == 'greater than " any'
    assert B._close_up('" Behold, O My love. " Behold, my Beloved."') \
        == '"Behold, O My love. "Behold, my Beloved."'
    assert B._close_up('She says, therefore, " Draw me after Thee') \
        == 'She says, therefore, "Draw me after Thee'
    # An unpaired mark that plainly closes is closed up too; after a comma it may open.
    assert B._close_up('the quotation run on. " and so') == 'the quotation run on." and so'
    assert B._close_up('and, " not in learned words') == 'and, " not in learned words'


def test_an_opening_mark_spaced_on_the_wrong_side_keeps_a_space_before_it():
    assert B._close_up('charity and" hateth his brother "; but') \
        == 'charity and "hateth his brother"; but'


@pytest.mark.parametrize("ocr, clean", [
    ("He says, ' I will not now hear Moses,' and", "He says, 'I will not now hear Moses,' and"),
    ("a man of unclean lips. '", "a man of unclean lips.'"),
    ("I am, ' saith he, ' a man", "I am, ' saith he, ' a man"),
    ("of His Mouth.' ' I will not", "of His Mouth.' 'I will not"),
    # Words on both sides: which way the mark faces is not plain, so it stays.
    ("these ' babbling ' lips", "these ' babbling ' lips"),
    ("our fathers' sins", "our fathers' sins"),
])
def test_single_marks_close_up_where_it_is_plain(ocr, clean):
    assert B._close_up(ocr) == clean


def test_the_check_page_shows_each_volume_as_the_build_sets_it(monkeypatch):
    one, two = _two_volumes()
    monkeypatch.setattr(B, "read_text", lambda work: two)
    monkeypatch.setattr(B, "_traced", [None, []])
    monkeypatch.setattr(B, "WORKS", (dataclasses.replace(W, sermons=4),))
    # The passage that finishes a title shows the whole title, then what follows.
    assert B.reader_view(one, "0004") == [
        ("On the Incarnation of Christ, announced by Patriarchs and Prophets.", "heading"),
        ('"Let Him kiss me with the kiss of His Mouth."', "epigraph"),
        ('"Let Him kiss me." It is more usual, my brethren,—to begin.', "text")]
    monkeypatch.setattr(B, "read_text", lambda work: one)
    assert B.reader_view(two, "0002")[0] == ("PREFACE TO SERMONS LXV. AND LXVI.", "dropped")


@pytest.mark.skipif(not all((TEXTS_DIR / f"{w}.json").exists() for w in W.works),
                    reason="frozen OCR text not present")
def test_the_sermons_build_from_their_checked_text():
    doc = B.build_document(W)
    assert doc.author == "Bernard of Clairvaux" and doc.date_display == "1135 to 1153"
    assert len({p.anchor for p in doc.passages}) == len(doc.passages)
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    assert len(labels) == 86
    assert labels[0].startswith("Sermon I. On the Meaning of the Title")
    assert labels[-1].startswith("Sermon LXXXVI.")
    assert not any("Eberwin" in p.content for p in doc.passages)
    for p in doc.passages:
        assert not problems(p.content, (p.metadata or {}).get("headings", [])), p.anchor
        assert not any(mark in p.content for mark in ("^", "|", "*", "†", "‡", "£")), p.anchor
