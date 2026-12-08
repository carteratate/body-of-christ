"""The shared papal parser (corpus-cleanup 1.3a), on synthetic pages so CI runs it; the
vendored checks at the end need the sources."""
import json
import os
import re
import sys

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
os.environ.setdefault("QDRANT_URL", "http://localhost")
os.environ.setdefault("QDRANT_API_KEY", "x")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from bs4 import BeautifulSoup

from ingest import apostolic_exhortations, encyclicals, papal_common, papal_documents
from ingest.papal_common import tokens
from normalize.footnotes import strip_bare_callers, strip_note_callers

LONG = "These words are long enough to read as a real paragraph of the document. " * 4
_SOURCES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources")
_vendored = os.path.exists(os.path.join(_SOURCES, "encyclicals", "manifest.json"))
vendored = pytest.mark.skipif(not _vendored, reason="papal sources not vendored")


def _page(body: str) -> BeautifulSoup:
    return BeautifulSoup(f'<html><body><div class="entry-content">{body}</div></body></html>',
                         "lxml")


def _paras(toks):
    return [t for t in toks if t.kind == "para"]


def _build(body: str, tmp_path, slug="a-letter", title="A Letter", **labels):
    (tmp_path / f"{slug}.html").write_text(f'<div class="entry-content">{body}</div>',
                                           encoding="utf-8")
    entry = {"slug": slug, "title": title, "author": "Pius", "year": 1900,
             "file": f"{slug}.html", "url": "https://example.org/a",
             **(labels or {"genre": "encyclical"})}
    return papal_common.build_document(entry, "encyclicals", str(tmp_path))


def test_three_adapters_share_one_tokenizer():
    for module in (encyclicals, apostolic_exhortations, papal_documents):
        assert module.papal_common is papal_common
        assert not hasattr(module, "_tokens")


def test_li_body_is_kept():
    toks = tokens(_page(f"<p>Greetings and Apostolic Blessing.</p><ol><li>{LONG}</li>"
                        f"<li>Second {LONG}</li></ol><ol start='3'><li>Third {LONG}</li></ol>"))
    assert [(t.number, t.text[:5]) for t in _paras(toks)] == [(1, "These"), (2, "Secon"),
                                                              (3, "Third")]
    assert _paras(toks)[0].segments[0].locator.startswith("l")


def test_list_inside_a_section_stays_in_it():
    toks = tokens(_page(f"<p>1. {LONG}</p><ul><li>one point</li><li>another point</li></ul>"
                        f"<p>2. {LONG}</p>"))
    paras = _paras(toks)
    assert [t.number for t in paras] == [1, 2]
    assert "another point" in paras[0].text


def test_numbered_list_in_a_section_is_not_a_second_section():
    body = "".join(f"<p>{n}. {LONG}</p>" for n in range(1, 6))
    body += "<p>1. First point of a list</p><p>2. Second point of a list</p>"
    body += "".join(f"<p>{n}. {LONG}</p>" for n in range(6, 9))
    paras = _paras(tokens(_page(body)))
    assert [t.number for t in paras] == list(range(1, 9))


def test_word_export_footnotes_are_cut():
    html = (f'<p>1. {LONG}<a name="_ftnref1" href="#_ftn1">[1]</a></p><p>2. {LONG}</p>'
            '<p><a name="_ftn1" href="#_ftnref1">[1]</a> Cf. Jn 3:16.</p><p>Ibid., 12.</p>')
    paras = _paras(tokens(_page(html)))
    assert [t.number for t in paras] == [1, 2]
    assert "[1]" not in paras[0].text and "Ibid" not in paras[1].text


def test_hr_then_numbered_notes_are_cut():
    html = f"<p>1. {LONG}</p><p>2. {LONG}</p><hr/><p>1. Cf. Jn 3:16.</p><p>2. Ibid.</p>"
    assert [t.number for t in _paras(tokens(_page(html)))] == [1, 2]


def test_hr_before_any_number_is_a_masthead_rule():
    html = f"<p>To the Bishops.</p><hr/><p>1. {LONG}</p><p>2. {LONG}</p>"
    assert [t.number for t in _paras(tokens(_page(html)))] == [1, 2]


def test_numbered_heading_is_section():
    html = (f"<p>5. {LONG}</p><p>6. {LONG}</p><p>1. Education</p><p>7. {LONG}</p>")
    toks = tokens(_page(html))
    assert [t.number for t in _paras(toks)] == [5, 6, 7]
    assert any(t.kind == "section" and t.text == "Education" for t in toks)


def test_heading_moves_to_the_next_section(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>Dark Clouds</p><p>2. {LONG}</p>", tmp_path)
    assert doc.passages[0].content.rstrip().endswith("document.")
    assert doc.passages[1].content.startswith("Dark Clouds\n\n")
    assert doc.passages[1].chapter_label == "Dark Clouds"


def test_chapters_are_a_documents_divisions(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>CHAPTER ONE</p><p>DARK CLOUDS</p><p>2. {LONG}</p>"
                 f"<p>Shattered Dreams</p><p>3. {LONG}</p><p>CHAPTER TWO</p><p>4. {LONG}</p>",
                 tmp_path)
    labels = [p.chapter_label for p in doc.passages]
    assert labels == ["Introduction", "Chapter One: Dark Clouds", "Chapter One: Dark Clouds",
                      "Chapter Two"]
    assert doc.passages[2].content.startswith("Shattered Dreams\n\n")


def test_heading_never_sits_alone_on_a_card(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>Dark Clouds</p><p>2. {'A sentence of text. ' * 170}</p>",
                 tmp_path)
    assert all(len(p.content) > 100 for p in doc.passages)


def test_dating_and_signature_join_last_passage(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>2. {LONG}</p><p>Given at Rome, 1 May 1900.</p><p>PAUL VI</p>",
                 tmp_path)
    assert len(doc.passages) == 2
    assert doc.passages[-1].content.endswith("Given at Rome, 1 May 1900.\n\nPAUL VI")


def test_prayers_after_the_last_paragraph(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>2. {LONG}</p><p>Given at Rome.</p><p>A Prayer to the Creator</p>"
                 "<p>Lord, hear us.</p><p>An Ecumenical Prayer</p><p>O God, hear us.</p>", tmp_path)
    assert [p.anchor for p in doc.passages[-2:]] == ["a-letter/prayer-1", "a-letter/prayer-2"]
    assert doc.passages[-2].chapter_label == "A Prayer to the Creator"
    assert doc.passages[-2].content == "Lord, hear us."


def test_implicit_first_paragraph_when_numbering_starts_at_2(tmp_path):
    doc = _build(f"<p>To Our Venerable Brethren.</p><p>Venerable Brethren, Health and "
                 f"Apostolic Benediction.</p><p>{LONG}</p><p>2. {LONG}</p><p>3. {LONG}</p>",
                 tmp_path)
    assert doc.passages[0].anchor == "a-letter/preamble"
    assert len(doc.passages[0].content) < 250
    assert [p.unit_label for p in doc.passages[1:]] == ["§1", "§2", "§3"]


def test_prose_before_paragraph_one_after_a_masthead(tmp_path):
    doc = _build(f"<p>APOSTOLIC LETTER OF THE HOLY FATHER</p><p>{LONG}</p><p>1. {LONG}</p>", tmp_path)
    assert doc.passages[0].anchor == "a-letter/preface"
    assert doc.passages[0].reference == "A Letter, Preface"


def test_bucket_chapter_is_the_document_up_to_twenty_paragraphs(tmp_path):
    doc = _build("".join(f"<p>{n}. {LONG}</p>" for n in range(1, 5)), tmp_path)
    assert {p.chapter_label for p in doc.passages} == {"A Letter"}


def test_unnumbered_source_cites_by_chapter_not_by_an_invented_number(tmp_path):
    doc = _build(f"<p>{LONG}</p><p>{LONG}</p><p><b>The Roman Doctrine</b></p><p>{LONG}</p>", tmp_path)
    assert [p.unit_label for p in doc.passages] == [None, None, None]
    assert doc.passages[0].anchor == "a-letter/1"
    assert doc.passages[-1].anchor == "a-letter/4"     # the heading kept its count
    assert doc.passages[-1].reference == "A Letter, The Roman Doctrine"
    assert doc.passages[0].reference == "A Letter, Introduction (part 1 of 2)"


def test_callers_go_and_numbers_stay():
    html = (f'<p>1. A word<sup>12</sup> and “a quote”<a href="#n3">[3]</a> go on. {LONG}</p>'
            f"<p>2. {LONG}</p>")
    assert "12" not in _paras(tokens(_page(html)))[0].text
    assert strip_note_callers("He said so (35) and more [ 3 ] then.9 Next") == \
        "He said so and more then. Next"
    assert strip_note_callers("See (Rom. 12:10) and (cf. 1 Jn 4:8).") == \
        "See (Rom. 12:10) and (cf. 1 Jn 4:8)."
    assert strip_bare_callers("It is so. 3 For this, sess. 24 On Reform.") == \
        "It is so. For this, sess. 24 On Reform."


@pytest.mark.parametrize("citation", [
    "God is love (cf. 1 Jn 4:16).", "New creation. 2 Cor 5:17.", "Hope (cf. 1 Pt 3:15).",
    "As written. 1 Tim 2:5.", "See 1 Thess 5:19.",
])
def test_a_book_keeps_its_number(citation):
    assert strip_bare_callers(citation) == citation


def test_a_glued_number_before_a_book_is_no_caller():
    assert strip_note_callers("love (cf.1 Jn 4:16).") == "love (cf.1 Jn 4:16)."
    assert strip_note_callers("points out.9 Next") == "points out. Next"


def test_a_wrapped_caller_leaves_no_empty_marker():
    assert strip_note_callers("to nothing)[ ]: so says ( ) he") == "to nothing): so says he"
    html = f'<p>1. It is so (<a href="#n1">1</a>). {LONG}</p><p>2. {LONG}</p>'
    assert "()" not in strip_note_callers(_paras(tokens(_page(html)))[0].text)


def test_syllabus_ends_at_its_last_proposition():
    body = "".join(f"<p>{n}. Proposition number {n} of the list.</p>" for n in range(1, 81))
    toks = tokens(_page(body + f"<p>{LONG}</p><p>{LONG}</p>"), "syllabus-of-errors")
    assert len(_paras(toks)) == 80
    assert _paras(toks)[-1].text == "Proposition number 80 of the list."


def test_list_end_gives_the_closing_its_own_unit(tmp_path):
    body = "".join(f"<p>{n}. Proposition number {n} of the list.</p>" for n in range(1, 42))
    doc = _build(f"{body}<p>{LONG}</p><p>Last {LONG}<span>{{ added text</span></p>"
                 "<p>* Webmaster comment: from a source.</p>", tmp_path, slug="exsurge-domine",
                 title="Exsurge Domine")
    assert doc.passages[40].anchor == "exsurge-domine/41"
    assert doc.passages[40].content == "Proposition number 41 of the list."
    assert doc.passages[41].anchor == "exsurge-domine/closing"
    assert "Webmaster" not in doc.passages[-1].content


def test_editors_words_are_not_emitted(tmp_path):
    doc = _build(f"<p>This Exhortation, which the Holy Father addressed to the clergy.</p>"
                 f"<p>{LONG}</p><p>{LONG}</p>", tmp_path)
    assert not any("Holy Father addressed" in p.content for p in doc.passages)
    assert doc.passages[0].anchor == "a-letter/2"


def test_table_of_contents_is_not_text():
    html = (f"<p>Contents</p><p>INTRODUCTION [1-13]</p><p>1. Living in justice [24-25]</p>"
            f"<p>2. The Church as a sentinel [30]</p><p>INTRODUCTION</p><p>1. {LONG}</p><p>2. {LONG}</p>")
    paras = _paras(tokens(_page(html)))
    assert [t.number for t in paras] == [1, 2]
    assert paras[0].text.startswith("These")


def test_loose_text_in_a_container_is_read():
    html = f"<font>1. {LONG}<br/></font><p>2. {LONG}</p>"
    assert [t.number for t in _paras(tokens(_page(html)))] == [1, 2]


def test_source_url_is_recorded(tmp_path):
    doc = _build(f"<p>1. {LONG}</p>", tmp_path)
    assert doc.metadata["source_url"] == "https://example.org/a"
    assert doc.metadata["pope"] == "Pius"


def test_taken_anchors_name_a_never_live_unit(monkeypatch, tmp_path):
    monkeypatch.setitem(papal_common._UNIT_ANCHORS, "a-letter", {"1": "para-1"})
    doc = _build(f"<p>Greetings and Apostolic Blessing.</p><p>{LONG}</p><p>2. {LONG}</p>", tmp_path)
    assert doc.passages[1].anchor == "a-letter/para-1"
    assert doc.passages[1].unit_label == "§1"


def _every_manifest_entry() -> dict:
    # Every manifest entry, the documents 1.3d holds for permission included: the parser
    # still has to read them for their return.
    docs = []
    for module in (encyclicals, apostolic_exhortations, papal_documents):
        with open(os.path.join(module._SRC, "manifest.json"), encoding="utf-8") as f:
            docs += [papal_common.build_document(e, module.COLLECTION, module._SRC)
                     for e in json.load(f)]
    return {d.metadata["source_key"].split("/", 1)[1]: d for d in docs}


@pytest.fixture(scope="module")
def built():
    import build_cache
    return build_cache.cached(_every_manifest_entry)


def _chars(doc) -> int:
    return sum(len(p.content) for p in doc.passages)


@vendored
def test_list_bodies_are_kept(built):
    assert _chars(built["in-dominico-agro"]) >= 9500
    assert _chars(built["annus-qui-hunc"]) >= 60_000


@vendored
def test_no_passage_is_a_wall_of_citations(built):
    marker = re.compile(r"AAS|Ibid\.|op\. cit\.|Cf\.")
    # The Syllabus cites its source after each short proposition. A wall is several
    # citations: one or two in a short passage are the text's own (Ad Sinarum Gentem's "(Cf.
    # John 15. 6)").
    walls = [p.anchor for slug, d in built.items() if slug != "syllabus-of-errors"
             for p in d.passages
             if len(marker.findall(p.content)) >= 3
             and len(marker.findall(p.content)) * 1000 / len(p.content) >= 4]
    assert walls == []


@vendored
def test_no_short_passages(built):
    assert [p.anchor for d in built.values() for p in d.passages if len(p.content) < 20] == []


@vendored
def test_quanta_cura_paragraphs(built):
    doc = built["quanta-cura-1864"]
    labels = list(dict.fromkeys(p.unit_label for p in doc.passages if p.unit_label))
    assert labels == [f"§{n}" for n in range(1, 13)]
    assert len(doc.passages[0].content) < 250
    assert doc.passages[1].anchor == "quanta-cura-1864/para-1"
    assert not any(p.content.startswith("Gregory XVI, encyclical epistle") for p in doc.passages)


@vendored
def test_condemned_lists_end_at_their_propositions(built):
    syllabus = built["syllabus-of-errors"]
    assert len({p.unit_label for p in syllabus.passages if p.unit_label}) == 80
    assert syllabus.passages[-1].anchor == "syllabus-of-errors/80"
    exsurge = built["exsurge-domine"]
    assert len({p.unit_label for p in exsurge.passages if p.unit_label}) == 41
    last = next(p for p in exsurge.passages if p.anchor == "exsurge-domine/41")
    assert "\n" not in last.content


@vendored
def test_fratelli_tutti_shows_eight_titled_chapters(built):
    labels = list(dict.fromkeys(p.chapter_label for p in built["fratelli-tutti"].passages))
    assert len([x for x in labels if x.startswith("Chapter ")]) == 8
    assert "Chapter One: Dark Clouds Over a Closed World" in labels


def test_text_under_a_heading_with_no_number_is_its_own_unit(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>IV. SOCIALISM AND SECRET SOCIETIES</p><p>Pests of this kind. {LONG}</p>"
                 f"<p>V. ERRORS CONCERNING THE CHURCH</p><p>2. {LONG}</p>", tmp_path)
    prose = doc.passages[1]
    assert prose.anchor == "a-letter/text-1"
    assert prose.chapter_label == "IV. Socialism and Secret Societies"
    assert "Pests of this kind." in prose.content
    assert doc.passages[2].unit_label == "§2"
    assert "Pests" not in doc.passages[2].content


def test_dating_after_the_prayers_joins_the_last_prayer(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>2. {LONG}</p><p>A Prayer to the Creator</p><p>Lord, hear us.</p>"
                 "<p>Amen</p><p>Given at Rome, 1 May 1900.</p><p>Franciscus</p>", tmp_path)
    assert doc.passages[-1].content == \
        "Lord, hear us.\n\nAmen\n\nGiven at Rome, 1 May 1900.\n\nFranciscus"


def test_long_opening_paragraph_may_begin_with_a_vocative(tmp_path):
    doc = _build(f"<p>To Our Beloved Sons and Brothers.</p><p>Beloved sons and venerable "
                 f"brothers, {LONG}</p><p>2. {LONG}</p>", tmp_path)
    assert [p.unit_label for p in doc.passages] == [None, "§1", "§2"]
    assert doc.passages[1].content.startswith("Beloved sons")


def test_a_short_address_opens_the_first_paragraph(tmp_path):
    # Dilecti Amici's "Dear Friends,": too short to stand as a passage of its own.
    doc = _build(f"<p>Dear Friends,</p><p>1. {LONG}</p><p>2. {LONG}</p>", tmp_path)
    assert [p.unit_label for p in doc.passages] == ["§1", "§2"]
    assert doc.passages[0].content.startswith("Dear Friends,\n\n")


def test_preface_keeps_prose_ending_in_a_semicolon(tmp_path):
    doc = _build(f"<p>APOSTOLIC LETTER OF THE HOLY FATHER</p><p>{LONG}</p><p>Oh! {LONG};</p>"
                 f"<p>1. {LONG}</p>", tmp_path)
    assert "Oh!" in doc.passages[0].content


def test_division_before_text_before_the_first_number(tmp_path):
    doc = _build(f"<p>APOSTOLIC LETTER OF THE HOLY FATHER</p><p>{LONG}</p>"
                 f"<p align='center'><b>PART I</b></p><p>Second {LONG}</p><p>1. {LONG}</p>", tmp_path)
    assert [p.chapter_label for p in doc.passages][:2] == ["Introduction", "Part I"]
    assert doc.passages[1].reference == "A Letter, Part I"


def test_a_division_with_no_text_of_its_own_stays_in_the_label(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>PART FOUR</p><p>PASTORAL CARE</p><p>I. Stages of Care</p>"
                 f"<p>2. {LONG}</p><p>II. Structures</p><p>3. {LONG}</p>", tmp_path)
    assert doc.passages[1].chapter_label == "Part Four: Pastoral Care: I. Stages of Care"
    assert doc.passages[2].chapter_label == "II. Structures"


def test_masthead_of_an_unnumbered_source_is_no_chapter(tmp_path):
    doc = _build(f"<p>APOSTOLIC EXHORTATION OF HIS HOLINESS</p><p>May 9, 1975</p><p>{LONG}</p>"
                 f"<p>{LONG}</p>", tmp_path)
    assert doc.passages[0].anchor == "a-letter/2"
    assert doc.passages[0].content.startswith("These")
    assert doc.passages[0].chapter_label == "A Letter"


def test_unnumbered_source_of_any_length_has_no_paragraph_ranges(tmp_path):
    doc = _build("".join(f"<p>{LONG}</p>" for _ in range(25)), tmp_path)
    assert {p.chapter_label for p in doc.passages} == {"A Letter"}
    assert doc.passages[1].reference == "A Letter (part 2 of 25)"


def test_notes_heading_run_on_to_the_last_line_goes(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>Given at Rome, 1 May 1900. REFERENCES:</p>", tmp_path)
    assert doc.passages[-1].content.endswith("1 May 1900.")


@pytest.mark.parametrize("raw,label", [
    ("II. THE ISSUE OF WATER", "II. The Issue of Water"),
    ("VIII. THE PRAYER OF THE CHURCH", "VIII. The Prayer of the Church"),
    ('CHAPTER II - THE FRUITS OF DIALOGUE', "Chapter II - The Fruits of Dialogue"),
    ('"YOU SHALL BE MY WITNESSES"', '"You Shall Be My Witnesses"'),
])
def test_chapter_labels_are_cased(raw, label):
    assert papal_common._chapter_label(raw) == label


@vendored
def test_syllabus_prose_is_outside_the_propositions(built):
    syllabus = built["syllabus-of-errors"]
    by_anchor = {p.anchor: p for p in syllabus.passages}
    assert "Pests of this kind" not in by_anchor["syllabus-of-errors/19"].content
    assert "Pests of this kind" in by_anchor["syllabus-of-errors/text-4"].content


@vendored
def test_every_document_numbering_from_two_has_its_first_paragraph(built):
    assert [slug for slug, d in built.items()
            if any(p.unit_label == "§2" for p in d.passages)
            and not any(p.unit_label == "§1" for p in d.passages)] == []


def test_short_list_after_a_rule_is_notes():
    html = f"<p>1. {LONG}</p><p>2. {LONG}</p><p>Given at Rome.</p><hr/><ol><li>22.32.</li><li>I Cor 4.21.</li></ol>"
    assert "Cor" not in _paras(tokens(_page(html)))[-1].text


def test_dating_after_the_rule_stays_and_notes_go():
    html = (f"<p>1. {LONG}</p><p>2. {LONG}</p><hr/><p>Given at Rome, 1 May 1961.</p>"
            "<p>REFERENCES:</p><ul><li>1. Cf. 1 Tim. 3:15.</li></ul>")
    last = _paras(tokens(_page(html)))[-1].text
    assert last.endswith("Given at Rome, 1 May 1961.")


def test_site_logo_is_not_text():
    html = f"<p>1. {LONG}</p><p>2. {LONG}</p><h2>The Holy See</h2>"
    assert "Holy See" not in _paras(tokens(_page(html)))[-1].text


def test_bare_division_takes_its_title_past_an_epigraph(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>CHAPTER ONE</p><p>WE HAVE BELIEVED IN LOVE (cf. 1 Jn 4:16)</p>"
                 f"<p>“Go, take the scroll.”</p><p>2. {LONG}</p><p>CHAPTER TWO</p><p>3. {LONG}</p>",
                 tmp_path)
    assert doc.passages[1].chapter_label == "Chapter One: We Have Believed in Love (cf. 1 Jn 4:16)"
    assert "scroll" in doc.passages[1].content


def test_short_epigraph_before_a_subsection_is_no_card(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>CHAPTER TWO</p><p>THE GOSPEL OF HOPE</p><p>“Go, take the scroll.”</p>"
                 f"<p>I. The Lord calls</p><p>2. {LONG}</p><p>II. The whole Church</p><p>3. {LONG}</p>",
                 tmp_path)
    assert not any("/text-" in p.anchor for p in doc.passages)
    assert doc.passages[1].chapter_label == "Chapter Two: The Gospel of Hope: I. The Lord calls"


def test_run_on_number_splits_its_block():
    html = f"<p>1. {LONG}</p><p>2. {LONG}[38] 3. And here we are.</p><p>False Accusations 4. We wrote.</p><p>5. {LONG}</p>"
    assert [t.number for t in _paras(tokens(_page(html)))] == [1, 2, 3, 4, 5]


def test_misprinted_number_takes_the_one_the_run_leaves_free(monkeypatch):
    monkeypatch.setitem(papal_common._NUMBER_FIXES, "a-letter", {"90. In the first": 3})
    html = f"<p>1. {LONG}</p><p>2. {LONG}</p><p>90. In the first {LONG}</p><p>4. {LONG}</p>"
    assert [t.number for t in _paras(tokens(_page(html), "a-letter"))] == [1, 2, 3, 4]


def test_division_with_final_punctuation_is_a_chapter(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>CHAPTER I - WHAT GOOD MUST I DO? (Mt 19:16)</p><p>2. {LONG}</p>"
                 f"<p>CHAPTER II - QUANTA EST NOBIS VIA?</p><p>3. {LONG}</p>", tmp_path)
    assert doc.passages[1].chapter_label.startswith("Chapter I - What Good Must I Do?")
    assert doc.passages[0].content.rstrip().endswith("document.")


def test_a_word_beginning_part_is_no_division():
    assert not papal_common._MAJOR.match("Participation in the Eucharist")
    assert papal_common._MAJOR.match("Part One")


def test_short_line_closing_on_a_reference_is_a_heading(tmp_path):
    doc = _build(f'<p>1. {LONG}</p><p>"We cannot but speak" (Acts 4:20)</p><p>2. {LONG}</p>', tmp_path)
    assert doc.passages[1].content.startswith('"We cannot but speak"')


def test_a_very_long_opening_takes_its_headings_as_chapters(tmp_path):
    long = "These words are long enough to read as a real paragraph of the document. " * 45
    body = "".join(f"<p>{n}. {long}</p>" for n in range(1, 8))
    body += f"<p>8. {long}</p><p><i>Is hope individualistic?</i></p>" + "".join(
        f"<p>{n}. {long}</p>" for n in range(9, 18))
    body += f"<p><b>I. Prayer as a school of hope</b></p><p>18. {long}</p>" \
        f"<p><b>II. Action and suffering</b></p><p>19. {long}</p>"
    labels = list(dict.fromkeys(p.chapter_label for p in _build(body, tmp_path).passages))
    assert labels == ["Introduction", "Is hope individualistic?", "I. Prayer as a school of hope",
                      "II. Action and suffering"]


@vendored
def test_mulieris_dignitatem_keeps_its_book_numbers(built):
    text = " ".join(p.content for p in built["mulieris-dignitatem"].passages)
    assert "1 Jn 4:16" in text and "2 Cor 5:17" in text
    assert not re.search(r"\(cf\. (?:Cor|Pt|Tm)\b", text)


@vendored
def test_no_empty_markers(built):
    assert [p.anchor for d in built.values() for p in d.passages
            if re.search(r"\(\s*\)|\[\s*\]", p.content)] == []


@vendored
def test_menti_nostrae_keeps_paragraphs_125_and_126_apart(built):
    by_label = {p.unit_label: p for p in built["menti-nostrae"].passages}
    assert by_label["§125"].anchor == "menti-nostrae/126"
    assert "\n\nOrdinarily, carrying out" in by_label["§125"].content
    assert by_label["§126"].anchor == "menti-nostrae/126-2"


def test_a_numbered_closing_date_joins_the_last_paragraph(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>2. {LONG}</p><p>3. Given at Rome, 1 May 1900.</p>", tmp_path)
    assert [p.unit_label for p in doc.passages] == ["§1", "§2"]
    assert doc.passages[-1].content.endswith("Given at Rome, 1 May 1900.")


def test_a_last_paragraph_opening_on_given_is_no_date(tmp_path):
    doc = _build(f"<p>1. {LONG}</p><p>2. Given these facts, we ask you to pray.</p>", tmp_path)
    assert [p.unit_label for p in doc.passages] == ["§1", "§2"]


def test_a_citation_number_opens_no_paragraph():
    html = f"<p>1. {LONG} see vol. 2. The next sentence goes on.</p><p>3. {LONG}</p><p>4. {LONG}</p>"
    paras = _paras(tokens(_page(html)))
    assert [t.number for t in paras] == [1, 3, 4]
    assert "vol. 2. The next" in paras[0].text


@vendored
def test_no_card_is_only_a_date(built):
    assert [p.anchor for d in built.values() for p in d.passages
            if len(p.content) < 300 and re.match(r"\[?(?:Given|Dated)\b", p.content)
            and re.search(r"\d{4}|[Pp]ontificate", p.content)] == []


def test_genre_and_form_reach_document_metadata(tmp_path):
    doc = _build(f"<p>1. {LONG}</p>", tmp_path, genre="encyclical", form="brief")
    assert doc.metadata["genre"] == "encyclical" and doc.metadata["form"] == "brief"
    assert all("genre" not in (p.metadata or {}) for p in doc.passages)
    assert "form" not in _build(f"<p>1. {LONG}</p>", tmp_path).metadata


def test_a_manifest_without_genre_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no genre"):
        _build(f"<p>1. {LONG}</p>", tmp_path, form="bull")


# --------------------------------------------------------------------------- 1.3c

def test_rule_set_inside_inline_markup_still_opens_the_notes():
    # vatican.va's Quas Primas: `<i><font><hr/></font></i>`, which lxml moves into an
    # empty paragraph.
    html = (f"<p>1. {LONG}</p><p>2. {LONG}</p><i><font><hr/></font></i>"
            "<p>1. Eph. iii, 9.</p><p>2. Dan. vii, 13-14.</p><p>3. Num. xxiv, 19.</p>")
    assert [t.number for t in _paras(tokens(_page(html)))] == [1, 2]


@pytest.mark.parametrize("misprint", ["28, The Church", "2 8. The Church", "Z 28. The Church"])
def test_a_misprinted_number_loses_only_its_number(monkeypatch, misprint):
    # Libertas prints "28," and Humanae Vitae "1<b>4.</b>", read as "1 4.".
    monkeypatch.setitem(papal_common._NUMBER_FIXES, "a-letter", {misprint: 3})
    html = (f"<p>1. {LONG}</p><p>2. {LONG}</p><p>{misprint}, indeed. {LONG}</p>"
            f"<p>4. {LONG}</p>")
    paras = _paras(tokens(_page(html), "a-letter"))
    assert [t.number for t in paras] == [1, 2, 3, 4]
    assert paras[2].text.startswith("The Church, indeed. These words")


def test_a_first_paragraph_opening_with_to_is_no_address(tmp_path):
    # Mirae Caritatis §1: "To examine into the nature …".
    doc = _build(f"<p>To Our Venerable Brethren, the Patriarchs.</p><p>Venerable Brethren, "
                 f"Health and Apostolic Benediction.</p><p>To examine into the nature. {LONG}</p>"
                 f"<p>2. {LONG}</p>", tmp_path)
    assert doc.passages[0].anchor == "a-letter/preamble"
    assert doc.passages[1].unit_label == "§1"
    assert doc.passages[1].content.startswith("To examine")


def test_a_short_first_paragraph_after_the_salutation(tmp_path):
    # Pacem in Terris §1 is 180 characters, under the implicit first paragraph's 200.
    short = "Peace on Earth can never be established, never guaranteed, except by the " \
            "diligent observance of the divinely established order."
    doc = _build(f"<p>To Our Venerable Brethren.</p><p>Venerable Brethren, Health and "
                 f"Apostolic Benediction.</p><p>{short}</p><p>2. {LONG}</p>", tmp_path)
    assert [p.unit_label for p in doc.passages] == [None, "§1", "§2"]
    assert doc.passages[1].content == short


def test_short_prose_after_the_salutation_running_on_stays_in_the_preamble(tmp_path):
    # Ubi Primum: the line before the quotation ends on a colon, and §1 is its own block.
    lead = "When it first pleased God to raise Us to the supreme See, He entrusted to Us " \
           "the power of the Vicar of Christ, as these words declare:"
    doc = _build(f"<p>To Our Venerable Brothers.</p><p>Venerable Brothers, Greetings and "
                 f"Apostolic Benediction.</p><p>{lead}</p><p>{LONG}</p><p>2. {LONG}</p>",
                 tmp_path)
    assert lead in doc.passages[0].content
    assert doc.passages[1].unit_label == "§1"


def test_lost_spaces_go_back_only_where_listed(monkeypatch, tmp_path):
    monkeypatch.setitem(papal_common._LOST_SPACES, "a-letter", {"haveseen": "have seen"})
    body = f"<p>1. We haveseen it,and said so; hesaw it. {LONG}</p><p>2. {LONG}</p>"
    assert "We have seen it, and said so; hesaw it." in _build(body, tmp_path).passages[0].content
    other = _build(body, tmp_path, slug="b-letter", title="B Letter").passages[0].content
    assert "We haveseen it,and said so" in other


def test_a_new_translation_declares_its_text_replaced(monkeypatch, tmp_path):
    body = f"<p>1. {LONG}</p><p>2. {LONG}</p>"
    monkeypatch.setitem(papal_common._NEW_TRANSLATION, "a-letter", None)
    assert {p.metadata.get("text_replaced") for p in _build(body, tmp_path).passages} \
        == {papal_common.TEXT_REPLACED}
    monkeypatch.setitem(papal_common._NEW_TRANSLATION, "a-letter", frozenset({"2"}))
    assert [p.metadata.get("text_replaced") for p in _build(body, tmp_path).passages] \
        == [None, papal_common.TEXT_REPLACED]


# The 23 modern documents taken from vatican.va's English (1.3c).
FROM_VATICAN = (
    "immortale-dei", "libertas", "rerum-novarum", "providentissimus-deus",
    "divinum-illud-munus", "mirae-caritatis", "pascendi-dominici-gregis",
    "spiritus-paraclitus", "quas-primas", "casti-connubii", "quadragesimo-anno",
    "mit-brennender-sorge", "divini-redemptoris", "mystici-corporis-christi",
    "divino-afflante-spiritu", "mediator-dei", "humani-generis", "munificentissimus-deus",
    "mater-et-magistra", "pacem-in-terris", "ecclesiam-suam", "mysterium-fidei",
    "humanae-vitae",
)


def test_the_vatican_documents_are_the_vendor_scripts():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
    import vendor_sources

    assert vendor_sources._MOVED_TO_VATICAN == frozenset(FROM_VATICAN)
    urls = {vendor_sources._slug(t): u for t, _, _, u in vendor_sources.ENCYCLICALS}
    assert all(urls[s].startswith("https://www.vatican.va/content/") for s in FROM_VATICAN)
    assert set(papal_common._NEW_TRANSLATION) <= set(FROM_VATICAN)
    # The lost-space table may list any page taken from vatican.va (the papal coverage
    # plan's phase 2 pages lost theirs too), never another site's.
    vatican = {vendor_sources._slug(t) for lst in (vendor_sources.ENCYCLICALS,
                                                   vendor_sources.APOSTOLIC_EXHORTATIONS,
                                                   vendor_sources.PAPAL_DOCUMENTS)
               for t, _, _, u in lst if u.startswith("https://www.vatican.va/content/")}
    assert set(papal_common._LOST_SPACES) <= vatican


@vendored
def test_the_vatican_documents_come_from_vatican_va(built):
    for slug in FROM_VATICAN:
        doc = built[slug]
        assert doc.metadata["url"].startswith("https://www.vatican.va/content/"), slug
        assert not any("papalencyclicals" in p.content.lower() for p in doc.passages), slug


@vendored
def test_mysterium_fidei_paragraphs_keep_the_ids_of_their_live_text(built):
    # The old text printed no numbers, so its anchors were places: vatican.va's §1 is the
    # live /3. Each paragraph carries the anchor of the first live unit it holds.
    doc = built["mysterium-fidei"]
    first = {p.unit_label: p.anchor for p in doc.passages if "/from-" not in p.anchor}
    assert first["§1"] == "mysterium-fidei/3"
    assert first["§30"] == "mysterium-fidei/34"
    assert first["§10"] == "mysterium-fidei/para-10"
    assert first["§76"] == "mysterium-fidei/93"
    assert doc.passages[0].anchor == "mysterium-fidei/1"


@vendored
def test_the_lost_spaces_are_back(built):
    from ocr.words import words

    for slug, joins in papal_common._LOST_SPACES.items():
        left = set(joins) & set(words(" ".join(p.content for p in built[slug].passages)))
        assert joins and not left, (slug, sorted(left))


@vendored
def test_indulgentiarum_doctrinas_norms_are_units_and_keep_their_citations(built):
    doc = built["indulgentiarum-doctrina"]
    norms = [p for p in doc.passages if p.anchor.startswith("indulgentiarum-doctrina/norm-")]
    assert [p.unit_label for p in norms] == [f"Norm {n}" for n in range(1, 21)]
    assert norms[0].reference.endswith(", Norm 1")
    # "n.11" is a citation of norm 11, not a note caller glued to "n.".
    assert 'contained in n.11 for those who are "impeded."' in doc.passages[
        [p.anchor for p in doc.passages].index("indulgentiarum-doctrina/norm-7")].content


@vendored
@pytest.mark.parametrize("slug, signature", [("miranda-prorsus", "PIUS XII POPE"),
                                             ("paenitemini", "PAUL VI")])
def test_an_unnumbered_documents_signature_ends_its_last_passage(built, slug, signature):
    assert built[slug].passages[-1].content.endswith("\n\n" + signature)


def test_a_chapter_heading_is_no_popes_signature():
    assert papal_common._POPE_SIGNATURE.match("PIUS XII POPE")
    assert papal_common._POPE_SIGNATURE.match("LEO XIII")
    assert not papal_common._POPE_SIGNATURE.match("CHAPTER III")


@vendored
def test_a_greeting_after_the_masthead_is_the_preamble(built):
    assert built["haurietis-aquas"].passages[0].content == \
        "Venerable Brethren: Health and Apostolic Benediction."
    assert built["octogesima-adveniens"].passages[0].content.startswith("To Cardinal Maurice Roy")
    assert built["vicesimus-quintus-annus"].passages[0].content.startswith(
        "To all my Brothers in the Episcopate")
    # A bull's address in capitals is its preamble; the title line above it is masthead.
    assert built["incarnationis-mysterium"].passages[0].content.startswith(
        "JOHN PAUL BISHOP SERVANT OF THE SERVANTS OF GOD TO ALL THE FAITHFUL")
    assert built["misericordiae-vultus"].passages[0].content.endswith("GRACE, MERCY, AND PEACE")


@vendored
def test_a_page_without_paren_callers_keeps_its_parenthesised_years(built):
    text = "\n".join(p.content for p in built["in-unitate-fidei"].passages)
    assert "The Edict of Milan (313), issued" in text
    assert "the Council of Chalcedon (451) would" in text


@vendored
def test_a_caller_between_two_words_leaves_a_space(built):
    text = "\n".join(p.content for p in built["vicesimus-quintus-annus"].passages)
    assert "on the Liturgy and have" in text and "anticipated” the Dogmatic" in text


@vendored
def test_phase_2_pages_build_as_printed(built):
    # The address that opens an unnumbered page is its preamble; the text keeps its count.
    assert [p.anchor for p in built["quae-ad-nos"].passages] == ["quae-ad-nos/preamble",
                                                                 "quae-ad-nos/2"]
    # A number the page misprints, and one it lost.
    labels = lambda slug: [p.unit_label for p in built[slug].passages if p.unit_label]
    assert labels("sacra-propediem")[:3] == ["§1", "§2", "§3"]
    assert "§10" in labels("ad-extremas")
    # The address misprinted "T o" is the preamble.
    assert built["maximam-gravissimamque"].passages[0].content.startswith("To the eminent")
    # A Latin signature closes the text; the page's source note is not text.
    last = built["allorche-fummo-chiamati"].passages[-1].content
    assert last.endswith("\n\nBENEDICTUS PP. XV") and "AAS 7" not in last


def test_a_title_with_an_accent_is_its_own_slug():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
    import vendor_sources
    assert vendor_sources._slug("Allorché fummo chiamati") == "allorche-fummo-chiamati"
    # Only accents go; a dash still parts words.
    assert vendor_sources._slug("Joint Catholic–Orthodox Declaration") \
        == "joint-catholic-orthodox-declaration"
    assert papal_common._disambiguate_title("Joint Catholic–Orthodox Declaration",
                                            "joint-catholic-orthodox-declaration", 1965) \
        == "Joint Catholic–Orthodox Declaration"
    assert papal_common._disambiguate_title("Allorché fummo chiamati",
                                            "allorche-fummo-chiamati", 1915) \
        == "Allorché fummo chiamati"


@vendored
def test_a_capitals_masthead_gives_its_address_to_the_preamble(built):
    assert built["iniquis-afflictisque"].passages[0].content.startswith(
        "TO THE VENERABLE BRETHREN, THE PATRIARCHS, PRIMATES, ARCHBISHOPS")
    assert built["dilectissima-nobis"].passages[0].content.startswith(
        "TO THE EMINENT CARDINALS: FRANCISCO VIDAL Y BARRAQUER")
    # A subject's "TO" is not an address (Miserentissimus Redemptor: "… TO THE SACRED HEART").
    assert built["miserentissimus-redemptor"].passages[0].content.startswith(
        "TO OUR VENERABLE BRETHREN")
    # A modern masthead keeps its greeting as text.
    assert not built["redemptor-hominis"].passages[0].content.startswith("TO ")


@vendored
def test_a_heading_before_the_unprinted_first_paragraph_opens_its_section(built):
    assert built["grande-munus"].passages[1].chapter_label \
        == "Cyril and Methodius, Missionaries to the Slavs"
    assert built["custodi-di-quella-fede"].passages[1].chapter_label \
        == "Deplorable Conditions in Italy"
    # Alone it is a subtitle: Rerum Novarum keeps its paragraphs in chunks.
    assert built["rerum-novarum"].passages[1].chapter_label == "Paragraphs 1–20"


def test_an_unnumbered_letters_address_in_capitals_is_its_preamble(tmp_path):
    # The letter on Duns Scotus: masthead, then "TO OUR VENERABLE BROTHER … ON THE OCCASION
    # OF …", then unnumbered text. The address takes no count, so the text keeps its anchors.
    doc = _build("<p>APOSTOLIC LETTER OF HIS HOLINESS BENEDICT XVI</p>"
                 "<p>TO OUR VENERABLE BROTHER CARDINAL JOACHIM MEISNER AND TO ALL THOSE AT THE "
                 "CONGRESS ON THE OCCASION OF THE SEVENTH CENTENARY</p>"
                 f"<p>Rejoice, City of Cologne, {LONG}</p><p>{LONG}</p>", tmp_path)
    assert doc.passages[0].anchor == "a-letter/preamble"
    assert doc.passages[0].content.startswith("TO OUR VENERABLE BROTHER")
    assert doc.passages[1].anchor == "a-letter/1"


def test_a_capitals_line_naming_a_subject_is_the_masthead(tmp_path):
    doc = _build("<p>ENCYCLICAL LETTER</p><p>TO OUR VENERABLE BRETHREN THE PATRIARCHS ON MOTION "
                 f"PICTURES, RADIO AND TELEVISION</p><p>Rejoice, {LONG}</p><p>{LONG}</p>", tmp_path)
    assert doc.passages[0].anchor == "a-letter/1"
# --- Church law's legislation (papal coverage plan, phase 3): `tokens(..., articles=True)`

def _law(body: str, slug="a-law", title="A Law"):
    entry = {"slug": slug, "title": title, "author": "Pope Francis", "year": 2020,
             "file": f"{slug}.html", "url": "https://example.org/law", "genre": "motu-proprio"}
    toks = papal_common.tokens(_page(body), slug, articles=True)
    return papal_common.document_from_tokens(entry, "church-law", toks)


def test_a_law_is_read_article_by_article():
    doc = _law(f"<p>{LONG}</p><p>Therefore I decree the following:</p>"
               f"<p>General Norms</p><p>Art. 1. {LONG}</p><p>§ 2. {LONG}</p>"
               f"<p>Art. 2 {LONG}</p><p>Art. 3. {LONG}</p>"
               "<p>Given in Rome, at Saint Peter’s, on 1 May 2020, the eighth year.</p>"
               "<p>FRANCIS</p>")
    arts = [p for p in doc.passages if p.unit_label and p.unit_label.startswith("Art.")]
    assert [p.unit_label for p in arts] == ["Art. 1", "Art. 2", "Art. 3"]
    assert [p.anchor for p in arts] == ["a-law/art-1", "a-law/art-2", "a-law/art-3"]
    assert arts[0].chapter_label == "General Norms"
    assert "§ 2." in arts[0].content          # the paragraphs after an article are its own
    assert doc.passages[-1].content.endswith("FRANCIS")


def test_an_article_run_on_in_a_paragraph_is_its_own():
    # Summorum Pontificum: "… we decree the following: <br><br> Art 1. The Roman Missal …"
    doc = _law(f"<p>{LONG} we decree the following:<br><br>Art 1. {LONG}</p>"
               f"<p>Art. 2. {LONG} Art. 3. {LONG}</p><p>Art. 4. {LONG}</p>")
    assert [p.unit_label for p in doc.passages if p.unit_label] == \
        ["Art. 1", "Art. 2", "Art. 3", "Art. 4"]


def test_an_article_the_law_quotes_is_not_one_of_its_own():
    # Maiorem Hac Dilectionem amends another law's articles: "Art. 1:" then the new text.
    doc = _law(f"<p>Art. 1</p><p>{LONG}</p><p>Art. 2</p><p>The following is modified:</p>"
               f"<p>Art. 1:</p><p>“{LONG}”</p><p>Art. 3</p><p>{LONG}</p>")
    assert [p.unit_label for p in doc.passages if p.unit_label] == ["Art. 1", "Art. 2", "Art. 3"]
    assert "Art. 1:" in doc.passages[1].content


def test_an_article_printing_only_its_number_holds_its_title():
    # Episcopalis Communio: "Art. 1", "Presidency and Format of the Synod Assemblies", "§1. …"
    doc = _law(f"<p>Art. 1</p><p>Presidency and Format</p><p>§1. {LONG}</p>"
               f"<p>Art. 2</p><p>Members</p><p>§1. {LONG}</p><p>Art. 3</p><p>Sessions</p>"
               f"<p>§1. {LONG}</p>")
    first = doc.passages[0]
    assert first.unit_label == "Art. 1"
    assert first.content.startswith("Art. 1\n\nPresidency and Format\n\n§1.")


def test_articles_numbered_in_roman_numerals():
    # Apostolica Sollicitudo, cited as "articles V and VIII".
    doc = _law(f"<p>{LONG}</p><p>I</p><p>{LONG}</p><p>II</p><p>{LONG}</p><p>III</p><p>{LONG}</p>")
    arts = [p for p in doc.passages if p.unit_label]
    assert [(p.unit_label, p.anchor) for p in arts] == \
        [("Art. I", "a-law/art-1"), ("Art. II", "a-law/art-2"), ("Art. III", "a-law/art-3")]


def test_a_part_number_over_a_heading_is_no_article():
    # Divinus Perfectionis Magister: "I", "INQUIRIES TO BE MADE BY BISHOPS", "1) …".
    doc = _law(f"<p>{LONG}</p><p>I</p><p>INQUIRIES BY BISHOPS</p><p>1) {LONG}</p>"
               f"<p>II</p><p>THE CONGREGATION</p><p>2) {LONG}</p><p>III</p><p>THE CARDINALS</p>"
               f"<p>3) {LONG}</p>")
    assert not any((p.unit_label or "").startswith("Art.") for p in doc.passages)


def test_a_second_series_of_articles_is_named_for_its_heading():
    # Veritatis Gaudium: the Congregation's Norms of Application number from 1 again.
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. {LONG}</p>"
               f"<p>NORMS OF APPLICATION</p><p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p>")
    labels = [p.unit_label for p in doc.passages if p.unit_label]
    assert labels[3:] == ["Norms of Application, Art. 1", "Norms of Application, Art. 2"]
    assert doc.passages[3].anchor == "a-law/norms-of-application-art-1"
    assert len({p.reference for p in doc.passages}) == len(doc.passages)


def test_an_articles_title_over_its_canons_is_a_heading():
    # Mitis Iudex Dominus Iesus: "Art. 1 – The Competent Forum and Tribunals", then canons.
    doc = _law(f"<p>Art. 1 – The Competent Forum</p><p>Can. 1671 § 1. {LONG}</p>"
               f"<p>Can. 1672. {LONG}</p><p>Art. 2 – The Right to Challenge</p>"
               f"<p>Can. 1674 § 1. {LONG}</p>")
    assert [(p.unit_label, p.chapter_label) for p in doc.passages] == [
        ("Can. 1671", "Art. 1 – The Competent Forum"), ("Can. 1672", "Art. 1 – The Competent Forum"),
        ("Can. 1674", "Art. 2 – The Right to Challenge")]


def test_a_laws_notes_after_the_signature_are_not_text():
    # Antiqua Ordinatione: "POPE BENEDICT XVI", then "1. PIUS X, Apostolic Constitution …".
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. {LONG}</p>"
               "<p>Given at Rome, at Saint Peter’s, on 21 June 2008, the fourth of Our "
               "Pontificate.</p><p>POPE BENEDICT XVI</p>"
               "<p>1. PIUS X, Apostolic Constitution Sapienti consilio, in AAS 1 (1909) 7.</p>")
    assert doc.passages[-1].content.endswith("POPE BENEDICT XVI")
    assert not any("Sapienti consilio" in p.content for p in doc.passages)


def test_a_laws_printed_index_is_not_text():
    # Praedicate Evangelium's INDEX, then its preamble, part I.
    doc = _law(f"<p>INDEX</p><p>I. Preamble</p><p>II. Principles</p>"
               f"<p>III. General Norms (art. 1-43)</p><p>I.</p><p>PREAMBLE</p><p>1. {LONG}</p>"
               f"<p>2. {LONG}</p><p>II.</p><p>PRINCIPLES</p><p>1. {LONG}</p><p>2. {LONG}</p>"
               f"<p>III.</p><p>General Norms</p><p>Art. 1</p><p>{LONG}</p><p>Art. 2</p>"
               f"<p>{LONG}</p><p>Art. 3</p><p>{LONG}</p>")
    assert not any("(art. 1-43)" in p.content for p in doc.passages)
    assert [p.unit_label for p in doc.passages][:4] == ["I, §1", "I, §2", "II, §1", "II, §2"]
    assert doc.passages[4].chapter_label.startswith("III. General Norms")


def test_a_dated_closing_in_rome_and_the_popes_name_close_the_text(tmp_path):
    # Totum Amoris Est: "Rome, Saint John Lateran, 28 December 2022", then "FRANCIS".
    doc = _build(f"<p>APOSTOLIC LETTER</p><p>{LONG}</p><p>{LONG}</p>"
                 "<p>Rome, Saint John Lateran, 28 December 2022</p><p>FRANCIS</p>", tmp_path)
    assert doc.passages[-1].content.endswith("28 December 2022\n\nFRANCIS")


def test_a_bulls_address_under_its_intitulation_is_its_preamble(tmp_path):
    # Spes Non Confundit; and "My dear brothers in the Episcopate," (A Concilio
    # Constantinopolitano I) is a greeting.
    doc = _build("<p>BULL OF INDICTION</p><p>FRANCIS BISHOP OF ROME SERVANT OF THE SERVANTS "
                 "OF GOD</p><p>TO ALL WHO READ THIS LETTER MAY HOPE FILL YOUR HEARTS</p>"
                 f"<p>1. {LONG}</p><p>2. {LONG}</p>", tmp_path)
    assert doc.passages[0].content.endswith("MAY HOPE FILL YOUR HEARTS")
    doc = _build(f"<p>APOSTOLIC LETTER TO THE BISHOPS</p><p>My dear brothers in the "
                 f"Episcopate,</p><p>1. {LONG}</p><p>2. {LONG}</p>", tmp_path)
    assert doc.passages[0].content == "My dear brothers in the Episcopate,"


def test_a_spaced_caller_is_dropped(tmp_path):
    # Aeterna Dei Sapientia §5: "De Incarnatione Domini ( 6 ) against the Nestorians".
    doc = _build(f"<p>1. {LONG} De Incarnatione Domini ( 6 ) against the Nestorians.</p>"
                 f"<p>2. {LONG}</p>", tmp_path)
    assert "Domini against the Nestorians" in doc.passages[0].content


# Known limits of a law's closing rule, for laws added later (none of phase 3's 44 prints
# these; Sol's review of 6 Dec 2026, S1-S6). Each is strict: a fix turns it into a failure
# to remove the mark.
_DATED_LINE = "<p>Given in Rome, at Saint Peter’s, on 1 May 2020, the eighth year.</p><p>FRANCIS</p>"


def _closing(doc):
    return next((p.content for p in doc.passages if p.anchor.endswith("/closing")), "")


def _article(doc, label):
    return "\n\n".join(p.content for p in doc.passages if p.unit_label == label)


@pytest.mark.xfail(strict=True, reason="known limit S1: a title ending in a citation reads as text")
def test_limit_a_title_ending_in_a_citation_keeps_its_article_text():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3 — Applications (can. 45)</p>"
               f"<p>{LONG}</p><p>I decree this.</p>{_DATED_LINE}")
    assert LONG.strip() in _article(doc, "Art. 3")


@pytest.mark.xfail(strict=True, reason="known limit S2: only the first plain list item after a colon")
def test_limit_a_bulleted_list_after_a_colon_stays_in_its_article():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. The following apply:</p>"
               f"<ul><li>the first rule;</li><li>the second rule.</li></ul><p>I decree this.</p>"
               f"{_DATED_LINE}")
    assert "the second rule." in _article(doc, "Art. 3")


@pytest.mark.xfail(strict=True, reason="known limit S3: 'Can. 838:' after a last article")
def test_limit_an_amended_canon_after_a_last_article_continues_it():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. Canon 838 is amended.</p>"
               f"<p>Can. 838: The ordering of the sacred liturgy.</p><p>I decree this.</p>"
               f"{_DATED_LINE}")
    assert "Can. 838:" in _article(doc, "Art. 3")


@pytest.mark.xfail(strict=True, reason="known limit S3: 'Article N of this letter' as a clause")
def test_limit_a_clause_naming_an_article_closes_the_law():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. {LONG}</p>"
               f"<p>Article 3 of this letter takes effect immediately.</p>{_DATED_LINE}")
    assert _closing(doc).startswith("Article 3 of this letter")


@pytest.mark.xfail(strict=True, reason="known limit S4: several double breaks in one paragraph")
def test_limit_several_double_breaks_in_one_paragraph_each_divide_it():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. The rule.<br/><br/>"
               f"§ 2. More of it.<br/><br/>We promulgate this.</p>{_DATED_LINE}")
    assert _closing(doc).startswith("We promulgate this.")


@pytest.mark.xfail(strict=True, reason="known limit S5: a list after a colon runs into a Conclusion")
def test_limit_a_printed_conclusion_ends_an_articles_list():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. The following apply:</p>"
               f"<p>a) the rule;</p><p>Conclusion</p><p>{LONG}</p>{_DATED_LINE}")
    assert "Conclusion" not in _article(doc, "Art. 3")
    assert LONG.strip() not in _closing(doc)


@pytest.mark.xfail(strict=True, reason="known limit S6: a second instrument's prose as a closing")
def test_limit_a_second_instruments_prose_is_not_a_closing():
    doc = _law(f"<p>Art. 1. {LONG}</p><p>Art. 2. {LONG}</p><p>Art. 3. {LONG}</p>"
               f"<p>I decree this.</p>{_DATED_LINE}<p>A second letter, set out after the first, "
               f"in prose of its own. {LONG}</p><p>Its second paragraph. {LONG}</p>"
               f"<p>Given in Rome, on 2 May 2020, the eighth year.</p>")
    assert not any(p.anchor.endswith("/closing-2") for p in doc.passages)


def test_a_law_numbered_by_division_with_no_greeting_and_cited_headings():
    """Ecclesiae Sanctae (papal coverage plan, phase 3): a motu proprio with no greeting,
    then sets of norms "I." to "III." each numbering from 1. Its introduction, dating line
    and signature are one preface; a heading in bold capitals with its citation is a
    heading; a numbered heading inside a set that does not number from 1 again is no set."""
    toks = tokens(_page(
        "<p>APOSTOLIC LETTER</p><p>ECCLESIAE SANCTAE</p>"
        f"<p>The governing of holy Church {LONG}</p><p>We order that {LONG}</p>"
        "<p>Given at Rome at St. Peter's, August 6, 1966, in the fourth year.</p>"
        "<p>POPE PAUL VI</p>"
        "<p>I. NORMS FOR THE IMPLEMENTATION OF THE FIRST DECREE</p>"
        f"<p>The Episcopal Office {LONG}</p><p>That bishops may {LONG}</p>"
        "<p><b>THE POWER OF DIOCESAN BISHOPS<br/></b>(No. 8 of The Decree Christus Dominus)</p>"
        f"<p>1. {LONG}</p><p>2. {LONG}</p>"
        "<p><b>FOSTERING PASTORAL STUDY AND SCIENCE<br/></b>(NO. 16 OF THE DECREE CHRISTUS "
        "DOMINUS<br/> AND NO. 19 OF THE DECREE PRESBYTERORUM ORDINIS)</p>"
        f"<p>3. {LONG}</p>"
        "<p>II. NORMS FOR THE IMPLEMENTATION OF THE SECOND DECREE</p>"
        f"<p>1. {LONG}</p><p>2. {LONG}</p>"
        "<p>III. MORTIFICATION (NOS. 5 AND 12 OF THE DECREE PERFECTAE CARITATIS)</p>"
        f"<p>3. {LONG}</p>"), "ecclesiae-sanctae")
    assert toks[0].kind == "preface" and toks[0].text.startswith("The governing")
    assert toks[0].text.endswith("Given at Rome at St. Peter's, August 6, 1966, in the fourth "
                                 "year.\n\nPOPE PAUL VI")
    assert [(t.part, t.number) for t in _paras(toks)] == [
        ("I", 1), ("I", 2), ("I", 3), ("II", 1), ("II", 2), ("II", 3)]
    prefaces = [t for t in toks if t.kind == "preface"]
    assert len(prefaces) == 2 and prefaces[1].text.count("\n\n") == 1   # the set's two paragraphs
    heads = [t.text for t in toks if t.kind == "section"]
    assert "THE POWER OF DIOCESAN BISHOPS (No. 8 of The Decree Christus Dominus)" in heads
    assert any(h.startswith("FOSTERING PASTORAL STUDY") for h in heads)
    assert any(h.startswith("III. MORTIFICATION") for h in heads)
