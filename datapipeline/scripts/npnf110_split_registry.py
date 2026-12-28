"""Redirects for NPNF1-10's live passages whose text now stands under the homily it belongs
to (5.6a part 3, `ingest/npnf110.py`):

    cd datapipeline
    python3 scripts/npnf110_split_registry.py [--dry-run]
    python3 scripts/npnf_registry.py

CCEL ran most of Homilies LIII, LIV, LVIII and LXXIX on under Homilies LII, LVII and
LXXVIII; `npnf110.prepare` moves that text into the homilies' own divs, keeping each
paragraph's number (`iii.LII-p76` becomes `iii.homily-LIII-p76`). Each live passage of those
three homilies that the build no longer makes is redirected (`moved`) to the passage that
now holds its opening paragraph, and its row marked `redirected`; `npnf_registry.py` then
registers the new passages as for any build. Run again, it changes nothing: a row already
`redirected` keeps its redirect.
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import identity  # noqa: E402
import registry  # noqa: E402
from identity import PIECE_MARK  # noqa: E402
from ingest import church_fathers  # noqa: E402

ITEM = "5.6a"
DOCUMENT_ID = "e021db8b-91c1-5606-b4c5-b86d0041da30"
CHAPTERS = ("iii.LII", "iii.LV", "iii.LXXV")
REASON = ("its text is {number}'s, which CCEL's transcription ran on under {under}; it "
          "now stands under {number}")
UNDER = {"iii.LII": "Homily LII", "iii.LV": "Homily LVII", "iii.LXXV": "Homily LXXVIII"}


def build():
    [doc] = church_fathers.build_documents(os.path.join(church_fathers._SRC_DIR, "npnf110.xml"))
    return doc


# The homilies each of CCEL's three holds, in order.
SPLIT = {"iii.LII": ("iii.LII", "iii.homily-LIII", "iii.homily-LIV"),
         "iii.LV": ("iii.LV", "iii.homily-LVIII"),
         "iii.LXXV": ("iii.LXXV", "iii.homily-LXXIX")}


def _holder(doc, chapter: str, locator: str):
    """The built passage that holds paragraph `locator` of `chapter`'s old text: the first
    piece, where a long paragraph runs over two."""
    holders = [p for p in doc.passages if p.chapter_key in SPLIT[chapter]
               and any(loc == locator for loc, _ in (p.source_units or ()))]
    if not holders or len({p.chapter_key for p in holders}) != 1:
        raise ValueError(f"{chapter}/{locator}: held by {len(holders)} passages")
    return holders[0]


def plan(reg: registry.WorkRegistry, doc):
    built = {p.anchor for p in doc.passages}
    rows = [dict(r) for r in reg.passages]
    active = {r["passage_id"] for r in rows if r["status"] == "active"}
    out = [dict(r) for r in reg.redirects
           if not (r.get("added_by") == ITEM and r["document_id"] == DOCUMENT_ID
                   and r["old_passage_id"] in active
                   and r["old_anchor"].split(PIECE_MARK)[0] in CHAPTERS)]
    for r in rows:
        if r["document_id"] != DOCUMENT_ID or r["status"] != "active" or r["anchor"] in built:
            continue
        chapter, _, locator = r["anchor"].partition(PIECE_MARK)
        if chapter not in CHAPTERS or not locator:
            continue
        holder = _holder(doc, chapter, locator.split("-")[0])
        if holder.chapter_key == chapter:
            continue                         # still its homily's: the reconcile merges it
        number = holder.chapter_label.split(" · ")[0]
        r["status"] = "redirected"
        out.append({"document_id": DOCUMENT_ID, "old_passage_id": r["passage_id"],
                    "old_anchor": r["anchor"],
                    "new_passage_id": identity.passage_id(DOCUMENT_ID, holder.anchor),
                    "new_anchor": holder.anchor, "kind": "moved",
                    "reason": REASON.format(number=number, under=UNDER[chapter]),
                    "added_by": ITEM})
    return rows, out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    reg = registry.current()
    rows, out = plan(reg, build())
    added = [r for r in out if r not in reg.redirects]
    for r in added:
        print(f"{r['old_anchor']} -> {r['new_anchor']}")
    if not args.dry_run and (rows, out) != (reg.passages, reg.redirects):
        registry.write_registry(dataclasses.replace(reg, passages=rows, redirects=out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
