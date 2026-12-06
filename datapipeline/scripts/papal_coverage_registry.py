"""Register the papal coverage plan's first sweep in the work registry (phase 1).

    cd datapipeline
    python3 scripts/papal_coverage_registry.py [--today YYYY-MM-DD]

Adds the works.json entries that freeze the IDs of the 54 documents
`docs/corpus-cleanup/papal-coverage-plan.md` section 5 names for phase 1: 39 encyclicals
and 12 other papal documents from vatican.va's English, and three texts of the Second
Vatican Council's last days, which go into Councils with the council's sixteen documents
(Carter, 29 Nov 2026): Paul VI's brief closing it (*In Spiritu Sancto*), the Joint
Catholic–Orthodox Declaration and the closing messages (their own PR). Adds each one's
rights-inventory row, built:
the vatican.va papal texts on the basis "LEV texts from vatican.va", as every vatican.va
papal text is, so each is excerpt-only until it passes its coverage checks. The brief
and the other two copy a Vatican II page's row, with the same LEV basis recorded on it, as the Decision log
row "LEV texts from vatican.va" asks of every such row. Idempotent. The order, as for any adapter change:

    python3 scripts/papal_coverage_registry.py
    python3 scripts/reconcile_registry.py --item papal-coverage-1 --collection encyclicals \
        --collection papal-documents --collection councils
    python3 scripts/document_facts_registry.py
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

import registry  # noqa: E402
import rights_inventory  # noqa: E402
from publication import SOURCE_BUILDS  # noqa: E402

ENCYCLICALS = (
    "inscrutabili-dei-consilio", "quod-apostolici-muneris", "arcanum-divinae", "diuturnum",
    "humanum-genus", "in-plurimis", "quamquam-pluries", "sapientiae-christianae",
    "pastoralis-officii", "octobri-mense", "satis-cognitum", "annum-sacrum",
    "graves-de-communi-re", "e-supremi", "ad-diem-illum-laetissimum", "acerbo-nimis",
    "vehementer-nos", "communium-rerum", "ad-beatissimi-apostolorum",
    "pacem-dei-munus-pulcherrimum", "ubi-arcano-dei-consilio", "rerum-ecclesiae",
    "mortalium-animos", "miserentissimus-redemptor", "divini-illius-magistri",
    "non-abbiamo-bisogno", "ad-catholici-sacerdotii", "firmissimam-constantiam",
    "summi-pontificatus", "sertum-laetitiae", "evangelii-praecones", "fulgens-corona",
    "sacra-virginitas", "ad-caeli-reginam", "haurietis-aquas", "fidei-donum",
    "miranda-prorsus", "christi-matri", "slavorum-apostoli",
)
PAPAL_DOCUMENTS = (
    "maximum-illud", "summi-dei-verbum", "paenitemini", "indulgentiarum-doctrina",
    "solemni-hac-liturgia-credo-of-the-people-of-god", "octogesima-adveniens",
    "vicesimus-quintus-annus", "apostolos-suos", "incarnationis-mysterium",
    "misericordiae-vultus", "desiderio-desideravi", "in-unitate-fidei",
)
COUNCILS = ("vat2-in-spiritu-sancto-closing-of-the-council",
            # The council's last days, their own PR (Carter, 29 Nov 2026).
            "vat2-joint-catholic-orthodox-declaration", "vat2-closing-messages-of-the-council")
# The rows each new row copies its rights facts from: a vatican.va papal text, and a
# Vatican II page (`collection`, `source_path`).
PAPAL_TEMPLATE = ("papal-documents", "papal-documents/ubicumque-et-semper.html")
COUNCIL_TEMPLATE = ("councils", "councils/vat2-dignitatis-humanae.html")
_ROW_FIELDS = ("edition", "translator", "first_published", "status", "rights_holder",
               "renewal_search", "credit_line", "checked_by", "checked_on", "excerpt_basis")


def wanted() -> list[tuple[str, str]]:
    return ([("encyclicals", s) for s in ENCYCLICALS]
            + [("papal-documents", s) for s in PAPAL_DOCUMENTS]
            + [("councils", s) for s in COUNCILS])


def documents() -> list:
    keys = {f"{source}/{slug}" for source, slug in wanted()}
    docs = [d for source in ("encyclicals", "papal-documents", "councils")
            for d in SOURCE_BUILDS[source]() if d.metadata["source_key"] in keys]
    missing = keys - {d.metadata["source_key"] for d in docs}
    if missing:
        raise SystemExit(f"not built: {sorted(missing)}")
    return docs


def register(reg: registry.WorkRegistry, docs: list, today: str) -> bool:
    changed = False
    for d in docs:
        if (d.collection, d.metadata["source_key"]) not in reg.document_by_key:
            registry.register_new_work(reg, d, today)
            changed = True
    return changed


def _manifest(source: str) -> dict[str, dict]:
    with open(os.path.join(DATAPIPELINE, "sources", source, "manifest.json"),
              encoding="utf-8") as f:
        entries = json.load(f)
    if source == "councils":
        return {e["file"].removesuffix(".html"): e for e in entries}
    return {e["slug"]: e for e in entries}


def add_rows(rows: list[dict], docs: list) -> bool:
    """A built row for each document that has none (found by its document ID); True when
    the rows changed. Raises when a document's source path is another row's."""
    templates = {key: next(r for r in rows if (r["collection"], r["source_path"]) == key)
                 for key in (PAPAL_TEMPLATE, COUNCIL_TEMPLATE)}
    manifests = {s: _manifest(s) for s in ("encyclicals", "papal-documents", "councils")}
    have = {r["document_id"] for r in rows}
    changed = False
    for d in docs:
        if d.id in have:
            continue
        source, slug = d.metadata["source_key"].split("/", 1)
        entry = manifests[source][slug]
        path = f"{source}/{entry['file']}"
        if any(r["source_path"] == path for r in rows):
            raise ValueError(f"{path}: another row names this file")
        template = templates[COUNCIL_TEMPLATE if source == "councils" else PAPAL_TEMPLATE]
        row = {"work": d.title, "author": d.author, "collection": source,
               "source_path": path, "document_id": d.id}
        for field in _ROW_FIELDS:
            if field in template:
                row[field] = copy.deepcopy(template[field])
        row["excerpt_basis"] = copy.deepcopy(templates[PAPAL_TEMPLATE]["excerpt_basis"])
        row["source_url"] = entry["url"]
        row["planned_for"] = None
        rows.append({k: row[k] for k in (*rights_inventory.REQUIRED_FIELDS,
                                          *rights_inventory.OPTIONAL_FIELDS) if k in row})
        changed = True
    rows.sort(key=lambda r: (*rights_inventory.key(r)[:3], r["author"] or ""))
    return changed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", default=date.today().isoformat())
    args = ap.parse_args(argv)
    docs = documents()
    reg = registry.load_registry()
    if register(reg, docs, args.today):
        problems = registry.validate(reg)
        if problems:
            print("\n".join(problems))
            return 1
        registry.write_registry(reg)
        print("registry updated")
    rows = rights_inventory.load()
    if add_rows(rows, docs):
        rights_inventory.INVENTORY_PATH.write_text(
            json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("added their rights-inventory rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
