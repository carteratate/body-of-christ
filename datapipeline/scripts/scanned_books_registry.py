"""Register the works an adapter builds from scanned books in the work registry
(corpus-cleanup 5.6c, and the scanned Fathers of 5.6a).

    cd datapipeline
    python3 scripts/scanned_books_registry.py [ADAPTER ...] [--today YYYY-MM-DD]

ADAPTER is a module of `ingest/`, one of `ADAPTERS` below; with none given it is
`scanned_books`, where a new book normally goes. Several can be named in one run:

    python3 scripts/scanned_books_registry.py                          # ingest/scanned_books.py
    python3 scripts/scanned_books_registry.py preuss_scans             # ingest/preuss_scans.py
    python3 scripts/scanned_books_registry.py cyril_scans cyril_vol47

For each work the adapter builds, adds the works.json entry that freezes its document ID
under its source key (`<folder>/<first scan>/<slug>`), and marks its rights-inventory row
built: the document ID filled in, `planned_for` cleared and its collection set to the
build's source key. The row must exist already. It is found by its source path
(`<folder>/<first scan>/`) and title. Idempotent: rerun it whenever an adapter gains a
work; works already registered are left as they are.

`BY_PATH_ALONE` names the adapters whose rows are found by source path alone, one row per
volume. This script does not touch a row's `work`, `edition`, `first_published` or
`credit_line`, so before running it for one of them, check each new volume's year by hand
against its own scan's title page and copyright, and correct the row: R6 dated the Grimm
rows (Alphonsus) 1887, and vol. II's scan prints 1886; it read Pohle-Preuss vol. I's year
from the Internet Archive's catalogue. For `preuss_scans`, also set the row's `work` to the
volume's title.

A new adapter for scanned books needs a `build_documents()` and its name in `ADAPTERS`.
Then, as for any adapter change (`--item 5.6a --collection church-fathers` for a Father):

    python3 scripts/reconcile_registry.py --item 5.6c --collection medieval
    python3 scripts/document_facts_registry.py

The other registration scripts import `register`, `mark_built`, `save` and `run` from here.
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

import registry  # noqa: E402
import rights_inventory  # noqa: E402

ADAPTERS = (
    # Theologians (`sources/theologians/`)
    "scanned_books", "alphonsus_scans", "bellarmine_scans", "bernard_canticle_scans",
    "bernard_scans", "bonaventure_scans", "catena_scans", "de_sales_scans", "granada_scans",
    "john_of_the_cross", "liguori_scans", "montfort_scans", "preuss_scans", "teresa_scans",
    # Church Fathers (`sources/church-fathers/`)
    "adomnan", "ambrose_letters", "ambrose_sacraments", "anf_whole_works", "basil_address",
    "basil_ascetic", "benedict_rule", "budge_paradise", "chrysostom_lazarus", "cyril_luke",
    "cyril_scans", "cyril_vol47", "didascalia", "egeria", "ephrem_burgess", "ephrem_morris",
    "ephrem_refutations", "eugippius_severinus", "gregory_dialogues", "gregory_macrina",
    "gregory_moralia", "gregory_tours", "optatus_donatists", "pacian", "palladius_dialogue",
    "palladius_lausiac", "patrick", "possidius_augustine", "salvian_government",
    "sarapion_prayers",
)
BY_PATH_ALONE = ("alphonsus_scans", "preuss_scans")


def register(reg: registry.WorkRegistry, document, today: str) -> bool:
    """Register the document's work unless it is; True when the registry changed."""
    if (document.collection, document.metadata["source_key"]) in reg.document_by_key:
        return False
    registry.register_new_work(reg, document, today)
    print(f"registered {document.title} as {document.id}")
    return True


def scan_path(document) -> str:
    """The source path of a work's rights row: its source key without the slug, or without
    the div of a ThML volume."""
    key = document.metadata["source_key"]
    return key.split("#")[0] if "#" in key else key.rsplit("/", 1)[0] + "/"


def mark_built(rows: list[dict], document, path: str, by_title: bool = True) -> bool:
    """Fill the document ID into its rights row (found by source path and title, or by path
    alone) and clear `planned_for`; True when the row changed. Raises when the row names
    another document."""
    row = next((r for r in rows if r["source_path"] == path
                and (not by_title or r["work"] == document.title)), None)
    if row is None:
        raise ValueError(f"{path}: no rights-inventory row for {document.title!r}")
    if row["document_id"] not in (None, document.id):
        raise ValueError(f"{path}: its row names document {row['document_id']}")
    # The row is filed under the source key the work is built and registered by.
    built = {"document_id": document.id, "planned_for": None,
             "collection": document.collection}
    if all(row[k] == v for k, v in built.items()):
        return False
    row.update(built)
    print(f"marked the rights-inventory row of {document.title} built")
    return True


def save(reg: registry.WorkRegistry | None, rows: list[dict] | None) -> int:
    """Write the registry, once it validates, and the rights rows; None for what did not
    change. The exit code: 1 when the registry has problems, and then nothing is written."""
    if reg is not None:
        problems = registry.validate(reg)
        if problems:
            print("\n".join(problems))
            return 1
        registry.write_registry(reg)
    if rows is not None:
        rights_inventory.write(rows)
    return 0


def run(documents: list[tuple], today: str) -> int:
    """Register each `(document, rights-row path, by_title)` and mark its row built."""
    reg = registry.load_registry()
    rows = rights_inventory.load()
    changed_reg = changed_rows = False
    for document, path, by_title in documents:
        changed_reg |= register(reg, document, today)
        changed_rows |= mark_built(rows, document, path, by_title)
    return save(reg if changed_reg else None, rows if changed_rows else None)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("adapters", nargs="*", metavar="ADAPTER",
                    help=f"scanned_books when none is given; one of {', '.join(ADAPTERS)}")
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    unknown = set(args.adapters) - set(ADAPTERS)
    if unknown:
        ap.error(f"unknown adapter {', '.join(sorted(unknown))}")
    return run([(d, scan_path(d), name not in BY_PATH_ALONE)
                for name in args.adapters or ["scanned_books"]
                for d in importlib.import_module(f"ingest.{name}").build_documents()],
               args.today)


if __name__ == "__main__":
    raise SystemExit(main())
