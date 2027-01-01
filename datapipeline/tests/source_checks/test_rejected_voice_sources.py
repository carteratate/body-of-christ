"""3.4's rejected-voice ranges on the master build: each range resolves to the passages
Carter approved, and `roles.rejected_voice` passes (it also runs, with the other review
checks, in test_review_sources.py)."""
import pytest

import registry
from checks import content
from registry import rejected_voice as rv
from tests.source_checks.conftest import needs_sources

pytestmark = [pytest.mark.sources, needs_sources]

# (title, first anchor) → passages in each range of more than one, as approved
# (NEEDS-CARTER B, 3.4). A range of one passage holds one by construction; its approval is
# the `basis` in rejected_voice_ranges.json.
COUNTS = {
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.vi/from-p5"): 6,
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.xii"): 2,
    ("The Octavius of Minucius Felix", "iv.iii.v"): 10,
    ("Council of Ephesus", "council-of-ephesus/nestorius-second-letter"): 4,
    ("Council of Constance", "council-of-constance/session-8/wyclif-articles"): 2,
    ("Council of Constance", "council-of-constance/session-15/hus-articles"): 2,
    ("Syllabus of Errors", "syllabus-of-errors/1"): 14,
    ("Syllabus of Errors", "syllabus-of-errors/15"): 4,
    ("Syllabus of Errors", "syllabus-of-errors/19"): 56,
    ("Syllabus of Errors", "syllabus-of-errors/75"): 2,
    ("Syllabus of Errors", "syllabus-of-errors/77"): 4,
    ("Exsurge Domine", "exsurge-domine/1"): 41,
    # 5.6a, NPNF2-04: the documents Athanasius quotes to refute (Carter, 3 Dec 2026).
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p88"): 3,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p123"): 2,
    ("Letters of Athanasius", "xxv.iii.iv.xi/part-p23"): 3,
    # 5.6a, NPNF1-04: the opponents Augustine prints to answer them (Carter, 5 and 6 Dec 2026),
    # each part a range: (first anchor, passages).
    ('Reply to Faustus the Manichaean', 'iv.ix.vii'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xvi'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xvii'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xviii'): 4,
    ('Reply to Faustus the Manichaean', 'iv.ix.xx'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxi'): 4,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxii'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxiv'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxv'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxvi'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxviii'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxxii'): 4,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxxiii'): 2,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxxiv'): 4,
    ('Reply to Faustus the Manichaean', 'iv.ix.xxxv'): 3,
    ('Answer to the Letters of Petilian, the Donatist', 'v.v.iv.xciii'): 2,
    # 5.6a part 2, NPNF2-06: Jovinian, Helvidius and Origen in Jerome (Carter, 5 Dec 2026).
    ("To Pammachius Against John of Jerusalem", "vi.viii/ch-p89"): 2,
    ("Letters of Jerome", "v.CXXIV/q-p24"): 7,
    ("Letters of Jerome", "v.CXXIV/after-p50"): 2,
    # 5.6a part 2, NPNF2-09: the Blasphemy of Sirmium and Arius's letter in Hilary (Carter,
    # 6 Dec 2026).
    ("De Trinitate", "ii.v.ii.iv/s-p44"): 2,
    ("De Trinitate", "ii.v.ii.vi/s-p8"): 2,
    # 5.6a part 2, NPNF2-05: Eunomius in Gregory of Nyssa's Against Eunomius (the rule for
    # Jerome's opponents, Carter, 5 Dec 2026).
    ("Against Eunomius", "viii.i.vii.ii/q-p7"): 3,
    # 5.6a, NPNF2-02: the documents Socrates and Sozomen quote by writers rule A leaves out,
    # condemned where the history records them, rejected where it refutes them (Carter,
    # 9 Dec 2026).
    ("The Ecclesiastical History of Socrates Scholasticus", "ii.v.xix/q-p5"): 3,
    ("The Ecclesiastical History of Socrates Scholasticus", "ii.v.xxx/q-p5"): 2,
    ("The Ecclesiastical History of Socrates Scholasticus", "ii.vii.xxiii/q-p13"): 2,
    ("The Ecclesiastical History of Socrates Scholasticus", "ii.iv.viii/after-p7/after-p20/after-p24/q-p30"): 4,
    ("The Ecclesiastical History of Theodoret", "iv.viii.i.vi"): 2,
    ("The Ecclesiastical History of Theodoret", "iv.viii.i.xii/q-p3"): 3,
    # 5.6c: the Quietists Poulain quotes to refute them, by the same rule (1 Jan 2027, provisional:
    # Carter has not confirmed it).
    ("The Graces of Interior Prayer", "graces-of-interior-prayer/chapter-27-extracts"): 4,
    ("The Graces of Interior Prayer", "graces-of-interior-prayer/chapter-27-extracts/from-p61"): 3,
}


def test_each_range_holds_the_approved_passages(built):
    documents = {d.id: registry.drop_removed(d) for docs in built.values() for d in docs}
    held = [(r, len(rv.expand(documents[r.document_id], r))) for r in rv.load_ranges()]
    got = {(r.title, r.first_anchor): n for r, n in held if r.first_anchor != r.last_anchor}
    assert got == COUNTS


def test_roles_rejected_voice_passes_on_every_collection(built):
    assert {c: content.rejected_voice(c, docs) for c, docs in built.items()
            if content.rejected_voice(c, docs)} == {}
