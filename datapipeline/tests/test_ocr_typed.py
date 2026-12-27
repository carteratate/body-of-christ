"""A scanned work built from a typed transcription and checked against the OCR (`ocr/typed.py`)."""
from __future__ import annotations

import json

import pytest

from ocr.gate import evaluate
from ocr.typed import align_ocr, disagreements, read_pearse, unsettled, write_compare
from ocr.work import Baseline, OcrPassage, WorkConfig, WorkDir

PAGE = """<html><body>
<p align="center"><b>Cyril of Alexandria, Commentary on John. Book 1.</b></p>
<hr>
<p align="center">[Translated by P. E. Pusey]</p>
<p align="center"><b>INTRODUCTION.</b></p>
<p>The Lord will give utterance<A HREF="#1"><SUP>1</SUP></A> to them
<A NAME="p2"><SPAN CLASS=pb>|2</SPAN></A> who evangelize.</p>
<p><b>[Introduction]</b></p>
<p><A NAME="p3"><SPAN CLASS=pb>|3</SPAN></A> Let us now say this.</p>
<hr>
<p align="left"><A NAME="p1"><SPAN CLASS=pb>|vol2. p.1</SPAN></A></p>
<p>BOOK VI.</p>
<p align="center"><b>Cyril Arch-Bishop of Alexandria on the Gospel according to John, Book VI.</b></p>
<hr>
<p class="editorial">[Page running titles]</p>
<p>2 <i>Danger of speaking.</i></p>
<hr>
<p>This text was transcribed by Roger Pearse.</p>
</body></html>"""


def test_pearse_page_read_with_pages_volumes_and_his_own_lines_left_out(tmp_path):
    path = tmp_path / "page.htm"
    path.write_text(PAGE, encoding="utf-8")
    paras, volume, page = read_pearse(path)
    assert [(p.text, p.volume, p.pages) for p in paras] == [
        ("INTRODUCTION.", 1, ["1"]),
        ("The Lord will give utterance to them who evangelize.", 1, ["1", "2"]),
        ("Let us now say this.", 1, ["3"]),
        ("BOOK VI.", 2, ["1"]),
    ]
    assert (volume, page) == (2, "1")


def _passage(text: str, ocr: str, pid: str = "0001") -> OcrPassage:
    return OcrPassage(id=pid, leaves=[10], pages=["7"], raw_ocr=ocr, cleaned=text, cut=False)


def test_the_ocrs_own_misreadings_are_not_disagreements():
    text = "But we believeth the Lord, and continued on the words of Christ that be true."
    ocr = "Hut we helieveth the Lord, and con- 12 tinued on S. Matth. v. 3 the words of Chri st that he true."
    counts = {"but": 9, "be": 9, "believeth": 1}
    assert disagreements(_passage(text, ocr), counts=counts) == []


def test_the_transcriptions_slips_are_disagreements():
    text = "And thetruth of the preation is written in faith that thy fail not."
    ocr = "And the truth of the creation is written in faith that thy faith fail not."
    found = [(d.typed, d.ocr) for d in disagreements(_passage(text, ocr), counts={})]
    assert found == [("thetruth", "the truth"), ("preation", "creation"), ("", "faith")]
    d = disagreements(_passage(text, ocr))[1]
    assert text[d.at:d.at + len(d.typed)] == "preation"


def test_the_ocr_is_aligned_to_each_passage_in_order():
    texts = ["one two three four five six seven eight nine ten",
             "alpha beta gamma delta epsilon zeta eta theta iota kappa"]
    ocr = ("noise one two three four five six seven eight nine ten "
           "alpha beta gamma delta epsilon zeta eta theta iota kappa tail")
    assert align_ocr(texts, ocr) == [texts[0], texts[1]]


TYPED = WorkConfig(work="typed", title="Typed", scan="scan", pages=("7", "7"),
                   baseline=Baseline("b.html", "^S", "^E"),
                   typed={"reader": "pearse", "files": [], "volume": 1})


def _typed_work(tmp_path, settled=None):
    works = tmp_path / "works"
    works.mkdir(parents=True)
    w = WorkDir(TYPED, root=tmp_path / "work")
    w.save_passages([_passage("The preation of the world.", "The creation of the world.")])
    if settled is not None:
        (works / "typed.settled.json").write_text(json.dumps(settled), encoding="utf-8")
    return w, works


def test_the_gate_waits_until_every_disagreement_is_settled(tmp_path, monkeypatch):
    w, works = _typed_work(tmp_path)
    import ocr.typed
    monkeypatch.setattr(ocr.typed, "WORKS_DIR", works)
    assert [d.typed for d in unsettled(w, works)] == ["preation"]
    result = evaluate(w, baseline=["The xqzv world."])
    assert result.status == "pending" and "not settled" in result.reasons[0]

    w, works = _typed_work(tmp_path / "b", settled=[
        {"passage": "0001", "typed": "preation", "ocr": "creation", "why": "p. 7 prints it"}])
    assert unsettled(w, works) == []


def test_two_real_words_disagree_unless_the_ocr_misread_a_common_word():
    counts = {"like": 9, "unlike": 9, "things": 9, "be": 9}
    text = "The Son is like the Father, and these things be true."
    ocr = "The Son is unlike the Father, and these tilings he true."
    found = [(d.typed, d.ocr) for d in disagreements(_passage(text, ocr), counts=counts)]
    assert found == [("like", "unlike")]


def test_words_left_out_at_a_passage_break_are_listed():
    texts = ["one two three four five six seven eight nine ten",
             "alpha beta gamma delta epsilon zeta eta theta iota kappa"]
    ocr = ("one two three four five six seven eight nine ten But he rebuked them "
           "alpha beta gamma delta epsilon zeta eta theta iota kappa")
    raws = align_ocr(texts, ocr)
    first = [(d.typed, d.ocr) for d in disagreements(_passage(texts[0], raws[0]), last=False)]
    assert first == [("", "But he rebuked them")]


def test_a_settlement_covers_one_place_only(tmp_path):
    works = tmp_path / "works"
    works.mkdir()
    w = WorkDir(TYPED, root=tmp_path / "work")
    w.save_passages([_passage("The preation and the second preation.",
                              "The creation and the second creation.")])
    # Named by the words before it, a settlement holds its place when a fix elsewhere in
    # the passage takes away the pair's first place.
    (works / "typed.settled.json").write_text(json.dumps([
        {"passage": "0001", "typed": "preation", "ocr": "creation",
         "before": "and the second", "why": "p. 7"}]))
    assert [d.before for d in unsettled(w, works)] == ["The"]
    w.save_passages([_passage("The creation and the second preation.",
                              "The creation and the second creation.")])
    assert unsettled(w, works) == []
    # Without words, it settles one place only.
    (works / "typed.settled.json").write_text(json.dumps([
        {"passage": "0001", "typed": "preation", "ocr": "creation", "why": "p. 7"}]))
    w.save_passages([_passage("The preation and the second preation.",
                              "The creation and the second creation.")])
    assert len(unsettled(w, works)) == 1


def test_compare_refuses_a_work_not_built(tmp_path):
    with pytest.raises(RuntimeError, match="no passages"):
        write_compare(WorkDir(TYPED, root=tmp_path / "work"))


def test_an_added_part_is_a_disagreement_and_a_lost_letter_is_not():
    counts = {"mortal": 9, "christ": 9, "the": 9}
    text = "The flesh is mortal, said Christ the Lord."
    ocr = "The flesh is immortal, said Christy th Lord."
    found = [(d.typed, d.ocr) for d in disagreements(_passage(text, ocr), counts=counts)]
    assert found == [("mortal", "immortal")]


def test_a_typed_work_with_no_passages_does_not_pass(tmp_path):
    result = evaluate(WorkDir(TYPED, root=tmp_path / "work"), baseline=["The world."])
    assert result.status == "pending" and "no passages" in result.reasons[0]


def test_italic_spans_follow_a_fix_and_unchanged_words_keep_their_setting():
    from ocr.fixes import carry_spans
    text = "saying, Ye aslc and receive not."
    spans = [[8, 32]]                      # "Ye aslc and receive not." in italics
    fixed = carry_spans(spans, 0, "saying, Ye aslc", "saying, Ye ask")
    assert text.replace("aslc", "ask")[fixed[0][0]:fixed[0][1]] == "Ye ask and receive not."


def test_a_fix_that_adds_a_paragraph_keeps_each_paragraphs_setting_and_page():
    from ocr.fixes import carry_paragraphs
    old = "Lo with all clearness.\n\n9.\n\nand see the all-wise Cyril"
    new = "Lo with all clearness.\n\n[It is not said.]\n\n9.\n\nand see the all-wise Cyril"
    assert carry_paragraphs(["", "", "quote smallish"], old, new,
                            lambda values, i: "") == ["", "", "", "quote smallish"]
    assert carry_paragraphs(["339", "340", "341"], old, new,
                            lambda values, i: values[min(i, len(values) - 1)]) == [
        "339", "340", "340", "341"]


def test_after_heading_keeps_a_first_paragraph_set_before_any_page_marker(tmp_path):
    path = tmp_path / "page.htm"
    path.write_text("""<html><body>
<h2>DISCOURSE II.</h2>
<blockquote><p>A summary of the discourse.</p></blockquote>
<p>1. Have you seen the rich man?</p>
<p>And again <A NAME="p20"><SPAN CLASS=pb>|20</SPAN></A> he says.</p>
<hr>
</body></html>""", encoding="utf-8")
    paras, _, _ = read_pearse(path, 1, "19", start_at="after-heading")
    assert [p.text for p in paras] == ["1. Have you seen the rich man?", "And again he says."]
    # The default rule starts one block before the first marker and loses it.
    assert "1. Have you seen the rich man?" not in [p.text for p in read_pearse(path)[0]]


def test_a_disagreement_names_the_page_its_paragraph_opens_on():
    first, second = "The Lord gave light to all.", "He that heareth is mortal as we are."
    passage = _passage(f"{first}\n\n{second}", f"{first}\n\n{second}".replace("mortal", "immortal"))
    passage.pages = ["12", "13"]
    assert [d.page for d in disagreements(passage)] == ["12"]      # pages not recorded
    passage.paragraph_pages = ["12", "13"]
    assert [d.page for d in disagreements(passage)] == ["13"]


def test_after_rule_keeps_the_prints_own_headings_and_not_his_contents(tmp_path):
    path = tmp_path / "page.htm"
    path.write_text("""<html><body>
<p>Sermon I. Sermon II.</p>
<hr>
<p>SERMON I.</p>
<p>The first words.</p>
<p>And again <A NAME="p20"><SPAN CLASS=pb>|20</SPAN></A> he says.</p>
<hr>
</body></html>""", encoding="utf-8")
    paras, _, _ = read_pearse(path, 1, "19", start_at="after-rule")
    assert [p.text for p in paras] == ["SERMON I.", "The first words.", "And again he says."]


OWN_PAGE = """<html><body><p>[Translated by the Rev. C. H. Collyns]</p>
<p>1. On the first <sup><A NAME="p6"><SPAN CLASS=pb>|6</SPAN></A> </sup>page.</p>
<p>2. Then more.</p><p>3. And the last page.</p><hr></body></html>"""


def test_a_file_that_opens_on_its_own_page_and_a_page_the_transcriber_left_unmarked(tmp_path):
    from types import SimpleNamespace

    from ocr.typed import TypedSource, read_typed
    (tmp_path / "page.htm").write_text(OWN_PAGE, encoding="utf-8")
    source = TypedSource.from_dict({"reader": "pearse", "files": ["page.htm"],
                                    "start": "own-page", "unmarked": {"3. And": "7"}})
    paras = read_typed(source, tmp_path, SimpleNamespace())
    # The marker caught in a note's call still counts.
    assert [(p.text, p.pages) for p in paras] == [
        ("1. On the first page.", ["5", "6"]), ("2. Then more.", ["6", "7"]),
        ("3. And the last page.", ["7"])]


def test_an_unmarked_page_holds_until_the_next_marker(tmp_path):
    from types import SimpleNamespace

    from ocr.typed import TypedSource, read_typed
    (tmp_path / "page.htm").write_text(
        """<html><body><p>Title</p><hr><p><span class="pb">|5</span> On five.</p>
<p>On six.</p><p>Still six.</p><p>Six, <span class="pb">|7</span> then seven.</p><p>Seven.</p>
<hr></body></html>""", encoding="utf-8")
    paras = read_typed(TypedSource.from_dict(
        {"reader": "pearse", "files": ["page.htm"], "start": "after-rule",
         "unmarked": {"On six.": "6"}}), tmp_path, SimpleNamespace())
    assert [p.pages for p in paras] == [["5", "6"], ["6"], ["6"], ["6", "7"], ["7"]]


ROMAN_PAGES = """<html><body><p>Title</p><hr>
<p>On page 39. <span class="pb">|lx</span> On page 40, <span class="pb">|lxi</span> then 41. [P. 7. l. 3.] End.</p>
<table><tr><td>An index <span class="pb">|lxii</span></td></tr></table>
<p>Page 42 [and more].</p><hr></body></html>"""


def test_roman_pages_a_part_left_out_and_marks_in_brackets(tmp_path):
    from types import SimpleNamespace

    from ocr.typed import TypedSource, read_typed
    (tmp_path / "one.htm").write_text(ROMAN_PAGES.replace("|lx<", "|xl<").replace("|lxi<", "|xli<")
                                      .replace("|lxii<", "|xlii<"), encoding="utf-8")
    (tmp_path / "two.htm").write_text(ROMAN_PAGES, encoding="utf-8")
    more = {"reader": "pearse", "start": "after-rule", "left_out": "table", "marks": r"\[P\.[^\]]*\]"}
    want = [("On page 39. On page 40, then 41. End.", ["39", "40", "41"]), ("Page 42 [and more].", ["42"])]
    paras = read_typed(TypedSource.from_dict({"files": ["one.htm"], **more}), tmp_path, SimpleNamespace())
    assert [(p.text, p.pages) for p in paras] == want


def test_a_translation_facing_its_original_stays_on_its_own_pages():
    from ocr.typed import _facing
    odd = {"39": 42, "41": 44}
    assert _facing(["40", "41"], odd) == ["39", "41"]      # p. 40 is the original's
    assert _facing(["38"], odd) == ["38"]                  # before the first page: left alone
