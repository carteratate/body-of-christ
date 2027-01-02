"""A text copied from a website is compared with its printed edition before it is published
(`scripts/compare_print.py`, `checks/print_comparison.json`)."""
import glob
import json
import os
import sys
from urllib.parse import urlparse

_HERE = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(_HERE, "scripts"))

from compare_print import Scan, places, same_reading, scan_words  # noqa: E402

# Sites whose files are not a copy typed from a book: the publisher's own text (the Holy
# See, the World English Bible) and scans, whose OCR is proofread on its own path (ocr/).
_NOT_COPIES = {"vatican.va", "archive.org", "ebible.org"}
# The sources from before the rule (1 Jan 2027) still to be compared. Lower it as they are.
_BACKLOG = 148


def _load(name: str):
    with open(os.path.join(_HERE, name), encoding="utf-8") as f:
        return json.load(f)


def _copied_sources() -> set[str]:
    """The adapters' input files copied from a website, without those the OCR path already
    compares with a scan (`ocr/typed.py`)."""
    compared = {file for path in glob.glob(os.path.join(_HERE, "ocr", "works", "*.json"))
                if not path.endswith((".fixes.json", ".settled.json"))
                for file in _load(path).get("typed", {}).get("files", [])}
    out = set()
    for entry in _load("source_lock.json"):
        host = urlparse(entry.get("url") or "").netloc.removeprefix("www.")
        path = entry["path"].removeprefix("_incoming/")
        if (entry["role"] == "adapter-input" and host and host not in _NOT_COPIES
                and path not in compared):
            out.add(path)
    return out


def test_every_copied_source_is_compared_with_its_print():
    record = _load("checks/print_comparison.json")
    compared, not_yet = set(record["compared"]), set(record["not_yet"])
    copied = _copied_sources()
    assert not not_yet - copied, "listed under 'not_yet' but not a copied source of today"
    missing = copied - compared - not_yet
    assert not missing, (
        f"{sorted(missing)}: copied from a website and never compared with the printed book. "
        "Run scripts/compare_print.py against scans of the same edition, correct the slips it "
        "finds, and record it under 'compared' in checks/print_comparison.json.")
    assert not compared & not_yet
    assert len(record["not_yet"]) == _BACKLOG, "lower _BACKLOG with the list; a new source is never added to it"
    for path, entry in record["compared"].items():
        report = os.path.join(os.path.dirname(_HERE), entry["report"])
        assert entry["date"] and os.path.exists(report), path


def test_finds_what_the_copy_got_wrong_and_not_what_a_scan_misread():
    ours = ("As stated above, our motive in praying is, not Divine disposition, we may change the "
            "Divine disposition (De Orat. ii), but that, by our prayers, we may obtain what God "
            "has appointed for the honor of His name.")
    first = scan_words("before it stands a page of other words entirely\n"
                       "As stated above, our motive in pray-\ning is, not that we may change the "
                       "Divine disposition, but that, by our prayers, we may obtain what God has "
                       "appointed for the honour of His name.\nand after it another page follows")
    second = [{"prayers": "pravers"}.get(w, w) for w in first]
    found, unplaced, _ = places([("p9", ours)], {"a": Scan(first), "b": Scan(second)})
    assert unplaced == 0
    assert [(p["votes"], p["print"]) for p in found] == [(2, "not that we")]
    assert "[divine disposition]" in found[0]["ours"]


def test_finds_a_line_the_copy_skipped():
    print_ = ("fire if it knew itself as the principle of heat would know the nature of heat and "
              "all things else in so far as they are hot")
    ours = print_.replace("itself as the principle of heat would know ", "")
    found, _, _ = places([("p", ours)], {"a": Scan(print_.split())})
    assert found[0]["print"] == "knew itself as the principle of heat would know the"


def test_reports_a_long_loss_and_counts_what_it_cannot_place():
    words = [f"{a}{b}" for a in "bcdfghklmn" for b in ("ato", "emi", "ira", "ono", "usk", "ewt", "yld",
                                                      "arp", "eld", "int", "omb", "urn")]
    ours = " ".join(words[:20] + words[100:])
    found, unplaced, short = places([("p", ours), ("q", "too short"), ("r", "not " * 9)],
                                    {"a": Scan(words)})
    assert [p.get("long") for p in found] == [True] and (unplaced, short) == (1, 1)


def test_spelling_is_folded_but_real_words_are_not():
    for a, b in (("honour", "honor"), ("baptize", "baptise"), ("centre", "center"),
                 ("fulness", "fullness"), ("offence", "offense"), ("travelling", "traveling")):
        assert same_reading(a, b), (a, b)
    for a, b in (("good", "god"), ("four", "for"), ("too", "to"), ("off", "of"), ("loose", "lose"),
                 ("holly", "holy"), ("fourth", "forth"), ("does", "des")):
        assert not same_reading(a, b), (a, b)
