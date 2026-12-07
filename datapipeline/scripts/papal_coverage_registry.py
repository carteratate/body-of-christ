"""Register the papal coverage plan's sweeps in the work registry (phases 1 and 2).

    cd datapipeline
    python3 scripts/papal_coverage_registry.py [--today YYYY-MM-DD]

Adds the works.json entries that freeze the IDs of the documents
`docs/corpus-cleanup/papal-coverage-plan.md` section 5 names:

- phase 1: 39 encyclicals and 12 other papal documents from vatican.va's English, and three
  texts of the Second Vatican Council's last days, which go into Councils with the
  council's sixteen documents (Carter, 29 Nov 2026): Paul VI's brief closing it (*In
  Spiritu Sancto*), the Joint Catholic–Orthodox Declaration and the closing messages;
- phase 2's first PR: 95 encyclicals and one apostolic exhortation of Leo XIII to Pius XI,
  from vatican.va's English (`PHASE_2_ENCYCLICALS`, `PHASE_2_EXHORTATIONS`);
- phase 2's second PR: 72 documents of Pius XII to Leo XIV (`PHASE_2B_*`; item
  `papal-coverage-2b`).

Adds each one's rights-inventory row, built. The papal texts are on the basis "LEV texts
from vatican.va", as every vatican.va papal text is, so each is excerpt-only until it
passes its coverage checks. The Councils texts copy a Vatican II page's row, with the same
LEV basis recorded on it, as the Decision log row "LEV texts from vatican.va" asks of
every such row. Idempotent. The order, as for any adapter change:

    python3 scripts/papal_coverage_registry.py
    # phase 1
    python3 scripts/reconcile_registry.py --item papal-coverage-1 --collection encyclicals \
        --collection papal-documents --collection councils
    # phase 2
    python3 scripts/reconcile_registry.py --item papal-coverage-2 --collection encyclicals \
        --collection apostolic-exhortations --collection papal-documents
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
# Phase 2, its first PR: Leo XIII to Pius XI (the plan's section 5, "Phase 2: the rest").
PHASE_2_ENCYCLICALS = (
    "grande-munus", "sancta-dei-civitas", "licet-multa", "etsi-nos", "auspicato-concessum",
    "cum-multa", "supremi-apostolatus-officio", "nobilissima-gallorum-gens",
    "superiore-anno", "spectata-fides", "quod-auctoritate", "iampridem-january-6-1886",
    "quod-multum", "pergrata", "vi-e-ben-noto", "officio-sanctissimo", "quod-anniversarius",
    "saepe-nos", "paterna-caritas", "quam-aerumnosa", "etsi-cunctas", "exeunte-iam-anno",
    "magni-nobis", "dall-alto-dell-apostolico-seggio", "catholicae-ecclesiae", "in-ipso",
    "pastoralis-vigilantiae", "au-milieu-des-sollicitudes", "quarto-abeunte-saeculo",
    "magnae-dei-matris", "custodi-di-quella-fede", "ad-extremas", "constanti-hungarorum",
    "laetitiae-sanctae", "non-mediocri", "caritatis-march-19-1894", "inter-graves",
    "litteras-a-vobis", "iucunda-semper-expectatione", "christi-nomen", "longinqua",
    "permoti-nos", "adiutricem", "insignes", "fidentem-piumque-animum",
    "militantis-ecclesiae", "augustissimae-virginis-mariae", "affari-vos",
    "caritatis-studium", "spesse-volte", "quam-religiosa", "diuturni-temporis",
    "quum-diuturnum", "depuis-le-jour", "paternae", "omnibus-compertum",
    "tametsi-futura-prospicientibus", "gravissimas", "reputantibus", "urbanitatis-veteris",
    "in-amplissimo", "quod-votis", "quae-ad-nos", "fin-dal-principio", "dum-multa",
    "iucunda-sane", "il-fermo-proposito", "tribus-circiter", "pieni-l-animo",
    "gravissimo-officii-munere", "une-fois-encore", "editae-saepe", "iamdudum",
    "lacrimabili-statu", "singulari-quadam", "humani-generis-redemptionem", "quod-iam-diu",
    "in-hac-tanta", "paterno-iam-diu", "principi-apostolorum-petro", "annus-iam-plenus",
    "sacra-propediem", "in-praeclara-summorum", "fausto-appetente-die",
    "rerum-omnium-perturbationem", "maximam-gravissimamque", "rite-expiatis",
    "iniquis-afflictisque", "mens-nostra", "nova-impendet", "caritate-christi-compulsi",
    "acerba-animi", "dilectissima-nobis", "vigilanti-cura", "ingravescentibus-malis",
)
PHASE_2_EXHORTATIONS = (
    "allorche-fummo-chiamati",
)
# Phase 2's second PR: Pius XII to Leo XIV.
PHASE_2B_ENCYCLICALS = (
    "saeculo-exeunte-octavo", "orientalis-ecclesiae", "communium-interpretes-dolorum",
    "orientales-omnes-ecclesias", "quemadmodum", "deiparae-virginis-mariae",
    "fulgens-radiatur", "optatissima-pax", "auspicia-quaedam", "in-multiplicibus-curis",
    "redemptoris-nostri-cruciatus", "anni-sacri", "summi-maeroris", "mirabile-illud",
    "sempiternus-rex-christus", "ingruentium-malorum", "doctor-mellifluus",
    "ecclesiae-fastos", "ad-sinarum-gentem", "musicae-sacrae", "luctuosissimi-eventus",
    "laetamur-admodum", "datis-nuperrime", "invicti-athletae", "le-pelerinage-de-lourdes",
    "ad-apostolorum-principis", "meminisse-iuvat", "ad-petri-cathedram",
    "sacerdotii-nostri-primordia", "grata-recordatio", "princeps-pastorum",
    "aeterna-dei-sapientia", "paenitentiam-agere", "mense-maio", "sacerdotalis-caelibatus",
)
PHASE_2B_EXHORTATIONS = (
    "the-ideal-film",
)
PHASE_2B_PAPAL_DOCUMENTS = (
    "multiformis-sapientia-dei", "amoris-officio", "scripturarum-thesaurus",
    "rutilans-agmen", "a-concilio-constantinopolitano-i", "dilecti-amici",
    "augustinum-hipponensem", "sescentesima-anniversaria", "duodecimum-saeculum",
    "letter-to-all-consecrated-persons-for-the-marian-year", "fidei-depositum",
    "apostolic-letter-for-the-fourth-centenary-of-the-union-of-brest",
    "apostolic-letter-for-the-350th-anniversary-of-the-union-of-uzhorod",
    "laetamur-magnopere", "divini-amoris-scientia", "spes-aedificandi",
    "apostolic-letter-for-the-third-centenary-of-the-union-of-the-greek-catholic-church-of-romania",
    "e-sancti-thomae-mori",
    "apostolic-letter-for-the-1700th-anniversary-of-the-baptism-of-the-armenian-people",
    "apostolic-letter-to-the-catholic-people-of-hungary-for-the-conclusion-of-the-hungarian-millennium",
    "spiritus-et-sponsa", "mane-nobiscum-domine", "the-rapid-development",
    "apostolic-letter-on-the-seventh-centenary-of-the-death-of-blessed-john-duns-scotus",
    "apostolic-letter-proclaiming-saint-john-of-avila-a-doctor-of-the-church",
    "apostolic-letter-to-all-consecrated-people-for-the-year-of-consecrated-life",
    "aperuit-illis", "admirabile-signum", "scripturae-sacrae-affectus",
    "candor-lucis-aeternae", "totum-amoris-est", "sublimitas-et-miseria-hominis",
    "spes-non-confundit", "drawing-new-maps-of-hope",
    "a-fidelity-that-generates-the-future",
    "apostolic-letter-on-the-importance-of-archaeology",
)
# The rows each new row copies its rights facts from: a vatican.va papal text, and a
# Vatican II page (`collection`, `source_path`).
PAPAL_TEMPLATE = ("papal-documents", "papal-documents/ubicumque-et-semper.html")
COUNCIL_TEMPLATE = ("councils", "councils/vat2-dignitatis-humanae.html")
_ROW_FIELDS = ("edition", "translator", "first_published", "status", "rights_holder",
               "renewal_search", "credit_line", "checked_by", "checked_on", "excerpt_basis")


_SOURCES = ("encyclicals", "papal-documents", "apostolic-exhortations", "councils")


def wanted() -> list[tuple[str, str]]:
    return ([("encyclicals", s) for s in ENCYCLICALS + PHASE_2_ENCYCLICALS + PHASE_2B_ENCYCLICALS]
            + [("papal-documents", s) for s in PAPAL_DOCUMENTS + PHASE_2B_PAPAL_DOCUMENTS]
            + [("apostolic-exhortations", s)
               for s in PHASE_2_EXHORTATIONS + PHASE_2B_EXHORTATIONS]
            + [("councils", s) for s in COUNCILS])


def documents() -> list:
    keys = {f"{source}/{slug}" for source, slug in wanted()}
    docs = [d for source in _SOURCES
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
    manifests = {s: _manifest(s) for s in _SOURCES}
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
