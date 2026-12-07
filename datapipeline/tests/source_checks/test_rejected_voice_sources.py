"""3.4's rejected-voice ranges on the master build: each range resolves to the passages
Carter approved, and `roles.rejected_voice` passes (it also runs, with the other review
checks, in test_review_sources.py)."""
import pytest

import registry
from checks import content
from registry import rejected_voice as rv
from tests.source_checks.conftest import needs_sources

pytestmark = [pytest.mark.sources, needs_sources]

# (title, first anchor) → passages in the range, as approved (NEEDS-CARTER B, 3.4).
COUNTS = {
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.v"): 1,
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.vi/from-p5"): 6,
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.xii"): 2,
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.xiii/from-p1-2"): 1,
    ("The Acts of the Disputation with the Heresiarch Manes", "vii.iii.xlvi/from-p1-3"): 1,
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
    ("Four Discourses Against the Arians", "xxi.ii.i.ii/part-p3"): 1,
    ("Defence Against the Arians", "xiii.ii.ii.ii/part-p82"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.i/part-p38"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p5"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p14"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p32"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p36"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p43"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p48"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p54"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p69"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p79"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p88"): 3,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p123"): 2,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p171"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p180"): 1,
    ("On the Councils of Ariminum and Seleucia", "xxii.ii.ii/part-p189"): 1,
    ("Letters of Athanasius", "xxv.iii.iv.xi/part-p23"): 3,
    ("The Historia Acephala", "xxv.ii.ii/part-p51"): 1,
    # 5.6a part 2, NPNF2-05: Eunomius in Gregory of Nyssa's Against Eunomius (the rule for
    # Jerome's opponents, Carter, 5 Dec 2026).
    ("Against Eunomius", "viii.i.iii.xiii"): 1,
    ("Against Eunomius", "viii.i.iii.xxiv"): 1,
    ("Against Eunomius", "viii.i.iii.xxxiii/q-p10"): 1,
    ("Against Eunomius", "viii.i.vi.iv/q-p11"): 1,
    ("Against Eunomius", "viii.i.vii.ii/q-p7"): 3,
    ("Against Eunomius", "viii.i.ix.iii"): 1,
}


def test_each_range_holds_the_approved_passages(built):
    documents = {d.id: registry.drop_removed(d) for docs in built.values() for d in docs}
    got = {(r.title, r.first_anchor): len(rv.expand(documents[r.document_id], r))
           for r in rv.load_ranges()}
    assert got == COUNTS


def test_roles_rejected_voice_passes_on_every_collection(built):
    assert {c: content.rejected_voice(c, docs) for c, docs in built.items()
            if content.rejected_voice(c, docs)} == {}
