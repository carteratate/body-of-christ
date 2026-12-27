import os

import pytest

import build_cache
from ingest import medieval


def build_documents():
    """The medieval build from the real sources, through the build cache."""
    return build_cache.cached(medieval.build_documents)


_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "medieval")
pytestmark = pytest.mark.skipif(
    not os.path.exists(os.path.join(_SRC, "manifest.json")),
    reason="medieval sources not vendored; run scripts/vendor_sources.py")


def test_anselm_three_works_single_author():
    docs = build_documents()
    anselm = [d for d in docs if d.author == "Anselm"]
    titles = [d.title for d in anselm]
    label = " | ".join(titles)
    # Exactly the three works — no front-matter pseudo-works (Title Page,
    # Introduction, Appendix, Indexes).
    assert len(anselm) == 3, label
    assert any("Proslogium" in t for t in titles), label
    assert any("Monologium" in t for t in titles), label
    assert any("Cur Deus Homo" in t for t in titles), label
    assert not any(t in ("Introduction", "Appendix", "Title Page", "Indexes")
                   for t in titles), label


def test_single_works_present_with_year():
    docs = build_documents()
    boeth = [d for d in docs if d.author == "Boethius"]
    assert len(boeth) == 1
    assert boeth[0].year == 524
    assert boeth[0].collection == "medieval"


def test_document_ids_unique():
    ids = [d.id for d in build_documents()]
    assert len(ids) == len(set(ids))


# 1.9, the medieval adapter fixes.

_docs = None


def _built():
    global _docs
    if _docs is None:
        _docs = {d.title: d for d in build_documents()}
    return _docs


def test_anselm_prefaces_kept_without_editors_summary():
    docs = _built()
    for title, opening in (("Proslogium", "AFTER I had published"),
                           ("Monologium", "CERTAIN brethren have often"),
                           ("Cur Deus Homo", "THE first part of this book")):
        first = docs[title].passages[0]
        assert first.chapter_label == "Preface", title
        assert first.content.startswith(opening), title
    text = " ".join(p.content for p in docs["Proslogium"].passages)
    assert "In this brief work the author aims" not in text


_CF_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sources", "church-fathers")


@pytest.mark.skipif(not os.path.isdir(_CF_SRC), reason="church-fathers sources not vendored")
def test_no_label_cut_mid_word():
    """A label taken from its div's title holds the title whole, or cut between words."""
    from ingest.church_fathers import _read_root
    from publication import SOURCE_ADAPTERS
    with build_cache.active():
        docs = list(_built().values()) + SOURCE_ADAPTERS["church-fathers"]()
    titles: dict[str, dict[str, str]] = {}
    cut = []
    for d in docs:
        src = _SRC if d.collection == "medieval" else _CF_SRC
        for p in d.passages:
            f = (p.metadata or {}).get("source_file")
            # A scanned work (5.6c) or a Project Gutenberg text (Boethius's tractates), whose
            # labels no ThML div gives.
            if f is None or not f.endswith(".xml"):
                continue
            if f not in titles:
                titles[f] = {e.get("id"): " ".join((e.get("title") or "").split())
                             for e in _read_root(os.path.join(src, f)).iter() if e.get("id")}
            title = titles[f].get(p.chapter_key, "")
            part = " ".join(p.chapter_label.split(" · ")[-1].split())
            if part and title.casefold().startswith(part.casefold()) \
                    and len(title) > len(part) and title[len(part)].isalnum():
                cut.append(p.chapter_label)
    assert cut == []


def test_gaunilo_and_anselms_reply_are_one_document_of_two_works():
    """The Appendix of Anselm's file: Gaunilo's "In Behalf of the Fool" and "Anselm's
    Apologetic", each a work under its author (5.6b; Carter, 4 Nov 2026)."""
    doc = next(d for d in build_documents() if d.title == "In Behalf of the Fool")
    assert (doc.author, doc.year) == ("Gaunilo", 1078)
    import json
    works = json.load(open(os.path.join(os.path.dirname(__file__), "..", "registry",
                                        "works.json"), encoding="utf-8"))
    entry = next(e for e in works if e["document_id"] == doc.id)
    assert entry["genre"] == "other"                                  # apologetics (5.6b)
    assert [(w.work_key, w.title, w.author) for w in doc.works] == [
        ("v.i", "In Behalf of the Fool", "Gaunilo"), ("v.ii", "Anselm's Apologetic", "Anselm")]
    labels = []
    for p in doc.passages:
        if p.chapter_label not in labels:
            labels.append(p.chapter_label)
    # Each work cites its own title; its opening is labelled by the line under its title.
    assert labels[:3] == ["An Answer to the Argument of Anselm in the Proslogium",
                          "Anselm's Apologetic · In Reply to Gaunilon’s Answer in Behalf of "
                          "the Fool", "Anselm's Apologetic · Chapter I"]
    assert labels[-1] == "Anselm's Apologetic · Chapter X" and len(labels) == 12
    assert doc.passages[0].reference.startswith(
        "In Behalf of the Fool, An Answer to the Argument")
    assert next(p for p in doc.passages if p.chapter_label.endswith("Chapter I")).reference \
        .startswith("Anselm's Apologetic, Chapter I")
    first = doc.passages[0]
    marks = [(first.content[m["at"]:m["end"]], m["level"]) for m in first.metadata["headings"]]
    assert not any(m.get("chapter_title") for m in first.metadata["headings"])
    assert marks == [("IN BEHALF OF THE FOOL.", 1),
                     ("AN ANSWER TO THE ARGUMENT OF ANSELM IN THE PROSLOGIUM.", 2),
                     ("BY GAUNILON, A MONK OF MARMOUTIER.", 2)]
    assert {p.work_key for p in doc.passages if p.chapter_label.startswith("Anselm's")} \
        == {"v.ii"}
    # The third-person summary under each chapter of the reply is the editor's (Schmitt
    # prints none), so it goes.
    ch1 = next(p for p in doc.passages if p.chapter_label == "Anselm's Apologetic · Chapter I")
    assert "A general refutation of Gaunilon’s argument." not in ch1.content
    assert ch1.content.startswith("CHAPTER I.\n\nYOU say—whosoever you may be")
