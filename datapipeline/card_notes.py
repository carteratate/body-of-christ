"""The notes under an opened passage, stored with their kind and place (corpus cleanup 4.4).

Spec: docs/corpus-cleanup/P4-P5-republish-expand.md, 4.4 (issue #407). The API builds the
card from what this writes (`services/api/app/card_notes.py`); this module decides it.

At most three slots under a passage's text: "Read with care" (a caution, opened by its
kind: incomplete, wording, authorship or authority), "About this text" (one record line:
kind and form, how the text survives, this passage's translator, "scanned") and the rights
holder's required notice. Seven rules (Carter, 20 Nov 2026): nothing repeats the header,
the role label or another line; only what is true of this passage or the unit a reader
cites, a document-wide fact going to the overview; the translator named once, for this
passage; where the digital text came from never on the card; required notices verbatim and
last; one fixed wording for each kind of note; and a check (`checks/card_notes.py`).

What this writes, in metadata keys as 2.4f did (no migration):

- every document: `metadata.card_version` (`CARD_VERSION`), `metadata.card_notes`, its own
  and its works' notes as `{kind, text, show, work_key?}` entries (`show` is `card`,
  `record` or `overview`; a `record` or `overview` entry may have no kind), and
  `metadata.card_translator`, the translator for the card (works.json's `card_translator`,
  written once by `scripts/document_facts_registry.py` from `card_translator()`; an empty
  string where the card names none because the header's badge or the notice does, or
  because the work was written in English, `WRITTEN_IN_ENGLISH`);
- a passage with a note: its note rewritten to the fixed wording and `metadata.note_kind`;
- a passage from a second edition (a council's; Stromata III in Chadwick's English):
  `metadata.translator`, that edition's translator, so a document translated by two
  people names each passage's own.

The stored facts (`notes`, `attribution_note`, `translation`, `source_credit`) are left as
2.3 and 3.2 set them; the reader's overview and chapter view still read the credit and the
translation. A document's notes here are read from those facts through `FACT_NOTES`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from model import Document, Passage

CARD_VERSION = 1
KINDS = ("incomplete", "wording", "authorship", "authority")
SHOWS = ("card", "record", "overview")


@dataclass(frozen=True)
class Note:
    kind: str | None
    text: str
    show: str = "card"

    def entry(self, work_key: str | None = None, except_work_keys: tuple = ()) -> dict:
        out = {"kind": self.kind, "text": self.text, "show": self.show}
        if work_key is not None:
            out["work_key"] = work_key
        if except_work_keys:
            out["except_work_keys"] = list(except_work_keys)
        return out


def caution(kind: str, text: str) -> Note:
    return Note(kind, text, "card")


def overview(text: str, kind: str | None = None) -> Note:
    return Note(kind, text, "overview")


def record(text: str) -> Note:
    return Note(None, text, "record")


# --------------------------------------------------------------------------- the wordings

# Each kind of note has one fixed wording (rule 6). They name no translator, author or
# document: the record line, the header and the overview do (rules 1 and 3).
NOT_AVAILABLE = "not available on TheoCorpus at present"
ABRIDGED = caution("incomplete", "Abridged by the translator.")
SUMMARY = caution("incomplete", "A summary by the translator, not the full text of this canon.")
EXTRACT = caution("incomplete", f"An extract; the full text is {NOT_AVAILABLE}.")
CHRONICLE = caution("wording", "Matthew Paris's version, not the council's acts.")
ANASTASIUS = caution("wording", "From Anastasius's Latin version of the acts.")
HEFELE = caution("wording", "From Hefele's account of the session, not the council's acts.")
RECENSION = caution("wording", "Translated from another recension of this canon.")
FROM_FRENCH = caution("wording", "Translated from a French translation, not from the Latin.")
PARTIAL = caution("incomplete", "This printing gives only part of this paragraph.")
# How a document's own note says it is printed only in extract (1.3d's encyclicals).
EXTRACT_DOCUMENT_OPENINGS = ("Only an extract is given:", "Only extracts are given:")
LATIN_OMITTED = overview(
    "Some passages are omitted: the translators left them in Latin and no public-domain "
    "English translation exists.", "incomplete")


def _as_is(show: str, kind: str | None, *texts: str) -> dict[str, Note]:
    """The notes the card shows word for word as the build writes them."""
    return {text: Note(kind, text, show) for text in texts}


def _fact_as_is(show: str, kind: str | None, *texts: str) -> dict[str, tuple[Note, ...]]:
    return {text: (note,) for text, note in _as_is(show, kind, *texts).items()}


# A passage's note as the adapters and the passage registry write it, to the note the card
# shows, or None where the role label or a document note already says it. Every note a
# build carries must be here: the check refuses one
# that is not, so a new note is given its kind before it ships.
PASSAGE_NOTES: dict[str, Note | None] = {
    # 5.6c: the Quietist texts Poulain quotes to refute (`scanned_books.POULAIN_GRACES`).
    **_as_is("card", "authority", "Poulain gathers Quietist texts in this section to refute them. "
             "The Church condemned Quietism in 1687."),
    # 5.6c: the prayers on the Passion in St. Bridget's Revelations.
    "The fifteen prayers of this chapter have long gone under the saint's name, but are "
    "probably not hers.": caution(
        "authorship", "Long published under the saint's name, but probably not by her."),
    # 5.6c: the poems of St. Teresa their editor does not vouch for (`scanned_books.TERESA_POEMS`).
    "It is not certain that St. Teresa wrote this poem.": caution(
        "authorship", "It is not certain that St. Teresa wrote this poem."),
    "St. Teresa probably did not write this poem.": caution(
        "authorship", "St. Teresa probably did not write this poem."),
    # 5.6b: Campion's Tenth Reason, one sentence of which Rickaby paraphrased.
    **_as_is("card", "wording", "The translator paraphrases one sentence of this chapter."),
    # 5.6a: Ambrose's Letter XXIII (Quasten III).
    "This letter is thought not to be Ambrose's.": caution(
        "authorship", "This letter is thought not to be genuine."),
    "Abridged in Schroeder (1937).": ABRIDGED,
    "Summarised by Schroeder (1937); not the full text of this canon.": SUMMARY,
    "Extract, in R. J. Deferrari's translation of Denzinger, The Sources of Catholic Dogma "
    "(1957).": EXTRACT,
    "Matthew Paris's version, in J. A. Giles's translation (1853).": CHRONICLE,
    "Matthew Paris's version, in J. A. Giles's translation (1853). Matthew Paris dates the "
    "bull 16 July; the council's acts give 17 July.": caution(
        "wording", "Matthew Paris's version, not the council's acts. He dates the bull "
                   "16 July; the acts give 17 July."),
    "From the Latin of Anastasius, in R. J. Deferrari's translation of Denzinger (1957).":
        ANASTASIUS,
    "From Hefele's account of the session, in W. R. Clark's translation (1896).": HEFELE,
    "Translated from another recension of this canon.": RECENSION,
    # 5.6a part 2: Against Jovinianus I 47 and 49 (Carter, 5 Dec 2026).
    "Jerome here quotes Theophrastus's Golden Book on Marriage at length; the quotation is left out because Theophrastus was not a Christian.": caution(
        "incomplete", "A long quotation of Theophrastus's Golden Book on Marriage is left "
                      "out here: he was not a Christian."),
    "Jerome here quotes an extract from Seneca, left out because Seneca was not a Christian.": caution(
        "incomplete", "An extract from Seneca is left out here: he was not a Christian."),
    # 5.6a part 2: De Decretis 27 (Carter, 3 Dec 2026).
    "Athanasius here quotes two passages of Origen, left out because the Church condemned "
    "Origen by name.": caution(
        "incomplete", "Two passages of Origen quoted here are left out: the Church "
                      "condemned Origen by name."),
    # 5.6a part 2, NPNF2-09: De Synodis 34 (Carter, 6 Dec 2026).
    "Hilary here comments on the creed of the Eastern bishops at Philippopolis (343), which is left out because the Council of Sardica condemned their leaders by name.": caution(
        "incomplete", "The creed Hilary comments on here, of the Eastern bishops at "
                      "Philippopolis (343), is left out: the Council of Sardica condemned "
                      "their leaders by name."),
    # The rejected-voice label says "condemned"; the sentence's absence is the caution,
    # and the caution names the bull that states the council's verdict (5.9).
    "Articles the council condemned, not its teaching. Its sentence is not available on "
    "TheoCorpus; Martin V's Inter Cunctas (1418) states its verdict. Translated by R. J. "
    "Deferrari (1957).": caution(
        "incomplete", "The council's sentence is not available on TheoCorpus; Martin V's "
                      "Inter Cunctas (1418) states its verdict."),
    # Every passage of Exsurge Domine: the label says it, the overview says the rest.
    "Propositions of Martin Luther that the bull condemned, not its teaching. The rest of "
    "the bull is not available on TheoCorpus at present. Translated by R. J. Deferrari "
    "(1957).": None,
    **{f"Not enacted as a canon: a passage from the minutes of the fourth session, which "
       f"later Greek collections count as canon {n}.": caution(
           "authority", f"Not enacted as a canon: a passage from the minutes of the fourth "
                        f"session, which later Greek collections count as canon {n}.")
       for n in (29, 30)},
    **_as_is("card", "authorship", "This canon is a later addition."),
    # 5.6b: Rolle's Fire of Love, Book I, ch. xii, which Comper shortened.
    **_as_is("card", "incomplete", "The modern editor left out a short passage of this chapter."),
    PARTIAL.text: PARTIAL,
    **_as_is("card", "incomplete", "This printing cuts the paragraph short with “&c.”"),
    **_as_is("card", "authorship", "Chapters 11 and 12 are a later addition by another hand."),
    **_as_is("card", "incomplete",
        "The Latin text ends this article with a short reply to all the objections together, "
        "which the English translation does not print."),
    # 5.6a: Gregory's Register I, 25, whose passages shared with the Pastoral Rule NPNF2-12
    # prints only there.
    **_as_is("card", "incomplete",
        "Parts of this letter repeat the Book of Pastoral Rule (Part II, chapters 2 to 7) and "
        "are given only there."),
    # 5.6a: letters NPNF2-12 and NPNF2-13 print only in part, the rest under another.
    **_as_is("card", "incomplete",
        "Only chapter III of this letter is translated in this edition.",
        "This letter opens as Book I, Letter VII does, and its opening is given only there.",
        "Two passages of this letter repeat Book II, Letter XIX almost word for word and are given only there.",
        "Most of this letter is the same as Book XIII, Letter IX, and is given only there."),
    # 5.6a: Gregory's Register XI, 64 (Barmby's note).
    **_as_is("card", "authorship",
        "The request for Saint Sixtus's relics and its grant, in this passage, may be a later "
        "addition: Bede's copy and the Lucca manuscript lack them."),
    # The Compendium's answers on CCC text revised after 2005 (`catechism_compendium.
    # SUPERSEDED`; Carter, 29 Nov 2026).
    **_as_is("card", "authority",
        "Written before the 2018 revision of CCC 2267; for current teaching see CCC 2267."),
    # 5.6b: Bernard's Letter LXV (Carter, 4 Dec 2026), as the CCC 2267 note above.
    # 5.6c: the Stations of the Infant Jesus (Alphonsus, Centenary Edition vol. IV).
    **_as_is("card", "authorship",
        "The Redemptorists' tradition ascribes these Stations to him; the edition's editor was not certain of it."),
    **_as_is("card", "authority",
        "Written before the Church defined the Immaculate Conception (Pius IX, Ineffabilis Deus, 1854)."),
    # 5.6a: Basil's Letter 125, whose Greek creed is cut under rule E.
    **_as_is("card", "incomplete",
        "The Creed of Nicaea, which this letter quotes in full, is omitted: the translator left "
        "it in Greek."),
    # 5.6a: Ambrose's Letters, the Council of Aquileia (381), whose speakers include the two.
    **_as_is("card", "authority",
        "Palladius and Secundianus, who speak in these Proceedings, are the Arian bishops the "
        "Council condemned."),
}
# `summa._missing_note`'s wordings, each exactly as built: a new one stops the build
# until it is added here.
for _units in ("ad 2, ad 3", "sc 2"):
    _missing = f"The English translation omits part of this article's Latin text ({_units})."
    PASSAGE_NOTES[_missing] = caution("incomplete", _missing)

# A document's or work's note in the stored facts (`attribution_note`, `notes`), to the
# notes the card and the overview show. An empty tuple drops it: the header already says
# it, with the author's label and its certainty tag (rule 1).
FACT_NOTES: dict[str, tuple[Note, ...]] = {
    # Universi Dominici Gregis and Normas Nonnullas (5.4): how the law came to read as it
    # does is document-wide (rule 2). The history documents' own caution is their
    # superseded note, which the card shows with a link to the current text.
    **_fact_as_is("overview", None,
        "The text as amended by Benedict XVI in the motu proprio Normas Nonnullas (22 February "
        "2013), which changed Nos. 35, 37, 43, 46 § 1, 47 to 50, 51 § 2, 55 § 3, 62, 64, 70 § 2, "
        "75 and 87. No. 33's limit of 120 Cardinal electors is unchanged: on 30 April 2025 the "
        "Congregation of Cardinals declared, in a statement published by the Holy See Press "
        "Office, that Pope Francis had dispensed from it by creating more electors.",
        "It also amends Benedict XVI's motu proprio De aliquibus mutationibus (11 June 2007), "
        "which had replaced No. 75; that act is published in Latin only, on vatican.va."),
    # The Roman Catechism (5.5): read with care on every card; the header names the work.
    "Catechism of the Council of Trent, a historical catechism; for current teaching see "
    "the Catechism of the Catholic Church": (caution(
        "authority", "A historical catechism; for current teaching see the Catechism of the "
                     "Catholic Church."),),
    # The Baltimore Catechism No. 3 (`ingest.baltimore_catechism.NOTE`).
    "Baltimore Catechism No. 3, a historical catechism (1921 text); for current teaching and Church "
    "law see the Catechism of the Catholic Church": (caution(
        "authority", "A historical catechism (1921 text); for current teaching and Church law see "
                     "the Catechism of the Catholic Church."),),
    # The Catechism of Pius X (`ingest.pius_x_catechism.NOTE`).
    "Catechism of Pius X, a historical catechism (1905); for current teaching and Church law see "
    "the Catechism of the Catholic Church": (caution(
        "authority", "A historical catechism (1905); for current teaching and Church law see the "
                     "Catechism of the Catholic Church."),),
    # The Code of Canon Law: excerpt-only, so its Library row shows it.
    **_fact_as_is("overview", "incomplete",
        "Canons 295, 296, 579, 695 and 700 are not shown: their current text has no "
        "English translation. The official Latin is on vatican.va."),
    # 5.6b's Life of St. Teresa (`ingest.theologians.LIFE_NOTE`): a document-wide fact.
    **_fact_as_is("overview", None,
        "Teresa's chapter headings, left out of the original translation, follow Benedict "
        "Zimmerman's 1904 edition."),
    # 5.6b's Story of a Soul (`ingest.theologians.THERESE_NOTE`): a document-wide fact.
    **_fact_as_is("overview", None,
        "Its Counsels and Reminiscences are her sayings as her novices recorded them."),
    # 5.6b's Practice of the Presence of God (`ingest.theologians.LAWRENCE_NOTE`).
    **_fact_as_is("overview", None,
        "Its Conversations are attributed to Joseph de Beaufort; the close of the Fourth draws on "
        "other accounts.",
        "First published in 1877; this is the third edition (1890), to which Patmore added "
        "Amelia and his other poems in the same verse."),
    **_fact_as_is("overview", "incomplete",
        "Only the six poems first collected here, after his death; the rest of the selection is "
        "in his Poems, Sister Songs and New Poems."),
    **_fact_as_is("overview", None,
        "Written between 1875 and 1889 and first published in 1918, in Robert Bridges's "
        "edition."),
    # 5.6c's Life and Revelations of Saint Gertrude (`ingest.scanned_books.GERTRUDE_NOTE`).
    **_fact_as_is("overview", "incomplete",
        "Gertrude wrote Part II herself; the nuns of her monastery compiled Parts III to V. "
        "The translator left out some chapters and passages; Part I, the translator's own life of "
        "her, is not included here."),
    # 5.6c's Spiritual Doctrine (`ingest.scanned_books.LALLEMANT_NOTE`).
    **_fact_as_is("overview", "authorship",
        "Father Lallemant's teaching as Fathers John Rigoleu and John Joseph Seurin wrote it down; "
        "Father Peter Champion published it in 1694."),
    # 5.6c's Letters of John of Avila (`ingest.scanned_books.AVILA_NOTE`).
    "Twenty-five of his letters, chosen from the whole collection by the Benedictines of "
    "Stanbrook.": (overview("Twenty-five of his letters, chosen from the whole collection by "
                            "the translators.", "incomplete"),),
    # 5.6c's Praise of Glory (`ingest.scanned_books.ELIZABETH_NOTE`).
    **_fact_as_is("overview", "incomplete",
        "Her own writings only: two retreats, her prayer to the Trinity, and letters. The book prints "
        "them after her prioress's life of her, which is not included here."),
    # 5.6c's Thoughts of the Curé of Ars (`ingest.scanned_books.VIANNEY_THOUGHTS_NOTE`).
    **_fact_as_is("overview", "authorship",
        "His sayings, as those who heard him wrote them down, in a selection whose preface is dated "
        "1867."),
    # 5.6c's Spirit of the Curé of Ars (`ingest.scanned_books.VIANNEY_SPIRIT_NOTE`).
    **_fact_as_is("overview", "incomplete",
        "His words as others recorded them: the catechisms and homilies in Alfred Monnin's book, the "
        "exhortations in a French book of 1856. Monnin's introductions and his portrait of the saint "
        "are not included here."),
    # 5.6c's Flowers of the Passion (`ingest.scanned_books.PAUL_CROSS_FLOWERS_NOTE`).
    **_fact_as_is("overview", "incomplete",
        "Passages from his letters, with some of his sayings, translated from a French collection."),
    # 5.6c's Book of Divine Consolation (`ingest.scanned_books.ANGELA_NOTE`).
    **_fact_as_is("overview", "authorship",
        "Dictated to her confessor, the Franciscan friar Arnaldo, who wrote it down in Latin; the "
        "account of her death is by her companions. Translated from an old Italian version, which put "
        "the parts in another order."),
    # 5.6c's Dialogue of Catherine of Siena (`ingest.scanned_books.CATHERINE_NOTE`).
    **_fact_as_is("overview", "incomplete",
        "This edition leaves out a later group of chapters on God's providence, 135 to 153 in the "
        "usual numbering. Its chapters 135 to 148, on obedience, are the usual 154 to 167."),
    # 5.6c's Poems of St. Teresa (`ingest.scanned_books.TERESA_POEMS_NOTE`).
    **_fact_as_is("overview", None,
        "Not every poem here is certainly Teresa's. The 1913 editor, Benedict Zimmerman, is sure of "
        "Poems 1 to 4, 6, 8, 10, 13, 14, 20, 22, 25 and 33, and almost sure of 12 and 21. He leaves "
        "some of the others open.",
        "The 1913 editor, Benedict Zimmerman, counts 40 of these 69 maxims as certainly Teresa's. "
        "He had not traced 27 to 38, 50 to 61 and 63 to 67."),
    # 5.6c's Revelations of St. Bridget (`ingest.scanned_books.BRIDGET_NOTE`).
    "Extracts, chosen from her collected revelations for what they say of the life and Passion "
    "of Christ and the life of his Mother. They are private revelations: the Church permits them "
    "to be read but does not require anyone to believe them. Where no speaker is named, it is "
    "usually the Blessed Virgin.": (
        overview("Extracts, chosen from her collected revelations for what they say of the life "
                 "and Passion of Christ and the life of his Mother.", "incomplete"),
        overview("They are private revelations: the Church permits them to be read but does not "
                 "require anyone to believe them. Where no speaker is named, it is usually the "
                 "Blessed Virgin.", "authority")),
    # 5.6c's Spiritual Combat and Fisher's Penitential Psalms (`SCUPOLI_NOTE`, `FISHER_NOTE`).
    **_fact_as_is("overview", "incomplete",
        "This printing's preface, and the short pieces on death and penitence at its end, by an "
        "unknown hand, are not included here.",
        "The edition's preface, glossary and notes on older words are not included here."),
    # 5.6c's Peace of the Soul (`ingest.scanned_books.BONILLA_NOTE`).
    **_fact_as_is("overview", "authorship",
        "Long printed with The Spiritual Combat and taken for Scupoli's; now generally held to be "
        "the work of the Spanish Franciscan named here."),
    "First published in 1877; this is the third edition (1890), to which Patmore added "
    "Amelia and his other poems in the same verse.": (
        overview("First published in 1877; this is the third edition (1890), to which "
                 "Patmore added Amelia and his other poems in the same verse."),),
    "Only the six poems first collected here, after his death; the rest of the selection is "
    "in his Poems, Sister Songs and New Poems.": (
        overview("Only the six poems first collected here, after his death; the rest of the "
                 "selection is in his Poems, Sister Songs and New Poems.", "incomplete"),),
    "Written between 1875 and 1889 and first published in 1918, in Robert Bridges's "
    "edition.": (
        overview("Written between 1875 and 1889 and first published in 1918, in Robert "
                 "Bridges's edition."),),
    # 5.6c's Divine Office (`ingest.alphonsus_scans.DIVINE_OFFICE_NOTE`).
    **_fact_as_is("overview", None,
        "The psalms are numbered as in the Vulgate, for most of the Psalter one lower than in "
        "modern Bibles. The edition also prints each psalm's own text, which is left out here."),
    # Balmes prepared the French edition himself (his appendix was written for it), so
    # an English made from it is no caution on the passages.
    **_fact_as_is("overview", None,
        "Written in Spanish (1842–1844) and published in French at the same time; this English "
        "translation was made from the French."),
    # The dates of 5.6b's Newman texts (`ingest.theologians.APOLOGIA_NOTE`,
    # `DEVELOPMENT_NOTE` and `IDEA_NOTE`).
    **_fact_as_is("overview", None,
        "First published in 1864; this is the revised text of 1865.",
        "First published in 1845; this is the revised text of 1878.",
        "Its discourses date from 1852; its lectures and essays on university subjects, from "
        "1854 to 1858."),
    # Newman's papers, edited by another after his death (`ingest.scanned_books.MEDITATIONS_NOTE`).
    **_fact_as_is("overview", None,
        "Published in 1893, after Newman's death, from the papers he left, by William Neville of "
        "the Birmingham Oratory."),
    # 5.6b's Pensées (`ingest.theologians.PENSEES_NOTE`).
    **_fact_as_is("overview", None,
        "Fragments left at his death in 1662, in the order and numbering of Léon Brunschvicg's "
        "edition."),
    # 5.6b's Letters of Catherine Benincasa (`ingest.theologians.CATHERINE_LETTERS_NOTE`).
    "A selection of her letters, as Vida Scudder chose and translated them; some are given "
    "in part.": (
        overview("A selection of her letters; some are given in part."),),
    # 5.6b's Devotions of Saint Anselm (`ingest.theologians.DEVOTIONS_NOTE`).
    "Webb's selection without the Proslogion, which TheoCorpus gives in Sidney Norton "
    "Deane's translation; two of its meditations and two of its prayers are not "
    "Anselm's.": (
        overview("A selection without the Proslogion, which TheoCorpus gives in Deane's "
                 "translation; two of the meditations and two of the prayers are by another "
                 "hand."),),
    # 5.6b's Little Book of Eternal Wisdom (`ingest.theologians.WISDOM_NOTE`), whose card
    # names Hilton as the Parable's author.
    "Translated from Cardinal Diepenbrock's German, with Walter Hilton's \"Parable of the "
    "Pilgrim\", from the Scale of Perfection in Augustine Baker's abridgement, set before "
    "it.": (
        overview("Translated from Cardinal Diepenbrock's German, with the Parable of the "
                 "Pilgrim, from the Scale of Perfection in Augustine Baker's abridgement, set "
                 "before it."),),
    # 5.6b's Life of Blessed Henry Suso (`ingest.theologians.SUSO_LIFE_NOTE`).
    **_fact_as_is("overview", None,
        "Written in the third person about \"the Servitor\" and finished by its subject late in "
        "life, partly from notes the Dominican nun Elsbeth Stagel took of his conversations; how "
        "much is hers is disputed."),
    # 5.6b's Life and Doctrine of Saint Catherine of Genoa (`ingest.theologians.GENOA_NOTE`).
    "The Life was compiled after her death from the memoirs of her confessor Cattaneo "
    "Marabotto and her disciple Ettore Vernazza; the Treatise on Purgatory gathers her own "
    "teaching as they recorded it; the Spiritual Dialogue was written in the 1540s by "
    "Ettore's daughter Battista Vernazza.": (
        overview("The Life was compiled after her death from the memoirs of her confessor "
                 "and a disciple; the Treatise on Purgatory gathers her own teaching as they "
                 "recorded it; the Spiritual Dialogue was written in the 1540s by another "
                 "hand."),),
    # 5.6b's Inner Way (`ingest.theologians.TAULER_NOTE`).
    **_fact_as_is("overview", None,
        "Only the volume's sermons first printed at Leipzig in 1498, with its three "
        "Instructions; its other sermons, first printed in 1521 and 1543, are of doubtful or "
        "other authorship and are left out."),
    # 5.6b's Fire of Love (`ingest.theologians.ROLLE_NOTE`).
    **_fact_as_is("overview", "wording",
        "A modernized text of the fifteenth-century English translation; in this copy some of "
        "its archaic words are replaced by the glosses its notes print."),
    # 5.6b's Cell of Self-Knowledge (`ingest.theologians.CELL_NOTE`).
    "The first treatise is an English version, with a close of its own, of Richard of Saint "
    "Victor's Benjamin Minor; the Epistle of Prayer, the Epistle of Discretion and the "
    "treatise of discerning of spirits are by the author of The Cloud of Unknowing. The "
    "extracts from Margery Kempe printed with them in 1521 are not included.": (
        overview("The first treatise is an English version, with a close of its own, of "
                 "Richard of Saint Victor's Benjamin Minor; the Epistle of Prayer, the "
                 "Epistle of Discretion and the treatise of discerning of spirits are by the "
                 "author of The Cloud of Unknowing."),
        overview("The extracts from Margery Kempe printed with them in 1521 are not "
                 "included.", "incomplete"),),
    # 5.6b's Mechthild selections (`ingest.theologians.MECHTHILD_NOTE`).
    "Selected passages, in this translation's order, some shortened without a mark; their "
    "titles are the original's. The book holds only these extracts, not the whole work.": (
        overview("Selected passages, in this translation's order, some shortened without a "
                 "mark; their titles are the original's."),
        overview("The book holds only these extracts, not the whole work.", "incomplete"),),
    # 5.6b's Abandonment (`ingest.theologians.ABANDONMENT_NOTE`).
    **_fact_as_is("overview", None,
        "In Henri Ramière's revised edition, which arranged the treatise into books and "
        "chapters and gave them their titles."),
    # 5.6b's Autobiography of St. Ignatius (`ingest.theologians.IGNATIUS_NOTE`).
    **_fact_as_is("overview", None,
        "Ignatius dictated it to Luis Gonçalves da Câmara, whose preface opens it."),
    # 3.2's labels.
    # The header names the Church of Smyrna.
    "A letter of the Church of Smyrna on Polycarp's death; its writer, Evarestus, is named "
    "in chapter XX.": (overview("Its writer, Evarestus, is named in chapter XX."),),
    **_fact_as_is("card", "authority", "A legendary account."),
    # 5.6a part 2, NPNF2-09: the creeds Hilary quotes in De Synodis and defends (Carter,
    # 6 Dec 2026).
    **_fact_as_is("card", "authority",
        "Quoted and defended by Hilary; not a creed the Church adopted."),
    # NPNF2-02: the creeds of Antioch (341) Socrates quotes (Carter, 13 Dec 2026).
    **_fact_as_is("card", "authority", "Quoted by Socrates; not a creed the Church adopted."),
    # 5.6a: Salvian's On the Government of God (`ingest.salvian_government.NOTE`): the
    # whole work is cut short, so the overview says so once.
    **_fact_as_is("overview", "incomplete", "The surviving text breaks off in Book VIII."),
    # 5.6a: the ANF volumes' whole works (1.8e).
    "Not by Methodius: no ancient writer mentions it.": (
        caution("authorship", "No ancient writer mentions it."),),
    "Not by Julius Africanus; an apocryphal legend.": (
        caution("authorship", "An apocryphal legend."),),
    "The manuscripts give it to Julius Africanus, but no ancient writer does.": (caution(
        "authorship", "The manuscripts give it to Julius Africanus, but no ancient writer "
                      "does."),),
    **_fact_as_is("card", "authorship",
        "A later legend of Peter of Alexandria's martyrdom, not an authentic record of his "
        "trial. The end is lost.",
        "Not by Tertullian. The poems are by several unknown writers, most of them later than "
        "he.",
        "Not a letter and not by Clement of Rome: a homily, the oldest Christian sermon that "
        "survives."),
    **_fact_as_is("overview", None,
        "The ancient liturgy of Jerusalem, named after the apostle James; the text grew over "
        "centuries.",
        "The ancient liturgy of Alexandria, named after the evangelist Mark; the text grew "
        "over centuries.",
        "The East Syrian liturgy named after Addai and Mari, held to be the apostles of "
        "Mesopotamia."),
    "Not by Justin Martyr.": (),
    "Not by Justin Martyr. Riedweg (1994) proposes Marcellus of Ancyra, with a question "
    "mark.": (caution("authorship", "Riedweg (1994) proposes Marcellus of Ancyra as the "
                                    "author, with a question mark."),),
    "Not by Justin Martyr; date uncertain.": (overview("Its date is uncertain."),),
    "Authorship disputed; Heimgartner (2001) assigns it to Athenagoras.": (
        caution("authorship", "Heimgartner (2001) assigns it to Athenagoras."),),
    "An account of the trial and death of Justin and his companions; its author is "
    "unknown.": (overview("An account of the trial and death of Justin and his companions."),),
    "Its attribution to Pamphilus is doubtful.": (),
    "Its attribution to Methodius is doubtful.": (),
    "Its attribution to Lactantius is doubtful.": (),
    "Its attribution to Basil is doubtful.": (),
    "Not by Gregory Thaumaturgus.": (),
    # The Commentary on S. Luke (5.6a): its "(fragments)" sections and parts of other
    # sermons.
    **_fact_as_is("overview", None,
        "Where the Syriac is lost, in whole sermons or parts of them, the text comes from "
        "extracts in medieval Greek commentaries, some of which may not be Cyril's."),
    # Ambrose's Letters (Library of the Fathers 45, 5.6a).
    "Letter XXIII is thought not to be Ambrose's.": (
        overview("Letter XXIII is thought not to be genuine."),),
    # The Dialogue on the Life of Chrysostom (5.6a): its "Palladius" is spoken of in it.
    "The work names no author and is generally attributed to Palladius, Bishop of "
    "Helenopolis; the bishop who speaks in it is unnamed.": (
        overview("The work names no author; the attribution given here is the general one. The "
                 "bishop who speaks in it is unnamed."),),
    "Written by Hegemonius; Archelaus is the bishop who debates Mani in it.": (
        overview("Archelaus is the bishop who debates Mani in it."),),
    "This is Jerome's revision of the commentary: he replaced Victorinus's comments on the "
    "thousand-year reign (Revelation 20 to 22) with his own.": (caution(
        "wording", "Jerome's revision of the commentary: he replaced the comments on the "
                   "thousand-year reign (Revelation 20 to 22) with his own."),),
    "An Egyptian church order, about 336 to 340.": (record("An Egyptian church order, "
                                                           "about 336 to 340"),),
    **_fact_as_is("card", "authority",
        "Its view on rebaptizing heretics was not adopted by the Church.",
        "Its ruling on rebaptizing heretics was not adopted by the Church."),
    "Its author is unknown; the editors printed it with Caius's fragments on one scholar's "
    "guess.": (caution("authorship", "The editors printed it with Caius's fragments on one "
                                     "scholar's guess."),),
    "Compiled about 380. The Latin West received canons 1 to 50 through Dionysius "
    "Exiguus; all 85 were confirmed by the Council in Trullo (canon 2) and Nicaea II "
    "(canon 1).": (record("Compiled about 380"), caution(
        "authority", "The Latin West received canons 1 to 50 through Dionysius Exiguus; all "
                     "85 were confirmed by the Council in Trullo (canon 2) and Nicaea II "
                     "(canon 1).")),
    "Some passages are omitted: the translators left them in Latin and no public-domain "
    "English translation exists.": (LATIN_OMITTED,),
    # 5.6a's labels on Basil's letters. The header names the writer and the certainty.
    # Letters 348 and 342, Gregory of Nyssa's (Decision log "Mislabelled letters in Basil's
    # volume (5.6a)"): the header names him, so the card says where the letter stood.
    "Gregory of Nyssa's Letter 27 (Pasquali), to the sophist Stagirius, transmitted among "
    "Basil's letters as a letter to Libanius.": (caution(
        "authorship", "His Letter 27 (Pasquali), to the sophist Stagirius, transmitted among "
                      "Basil's letters as a letter to Libanius."),),
    "The first part of Gregory of Nyssa's Letter 28 (Pasquali), transmitted among Basil's "
    "letters as a letter to Libanius.": (caution(
        "authorship", "The first part of his Letter 28 (Pasquali), transmitted among Basil's "
                      "letters as a letter to Libanius."),),
    "Transmitted among Basil's letters, but not his.": (),
    "Transmitted among Basil's letters; scholars now assign it to Gregory of Nyssa.": (
        caution("authorship", "Transmitted among Basil's letters."),),
    "Transmitted among Basil's letters; Fedwick (1981) assigns it to Gregory of Nazianzus.": (
        caution("authorship", "Transmitted among Basil's letters."),),
    "An extract from Gregory of Nyssa's Against Eunomius, transmitted among Basil's "
    "letters.": (caution("authorship", "An extract from Against Eunomius, transmitted among "
                                       "Basil's letters."),),
    "Transmitted among Basil's letters, but written about him; the Benedictine editors give "
    "it to Gregory of Nazianzus's father, written in his son's hand.": (caution(
        "authorship", "Transmitted among Basil's letters, but written about him; the "
                      "Benedictine editors give it to Gregory's father, written in his son's "
                      "hand."),),
    # The header names Evagrius (rule 1), so the card says the rest.
    "Scholars now give this letter to Evagrius Ponticus, whose teachings the Second Council "
    "of Nicaea condemned.": (caution(
        "authorship", "Long read as Basil's; scholars now give it to this writer, whose "
                      "teachings the Second Council of Nicaea condemned."),),
    **_fact_as_is("card", "authorship",
        "Some manuscripts give these lectures to Cyril's successor, John of Jerusalem; the "
        "Catechism cites them as Cyril's."),
    # 5.6a: De Sacramentis (Thompson, 1919).
    **_fact_as_is("card", "authorship",
        "Long thought another writer's, as this translation's title has it; scholars now "
        "generally hold it genuine, written down as it was preached."),
    # 5.6a: the Didascalia (Connolly, 1929).
    **_fact_as_is("card", "authorship",
        "Written in the name of the twelve apostles by an unknown bishop, probably in northern "
        "Syria, and known whole only in Syriac; the Greek is lost but for a fragment."),
    # 5.6a: Bishop Sarapion's Prayer-Book (Wordsworth, 1923).
    "Authorship disputed: two of the prayers bear Sarapion's name, and Quasten gives him them all; "
    "a later study finds several hands, with Sarapion perhaps the compiler.": (caution(
        "authorship", "Two of the prayers bear his name; Quasten gives him them all, a later study "
                      "finds several hands and makes him perhaps the compiler."),),
    # 5.6a: Budge's Paradise of the Holy Fathers (1907).
    **_fact_as_is("card", "authorship",
        "Sayings of the monks of the Egyptian desert, first gathered by unknown hands, perhaps "
        "at the end of the 5th century; some pieces are later, and the order is that of a "
        "Syriac collection made in the 7th century in the Church of the East.",
        "Stories of monks and nuns by unknown writers, as a Syriac collection of the 7th "
        "century, made in the Church of the East, has them; it gave them to Palladius.",
        "Stories of Pachomius and his monks by an unknown writer, one of several early "
        "accounts of his life, from a Syriac collection of the 7th century made in the Church "
        "of the East.",
        "By an unknown writer, one of seven travellers who visited the monks of Egypt in 394 "
        "and 395; the Syriac wrongly gives it to Jerome."),
    # 5.6a: Basil's Ascetic Works (Clarke, 1925).
    "Its attribution to Basil is disputed: some modern scholars have rejected it, but "
    "this edition's translator, among others, holds it his.": (caution(
        "authorship", "This attribution is disputed: some modern scholars have rejected it, but "
                      "this edition's translator, among others, holds the work genuine."),),
    **_fact_as_is("card", "authorship",
        "Handed down among Basil's ascetic works, but scholars now generally hold that "
        "others wrote them."),
    # 5.6a: Boethius's De fide catholica. The header names Boethius.
    "Its attribution to Boethius is disputed: the best manuscripts give it no title or "
    "author, though they hold it among his theological works.": (caution(
        "authorship", "Its attribution is disputed: the best manuscripts give it no title "
                      "or author, though they hold it among this writer's theological "
                      "works."),),
    # 5.6a: Gregory the Great's Register (Barmby's notes). The header names Recared.
    "Its genuineness is doubted: it may be a forgery based on Gregory's letter to Recared.": (
        caution("authorship", "Its genuineness is doubted: it may be a forgery based on "
                              "Gregory's letter to the king."),),
    **_fact_as_is("card", "authorship",
        "Its genuineness, or at least its freedom from later additions, is disputed; the "
        "Benedictine editors defend it."),
    "Not by Gregory: an imitation of his style, judged spurious.": (
        caution("authorship", "An imitation of Gregory's style, judged spurious."),),
    # 5.6a: Pseudo-Dionysius (the header names the pseudonym).
    **_fact_as_is("card", "authorship",
        "Written about 500 under the name of Dionysius the Areopagite, the Athenian Paul "
        "converted (Acts 17:34).",
        "A later forgery modelled on Letter VII, outside the corpus the other letters belong "
        "to.",
        "A later addition to Basil's letter to Ambrose."),
    # 5.6a part 2: NPNF2-13 (Ephrem, Aphrahat).
    "Authorship disputed: Beck, their editor, holds only a few of these hymns to be "
    "Ephrem's; Brock calls them probably not his, but early.": (caution(
        "authorship", "Beck, who edited these hymns, holds only a few to be genuine; Brock "
                      "calls them probably not genuine, but early."),),
    "Not by Ephrem: dialogue poems later attributed to him.": (caution(
        "authorship", "Later dialogue poems, not among the genuine works."),),
    "Authorship unsettled: no modern study decides whether it is Ephrem's, and it is "
    "missing from the lists of his genuine works.": (caution(
        "authorship", "Authorship unsettled: no modern study decides it, and it is missing "
                      "from the lists of the genuine works."),),
    "Beck holds only its core to be Ephrem's, the rest a later expansion.": (caution(
        "authorship", "Beck holds only its core to be genuine, the rest a later "
                      "expansion."),),
    # 5.6a: his Select Metrical Hymns and Homilies (Burgess, 1853).
    "Authorship disputed: Brock calls the attribution of Hymns 1 to 22 and 26 to Ephrem "
    "dubious; the others are not among those Beck re-edited.": (caution(
        "authorship", "Brock calls the attribution of Hymns 1 to 22 and 26 dubious; the "
                      "others to 34 are not among those Beck re-edited."),),
    "Hymn 35 is Hymn 49 on Faith.": (record("Hymn 49 on Faith"),),
    **_fact_as_is("overview", None,
        "Homilies 1 and 2 are Hymns 11 and 12 on Paradise; 3, 4, 7, 8 and 9 are Hymns 23, 67, "
        "42, 29 and 1 on Faith; 5 and 6 are Hymns 14 and 27 against Heresies.",
        # 5.6a: his Rhythms on the Faith (Morris, 1847).
        "The first 80 of the 87 Hymns on Faith.",
        "The six verse homilies on Faith, which the edition translated here divides into three."),
    "The letter of the friend whose questions the Demonstrations answer.": (
        record("The letter of the friend whose questions the Demonstrations answer"),),
    # 5.6a: Cassian's Conference XIII (Carter, 7 Dec 2026: kept, with this note), as the
    # CCC 2267 note: the Church's later teaching, on the card.
    **_fact_as_is("card", "authority",
        "Its view that good will can begin in us before grace helps it was not adopted by the "
        "Church: the Second Council of Orange (529) taught that even the beginning of faith is "
        "God's gift."),
    # 5.6a: the letters transmitted under Sulpicius's name (the header names
    # Pseudo-Sulpicius), as Ephrem's dialogue poems.
    "Not by Sulpicius Severus: letters later transmitted under his name.": (caution(
        "authorship", "Letters later transmitted among the works of Sulpicius Severus."),),
    # 5.6a: ANF IX (the header names Anonymous), as the Acts of Justin.
    **_fact_as_is("overview", None, "The record of the martyrs' trial at Carthage, 17 July 180."),
    # 5.6a: ANF III (the header names Pseudo-Tertullian or Anonymous).
    "Not by Tertullian: a fragment of an apologetic treatise, printed after Ad Nationes; its "
    "style is not his.": (caution(
        "authorship", "A fragment of an apologetic treatise; its style is not Tertullian's."),),
    "Not by Tertullian: a catalogue of heresies appended to his Prescription, generally taken "
    "as a summary of Hippolytus's Syntagma.": (caution(
        "authorship", "Appended to the Prescription Against Heretics; generally taken as a "
                      "summary of Hippolytus's Syntagma."),),
    "The record of the martyrdom at Carthage, 7 March 203, with Perpetua's own account and "
    "Saturus's vision; its editor is unknown, perhaps Tertullian.": (overview(
        "The record of the martyrdom at Carthage, 7 March 203, with Perpetua's own account "
        "and Saturus's vision."),),
    # 5.6a: the testimonies in John Damascene's Apologies (the header names the writer
    # quoted and the certainty).
    "Damascene quotes it as Basil's; the Commentary on Isaiah is among the works whose "
    "authorship scholars dispute.": (caution(
        "authorship", "The Commentary on Isaiah is among the works whose authorship scholars "
                      "dispute."),),
    "Damascene quotes it as Athanasius's; the Questions to Antiochus the Duke are not his.": (
        caution("authorship", "Quoted here as Athanasius's; the Questions to Antiochus the "
                              "Duke are not his."),),
    # 5.6a part 2: NPNF2-04 (the header names Pseudo-Athanasius or Anonymous).
    "Not by Athanasius. Schwartz proposed Eustathius of Antioch; Scheidweiler, Marcellus "
    "of Ancyra.": (caution("authorship", "Schwartz proposed Eustathius of Antioch as the "
                                         "author; Scheidweiler, Marcellus of Ancyra."),),
    "Not by Athanasius: unlike the first three in content, style and aim, it is written "
    "against Marcellus of Ancyra's followers; its author is unknown.": (caution(
        "authorship", "Unlike the first three Discourses in content, style and aim, it is "
                      "written against Marcellus of Ancyra's followers; its author is "
                      "unknown."),),
    **_fact_as_is("card", "authorship",
        "Known only in Latin; Hefele doubts it, Schwartz and others hold it genuine."),
    **_fact_as_is("overview", None,
        "A fourth-century chronicle of Alexandria, partly preserved in a Latin translation.",
        "The introduction to the Syriac collection of the Festal Letters, giving the date and "
        "events of each year."),
    "Not by Basil. The Second Council of Nicaea (787) quoted it as his.": (
        caution("authority", "The Second Council of Nicaea (787) quoted it as Basil's."),),
    # 3.2's fragment collections: how the text survives, on the record line.
    **{text: (record(text.rstrip(".")),) for text in (
        "Preserved in quotations by later writers, chiefly Irenaeus (Against Heresies) and "
        "Eusebius (Church History).",
        "Preserved in the Sacra Parallela, a collection of quotations attributed to John of "
        "Damascus.",
        "Preserved in quotations by later writers, among them Tatian, Irenaeus, Methodius "
        "and the Sacra Parallela attributed to John of Damascus.",
        "Preserved chiefly in Eusebius (Church History) and in catenae, medieval chains of "
        "comments on Scripture.",
        "Preserved in Eusebius, Church History.",
        "Preserved chiefly in Eusebius (Church History and Preparation for the Gospel) and "
        "Athanasius.",
        "Preserved in catenae, medieval chains of comments on Scripture.",
        "Preserved chiefly in George Syncellus's Chronography and in Eusebius.",
        "Preserved in Cyril of Jerusalem's Catechetical Lectures.",
        "Preserved in quotations by later writers.",
        "Preserved chiefly in Photius's Library and Epiphanius's Panarion.",
        "Preserved in Photius's Library and other later collections.",
        "Preserved in catenae and the Sacra Parallela.",
    )},
    # 1.3d's partial printings: what the document leaves out is document-wide (rule 2).
    "Only an extract of this encyclical is given, in R. J. Deferrari's translation of "
    "Denzinger (1957): the five teachings on usury in paragraph 3. The rest is not "
    "available on TheoCorpus at present.": (overview(
        f"Only an extract is given: the five teachings on usury in paragraph 3. The rest is "
        f"{NOT_AVAILABLE}.", "incomplete"),),
    "Only an extract of this encyclical is given, in R. J. Deferrari's translation of "
    "Denzinger (1957): paragraph 8. The rest is not available on TheoCorpus at present.": (
        overview(f"Only an extract is given: paragraph 8. The rest is {NOT_AVAILABLE}.",
                 "incomplete"),),
    "Only extracts of this encyclical are given, in R. J. Deferrari's translation of "
    "Denzinger (1957): paragraph 7, the first part of paragraph 8, and paragraph 9. The "
    "rest is not available on TheoCorpus at present.": (overview(
        f"Only extracts are given: paragraph 7, the first part of paragraph 8, and "
        f"paragraph 9. The rest is {NOT_AVAILABLE}.", "incomplete"),),
    # 5.9's Inter Cunctas: no site page, so nothing is held; the overview names the rest.
    "Only extracts of this bull are given, in R. J. Deferrari's translation of Denzinger "
    "(1957): questions 5–8 and 11–39 of those to be put to followers of Wyclif and Hus. "
    "Questions 1–4, 9 and 10, and the rest of the bull, are not available on TheoCorpus at "
    "present.": (overview(
        f"Only extracts are given: questions 5–8 and 11–39. Questions 1–4, 9 and 10, and "
        f"the rest of the bull, are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Interesting Letters of Clement XIV, 1777, translated from the "
    "French) omits paragraph 9; it is not available on TheoCorpus at present.": (
        FROM_FRENCH,
        overview(f"This printing omits paragraph 9; it is {NOT_AVAILABLE}.", "incomplete")),
    "This English printing (Interesting Letters of Clement XIV, 1777, translated from the "
    "French) omits paragraphs 3, 4 and 9 and shortens paragraphs 2 and 8 to \"&c.\"; what "
    "it leaves out is not available on TheoCorpus at present.": (
        FROM_FRENCH,
        overview(f"This printing omits paragraphs 3, 4 and 9 and shortens paragraphs 2 and 8 "
                 f"to \"&c.\"; what it leaves out is {NOT_AVAILABLE}.", "incomplete")),
    "This English printing (The Jesuit, Boston, 1829) is abridged: it shortens several "
    "paragraphs and omits paragraphs 2, 8, 9, 11 and 13; what it leaves out is not "
    "available on TheoCorpus at present.": (
        overview(f"This printing shortens several paragraphs, which it does not name, and "
                 f"omits paragraphs 2, 8, 9, 11 and 13; what it leaves out is "
                 f"{NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (The Rambler, 1850) omits paragraphs 21–24, 26 and 31–33; they "
    "are not available on TheoCorpus at present.": (overview(
        f"This printing omits paragraphs 21–24, 26 and 31–33; they are {NOT_AVAILABLE}.",
        "incomplete"),),
    "This English printing (The Dublin Review, 1859) quotes paragraph 1 and part of "
    "paragraph 3; the address, paragraph 2 and the rest of paragraph 3 are not available "
    "on TheoCorpus at present.": (overview(
        f"This printing quotes paragraph 1 and part of paragraph 3; the address, paragraph 2 "
        f"and the rest of paragraph 3 are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (The Rambler, 1860) quotes paragraph 6 and parts of paragraphs "
    "3, 5, 7 and 8; the address and paragraphs 1–2, 4 and 9–13 are not available on "
    "TheoCorpus at present.": (overview(
        f"This printing quotes paragraph 6 and parts of paragraphs 3, 5, 7 and 8; the "
        f"address and paragraphs 1–2, 4 and 9–13 are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (The American Annual Cyclopaedia, 1868) quotes most of "
    "paragraph 1 and the first part of paragraph 2; the address, the rest of paragraph 2 "
    "and paragraphs 3–10 are not available on TheoCorpus at present.": (overview(
        f"This printing quotes most of paragraph 1 and the first part of paragraph 2; the "
        f"address, the rest of paragraph 2 and paragraphs 3–10 are {NOT_AVAILABLE}.",
        "incomplete"),),
    # Phase 4's Benziger printings (The Great Encyclical Letters of Pope Leo XIII, 1903):
    # the book prints each text without its address or opening and its dating line.
    "This English printing (Benziger, 1903) gives the letter without its address to "
    "Cardinal Richard and its dating line; they are not available on TheoCorpus at "
    "present.": (overview(
        "This printing gives the letter without its address to Cardinal Richard and its "
        f"dating line; they are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the letter without its address to the "
    "English who seek the kingdom of Christ in the unity of the faith and its dating "
    "line; they are not available on TheoCorpus at present.": (overview(
        "This printing gives the letter without its address to the English who seek the "
        f"kingdom of Christ in the unity of the faith and its dating line; they are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the letter without its address to the "
    "patriarchs, primates, archbishops and bishops and its dating line; they are not "
    "available on TheoCorpus at present.": (overview(
        "This printing gives the letter without its address to the patriarchs, primates, "
        f"archbishops and bishops and its dating line; they are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the letter without its address to the "
    "rulers and peoples of the world and its dating line; they are not available on "
    "TheoCorpus at present.": (overview(
        "This printing gives the letter without its address to the rulers and peoples of "
        f"the world and its dating line; they are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the letter without its address to the "
    "superiors of the religious orders and its dating line; they are not available on "
    "TheoCorpus at present.": (overview(
        "This printing gives the letter without its address to the superiors of the "
        f"religious orders and its dating line; they are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the letter without its dating line; it "
    "is not available on TheoCorpus at present.": (overview(
        f"This printing gives the letter without its dating line; it is {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the letter without its opening (\"Leo, "
    "Bishop, Servant of the Servants of God, for perpetual remembrance\") and its dating "
    "line; they are not available on TheoCorpus at present.": (overview(
        "This printing gives the letter without its opening (\"Leo, Bishop, Servant of the"
        f" Servants of God, for perpetual remembrance\") and its dating line; they are {NOT_AVAILABLE}.", "incomplete"),),
    "This English printing (Benziger, 1903) gives the constitution without its opening "
    "(\"Leo, Bishop, Servant of the Servants of God, for perpetual remembrance\") and its "
    "dating line; they are not available on TheoCorpus at present.": (overview(
        "This printing gives the constitution without its opening (\"Leo, Bishop, Servant "
        "of the Servants of God, for perpetual remembrance\") and its dating line; they "
        f"are {NOT_AVAILABLE}.", "incomplete"),),
}

# Notes a document gets that no stored fact holds, by works.json `work_id`: what a
# passage note on every passage said about the document (rule 2).
DOCUMENT_NOTES: dict[str, tuple[Note, ...]] = {
    # Both of its paragraphs are printed only in part.
    "encyclicals/levate": (caution("incomplete", "This printing gives only part of each "
                                                 "paragraph."),),
    "papal-documents/exsurge-domine": (overview(
        f"Only the condemned propositions and the censure are given; the rest of the bull "
        f"is {NOT_AVAILABLE}.", "incomplete"),),
    # Its translator "revised, rearranged, and … abridged" it (Introduction, 1883; 5.6c).
    "medieval/theologians-sinnersguide00luis-sinners-guide": (caution(
        "incomplete", "This translation is revised and abridged."),),
    # Gregory's Dialogues in the English of 1608 (5.6a).
    "church-fathers/dialoguesofsaint00greg-dialogues": (caution(
        "wording", "A translation of 1608: it calls St. Benedict \"Bennet\"."),),
    # The title is the edition's; her name is now usually given as Egeria (5.6a).
    "church-fathers/pilgrimageofethe00mccliala-pilgrimage": (overview(
        "Etheria is the translators' form of the author's name. The only manuscript has lost "
        "its opening, its end and some leaves between.", "incomplete"),),
    # The edition calls him Adamnan (5.6a).
    "church-fathers/lifesaintcolumb00adamgoog-life-of-columba": (overview(
        "Adamnan is this edition's form of the author's name. The place names and dates in "
        "brackets are the translation's.", "wording"),),
}

# The translator of each scanned edition a council takes passages from (the passage's
# `metadata.scan_id`, 1.2f), for a council translated by two people (2.3's
# COMBINED_CREDITS): each passage names its own (rule 3).
SCAN_TRANSLATORS = {
    "DisciplinaryCouncils": "Translated by H. J. Schroeder (1937)",
    "sources-of-catholic-dogma-loreto-reprint":
        "Translated by Roy J. Deferrari (1957), in The Sources of Catholic Dogma",
    "matthewparisseng02pari": "Translated by J. A. Giles (1853)",
    "ahistoryofthecou05hefeuoft": "Translated by William R. Clark (1896)",
    "authoritative01chry": "Translated by James Chrystal (1895)",
    # Stromata III, which ANF left in Latin (#399).
    "alexandrianchris012826mbp": "Translated by Henry Chadwick (1954)",
}
TRANSLATOR_COLLECTIONS = ("councils", "church-fathers", "theologians")
# Passages NPNF2-08 gives wholly or partly in Newman's translation (The Church of the
# Fathers, 1840), as its notes say, by (document ID, passage anchor): each names both
# translators (rule 3). 5.6a, Basil's Letters 2 (to paragraph 18, where "his translation
# ends"), 14, 90 and 136 (their first paragraphs), 138 (section 1), 203 and 204 (the
# bracketed passages).
NEWMAN_AND_JACKSON = ("Translated by John Henry Newman (1840) and Blomfield Jackson "
                      "(1895)")
PASSAGE_TRANSLATORS = {
    ("75cc7965-7501-595d-af44-9997bb7498be", anchor): NEWMAN_AND_JACKSON
    for anchor in ("ix.iii", "ix.iii/from-p10", "ix.iii/from-p17", "ix.xv", "ix.xci",
                   "ix.cxxxvii", "ix.cxxxix", "ix.cciv", "ix.cciv/from-p7", "ix.ccv",
                   "ix.ccv/from-p14", "ix.ccv/from-p23", "ix.ccv/from-p26",
                   "ix.ccv/from-p27")}
# NPNF2-13's Hymns on the Nativity XIV to XIX are Johnston's, not Morris's (Gwynn's preface).
PASSAGE_TRANSLATORS.update({
    ("c5338383-9ef9-59a0-bdaf-13f15e4b71d3", anchor):
        "Translated by A. Edward Johnston, revised by John Gwynn (1898)"
    for anchor in ("iii.v.xv", "iii.v.xv/from-p16", "iii.v.xv/from-p27", "iii.v.xvi",
                   "iii.v.xvi/from-p35", "iii.v.xvi/from-p67", "iii.v.xvii",
                   "iii.v.xvii/from-p23", "iii.v.xviii", "iii.v.xviii/from-p23",
                   "iii.v.xviii/from-p40", "iii.v.xix", "iii.v.xix/from-p14", "iii.v.xx",
                   "iii.v.xx/from-p13")})
# The rest are Morris's (1847), revised by Gwynn.
PASSAGE_TRANSLATORS.update({
    ("c5338383-9ef9-59a0-bdaf-13f15e4b71d3", anchor):
        "Translated by J. B. Morris (1847), revised by John Gwynn (1898)"
    for anchor in (
        "iii.v.ii", "iii.v.ii/from-p22", "iii.v.ii/from-p29", "iii.v.ii/from-p36",
        "iii.v.iii", "iii.v.iii/from-p21", "iii.v.iii/from-p35", "iii.v.iv",
        "iii.v.iv/from-p9", "iii.v.iv/from-p19", "iii.v.iv/from-p19-2",
        "iii.v.iv/from-p41", "iii.v.iv/from-p47", "iii.v.iv/from-p47-2", "iii.v.v",
        "iii.v.v/from-p25", "iii.v.v/from-p45", "iii.v.vi", "iii.v.vii",
        "iii.v.vii/from-p23", "iii.v.viii", "iii.v.ix", "iii.v.ix/from-p22",
        "iii.v.ix/from-p38", "iii.v.x", "iii.v.xi", "iii.v.xii",
        "iii.v.xii/from-p16", "iii.v.xiii", "iii.v.xiii/from-p20", "iii.v.xiv",
        "iii.v.xiv/from-p26", "iii.v.xiv/from-p51")})
# NPNF2-04's personal letters are Robertson's translation, except Letters LII (to the
# monks) and LIV (to Serapion), which he reprints from Miles Atkinson's in the Oxford
# Library of the Fathers (1843) (his introduction to the letters; Quasten's list).
ATKINSON = "Translated by Miles Atkinson, revised by Archibald Robertson (1892)"
PASSAGE_TRANSLATORS.update({
    ("ffd7d4c3-305f-5935-992b-b88a0d379435", anchor): ATKINSON
    for anchor in ("xxv.iii.iv.vii", "xxv.iii.iv.vii/from-p15", "xxv.iii.iv.ix",
                   "xxv.iii.iv.ix/from-p7", "xxv.iii.iv.ix/from-p12")})
# 5.6b: Walter Hilton's "Parable of the Pilgrim", which Suso's Little Book sets before its
# translated text, is English, as Augustine Baker abridged the Scale it comes from.
BAKER_ABRIDGEMENT = "In Augustine Baker's abridgement; written in English"
PASSAGE_TRANSLATORS.update({
    ("503351b0-1367-51e9-b67d-b0f0a9b7f5e7", anchor): BAKER_ABRIDGEMENT
    for anchor in ("ii.ii", "ii.ii/from-p4", "ii.ii/from-p10", "ii.ii/from-p15")})

# NPNF2-09's De Trinitate: three translators, by book (Sanday's preface); the document's
# credit names all three, each passage its own book's. By (document ID, book div).
_TRINITY = "c92edbf7-a13a-542d-b26b-8d31f9a9b24d"
BOOK_TRANSLATORS = {
    **{(_TRINITY, f"ii.v.ii.{b}"): "Translated by E. W. Watson (1899)"
       for b in ("i", "ii", "iii", "iv", "v", "vi", "vii")},
    **{(_TRINITY, f"ii.v.ii.{b}"): "Translated by E. N. Bennett (1899)" for b in ("viii", "xii")},
    **{(_TRINITY, f"ii.v.ii.{b}"): "Translated by S. C. Gayford (1899)"
       for b in ("ix", "x", "xi")}}


# --------------------------------------------------------------------------- translator

# The stored translation (2.3) as the card names it, where it is not a sentence already.
_TRANSLATIONS = {
    "Vatican English": "The Vatican's English translation",
    # The Bible's badge names it (rule 1), and so does the Catechism's required notice.
    "WEB-C": "",
    "DRA": "",
    "United States edition (1997)": "",
}
# The translations the card names as stored.
_TRANSLATIONS_AS_IS = frozenset({
    # The Devout Life's 1876 translation names no translator (5.6b; R6).
    "Anonymous translation (Rivingtons, 1876)",
    # The Glories of Mary's and Brother Lawrence's translations name no translator (R6).
    "Anonymous translation (Dunigan, 1852)",
    "Anonymous translation (Revell, about 1895)",
    "Anonymous translation (Burns Oates & Washbourne, about 1910)",
    "Anonymous translation (Christian Press Association, 1907)",
    "Anonymous translation (D. & J. Sadlier, 1862)",
    "Anonymous translation (Dornin, 1817)",
    "Anonymous translation (Burns, Lambert, and Oates, 1865)",
    "Anonymous translation (Burns & Lambert, 1855)",
    "Anonymous translation (Burns and Lambert, 1863)",
    "Anonymous translation (Burns & Oates, about 1870)",
    "Anonymous translation (Burns and Oates, 1877)",
    "Anonymous translation (S. Anselm's Society, 1890)",
    # The Catena Aurea's Oxford translation names no single translator (5.6b; R6).
    "Oxford translation, edited by John Henry Newman (1842)",
    # The Statues' Oxford translation names no translator in NPNF1-09 (5.6a).
    "Oxford translation, revised by W. R. W. Stephens (1889)",
    # The commentary on Galatians: its Oxford translator "conceals his name" (NPNF1-13, 5.6a).
    "Oxford translation, revised by Gross Alexander (1889)",
    # The Expositions on the Psalms: the Oxford translation, which Coxe condensed (NPNF1-08, 5.6a).
    "Oxford translation, condensed by A. Cleveland Coxe (1888)",
    # The Cloud's and Hilton's texts are edited Middle English, not translations (5.6b).
    "Edited by Evelyn Underhill (1922)",
    "Edited by Edmund G. Gardner (1910)",
    "Edited by Serenus Cressy (1659)",
    "Art and Book Company edition (1901)",
})
_TAILS = re.compile(r"(?:\.\s+(?:Sourced via|Text:).*|;.*|,\s*(?:abridged|extract)\s*)$")
# "Authorized English version by Arthur Preuss (1911)", "Adapted and edited by Arthur Preuss
# (1917)": the Pohle-Preuss and Koch-Preuss volumes, adapted as well as translated (5.6c).
# The Catena Aurea's scanned Oxford volumes name no single translator: the credit names the
# series and its editor (5.6c).
_SENTENCE = re.compile(r"^(Translated (?:by|in)|Translation|Official English|From Hefele|"
                       r"Oxford translation, edited by|Authorized English version|"
                       r"Adapted and edited by)")
_SERIES = ("Ante-Nicene Fathers", "Nicene and Post-Nicene Fathers")
# Translators that are a community, read with "the": "the Benedictines of Stanbrook" (5.6b).
_BODIES = ("Fathers of ", "Benedictines of ")


# Documents written in English, whose card names no translator (5.6b): Newman's works,
# Chesterton's.
WRITTEN_IN_ENGLISH = frozenset({
    "1fcafd03-1b27-5956-9f55-8e07c6e85930",   # Fisher, Seven Penitential Psalms
    "dc1ce3df-36b5-53c0-a8d6-2f667dd900ec",   # Apologia pro Vita Sua
    "a510ccd1-2127-5472-830a-ed0d9263207f",   # An Essay on the Development of Christian Doctrine
    "95f2b6c0-0997-5555-8ba3-86dde970c3bc",   # The Idea of a University
    "055dab6a-725c-5a3a-96b1-474ff9a1bc52",   # An Essay in Aid of a Grammar of Assent
    "c4fc1ed4-6b5f-58c0-9f28-65666c45084e",   # The Everlasting Man
    "3cb6177d-715c-5c20-ba08-327bd8f9125f",   # St. Francis of Assisi
    "aa025880-d498-584b-9a94-3dcc53266306",   # The Catholic Church and Conversion
    "5c1570db-b85e-57de-8e9d-27ecf862994a",   # Lectures on the History of the Turks
    "840e4eb1-2f80-57f1-ad88-c95870dbfbc7",   # The Dream of Gerontius
    "dbae1e36-3351-5963-abc4-1e448eafb63f",   # Paradoxes of Catholicism
    "ade0e50a-7039-52ba-a24f-d3a6f57f74c5",   # The Grounds of Faith
    "ddbc7996-a591-52de-b7b1-32db5561afc7",   # Lourdes
    "3ac889d8-ad8a-5483-af4b-4260c5af6e52",   # The Faith of Our Fathers
    "eaff0614-6667-5bf8-86a5-0c188f2781a6",   # Moral Philosophy
    "e855ebc6-71d5-5800-ac93-204bb3ca3e1a",   # Europe and the Faith
    "ea6b2ed9-78b2-5f74-aba2-109d3239ba5e",   # The Catholic Church and History
    "b7080260-e46c-57c0-82eb-9d9bfd336f41",   # The Abiding Presence of the Holy Ghost in the Soul
    "762b9768-b760-5ce2-bf12-434f6782c9e2",   # Poems of Gerard Manley Hopkins
    "8686b38d-190e-5540-b37b-e696dece8e74",   # Poems
    "17a4836f-dea7-50ff-8a19-16d25163da21",   # Sister Songs: An Offering to Two Sisters
    "32673326-2dc0-5cbe-a28c-8528d3075e70",   # New Poems
    "9b979088-9281-5c1d-93d5-8802b1e44852",   # Selected Poems of Francis Thompson
    "928c3580-57d8-5fed-8379-32a6b8163fd8",   # The Unknown Eros
    "210db2cb-b9b9-5550-be1b-4ca40934e0a8",   # Principle in Art
    "9c2ad2a0-0e2a-53d9-8065-d50cc4eb9541",   # Growth in Holiness
    "43f97e9a-4002-51a9-ac6c-740be8eaf6a2",   # All for Jesus
    "42198974-41b9-52eb-bbc6-9327113e931a",   # The Belief of Catholics
    "0e895033-8789-5e24-b476-65b6cfba52b7",   # The Thing: Why I Am a Catholic
    "94b9de03-f2f7-5c0d-b28c-e656a846dc39",   # A Letter to the Duke of Norfolk
    "aca61adb-6996-588e-b4d0-ef742ecc9935",   # Discourses to Mixed Congregations
    "fbacf825-ac91-5867-a593-849ec982eefe",   # Meditations and Devotions (Newman)
    "92705ecb-a589-523b-b12a-9c2b277b8d70",   # Baltimore Catechism No. 3
})


def card_translator(credit: str | None, translation: str | None) -> str | None:
    """The translator the card names, written once into works.json from 2.3's credit line
    or translation: the credit's translator sentence without where the text came from
    ("Sourced via …", "Text: …"), a second edition (after ";") or "abridged" (a caution
    says it); else the translation, named as a reader reads it; "" where the header's badge
    or the required notice already names it; None where nothing names one, which the
    registry's validation and the build's check refuse."""
    credit = (credit or "").strip()
    if _SENTENCE.match(credit):
        return _TAILS.sub("", credit).strip()
    value = (translation or "").strip()
    if value in _TRANSLATIONS:
        return _TRANSLATIONS[value]
    if value in _TRANSLATIONS_AS_IS:
        return value
    if not value:
        return None
    if value.startswith(_SERIES):
        return re.sub(r"(?<=\d)-(?=\d)", "–", value)  # a date range takes an en dash
    if value.startswith(_BODIES):
        return f"Translated by the {value}"
    return f"Translated by {value}"


# --------------------------------------------------------------------------- applying

class CardNoteError(ValueError):
    """A note the tables above do not hold. A ValueError, so a build reports it."""


def passage_note(note: str) -> Note | None:
    """The card's note for a passage note as built, or None where it goes."""
    if note in PASSAGE_NOTES:
        return PASSAGE_NOTES[note]
    raise CardNoteError(f"no card wording for the passage note {note!r}: add it to "
                        "card_notes.PASSAGE_NOTES with its kind")


def fact_notes(text: str | None) -> tuple[Note, ...]:
    if not text:
        return ()
    if text not in FACT_NOTES:
        raise CardNoteError(f"no card wording for the note {text!r}: add it to "
                            "card_notes.FACT_NOTES with its kind and place")
    return FACT_NOTES[text]


def document_entries(document: Document, work_id: str | None) -> list[dict]:
    """The document's `card_notes`: its own notes, then each work's, in stored order."""
    entries = []
    for field in ("attribution_note", "notes"):
        # A work that clears the field ("", 3.2: the Muratorian Fragment's notes) or sets
        # its own (5.6a: Letter XI of Dionysius, a later forgery) is not covered by the
        # document's note: the entry leaves its passages out.
        cleared = tuple(w.work_key for w in document.works if getattr(w, field) is not None)
        entries += [n.entry(except_work_keys=cleared)
                    for n in fact_notes(getattr(document, field))]
    entries += [n.entry() for n in DOCUMENT_NOTES.get(work_id or "", ())]
    for w in document.works:
        entries += [n.entry(w.work_key) for f in (w.attribution_note, w.notes)
                    for n in fact_notes(f)]
    return entries


def _passage(p: Passage, translator: str | None) -> Passage:
    metadata = dict(p.metadata or {})
    metadata.pop("note_kind", None)
    note = passage_note(p.note) if p.note else None
    if note is not None:
        metadata["note_kind"] = note.kind
    if translator:
        metadata["translator"] = translator
    else:
        metadata.pop("translator", None)
    return replace(p, note=note.text if note else None, metadata=metadata or None)


def _passage_translator(document: Document, p: Passage, card: str) -> str | None:
    if document.collection not in TRANSLATOR_COLLECTIONS:
        return None
    named = SCAN_TRANSLATORS.get((p.metadata or {}).get("scan_id") or "") \
        or PASSAGE_TRANSLATORS.get((document.id, p.anchor)) \
        or BOOK_TRANSLATORS.get((document.id, p.anchor.split("/")[0]))
    return named if named and named != card else None


def apply(document: Document, entry: dict | None) -> Document:
    """The document with its card notes stored (4.4). `entry` is its works.json entry,
    which holds `card_translator` and `work_id`."""
    entry = entry or {}
    card = entry.get("card_translator")
    if card is None:
        card = card_translator(document.source_credit, document.translation)
    passages = [_passage(p, _passage_translator(document, p, card)) for p in document.passages]
    entries = document_entries(document, entry.get("work_id"))
    passages = _without_document_wide(passages, entries)
    metadata = {**(document.metadata or {}), "card_version": CARD_VERSION,
                "card_notes": entries, "card_translator": card}
    return replace(document, passages=passages, metadata=metadata)


def _without_document_wide(passages: list[Passage], entries: list[dict]) -> list[Passage]:
    """The passages without the extract note when the document says, in its own extract
    note, which part is given (rule 2): an encyclical printed only in extract. A passage
    printed only in part keeps its own caution. Any other note stays, and the check
    refuses one on every passage, so a repeated caution is never dropped unseen."""
    if not any(e["text"].startswith(EXTRACT_DOCUMENT_OPENINGS) and "work_key" not in e
               for e in entries):
        return passages
    out = []
    for p in passages:
        if p.note == EXTRACT.text:
            metadata = {k: v for k, v in (p.metadata or {}).items() if k != "note_kind"}
            p = replace(p, note=None, metadata=metadata or None)
        out.append(p)
    return out
