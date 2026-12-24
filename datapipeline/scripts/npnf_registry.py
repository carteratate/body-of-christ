"""Registry changes for the NPNF volumes 5.6a adds to the Church Fathers (corpus-cleanup
5.6a, #205), generated from a build.

    cd datapipeline
    python3 scripts/npnf_registry.py [--today YYYY-MM-DD] [--dry-run]

For each document `ingest.church_fathers.NPNF_WORKS` builds:

- registers its work in works.json under its source key (`npnf208.xml#ix`), so its
  document ID is frozen, with its rule A record (`RULE_A`);
- gives its volume's rights-inventory row one row per built work, each marked built
  (document ID filled in, `planned_for` cleared); the volume's row carries the shared
  facts, as 5.2 wrote it;
- adds passage rows for its passages (`registry.reconcile`, item 5.6a);
- writes, in place of the entries 5.6a wrote before, numbered from rm-11501 (5.6a's block):
  - a `passage` entry for each passage of the letters `EXCLUDED` lists (rule A, or a
    duplicate of a letter built elsewhere), with the reason, detail and tombstone given
    there (never shown: the letters were never published); `RETIRED_IDS` are never given;
  - rule G, through `scripts/editorial_removals.py` (`item="5.6a"`): a `span` entry for
    each bracketed comparison with the English Bibles cut from the text, and a `class`
    entry counting each document's head lines (number and title lines the label carries);
  - rule E: a `span` entry for each paragraph `church_fathers.NOT_ENGLISH` cuts;
  - 1.10b's `class` entry counting each document's notes;
- copies the translator's authenticity judgments from his notes (`JUDGMENTS`) into each
  work's `attribution.editorial_judgments`, rule G's "judgments first".

Writes the registry only when it validates. Then, as for any adapter change:

    python3 scripts/document_facts_registry.py
    python3 scripts/source_sites.py
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
from collections import Counter
from datetime import date

DATAPIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if DATAPIPELINE not in sys.path:
    sys.path.insert(0, DATAPIPELINE)

import registry  # noqa: E402
import rights_inventory  # noqa: E402
from ingest import church_fathers, editorial, npnf203, npnf211  # noqa: E402
from scripts import editorial_removals as er  # noqa: E402

ITEM = "5.6a"
# 5.6a's removal IDs: rm-11501 to rm-11999, then rm-13001 to rm-15999 once those ran out
# (Carter, 26 Nov 2026; rm-12001 to rm-12999 are 5.4's and 5.6c's). Within the second
# block, rm-13001 to rm-13299 are Leo's and Gregory the Great's (#519) and rm-13301 to
# rm-13699 Ambrose's (#523); Pseudo-Dionysius takes rm-13701 to rm-13999, Chrysostom
# rm-14001 onward.
# 5.6a's blocks in order, Pseudo-Dionysius's (rm-13701 to rm-13999) last; Chrysostom takes
# rm-14001 onward in his own PR.
# NPNF1-09's PR allocates only from its own range, 300 of Chrysostom's for each of his six
# volumes (rm-14001 to rm-14299), so it never continues the blocks above; at merge it
# joins them. NPNF1-10's PR, stacked on NPNF1-09's, allocates from rm-14301 to rm-14599;
# NPNF1-11's, stacked on NPNF1-10's, from rm-14601 to rm-14899; NPNF1-12's, stacked on
# NPNF1-11's, from rm-14901 to rm-15199; NPNF1-13's, stacked on NPNF1-12's, from rm-15201
# to rm-15499; NPNF1-14's, stacked on NPNF1-13's, from rm-15501 to rm-15800.
# 5.6a's second part (Athanasius, Ephrem and Aphrahat, Jerome, Hilary, John Damascene,
# Gregory of Nyssa, Cassian, Vincent of Lérins) takes rm-17001 to rm-17999 (Carter, 3 Dec
# 2026), each volume its own range: NPNF2-04 rm-17001 to rm-17399, NPNF2-13 rm-17401 to
# rm-17499, NPNF2-06 (Jerome) from rm-17501, continuing into part 2's second block,
# rm-20001 to rm-21999 (Carter, 5 Dec 2026; rm-18001 to rm-19999 is Augustine's).
# Augustine's NPNF1 volumes, Chrysostom's discourses on Lazarus and Matthew's four missing
# homilies take rm-18001 to rm-19999 (Carter, 5 Dec 2026), 300 for each Augustine volume:
# NPNF1-01 rm-18001 to rm-18299, NPNF1-04 rm-18301 to rm-18599, NPNF1-05 rm-18601 to
# rm-18899, NPNF1-06 rm-18901 to rm-19199, NPNF1-07 rm-19201 to rm-19499, NPNF1-08
# rm-19501 to rm-19799, and the two Chrysostom additions rm-19801 to rm-19999 (the
# discourses on Lazarus rm-19801 to rm-19900, Matthew's four homilies rm-19901 to rm-19999).
# 5.6a part 2's NPNF2-09 (Hilary, John of Damascus) took rm-20001 to rm-20399.
# 5.6a part 2's NPNF2-05 (Gregory of Nyssa) took rm-20401 to rm-20799, after NPNF2-09's.
# NPNF1-05 (Augustine's anti-Pelagian writings) took rm-18601 to rm-18899.
# NPNF1-06 (Augustine's Sermon on the Mount, Harmony and Sermons) took rm-18901 to rm-19199.
# NPNF1-07 (Augustine's Tractates on John, homilies on 1 John, Soliloquies) took rm-19201 to rm-19499.
# NPNF1-08 (Augustine's Expositions on the Psalms) took rm-19501 to rm-19799.
# NPNF1-10's four homilies put back (Chrysostom) took rm-19901 to rm-19999.
# The follow-up correcting Basil's mislabelled Letters 348, 342 and 347 took rm-21201 to rm-21299.
# NPNF2-11 (Vincent of Lérins and John Cassian, 5.6a part 2) took rm-20801 to rm-21199.
# Sulpicius Severus (NPNF2-11's first part) took rm-21301 to rm-21599.
# ANF IX's Aristides and Scillitan martyrs (5.6a) took rm-21601 to rm-21699.
# ANF III's Tertullian (5.6a) took rm-21701 to rm-21799.
# Bede's Ecclesiastical History (5.6a) took rm-21801 to rm-21899.
# NPNF2-03's Jerome, Gennadius and Anastasius (5.6a) took rm-21901 to rm-21910.
# NPNF2-03's Rufinus (5.6a) took rm-21911 to rm-21930.
# NPNF2-02's Socrates and Sozomen (5.6a, the sweep's section 5) took rm-22001 to rm-22999
# (Carter, 9 Dec 2026). Irenaeus's Demonstration (Robinson, 1920; 5.6a) took rm-23001
# to rm-23099.
# NPNF2-03's Theodoret (5.6a) takes rm-21931 to rm-21999 (Carter, 10 Dec 2026).
IDS = ((21931, 21999), (22001, 22999), (23001, 23099))
COLLECTION = "church-fathers"
NOTE_RULE = "common._p_text_without_notes"
NOTE_DETAIL = ("Translator and editor footnotes (ThML <note>) printed inline in the passages; "
               "only their count is kept, as editor_note_count.")
R1_ADDENDUM = "docs/research/R1-rule-a-dating.md, 5.6a addendum (Basil)"
QUASTEN = "Quasten, Patrología II (BAC 1978)"

T_NOT_CHRISTIAN = "Removed because its author was not a Christian."
R1_AMBROSE = R1_ADDENDUM.replace("(Basil)", "(Ambrose)")
T_JULIAN = ("Removed because this letter is in the name of the emperor Julian, who had "
            "abandoned the faith.")
_LIBANIUS = ("Rule A: a letter of Libanius, the pagan sophist, to Basil; its author was not a "
             "Christian (Quasten, p. 245: \"un pagano declarado\").")
# Letter 8 ("To the Caesareans"), now given to Evagrius Ponticus, stays under Carter's
# decision of 24 Nov 2026 (Decision log "Basil's Letter 8 (5.6a)"), labelled as his. The
# removal IDs it had, rm-11522 to rm-11531, are retired, never given again.
RETIRED_IDS = frozenset(f"rm-{n}" for n in range(11522, 11532))
T_STAGIRIUS = ("Removed because its author, the sophist Stagirius, is not known to have "
               "been a Christian.")
T_DUPLICATE = ("Removed because this letter is Gregory of Nazianzus's Letter 66, which "
               "TheoCorpus gives in his own Select Letters.")
T_EPHREM_HYMN = ("Removed because this hymn is Ephrem's Hymn XIII on the Nativity, which "
                 "TheoCorpus gives among his Hymns on the Nativity.")
T_EUTYCHES = ("Removed because the Church condemned Eutyches by name, and TheoCorpus leaves "
              "out every work of an author it has condemned by name.")
CONSTANTINOPLE_II = {"issuer": "Second Council of Constantinople", "date": "0553-06-02",
                     "act": "anathema 11", "citation": "https://www.newadvent.org/fathers/3812.htm"}
# The Council of Sardica's encyclical (343), which deposed and anathematised by name the
# leaders of the Eastern bishops who met at Philippopolis (NPNF2-09's cut creed).
SARDICA = {"issuer": "Council of Sardica", "date": "0343-01-01",
           "act": "encyclical letter: Theodore of Heraclea, Narcissus of Neronias, Acacius of "
                  "Caesarea, Stephen of Antioch, Ursacius, Valens, Menophantus and George "
                  "deposed and anathematised",
           "citation": "Athanasius, Defence Against the Arians 49 (NPNF2-04)"}
R1_LEO_GREGORY = R1_ADDENDUM.replace("(Basil)", "(Leo and Gregory the Great)")
R1_CHRYSOSTOM = R1_ADDENDUM.replace("(Basil)", "(Chrysostom, NPNF1-09)")
R1_CHRYSOSTOM_110 = R1_ADDENDUM.replace("(Basil)", "(Chrysostom, NPNF1-10)")
R1_CHRYSOSTOM_111 = R1_ADDENDUM.replace("(Basil)", "(Chrysostom, NPNF1-11)")
R1_CHRYSOSTOM_112 = R1_ADDENDUM.replace("(Basil)", "(Chrysostom, NPNF1-12)")
R1_CHRYSOSTOM_113 = R1_ADDENDUM.replace("(Basil)", "(Chrysostom, NPNF1-13)")
R1_CHRYSOSTOM_114 = R1_ADDENDUM.replace("(Basil)", "(Chrysostom, NPNF1-14)")
R1_ATHANASIUS = R1_ADDENDUM.replace("(Basil)", "(Athanasius, NPNF2-04)")
R1_SULPICIUS = R1_ADDENDUM.replace("(Basil)", "(Sulpicius Severus, NPNF2-11)")
T_PELAGIUS = ("Removed because scholars assign this letter to Pelagius or his circle, whom the "
              "Church condemned by name, and TheoCorpus leaves out every work of an author "
              "it has condemned by name.")
# Pope Zosimus's Epistula tractoria (418), after the Council of Carthage, condemning
# Pelagius and Caelestius by name. Its day is not known: the date is the month's first.
ZOSIMUS = {"issuer": "Pope Zosimus", "date": "0418-06-01",
           "act": "Epistula tractoria, condemning Pelagius and Caelestius by name",
           "citation": "Denzinger-Hünermann 231"}
R1_ANF09 = R1_ADDENDUM.replace("(Basil)", "(Aristides and the Scillitan martyrs, ANF IX)")
QUASTEN_I = "Quasten, Patrología I (BAC 1961)"
R1_TERTULLIAN = R1_ADDENDUM.replace("(Basil)", "(Tertullian, ANF III)")
QUASTEN_I_T = "Quasten, Patrología I (BAC 1961), Tertullian"
R1_AUGUSTINE_101 = R1_ADDENDUM.replace("(Basil)", "(Augustine, NPNF1-01)")
R1_AUGUSTINE_104 = R1_ADDENDUM.replace("(Basil)", "(Augustine, NPNF1-04)")
R1_HILARY = R1_ADDENDUM.replace("(Basil)", "(Hilary and John of Damascus, NPNF2-09)")
R1_BEDE = R1_ADDENDUM.replace("(Basil)", "(Bede)")
R1_IRENAEUS = "docs/research/R1-rule-a-dating.md, table: Irenaeus, born; Doctor 2022"
R1_NPNF203 = R1_ADDENDUM.replace("(Basil)", "(Jerome, Gennadius and Anastasius, NPNF2-03)")
R1_NYSSA = R1_ADDENDUM.replace("(Basil)", "(Gregory of Nyssa, NPNF2-05)")
T_NYSSA = ("Removed because this letter is Gregory of Nyssa's {}, which TheoCorpus gives among "
           "his own works.")
R1_AUGUSTINE_105 = R1_ADDENDUM.replace("(Basil)", "(Augustine, NPNF1-05)")
R1_AUGUSTINE_106 = R1_ADDENDUM.replace("(Basil)", "(Augustine, NPNF1-06)")
R1_AUGUSTINE_107 = R1_ADDENDUM.replace("(Basil)", "(Augustine, NPNF1-07)")
R1_AUGUSTINE_108 = R1_ADDENDUM.replace("(Basil)", "(Augustine, NPNF1-08)")
T_LUCIFERIAN = ("Removed because this letter is a forgery by a follower of Lucifer of "
                "Cagliari's schism, who was not in communion with the Church when he wrote "
                "it.")
T_EUSEBIUS = ("Removed because the Second Council of Nicaea judged its author, Eusebius of "
              "Caesarea, a patron of the heresy of Arius.")
T_DEPOSITION = ("Removed because TheoCorpus gives this letter of Alexander of Alexandria in "
                "its Ante-Nicene Fathers translation.")
NICAEA_II = {"issuer": "Second Council of Nicaea", "date": "0787-10-06",
             "act": "Session VI, refuting the iconoclast definition: Eusebius 'noted "
                    "throughout the whole Catholic Church as a patron of the heresy of Arius'",
             "citation": "Mendham, The Seventh General Council (1850), p. 346"}
# The letters 5.6a takes out, by div: (reason, detail, tombstone, Church act).
EXCLUDED = {
    # NPNF2-02: nothing read here leaves under rule A.
    "npnf202.xml": {},
    # NPNF1-01: the four pagans' letters Augustine's collection keeps; the Christians'
    # stay, credited to their writers (Carter, 5 Dec 2026).
    "npnf101.xml": {
        "vii.1.XVI": ("rule-a",
                      "Rule A: a letter of Maximus of Madaura, the pagan grammarian, to "
                      "Augustine, defending the gods of the city against the martyrs; its "
                      f"author was not a Christian ({R1_AUGUSTINE_101}).",
                      T_NOT_CHRISTIAN, None),
        **{div: ("rule-a",
                 "Rule A: a letter of Nectarius, a pagan citizen of Calama, pleading for his "
                 "town after the riot against the church there (Augustine's Letters XCI and "
                 f"CIV answer him); its author was not a Christian ({R1_AUGUSTINE_101}).",
                 T_NOT_CHRISTIAN, None) for div in ("vii.1.XC", "vii.1.CIII")},
        "vii.1.CXXXV": ("rule-a",
                        "Rule A: a letter of Volusianus, a pagan senator, to Augustine, "
                        "asking him to answer his doubts of the faith; he was baptized only "
                        f"when dying, in 437, and was not a Christian when he wrote "
                        f"({R1_AUGUSTINE_101}).",
                        T_NOT_CHRISTIAN, None),
    },
    # NPNF1-04: the opponents the works print to answer them stay, credited, with the
    # rejected voice (Carter, 5 Dec 2026); nothing is taken out.
    "npnf104.xml": {},
    # NPNF1-05: likewise the Pelagians the works quote to answer them (Carter, 6 and 7 Dec
    # 2026); nothing is taken out.
    "npnf105.xml": {},
    # NPNF1-06: Augustine's own works throughout; nothing is taken out.
    "npnf106.xml": {},
    # NPNF1-07: Augustine's own works throughout; nothing is taken out.
    "npnf107.xml": {},
    # NPNF1-08: Augustine's own work throughout; nothing is taken out.
    "npnf108.xml": {},
    # NPNF1-09: Chrysostom is a Doctor, and the one other writer, Pope Innocent I, wrote
    # in communion.
    "npnf109.xml": {},
    # NPNF1-10: Chrysostom's homilies on Matthew alone.
    "npnf110.xml": {},
    # NPNF1-11: Chrysostom's homilies on Acts and Romans alone.
    "npnf111.xml": {},
    # NPNF1-12: Chrysostom's homilies on First and Second Corinthians alone.
    "npnf112.xml": {},
    # NPNF1-13: Chrysostom's commentary on Galatians and homilies on Ephesians to Philemon.
    "npnf113.xml": {},
    # NPNF1-14: Chrysostom's homilies on John and Hebrews.
    "npnf114.xml": {},
    # NPNF2-07: Cyril and Gregory of Nazianzus are Doctors, and the volume prints no
    # letter by another writer.
    "npnf207.xml": {},
    # NPNF2-10: the Memorial of Symmachus, the pagan prefect, which Ambrose's Letter XVIII
    # answers.
    "npnf210.xml": {
        "v.iii": ("rule-a", "Rule A: the Memorial of Symmachus, prefect of Rome, who wrote it "
                            "for the senate's pagans to restore the Altar of Victory; its "
                            f"author was not a Christian ({R1_AMBROSE}).",
                  T_NOT_CHRISTIAN, None),
    },
    # Parker's Dionysius: nothing leaves under rule A (Letter XI's later forger, like the
    # corpus's own writer, is presumed in communion).
    "dionysius-works.xml": {},
    # Bede, a Doctor: nothing leaves under rule A.
    "bede-history.xml": {},
    # Irenaeus, a Doctor (Francis, 2022): nothing leaves under rule A.
    "irenaeus-demonstr.xml": {},
    # NPNF2-03: nothing read here leaves under rule A. Rufinus's works after 401 and
    # Theodoret's writings against Cyril and Ephesus (the Counter-statements, letters 151 to
    # 182) are not read (`ingest.npnf203`; Carter, 9 Dec 2026).
    "npnf203.xml": {},
    "npnf208.xml": {
        **{div: ("rule-a",
                 "Rule A: a letter in the name of the emperor Julian, who had abandoned the "
                 "faith, by the testimony of the Fathers; Quasten calls the correspondence "
                 f"spurious ({QUASTEN}, p. 248), and errors fall toward exclusion (R1).",
                 T_JULIAN, None)
           for div in ("ix.xl", "ix.xli")},
        **{div: ("rule-a", _LIBANIUS, T_NOT_CHRISTIAN, None)
           for div in ("ix.cccxxxi", "ix.cccxxxiii", "ix.cccxxxv", "ix.cccxxxvi",
                       "ix.cccxxxviii", "ix.cccxl", "ix.cccxli", "ix.cccxliv",
                       "ix.cccxlvii", "ix.cccxlix", "ix.cccl", "ix.ccclii", "ix.cccliii")},
        # Letter 347, printed as Libanius's, is the sophist Stagirius's letter to Gregory of
        # Nyssa (Pasquali 26), to which Letter 348, Gregory's, replies (Silvas, 2007): it
        # stays out, Stagirius being possibly not a Christian (Carter, 7 Dec 2026).
        "ix.cccxlii": ("rule-a",
                       "Rule A: a letter of the sophist Stagirius to Gregory of Nyssa (Pasquali, "
                       "Letter 26), transmitted among Basil's letters as Libanius's; Silvas "
                       "(Gregory of Nyssa: The Letters, 2007) calls Stagirius possibly not a "
                       "Christian, and errors fall toward exclusion (R1; Carter, 7 Dec 2026).",
                       T_STAGIRIUS, None),
        # Letter 167 is Gregory of Nazianzus's Letter 66 (Fedwick), which NPNF2-07 prints in
        # his Select Letters (iv.iv.iii.v): one copy only, Gregory's (Carter, 24 Nov 2026).
        # Letters 189 and 16 are Gregory of Nyssa's On the Holy Trinity, to Eustathius, and a
        # passage of his Against Eunomius X, given from NPNF2-05 among his own works (Carter,
        # 7 Dec 2026, as Letter 167).
        "ix.cxc": ("duplicate",
                   "Basil's Letter 189 is a shorter version of Gregory of Nyssa's On the Holy "
                   "Trinity, to Eustathius (Mercati; Quasten, Patrología II, p. 289), given from "
                   "NPNF2-05 (Wilson) among his works; this copy in Jackson's translation is "
                   "retired (Carter, 7 Dec 2026).",
                   T_NYSSA.format("On the Holy Trinity, to Eustathius"), None),
        "ix.xvii": ("duplicate",
                    "Basil's Letter 16 is a passage of Gregory of Nyssa's Against Eunomius, Book "
                    "X, section 1, given from NPNF2-05 (Ogle and Wilson) in that work; this copy "
                    "in Jackson's translation is retired (Carter, 7 Dec 2026).",
                    T_NYSSA.format("Against Eunomius (Book X)").replace("this letter is",
                                                                         "this letter is a passage of"),
                    None),
        "ix.clxviii": ("duplicate",
                       "Basil's Letter 167 is Gregory of Nazianzus's Letter 66 to Eusebius of "
                       "Samosata, given from his own Select Letters (NPNF2-07, Browne and "
                       "Swallow, document Select Letters, letter iv.iv.iii.v); this copy in "
                       "Jackson's translation is retired (Carter, 24 Nov 2026).",
                       T_DUPLICATE, None),
    },
    # NPNF2-12: Eutyches's letter to Leo (Letter XXI). The other letters to Leo are by
    # writers in communion when they wrote (R1, 5.6a addendum (Leo and Gregory the Great)).
    "npnf212.xml": {
        "ii.iv.xxi": ("rule-a",
                      "Rule A, limit 1: a letter of Eutyches, condemned by name, Second "
                      f"Council of Constantinople (553), anathema 11 ({R1_LEO_GREGORY}).",
                      T_EUTYCHES, CONSTANTINOPLE_II),
    },
    # NPNF2-13: the Epiphany's Hymn II is the Nativity's Hymn XIII in Johnston's version
    # (Gwynn: "Nearly identical"); one copy only, the Nativity's (Carter, 5 Dec 2026).
    "npnf213.xml": {
        "iii.vi.iii": ("duplicate",
                       "Ephrem's Hymn II for the Epiphany is his Hymn XIII on the Nativity in "
                       "another version (Gwynn's note on it); the Nativity's copy, in Morris's "
                       "translation, stays, and this one is retired (Carter, 5 Dec 2026).",
                       T_EPHREM_HYMN, None),
    },
    # NPNF2-04: the two letters to Lucifer of Cagliari, which Saltet showed to be a
    # Luciferian's forgeries (Carter, 4 Dec 2026).
    "npnf204.xml": {
        div: ("rule-a", "Rule A: a forgery in Athanasius's name by a Luciferian, a member of "
                        "Lucifer of Cagliari's schism, which the testimony of the Fathers "
                        "(Jerome, Dialogue against the Luciferians) places outside the "
                        "Church, so not in communion when he wrote it "
                        f"(Saltet, in {QUASTEN}, pp. 69-70; Carter, 4 Dec 2026; "
                        f"{R1_ATHANASIUS}).",
              T_LUCIFERIAN, None)
        for div in ("xxv.iii.iv.v", "xxv.iii.iv.vi")},
}
# Whole documents 5.6a builds only to record them as left out, by source key: (reason,
# detail, tombstone, Church act).
EXCLUDED_DOCUMENTS = {
    # NPNF2-11's doubtful letters of Sulpicius Severus: the two to his sister Claudia are
    # Pelagius's and his circle's (Quasten, after Greshake), left out under rule A, limit 1
    # (Carter, 7 Dec 2026).
    "church-fathers/npnf211.xml#ii.v.ii": (
        "rule-a", "Rule A, limit 1: the letter to Claudia on virginity, transmitted among "
                  "Sulpicius Severus's doubtful letters (Halm, CSEL 1, 224-250), is among "
                  "Pelagius's certain works (Quasten, Patrología III (BAC 1981), pp. 562-563, "
                  "after Greshake, Gnade als konkrete Freiheit (1972), pp. 311-312; Plinval). "
                  f"Left out by Carter's decision of 7 Dec 2026 ({R1_SULPICIUS}).",
        T_PELAGIUS, ZOSIMUS),
    "church-fathers/npnf211.xml#ii.v.i": (
        "rule-a", "Rule A, limit 1: the letter to Claudia on the Last Judgment, transmitted "
                  "among Sulpicius Severus's doubtful letters (Halm, CSEL 1, 219-223), is "
                  "among the writings close to Pelagius (Quasten, Patrología III (BAC 1981), "
                  "p. 563, after Greshake, Gnade als konkrete Freiheit (1972), pp. 311-312). "
                  f"Left out by Carter's decision of 7 Dec 2026 ({R1_SULPICIUS}).",
        T_PELAGIUS, ZOSIMUS),
    "church-fathers/npnf204.xml#ix.ii": (
        "rule-a", "Rule A: Eusebius of Caesarea's letter to his church on the Council of "
                  "Nicaea. The Second Council of Nicaea calls him a patron of Arius's heresy, "
                  "as for his quotations in the Catena Aurea (rm-10625); left out by Carter's "
                  f"decision of 3 Dec 2026 ({R1_ATHANASIUS}).",
        T_EUSEBIUS, NICAEA_II),
    "church-fathers/npnf204.xml#viii.ii": (
        "duplicate", "Alexander of Alexandria's encyclical deposing Arius, with his letter to "
                     "the clergy of Alexandria and the Mareotis: the corpus gives both in "
                     "Hawkins's translation (ANF vol. 6, document Epistles on the Arian Heresy "
                     "and the Deposition of Arius); this copy in Robertson's is left out "
                     "(Carter, 4 Dec 2026).",
        T_DEPOSITION, None),
}

# Each document's rule A record (works.json `rule_a`), by works.json work_id. Basil is a
# Doctor of the Church, so limit 2 passes every work of his whatever its date: his letters
# from before his baptism (357 or 358) need no dating. Dates are ISO with the day unknown,
# as 3.1's are: written about 375, preached before 370 (Quasten).
_DOCTOR = "Basil is a Doctor of the Church: limit 2 passes his works whatever their date"
_BASIL_RULE_A = {
    "applies": True, "communion_start": "0357-01-01", "communion_end": None,
    "chronology_source": f"{QUASTEN}, pp. 224-249 (Quasten's vol. III in English)",
    "church_acts": [], "decision": "include"}
_DOCTOR_207 = ("{} is a Doctor of the Church: limit 2 passes his works whatever their date "
               f"({R1_ADDENDUM.replace('(Basil)', '(Cyril and Gregory of Nazianzus)')}).")
_DOCTOR_210 = {"applies": True, "communion_start": None, "communion_end": None,
               "work_date": None, "chronology_source": None, "church_acts": [],
               "decision": "include",
               "decision_basis": "Ambrose is a Doctor of the Church: limit 2 passes his works "
                                 f"whatever their date ({R1_AMBROSE})."}
_DOCTOR_RULE_A = {"applies": True, "communion_start": None, "communion_end": None,
                  "work_date": None, "chronology_source": None, "church_acts": [],
                  "decision": "include"}
_DOCTOR_212 = ("{} is a Doctor of the Church: limit 2 passes his works whatever their date "
               f"({R1_LEO_GREGORY})")
R1_DIONYSIUS = R1_ADDENDUM.replace("(Basil)", "(Pseudo-Dionysius)")
R1_EPHREM = R1_ADDENDUM.replace("(Basil)", "(Ephrem and Aphrahat, NPNF2-13)")
R1_JEROME = R1_ADDENDUM.replace("(Basil)", "(Jerome, NPNF2-06)")
R1_CASSIAN = R1_ADDENDUM.replace("(Basil)", "(Vincent of Lérins and John Cassian, NPNF2-11)")
QUASTEN_III = "Quasten, Patrología III (BAC 1981)"
# An unknown author, presumed in communion (Decision log "Unknown authors"), whose corpus
# is a received work (rule D, as 5.6a's spec records).
_DIONYSIUS_RULE_A = {"applies": False, "communion_start": None, "communion_end": None,
                     "work_date": None, "chronology_source": None, "church_acts": [],
                     "decision": "include",
                     "decision_basis": "An unknown author writing under the name of "
                                       "Dionysius the Areopagite, presumed in communion "
                                       f"(Decision log, Unknown authors; {R1_DIONYSIUS})."}
_NPNF109_WORKS = ("iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv",
                  "xv", "xvi", "xvii", "xviii", "xix")
_NPNF204_ATHANASIUS = ("vi.ii", "xi.ii", "xii.ii", "xiii.ii", "xiv.ii", "xv.ii", "xvi.ii",
                       "xvii.ii", "xviii.ii", "xix.ii", "xx.ii", "xxi.ii", "xxii.ii",
                       "xxiii.ii", "xxiv.ii", "xxv.iii.iii", "xxv.iii.iv")
_PRESUMED = {"applies": False, "communion_start": None, "communion_end": None,
             "work_date": None, "chronology_source": None, "church_acts": [],
             "decision": "include"}
RULE_A = {
    # NPNF2-02 (Carter, 9 Dec 2026): Socrates and Sozomen, lay historians whom no Church act
    # names; included (Decision log "Rule A: Rufinus, Socrates, Sozomen and Theodoret
    # (5.6a)"). The documents they quote are credited to their writers, with the condemned
    # or rejected voice where rule A leaves the writer out (`ingest.npnf202.QUOTES`).
    "church-fathers/npnf202/ii": {
        **_PRESUMED, "work_date": "0439-01-01",
        "chronology_source": "NPNF2-02, Zenos's introduction (the history ends at Theodosius's "
                             "seventeenth consulate, 439)",
        "decision_basis": "Socrates Scholasticus, a layman of Constantinople; no Church act "
                          "names him, and Carter included him (9 Dec 2026)."},
    "church-fathers/npnf202/iii": {
        **_PRESUMED, "work_date": "0443-01-01",
        "chronology_source": "NPNF2-02, Hartranft's introduction (written about 443 to 444)",
        "decision_basis": "Sozomen, a lawyer of Constantinople; no Church act names him, and "
                          "Carter included him (9 Dec 2026)."},
    # Theodoret of Cyrus (Carter, 9 Dec 2026): included (Decision log "Rule A: Rufinus,
    # Socrates, Sozomen and Theodoret (5.6a)"). Constantinople II condemned his writings
    # against Cyril and Ephesus, not him, and Chalcedon received him (R1); those writings
    # are not built. The documents he quotes are credited to their writers, with the
    # condemned voice where rule A leaves the writer out (`ingest.npnf203.QUOTES`).
    **{f"church-fathers/npnf203/{div}": {
        **_PRESUMED, "work_date": date, "chronology_source": source,
        "decision_basis": "Theodoret, bishop of Cyrus: Constantinople II (553) condemned his "
                          "writings against Cyril and the Council of Ephesus, not him, and "
                          "Chalcedon received him; this work is not among those writings, and "
                          "Carter included it (9 Dec 2026)."}
       for div, date, source in (
           ("iv.viii", "0449-01-01", f"{QUASTEN}, Theodoret, p. 612 (finished 449 to 450)"),
           ("iv.ix", "0447-01-01", f"{QUASTEN}, Theodoret, p. 607 (about 447)"),
           ("iv.x", None, f"{QUASTEN}, Theodoret, pp. 613-614 (letters 1 to 150; no one date)"))},
    # ANF III (5.6a): Tertullian, a convert (about 193) who turned to Montanism about 207
    # (Quasten); R1 dates his works on Quasten's chronology and keeps only those written
    # before the turn (the 3.1 and 1.8 precedent). Only those are built (`ingest.anf03`).
    **{f"church-fathers/anf03/{div}": {
        "applies": True, "communion_start": "0193-01-01", "communion_end": "0207-01-01",
        "work_date": date, "chronology_source": f"{QUASTEN_I_T}, pp. {pages}",
        "church_acts": [], "decision": "include",
        "decision_basis": "Tertullian, an adult convert (about 193) who left the Church for "
                          "Montanism about 207, wrote this work before then, by Quasten's "
                          f"dating ({when}); R1's chronology for Tertullian ({R1_TERTULLIAN})."}
       for div, date, pages, when in (
           ("iv.iii", "0197-01-01", "555-556", "197"),
           ("iv.v", "0197-01-01", "591-592", "197, or 202"),
           ("iv.viii", "0197-01-01", "555-556", "197, before the Apology"),
           ("iv.x", "0197-01-01", "564-565", "197"),
           ("v.iii", "0200-01-01", "570-571", "about 200"),
           ("v.v", "0200-01-01", "575-576", "200"),
           ("vi.ii", "0203-01-01", "598-599", "203"),
           ("vi.iii", "0198-01-01", "577-578", "198 to 200"),
           ("vi.iv", "0198-01-01", "594-595", "198 to 200"),
           ("vi.v", "0197-01-01", "589-590", "197, or 202"),
           ("vi.vii", "0200-01-01", "596-597", "200 to 203"))},
    # The Passion of Perpetua and Felicitas (203), its editor unknown (some name
    # Tertullian, who was then still a Catholic), presumed in communion; the two
    # Pseudo-Tertullian pieces by unknown writers, likewise.
    "church-fathers/anf03/vi.vi": {
        **_PRESUMED, "work_date": "0203-01-01", "chronology_source": "Quasten, Patrología I (BAC 1961), p. 179",
        "decision_basis": "The record of the martyrdom of Perpetua, Felicitas and their "
                          "companions at Carthage on 7 March 203, with Perpetua's and "
                          "Saturus's own accounts, by an unknown editor, presumed in "
                          "communion; if it was Tertullian, he wrote it before his turn to "
                          f"Montanism ({R1_TERTULLIAN})."},
    "church-fathers/anf03/v.xi": {
        **_PRESUMED,
        "decision_basis": "A catalogue of heresies appended to the Prescription, not "
                          "Tertullian's: generally taken as a summary of Hippolytus's "
                          "Syntagma (Quasten, p. 570); an unknown writer, presumed in "
                          f"communion ({R1_TERTULLIAN})."},
    # NPNF2-05 (5.6a part 2): Gregory of Nyssa, in communion throughout: a bishop from 372,
    # deposed by an Arian synod in 376 and restored in 378, at Constantinople in 381, and
    # cited as an authority by Constantinople II and Pope Agatho; no act condemns him or
    # these works. Eunomius's words he quotes to refute are in the rejected voice; Peter of
    # Sebaste and Basil, quoted or answering, were in communion.
    **{f"church-fathers/npnf205/{div}": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": None, "chronology_source": f"{QUASTEN}, pp. 282-331",
        "church_acts": [], "decision": "include",
        "decision_basis": "Gregory of Nyssa was in communion when he wrote every work here "
                          "(bishop of Nyssa from 372; deposed by Arian bishops in 376 and "
                          "restored in 378)"
                          + (". Whole paragraphs mostly in the words of Eunomius, condemned by "
                             "name (Constantinople II, 553, anathema 11), which he quotes to "
                             "refute carry the rejected voice; Peter of Sebaste's reply is "
                             "credited to him" if div == "viii.i" else "")
                          + f" ({R1_NYSSA})."}
       for div in ('viii.i', 'viii.ii', 'viii.iii', 'viii.iv', 'viii.v', 'viii.vi', 'ix.ii', 'ix.iii', 'ix.iv', 'x.ii', 'x.iii', 'xi.ii', 'xii.ii', 'xii.iii', 'xiii')},
    # NPNF2-09 (5.6a part 2): Hilary a Doctor (Pius IX, 1851), John of Damascus a Doctor
    # (Leo XIII, 1890).
    **{f"church-fathers/npnf209/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Hilary of Poitiers is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_HILARY})."}
       for div in ("ii.iv.ii", "ii.v.ii", "ii.vi.ii")},
    "church-fathers/bede-history/v": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Bede is a Doctor of the Church: limit 2 passes his works whatever "
                          f"their date ({R1_BEDE})."},
    "church-fathers/irenaeus-demonstr/iv": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Irenaeus of Lyons is a Doctor of the Church (Pope Francis, 21 "
                          "January 2022): limit 2 passes his works whatever their date "
                          f"({R1_IRENAEUS})."},
    **{f"church-fathers/npnf203/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Jerome is a Doctor of the Church: limit 2 passes his works "
                          f"whatever their date ({R1_NPNF203})."}
       for div in ("v.iii", "vi.xii")},
    # Rufinus (Carter, 9 Dec 2026): R1's method; Pope Anastasius I's letter of 401 separates
    # him from communion, so only his works before it are built (`ingest.npnf203.RUFINUS`).
    **{f"church-fathers/npnf203/{div}": {
        "applies": True, "communion_start": None, "communion_end": "0401-01-01",
        "work_date": f"0{year}-01-01",
        "chronology_source": "Quasten, Patrología III (BAC 1981), pp. 294-298",
        "church_acts": [], "decision": "include",
        "decision_basis": "Rufinus wrote this before 401, when Pope Anastasius I wrote of him "
                          "that he was separated from communion with Rome (his letter to John "
                          f"of Jerusalem); R1's method ({R1_NPNF203}; Carter, 9 Dec 2026)."}
       for div, _, year in npnf203.RUFINUS},
    "church-fathers/npnf203/v.iv": {
        **_PRESUMED, "work_date": "0477-01-01",
        "chronology_source": "Quasten, Patrología III (BAC 1981), pp. 307-308",
        "decision_basis": "Gennadius, a priest of Marseilles who wrote between 477 and 494 "
                          "(Quasten); no Church act names him, so he is presumed in "
                          f"communion ({R1_NPNF203})."},
    "church-fathers/npnf203/vi.x": {
        **_PRESUMED, "work_date": "0401-01-01",
        "chronology_source": "NPNF2-03, the editor's note over the letter (Jerome, Apology III 21)",
        "decision_basis": "Pope Anastasius I (399 to 401), writing as bishop of Rome "
                          f"({R1_NPNF203})."},
    "church-fathers/npnf209/iii.iv": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John of Damascus is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_HILARY})."},
    # NPNF2-11 (5.6a part 2): Sulpicius Severus, baptized about 389, wrote every work here
    # after it (397 to about 404). Gennadius's report that he was drawn to the Pelagians (or
    # the Priscillianists) and did penance in silence is unverifiable (Quasten); no act
    # condemns him. The seven doubtful letters are by unknown writers, presumed in
    # communion, but for the two to Claudia, Pelagian, left out (`EXCLUDED_DOCUMENTS`).
    **{f"church-fathers/npnf211/{div}": {
        "applies": True, "communion_start": "0389-01-01", "communion_end": None,
        "work_date": date, "chronology_source": f"{QUASTEN_III}, Sulpicius Severus, pp. 654-661",
        "church_acts": [], "decision": "include",
        "decision_basis": "Sulpicius Severus was baptized about 389 and wrote this work "
                          "after it (Quasten, pp. 654-655); Gennadius's report that late in "
                          "life he did penance in silence for supporting heretics is, Quasten "
                          "says, unverifiable and probably legendary, and no council or pope "
                          f"condemns him ({R1_SULPICIUS})."}
       for div, date in (("ii.ii", "0397-01-01"), ("ii.iii", "0397-01-01"), ("ii.iv", None),
                         ("ii.vi", "0404-01-01"))},
    "church-fathers/npnf211/ii.v": {
        **_PRESUMED,
        "decision_basis": "Letters transmitted under Sulpicius Severus's name and judged "
                          "spurious (Halm; Quasten, p. 655), by unknown writers, presumed in "
                          "communion (Decision log, Unknown authors); the two to Claudia, "
                          f"Pelagian, are left out whole ({R1_SULPICIUS})."},
    **{f"church-fathers/npnf211/{div}": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": None, "chronology_source": f"{QUASTEN_III}, pp. 562-563",
        "church_acts": [{**ZOSIMUS, "effect": "condemn"}], "decision": "exclude",
        "decision_basis": "Assigned to Pelagius or his circle (Quasten, after Greshake), "
                          f"condemned by name (Carter, 7 Dec 2026; {R1_SULPICIUS})."}
       for div in ("ii.v.i", "ii.v.ii")},
    # NPNF2-11 (5.6a part 2): Vincent of Lérins and John Cassian, both in communion when
    # they wrote, and venerated as saints; no council or pope condemns either by name or
    # any of these works. The Gelasian Decree's list, which names Cassian, does not count
    # (rule A); the Second Council of Orange (529) condemned propositions on grace, naming
    # no writer or work. Ambrose and Leporius, quoted at paragraph length, were in
    # communion when they wrote.
    "church-fathers/npnf211/iii": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": "0434-01-01",
        "chronology_source": f"{QUASTEN_III}, Vincent of Lérins, pp. 662-668",
        "church_acts": [], "decision": "include",
        "decision_basis": "Vincent of Lérins was a priest of the monastery of Lérins, in "
                          "communion, when he wrote the Commonitory in 434; no council or pope "
                          "condemns him or it, and Vatican I's Dei Filius takes its last "
                          "sentence from its chapter 23. The reading of it as aimed at "
                          "Augustine is not a condemnation, and Quasten reports it now "
                          "abandoned. Ambrose's words it quotes at length are credited to him "
                          f"({R1_CASSIAN})."},
    **{f"church-fathers/npnf211/{div}": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": date,
        "chronology_source": f"{QUASTEN_III}, John Cassian, pp. 615-628",
        "church_acts": [], "decision": "include",
        "decision_basis": "John Cassian was a priest at Marseilles, in communion, when he wrote "
                          "the Institutes, the Conferences and On the Incarnation (c. 420 to "
                          "430), and was venerated as a saint at once in East and West "
                          "(Quasten); no council or pope condemns him or these works by name. "
                          "The Gelasian Decree, which lists his works among the apocrypha, "
                          "does not count (rule A), and the Second Council of Orange (529) "
                          "condemned propositions on grace, naming no writer or work"
                          + (", so Conference XIII stays" if div == "iv.iv" else "")
                          + ("; Leporius's recantation, which it quotes at length, is "
                             "credited to him, written after his reconciliation, and "
                             "Augustine's words in VII 27 to him, a Doctor"
                             if div == "iv.vii" else "")
                          + f" ({R1_CASSIAN})."}
       for div, date in (("iv.iii", "0420-01-01"), ("iv.iv", "0425-01-01"),
                         ("iv.vii", "0430-01-01"))},
    # ANF IX (5.6a): Aristides, "a man faithful in the profession of our religion"
    # (Eusebius), and the anonymous record of the Scillitan martyrs (180); no act names
    # either, so both are presumed in communion.
    "church-fathers/anf09/xiii": {
        **_PRESUMED, "work_date": "0117-01-01", "chronology_source": f"{QUASTEN_I}, pp. 192-195",
        "decision_basis": "Aristides of Athens addressed the Apology to Hadrian, a Christian "
                          "philosopher by Eusebius's account; no council or pope names him, "
                          "so he is presumed in communion. The Syriac translation (c. 350) is "
                          "built; the Greek reworked in Barlaam and Joasaph is not, one copy "
                          f"kept ({R1_ANF09})."},
    "church-fathers/anf09/xiv": {
        **_PRESUMED, "work_date": "0180-07-17", "chronology_source": f"{QUASTEN_I}, p. 180",
        "decision_basis": "The record of the trial at Carthage, 17 July 180, of Speratus and "
                          "his companions (six tried, twelve named in the sentence), by an "
                          "unknown writer, presumed in "
                          f"communion ({R1_ANF09})."},
    **{f"church-fathers/npnf204/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Athanasius is a Doctor of the Church: limit 2 passes his works "
                          "whatever their date. The documents by others his works quote are "
                          "credited to their writers; those rule A leaves out stay only where "
                          "he quotes them to refute them, marked as rejected, and a quotation "
                          "made in his support is cut (Carter, 3 Dec 2026)"
                          + (". The two letters to Lucifer, a Luciferian's forgeries, have "
                             "removal entries" if div == "xxv.iii.iv" else "")
                          + f" ({R1_ATHANASIUS})."}
       for div in _NPNF204_ATHANASIUS},
    "church-fathers/npnf204/x.ii": {
        **_PRESUMED,
        "decision_basis": "Not Athanasius's; its writer is unknown (Schwartz proposed "
                          "Eustathius of Antioch, Scheidweiler Marcellus of Ancyra) and is "
                          "presumed in communion (Decision log, Unknown authors; "
                          f"{QUASTEN}, p. 34; {R1_ATHANASIUS})."},
    **{f"church-fathers/npnf204/{div}": {
        **_PRESUMED,
        "decision_basis": "An anonymous Alexandrian record, presumed in communion (Decision "
                          f"log, Unknown authors; {QUASTEN}, p. 25; {R1_ATHANASIUS})."}
       for div in ("xxv.ii.ii", "xxv.iii.ii")},
    "church-fathers/npnf204/ix.ii": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": "0325-01-01", "chronology_source": None, "church_acts": [],
        "decision": "exclude",
        "decision_basis": "Eusebius of Caesarea, whom the Second Council of Nicaea (Session "
                          "VI, 787) calls a patron of Arius's heresy, without an anathema; "
                          "left out as his Catena quotations are "
                          f"(Carter, 3 Dec 2026; {R1_ATHANASIUS})."},
    "church-fathers/npnf204/viii.ii": {
        **_PRESUMED,
        "decision_basis": "Alexander of Alexandria, in communion; this copy is left out as a "
                          "duplicate of the ANF translation the corpus gives (Carter, 4 Dec "
                          "2026)."},
    **{f"church-fathers/npnf109/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John Chrysostom is a Doctor of the Church: limit 2 passes his "
                          "works whatever their date"
                          + (". The correspondence also keeps two letters of Pope Innocent "
                             "I, in communion when he wrote them" if div == "xviii" else "")
                          + f" ({R1_CHRYSOSTOM})."}
       for div in _NPNF109_WORKS},
    "church-fathers/npnf101/vii.1": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Augustine is a Doctor of the Church: limit 2 passes his works "
                          "whatever their date. The letters to him his collection keeps are "
                          "credited to their writers, Christians writing in communion; the four "
                          "pagans' letters have removal entries (Carter, 5 Dec 2026; "
                          f"{R1_AUGUSTINE_101})."},
    **{f"church-fathers/npnf104/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Augustine is a Doctor of the Church: limit 2 passes his works "
                          "whatever their date. The opponents his replies print to answer "
                          "them (Faustus, Fortunatus, Mani's Fundamental Epistle, Petilian, "
                          "the Council of Carthage of 256) stay in place, credited to them, "
                          "with the rejected voice (Carter, 5 Dec 2026; "
                          f"{R1_AUGUSTINE_104})."}
       for div in ("iv.iv", "iv.v", "iv.vi", "iv.vii", "iv.viii", "iv.ix", "iv.x", "v.iv",
                   "v.v", "v.vi")},
    **{f"church-fathers/npnf105/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Augustine is a Doctor of the Church: limit 2 passes his works "
                          "whatever their date. The Pelagians his replies quote at length to "
                          "answer them (Pelagius, Caelestius, Julian of Eclanum, Vincentius "
                          "Victor) stay in place, credited to them, with the rejected voice "
                          "(Carter, 6 and 7 Dec 2026; "
                          f"{R1_AUGUSTINE_105})."}
       for div in ("x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
                   "xxi.ii", "xxi.iii")},
    **{f"church-fathers/npnf106/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Augustine is a Doctor of the Church: limit 2 passes his works "
                          f"whatever their date ({R1_AUGUSTINE_106})."}
       for div in ("v", "vi", "vii")},
    **{f"church-fathers/npnf107/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Augustine is a Doctor of the Church: limit 2 passes his works "
                          f"whatever their date ({R1_AUGUSTINE_107})."}
       for div in ("iii", "iv", "v")},
    "church-fathers/npnf108/ii": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Augustine is a Doctor of the Church: limit 2 passes his works "
                          f"whatever their date ({R1_AUGUSTINE_108})."},
    "church-fathers/npnf110/iii": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John Chrysostom is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_CHRYSOSTOM_110})."},
    **{f"church-fathers/npnf111/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John Chrysostom is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_CHRYSOSTOM_111})."}
       for div in ("vi", "vii")},
    **{f"church-fathers/npnf112/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John Chrysostom is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_CHRYSOSTOM_112})."}
       for div in ("iv", "v")},
    **{f"church-fathers/npnf113/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John Chrysostom is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_CHRYSOSTOM_113})."}
       for div in ('iii.iii', 'iii.iv', 'iv.iii', 'iv.iv', 'iv.v', 'iv.vi', 'v.iii', 'v.iv', 'v.v', 'v.vi')},
    **{f"church-fathers/npnf114/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "John Chrysostom is a Doctor of the Church: limit 2 passes his "
                          f"works whatever their date ({R1_CHRYSOSTOM_114})."}
       for div in ("iv", "v")},
    **{f"church-fathers/npnf210/{div}": _DOCTOR_210
       for div in ("iv.i", "iv.ii", "iv.iii", "iv.iv", "iv.v", "iv.vi", "iv.vii", "iv.viii",
                   "v")},
    "church-fathers/npnf212/ii.iv": {
        **_DOCTOR_RULE_A,
        "decision_basis": _DOCTOR_212.format("Leo the Great") + ". The letters to him are by "
                          "writers in communion when they wrote, apart from Eutyches's, which "
                          "has a removal entry."},
    "church-fathers/npnf212/ii.v": {**_DOCTOR_RULE_A,
                                    "decision_basis": _DOCTOR_212.format("Leo the Great") + "."},
    **{key: {**_DOCTOR_RULE_A, "decision_basis": _DOCTOR_212.format("Gregory the Great") + "."}
       for key in ("church-fathers/npnf212/iii.iv", "church-fathers/npnf212/iii.v",
                   "church-fathers/npnf213/ii")},
    # NPNF2-13 (5.6a part 2): Ephrem a Doctor (Benedict XV, Principi Apostolorum Petro,
    # 1920); Aphrahat wrote in 337 and 344, in the Persian Church before it separated
    # (424, 486), and no council or pope names him.
    **{f"church-fathers/npnf213/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Ephrem the Syrian is a Doctor of the Church (Benedict XV, Principi "
                          "Apostolorum Petro, 1920): limit 2 passes his works whatever their "
                          f"date ({R1_EPHREM})."}
       for div in ("iii.iv", "iii.v", "iii.vi", "iii.vii", "iii.viii")},
    "church-fathers/npnf213/iii.ix": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": "0337-01-01", "chronology_source": "GEDSH, Aphrahat (Brock)",
        "church_acts": [], "decision": "include",
        "decision_basis": "Aphrahat wrote the Demonstrations in 337 and 344, in the Persian "
                          "Church, then in communion (it separated in 424 and 486); no "
                          "council or pope names him, so he is presumed in "
                          f"communion. The inquirer's letter is by an unknown writer, "
                          f"presumed in communion ({R1_EPHREM})."},
    # NPNF2-06 (5.6a part 2): Jerome a Doctor (Boniface VIII, 1298). The letters to him and
    # others the volume translates are by writers in communion when they wrote: Rufinus's
    # preface (398; Anastasius's remark of 401 informal, Carter 5 Dec 2026), Theophilus's
    # letters (400 to 405, Letter CXIII included, Carter 5 Dec 2026), Epiphanius, Pammachius
    # and Oceanus, Popes Damasus, Anastasius and Innocent, Augustine.
    **{f"church-fathers/npnf206/{div}": {
        **_DOCTOR_RULE_A,
        "decision_basis": "Jerome is a Doctor of the Church: limit 2 passes his works whatever "
                          "their date"
                          + (". The letters by others are by writers in communion when they "
                             "wrote: Rufinus's preface of 398 (Pope Anastasius's remark of 401 "
                             "informal, Carter, 5 Dec 2026), Theophilus of Alexandria's letters, "
                             "Epiphanius, Pammachius and Oceanus, Popes Damasus, Anastasius and "
                             "Innocent, and Augustine" if div == "v" else "")
                          + ". Whole paragraphs predominantly in the words of the opponents he "
                            "quotes to refute (Jovinian, Helvidius, Origen) carry the rejected "
                            "voice; Pelagius and Vigilantius are quoted only inside his own "
                            "sentences, which stay his; Theophrastus's "
                            "and Seneca's words quoted in support are cut (Carter, 5 Dec 2026) "
                          f"({R1_JEROME})."}
       for div in ("v", "vi.i", "vi.ii", "vi.iii", "vi.iv", "vi.v", "vi.vi", "vi.vii",
                   "vi.viii", "vi.ix", "vii")},
    **{f"church-fathers/dionysius-works/{div}": _DIONYSIUS_RULE_A for div in ("i.ii", "i.iii", "i.iv", "iii.ii", "iii.iii")},
    "church-fathers/npnf207/ii": {
        "applies": True, "communion_start": None, "communion_end": None,
        "work_date": "0347-01-01", "chronology_source": f"{QUASTEN}, pp. 404-407",
        "church_acts": [], "decision": "include",
        "decision_basis": _DOCTOR_207.format("Cyril of Jerusalem")},
    **{key: {"applies": True, "communion_start": None, "communion_end": None,
             "work_date": None, "chronology_source": None, "church_acts": [],
             "decision": "include",
             "decision_basis": _DOCTOR_207.format("Gregory of Nazianzus")}
       for key in ("church-fathers/npnf207/iii", "church-fathers/npnf207/iv")},
    "church-fathers/npnf208/vii": {**_BASIL_RULE_A, "work_date": "0375-01-01",
                                   "decision_basis": f"{_DOCTOR}; written about 375 "
                                                     f"(Quasten, p. 231) ({R1_ADDENDUM})."},
    "church-fathers/npnf208/viii": {**_BASIL_RULE_A, "work_date": "0370-01-01",
                                    "decision_basis": f"{_DOCTOR}; preached as a "
                                                      "presbyter, before 370 (Quasten, pp. "
                                                      f"238-239) ({R1_ADDENDUM})."},
    "church-fathers/npnf208/ix": {**_BASIL_RULE_A, "work_date": None,
                                  "decision_basis": f"{_DOCTOR}. The letters by "
                                                    "others rule A takes out (Julian's and "
                                                    "Libanius's) have removal entries; "
                                                    "Evagrius's Letter 8 stays by Carter's "
                                                    "decision of 24 Nov 2026 "
                                                    f"({R1_ADDENDUM})."},
}

# The translator's authenticity judgments in his notes (rule G: judgments first), by
# work_id: (the note's paragraph, the judgment, verdict, whether the plan's label overrides
# it). Read from the notes `ingest.editorial.judgments` flags; the rest of what it flags is
# not about authorship (a doubtful plant, a doubtful identification of a man).
JUDGMENTS = {
    # NPNF2-04: Robertson's introductions, which the build does not read, judge three works.
    "church-fathers/npnf204/x.ii": [
        ("x.i-p3", "The date of this highly interesting document is quite uncertain, but "
                   "there is every ground for placing it earlier than the explicitly "
                   "anti-Arian treatises.", "genuine", True),
        ("x.i-p5", "Dr. Swainson expresses doubts as to the Athanasian authorship of the "
                   "Ecthesis, but without any cogent reason.", "genuine", True),
    ],
    "church-fathers/npnf204/xvi.ii": [
        ("xvi.i-p4", "As it is, the question being still in dispute, although the balance of "
                     "qualified opinion is on the side of the Athanasian authorship, it is "
                     "well that the reader should have the work before him and judge for "
                     "himself.", "genuine", False),
    ],
    "church-fathers/npnf204/xxi.ii": [
        ("xxi.ii.v-p5", "The fourth Discourse, as has been already observed (p. 304), stands "
                        "on a footing of its own.", "dubious", False),
        ("xxi.ii.v-p8", "Its date and composition may be left an open question; but its "
                        "purpose as an appendix to Orat. i.–iii., is we think open to little "
                        "doubt (supr. p. 304).", "dubious", False),
    ],
    "church-fathers/npnf210/iv.v": [
        ("iv.v.i-p4", "Some writers in and since the sixteenth century have endeavoured to "
                      "prove that this treatise has been falsely attributed to St. Ambrose, "
                      "but there can be no real doubt on the matter", "genuine", False),
    ],
    "church-fathers/npnf210/iv.vi": [
        ("iv.vi.i-p5", "Some few persons, probably on doctrinal grounds, have been led to "
                       "question the authorship of this treatise, but it is quoted by St. "
                       "Augustine, and there has never been any real doubt on the subject.",
         "genuine", False),
    ],
    "church-fathers/npnf212/ii.iv": [
        ("ii.iv.xvii-p1", "This letter is suspected by Quesnel as being, if not "
                          "spurious, at least the production of some later Leo than our"
                          " own: but he would seem to have hardly sufficient ground for"
                          " his conjecture and the document is interesting as showing "
                          "the existence of Church endowments at the time, and alas! of"
                          " their m",
         "genuine", False),
        ("ii.iv.xxi-p2", "This Letter (XXI.) bears the stamp of genuineness upon it, "
                         "though the Gk.",
         "genuine", False),
    ],
    "church-fathers/npnf212/ii.v": [
        ("ii.v.xviii-p24", "Both Quesnel and the Ballerinii condemn this passage "
                           "inclosed in brackets as spurious.",
         "spurious", False),
        ("ii.v.xxxiii-p4", "The epithet sanctus is of doubtful genuineness here.",
         "dubious", False),
        ("ii.v.xxxvi-p8", "The words in brackets are of doubtful genuineness, and seem "
                          "in themselves a mediæval imitation of Leo’s style.",
         "dubious", False),
        ("ii.v.xxxvi-p8", "The epithet spoils the argument, and is probably an "
                          "interpolation.",
         "dubious", False),
        ("ii.v.xxxvi-p19", "8: the words in brackets are of doubtful authority.",
         "dubious", False),
        ("ii.v.xlvi-p20", "consider as genuine as the one given by the other mss., and "
                          "translated above: in which case they are probably right in "
                          "inferring that Leo used the Sermon more than once, and wrote"
                          " these two endings for two different occasions.",
         "genuine", False),
    ],
    "church-fathers/npnf213/ii": [
        ("ii.v.xxx-p2", "The genuineness of this letter is considered doubtful.",
         "dubious", False),
        ("ii.v.xxx-p2", "It may have been a forgery founded on Epistle CXXII.",
         "dubious", False),
        ("ii.vii.xxx-p2", "Bede’s copy may be regarded as the most authentic, having "
                          "been brought to him from Rome by Nothelm, a.d.",
         "genuine", False),
        ("ii.vii.xxx-p2", "However, he does not give the Preface, which has internal "
                          "evidence of authenticity.",
         "genuine", False),
        ("ii.vii.xxx-p2", "Internal evidence, as well as historic probability, supports"
                          " the superior genuineness of Bede’s copy (Cf.",
         "genuine", False),
        # The scan splits the note at "Cod. ": it reads "This question, with the answer to
        # it, is absent from Bede, and Cod. Lucens, and may be regarded as an interpolation."
        ("ii.vii.xxx-p49", "Lucens , and may be regarded as an interpolation.",
         "dubious", False),
        ("ii.ix.vii-p4", "The genuineness, or at any rate the freedom from "
                         "interpolation, of all these three Epistles is disputed.",
         "dubious", False),
        ("ii.ix.vii-p4", "The Benedictine Editors of Gregory’s works defend their "
                         "authenticity.",
         "dubious", False),
        ("ii.x.viii-p3", "The genuineness of this epistle is, to say the least, open to"
                         " grave suspicion.",
         "spurious", False),
        ("ii.x.viii-p3", "Spur.) rejects it as spurious.",
         "spurious", False),
        ("ii.x.viii-p3", "Nor is it difficult to understand why such a letter may have "
                         "been forged.",
         "spurious", False),
        ("ii.x.viii-p3", "Such a letter, too, if forged, would be likely to attempt an "
                         "imitation of Gregory’s style, and to bring in (as this does) "
                         "extracts from his previous writings.",
         "spurious", False),
    ],
    # Parker holds the works the Areopagite's own; the plan labels them pseudonymous.
    "church-fathers/dionysius-works/i.ii": [
        ("i.ii-p1", "THE Treatise on “Divine Names” was written by Dionysius, at the request "
                    "of Timothy, and at the instigation of Hierotheus", "genuine", True),
    ],
    "church-fathers/dionysius-works/i.iv": [
        ("i.iv-p2", "THESE Letters attest the existence of the writings, and the wisdom "
                    "spoken among the perfect, in the Apostolic Age.", "genuine", True),
    ],
    **{f"church-fathers/dionysius-works/{div}": [
        ("iii.i.iv-p29", "Yet eccentric critics, on account of the precise theology, c"
                         "annot believe that the works were written; by a learned Greek,—Chief of the Areopagus—who forsook all to follow Christ", "genuine", True),
    ] for div in ("iii.ii", "iii.iii")},
    "church-fathers/npnf207/ii": [
        ("ii.iv-p93", "It is doubtful whether this caution proceeded from Cyril himself when "
                      "issuing a written copy of his Lectures, or from some later editor.",
         "dubious", False),
        ("ii.xxiii-p4", "This general title of the five following Lectures is omitted in many "
                        "mss.", "dubious", False),
    ],
    "church-fathers/npnf208/vii": [
        ("vii.xxviii-p4", "The genuineness of this latter portion of the Treatise was objected "
                          "to by Erasmus on the ground that the style is unlike that of "
                          "Basil's soberer writings.", "genuine", False),
    ],
    "church-fathers/npnf208/ix": [
        ("ix.xl-p1", "To be placed probably in 362, if genuine.", "dubious", False),
        ("ix.xli-p1", "If genuine, which is exceedingly doubtful, this letter would be placed "
                      "in the June or July of 362.", "dubious", False),
        ("ix.xlii-p1", "If genuine, of the same date as xl.", "dubious", True),
        ("ix.xliii-p1", "Their genuineness has been contested, but apparently without much "
                        "reason.", "genuine", True),
        ("ix.xliv-p1", "Ranked with the preceding, and of dubious genuineness.", "dubious",
         True),
        ("ix.cxvi-p5", "If the letter is genuine it is wholly unworthy of the Archbishop of "
                       "Cæsarea.", "dubious", False),
        ("ix.clxvii-p3", "This letter is numbered lxv. among those of Gregory of Nazianzus, "
                         "to whom it is to be attributed.", "attributed", False),
        ("ix.cxc-p3", "This doctrinal statement is also found among the works of Gregory of "
                      "Nyssa; but is more probably to be attributed to Basil.", "genuine", True),
        ("ix.xxxix-p1", "This important letter is included as among the works of Gregory of "
                        "Nyssa, as addressed to Peter, bp. of Sebaste, brother of Basil and "
                        "Gregory.", "attributed", True),
        ("ix.xlviii-p3", "On this title Benedictine editors remark that no careful reader can "
                         "fail to note that the letter is written not by Basil but about "
                         "Basil.", "attributed", False),
        ("ix.ccclv-p1", "This letter is almost undoubtedly spurious, but it has a certain "
                        "interest, from the fact of its having been quoted at the so-called 7th "
                        "Council (2d of Nicæa) in 787.", "spurious", False),
        ("ix.ccclvi-p1", "Letters CCCLXI. and CCCLXIII., to Apollinarius, and Letters "
                         "CCCLXII. and CCCLXIV., from Apollinarius to Basil, are condemned as "
                         "indubitably spurious", "spurious", False),
    ],
}


def _entry(**kw) -> dict:
    e = {"id": None, "scope": None, "collection": COLLECTION, "document_id": None,
         "anchor": None, "passage_id": None, "reason": None, "detail": None,
         "tombstone": None, "church_act": None, "span": None, "judgment": None,
         "added_by": ITEM}
    e.update(kw)
    return e


def register(reg: registry.WorkRegistry, documents, today: str) -> list:
    """Register each document's work unless it is; the documents added."""
    added = []
    for d in documents:
        if (d.collection, d.metadata["source_key"]) not in reg.document_by_key:
            registry.register_new_work(reg, d, today)
            added.append(d)
    for w in reg.works:
        if w["work_id"] in RULE_A:
            w["rule_a"] = {**w["rule_a"], **RULE_A[w["work_id"]]}
    return added


def seed_works(reg: registry.WorkRegistry, documents) -> None:
    """Give each document's entry a `works` row for every work the full build holds (rule
    A's letters included, which their retired rows still name), where it has none yet;
    `document_facts_registry.py` then adds the labels, as for any work."""
    by_id = {d.id: d for d in documents}
    for w in reg.works:
        d = by_id.get(w["document_id"])
        if d is None or not d.works:
            continue
        have = {x["work_key"] for x in w.get("works", [])}
        rows = list(w.get("works", []))
        rows += [{**dataclasses.asdict(x), "ordinal": len(rows) + k}
                 for k, x in enumerate((x for x in d.works if x.work_key not in have), 1)]
        w["works"] = rows


def build(reg: registry.WorkRegistry):
    """The NPNF documents and the editor's record, built under `reg` without 5.6a's own
    removals, so every letter is built (and gets a row) whatever rule A decides."""
    bare = registry.WorkRegistry(reg.works, reg.passages, reg.redirects,
                                 [e for e in reg.removals if e.get("added_by") != ITEM],
                                 reg.kept_text, held_texts=reg.held_texts)
    previous = registry.activate(bare)
    try:
        with editorial.recording() as log:
            documents = [d for f in church_fathers.NPNF_WORKS for d in
                         church_fathers.build_documents(os.path.join(church_fathers._SRC_DIR, f))
                         # NPNF2-04's On the Incarnation is 1.8d's (`VOLUME_WORKS`).
                         if not church_fathers.is_volume_work(d)]
    finally:
        registry.activate(previous)
    return documents, log


def rule_a_entries(reg: registry.WorkRegistry, documents, today: str) -> list[dict]:
    out = []
    for d in documents:
        excluded = EXCLUDED.get(d.metadata["source_file"], {})
        for p in d.passages:
            div = p.chapter_key.split("/")[0]
            if div not in excluded:
                continue
            reason, detail, tombstone, act = excluded[div]
            row = reg.row_by_anchor[(d.id, p.anchor)]
            out.append(_entry(scope="passage", document_id=d.id, anchor=row["live_anchor"],
                              passage_id=row["passage_id"], reason=reason, detail=detail,
                              tombstone=tombstone, church_act=act, added_on=today))
    built = {p.chapter_key.split("/")[0] for d in documents for p in d.passages}
    missing = {div for f in EXCLUDED.values() for div in f} - built
    if missing:
        raise ValueError(f"rule A names letters the build lacks: {sorted(missing)}")
    keys = {d.metadata["source_key"]: d for d in documents}
    for key, (reason, detail, tombstone, act) in EXCLUDED_DOCUMENTS.items():
        if key not in keys:
            raise ValueError(f"no document built for {key}")
        out.append(_entry(scope="document", document_id=keys[key].id, reason=reason,
                          detail=detail, tombstone=tombstone, church_act=act,
                          added_on=today))
    return out


def note_entries(documents, today: str) -> list[dict]:
    """1.10b's note count for each document, as the build that drops rule A's letters
    holds it."""
    out = []
    for d in documents:
        excluded = EXCLUDED.get(d.metadata["source_file"], {})
        n = sum((p.metadata or {}).get("editor_note_count", 0) for p in d.passages
                if p.chapter_key.split("/")[0] not in excluded)
        if not n:
            # A document without notes (NPNF1-07's Soliloquies; Sellar's Bede; Rufinus's
            # preface to First Principles III).
            continue
        out.append(_entry(scope="class", document_id=d.id, reason="rule-g-editorial",
                          detail=NOTE_DETAIL, span={"rule": NOTE_RULE, "count": n},
                          added_on=today))
    return out


def judgments(works: list[dict]) -> None:
    for w in works:
        rows = JUDGMENTS.get(w["work_id"])
        if rows is None:
            continue
        file = w["source_key"].split("/", 1)[1].split("#")[0]
        w["attribution"] = {**w["attribution"], "editorial_judgments": [
            {"source_file": file, "element_id": element, "quote": quote, "verdict": verdict,
             "overridden_by_plan": overridden}
            for element, quote, verdict, overridden in rows]}


def plan(reg: registry.WorkRegistry, today: str):
    """The updated registry, 5.6a's entries, the rights rows and any problems."""
    reg = registry.WorkRegistry([dict(w) for w in reg.works], reg.passages, reg.redirects,
                                reg.removals, reg.kept_text, held_texts=reg.held_texts)
    documents, log = build(reg)
    register(reg, documents, today)
    documents, log = build(reg)
    seed_works(reg, documents)
    rec = registry.reconcile(reg, documents, item=ITEM, today=today)
    problems = list(rec.problems)
    # Every row names its passage's work (D6), from the full build, so a letter rule A
    # takes out keeps its work, as Cyprian's do: its retired rows still name it.
    work_keys = {(d.id, p.anchor): p.work_key for d in documents for p in d.passages}
    for r in rec.rows:
        key = work_keys.get((r["document_id"], r["anchor"]))
        if key is not None:
            r["work_key"] = key
    base = registry.WorkRegistry(reg.works, rec.rows, rec.redirects, reg.removals,
                                 reg.kept_text, held_texts=reg.held_texts)
    entries, found, more = er.generate(base, documents, log, {}, today, item=ITEM)
    hilary = {d.id for d in documents if d.metadata["source_file"] == "npnf209.xml"}
    latin = {d.id for d in documents
             if d.metadata["source_key"] == f"church-fathers/npnf211.xml#{npnf211.CONFERENCES}"}
    problems += more
    for e in entries:
        if e["detail"] == er.DETAIL["rule-a-quotation"]:
            # Origen's two passages in De Decretis 27 (NPNF2-04): condemned by name at the
            # Second Council of Constantinople, anathema 11, the act 3.1 cites for him.
            e["reason"] = "rule-a"
            e["church_act"] = CONSTANTINOPLE_II
            if e["document_id"] in hilary:
                # The creed of the Eastern bishops at Philippopolis in De Synodis 33 and 34
                # (NPNF2-09): their leaders condemned by name at Sardica.
                e["church_act"] = SARDICA
        if e["detail"] == er.DETAIL["rule-a-pagan"]:
            # Theophrastus's and Seneca's words quoted in Against Jovinianus (NPNF2-06): not
            # Christians, so rule A leaves them out; no Church act is needed.
            e["reason"] = "rule-a"
        if e["detail"] == er.DETAIL["not-english"]:
            # By hash only, as 3.3's rule-E entries are: no excerpt of the text cut.
            e["reason"] = "translation-in-preparation"
            if e["document_id"] in latin:
                # NPNF2-11's Conference II, Chapter XXIII opens in Latin, not Greek.
                e["detail"] = e["detail"].replace("left in Greek", "left in Latin")
            e["span"] = {"rule": "ingest.church_fathers.NOT_ENGLISH",
                         "sha1": e["span"]["sha1"]}
    entries = ([e for e in entries if not (e["scope"] == "class" and
                                           (e.get("span") or {}).get("rule") == NOTE_RULE)]
               + rule_a_entries(base, documents, today) + note_entries(documents, today))
    # A document left out whole (`EXCLUDED_DOCUMENTS`) has its `document` entry alone: no
    # count of the head lines or notes of text that is never published.
    left_out = {d.id for d in documents if d.metadata["source_key"] in EXCLUDED_DOCUMENTS}
    entries = [e for e in entries if e["document_id"] not in left_out or e["scope"] == "document"]
    base = registry.WorkRegistry(base.works, base.passages, base.redirects,
                                 [e for e in base.removals if e["id"] not in RETIRED_IDS],
                                 base.kept_text, held_texts=base.held_texts)
    staged, unreviewed = er.plan(base, entries, found, item=ITEM, id_block=IDS)
    if staged is not None and {e["id"] for e in staged.removals} & RETIRED_IDS:
        raise ValueError("a retired removal ID was given again")
    if staged is None:
        return None, entries, [], [f"unreviewed judgment: {u}" for u in unreviewed]
    # A count (a `class` entry) is the same entry when only its count changes: it keeps
    # its ID.
    counts = {(e["document_id"], e["span"]["rule"]): e["id"] for e in reg.removals
              if e.get("added_by") == ITEM and e["scope"] == "class"}
    for e in staged.removals:
        if e.get("added_by") == ITEM and e["scope"] == "class":
            e["id"] = counts.get((e["document_id"], e["span"]["rule"]), e["id"])
    # An entry that keeps its ID keeps the date it was first added, so a rerun changes
    # only what it adds or closes.
    first_added = {e["id"]: e["added_on"] for e in reg.removals if e.get("added_by") == ITEM}
    for e in staged.removals:
        if e.get("added_by") == ITEM and e["id"] in first_added:
            e["added_on"] = first_added[e["id"]]
    staged = lifted(reg, staged, today)
    judgments(staged.works)
    problems += registry.validate(staged)
    return staged, entries, rights_rows(documents), problems


def lifted(before: registry.WorkRegistry, staged: registry.WorkRegistry,
           today: str) -> registry.WorkRegistry:
    """`staged` with each of 5.6a's earlier passage entries that this run no longer writes
    (an exclusion lifted, a letter back) kept, closed, as the record of the removal, and
    the passage rows nothing retires any more active again, under their frozen IDs. An
    entry under `RETIRED_IDS` is dropped, its rows active again."""
    written = {e["id"] for e in staged.removals}
    mine = [e for e in before.removals if e.get("added_by") == ITEM
            and e["scope"] == "passage" and e["id"] not in written]
    # Entries closed on an earlier run stay as they were; those this run drops close now.
    closed = [e if e.get("closed_by") else {**e, "closed_by": ITEM, "closed_on": today}
              for e in mine]
    # An entry under a retired ID is taken out, not kept closed: it never reached a
    # publish, and Carter withdrew it (Letter 8, 24 Nov 2026).
    removals = sorted(staged.removals + [e for e in closed if e["id"] not in RETIRED_IDS],
                      key=lambda e: (e["collection"], e["document_id"], e.get("anchor") or ""))
    explained = {e["passage_id"] for e in removals
                 if e["scope"] == "passage" and not e.get("closed_by")}
    back = {e["passage_id"] for e in closed
            if e["closed_on"] == today or e["id"] in RETIRED_IDS} - explained
    rows = [{**r, "status": "active"} if r["passage_id"] in back else r
            for r in staged.passages]
    return registry.WorkRegistry(staged.works, rows, staged.redirects, removals,
                                 staged.kept_text, held_texts=staged.held_texts)


# A work's translator where the volume's row names several (its title page).
TRANSLATORS = {"npnf202.xml#ii": "revised by A. C. Zenos",
               "npnf202.xml#iii": "revised by Chester D. Hartranft",
               "anf09.xml#xiii": "D. M. Kay",
               "anf09.xml#xiv": "J. Armitage Robinson",
               **{f"anf03.xml#{k}": "S. Thelwall" for k in (
                   "iv.iii", "iv.v", "iv.x", "v.xi", "vi.ii", "vi.iii", "vi.iv", "vi.v",
                   "vi.vii")},
               **{f"anf03.xml#{k}": "Peter Holmes" for k in ("iv.viii", "v.iii", "v.v")},
               "anf03.xml#vi.vi": "R. E. Wallis",
               "npnf203.xml#v.iii": "Ernest Cushing Richardson",
               "npnf203.xml#v.iv": "Ernest Cushing Richardson",
               "npnf203.xml#vi.x": "W. H. Fremantle",
               "npnf203.xml#vi.xii": "W. H. Fremantle",
               **{f"npnf203.xml#{div}": "W. H. Fremantle" for div, _, _ in npnf203.RUFINUS},
               **{f"npnf203.xml#{div}": "Blomfield Jackson" for div, _ in npnf203.THEODORET},
               "npnf110.xml#iii": "George Prevost; revised by M. B. Riddle",
               "npnf111.xml#vi": "J. Walker, J. Sheppard and H. Browne; revised by George B. "
                                 "Stevens",
               "npnf111.xml#vii": "J. B. Morris and W. H. Simcox; revised by George B. "
                                  "Stevens",
               "npnf112.xml#iv": "H. K. Cornish and J. Medley; revised by Talbot W. Chambers",
               "npnf112.xml#v": "J. Ashworth; revised by Talbot W. Chambers",
               "npnf113.xml#iii.iii": "an anonymous Oxford translator; revised by Gross Alexander",
               "npnf113.xml#iii.iv": "W. J. Copeland; revised by Gross Alexander",
               "npnf113.xml#iv.iii": "W. C. Cotton; revised by John A. Broadus",
               "npnf113.xml#iv.iv": "J. Ashworth; revised by John A. Broadus",
               "npnf113.xml#iv.v": "James Tweed; revised by John A. Broadus",
               "npnf113.xml#iv.vi": "James Tweed; revised by John A. Broadus",
               "npnf113.xml#v.iii": "James Tweed; edited by Philip Schaff",
               "npnf113.xml#v.iv": "James Tweed; edited by Philip Schaff",
               "npnf113.xml#v.v": "James Tweed; edited by Philip Schaff",
               "npnf113.xml#v.vi": "James Tweed; edited by Philip Schaff",
               "npnf114.xml#iv": "G. T. Stupart; edited by Philip Schaff",
               **{f"npnf104.xml#{k}": "Richard Stothert"
                  for k in ("iv.iv", "iv.v", "iv.viii", "iv.ix")},
               **{f"npnf104.xml#{k}": "Albert H. Newman" for k in ("iv.vi", "iv.vii", "iv.x")},
               **{f"npnf104.xml#{k}": "J. R. King" for k in ("v.iv", "v.v", "v.vi")},
               **{f"npnf105.xml#{k}": "Peter Holmes; revised by Benjamin B. Warfield"
                  for k in ("x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xix")},
               **{f"npnf105.xml#{k}": "Robert Ernest Wallis; revised by Benjamin B. Warfield"
                  for k in ("xviii", "xx", "xxi.ii", "xxi.iii")},
               "npnf106.xml#v": "William Findlay; revised by D. S. Schaff",
               "npnf106.xml#vi": "S. D. F. Salmond; edited by M. B. Riddle",
               "npnf106.xml#vii": "R. G. MacMullen; edited by Philip Schaff",
               "npnf107.xml#iii": "John Gibb and James Innes",
               "npnf107.xml#iv": "H. Browne; revised by Joseph H. Myers",
               "npnf107.xml#v": "Charles C. Starbuck",
               "npnf108.xml#ii": "The Oxford translation; condensed by A. Cleveland Coxe",
               "npnf114.xml#v": "T. Keble; revised by Frederic Gardiner",
               "npnf213.xml#iii.iv": "J. T. Sarsfield Stopford; revised by John Gwynn",
               "npnf213.xml#iii.v": "J. B. Morris (Hymns I to XIII, from his 1847 version) "
                                    "and A. Edward Johnston (XIV to XIX); revised by John "
                                    "Gwynn",
               "npnf213.xml#iii.vi": "A. Edward Johnston; revised by John Gwynn",
               "npnf213.xml#iii.vii": "J. B. Morris (from his 1847 version); revised by John "
                                      "Gwynn",
               "npnf213.xml#iii.viii": "A. Edward Johnston; revised by John Gwynn",
               "npnf213.xml#iii.ix": "A. Edward Johnston; revised by John Gwynn",
               # NPNF2-04: Robertson's own, and the Oxford translations he revised.
               **{f"npnf204.xml#{k}": "Archibald Robertson"
                  for k in ("vi.ii", "x.ii", "xi.ii", "xxiii.ii", "xxiv.ii", "xxv.ii.ii",
                            "xxv.iii.iv")},
               **{f"npnf204.xml#{k}": "John Henry Newman; revised by Archibald Robertson"
                  for k in ("xiv.ii", "xv.ii", "xxi.ii", "xxii.ii")},
               **{f"npnf204.xml#{k}": "Miles Atkinson; revised by Archibald Robertson"
                  for k in ("xii.ii", "xiii.ii", "xvii.ii", "xviii.ii", "xix.ii", "xx.ii")},
               "npnf204.xml#xvi.ii": "H. Ellershaw",
               **{f"npnf204.xml#{k}": "Henry Burgess; revised by Miss Payne Smith"
                  for k in ("xxv.iii.ii", "xxv.iii.iii")},
               # NPNF2-05: the printed Contents of Volume V (1893), work by work.
               "npnf205.xml#viii.i": "William Moore (Book I and the letters), H. C. Ogle revised by Henry Austin Wilson (Books II, X to XII), Henry Austin Wilson (Books III to IX)",
               "npnf205.xml#viii.ii": "M. Day, completed and revised by William Moore",
               "npnf205.xml#viii.iii": "William Moore",
               "npnf205.xml#viii.iv": "Henry Austin Wilson",
               "npnf205.xml#viii.v": "Henry Austin Wilson",
               "npnf205.xml#viii.vi": "Henry Austin Wilson",
               "npnf205.xml#ix.ii": "William Moore",
               "npnf205.xml#ix.iii": "William Moore",
               "npnf205.xml#ix.iv": "William Moore",
               "npnf205.xml#x.ii": "Henry Austin Wilson",
               "npnf205.xml#x.iii": "William Moore",
               "npnf205.xml#xi.ii": "William Moore",
               "npnf205.xml#xii.ii": "William Moore",
               "npnf205.xml#xii.iii": "Henry Austin Wilson",
               "npnf205.xml#xiii": "H. C. Ogle (Letters I to XIV), Henry Austin Wilson (XV and XVI), William Moore (XVII and XVIII)",
               # NPNF2-09: Sanday's preface.
               "npnf209.xml#ii.iv.ii": "L. Pullan",
               "npnf209.xml#ii.v.ii": "E. W. Watson (Books I to VII), E. N. Bennett (VIII and "
                                      "XII) and S. C. Gayford (IX to XI)",
               "npnf209.xml#ii.vi.ii": "H. F. Stewart",
               "npnf209.xml#iii.iv": "S. D. F. Salmond",
               # NPNF2-11: each part's title page.
               **{f"npnf211.xml#{k}": "Alexander Roberts"
                  for k in ("ii.ii", "ii.iii", "ii.iv", "ii.v", "ii.v.i", "ii.v.ii", "ii.vi")},
               "npnf211.xml#iii": "C. A. Heurtley",
               **{f"npnf211.xml#{k}": "Edgar C. S. Gibson" for k in ("iv.iii", "iv.iv", "iv.vii")}}
# A volume's shared facts where its only row is a built work's, whose own facts differ
# (On the Incarnation's row records that its translation was first printed in 1885).
VOLUME_FACTS = {"church-fathers/npnf204.xml": {
    "edition": "Nicene and Post-Nicene Fathers, 2nd series, vol. 4, Athanasius: Select Works and "
               "Letters, ed. Archibald Robertson (New York: Christian Literature Company; "
               "Oxford: Parker, 1892)",
    "translator": "several (named in the volume)", "first_published": 1892}}
# Works first published after the volume row's year: Parker's part 2, the Hierarchies (1899).
FIRST_PUBLISHED = {"dionysius-works.xml#iii.ii": 1899, "dionysius-works.xml#iii.iii": 1899}


def rights_rows(documents) -> list[dict]:
    """The inventory with each NPNF volume's row replaced by one row per built work (R6:
    "The ingesting PR splits them into per-work rows"), each a copy of the volume's facts
    under the work's title, marked built."""
    rows = rights_inventory.load()
    volumes = {}
    for d in documents:
        if d.metadata["source_key"] in EXCLUDED_DOCUMENTS:
            continue        # built only to be recorded as left out
        path = f"church-fathers/{d.metadata['source_file']}"
        built = {"work": d.title, "author": d.author, "document_id": d.id,
                 "planned_for": None, "collection": d.collection}
        source = d.metadata["source_key"].rsplit("/", 1)[-1]
        if source in FIRST_PUBLISHED:
            built["first_published"] = FIRST_PUBLISHED[source]
        if source in TRANSLATORS:
            built["translator"] = TRANSLATORS[source]
        mine = next((r for r in rows if r["source_path"] == path and r["document_id"] == d.id),
                    None)
        if mine is not None:
            mine.update(built)
            continue
        # A volume of two authors has a row for each (NPNF2-07: Cyril, Gregory); a work by
        # another writer in a one-author volume (NPNF2-04's anonymous chronicle) takes the
        # volume's row.
        planned = [r for r in rows if r["source_path"] == path and r["document_id"] is None]
        # A volume whose only row is a built work's (NPNF2-04: On the Incarnation's, 1.8d)
        # lends that row's shared facts to the others until they have rows of their own.
        if not planned and path in VOLUME_FACTS:
            planned = [{**r, "work": None, "document_id": None, **VOLUME_FACTS[path]}
                       for r in rows if r["source_path"] == path][:1]
        key = (path, d.author) if any(r["author"] == d.author for r in planned) else (path,)
        volume = volumes.get(key) or next(
            r for r in planned if len(key) == 1 or r["author"] == d.author)
        volumes[key] = volume
        rows.append({**volume, **built})
    rows = [r for r in rows if not any(r is v for v in volumes.values())]
    rows.sort(key=lambda r: tuple(x or "" for x in rights_inventory.key(r)))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--today", default=date.today().isoformat())
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    staged, entries, rows, problems = plan(registry.current(), args.today)
    print(Counter((e["scope"], e["reason"]) for e in entries))
    for p in problems:
        print(f"problem: {p}")
    if problems or staged is None:
        return 1
    if not args.dry_run:
        registry.write_registry(staged)
        rights_inventory.INVENTORY_PATH.write_text(
            json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
