"""Registry changes for 1 Clement's move from ANF I's text to ANF IX's complete one.

    cd datapipeline
    python3 scripts/clement_registry.py [--today YYYY-MM-DD] [--dry-run]

ANF I (1885) prints the letter from the Alexandrian manuscript, which breaks off in
chapter 57, and numbers its last two chapters LVIII and LIX; they are the letter's 64
and 65. ANF IX (1896) reprints the translation completed and revised by John Keith from
the manuscript Bryennios found, chapters I to LXV (Carter, 4 Dec 2026). This builds the
Church Fathers and writes:

- the work's works.json entry under ANF IX's source key, `anf09.xml#xii.iv`, so the
  document keeps its frozen ID;
- for each passage of ANF I's text, a `moved` redirect to the passage of ANF IX that
  holds its chapter (ANF I's LVIII and LIX to 64 and 65); the redirects are the whole
  explanation for the old IDs, as for On the Incarnation (1.8d);
- the work's document facts, derived from its build as `scripts/document_facts_registry.py`
  derives them, so its translation and card credit are ANF IX's in the same write;
- rule G's removals in ANF IX's text (`ITEM`, removal IDs from `IDS`), and 1.10b's note
  count for the document (`rm-0012`) in step with the new notes;

then runs `registry.reconcile` (rows for the new passages) and writes the registry when
it validates. A rerun changes nothing.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

import identity  # noqa: E402
import registry  # noqa: E402
import rights_inventory  # noqa: E402
from ingest import church_fathers, editorial  # noqa: E402
from scripts import document_facts_registry  # noqa: E402
from scripts import editorial_removals as er  # noqa: E402

ITEM = "1-clement"
COLLECTION = "church-fathers"
DOCUMENT_ID = "125d6898-c285-5a8a-b89b-83b88964db1a"
NEW_KEY = f"{COLLECTION}/anf09.xml#xii.iv"
OLD_DIV, NEW_DIV = "ii.ii", "xii.iv"
# ANF I's chapter numbers that are not the letter's.
RENUMBERED = {58: 64, 59: 65}
IDS = ((17001, 17099),)   # outside every block the plan allots (rm-16001 to rm-16999 is 5.3a's)
NOTE_RULE = "common._p_text_without_notes"
REASON = ("ANF I's text, which breaks off in chapter 57, was replaced by ANF IX's complete "
          "one: chapter {n} of the letter{renumbered}")
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def _number(roman: str) -> int:
    total = 0
    for a, b in zip(roman, roman[1:] + " "):
        v = _ROMAN[a]
        total += -v if b != " " and _ROMAN[b] > v else v
    return total


def _roman(n: int) -> str:
    out = ""
    for value, numeral in ((50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"),
                           (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + numeral, n - value
    return out


def pin(reg: registry.WorkRegistry) -> registry.WorkRegistry:
    """The registry with the work's entry under ANF IX's source key."""
    works = [{**w, "source_key": NEW_KEY} if w["document_id"] == DOCUMENT_ID else w
             for w in reg.works]
    return registry.WorkRegistry(works, reg.passages, reg.redirects, reg.removals,
                                 reg.kept_text, held_texts=reg.held_texts)


def build(reg: registry.WorkRegistry):
    """The document and the editor's record, built under `reg`."""
    previous = registry.activate(reg)
    try:
        with editorial.recording() as log:
            documents = church_fathers.build_documents(
                os.path.join(church_fathers._SRC_DIR, "anf09.xml"))
    finally:
        registry.activate(previous)
    return documents, log


def redirects(reg: registry.WorkRegistry, document):
    """The rows and redirects with every passage of ANF I's text redirected to the passage
    of ANF IX that opens its chapter."""
    first = {}
    for p in document.passages:
        first.setdefault(p.chapter_key, p.anchor)
    rows = [dict(r) for r in reg.passages]
    out = [dict(r) for r in reg.redirects
           if not (r.get("added_by") == ITEM and r["document_id"] == DOCUMENT_ID)]
    for r in rows:
        if r["document_id"] != DOCUMENT_ID or not r["anchor"].startswith(OLD_DIV + "."):
            continue
        if r["status"] == "retired":
            raise ValueError(f"{r['passage_id']}: retired, not redirected")
        m = re.match(re.escape(OLD_DIV) + r"\.([ivxlc]+)(?:/|$)", r["anchor"])
        old = _number(m.group(1))
        n = RENUMBERED.get(old, old)
        anchor = first[f"{NEW_DIV}.{_roman(n)}"]
        r["status"] = "redirected"
        out.append({"document_id": DOCUMENT_ID, "old_passage_id": r["passage_id"],
                    "old_anchor": r["anchor"],
                    "new_passage_id": identity.passage_id(DOCUMENT_ID, anchor),
                    "new_anchor": anchor, "kind": "moved",
                    "reason": REASON.format(n=n, renumbered=(
                        f", which ANF I numbered {_roman(old).upper()}" if old != n else "")),
                    "added_by": ITEM})
    return rows, out


def plan(reg: registry.WorkRegistry, today: str):
    """The updated registry, this item's removal entries and any problems."""
    reg = pin(reg)
    documents, log = build(reg)
    [document] = [d for d in documents if d.id == DOCUMENT_ID]
    rows, redirected = redirects(reg, document)
    base = registry.WorkRegistry(reg.works, rows, redirected, reg.removals, reg.kept_text,
                                 held_texts=reg.held_texts)
    rec = registry.reconcile(base, documents, item=ITEM, today=today)
    problems = list(rec.problems)
    base = registry.WorkRegistry(reg.works, rec.rows, rec.redirects, reg.removals,
                                 reg.kept_text, held_texts=reg.held_texts)
    entries, found, more = er.generate(base, documents, log, {}, today, item=ITEM)
    problems += more
    entries = [e for e in entries
               if not (e["scope"] == "class" and (e.get("span") or {}).get("rule") == NOTE_RULE)]
    staged, unreviewed = er.plan(base, entries, found, item=ITEM, id_block=IDS)
    if staged is None:
        return None, entries, [f"unreviewed judgment: {u}" for u in unreviewed]
    first_added = {e["id"]: e["added_on"] for e in reg.removals if e.get("added_by") == ITEM}
    for e in staged.removals:
        if e["id"] in first_added:
            e["added_on"] = first_added[e["id"]]
    er.sync_note_counts(staged.removals, documents, today, item=ITEM)
    staged = registry.WorkRegistry(facts(staged, document), staged.passages, staged.redirects,
                                   staged.removals, staged.kept_text,
                                   held_texts=staged.held_texts)
    problems += registry.validate(staged)
    return staged, entries, problems


def facts(reg: registry.WorkRegistry, document) -> list[dict]:
    """The works.json entries with the letter's document facts (translation, card credit)
    derived from its build under ANF IX's source key, as `document_facts_registry` would."""
    [entry] = [w for w in reg.works if w["document_id"] == DOCUMENT_ID]
    only = registry.WorkRegistry([entry], reg.passages, reg.redirects, reg.removals,
                                 reg.kept_text, held_texts=reg.held_texts)
    [derived] = document_facts_registry.generate(only, [document], rights_inventory.load())
    if derived.get("card_translator") is None:
        raise ValueError(f"{DOCUMENT_ID}: no card translator")
    return [derived if w["document_id"] == DOCUMENT_ID else w for w in reg.works]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--today", default=date.today().isoformat())
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    staged, entries, problems = plan(registry.current(), args.today)
    print(Counter((e["scope"], e["reason"]) for e in entries))
    for p in problems:
        print(f"problem: {p}")
    if problems or staged is None:
        return 1
    if not args.dry_run:
        registry.write_registry(staged)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
