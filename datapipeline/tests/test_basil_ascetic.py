"""S. Basil's Ascetic Works (Clarke, 1925), 5.6a, and the reader of its collated text."""
import copy

import pytest

from ingest import basil_ascetic as basil
from ocr.fixes import TEXTS_DIR, read_text
from ocr.typed import read_collated

built = pytest.mark.skipif(not (TEXTS_DIR / f"{basil.WORK}.json").exists(),
                           reason="frozen OCR text not present")


def test_the_collated_reader_keeps_each_paragraphs_pages(tmp_path):
    page = tmp_path / "text.txt"
    page.write_text("[[4]] One goes [[5]] on.\n\nTwo.\n\n[[7]] Three.\n", encoding="utf-8")
    assert [(p.text, p.pages) for p in read_collated(page)] == [
        ("One goes on.", ["4", "5"]), ("Two.", ["5"]), ("Three.", ["7"])]
    page.write_text("[[4]] One.\n\n[[3]] Two.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="page 3 after page 4"):
        read_collated(page)


def _changed(old, new):
    data = copy.deepcopy(read_text(basil.WORK))
    passage, = [p for p in data["passages"] if old in p["text"]]
    passage["text"] = passage["text"].replace(old, new, 1)
    return data


@built
@pytest.mark.parametrize("old, new, stops", [
    ("CLIII. How ought", "How ought", "Rule 154 where 153 is due"),
    ("THE LONGER RULES.", "THE RULES.", "heading missing|text outside a section|where"),
    ("What is the mark of a Christian? To see the Lord always before him.\n\n", "",
     "The Morals: 559 paragraphs"),
    ("To see the Lord always before him.", "To see the Lord always", "cut short on p. 13"),
])
def test_a_lost_rule_heading_or_paragraph_stops_the_build(old, new, stops):
    with pytest.raises(ValueError, match=stops):
        basil.sections(_changed(old, new))


@built
def test_the_works_stand_apart_with_their_rules_and_references():
    docs = {d.title: d for d in basil.build_documents()}
    morals = {p.reference: p.content for p in docs["The Morals"].passages}
    assert morals["The Morals, Rule 16"].endswith(
        "a likeness to them in outward appearance. (Mt. xxv. 1; 2; 3; 4; xxv. 11; 12; Lk. xvii. "
        "34; 35; 37.)")
    longer, shorter = docs["The Longer Rules"].passages, docs["The Shorter Rules"].passages
    assert longer[0].chapter_label == shorter[0].chapter_label == "Preface"
    assert (longer[0].metadata["pages"][0], shorter[-1].metadata["pages"]) == ("145", ["351"])
    assert docs["Ascetic Discourses"].author == "Pseudo-Basil"


@built
@pytest.mark.xfail(strict=True, reason="the sample waits for Carter's check (ocr serve "
                   "clarke-basil-ascetic); drop this mark when the text is refrozen at pass")
def test_the_text_passed_its_gate():
    assert read_text(basil.WORK)["gate"] == "pass"
