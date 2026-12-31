"""Pin every vendored source file by hash in the tracked `source_lock.json`.

The vendored files under `sources/` are gitignored, so without this a later build can
not prove it read the same inputs. `--write` hashes every file under each registered
collection's directory (and records unregistered vendored files as such); `--verify`
re-hashes and fails on a missing file, a changed hash, or a file the lock does not
list.

    python3 scripts/source_lock.py --verify
    python3 scripts/source_lock.py --write --collection encyclicals

Approved downloads not yet ingested wait in `sources/_incoming/<final path>` (R6). The
ingesting PR moves each file unchanged to `sources/<final path>` and runs `--write`
(scoped or not; `_incoming` is always rewritten with it). A file whose hash matches its
`_incoming/` entry keeps that entry's `acquired` date and URL, even where it replaces an
older file at the same path. A file changed on the way is new: unknown date, no URL.

Item 0.2 in docs/corpus-cleanup/P0-checks-identity-research.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

DATAPIPELINE = Path(__file__).resolve().parents[1]
SOURCES = DATAPIPELINE / "sources"
LOCK_PATH = DATAPIPELINE / "source_lock.json"

# Approved downloads wait in sources/_incoming/<final path> until the PR that ingests
# them moves each file, unchanged, to <final path>. No adapter reads _incoming/.
INCOMING = "_incoming"

# Files vendored before this lock existed carry no fetch date.
UNKNOWN_ACQUIRED = "unknown-before-2026-09-29"

# Each collection's manifest, which also supplies URLs.
_MANIFESTS = {
    "apostolic-exhortations": "manifest.json",
    "canon-law": "pages.json",
    "church-fathers": "manifest.json",
    "councils": "manifest.json",
    "encyclicals": "manifest.json",
    "medieval": "manifest.json",
    "papal-documents": "manifest.json",
    "roman-curia": "manifest.json",
}

# Collections whose adapter selects files by globbing the directory, not by reading the
# manifest: `ingest/church_fathers.build_all()` builds every `*.xml` except a file named
# `summa.xml`. Its manifest is then only a record of URLs, and a file dropped from it is
# still published. Every other collection in `_MANIFESTS` builds exactly what its
# manifest names.
_GLOB_SELECTED = {
    "church-fathers": lambda name: name.endswith(".xml") and name != "summa.xml",
}

# Collections without a manifest: the provenance SOURCES.md records in prose.
_UNMANIFESTED_URLS = {
    "bible/eng-web-c_usfm/": "https://ebible.org/Scriptures/eng-web-c_usfm.zip",
    "bible/engDRA_usfm/": "https://ebible.org/Scriptures/engDRA_usfm.zip",
    "catechism/ccc.json": "https://github.com/nossbigg/catechism-ccc-json",
    # The US edition's words and footnotes (#279), built by scripts/fetch_us_catechism.py
    # from the site's Catechism search.
    "catechism/us-edition/ccc-us.json": "https://www.catholiccrossreference.online/catechism/",
    # Both confirmed on 4 Oct 2026 by downloading the URL and matching the locked sha256.
    "bible/PericopeGroupedKJVVerses.json":
        "https://huggingface.co/datasets/JWBickel/KJV_Pericopes/resolve/main/"
        "PericopeGroupedKJVVerses.json",
    "summa/summa.xml": "https://ccel.org/ccel/a/aquinas/summa.xml",
    # Universi Dominici Gregis and Normas Nonnullas (5.4), as ingest/universal_law.py
    # names them.
    "church-law/universi-dominici-gregis.html":
        "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/"
        "hf_jp-ii_apc_22021996_universi-dominici-gregis.html",
    "church-law/universi-dominici-gregis-1996.pdf":
        "https://www.vatican.va/content/dam/john-paul-ii/pdf/apost_constitutions/documents/"
        "universi-dominici-gregis-19960222_en.pdf",
    "church-law/normas-nonnullas.html":
        "https://www.vatican.va/content/benedict-xvi/en/motu_proprio/documents/"
        "hf_ben-xvi_motu-proprio_20130222_normas-nonnullas.html",
}

# The printed English editions the Summa's restored units were read from (1.7, R7): OCR
# text of archive.org scans, kept so `ingest/summa_recovered.json` can be checked against
# them. The adapter reads only summa.xml.
SUMMA_PRINT_SCANS = ("onprayercontempl00thomuoft", "summatheologi15thom",
                     "summatheologicao0004thom", "summatheologicao0005thom",
                     "summatheologicao0006thom", "summatheologicao0007thom")
_UNMANIFESTED_URLS.update({
    f"summa/{scan}/{scan}_djvu.txt": f"https://archive.org/download/{scan}/{scan}_djvu.txt"
    for scan in SUMMA_PRINT_SCANS})

# Adapter inputs that vendor_sources.py builds from a fetched page rather than copying it,
# in collections whose manifest does not name them, with the page they come from.
_DERIVED_INPUTS = {
    # 1.5b: the De concordia inter Codices English (ingest/canon_overrides.py).
    "canon-law/overrides.json":
        "https://www.ewtn.com/catholicism/library/de-concordia-inter-codices-7264",
}


def _theologians_inputs(sources: Path = SOURCES) -> dict[str, str]:
    """The files 5.6b's adapter reads from `sources/theologians/`, with their URL. The
    adapter publishes under another collection's key (`ingest.theologians.COLLECTION`,
    `medieval` until 5.1b.3), so the directory is no registered collection's."""
    sys.path.insert(0, str(DATAPIPELINE))
    from ingest.theologians import HOPKINS_1918_PAGES, SOURCE_DIR, WORKS

    return {**{f"{SOURCE_DIR}/{w.file}": w.url for w in WORKS},
            **{f"{SOURCE_DIR}/{page}": url for page, url in HOPKINS_1918_PAGES.items()}}


def _papal_law_inputs(sources: Path = SOURCES) -> dict[str, str]:
    """The pages the papal coverage plan's phase 3 publishes in Church law
    (`ingest/papal_law.py`), from `sources/papal-law/manifest.json`, with their URL; the
    manifest itself is read too."""
    path = sources / "papal-law" / "manifest.json"
    if not path.exists():
        return {}
    entries = json.loads(path.read_text(encoding="utf-8"))
    return {"papal-law/manifest.json": None, **{f"papal-law/{e['file']}": e["url"] for e in entries}}


# Source directories that are not a collection key but which an adapter reads, with the
# files it reads (by path under sources/) and their URLs. Any other file there is
# vendored-unregistered.
_ADAPTER_DIRS = {"theologians": _theologians_inputs, "papal-law": _papal_law_inputs}

# Vendored files no registered adapter publishes, with the reason on record.
_UNREGISTERED_NOTES = {
    "apostolic-exhortations/a-new-hope-for-lebanon.html":
        "the English page, which offers the text only in French and Italian; not added "
        "(rule E, revised 29 Oct 2026; Carter, 23 Nov 2026, 5.4)",
    "apostolic-exhortations/amoris-laetitia.html":
        "the English page, which only links the PDF; the text is read from "
        "amoris-laetitia.pdf (5.4)",
    # R6 planned Koch-Preuss vol. V from this copy; docs/research/R6-editions.md says why not.
    "_incoming/theologians/bwb_C0-BOH-771_5/bwb_C0-BOH-771_5_djvu.txt":
        "Koch-Preuss vol. V's second edition, the scan R6 planned; the work is read from "
        "bwb_S0-EJP-278 instead (5.6c)",
    # Chadwick's Stromata III (#399), read through the OCR tool's frozen text.
    **{f"church-fathers/alexandrianchris012826mbp/alexandrianchris012826mbp_{kind}":
       "the scan Stromata III's English is read from, through ocr/texts/"
       "chadwick-stromata-3.json (#399)" for kind in ("djvu.xml", "djvu.txt")},
}
# The Roman Catechism (5.5), read through the OCR tool's frozen text; Fordham's
# transcription only checks that OCR (the gate's baseline; Carter, 22 Nov 2026).
_UNREGISTERED_NOTES.update({
    **{f"catechism/catechismofcounc0000jose/catechismofcounc0000jose_{kind}":
       "the scan the Roman Catechism is read from, through ocr/texts/"
       "mchugh-callan-roman-catechism.json (5.5)"
       for kind in ("djvu.xml", "page_numbers.json")},
    "catechism/catechismofcounc0000jose/catechismofcounc0000jose_djvu.txt":
        "the scan's plain OCR text, vendored by R6; the OCR tool reads the _djvu.xml (5.5)",
    "catechism/fordham-romancat.html":
        "Fordham's transcription, used only to check the Roman Catechism's OCR (5.5)",
})
_UNREGISTERED_DIR_NOTES = {
    "theologians": "a 5.6c scan, read through the OCR tool's frozen text in ocr/texts/",
    # Approved R6 downloads (docs/research/R6-editions.md, "Download list for Carter"),
    # held where no adapter reads them. The ingesting PR moves each file unchanged to
    # its "Vendored as" path, the path after `_incoming/`, so its hash is the same.
    INCOMING: ("approved R6 download awaiting its ingesting PR; moves unchanged to the "
               "path after _incoming/"),
}

ROLES = ("adapter-input", "adapter-auxiliary", "vendored-unregistered")


def _printing_inputs() -> dict[str, str]:
    """Transcriptions a papal adapter reads in place of the manifest's page (1.3d,
    `ingest/papal_printings.json`), by path under sources/, with their URL. A scanned
    printing is read through its frozen OCR text, so its scan files are not listed."""
    path = DATAPIPELINE / "ingest" / "papal_printings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {f"{key.split('/', 1)[0]}/{d['file']}": d["url"] for key, d in data.items()
            if not key.startswith("_") and d.get("source") == "wikisource"}


def registered_collections() -> list[str]:
    sys.path.insert(0, str(DATAPIPELINE))
    from publication import SOURCE_BUILDS

    return sorted(SOURCE_BUILDS)


def _sha256(path: Path) -> tuple[str, int]:
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def _files(directory: Path) -> list[Path]:
    return sorted(p for p in directory.rglob("*") if p.is_file() and p.name != ".DS_Store")


def _manifest_index(sources: Path, collection: str) -> tuple[str | None, dict[str, dict]]:
    name = _MANIFESTS.get(collection)
    if name is None:
        return None, {}
    path = sources / collection / name
    if not path.exists():
        return name, {}
    entries = json.loads(path.read_text(encoding="utf-8"))
    named = {e["file"]: e for e in entries if isinstance(e, dict) and e.get("file")}
    # A text in several pages names its other pages in `parts` (the first is its own).
    for e in entries:
        for part in (e.get("parts") or []) if isinstance(e, dict) else []:
            named.setdefault(part["file"], part)
    return name, named


def _role_and_url(sources: Path, collection: str, rel: str,
                  manifest_name: str | None, named: dict[str, dict]) -> tuple[str, str | None]:
    """Classify one file of a registered collection or of an `_ADAPTER_DIRS` directory."""
    if collection in _ADAPTER_DIRS:
        inputs = _ADAPTER_DIRS[collection](sources)
        return ("adapter-input", inputs[rel]) if rel in inputs \
            else ("vendored-unregistered", None)
    file_in_collection = rel.split("/", 1)[1]
    if collection == "catechism" and rel in _UNREGISTERED_NOTES:
        return "vendored-unregistered", None     # the Roman Catechism's scan (5.5)
    if rel in _DERIVED_INPUTS:
        return "adapter-input", _DERIVED_INPUTS[rel]
    printed = _printing_inputs()
    if rel in printed:
        return "adapter-input", printed[rel]
    selects = _GLOB_SELECTED.get(collection)
    if selects is not None:
        url = named.get(file_in_collection, {}).get("url")
        if file_in_collection == manifest_name:
            return "adapter-auxiliary", None
        if "/" not in file_in_collection and selects(file_in_collection):
            return "adapter-input", url
        return "vendored-unregistered", url
    if manifest_name is not None:
        if file_in_collection == manifest_name:
            return "adapter-auxiliary", None
        if file_in_collection in named:
            return "adapter-input", named[file_in_collection].get("url")
        return "vendored-unregistered", None
    if collection == "summa" and rel != "summa/summa.xml":
        return "vendored-unregistered", _UNMANIFESTED_URLS.get(rel)
    if collection == "bible":
        url = _UNMANIFESTED_URLS.get(rel.rpartition("/")[0] + "/") or _UNMANIFESTED_URLS.get(rel)
        return ("adapter-input" if rel.endswith(".usfm") else "adapter-auxiliary"), url
    return "adapter-input", _UNMANIFESTED_URLS.get(rel)


def build_entries(sources: Path, registered: list[str], scope: set[str],
                  previous: dict[str, dict], today: str, fetched: bool = False) -> list[dict]:
    """One entry per file under each directory in `scope`: registered collections are
    classified by role, unregistered vendored directories recorded as such.

    A manifest URL wins over the previous lock's; the previous URL survives only where
    no manifest names one. `acquired` and `hashed_on` carry over for an unchanged file.
    A new or changed file was acquired today when `fetched` (vendor_sources just
    downloaded it), and at an unknown date before today otherwise."""
    entries: list[dict] = []
    for name in sorted(scope):
        directory = sources / name
        if not directory.is_dir():
            continue
        read = name in registered or name in _ADAPTER_DIRS
        if read:
            manifest_name, named = _manifest_index(sources, name)
        for path in _files(directory):
            rel = path.relative_to(sources).as_posix()
            if read:
                role, url = _role_and_url(sources, name, rel, manifest_name, named)
                entries.append(_entry(name, rel, path, role, url, previous, today, fetched))
            else:
                entries.append(_entry(name, rel, path, "vendored-unregistered", None,
                                      previous, today, fetched,
                                      note=_UNREGISTERED_DIR_NOTES.get(name,
                                                                       "directory of no registered collection")))
    return sorted(entries, key=lambda e: (e["collection"], e["path"]))


def _entry(collection: str, rel: str, path: Path, role: str, url: str | None,
           previous: dict[str, dict], today: str, fetched: bool = False,
           note: str | None = None) -> dict:
    sha, size = _sha256(path)
    old = previous.get(rel, {})
    staged = previous.get(f"{INCOMING}/{rel}", {})
    if old.get("sha256") != sha and staged.get("sha256") == sha:
        # Moved unchanged out of the holding folder, possibly over an older file at the
        # same path (A New Hope for Lebanon): keep the download's date and URL.
        old = staged
    unchanged = old.get("sha256") == sha
    if unchanged:
        acquired = old.get("acquired") or UNKNOWN_ACQUIRED
    else:
        acquired = today if fetched else f"unknown-before-{today}"
    entry = {
        "collection": collection,
        "path": rel,
        "sha256": sha,
        "bytes": size,
        "url": url or old.get("url"),
        "acquired": acquired,
        "hashed_on": old.get("hashed_on") if unchanged else today,
        "role": role,
    }
    note = note or _UNREGISTERED_NOTES.get(rel) or (
        "the printed edition summa_recovered.json's text is read from (1.7)"
        if rel.startswith("summa/") and rel != "summa/summa.xml" else None)
    if role == "vendored-unregistered":
        entry["note"] = note or "on disk, not read by the collection's adapter"
    return entry


def load_lock(path: Path = LOCK_PATH) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def write_lock(entries: list[dict], path: Path = LOCK_PATH) -> None:
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _scope(sources: Path, registered: list[str], locked: list[dict],
           only: str | None) -> set[str]:
    """`only`, or else every directory under `sources/`, every registered collection and
    every collection the lock names, so neither a new directory nor a vanished one can
    pass unnoticed."""
    if only:
        return {only}
    on_disk = {p.name for p in sources.iterdir() if p.is_dir()} if sources.is_dir() else set()
    return on_disk | set(registered) | {e["collection"] for e in locked}


def write(sources: Path, lock_path: Path, registered: list[str], only: str | None,
          today: str, fetched: bool = False) -> list[dict]:
    existing = load_lock(lock_path)
    scope = _scope(sources, registered, existing, only)
    if any(e["collection"] == INCOMING for e in existing) or (sources / INCOMING).is_dir():
        # A file moved out of _incoming/ must leave it in the same write, even one scoped
        # to the file's collection (vendor_sources.py writes one collection at a time).
        scope.add(INCOMING)
    fresh = build_entries(sources, registered, scope, {e["path"]: e for e in existing},
                          today, fetched)
    kept = [e for e in existing if e["collection"] not in scope]
    merged = sorted(kept + fresh, key=lambda e: (e["collection"], e["path"]))
    write_lock(merged, lock_path)
    return merged


def verify(sources: Path, lock_path: Path, registered: list[str],
           only: str | None) -> dict[str, list[str]]:
    """Problems per collection: missing files, changed hashes, unlocked files."""
    lock = load_lock(lock_path)
    scope = _scope(sources, registered, lock, only)
    locked = [e for e in lock if e["collection"] in scope]
    problems: dict[str, list[str]] = {c: [] for c in sorted(scope)}
    for collection in sorted(scope):
        if collection in registered and not (sources / collection).is_dir():
            problems[collection].append(f"{collection}/: registered collection, no directory")
    by_path = {e["path"]: e for e in locked}
    for entry in locked:
        path = sources / entry["path"]
        if not path.is_file():
            problems[entry["collection"]].append(f"{entry['path']}: locked, missing on disk")
        elif _sha256(path)[0] != entry["sha256"]:
            problems[entry["collection"]].append(f"{entry['path']}: content differs from the lock")
    for collection in sorted(scope):
        directory = sources / collection
        if not directory.is_dir():
            continue
        for path in _files(directory):
            rel = path.relative_to(sources).as_posix()
            if rel not in by_path:
                problems[collection].append(f"{rel}: on disk, not in source_lock.json")
    return problems


def main(argv: list[str] | None = None, *, sources: Path = SOURCES,
         lock_path: Path = LOCK_PATH, collections: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="hash the files and rewrite the lock")
    mode.add_argument("--verify", action="store_true", help="re-hash and compare with the lock")
    ap.add_argument("--collection", help="limit to one collection directory")
    args = ap.parse_args(argv)
    collections = collections if collections is not None else registered_collections()
    known = _scope(sources, collections, load_lock(lock_path), None)
    if args.collection and args.collection not in known:
        ap.error(f"unknown collection {args.collection!r}; valid: {', '.join(sorted(known))}")

    if args.write:
        entries = write(sources, lock_path, collections, args.collection, date.today().isoformat())
        counts = {r: sum(1 for e in entries if e["role"] == r) for r in ROLES}
        print(f"source_lock.json: {len(entries)} entries "
              + ", ".join(f"{n} {r}" for r, n in counts.items()))
        return 0

    problems = verify(sources, lock_path, collections, args.collection)
    for collection, found in problems.items():
        if found:
            print(f"== {collection} ==")
            for problem in found:
                print(f"  ✗ {problem}")
        else:
            print(f"{collection}: ok")
    return 1 if any(problems.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
