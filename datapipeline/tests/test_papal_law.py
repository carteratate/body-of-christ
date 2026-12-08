"""The popes' laws in Church law (papal coverage plan, phase 3; `ingest/papal_law.py`)."""
import os
import sys

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
os.environ.setdefault("QDRANT_URL", "http://localhost")
os.environ.setdefault("QDRANT_API_KEY", "x")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

import registry
from ingest import papal_law

needs_sources = pytest.mark.skipif(
    not os.path.exists(os.path.join(papal_law._SRC, "manifest.json")),
    reason="sources/papal-law not vendored")


@pytest.fixture(scope="module")
def built():
    return {d.metadata["source_key"].split("/", 1)[1]: d for d in papal_law.build_documents()}


def _labels(doc) -> list[str]:
    return [p.unit_label for p in doc.passages if p.unit_label]


@needs_sources
def test_every_law_builds_in_church_law(built):
    assert len(built) == len(papal_law.manifest()) + len(papal_law.printed()) == 46
    assert {d.collection for d in built.values()} == {"church-law"}
    for slug, doc in built.items():
        assert len({p.reference for p in doc.passages}) == len(doc.passages), slug
        assert len({p.anchor for p in doc.passages}) == len(doc.passages), slug


@needs_sources
def test_history_is_unsearchable_and_points_at_its_successor(built):
    reg = registry.load_registry()
    for slug, doc in built.items():
        searchable = {p.searchable for p in doc.passages}
        assert searchable == ({False} if slug in papal_law.HISTORY else {True}), slug
    for slug, (current, note) in papal_law.HISTORY.items():
        entry = reg.entry_by_document[built[slug].id]
        assert entry["superseded_by"] == (built[current].id if current else None), slug
        assert entry["superseded_note"] == note


@needs_sources
def test_the_articles_each_law_sets_out(built):
    assert _labels(built["praedicate-evangelium"])[:2] == ["I, §1", "I, §2"]
    assert _labels(built["praedicate-evangelium"])[-1] == "Art. 250"
    assert _labels(built["causas-matrimoniales"]) == [f"Art. {n}" for n in (
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII")]
    assert _labels(built["summorum-pontificum"]) == [f"Art. {n}" for n in range(1, 13)]
    norms = [x for x in _labels(built["veritatis-gaudium"]) if x.startswith("Norms of")]
    assert norms[0] == "Norms of Application, Art. 1"
    mitis = _labels(built["mitis-iudex-dominus-iesus"])
    assert mitis[0] == "Can. 1671" and mitis[-1] == "Art. 21"
    # Titled articles with their own text (Vos Estis), centred labels (Quaerit Semper),
    # "Art. I -" (Provida Mater Ecclesia) and "I ." (Stella Maris).
    assert _labels(built["vos-estis-lux-mundi"]) == [f"Art. {n}" for n in range(1, 21)]
    assert _labels(built["vos-estis-lux-mundi-2019"]) == [f"Art. {n}" for n in range(1, 20)]
    assert _labels(built["quaerit-semper"]) == [f"Art. {n}" for n in range(1, 5)]
    assert "Article 126 § 1." in next(p.content for p in built["quaerit-semper"].passages
                                       if p.unit_label == "Art. 2")
    roman = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII")
    assert _labels(built["provida-mater-ecclesia"])[-10:] == [f"Art. {n}" for n in roman[:10]]
    assert _labels(built["stella-maris"]) == [f"Art. {n}" for n in roman]
    assert built["vos-estis-lux-mundi"].passages[-1].content.endswith("Francis")
    # Provisions "1)" to "17)" under three numbered parts (Divinus Perfectionis Magister).
    dpm = built["divinus-perfectionis-magister"]
    assert _labels(dpm) == [f"No. {n}" for n in range(1, 18)]
    assert {p.chapter_label for p in dpm.passages if p.unit_label} == {
        "I. Inquiries to Be Made by Bishops",
        "II. The Sacred Congregation for the Causes of Saints",
        "III. Procedure in the Sacred Congregation"}
    # An article's list after its colon stays in it (Veritatis Gaudium's Norms, Art. 61).
    art61 = next(p for p in built["veritatis-gaudium"].passages
                 if p.unit_label == "Norms of Application, Art. 61")
    assert "3. In the third cycle" in art61.content
    # The closing ends at the Pope's name; the procedural rules open their own chapter.
    for slug in ("mitis-iudex-dominus-iesus", "mitis-et-misericors-iesus"):
        closing = next(p for p in built[slug].passages if p.anchor.endswith("/closing"))
        assert closing.content.endswith("Francis"), slug
        rules = next(p for p in built[slug].passages if p.unit_label == "Art. 1"
                     and "bishop" in p.content[:40])
        assert rules.chapter_label.startswith("The way of proceeding"), slug
    # Loop 3: "Article 17" run on to Art. 16 (Veritatis Gaudium's Norms); a law enacting one
    # canon (Magnum Principium); the Pope's closing clauses start the closing (Ad Charisma
    # Tuendum, Traditionis Custodes); a heading continued on its next line (Vos Estis 2019).
    norms = [x for x in _labels(built["veritatis-gaudium"]) if x.startswith("Norms of")]
    assert norms[:20] == [f"Norms of Application, Art. {n}" for n in range(1, 21)]
    canon = next(p for p in built["magnum-principium"].passages if p.unit_label == "Can. 838")
    assert "§ 4" in canon.content
    assert not any("A key to reading" in p.content for p in built["magnum-principium"].passages)
    for slug, last in (("ad-charisma-tuendum", "Art. 6"), ("traditionis-custodes", "Art. 8"),
                       ("communis-vita", "Art. 2"), ("veritatis-gaudium", "Art. 94"),
                       ("provida-mater-ecclesia", "Art. X"), ("sapientia-christiana", "Art. 94"),
                       ("antiqua-ordinatione", "Art. 122")):
        art = next(p for p in built[slug].passages if p.unit_label == last)
        assert not any(c in art.content for c in (
            "I decree", "Everything that I have", "As deliberated", "All that I have",
            "To this present document", "It is my will", "And so, by our Authority")), slug
        closing = next(p for p in built[slug].passages if p.anchor.endswith("/closing"))
        assert closing.content.startswith(("I decree", "Everything that I have", "As deliberated",
                                           "All that I have", "To this present document",
                                           "It is my will", "And so, by our Authority")), slug
    assert "Provisions Concerning Bishops and Their Equivalents" in {
        p.chapter_label for p in built["vos-estis-lux-mundi-2019"].passages}


@needs_sources
def test_officiorum_ac_munerum_is_history_from_its_printing(built):
    """Phase 4: the law of the Index, which vatican.va has in no English, from Benziger's 1903
    printing: its introduction, the General Decrees 1 to 49 under their chapters, and the
    constitution's closing clauses, all unsearchable (the 1917 Code replaced it)."""
    doc = built["officiorum-ac-munerum"]
    assert doc.collection == "church-law" and doc.year == 1897
    assert doc.metadata["source_file"] == "../papal-documents/greatencyclicall00cathuoft/"
    assert {p.searchable for p in doc.passages} == {False}
    assert [x for x in _labels(doc)] == [f"§{n}" for n in range(1, 50)]
    assert doc.passages[0].chapter_label == "Introduction"
    assert doc.passages[-1].anchor.endswith("/closing")
    assert doc.passages[-1].content.endswith("apostles Peter and Paul.")
    first = next(p for p in doc.passages if p.unit_label == "§1")
    assert first.content.startswith("GENERAL DECREES CONCERNING THE PROHIBITION AND CENSORSHIP")
    assert first.chapter_label == ("Chapter I. Of the Prohibited Books of Apostates, Heretics, "
                                   "Schismatics, and Other Writers.")
    assert doc.notes.startswith("This English printing (Benziger, 1903)")


@needs_sources
def test_ecclesiae_sanctae_cites_each_set_of_norms_by_its_number(built):
    """Its three sets of norms each number from 1: cited "I, §1" to "III, §24", each norm
    under its heading, each set's introduction one preface (papal coverage plan, phase 3).
    It is history: its norms held by way of experiment until the 1983 Code."""
    from checks import sequence, source_text

    doc = built["ecclesiae-sanctae"]
    assert _labels(doc) == ([f"I, §{n}" for n in range(1, 44)] + [f"II, §{n}" for n in range(1, 45)]
                            + [f"III, §{n}" for n in range(1, 25)])
    letter = doc.passages[0]
    assert letter.chapter_label == "Introduction" and letter.content.endswith(
        "in the fourth year of our pontificate.\n\nPOPE PAUL VI")
    chapter = {p.unit_label: p.chapter_label for p in doc.passages if p.unit_label}
    assert chapter["I, §1"].startswith("Distribution of the Clergy")
    assert chapter["I, §6"].startswith("The Power of Diocesan Bishops")
    assert chapter["II, §22"].startswith("III. Mortification")
    assert chapter["II, §44"] == "Conclusion"
    # The page prints no note callers: an item's "(5)" is text.
    assert "(5) However" in next(p.content for p in doc.passages if p.unit_label == "I, §3")
    # The sequence check reads the sets as the parser does.
    units = source_text.html_units(os.path.join(papal_law._SRC, "ecclesiae-sanctae.html"),
                                   "../papal-law/ecclesiae-sanctae.html", papal=True)
    result = sequence.numbered_paragraphs(doc, units)
    assert result.missing == [] and result.duplicated == [] and result.out_of_range == []


@needs_sources
def test_no_index_notes_or_translators_note_is_text(built):
    def text(slug):
        return "\n".join(p.content for p in built[slug].passages)

    assert "Secretariat of State (art. 44-52)" not in text("praedicate-evangelium")
    assert "in AAS 1 (1909) 7-19" not in text("antiqua-ordinatione")
    assert "Cf. Preamble" not in text("ad-charisma-tuendum")
    assert "The translation was first completed in 1993" not in text("pastor-bonus")
    assert "Weekly Edition in English" not in text("pascite-gregem-dei")


def test_a_closing_holding_an_article_is_flagged():
    from checks import content
    from model import Document, Passage

    def doc(closing: str) -> Document:
        def p(anchor, text):
            return Passage(content=text, reference=anchor, anchor=anchor, chapter_key="c",
                           chapter_label="C", position=0)
        return Document(id="d", collection="church-law", title="L", author="Pope", year=2000,
                        passages=[p("l/art-1", "Art. 1. Text."), p("l/closing", closing)])

    assert content.law_closings("church-law", [doc("I decree this.\n\nGiven in Rome, 2000.")]) == {}
    flagged = content.law_closings("church-law", [doc("I decree this.\n\n§ 2. More law.")])
    assert flagged["structure.law_closing:church-law/d"][0].startswith("l/closing: numbered")
    long = content.law_closings("church-law", [doc("I decree. " + "x" * 1600)])
    assert long["structure.law_closing:church-law/d"] == ["l/closing: 1610 characters"]
    # Roman-numbered articles and lettered items (Causas Matrimoniales' "XIII. …"), and a
    # closing whose anchor has a number added.
    for article in ("XIII. The judge of second instance …", "(a) the tribunal …", "XII",
                    "Art. V - Secular Institutes …"):
        assert content.law_closings("church-law", [doc(f"I decree.\n\n{article}")]), article

    def numbered(anchor):
        d = doc("I decree.\n\n§ 2. More law.")
        d.passages[1].anchor = anchor
        return content.law_closings("church-law", [d])
    assert numbered("l/closing-2") and numbered("l/norms-of-application-closing-2")
    assert not numbered("l/enclosing-note")
