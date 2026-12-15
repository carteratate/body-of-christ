import os
import re
from collections import Counter, defaultdict

import pytest

import build_cache
import registry
from checks import source_text
from ingest import church_fathers as cf
from ingest import npnf203, npnf211, theologians
from ingest import stromata_chadwick
from ingest.common import _block_text, _display_terminal_char, iter_chapters
from ingest.church_fathers import build_documents, build_all

_SRC = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                    "sources", "church-fathers")
pytestmark = [
    pytest.mark.sources,
    pytest.mark.skipif(not os.path.isdir(_SRC),
                       reason="church-fathers sources not vendored; run scripts/vendor_sources.py"),
]


def test_apostolic_fathers_splits_into_per_work_documents():
    path = os.path.join(_SRC, "apostolic fathers.xml")
    docs = build_cache.cached(build_documents, path)
    # 1 Clement is built from ANF IX's complete text (`test_first_clement_…`).
    polycarp = [d for d in docs if d.author == "Polycarp"
                and d.title == "Epistle to the Philippians"]
    assert polycarp, [(d.author, d.title) for d in docs][:10]
    d = polycarp[0]
    assert d.collection == "church-fathers"
    assert d.passages and d.passages[0].chapter_key
    assert not d.passages[0].content.lstrip().startswith("[")


def test_single_author_files_unchanged_author():
    path = os.path.join(_SRC, "confessions.xml")
    docs = build_cache.cached(build_documents, path)
    assert len(docs) == 1
    assert docs[0].author == "Augustine"


def test_city_of_god_is_one_document_with_books_as_chapters():
    path = os.path.join(_SRC, "city-of-god.xml")
    docs = build_cache.cached(build_documents, path)
    cog = [d for d in docs if d.title == "City of God"]
    assert len(cog) == 1, [d.title for d in docs]
    d = cog[0]
    assert d.author == "Augustine"
    # Book structure flattened into labels + metadata, not separate documents.
    assert any((p.metadata or {}).get("book", "").startswith("Book") for p in d.passages)
    assert any(" · " in p.chapter_label for p in d.passages)


def test_build_all_has_unique_ids_and_anchors():
    docs = build_cache.cached(build_all)
    ids = [d.id for d in docs]
    assert len(ids) == len(set(ids)), "duplicate document ids"
    for d in docs:
        anchors = [p.anchor for p in d.passages]
        assert len(anchors) == len(set(anchors)), f"duplicate anchors in {d.title!r}"


def test_historical_filenames_resolve_to_the_original_ccel_volumes():
    expected = {
        "apostolic fathers.xml": "anf01",
        "second-century.xml": "anf02",
        "third-century.xml": "anf04",
        "third-century-2.xml": "anf05",
        "third-century-3.xml": "anf06",
        "third-fourth-century.xml": "anf07",
    }
    for filename, book_id in expected.items():
        with open(os.path.join(_SRC, filename), encoding="utf-8") as source:
            head = source.read(4_096)
        assert f"<bookID>{book_id}</bookID>" in head


# NPNF1-07's Ten Homilies on the First Epistle of John.
_NPNF107_EPISTLE = "eebb4b1e-2d95-5f73-848f-1051c182ba11"


def _cut_length(content: str) -> int:
    """A piece's length as the source spells it. Pieces are cut from the source text, and
    cleaning then spells each ligature out ("æ" to "ae", 1.10a); cutting the folded text
    instead would move piece anchors. Every "ae" and "oe" counts as one letter, so words
    such as "does" make the bound slightly lenient, never stricter."""
    return len(content) - len(re.findall(r"[AaOo]e", content))



def test_split_passages_have_complete_reader_boundaries():
    docs = build_cache.cached(build_all)
    # 127 after 1.8a, whose rule G took Asterius Urbanus's only passage, his Elucidation;
    # 128 since 1.8c parses his text and brings the document back; 142 since 1.8b splits
    # the two Augustine treatise volumes into their 16 works; 109 since 3.1 removes 33
    # works under rules A to C; 112 since 5.6a adds Basil's three works (NPNF2-08); 115
    # with Cyril's and Gregory of Nazianzus's (NPNF2-07); 129 with Ambrose's nine (NPNF2-10)
    # and Leo's and Gregory the Great's five (NPNF2-12 and NPNF2-13); 134 with
    # Pseudo-Dionysius's five; 150 with Chrysostom's sixteen from NPNF1-09; 151 with his
    # homilies on Matthew (NPNF1-10); 153 with those on Acts and Romans (NPNF1-11); 155 with
    # those on First and Second Corinthians (NPNF1-12); 165 with the commentary on
    # Galatians and the homilies on Ephesians to Philemon (NPNF1-13); 167 with those on John
    # and Hebrews (NPNF1-14); 187 with Athanasius's twenty from NPNF2-04 (two more are
    # built only to be recorded as left out); 193 with Ephrem's five and Aphrahat's
    # Demonstrations (NPNF2-13, 5.6a part 2; the Epiphany's Hymn II left out as a duplicate);
    # 204 with Jerome's letters, nine treatises and prefaces (NPNF2-06);
    # 205 with Augustine's Letters (NPNF1-01); 215 with his anti-Manichaean and
    # anti-Donatist works (NPNF1-04); 219 with Hilary's three and John of Damascus's
    # Exposition (NPNF2-09); 234 with Gregory of Nyssa's fifteen (NPNF2-05); 247 with
    # Augustine's anti-Pelagian works (NPNF1-05); 250 with the Sermon on the Mount, the
    # Harmony of the Gospels and the Sermons on Selected Lessons (NPNF1-06); 253 with the Tractates on John, the homilies on 1 John and the
    # Soliloquies (NPNF1-07); 254 with the Expositions on the Psalms (NPNF1-08); 258 with Vincent's Commonitory and Cassian's three works (NPNF2-11); 263 with Sulpicius Severus's four works and the
    # Pseudo-Sulpician letters (two more, the Pelagian letters to Claudia, are built only to
    # be recorded as left out); 265 with ANF IX's Aristides and Scillitan martyrs; 278 with ANF III's Tertullian (eleven works, the Passion of
    # Perpetua and Felicitas, Against All Heresies); 279 with Bede's Ecclesiastical History (Sellar); 283 with NPNF2-03's Jerome, Gennadius and Anastasius; 290 with Rufinus's seven works before 401; 291 with Irenaeus's Demonstration (Robinson); 293 with Socrates's and Sozomen's
    # histories (NPNF2-02); 296 with Theodoret's History, Eranistes and letters (NPNF2-03).
    assert len(docs) == 296
    for doc in docs:
        groups = defaultdict(list)
        for passage in doc.passages:
            # Stromata III's English keeps the Latin pieces' bounds, and with them their
            # IDs (#399); the English runs longer than the Latin.
            # Homily II on 1 John opens with a lesson of 922 characters, which its first
            # paragraph's piece holds as its epigraph (`headings.hold_headings`).
            assert _cut_length(passage.content) <= 4_000 or (
                (doc.id, passage.chapter_key) == (stromata_chadwick.STROMATA,
                                                  stromata_chadwick.BOOK)
                or (doc.id, passage.anchor) == (_NPNF107_EPISTLE, "iv.v"))
            match = re.match(r"^(.*)/p(\d+)$", passage.anchor)
            if match:
                groups[match.group(1)].append((int(match.group(2)), passage))
        for parts in groups.values():
            parts.sort()
            for (_, passage), (_, following) in zip(parts, parts[1:]):
                assert _display_terminal_char(
                    passage.content, len(passage.content)
                ) in ".!?;:"
                assert not following.content[0].islower()


# --------------------------------------------------------------------------- 1.8c

@pytest.fixture(scope="module")
def fathers():
    return build_cache.cached(build_all)


@pytest.fixture(scope="module")
def unremoved():
    """The build without 3.1's removals (rules A to C), for the checks 1.8c made of works
    3.1 then removes."""
    reg = registry.current()
    previous = registry.activate(registry.WorkRegistry(
        reg.works, reg.passages, reg.redirects,
        [e for e in reg.removals if e.get("added_by") != "3.1"], reg.kept_text))
    try:
        return build_cache.cached(build_all)
    finally:
        registry.activate(previous)


def _doc(docs, source_key):
    return next(d for d in docs if d.metadata["source_key"] == f"church-fathers/{source_key}")


def _work_div(filename, div_id):
    root = cf._read_root(os.path.join(_SRC, filename))
    return next(e for e in root.iter() if e.get("id") == div_id), cf._build_parent_map(root)


_GENUINE = [f"apostolic fathers.xml#v.{n}" for n in ("ii", "iii", "iv", "v", "vi", "vii", "viii")]


def test_container_authors_resolved(fathers):
    authors = {d.author for d in fathers}
    assert {"Tertullian", "Anatolius of Alexandria", "Pierius of Alexandria",
            "Dionysius of Alexandria", "Hermas", "Anonymous"} <= authors
    assert not [a for a in authors if any(x in a for x in
                                          ("Minor Writers", "Part Fourth", "Appendix",
                                           "Pastor of Hermas"))]
    hermas = sorted(d.title for d in fathers if d.author == "Hermas")
    assert hermas == ["The Shepherd: Commandments", "The Shepherd: Similitudes",
                      "The Shepherd: Visions"]


def test_relabelled_documents_keep_their_frozen_ids(fathers):
    reg = registry.current()
    for d in fathers:
        frozen = reg.document_by_key.get(("church-fathers", d.metadata["source_key"]))
        assert frozen is None or frozen == d.id, d.title


def test_ignatius_letters_open_with_salutation(unremoved):
    # The 15 Ignatian letters that print a greeting above their first chapter; the
    # short letters to John and Mary carry theirs as the title, the Martyrdom has none.
    # Five are forgeries 3.1 removes (rule B), so the adapter is checked unremoved.
    fathers = unremoved
    opened = [d for d in fathers if d.author == "Ignatius"
              and d.passages[0].chapter_label == "Salutation"]
    assert len(opened) == 15, sorted(d.title for d in opened)
    for d in opened:
        assert d.passages[0].content.startswith("Ignatius"), d.title
        assert d.passages[0].anchor.endswith("/salutation")
    tarsians = next(d for d in opened if d.title == "Epistle to the Tarsians")
    assert "Church which is at Tarsus" in tarsians.passages[0].content
    for key in ("apostolic fathers.xml#iv.ii", "apostolic fathers.xml#iv.iv",
                "second-century.xml#v.ii"):
        assert _doc(fathers, key).passages[0].chapter_label in ("Salutation", "Opening")


def test_recension_split_one_paragraph_per_chapter(fathers):
    reg = registry.current()
    for key in _GENUINE:
        d = _doc(fathers, key)
        assert d.id == reg.document_by_key[("church-fathers", f"church-fathers/{key}")]
        assert not d.title.endswith("Versions")
        units = [p.anchor.split("/")[0] for p in d.passages]
        assert len(units) == len(set(units)), d.title
        assert all(p.anchor.endswith(("/short", "/salutation")) for p in d.passages)
        for p in d.passages:
            assert p.content.count("who is also called Theophorus") <= 1, p.anchor


def test_every_old_recension_passage_has_split_redirect(fathers):
    reg = registry.current()
    redirects = {r["old_passage_id"]: r for r in registry.open_redirects(reg)}
    for key in _GENUINE:
        d = _doc(fathers, key)
        built = {p.anchor for p in d.passages}
        old = [r for r in reg.passages if r["document_id"] == d.id and r["anchor"] not in built]
        assert old, d.title
        for r in old:
            target = redirects[r["passage_id"]]
            assert target["new_anchor"].endswith("/short") and target["new_anchor"] in built
            assert target["kind"] in ("split", "merged"), target


def test_long_recension_spans_in_removal_registry(fathers):
    reg = registry.current()
    spans = {e["span"]["sha1"]: e for e in reg.removals
             if e["scope"] == "span" and e["reason"] == "rule-b"}
    count = 0
    for key in _GENUINE:
        filename, div = key.split("#")
        work, parent_map = _work_div(filename, div)
        d = _doc(fathers, key)
        for unit in [work] + [elem for _, elem in iter_chapters(work, parent_map)]:
            for block in cf.recension_blocks(unit)[1]:
                text = source_text._thml_text(block, skip_notes=True)
                e = spans[source_text._paragraph_sha1(text)]
                assert e["document_id"] == d.id and e["church_act"] is None
                assert "scholarship" in e["detail"]
                assert " ".join(_block_text(block).split()) not in \
                    " ".join(" ".join(p.content for p in d.passages).split())
                count += 1
    assert count == 97          # 96 units printing both, and Ephesians' second chapter XX
    assert registry.validate(reg) == []


def test_peter_canons_have_no_commentary(fathers):
    d = _doc(fathers, "third-century-3.xml#ix.iv")
    assert d.title == "The Canonical Epistle"
    assert not [p.anchor for p in d.passages
                if "Balsamon" in p.content or "Zonaras" in p.content]
    assert len({p.chapter_key for p in d.passages}) == 15
    reg = registry.current()
    mine = [e for e in reg.removals if e["document_id"] == d.id and e["reason"] == "other-author"]
    spans = {e["span"]["sha1"] for e in mine if e["scope"] == "span"}
    anchors = {r["passage_id"]: r["anchor"] for r in reg.passages}
    retired = [e for e in mine if e["scope"] == "passage"]
    assert len(retired) == 13 and all(e["tombstone"] for e in retired)
    # Each opens on a commentator's paragraph of its canon (`<canon>/from-p<n>`).
    retired_canons = {anchors[e["passage_id"]].split("/from-")[0] for e in retired}
    work, _ = _work_div("third-century-3.xml", "ix.iv")
    for canon in [c for c in work if str(c.tag).startswith("div")]:
        for block in cf.commentary_blocks(canon)[1]:
            text = source_text._thml_text(block, skip_notes=True)
            assert source_text._paragraph_sha1(text) in spans, canon.get("id")
    # Every canon whose commentary opened a live passage of its own retires it.
    assert retired_canons <= {c.get("id") for c in work if str(c.tag).startswith("div")}


def test_container_passages_carry_work_key(fathers):
    reg = registry.current()
    rows = {(r["document_id"], r["anchor"]): r for r in reg.passages}
    entries = {w["document_id"]: w for w in reg.works}
    for key in ("third-century-3.xml#iii.iii", "third-century-3.xml#iii.iv",
                "third-century-2.xml#iv.iv", "third-century-2.xml#iv.vii"):
        d = _doc(fathers, key)
        keys = {w.work_key for w in d.works}
        assert keys and all(p.work_key in keys for p in d.passages), d.title
        assert [w["work_key"] for w in entries[d.id]["works"]] == [w.work_key for w in d.works]
        assert all(rows[(d.id, p.anchor)]["work_key"] == p.work_key for p in d.passages)


def test_asterius_has_text(fathers):
    d = _doc(fathers, "third-fourth-century.xml#v.ii")
    assert d.author == "Asterius Urbanus" and len(d.passages) >= 3
    assert "Having now for a very long" in d.passages[0].content
    assert not [p for p in d.passages if "Elucidation" in p.chapter_label]


def test_panegyric_labels(fathers, unremoved):
    d = _doc(fathers, "third-century-3.xml#iii.iii")
    # 3.1 removes the Panegyric to Origen under rule A; its labels are checked unremoved.
    assert not [p for p in d.passages if p.chapter_key.startswith("iii.iii.iv.")]
    whole = _doc(unremoved, "third-century-3.xml#iii.iii")
    assert [p for p in whole.passages if p.chapter_key.startswith("iii.iii.iv.")]
    assert not [p.chapter_label for p in whole.passages if "Argument" in p.chapter_label]


def test_cyprian_letters_credited_to_senders(fathers):
    d = _doc(fathers, "third-century-2.xml#iv.iv")
    works = {w.work_key: w for w in d.works}
    # Epistles XXV and XXIX, by Novatian, leave under rule A (3.1).
    removed = {"iv.iv.xxv", "iv.iv.xxix", "iv.iv.xxx"}
    for div, (sender, _) in cf._LETTER_SENDERS.items():
        pieces = [p for p in d.passages if p.work_key == div]
        assert bool(pieces) != (div in removed), div
        assert works[div].author == sender
    assert works["iv.iv.lxxiv"].author == "Firmilian of Caesarea"
    # Continuation pieces resolve to the letter too.
    assert len([p for p in d.passages if p.work_key == "iv.iv.lxxiv"]) > 1
    assert works["iv.iv.xxx"].author is None          # Novatian's: 3.1 removes it
    assert works["iv.iv.i"].author == "Cyprian"


def test_epitome_is_its_own_work(fathers):
    d = _doc(fathers, "third-fourth-century.xml#iii.ii")
    epitome = [p for p in d.passages if p.chapter_key.startswith("iii.ii.viii.")]
    assert epitome
    assert {p.work_key for p in epitome} == {"iii.ii.viii"}
    assert [w.title for w in d.works] == ["Epitome of the Divine Institutes"]
    assert all(p.chapter_label.startswith("Epitome · ") for p in epitome)
    assert all(p.reference.startswith("Epitome of the Divine Institutes, ") for p in epitome)
    assert not [p.reference for p in epitome if "The Divine Institutes" in p.reference]


def test_container_labels_name_their_work(fathers):
    d = _doc(fathers, "third-century-2.xml#iv.v")
    assert d.passages[0].chapter_label.startswith("On the Unity of the Church · ")
    letters = _doc(fathers, "third-century-2.xml#iv.iv")
    labels = {p.chapter_label for p in letters.passages if p.work_key == "iv.iv.lxxiv"}
    assert labels == {"Firmilian of Caesarea, to Cyprian · Epistle LXXIV"}
    assert {p.chapter_label for p in letters.passages if p.work_key == "iv.iv.i"} \
        == {"Epistle I"}


# --------------------------------------------------------------------------- 1.8b

_NPNF103 = "on-the-holy-trinity.xml"
_TREATISES = ["On the Holy Trinity", "The Enchiridion", "On the Catechising of the Uninstructed",
              "A Treatise on Faith and the Creed", "Concerning Faith of Things Not Seen",
              "On the Profit of Believing", "On the Creed", "On Continence",
              "On the Good of Marriage", "Of Holy Virginity", "On the Good of Widowhood",
              "On Lying", "Against Lying", "Of the Work of Monks", "On Patience",
              "On Care to Be Had for the Dead"]


def _npnf(fathers, *files):
    return [d for d in fathers if d.metadata["source_file"] in files]


def test_treatise_volumes_split_into_their_works(fathers):
    docs = _npnf(fathers, _NPNF103)
    assert [d.title for d in docs] == _TREATISES
    assert {d.author for d in docs} == {"Augustine"}
    by_title = {d.title: d.id for d in docs}
    # The two volumes' frozen IDs stay with the work holding most of each.
    assert by_title["On the Holy Trinity"] == "b270ebca-051e-5094-8370-758ad599d9ca"
    assert by_title["On Continence"] == "f39c025e-78a6-5737-a94f-7896c84fc857"
    reg = registry.current()
    for d in docs:
        assert reg.document_by_key[("church-fathers", d.metadata["source_key"])] == d.id


def test_no_duplicate_suffix_keys_in_npnf103(fathers):
    keys = [p.chapter_key for d in _npnf(fathers, _NPNF103) for p in d.passages]
    assert keys and not [k for k in keys if "--" in k]


def test_npnf_argument_paragraphs_dropped(fathers):
    docs = _npnf(fathers, "city-of-god.xml")
    assert {d.title for d in docs} == {"City of God", "On Christian Doctrine"}
    assert not [p.anchor for d in docs for p in d.passages
                if any(line.startswith("Argument") for line in p.content.split("\n\n"))]


def test_npnf_editorial_matter_gone(fathers):
    docs = _npnf(fathers, _NPNF103, "city-of-god.xml")
    texts = [(p.anchor, p.chapter_label, p.content) for d in docs for p in d.passages]
    for needle in ("Shedd", "Translator’s Preface", "Translated by", "Contents of Christian"):
        assert not [a for a, label, c in texts if needle in c or needle in label], needle
    # The books' own text was only title lines and the editors' summary.
    assert not [a for a, label, _ in texts if label.endswith("· Introduction")]
    assert not [a for a, _, c in texts if c.startswith("In which the unity and equality")]


def test_augustine_book_prefaces_kept(fathers):
    trinity = _doc(fathers, f"{_NPNF103}#iv.i")
    preface = next(p for p in trinity.passages if p.chapter_label == "Book II · Preface")
    assert preface.content.startswith("When men seek to know God")
    labels = {p.chapter_label for d in _npnf(fathers, "city-of-god.xml") for p in d.passages}
    assert {"Book V · Preface", "Book VI · Preface", "Book VII · Preface"} <= labels
    doctrine = _doc(fathers, "city-of-god.xml#v")
    assert [p.chapter_label for p in doctrine.passages[:2]] == [
        "Retractations II.4",
        "Preface: Showing that to teach rules for the interpretation of Scripture is not a "
        "superfluous task"]


def test_retractations_quotes_kept_and_labeled(fathers):
    docs = _npnf(fathers, _NPNF103, "city-of-god.xml")
    kept = [(d, p) for d in docs for p in d.passages
            if re.match(r"^Retractations [IV]+\.\d+$", p.chapter_label)]
    assert len(kept) >= 9
    assert {d.author for d, _ in kept} == {"Augustine"}
    assert all(p.metadata["from"] == "Retractations" for _, p in kept)
    lying = next(p for d, p in kept if d.title == "Against Lying")
    assert lying.chapter_label == "Retractations II.60"
    assert lying.content.startswith("Then also I wrote a Book against Lying")
    assert "From the Retractations" not in lying.content
    letter = next(p for p in _doc(fathers, f"{_NPNF103}#iv.i").passages
                  if p.chapter_label == "Letter to Aurelius")
    assert letter.content.startswith("To the most blessed Lord")


def test_editors_chapter_titles_move_to_labels(fathers):
    trinity = _doc(fathers, f"{_NPNF103}#iv.i")
    first = next(p for p in trinity.passages if p.chapter_key == "iv.i.iii.i")
    assert first.chapter_label.startswith("Book I · Chapter 1: This Work is Written Against")
    assert not first.content.startswith("Chapter")
    # City of God's chapter titles are the ancient capitula and stay in the text.
    city = _doc(fathers, "city-of-god.xml#iv")
    chapter = next(p for p in city.passages if p.chapter_key == "iv.ii.ii")
    assert chapter.content.startswith("Chapter 1.—")


def test_confessions_plain_callers_removed(fathers):
    confessions = _doc(fathers, "confessions.xml")
    p = next(p for p in confessions.passages if p.chapter_key == "viii.xi")
    assert "remains immutably. It is good" in p.content
    assert "my gooodness." in p.content
    assert not re.search(r"[a-z][.,]\d", p.content)


# ------------------------------------------------------------------ 1.8d: On the Incarnation

_INCARNATION = "cf235300-e37d-5a7a-a421-f50efff38355"


@pytest.fixture(scope="module")
def incarnation():
    # The rest of the volume is 5.6a's (`ingest.npnf204`).
    [doc] = [d for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf204.xml"))
             if d.id == _INCARNATION]
    return doc


def test_incarnation_is_robertson(incarnation):
    d = incarnation
    assert (d.id, d.author, d.title) == (_INCARNATION, "Athanasius",
                                         "On the Incarnation of the Word")
    assert d.metadata["source_key"] == "church-fathers/npnf204.xml#vii.ii"
    assert "Whereas in what precedes we have drawn out" in d.passages[0].content
    assert not [p.anchor for p in d.passages if "In our former book" in p.content]
    keys = list(dict.fromkeys(p.chapter_key for p in d.passages))
    assert len(keys) == 57
    assert [next(p.chapter_label for p in d.passages if p.chapter_key == k) for k in keys] \
        == [f"Section {n}" for n in range(1, 58)]
    assert d.passages[0].reference == "On the Incarnation of the Word, Section 1"


def test_incarnation_section_summaries_stripped(incarnation):
    assert not [p.anchor for p in incarnation.passages if p.content.startswith("Introductory")]
    # No section number or analytical heading is left, nor the title and rule over §1.
    assert not [p.anchor for p in incarnation.passages if "§" in p.content]
    assert not incarnation.passages[0].content.startswith("On the Incarnation")
    second = next(p for p in incarnation.passages if p.chapter_key == "vii.ii.ii")
    assert second.content.startswith("Of the making of the universe")


def test_incarnation_section_five_keeps_its_opening(incarnation):
    # §5 prints no analytical heading: its div title is Athanasius's own first sentence,
    # which stays; only "§5." goes.
    five = next(p for p in incarnation.passages if p.chapter_key == "vii.ii.v")
    assert five.content.startswith("For God has not only made us out of nothing; but He "
                                   "gave us freely")


def test_incarnation_removals_recorded():
    from ingest import editorial
    with editorial.recording() as log:
        build_documents(os.path.join(_SRC, "npnf204.xml"))
    removed = [r for key, _, edit in log if hasattr(edit, "removed")
               and key.endswith("#vii.ii") for r in edit.removed]
    summaries = [r for r in removed if r.kind == "section-summary"]
    assert len(summaries) == 56
    assert all(r.text.startswith("§") for r in summaries)
    # The work's title and rule line over §1, and §5's number.
    headings = [r.text for r in removed if r.kind == "heading"]
    assert len(headings) == 3 and "§5." in headings
    assert "On the Incarnation of the Word." in headings


def test_volume_scope_matches_the_adapter():
    files = set(cf.VOLUME_WORKS) | set(cf.NPNF_WORKS)
    assert source_text.VOLUME_SCOPE == {
        f: (*cf.VOLUME_WORKS.get(f, ()), *(w.div for w in cf.NPNF_WORKS.get(f, ())))
        for f in files} | {f: (div,) for f, div in cf.REPLACING_WORKS} | {
        # 5.6a part 2: NPNF2-11's works are read from more source divs than they are works
        # (the Institutes' preface, the Conferences' second and third parts).
        npnf211.FILE: npnf211.SOURCE_DIVS,
        # NPNF2-03: Theodoret's letters are read from the letter divs before the Ephesus
        # dossier, not from the letters' div (`npnf203.THEODORET_SOURCE_DIVS`).
        "npnf203.xml": (*(w.div for w in cf.NPNF_WORKS["npnf203.xml"]
                          if not w.div.startswith("iv.")),
                        *npnf203.THEODORET_SOURCE_DIVS),
        # ANF IX: 1 Clement's text and the two works it adds, read from their text divs (the
        # editors' title pages and introductions, and Aristides's Greek, are not read).
        "anf09.xml": ("xii.iv", "xiii.iv", "xiv.iii"),
        # 5.6b: Webb's Devotions are read only where the adapter reads them.
        "../theologians/anselm-devotions.xml": theologians.DEVOTIONS_SCOPE,
        # 5.6b: Tauler's 1498 sermons are read only where the adapter reads them.
        "../theologians/tauler-inner_way.xml": theologians.TAULER_SCOPE,
        # 5.6b: the Cell of Self-Knowledge is read only where the adapter reads it.
        "../theologians/gardner-cell.xml": theologians.CELL_SCOPE}


def test_npnf204_coverage_reads_only_its_works():
    units = source_text.thml_units(os.path.join(_SRC, "npnf204.xml"))
    scope = source_text.VOLUME_SCOPE["npnf204.xml"]
    assert units and all(any(u.unit_id == d or u.unit_id.startswith(d + ".") for d in scope)
                         for u in units if u.unit_id)
    # Robertson's prolegomena and introductions are not read.
    intros = ("v", "vi.i", "xiii.i", "xvi.i", "xxv.iii.i")
    assert not [u for u in units if any(u.unit_id == i or (u.unit_id or "").startswith(i + ".")
                                        for i in intros)]


# ------------------------------------------------------------------ 5.6a: NPNF2-04

@pytest.fixture(scope="module")
def athanasius():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf204.xml"))}


def test_npnf204_builds_athanasius_works(athanasius):
    assert len(athanasius) == 23       # On the Incarnation (1.8d) and 22 of 5.6a's
    assert athanasius["xxi.ii"].title == "Four Discourses Against the Arians"
    assert [w.title for w in athanasius["xxi.ii"].works if w.title.startswith("Discourse")] \
        == ["Discourse I", "Discourse II", "Discourse III", "Discourse IV"]
    iv = next(w for w in athanasius["xxi.ii"].works if w.title == "Discourse IV")
    assert iv.author == "Pseudo-Athanasius"
    assert athanasius["x.ii"].author == "Pseudo-Athanasius"
    assert {athanasius[k].author for k in ("xxv.ii.ii", "xxv.iii.ii")} == {"Anonymous"}


def test_npnf204_sections_are_labelled_by_number(athanasius):
    labels = list(dict.fromkeys(p.chapter_label for p in athanasius["vi.ii"].passages))
    assert labels == [f"Section {n}" for n in range(1, 48)]
    # Defence of His Flight prints "6." over section 16.
    flight = list(dict.fromkeys(p.chapter_label for p in athanasius["xix.ii"].passages))
    assert flight == [f"Section {n}" for n in range(1, 28)]
    # The Defence of Dionysius numbers its sections only in Robertson's summaries.
    dionysius = list(dict.fromkeys(p.chapter_label for p in athanasius["xv.ii"].passages))
    assert dionysius[:3] == ["Section 1", "Section 2", "Section 3"]
    # The Circular opens sections 3 and 6 with no summary, the number in the paragraph.
    circular = list(dict.fromkeys(p.chapter_label for p in athanasius["xvii.ii"].passages))
    assert circular == [f"Section {n}" for n in range(1, 24)]


def test_npnf204_editors_matter_is_cut(athanasius):
    text = "\n".join(p.content for d in athanasius.values() for p in d.passages)
    assert "§1. Introduction:—The purpose of the book" not in text
    assert "16. Secession of the Easterns at Sardica." not in text
    assert "Chapter VI.—Authorities in Support of the Council" not in text
    assert "The ‘list of Sirmian confessions’ published by Newman" not in text
    assert "For the translation of the text I am indebted" not in text
    # The captions over Ariminum's letter and decree go to the labels.
    assert "Copy of an Epistle from the Council to Constantius" not in text
    synods = list(dict.fromkeys(p.chapter_label for p in athanasius["xxii.ii"].passages))
    assert "Section 10 · Letter of the Council of Ariminum to Constantius" in synods


def test_npnf204_quoted_documents_are_credited(athanasius):
    defence = athanasius["xiii.ii"]
    julius = next(w for w in defence.works if w.title == "The Letter of Julius")
    assert julius.author == "Julius I"
    passage = next(p for p in defence.passages if p.work_key == julius.work_key)
    assert passage.content.startswith("Julius to his dearly beloved brethren")
    # Athanasius's line after it is his own chapter, kept however short.
    after = next(p for p in defence.passages if p.anchor == "xiii.ii.i.ii/part-p84")
    assert after.content.startswith("36. Thus wrote the Council of Rome") and after.work_key is None
    synods = athanasius["xxii.ii"]
    thalia = next(w for w in synods.works if w.work_key == "xxii.ii.ii/part-p5")
    assert thalia.author == "Arius"
    # The Historia Acephala's quoted exposition, condemned by the chronicle.
    chronicle = athanasius["xxv.ii.ii"]
    exposition = next(w for w in chronicle.works if w.work_key == "xxv.ii.ii/part-p51")
    assert exposition.author == "Patricius and Aetius"


def test_npnf204_origen_is_cut_from_de_decretis(athanasius):
    text = " ".join(p.content for p in athanasius["xiv.ii"].passages)
    assert "If there be an Image of the Invisible God" not in text
    assert "And again elsewhere he says" not in text
    assert "See, we are proving that this view" in text


def test_npnf204_letters_carry_their_numbers(athanasius):
    festal = list(dict.fromkeys(p.chapter_label for p in athanasius["xxv.iii.iii"].passages))
    assert festal[0] == "Letter I · For 329"
    assert "Letter XXIX · Third fragment" in festal
    # A letter's fragments are one work.
    assert [w.title for w in athanasius["xxv.iii.iii"].works].count("Letter XXIX") == 1
    letters = athanasius["xxv.iii.iv"]
    jovian = next(w for w in letters.works if w.author == "Jovian")
    assert jovian.title == "Letter of the Emperor Jovian to Athanasius"
    own = next(p for p in letters.passages if p.anchor == "xxv.iii.iv.xi/part-p5")
    assert own.chapter_label == "Letter LVI · To the Emperor Jovian"


def test_npnf204_left_out_works_are_not_built(fathers):
    titles = {d.title for d in fathers}
    assert "Letter of Eusebius of Caesarea to the People of His Diocese" not in titles
    assert "Deposition of Arius" not in titles
    letters = next(d for d in fathers if d.title == "Letters of Athanasius")
    assert not [p for p in letters.passages if "Lucifer" in p.chapter_label]


def test_npnf204_rejected_documents_are_the_ranges(athanasius):
    """Each quoted document Athanasius refutes (`npnf204.Doc.rejected`) is one range of
    `registry/rejected_voice_ranges.json`, under the same label, and no other range names
    the volume's documents."""
    from ingest import npnf204
    from registry import rejected_voice as rv
    ids = {d.id for d in athanasius.values()}
    ranges = {(r.first_anchor, r.label) for r in rv.load_ranges() if r.document_id in ids}
    assert ranges == {(chapter, doc.rejected) for chapter, doc in npnf204.PARTS.items()
                      if doc.rejected}


def test_npnf204_quoted_documents_keep_their_own_dates(athanasius):
    defence = athanasius["xiii.ii"]
    jerusalem = next(w for w in defence.works if w.title == "Letter of the Council of "
                                                         "Jerusalem (335)")
    assert jerusalem.date_display == "335"
    synods = athanasius["xxii.ii"]
    assert next(w for w in synods.works if w.title == "Creed of Constantinople").year == 360


def test_npnf204_references_are_unique(athanasius):
    for d in athanasius.values():
        refs = [p.reference for p in d.passages]
        assert len(refs) == len(set(refs)), d.title


# --------------------------------------------------------------------------- 3.1

def test_rule_removals_emit_none_of_the_removed_units(fathers):
    """Building with the registry emits no work rules A to C remove (3.1): no removed
    document, and no passage an open `passage` entry retires."""
    reg = registry.current()
    removed = registry.removed_document_ids(reg)
    retired = {e["passage_id"] for e in registry.open_removals(reg) if e["scope"] == "passage"}
    assert not [d.title for d in fathers if d.id in removed]
    assert not [(d.title, p.anchor) for d in fathers for p in d.passages
                if registry.resolve_passage_id(d.id, p.anchor, reg) in retired]
    authors = {d.author for d in fathers}
    assert not authors & {"Origen", "Novatian", "Tatian", "Arnobius",
                          "Alexander of Lycopolis"}
    # Of the Apostolic Constitutions, only Book VIII's canons stay (rule D).
    assert [d.id[:8] for d in fathers
            if d.author == "Constitutions of the Holy Apostles"] == ["10d8d7c6"]
    assert {"To His Wife", "On the Apparel of Women"} <= {
        d.title for d in fathers if d.author == "Tertullian"}


def test_book_viii_emits_only_its_canons(fathers):
    d = next(d for d in fathers if d.id.startswith("10d8d7c6"))
    assert {p.chapter_key for p in d.passages} == {"ix.ix.vi"}
    # 3.2 makes the canons a work of their own, "The Apostolic Canons", labelled "Canons".
    assert d.passages[0].chapter_label == "Canons"
    assert {p.work_key for p in d.passages} == {"ix.ix.vi"}
    assert [w.title for w in d.works] == ["The Apostolic Canons"]
    assert len(d.passages) == 6 and [p.position for p in d.passages] == list(range(6))


def test_treatises_attributed_to_cyprian_keep_ii_and_iv(fathers):
    d = _doc(fathers, "third-century-2.xml#iv.vii")
    assert [k for k in dict.fromkeys(p.work_key for p in d.passages)] == \
        ["iv.vii.iii", "iv.vii.v"]


def test_no_novatian_passage_is_built(fathers):
    """3.1's acceptance check: no passage is credited to Novatian or sits in a work by him,
    Epistles XXV, XXIX and XXX included."""
    assert not [d.title for d in fathers if "Novatian" == d.author]
    letters = _doc(fathers, "third-century-2.xml#iv.iv")
    assert not [p.anchor for p in letters.passages
                if p.work_key in ("iv.iv.xxv", "iv.iv.xxix", "iv.iv.xxx")]
    assert [p for p in letters.passages if p.work_key == "iv.iv.lxxiv"]   # Firmilian stays


def test_hippolytus_keeps_his_datable_works(fathers):
    d = _doc(fathers, "third-century-2.xml#iii.iv")
    assert [k for k in dict.fromkeys(p.work_key for p in d.passages)] == \
        ["iii.iv.i.x", "iii.iv.ii.i"]
    assert not [x for x in fathers if x.title == "The Refutation of All Heresies"]


# ------------------------------------------------------------------ 5.6a: Basil (NPNF2-08)

_BASIL = {"npnf208.xml#vii": ("On the Holy Spirit", 30),
          "npnf208.xml#viii": ("The Hexaemeron", 9),
          "npnf208.xml#ix": ("Letters", None)}


@pytest.fixture(scope="module")
def basil():
    return {d.metadata["source_key"].split("/", 1)[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf208.xml"))}


def test_basil_volume_builds_its_three_works(basil):
    assert set(basil) == set(_BASIL)
    for key, (title, chapters) in _BASIL.items():
        d = basil[key]
        assert (d.title, d.author) == (title, "Basil")
        if chapters:
            assert len({p.chapter_key for p in d.passages}) == chapters


def test_basil_head_lines_go_to_the_label(basil):
    for d in basil.values():
        for p in d.passages:
            for para in p.content.split("\n\n"):
                assert not cf._NPNF_NUMBER.match(para), (p.anchor, para)
                assert not cf._CANONICA.match(para), (p.anchor, para)
    sp = basil["npnf208.xml#vii"]
    # The div's title attribute is garbled here; the label reads the printed line.
    label = next(p.chapter_label for p in sp.passages if p.chapter_key == "vii.vi")
    assert label.startswith("Chapter V. That “through whom” is said also")
    letters = basil["npnf208.xml#ix"]
    first = next(p for p in letters.passages if p.chapter_key == "ix.clxxxix")
    assert first.chapter_label == "Letter CLXXXVIII · To Amphilochius, concerning the Canons"
    assert first.content.startswith("“Even a fool,”")


def test_basil_summaries_and_notes_are_not_built(basil):
    built = {p.chapter_key for p in basil["npnf208.xml#ix"].passages}
    skipped = next(w for w in cf.NPNF_WORKS["npnf208.xml"] if w.letters).skip
    assert not built & skipped
    for p in basil["npnf208.xml#ix"].passages:
        assert not any(para.startswith("[") and para.endswith("]") and len(para) < 200
                       for para in p.content.split("\n\n")), p.anchor


def test_basil_letter_197_second_section_is_its_own_work(basil):
    letters = basil["npnf208.xml#ix"]
    part = [p for p in letters.passages if p.chapter_key == "ix.cxcviii/2"]
    assert part and part[0].content.startswith("2. By your earnestness")
    assert all(p.work_key == "ix.cxcviii/2" for p in part)
    head = [p for p in letters.passages if p.chapter_key == "ix.cxcviii"]
    assert head and not any("Dionysius" in p.content for p in head)
    assert {w.work_key for w in letters.works} >= {"ix.cxcviii", "ix.cxcviii/2"}


def test_basil_letter_125_loses_only_its_greek_creed(basil):
    text = "\n\n".join(p.content for p in basil["npnf208.xml#ix"].passages
                      if p.chapter_key == "ix.cxxvi")
    assert "πιστεύομεν" not in text
    assert text.startswith("1. Both men") and "3. Here then all points" in text


def test_basil_editor_brackets(basil):
    text = "\n".join(p.content for d in basil.values() for p in d.passages)
    assert "A.V." not in text and "[lxx" not in text
    assert "[the Spirit]" in text                       # supplied by the translator
    letter_2 = next(p.content for p in basil["npnf208.xml#ix"].passages
                    if p.chapter_key == "ix.iii")
    assert "[I recognised your letter" in letter_2      # Newman's bracketed passages


def test_basil_rule_a_letters_are_not_built(fathers):
    from scripts.npnf_registry import EXCLUDED
    letters = _doc(fathers, "npnf208.xml#ix")
    built = {p.chapter_key.split("/")[0] for p in letters.passages}
    assert not built & set(EXCLUDED["npnf208.xml"])
    assert {"ix.ii", "ix.iii", "ix.ccclv"} <= built     # Letters 1, 2; 360 under rule D
    # Letter 8 stays, labelled Evagrius's (Carter, 24 Nov 2026); Letter 167 is Gregory of
    # Nazianzus's Letter 66, kept in his own letters only.
    assert "ix.ix" in built and "ix.clxviii" not in built
    # Basil is a Doctor: limit 2 keeps his own letters to Libanius; Libanius's leave.
    assert "ix.cccxxx" in built and "ix.cccxxxi" not in built
    # The reader lists only the letters the document holds.
    assert {w.work_key for w in letters.works} == {p.work_key for p in letters.passages}


def test_basil_letter_8_is_credited_to_evagrius_and_its_ids_are_retired():
    import json
    from scripts.npnf_registry import RETIRED_IDS
    reg = registry.current()
    assert not {e["id"] for e in reg.removals} & RETIRED_IDS
    entry = next(w for w in json.load(open(os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "registry", "works.json")))
        if w["work_id"] == "church-fathers/npnf208/ix")
    work = next(x for x in entry["works"] if x["work_key"] == "ix.ix")
    assert work["author"] == "Evagrius Ponticus"
    assert "Second Council of Nicaea" in work["attribution_note"]


def test_basil_letters_348_and_342_are_gregory_of_nyssas_and_347_stays_out():
    # Silvas (2007): Letters 348 and 342 are Gregory of Nyssa's Letters 27 and 28 (in part),
    # 347 the sophist Stagirius's (Carter, 7 Dec 2026).
    import json
    from scripts.npnf_registry import EXCLUDED
    entry = next(w for w in json.load(open(os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "registry", "works.json")))
        if w["work_id"] == "church-fathers/npnf208/ix")
    authors = {x["work_key"]: x["author"] for x in entry["works"]}
    assert authors["ix.cccxliii"] == "Gregory of Nyssa"            # Letter 348
    assert authors["ix.cccxxxvii"] == "Gregory of Nyssa"           # Letter 342
    assert "Stagirius" in EXCLUDED["npnf208.xml"]["ix.cccxlii"][1]     # Letter 347, left out


def test_basil_letter_from_antipater_is_credited_to_him(basil):
    work = next(w for w in basil["npnf208.xml#ix"].works if w.work_key == "ix.clxxxviii")
    assert work.author == "Antipater"


def test_basil_newman_letters_name_both_translators(fathers):
    import card_notes
    letters = _doc(fathers, "npnf208.xml#ix")
    done = card_notes.apply(letters, {"card_translator": "Translated by Blomfield Jackson (1895)"})
    by_anchor = {p.anchor: (p.metadata or {}).get("translator") for p in done.passages}
    assert by_anchor["ix.xv"] == card_notes.NEWMAN_AND_JACKSON       # Letter 14
    assert by_anchor["ix.iii/from-p17"] == card_notes.NEWMAN_AND_JACKSON
    assert by_anchor["ix.iii/from-p25"] is None      # Letter 2 after Newman's version ends
    assert by_anchor["ix.iv"] is None                                # Letter 3: Jackson's
    assert {k for doc, k in card_notes.PASSAGE_TRANSLATORS if doc == letters.id} \
        <= set(by_anchor)


def test_athanasius_atkinson_letters_name_their_translator(fathers):
    import card_notes
    letters = _doc(fathers, "npnf204.xml#xxv.iii.iv")
    done = card_notes.apply(letters, {"card_translator": "Translated by Archibald Robertson "
                                                         "(1892)"})
    by_anchor = {p.anchor: (p.metadata or {}).get("translator") for p in done.passages}
    assert by_anchor["xxv.iii.iv.vii"] == card_notes.ATKINSON      # Letter LII
    assert by_anchor["xxv.iii.iv.ix"] == card_notes.ATKINSON       # Letter LIV
    assert by_anchor["xxv.iii.iv.xiv"] is None                     # Letter LIX: Robertson's
    assert {k for doc, k in card_notes.PASSAGE_TRANSLATORS if doc == letters.id} \
        <= set(by_anchor)

def test_npnf213_nativity_names_each_hymns_translator(leo_gregory):
    import card_notes
    nativity = leo_gregory[("npnf213.xml", "iii.v")]
    done = card_notes.apply(nativity, {"card_translator": "Translated by J. B. Morris (1847; "
                                                          "Hymns I to XIII) and A. Edward "
                                                          "Johnston (XIV to XIX), revised by "
                                                          "John Gwynn (1898)"})
    by_anchor = {p.anchor: (p.metadata or {}).get("translator") for p in done.passages}
    johnston = {f"iii.v.{n}" for n in ("xv", "xvi", "xvii", "xviii", "xix", "xx")}
    for anchor, translator in by_anchor.items():
        name = "Johnston" if anchor.split("/")[0] in johnston else "Morris"
        assert name in translator, anchor


def test_npnf_registry_lifting_an_exclusion_restores_the_letter(monkeypatch):
    from scripts import npnf_registry
    npnf_registry_excluded = npnf_registry.EXCLUDED
    excluded = {f: dict(divs) for f, divs in npnf_registry.EXCLUDED.items()}
    del excluded["npnf208.xml"]["ix.xl"]
    monkeypatch.setattr(npnf_registry, "EXCLUDED", excluded)
    staged, _, _, problems = npnf_registry.plan(registry.current(), "2026-11-24")
    assert problems == []
    # A second run keeps the closed record.
    staged, _, _, problems = npnf_registry.plan(staged, "2026-11-25")
    assert problems == []
    closed = [e for e in staged.removals if e.get("closed_by") == "5.6a"]
    assert {e["anchor"].split("/")[0] for e in closed} == {"ix.xl"}
    ids = {e["passage_id"] for e in closed}
    assert {r["status"] for r in staged.passages if r["passage_id"] in ids} == {"active"}
    # Excluded again: a new entry under a new ID, and the closed one kept as it was.
    monkeypatch.setattr(npnf_registry, "EXCLUDED", npnf_registry_excluded)
    again, _, _, problems = npnf_registry.plan(staged, "2026-11-26")
    assert problems == []
    assert {e["id"] for e in again.removals if e.get("closed_by")} >= {e["id"] for e in closed}
    reopened = [e for e in again.removals if e["passage_id"] in ids and not e.get("closed_by")]
    assert reopened and not {e["id"] for e in reopened} & {e["id"] for e in closed}


def test_basil_rule_a_removals_cover_every_excluded_passage(basil):
    from scripts.npnf_registry import EXCLUDED
    letters = basil["npnf208.xml#ix"]
    reg = registry.current()
    entries = {e["passage_id"]: e for e in reg.removals
               if e["document_id"] == letters.id and e["scope"] == "passage"}
    for p in letters.passages:
        if p.chapter_key.split("/")[0] in EXCLUDED["npnf208.xml"]:
            pid = reg.row_by_anchor[(letters.id, p.anchor)]["passage_id"]
            assert entries[pid]["reason"] == EXCLUDED["npnf208.xml"][
                p.chapter_key.split("/")[0]][0], p.anchor
            # Basil's block, or NPNF2-05's for Letters 16 and 189 (Carter, 7 Dec 2026).
            assert 11501 <= int(entries[pid]["id"].split("-")[1]) <= 11999 or \
                20401 <= int(entries[pid]["id"].split("-")[1]) <= 20799


def test_basil_letter_labels_name_built_letters(basil):
    from attributions import BASIL_LETTER_LABELS
    keys = {w.work_key for w in basil["npnf208.xml#ix"].works}
    assert set(BASIL_LETTER_LABELS) <= keys


def test_basil_judgments_quote_their_notes():
    from ingest.common import _strip_tags
    from scripts.npnf_registry import JUDGMENTS
    from xml.etree.ElementTree import tostring
    def flat(t):
        return " ".join(t.replace("’", "'").replace("“", '"').replace("”", '"').split())

    for work_id, rows in JUDGMENTS.items():
        file = work_id.split("/")[1] + ".xml"            # church-fathers/npnf208/ix
        root = cf._read_root(os.path.join(_SRC, file))
        divs = {e.get("id"): e for e in root.iter() if e.get("id")}
        for element, quote, _, _ in rows:
            assert flat(quote) in flat(_strip_tags(tostring(divs[element], encoding="unicode")))


# ------------------------------------------------------------------ 5.6a: NPNF2-07

@pytest.fixture(scope="module")
def npnf207():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf207.xml"))}


def test_npnf207_builds_cyril_and_gregorys_works(npnf207):
    assert {k: (d.title, d.author) for k, d in npnf207.items()} == {
        "ii": ("Catechetical Lectures", "Cyril of Jerusalem"),
        "iii": ("Select Orations", "Gregory of Nazianzus"),
        "iv": ("Select Letters", "Gregory of Nazianzus")}
    assert len({p.chapter_key for p in npnf207["ii"].passages}) == 24
    assert len({p.chapter_key for p in npnf207["iii"].passages}) == 24
    assert [w.title for w in npnf207["ii"].works] == [
        "Lectures to the Candidates for Baptism", "Mystagogical Lectures"]


def test_cyril_reading_is_an_epigraph_and_his_headings_are_marked(npnf207):
    cyril = npnf207["ii"]
    first = next(p for p in cyril.passages if p.chapter_key == "ii.vi")
    assert first.chapter_label.startswith("Lecture II. On Repentance")
    marks = first.metadata["headings"]
    assert [m["role"] for m in marks[:2]] == ["epigraph", "epigraph"]
    assert first.content.startswith("Ezekiel xviii. 20–23")
    inner = [(m, p) for p in cyril.passages if p.chapter_key == "ii.viii"
             for m in (p.metadata or {}).get("headings", []) if m["role"] == "heading"]
    assert len(inner) == 16 and all(m["level"] == 2 for m, _ in inner)
    assert any(p.content[m["at"]:m["end"]] == "I. Of God." for m, p in inner)


def test_npnf207_editors_matter_is_cut(npnf207):
    text = "\n".join(p.content for d in npnf207.values() for p in d.passages)
    for editor in ("It is generally agreed that this oration",      # Oration II's intro
                   "Appendix to Lecture IX",                           # Gifford's variants
                   "The Oration is thus analysed by Abbe Benoît",
                   "(Perhaps about a.d. 357 or 358",                   # a letter's dating
                   "(We insert here the three letters",
                   "Division III.", "Gregory Nazianzen.\n"):
        assert editor not in text, editor
    assert "(To the Reader.)" in text          # the manuscripts' note, kept


def test_gregory_letters_are_numbered_works(npnf207):
    letters = npnf207["iv"]
    titles = {w.work_key: w.title for w in letters.works}
    assert titles["iv.ii.iii"] == "Letter CI"
    assert titles["iv.iv.ii.i"] == "Letter XI"          # printed "Ep. I."
    assert len(set(titles.values())) == len(titles)
    text = "\n".join(p.content for p in letters.passages)
    assert "Od. viii. 492" not in text
    label = next(p.chapter_label for p in letters.passages if p.chapter_key == "iv.iii.ii")
    assert label == "Letter II · To Basil"
    # The editor's pointers to letters printed above are not built.
    assert not {"iv.iv.iii.i", "iv.iv.vi.vi", "iv.iv.ix.iv"} & {
        p.chapter_key for p in letters.passages}


def test_mystagogical_lectures_do_not_take_the_lectures_date():
    import json
    entry = next(w for w in json.load(open(os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "registry", "works.json")))
        if w["work_id"] == "church-fathers/npnf207/ii")
    assert entry["date_display"] == "347 or 348"
    work = next(x for x in entry["works"] if x["work_key"] == "ii.xxiii")
    assert work["date_display"] == "date disputed" and work["certainty"] == "disputed"


# ------------------------------------------------------------------ 5.6a: NPNF1-09

@pytest.fixture(scope="module")
def npnf109():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf109.xml"))}


def test_npnf109_builds_chrysostoms_works(npnf109):
    assert len(npnf109) == 16
    assert npnf109["iv"].title == "Treatise Concerning the Christian Priesthood"
    assert {d.author for d in npnf109.values()} == {"John Chrysostom"}
    labels = list(dict.fromkeys(p.chapter_label for p in npnf109["iv"].passages))
    assert labels == [f"Book {n}" for n in ("I", "II", "III", "IV", "V", "VI")]
    # The letters to Olympias, four printed "To Olympias", are told apart by their place.
    assert [w.title for w in npnf109["xvii"].works] == [f"Letter {n}" for n in range(1, 7)]
    # Innocent I's two letters are his.
    assert [w.author for w in npnf109["xviii"].works] == [
        "John Chrysostom", "John Chrysostom", "Innocent I", "Innocent I"]


def test_chrysostom_editors_matter_is_cut(npnf109):
    text = "\n".join(p.content for d in npnf109.values() for p in d.passages)
    for editor in ("This Homily is intended to shew that the fear of Magistrates",  # an argument
                   "The Argument.", "The following letter is added as a specimen",
                   "treatise on the priesthood.", "————"):
        assert editor not in text, editor
    # The salutations stay, those printed in the head style too, in their case.
    assert "I John, Bishop, send greeting in the Lord." in text
    assert "To Innocent, bishop of Rome, greeting in the Lord.\n\nOur body it is true" in text
    assert "To the beloved brother John, Innocent." in text


def test_npnf110_builds_the_homilies_on_matthew():
    [doc] = build_cache.cached(build_documents, os.path.join(_SRC, "npnf110.xml"))
    assert doc.title == "Homilies on the Gospel of Saint Matthew"
    labels = list(dict.fromkeys(p.chapter_label for p in doc.passages))
    # The printed numbers, not CCEL's div numbering, which skips the four homilies its
    # transcription lacks; they come from the scan, in their places (`ingest.npnf110`).
    assert labels[:2] == ["Homily I", "Homily II · Matt. I. 1"]
    assert "Homily LV · Matt. XVI. 24" in labels and len(labels) == 90
    numbers = [label.split(" · ")[0] for label in labels]
    assert numbers[51:56] == ["Homily LII", "Homily LIII", "Homily LIV", "Homily LV",
                              "Homily LVI"]
    assert numbers[56:60] == ["Homily LVII", "Homily LVIII", "Homily LIX", "Homily LX"]
    assert numbers[77:80] == ["Homily LXXVIII", "Homily LXXIX", "Homily LXXX"]
    assert [w.title for w in doc.works] == [n.split(" · ")[0] for n in numbers]
    # The space a footnote stood in for, which CCEL's transcription dropped, is back.
    text = "\n".join(p.content for p in doc.passages)
    assert "to require the aid of the written Word" in text and "requirethe" not in text
    assert "and gave it to the disciples" in text
    assert "God hath made manifest, both by His words" in text      # after punctuation
    assert "redemption,” and adoption" in text                       # after a quotation
    assert "Homily LXXIV · Matt. XXIII. 29, 30" in labels         # no reference line printed
    # The Gospel text each homily expounds stays, marked as its epigraph.
    second = next(p for p in doc.passages if p.chapter_key == "iii.v")
    [mark] = second.metadata["headings"]
    assert mark["role"] == "epigraph"
    assert second.content[mark["at"]:mark["end"]].startswith("“The book of the generation")


def test_npnf111_builds_the_homilies_on_acts_and_romans():
    acts, romans = build_cache.cached(build_documents, os.path.join(_SRC, "npnf111.xml"))
    assert (acts.title, len(acts.works)) == ("Homilies on the Acts of the Apostles", 55)
    assert (romans.title, len(romans.works)) == ("Homilies on the Epistle to the Romans", 33)
    labels = list(dict.fromkeys(p.chapter_label for p in romans.passages))
    # Chrysostom's opening homily comes first; Homily XVIII prints its reference first.
    assert labels[:2] == ["The Argument", "Homily I · Rom. I. 1, 2"]
    assert "Homily XVIII · Rom. X. 14, 15" in labels
    assert romans.passages[0].content.startswith("As I keep hearing the Epistles of the")
    # The editors' notes in parentheses go; the translators' glosses stay.
    text = "\n".join(p.content for d in (acts, romans) for p in d.passages)
    assert "Edd." not in text and "E.V." not in text and "supra, p." not in text
    assert "(i.e. of Baptism)" in text and "(Gr. lawlessly)" in text
    # A note that begins with a gloss or a reference keeps it.
    assert "(i.e. sacraments):" in text and "(Gr. Nature)" in text
    assert "(Luke xxii. 32)" in text and "best texts" not in text
    import unicodedata
    flat = unicodedata.normalize("NFC", text)
    assert unicodedata.normalize("NFC", "(or absurd show, κωμῳδίας)") in flat
    assert "(Terah)" in text and "See Hom. iii." not in text and "Hom. in Eph." not in text
    assert "pp. 420" not in text and len(acts.passages) == 423
    # The editor's order letters and recapitulation labels go from the Acts homilies; a
    # label's reference stays.
    assert not re.search(r"\((?:[a-p]|Recapitulation[^()]*)\)", text)
    assert "(v. 4–6.)" in text and "(vii. 54; viii. 2.)" in text
    # A cross-reference keeps its reference without "see"; a citation of another writer goes.
    assert "(1 Tim. iii. 2–9; Tit. i. 7–9)" in text and "Hilary" not in text
    assert "Joseph. B. J." not in text and "Arist. Rhet." not in text
    # A Greek gloss stays when its manuscript count goes.
    for kept in ("(ἄλλοι) in the teaching", "passed upon (διἥλθεν) all men",
                 "spiritual Ruler (ίερέως); for"):
        assert unicodedata.normalize("NFC", kept) in flat, kept
    assert "mss." not in text


def test_npnf111_refuses_a_listed_note_in_the_wrong_paragraph(monkeypatch):
    import ingest.church_fathers as cf
    listed = dict(cf._LISTED_NOTES)
    # A note printed in another paragraph, listed under one the build never reads it in.
    listed[("npnf111.xml", "vi.v-p9999")] = [(" (Hor. Sat. II. vii. 58–67)", "")]
    monkeypatch.setattr(cf, "_LISTED_NOTES", listed)
    with pytest.raises(ValueError, match="never met"):
        build_documents(os.path.join(_SRC, "npnf111.xml"))


def test_npnf112_builds_the_homilies_on_corinthians():
    first, second = build_cache.cached(build_documents, os.path.join(_SRC, "npnf112.xml"))
    assert (first.title, len(first.works)) == (
        "Homilies on the First Epistle to the Corinthians", 45)
    assert (second.title, len(second.works)) == (
        "Homilies on the Second Epistle to the Corinthians", 30)
    labels = list(dict.fromkeys(p.chapter_label for p in first.passages))
    # Chrysostom's "Argument" opens First Corinthians, though its title is an editor's kind.
    assert labels[:2] == ["Argument", "Homily I · 1 Cor. i. 1–3"]
    assert first.passages[0].content.startswith("1. As Corinth is now the first city")
    import unicodedata
    text = "\n".join(p.content for d in (first, second) for p in d.passages)
    # The Benedictine section numbers print as in the other volumes; the editors' notes go,
    # the translators' Greek and the Scripture references stay.
    assert not re.search(r"\[\d+\.?\]", text)
    for editor in ("Savil", "Bened", "rec. text", "Hooker", "Reg. ms", "conj."):
        assert editor not in text, editor
    assert "(Ps. li. 17. " in text and "(Ephes. iii. 8.)" in text
    for kept in ("(Acts xii. 25. τὴν διακονίαν)", "(εἶδον δτι)", "(ἰσχὺσαι)",
                 "(Dan. iii. 28. LXX. ἐκ τῆς καμίνου)", "(Ephes. iv. 17; Col. iii. 6, 7.)",
                 "(John xiv. 21.)", "(ch. iii. 1, 2).", "(1 Thess. iv. 4, 5, τὰ λοιπὰ)",
                 "(Exod. xix. 10, 20. διαμαρτύραι)"):
        assert unicodedata.normalize("NFC", kept) in unicodedata.normalize("NFC", text), kept
    assert "rec. text" not in text and "(Ps. cii. 25.)" in text and "in substance.)" not in text
    assert unicodedata.normalize("NFC", "ἰασάμην") not in unicodedata.normalize("NFC", text)
    # A note that opens with a Scripture reference keeps it; a supplied word in a gloss stays.
    assert "In this city (Acts xix. 16.) also" in text and "(1 Kings xxii. 23.)" in text
    assert "lapse of memory" not in text and "Achan" not in text and "Hom. 49." not in text
    assert unicodedata.normalize("NFC", "(καὶ τὸ [τοῦ])") in unicodedata.normalize("NFC", text)


def test_npnf113_builds_galatians_to_philemon():
    docs = build_cache.cached(build_documents, os.path.join(_SRC, "npnf113.xml"))
    assert [(d.title, len(d.works)) for d in docs] == [
        ("Commentary on the Epistle to the Galatians", 6),
        ("Homilies on the Epistle to the Ephesians", 25),
        ("Homilies on the Epistle to the Philippians", 16),
        ("Homilies on the Epistle to the Colossians", 12),
        ("Homilies on the First Epistle to the Thessalonians", 11),
        ("Homilies on the Second Epistle to the Thessalonians", 5),
        ("Homilies on the First Epistle to Timothy", 19),
        ("Homilies on the Second Epistle to Timothy", 10),
        ("Homilies on the Epistle to Titus", 6),
        ("Homilies on the Epistle to Philemon", 4)]
    labels = {d.title: list(dict.fromkeys(p.chapter_label for p in d.passages)) for d in docs}
    # The commentary's chapters; Chrysostom's own arguments and introductory discourse.
    assert labels["Commentary on the Epistle to the Galatians"][0] == "Chapter I · Verse 1–3"
    assert labels["Homilies on the Epistle to the Philippians"][0] == "Introductory Discourse"
    assert labels["Homilies on the Epistle to Philemon"][0] == "Argument"
    assert labels["Homilies on the Second Epistle to the Thessalonians"][0] == "Homily I · Argument"
    # Galatians VI opens with the verse it expounds, marked as its epigraph.
    vi = next(p for p in docs[0].passages if p.chapter_key == "iii.iii.vi")
    assert vi.content.startswith("“Brethren, even if a man be overtaken")
    assert vi.metadata["headings"][0]["role"] == "epigraph"
    text = "\n".join(p.content for d in docs for p in d.passages)
    # Schaff's Revised Version renderings and the editors' pointers go; the translators'
    # supplied words, their "(From …)" and the Scripture references stay.
    for editor in ("R.V.", "[mayest]", "[He who]", "Plat. Phædr", "Ref. to", "See Septuagint",
                   "Note.—The views of the Fathers on Slavery"):
        assert editor not in text, editor
    assert "world [age]" in text and "(From Matt. xxv. 6.)" in text
    assert "(Isa. lii. 5, LXX. nearly.)" in text and "(1 Sam. x. 21. Septuagint.)" in text
    assert "(2 Cor. i. 22.)" in text and "(Deut. xxix. 5.)" in text
    assert "(Philip. iv. 5.)" in text and "(Rom. vii. 23.)" in text and "(Compare" not in text
    # The spaces lost where footnotes stood are back.
    assert "years,I went" not in text and "Ephesus,and" not in text


def test_npnf101_builds_augustines_letters():
    (letters,) = build_documents(os.path.join(_SRC, "npnf101.xml"))
    # 169 letters printed, eleven only as the translator's summary (`_AUGUSTINE_LETTER_SUMMARIES`),
    # and the fragment to Classicianus annexed to Letter CCL, a work of its own.
    assert (letters.title, len(letters.works)) == ("Letters of Augustine", 159)
    authors = {w.work_key: w.author for w in letters.works}
    assert authors["vii.1.I"] == "Augustine"
    assert authors["vii.1.XXXIX"] == "Jerome"
    assert authors["vii.1.XXV"] == authors["vii.1.XXX"] == "Paulinus of Nola and Therasia"
    assert authors["vii.1.CCI"] == "Honorius and Theodosius II"
    assert authors["vii.1.CLXV"] == "Jerome"
    fragment = [p for p in letters.passages if p.work_key == "vii.1.CCL/Classicianus"]
    assert {p.chapter_label for p in fragment} == {"Letter CCL · Fragment to Classicianus"}
    assert fragment and fragment[0].content.startswith("To restrain those who")
    assert not fragment[-1].content.endswith("]")
    assert "vii.1.XII" not in authors and "LVI" not in authors and "vii.1.CCXXXVII" not in authors
    first = letters.passages[0]
    assert first.chapter_label == "Letter I · To Hermogenianus"
    # The number line and the dating go; Augustine's salutation stays.
    assert first.content.startswith("To Hermogenianus Augustin Sends Greeting.\n\n1. ")
    text = "\n".join(p.content for p in letters.passages)
    for editor in ("Chap. ", "(a.d. ", "(Enclosed in the Foregoing Letter.)", "Cætera desunt",
                   "A Letter of Instructions", "[From Jerome to Augustin.]",
                   "We have no compunction", "[cut off, E.V.]", "English version]",
                   "Addressed, Without Salutation", "on James II. 10.", "Anti-Donatist Writings",
                   "Annexed to this letter", "another hand.)", "(In another hand",
                   "(As a postscript.)", "From Dioscorus to Augustin.", "Augustin to Dioscorus."):
        assert editor not in text, editor
    # A chapter number inside Augustine's sentence goes, the sentence stays (Letter CXXX).
    assert "reciprocal love;\n\nbut in those by whom we are requited" in text
    # Readings his argument rests on stay; a supplied referent stays.
    assert "(translated by Aug., \u201cDraw near unto Him, and be enlightened\u201d)" in text
    assert "[holiness, LXX.]" in text and "they [the LXX.]" in text
    assert "(i.e. April 15, a.d. 313)" in text
    # Spaces footnotes stood in for are back.
    assert "To Licentius from Augustin." in text and "Licentiusfrom" not in text


def test_npnf104_credits_the_opponents_augustine_answers():
    docs = {d.title: d for d in build_documents(os.path.join(_SRC, "npnf104.xml"))}
    assert len(docs) == 10

    def authored(doc):
        authors = {w.work_key: w.author for w in doc.works}
        return [(p, authors.get(p.work_key, "Augustine")) for p in doc.passages]

    faustus = docs["Reply to Faustus the Manichaean"]
    by_label = {}
    for p, who in authored(faustus):
        by_label.setdefault(p.chapter_label, (p, who))     # each part's first passage
    # Faustus's words, and Augustine's reply after them, each a part of its own.
    p, who = by_label["Book II · Faustus"]
    assert who == "Faustus the Manichaean" and p.content.startswith("1. Faustus said:")
    p, who = by_label["Book II, section 2"]
    assert who == "Augustine" and p.content.startswith("2. Augustin replied:")
    # A Faustus speech runs on until Augustine replies; no opponent part holds his reply.
    for doc in docs.values():
        for p, who in authored(doc):
            if who != "Augustine":
                assert "Augustin replied" not in p.content
                assert "Augustin answered" not in p.content
    # The editor's summary of each book goes.
    assert not any(p.content.startswith("Faustus claims") for p in faustus.passages)
    # Fortunatus's turns, with the space his name lost restored.
    fortunatus = authored(docs["Acts or Disputation Against Fortunatus the Manichaean"])
    assert sum(who == "Fortunatus the Manichaean" for _, who in fortunatus) == 38
    assert not any("Fortunatussaid" in p.content for p, _ in fortunatus)
    # Mani's long quotations cut out of Augustine's paragraphs (Carter, 6 Dec 2026).
    mani = [(p, who) for p, who in authored(docs["Against the Epistle of Manichaeus Called "
                                                 "Fundamental"]) if who == "Mani"]
    assert len(mani) == 6       # a re-quotation of his (chapter 25) stays Augustine's
    assert mani[0][0].content.startswith("12. \"These,\" he says,")
    assert mani[0][0].content.endswith("abide in everlasting life.\"")
    # Concerning the Nature of Good quotes him at length too (four quotations).
    good = authored(docs["Concerning the Nature of Good, Against the Manichaeans"])
    assert sum(who == "Mani" for _, who in good) == 4
    # On Baptism II prints the Council's record, its preface and Cyprian's address.
    record = next(p for p, who in authored(docs["On Baptism, Against the Donatists"])
                  if who == "Council of Carthage (256)")
    assert record.content.startswith("3. \"When, on the calends of September,")
    # Petilian and the bishops of Carthage, each sentence its own part.
    petilian = authored(docs["Answer to the Letters of Petilian, the Donatist"])
    assert sum(who == "Petilian the Donatist" for _, who in petilian) == 124
    # Book II's first quotation follows "In the very beginning of the letter"; the long
    # quotations in Books I and III are cut out of Augustine's paragraphs, an interrupted
    # one whole, and the Donatist council of Bagai's sentence is its own.
    assert any(p.content.startswith("2. In the very beginning of the letter Petilianus said")
               for p, who in petilian if who == "Petilian the Donatist")
    assert sum(who == "Petilian the Donatist" and p.chapter_label.startswith("Book III")
               for p, who in petilian) == 13
    assert sum(who == "Donatist Council of Bagai" for _, who in petilian) == 2
    where = next(p for p, who in petilian if who == "Petilian the Donatist"
                 and p.content.startswith("36. \"And where,\" he says,"))
    assert where.chapter_label == "Book III · Chapter 31 · Petilian"
    assert "wittingly? so" in where.content
    # Augustine's own salutation opening Book I stays, at the front of its first chapter.
    assert petilian[0][0].content.startswith("Augustin, to the well-beloved brethren")
    baptism = authored(docs["On Baptism, Against the Donatists"])
    bishops = [(p, who) for p, who in baptism if who != "Augustine"]
    assert len({who for _, who in bishops} - {"Council of Carthage (256)"}) == 84
    for who in ("Felix of Migirpa", "Dativus of Badiae", "Felix of Ammacura",
                "Demetrius of the Lesser Leptis", "Castus of Sicca", "Aurelius of Chullabi"):
        assert who in {w for _, w in bishops}, who
    # Cyprian's address opening the Council, as III.3 and VI.6 quote it, and his closing
    # sentence (VII.49).
    cyprian = [p for p, who in bishops if who == "Cyprian of Carthage"]
    assert cyprian[0].content.startswith("\"Ye have heard,\" he says,")
    assert any(p.content.startswith("\"Ye have read,\" he says,") for p in cyprian)
    assert cyprian[-1].chapter_label == "Book VII · Chapter 49 · Cyprian of Carthage"
    # Augustine's Retractations, which the editor's preface quotes, stay as his (1.8b's rule).
    first = docs["On Baptism, Against the Donatists"].passages[0]
    assert (first.anchor, first.chapter_label) == ("v.iv.ii/retractations", "Retractations II.18")
    assert first.content.startswith("I have written seven books on Baptism")
    text = "\n".join(p.content for d in docs.values() for p in d.passages)
    # The editors' chapter numbers before a first section go.
    assert "Chapter 2.—" not in text and "Chapter. 3.—" not in text


def test_npnf105_credits_the_pelagians_augustine_answers():
    docs = {d.title: d for d in build_documents(os.path.join(_SRC, "npnf105.xml"))}
    assert len(docs) == 13

    def authored(doc):
        authors = {w.work_key: w.author for w in doc.works}
        return [(p, authors.get(p.work_key, "Augustine")) for p in doc.passages]

    every = [pw for d in docs.values() for pw in authored(d)]
    counts = Counter(who for _, who in every if who != "Augustine")
    # Long quotations cut out of Augustine's paragraphs (Carter, 6 and 7 Dec 2026); the
    # quotations of one speaker his short lead-in links stay one passage.
    assert counts == {"Pelagius": 76, "Julian of Eclanum": 38, "Caelestius": 23,
                      "Vincentius Victor": 23,
                      "Julian of Eclanum and the Pelagian bishops": 13}, counts
    # The widow extracts read out as a charge at Diospolis, which Pelagius denied writing,
    # stay Augustine's report; his own answer is his.
    assert not any(who == "Pelagius" and "In thee piety may find" in p.content
                   for p, who in every)
    assert any(who == "Pelagius" and p.content.startswith("\u201cWe asserted that a man")
               for p, who in every)
    # The Benedictine chapter numbers printed inside the text go.
    assert not re.search(r"\[[IVXLC]+\.\]", "\n".join(p.content for p, _ in every))
    # A remark of Augustine's before a quotation stays his.
    assert ("Observe, indeed, how cautiously he expresses himself:", "Augustine") in {
        (p.content, who) for p, who in every}
    # Caelestius's Breviates keep their numbers; Augustine's short lead-in goes with the
    # bishops' quotation, as "Faustus said:" does.
    breviate = next(p for p, who in every if who == "Caelestius")
    assert breviate.content.startswith("I. \u201cFirst of all,\u201d says he,")
    assert breviate.chapter_label == "Chapter II. (1.) The First Breviate of Coelestius · Caelestius"
    bishops = next(p for p, who in every if who == "Julian of Eclanum and the Pelagian bishops")
    assert bishops.content.startswith("Moreover, they accuse the Roman clergy, writing,")
    assert bishops.chapter_label.endswith(" · the Pelagian bishops")
    # Approving quotations stay Augustine's (On Nature and Grace 74's Pelagius).
    assert not any(who == "Pelagius" and p.content.startswith("\u201cWe must resist him")
                   for p, who in every)
    # No passage is a closing mark or a lead-in alone; a sentence of Augustine's own
    # before a quotation stays his.
    assert not any(p.content in ("\u201d", "He says:", "They say,") for p, _ in every)
    assert ("Mark also what follows.", "Augustine") in {(p.content, who) for p, who in every}
    # Augustine's Retractations, which the editors' extracts quote, stay as his (1.8b's
    # rule), and so do the Unfinished Work and Letter 207 in the notes before Marriage II.
    first = docs["On Grace and Free Will"].passages[0]
    assert (first.anchor, first.chapter_label) == ("xix.ii/retractations", "Retractations II.66")
    marriage = [p.anchor for p in docs["On Marriage and Concupiscence"].passages]
    assert "xvi.vi.i/unfinished-work" in marriage and "xvi.vi.i/letter-to-claudius" in marriage
    labels = {p.chapter_label for d in docs.values() for p in d.passages}
    # A book that opens straight into Augustine's letter is labelled by the book alone, and
    # "Chapter 2. [II.]—" and "Chapter 52 [XXVII. And XXVIII.]—" keep their numbers.
    assert "Book III" in labels and "Book III · Book III" not in labels
    assert "Book I · Chapter 2. Why This Treatise Was Addressed to Valerius" in labels
    assert "Chapter 52. The Text of the Letter" in labels
    # The editors' cross-references after a title go.
    assert "Book III · Chapter 8. Victor\u2019s Second Error" in labels
    assert not any("(See " in label for label in labels)
    text = "\n".join(p.content for d in docs.values() for p in d.passages)
    # The editors' chapter titles go (the label carries them), and a drop cap's lost space
    # is put back.
    assert not re.search(r"Chapter \d+ \[[IVXLC]+\.\]\u2014", text)
    assert "Howeverabsorbing" not in text


def test_npnf106_builds_the_gospel_works_and_sermons():
    mount, harmony, sermons = build_documents(os.path.join(_SRC, "npnf106.xml"))
    assert (mount.title, len(mount.works)) == ("Our Lord’s Sermon on the Mount", 2)
    assert (harmony.title, len(harmony.works)) == ("The Harmony of the Gospels", 4)
    # Each sermon a work, by its number and the Benedictine number scholars cite.
    titles = [w.title for w in sermons.works]
    assert titles[0] == "Sermon I (Ben. 51)" and "Sermon XCVII (Ben. 147)" in titles
    # Sermon LXII's bracket misprints its Benedictine number as XCII.
    assert "Sermon LXII (Ben. 112)" in titles and titles.count("Sermon XLII (Ben. 92)") == 1
    first = sermons.passages[0]
    assert first.chapter_label.startswith("Sermon I (Ben. 51) · Of the agreement of the")
    assert first.content.startswith("1. May He, beloved, fulfil your expectation")
    assert mount.passages[0].chapter_label == "Book I · Chapter I"
    assert harmony.passages[0].chapter_label == ("Book I · Chapter I. On the Authority of "
                                                 "the Gospels")
    # Maximinus the Arian, whom Sermon XC answers, is credited (Carter, 7 Dec 2026); the
    # unnamed objectors and the pagan authors cited as witnesses stay Augustine's.
    authors = {w.work_key: w.author for w in sermons.works}
    credited = [p for p in sermons.passages
                if authors.get(p.work_key, "Augustine") not in ("Augustine",)]
    assert [authors[p.work_key] for p in credited] == ["Maximinus the Arian"]
    assert credited[0].content.startswith("“For this reason was it said,")
    text = "\n".join(p.content for d in (mount, harmony, sermons) for p in d.passages)
    # The editors' heads go: the Benedictine number line, where a sermon was preached,
    # the books' summaries.
    assert "Benedictine Edition" not in text and "[LII. Ben.]" not in text
    assert "Delivered at the Table of St. Cyprian" not in text
    assert "The treatise opens with a short statement" not in text
    # The translator's source lines under Augustine's verse quotations go.
    assert "Conington" not in text and "Lucan, Book ii" not in text
    # Lost spaces put back.
    assert "earth!and" not in text and "Passion,when" not in text
    assert "clause,\u201cas" not in text and "He,\u201cto lay" not in text
    assert not any(",\u201cJesus" in p.chapter_label for p in sermons.passages)


def test_npnf107_builds_the_tractates_homilies_and_soliloquies():
    john, epistle, soliloquies = build_documents(os.path.join(_SRC, "npnf107.xml"))
    assert (len(john.works), len(epistle.works), len(soliloquies.works)) == (124, 11, 2)
    labels = [p.chapter_label for p in john.passages]
    assert labels[0] == "Tractate I \u00b7 Chapter I. 1\u20135"
    assert "Tractate LXVIII \u00b7 On the same passage" in labels
    assert john.passages[0].content.startswith("1. When I give heed to what we have just read")
    # Augustine's own prologue to the homilies on 1 John; the editor's introduction, his note
    # on "to the Parthians" and the appendix of passages from other works are not read.
    assert epistle.passages[0].chapter_label == "The Prologue"
    assert epistle.passages[0].content.startswith("Ye remember, holy brethren,")
    text = "\n".join(p.content for d in (john, epistle, soliloquies) for p in d.passages)
    assert "manuscript copies of St. Augustin" not in text
    assert "Contra Maximinum" not in text and "probably written at Ephesus" not in text
    assert soliloquies.passages[0].chapter_label == "Book I"
    assert "says he,\u201cwe be beside" not in text
    # The editors' note closing Homily X goes; Homily IV's lesson is its reading.
    assert "remainder of the Homily is wanting" not in text
    homily_iv = next(p for p in epistle.passages if p.chapter_label.startswith("Homily IV "))
    assert homily_iv.metadata["headings"][0]["role"] == "epigraph"


def test_npnf108_builds_the_expositions_on_the_psalms():
    (psalms,) = build_documents(os.path.join(_SRC, "npnf108.xml"))
    titles = [w.title for w in psalms.works]
    # Each psalm a work; Psalm CXIX's Preface and letters, and the parts of XXXVII, XLIX
    # and LIX, each their own.
    assert titles[:2] == ["Psalm I", "Psalm II"] and titles[-2] == "Psalm CL"
    assert "Psalm CXIX, Preface" in titles and "Psalm CXIX, Beth" in titles
    assert "Psalm XXXVII, Part 3" in titles and "Psalm LIX, Part 2" in titles
    # Psalm XIII's own number, though its line prints "Psalm XII."; his closing prayer.
    assert "Psalm XIII" in titles and len(set(titles)) == len(titles)
    assert titles[-1] == "Prayer of St. Augustin"
    first = {}
    for p in psalms.passages:
        first.setdefault(p.chapter_label, p.content)
    # Psalm LXVI's first paragraph, set in another class; the three sermon openings the
    # notes quote (Carter, 7 Dec 2026).
    assert first["Psalm LXVI"].startswith("1. This Psalm hath on the title")
    assert first["Psalm CXXXIX"].startswith("We had prepared us a short Psalm")
    assert first["Psalm LXXXI"].startswith("We have undertaken to speak to you")
    assert first["Psalm XLVI"].startswith("Korah is interpreted")
    assert "[" not in first["Psalm XLVI"]
    # The sentence's stop, which Coxe printed inside his reference, is back.
    assert first["Psalm XLVI"].split("\n\n")[0].endswith("not the letter to be a veil.")
    assert first["Prayer of St. Augustin"].startswith("Turn we to the Lord God")
    # Augustine's Preface to Psalm CXIX, which the editors print in a note, is his passage.
    preface = next(p for p in psalms.passages if p.chapter_label == "Psalm CXIX, Preface")
    assert preface.content.startswith("I have expounded all the rest of the Psalms")
    assert preface.content.endswith("to which we have thought it right to make this Preface.")
    text = "\n".join(p.content for p in psalms.passages)
    # The psalms' titles from Scripture and the editors' notes on them go.
    assert "To the end, a psalm of David." not in text and "The author says" not in text
    assert "saith,\u201c We" not in text and "saith, \u201cWe too have" in text
    assert "by the \u201cbending" in text and "Which he was wont to use" not in text
    assert "[4899]" not in text and "the XIVth and LIIId" in text


def test_npnf114_builds_the_homilies_on_john_and_hebrews():
    john, hebrews = build_cache.cached(build_documents, os.path.join(_SRC, "npnf114.xml"))
    assert (john.title, len(john.works)) == ("Homilies on the Gospel of Saint John", 88)
    assert (hebrews.title, len(hebrews.works)) == ("Homilies on the Epistle to the Hebrews", 35)
    labels = list(dict.fromkeys(p.chapter_label for p in john.passages))
    # His first homily is his preface; Hebrews opens with his argument.
    assert labels[:2] == ["Homily I · Preface", "Homily II · John i. 1"]
    assert hebrews.passages[0].chapter_label == "Argument"
    assert john.passages[0].content.startswith("1. They that are spectators of the heathen")
    # A reading printed in another class is its homily's epigraph (Homily XXXIV).
    xxxiv = next(p for p in john.passages if p.chapter_key == "iv.xxxvi")
    assert xxxiv.content.startswith("“The woman then left her water pot")
    text = "\n".join(p.content for d in (john, hebrews) for p in d.passages)
    # The editors' pointers and page references go; the references stay.
    for editor in ("(See p.", "(Supra", "(Infra", "marg. of E.V.", "(Cf. ", "(cf. "):
        assert editor not in text, editor
    assert "(Rom. viii. 21.)" in text and "(Perhaps Jer. xxii. 13.)" in text
    assert "[the Hebrews]" in text and "[It must be read thus:]" in text
    # References Chrysostom relies on stay without the editor's pointer; the Septuagint's
    # numbers lose their brackets, not their place.
    assert "( 2 Tim. ii. 19; Num. xvi. 5 )" in text and "( Acts xii. 22, 23; i. 18 )" in text
    xxi = "\n".join(p.content for p in hebrews.passages if p.chapter_key == "v.xxv")
    for cited in ("( Ps. xc. 10; LXX. lxxxix. 10.)", "LXX. xlviii. 8", "LXX. 6", "LXX. Ps. xciv."):
        assert cited in xxi, cited
    assert ";.)" not in xxi
    # The edition's "Thanks be to God." after the last homily's Amen goes; a chapter-only
    # reference labels its homily.
    assert hebrews.passages[-1].content.endswith("Amen.")
    assert "Homily LXXI · John xiii" in labels


def test_chrysostom_titles_label_or_stay_marked(npnf109):
    eutropius = list(dict.fromkeys(p.chapter_label for p in npnf109["xv"].passages))
    assert eutropius[0] == "Homily I · On Eutropius, the eunuch, Patrician and Consul"
    statues = list(dict.fromkeys(p.chapter_label for p in npnf109["xix"].passages))
    assert statues[:2] == ["Homily I", "Homily II"]
    # A transmitted title too long for the label stays in the text, marked.
    first = npnf109["x"].passages[0]
    [mark] = first.metadata["headings"]
    assert first.content[mark["at"]:mark["end"]].startswith("Against those who say that demons")
    # Lowliness of Mind's, printed in its introduction's div, and the Instructions', printed
    # as body text, are marked too.
    for key, start in (("viii", "Against those who improperly use"),
                       ("ix", "To those about to be illuminated; and for what reason")):
        first = npnf109[key].passages[0]
        [mark] = first.metadata["headings"]
        assert first.content[mark["at"]:mark["end"]].startswith(start)


# ------------------------------------------------------------------ 5.6a: NPNF2-10

@pytest.fixture(scope="module")
def ambrose():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf210.xml"))}


def test_npnf210_builds_ambroses_works(ambrose, fathers):
    assert {k: d.title for k, d in ambrose.items()} == {
        "iv.i": "On the Duties of the Clergy", "iv.ii": "Three Books on the Holy Spirit",
        "iv.iii": "On the Decease of His Brother Satyrus",
        "iv.iv": "Exposition of the Christian Faith", "iv.v": "On the Mysteries",
        "iv.vi": "Concerning Repentance",
        "iv.vii": "Concerning Virgins, to Marcellina, His Sister",
        "iv.viii": "Concerning Widows", "v": "Selections from the Letters"}
    assert {d.author for d in ambrose.values()} == {"Ambrose"}
    # Basil's titles stay his: "On the Holy Spirit" and "Letters" are not reused.
    titles = [d.title for d in fathers if d.author in ("Basil", "Ambrose")]
    assert "On the Holy Spirit" in titles and "Letters" in titles
    assert len(titles) == len(set(titles))


def test_ambrose_editors_matter_is_cut(ambrose):
    text = "\n".join(p.content for d in ambrose.values() for p in d.passages)
    for editor in ("A Bishop’s special office is to teach; St. Ambrose himself",  # a summary
                   "How admirably Ps. xxxix.",                                     # c31's
                   "Note on the Penitential Discipline",
                   "The Prefaces and Summaries of Contents are based on",
                   "There was a determined move on the part of Symmachus"):       # v.i
        assert editor not in text, editor
    assert "Ambrose, Bishop, to the most blessed Prince" in text            # his salutation
    labels = {p.chapter_label for p in ambrose["iv.i"].passages}
    assert any(x.startswith("Book I, Chapter I. ") for x in labels)
    # Book II's own introduction in De Spiritu sancto and De Fide is Ambrose's, labelled.
    for key in ("iv.ii", "iv.iv"):
        assert "Book II, Introduction" in {p.chapter_label for p in ambrose[key].passages}
    satyrus = list(dict.fromkeys(p.chapter_label for p in ambrose["iv.iii"].passages))
    assert satyrus == ["Book I", "Book II. On the Belief in the Resurrection"]


def test_ambrose_letters_are_works(ambrose, fathers):
    letters = ambrose["v"]
    works = {w.work_key: (w.title, w.author) for w in letters.works}
    assert works["v.ii"] == ("Letter XVII", "Ambrose")
    assert works["v.iii"][1] == "Symmachus"
    assert works["v.vii"][0] == "Sermon Against Auxentius on the Giving Up of the Basilicas"
    sermon = next(p for p in letters.passages if p.chapter_key == "v.vii")
    assert sermon.chapter_label == "Sermon Against Auxentius on the Giving Up of the Basilicas"
    from scripts.npnf_registry import EXCLUDED
    assert EXCLUDED["npnf210.xml"]["v.iii"][0] == "rule-a"
    built = next(d for d in fathers if d.title == "Selections from the Letters")
    assert "v.iii" not in {p.chapter_key for p in built.passages}
    import json
    entry = next(w for w in json.load(open(os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "registry", "works.json")))
        if w["work_id"] == "church-fathers/npnf210/v")
    sermon_work = next(x for x in entry["works"] if x["work_key"] == "v.vii")
    assert (sermon_work["genre"], sermon_work["date_display"]) == ("sermon", "386")
    assert entry["genre"] is None              # a mixed volume: letters and a sermon (3.2)


# ------------------------------------------------------------------ 5.6a: NPNF2-12, NPNF2-13

@pytest.fixture(scope="module")
def leo_gregory():
    return {(f, d.metadata["source_key"].split("#")[1]): d
            for f in ("npnf212.xml", "npnf213.xml")
            for d in build_cache.cached(build_documents, os.path.join(_SRC, f))}


def test_npnf212_and_213_build_leo_and_gregorys_works(leo_gregory):
    assert {k: (d.title, d.author) for k, d in leo_gregory.items()} == {
        ("npnf212.xml", "ii.iv"): ("Letters of Leo the Great", "Leo the Great"),
        ("npnf212.xml", "ii.v"): ("Sermons", "Leo the Great"),
        ("npnf212.xml", "iii.iv"): ("The Book of Pastoral Rule", "Gregory the Great"),
        ("npnf212.xml", "iii.v"): ("Register of Letters, Books I to VIII", "Gregory the Great"),
        ("npnf213.xml", "ii"): ("Register of Letters, Books IX to XIV", "Gregory the Great"),
        ("npnf213.xml", "iii.iv"): ("The Nisibene Hymns", "Ephrem the Syrian"),
        ("npnf213.xml", "iii.v"): ("Hymns on the Nativity", "Ephrem the Syrian"),
        ("npnf213.xml", "iii.vi"): ("Hymns for the Feast of the Epiphany", "Ephrem the Syrian"),
        ("npnf213.xml", "iii.vii"): ("The Pearl: Seven Hymns on the Faith", "Ephrem the Syrian"),
        ("npnf213.xml", "iii.viii"): ("Three Homilies", "Ephrem the Syrian"),
        ("npnf213.xml", "iii.ix"): ("Select Demonstrations", "Aphrahat")}
    assert len(leo_gregory[("npnf212.xml", "ii.v")].works) == 48


# ------------------------------------------------------------------ 5.6a part 2: NPNF2-13

def _labels(document):
    return list(dict.fromkeys(p.chapter_label for p in document.passages))


def test_npnf213_ephrem_hymns_are_labelled(leo_gregory):
    nisibene = _labels(leo_gregory[("npnf213.xml", "iii.iv")])
    assert nisibene[:2] == ["Hymn I", "Hymn II"]
    assert "Hymn XIII. Concerning Mar Jacob and his Companions" in nisibene
    # The editor's notes on the lost hymns are not hymns.
    assert len(nisibene) == 45
    epiphany = _labels(leo_gregory[("npnf213.xml", "iii.vi")])
    assert epiphany[-2:] == ["Hymn XIV. Hymn concerning our Lord and John", "Hymn XV"]


def test_npnf213_doubtful_works_are_their_own(leo_gregory):
    epiphany = leo_gregory[("npnf213.xml", "iii.vi")]
    assert [(w.title, w.author) for w in epiphany.works] == [
        ("Hymns I to XII", "Ephrem the Syrian"), ("Hymns XIII to XV", "Pseudo-Ephrem")]
    homilies = leo_gregory[("npnf213.xml", "iii.viii")]
    assert [w.title for w in homilies.works] == [
        "On Our Lord", "On Admonition and Repentance", "On the Sinful Woman"]
    demonstrations = leo_gregory[("npnf213.xml", "iii.ix")]
    assert [(w.title, w.author) for w in demonstrations.works][:3] == [
        ("Letter of an Inquirer", "Anonymous"), ("Demonstration I", "Aphrahat"),
        ("Demonstration V", "Aphrahat")]
    assert "Demonstration VI · Of Monks" in _labels(demonstrations)


def test_npnf213_scripture_notes_in_gwynns_forms_are_footnotes(leo_gregory):
    nativity = leo_gregory[("npnf213.xml", "iii.v")]
    refs = [f["text"] for p in nativity.passages
            for f in ((p.metadata or {}).get("footnotes") or [])]
    assert "Mat. xxv. 40." in refs                                 # Gwynn's "Mat."
    assert "Is. vi. 2; Mat. xxvi. 53; 1 Tim. iii. 16." in refs   # several, kept whole
    assert "Ps. lxix. 4. Comp. Luke xvi. 6." in refs              # joined by a full stop
    demonstrations = leo_gregory[("npnf213.xml", "iii.ix")]
    demo_refs = [f["text"] for p in demonstrations.passages
                 for f in ((p.metadata or {}).get("footnotes") or [])]
    assert "Luke xvii. 5, and Matt. xvii. 19; xxi. 21." in demo_refs
    assert any(r.endswith("S. Matt. xxvi. 31; S. Mark xiv. 27.") for r in demo_refs)
    assert "Cf. Eph. ii. 4. 5." in demo_refs                      # verses parted by stops
    assert "Job xvi. 19; ib. xvi. 20." in demo_refs                 # "ib." for the same book
    every = [f["text"] for (f_, k), d in leo_gregory.items() if k.startswith("iii.")
             for p in d.passages for f in ((p.metadata or {}).get("footnotes") or [])]
    assert "1 Esdr." in every                                      # a book without a chapter
    assert "1 Sam. xxiii, xxiv." in every                          # chapters listed whole
    # "Ib." notes are written out from their Scripture tags, so each names its book.
    assert not any(r.startswith(("Ib", "ib")) for r in every)
    assert "Dan. ii. 38." in every and "e. q. Matt. ix. 29." in every
    assert "Psa. lxxxii. 7." in every                             # an "Ib." tagged Ps. 82:7
    assert "Ezek. xlvii. 1, sq." in every                         # a comma before "sq."
    # Gregory's letters in the same volume keep the reader every other volume uses.
    from ingest.scripture_notes import scripture_reference
    assert scripture_reference("Mat. xxv. 40.") is None


def test_npnf213_editors_matter_is_cut(leo_gregory):
    text = "\n".join(p.content for (f, k), d in leo_gregory.items() if k.startswith("iii.")
                     for p in d.passages)
    assert "Compare Hymn II. For the Epiphany" not in text
    assert "Nearly identical with Hymn XIII" not in text
    assert "Hymn VIII. is wanting" not in text
    assert "Translated by" not in text
    # The translators' supplied words stay.
    assert "[the tree]" in text


def test_leo_editors_summaries_are_cut(leo_gregory):
    letters, sermons = (leo_gregory[("npnf212.xml", k)] for k in ("ii.iv", "ii.v"))
    text = "\n".join(p.content for d in (letters, sermons) for p in d.passages)
    for editor in ("Through the negligence of the authorities the Pelagian heresy",
                   "The story of the magi not only a byegone fact",       # a sermon's
                   "Having been elected in absence"):
        assert editor not in text, editor
    built = {p.chapter_key for p in letters.passages}
    # Letters given only as Feltoe's summary are not built: in parentheses, in brackets
    # (the "Second Tome", Letter CLXV), or as a pointer.
    assert not {"ii.iv.ii", "ii.iv.clix", "ii.iv.cliv", "ii.iv.xxx"} & built
    assert "ii.iv.xxxi" in built                     # the letter XXX's note points to
    # Letters LV to LVIII: the summary of four goes; Galla Placidia's LVI stays, hers.
    work = next(w for w in letters.works if w.work_key == "ii.iv.lv")
    assert (work.title, work.author) == ("Letter LVI", "Galla Placidia")
    label = next(p.chapter_label for p in letters.passages if p.chapter_key == "ii.iv.lv")
    assert label == "Letter LVI · From Galla Placidia Augusta to Theodosius"
    by_letter = {}
    for p in letters.passages:
        by_letter[p.chapter_key] = by_letter.get(p.chapter_key, "") + "\n\n" + p.content
    # Leo's salutations stay where the summaries go (Letters XVIII, XXIX, CLIX).
    assert "Leo, bishop of the city of Rome, to Januarius" in by_letter["ii.iv.xviii"]
    assert "Those who renounce heresy and schism" not in by_letter["ii.iv.xviii"]
    assert "To Caesar Theodosius" in by_letter["ii.iv.xxix"]
    assert "(Leo, the bishop, to Nicaetas" in by_letter["ii.iv.cliii"]
    # Letter CIV's "(To Marcian Augustus, about…)" is Feltoe's summary, cut.
    assert by_letter["ii.iv.xcix"].lstrip().startswith("By the great bounty of God")
    # Rusticus's questions stay, marked as headings (Letter CLXVII).
    rusticus = [p for p in letters.passages if p.chapter_key == "ii.iv.clxi"]
    marks = [p.content[m["at"]:m["end"]] for p in rusticus
             for m in (p.metadata or {}).get("headings", [])]
    assert len(marks) == 19 and marks[0].startswith("Question I. Concerning a presbyter")
    labels = {p.chapter_key: p.chapter_label for p in letters.passages}
    assert labels["ii.iv.lii"] == "Letter LII · From Theodoret, Bishop of Cyrus, to Leo"
    assert labels["ii.iv.xxviii"] == "Letter XXVIII · To Flavian commonly called “the Tome”"


def test_pastoral_rule_labels_its_parts(leo_gregory):
    rule = leo_gregory[("npnf212.xml", "iii.iv")]
    labels = list(dict.fromkeys(p.chapter_label for p in rule.passages))
    assert labels[0] == "Part I, Prologue"
    assert labels[1] == "Part I, Chapter I. That the unskilful venture not to approach an " \
                        "office of authority"
    assert any(x.startswith("Part II, Chapter I. How one who has in due order") for x in labels)
    assert labels[-1].startswith("Part IV. How the Preacher")
    # Gregory's letter to John stays; Barmby's preface on the title does not.
    assert rule.passages[0].content.startswith("Gregory to his most reverend")
    assert not any("Liber Regulæ Pastoralis" in p.content for p in rule.passages)


def test_register_letters_carry_their_book(leo_gregory):
    first, second = (leo_gregory[k] for k in (("npnf212.xml", "iii.v"), ("npnf213.xml", "ii")))
    titles = {w.work_key: w.title for w in first.works}
    assert titles["iii.v.ii.i"] == "Book II, Letter III"
    assert len(set(titles.values())) == len(titles)
    text = "\n".join(p.content for p in first.passages)
    assert "Indiction IX., Being the First Year" not in text          # the Book's dating line
    assert "Gregory to Justinus, Praetor of Sicily." in text           # his salutation, kept
    # Register II, 41's second version, from other manuscripts, is a part of its own.
    other = [p for p in first.passages if p.chapter_key == "iii.v.ii.xxii/version"]
    assert other and other[0].content.startswith("Gregory to Castorius, Bishop of Ariminum.")
    assert other[0].chapter_label == "Book II, Letter XLI · To Castorius, Bishop: Second version"
    paper = [p.content[m["at"]:m["end"]] for p in other
             for m in (p.metadata or {}).get("headings", [])]
    assert paper == ["Of the privileges of Monasteries."]
    assert "[In place of the epistle" not in text
    for note in ("[In Colbert. and Paul. diac.", "[Here follows an account",
                 "[The beginning of this epistle is the same", "[See Reg. Past.",
                 "[A long passage, thus beginning"):
        assert note not in text, note                                    # Barmby's brackets
    assert "[i.e. monks of St. Theodore]" in text                       # his gloss stays
    second_text = "\n".join(p.content for p in second.passages)
    assert "[N.B. This date is absent" not in second_text
    assert "(ministerium: in Bede, mysterium)" not in second_text          # his reading
    # Augustine of Canterbury's questions head the Book of Answers (Book XI, 64), level 2.
    marks = [(m, p) for p in second.passages if p.chapter_key == "ii.vii.xxx"
             for m in (p.metadata or {}).get("headings", [])]
    assert marks and all(m["level"] == 2 for m, _ in marks)
    marked = [p.content[m["at"]:m["end"]] for m, p in marks]
    assert {"Augustine’s request.", "The grant of Gregory."} <= set(marked)
    assert sum(x.startswith("Answer of") for x in marked) == 11
    answers = next(p for p in second.passages if p.chapter_key == "ii.vii.xxx")
    assert answers.content.startswith("Preface.—Through my most beloved son")  # incipit cut
    assert "ii.ix.vii" not in {p.chapter_key for p in second.passages}   # a pointer
    senders = {w.work_key: w.author for w in second.works}
    assert senders["ii.v.lx"] == "Columbanus"


def test_leo_and_gregory_registry_labels():
    import json
    works = {w["work_id"]: w for w in json.load(open(os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "registry", "works.json")))}
    register = {x["work_key"]: x for x in works["church-fathers/npnf213/ii"]["works"]}
    assert (register["ii.x.viii"]["author"], register["ii.x.viii"]["certainty"]) == (
        "Pseudo-Gregory the Great", "pseudonymous")
    assert register["ii.v.xxx"]["certainty"] == "disputed"
    assert works["church-fathers/npnf212/iii.iv"]["attribution"]["clavis"] == "CPL 1712"
    # Letters printed only in part carry a note on every row of the letter.
    rows = [json.loads(line) for line in open(os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "registry", "passages", "church-fathers.jsonl"))]
    noted = {r["anchor"].split("/")[0] for r in rows if (r.get("note") or "").startswith(
        ("Only chapter III", "This letter opens as", "Two passages of this letter",
         "Most of this letter", "Parts of this letter"))}
    assert noted == {"ii.iv.xcvi", "iii.v.i.xix", "iii.v.ii.x", "ii.ix.v", "iii.v.i.xviii"}
    from scripts.npnf_registry import EXCLUDED
    assert EXCLUDED["npnf212.xml"]["ii.iv.xxi"][0] == "rule-a"      # Eutyches's letter
    leo = next(d for d in build_cache.cached(build_all) if d.title == "Letters of Leo the Great")
    assert "ii.iv.xxi" not in {p.chapter_key for p in leo.passages}
# ------------------------------------------------------------------ 5.6a: Pseudo-Dionysius

@pytest.fixture(scope="module")
def dionysius():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "dionysius-works.xml"))}


def test_dionysius_builds_the_corpus(dionysius, fathers):
    assert {k: (d.title, d.author) for k, d in dionysius.items()} == {
        "i.ii": ("On the Divine Names", "Pseudo-Dionysius"),
        "i.iii": ("The Mystic Theology", "Pseudo-Dionysius"),
        "i.iv": ("Letters of Dionysius the Areopagite", "Pseudo-Dionysius"),
        "iii.ii": ("On the Heavenly Hierarchy", "Pseudo-Dionysius"),
        "iii.iii": ("On the Ecclesiastical Hierarchy", "Pseudo-Dionysius")}
    # Basil's "Letters" keeps its title.
    assert "Letters" in {d.title for d in fathers if d.author == "Basil"}
    assert [w.title for w in dionysius["i.iv"].works][-1] == "Letter XI"


def test_dionysius_parkers_matter_is_cut(dionysius):
    text = "\n".join(p.content for d in dionysius.values() for p in d.passages)
    for editor in ("The Treatise on “Divine Names” was written by Dionysius",   # a preface
                   "Upon this passage I differ from all the commentators",       # his note
                   "SECTION I.", "End of Dionysius the Areopagite",
                   "LITURGY OF ST. DIONYSIUS", "The most plausible objection"):
        assert editor not in text, editor
    assert "TO MY FELLOW PRESBYTER, TIMOTHY, DIONYSIUS THE PRESBYTER." in text
    labels = list(dict.fromkeys(p.chapter_label for p in dionysius["i.iii"].passages))
    assert labels[0] == "Chapter I. What is the Divine Gloom?"


def test_dionysius_opening_subject_is_the_title(dionysius):
    labels = {p.chapter_key: p.chapter_label for p in dionysius["i.ii"].passages}
    # Divine Names II: the opening subject titles it; Hierotheus's caption stays marked.
    assert labels["i.ii.ii"] == ("Chapter II. Concerning common and distinctive theology, "
                                 "and what is the Divine Union and distinction")
    assert labels["i.ii.xi"] == "Chapter XI"                    # too long for the label
    marked = [p.content[h["at"]:h["end"]] for p in dionysius["i.ii"].passages
              if p.chapter_key == "i.ii.ii" for h in (p.metadata or {}).get("headings", [])]
    assert marked == ["From the Theological Elements of the most holy Hierotheus."]


def test_ecclesiastical_hierarchy_keeps_its_divisions(dionysius):
    eh = dionysius["iii.iii"]
    marks = [p.content[m["at"]:m["end"]] for p in eh.passages
             for m in (p.metadata or {}).get("headings", [])]
    assert "II. Mysterion of Illumination." in marks and "III. Contemplation." in marks
    assert not any(m.startswith("To my Fellow Presbyter") for m in marks)


# ------------------------------------------------------------------ 1 Clement, complete

def test_first_clement_is_built_complete_from_anf09():
    """ANF IX's text, chapters I to LXV, under the document's frozen ID; ANF I's broken-off
    text is no longer built (Carter, 4 Dec 2026)."""
    # ANF IX also builds Aristides and the Scillitan martyrs (5.6a).
    [clement] = [d for d in build_cache.cached(build_documents, os.path.join(_SRC, "anf09.xml"))
                 if d.metadata["source_key"].endswith("#xii.iv")]
    assert (clement.id, clement.title, clement.author) == (
        "125d6898-c285-5a8a-b89b-83b88964db1a", "First Epistle to the Corinthians",
        "Clement of Rome")
    labels = list(dict.fromkeys(p.chapter_label for p in clement.passages))
    assert len(labels) == 65
    assert labels[58] == "Chapter LIX: Warning Against Disobedience. Prayer"
    text = "\n".join(p.content for p in clement.passages)
    # The great prayer ANF I lacked, and no chapter subject or editor's note in the text.
    assert "instant in prayer and supplication" in text
    assert "Chapter I.—" not in text and "According to I, the title is" not in text
    assert clement.passages[0].content.startswith("The church of God which sojourns at Rome")
    old = build_cache.cached(build_documents, os.path.join(_SRC, "apostolic fathers.xml"))
    assert not any(d.id == clement.id for d in old)


def test_anf01_refuses_to_build_without_the_volume_replacing_its_letter(tmp_path):
    """Without anf09.xml beside it, ANF I would build without 1 Clement: it refuses."""
    import shutil
    shutil.copy(os.path.join(_SRC, "apostolic fathers.xml"), tmp_path)
    with pytest.raises(FileNotFoundError, match="anf09.xml"):
        build_documents(str(tmp_path / "apostolic fathers.xml"))


def test_first_clement_refuses_a_text_missing_a_chapter(monkeypatch):
    """The replacing text must build every chapter it prints, I to LXV."""
    import ingest.church_fathers as cf
    monkeypatch.setitem(cf._REPLACING_CHAPTERS, ("anf09.xml", "xii.iv"), 66)
    with pytest.raises(ValueError, match="builds 65 chapters"):
        build_documents(os.path.join(_SRC, "anf09.xml"))


# ------------------------------------------------------------------ 5.6a part 2: NPNF2-05

@pytest.fixture(scope="module")
def nyssa():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "npnf205.xml"))}


def _nyssa_labels(document):
    return list(dict.fromkeys(p.chapter_label for p in document.passages))


def test_npnf205_builds_gregory_of_nyssas_works(nyssa):
    assert len(nyssa) == 15
    assert {d.author for d in nyssa.values()} == {"Gregory of Nyssa"}
    eunomius = nyssa["viii.i"]
    labels = _nyssa_labels(eunomius)
    assert labels[:3] == ["Letter I. To his brother Peter, Bishop of Sebasteia",
                          "Letter II. To his brother Gregory", "Book I, Section 1"]
    # The letters' own address lines stay in the text.
    letters = [p for p in eunomius.passages if p.chapter_key in ("viii.i.i", "viii.i.ii")]
    assert letters[0].content.startswith("Gregory to his brother Peter, Bishop of Sebasteia.")
    assert any(p.content.startswith("To his most pious brother Gregory. Peter greeting in the "
                                    "Lord.") for p in letters)
    assert labels[-1] == "Book XII, Section 5"
    # The scribes' section summaries are cut (rule G).
    text = " ".join(p.content for p in eunomius.passages)
    assert "It is useless to attempt to benefit those who will not accept help" not in text
    authors = {w.title: w.author for w in eunomius.works}
    assert authors["Letter II"] == "Peter of Sebaste"
    assert authors["Against Eunomius"] == "Gregory of Nyssa"
    assert _nyssa_labels(nyssa["x.ii"])[1].startswith("Chapter I. Wherein is a partial")
    making = _nyssa_labels(nyssa["x.ii"])
    assert making[27].startswith("Chapter XXVII. That it is possible")
    letter = [p for p in nyssa["xiii"].passages if p.chapter_label.startswith("Letter XVII")]
    assert letter[0].content.startswith("To the most discreet and devout Sisters")
    assert _nyssa_labels(nyssa["xiii"])[1] == "Letter II · To the City of Sebasteia"
    for d in nyssa.values():
        refs = [p.reference for p in d.passages]
        assert len(refs) == len(set(refs)), d.title


def test_npnf205_quoted_writers_are_credited(nyssa):
    from ingest import npnf205
    from registry import rejected_voice as rv
    authors = {w.author for d in nyssa.values() for w in d.works}
    assert {"Eunomius", "Basil", "Peter of Sebaste"} <= authors
    ids = {d.id for d in nyssa.values()}
    ranges = [r for r in rv.load_ranges() if r.document_id in ids]
    assert {r.label for r in ranges} == {q.rejected for q in npnf205.QUOTES if q.rejected}
    assert len(ranges) == 6
    # Book V, section 2: Eunomius's attack on Basil runs over two paragraphs.
    part = [p for p in nyssa["viii.i"].passages if p.chapter_key == "viii.i.vii.ii/q-p7"]
    assert part[0].content.startswith("\u201cIn addition, moreover, to what we have mentioned")


def test_npnf205_editors_bracket_is_cut(nyssa):
    text = " ".join(p.content for p in nyssa["xiii"].passages)
    assert "What follows is unintelligible" not in text
    assert "[and that your Church may again prosper]" in text     # supplied words stay


# ------------------------------------------------------------------ 5.6a part 2: NPNF2-09

@pytest.fixture(scope="module")
def hilary():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "npnf209.xml"))}


def test_npnf209_builds_hilary_and_john_of_damascus(hilary):
    assert sorted(hilary) == ["ii.iv.ii", "ii.v.ii", "ii.vi.ii", "iii.iv"]
    assert {d.author for d in hilary.values()} == {"Hilary of Poitiers", "John of Damascus"}
    trinity = _labels(hilary["ii.v.ii"])
    assert trinity[:2] == ["Book I, Section 1", "Book I, Section 2"]
    assert "Book XII, Section 57" in trinity
    exposition = _labels(hilary["iii.iv"])
    assert exposition[0].startswith("Book I, Chapter I. That the Deity is incomprehensible")
    assert len(exposition) == 100
    for d in hilary.values():
        refs = [p.reference for p in d.passages]
        assert len(refs) == len(set(refs)), d.title


def test_npnf209_creeds_are_credited_to_their_councils(hilary):
    from ingest import npnf209
    from registry import rejected_voice as rv
    synodis = hilary["ii.iv.ii"]
    authors = {w.title: w.author for w in synodis.works}
    assert authors["The Blasphemy of Sirmium"] == "Synod of Sirmium (357)"
    assert authors["The Creed of Nicaea"] == "Council of Nicaea (325)"
    assert authors["Anathema XII of the Council of Ancyra"] == "Council of Ancyra (358)"
    # The creeds Hilary defends carry a note; Nicaea's needs none.
    notes = {w.title: w.notes for w in synodis.works}
    assert notes["The Creed of Sirmium against Photinus"] == npnf209.DEFENDED
    assert notes["The Creed of Nicaea"] is None
    # Only the Blasphemy and Arius's letter carry the rejected voice (Carter, 6 Dec 2026).
    ids = {d.id for d in hilary.values()}
    labels = {r.label for r in rv.load_ranges() if r.document_id in ids}
    assert labels == {q.rejected for q in npnf209.QUOTES if q.rejected}
    # One work per quotation, though it runs across sections (IV 12 and 13, VI 5 and 6).
    arius = [w for w in hilary["ii.v.ii"].works if w.author == "Arius"]
    assert len(arius) == 2
    antioch = [w for w in synodis.works if w.author == "Council of Antioch (341)"]
    assert len(antioch) == 1
    assert {p.work_key for p in synodis.passages
            if p.chapter_label.startswith("Section 30 · The Creed of the Dedication")} \
        == {antioch[0].work_key}
    # Hilary's caption over a creed stays, marked as its heading.
    first = next(p for p in synodis.passages if p.work_key == antioch[0].work_key)
    assert first.content.startswith("An exposition of the faith of the Church made at the")
    assert first.metadata["headings"][0]["role"] == "heading"
    blasphemy = next(p for p in synodis.passages if p.chapter_label.startswith("Section 11"))
    assert blasphemy.content.startswith("A copy of the Blasphemia composed at Sirmium")


def test_npnf209_philippopolis_creed_is_cut(hilary):
    text = " ".join(p.content for p in hilary["ii.iv.ii"].passages)
    assert "We, the holy synod met in Sardica" not in text
    assert "The Creed according to the Council of the East" not in text
    assert "In the exposition of this creed, concise but complete" in text   # his comment
    assert "Section 34" not in _labels(hilary["ii.iv.ii"])


def test_npnf209_words_around_a_note_stay_apart(hilary):
    text = " ".join(p.content for d in hilary.values() for p in d.passages)
    assert "Let us make manwas" not in text
    assert "heavens, or Thou hast made the Maker" in text       # a space lost at italics
    assert _labels(hilary["ii.vi.ii"]) == ["Homily on Psalm I", "Homily on Psalm LIII (LIV)",
                                           "Homily on Psalm CXXX (CXXXI)"]
    labels = _labels(hilary["iii.iv"])
    assert not [l for l in labels if "purposefor" in l]
    # The Exposition's heading inside III, 8 stays, marked.
    inner = next(p for p in hilary["iii.iv"].passages
                 if "In reply to those who ask whether the two natures" in p.content)
    assert any(h["role"] == "heading" for h in inner.metadata["headings"])


def test_npnf209_translators_glosses_are_cut(hilary):
    text = " ".join(p.content for p in hilary["ii.v.ii"].passages)
    assert "[substantia" not in text
    assert "[by conferring the title" in text            # supplied words stay


# ------------------------------------------------------------------ 5.6a part 2: NPNF2-06

@pytest.fixture(scope="module")
def jerome():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "npnf206.xml"))}


def _jerome_labels(document):
    return list(dict.fromkeys(p.chapter_label for p in document.passages))


def test_npnf206_builds_jeromes_works(jerome):
    assert len(jerome) == 11
    letters = jerome["v"]
    labels = _jerome_labels(letters)
    assert labels[0] == "Letter I · To Innocent"
    assert "Letter CXXX · To Demetrias" in labels                 # as printed, not CCEL's
    # Letters only Fremantle summarises are not built (rule G).
    assert not [l for l in labels if l.startswith(("Letter XXV ·", "Letter CXII ·",
                                                   "Letter CXLVIII ·"))]
    senders = {w.title: w.author for w in letters.works}
    assert senders["Letter XCV"] == "Anastasius I"
    assert senders["Letter LXXX"] == "Rufinus of Aquileia"
    assert senders["Letter XLVI"] == "Jerome"            # written in Paula's name
    assert _jerome_labels(jerome["vi.vi"])[:2] == ["Book I, Chapter 1", "Book I, Chapter 2 · "
                                                   "Jovinian's introduction to his second book"]


def test_npnf206_editors_matter_is_cut(jerome):
    text = "\n".join(p.content for d in jerome.values() for p in d.passages)
    assert "Not only the first of the letters but probably the earliest" not in text
    assert "[In Migne" not in text
    assert "The scope of the letter is as follows" not in text
    # Fremantle's synopsis of the Dialogue Against the Pelagians, Book II.
    assert "This book can hardly be said to form part of a dialogue" not in text
    assert "friends Vincentius" in text                  # the space a note stood for
    # The translators' supplied words stay.
    assert "[that is, obviously, the prophets]" in text


def test_npnf206_quoted_writers_are_credited(jerome):
    from ingest import npnf206
    from registry import rejected_voice as rv
    authors = {w.author for d in jerome.values() for w in d.works}
    assert {"Jovinian", "Helvidius", "Origen", "John of Jerusalem"} <= authors
    ids = {d.id for d in jerome.values()}
    ranges = {r.label for r in rv.load_ranges() if r.document_id in ids}
    assert ranges == {q.rejected for q in npnf206.QUOTES if q.rejected}
    rejected = {r.first_anchor for r in rv.load_ranges() if r.document_id in ids}
    assert all(npnf206.PARTS[a.split("/from-")[0]].rejected for a in rejected)


def test_npnf206_pagan_quotations_are_cut(jerome):
    text = " ".join(p.content for p in jerome["vi.vi"].passages)
    assert "seldom satisfied in marriage" not in text
    assert "forgetting of reason" not in text
    assert "he immediately proceeds thus:" in text


def test_npnf206_references_are_unique(jerome):
    for d in jerome.values():
        refs = [p.reference for p in d.passages]
        assert len(refs) == len(set(refs)), d.title


def test_npnf206_scripture_notes_in_fremantles_forms_are_footnotes(jerome):
    refs = [f["text"] for d in jerome.values() for p in d.passages
            for f in ((p.metadata or {}).get("footnotes") or [])]
    assert any(r.startswith("Joh. ") for r in refs)              # Fremantle's "Joh."
    assert any(r.startswith("Nu. ") for r in refs)
    assert not any(r.startswith(("Pers.", "Juv.")) for r in refs)  # Persius, Juvenal
    assert any(r.startswith("S. Matt. xviii. 18: S. John xx. 22, 23") for r in refs)
    assert any(r.startswith("2 Kings xxiii. 29 sq. 2 Chron. xxxv. 20 sq") for r in refs)
    assert "Cp. Matt. xxvi. 40." in refs                          # Fremantle's "Cp."
    assert "1 Cor. xv. 31, Vulgate." in refs
    # "Ibid." notes are written out from their Scripture tags, so each names its book.
    assert not any(r.lower().startswith("ib") for r in refs)
    assert "Luke ii. 43." in refs                                 # a lower-case "ib." tagged
    for printed in ("Philip. i. 23.", "Philem. 12.", "Jude 5.", "Job iii. 3: cf. Jer. xx. 14."):
        assert printed in refs, printed


def test_npnf206_ezra_preface_keeps_its_extract(jerome):
    ezra = [p.content for p in jerome["vii"].passages
            if p.chapter_label == "Preface to Ezra and Nehemiah"]
    assert ezra and ezra[0].startswith("\u201cThe serpent may hiss")
    assert "Cut off my tongue" in ezra[0]
    assert "This Preface is addressed to Domnio" not in ezra[0]


def test_npnf209_scripture_notes_in_the_editions_forms_are_footnotes(hilary):
    refs = [f["text"] for d in hilary.values()
            for p in d.passages for f in ((p.metadata or {}).get("footnotes") or [])]
    assert any(r.startswith("Isai. ") for r in refs)              # Hilary's "Isai."
    assert any(r.startswith("St. John ") for r in refs)
    assert not any(r.lower().startswith("ib") for r in refs)     # "Ib." written out
    assert "St. Matt. xv. 24; cf. x. 6." in refs                 # read to its end
    # An editor's pointer to a chapter of the work is not Scripture, nor a gloss naming a
    # book ("Chronicles." for Paraleipomena).
    assert "Gen. xxii. 12." in refs and not any("see c." in r for r in refs)
    assert "Chronicles." not in refs


def test_npnf205_scripture_notes_in_the_editions_forms_are_footnotes(nyssa):
    refs = [f["text"] for d in nyssa.values()
            for p in d.passages for f in ((p.metadata or {}).get("footnotes") or [])]
    assert any(r.startswith("S. John ") for r in refs)            # Moore and Wilson's "S."
    assert any(r.startswith("Cf. S. Matt. ") for r in refs)
    assert "1 Cor. iii. 19; cf. Job v. 13." in refs                # read to its end


# ---------------------------------------------------------------- NPNF2-02 (5.6a)
@pytest.fixture(scope="module")
def npnf202_docs():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_cache.cached(build_documents, os.path.join(_SRC, "npnf202.xml"))}


def test_npnf202_builds_the_two_histories(npnf202_docs):
    assert {k: d.author for k, d in npnf202_docs.items()} == {
        "ii": "Socrates Scholasticus", "iii": "Sozomen"}
    socrates, sozomen = npnf202_docs["ii"], npnf202_docs["iii"]
    text = "\n".join(p.content for d in npnf202_docs.values() for p in d.passages)
    # The editors' title pages, introductions and Valesius's memoir go (rule G), and the
    # head lines over the chapters.
    assert "Professor of New Testament Exegesis" not in text
    assert "ECCLESIASTICAL" not in text and "Chapter II.—" not in text
    labels = list(dict.fromkeys(p.chapter_label for p in socrates.passages))
    assert labels[:2] == ["Book I, Chapter I. Introduction to the Work",
                          "Book I, Chapter II. By what Means the Emperor Constantine became a "
                          "Christian"]
    assert sozomen.passages[0].content.startswith("The popular saying is")


def test_npnf202_credits_each_quoted_document_to_its_writer(npnf202_docs):
    from ingest import npnf202
    sozomen = npnf202_docs["iii"]
    works = {w.work_key: w for d in npnf202_docs.values() for w in d.works}
    assert len(works) == len(npnf202.QUOTES)
    by_title = {w.title: w for w in works.values()}
    assert by_title["Letter of Constantine to Alexander and Arius"].author == "Constantine I"
    assert by_title["The Long Creed (Macrostich)"].author == "Council of Antioch (344)"
    # A document that shares a paragraph with the historian's lead-in starts at its own
    # words, and his comment after it stays his.
    [retract] = [p for p in sozomen.passages
                 if p.work_key and works[p.work_key].title.startswith("Retractation")]
    assert retract.content.startswith("“Although we have been condemned without a trial")
    assert retract.content.endswith("what is agreeable to you concerning us.”")
    after = sozomen.passages[sozomen.passages.index(retract) + 1]
    assert after.work_key is None
    assert after.content.startswith("It was by these means that Eusebius and Theognis")
    # Each voiced document is a condemned writer's (recorded) or one refuted.
    voiced = {q.title: q.voice for q in npnf202.QUOTES if q.voice}
    assert voiced["The Long Creed (Macrostich)"] == "condemned"
    assert voiced["Answer of the Macedonians through Sophronius of Pompeiopolis"] == "rejected"
    assert "Letter of Ursacius and Valens to Julius" not in voiced
    assert all(v in ("condemned", "rejected") for v in voiced.values())
    # Antioch's creeds of 341 carry Hilary's note with Socrates's name, not a voice
    # (Carter, 13 Dec 2026); its canon carries neither.
    antioch = [w for w in works.values() if w.author == "Council of Antioch (341)"]
    assert sorted((w.title.split(" of the")[0], w.notes) for w in antioch) == [
        ("Canon 18", None), ("First Creed", npnf202.ANTIOCH_341),
        ("Second Creed", npnf202.ANTIOCH_341)]
    assert not {w.title for w in antioch} & set(voiced)


def test_npnf202_continuations_keep_their_chapter_title(npnf202_docs):
    """The historian's text after a document is labelled with his chapter, never with the
    document, even where a document opens the chapter (Libanius in III.23, the Council's
    letter in I.9), and a long title is cut so ", continued" survives."""
    from ingest import npnf202
    labels = {}
    for d in npnf202_docs.values():
        for p in d.passages:
            if p.work_key is None and "/after-" in p.chapter_key:
                labels[p.chapter_key] = p.chapter_label
    quoted = {q.title for q in npnf202.QUOTES}
    assert labels and not [k for k, v in labels.items()
                           if any(t in v for t in quoted)]
    refutation = [v for k, v in labels.items() if k.startswith("ii.vi.xxiii/")]
    assert {v.split(", continued")[0] for v in refutation} == {
        "Book III, Chapter XXIII. Refutation of what Libanius the Sophist said concerning "
        "Julian"}
    assert all(", continued" in v for v in labels.values())
    assert not [v for v in labels.values()
                if v.split(", continued")[0].split()[-1].lower() in ("the", "and", "with")]


def test_npnf202_voice_ranges_follow_the_quotes(npnf202_docs):
    from ingest import npnf202
    from registry import rejected_voice as rv
    ids = {d.id for d in npnf202_docs.values()}
    ranges = [r for r in rv.load_ranges() if r.document_id in ids]
    assert len(ranges) == sum(1 for q in npnf202.QUOTES if q.voice)
    assert {r.voice for r in ranges} == {"condemned", "rejected"}
    assert {r.label for r in ranges if r.voice == "condemned"} >= {
        "The Long Creed (Macrostich)", "Letter of Arius and Euzoius to Constantine (Their "
        "Confession of Faith)"}
# ------------------------------------------------------------------ 5.6a part 2: NPNF2-11

@pytest.fixture(scope="module")
def cassian():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "npnf211.xml"))}


def _cassian_labels(document):
    return list(dict.fromkeys(p.chapter_label for p in document.passages))


def test_npnf211_builds_vincent_and_cassian(cassian):
    assert {k: (d.title, d.author) for k, d in cassian.items()
            if not k.startswith("ii.")} == {
        "iii": ("The Commonitory", "Vincent of Lérins"),
        "iv.iii": ("The Institutes", "John Cassian"),
        "iv.iv": ("The Conferences", "John Cassian"),
        "iv.vii": ("On the Incarnation of the Lord, Against Nestorius", "John Cassian")}
    institutes = _cassian_labels(cassian["iv.iii"])
    assert institutes[0] == "Preface"                        # to Castor, moved in
    assert institutes[1] == "Book I, Chapter I. Of the Monk\u2019s Girdle"   # as printed
    # The three parts of the Conferences are one document, each conference a work.
    conferences = cassian["iv.iv"]
    titles = [w.title for w in conferences.works]
    assert titles[0] == "Preface to Conferences I to X"
    assert "Conference XIII: The Third Conference of Abbot Chæremon. On the Protection of God" \
        in titles
    assert titles[-1] == "Conference XXIV: Conference of Abbot Abraham. On Mortification"
    assert len(titles) == 3 + 22                 # Conferences XII and XXII are not translated
    assert _cassian_labels(cassian["iii"])[0] == "Chapter I. The Object of the Following Treatise"


def test_npnf211_editors_matter_and_latin_are_cut(cassian):
    text = "\n".join(p.content for d in cassian.values() for p in d.passages)
    assert "This Conference is omitted" not in text and "Not translated" not in text
    assert "We have thought best to omit" not in text
    assert "Nam quod semel per escarum" not in text           # rule E
    labels = [p.chapter_label for d in cassian.values() for p in d.passages]
    assert "Conference II, Chapter XXIII" in labels             # its Latin title not given
    assert not any("Quemadmodum" in label for label in labels)
    # The Commonitory's sections read as numbers, not in brackets.
    assert cassian["iii"].passages[0].content.startswith("1. I, Peregrinus")


def test_npnf211_quoted_writers_are_credited(cassian):
    authors = {w.title: w.author for d in cassian.values() for w in d.works}
    assert authors["Ambrose, On the Christian Faith, Book III"] == "Ambrose"
    assert authors["Leporius's recantation, to the bishops of Gaul"] == "Leporius"
    assert authors["Augustine, on God born of men, and his Letter to Volusianus"] == "Augustine"


def test_npnf211_labels_take_the_printed_titles(cassian):
    labels = [p.chapter_label for d in cassian.values() for p in d.passages]
    assert any(label.endswith("Moses,\u2014Nestorius, Photinus, Apollinaris")
               for label in labels)                  # not CCEL's "Moses,--Nestorius"
    assert not any("\u201c" == label[-1:] for label in labels)


def test_npnf211_references_are_unique(cassian):
    for d in cassian.values():
        refs = [p.reference for p in d.passages]
        assert len(refs) == len(set(refs)), d.title


def test_npnf211_scripture_notes_are_footnotes(cassian):
    refs = [f["text"] for d in cassian.values() for p in d.passages
            for f in ((p.metadata or {}).get("footnotes") or [])]
    assert any(r.startswith("S. Matt. ") for r in refs)
    assert not any(r.lower().startswith("ib") for r in refs)
    # A psalm with both its numbers keeps its verses ("Ps. cxviii. (cxix.) 83.").
    assert any(re.match(r"Ps\. [ivxlc]+\. \([ivxlc]+\.\) \d", r) for r in refs)
    assert not any(re.fullmatch(r"Ps\. [ivxlc]+\.", r) for r in refs)


def test_npnf211_builds_sulpicius_severus(cassian):
    assert {k: (d.title, d.author) for k, d in cassian.items() if k.startswith("ii.")} == {
        "ii.ii": ("The Life of St. Martin", "Sulpicius Severus"),
        "ii.iii": ("Letters of Sulpicius Severus", "Sulpicius Severus"),
        "ii.iv": ("Dialogues", "Sulpicius Severus"),
        "ii.v": ("Letters Attributed to Sulpicius Severus", "Pseudo-Sulpicius Severus"),
        "ii.v.i": ("A Letter to His Sister Claudia, Concerning the Last Judgment",
                   "Pseudo-Sulpicius Severus"),
        "ii.v.ii": ("A Letter to His Sister Claudia, Concerning Virginity", "Pelagius"),
        "ii.vi": ("The Sacred History", "Sulpicius Severus")}
    assert _cassian_labels(cassian["ii.ii"])[0] == "Preface to Desiderius"
    assert _cassian_labels(cassian["ii.iv"])[0] == "Dialogue I, Chapter I"
    assert _cassian_labels(cassian["ii.vi"])[-1] == "Book II, Chapter LI"
    assert [w.title for w in cassian["ii.iii"].works] == ["Letter I", "Letter II", "Letter III"]
    # The Pseudo-Sulpician letters III to VII, without the two to Claudia.
    pseudo = [w.title for w in cassian["ii.v"].works]
    assert pseudo == ["Letter III", "Letter IV", "Letter V", "Letter VI", "Letter VII"]


def test_npnf211_pelagian_letters_to_claudia_are_left_out():
    from scripts.npnf_registry import EXCLUDED_DOCUMENTS
    for div in ("ii.v.i", "ii.v.ii"):
        reason, detail, _, act = EXCLUDED_DOCUMENTS[f"church-fathers/npnf211.xml#{div}"]
        assert reason == "rule-a" and "Pelagius" in detail and act["issuer"] == "Pope Zosimus"
def test_anf09_adds_aristides_and_the_scillitan_martyrs():
    docs = {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "anf09.xml"))}
    assert set(docs) == {"xii.iv", "xiii", "xiv"}               # 1 Clement still built
    apology = docs["xiii"]
    assert (apology.title, apology.author) == ("The Apology of Aristides the Philosopher",
                                               "Aristides")
    text = "\n".join(p.content for p in apology.passages)
    assert text.startswith("Here follows the defence which Aristides")   # the Syriac
    assert "Translated from the Syriac" not in text
    martyrs = docs["xiv"]
    assert martyrs.author == "Anonymous"
    assert martyrs.passages[0].content.startswith("When Praesens, for the second time")
@pytest.fixture(scope="module")
def tertullian():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "anf03.xml"))}


def test_anf03_builds_tertullians_catholic_works(tertullian):
    from ingest import anf03
    assert set(tertullian) == {div for div, _, _ in anf03.WORKS}
    # Works after his turn to Montanism (about 207), or undated, are not built.
    assert not set(tertullian) & {"iv.iv", "iv.vi", "iv.vii", "iv.ix", "iv.xi", "v.iv",
                                  "v.vi", "v.vii", "v.viii", "v.ix", "v.x"}
    assert tertullian["vi.vi"].author == "Anonymous"
    assert tertullian["v.xi"].author == "Pseudo-Tertullian"
    fragment = [w for w in tertullian["iv.viii"].works if w.work_key == "iv.viii.iii"]
    assert fragment and fragment[0].author == "Pseudo-Tertullian"


def test_anf03_heads_and_editors_matter_leave_the_text(tertullian):
    text = "\n".join(p.content for d in tertullian.values() for p in d.passages)
    assert "Translated by" not in text and "Elucidation" not in text
    assert "In this part of his work the author reviews" not in text   # Ad Nationes II
    labels = [p.chapter_label for p in tertullian["iv.viii"].passages]
    assert labels[0].startswith("Book I, Chapter I. ")
    assert any(label.startswith("Book II, Chapter I. ") for label in labels)
    # The Prescription's chapter XVI is headed by a line in another class (c46).
    assert any(p.chapter_label.startswith("Chapter XVI. ") for p in tertullian["v.iii"].passages)
    assert not any(p.content.startswith("Chapter ") for d in tertullian.values()
                   for p in d.passages)
@pytest.fixture(scope="module")
def bede():
    docs = build_documents(os.path.join(_SRC, "bede-history.xml"))
    assert len(docs) == 1
    return docs[0]


def test_bede_builds_the_history_without_the_editors_matter(bede):
    import re
    assert (bede.title, bede.author) == ("The Ecclesiastical History of the English Nation", "Bede")
    labels = list(dict.fromkeys(p.chapter_label for p in bede.passages))
    # CCEL's 138 chapters, and Bede's preface and Book I ch. 7 and Book V ch. 6, which its
    # copy lacks, from Gutenberg's text of the same translation (`ingest.bede`).
    assert len(labels) == 141
    assert labels[0] == "Preface"
    assert labels[1] == ("Book I, Chapter I. Of the Situation of Britain and Ireland, and of "
                         "their ancient inhabitants")
    assert labels[7] == "Book I, Chapter VII. The Passion of St. Alban and his companions"
    assert any(label.startswith("Book V, Chapter VI. How, both by his prayers") for label in labels)
    # The printed head, not CCEL's div title, which stops at "the islands Orcades" (the label
    # is cut only at its own length), and no editor's date.
    assert "Orcades into subjection to the Roman empire" in labels[3]
    assert labels[2] == ("Book I, Chapter II. How Caius Julius Caesar was the first Roman "
                         "that came into Britain")
    text = "\n".join(p.content for p in bede.passages)
    # Every bracket is Sellar's; the unclosed note on Armorica is closed and cut.
    assert "[" not in text and "]" not in text and "Editor" not in text
    # So are his notes in parentheses, and his cross-references in V 24.
    assert "(Note:" not in text and "(see III" not in text and "(ie Paul)" not in text
    assert "as is reported, from Armorica, possessed themselves of the southern parts" in text
    # The note callers printed as figures, and the Continuation by a later hand, are gone.
    assert not re.search(r"(Utta|Cyneburg|animal),\d", text)
    assert "In the year 737, an excessive drought" not in text
    assert text.rstrip().endswith("appear for ever before Thy face.")
    assert bede.passages[0].content.startswith("To the most glorious king Ceolwulf.")
    assert "And fruitful Britain noble Alban rears." in text      # Fortunatus's line, I 7
    assert "[pg" not in text


@pytest.fixture(scope="module")
def demonstration():
    docs = build_documents(os.path.join(_SRC, "irenaeus-demonstr.xml"))
    assert len(docs) == 1
    return docs[0]


def test_irenaeus_demonstration_follows_the_1920_print(demonstration):
    """Robinson's hundred sections, read from CCEL with the print followed where three scans
    of the 1920 printing agree against the transcription (`ingest.irenaeus`)."""
    import re
    from ingest import irenaeus
    d = demonstration
    # "Irenaeus", as Against Heresies is labelled (ANF I's "Irenæus", folded).
    assert (d.title, d.author) == ("The Demonstration of the Apostolic Preaching", "Irenaeus")
    assert {p.chapter_label for p in d.passages} == {"The Demonstration of the Apostolic "
                                                    "Preaching"}
    text = "\n".join(p.content for p in d.passages)
    numbers = [int(n) for n in re.findall(r"(?:^|\s)(\d{1,3})\. (?=[A-Z“‘])", text)]
    assert numbers == list(range(1, 101))
    assert d.passages[0].content.startswith("1. Knowing, my beloved Marcianus")
    assert text.rstrip().endswith("attain the redemption that is from Him.")
    # The fixes, the margin references and Robinson's notes and Additional Note.
    for _, old, new in irenaeus.FIXES:
        assert new in text
    for phrase in ("said unto any Lord", "process of tithe", "should longer", "corneth",
                   "who has said", "four- footed"):
        assert phrase not in text
    assert "(Acts vii. 3)" not in text and "(Cf. Rom xiii. 10)" not in text
    assert "ADDITIONAL NOTE" not in text and "Patrologia Orientalis" not in text
    assert "Thackeray" not in text            # a note's own paragraph (the seven heavens)


@pytest.fixture(scope="module")
def npnf203_docs():
    return {d.metadata["source_key"].split("#")[1]: d
            for d in build_documents(os.path.join(_SRC, "npnf203.xml"))}


def test_npnf203_builds_jerome_gennadius_and_anastasius(npnf203_docs):
    from ingest import npnf203
    assert set(npnf203_docs) == ({div for div, _, _ in npnf203.WORKS}
                                 | {div for div, _, _ in npnf203.RUFINUS}
                                 | {div for div, _ in npnf203.THEODORET})
    authors = {k: d.author for k, d in npnf203_docs.items()
               if k in {div for div, _, _ in npnf203.WORKS}}
    assert authors == {"v.iii": "Jerome", "v.iv": "Gennadius of Marseilles",
                       "vi.x": "Pope Anastasius I", "vi.xii": "Jerome"}
    # Theodoret's and Rufinus's works wait for the rule A call: none is read.
    lives = npnf203_docs["v.iii"]
    labels = list(dict.fromkeys(p.chapter_label for p in lives.passages))
    assert labels[2] == "Chapter I. Simon Peter" and labels[-1].startswith("Chapter CXXXV.")
    apology = npnf203_docs["vi.xii"]
    labels = list(dict.fromkeys(p.chapter_label for p in apology.passages))
    assert labels[1].startswith("Book I, Chapter 2. Others have translated Origen")
    assert labels[-1].startswith("Book III, Chapter 44.")
    # Book II's numbers carry on after the chapters the volume gives only as a note.
    book2 = [label for label in labels if label.startswith("Book II,")]
    assert book2[-1].startswith("Book II, Chapter 35.")
    text = "\n".join(p.content for p in apology.passages)
    # The editor's matter opening each book is not read.
    assert "Summary of the Chapters" not in text and "The two first books formed" not in text
    assert "The documents which Jerome had before him" not in text
    letter = npnf203_docs["vi.x"].passages
    assert letter[0].content.startswith("1. The kind words of approval")
    assert "was written in the year 401" not in "\n".join(p.content for p in letter)


def test_npnf203_builds_rufinus_before_401(npnf203_docs):
    from ingest import npnf203
    rufinus = {k: d for k, d in npnf203_docs.items() if d.author == "Rufinus of Aquileia"}
    # Only his works before Pope Anastasius I's letter of 401 (Carter, 9 Dec 2026).
    assert set(rufinus) == {div for div, _, _ in npnf203.RUFINUS}
    assert all(year < 401 for _, _, year in npnf203.RUFINUS)
    for later in ("vi.iii", "vi.xi", "vi.xiv", "vi.xvi", "vi.xvii", "vi.xviii", "vi.xx"):
        assert later not in npnf203_docs
    text = "\n".join(p.content for d in rufinus.values() for p in d.passages)
    # The editor's account over each work, and his preface to the Creed, go.
    assert "While Rufinus was staying at Pinetum" not in text
    assert "This exposition of the Creed was made at the request of Laurentius" not in text
    assert "Credo in Deo Patre omnipotenti" not in text
    creed = rufinus["vi.xiii"]
    labels = list(dict.fromkeys(p.chapter_label for p in creed.passages))
    assert labels[:3] == ["Section 1", "Section 2", "Section 3. I Believe in God the Father Almighty"]
    # The number once, though many div titles repeat it (and one misspells it).
    assert not [label for label in labels if label.count("Sect") > 1]
    assert "Section 27" in labels
    # A short work's label is its title, not the volume's heading over it.
    assert rufinus["vi.v"].passages[0].chapter_label == (
        "Preface to the Translation of Pamphilus's Defence of Origen")
    assert rufinus["vi.ix"].passages[0].content.startswith("1. It has been brought to my knowledge")


def test_npnf203_builds_theodoret_but_his_writings_against_cyril(npnf203_docs):
    """The History, the Eranistes and the letters before the Ephesus dossier (Carter, 9 Dec
    2026); not the Counter-statements to Cyril's anathemas, nor letters 151 to 182."""
    from ingest import npnf203
    theodoret = {k: d for k, d in npnf203_docs.items() if d.author == "Theodoret of Cyrus"}
    assert {k: d.title for k, d in theodoret.items()} == dict(npnf203.THEODORET)
    text = "\n".join(p.content for d in theodoret.values() for p in d.passages)
    assert "Counter-statement" not in text
    letters = theodoret["iv.x"]
    keys = {p.chapter_key.split("/")[0] for p in letters.passages}
    assert "iv.x.cxlviii" in keys and not keys & npnf203.THEODORET_SKIP
    # Each letter a work; the one Leo wrote to him is Leo's.
    leo = [w for w in letters.works if w.author == "Leo the Great"]
    assert len(leo) == 1 and len(letters.works) == 148
    labels = list(dict.fromkeys(p.chapter_label for p in letters.passages))
    assert labels[3].startswith("Letter IV")
    history = theodoret["iv.viii"]
    labels = list(dict.fromkeys(p.chapter_label for p in history.passages))
    assert labels[:3] == ["Book I. Prologue. Design of the History",
                          "Book I, Chapter I. Origin of the Arian Heresy",
                          "Book I, Chapter II. List of the Principal Bishops"]
    eranistes = theodoret["iv.ix"]
    labels = list(dict.fromkeys(p.chapter_label for p in eranistes.passages))
    assert labels[:2] == ["Prologue", "Dialogue I. The Immutable"]
    assert "Demonstration III. Proof that the Divinity of the Saviour is Impassible" in labels


def test_npnf203_credits_each_document_theodoret_quotes(npnf203_docs):
    from ingest import npnf203
    history, eranistes = npnf203_docs["iv.viii"], npnf203_docs["iv.ix"]
    works = {w.work_key: w for d in (history, eranistes) for w in d.works}
    assert len(works) == len(npnf203.QUOTES)
    by_title = {w.title: w for w in works.values()}
    assert by_title["Letter of Arius to Eusebius of Nicomedia"].author == "Arius"
    assert by_title["Tome of Damasus: Confession of Faith Sent to Paulinus"].author == "Damasus I"
    # A testimony of the florilegium goes with the heading lines the volume prints over
    # it, which leave the text (the label carries them); the speech the first ends stays.
    ignatius = next(p for p in eranistes.passages if p.work_key
                    and works[p.work_key].title == "Ignatius of Antioch, Epistle to the Smyrnaeans")
    assert ignatius.content.startswith("“Having a full conviction with respect to our Lord")
    before = eranistes.passages[eranistes.passages.index(ignatius) - 1]
    assert before.work_key is None
    assert before.content.endswith("Orth.—Hear them now bringing forward the apostolic teaching.")
    text = "\n".join(p.content for p in eranistes.passages)
    assert "Testimony of Saint Ignatius" not in text
    assert "From the letter to the Smyrnæans" not in text
    # A testimony's repeated title is numbered, so references stay distinct.
    assert "Irenaeus, Against Heresies, Book III (7)" in by_title
    refs = [p.reference for p in eranistes.passages]
    assert len(refs) == len(set(refs))
    # Flat ids: within the database's limits (document_works.work_key 200, a reading
    # position's chapter 500), however many testimonies a dialogue cuts.
    assert max(len(w.work_key) for w in works.values()) <= 200
    assert max(len(p.chapter_key) for d in (history, eranistes) for p in d.passages) <= 500
    # A heading the History prints over a document goes with it ("Synodical Epistle.").
    assert "Synodical Epistle." not in "\n".join(p.content for p in history.passages)


def test_npnf203_theodoret_voices(npnf203_docs):
    """Condemned: the documents of writers rule A leaves out that Theodoret records (Arius,
    Eusebius of Nicomedia, Eusebius of Caesarea, the Arian synods) or cites as a witness
    the other side concedes (Apollinaris); Eusebius of Emesa, whom no act names, is not."""
    from ingest import npnf203
    from registry import rejected_voice as rv
    voiced = [q for q in npnf203.QUOTES if q.voice]
    assert {q.voice for q in voiced} == {"condemned"} and len(voiced) == 38
    writers = {q.writer for q in npnf203.QUOTES if q.voice}
    assert writers == {"Arius", "Eusebius of Nicomedia", "Eusebius of Caesarea",
                       "Council of Nike (359)", "Council of Constantinople (360)",
                       "Apollinaris of Laodicea"}
    assert not [q for q in npnf203.QUOTES if q.writer == "Eusebius of Emesa" and q.voice]
    ids = {npnf203_docs[k].id for k in ("iv.viii", "iv.ix")}
    ranges = [r for r in rv.load_ranges() if r.document_id in ids]
    assert len(ranges) == len(voiced) and {r.voice for r in ranges} == {"condemned"}
