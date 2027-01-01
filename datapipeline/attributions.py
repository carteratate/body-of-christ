"""Labels, certainty and notes for works that stay (corpus-cleanup 3.2).

Rule H: a work is credited the way the Church's own texts cite it, then by the Clavis,
and a doubtful one carries a certainty label (genuine, disputed, pseudonymous,
anonymous). The wording was approved by Carter on 15 Nov 2026 (Decision log "Labels,
certainty and notes (3.2)"). `scripts/document_facts_registry.py` writes these into
`registry/works.json` from a build, and the build applies them
(`registry.apply_document_facts`), so the registry wins over the adapter. A document or
work the build no longer emits (3.1's removals) loses them on the rerun.

- `DOCUMENTS`, by works.json `work_id`: `credited_as` (the author shown, where it differs
  from the adapter's), `certainty`, `clavis`, `basis` (the research line it rests on),
  `attribution_note` (who wrote it) and `notes` (anything else, such as where fragments
  were preserved). The keys go to the entry's `attribution` and to its facts.
- `WORKS`, by (`work_id`, `work_key`): the same for a work inside a container (D6),
  written onto the entry's `works` row; `author` replaces the adapter's.
- `PASSAGE_NOTES`, by (`work_id`, chapter key): a note on every passage of one chapter,
  written onto the passage registry rows (`note`, one of the registry's overrides); or by
  (`work_id`, passage anchor), on that passage alone.
"""
from __future__ import annotations

MEMO = "docs/research/2026-09-28-rule-1-authorship-verification.md"
R1 = "docs/research/R1-rule-a-dating.md"
PLAN = "docs/2026-09-28-corpus-cleanup-plan.md"

_DOUBTFUL = "Its attribution to {} is doubtful."
_SMYRNA = ("A letter of the Church of Smyrna on Polycarp's death; its writer, Evarestus, is "
           "named in chapter XX.")
_REBAPTISM_COUNCIL = "Its ruling on rebaptizing heretics was not adopted by the Church."
_REBAPTISM_VIEW = "Its view on rebaptizing heretics was not adopted by the Church."
_CATENAE = "catenae, medieval chains of comments on Scripture"
_LATER = "Preserved in quotations by later writers."

DOCUMENTS: dict[str, dict] = {
    # Pseudo-Justin (plan, "Labels for works that stay"; Decision log "Cohortatio").
    "church-fathers/apostolic-fathers/viii.vi": {
        "credited_as": "Pseudo-Justin", "certainty": "pseudonymous", "clavis": "CPG 1083",
        "attribution_note": "Not by Justin Martyr. Riedweg (1994) proposes Marcellus of "
                            "Ancyra, with a question mark.",
        "basis": f"{MEMO} §3, Cohortatio ad Graecos"},
    "church-fathers/apostolic-fathers/viii.vii": {
        "credited_as": "Pseudo-Justin", "certainty": "pseudonymous", "clavis": "CPG 1084",
        "attribution_note": "Not by Justin Martyr; date uncertain.",
        "basis": f"{MEMO} §3, De monarchia"},
    "church-fathers/apostolic-fathers/viii.v": {
        "credited_as": "Pseudo-Justin", "certainty": "pseudonymous", "clavis": "CPG 1082",
        "attribution_note": "Not by Justin Martyr.",
        "basis": f"{MEMO} §3, Oratio ad Graecos"},
    "church-fathers/apostolic-fathers/viii.viii": {
        "certainty": "disputed", "clavis": "CPG 1081",
        "attribution_note": "Authorship disputed; Heimgartner (2001) assigns it to "
                            "Athenagoras.",
        "notes": "Preserved in the Sacra Parallela, a collection of quotations attributed "
                 "to John of Damascus.",
        "basis": f"{MEMO} §3, De resurrectione"},
    # Anonymous works (plan, "Labels"; Decision log "Unknown authors").
    "church-fathers/third-fourth-century/viii.iii": {
        "credited_as": "Anonymous", "certainty": "anonymous",
        "basis": f"{PLAN}, Labels for works that stay (the Didache)"},
    "church-fathers/apostolic-fathers/iii.ii": {
        "credited_as": "Anonymous", "certainty": "anonymous", "clavis": "CPG 1112",
        "basis": f"{MEMO} §10, Epistle to Diognetus"},
    "church-fathers/apostolic-fathers/vi.ii": {
        "credited_as": "Pseudo-Barnabas", "certainty": "pseudonymous",
        "basis": f"{PLAN}, Labels for works that stay"},
    # Hegemonius (Photius, Library, codex 85).
    "church-fathers/third-century-3/vii.iii": {
        "credited_as": "Hegemonius", "certainty": "genuine",
        "attribution_note": "Written by Hegemonius; Archelaus is the bishop who debates "
                            "Mani in it.",
        "basis": f"{MEMO} §10, Acts of Archelaus"},
    "church-fathers/third-century-3/vii.iv": {
        "credited_as": "Hegemonius", "certainty": "genuine",
        "attribution_note": "Written by Hegemonius; Archelaus is the bishop who debates "
                            "Mani in it.",
        "notes": "Preserved in Cyril of Jerusalem's Catechetical Lectures.",
        "basis": f"{MEMO} §10, Acts of Archelaus"},
    # Doubtful works (plan, "Labels"; the ANF editors' judgments in works.json agree).
    "church-fathers/third-century-3/xi.ix": {
        "certainty": "disputed", "attribution_note": _DOUBTFUL.format("Methodius"),
        "basis": f"{PLAN}, Labels for works that stay"},
    "church-fathers/third-century-3/xi.x": {
        "certainty": "disputed", "attribution_note": _DOUBTFUL.format("Methodius"),
        "notes": _LATER, "basis": f"{PLAN}, Labels for works that stay"},
    "church-fathers/third-century-3/vi.ix": {
        "certainty": "disputed", "attribution_note": _DOUBTFUL.format("Pamphilus"),
        "basis": f"{PLAN}, Labels for works that stay"},
    # The whole works of the ANF volumes (1.8e, added under 5.6a, 28 Dec 2026).
    "church-fathers/second-century/vi.v": {
        "certainty": "genuine", "basis": "Quasten I (Spanish), Clement of Alexandria, pp. 330-331"},
    "church-fathers/third-century-2/iv.iii": {
        "certainty": "genuine", "basis": "Quasten I (Spanish), Cyprian, the Vita Cypriani"},
    "church-fathers/third-century-3/xi.iv": {
        "certainty": "genuine", "basis": "Quasten I (Spanish), Methodius, On Free Will"},
    "church-fathers/third-century-3/xi.viii": {
        "certainty": "pseudonymous",
        "attribution_note": "Not by Methodius: no ancient writer mentions it.",
        "basis": "ANF 6, the editor's notice (Dupin); not among Methodius's works in "
                 "Quasten I (Spanish)"},
    "church-fathers/third-century-3/ix.iii": {
        "certainty": "anonymous",
        "attribution_note": "A later legend of Peter of Alexandria's martyrdom, not an "
                            "authentic record of his trial. The end is "
                            "lost.",
        "basis": "Quasten I (Spanish), Peter of Alexandria, pp. 422-426"},
    "church-fathers/third-century-3/v.iv": {
        "certainty": "pseudonymous",
        "attribution_note": "Not by Julius Africanus; an apocryphal legend.",
        "basis": "ANF 6, the editors' notice; not among Africanus's works in Quasten I "
                 "(Spanish)"},
    "church-fathers/third-century-3/v.vi": {
        "certainty": "anonymous",
        "attribution_note": "The manuscripts give it to Julius Africanus, but no ancient "
                            "writer does.",
        "basis": "ANF 6, the Introductory Notice to Julius Africanus"},
    "church-fathers/third-century/vi.vi": {
        "certainty": "genuine", "basis": "Quasten I (Spanish), Julius Africanus"},
    "church-fathers/third-century/iii.xi": {
        "certainty": "anonymous",
        "attribution_note": "Not by Tertullian. The poems are by several unknown writers, "
                            "most of them later than he.",
        "basis": "Quasten I (Spanish), pp. 615-616 (Against Marcion, On the Judgment of the "
                 "Lord); III (Spanish), pp. 370-375 (Genesis, Sodom, Jonah)"},
    "church-fathers/third-fourth-century/vi.i": {
        "credited_as": "Victorinus of Pettau", "certainty": "genuine",
        "basis": "Quasten I (Spanish), Victorinus of Pettau"},
    "church-fathers/third-fourth-century/iv.i": {
        "certainty": "genuine", "basis": "ANF 7, the editors' notices to On Easter"},
    "church-fathers/third-fourth-century/x.iii": {
        "certainty": "anonymous",
        "attribution_note": "Not a letter and not by Clement of Rome: a homily, the oldest "
                            "Christian sermon that survives.",
        "basis": "Quasten I (Spanish), The Second Epistle of Clement, pp. 63-64"},
    "church-fathers/third-fourth-century/xii.ii": {
        "certainty": "anonymous",
        "attribution_note": "The ancient liturgy of Jerusalem, named after the apostle James; "
                            "the text grew over centuries.",
        "basis": "ANF 7, the Introductory Notice to the Early Liturgies"},
    "church-fathers/third-fourth-century/xii.iii": {
        "certainty": "anonymous",
        "attribution_note": "The ancient liturgy of Alexandria, named after the evangelist "
                            "Mark; the text grew over centuries.",
        "basis": "ANF 7, the Introductory Notice to the Early Liturgies"},
    "church-fathers/third-fourth-century/xii.iv": {
        "certainty": "anonymous",
        "attribution_note": "The East Syrian liturgy named after Addai and Mari, held to be "
                            "the apostles of Mesopotamia.",
        "basis": "ANF 7, the Introductory Notice to the Early Liturgies"},
    # Notes on works that stay as credited (plan, "Labels"; D10).
    "church-fathers/apostolic-fathers/v.xxv": {
        "attribution_note": "A legendary account.",
        "basis": f"{PLAN}, Labels for works that stay; D10"},
    "church-fathers/third-century-2/iv.vi": {
        "certainty": "genuine", "notes": _REBAPTISM_COUNCIL,
        "basis": f"{PLAN}, Labels for works that stay"},
    "church-fathers/third-fourth-century/vi.ii": {
        "credited_as": "Victorinus of Pettau", "certainty": "genuine",
        "attribution_note": "This is Jerome's revision of the commentary: he replaced "
                            "Victorinus's comments on the thousand-year reign (Revelation "
                            "20 to 22) with his own.",
        "basis": f"{MEMO} §8, Victorinus of Pettau; the text's chapter 20 is the "
                 "non-millenarian reading Jerome substituted"},
    # The Commentary on S. Luke (5.6a): the sections marked "(fragments)"
    # and passages the print brackets inside other sermons.
    "church-fathers/commentaryluke01cyriuoft-commentary-on-luke": {
        "certainty": "genuine",
        "attribution_note": "Where the Syriac is lost, in whole sermons or parts of them, the text "
                            "comes from extracts in medieval Greek commentaries, some of "
                            "which may not be Cyril's.",
        "basis": "Quasten II (Spanish), Cyril of Alexandria, pp. 133-134 (Rücker's examination of "
                 "the catena fragments); Payne Smith's preface (1859), pp. xvii-xix"},
    # The Dialogue on the Life of Chrysostom (5.6a).
    "church-fathers/thedialogueofpal00mooruoft-dialogue-on-the-life-of-chrysostom": {
        "certainty": "genuine",
        "attribution_note": "The work names no author and is generally attributed to Palladius, "
                            "Bishop of Helenopolis; the bishop who speaks in it is unnamed.",
        "basis": "Herbert Moore's introduction to the translation (S.P.C.K., 1921), pp. xiv–xix"},
    # On Loving God: the translation credit is 1.9's and 2.3's (R5); 3.2's table marks
    # the attribution genuine.
    "medieval/on-loving-god": {
        "certainty": "genuine",
        "basis": f"{PLAN}, Decision log, On Loving God translation; docs/research/"
                 "R5-on-loving-god.md"},
    # Martyrdoms (C-15).
    "church-fathers/apostolic-fathers/iv.iv": {
        "credited_as": "Church of Smyrna", "certainty": "genuine", "attribution_note": _SMYRNA,
        "basis": "The Martyrdom of Polycarp, chapter XX (C-15)"},
    "church-fathers/apostolic-fathers/viii.xi": {
        "credited_as": "Anonymous", "certainty": "anonymous",
        "attribution_note": "An account of the trial and death of Justin and his "
                            "companions; its author is unknown.",
        "basis": "The ANF editor's notice on the Martyrdom of Justin (C-15)"},
    # Fragment collections: where the fragments were preserved (Decision log "Fragment
    # collections (3.2)", 9 Oct 2026), from the ANF editors' source notes.
    "church-fathers/apostolic-fathers/vii.ii": {
        "notes": "Preserved in quotations by later writers, chiefly Irenaeus (Against "
                 "Heresies) and Eusebius (Church History).",
        "basis": "ANF 1, Fragments of Papias, the editor's source notes"},
    "church-fathers/apostolic-fathers/viii.ix": {
        "notes": "Preserved in quotations by later writers, among them Tatian, Irenaeus, "
                 "Methodius and the Sacra Parallela attributed to John of Damascus.",
        "basis": "ANF 1, Other Fragments of Justin, the editor's source notes"},
    "church-fathers/apostolic-fathers/ix.viii": {
        "notes": f"Preserved chiefly in Eusebius (Church History) and in {_CATENAE}.",
        "basis": "ANF 1, Fragments of Irenaeus, the editor's source notes"},
    "church-fathers/third-century-2/v.iii": {
        "notes": "Preserved in Eusebius, Church History.",
        "basis": "ANF 5, Fragments of Caius, the editor's source notes"},
    "church-fathers/third-century-3/iv.iii": {
        "notes": "Preserved chiefly in Eusebius (Church History and Preparation for the "
                 "Gospel) and Athanasius.",
        "basis": "ANF 6, Dionysius, Extant Fragments, the editor's source notes"},
    "church-fathers/third-century-3/iv.iv": {
        "notes": f"Preserved in {_CATENAE}.",
        "basis": "ANF 6, Dionysius, Exegetical Fragments, the editor's source notes"},
    "church-fathers/third-century-3/v.v": {
        "notes": "Preserved chiefly in George Syncellus's Chronography and in Eusebius.",
        "basis": "ANF 6, Julius Africanus, Chronography, the editor's source notes"},
    "church-fathers/third-century-3/xi.v": {
        "notes": "Preserved chiefly in Photius's Library and Epiphanius's Panarion.",
        "basis": "ANF 6, Methodius, Discourse on the Resurrection, the editor's notes"},
    "church-fathers/third-century-3/xi.vi": {
        "notes": "Preserved in Photius's Library and other later collections.",
        "basis": "ANF 6, Fragments of Methodius, the editor's source notes"},
    "church-fathers/third-century-3/xi.xi": {
        "notes": "Preserved in catenae and the Sacra Parallela.",
        "basis": "ANF 6, Some Other Fragments of Methodius, the editor's source notes"},
    "church-fathers/third-century-3/xi.xii": {
        "notes": _LATER, "basis": "ANF 6, Two Fragments, Uncertain, the editor's notes"},
    "church-fathers/third-century-3/ix.vi": {
        "notes": _LATER, "basis": "ANF 6, Fragments of Peter, the editor's source notes"},
}

# Letters by others in Cyprian's Epistles (C-02): 1.8c credits each to its sender and
# titles it; 3.2 marks them genuine. Epistles XXV and XXIX leave under 3.1, XXX too.
_CYPRIAN_SENDERS = ("iv.iv.ii", "iv.iv.xvi", "iv.iv.xviii", "iv.iv.xx", "iv.iv.xxi",
                    "iv.iv.xxxviii", "iv.iv.xlv", "iv.iv.xlvii", "iv.iv.xlix",
                    "iv.iv.lxxiv", "iv.iv.lxxvii", "iv.iv.lxxviii", "iv.iv.lxxix")
_EPISTLES = "church-fathers/third-century-2/iv.iv"
_GREGORY_DUBIOUS = "church-fathers/third-century-3/iii.iv"
_HIPPOLYTUS_APPENDIX = "church-fathers/third-century-2/iii.v"
_PSEUDO_GREGORY = {"author": "Pseudo-Gregory Thaumaturgus", "certainty": "pseudonymous"}
_PSEUDO_HIPPOLYTUS = {"author": "Pseudo-Hippolytus", "certainty": "pseudonymous",
                      "basis": f"{PLAN}, Labels for works that stay; {R1} §2, Hippolytus"}

WORKS: dict[tuple[str, str], dict] = {
    (_GREGORY_DUBIOUS, "iii.iv.iii"): {
        **_PSEUDO_GREGORY, "clavis_ref": "CPG 1772",
        "attribution_note": "Not by Gregory Thaumaturgus.", "basis": f"{MEMO} §4"},
    (_GREGORY_DUBIOUS, "iii.iv.iv"): {
        "author": "Gregory Thaumaturgus", "certainty": "disputed", "clavis_ref": "CPG 1773",
        "basis": f"{MEMO} §4"},
    (_GREGORY_DUBIOUS, "iii.iv.v"): {
        **_PSEUDO_GREGORY, "clavis_ref": "CPG 1775–1776", "basis": f"{MEMO} §4"},
    (_GREGORY_DUBIOUS, "iii.iv.vi"): {
        **_PSEUDO_GREGORY, "clavis_ref": "CPG 1777", "basis": f"{MEMO} §4"},
    # Not in the plan; printed among the dubious writings (Carter, 15 Nov 2026).
    (_GREGORY_DUBIOUS, "iii.iv.ii"): {
        "author": "Gregory Thaumaturgus", "certainty": "disputed", "clavis_ref": "CPG 1787",
        "basis": f"{MEMO} §4"},
    (_GREGORY_DUBIOUS, "iii.iv.vii"): {
        "author": "Gregory Thaumaturgus", "certainty": "disputed",
        "basis": "ANF 6 prints it among the Dubious or Spurious Writings"},
    (_HIPPOLYTUS_APPENDIX, "iii.v.i"): {
        **_PSEUDO_HIPPOLYTUS,
        "basis": _PSEUDO_HIPPOLYTUS["basis"] + "; 7th century (A. Whealey, Byzantion 66, "
                                               "1996), so rule C keeps it"},
    # The lists of the Twelve and the Seventy Apostles (iii.v.ii, iii.v.iii) leave under
    # rule C, rm-7001 to rm-7003 (Carter, 15 Nov 2026).
    (_HIPPOLYTUS_APPENDIX, "iii.v.iv"): {
        "author": "Anonymous", "certainty": "anonymous", "clavis_ref": "CPG 1742",
        "attribution_note": "An Egyptian church order, about 336 to 340.",
        "basis": f"{MEMO} §10, Canons of Hippolytus"},
    (_HIPPOLYTUS_APPENDIX, "iii.v.v"): {
        "author": "Anonymous", "certainty": "anonymous",
        "basis": "A church order; its title says it was wrongly ascribed to Hippolytus"},
    # An editor's judgment rule G removed, kept as a note (plan rule G; Carter, 15 Nov
    # 2026). The plan overrides the others 1.8a copied (works.json editorial_judgments).
    # Its note sits on canon XI alone (PASSAGE_NOTES), the passage it is true of (4.4).
    ("church-fathers/third-century-3/iii.iii", "iii.iii.iii"): {
        "basis": "ANF 6, the editor's elucidation: a genuine epistle, all but the eleventh "
                 "canon"},
    ("church-fathers/third-century-2/iv.vii", "iv.vii.iii"): {
        "author": "Anonymous", "certainty": "anonymous",
        "basis": f"{PLAN}, Decision log, Cyprian's two anonymous treatises kept as "
                 "anonymous"},
    ("church-fathers/third-century-2/iv.vii", "iv.vii.v"): {
        "author": "Anonymous", "certainty": "anonymous",
        "basis": f"{PLAN}, Decision log, Cyprian's two anonymous treatises kept as "
                 "anonymous"},
    ("church-fathers/third-century-2/v.iii", "v.iii.iii"): {
        "author": "Anonymous", "certainty": "anonymous",
        "attribution_note": "Its author is unknown; the editors printed it with Caius's "
                            "fragments on one scholar's guess.",
        # Empty, not null: a work's null field falls back to its document's, and Caius's
        # "Preserved in Eusebius" does not hold for the Fragment.
        "notes": "",
        "basis": f"{MEMO} §10, Muratorian author"},
    ("church-fathers/third-fourth-century/iii.vi", "iii.vi.ii"): {
        "author": "Lactantius", "certainty": "disputed",
        "attribution_note": _DOUBTFUL.format("Lactantius"),
        "basis": f"{PLAN}, Labels for works that stay"},
    # A received work under rule D (D10), not "Anonymous".
    ("church-fathers/third-fourth-century/ix.ix", "ix.ix.vi"): {
        "author": "Attributed to the Apostles", "certainty": "pseudonymous",
        "attribution_note": "Compiled about 380. The Latin West received canons 1 to 50 "
                            "through Dionysius Exiguus; all 85 were confirmed by the "
                            "Council in Trullo (canon 2) and Nicaea II (canon 1).",
        "basis": f"{PLAN}, Decision log, Apostolic Canons; D10; {MEMO} §5, §6"},
    # Their header says "compiled after 1274" (`document_facts.WORK_DATES`), so the note
    # 3.2 gave them goes (4.4, Carter, 20 Nov 2026).
    ("summa", "XP"): {"author": "Thomas Aquinas", "certainty": "genuine",
                      "basis": f"{PLAN}, Labels for works that stay"},
    ("summa", "vii"): {"author": "Thomas Aquinas", "certainty": "genuine",
                       "basis": f"{PLAN}, Labels for works that stay"},
    **{(_EPISTLES, key): {"certainty": "genuine",
                          "basis": "1.8c's sender, from the letter's title line and greeting"}
       for key in _CYPRIAN_SENDERS},
}
WORKS[(_EPISTLES, "iv.iv.lxxiv")]["notes"] = _REBAPTISM_VIEW

# --------------------------------------------------------------------------- 5.6a: Basil

# NPNF2-08 (5.6a, #205). Rule H's sources for Basil's letters, read for 5.6a: Quasten's
# Patrology in its Spanish edition, vol. II (BAC 1978; English vol. III), pp. 244-249, and
# P. J. Fedwick's list of Basil's works with its Dubia and Spuria ("The Works of Basil of
# Caesarea", in Fedwick, ed., Basil of Caesarea: Christian, Humanist, Ascetic, Toronto
# 1981, which follows the Clavis, CPG 2900). The research and each letter's line are in
# R1's 5.6a addendum.
R1_BASIL = f"{R1}, 5.6a addendum (Basil)"
QUASTEN_BASIL = "Quasten, Patrología II (BAC 1978), pp. 244-249"
FEDWICK = "Fedwick (1981), The Works of Basil of Caesarea, Spuria"
_BASIL_LETTERS = "church-fathers/npnf208/ix"
for _work_id, _clavis in (("church-fathers/npnf208/vii", "CPG 2839"),
                          ("church-fathers/npnf208/viii", "CPG 2835"),
                          (_BASIL_LETTERS, "CPG 2900")):
    DOCUMENTS[_work_id] = {"certainty": "genuine", "clavis": _clavis, "basis": R1_BASIL}
SILVAS = "A. M. Silvas, Gregory of Nyssa: The Letters (Brill, 2007), Letters 26 to 28"
# The Address to Young Men (Padelford, 1902).
DOCUMENTS["church-fathers/essaysonstudyuse00plutrich-address-to-young-men"] = {
    "certainty": "genuine", "basis": "Quasten, Patrología II (BAC 1978), p. 236"}
QUASTEN_BASIL_NYSSA = "Quasten, Patrología II (BAC 1978), p. 315"
_NOT_BASIL = "Transmitted among Basil's letters, but not his."
_NYSSA = "Transmitted among Basil's letters; scholars now assign it to Gregory of Nyssa."
_NAZIANZUS = ("Transmitted among Basil's letters; Fedwick (1981) assigns it to Gregory of "
              "Nazianzus.")
# By the letter's div in NPNF2-08 (Letter N is not div N: the volume skips and merges some).
BASIL_LETTER_LABELS = {
    # Letter 8, to the Caesareans: Evagrius Ponticus's (Bousset, Melcher; Quasten; Fedwick,
    # Spuria). It stays, labelled as his, by Carter's decision of 24 Nov 2026 (Decision log
    # "Basil's Letter 8 (5.6a)"), though rule A, limit 1 would leave it out.
    "ix.ix": {"author": "Evagrius Ponticus", "certainty": "disputed",
              "attribution_note": "Scholars now give this letter to Evagrius Ponticus, whose "
                                  "teachings the Second Council of Nicaea condemned.",
              "basis": f"{QUASTEN_BASIL} (Bousset, Melcher); {FEDWICK}; Decision log, "
                       "Basil's Letter 8 (5.6a)"},
    # Gregory of Nyssa: Letters 10 and 38 (16 and 189, his Against Eunomius X and On the Holy
    # Trinity, are retired as duplicates of his own texts in NPNF2-05; Carter, 7 Dec 2026).
    "ix.xi": {"author": "Gregory of Nyssa", "certainty": "disputed",
              "attribution_note": _NYSSA,
              "basis": f"{QUASTEN_BASIL} (Pasquali); {FEDWICK}"},
    "ix.xxxix": {"author": "Gregory of Nyssa", "certainty": "disputed", "clavis_ref": "CPG 3196",
                 "attribution_note": _NYSSA, "basis": f"{QUASTEN_BASIL}; {FEDWICK}"},
    # Letters 348 and 342, printed as Basil's to Libanius: Gregory of Nyssa's Letter 27 and the
    # first part of his Letter 28 (Pasquali), slightly altered by whoever placed them among
    # the Libanius correspondence (Maas, 1912; Silvas, 2007). Carter, 7 Dec 2026 (Decision log
    # "Mislabelled letters in Basil's volume (5.6a)").
    "ix.cccxliii": {"author": "Gregory of Nyssa", "certainty": "genuine",
                    "attribution_note": "Gregory of Nyssa's Letter 27 (Pasquali), to the "
                                        "sophist Stagirius, transmitted among Basil's letters "
                                        "as a letter to Libanius.",
                    "basis": f"{SILVAS}; {QUASTEN_BASIL_NYSSA} (Maas)"},
    "ix.cccxxxvii": {"author": "Gregory of Nyssa", "certainty": "genuine",
                     "attribution_note": "The first part of Gregory of Nyssa's Letter 28 "
                                         "(Pasquali), transmitted among Basil's letters as a "
                                         "letter to Libanius.",
                     "basis": f"{SILVAS}; {QUASTEN_BASIL_NYSSA} (Maas)"},
    # Gregory of Nazianzus: Letters 47 and 169 to 171 (166 and 321 print no text; 167, his
    # Letter 66, is retired as a duplicate of his own copy in NPNF2-07).
    "ix.xlviii": {"author": "Gregory of Nazianzus", "certainty": "disputed",
                  "attribution_note": "Transmitted among Basil's letters, but written about "
                                      "him; the Benedictine editors give it to Gregory of "
                                      "Nazianzus's father, written in his son's hand.",
                  "basis": f"{FEDWICK} (compares Gregory of Nazianzus, Letter 42); "
                           "NPNF2-08's note on Letter 47"},
    **{div: {"author": "Gregory of Nazianzus", "certainty": "disputed",
             "attribution_note": _NAZIANZUS, "basis": FEDWICK}
       for div in ("ix.clxx", "ix.clxxi", "ix.clxxii")},
    # Basil's own letters to Libanius: Quasten counts 335 to 346 authentic, Fedwick lists
    # these among the Dubia (342, among the Spuria, is Gregory of Nyssa's: above). Limit 2
    # passes them as a Doctor's.
    **{div: {"author": "Basil", "certainty": "disputed",
             "attribution_note": _DOUBTFUL.format("Basil"),
             "basis": f"{QUASTEN_BASIL}; Fedwick (1981), Dubia and Spuria"}
       for div in ("ix.cccxxx", "ix.cccxxxii", "ix.cccxxxiv", "ix.cccxxxix")},
    # Letter 187, the governor Antipater's reply to Letter 186, by its title line, as
    # 1.8c credits Cyprian's correspondents. No source records him as other than a
    # Christian, so rule A presumes him in communion.
    "ix.clxxxviii": {"author": "Antipater", "certainty": "genuine",
                     "basis": "NPNF2-08's title line, \"Antipater to Basil\""},
    # Pseudo-Basil: spurious letters whose writer no source names a heretic (rule B keeps
    # them, labelled).
    **{div: {"author": "Pseudo-Basil", "certainty": "pseudonymous",
             "attribution_note": _NOT_BASIL, "basis": f"{QUASTEN_BASIL}; {FEDWICK}"}
       for div in ("ix.xlii", "ix.xliii", "ix.xliv", "ix.xlv", "ix.xlvi", "ix.li",
                   "ix.lxxxii", "ix.ccclvii")},
    # The Libanius letters Fedwick lists as spurious; Quasten calls the letters after 346
    # but 358 "spurious, or at least doubtful".
    **{div: {"author": "Pseudo-Basil", "certainty": "pseudonymous",
             "attribution_note": _NOT_BASIL, "basis": f"{FEDWICK}; {QUASTEN_BASIL}"}
       for div in ("ix.cccxlv", "ix.cccxlvi", "ix.cccxlviii", "ix.cccli", "ix.cccliv")},
    # Letter 197's second section, on Dionysius's relics (`_LETTER_PARTS`).
    "ix.cxcviii/2": {"author": "Pseudo-Basil", "certainty": "pseudonymous",
                     "attribution_note": "A later addition to Basil's letter to Ambrose.",
                     "basis": f"{QUASTEN_BASIL} (Cavallin 1945); {FEDWICK}"},
    # Letter 360, on images: spurious, but quoted by the Second Council of Nicaea, so a
    # received work that stays under rule D.
    "ix.ccclv": {"author": "Pseudo-Basil", "certainty": "pseudonymous",
                 "attribution_note": "Not by Basil. The Second Council of Nicaea (787) "
                                     "quoted it as his.",
                 "basis": f"{QUASTEN_BASIL}; {FEDWICK}; rule D (quoted in Nicaea II, act "
                          "4)"},
}
WORKS.update({(_BASIL_LETTERS, div): labels for div, labels in BASIL_LETTER_LABELS.items()})
# ---------------------------------------------------------- 5.6a: Cyril and Gregory

# NPNF2-07 (5.6a, #205). Both are Doctors; the volume prints only their own works. The
# Mystagogical Lectures' authorship is disputed (Quasten, Patrología II, pp. 404-407: one
# manuscript gives them to Cyril's successor John and three to Cyril and John; the evidence
# decides nothing); the
# Catechism cites them as Cyril's ("St. Cyril of Jerusalem, Catech. myst."), so rule H
# credits him and the certainty says the rest.
R1_NPNF207 = f"{R1}, 5.6a addendum (Cyril and Gregory of Nazianzus)"
for _work_id in ("church-fathers/npnf207/ii", "church-fathers/npnf207/iii",
                 "church-fathers/npnf207/iv"):
    DOCUMENTS[_work_id] = {"certainty": "genuine", "basis": R1_NPNF207}
WORKS[("church-fathers/npnf207/ii", "ii.iv")] = {
    "author": "Cyril of Jerusalem", "certainty": "genuine", "basis": R1_NPNF207}
WORKS[("church-fathers/npnf207/ii", "ii.xxiii")] = {
    "author": "Cyril of Jerusalem", "certainty": "disputed",
    "attribution_note": "Some manuscripts give these lectures to Cyril's successor, John of "
                        "Jerusalem; the Catechism cites them as Cyril's.",
    "basis": f"Quasten, Patrología II (BAC 1978), pp. 404-407; CCC, footnotes citing "
             f"\"Catech. myst.\"; {R1_NPNF207}"}

# ---------------------------------------------------------- 5.6a: Ambrose

# NPNF2-10 (5.6a, #205). Ambrose is a Doctor; Quasten (Patrología III, ed. Di Berardino,
# pp. 192-204) raises no doubt of any work the volume prints, and of the letters only Ep.
# 23, which it does not print. Symmachus's Memorial leaves under rule A.
R1_AMBROSE = f"{R1}, 5.6a addendum (Ambrose)"
for _div in ("iv.i", "iv.ii", "iv.iii", "iv.iv", "iv.v", "iv.vi", "iv.vii", "iv.viii", "v"):
    DOCUMENTS[f"church-fathers/npnf210/{_div}"] = {"certainty": "genuine",
                                                   "basis": R1_AMBROSE}
DOCUMENTS["church-fathers/npnf210/iv.i"]["clavis"] = "CPL 144"
# The Library of the Fathers' Letters (45, 1881), which does print Ep. 23: its passages say so.
DOCUMENTS["church-fathers/lettersofsambros45ambr-letters"] = {
    "certainty": "genuine", "notes": "Letter XXIII is thought not to be Ambrose's.",
    "basis": f"{R1_AMBROSE}; Quasten III (Spanish), Ambrose, p. 204"}
# Pacian (Library of the Fathers 17, 1844): Quasten counts all three as his.
for _slug in ("letters-to-sympronian", "exhortation-to-penance", "on-baptism"):
    DOCUMENTS[f"church-fathers/epistlesofscypri00cypruoft-{_slug}"] = {
        "certainty": "genuine", "basis": "Quasten III (Spanish), Pacian of Barcelona, pp. 156-158"}

# ---------------------------------------------------------- 5.6a: Chrysostom, NPNF1-09

# NPNF1-09 (5.6a, #205). Chrysostom is a Doctor. Quasten (Patrología II, BAC 1978,
# pp. 470-525) doubts none of the works the volume prints. The two homilies he reports Holl
# giving to Amphilochius, "In illud: Pater si possibile est" and "In paralyticum" (PG 61),
# are not the volume's, which carry other titles ("…and against Marcionists and
# Manichaeans", "…let down through the roof"). Innocent I's two letters
# are credited to him in the build (`_NPNF_SENDERS`).
R1_CHRYSOSTOM = f"{R1}, 5.6a addendum (Chrysostom, NPNF1-09)"
for _div in ("iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv",
             "xvi", "xvii", "xviii", "xix"):
    DOCUMENTS[f"church-fathers/npnf109/{_div}"] = {"certainty": "genuine",
                                                   "basis": R1_CHRYSOSTOM}

# NPNF1-10 (5.6a, #205): the ninety homilies on Matthew, which Quasten (Spanish II, p. 485)
# dates to Antioch, most probably 390, and doubts nowhere.
DOCUMENTS["church-fathers/npnf110/iii"] = {
    "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Chrysostom, NPNF1-10)"}
# NPNF1-11: the homilies on Acts (Constantinople, 400) and Romans (Antioch), undoubted.
for _div in ("vi", "vii"):
    DOCUMENTS[f"church-fathers/npnf111/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Chrysostom, NPNF1-11)"}
# NPNF1-12: the homilies on First and Second Corinthians (Antioch), undoubted.
for _div in ("iv", "v"):
    DOCUMENTS[f"church-fathers/npnf112/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Chrysostom, NPNF1-12)"}
# NPNF1-13: the commentary on Galatians and the homilies on Ephesians to Philemon, undoubted.
for _div in ('iii.iii', 'iii.iv', 'iv.iii', 'iv.iv', 'iv.v', 'iv.vi', 'v.iii', 'v.iv', 'v.v', 'v.vi'):
    DOCUMENTS[f"church-fathers/npnf113/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Chrysostom, NPNF1-13)"}
# NPNF1-01: Augustine's letters, undoubted; the Christians' letters to him are credited to
# their writers in the build (`_NPNF_SENDERS`).
DOCUMENTS["church-fathers/npnf101/vii.1"] = {
    "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Augustine, NPNF1-01)"}
# NPNF1-04: Augustine's anti-Manichaean and anti-Donatist works, undoubted; the opponents
# they print to answer are credited to them in the build (`_NPNF104_SPEAKERS`).
for _div in ("iv.iv", "iv.v", "iv.vi", "iv.vii", "iv.viii", "iv.ix", "iv.x", "v.iv", "v.v",
             "v.vi"):
    DOCUMENTS[f"church-fathers/npnf104/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Augustine, NPNF1-04)"}
# NPNF1-05: Augustine's anti-Pelagian works, undoubted; the opponents they quote to answer
# are credited to them in the build (`_QUOTATIONS`).
for _div in ("x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
             "xxi.ii", "xxi.iii"):
    DOCUMENTS[f"church-fathers/npnf105/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Augustine, NPNF1-05)"}
# NPNF1-06: the Sermon on the Mount, the Harmony of the Gospels and the ninety-seven
# Sermons on Selected Lessons (the Benedictines' genuine sermons 51 to 147), undoubted.
for _div in ("v", "vi", "vii"):
    DOCUMENTS[f"church-fathers/npnf106/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Augustine, NPNF1-06)"}
# NPNF1-07: the Tractates on John, the homilies on 1 John and the Soliloquies, undoubted.
for _div in ("iii", "iv", "v"):
    DOCUMENTS[f"church-fathers/npnf107/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Augustine, NPNF1-07)"}
# NPNF1-08: the Expositions on the Psalms, undoubted.
DOCUMENTS["church-fathers/npnf108/ii"] = {
    "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Augustine, NPNF1-08)"}
# NPNF1-14: the homilies on John (Antioch, c. 391) and Hebrews (Constantinople), undoubted.
for _div in ("iv", "v"):
    DOCUMENTS[f"church-fathers/npnf114/{_div}"] = {
        "certainty": "genuine", "basis": f"{R1}, 5.6a addendum (Chrysostom, NPNF1-14)"}

# ---------------------------------------------------------- 5.6a: Leo and Gregory the Great

# NPNF2-12 and NPNF2-13 (5.6a, #205). Both are Doctors. The letters to them that their
# collections keep are credited to their senders in the build (`_NPNF_SENDERS`); Barmby's
# notes judge four of Gregory's Register doubtful or spurious, labelled here.
R1_LEO_GREGORY = f"{R1}, 5.6a addendum (Leo and Gregory the Great)"
for _work_id, _clavis in (("church-fathers/npnf212/ii.iv", "CPL 1656"),
                          ("church-fathers/npnf212/ii.v", "CPL 1657"),
                          ("church-fathers/npnf212/iii.iv", "CPL 1712"),
                          ("church-fathers/npnf212/iii.v", "CPL 1714"),
                          ("church-fathers/npnf213/ii", "CPL 1714")):
    DOCUMENTS[_work_id] = {"certainty": "genuine", "clavis": _clavis, "basis": R1_LEO_GREGORY}
_BARMBY = "Barmby, NPNF2-13, note to the letter"
_AUTUN = ("Its genuineness, or at least its freedom from later additions, is disputed; the "
          "Benedictine editors defend it.")
WORKS.update({
    # Book IX, 61: Recared's letter, which may be a forgery built on Gregory's to him (IX, 122).
    ("church-fathers/npnf213/ii", "ii.v.xxx"): {
        "author": "Recared", "certainty": "disputed",
        "attribution_note": "Its genuineness is doubted: it may be a forgery based on "
                            "Gregory's letter to Recared.",
        "basis": _BARMBY},
    # Book XIII, 8 and 9: privileges for Queen Brunhild's foundations at Autun.
    **{("church-fathers/npnf213/ii", div): {
        "author": "Gregory the Great", "certainty": "disputed", "attribution_note": _AUTUN,
        "basis": f"{_BARMBY} (Book XIII, 10, on all three)"}
       for div in ("ii.ix.v", "ii.ix.vi")},
    # Book XIV, 17: the reply to Felix of Messana, which Jaffé lists among the spurious.
    ("church-fathers/npnf213/ii", "ii.x.viii"): {
        "author": "Pseudo-Gregory the Great", "certainty": "pseudonymous",
        "attribution_note": "Not by Gregory: an imitation of his style, judged spurious.",
        "basis": f"{_BARMBY}; Jaffé, Regesta Pontificum Romanorum, spuria"},
})
# ---------------------------------------------------------- 5.6a: Pseudo-Dionysius

# Parker's Dionysius (5.6a, #205): an unknown writer of about 500 under the name of
# Dionysius the Areopagite (Acts 17:34), whose four treatises and ten letters the Church
# received (rule D). The eleventh letter, to Apollophanes, is a medieval forgery modelled
# on the seventh (Catholic Encyclopedia, "Dionysius the Pseudo-Areopagite").
R1_DIONYSIUS = f"{R1}, 5.6a addendum (Pseudo-Dionysius)"
_DIONYSIUS_NOTE = ("Written about 500 under the name of Dionysius the Areopagite, the "
                   "Athenian Paul converted (Acts 17:34).")
for _div in ("i.ii", "i.iii", "i.iv", "iii.ii", "iii.iii"):
    DOCUMENTS[f"church-fathers/dionysius-works/{_div}"] = {
        "certainty": "pseudonymous", "attribution_note": _DIONYSIUS_NOTE,
        "basis": R1_DIONYSIUS}
WORKS[("church-fathers/dionysius-works/i.iv", "i.iv.xi")] = {
    "author": "Pseudo-Dionysius", "certainty": "pseudonymous",
    "attribution_note": "A later forgery modelled on Letter VII, outside the corpus the "
                        "other letters belong to.",
    "basis": f"Catholic Encyclopedia (1909), Dionysius the Pseudo-Areopagite; {R1_DIONYSIUS}"}

# NPNF2-13 (5.6a part 2): Ephrem and Aphrahat. Gwynn's edition doubts none of them; the
# labels follow Brock and Beck (R1, 5.6a addendum; Carter, 5 Dec 2026).
R1_EPHREM = f"{R1}, 5.6a addendum (Ephrem and Aphrahat, NPNF2-13)"
_GEDSH = "S. P. Brock, \"Ephrem\", Gorgias Encyclopedic Dictionary of the Syriac Heritage (2011)"
_GUIDE = "S. P. Brock, St. Ephrem: A Brief Guide to the Main Editions and Translations (2012)"
for _div in ("iii.iv", "iii.v", "iii.vii", "iii.viii"):
    DOCUMENTS[f"church-fathers/npnf213/{_div}"] = {
        "certainty": "genuine", "basis": f"{_GEDSH}; {R1_EPHREM}"}
DOCUMENTS["church-fathers/npnf213/iii.ix"] = {
    "certainty": "genuine", "basis": f"S. P. Brock, \"Aphrahat\", Gorgias Encyclopedic "
                                     f"Dictionary of the Syriac Heritage (2011); {R1_EPHREM}"}
# Mitchell's Prose Refutations (1912, 1921): Brock counts both volumes among Ephrem's works.
for _slug in ("proserefutations01ephruoft-prose-refutations", "cu31924092341670-on-virginity"):
    DOCUMENTS[f"church-fathers/{_slug}"] = {"certainty": "genuine", "basis": _GEDSH}
WORKS.update({
    ("church-fathers/npnf213/iii.vi", "iii.vi.ii"): {
        "author": "Ephrem the Syrian", "certainty": "disputed",
        "attribution_note": "Authorship disputed: Beck, their editor, holds only a few of "
                            "these hymns to be Ephrem's; Brock calls them probably not his, "
                            "but early.",
        "basis": f"{_GUIDE}; {_GEDSH}; {R1_EPHREM}"},
    ("church-fathers/npnf213/iii.vi", "iii.vi.xiv"): {
        "author": "Pseudo-Ephrem", "certainty": "pseudonymous",
        "attribution_note": "Not by Ephrem: dialogue poems later attributed to him.",
        "basis": f"{_GUIDE} (Soghyatha 4 to 6); {R1_EPHREM}"},
    ("church-fathers/npnf213/iii.viii", "iii.viii.iii"): {
        "author": "Ephrem the Syrian", "certainty": "disputed",
        "attribution_note": "Authorship unsettled: no modern study decides whether it is "
                            "Ephrem's, and it is missing from the lists of his genuine works.",
        "basis": f"{_GUIDE}; {_GEDSH}; {R1_EPHREM}"},
    ("church-fathers/npnf213/iii.viii", "iii.viii.iv"): {
        "author": "Ephrem the Syrian", "certainty": "disputed",
        "attribution_note": "Beck holds only its core to be Ephrem's, the rest a later "
                            "expansion.",
        "basis": f"{_GEDSH}; {_GUIDE}; {R1_EPHREM}"},
    ("church-fathers/npnf213/iii.ix", "iii.ix.ii"): {
        "author": "Anonymous", "certainty": "anonymous",
        "attribution_note": "The letter of the friend whose questions the Demonstrations "
                            "answer.",
        "basis": f"Gwynn, NPNF2-13, Introductory Dissertation; {R1_EPHREM}"},
})
# ---------------------------------------------------------- 5.6a: Athanasius, NPNF2-04

# NPNF2-04 (5.6a, part 2): Athanasius is a Doctor. Quasten (Patrología II, BAC 1978,
# pp. 25-70) doubts the Fourth Discourse against the Arians ("no cabe considerar a
# Atanasio como autor", p. 31), lists the Statement of Faith among the spurious works
# (p. 34), and reports Hefele's doubt of the two letters from Sardica, which Schwartz and
# others hold genuine (p. 69). The Historia Acephala is a fourth-century Alexandrian
# chronicle and the Index the Syriac collection's introduction to the Festal Letters (p.
# 25). The documents by others the works quote are credited to their writers in the build
# (`ingest.npnf204.DOCUMENTS`).
R1_ATHANASIUS = f"{R1}, 5.6a addendum (Athanasius, NPNF2-04)"
for _div in ("vi.ii", "xi.ii", "xii.ii", "xiii.ii", "xiv.ii", "xv.ii", "xvi.ii", "xvii.ii",
             "xviii.ii", "xix.ii", "xx.ii", "xxi.ii", "xxii.ii", "xxiii.ii", "xxiv.ii",
             "xxv.iii.iii", "xxv.iii.iv"):
    DOCUMENTS[f"church-fathers/npnf204/{_div}"] = {"certainty": "genuine",
                                                   "basis": R1_ATHANASIUS}
DOCUMENTS["church-fathers/npnf204/x.ii"] = {
    "credited_as": "Pseudo-Athanasius", "certainty": "pseudonymous",
    "attribution_note": "Not by Athanasius. Schwartz proposed Eustathius of Antioch; "
                        "Scheidweiler, Marcellus of Ancyra.",
    "basis": f"Quasten, Patrología II, p. 34; {R1_ATHANASIUS}"}
for _div, _what in (("xxv.ii.ii", "A fourth-century chronicle of Alexandria, partly "
                                  "preserved in a Latin translation."),
                    ("xxv.iii.ii", "The introduction to the Syriac collection of the Festal "
                                   "Letters, giving the date and events of each year.")):
    DOCUMENTS[f"church-fathers/npnf204/{_div}"] = {
        "credited_as": "Anonymous", "certainty": "anonymous", "attribution_note": _what,
        "basis": f"Quasten, Patrología II, p. 25; {R1_ATHANASIUS}"}
WORKS[("church-fathers/npnf204/xxi.ii", "xxi.ii.vi.i")] = {
    "author": "Pseudo-Athanasius", "certainty": "pseudonymous",
    "attribution_note": "Not by Athanasius: unlike the first three in content, style and "
                        "aim, it is written against Marcellus of Ancyra's followers; its "
                        "author is unknown.",
    "basis": f"Quasten, Patrología II, pp. 31-32; {R1_ATHANASIUS}"}
WORKS.update({("church-fathers/npnf204/xxv.iii.iv", _div): {
    "author": "Athanasius", "certainty": "disputed",
    "attribution_note": "Known only in Latin; Hefele doubts it, Schwartz and others hold "
                        "it genuine.",
    "basis": f"Quasten, Patrología II, p. 69; {R1_ATHANASIUS}"}
    for _div in ("xxv.iii.iv.i", "xxv.iii.iv.ii")})

# NPNF2-06 (5.6a part 2): Jerome's letters, treatises and prefaces. Quasten doubts none of
# them (vol. IV, Spanish III, pp. 270-283); the three letters he and Fremantle hold
# apocryphal (CXLVIII to CL) are only summarised in the volume and are not built.
R1_JEROME = f"{R1}, 5.6a addendum (Jerome, NPNF2-06)"
for _div in ("v", "vi.i", "vi.ii", "vi.iii", "vi.iv", "vi.v", "vi.vi", "vi.vii", "vi.viii",
             "vi.ix", "vii"):
    DOCUMENTS[f"church-fathers/npnf206/{_div}"] = {
        "certainty": "genuine",
        "basis": f"Quasten, Patrología III (BAC 1981), pp. 270-283; {R1_JEROME}"}
# NPNF2-09 (5.6a part 2): Hilary's De Synodis, De Trinitate and Homilies on the Psalms, and
# John of Damascus's Exposition of the Orthodox Faith. Quasten doubts none of them.
R1_HILARY = f"{R1}, 5.6a addendum (Hilary and John of Damascus, NPNF2-09)"
for _div in ("ii.iv.ii", "ii.v.ii", "ii.vi.ii", "iii.iv"):
    DOCUMENTS[f"church-fathers/npnf209/{_div}"] = {"certainty": "genuine", "basis": R1_HILARY}
# NPNF2-05 (5.6a part 2): Gregory of Nyssa's works. Quasten doubts none (Patrología II,
# pp. 282-331): On the Holy Trinity is his (Mercati), On Pilgrimages and On Infants' Early
# Deaths, once doubted, are accepted, and no letter here is rejected.
R1_NYSSA = f"{R1}, 5.6a addendum (Gregory of Nyssa, NPNF2-05)"
for _div in ('viii.i', 'viii.ii', 'viii.iii', 'viii.iv', 'viii.v', 'viii.vi', 'ix.ii', 'ix.iii', 'ix.iv', 'x.ii', 'x.iii', 'xi.ii', 'xii.ii', 'xii.iii', 'xiii'):
    DOCUMENTS[f"church-fathers/npnf205/{_div}"] = {"certainty": "genuine", "basis": R1_NYSSA}

# NPNF2-11 (5.6a part 2): Vincent's Commonitory and Cassian's three works. Quasten doubts
# none of them (vol. IV, Spanish III, pp. 615-628, 662-668); the Objectiones Vincentianae,
# which some gave Vincent, are not in the volume.
R1_CASSIAN = f"{R1}, 5.6a addendum (Vincent of Lérins and John Cassian, NPNF2-11)"
# Sulpicius Severus: the Life of Martin, three letters, the Dialogues and the Chronicle
# (the Sacred History) are his; the seven letters Clericus gave him are spurious (Quasten,
# vol. IV, Spanish III, p. 655), labelled Pseudo-Sulpicius (Carter, 7 Dec 2026).
R1_SULPICIUS = f"{R1}, 5.6a addendum (Sulpicius Severus, NPNF2-11)"
for _div in ("ii.ii", "ii.iii", "ii.iv", "ii.vi"):
    DOCUMENTS[f"church-fathers/npnf211/{_div}"] = {
        "certainty": "genuine",
        "basis": f"Quasten, Patrología III (BAC 1981), pp. 655-661; {R1_SULPICIUS}"}
DOCUMENTS["church-fathers/npnf211/ii.v"] = {
    "certainty": "pseudonymous",
    "attribution_note": "Not by Sulpicius Severus: letters later transmitted under his name.",
    "basis": f"Quasten, Patrología III (BAC 1981), p. 655; Halm, CSEL 1 (1866); {R1_SULPICIUS}"}
DOCUMENTS["church-fathers/npnf211/iii"] = {
    "certainty": "genuine",
    "basis": f"Quasten, Patrología III (BAC 1981), pp. 662-668; {R1_CASSIAN}"}
for _div in ("iv.iii", "iv.iv", "iv.vii"):
    DOCUMENTS[f"church-fathers/npnf211/{_div}"] = {
        "certainty": "genuine",
        "basis": f"Quasten, Patrología III (BAC 1981), pp. 615-628; {R1_CASSIAN}"}
# Conference XIII, on the protection of God: kept (rule A names no act against Cassian or
# it), with a note on its account of how good will begins (XIII 8, 11), which Prosper of
# Aquitaine answered and the Second Council of Orange (529, canons 5 to 7) taught against,
# as Cyprian's Letter 74 carries one on rebaptism.
WORKS[("church-fathers/npnf211/iv.iv", "iv.v.iv")] = {
    "author": "John Cassian", "certainty": "genuine",
    "notes": "Its view that good will can begin in us before grace helps it was not adopted "
             "by the Church: the Second Council of Orange (529) taught that even the "
             "beginning of faith is God's gift.",
    "basis": f"Quasten, Patrología III (BAC 1981), pp. 620, 626-627; {R1_CASSIAN}"}
# ANF IX (5.6a): Aristides's Apology (Eusebius, HE IV 3; the Syriac found by Rendel
# Harris, 1889) and the Acts of the Scillitan martyrs, an anonymous record.
R1_ANF09 = f"{R1}, 5.6a addendum (Aristides and the Scillitan martyrs, ANF IX)"
DOCUMENTS["church-fathers/anf09/xiii"] = {
    "certainty": "genuine",
    "basis": f"Quasten, Patrología I (BAC 1961), pp. 192-195; {R1_ANF09}"}
DOCUMENTS["church-fathers/anf09/xiv"] = {
    "certainty": "anonymous",
    "attribution_note": "The record of the martyrs' trial at Carthage, 17 July 180.",
    "basis": f"Quasten, Patrología I (BAC 1961), p. 180; {R1_ANF09}"}
# ANF III (5.6a): Tertullian's works of his Catholic years, genuine (Quasten vol. II,
# Spanish I); the Passion of Perpetua and Felicitas, its editor unknown; Against All
# Heresies and Ad Nationes's appended fragment, not Tertullian's (Quasten, "Escritos no
# auténticos").
R1_TERTULLIAN = f"{R1}, 5.6a addendum (Tertullian, ANF III)"
for _div in ("iv.iii", "iv.v", "iv.viii", "iv.x", "v.iii", "v.v", "vi.ii", "vi.iii", "vi.iv",
             "vi.v", "vi.vii"):
    DOCUMENTS[f"church-fathers/anf03/{_div}"] = {
        "certainty": "genuine",
        "basis": f"Quasten, Patrología I (BAC 1961), Tertullian, pp. 555-599; {R1_TERTULLIAN}"}
DOCUMENTS["church-fathers/anf03/vi.vi"] = {
    "certainty": "anonymous",
    "attribution_note": "The record of the martyrdom at Carthage, 7 March 203, with "
                        "Perpetua's own account and Saturus's vision; its editor is "
                        "unknown, perhaps Tertullian.",
    "basis": f"Quasten, Patrología I (BAC 1961), pp. 179-181; {R1_TERTULLIAN}"}
DOCUMENTS["church-fathers/anf03/v.xi"] = {
    "certainty": "pseudonymous",
    "attribution_note": "Not by Tertullian: a catalogue of heresies appended to his "
                        "Prescription, generally taken as a summary of Hippolytus's "
                        "Syntagma.",
    "basis": f"Quasten, Patrología I (BAC 1961), pp. 570, 615; {R1_TERTULLIAN}"}
WORKS[("church-fathers/anf03/iv.viii", "iv.viii.iii")] = {
    "author": "Pseudo-Tertullian", "certainty": "pseudonymous",
    "attribution_note": "Not by Tertullian: a fragment of an apologetic treatise, printed "
                        "after Ad Nationes; its style is not his.",
    "basis": f"Quasten, Patrología I (BAC 1961), p. 614; {R1_TERTULLIAN}"}

# The Creed of Nicaea Letter 125 quotes in Greek is cut under rule E
# (`ingest.church_fathers.NOT_ENGLISH`).
_CREED_NOTE = ("The Creed of Nicaea, which this letter quotes in full, is omitted: the "
               "translator left it in Greek.")

PASSAGE_NOTES: dict[tuple[str, str], str] = {
    # 5.6b: Comper's note, removed under rule G, says she left out a passage of Rolle's
    # Fire of Love, Book I, ch. xii (his three temptations).
    ("medieval/theologians-rolle-fire", "viii.i.xii"):
        "The modern editor left out a short passage of this chapter.",
    # 5.6b: Rickaby's note, removed under rule G, says he paraphrased a sentence of
    # Campion's Tenth Reason (the comparison of the Elizabethan persecution to the Decian).
    ("medieval/theologians-pg13133-txt", "u11"):
        "The translator paraphrases one sentence of this chapter.",
    # 5.6a part 2: Against Jovinianus I 47 and 49 (Carter, 5 Dec 2026).
    ("church-fathers/npnf206/vi.vi", "vi.vi.I/ch-p422"):
        "Jerome here quotes Theophrastus's Golden Book on Marriage at length; the quotation is left out because Theophrastus was not a Christian.",
    ("church-fathers/npnf206/vi.vi", "vi.vi.I/ch-p453"):
        "Jerome here quotes an extract from Seneca, left out because Seneca was not a Christian.",
    # 5.6b: Bernard's Letter LXV, to the canons of Lyons, against their new feast of Mary's
    # Conception (Carter, 4 Dec 2026).
    ("medieval/theologians-bernard-letters", "lxviii"):
        "Written before the Church defined the Immaculate Conception (Pius IX, Ineffabilis Deus, 1854).",
    **{("church-fathers/apostolic-fathers/iii.ii", key):
       "Chapters 11 and 12 are a later addition by another hand."
       for key in ("iii.ii.xi", "iii.ii.xii")},
    # The Canonical Epistle's eleventh canon (ANF 6's elucidation; 3.2, moved by 4.4).
    ("church-fathers/third-century-3/iii.iii", "iii.iii.iii.xi"):
        "This canon is a later addition.",
    (_BASIL_LETTERS, "ix.cxxvi"): _CREED_NOTE,
    # Register I, 25 (to John of Constantinople and the other patriarchs): Barmby prints
    # only the openings of the passages it shares with the Pastoral Rule, pointing to
    # them there (his "III., 4" is Part II, chapter 4); his pointers are cut (rule G).
    ("church-fathers/npnf212/iii.v", "iii.v.i.xviii"):
        "Parts of this letter repeat the Book of Pastoral Rule (Part II, chapters 2 to 7) "
        "and are given only there.",
    # Leo's Letter CI: NPNF prints only part of it (rule G cuts the editor's pointer).
    ("church-fathers/npnf212/ii.iv", "ii.iv.xcvi"):
        "Only chapter III of this letter is translated in this edition.",
    # Register I, 26: NPNF prints only part of it (rule G cuts the editor's pointer).
    ("church-fathers/npnf212/iii.v", "iii.v.i.xix"):
        "This letter opens as Book I, Letter VII does, and its opening is given only there.",
    # Register II, 20: NPNF prints only part of it (rule G cuts the editor's pointer).
    ("church-fathers/npnf212/iii.v", "iii.v.ii.x"):
        "Two passages of this letter repeat Book II, Letter XIX almost word for word and are given only there.",
    # Register XIII, 8: NPNF prints only part of it (rule G cuts the editor's pointer).
    ("church-fathers/npnf213/ii", "ii.ix.v"):
        "Most of this letter is the same as Book XIII, Letter IX, and is given only there.",
    # Register XI, 64: the request for Saint Sixtus's relics and its grant, which Barmby
    # (after Bede's copy and the Lucca manuscript) takes for an interpolation; the passage
    # that holds them, by anchor.
    ("church-fathers/npnf213/ii", "ii.vii.xxx/from-p45"):
        "The request for Saint Sixtus's relics and its grant, in this passage, may be a "
        "later addition: Bede's copy and the Lucca manuscript lack them.",
    # De Decretis 27: Origen's two passages are cut under rule A (Carter, 3 Dec 2026).
    ("church-fathers/npnf204/xiv.ii", "xiv.ii.vi/part-p26"):
        "Athanasius here quotes two passages of Origen, left out because the Church "
        "condemned Origen by name.",
    # 5.6c: the Stations of the Infant Jesus. Grimm's note on p. 333, removed under rule G,
    # says the devotion is not certainly Alphonsus's, though the Redemptorists' tradition
    # has always ascribed it to him (Carter, 9 Dec 2026).
    **{("medieval/theologians-thecompleteascet04liguuoft-incarnation",
        f"incarnation/stations/station-{n}"):
       "The Redemptorists' tradition ascribes these Stations to him; the edition's editor was not certain of it."
       for n in range(1, 13)},
    # De Synodis 34: the Eastern bishops' creed is cut under rule A (Carter, 6 Dec 2026).
    ("church-fathers/npnf209/ii.iv.ii", "ii.iv.ii/s-p84"):
        "Hilary here comments on the creed of the Eastern bishops at Philippopolis (343), "
        "which is left out because the Council of Sardica condemned their leaders by name.",
}

# ---------------------------------------------------------- 5.6a: Boethius's tractates

# Stewart and Rand (Loeb, 1918). Quasten lists Tractates I to III and Against Eutyches
# among Boethius's theological treatises and De fide catholica, which the best manuscripts
# give no title or author, among the works of disputed attribution (p. 256); the Loeb
# editors held it genuine (their note to its title).
QUASTEN_BOETHIUS = "Quasten, Patrología IV (BAC 2000), p. 256"
_BOETHIUS = "church-fathers/boethius-tractates-pg13316-txt"
for _slug in ("trinity", "father-son-spirit", "how-substances-are-good", "eutyches-nestorius"):
    DOCUMENTS[f"{_BOETHIUS}/{_slug}"] = {"certainty": "genuine", "basis": QUASTEN_BOETHIUS}
DOCUMENTS[f"{_BOETHIUS}/catholic-faith"] = {
    "certainty": "disputed",
    "attribution_note": "Its attribution to Boethius is disputed: the best manuscripts give "
                        "it no title or author, though they hold it among his theological "
                        "works.",
    "basis": f"{QUASTEN_BOETHIUS}; Stewart and Rand (1918), note to its title"}

# De Sacramentis (Thompson, 1919), credited as the Catechism credits it (the sweep, section 5).
DOCUMENTS["church-fathers/stambroseonmyste00ambr-on-the-sacraments"] = {
    "certainty": "disputed",
    "attribution_note": "Long thought another writer's, as this translation's title has it; scholars now "
                        "generally hold it genuine, written down as it was preached.",
    "basis": "Quasten, Patrología III (BAC 1981), p. 200; the edition's title page"}

# The Didascalia (Connolly, 1929): unnamed, as the Didache (the sweep, section 5).
DOCUMENTS["church-fathers/didascaliaaposto0000unse-didascalia-apostolorum"] = {
    "credited_as": "Anonymous", "certainty": "anonymous",
    "attribution_note": "Written in the name of the twelve apostles by an unknown bishop, probably in northern "
                        "Syria, and known whole only in Syriac; the Greek is lost but for a fragment.",
    "basis": f"Quasten, Patrología I (BAC), pp. 453-455; {PLAN}, Labels for works that stay "
             "(the Didache)"}

# Basil's Ascetic Works (Clarke, 1925; the sweep, section 5).
_ASCETIC = "church-fathers/spckbasil-"
CLARKE_BASIL = "Clarke (1925), pp. 9-12"
QUASTEN_ASCETIC = "Quasten, Patrología II (BAC 1978), pp. 232-234"
for _slug in ("on-the-judgment-of-god", "concerning-faith", "the-morals", "the-longer-rules",
              "the-shorter-rules"):
    DOCUMENTS[_ASCETIC + _slug] = {
        "certainty": "genuine", "basis": f"{QUASTEN_ASCETIC}; {CLARKE_BASIL}"}
DOCUMENTS[_ASCETIC + "preliminary-sketch"] = {
    "certainty": "disputed",
    "attribution_note": "Its attribution to Basil is disputed: some modern scholars have rejected it, but "
                        "this edition's translator, among others, holds it his.",
    "basis": f"{CLARKE_BASIL} (against Morison and Batiffol); {QUASTEN_ASCETIC} (Gribomont)"}
DOCUMENTS[_ASCETIC + "ascetic-discourses"] = {
    "certainty": "pseudonymous",
    "attribution_note": "Handed down among Basil's ascetic works, but scholars now generally hold that "
                        "others wrote them.",
    "basis": f"{CLARKE_BASIL}; {QUASTEN_ASCETIC} (Gribomont)"}

# The Rule of St. Benedict (Hunter Blair, 1906; the sweep, section 5).
DOCUMENTS["church-fathers/ruleofstbenedict00bene-1-the-rule"] = {
    "certainty": "genuine",
    "basis": "Hunter Blair (1906), pp. vii-ix; Gregory the Great, Dialogues II, 36"}

# Gregory the Great's Dialogues (1608, ed. Gardner, 1911; the sweep, section 5).
DOCUMENTS["church-fathers/dialoguesofsaint00greg-dialogues"] = {
    "certainty": "genuine", "basis": "Gardner (1911), p. xix, from Gregory's Letters III, 5"}

# Gregory of Tours, the History of the Franks (Dalton, 1927; the sweep, section 5).
DOCUMENTS["church-fathers/historyoffranks0002greg-history-of-the-franks"] = {
    "certainty": "genuine", "basis": "the work's own Preface and Book 10, Chapter 31"}
# Gregory of Nyssa, the Life of St. Macrina (Clarke, 1916; the sweep, section 5).
DOCUMENTS["church-fathers/ldpd-11899093-000-life-of-st-macrina"] = {
    "certainty": "genuine", "basis": "Quasten II (Spanish), pp. 306-307"}
# Optatus, Against the Donatists (Vassall-Phillips, 1917; the sweep, section 5).
DOCUMENTS["church-fathers/theworkofstoptat00philuoft-against-the-donatists"] = {
    "certainty": "genuine", "basis": "Quasten III (Spanish), pp. 141-142, Book 7 included"}
# Ephrem's Select Metrical Hymns and Homilies (Burgess, 1853; the sweep, section 5). Burgess's
# headings give each piece its place in the Roman edition, and Brock's guide says what that is:
# Hymns 1 to 22 and 26 are Necrosima, whose attribution he calls dubious; the rest to 34 are
# Paraenetica, none of them in Beck's edition; Hymn 35 and the homilies are in Beck's genuine
# cycles.
WORKS.update({
    ("church-fathers/selectmetricalhy00ephrrich-metrical-hymns", "hymns-1-34"): {
        "author": "Ephrem the Syrian", "certainty": "disputed",
        "attribution_note": "Authorship disputed: Brock calls the attribution of Hymns 1 to 22 and "
                            "26 to Ephrem dubious; the others are not among those Beck re-edited.",
        "basis": f"{_GUIDE} (Necrosima and Paraenetica), with Burgess's references to the Roman edition"},
    ("church-fathers/selectmetricalhy00ephrrich-metrical-hymns", "hymn-35"): {
        "author": "Ephrem the Syrian", "certainty": "genuine",
        "notes": "Hymn 35 is Hymn 49 on Faith.",
        "basis": f"{_GEDSH}; Burgess's reference to the Roman edition (Hymns on Faith 49)"},
})
DOCUMENTS["church-fathers/selectmetricalhy00ephrrich-metrical-homilies"] = {
    "certainty": "genuine",
    "notes": "Homilies 1 and 2 are Hymns 11 and 12 on Paradise; 3, 4, 7, 8 and 9 are Hymns 23, 67, "
             "42, 29 and 1 on Faith; 5 and 6 are Hymns 14 and 27 against Heresies.",
    "basis": f"{_GUIDE}; {_GEDSH}; Burgess's references to the Roman edition"}
# Ephrem's Rhythms on the Faith (Morris, 1847; the sweep, section 5): Beck's edition has both cycles
# among the genuine works.
DOCUMENTS["church-fathers/selectworksofsep41ephr-rhythms-upon-the-faith"] = {
    "certainty": "genuine",
    "notes": "The first 80 of the 87 Hymns on Faith.",
    "basis": f"{_GUIDE}; {_GEDSH} (Hymns on Faith, CSCO 154-155)"}
DOCUMENTS["church-fathers/selectworksofsep41ephr-three-rhythms-concerning-the-faith"] = {
    "certainty": "genuine",
    "notes": "The six verse homilies on Faith, which the edition translated here divides into three.",
    "basis": f"{_GUIDE}; {_GEDSH} (Sermones de Fide, CSCO 212-213)"}
# Bishop Sarapion's Prayer-Book (Wordsworth, 1923; the sweep, section 5).
DOCUMENTS["church-fathers/bishopsarapionsp0000john-prayer-book"] = {
    "certainty": "disputed",
    "attribution_note": "Authorship disputed: two of the prayers bear Sarapion's name, and Quasten gives him them all; "
                        "a later study finds several hands, with Sarapion perhaps the compiler.",
    "basis": "Quasten II (Spanish), pp. 88-90; M. E. Johnson, The Prayers of Sarapion of Thmuis "
             "(1995), as reviewed by B. D. Spinks, Journal of Theological Studies, October 1997; Quasten "
             "also lists B. Botte, L'Eucologe de Sérapion est-il authentique? (1964)"}
# Budge's Paradise of the Holy Fathers (1907; the sweep, section 5): four anonymous works.
DOCUMENTS["church-fathers/paradiseorgarden02ann-the-sayings-of-the-holy-fathers"] = {
    "certainty": "anonymous",
    "attribution_note": "Sayings of the monks of the Egyptian desert, first gathered by unknown "
                        "hands, perhaps at the end of the 5th century; some pieces are later, and "
                        "the order is that of a Syriac collection made in the 7th century in the "
                        "Church of the East.",
    "basis": "Quasten II (Spanish), pp. 204-206, which lists this Syriac collection; Budge "
             "1907, I, pp. xxvii-xxviii and xxxvii"}
DOCUMENTS["church-fathers/paradiseorgarden01ann-the-second-book-of-the-histories"] = {
    "certainty": "anonymous",
    "attribution_note": "Stories of monks and nuns by unknown writers, as a Syriac collection of "
                        "the 7th century, made in the Church of the East, has them; it gave them "
                        "to Palladius.",
    "basis": "Budge 1907, I, pp. xxvii-xxviii, and the heading on p. 197"}
DOCUMENTS["church-fathers/paradiseorgarden01ann-the-asketikon-of-the-monks-of-tabenna"] = {
    "certainty": "anonymous",
    "attribution_note": "Stories of Pachomius and his monks by an unknown writer, one of several "
                        "early accounts of his life, from a Syriac collection of the 7th century "
                        "made in the Church of the East.",
    "basis": "Quasten II (Spanish), p. 172, on the Lives of Pachomius; Budge 1907, I, pp. "
             "xxvii-xxviii"}
DOCUMENTS["church-fathers/paradiseorgarden01ann-the-histories-of-the-monks-of-egypt"] = {
    "certainty": "anonymous",
    "attribution_note": "By an unknown writer, one of seven travellers who visited the monks of "
                        "Egypt in 394 and 395; the Syriac wrongly gives it to Jerome.",
    "basis": "Quasten II (Spanish), p. 194; Budge 1907, I, introduction"}
# Adomnán's Life of St. Columba (Reeves, 1874; the sweep, section 5).
DOCUMENTS["church-fathers/lifesaintcolumb00adamgoog-life-of-columba"] = {
    "certainty": "genuine", "basis": "Quasten IV (Spanish), pp. 577-579"}
# Egeria's Pilgrimage (McClure and Feltoe, 1919; the sweep, section 5).
DOCUMENTS["church-fathers/pilgrimageofethe00mccliala-pilgrimage"] = {
    "certainty": "genuine", "basis": "Quasten III (Spanish), pp. 678-681"}
# Patrick's Confession and Letter (White, 1920; the sweep, section 5).
DOCUMENTS["church-fathers/stpatrickhiswrit00whituoft-confession"] = {
    "certainty": "genuine", "basis": "Quasten IV (Spanish), pp. 549-550"}
DOCUMENTS["church-fathers/stpatrickhiswrit00whituoft-letter-to-the-soldiers-of-coroticus"] = {
    "certainty": "genuine", "basis": "Quasten IV (Spanish), pp. 547-549"}

# Fields the registry's `attribution` object takes from DOCUMENTS; the rest are facts.
ATTRIBUTION_KEYS = ("credited_as", "certainty", "clavis", "basis")
