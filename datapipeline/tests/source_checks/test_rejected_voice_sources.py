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
    # 5.6a, NPNF1-04: the opponents Augustine prints to answer them (Carter, 5 and 6 Dec 2026),
    # each part a range: (first anchor, passages).
    **{('On Baptism, Against the Donatists', a): 1 for a in (
        'v.iv.iv.ii', 'v.iv.v.iii/from-p1b', 'v.iv.viii.vi/from-p1b', 'v.iv.viii.viii',
        'v.iv.viii.ix', 'v.iv.viii.xi', 'v.iv.viii.xii', 'v.iv.viii.xiii', 'v.iv.viii.xiv',
        'v.iv.viii.xv', 'v.iv.viii.xvi', 'v.iv.viii.xvii', 'v.iv.viii.xviii',
        'v.iv.viii.xix', 'v.iv.viii.xx', 'v.iv.viii.xxi', 'v.iv.viii.xxii',
        'v.iv.viii.xxiii', 'v.iv.viii.xxiv', 'v.iv.viii.xxv', 'v.iv.viii.xxvi',
        'v.iv.viii.xxvii', 'v.iv.viii.xxviii', 'v.iv.viii.xxix', 'v.iv.viii.xxx',
        'v.iv.viii.xxxi', 'v.iv.viii.xxxii', 'v.iv.viii.xxxiii', 'v.iv.viii.xxxiv',
        'v.iv.viii.xxxv', 'v.iv.viii.xxxvi', 'v.iv.viii.xxxvii', 'v.iv.viii.xxxviii',
        'v.iv.viii.xxxix', 'v.iv.viii.xl', 'v.iv.viii.xli', 'v.iv.viii.xlii',
        'v.iv.viii.xliii', 'v.iv.viii.xliv', 'v.iv.ix.ii', 'v.iv.ix.iii', 'v.iv.ix.iv',
        'v.iv.ix.v', 'v.iv.ix.vi', 'v.iv.ix.vii', 'v.iv.ix.viii', 'v.iv.ix.ix',
        'v.iv.ix.x', 'v.iv.ix.xi', 'v.iv.ix.xii', 'v.iv.ix.xiii', 'v.iv.ix.xiv',
        'v.iv.ix.xv', 'v.iv.ix.xvi', 'v.iv.ix.xvii', 'v.iv.ix.xviii', 'v.iv.ix.xix',
        'v.iv.ix.xx', 'v.iv.ix.xxi', 'v.iv.ix.xxii', 'v.iv.ix.xxiii', 'v.iv.ix.xxiv',
        'v.iv.ix.xxv', 'v.iv.ix.xxvi', 'v.iv.ix.xxvii', 'v.iv.ix.xxviii', 'v.iv.ix.xxix',
        'v.iv.ix.xxx', 'v.iv.ix.xxxi', 'v.iv.ix.xxxii', 'v.iv.ix.xxxiii', 'v.iv.ix.xxxiv',
        'v.iv.ix.xxxv', 'v.iv.ix.xxxvi', 'v.iv.ix.xxxvii', 'v.iv.ix.xxxviii',
        'v.iv.ix.xxxix', 'v.iv.ix.xl', 'v.iv.ix.xli', 'v.iv.ix.xlii', 'v.iv.ix.xliii',
        'v.iv.ix.xliv', 'v.iv.ix.xlv', 'v.iv.ix.xlvi', 'v.iv.ix.xlvii', 'v.iv.ix.xlviii',
        'v.iv.ix.xlix',)},
    **{('Reply to Faustus the Manichaean', a): 1 for a in (
        'iv.ix.iii/from-p6', 'iv.ix.iv', 'iv.ix.v', 'iv.ix.vi', 'iv.ix.viii', 'iv.ix.ix',
        'iv.ix.x', 'iv.ix.xi', 'iv.ix.xii', 'iv.ix.xiii', 'iv.ix.xiv', 'iv.ix.xv',
        'iv.ix.xix', 'iv.ix.xxiii', 'iv.ix.xxvii', 'iv.ix.xxix', 'iv.ix.xxx', 'iv.ix.xxxi',)},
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
    **{('Answer to the Letters of Petilian, the Donatist', a): 1 for a in (
        'v.v.iii.x/from-p1b', 'v.v.iii.xvi/from-p1b', 'v.v.iii.xix/from-p1b',
        'v.v.iv.i/from-p2', 'v.v.iv.ii', 'v.v.iv.iii', 'v.v.iv.iv', 'v.v.iv.v',
        'v.v.iv.vi', 'v.v.iv.vii', 'v.v.iv.viii', 'v.v.iv.ix', 'v.v.iv.x', 'v.v.iv.xi',
        'v.v.iv.xii', 'v.v.iv.xiii', 'v.v.iv.xiv', 'v.v.iv.xv', 'v.v.iv.xvi',
        'v.v.iv.xvii', 'v.v.iv.xviii', 'v.v.iv.xix', 'v.v.iv.xx', 'v.v.iv.xxi',
        'v.v.iv.xxii', 'v.v.iv.xxiii', 'v.v.iv.xxiv', 'v.v.iv.xxv', 'v.v.iv.xxvi',
        'v.v.iv.xxvii', 'v.v.iv.xxviii', 'v.v.iv.xxix', 'v.v.iv.xxx', 'v.v.iv.xxxi',
        'v.v.iv.xxxii', 'v.v.iv.xxxiii', 'v.v.iv.xxxiv', 'v.v.iv.xxxv', 'v.v.iv.xxxvi',
        'v.v.iv.xxxvii', 'v.v.iv.xxxviii', 'v.v.iv.xxxix', 'v.v.iv.xl', 'v.v.iv.xli',
        'v.v.iv.xlii', 'v.v.iv.xliii', 'v.v.iv.xliv', 'v.v.iv.xlv', 'v.v.iv.xlvi',
        'v.v.iv.xlvii', 'v.v.iv.xlviii', 'v.v.iv.xlix', 'v.v.iv.l', 'v.v.iv.li',
        'v.v.iv.lii', 'v.v.iv.liii', 'v.v.iv.liv', 'v.v.iv.lv', 'v.v.iv.lvi',
        'v.v.iv.lvii', 'v.v.iv.lviii', 'v.v.iv.lix', 'v.v.iv.lx', 'v.v.iv.lxi',
        'v.v.iv.lxii', 'v.v.iv.lxiii', 'v.v.iv.lxiv', 'v.v.iv.lxv', 'v.v.iv.lxvi',
        'v.v.iv.lxvii', 'v.v.iv.lxviii', 'v.v.iv.lxix', 'v.v.iv.lxx', 'v.v.iv.lxxi',
        'v.v.iv.lxxii', 'v.v.iv.lxxiii', 'v.v.iv.lxxiv', 'v.v.iv.lxxv', 'v.v.iv.lxxvi',
        'v.v.iv.lxxvii', 'v.v.iv.lxxviii', 'v.v.iv.lxxix', 'v.v.iv.lxxx', 'v.v.iv.lxxxi',
        'v.v.iv.lxxxii', 'v.v.iv.lxxxiii', 'v.v.iv.lxxxiv', 'v.v.iv.lxxxv',
        'v.v.iv.lxxxvi', 'v.v.iv.lxxxvii', 'v.v.iv.lxxxviii', 'v.v.iv.lxxxix', 'v.v.iv.xc',
        'v.v.iv.xci', 'v.v.iv.xcii', 'v.v.iv.xciv', 'v.v.iv.xcv', 'v.v.iv.xcvi',
        'v.v.iv.xcvii', 'v.v.iv.xcviii', 'v.v.iv.xcix', 'v.v.iv.c', 'v.v.iv.ci',
        'v.v.iv.cii', 'v.v.iv.ciii', 'v.v.iv.civ', 'v.v.iv.cv', 'v.v.iv.cvi',
        'v.v.iv.cvii', 'v.v.iv.cviii', 'v.v.iv.cix', 'v.v.v.xiv/from-p2b',
        'v.v.v.xxi/from-p4b', 'v.v.v.xxii/from-p1b', 'v.v.v.xxvii/from-p1b',
        'v.v.v.xxvii/from-p1d', 'v.v.v.xxxi', 'v.v.v.xxxv/from-p3b',
        'v.v.v.xxxvi/from-p1b', 'v.v.v.xxxvi/from-p1d', 'v.v.v.li/from-p1b',
        'v.v.v.lii/from-p1b', 'v.v.v.liii/from-p1b', 'v.v.v.liv/from-p1b',)},
    ('Answer to the Letters of Petilian, the Donatist', 'v.v.iv.xciii'): 2,
    **{('Against the Epistle of Manichaeus Called Fundamental', a): 1 for a in (
        'iv.viii.xii', 'iv.viii.xii/from-p3', 'iv.viii.xiii', 'iv.viii.xiii/from-p3',
        'iv.viii.xiv', 'iv.viii.xvi/from-p2b',)},
    **{('Concerning the Nature of Good, Against the Manichaeans', a): 1 for a in (
        'iv.x.xliv/from-p2b', 'iv.x.xliv/from-p2d', 'iv.x.xlvi/from-p2b',
        'iv.x.xlviii/from-p2b',)},
    **{('Acts or Disputation Against Fortunatus the Manichaean', a): 1 for a in (
        'iv.vii.ii/from-p9', 'iv.vii.ii/from-p11', 'iv.vii.ii/from-p15',
        'iv.vii.ii/from-p21', 'iv.vii.ii/from-p23', 'iv.vii.ii/from-p25',
        'iv.vii.ii/from-p27', 'iv.vii.ii/from-p31', 'iv.vii.ii/from-p35',
        'iv.vii.ii/from-p37', 'iv.vii.ii/from-p39', 'iv.vii.ii/from-p41',
        'iv.vii.ii/from-p44', 'iv.vii.ii/from-p46', 'iv.vii.ii/from-p49',
        'iv.vii.ii/from-p51', 'iv.vii.ii/from-p55', 'iv.vii.ii/from-p58',
        'iv.vii.ii/from-p61', 'iv.vii.iii/from-p3', 'iv.vii.iii/from-p6',
        'iv.vii.iii/from-p9', 'iv.vii.iii/from-p25', 'iv.vii.iii/from-p29',
        'iv.vii.iii/from-p31', 'iv.vii.iii/from-p33', 'iv.vii.iii/from-p35',
        'iv.vii.iii/from-p38', 'iv.vii.iii/from-p40', 'iv.vii.iii/from-p43',
        'iv.vii.iii/from-p45', 'iv.vii.iii/from-p47', 'iv.vii.iii/from-p49',
        'iv.vii.iii/from-p52', 'iv.vii.iii/from-p54', 'iv.vii.iii/from-p56',
        'iv.vii.iii/from-p58', 'iv.vii.iii/from-p60',)},
    # 5.6a, NPNF1-05: the Pelagians Augustine quotes to answer them (Carter, 6 and 7 Dec 2026),
    # each part a range: (first anchor, passages).
    **{('On the Proceedings of Pelagius', a): 1 for a in (
        'xiv.vi/from-p2b', 'xiv.ix/from-p2b', 'xiv.xvii/from-p2b', 'xiv.xx/from-p2b',
        'xiv.xxviii/from-p2b', 'xiv.xxxii/from-p2b', 'xiv.xxxiii/from-p2b',
        'xiv.xxxiv/from-p2b', 'xiv.xxxvi/from-p2b', 'xiv.xlvii/from-p2b',
        'xiv.lviii/from-p2b',)},
    **{('On the Grace of Christ, and on Original Sin', a): 1 for a in (
        'xv.iii.ii/from-p2b', 'xv.iii.v/from-p2b', 'xv.iii.viii/from-p2b',
        'xv.iii.viii/from-p2d', 'xv.iii.xi/from-p2b', 'xv.iii.xix/from-p2b',
        'xv.iii.xxiii/from-p2b', 'xv.iii.xxiii/from-p2d', 'xv.iii.xxiv/from-p2b',
        'xv.iii.xxiv/from-p2d', 'xv.iii.xxix/from-p2b', 'xv.iii.xxxiii',
        'xv.iii.xxxiii/from-p2c', 'xv.iii.xxxiv/from-p2b', 'xv.iii.xxxviii',
        'xv.iii.xxxix', 'xv.iii.xl', 'xv.iii.xl/from-p2c', 'xv.iii.xli', 'xv.iii.xlii',
        'xv.iii.xlii/from-p2c', 'xv.iii.xliii/from-p2b', 'xv.iii.xlv', 'xv.iii.xlvii',
        'xv.iv.iii/from-p2b', 'xv.iv.iii/from-p2d', 'xv.iv.v/from-p2b',
        'xv.iv.vi/from-p2b', 'xv.iv.xiv/from-p2b', 'xv.iv.xx/from-p2b',
        'xv.iv.xxvi/from-p2b', 'xv.iv.xxx/from-p2b',)},
    **{('Against Two Letters of the Pelagians', a): 1 for a in (
        'xviii.iii.iv/from-p2b', 'xviii.iii.ix/from-p2b', 'xviii.iii.x', 'xviii.iii.xii',
        'xviii.iii.xxvi', 'xviii.iii.xxix/from-p2b', 'xviii.iii.xxx', 'xviii.iii.xxxvi',
        'xviii.iii.xxxix', 'xviii.iii.xl', 'xviii.iii.xlii/from-p2b', 'xviii.iv.v',
        'xviii.iv.x/from-p2b', 'xviii.iv.x/from-p2d', 'xviii.v.ii', 'xviii.v.iv',
        'xviii.v.xiv', 'xviii.v.xvii/from-p2b', 'xviii.vi.ii/from-p2b',
        'xviii.vi.ii/from-p2d', 'xviii.vi.ii/from-p2f', 'xviii.vi.ii/from-p5',
        'xviii.vi.ii/from-p8b', 'xviii.vi.xx/from-p2b',)},
    **{('On Man’s Perfection in Righteousness', a): 1 for a in (
        'xiii.v', 'xiii.vii', 'xiii.viii', 'xiii.ix', 'xiii.x', 'xiii.xi', 'xiii.xii',
        'xiii.xiii', 'xiii.xiv', 'xiii.xv', 'xiii.xvi', 'xiii.xvii', 'xiii.xviii',
        'xiii.xix', 'xiii.xx/from-p2b', 'xiii.xx/from-p2d', 'xiii.xxvii/from-p2b',
        'xiii.xlvii/from-p2b',)},
    **{('On Nature and Grace', a): 1 for a in (
        'xii.xii/from-p2b', 'xii.xii/from-p2d', 'xii.xii/from-p2f', 'xii.xv/from-p2b',
        'xii.xv/from-p2d', 'xii.xv/from-p2f', 'xii.xvi/from-p2b', 'xii.xx/from-p2b',
        'xii.xxv/from-p2b', 'xii.xxvii/from-p2b', 'xii.xxvii/from-p2d',
        'xii.xxxiii/from-p3b', 'xii.xxxiii/from-p3d', 'xii.xxxvii/from-p2b',
        'xii.xxxvii/from-p2d', 'xii.xxxviii/from-p2b', 'xii.xlvi', 'xii.xlvii/from-p2b',
        'xii.xlviii/from-p2b', 'xii.xlviii/from-p2d', 'xii.lii/from-p2b', 'xii.liii',
        'xii.lv/from-p2b', 'xii.lvi/from-p2b', 'xii.lvi/from-p2d', 'xii.lvii/from-p2b',
        'xii.lvii/from-p2d', 'xii.lvii/from-p2f', 'xii.lix/from-p2b', 'xii.lx/from-p2b',
        'xii.lxi/from-p2b', 'xii.lxiii/from-p2b', 'xii.lxiv/from-p2b',
        'xii.lxvii/from-p2b', 'xii.lxviii/from-p2b', 'xii.lxx/from-p2b',)},
    **{('On the Soul and Its Origin', a): 1 for a in (
        'xvii.iv.vi/from-p2b', 'xvii.iv.vii/from-p2b', 'xvii.iv.viii/from-p2b',
        'xvii.iv.ix/from-p2b', 'xvii.iv.xiii/from-p2b', 'xvii.iv.xxvi/from-p2b',
        'xvii.iv.xxviii', 'xvii.v.viii/from-p2b', 'xvii.v.viii/from-p2d',
        'xvii.v.xi/from-p2b', 'xvii.v.xiii/from-p2b', 'xvii.v.xiv/from-p2b',
        'xvii.v.xv/from-p2b', 'xvii.v.xvi/from-p2b', 'xvii.vi.iv', 'xvii.vi.iv/from-p2c',
        'xvii.vi.vii/from-p2b', 'xvii.vii.ii/from-p2b', 'xvii.vii.xx/from-p2b',
        'xvii.vii.xx/from-p2d', 'xvii.vii.xxi', 'xvii.vii.xxvii/from-p2b',
        'xvii.vii.xxxvii/from-p2b',)},
    **{('On the Merits and Forgiveness of Sins, and on the Baptism of Infants', a): 1 for a in (
        'x.v.ii', 'x.v.v/from-p2b',)},
    **{('On Marriage and Concupiscence', a): 1 for a in (
        'xvi.vi.viii/from-p2b', 'xvi.vi.xiii/from-p2b', 'xvi.vi.xiii/from-p2d',
        'xvi.vi.xiii/from-p2f', 'xvi.vi.xiii/from-p2h', 'xvi.vi.xiv/from-p2b',
        'xvi.vi.xvii/from-p2b', 'xvi.vi.xvii/from-p2d', 'xvi.vi.xviii/from-p2b',
        'xvi.vi.xx', 'xvi.vi.xxii/from-p2b', 'xvi.vi.xxiv/from-p2b', 'xvi.vi.xxvi',
        'xvi.vi.xxvii/from-p2b', 'xvi.vi.xxviii/from-p2b', 'xvi.vi.xxviii/from-p2d',
        'xvi.vi.xxxv/from-p2b', 'xvi.vi.xxxix', 'xvi.vi.xl', 'xvi.vi.xli/from-p2b',
        'xvi.vi.xlii', 'xvi.vi.xlv/from-p2b', 'xvi.vi.xlviii/from-p2b', 'xvi.vi.l',
        'xvi.vi.liv', 'xvi.vi.lvi/from-p2b', 'xvi.vi.lviii',)},
    # 5.6a, NPNF1-06: Maximinus, whom Sermon XC answers (Carter, 7 Dec 2026),
    # each part a range: (first anchor, passages).
    **{('Sermons on Selected Lessons of the New Testament', a): 1 for a in (
        'vii.xcii/from-p13b',)},
    # 5.6a part 2, NPNF2-06: Jovinian, Helvidius and Origen in Jerome (Carter, 5 Dec 2026).
    ("The Perpetual Virginity of Blessed Mary", "vi.v/ch-p15"): 1,
    ("The Perpetual Virginity of Blessed Mary", "vi.v/ch-p48"): 1,
    ("The Perpetual Virginity of Blessed Mary", "vi.v/ch-p61"): 1,
    ("To Pammachius Against John of Jerusalem", "vi.viii/ch-p89"): 2,
    ("Letters of Jerome", "v.CXXIV/q-p24"): 7,
    ("Letters of Jerome", "v.CXXIV/after-p50"): 2,
    ("Against Jovinianus", "vi.vi.I/ch-p24"): 1,
    ("Against Jovinianus", "vi.vi.I/ch-p25/q-p32"): 1,
    ("Against Jovinianus", "vi.vi.II/ch-p7"): 1,
    ("Against Jovinianus", "vi.vi.II/ch-p77"): 1,
    ("Against Jovinianus", "vi.vi.II/ch-p214"): 1,
    ("Against Jovinianus", "vi.vi.II/ch-p218"): 1,
    ("Against Jovinianus", "vi.vi.II/ch-p225"): 1,
    # 5.6a part 2, NPNF2-09: the Blasphemy of Sirmium and Arius's letter in Hilary (Carter,
    # 6 Dec 2026).
    ("De Synodis", "ii.iv.ii/s-p18"): 1,
    ("De Trinitate", "ii.v.ii.iv/s-p44"): 2,
    ("De Trinitate", "ii.v.ii.vi/s-p8"): 2,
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
