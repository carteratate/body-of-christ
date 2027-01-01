"""The slips of a website's copy put right from the printed edition (`ingest/print_wording.py`)."""
import glob
import json
import os
import re

import pytest
from lxml import etree

from ingest import print_wording

_XML = ('<doc><p id="a-p1">Thy law, save by Thy<note id="n1"><p id="n-p1">law, save by</p></note> '
        'sight did ten err.</p>\n<p id="a-p2"/><p class="x" id="a-p3">The <i>glory</i> and to, it is.</p></doc>')


def _fix(paragraph, find, replace):
    return {"paragraph": paragraph, "find": find, "replace": replace}


def test_fixes_are_made_in_their_own_paragraph_and_ids_stay():
    fixes = [_fix("a-p3", "<i>glory</i> and to,", "<i>glory</i>; and lo,"), _fix("a-p1", "sight did ten", "sight often did")]
    out = print_wording.correct(_XML, fixes)
    assert "<i>glory</i>; and lo, it is." in out and "sight often did err." in out
    assert re.findall(r'id="([^"]+)"', out) == re.findall(r'id="([^"]+)"', _XML)
    assert print_wording.correct(_XML, []) == _XML


def test_lost_text_keeps_the_paragraphs_of_the_print():
    out = print_wording.correct(_XML, [_fix("a-p3", "and to, it", "and lo. ¶ Lost. ¶ Then it")])
    assert ('<p class="x" id="a-p3">The <i>glory</i> and lo.</p>\n<p class="x" id="a-p3-s1">Lost.</p>\n'
            '<p class="x" id="a-p3-s2">Then it is.</p>') in out


@pytest.mark.parametrize("fixes, message", [
    ([_fix("a-p1", "no such words", "x")], "not found exactly once"),
    ([_fix("a-p1", "Thy", "x")], "not found exactly once"),
    ([_fix("a-p9", "Thy", "x")], "paragraphs the source lacks"),
    ([_fix("a-p3", "and to,", "x"), _fix("a-p3", "to, it", "y")], "overlap"),
])
def test_a_fix_the_source_does_not_bear_stops_the_build(fixes, message):
    with pytest.raises(ValueError, match=message):
        print_wording.correct(_XML, fixes, "f.xml")


def test_a_footnote_is_left_alone_and_cannot_hide_a_fix():
    out = print_wording.correct(_XML, [_fix("a-p1", "law, save by", "light, save by")])
    assert "Thy light, save by Thy<note" in out and '<p id="n-p1">law, save by</p>' in out


def test_a_lost_chapter_opening_begins_a_chapter_that_holds_the_rest():
    xml = '<div2 title="I" id="a"><p id="a-p1">Ours, then later.</p><p id="a-p2">End.</p></div2>'
    out = print_wording.correct(
        xml, [_fix("a-p1", "then", "so. ¶ § CHAPTER II. | Of it. ¶ It was")], "f.xml")
    root = etree.fromstring(f"<r>{out}</r>")
    assert [d.get("id") for d in root] == ["a", "a-s1"]
    assert ["".join(e.itertext()) for e in root[1]] == ["CHAPTER II.", "Of it.", "It was later.", "End."]
    with pytest.raises(ValueError, match="not directly in a chapter"):
        print_wording.correct('<p id="a-p1">then</p>', [_fix("a-p1", "then", "x ¶ § II | y ¶ z")], "f")


def _files():
    return sorted(glob.glob(os.path.join(print_wording.FOLDER, "*", "*.json")))


def test_every_fix_names_its_print_and_changes_words_only():
    for path in _files():
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for fix in data["fixes"]:
            at = f"{os.path.basename(path)} {fix['paragraph']}"
            assert set(fix) == {"paragraph", "find", "replace", "volume", "leaf", "read_from"}, at
            assert fix["read_from"] in {"page image", "scan text"} and fix["leaf"] >= 0, at
            assert fix["volume"] and fix["find"] != fix["replace"], at
            tags = [re.findall(r"<[^>]+>", fix[k]) for k in ("find", "replace")]
            assert tags[0] == tags[1] and "<note" not in fix["find"], at
