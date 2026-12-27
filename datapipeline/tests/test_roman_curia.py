"""The Roman Curia collection (5.3a): the Dicastery for the Doctrine of the Faith's
documents, `ingest/roman_curia.py`. The tokenizer tests come from the parked branch
`feat/roman-curia-collection`; the last tests read the vendored pages and skip without
them."""
import os
import re
from datetime import date

import pytest
from bs4 import BeautifulSoup

import build_cache
import document_facts
import headings
import registry
from ingest import roman_curia as RC
from ingest.roman_curia import cut_notes, tokens
from registry.genres import ALL_GENRES, CURIA_GENRES


def build_documents():
    """The Roman Curia build from the real sources, through the build cache."""
    return build_cache.cached(RC.build_documents)

_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "roman-curia")
_vendored = os.path.exists(os.path.join(_SRC, "manifest.json"))
needs_sources = pytest.mark.skipif(not _vendored, reason="roman-curia not vendored")

LONG = "This is a sentence of body text long enough to read as prose. " * 3


def _toks(*paras: str):
    html = "<html><body>" + "".join(f"<p>{p}</p>" for p in paras) + "</body></html>"
    return tokens(BeautifulSoup(html, "lxml"))


def test_language_bar_and_title_block_are_dropped():
    toks = _toks("[ DE - EN - ES - FR - IT ]", "DICASTERY FOR THE DOCTRINE OF THE FAITH",
                 "Declaration “Dignitas Infinita” on Human Dignity", f"1. {LONG}")
    assert [k for k, _, _ in toks if k != "title"] == ["para"]
    assert not any("DE - EN" in t for _, _, t in toks)


def test_genre_heading_note_is_not_mistaken_for_endnotes():
    # "NOTE" names the genre at the top of the page; nothing may be cut after it.
    toks = _toks("CONGREGATION FOR THE DOCTRINE OF THE FAITH", "NOTE", LONG, LONG)
    assert sum(1 for k, _, _ in toks if k == "para") == 2


def test_numbered_paragraph_keeps_unnumbered_continuation():
    toks = _toks(f"1. {LONG}", LONG, f"2. {LONG}")
    paras = [(n, t) for k, n, t in toks if k == "para"]
    assert [n for n, _ in paras] == [1, None, 2]


def test_bracketed_notes_are_cut_even_without_note_one():
    body = [f"{n}. {LONG}" for n in range(1, 6)]
    notes = [f"[{n}] Cf. Catechism of the Catholic Church, no. {n}." for n in range(2, 9)]
    kept = cut_notes(body + notes)
    assert kept == body


def test_plain_numbered_notes_after_unnumbered_body_are_cut():
    body = [LONG] * 6
    notes = ["1. Cf. Rom 8:2.", "2. Rom 6:12.", "3. Cf. I Cor 10:13."]
    assert cut_notes(body + notes) == body


def test_numbered_body_without_notes_is_kept():
    body = ["TITLE"] + [f"{n}. {LONG}" for n in range(1, 8)]
    assert cut_notes(body) == body


def test_mid_page_note_run_is_removed():
    lines = [LONG, "(1) Cf. Code of Canon Law, Canon 833.", "(2) Cf. Canon 747.",
             "(3) Cf. Lumen Gentium, 25.", LONG]
    assert cut_notes(lines) == [LONG, LONG]


def test_signature_dropped_and_dateline_kept_with_text():
    toks = _toks(LONG, "Rome, from the Offices of the Congregation, 22 February 2021.",
                 "Luis F. Card. Ladaria, S.I. Prefect")
    paras = [t for k, _, t in toks if k == "para"]
    assert len(paras) == 1 and paras[0].endswith("22 February 2021.")


def test_table_of_contents_is_dropped():
    toks = _toks("NOTE", "Table of Contents", "I. Introduction", "II. Conclusion",
                 "I. Introduction", f"1. {LONG}", "II. Conclusion", f"2. {LONG}")
    sections = [t for k, _, t in toks if k == "section"]
    assert sections == ["I. Introduction", "II. Conclusion"]


def test_numbered_section_title_is_a_heading_not_a_paragraph():
    toks = _toks(f"1. {LONG}", "1. A Growing Awareness of the Centrality of Human Dignity",
                 f"2. {LONG}")
    assert [(k, n) for k, n, _ in toks] == [("para", 1), ("section", None), ("para", 2)]


def test_bare_numbered_notes_are_cut():
    body = [f"{n}. {LONG}" for n in range(1, 6)]
    notes = ["1 Cf. John Paul II, Fides et ratio, 13.", "2 Ibid., 22.", "3 Cf. DS 3074."]
    assert cut_notes(body + notes) == body


def test_question_keeps_its_answer_and_short_reply_joins():
    toks = _toks(LONG, "FIRST QUESTION", "Did the Council change the doctrine on the Church?",
                 "RESPONSE", LONG, "Is it licit to perform the procedure?", "R. Negative.")
    kinds = [(k, t[:10]) for k, _, t in toks]
    assert ("section", "FIRST QUES") in kinds
    paras = [t for k, _, t in toks if k == "para"]
    assert paras[-2].startswith("Response: ")
    assert paras[-1].endswith("R. Negative.")


def test_inline_markers_and_sup_markers_are_removed():
    html = ("<html><body><p>It was stated by the Council.<sup>3</sup></p>"
            f"<p>Among the signs of our age (12) the Church notes this. {LONG}</p></body></html>")
    toks = tokens(BeautifulSoup(html, "lxml"))
    text = " ".join(t for _, _, t in toks)
    assert "(12)" not in text and "Council.3" not in text and "Council. 3" not in text
    # With its marker gone the first line ends a sentence, so it is body text, not title.
    assert toks[0][0] == "para"


def test_latin_paragraph_is_dropped():
    latin = ("Videtur etiam Ecclesiam catholicam esse solam veram Ecclesiam Christi, "
             "quae in terris subsistit et non est nisi una")
    toks = _toks(LONG, latin, LONG)
    assert all("Videtur" not in t for _, _, t in toks)


def test_dateline_and_papal_signature_are_not_headings():
    toks = _toks(LONG, "Vatican City, 10 July 2023", "Leo PP. XIV", LONG)
    assert not any(k == "section" for k, _, _ in toks)




# --------------------------------------------------------------------------- headings

def test_a_documents_tiers_become_levels_and_never_skip():
    runs = [["CHAPTER II", "THE TRAGEDY OF SIN", "I. Preliminary approaches", "A response"],
            ["CHAPTER III", "LIBERATION", "Gospel, freedom and liberation"],
            ["Introduction"]]
    assert RC.heading_levels(runs) == [
        [(1, True), (1, False), (2, False), (3, False)],
        # A plain heading straight under a chapter is level 2, not 3.
        [(1, True), (1, False), (2, False)],
        # An Introduction opens a chapter wherever it falls.
        [(1, False)],
    ]


def test_a_bare_label_pairs_only_with_a_heading_printed_straight_after_it():
    assert RC.heading_levels([["I."], ["The Dignity of the Person"]]) == [
        [(1, False)], [(2, False)]]
    assert RC.heading_levels([["I.", "The Dignity of the Person"]]) == [
        [(1, True), (1, False)]]


def test_a_numeral_printed_without_its_point_is_a_numbered_section():
    assert RC._tier("VI A NEW INTERPRETATION OF CHRISTIANITY") == RC._tier("IX. THE CORE") == 1
    assert RC._tier("I believe in one God") == 2


def test_a_line_of_asterisks_is_dropped():
    assert [k for k, _, _ in _toks(LONG, "* * *", LONG)] == ["para", "para"]


def test_the_top_tier_a_document_uses_is_level_1():
    assert RC.heading_levels([["Explanation"], ["Doubts"]]) == [[(1, False)], [(1, False)]]
    assert RC.heading_levels([["I. Marriage"], ["The family"]]) == [[(1, False)], [(2, False)]]


@pytest.mark.parametrize("raw, label", [
    ("I. THE NATURE OF MARRIAGE", "I. The Nature of Marriage"),
    ("CHAPTER II", "Chapter II"),
    ("CHAPTER I THE STATE OF FREEDOM", "Chapter I The State of Freedom"),
    ("VI A NEW INTERPRETATION OF CHRISTIANITY", "VI A New Interpretation of Christianity"),
])
def test_chapter_labels_keep_numerals_in_capitals(raw, label):
    assert RC._section_label(raw) == label


@pytest.mark.parametrize("text", [
    "Intracytoplasmic sperm injection (ICSI)", 'The "Poor of Yahweh"'])
def test_a_heading_may_end_in_a_bracket_or_a_quotation_mark(text):
    toks = _toks(LONG, text, LONG)
    assert [k for k, _, _ in toks] == ["para", "section", "para"]


# --------------------------------------------------------------------------- facts

@pytest.mark.parametrize("url, day", [
    ("https://x/rc_con_cfaith_doc_19660724_epistula_en.html", date(1966, 7, 24)),
    ("https://x/rc_con_cfaith_doc_28051992_communionis-notio_en.html", date(1992, 5, 28)),
    ("https://x/rc_con_cfaith_risposta-dubia-2023_en.html", None),
])
def test_the_date_is_read_from_the_address(url, day):
    assert RC.document_date({"slug": "x", "url": url}) == day


def test_every_page_kind_maps_to_a_registered_genre():
    assert set(RC.GENRES.values()) <= set(CURIA_GENRES) | {"letter", "other"}
    assert set(RC.GENRES.values()) <= set(ALL_GENRES)


def test_the_issuer_is_the_office_under_the_name_it_printed():
    from model import Document
    built = Document(id="d", collection="roman-curia", title="T",
                     metadata={"genre": "instruction", "issuer": "ddf",
                               "issuer_label": "Sacred Congregation for the Doctrine of the Faith"})
    facts = document_facts.derive(built, {"credit_line": document_facts.VATICAN_CREDIT},
                                  {"source_key": "roman-curia/t.html", "work_id": "roman-curia/t"})
    assert (facts["genre"], facts["issuer"], facts["issuer_label"]) == (
        "instruction", "ddf", "Sacred Congregation for the Doctrine of the Faith")
    assert facts["translation"] == "Vatican English"
    assert facts["source_credit"] == document_facts.VATICAN_CREDIT


@pytest.mark.skipif(not _vendored, reason="roman-curia not vendored")
def test_every_vendored_document_builds_clean_passages():
    docs = build_documents()
    assert len(docs) == 97  # 5.3a's 60, 5.3b's two liturgical norms, 5.3a's 35 more
    for d in docs:
        assert d.collection == "roman-curia"
        assert d.passages, f"{d.title} produced no passages"
        anchors = [p.anchor for p in d.passages]
        assert len(anchors) == len(set(anchors)), f"duplicate anchors in {d.title}"
        units = [p.unit_label for p in d.passages if p.unit_label and "/p" not in p.anchor]
        assert len(units) == len(set(units)), f"repeated paragraph labels in {d.title}"
        for p in d.passages:
            assert len(p.content) >= 25, f"fragment in {d.title}: {p.content!r}"
            assert "DE - EN" not in p.content
            assert not re.search(r"[a-z.,;:”\"»]\s?\(\d{1,3}\)", p.content), \
                f"inline note marker in {d.title}"
            for para in p.content.split("\n\n"):
                assert not re.match(r"^(?:[\[(]\s*\d{1,3}\s*[\])]|\d{1,3}\s+(?:Cf\.|Ibid))", para), \
                    f"endnote text in {d.title}: {para[:80]}"


@pytest.mark.skipif(not _vendored, reason="roman-curia not vendored")
def test_question_and_answer_document_keeps_pairs_together():
    by_title = {d.title: d for d in build_documents()}
    doc = by_title["Responses to Some Questions Regarding Certain Aspects of the Doctrine on the Church"]
    questions = [p for p in doc.passages
                 if re.search(r"^(?:\w+ )?Question\b", p.content, re.M | re.I)]
    assert len(questions) == 5
    for p in questions:
        assert "?" in p.content and "Response:" in p.content, p.anchor
    assert not any("Respondetur" in p.content or "Act Syn" in p.content for p in doc.passages)


@pytest.mark.skipif(not _vendored, reason="roman-curia not vendored")
def test_combined_page_keeps_only_the_commentary():
    by_title = {d.title: d for d in build_documents()}
    doc = by_title["Doctrinal Commentary on the Concluding Formula of the Professio Fidei"]
    text = "\n".join(p.content for p in doc.passages)
    assert doc.passages[0].content.startswith("From her very beginning")
    assert "We order that everything decreed by us" not in text  # the motu proprio


@pytest.mark.skipif(not _vendored, reason="roman-curia not vendored")
def test_paragraph_numbers_are_real():
    """A numbered document's labels follow its own numbering."""
    by_title = {d.title: d for d in build_documents()}
    nums = [int(p.unit_label[1:]) for p in by_title["Dignitas Infinita"].passages if p.unit_label]
    assert nums == sorted(nums) and nums[0] == 1 and nums[-1] == 66
    # Persona Humana numbers nothing; no passage may claim a paragraph number.
    assert all(p.unit_label is None for p in by_title["Persona Humana"].passages)
    # Libertatis Nuntius restarts its numbering in each part, so labels carry the part.
    labels = [p.unit_label for p in by_title["Libertatis Nuntius"].passages if p.unit_label]
    assert "VIII, 3" in labels and "§3" not in labels


@needs_sources
def test_the_sixty_documents_carry_their_facts_and_registered_ids():
    docs = build_documents()
    reg = registry.current()
    assert len(docs) == 97 == len({d.id for d in docs})
    for d in docs:
        key = d.metadata["source_key"]
        assert reg.document_by_key[("roman-curia", key)] == d.id, d.title
        assert d.metadata["genre"] in ALL_GENRES and d.date_display, d.title
        assert d.metadata["issuer"] == RC.issuer_slug(d.metadata["issuer_label"])
    # The name the page printed: the Sacred Congregation, the Congregation, the Dicastery.
    by_title = {d.title: d for d in docs}
    assert by_title["Cum Oecumenicum Concilium"].metadata["issuer_label"].startswith("Sacred")
    assert by_title["Dignitas Personae"].metadata["issuer_label"].startswith("Congregation")
    assert by_title["Dignitas Infinita"].metadata["issuer_label"].startswith("Dicastery")
    assert by_title["Dignitas Personae"].date_display == "8 September 2008"
    assert "approved" in by_title["Dignitas Personae"].metadata["papal_approval"]


@needs_sources
def test_headings_are_marked_whole_and_open_their_passages():
    for d in build_documents():
        for p in d.passages:
            marks = (p.metadata or {}).get(headings.KEY) or []
            assert headings.problems(p.content, marks) == [], (d.title, p.anchor)
            # A heading opens its passage: nothing comes before the first mark.
            if marks:
                assert min(m["at"] for m in marks) == 0, (d.title, p.anchor)
            if any(m.get("chapter_title") for m in marks):
                assert headings.repeats_label(
                    p.content[marks[0]["at"]:marks[0]["end"]], p.chapter_label) \
                    or marks[0].get("pairs_next"), (d.title, p.anchor)


@needs_sources
def test_every_reference_is_unique_within_its_document():
    for d in build_documents():
        refs = [p.reference for p in d.passages]
        assert len(refs) == len(set(refs)), d.title


# --------------------------------------------------------------------------- review (Sol, r1)

def test_an_endnote_numbered_by_a_superscript_is_cut():
    html = ("<html><body>"
            + "".join(f"<p>{n}. {LONG}</p>" for n in range(1, 4))
            + "".join(f"<p><sup>{n}</sup> Cf. Vatican Council II, Lumen Gentium, {n}.</p>"
                      for n in range(1, 5))
            + "<p>Inside a sentence<sup>2</sup> a caller goes.</p>"
            + "</body></html>")
    text = " ".join(t for _, _, t in tokens(BeautifulSoup(html, "lxml")))
    assert "Lumen Gentium" not in text


def test_a_numbered_question_heading_opens_its_numbered_unit():
    toks = _toks(f"1. {LONG}", "2. IS PRENATAL DIAGNOSIS MORALLY LICIT?", LONG,
                 "I. INTERVENTIONS", LONG, "1. WHY MUST PROCREATION TAKE PLACE IN MARRIAGE?",
                 LONG * 10)
    assert [(k, n) for k, n, _ in toks] == [
        ("para", 1), ("numhead", 2), ("para", None),
        ("section", None), ("para", None), ("numhead", 1), ("para", None)]


def test_a_section_title_that_breaks_the_numbering_stays_a_section():
    toks = _toks(f"9. {LONG}", "1. A Growing Awareness of Human Dignity", f"10. {LONG}")
    assert [(k, n) for k, n, _ in toks] == [("para", 9), ("section", None), ("para", 10)]


@pytest.mark.parametrize("lines, office", [
    (["SACRED CONGREGATION FOR THE DOCTRINE OF THE FAITH", "LETTER"],
     "Sacred Congregation for the Doctrine of the Faith"),
    (["CONGREGATION FOR THE DOCTRINE OF THE FAITH"], "Congregation for the Doctrine of the Faith"),
    (["DICASTERIUM PRO DOCTRINA FIDEI"], "Dicastery for the Doctrine of the Faith"),
    (["A Journey of Hope"], None),
])
def test_the_office_is_named_as_the_page_prints_it(lines, office):
    assert RC.printed_office(lines) == office


@needs_sources
def test_the_reviewed_documents_build_as_their_pages_print_them():
    by_title = {d.title: d for d in build_documents()}
    for title in ("Libertatis Conscientia", "Homosexualitatis Problema"):
        assert by_title[title].metadata["issuer_label"] == \
            "Congregation for the Doctrine of the Faith", title
    assert by_title["A Journey of Hope"].metadata["genre"] == "note"
    assert "gave his approval" in by_title["Sacerdotium Ministeriale"].metadata["papal_approval"]
    sacerdotium = "\n".join(p.content for p in by_title["Sacerdotium Ministeriale"].passages)
    assert "Lumen Gentium, 28." not in sacerdotium
    dv = by_title["Donum Vitae"]
    refs = [p.unit_label for p in dv.passages if p.unit_label]
    assert "I, 2" in refs and "II, 8" in refs
    unit = next(p for p in dv.passages if p.unit_label == "I, 2")
    first = unit.metadata["headings"][0]
    assert unit.content[first["at"]:first["end"]] == "IS PRENATAL DIAGNOSIS MORALLY LICIT?"


@needs_sources
def test_numbered_titles_at_the_top_open_chapters_and_keep_their_numbers():
    by_title = {d.title: d for d in build_documents()}
    for title in ("Mysterium Ecclesiae", "Inter Insigniores"):
        d = by_title[title]
        assert len({p.chapter_key for p in d.passages}) == 7, title
        assert "§1" in [p.unit_label for p in d.passages], title


@needs_sources
def test_a_numbered_run_under_a_heading_stays_under_it():
    d = next(d for d in build_documents() if d.title == "Christian Faith and Demonology")
    labels = {p.chapter_label for p in d.passages}
    assert "The Council on the Devil" in labels
    assert not any(re.match(r"\d+\. ", label) for label in labels), labels


@needs_sources
@pytest.mark.parametrize("title, words", [
    ("Iura et Bona", "His Holiness Pope John Paul II approved"),
    ("Placuit Deo", "The Sovereign Pontiff Francis, on February 16, 2018, approved"),
    # Before a contents list at the foot of the page, and before a signature block.
    ("Antiqua et Nova", "The Supreme Pontiff, Francis, at the Audience granted on 14 January 2025"),
    ("A Journey of Hope", "The Supreme Pontiff, Leo XIV, at the Audience granted on 22 June 2026"),
])
def test_the_closing_approval_is_kept(title, words):
    by_title = {d.title: d for d in build_documents()}
    assert words in by_title[title].metadata["papal_approval"]


# --------------------------------------------------------------------------- 5.3b

def test_each_office_has_its_issuer_slug():
    assert RC.issuer_slug("Sacred Congregation for the Doctrine of the Faith") == "ddf"
    assert RC.issuer_slug("Congregation for Divine Worship and the Discipline of the "
                          "Sacraments") == "ccdds"
    with pytest.raises(ValueError):
        RC.issuer_slug("Pontifical Biblical Commission")


def test_bracketed_paragraph_numbers_are_read():
    assert [(k, n) for k, n, _ in _toks(f"[1.] {LONG}", f"[2.] {LONG}")] == [("para", 1), ("para", 2)]


def test_a_contents_list_with_ranges_is_dropped():
    toks = _toks("INDEX", "Preamble [1-13]", "Chapter I [14-18]", "Preamble", f"[1.] {LONG}")
    assert [t for _, _, t in toks if "[1-13]" in t] == []


def test_a_subsection_title_numbered_1_inside_running_numbers_is_a_section():
    toks = _toks(f"[35.] {LONG}", "Chapter II", "1. Active and Conscious Participation",
                 f"[36.] {LONG}")
    assert ("section", None, "1. Active and Conscious Participation") in toks


@needs_sources
def test_the_liturgical_norms_build_as_printed():
    by_title = {d.title: d for d in build_documents()}
    rs = by_title["Redemptionis Sacramentum"]
    assert (rs.metadata["issuer"], rs.metadata["genre"], rs.date_display) == (
        "ccdds", "instruction", "25 March 2004")
    assert [p.unit_label for p in rs.passages if p.unit_label][:3] == ["§1", "§2", "§3"]
    assert "§186" in [p.unit_label for p in rs.passages]
    # The whole approval sentence, past "St." (Sol r1 S1), and the Preamble its first
    # thirteen paragraphs are printed under (S2).
    assert rs.metadata["papal_approval"].endswith(
        "on the Solemnity of St. Joseph, 19 March 2004, and he ordered it to be published "
        "and to be observed immediately by all concerned.")
    assert rs.passages[0].chapter_label == "Preamble"
    directory = by_title["Directory on Popular Piety and the Liturgy"]
    assert (directory.metadata["issuer"], directory.metadata["genre"],
            directory.date_display) == ("ccdds", "other", "17 December 2001")
    labels = [p.unit_label for p in directory.passages if p.unit_label]
    # The page's own numbering faults, put right from its contents list.
    for unit in ("§65", "§66", "§101", "§210", "§288"):
        assert unit in labels, unit
    text = "\n".join(p.content for p in directory.passages)
    # Its own text only: no decree, papal address or indexes.
    assert directory.passages[0].content.startswith("INTRODUCTION")
    assert "ANALYTICAL INDEX" not in text and "Anything contrary not withstanding" not in text
    approval = directory.metadata["papal_approval"]
    assert approval.startswith("Having received the approval of the Supreme Pontiff JOHN PAUL II")
    assert '"Directory on Popular Piety. Principles and Guidelines"' in approval
    assert approval.endswith("to the praise of God the Father in heaven.")
    chapters = {p.chapter_label for p in directory.passages}
    by_unit = {p.unit_label: p for p in directory.passages}
    # Chapter One, printed straight under Part One, opens its own chapter (fresh S2).
    assert by_unit["§22"].chapter_label == (
        "Chapter One: Liturgy and Popular Piety in a Historical Perspective")
    # A word split across an italics tag reads as one word (fresh S1).
    assert by_unit["§118"].content.startswith("Solemnity of the Lord's Epiphany\n\n")
    assert {"Chapter Seven: Suffrage for the Dead",
            "Chapter Eight: Shrines and Pilgrimages"} <= chapters


# --------------------------------------------------------------------------- 5.3a's further DDF texts (Dec 2026)

def test_a_numbered_paragraph_before_the_first_contents_entry_repeats_is_kept():
    # Venite ad me prints its §1 between its contents list and its Introduction.
    toks = _toks("VENITE AD ME", "Table of Contents", "Introduction", "Chapter I The Light",
                 "Conclusion", f"1. [ Venite ad me ] {LONG}", "Introduction", f"2. {LONG}",
                 "Chapter I The Light", f"3. {LONG}")
    assert [n for k, n, _ in toks if k == "para"] == [1, 2, 3]


def test_a_contents_entry_numbered_with_its_range_is_not_kept():
    toks = _toks("Contents", "Preamble [1-13]",
                 "1. The Diocesan Bishop [19-25] 2. The Conference of Bishops [26-28]",
                 "Preamble", f"1. {LONG}")
    assert [n for k, n, _ in toks if k == "para"] == [1]
    assert not any("[19-25]" in t for _, _, t in toks)


def test_a_repeated_office_line_and_lettered_parts():
    toks = _toks("SACRED CONGREGATION FOR THE DOCTRINE OF THE FAITH", "Decisions",
                 f"1. {LONG}", "CONGREGATION FOR THE DOCTRINE OF THE FAITH", "A) Decisions",
                 f"1. {LONG}", "B) Current theological opinions that argue for the “exact” rendering",
                 f"1. {LONG}", '5) “Reception”', LONG)
    sections = [t for k, _, t in toks if k == "section"]
    assert sections == ["A) Decisions",
                        "B) Current theological opinions that argue for the “exact” rendering",
                        '5) “Reception”']


def test_lettered_parts_rank_above_roman_sections_only_where_listed():
    runs = [["B. Doctrinal Difficulties", "I. Eucharist", "1) Eucharist as Sacrifice"],
            ["II. Ministry and Ordination"]]
    assert [lv for lv, _ in RC.heading_levels(runs, lettered=True)[1]] == [2]
    assert [lv for lv, _ in RC.heading_levels(runs, lettered=True)[0]] == [1, 2, 3]
    assert [lv for lv, _ in RC.heading_levels(runs)[1]] == [1]


def test_a_page_without_notes_keeps_its_closing_numbered_list():
    lines = [LONG, LONG, LONG, "C. Common Norms", "1. The Ordinary is competent.",
             "2. A chalice of wine.", "Sincerely yours in Christ,"]
    assert cut_notes(lines) == lines[:4]   # read as notes 1 and 2 ...
    assert cut_notes(lines, numbered_tail=False) == lines   # ... unless the page has none


def test_double_encoded_characters_are_repaired_for_the_listed_page_only():
    raw = b"<p>&Acirc;&laquo;People are called to joy.&Acirc;&raquo; W&Atilde;&frac14;rzburg</p>"
    with pytest.raises(ValueError):   # every listed sequence must still be on the page
        RC.page_markup("instruction-on-prayers-for-healing", raw)
    assert RC.page_markup("dominus-iesus", raw) is raw


@needs_sources
def test_further_ddf_texts_build_whole():
    by_title = {d.title: d for d in build_documents()}
    venite = by_title["Venite ad Me"]
    labels = [p.unit_label for p in venite.passages if p.unit_label]
    assert labels[0] == "§1" and labels[-1] == "§144" and len(labels) == 144
    assert venite.metadata["genre"] == "considerations"
    healing = by_title["Instruction on Prayers for Healing"]
    text = "\n".join(p.content for p in healing.passages)
    assert "Â" not in text and "«People are called to joy." in text
    assert "Art. 10" in text and healing.metadata["papal_approval"]
    sterilization = by_title["Responses on Sterilization in Catholic Hospitals"]
    assert [p.unit_label for p in sterilization.passages] == [None, "§1", "§2", "§3"]
    gluten = by_title["Circular Letter on Low-Gluten Altar Breads and Mustum"]
    assert [p.unit_label for p in gluten.passages if p.unit_label] == \
        [f"A, {n}" for n in range(1, 4)] + [f"B, {n}" for n in range(1, 5)] \
        + [f"C, {n}" for n in range(1, 8)]
    absolution = "\n".join(p.content for p in by_title["Response on General Absolution"].passages)
    assert "1) Norm III" in absolution and "2) Norm IV" in absolution
    assert "Praefectus" not in absolution and "Documenta" not in absolution
    faith = by_title["Note with Pastoral Recommendations for the Year of Faith"]
    assert {"IV, 10", "III, 10"} <= {p.unit_label for p in faith.passages}
    media = by_title["Instruction on Social Communication and the Doctrine of the Faith"]
    nums = [p.unit_label for p in media.passages if p.unit_label]
    assert nums == [f"§{n}" for n in range(1, 19)]
    article_one = next(p for p in media.passages if p.unit_label == "§1").content
    assert "1. Bishops, in as much" in article_one and "2. The faithful are also" in article_one
    arcic = by_title["Observations on the Final Report of ARCIC"]
    assert arcic.passages[0].content.startswith("The Co-Chairmen of the Anglican")
    assert [p.chapter_label for p in arcic.passages][-1] == "D. Final Remarks"


@needs_sources
def test_approvals_printed_outside_the_closing_paragraphs_are_found():
    by_title = {d.title: d for d in build_documents()}
    venite = by_title["Venite ad Me"]
    assert venite.metadata["papal_approval"].startswith("Pope Leo XIV, during the audience")
    assert "ordered its publication." in venite.passages[-1].content
    creed = by_title["Decisions on the Translation of Carnis Resurrectionem in the Apostles' Creed"]
    assert creed.metadata["papal_approval"].startswith("These decisions, after being approved")
    formulas = by_title["Declaration on the Approval of Translations of the Sacramental Formulas"]
    assert formulas.metadata["papal_approval"].startswith("With the approbation of the Holy Father")


@needs_sources
def test_the_directory_prints_no_double_encoded_characters():
    by_title = {d.title: d for d in build_documents()}
    directory = by_title["Directory on Popular Piety and the Liturgy"]
    assert not any("Â" in p.content for p in directory.passages)
    by_unit = {p.unit_label: p.content for p in directory.passages}
    assert "submitted to God’s plan of salvation" in by_unit["§101"]
    assert "the Son of God “who” was rich" in by_unit["§108"]
    assert "the Christian’s faith" in by_unit["§246"]


def test_a_numbered_answer_is_the_one_labelled():
    toks = _toks(LONG, "FIRST QUESTION", "Did the Council change the doctrine on the Church?",
                 "RESPONSE", f"1. {LONG}", "SECOND QUESTION", f"Whether that is so. {LONG}",
                 "RESPONSE", LONG)
    paras = [t for k, _, t in toks if k == "para"]
    assert [t.startswith("Response: ") for t in paras] == [False, False, True, False, True]


def test_an_answer_heading_with_no_answer_labels_nothing_in_the_next_question():
    toks = _toks(LONG, "FIRST QUESTION", "RESPONSE", "SECOND QUESTION", LONG)
    assert not any("Response:" in t for _, _, t in toks)


def test_a_short_numbered_answer_is_the_answer_not_a_heading():
    toks = _toks(LONG, "FIRST QUESTION", "Did the Council change the doctrine on the Church?",
                 "RESPONSE", "1. Negative", *[LONG] * 6)      # enough after it to be no endnote
    paras = [t for k, _, t in toks if k == "para"]
    assert paras[2] == "Response: Negative"
    assert not any(t.startswith("Response:") for t in paras[3:])
