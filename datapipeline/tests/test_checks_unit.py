"""Unit tests for the 0.1a source checks (datapipeline/checks/). They run in CI: every
fixture is written here, and no vendored source is read."""
import json
import re

import pytest

import health
from checks import coverage as C
from checks import report
from checks import sequence as Q
from checks import source_text as S
from model import Document, Passage
from release import remap


def _passage(content, reference="", anchor="a", unit_label=None, position=0, chapter_key="c"):
    return Passage(content=content, reference=reference, anchor=anchor, chapter_key=chapter_key,
                   chapter_label="C", position=position, unit_label=unit_label)


def _doc(passages, title="Doc", collection="catechism", metadata=None):
    return Document(id=f"id-{title}", collection=collection, title=title,
                    metadata=metadata, passages=passages)


# --------------------------------------------------------------------------- normalize

def test_normalize_folds_case_quotes_markers_and_whitespace():
    raw = "“Grace”  and\n‘peace’[12] to you{{v:3}} [Page 45] all."
    assert C.normalize(raw) == "\"grace\" and 'peace' to you all."


def test_normalize_keeps_summa_references():
    assert C.normalize("as stated above (Q[1], A[2]; AA[3])") == "as stated above (q[1], a[2]; aa[3])"


def test_normalize_applies_nfkc():
    assert C.normalize("ﬁnal …") == "final ..."


def test_normalize_spells_out_ligatures():
    # The adapters fold æ and œ (1.10a), so a source "Irenæus" must match a built "Irenaeus".
    assert C.normalize("Irenæus on the Æons, Œcumenius") == "irenaeus on the aeons, oecumenius"


def test_match_key_ignores_spacing_and_punctuation():
    assert C.match_key(C.normalize("Lumen Gentium , which. . .")) == \
        C.match_key(C.normalize("Lumen Gentium, which …"))


# --------------------------------------------------------------------------- sentences

def test_split_sentences_at_terminal_punctuation_before_a_capital():
    text = "The first sentence ends here. The second one? Yes! but not here."
    assert C.split_sentences(text) == ["the first sentence ends here.", "the second one?",
                                       "yes! but not here."]


def test_split_sentences_where_the_source_ran_two_together():
    # The adapters space these (1.10a), so a passage may end between the two sentences.
    text = "Lived by a special consecration.The Synod was a sign of it."
    assert C.split_sentences(text) == ["lived by a special consecration.",
                                       "the synod was a sign of it."]


def test_split_sentences_at_segment_breaks_and_blank_lines():
    text = f"Before the note{S.SEGMENT_BREAK} after the note\n\nNext paragraph"
    assert C.split_sentences(text) == ["before the note", "after the note", "next paragraph"]


# --------------------------------------------------------------------------- coverage

BODY = ("This is the first sentence of the source paragraph. "
        "This second sentence never reached any passage at all.")


def test_covered_and_uncovered_sentence():
    units = [S.SourceUnit("ccc.json", "1", BODY, "body"),
             S.SourceUnit("ccc.json", "n1", "A note sentence that leaked into a passage.", "note")]
    doc = _doc([_passage("This is the first sentence of the source paragraph. "
                         "A note sentence that leaked into a passage.")])
    result = C.coverage("catechism", [doc], units)
    f = result.files["ccc.json"]
    first, second = (len(s) for s in C.split_sentences(BODY))
    assert (f.body_chars, f.covered_chars) == (first + second, first)
    assert f.uncovered == [("1", "this second sentence never reached any passage at all.")]
    assert f.note_leakage == 1
    assert result.documents[doc.id].covered_chars == first


def test_a_text_in_pages_is_measured_page_by_page():
    rulers = "We do honor to your authority and your sovereignty, we respect your office."
    artists = "We now address you, artists, who are taken up with beauty and work for it."
    units = [S.SourceUnit("a.html", None, rulers, "body"),
             S.SourceUnit("b.html", None, artists, "body")]
    meta = {"source_files": ["a.html", "b.html"]}

    def built(first, second):
        one, two = _passage(first, anchor="m/1"), _passage(second, anchor="m/2")
        one.metadata, two.metadata = {"source_file": "a.html"}, {"source_file": "b.html"}
        return _doc([one, two], collection="councils-test", metadata=meta)

    right = C.coverage("councils-test", [built(rulers, artists)], units).files
    assert (right["a.html"].pct, right["b.html"].pct) == (100.0, 100.0)
    swapped = C.coverage("councils-test", [built(artists, rulers)], units).files
    assert (swapped["a.html"].pct, swapped["b.html"].pct) == (0.0, 0.0)


def test_short_sentences_are_counted_apart():
    units = [S.SourceUnit("ccc.json", "1", "Too short. Amen.", "body")]
    f = C.coverage("catechism", [_doc([])], units).files["ccc.json"]
    assert (f.body_chars, f.short_chars, f.pct) == (0, len("too short.") + len("amen."), 100.0)


def test_unit_label_counts_as_passage_text():
    units = [S.SourceUnit("summa.xml", "FP_Q1_A1",
                          "Objection 1: It seems that this sentence is long enough.", "body")]
    doc = _doc([_passage("It seems that this sentence is long enough.",
                         unit_label="Objection 1")], collection="summa")
    assert C.coverage("summa", [doc], units).files["summa.xml"].pct == 100.0


def test_large_text_uses_the_sampled_index():
    filler = " ".join(f"Sentence number {i} of the filler text." for i in range(40_000))
    needle = "The needle sentence sits deep inside a very large passage text"
    doc = _doc([_passage(filler + " " + needle + " and continues after it.")])
    index = C._PassageText([doc])
    assert len(index.text) > index._INDEX_FROM
    assert index.find(C.match_key(C.normalize(needle))) == 0
    assert index.find(C.match_key(C.normalize("A sentence that is nowhere in the text"))) is None


def test_unplaceable_document_raises():
    # Two Catechism documents: neither a source_file, a manifest URL nor the single
    # document of the collection places them.
    with pytest.raises(ValueError):
        C.documents_by_file("catechism", [_doc([], "A"), _doc([], "B")], ["ccc.json"])



def test_bible_document_placed_by_source_key_after_a_rename(tmp_path):
    # Song of Songs (1.4a): the file's \\toc2 still says "Song of Solomon"; the document's
    # source key places it.
    base = tmp_path / "bible" / "eng-web-c_usfm"
    base.mkdir(parents=True)
    (base / "23-SNGeng-web-c.usfm").write_text("\\id SNG\n\\toc2 Song of Solomon\n\\c 1\n")
    renamed = _doc([], "Song of Songs", collection="bible", metadata={"source_key": "bible/SNG"})
    old = _doc([], "Song of Solomon", collection="bible")
    name = "eng-web-c_usfm/23-SNGeng-web-c.usfm"
    for doc in (renamed, old):
        assert C.documents_by_file("bible", [doc], [name], sources=str(tmp_path)) == {name: [doc]}


# --------------------------------------------------------------------------- extractors

HTML = """<html><head><meta charset="utf-8"></head><body><div class="entry-content">
<p><a href="#">EN</a> - <a href="#">FR</a></p>
<h2>ENCYCLICAL LETTER</h2>
<p>1. The first section opens here with enough words to measure.</p>
<p>It continues in a second paragraph with no number of its own.</p>
<ul><li>A list item inside the first section that holds body text.</li></ul>
<p>2. The second section follows<a href="#n1">[1]</a> and ends.</p>
<p>REFERENCES:</p>
<p>1. Cf. a citation that belongs to the notes.</p>
<p>Copyright © Somebody</p>
</div></body></html>"""


def test_html_units_regions_and_numbers(tmp_path):
    path = tmp_path / "doc.html"
    path.write_text(HTML, encoding="utf-8")
    units = S.html_units(str(path))
    regions = [(u.unit_id, u.region) for u in units]
    assert regions == [(None, "toc"), (None, "heading"), ("1", "body"), (None, "body"),
                       (None, "body"), ("2", "body"), (None, "heading"), ("1", "note"),
                       (None, "apparatus")]      # the site footer, even inside the notes
    first = units[2]
    assert first.text.startswith("The first section")    # the number is the id, not text


def test_html_notes_after_rule_with_bracketed_first_note(tmp_path):
    path = tmp_path / "doc.html"
    path.write_text('<div class="documento"><p>Body text that is long enough here.</p>'
                    '<hr/><p>[1] A note.</p><p>[2] Another note.</p></div>', encoding="utf-8")
    assert [u.region for u in S.html_units(str(path))] == ["body", "note", "note"]


THML = """<?xml version="1.0"?>
<ThML><ThML.head><title>T</title></ThML.head><ThML.body>
<div1 id="i" title="Contents"><p>Chapter One ........ 1</p></div1>
<div1 id="ii" title="A Work">
  <h2>A Work</h2>
  <p>Greeting before the chapters, long enough to measure here.</p>
  <div2 id="ii.i" title="Chapter I">
    <p>Body text<note n="1"><p>Note text inside the paragraph.</p></note> resumes &amp;gt; here.</p>
  </div2>
</div1>
</ThML.body></ThML>"""


def test_thml_units(tmp_path):
    path = tmp_path / "vol.xml"
    path.write_text(THML, encoding="utf-8")
    units = S.thml_units(str(path))
    assert [(u.unit_id, u.region) for u in units] == [
        ("i", "toc"), ("ii", "heading"), ("ii", "body"), ("ii.i", "body"), ("ii.i", "note")]
    body = units[3].text
    assert S.SEGMENT_BREAK in body and "Note text" not in body and body.endswith("> here.")


USFM = r"""\id DAG test
\h Daniel (Greek)
\toc2 Daniel (Greek)
\ip An editor's introduction.
\c 13
\s1 Susanna
\p
\v 1 \w There|strong="H1"\w* was a man\f + \fr 13:1 \ft A footnote.\f* in Babylon.
\q1 continued on a poetry line.
\v 2 He took a wife.
"""


def test_usfm_units(tmp_path):
    path = tmp_path / "66-DAG.usfm"
    path.write_text(USFM, encoding="utf-8")
    units = S.usfm_units(str(path))
    by_region = {}
    for u in units:
        by_region.setdefault(u.region, []).append(u)
    verses = [(u.unit_id, " ".join(u.text.replace(S.SEGMENT_BREAK, " ").split()))
              for u in by_region["body"]]
    assert verses == [("DAG/13/1", "There was a man in Babylon. continued on a poetry line."),
                      ("DAG/13/2", "He took a wife.")]
    assert [" ".join(u.text.split()) for u in by_region["note"]] == ["+ 13:1 A footnote."]
    assert "Susanna" in " ".join(u.text for u in by_region["heading"])


def test_ccc_units(tmp_path):
    data = {"page_nodes": {"toc-1": {"paragraphs": [
        {"elements": [{"type": "text", "text": "ARTICLE 1"}]},
        {"elements": [{"type": "ref-ccc", "ref_number": 1},
                      {"type": "text", "text": "The first paragraph"}, {"type": "ref", "number": 1}]},
        {"attrs": {"indent": True}, "elements": [{"type": "text", "text": "an indented quotation"}]},
        {"elements": [{"type": "text", "text": "A Heading Between"}]},
        {"elements": [{"type": "ref-ccc", "ref_number": 2}, {"type": "text", "text": "Second."}]},
    ], "footnotes": {"1": {"refs": [{"text": "A footnote."}]}}}}}
    path = tmp_path / "ccc.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    units = S.ccc_units(str(path))
    assert [(u.unit_id, u.region) for u in units] == [
        (None, "heading"), ("1", "body"), (None, "heading"), ("2", "body"), ("n1", "note")]
    assert units[1].text == "The first paragraph\nan indented quotation"


# --------------------------------------------------------------------------- sequence

def _units(*numbers):
    return [S.SourceUnit("d.html", str(n), f"Text of section {n}.", "body") for n in numbers]


def test_section_numbers_skip_list_items_and_restarts():
    units = _units(1, 2, 1, 2, 3, 4, 9, 10, 1)
    assert Q.source_section_numbers(units) == [1, 2, 3, 4, 9, 10]


def test_numbered_paragraphs_gap_duplicate_and_out_of_range():
    doc = _doc([_passage("x", "D, §1", "d/1"), _passage("x", "D, §2", "d/2/p1"),
                _passage("x", "D, §2", "d/2/p2"),                  # pieces of one unit
                _passage("x", "D, §4", "d/4"), _passage("x", "D, §4", "d/4-2"),
                _passage("x", "D, §9", "d/9-2")])
    result = Q.numbered_paragraphs(doc, _units(1, 2, 3, 4))
    assert result.missing == ["3"]
    assert result.duplicated == ["4"]
    assert result.out_of_range == ["9"]


def test_numbered_paragraphs_in_divisions_that_number_again():
    # The letter for the Year of Consecrated Life: "I, §1" and "II, §1" are not one number twice.
    slug = "apostolic-letter-to-all-consecrated-people-for-the-year-of-consecrated-life"
    letter = {"collection": "papal-documents", "metadata": {"source_key": f"papal-documents/{slug}"}}
    doc = _doc([_passage("x", "D, I, §1", "d/i-1", "I, §1"), _passage("x", "D, I, §2", "d/i-2", "I, §2"),
                _passage("x", "D, II, §1", "d/ii-1", "II, §1"), _passage("x", "D, II, §2", "d/ii-2", "II, §2"),
                _passage("x", "D, II, §2", "d/ii-2-2", "II, §2")], **letter)
    units = [S.SourceUnit("d.html", None, "I. AIMS FOR THE YEAR", "heading"), *_units(1, 2),
             S.SourceUnit("d.html", None, "II. EXPECTATIONS", "heading"), *_units(1, 2)]
    result = Q.numbered_paragraphs(doc, units)
    assert result.duplicated == ["II, 2"]
    assert result.missing == [] and result.out_of_range == []
    # A numbered heading inside a division, its numbers running on, opens none: Ecclesiae
    # Sanctae's "III. Mortification (NOS. 5 AND 12 OF THE DECREE …)" under set II.
    inner = units + [S.SourceUnit("d.html", None, "III. MORTIFICATION (NO. 5 OF THE DECREE)",
                                  "heading"), *_units(3)]
    doc3 = _doc([*doc.passages[:4], _passage("x", "D, II, §3", "d/ii-3", "II, §3")], **letter)
    result = Q.numbered_paragraphs(doc3, inner)
    assert result.missing == [] and result.out_of_range == [] and result.duplicated == []
    # Each number is checked in its own division: II's §1 lost, I's §1 cited "IV".
    doc = _doc([_passage("x", "D, IV, §1", "d/iv-1", "IV, §1"), _passage("x", "D, I, §2", "d/i-2", "I, §2"),
                _passage("x", "D, II, §2", "d/ii-2", "II, §2")], **letter)
    result = Q.numbered_paragraphs(doc, units)
    assert result.missing == ["I, 1", "II, 1"]
    assert result.out_of_range == ["IV, 1"]
    # The letter is checked by division even when a build lost its divisions.
    doc = _doc([_passage("x", "D, §1", "d/1", "§1"), _passage("x", "D, §2", "d/2", "§2")], **letter)
    result = Q.numbered_paragraphs(doc, units)
    assert result.missing == ["I, 1", "I, 2", "II, 1", "II, 2"]
    # A title ending in a numeral is no division (A Concilio Constantinopolitano I).
    doc = _doc([_passage("x", "A Concilio Constantinopolitano I, §1", "c/1", "§1"),
                _passage("x", "A Concilio Constantinopolitano I, §2", "c/2", "§2")])
    result = Q.numbered_paragraphs(doc, _units(1, 2))
    assert result.missing == [] and result.out_of_range == [] and result.duplicated == []
    # A citation that lost its division is not saved by its label keeping it.
    doc = _doc([_passage("x", "D, §1", "d/i-1", "I, §1"), _passage("x", "D, I, §2", "d/i-2", "I, §2"),
                _passage("x", "D, II, §1", "d/ii-1", "II, §1"),
                _passage("x", "D, II, §2", "d/ii-2", "II, §2")], **letter)
    result = Q.numbered_paragraphs(doc, units)
    assert result.missing == ["I, 1"] and result.out_of_range == ["1"]
    # Another document is never checked by division, whatever its labels say.
    doc = _doc([_passage("x", "D, §1", "d/1", "I, §1"), _passage("x", "D, §2", "d/2", "§2")],
               collection="papal-documents", metadata={"source_key": "papal-documents/other"})
    result = Q.numbered_paragraphs(doc, _units(1, 2))
    assert result.missing == [] and result.out_of_range == [] and result.duplicated == []


def _body(text, unit_id=None):
    return S.SourceUnit("d.html", unit_id, text, "body")


def test_a_short_paragraph_after_the_salutation_is_a_first_paragraph():
    # The parser's rule (1.3c, Pacem in Terris §1), so the check requires its §1.
    greeting = [_body("To Our Venerable Brethren the Patriarchs."),
                _body("Venerable Brethren, Health and Apostolic Benediction.")]
    short = _body("Peace on Earth can never be established, never guaranteed, except by "
                  "the diligent observance of the divinely established order.")
    assert Q._opens_with_prose(greeting + [short, _body("Text.", "2")])
    run_on = _body("When it first pleased God to raise Us to the See of Peter, He gave Us "
                   "this charge, in these words:")
    assert not Q._opens_with_prose(greeting + [run_on, _body("Text.", "2")])


def test_a_long_paragraph_opening_with_to_is_no_address():
    # Mirae Caritatis §1, "To examine into the nature …", against a long address.
    prose = _body("To examine into the nature and to promote the effects " + "x " * 120)
    address = _body("To Our Venerable Brethren, the Patriarchs " + "x " * 120)
    assert Q._opens_with_prose([prose, _body("Text.", "2")])
    assert not Q._opens_with_prose([address, _body("Text.", "2")])


def test_canons_missing_glued_and_cross_reference():
    passages = [_passage("Text of canon one.", anchor="can/1"),
                _passage("Text of two.Can. 3 §1. Glued text. See can. 1 and Can. 1, §2.",
                         anchor="can/2")]
    result = Q.canons([_doc(passages)])
    assert result.missing[:2] == ["3", "4"] and "1" not in result.missing
    assert result.duplicated == ["3"]


def test_ccc_paragraph_ranges_and_pieces():
    passages = [_passage("x", "CCC §1–3", "ccc/1-p1"), _passage("x", "CCC §1–3", "ccc/1-p2"),
                _passage("x", "CCC §3, §5 (part)", "ccc/3")]
    result = Q.ccc_paragraphs([_doc(passages)])
    assert result.missing[:2] == ["4", "6"]
    assert result.duplicated == ["3"]


def test_ccc_paragraphs_read_every_piece_and_skip_history():
    # Since 1.6 each piece cites its own paragraphs; a paragraph two pieces share counts
    # once, and the history passage of §2267 repeats it on purpose.
    history = _passage("x", "CCC §2 (1997 text, in force until 2 August 2018)", "ccc/1/history-1997")
    history.superseded_by_anchor = "ccc/1"
    passages = [_passage("x", "CCC §1–2", "ccc/1"), _passage("x", "CCC §2–3", "ccc/1/from-2-2"),
                _passage("x", "CCC §4 (part 1 of 2)", "ccc/4"), history,
                _passage("x", "CCC §4 (part 2 of 2)", "ccc/4/from-4-2")]
    result = Q.ccc_paragraphs([_doc(passages)])
    assert result.missing[:1] == ["5"] and result.duplicated == []


def test_bible_verses_from_references():
    units = [S.SourceUnit("x.usfm", f"DAG/{c}/{v}", "text", "body")
             for c, v in [(12, 1), (12, 2), (13, 1), (13, 2), (14, 1)]]
    doc = _doc([_passage("x", "Daniel 12:1–2", "daniel/12/1"),
                _passage("x", "Daniel 12:2–13:1", "daniel/12/2")], title="Daniel",
               collection="bible")
    import checks.sequence as seq_module

    original = seq_module.documents_by_file
    seq_module.documents_by_file = lambda *a, **k: {"x.usfm": [doc]}
    try:
        result = Q.bible_verses([doc], units)
    finally:
        seq_module.documents_by_file = original
    assert result.missing == ["DAG/13/2", "DAG/14/1"]
    assert result.duplicated == ["DAG/12/2"]


def _article_passage(article, chapter_key, anchor="a", label=None):
    p = _passage("x", "Summa Theologiae I, q. 1, a. 1: Whether?", anchor, label,
                 chapter_key=chapter_key)
    p.metadata = {"article": article} if article else {}
    return p


SUMMA_ARTICLES = [
    ("FP_Q2_A3", "FIRST PART", "Question. 2 - THE EXISTENCE OF GOD", "Article. 3 - Whether God exists?"),
    ("FP_Q71", "FIRST PART", "Question. 71 - ON THE FIFTH DAY (ONE ARTICLE)", ""),
]


def test_summa_article_matches_on_the_recorded_article():
    """1.7: an article is the passages whose metadata names it; a question's prologue
    names none and is not an article."""
    doc = _doc([_article_passage(None, "q2/prologue"),
                _article_passage("FP_Q2_A3", "q2/a3", "a1", "Objection 1"),
                _article_passage("FP_Q2_A3", "q2/a3", "a2", "I answer that")],
               collection="summa")
    assert Q.summa_articles([doc], [], SUMMA_ARTICLES).missing == ["FP_Q71"]


def test_summa_article_built_twice_and_invented_article():
    doc = _doc([_article_passage("FP_Q2_A3", "q2/a3"),
                _article_passage("FP_Q2_A3", "q2/a3-again"),
                _article_passage("FP_Q71", "q71/article-1"),
                _article_passage("FP_Q9999_A1", "q9999/a1")], collection="summa")
    result = Q.summa_articles([doc], [], SUMMA_ARTICLES)
    assert (result.missing, result.duplicated, result.out_of_range) == (
        [], ["FP_Q2_A3"], ["FP_Q9999_A1"])


def test_thml_chapter_needs_half_its_characters():
    long_text = " ".join(f"Sentence number {i} of a long dropped work." for i in range(20))
    units = [S.SourceUnit("v.xml", "ii.i", long_text, "body"),
             S.SourceUnit("v.xml", "ii.ii", "One sentence of this chapter does reach a passage.",
                          "body"),
             S.SourceUnit("v.xml", "ii.iii", "Too short.", "body")]
    # A single shared sentence is not enough to call a long div represented.
    doc = _doc([_passage("Sentence number 3 of a long dropped work. "
                         "One sentence of this chapter does reach a passage.")])
    assert Q.thml_chapters([doc], units).missing == ["ii.i"]


def test_check_ids_granularity():
    result = Q.SequenceResult(missing=["DAG/13/1", "DAG/13/2"], duplicated=[], out_of_range=[])
    assert Q.check_ids("bible_verses", "bible", result) == {
        "sequence.bible_verses.missing:DAG/13": ["DAG/13/1", "DAG/13/2"]}
    assert list(Q.check_ids("canons", "canon-law", Q.SequenceResult(missing=["266"]))) == [
        "sequence.canons.missing:266"]
    assert list(Q.check_ids("thml_chapters", "church-fathers/v.xml",
                            Q.SequenceResult(missing=["ii.i"]))) == [
        "sequence.thml_chapters.missing:church-fathers/v.xml#ii.i"]


# --------------------------------------------------------------------------- bookkeeping

KNOWN = {"sequence.canons.missing:266": {"fixed_by": "1.5a", "description": "d"},
         "coverage.councils.vat2-nostra-aetate.html": {"fixed_by": "1.1", "description": "d"}}


def test_known_defect_that_now_passes_is_reported_fixed():
    assert report.known_defect_status("sequence.canons.missing:266", set(), KNOWN) == \
        "fixed, remove entry"


def test_known_and_unexpected_failures():
    failing = {"sequence.canons.missing:266", "sequence.canons.missing:267"}
    assert report.known_defect_status("sequence.canons.missing:266", failing, KNOWN) == \
        "known defect, fixed by 1.5a"
    assert report.known_defect_status("sequence.canons.missing:267", failing, KNOWN) == \
        "unexpected failure"
    assert report.known_defect_status("sequence.canons.missing:268", failing, KNOWN) == "pass"


def test_coverage_regression_and_expected_direction_down():
    cov = C.CoverageResult("councils", {
        "a.html": C.FileCoverage("a.html", [], body_chars=100, covered_chars=90),
        "b.html": C.FileCoverage("b.html", [], body_chars=100, covered_chars=50)}, {})
    run = report.RunResult(["councils"], {"councils": cov})
    baseline = {"files": {"councils/a.html": {"pct": 90.4}, "councils/b.html": {"pct": 80.0}}}
    assert report.coverage_regressions(run, baseline, {}) == ["councils/b.html: 50.0 < baseline 80.0"]
    down = {"coverage.councils.b.html": {"fixed_by": "1.8a", "description": "d",
                                         "expected_direction": "down"}}
    assert report.coverage_regressions(run, baseline, down) == []


def test_known_defects_file_is_well_formed():
    known = report.load_known()
    allowed = {"fixed_by", "description", "expected_direction", "units"}
    for check_id, entry in known.items():
        assert set(entry) <= allowed and entry["fixed_by"] and entry["description"], check_id
        assert entry.get("expected_direction", "down") == "down", check_id
        assert report.check_scope(check_id) in report.COLLECTIONS, check_id
        # Grouped check ids list their units, so a new unit is not hidden by the entry:
        # 0.1a's Bible chapters and § numbers, and every 0.1d id except the one-unit ones
        # (a block-rule passage, a sentinel, a registry row).
        rule = check_id.split(".", 1)[1].split(":", 1)[0]
        grouped = (check_id.startswith(("sequence.bible_verses.", "sequence.numbered_paragraphs."))
                   or check_id.startswith(tuple(f"{n}." for n in report.REVIEW_NAMESPACES)
                                          + report.UNIT_COVERAGE_IDS)
                   or (check_id.startswith("health.") and rule in health.TRACKED_REPORT_RULES))
        if check_id.startswith("attribution.narrative_of_author_death:"):
            grouped = False
        assert ("units" in entry) == grouped, check_id
        # Health entries accept one block-rule violation each (0.1b), or track one report
        # rule an item will clear, per document (0.1d); other report rules never refuse
        # and are only counted.
        if check_id.startswith("health."):
            assert rule in health.BLOCK_RULES + health.TRACKED_REPORT_RULES, check_id
        # Release entries (0.1c) name one live passage by ID, which 2.1 keeps when it
        # re-anchors: release.<check>:<collection>/<passage id>.
        if check_id.startswith("release."):
            check, _, where = check_id.split(".", 1)[1].partition(":")
            assert check in remap.CHECKS, check_id
            assert re.fullmatch(r"[a-z-]+/[0-9a-f-]{36}", where), check_id


def test_editorial_div_is_apparatus_and_flagged_if_published(tmp_path, monkeypatch):
    listing = tmp_path / "editorial_divs.json"
    listing.write_text(json.dumps([{"collection": "church-fathers", "file": "vol.xml",
                                    "div": "ii.i", "title": "Chapter I", "item": "1.8a"}]))
    monkeypatch.setattr(S, "EDITORIAL_DIVS_PATH", str(listing))
    monkeypatch.setattr(S, "editorial_divs",
                        lambda f, path=str(listing): {"ii.i"} if f == "vol.xml" else set())
    path = tmp_path / "vol.xml"
    path.write_text(THML, encoding="utf-8")
    units = S.thml_units(str(path))
    assert [u.region for u in units if u.unit_id == "ii.i"] == ["apparatus", "note"]
    # An editorial div that reaches a passage is reported; a body div that does not is missing.
    editorial_text = next(u.text for u in units if u.unit_id == "ii.i" and u.region == "apparatus")
    doc = _doc([_passage(editorial_text.replace(S.SEGMENT_BREAK, " "))])
    long_editorial = [S.SourceUnit("vol.xml", "ed", "An editor wrote this long sentence here. " * 4,
                                   "apparatus")]
    published = _doc([_passage("An editor wrote this long sentence here. " * 4)])
    assert Q.thml_chapters([published], long_editorial, {"ed"}).out_of_range == ["ed"]
    assert Q.thml_chapters([doc], long_editorial, {"ed"}).out_of_range == []


def test_own_text_div_and_kept_quotation(tmp_path, monkeypatch):
    """1.8b: a div whose own paragraphs are the editor's is apparatus there and body in
    its chapters; a kept quotation of the author inside an editorial div is body under
    its passage's chapter key, the editor's lead-in apparatus."""
    from ingest import editorial_keep

    monkeypatch.setattr(S, "editorial_divs", lambda f: {"ii.p"} if f == "vol.xml" else set())
    monkeypatch.setattr(S, "editorial_own_text", lambda f: {"ii"} if f == "vol.xml" else set())
    quote = editorial_keep.KeptQuote("vol.xml", "ii.p", "ii.p-p1", "ii.p-p1", "I wrote",
                                     "this book.", "Retractations I.1", "Retractations")
    monkeypatch.setattr(S, "kept_quotes", lambda f: [quote] if f == "vol.xml" else [])
    path = tmp_path / "vol.xml"
    path.write_text("""<?xml version="1.0"?><ThML><ThML.body><div1 id="ii" title="Book I">
<p>Argument—The editor's summary of the book, long enough to measure.</p>
<div2 id="ii.p" title="Preface"><p id="ii.p-p1">From the Retractations: I wrote
this book.</p></div2>
<div2 id="ii.i" title="Chapter I"><p>The author's own chapter, long enough to measure.</p></div2>
</div1></ThML.body></ThML>""", encoding="utf-8")
    units = [(u.unit_id, " ".join(u.text.split()), u.region) for u in S.thml_units(str(path))]
    assert ("ii", "Argument—The editor's summary of the book, long enough to measure.",
            "apparatus") in units
    assert ("ii.p/retractations", "I wrote this book.", "body") in units
    assert ("ii.p", "From the Retractations:", "apparatus") in units
    assert ("ii.i", "The author's own chapter, long enough to measure.", "body") in units


def test_coverage_entry_reported_fixed_at_threshold():
    cov = C.CoverageResult("councils", {
        "a.html": C.FileCoverage("a.html", [], body_chars=100, covered_chars=96),
        "b.html": C.FileCoverage("b.html", [], body_chars=100, covered_chars=50)}, {})
    run = report.RunResult(["councils"], {"councils": cov})
    failing = report.coverage_failing(run)
    known = {"coverage.councils.a.html": {"fixed_by": "1.1", "description": "d"},
             "coverage.councils.b.html": {"fixed_by": "1.1", "description": "d"}}
    assert report.known_defect_status("coverage.councils.a.html", failing, known) == \
        "fixed, remove entry"
    assert report.known_defect_status("coverage.councils.b.html", failing, known) == \
        "known defect, fixed by 1.1"


def test_editorial_divs_file_is_well_formed():
    with open(S.EDITORIAL_DIVS_PATH, encoding="utf-8") as f:
        rows = json.load(f)
    keys = [(r["collection"], r["file"], r["div"]) for r in rows]
    assert len(keys) == len(set(keys))
    for r in rows:
        assert set(r) - {"own_text"} == {"collection", "file", "div", "title", "item"}
        assert r.get("own_text", True) is True, r
        assert r["item"] in ("1.8a", "1.8b", "1.9", "5.6a", "5.6b"), r


def test_thml_verse_lines_are_body(tmp_path):
    path = tmp_path / "vol.xml"
    path.write_text("""<?xml version="1.0"?><ThML><ThML.body><div1 id="i" title="A Work">
<p>A paragraph before the hymn, long enough to measure.</p>
<verse><l>To thee a garland I present,</l><l>Woven of words</l></verse>
</div1></ThML.body></ThML>""", encoding="utf-8")
    units = S.thml_units(str(path))
    assert [u.region for u in units] == ["body", "body"]
    assert " ".join(units[1].text.split()) == "To thee a garland I present, Woven of words"


def test_summa_notes_are_notes_and_references_are_spelled_out(tmp_path):
    path = tmp_path / "summa.xml"
    path.write_text("""<?xml version="1.0"?><ThML><ThML.body><div1 id="FS" title="Part">
<div4 id="FS_Q1_A1" title="Article 1"><p>As Augustine says (De Lib. Arb. ii, 19 [*Cf. FP, Q[12]]), it is
so, as stated above (FS, Q[24], A[3], OBJ[2]; SS, QQ[1]-[4]).</p></div4>
</div1></ThML.body></ThML>""", encoding="utf-8")
    units = S.summa_units(str(path))
    assert [u.region for u in units] == ["note", "body"]
    assert units[0].text == "[*Cf. FP, Q[12]]"
    assert " ".join(units[1].text.split()) == (
        "As Augustine says (De Lib. Arb. ii, 19), it is so, as stated above (First Part of "
        "the Second Part, Q. 24, A. 3, Objection 2; Second Part of the Second Part, Qq. 1–4).")


def test_sentence_without_letters_is_not_measured():
    units = [S.SourceUnit("ccc.json", "1", "* * * * * * * * * * * * * * * * * *", "body")]
    f = C.coverage("catechism", [_doc([_passage("Anything at all.")])], units).files["ccc.json"]
    assert (f.body_chars, f.covered_chars) == (0, 0) and f.short_chars > 0


def test_stale_baseline_after_a_fix_or_a_source_change():
    cov = C.CoverageResult("councils", {
        "a.html": C.FileCoverage("a.html", [], body_chars=100, covered_chars=90),
        "b.html": C.FileCoverage("b.html", [], body_chars=100, covered_chars=95),
        "c.html": C.FileCoverage("c.html", [], body_chars=200, covered_chars=100),
        "d.html": C.FileCoverage("d.html", [], body_chars=100, covered_chars=100)}, {})
    run = report.RunResult(["councils"], {"councils": cov})
    baseline = {"files": {"councils/a.html": {"pct": 90.0, "body_chars": 100},
                          "councils/b.html": {"pct": 40.0, "body_chars": 100},
                          "councils/c.html": {"pct": 50.0, "body_chars": 100}}}
    assert report.stale_baseline(run, baseline) == [
        "councils/b.html: 95.0 > baseline 40.0",
        "councils/c.html: body 200 characters, baseline 100",
        "councils/d.html: not in the baseline"]


def test_grown_defect_lists_only_new_units():
    known = {"sequence.numbered_paragraphs.missing:councils/a.html":
             {"fixed_by": "1.1", "description": "d", "units": ["3", "4"]},
             "sequence.canons.missing:266": {"fixed_by": "1.5a", "description": "d"}}
    failing = {"sequence.numbered_paragraphs.missing:councils/a.html": ["3", "7"],
               "sequence.canons.missing:266": ["266"]}
    assert report.grown_defects(failing, known) == {
        "sequence.numbered_paragraphs.missing:councils/a.html": ["7"]}


def _coverage_run(collection, name, covered, documents=None):
    cov = C.CoverageResult(collection, {
        name: C.FileCoverage(name, [], body_chars=100, covered_chars=covered)}, documents or {})
    return report.RunResult([collection], {collection: cov})


def test_write_baseline_for_one_collection_keeps_the_others(tmp_path, monkeypatch):
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps({
        "measured_on": "master abc1234",
        "files": {"bible/a.usfm": {"body_chars": 100, "covered_chars": 90, "pct": 90.0},
                  "catechism/ccc.json": {"body_chars": 100, "covered_chars": 50, "pct": 50.0}},
        "documents": {"d-bible": {"collection": "bible", "source_file": "a.usfm",
                                  "body_chars": 100, "covered_chars": 90, "pct": 90.0},
                      "d-ccc": {"collection": "catechism", "source_file": "ccc.json",
                                "body_chars": 100, "covered_chars": 50, "pct": 50.0}}}))
    run = _coverage_run("catechism", "ccc.json", 97, {
        "d-ccc": C.DocumentCoverage("d-ccc", "CCC", "ccc.json", body_chars=100, covered_chars=97)})
    monkeypatch.setattr(report, "run", lambda collections: run)
    monkeypatch.setattr(report, "_git_head", lambda: "feat/x def5678")
    assert report.main(["--collection", "catechism", "--baseline", str(path),
                        "--write-baseline", str(path), "--out", str(tmp_path / "out")]) == 0
    written = json.loads(path.read_text())
    assert written["measured_on"] == {"bible": "master abc1234", "catechism": "feat/x def5678"}
    assert written["files"]["bible/a.usfm"]["pct"] == 90.0
    assert written["files"]["catechism/ccc.json"]["pct"] == 97.0
    assert set(written["documents"]) == {"d-bible", "d-ccc"}
    assert written["documents"]["d-ccc"]["covered_chars"] == 97


def test_one_editorial_sentence_in_a_passage_is_a_leak():
    editorial = [S.SourceUnit("v.xml", "ed", "The editor wrote this first long sentence here. "
                              "The editor added a second long sentence too. "
                              "The editor closed with a third long sentence.", "apparatus"),
                 S.SourceUnit("v.xml", "ed.i", "A nested editor's paragraph of decent length.",
                              "apparatus")]
    leaked = _doc([_passage("The author's text. The editor added a second long sentence too.")])
    assert Q.thml_chapters([leaked], editorial, {"ed"}).out_of_range == ["ed"]
    nested = _doc([_passage("A nested editor's paragraph of decent length.")])
    assert Q.thml_chapters([nested], editorial, {"ed"}).out_of_range == ["ed"]


def test_editorial_sentence_the_file_also_holds_elsewhere_is_not_a_leak():
    units = [S.SourceUnit("v.xml", "ed", "I believe in God the Father Almighty, maker of all.",
                          "apparatus"),
             S.SourceUnit("v.xml", "ii.i", "He taught them to say: I believe in God the Father "
                          "Almighty, maker of all.", "body"),
             S.SourceUnit("v.xml", "ed", "Boethius's first wife was Elpis, daughter of Festus.",
                          "apparatus"),
             S.SourceUnit("v.xml", "iii", "Boethius's first wife was Elpis, daughter of Festus.",
                          "note")]
    doc = _doc([_passage("He taught them to say: I believe in God the Father Almighty, maker of "
                         "all. Boethius's first wife was Elpis, daughter of Festus.")])
    assert Q.thml_chapters([doc], units, {"ed"}).out_of_range == []


def test_numbered_paragraph_invented_inside_a_source_gap():
    doc = _doc([_passage("x", f"D, §{n}", f"d/{n}") for n in (1, 2, 3, 4)])
    result = Q.numbered_paragraphs(doc, _units(1, 2, 4))
    assert (result.missing, result.duplicated, result.out_of_range) == ([], [], ["3"])


def test_paragraph_number_without_a_space_after_it(tmp_path):
    path = tmp_path / "doc.html"
    path.write_text('<div class="documento"><p>131.Later, his director helped him further.</p>'
                    '<p>1.5 metres is not a paragraph number at all here.</p></div>',
                    encoding="utf-8")
    units = S.html_units(str(path))
    assert [(u.unit_id, u.text) for u in units] == [
        ("131", "Later, his director helped him further."),
        (None, "1.5 metres is not a paragraph number at all here.")]


def test_report_checks_every_collection_the_pipeline_builds():
    import collection_keys
    from publication import SOURCE_ADAPTERS, SOURCE_BUILDS

    # The checks judge sources; every published collection is built from some of them.
    assert set(report.COLLECTIONS) == set(SOURCE_BUILDS)
    assert {collection_keys.canonical(s) for s in SOURCE_BUILDS} == set(SOURCE_ADAPTERS)
    assert set(report.SECTION_COLLECTIONS) | set(report.THML_COLLECTIONS) <= set(report.COLLECTIONS)


def test_numbered_paragraphs_require_what_1_3a_recovers():
    from checks.source_text import SourceUnit
    from model import Document, Passage
    units = [SourceUnit("x.html", str(n), f"{n} text", "body") for n in (2, 3, 5)]
    units[1] = SourceUnit("x.html", "3", "Text. 4. The Church speaks here.", "body")
    units.insert(0, SourceUnit("x.html", None, "An opening paragraph. " * 12, "body"))
    def doc(*numbers):
        return Document(id="d", collection="encyclicals", title="T", passages=[
            Passage(content="x", reference=f"T, §{n}", anchor=f"t/{n}", chapter_key="c",
                    chapter_label="c", position=i) for i, n in enumerate(numbers)])
    assert Q.numbered_paragraphs(doc(1, 2, 3, 4, 5), units).missing == []
    assert Q.numbered_paragraphs(doc(2, 3, 4, 5), units).missing == ["1"]
    assert Q.numbered_paragraphs(doc(1, 2, 3, 5), units).missing == ["4"]


def test_a_citation_number_is_not_a_recovered_paragraph():
    from checks.source_text import SourceUnit
    from model import Document, Passage
    units = [SourceUnit("x.html", "1", "Text.", "body"),
             SourceUnit("x.html", "3", "A long paragraph going on and on, as in chapter 2. The next.", "body"),
             SourceUnit("x.html", "4", "Text.", "body")]
    doc = Document(id="d", collection="encyclicals", title="T", passages=[
        Passage(content="x", reference=f"T, §{n}", anchor=f"t/{n}", chapter_key="c",
                chapter_label="c", position=i) for i, n in enumerate((1, 3, 4))])
    assert Q.numbered_paragraphs(doc, units).missing == []


def test_no_first_paragraph_is_required_without_opening_prose():
    from checks.source_text import SourceUnit
    from model import Document, Passage
    units = [SourceUnit("x.html", None, "To the Bishops.", "body"),
             SourceUnit("x.html", "2", "Text.", "body"), SourceUnit("x.html", "3", "Text.", "body")]
    doc = Document(id="d", collection="encyclicals", title="T", passages=[
        Passage(content="x", reference=f"T, §{n}", anchor=f"t/{n}", chapter_key="c",
                chapter_label="c", position=i) for i, n in enumerate((2, 3))])
    assert Q.numbered_paragraphs(doc, units).missing == []


def test_coverage_keeps_a_citation_number():
    from checks.source_text import _drop_bare_callers
    assert _drop_bare_callers("It is so. 3 For this, sess. 24 On Reform.") == \
        "It is so. For this, sess. 24 On Reform."


def _papal_doc(*numbers):
    from model import Document, Passage
    return Document(id="d", collection="encyclicals", title="T", passages=[
        Passage(content="x", reference=f"T, §{n}", anchor=f"t/{n}", chapter_key="c",
                chapter_label="c", position=i) for i, n in enumerate(numbers)])


def test_a_citation_number_with_a_point_is_no_paragraph():
    from checks.source_text import SourceUnit
    units = [SourceUnit("x.html", "1", "Text, see vol. 2. The next sentence.", "body"),
             SourceUnit("x.html", "3", "Text.", "body"), SourceUnit("x.html", "4", "Text.", "body")]
    assert Q.numbered_paragraphs(_papal_doc(1, 3, 4), units).missing == []


def test_a_long_greeting_asks_for_no_first_paragraph():
    from checks.source_text import SourceUnit
    units = [SourceUnit("x.html", None, "To the Bishops " * 20 + "Apostolic Benediction.", "body"),
             SourceUnit("x.html", "2", "Text.", "body"), SourceUnit("x.html", "3", "Text.", "body")]
    assert Q.numbered_paragraphs(_papal_doc(2, 3), units).missing == []


def test_a_numbered_closing_date_is_not_required():
    from checks.source_text import SourceUnit
    units = [SourceUnit("x.html", "1", "Text.", "body"), SourceUnit("x.html", "2", "Text.", "body"),
             SourceUnit("x.html", "3", "Given at Rome, 1 May 1900.", "body")]
    assert Q.numbered_paragraphs(_papal_doc(1, 2), units).missing == []


def test_a_sentence_ends_at_a_closing_quote_after_its_stop():
    text = 'They asked, "If aught is wanting, instruct us." Then the Constitution was published.'
    assert C.split_sentences(text) == ['they asked, "if aught is wanting, instruct us."',
                                       "then the constitution was published."]
