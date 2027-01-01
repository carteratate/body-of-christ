"""Document facts (corpus-cleanup 2.3): each document's genre, issuer, date, translation,
source credit and notes, as the work registry holds them.

`derive` computes one document's facts from an adapter's build (before the registry's
facts are applied), its rights-inventory row and its works.json entry.
`scripts/document_facts_registry.py` writes them into `registry/works.json`, and the
build sets them on every Document (`registry.apply_document_facts`), so the registry
wins over the adapter. The stage writes them into `staging.documents` (2.2w), and they
reach live at the Phase 4 apply (D7).

The rules, from the spec and Carter's answers of 13 Nov 2026 (Decision log "Source
credits for document facts (2.3)"):

- `genre`: a papal document's `metadata["genre"]` (1.3b, `papal_genres.csv`), and a
  Church law document's where its adapter sets one (Universi Dominici Gregis and Normas
  Nonnullas, 5.4); `catechism`
  and `code` for the Catechism and the Code, `compendium` for the Compendium (5.5); a Church Fathers work's from
  `FATHERS_GENRES` (3.2); a 5.6b theologian's from its `ingest.theologians.WORKS` entry;
  a 5.6c scanned work's from its adapter's `metadata["genre"]`; a Roman Curia
  document's `metadata["genre"]`, the page's own kind in D5's Curia values (5.3a);
  otherwise none.
- `form`: how the papal chancery issued a papal document, `bull` or `brief`, from its
  `metadata["form"]` (1.3b, `papal_genres.csv`; issue #330); none where none is recorded,
  and for every other document.
- `issuer`, `issuer_label` (D11): the pope from `metadata["pope"]`, for a papal document
  and for a pope's law in Church law (5.4); the council a council document comes from;
  the Holy See for the Catechism and the Code; for a Roman Curia document, its office's slug
  (`ddf`; `ccdds`, the worship congregation, 5.3b) under the office's name as the page
  prints it (`metadata["issuer"]`, `metadata["issuer_label"]`, 5.3a; Carter, 26 Nov 2026);
  otherwise none.
- `year`, `date_display`: the adapter's, with the corrections below, and the Church
  Fathers' from Quasten's Patrology (`FATHERS_DATES`, 3.2).
- `source_credit`: the rights row's `credit_line`, exactly (0.2). A document that also
  holds texts from another edition names both (`COMBINED_CREDITS`). A document held for
  permission (an open `document` removal) shows nowhere and has none.
- `translation`: the edition or translator shown to users, empty where the credit line
  already names the translation ("Translated by …", "Translation from …", "Official
  English version …"), so an opened passage does not say it twice (Carter's answer 7A).
  Only a credit naming just where the text came from (CCEL, eBible, the © line, "Text:",
  the USCCB notice) leaves the translation line.
- `notes`: the adapter's (an extract's omitted paragraphs, 1.3d; the Code's held canons;
  3.3's omitted Latin), or 3.2's (`attributions.DOCUMENTS`). A document given both fails.
- `attribution_note`: 3.2's (`attributions.DOCUMENTS`).
- `superseded_by`, `superseded_note`: no rule sets them; a value already in the
  registry is kept, as 5.4's history documents' are.
"""
from __future__ import annotations

import re

import attributions
import card_notes
import identity
from ingest import theologians
from model import Document

# The papal collection under its key since 5.1b.3, and the old keys it replaces.
PAPAL_COLLECTIONS = ("papal", "encyclicals", "apostolic-exhortations", "papal-documents")
HOLY_SEE = ("holy-see", "Holy See")
VATICAN_CREDIT = "© Dicastery for Communication – Libreria Editrice Vaticana"

# A dating line the build's year disagrees with (C-05): the source's own date wins.
YEAR = {
    # Dated 27 April 1859, in the thirteenth year of Pius IX; the manifest says 1858.
    "encyclicals/cum-sancta-mater-ecclesia": 1859,
    # Written 1265 to 1274; the adapter sets no year.
    "summa": 1265,
}
DATE_DISPLAY = {"summa": "1265 to 1274"}
# A genre the collection's own does not give (D5): the Compendium of the Catechism (5.5).
GENRES = {"catechism/compendium": "compendium",
          # 5.6b: Gaunilo's reply and Anselm's answer, apologetics (`other`, as the
          # spec's theologians are).
          "medieval/proslogium-monologium-and-cur-deus-homo/v": "other"}

# One credit naming every edition a document holds (Carter's answer 5A). Each starts
# with the main row's credit line, which `test_document_facts` checks.
COMBINED_CREDITS = {
    # Hopkins's Nos. 73 and 74, which Project Gutenberg's transcription lacks (Carter, 6 Dec
    # 2026).
    "medieval/theologians-pg22403-txt":
        "Sourced via Project Gutenberg; Nos. 73 and 74 via Wikisource",
    # Stromata III, which ANF left in Latin, in Chadwick's English (#399; Carter, 21 Nov
    # 2026).
    "church-fathers/second-century/vi.iv":
        "Sourced via CCEL.org; Book III translated by Henry Chadwick (1954)",
    "councils/ecum-03-council-of-ephesus":
        "Sourced via CCEL.org; Nestorius's second letter to Cyril translated by James "
        "Chrystal (1895)",
    "councils/ecum-07-second-council-of-nicaea":
        "Sourced via CCEL.org; the four anathemas concerning holy images from Hefele's "
        "History of the Councils, translated by William R. Clark (1896)",
    "councils/ecum-08-fourth-council-of-constantinople":
        "Translated by H. J. Schroeder (1937); five canons and an extract of canon 17 by "
        "Roy J. Deferrari (1957)",
    "councils/ecum-13-first-council-of-lyons":
        "Translated by H. J. Schroeder (1937); the bull deposing Frederick II and "
        "constitution I 7 by J. A. Giles (1853)",
    "councils/ecum-16-council-of-constance":
        "Translated by H. J. Schroeder (1937); the condemned articles of Wyclif and Hus and "
        "two extracts by Roy J. Deferrari (1957)",
    "councils/ecum-17-council-of-basel-ferrara-florence":
        "Translated by H. J. Schroeder (1937); the extracts of three decrees by Roy J. "
        "Deferrari (1957)",
    "councils/ecum-18-fifth-lateran-council":
        "Translated by H. J. Schroeder (1937); an extract of Pastor aeternus gregem by "
        "Roy J. Deferrari (1957)",
}

# The Church Fathers' dates and genres (3.2; Carter, 14 and 15 Nov 2026, Decision log
# "Dates and genres of the Fathers (2.3)"). Each date is the one J. Quasten's Patrology
# gives for the work (vol. II in English, Westminster 1953; vols. I to III in the Spanish
# edition, BAC); a work Quasten does not date has none. `year` is the sortable start,
# `date_display` what readers see. By works.json work_id: (year, date_display, where).
_CF = "church-fathers/"
FATHERS_DATES = {
    # NPNF2-13: Quasten does not treat the Syriac writers; Brock's GEDSH entries date them.
    _CF + "npnf213/iii.iv": (350, "350 to 373", "GEDSH, Ephrem (Brock); Gwynn"),
    _CF + "npnf213/iii.vii": (363, "363 to 373", "Brock, Brief Guide, Chronology"),
    _CF + "npnf213/iii.ix": (337, "337 to 344", "GEDSH, Aphrahat (Brock)"),
    # NPNF2-06 (5.6a part 2): Quasten vol. IV, read in the Spanish edition (Patrología III,
    # BAC 1981); Fremantle's dates where it gives none.
    _CF + "npnf206/v": (370, "c. 370 to 418", "III (Spanish), Jerome, pp. 270-283; Fremantle"),
    _CF + "npnf206/vi.i": (375, "375 to 379", "III (Spanish), Jerome, pp. 278-279"),
    _CF + "npnf206/vi.ii": (386, "386 to 390", "III (Spanish), Jerome, pp. 278-279"),
    _CF + "npnf206/vi.iii": (390, "390", "III (Spanish), Jerome, pp. 278-279"),
    _CF + "npnf206/vi.iv": (382, "382 or a little before", "III (Spanish), Jerome, pp. 280-281"),
    _CF + "npnf206/vi.v": (383, "c. 383", "Fremantle, NPNF2-06, p. 334"),
    _CF + "npnf206/vi.vi": (393, "393", "Fremantle, NPNF2-06, p. 346"),
    _CF + "npnf206/vi.vii": (406, "406", "III (Spanish), Jerome, pp. 282-283"),
    _CF + "npnf206/vi.viii": (397, "397", "III (Spanish), Jerome, pp. 280-281"),
    _CF + "npnf206/vi.ix": (415, "415", "III (Spanish), Jerome, pp. 282-283"),
    # NPNF2-11 (5.6a part 2): Quasten vol. IV, read in the Spanish edition (Patrología III,
    # BAC 1981). The Institutes come before the Conferences, whose first part followed
    # Castor's death in 425 or 426; the second was finished in 427, the third in 428-429.
    # Sulpicius Severus: Quasten dates the Life, the letters and the Chronicle; the
    # Dialogues he does not.
    _CF + "npnf211/ii.ii": (397, "397; published 400", "III (Spanish), Sulpicius Severus, "
                            "p. 657"),
    _CF + "npnf211/ii.iii": (397, "397 and 398", "III (Spanish), Sulpicius Severus, p. 659"),
    _CF + "npnf211/ii.vi": (404, "finished 404 or later", "III (Spanish), Sulpicius Severus, "
                            "p. 656"),
    _CF + "npnf211/iii": (434, "434", "III (Spanish), Vincent of Lérins, p. 663"),
    _CF + "npnf211/iv.iii": (420, "between 420 and 426", "III (Spanish), John Cassian, "
                             "pp. 616-619"),
    _CF + "npnf211/iv.iv": (425, "425 to 429", "III (Spanish), John Cassian, p. 619"),
    _CF + "npnf211/iv.vii": (430, "430", "III (Spanish), John Cassian, p. 621"),
    # ANF IX (5.6a): Quasten vol. I (Spanish), the Apology addressed to Hadrian (Eusebius);
    # the Scillitan martyrs' trial dated by its record.
    _CF + "anf09/xiii": (117, "under Hadrian (117 to 138)", "I (Spanish), Aristides, p. 192"),
    _CF + "anf09/xiv": (180, "180", "I (Spanish), The Acts of the Scillitan Martyrs, p. 180"),
    # ANF III (5.6a): Quasten vol. II (Spanish I), Tertullian.
    _CF + "anf03/iv.iii": (197, "197", "I (Spanish), Tertullian, pp. 555-556"),
    _CF + "anf03/iv.v": (197, "197 (or 202)", "I (Spanish), Tertullian, pp. 591-592"),
    _CF + "anf03/iv.viii": (197, "197", "I (Spanish), Tertullian, pp. 555-556"),
    _CF + "anf03/iv.x": (197, "197", "I (Spanish), Tertullian, pp. 564-565"),
    _CF + "anf03/v.iii": (200, "c. 200", "I (Spanish), Tertullian, pp. 570-571"),
    _CF + "anf03/v.v": (200, "200", "I (Spanish), Tertullian, pp. 575-576"),
    _CF + "anf03/vi.ii": (203, "203", "I (Spanish), Tertullian, pp. 598-599"),
    _CF + "anf03/vi.iii": (198, "198 to 200", "I (Spanish), Tertullian, pp. 577-578"),
    _CF + "anf03/vi.iv": (198, "198 to 200", "I (Spanish), Tertullian, pp. 594-595"),
    _CF + "anf03/vi.v": (197, "197 (or 202)", "I (Spanish), Tertullian, pp. 589-590"),
    _CF + "anf03/vi.vii": (200, "200 to 203", "I (Spanish), Tertullian, pp. 596-597"),
    _CF + "anf03/vi.vi": (203, "203", "I (Spanish), The Passion of Perpetua and Felicitas, p. 179"),
    _CF + "apostolic-fathers/ii.ii": (96, "c. 96", "I, Clement of Rome"),
    _CF + "apostolic-fathers/iv.ii": (110, "c. 110 to 135",
                                      "I, Polycarp (Harrison's two letters)"),
    _CF + "apostolic-fathers/iv.iv": (156, "156", "I, Polycarp, The Martyrdom"),
    **{_CF + f"apostolic-fathers/v.{n}": (110, "c. 110", "I, Ignatius; Polycarp")
       for n in ("ii", "iii", "iv", "v", "vi", "vii", "viii")},
    _CF + "apostolic-fathers/vi.ii": (130, "c. 130 to 138", "I, The Epistle of Barnabas"),
    _CF + "apostolic-fathers/vii.ii": (130, "c. 130", "I, Papias"),
    _CF + "apostolic-fathers/viii.ii": (148, "148 to 161", "I, Justin, the Apologies"),
    _CF + "apostolic-fathers/viii.iii": (148, "148 to 161", "I, Justin, the Apologies"),
    _CF + "apostolic-fathers/viii.xi": (165, "c. 165", "I, Justin, his death"),
    _CF + "second-century/ii.ii": (140, "c. 140 to 150", "I, The Shepherd of Hermas"),
    _CF + "second-century/ii.iii": (140, "c. 140 to 150", "I, The Shepherd of Hermas"),
    _CF + "second-century/ii.iv": (140, "c. 140 to 150", "I, The Shepherd of Hermas"),
    _CF + "second-century/iv.ii": (180, "shortly after 180", "I, Theophilus"),
    _CF + "second-century/v.ii": (177, "c. 177", "I, Athenagoras, the Plea"),
    # 5.6a: the ANF volumes' whole works (1.8e).
    _CF + "third-century/vi.vi": (240, "c. 240", "I (Spanish), Julius Africanus"),
    _CF + "third-fourth-century/iv.i": (None, "6th century",
                                        "ANF VII, note to On Easter: Venantius Fortunatus"),
    _CF + "third-fourth-century/x.iii": (150, "c. 150", "I (Spanish), Second Clement, p. 64"),
    _CF + "third-fourth-century/viii.iii": (None, "1st century", "I, The Didache"),
    _CF + "third-century/iii.v": (200, "200 to 206", "II, Tertullian, To His Wife"),
    _CF + "third-century-2/iv.iv": (249, "249 to 258", "II, Cyprian, his episcopate"),
    _CF + "third-century-2/iv.v": (249, "249 to 257", "II, Cyprian, the treatises"),
    _CF + "third-century-2/iv.vi": (256, "256", "II, Cyprian, the synod of September 256"),
    _CF + "third-century-2/vii.iii": (253, "253 to 257", "II, Ad Novatianum"),
    _CF + "third-century-2/vii.iv": (256, "256 to 258", "II, De rebaptismate"),
    _CF + "third-century-3/v.v": (221, "c. 221", "II, Julius Africanus, the Chronicles"),
    _CF + "third-century-3/vi.x": (268, "268", "II, Paul of Samosata and Malchion"),
    _CF + "third-century-3/ix.iv": (306, "306", "II, Peter of Alexandria"),
    _CF + "third-century-3/vii.iii": (325, "c. 325 to 350", "II (Spanish), Hegemonius"),
    _CF + "third-century-3/vii.iv": (325, "c. 325 to 350", "II (Spanish), Hegemonius"),
    _CF + "third-century-3/x.iii": (324, "c. 324", "II (Spanish), Alexander of Alexandria"),
    _CF + "third-fourth-century/iii.ii": (304, "304 to 313", "II, Lactantius"),
    _CF + "third-fourth-century/iii.iii": (313, "313 to 314", "II, Lactantius"),
    _CF + "third-fourth-century/iii.iv": (303, "303 to 304", "II, Lactantius"),
    _CF + "incarnation": (318, "c. 318", "II (Spanish), Athanasius"),
    # 5.6a: Athanasius, NPNF2-04 (Spanish vol. II). Quasten dates neither the Statement of
    # Faith, On Luke x. 22, the Defence of Dionysius nor the personal letters.
    _CF + "npnf204/vi.ii": (318, "c. 318", "II (Spanish), Athanasius, p. 29"),
    _CF + "npnf204/xii.ii": (339, "339", "II (Spanish), Athanasius, p. 60"),
    _CF + "npnf204/xiii.ii": (357, "c. 357", "II (Spanish), Athanasius, p. 38"),
    _CF + "npnf204/xiv.ii": (350, "c. 350 to 351", "II (Spanish), Athanasius, p. 65"),
    _CF + "npnf204/xvi.ii": (357, "c. 357", "II (Spanish), Athanasius, p. 43"),
    _CF + "npnf204/xvii.ii": (356, "356 to 357", "II (Spanish), Athanasius, p. 61"),
    _CF + "npnf204/xviii.ii": (357, "357", "II (Spanish), Athanasius, p. 40"),
    _CF + "npnf204/xix.ii": (357, "357", "II (Spanish), Athanasius, p. 40"),
    _CF + "npnf204/xx.ii": (358, "358", "II (Spanish), Athanasius, p. 40"),
    _CF + "npnf204/xxii.ii": (359, "359", "II (Spanish), Athanasius, p. 66"),
    _CF + "npnf204/xxiii.ii": (362, "362", "II (Spanish), Athanasius, p. 59"),
    _CF + "npnf204/xxiv.ii": (369, "369", "II (Spanish), Athanasius, p. 60"),
    _CF + "npnf204/xxv.iii.iii": (329, "329 to 373", "II (Spanish), Athanasius, pp. 56-59"),
    _CF + "city-of-god/iv": (413, "413 to 426", "III (Spanish), Augustine"),
    _CF + "city-of-god/v": (397, "397 to 427", "III (Spanish), Augustine"),
    _CF + "confessions": (397, "397 to 400", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/iv": (399, "399 to 420", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/iv.ii": (421, "c. 421", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/iv.iii": (400, "c. 400", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/iv.iv": (393, "393", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/iv.v": (399, "after 399", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/iv.vi": (391, "391", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.ii": (401, "c. 401", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.iii": (401, "c. 401", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.iv": (414, "c. 414", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.v": (395, "395", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.vi": (420, "420 to 421", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.vii": (401, "c. 401", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.viii": (415, "415", "III (Spanish), Augustine"),
    _CF + "on-the-holy-trinity/v.ix": (424, "424 to 425", "III (Spanish), Augustine"),
    # 5.6a: Basil (Spanish vol. II, English vol. III). The letters, written from his
    # retreat to his death, have no one date there.
    _CF + "npnf208/vii": (375, "c. 375", "II (Spanish), Basil, p. 231"),
    _CF + "npnf208/viii": (None, "before 370", "II (Spanish), Basil, pp. 238-239"),
    # Cyril's lectures: "347 or 348" (Quasten); Gregory's orations and letters span his
    # life, with no one date.
    _CF + "npnf207/ii": (347, "347 or 348", "II (Spanish), Cyril of Jerusalem, p. 404"),
    # 5.6a: Ambrose (Spanish vol. III, ed. Di Berardino). De officiis has no settled date
    # (Baronius 377, the Maurists 391); the letters span his episcopate.
    _CF + "npnf210/iv.i": (None, "between 377 and 391", "III (Spanish), Ambrose, p. 192"),
    _CF + "npnf210/iv.ii": (381, "381", "III (Spanish), Ambrose, p. 197"),
    _CF + "npnf210/iv.iii": (378, "378", "III (Spanish), Ambrose, p. 202"),
    _CF + "npnf210/iv.iv": (377, "377 to 380", "III (Spanish), Ambrose, p. 196"),
    _CF + "npnf210/iv.v": (390, "c. 390", "III (Spanish), Ambrose, p. 199"),
    _CF + "npnf210/iv.vi": (384, "384 to 394", "III (Spanish), Ambrose, p. 201"),
    _CF + "npnf210/iv.vii": (377, "377", "III (Spanish), Ambrose, p. 193"),
    _CF + "npnf210/iv.viii": (377, "377 to 378", "III (Spanish), Ambrose, p. 194"),
    # 5.6a: Chrysostom, NPNF1-09 (Spanish vol. II). Quasten dates neither the letters to
    # Theodore (only "while he was still an anchorite") nor the single homilies.
    _CF + "npnf109/iv": (381, "between 381 and 386",
                         "II (Spanish), John Chrysostom, p. 511"),
    _CF + "npnf109/vi": (380, "c. 380", "II (Spanish), John Chrysostom, p. 516"),
    _CF + "npnf109/ix": (388, "c. 388", "II (Spanish), John Chrysostom, p. 502"),
    _CF + "npnf109/xv": (399, "399", "II (Spanish), John Chrysostom, p. 509"),
    _CF + "npnf109/xvi": (405, "405 or 406", "II (Spanish), John Chrysostom, p. 520"),
    _CF + "npnf109/xvii": (404, "404 to 407", "II (Spanish), John Chrysostom, p. 522"),
    _CF + "npnf109/xviii": (404, "404 to 406", "II (Spanish), John Chrysostom, p. 522"),
    _CF + "npnf109/xix": (387, "387", "II (Spanish), John Chrysostom, p. 508"),
    # NPNF1-10: "con toda probabilidad el año 390", at Antioch.
    _CF + "npnf110/iii": (390, "c. 390", "II (Spanish), John Chrysostom, p. 485"),
    # NPNF1-11: Acts in his third year at Constantinople; Romans at Antioch.
    _CF + "npnf111/vi": (400, "400", "II (Spanish), John Chrysostom, p. 489"),
    _CF + "npnf111/vii": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 491"),
    # NPNF1-12: both series at Antioch, the exact date not to be fixed.
    _CF + "npnf112/iv": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 495"),
    _CF + "npnf112/v": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 495"),
    # NPNF1-13: Galatians, Ephesians and the Pastorals at Antioch; Philippians, Colossians
    # (399, after Eutropius's fall) and Thessalonians at Constantinople.
    _CF + "npnf113/iii.iii": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 496"),
    _CF + "npnf113/iii.iv": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 497"),
    _CF + "npnf113/iv.iii": (398, "between 398 and 404", "II (Spanish), John Chrysostom, p. 497"),
    _CF + "npnf113/iv.iv": (399, "399", "II (Spanish), John Chrysostom, p. 498"),
    _CF + "npnf113/iv.v": (398, "between 398 and 404", "II (Spanish), John Chrysostom, p. 499"),
    _CF + "npnf113/iv.vi": (398, "between 398 and 404", "II (Spanish), John Chrysostom, p. 499"),
    _CF + "npnf113/v.iii": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 500"),
    _CF + "npnf113/v.iv": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 500"),
    _CF + "npnf113/v.v": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 500"),
    # NPNF1-14: John at Antioch, "probablemente hacia el año 391"; Hebrews in his last year
    # at Constantinople, 403-404, published after his death from Constantine's notes.
    _CF + "npnf114/iv": (391, "c. 391", "II (Spanish), John Chrysostom, p. 488"),
    # NPNF1-04: Augustine's anti-Manichaean and anti-Donatist works (Quasten III, Spanish,
    # ed. Di Berardino, pp. 452-458).
    _CF + "npnf104/iv.iv": (388, "388, at Rome", "III (Spanish), Augustine, p. 452"),
    _CF + "npnf104/iv.v": (388, "388, at Rome", "III (Spanish), Augustine, p. 452"),
    _CF + "npnf104/iv.vi": (392, "392", "III (Spanish), Augustine, p. 453"),
    _CF + "npnf104/iv.vii": (392, "28 and 29 August 392, at Hippo",
                             "III (Spanish), Augustine, p. 453"),
    _CF + "npnf104/iv.viii": (396, "c. 396, early in his episcopate",
                              "III (Spanish), Augustine, p. 454"),
    _CF + "npnf104/iv.ix": (397, "397 to 398", "III (Spanish), Augustine, p. 454"),
    _CF + "npnf104/iv.x": (399, "399", "III (Spanish), Augustine, p. 455"),
    _CF + "npnf104/v.iv": (400, "c. 400", "III (Spanish), Augustine, p. 456"),
    _CF + "npnf104/v.v": (398, "between 398 and 401", "III (Spanish), Augustine, p. 457"),
    _CF + "npnf104/v.vi": (417, "417", "III (Spanish), Augustine, p. 458"),
    # NPNF1-05: Augustine's anti-Pelagian works (Quasten III, Spanish, ed. Di Berardino,
    # pp. 460-467). Predestination and Perseverance: Quasten gives no year; NPNF's contents
    # date both 428 or 429.
    _CF + "npnf105/x": (412, "412", "III (Spanish), Augustine, p. 460"),
    _CF + "npnf105/xi": (412, "412, shortly after On the Merits", "III (Spanish), Augustine, p. 461"),
    _CF + "npnf105/xii": (415, "c. 415", "III (Spanish), Augustine, p. 461"),
    _CF + "npnf105/xiii": (415, "c. 415", "III (Spanish), Augustine, p. 462"),
    _CF + "npnf105/xiv": (417, "end of 417", "III (Spanish), Augustine, p. 462"),
    _CF + "npnf105/xv": (418, "mid-418", "III (Spanish), Augustine, p. 463"),
    _CF + "npnf105/xvi": (419, "419 (Book I) and 420 (Book II)", "III (Spanish), Augustine, p. 464"),
    _CF + "npnf105/xvii": (420, "c. 420", "III (Spanish), Augustine, p. 463"),
    _CF + "npnf105/xviii": (420, "c. 420", "III (Spanish), Augustine, p. 464"),
    _CF + "npnf105/xix": (426, "c. 426", "III (Spanish), Augustine, p. 466"),
    _CF + "npnf105/xx": (426, "c. 426 or 427, shortly after On Grace and Free Will", "III (Spanish), Augustine, p. 466"),
    _CF + "npnf105/xxi.ii": (428, "428 or 429", "III (Spanish), Augustine, p. 467; year from NPNF1-05's contents"),
    _CF + "npnf105/xxi.iii": (428, "428 or 429", "III (Spanish), Augustine, p. 467; year from NPNF1-05's contents"),
    # NPNF1-06 (Quasten III, Spanish, pp. 450, 451 and 475): the Sermon on the Mount in his
    # first years as a priest (Retractations I.19), the Harmony c. 400, and the Sermons over
    # nearly forty years of preaching.
    _CF + "npnf106/v": (393, "c. 393, early in his priesthood", "III (Spanish), Augustine, p. 450"),
    _CF + "npnf106/vi": (400, "c. 400", "III (Spanish), Augustine, p. 451"),
    _CF + "npnf106/vii": (391, "391 to 430, preached over nearly forty years",
                          "III (Spanish), Augustine, p. 475"),
    # NPNF1-07 (Quasten III, Spanish, pp. 425, 472 and 473): the Tractates on John, whose
    # dates are disputed (1-54 and 55-124 placed between 406 and 420); the homilies on 1 John
    # at one Easter between 413 and 418; the Soliloquies at Cassiciacum.
    _CF + "npnf107/iii": (406, "406 to 420 (the dates are disputed)", "III (Spanish), Augustine, p. 472"),
    _CF + "npnf107/iv": (413, "one Easter between 413 and 418", "III (Spanish), Augustine, p. 473"),
    _CF + "npnf107/v": (386, "November 386 to March 387, at Cassiciacum",
                        "III (Spanish), Augustine, p. 425"),
    # NPNF1-08 (Quasten III, Spanish, p. 474): the Expositions on the Psalms, from 392
    # (Psalms 1-32) to 416, or after 422 for Psalm 118 (here CXIX).
    _CF + "npnf108/ii": (392, "392 to 416, or after 422 for Psalm 118 (CXIX)",
                         "III (Spanish), Augustine, p. 474"),
    _CF + "npnf114/v": (403, "403 or 404", "II (Spanish), John Chrysostom, p. 500"),
    _CF + "npnf113/v.vi": (381, "between 381 and 398", "II (Spanish), John Chrysostom, p. 500"),
    # 5.6c: Cyril on S. John, "antes del año 429"; Quasten gives Jouassard's dating, begun
    # in 425 and finished in 428.
    _CF + "commentaryongosp01cyri-commentary-on-john": (
        425, "425 to 428", "II (Spanish), Cyril of Alexandria, pp. 132-133"),
    # 5.6a: Cyril on S. Luke (Payne Smith, 1859): the sermons argue with Nestorius, and one
    # alludes to the anathemas, so Quasten dates them from the last months of 430 on.
    _CF + "commentaryluke01cyriuoft-commentary-on-luke": (
        430, "from late 430", "II (Spanish), Cyril of Alexandria, p. 133"),
    # 5.6c: Cyril, LFC 47. Quasten does not date That Christ is One ("one of the last").
    _CF + "fivetomesagainst47cyri-five-tomes-against-nestorius": (
        430, "spring 430", "II (Spanish), Cyril of Alexandria, p. 136"),
    _CF + "fivetomesagainst47cyri-scholia-on-the-incarnation": (
        431, "after 431", "II (Spanish), Cyril of Alexandria, p. 137"),
    _CF + "fivetomesagainst47cyri-against-diodore-and-theodore": (
        438, "c. 438", "II (Spanish), Cyril of Alexandria, p. 138"),
    # 5.6a: John Damascene in Allies's translation (1898). Quasten does not reach him. The
    # Apologies answer Leo III's measures against images (726 to 730); Allies's preface
    # (p. xi) dates the sermons on the Assumption "in or about A.D. 727".
    _CF + "stjohndamasceneo00alliuoft-apologia-against-those-who-decry-holy-images": (
        730, "726 to 730", "not in Quasten; Leo III's iconoclast measures, 726 to 730"),
    _CF + "stjohndamasceneo00alliuoft-three-sermons-on-the-assumption": (
        727, "about 727", "not in Quasten; Allies, preface, p. xi"),
    # Boethius's Theological Tractates (5.6a): Quasten, Patrología IV (BAC 2000), p. 257.
    # Against Eutyches and Nestorius answers the question Pope Symmachus's Roman synod of
    # 512 took up; the first three belong to the Theopaschite controversy, shortly before
    # 523; De fide catholica, whose attribution is disputed, is not dated.
    **{f"{_CF}boethius-tractates-pg13316-txt/{slug}": (
        None, "shortly before 523", "Quasten, Patrología IV (BAC 2000), p. 257")
       for slug in ("trinity", "father-son-spirit", "how-substances-are-good")},
    _CF + "boethius-tractates-pg13316-txt/eutyches-nestorius": (
        512, "about 512", "Quasten, Patrología IV (BAC 2000), p. 257"),
    # 5.6a: Eugippius's Life of Severinus (Robinson, 1914), finished in 511.
    _CF + "saintseverinus00eugiuoft-life-of-saint-severinus": (
        511, "511", "IV (Spanish), Eugippius, p. 240"),
    # NPNF2-09 (5.6a part 2): Quasten vol. IV, read in the Spanish edition (Patrología III,
    # BAC 1981): De Trinitate written in exile (356 to 360), De Synodis early in 359, the
    # Homilies on the Psalms after his return. John of Damascus's Exposition, the third part
    # of the Fount of Knowledge, dedicated to Cosmas, bishop of Maiuma from about 743; John
    # died before 754 (Schaff-Herzog).
    # NPNF2-02 (5.6a): the editors' introductions.
    _CF + "npnf202/ii": (439, "after 439", "NPNF2-02, Zenos's introduction"),
    _CF + "npnf202/iii": (443, "about 443 to 444", "NPNF2-02, Hartranft's introduction"),
    # NPNF2-03 (5.6a): Quasten vol. IV, read in the Spanish edition (Patrología III).
    _CF + "npnf203/v.iii": (393, "393", "III (Spanish), Jerome, pp. 268-269"),
    _CF + "npnf203/v.iv": (477, "between 477 and 494", "III (Spanish), pp. 307-308"),
    _CF + "npnf203/vi.x": (401, "401", "NPNF2-03, the editor's note over the letter"),
    _CF + "npnf203/vi.xii": (401, "401 and 402", "III (Spanish), Jerome, pp. 282-283"),
    # Rufinus (5.6a): Quasten's dates for his works before 401.
    **{_CF + f"npnf203/{div}": (year, {397: "397 or 398", 398: "398", 400: "400"}[year],
                                "III (Spanish), Rufinus, pp. 294-298")
       for div, year in (("vi.v", 397), ("vi.vi", 397), ("vi.vii", 398), ("vi.viii", 398),
                         ("vi.ix", 400), ("vi.xiii", 400))},
    _CF + "npnf203/vi.xv": (None, "before 401", "III (Spanish), Rufinus, p. 297"),
    # Theodoret (5.6a; Spanish vol. II, English vol. III): the History finished in exile at
    # Apamea, 449 to 450; the Eranistes about 447. The letters span his episcopate, with no
    # one date (most of Sakkelion's about 449, the appeal to Leo 449, Letter 145 450).
    _CF + "npnf203/iv.viii": (449, "449 to 450", "II (Spanish), Theodoret, p. 612"),
    _CF + "npnf203/iv.ix": (447, "about 447", "II (Spanish), Theodoret, p. 607"),
    _CF + "npnf209/ii.iv.ii": (359, "early 359", "III (Spanish), Hilary of Poitiers, pp. 50-51"),
    _CF + "npnf209/ii.v.ii": (356, "c. 356 to 360", "III (Spanish), Hilary of Poitiers, "
                                                   "pp. 46-49"),
    _CF + "npnf209/ii.vi.ii": (361, "c. 361 to 367", "III (Spanish), Hilary of Poitiers, "
                                                    "pp. 56-59"),
    _CF + "npnf209/iii.iv": (743, "c. 743 to 754", "Schaff-Herzog, John of Damascus"),
    # Bede finished the History in 731, as he says in its last chapter (V 24).
    _CF + "bede-history/v": (731, "731", "Bede, Ecclesiastical History V 24"),
    # Written after Against Heresies, as it says (c. 99): Robinson's dating. Quasten (vol.
    # I, Spanish, pp. 292-293) gives no year.
    _CF + "irenaeus-demonstr/iv": (180, "about 180", "J. A. Robinson, The Demonstration "
                                                     "of the Apostolic Preaching (1920), "
                                                     "Introduction, I"),
    # NPNF2-05 (5.6a part 2): Quasten vol. III, read in the Spanish edition (Patrología II,
    # BAC 1978), else the volume's own table of dates.
    _CF + "npnf205/viii.i": (380, "c. 380 to 383", "II (Spanish), Gregory of Nyssa, p. 286"),
    _CF + "npnf205/viii.ii": (380, "c. 380 or 381", "II (Spanish), Gregory of Nyssa, p. 286"),
    _CF + "npnf205/viii.iii": (377, "377", "NPNF2-05, Dates of Treatises"),
    _CF + "npnf205/viii.iv": (380, "380", "NPNF2-05, Dates of Treatises"),
    _CF + "npnf205/viii.v": (390, "probably 390 (often dated 375)", "II (Spanish), Gregory of Nyssa, p. 288"),
    _CF + "npnf205/viii.vi": (375, "375", "NPNF2-05, Dates of Treatises"),
    _CF + "npnf205/ix.ii": (370, "370 or 371", "II (Spanish), Gregory of Nyssa, p. 300"),
    _CF + "npnf205/ix.iii": (395, "395", "NPNF2-05, Dates of Treatises"),
    _CF + "npnf205/ix.iv": (383, "c. 383", "II (Spanish), Gregory of Nyssa, p. 314"),
    _CF + "npnf205/x.ii": (379, "379", "II (Spanish), Gregory of Nyssa, pp. 293, 308"),
    _CF + "npnf205/x.iii": (379, "379 or 380", "II (Spanish), Gregory of Nyssa, p. 290"),
    _CF + "npnf205/xi.ii": (385, "c. 385", "II (Spanish), Gregory of Nyssa, p. 291"),
    _CF + "npnf205/xii.ii": (381, "381", "II (Spanish), Gregory of Nyssa, p. 310"),
    _CF + "npnf205/xii.iii": (383, "probably 383", "II (Spanish), Gregory of Nyssa, p. 308"),
    # 5.6a: Chrysostom's Four Discourses on Lazarus, preached at Antioch (Discourse I's
    # heading). Quasten dates no discourse; his preaching there ran from 386 to 398.
    _CF + "fourdiscoursesc00johngoog-four-discourses-on-lazarus": (
        386, "at Antioch, between 386 and 398", "II (Spanish), John Chrysostom, p. 502"),
    # 5.6a: Salvian's On the Government of God (Sanford, 1930). Quasten: an allusion to the
    # battle of Toulouse puts it after 440 (Pellegrino: 439 to 451; Griffe: about 445).
    _CF + "ongovernmentofgo00salv-on-the-government-of-god": (
        440, "after 440", "III (Spanish), Salvian of Marseilles, p. 648"),
    # 5.6a: Palladius's Lausiac History (Clarke, 1918), written in 419-420.
    _CF + "lausiachistoryof00palluoft-the-lausiac-history": (
        420, "419 to 420", "II (Spanish), Palladius, p. 194"),
    # 5.6a: Ambrose's On the Sacraments (Thompson, 1919), of the time of On the Mysteries.
    _CF + "stambroseonmyste00ambr-on-the-sacraments": (
        390, "c. 390", "III (Spanish), Ambrose, pp. 199-200"),
    # 5.6a: the Didascalia (Connolly, 1929): the first half, perhaps the first decades, of the
    # 3rd century.
    _CF + "didascaliaaposto0000unse-didascalia-apostolorum": (
        None, "early 3rd century", "I (Spanish), Didascalia, p. 453"),
    # 5.6a: Basil's Ascetic Works (Clarke, 1925). The Morals, with the two discourses that open
    # them, from his years in Pontus; the Rules grew from his first answers to the monks.
    **{_CF + f"spckbasil-{k}": (363, "c. 363", "Clarke (1925), pp. 14-16; II (Spanish), Basil, "
                                                  "p. 233")
       for k in ("on-the-judgment-of-god", "concerning-faith", "the-morals")},
    _CF + "spckbasil-the-longer-rules": (
        358, "c. 358 to 378", "II (Spanish), Basil, pp. 233-234"),
    # The Shorter Rules were given in his episcopate, from 370.
    _CF + "spckbasil-the-shorter-rules": (
        370, "c. 370 to 378", "Clarke (1925), p. 17; II (Spanish), Basil, pp. 233-234"),
    # 5.6a: Gregory the Great's Dialogues (1608, ed. Gardner, 1911).
    _CF + "dialoguesofsaint00greg-dialogues": (593, "593", "Gardner (1911), p. xix"),
    # 5.6a: Gregory of Tours, the History of the Franks (Dalton, 1927).
    _CF + "historyoffranks0002greg-history-of-the-franks": (594, "594", "the closing dates of Book 10, Chapter 31"),
    # 5.6a: Gregory of Nyssa, the Life of St. Macrina (Clarke, 1916).
    _CF + "ldpd-11899093-000-life-of-st-macrina": (380, "c. 380", "Quasten II, Spanish, pp. 306-307: soon after her death in December 379"),
    # 5.6a: Optatus of Milevis, Against the Donatists (Vassall-Phillips, 1917).
    _CF + "theworkofstoptat00philuoft-against-the-donatists": (370, "370 to 374, revised 385 to 390", "Quasten III, Spanish, p. 142"),
    # 5.6a: Ephrem's metrical homilies (Burgess, 1853), from his hymns on Faith, on Paradise and
    # against Heresies; the hymns beside them are mostly disputed and stay undated.
    _CF + "selectmetricalhy00ephrrich-metrical-homilies": (None, "before 373", "GEDSH, Ephrem (Brock): he died in 373"),
    # 5.6a: Ephrem's Rhythms on the Faith (Morris, 1847): his Hymns on Faith, dated as The Pearl
    # (which closes them), and his six verse homilies on Faith, a work of his years in Nisibis.
    _CF + "selectworksofsep41ephr-rhythms-upon-the-faith": (363, "363 to 373", "Brock, Brief Guide, Chronology"),
    _CF + "selectworksofsep41ephr-three-rhythms-concerning-the-faith": (None, "before 363", "Brock, Brief Guide, Chronology"),
    # 5.6a: Bishop Sarapion's Prayer-Book (Wordsworth, 1923).
    _CF + "bishopsarapionsp0000john-prayer-book": (350, "c. 350", "Quasten II (Spanish), p. 88"),
    # 5.6a: Budge's Paradise of the Holy Fathers (1907).
    _CF + "paradiseorgarden02ann-the-sayings-of-the-holy-fathers":
        (None, "perhaps late 5th century", "Quasten II (Spanish), p. 204"),
    _CF + "paradiseorgarden01ann-the-second-book-of-the-histories":
        (None, "by the 7th century", "Budge 1907, I, pp. xxvii-xxviii: in the collection arranged for the Patriarch George"),
    _CF + "paradiseorgarden01ann-the-asketikon-of-the-monks-of-tabenna":
        (None, "by the 7th century", "Budge 1907, I, pp. xxvii-xxviii; Quasten II (Spanish), p. 172, on the Lives"),
    _CF + "paradiseorgarden01ann-the-histories-of-the-monks-of-egypt":
        (400, "c. 400", "Quasten II (Spanish), p. 194"),
    # 5.6a: Adomnán's Life of St. Columba (Reeves, 1874).
    _CF + "lifesaintcolumb00adamgoog-life-of-columba": (692, "c. 692 to 697", "Quasten IV, Spanish, p. 579: probably"),
    # 5.6a: Egeria's Pilgrimage (McClure and Feltoe, 1919).
    _CF + "pilgrimageofethe00mccliala-pilgrimage": (384, "c. 384", "Quasten III, Spanish, p. 679: she writes from Constantinople after the journey Devos dates 381 to 384"),
    # 5.6a: Patrick's two writings (White, 1920). Neither names its year.
    _CF + "stpatrickhiswrit00whituoft-confession": (None, "before c. 461", "Quasten IV, Spanish, pp. 546, 549: written in old age; he died towards 461"),
    _CF + "stpatrickhiswrit00whituoft-letter-to-the-soldiers-of-coroticus": (None, "before c. 461", "Quasten IV, Spanish, pp. 546-548: he died towards 461"),
    # 5.6a: the Rule of St. Benedict (Hunter Blair, 1906).
    _CF + "ruleofstbenedict00bene-1-the-rule": (535, "c. 535", "Hunter Blair (1906), p. vii"),
    # 5.6a: Possidius's Life of St. Augustine (Weiskotten, 1919).
    _CF + "sanctiaugustiniv00poss-life-of-augustine": (
        431, "431 to 439", "III (Spanish), Augustine, p. 409"),
    # 5.6a: Pacian (Library of the Fathers 17, 1844). None of his works is dated; Jerome
    # reports him dead when he wrote De viris illustribus, in 392.
    **{_CF + f"epistlesofscypri00cypruoft-{slug}": (
        392, "before 392", "III (Spanish), Pacian of Barcelona, p. 156")
       for slug in ("letters-to-sympronian", "exhortation-to-penance", "on-baptism")},
    # 5.6a: Ephrem's Prose Refutations (Mitchell, 1912 and 1921): Brock dates them to his
    # years at Edessa, 363 to 373. The discourse On Virginity is not dated.
    _CF + "proserefutations01ephruoft-prose-refutations": (
        363, "363 to 373", "GEDSH, Ephrem (Brock)"),
    # 5.6a: Palladius's Dialogue on the Life of Chrysostom (Moore, 1921), written about 408,
    # in exile at Syene.
    _CF + "thedialogueofpal00mooruoft-dialogue-on-the-life-of-chrysostom": (
        408, "c. 408", "II (Spanish), Palladius, p. 196"),
}
# Works inside a container, by (work_id, work_key), as FATHERS_DATES.
FATHERS_WORK_DATES = {
    # The inquirer's letter, which Demonstration I answers in 337.
    (_CF + "npnf213/iii.ix", "iii.ix.ii"): (337, "by 337", "GEDSH, Aphrahat (Brock)"),
    # Aphrahat dates his Demonstrations: I to X in 336/7, XI to XXII in 343/4.
    **{(_CF + "npnf213/iii.ix", f"iii.ix.{k}"): (337, "337", "GEDSH, Aphrahat (Brock)")
       for k in ("iii", "iv", "v", "vi", "vii")},
    **{(_CF + "npnf213/iii.ix", f"iii.ix.{k}"): (344, "344", "GEDSH, Aphrahat (Brock)")
       for k in ("viii", "ix", "x")},
    # 5.6a: Athanasius's first three Discourses; the Fourth, not his, carries no date.
    **{(_CF + "npnf204/xxi.ii", key): (358, "c. 358", "II (Spanish), Athanasius, pp. 30-31")
       for key in ("xxi.ii.i.i", "xxi.ii.iii.i", "xxi.ii.iv.i")},
    # 5.6a: Ambrose's Sermon against Auxentius, among his letters: Palm Sunday 386.
    (_CF + "npnf210/v", "v.vii"): (386, "386", "III (Spanish), Ambrose, p. 204"),
    (_CF + "third-century-2/iii.iv", "iii.iv.ii.i"): (200, "c. 200", "II, Hippolytus"),
    (_CF + "third-century-2/iii.iv", "iii.iv.i.x"): (204, "c. 204", "II, Hippolytus"),
    (_CF + "third-century-2/v.iii", "v.iii.iii"): (None, "late 2nd century",
                                                   "II, The Muratorian Fragment"),
    # 5.6a: the Mystagogical Lectures carry no date of the prebaptismal ones: Quasten
    # dates only those (347 or 348), and some give these to Cyril's successor John
    # (bishop 386-417).
    (_CF + "npnf207/ii", "ii.xxiii"): (None, "date disputed",
                                       "II (Spanish), Cyril of Jerusalem, pp. 404-407"),
}
# Genres from 2.1's writer genres (Carter, 15 Nov 2026): letters, treatises (apologies
# and dialogues too), commentaries, sermons, poems, manuals, law for church orders, and
# `other` for the Confessions, the Shepherd, martyr accounts, the council's acts and the
# chronicle. A volume of works of differing kinds, or of fragments of lost works of
# several kinds, has none.
_LETTER = ("apostolic-fathers/ii.ii", "apostolic-fathers/iii.ii", "apostolic-fathers/iv.ii",
           *(f"apostolic-fathers/v.{n}" for n in ("ii", "iii", "iv", "v", "vi", "vii",
                                                  "viii", "x", "xi", "xii")),
           "apostolic-fathers/vi.ii", "third-century-2/iv.iv", "third-century-3/v.iii",
           "third-century-3/ix.iv", "third-century-3/x.iii", "third-century-3/vi.vii",
           "third-century-3/vi.viii", "third-century-3/vi.x", "npnf208/ix",
           "npnf207/iv", "npnf212/ii.iv", "npnf212/iii.v", "npnf213/ii", "dionysius-works/i.iv",
           "npnf109/xvii", "npnf109/xviii", "npnf101/vii.1", "npnf104/v.vi",
           *(f"npnf204/{k}" for k in ("xii.ii", "xvii.ii", "xxiii.ii", "xxiv.ii", "xxv.iii.iii",
                                      "xxv.iii.iv")))
_TREATISE = (*(f"npnf104/{k}" for k in ("iv.iv", "iv.v", "iv.vi", "iv.vii", "iv.viii",
                                          "iv.ix", "iv.x", "v.iv", "v.v")),
             "npnf106/vi", "npnf107/v",
             *(f"npnf105/{k}" for k in ("x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii",
                                          "xviii", "xix", "xx", "xxi.ii", "xxi.iii")),
             "apostolic-fathers/viii.ii", "apostolic-fathers/viii.iii",
             "apostolic-fathers/viii.iv", "apostolic-fathers/viii.v",
             "apostolic-fathers/viii.vi", "apostolic-fathers/viii.vii",
             "apostolic-fathers/viii.viii",
             *(f"apostolic-fathers/ix.{n}" for n in ("ii", "iii", "iv", "vi", "vii")),
             "second-century/iv.ii", "second-century/v.ii", "second-century/v.iii",
             "second-century/vi.ii", "second-century/vi.iii", "second-century/vi.iv",
             "third-century-2/iv.v", "third-century-2/iv.vii", "third-century-2/vii.iii",
             "third-century-2/vii.iv", "third-century-3/vii.iii", "third-century-3/vii.iv",
             "third-century-3/xi.iii", "third-century-3/xi.v", "third-century/iii.iii",
             "third-century/iii.v", "third-century/iv.iii", "third-fourth-century/iii.ii",
             "third-fourth-century/iii.iii", "third-fourth-century/iii.iv",
             "third-fourth-century/iii.v", "third-fourth-century/v.ii", "incarnation",
             "npnf208/vii", "npnf212/iii.iv",
             *(f"npnf204/{k}" for k in ("vi.ii", "x.ii", "xiii.ii", "xiv.ii", "xv.ii",
                                        "xviii.ii", "xix.ii", "xxi.ii", "xxii.ii")),
             *(f"npnf109/{k}" for k in ("iv", "v", "vi", "xvi")),
             *(f"npnf210/{k}" for k in ("iv.i", "iv.ii", "iv.iv", "iv.v",
                                       "iv.vi", "iv.vii", "iv.viii")),
             *(f"dionysius-works/{k}" for k in ("i.ii", "i.iii", "iii.ii", "iii.iii")),
             "city-of-god/iv", "city-of-god/v", "on-the-holy-trinity/iv",
             *(f"on-the-holy-trinity/{k}" for k in ("iv.iii", "iv.iv", "iv.v", "iv.vi", "v",
                                                     "v.ii", "v.iii", "v.iv", "v.v", "v.vi",
                                                     "v.vii", "v.viii", "v.ix")))
FATHERS_GENRES = {
    **{_CF + k: "letter" for k in _LETTER},
    _CF + "npnf206/v": "letter",
    **{_CF + f"npnf211/{k}": "treatise" for k in ("iii", "iv.iii", "iv.iv", "iv.vii")},
    **{_CF + f"npnf211/{k}": "letter" for k in ("ii.iii", "ii.v")},
    _CF + "npnf211/ii.iv": "treatise",
    **{_CF + f"npnf211/{k}": "other" for k in ("ii.ii", "ii.vi")},
    _CF + "anf09/xiii": "treatise",
    _CF + "anf09/xiv": "other",
    **{_CF + f"anf03/{k}": "treatise" for k in ("iv.iii", "iv.v", "iv.viii", "iv.x", "v.iii",
                                                "v.v", "v.xi", "vi.ii", "vi.iii", "vi.iv",
                                                "vi.v", "vi.vii")},
    _CF + "anf03/vi.vi": "other",
    **{_CF + f"npnf206/vi.{k}": "treatise" for k in ("iv", "v", "vi", "vii", "viii", "ix")},
    **{_CF + f"npnf206/vi.{k}": "other" for k in ("i", "ii", "iii")},
    **{_CF + k: "treatise" for k in _TREATISE},
    **{_CF + k: "commentary" for k in ("third-fourth-century/vi.ii", "third-century-3/iv.iv",
                                       "npnf110/iii", "npnf111/vi", "npnf111/vii",
                                       "npnf112/iv", "npnf112/v",
                                       "npnf114/iv", "npnf114/v", "npnf106/v", "npnf107/iii", "npnf107/iv", "npnf108/ii",
                                       *(f"npnf113/{d}" for d in ('iii.iii', 'iii.iv', 'iv.iii', 'iv.iv', 'iv.v', 'iv.vi', 'v.iii', 'v.iv', 'v.v', 'v.vi')),
                                       "npnf204/xi.ii",
                                       "commentaryongosp01cyri-commentary-on-john")},
    _CF + "fourdiscoursesc00johngoog-four-discourses-on-lazarus": "sermon",
    _CF + "ongovernmentofgo00salv-on-the-government-of-god": "treatise",
    _CF + "lausiachistoryof00palluoft-the-lausiac-history": "other",   # 5.6a
    _CF + "sanctiaugustiniv00poss-life-of-augustine": "other",
    _CF + "stambroseonmyste00ambr-on-the-sacraments": "sermon",
    **{_CF + f"spckbasil-{k}": v for k, v in (   # 5.6a
        ("preliminary-sketch", "treatise"), ("ascetic-discourses", "sermon"),
        ("on-the-judgment-of-god", "treatise"), ("concerning-faith", "treatise"),
        ("the-morals", "rule"), ("the-longer-rules", "rule"), ("the-shorter-rules", "rule"))},
    _CF + "ruleofstbenedict00bene-1-the-rule": "rule",
    _CF + "dialoguesofsaint00greg-dialogues": "treatise",
    _CF + "historyoffranks0002greg-history-of-the-franks": "other",
    _CF + "ldpd-11899093-000-life-of-st-macrina": "other",
    _CF + "theworkofstoptat00philuoft-against-the-donatists": "treatise",
    _CF + "pilgrimageofethe00mccliala-pilgrimage": "other",
    _CF + "selectmetricalhy00ephrrich-metrical-hymns": "poem",
    _CF + "selectmetricalhy00ephrrich-metrical-homilies": "poem",
    _CF + "selectworksofsep41ephr-rhythms-upon-the-faith": "poem",
    _CF + "selectworksofsep41ephr-three-rhythms-concerning-the-faith": "poem",
    _CF + "lifesaintcolumb00adamgoog-life-of-columba": "other",
    _CF + "stpatrickhiswrit00whituoft-confession": "other",
    _CF + "stpatrickhiswrit00whituoft-letter-to-the-soldiers-of-coroticus": "letter",
    _CF + "didascaliaaposto0000unse-didascalia-apostolorum": "manual",
    _CF + "bishopsarapionsp0000john-prayer-book": "manual",
    _CF + "paradiseorgarden02ann-the-sayings-of-the-holy-fathers": "other",
    _CF + "paradiseorgarden01ann-the-second-book-of-the-histories": "other",
    _CF + "paradiseorgarden01ann-the-asketikon-of-the-monks-of-tabenna": "other",
    _CF + "paradiseorgarden01ann-the-histories-of-the-monks-of-egypt": "other",
    _CF + "moralsonbookofj01greg-morals-on-the-book-of-job": "commentary",   # 5.6a
    _CF + "commentaryluke01cyriuoft-commentary-on-luke": "commentary",   # 5.6a
    _CF + "lettersofsambros45ambr-letters": "letter",   # 5.6a
    _CF + "epistlesofscypri00cypruoft-letters-to-sympronian": "letter",   # 5.6a
    _CF + "epistlesofscypri00cypruoft-exhortation-to-penance": "treatise",
    _CF + "epistlesofscypri00cypruoft-on-baptism": "sermon",
    _CF + "proserefutations01ephruoft-prose-refutations": "treatise",   # 5.6a
    _CF + "cu31924092341670-on-virginity": "sermon",
    _CF + "essaysonstudyuse00plutrich-address-to-young-men": "treatise",
    _CF + "thedialogueofpal00mooruoft-dialogue-on-the-life-of-chrysostom": "other",   # 5.6a
    **{_CF + f"fivetomesagainst47cyri-{k}": "treatise"
       for k in ("five-tomes-against-nestorius", "scholia-on-the-incarnation",
                 "that-christ-is-one", "against-diodore-and-theodore")},
    _CF + "stjohndamasceneo00alliuoft-apologia-against-those-who-decry-holy-images": "treatise",
    _CF + "stjohndamasceneo00alliuoft-three-sermons-on-the-assumption": "sermon",
    **{f"{_CF}boethius-tractates-pg13316-txt/{slug}": "treatise"
       for slug in ("trinity", "father-son-spirit", "how-substances-are-good",
                    "catholic-faith", "eutyches-nestorius")},
    # A saint's Life, as the Life of Antony.
    _CF + "saintseverinus00eugiuoft-life-of-saint-severinus": "other",
    **{_CF + k: "sermon" for k in ("on-the-holy-trinity/iv.vii", "third-century-3/xi.ix",
                                   "third-century-3/xi.x", "npnf208/viii", "npnf207/ii",
                                   "npnf207/iii", "npnf210/iv.iii", "npnf212/ii.v", "npnf106/vii",
                                   *(f"npnf109/{k}" for k in ("vii", "viii", "ix", "x", "xi",
                                                              "xii", "xiii", "xiv", "xv",
                                                              "xix")))},
    _CF + "third-century/v.ii": "poem",
    **{_CF + f"npnf213/{k}": "poem" for k in ("iii.iv", "iii.v", "iii.vi", "iii.vii")},
    _CF + "npnf213/iii.viii": "sermon",
    _CF + "npnf213/iii.ix": "treatise",
    _CF + "third-fourth-century/iii.vi": "poem",
    _CF + "on-the-holy-trinity/iv.ii": "manual",
    _CF + "third-fourth-century/viii.iii": "manual",
    _CF + "third-fourth-century/ix.ix": "law",
    **{_CF + k: "other" for k in ("confessions", "second-century/ii.ii", "second-century/ii.iii",
                                  "second-century/ii.iv", "apostolic-fathers/iv.iv",
                                  "apostolic-fathers/v.xxv", "apostolic-fathers/viii.xi",
                                  "third-century-2/iv.vi", "third-century-3/v.v",
                                  # 5.6a, NPNF2-04: the Life of Antony, the History of the
                                  # Arians, the Historia Acephala and the Festal Index.
                                  "npnf204/xvi.ii", "npnf204/xx.ii", "npnf204/xxv.ii.ii",
                                  "npnf204/xxv.iii.ii",
                                  # 5.6a, NPNF2-02: the histories of Socrates and Sozomen.
                                  "npnf202/ii", "npnf202/iii")},
    # NPNF2-09 (5.6a part 2): De Synodis is a letter to the bishops of Gaul and Britain;
    # the Homilies on the Psalms are Hilary's commentary.
    _CF + "npnf209/ii.iv.ii": "letter",
    _CF + "npnf209/ii.v.ii": "treatise",
    _CF + "npnf209/ii.vi.ii": "commentary",
    _CF + "npnf209/iii.iv": "treatise",
    _CF + "bede-history/v": "other",
    _CF + "irenaeus-demonstr/iv": "treatise",
    _CF + "npnf203/v.iii": "other", _CF + "npnf203/v.iv": "other",
    _CF + "npnf203/vi.x": "letter", _CF + "npnf203/vi.xii": "treatise",
    **{_CF + f"npnf203/{d}": "treatise" for d in ("vi.vi", "vi.ix", "vi.xiii")},
    **{_CF + f"npnf203/{d}": "other" for d in ("vi.v", "vi.vii", "vi.viii", "vi.xv")},
    # Theodoret: the History a chronicle (other), the Eranistes dialogues (a treatise).
    _CF + "npnf203/iv.viii": "other", _CF + "npnf203/iv.ix": "treatise",
    _CF + "npnf203/iv.x": "letter",
    # The ANF volumes' whole works (5.6a, 1.8e); the liturgies are service books (manual).
    **{_CF + k: "sermon" for k in ("second-century/vi.v", "third-century-3/xi.viii",
                                   "third-fourth-century/x.iii")},
    **{_CF + k: "treatise" for k in ("third-century-3/xi.iv", "third-fourth-century/vi.i")},
    **{_CF + k: "poem" for k in ("third-century/iii.xi", "third-fourth-century/iv.i")},
    **{_CF + k: "other" for k in ("third-century-2/iv.iii", "third-century-3/ix.iii",
                                  "third-century-3/v.iv", "third-century-3/v.vi")},
    **{_CF + f"third-fourth-century/xii.{k}": "manual" for k in ("ii", "iii", "iv")},
    _CF + "third-century/vi.vi": "letter",
    # NPNF2-05 (5.6a part 2): the treatises addressed to one person (To Eustathius, To
    # Ablabius, To Simplicius, On Pilgrimages) are letters; On the Soul and the Resurrection
    # is a dialogue.
    _CF + "npnf205/viii.i": "treatise",
    _CF + "npnf205/viii.ii": "treatise",
    _CF + "npnf205/viii.iii": "treatise",
    _CF + "npnf205/viii.iv": "letter",
    _CF + "npnf205/viii.v": "letter",
    _CF + "npnf205/viii.vi": "letter",
    _CF + "npnf205/ix.ii": "treatise",
    _CF + "npnf205/ix.iii": "treatise",
    _CF + "npnf205/ix.iv": "letter",
    _CF + "npnf205/x.ii": "treatise",
    _CF + "npnf205/x.iii": "other",
    _CF + "npnf205/xi.ii": "treatise",
    _CF + "npnf205/xii.ii": "sermon",
    _CF + "npnf205/xii.iii": "sermon",
    _CF + "npnf205/xiii": "letter",
}
# Works inside a container, by (work_id, work_key).
FATHERS_WORK_GENRES = {
    (_CF + "npnf210/v", "v.vii"): "sermon",
    (_CF + "npnf213/iii.ix", "iii.ix.ii"): "letter",
    (_CF + "third-century-2/iii.iv", "iii.iv.ii.i"): "treatise",
    (_CF + "third-century-2/iii.iv", "iii.iv.i.x"): "commentary",
    (_CF + "third-century-2/iii.v", "iii.v.iv"): "law",
    (_CF + "third-century-2/iii.v", "iii.v.v"): "law",
    (_CF + "third-fourth-century/ix.ix", "ix.ix.vi"): "law",
    (_CF + "third-century-2/v.iii", "v.iii.iii"): "other",
    (_CF + "third-century-3/iii.iv", "iii.iv.v"): "sermon",
    (_CF + "third-century-3/iii.iv", "iii.iv.vi"): "sermon",
    (_CF + "third-century-3/iii.iii", "iii.iii.ii"): "commentary",
    (_CF + "third-century-3/iii.iii", "iii.iii.iii"): "letter",
}


# A work's date where it is not a Father's (4.4): the Summa's Supplement and its appendix
# were compiled after Aquinas died in 1274 (Carter, 20 Nov 2026), and their header says
# so in place of the Summa's "1265 to 1274".
WORK_DATES = {
    ("summa", "XP"): (None, "compiled after 1274", "Decision log, Supplement date (4.4)"),
    ("summa", "vii"): (None, "compiled after 1274", "Decision log, Supplement date (4.4)"),
    # 5.6b: Hildebert's letter among Bernard's, dated by its heading, so its card does not
    # take Bernard's year.
    ("medieval/theologians-bernard-letters", "xxxvii"): (
        1130, "c. 1130", "Eales (1904), Letter XXXIV's heading: \"circa A.D. 1130\""),
    # 5.6b: Hilton's "Parable of the Pilgrim", set before Suso's Little Book, is from his
    # Scale of Perfection, which the corpus dates 1390 (`ingest.theologians.WORKS`).
    ("medieval/theologians-suso-wisdom", "ii.ii"): (1390, "c. 1390",
                                                    "the Scale's date, R1 addendum (5.6b)"),
    # 5.6b: the Cell of Self-Knowledge's treatises, printed together in 1521 (Gardner's
    # introduction, 1910; R1 addendum, 5 Dec 2026).
    **{("medieval/theologians-gardner-cell", key): (None, display, "R1 addendum (5 Dec 2026)")
       for key, display in (("iii", "14th century"), ("iv", "before 1380"),
                            ("vi", "before 1396"), ("vii", "late 14th century"),
                            ("viii", "late 14th century"), ("ix", "late 14th century"))},
}


def work_facts(work_id: str, work_key: str) -> dict:
    """A container work's date and genre (3.2, 4.4), for its works.json row."""
    year, display, _ = {**FATHERS_WORK_DATES, **WORK_DATES}.get(
        (work_id, work_key), (None, None, None))
    return {"year": year, "date_display": display,
            "genre": FATHERS_WORK_GENRES.get((work_id, work_key))}


ANF = "Ante-Nicene Fathers (1885-1896)"
NPNF1 = "Nicene and Post-Nicene Fathers, Series I"
NPNF2 = "Nicene and Post-Nicene Fathers, Series II"
# The translation line by source file (the source key before `#`), where the adapter's
# own value is not the one shown.
TRANSLATION = {
    "church-fathers/apostolic fathers.xml": ANF,
    # 1 Clement, complete: ANF I's translation, completed and revised by Keith (ANF IX).
    "church-fathers/anf09.xml": ("A. Roberts and J. Donaldson, completed and revised by "
                                 "John Keith (1896)"),
    "church-fathers/second-century.xml": ANF,
    "church-fathers/third-century.xml": ANF,
    "church-fathers/third-century-2.xml": ANF,
    "church-fathers/third-century-3.xml": ANF,
    "church-fathers/third-fourth-century.xml": ANF,
    "church-fathers/city-of-god.xml": NPNF1,
    "church-fathers/on-the-holy-trinity.xml": NPNF1,
    "church-fathers/npnf204.xml": NPNF2,
    "church-fathers/npnf208.xml": "Blomfield Jackson (1895)",
    "church-fathers/npnf110.xml": "George Prevost, revised by M. B. Riddle (1888)",
    "church-fathers/npnf210.xml": ("H. de Romestin, with E. de Romestin and H. T. F. "
                                   "Duckworth (1896)"),
    "church-fathers/npnf213.xml": "James Barmby (1898)",
    "church-fathers/dionysius-works.xml": "John Parker (1897 and 1899)",
    "church-fathers/bede-history.xml": "A. M. Sellar, revising J. A. Giles (1907)",
    "church-fathers/irenaeus-demonstr.xml": "J. Armitage Robinson, from the Armenian (1920)",
    "church-fathers/confessions.xml": "E. B. Pusey (1838)",
    "medieval/consolation-of-philosophy.xml": "W. V. Cooper (1902)",
    "medieval/imitation-of-christ.xml": "Aloysius Croft and Harold Bolton (1940)",
    "summa": "Fathers of the English Dominican Province (1920)",
    "catechism": "United States edition (1997)",
}
# Anselm's three works share one file.
_GWYNN = "{}, revised by John Gwynn (1898)"
_STEPHENS = "W. R. W. Stephens (1889)"
# NPNF2-04 (5.6a): Robertson's own translations, and the Oxford Library of the Fathers'
# he revised: Newman's of the doctrinal works, Miles Atkinson's of the historical tracts
# (1843), Burgess's of the Festal Letters (1854, revised by Miss Payne Smith), and H.
# Ellershaw's Life of Antony (Robertson's preface; Quasten's lists of translations).
_ROBERTSON = "Archibald Robertson (1892)"
_NEWMAN = "John Henry Newman, revised by Archibald Robertson (1892)"
_ATKINSON = "Miles Atkinson, revised by Archibald Robertson (1892)"
_BURGESS = "Henry Burgess, revised by Miss Payne Smith (1892)"
TRANSLATION_BY_KEY = {
    # ANF IX (5.6a): each work's title page.
    "church-fathers/anf09.xml#xiii": "D. M. Kay (1896)",
    "church-fathers/anf09.xml#xiv": "J. Armitage Robinson (1896)",
    # ANF III (5.6a): each work's translator line.
    **{f"church-fathers/anf03.xml#{k}": "S. Thelwall (1885)" for k in (
        "iv.iii", "iv.v", "iv.x", "v.xi", "vi.ii", "vi.iii", "vi.iv", "vi.v", "vi.vii")},
    **{f"church-fathers/anf03.xml#{k}": "Peter Holmes (1885)" for k in ("iv.viii", "v.iii",
                                                                         "v.v")},
    "church-fathers/anf03.xml#vi.vi": "R. E. Wallis (1885)",
    # NPNF2-13 (5.6a part 2): Gwynn revised every translation (his preface, 1898). The
    # Hymns on the Nativity XIV to XIX are Johnston's (`card_notes.PASSAGE_TRANSLATORS`).
    "church-fathers/npnf213.xml#iii.iv": _GWYNN.format("J. T. Sarsfield Stopford"),
    "church-fathers/npnf213.xml#iii.v": _GWYNN.format("J. B. Morris (1847; Hymns I to XIII) "
                                                      "and A. Edward Johnston (XIV to XIX)"),
    "church-fathers/npnf213.xml#iii.vi": _GWYNN.format("A. Edward Johnston"),
    "church-fathers/npnf213.xml#iii.vii": _GWYNN.format("J. B. Morris (1847)"),
    "church-fathers/npnf213.xml#iii.viii": _GWYNN.format("A. Edward Johnston"),
    "church-fathers/npnf213.xml#iii.ix": _GWYNN.format("A. Edward Johnston"),
    # NPNF2-06 (5.6a part 2): Lewis and Martley's draft, revised throughout by Fremantle
    # (his preface).
    **{f"church-fathers/npnf206.xml#{k}": "W. H. Fremantle, with G. Lewis and W. G. Martley "
                                          "(1893)"
       for k in ("v", "vi.i", "vi.ii", "vi.iii", "vi.iv", "vi.v", "vi.vi", "vi.vii", "vi.viii",
                 "vi.ix", "vii")},
    # NPNF2-11 (5.6a part 2): each part's title page.
    **{f"church-fathers/npnf211.xml#{k}": "Alexander Roberts (1894)"
       for k in ("ii.ii", "ii.iii", "ii.iv", "ii.v", "ii.v.i", "ii.v.ii", "ii.vi")},
    "church-fathers/npnf211.xml#iii": "C. A. Heurtley (1894)",
    **{f"church-fathers/npnf211.xml#{k}": "Edgar C. S. Gibson (1894)"
       for k in ("iv.iii", "iv.iv", "iv.vii")},
    # NPNF1-11 (5.6a): the Oxford translations of Acts and Romans, revised by Stevens.
    "church-fathers/npnf111.xml#vi": ("J. Walker, J. Sheppard and H. Browne, revised by "
                                      "George B. Stevens (1889)"),
    "church-fathers/npnf111.xml#vii": ("J. B. Morris and W. H. Simcox, revised by George B. "
                                       "Stevens (1889)"),
    # NPNF1-12 (5.6a): the Oxford translations of First and Second Corinthians (the
    # English preface), revised by Chambers.
    "church-fathers/npnf112.xml#iv": ("H. K. Cornish and J. Medley, revised by Talbot W. "
                                      "Chambers (1889)"),
    "church-fathers/npnf112.xml#v": "J. Ashworth, revised by Talbot W. Chambers (1889)",
    # NPNF1-14 (5.6a): Stupart's John (Marriott's preface), edited by Schaff; Thomas
    # Keble's Hebrews (its preface), revised by Gardiner.
    "church-fathers/npnf114.xml#iv": "G. T. Stupart, edited by Philip Schaff (1890)",
    # NPNF1-01 (5.6a): Cunningham's Letters (the section's title page).
    "church-fathers/npnf101.xml#vii.1": "J. G. Cunningham (1886)",
    # NPNF1-04 (5.6a): each work's title page.
    **{f"church-fathers/npnf104.xml#{k}": "Richard Stothert (1887)"
       for k in ("iv.iv", "iv.v", "iv.viii", "iv.ix")},
    **{f"church-fathers/npnf104.xml#{k}": "Albert H. Newman (1887)"
       for k in ("iv.vi", "iv.vii", "iv.x")},
    **{f"church-fathers/npnf104.xml#{k}": "J. R. King (1887)" for k in ("v.iv", "v.v", "v.vi")},
    # NPNF1-05 (5.6a): the contents' note: Wallis translated the starred works, Holmes the
    # rest; Warfield revised all (the credits page).
    **{f"church-fathers/npnf105.xml#{k}": "Peter Holmes, revised by Benjamin B. Warfield (1887)"
       for k in ("x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xix")},
    **{f"church-fathers/npnf105.xml#{k}":
       "Robert Ernest Wallis, revised by Benjamin B. Warfield (1887)"
       for k in ("xviii", "xx", "xxi.ii", "xxi.iii")},
    # NPNF1-06 (5.6a): each work's title page.
    "church-fathers/npnf106.xml#v": "William Findlay, revised by D. S. Schaff (1888)",
    "church-fathers/npnf106.xml#vi": "S. D. F. Salmond, edited by M. B. Riddle (1888)",
    "church-fathers/npnf106.xml#vii": "R. G. MacMullen, edited by Philip Schaff (1888)",
    # NPNF1-07 (5.6a): each work's title page.
    "church-fathers/npnf107.xml#iii": "John Gibb and James Innes (1888)",
    "church-fathers/npnf107.xml#iv": "H. Browne, revised by Joseph H. Myers (1888)",
    "church-fathers/npnf107.xml#v": "Charles C. Starbuck (1888)",
    # NPNF1-08 (5.6a): the title page.
    "church-fathers/npnf108.xml#ii": "Oxford translation, condensed by A. Cleveland Coxe (1888)",
    "church-fathers/npnf114.xml#v": "T. Keble, revised by Frederic Gardiner (1890)",
    # NPNF1-13 (5.6a): the Oxford translations (each part's title page and preface).
    "church-fathers/npnf113.xml#iii.iii": "Oxford translation, revised by Gross Alexander (1889)",
    "church-fathers/npnf113.xml#iii.iv": "W. J. Copeland, revised by Gross Alexander (1889)",
    "church-fathers/npnf113.xml#iv.iii": "W. C. Cotton, revised by John A. Broadus (1889)",
    "church-fathers/npnf113.xml#iv.iv": "J. Ashworth, revised by John A. Broadus (1889)",
    "church-fathers/npnf113.xml#iv.v": "James Tweed, revised by John A. Broadus (1889)",
    "church-fathers/npnf113.xml#iv.vi": "James Tweed, revised by John A. Broadus (1889)",
    "church-fathers/npnf113.xml#v.iii": "James Tweed, edited by Philip Schaff (1889)",
    "church-fathers/npnf113.xml#v.iv": "James Tweed, edited by Philip Schaff (1889)",
    "church-fathers/npnf113.xml#v.v": "James Tweed, edited by Philip Schaff (1889)",
    "church-fathers/npnf113.xml#v.vi": "James Tweed, edited by Philip Schaff (1889)",
    **{f"church-fathers/npnf204.xml#{k}": _ROBERTSON
       for k in ("vi.ii", "viii.ii", "ix.ii", "x.ii", "xi.ii", "xxiii.ii", "xxiv.ii",
                 "xxv.ii.ii", "xxv.iii.iv")},
    **{f"church-fathers/npnf204.xml#{k}": _NEWMAN
       for k in ("xiv.ii", "xv.ii", "xxi.ii", "xxii.ii")},
    **{f"church-fathers/npnf204.xml#{k}": _ATKINSON
       for k in ("xii.ii", "xiii.ii", "xvii.ii", "xviii.ii", "xix.ii", "xx.ii")},
    "church-fathers/npnf204.xml#xvi.ii": "H. Ellershaw (1892)",
    **{f"church-fathers/npnf204.xml#{k}": _BURGESS for k in ("xxv.iii.ii", "xxv.iii.iii")},
    # NPNF2-09 (5.6a part 2): Sanday's preface names each work's translator.
    "church-fathers/npnf202.xml#ii": "revised by A. C. Zenos (1890)",
    **{f"church-fathers/npnf203.xml#{d}": "Blomfield Jackson (1892)"
       for d in ("iv.viii", "iv.ix", "iv.x")},
    "church-fathers/npnf202.xml#iii": "revised by Chester D. Hartranft (1890)",
    "church-fathers/npnf203.xml#v.iii": "Ernest Cushing Richardson (1892)",
    "church-fathers/npnf203.xml#v.iv": "Ernest Cushing Richardson (1892)",
    "church-fathers/npnf203.xml#vi.x": "W. H. Fremantle (1892)",
    "church-fathers/npnf203.xml#vi.xii": "W. H. Fremantle (1892)",
    **{f"church-fathers/npnf203.xml#{d}": "W. H. Fremantle (1892)"
       for d in ("vi.v", "vi.vi", "vi.vii", "vi.viii", "vi.ix", "vi.xiii", "vi.xv")},
    "church-fathers/npnf209.xml#ii.iv.ii": "L. Pullan (1899)",
    "church-fathers/npnf209.xml#ii.v.ii": "E. W. Watson, with E. N. Bennett and S. C. Gayford "
                                          "(1899)",
    "church-fathers/npnf209.xml#ii.vi.ii": "H. F. Stewart (1899)",
    "church-fathers/npnf209.xml#iii.iv": "S. D. F. Salmond (1899)",
    # NPNF2-05 (5.6a part 2): the printed Contents of Volume V (1893).
    "church-fathers/npnf205.xml#viii.i": "William Moore, Henry Austin Wilson and H. C. Ogle (1893)",
    "church-fathers/npnf205.xml#viii.ii": "M. Day, completed and revised by William Moore (1893)",
    "church-fathers/npnf205.xml#viii.iii": "William Moore (1893)",
    "church-fathers/npnf205.xml#viii.iv": "Henry Austin Wilson (1893)",
    "church-fathers/npnf205.xml#viii.v": "Henry Austin Wilson (1893)",
    "church-fathers/npnf205.xml#viii.vi": "Henry Austin Wilson (1893)",
    "church-fathers/npnf205.xml#ix.ii": "William Moore (1893)",
    "church-fathers/npnf205.xml#ix.iii": "William Moore (1893)",
    "church-fathers/npnf205.xml#ix.iv": "William Moore (1893)",
    "church-fathers/npnf205.xml#x.ii": "Henry Austin Wilson (1893)",
    "church-fathers/npnf205.xml#x.iii": "William Moore (1893)",
    "church-fathers/npnf205.xml#xi.ii": "William Moore (1893)",
    "church-fathers/npnf205.xml#xii.ii": "William Moore (1893)",
    "church-fathers/npnf205.xml#xii.iii": "Henry Austin Wilson (1893)",
    "church-fathers/npnf205.xml#xiii": "H. C. Ogle, Henry Austin Wilson and William Moore (1893)",
    # NPNF1-09 (5.6a): Stephens's, with two friends', and the Statues in the Oxford
    # translation he revised (Schaff's preface; each work's title page).
    **{f"church-fathers/npnf109.xml#{k}": _STEPHENS
       for k in ("iv", "v", "vi", "xi", "xii", "xiii", "xv", "xvi", "xvii", "xviii")},
    **{f"church-fathers/npnf109.xml#{k}": "W. R. W. Stephens with T. P. Brandram (1889)"
       for k in ("vii", "ix")},
    **{f"church-fathers/npnf109.xml#{k}": "R. Blackburn (1889)" for k in ("viii", "xiv")},
    "church-fathers/npnf109.xml#x": "T. P. Brandram (1889)",
    "church-fathers/npnf109.xml#xix": "Oxford translation, revised by W. R. W. Stephens "
                                      "(1889)",
    # NPNF2-07 (5.6a): one volume, two translations.
    "church-fathers/npnf207.xml#ii": "Edwin Hamilton Gifford (1894)",
    "church-fathers/npnf207.xml#iii": "Charles Gordon Browne and James Edward Swallow (1894)",
    "church-fathers/npnf207.xml#iv": "Charles Gordon Browne and James Edward Swallow (1894)",
    # NPNF2-12 (5.6a): Leo's translator and Gregory's.
    "church-fathers/npnf212.xml#ii.iv": "Charles Lett Feltoe (1895)",
    "church-fathers/npnf212.xml#ii.v": "Charles Lett Feltoe (1895)",
    "church-fathers/npnf212.xml#iii.iv": "James Barmby (1895)",
    "church-fathers/npnf212.xml#iii.v": "James Barmby (1895)",
    "medieval/proslogium-monologium-and-cur-deus-homo.xml#iii": "Sidney Norton Deane (1903)",
    "medieval/proslogium-monologium-and-cur-deus-homo.xml#iv": "Sidney Norton Deane (1903)",
    # 5.6b: the Appendix, Gaunilo's reply and Anselm's answer.
    "medieval/proslogium-monologium-and-cur-deus-homo.xml#v": "Sidney Norton Deane (1903)",
    "medieval/proslogium-monologium-and-cur-deus-homo.xml#vi": "James Gardiner Vose (1854-1855)",
}
# Councils 1 to 7 come from Percival's volume of the Nicene and Post-Nicene Fathers.
_PERCIVAL = re.compile(r"^councils/ecum-0[1-7]-")
# A credit line that names only where the text came from; every other one already says
# whose translation it is.
_SOURCE_ONLY = re.compile(r"^(Sourced via|Public domain\.|\u00a9 |Text: |Excerpts from )")

KEPT = ("superseded_by", "superseded_note")


def credit_names_translation(credit: str | None) -> bool:
    return bool(credit) and not _SOURCE_ONLY.match(credit)


def _issuer(document: Document) -> tuple[str | None, str | None]:
    meta = document.metadata or {}
    if document.collection in PAPAL_COLLECTIONS:
        pope = meta.get("pope")
        return (identity.slugify(pope), pope) if pope else (None, None)
    if document.collection == "councils":
        if meta.get("pope"):            # a pope's act closing a council (In Spiritu Sancto)
            return identity.slugify(meta["pope"]), meta["pope"]
        label = meta.get("council") or document.title
        return identity.slugify(label), label
    if document.collection == "church-law" and meta.get("pope"):
        return identity.slugify(meta["pope"]), meta["pope"]      # a pope's law (5.4)
    if document.collection == "catechism" and meta.get("issuer"):
        return meta["issuer"], meta["issuer_label"]              # the Baltimore Catechism's council
    if document.collection in ("catechism", "canon-law", "church-law"):
        return HOLY_SEE
    if document.collection == "roman-curia":
        return meta.get("issuer"), meta.get("issuer_label")
    return None, None


def _genre(document: Document, work_id: str) -> str | None:
    if work_id in FATHERS_GENRES:
        return FATHERS_GENRES[work_id]
    if document.collection in PAPAL_COLLECTIONS or document.collection == "roman-curia":
        return (document.metadata or {}).get("genre")
    if document.collection == "church-law" and (document.metadata or {}).get("genre"):
        return document.metadata["genre"]                     # a pope's law (5.4)
    if work_id in GENRES:
        return GENRES[work_id]
    if (found := theologians.genre((document.metadata or {}).get("source_key"))):
        return found
    if ((document.metadata or {}).get("source_key") or "").startswith("theologians/"):
        return (document.metadata or {}).get("genre")   # 5.6c's scanned works
    return {"catechism": "catechism", "canon-law": "code", "church-law": "code"
            }.get(document.collection)


def _form(document: Document) -> str | None:
    if document.collection in PAPAL_COLLECTIONS:
        return (document.metadata or {}).get("form")
    return None


def _translation(document: Document, key: str, credit: str | None) -> str:
    if document.collection == "bible":      # search tells the two Bibles apart by it
        return document.translation
    if credit_names_translation(credit):
        return ""
    if credit == VATICAN_CREDIT:
        return "Vatican English"
    if key in TRANSLATION_BY_KEY:
        return TRANSLATION_BY_KEY[key]
    if key.split("#")[0] in TRANSLATION:
        return TRANSLATION[key.split("#")[0]]
    if _PERCIVAL.match(key):
        return NPNF2
    return document.translation or ""


def source_credit(work_id: str, row: dict | None) -> str | None:
    if work_id in COMBINED_CREDITS:
        return COMBINED_CREDITS[work_id]
    return (row or {}).get("credit_line")


def derive(document: Document, row: dict | None, entry: dict) -> dict:
    """The facts of one built document (as the adapter built it), given its rights row
    and works.json entry, in `registry.FACT_FIELDS` order."""
    key = entry["source_key"]
    work_id = entry["work_id"]
    credit = source_credit(work_id, row)
    issuer, label = _issuer(document)
    facts = {
        "genre": _genre(document, work_id),
        "form": _form(document),
        "issuer": issuer,
        "issuer_label": label,
        "year": YEAR.get(work_id, document.year),
        "date_display": DATE_DISPLAY.get(work_id, document.date_display),
        **({"year": FATHERS_DATES[work_id][0], "date_display": FATHERS_DATES[work_id][1]}
           if work_id in FATHERS_DATES else {}),
        "translation": _translation(document, key, credit),
        "source_credit": credit,
        "attribution_note": None,
        "notes": document.notes,
        "superseded_by": None,
        "superseded_note": None,
    }
    labels = attributions.DOCUMENTS.get(work_id, {})
    if labels.get("notes"):
        if facts["notes"]:
            raise ValueError(f"{work_id}: notes from the adapter and from 3.2's labels")
        facts["notes"] = labels["notes"]
    facts["attribution_note"] = labels.get("attribution_note")
    for k in KEPT:
        if entry.get(k) is not None:
            facts[k] = entry[k]
    return facts


def card_translator(facts: dict) -> str | None:
    """The translator the result card names (4.4), written once into works.json from the
    credit line or the translation (`card_notes.card_translator`), where the Library and
    the overview keep reading `translation` and `source_credit` as 2.3 set them. A work
    written in English (`card_notes.WRITTEN_IN_ENGLISH`) names none: ""."""
    if facts.get("document_id") in card_notes.WRITTEN_IN_ENGLISH:
        return ""
    return card_notes.card_translator(facts.get("source_credit"), facts.get("translation"))
