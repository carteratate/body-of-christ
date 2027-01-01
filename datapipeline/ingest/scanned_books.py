"""Scanned books read through 1.2f's OCR tool with an outline (corpus-cleanup 5.6c): one
document and one PR per book, for the works that need no adapter of their own (Marmion,
the Summa contra Gentiles and the others of the lane that started with them).

Each book is read from 1.2f's frozen OCR text, `ocr/texts/<work>.json`, which its config
(`ocr/works/<work>.json`) cleans from the book's Internet Archive scan and its tracked fixes
settle against the page images. Left out (rule G): what lies outside the pages the config
reads (front matter by others, contents, indexes) and every page-foot note, which the
clean-up keeps apart; the figures and marks that call the notes are taken off here. Every
passage carries the scanned-text label (`ocr.label`).

A book's headings are not guessed from their look. Each book has an outline,
`ingest/scanned_outline/<work>.json`, as the Alphonsus volumes do (`alphonsus_scans`): its
headings in reading order, each with the paragraphs that print it, what it is, and how the
reader shows it. An entry is

- `drop`: a heading left out;
- `skip`: everything from this heading to the next entry's, or to the end, left out: another
  author's work in the same volume (its own book has its own `outline`);
- `group`: a Part, whose headings open the first section under it;
- `section`: a chapter or conference, the reader's unit (its `key` and `label`);
- `head`: a heading inside a section, kept in the text and marked.

The build walks the text and the outline together and refuses an outline heading that is
missing or out of order, so a fix that breaks a heading stops the build instead of
mislabelling a chapter. It cannot know a printed heading the outline leaves out: that one
stays in the text as a paragraph, so each book's test counts its headings.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from headings import mark, paragraphs, with_headings  # noqa: E402
from identity import anchor as make_anchor  # noqa: E402
from ingest.alphonsus_scans import _Para, _pieces, read_paragraphs  # noqa: E402
from ingest.pieces import piece_anchors, piece_reference  # noqa: E402
from ingest.teresa_scans import strip_marks  # noqa: E402
from ingest.thml_doc import LABEL_MAX_CHARS  # noqa: E402
from model import Document, Passage  # noqa: E402
from normalize.text import clean_text  # noqa: E402
from ocr.fixes import read_text  # noqa: E402
from ocr.label import label_passage  # noqa: E402
from registry import ANCHOR_SCHEME, resolve_document_id  # noqa: E402

# Registered under `medieval` until 5.1b.4 renames it; published as `theologians`.
SOURCE = "medieval"
OUTLINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scanned_outline")


@dataclass(frozen=True)
class Book:
    work: str            # the OCR work (`ocr/works/<work>.json`) and its outline's name
    scan: str            # the Internet Archive item
    slug: str            # the source key's last part and the anchors' first
    title: str
    author: str          # as the rights row names the author
    year: int            # the year the work was first published
    genre: str
    source: str          # the document's `source` line
    date_display: str | None = None
    # The OCR works of a book printed in more than one volume, after the first, in order: each
    # is its own scan, and the one outline (named after `work`) covers them all.
    parts: tuple[str, ...] = ()
    translation: str = ""     # where the credit line cannot name the translator
    notes: str | None = None   # a fact about the whole document, worded in `card_notes.FACT_NOTES`
    whole: str | None = None   # a pattern no passage may be cut inside
    # A caution on every passage of one section: (its key, the note in `card_notes.PASSAGE_NOTES`).
    section_notes: tuple[tuple[str, str], ...] = ()
    outline: str = ""     # the outline's name, where two books are read from one OCR work
    # A pattern for the verse a chapter prints under its title: it stays with the text it opens.
    epigraph: str | None = None


MARMION_LIFE = Book(
    "tyburn-marmion-christ-life-of-soul", "christlifeofsoul0000marm", "christ-the-life-of-the-soul",
    "Christ the Life of the Soul", "Columba Marmion", 1917, "treatise",
    "Christ the Life of the Soul: Spiritual Conferences, by D. Columba Marmion, Abbot of "
    "Maredsous, translated by a nun of Tyburn Convent (London and Edinburgh: Sands; St. Louis: "
    "B. Herder, 1922), Internet Archive scan, OCR checked against the page images (1.2f)")

MARMION_MYSTERIES = Book(
    "tyburn-marmion-christ-in-his-mysteries", "christinhismyste0000righ",
    "christ-in-his-mysteries", "Christ in His Mysteries", "Columba Marmion", 1919, "treatise",
    "Christ in His Mysteries: Spiritual and Liturgical Conferences, by D. Columba Marmion, Abbot "
    "of Maredsous, translated from the French (10th ed.) by a nun of Tyburn Convent (London and "
    "Edinburgh: Sands; St. Louis: B. Herder, 1924), Internet Archive scan, OCR checked against "
    "the page images (1.2f)")

MARMION_MONK = Book(
    "tyburn-marmion-ideal-of-the-monk", "christidealofmon0000unse", "christ-the-ideal-of-the-monk",
    "Christ the Ideal of the Monk", "Columba Marmion", 1922, "treatise",
    "Christ the Ideal of the Monk: Spiritual Conferences on the Monastic and Religious Life, by "
    "D. Columba Marmion, Abbot of Maredsous, translated from the French by a nun of Tyburn "
    "Convent (8th ed., St. Louis: B. Herder, undated; imprimatur 1926), Internet Archive scan, "
    "OCR checked against the page images (1.2f)")

# The Extracts of his chapter on Quietism set out the Quietists' own words, some with no refutation
# beside them on the page; only the chapter says they are quoted as errors.
POULAIN_QUIETISTS_NOTE = ("Poulain gathers Quietist texts in this section to refute them. The Church "
                          "condemned Quietism in 1687.")
POULAIN_GRACES = Book(
    "kegan-poulain-graces-interior-prayer", "bwb_S0-BQL-691", "graces-of-interior-prayer",
    "The Graces of Interior Prayer", "Augustin Poulain", 1901, "treatise",
    "The Graces of Interior Prayer: A Treatise on Mystical Theology, by A. Poulain, S.J., "
    "translated from the sixth edition by Leonora L. Yorke Smith (London: Kegan Paul, Trench, "
    "Trübner, 1910), Internet Archive scan, OCR checked against the page images (5.6c)",
    section_notes=(("chapter-27-extracts", POULAIN_QUIETISTS_NOTE),))

CONTRA_GENTILES_1 = Book(
    "dominican-aquinas-contra-gentiles-1", "summacontragenti01thomuoft", "contra-gentiles-1",
    "Summa Contra Gentiles, Book I", "Thomas Aquinas", 1259, "treatise",
    "The Summa Contra Gentiles of Saint Thomas Aquinas, the First Book, literally translated by "
    "the English Dominican Fathers from the latest Leonine edition (London: Burns Oates & "
    "Washbourne, 1924), Internet Archive scan, OCR checked against the page images (1.2f)",
    date_display="1259 to 1265")

CONTRA_GENTILES_2 = Book(
    "dominican-aquinas-contra-gentiles-2", "summacontragenti0002unse", "contra-gentiles-2",
    "Summa Contra Gentiles, Book II", "Thomas Aquinas", 1259, "treatise",
    "The Summa Contra Gentiles of Saint Thomas Aquinas, the Second Book, literally translated by "
    "the English Dominican Fathers from the latest Leonine edition (London: Burns Oates & "
    "Washbourne, 1923), Internet Archive scan, OCR checked against the page images (1.2f)",
    date_display="1259 to 1265")

CONTRA_GENTILES_3 = Book(
    "dominican-aquinas-contra-gentiles-3a", "summacontragenti0000lond", "contra-gentiles-3",
    "Summa Contra Gentiles, Book III", "Thomas Aquinas", 1259, "treatise",
    "The Summa Contra Gentiles of Saint Thomas Aquinas, the Third Book, literally translated by "
    "the English Dominican Fathers from the latest Leonine edition, in two volumes (London: Burns "
    "Oates & Washbourne, 1928), Internet Archive scans, OCR checked against the page images (1.2f)",
    date_display="1259 to 1265", parts=("dominican-aquinas-contra-gentiles-3b",))

CONTRA_GENTILES_4 = Book(
    "dominican-aquinas-contra-gentiles-4", "summacontragenti0000vari_m0e0", "contra-gentiles-4",
    "Summa Contra Gentiles, Book IV", "Thomas Aquinas", 1259, "treatise",
    "The Summa Contra Gentiles of Saint Thomas Aquinas, the Fourth Book, literally translated by "
    "the English Dominican Fathers (London: Burns Oates & Washbourne, 1929), Internet Archive "
    "scan, OCR checked against the page images (5.6c)",
    date_display="1259 to 1265")

MOEHLER_SYMBOLISM = Book(
    "robertson-moehler-symbolism", "symbolismorexpos00mhrich", "symbolism", "Symbolism",
    "Johann Adam Möhler", 1832, "treatise",
    "Symbolism: or, Exposition of the Doctrinal Differences between Catholics and Protestants, "
    "as Evidenced by Their Symbolical Writings, by John Adam Moehler, D.D., translated from the "
    "German by James Burton Robertson (New York: Edward Dunigan, 1844), Internet Archive scan, "
    "OCR checked against the page images (1.2f)")

FABER_GROWTH = Book(
    "murphy-faber-growth-in-holiness", "GrowthInHoliness1855", "growth-in-holiness",
    "Growth in Holiness", "Frederick William Faber", 1854, "treatise",
    "Growth in Holiness; or, The Progress of the Spiritual Life, by Frederick William Faber, D.D. "
    "(Baltimore: John Murphy, 1855), Internet Archive scan, OCR checked against the page images "
    "(1.2f)")

FABER_ALL_FOR_JESUS = Book(
    "murphy-faber-all-for-jesus", "allforjesusoreas00fabeuoft", "all-for-jesus",
    "All for Jesus", "Frederick William Faber", 1853, "treatise",
    "All for Jesus; or, The Easy Ways of Divine Love, by Frederick William Faber, D.D., Fortieth "
    "American Edition (Baltimore: John Murphy Company, undated), Internet Archive scan, OCR "
    "checked against the page images (1.2f)")

SCHEEBEN_GLORIES = Book(
    "benziger-scheeben-glories-of-divine-grace", "gloriesofdivineg00sche_1",
    "glories-of-divine-grace", "The Glories of Divine Grace",
    "Matthias Joseph Scheeben, after Juan Eusebio Nieremberg", 1862, "treatise",
    "The Glories of Divine Grace: a free rendering of the original treatise of P. Eusebius "
    "Nieremberg, S.J., by Dr. M. Jos. Scheeben, translated from the fourth revised German edition "
    "by a Benedictine monk of St. Meinrad's Abbey (New York: Benziger Brothers, 1886), Internet "
    "Archive scan, OCR checked against the page images (1.2f)")

# Its headings say who wrote each Part: "Written by herself" and "Compiled by the religious of
# her monastery". Part I is the editor's own life of the saint (rule G).
GERTRUDE_NOTE = ("Gertrude wrote Part II herself; the nuns of her monastery compiled Parts III to V. "
                 "The translator left out some chapters and passages; Part I, the "
                 "translator's own life of her, is not included here.")
GERTRUDE_REVELATIONS = Book(
    "burns-gertrude-revelations", "thelifeandrevela00gertuoft", "revelations-of-saint-gertrude",
    "The Life and Revelations of Saint Gertrude", "Gertrude the Great", 1289, "treatise",
    "The Life and Revelations of Saint Gertrude, Virgin and Abbess, of the Order of St. Benedict, "
    "New Edition (London: Burns & Oates; New York: Benziger Brothers, undated; approval of 1870), "
    "Parts II to V, Internet Archive scan, OCR checked against the page images (1.2f)",
    date_display="begun 1289", notes=GERTRUDE_NOTE,
    translation="Anonymous translation (Burns & Oates, about 1870)")

GERTRUDE_EXERCISES = Book(
    "burns-gertrude-exercises", "exercisessaintg00gertgoog", "exercises-of-saint-gertrude",
    "The Exercises of Saint Gertrude", "Gertrude the Great", 1281, "treatise",
    "The Exercises of Saint Gertrude, Virgin and Abbess, of the Order of St. Benedict, translated "
    "from Dom Guéranger's edition (London: Burns and Lambert, 1863), Internet Archive scan, OCR "
    "checked against the page images (1.2f)",
    date_display="between 1281 and 1302",
    translation="Anonymous translation (Burns and Lambert, 1863)")

LALLEMANT_NOTE = ("Father Lallemant's teaching as Fathers John Rigoleu and John Joseph Seurin wrote it "
                  "down; Father Peter Champion published it in 1694.")
LALLEMANT_DOCTRINE = Book(
    "burns-lallemant-spiritual-doctrine", "SpiritualDoctrineOfFrLouisLallemant",
    "spiritual-doctrine-of-louis-lallemant", "The Spiritual Doctrine of Father Louis Lallemant",
    "Louis Lallemant", 1694, "treatise",
    "The Spiritual Doctrine of Father Louis Lallemant, of the Company of Jesus, translated from "
    "the French (London: Burns & Lambert, 1855), Internet Archive scan, OCR checked against the "
    "page images (1.2f)", date_display="first published 1694", notes=LALLEMANT_NOTE,
    translation="Anonymous translation (Burns & Lambert, 1855)")

WILLIAM_GOLDEN_EPISTLE = Book(
    "sheed-william-golden-epistle", "goldenepistleofa0000domj", "golden-epistle",
    "The Golden Epistle", "William of St Thierry", 1145, "letter",
    "The Golden Epistle of Abbot William of St. Thierry to the Carthusians of Mont Dieu, translated "
    "by Walter Shewring and edited by Dom Justin McCann (London: Sheed and Ward, 1930), Internet "
    "Archive scan, OCR checked against the page images (1.2f)", date_display="about 1145")

AVILA_NOTE = ("Twenty-five of his letters, chosen from the whole collection by the Benedictines of "
              "Stanbrook.")
AVILA_LETTERS = Book(
    "burns-avila-letters", "lettersofblessed00johnuoft", "letters-of-john-of-avila",
    "Letters of Blessed John of Avila", "John of Avila", 1569, "letter",
    "Letters of Blessed John of Avila, translated and selected from the Spanish by the Benedictines "
    "of Stanbrook, with a preface by the Right Rev. Abbot Gasquet, O.S.B. (London: Burns & Oates, "
    "1904), Internet Archive scan, OCR checked against the page images (1.2f)",
    date_display="by 1569", notes=AVILA_NOTE)

ELIZABETH_NOTE = ("Her own writings only: two retreats, her prayer to the Trinity, and letters. The "
                  "book prints them after her prioress's life of her, which is not included here.")
ELIZABETH_PRAISE = Book(
    "washbourne-elizabeth-praise-of-glory", "thepraiseofglory00elizuoft", "praise-of-glory",
    "The Praise of Glory", "Elizabeth of the Trinity", 1906, "treatise",
    "The Praise of Glory: Reminiscences of Sister Elizabeth of the Trinity, a Carmelite Nun of "
    "Dijon, authorized translation by the Benedictines of Stanbrook, Second English Edition "
    "(London: R. & T. Washbourne, 1914), her own writings, pp. 227–285 and 291–303, Internet "
    "Archive scan, OCR checked against the page images (1.2f)",
    date_display="1901 to 1906", notes=ELIZABETH_NOTE)

VIANNEY_THOUGHTS_NOTE = ("His sayings, as those who heard him wrote them down, in a selection whose "
                         "preface is dated 1867.")
VIANNEY_THOUGHTS = Book(
    "flynn-vianney-thoughts", "thoughtsofcurofa00vian", "thoughts-of-the-cure-of-ars",
    "Thoughts of the Curé of Ars", "John Vianney", 1859, "other",
    "Thoughts of the Curé of Ars (John Baptist Vianney), translated by Pauline P. Stump (Boston: "
    "Flynn & Mahony, 1896), Internet Archive scan, OCR checked against the page images (1.2f)",
    date_display="by 1859", notes=VIANNEY_THOUGHTS_NOTE)

VIANNEY_SPIRIT_NOTE = ("His words as others recorded them: the catechisms and homilies in Alfred "
                       "Monnin's book, the exhortations in a French book of 1856. Monnin's "
                       "introductions and his portrait of the saint are not included here.")
VIANNEY_SPIRIT = Book(
    "burns-vianney-spirit", "TheSpiritOfTheCureOfArs", "spirit-of-the-cure-of-ars",
    "The Spirit of the Curé of Ars", "John Vianney", 1859, "sermon",
    "The Spirit of the Curé of Ars, translated from the French of M. l'Abbé Monnin, with "
    "seventeen additional exhortations, edited by John Edward Bowden, of the Oratory (London: "
    "Burns, Lambert, and Oates, 1865), the saint's own words, pp. 36–122, 129–150 and 215–276, "
    "Internet Archive scan, OCR checked against the page images (1.2f)", date_display="by 1859", notes=VIANNEY_SPIRIT_NOTE,
    translation="Anonymous translation (Burns, Lambert, and Oates, 1865)")

KNOX_BELIEF = Book(
    "harper-knox-belief-of-catholics", "beliefofcatholic0000knox_h2r4", "belief-of-catholics",
    "The Belief of Catholics", "Ronald Knox", 1927, "treatise",
    "The Belief of Catholics, by Ronald Knox (New York and London: Harper & Brothers, 1927), "
    "Internet Archive scan, OCR checked against the page images (1.2f)")

CHESTERTON_THING = Book(
    "dodd-chesterton-the-thing", "thingwhyiamcatho00ches_0", "the-thing",
    "The Thing: Why I Am a Catholic", "G. K. Chesterton", 1929, "other",
    "The Thing: Why I Am a Catholic, by G. K. Chesterton (New York: Dodd, Mead & Company, 1930), "
    "Internet Archive scan, OCR checked against the page images (1.2f)")

BELLARMINE_ASCENT = Book(
    "burns-bellarmine-ascent", "ascentofmindtogo0000unse", "ascent-of-the-mind-to-god",
    "The Ascent of the Mind to God", "Robert Bellarmine", 1615, "treatise",
    "The Ascent of the Mind to God by a Ladder of Things Created, by Robert Bellarmine, S.J., "
    "translated by T. B., Gent. (Douay, 1616; London: Burns Oates and Washbourne, 1928), Internet "
    "Archive scan, OCR checked against the page images (1.2f)")

BELLARMINE_SEVEN_WORDS = Book(
    "burns-bellarmine-seven-words", "sevenwordsspoken00bell", "seven-words-on-the-cross",
    "The Seven Words Spoken by Christ on the Cross", "Robert Bellarmine", 1618, "treatise",
    "The Seven Words Spoken by Christ on the Cross, translated from the Latin of Cardinal "
    "Bellarmine, reprinted from the Messenger of the Sacred Heart (London: Burns and Oates, "
    "1877), Internet Archive scan, OCR checked against the page images (5.6c)",
    translation="Anonymous translation (Burns and Oates, 1877)")

BERNARD_SEASONS = Book(
    "melleray-bernard-seasons-1a", "stbernardssermon0001prie_y4z3", "sermons-advent-christmas",
    "Sermons for Advent and Christmas", "Bernard of Clairvaux", 1153, "sermon",
    "A Priest of Mount Melleray, St. Bernard's Sermons for the Seasons and Principal Festivals of "
    "the Year, vol. I (Dublin: Browne and Nolan, 1921), the sermons for Advent, on the Glories of "
    "the Virgin Mother, and from Christmas Eve to the Octave of the Circumcision, Internet Archive "
    "scan, OCR checked against the page images (5.6c)",
    date_display="12th century", parts=("melleray-bernard-seasons-1b",),
    epigraph=r"“[^”]+”—")

BERNARD_PSALM_90 = Book(
    "melleray-bernard-psalm-90", "stbernardssermon0001prie_y4z3", "sermons-on-psalm-90",
    "Sermons on Psalm 90", "Bernard of Clairvaux", 1153, "sermon",
    "A Priest of Mount Melleray, St. Bernard's Sermons for the Seasons and Principal Festivals of "
    "the Year, vol. I (Dublin: Browne and Nolan, 1921), the sermons on Psalm XC, Internet Archive "
    "scan, OCR checked against the page images (5.6c)",
    date_display="12th century")

TERESA_EXCLAMATIONS = Book(
    "baker-teresa-exclamations", "minorworksofstte00tere_0", "exclamations",
    "Exclamations of the Soul to God", "Teresa of Avila", 1569, "other",
    "Minor Works of St. Teresa, translated by the Benedictines of Stanbrook, revised by Benedict "
    "Zimmerman (London: Thomas Baker, 1913), the Exclamations, Internet Archive scan, OCR checked against "
    "the page images (5.6c)")

TERESA_CONCEPTIONS = Book(
    "baker-teresa-conceptions", "minorworksofstte00tere_0", "conceptions-of-the-love-of-god",
    "Conceptions of the Love of God", "Teresa of Avila", 1574, "treatise",
    "Minor Works of St. Teresa, translated by the Benedictines of Stanbrook, revised by Benedict "
    "Zimmerman (London: Thomas Baker, 1913), the Conceptions, Internet Archive scan, OCR checked against "
    "the page images (5.6c)")

# His introduction: "forty out of sixty-nine Maxims were written by St. Teresa", and maxims 27 to 38,
# 50 to 61 and 63 to 67 "have so far not been traced".
TERESA_MAXIMS_NOTE = ("The 1913 editor, Benedict Zimmerman, counts 40 of these 69 maxims as certainly "
                      "Teresa's. He had not traced 27 to 38, 50 to 61 and 63 to 67.")
TERESA_MAXIMS = Book(
    "baker-teresa-maxims", "minorworksofstte00tere_0", "maxims",
    "Maxims of St. Teresa", "Teresa of Avila", 1583, "other",
    "Minor Works of St. Teresa, translated by the Benedictines of Stanbrook, revised by Benedict "
    "Zimmerman (London: Thomas Baker, 1913), the Maxims, Internet Archive scan, OCR checked against "
    "the page images (5.6c)", notes=TERESA_MAXIMS_NOTE)

# The 1913 edition prints 36 poems. Its editor gives no evidence for 35, the
# "Sonnet to Jesus Crucified", which modern critics deny her, and 36 is Isabel of Jesus's: both are
# left out. He says of 33 that she kept it in her breviary, and of 34 that "the probability of its
# genuineness is extremely slender".
TERESA_POEMS_NOTE = ("Not every poem here is certainly Teresa's. The 1913 editor, Benedict Zimmerman, "
                     "is sure of Poems 1 to 4, 6, 8, 10, 13, 14, 20, 22, 25 and 33, and almost sure of "
                     "12 and 21. He leaves some of the others open.")
TERESA_POEM_DOUBT = "It is not certain that St. Teresa wrote this poem."
TERESA_POEM_UNLIKELY = "St. Teresa probably did not write this poem."
TERESA_POEMS = Book(
    "baker-teresa-poems", "minorworksofstte00tere_0", "poems",
    "Poems of St. Teresa", "Teresa of Avila", 1582, "poem",
    "Minor Works of St. Teresa, translated by the Benedictines of Stanbrook, revised by Benedict "
    "Zimmerman (London: Thomas Baker, 1913), the Poems, Internet Archive scan, OCR checked against "
    "the page images (5.6c)", date_display="by 1582", notes=TERESA_POEMS_NOTE,
    section_notes=tuple((str(n), TERESA_POEM_DOUBT)
                        for n in (5, 7, 9, 11, *range(15, 20), 23, 24, *range(26, 33)))
    + (("34", TERESA_POEM_UNLIKELY),))

BONAVENTURE_HOLINESS = Book(
    "herder-bonaventure-holiness-of-life", "holinessoflifebe00bona", "holiness-of-life",
    "Holiness of Life", "Bonaventure", 1260, "treatise",
    "Holiness of Life, being St. Bonaventure's treatise De Perfectione Vitae ad Sorores, Englished "
    "by Laurence Costello, edited by Father Wilfrid (St. Louis and London: B. Herder, 1923), "
    "Internet Archive scan, OCR checked against the page images (5.6c)",
    date_display="about 1260")

ALCANTARA_TREATISE = Book(
    "fithian-alcantara-golden-treatise", "goldentreatiseof00pete", "golden-treatise-of-mental-prayer",
    "A Golden Treatise of Mental Prayer", "Peter of Alcantara", 1556, "treatise",
    "A Golden Treatise of Mental Prayer, translated by Giles Willoughby, 1632 (Philadelphia: "
    "M. Fithian, 1844), Internet Archive scan, OCR checked against the page images (5.6c)",
    date_display="about 1556")

ALACOQUE_LIFE = Book(
    "walmer-alacoque-autobiography", "lifeofsaintmarga0000marg", "life-written-by-herself",
    "Life of Saint Margaret Mary Alacoque, Written by Herself", "Margaret Mary Alacoque", 1726,
    "other",
    "Life of Saint Margaret Mary Alacoque Written by Herself, translation of the authentic French "
    "text by the Sisters of the Visitation, Roselands, Walmer (Walmer: Visitation Library, 1930), "
    "Internet Archive scan, OCR checked against the page images (5.6c)",
    date_display="1685 to 1686")

MONTFORT_SECRET = Book(
    "artbook-montfort-secret-of-mary", "secretofmaryunve00grig", "secret-of-mary",
    "The Secret of Mary", "Louis de Montfort", 1716, "treatise",
    "The Secret of Mary Unveiled to the Devout Soul, translated by A. P. J. Cruikshank (London: "
    "Art and Book Company, 1909), Internet Archive scan, OCR checked against the page images "
    "(5.6c)", date_display="by 1716")

GROU_INTERIOR_SOULS = Book(
    "anselm-grou-interior-souls", "manualforinterio00grouiala", "manual-for-interior-souls",
    "Manual for Interior Souls", "Jean-Nicolas Grou", 1803, "treatise",
    "Manual for Interior Souls, a collection of unpublished writings, 2nd edition (London: "
    "S. Anselm's Society, 1890), Internet Archive scan, OCR checked against the page images "
    "(5.6c)", date_display="by 1803",
    translation="Anonymous translation (S. Anselm's Society, 1890)")


PAUL_CROSS_FLOWERS_NOTE = ("Passages from his letters, with some of his sayings, translated from a "
                           "French collection.")
PAUL_CROSS_FLOWERS = Book(
    "benziger-paul-cross-flowers", "FlowersOfThePassion", "flowers-of-the-passion",
    "Flowers of the Passion", "Paul of the Cross", 1775, "letter",
    "Flowers of the Passion: Thoughts of St. Paul of the Cross, gathered from his letters by "
    "Louis Th. de Jésus-Agonisant, translated by Ella A. Mulligan (New York: Benziger Brothers, "
    "1893), Internet Archive scan, OCR checked against the page images (5.6c)",
    date_display="by 1775", notes=PAUL_CROSS_FLOWERS_NOTE)


ANGELA_NOTE = ("Dictated to her confessor, the Franciscan friar Arnaldo, who wrote it down in Latin; the "
               "account of her death is by her companions. Translated from an old Italian version, "
               "which put the parts in another order.")
ANGELA_CONSOLATION = Book(
    "chatto-angela-divine-consolation", "divineconsolatio00angeuoft", "book-of-divine-consolation",
    "The Book of Divine Consolation", "Angela of Foligno", 1309, "treatise",
    "The Book of Divine Consolation of the Blessed Angela of Foligno, translated from the Italian "
    "by Mary G. Steegmann (London: Chatto and Windus; New York: Duffield, 1909), Internet Archive "
    "scan, OCR checked against the page images (5.6c)", date_display="by 1309", notes=ANGELA_NOTE)

LITTLE_FLOWERS = Book(
    "kegan-little-flowers", "littleflowersofs00unse", "little-flowers",
    "The Little Flowers of Saint Francis", "Anonymous", 1390, "other",
    "The Little Flowers of Saint Francis of Assisi, the translation of the Franciscan Fathers at "
    "Upton revised by Thomas Okey (London: Kegan Paul, Trench, Trübner, 1899), Internet Archive "
    "scan, OCR checked against the page images (1.2f)", date_display="14th century")

FRANCIS_WRITINGS = Book(
    "dolphin-francis-writings", "writingsofsaintf00fran_0", "writings-of-saint-francis",
    "The Writings of Saint Francis of Assisi", "Francis of Assisi", 1226, "other",
    "The Writings of Saint Francis of Assisi, newly translated by Father Paschal Robinson "
    "(Philadelphia: The Dolphin Press, 1906), Internet Archive scan, OCR checked against the page "
    "images (1.2f)", date_display="by 1226")

CATHERINE_NOTE = ("This edition leaves out a later group of chapters on God's providence, 135 to 153 "
                  "in the usual numbering. Its chapters 135 to 148, on obedience, are the usual 154 "
                  "to 167.")
CATHERINE_DIALOGUE = Book(
    "kegan-catherine-dialogue", "seraphicvirginca00cathuoft", "dialogue-of-catherine-of-siena",
    "The Dialogue of the Seraphic Virgin Catherine of Siena", "Catherine of Siena", 1378,
    "treatise",
    "The Dialogue of the Seraphic Virgin Catherine of Siena, translated by Algar Thorold (London: "
    "Kegan Paul, Trench, Trübner, 1896), Internet Archive scan, OCR checked against the page "
    "images (1.2f)", notes=CATHERINE_NOTE,
    # The stop of "S. Peter" and "oh! Sea Profound" ends no sentence: from the sentence's start.
    whole=r"(?=[^\s.;?!”’])(?:[^.;?!]*\b(?:S\.|[Oo]h!)(?= [A-Z]))+ [A-Z]")

# Its preface says how the extracts were chosen. The fifteen prayers ("the Fifteen Oes") are held
# today to be the work of another hand, in England.
BRIDGET_NOTE = ("Extracts, chosen from her collected revelations for what they say of the life and "
                "Passion of Christ and the life of his Mother. They are private revelations: the "
                "Church permits them to be read but does not require anyone to believe them. Where "
                "no speaker is named, it is usually the Blessed Virgin.")
BRIDGET_PRAYERS_NOTE = ("The fifteen prayers of this chapter have long gone under the saint's name, but "
                        "are probably not hers.")
BRIDGET_REVELATIONS = Book(
    "sadlier-bridget-revelations", "RevelationsOfStBridget", "revelations-of-saint-bridget",
    "Revelations of St. Bridget on the Life and Passion of Our Lord", "Bridget of Sweden", 1373,
    "treatise",
    "Revelations of St. Bridget, on the Life and Passion of Our Lord, and the Life of His Blessed "
    "Mother, translated from the Latin (New York: D. & J. Sadlier, 1862), Internet Archive scan, "
    "OCR checked against the page images (1.2f)", date_display="by 1373", notes=BRIDGET_NOTE,
    translation="Anonymous translation (D. & J. Sadlier, 1862)",
    section_notes=(("25", BRIDGET_PRAYERS_NOTE),))

SCUPOLI_NOTE = ("This printing's preface, and the short pieces on death and penitence at its end, by an "
                "unknown hand, are not included here.")
SCUPOLI_COMBAT = Book(
    "dornin-scupoli-spiritual-combat", "the_spiritual_combat_1817", "spiritual-combat",
    "The Spiritual Combat", "Lorenzo Scupoli", 1589, "treatise",
    "The Spiritual Combat, by Lorenzo Scupoli (Philadelphia: Bernard Dornin, 1817), Internet "
    "Archive scan, OCR checked against the page images (1.2f)",
    notes=SCUPOLI_NOTE,
    translation="Anonymous translation (Dornin, 1817)")
# The same volume prints it after the Combat with no author named.
BONILLA_NOTE = ("Long printed with The Spiritual Combat and taken for Scupoli's; now generally "
                "held to be the work of the Spanish Franciscan named here.")
BONILLA_PEACE = Book(
    "dornin-scupoli-spiritual-combat", "the_spiritual_combat_1817", "peace-of-the-soul",
    "The Peace of the Soul", "Juan de Bonilla", 1580, "treatise",
    "The Peace of the Soul, and the Happiness of the Heart, which Dies to Itself in Order to Live "
    "to God, printed with The Spiritual Combat (Philadelphia: Bernard Dornin, 1817), Internet "
    "Archive scan, OCR checked against the page images (1.2f)", date_display="about 1580",
    notes=BONILLA_NOTE,
    translation="Anonymous translation (Dornin, 1817)", outline="dornin-bonilla-peace-of-the-soul")

FISHER_NOTE = ("The edition's preface, glossary and notes on older words are not included here.")
FISHER_PSALMS = Book(
    "phillimore-fisher-penitential-psalms-1", "commentaryonseve01fishuoft",
    "commentary-on-the-seven-penitential-psalms", "Commentary on the Seven Penitential Psalms",
    "John Fisher", 1508, "sermon",
    "Commentary on the Seven Penitential Psalms, by John Fisher, Bishop of Rochester, edited by "
    "J. S. Phillimore, in two volumes (London: Manresa Press, 1914–1915), Internet Archive scans, "
    "OCR checked against the page images (1.2f)",
    parts=("phillimore-fisher-penitential-psalms-2",), notes=FISHER_NOTE,
    whole=r"\bSt\. [A-Z]")

# Newman's own later text, with the Postscript; the volume's first work, the Letter to Pusey,
# is not read. The second scan (certaindifficult02newmuoft, 1914) is from the same plates.
NEWMAN_NORFOLK = Book(
    "newman-letter-duke-of-norfolk", "a5996187c202newmuoft", "letter-to-the-duke-of-norfolk",
    "A Letter Addressed to His Grace the Duke of Norfolk", "John Henry Newman", 1875, "letter",
    "A Letter Addressed to His Grace the Duke of Norfolk on Occasion of Mr. Gladstone's Recent "
    "Expostulation, with the Postscript, in Certain Difficulties Felt by Anglicans in Catholic "
    "Teaching, by John Henry Cardinal Newman, vol. II, new edition (London and New York: "
    "Longmans, Green, 1892), Internet Archive scan, OCR checked against the page images (1.2f)")

# The second scan (discoursesaddres00newmuoft, 1916) is from the same plates.
NEWMAN_MIXED = Book(
    "newman-discourses-mixed-congregations", "a599715300newmuoft",
    "discourses-to-mixed-congregations", "Discourses Addressed to Mixed Congregations",
    "John Henry Newman", 1849, "sermon",
    "Discourses Addressed to Mixed Congregations, by John Henry Cardinal Newman, new impression "
    "(London, New York and Bombay: Longmans, Green, 1902), Internet Archive scan, OCR checked "
    "against the page images (1.2f)")

# The papers Neville published from Newman's desk. Left out: his dedication, notice and foot
# notes, the Latin Litany of St. Philip and the second printing of the English one. The second
# scan (a600404300newmuoft, 1893) is another setting of the type.
MEDITATIONS_NOTE = ("Published in 1893, after Newman's death, from the papers he left, by "
                    "William Neville of the Birmingham Oratory.")

NEWMAN_MEDITATIONS = Book(
    "newman-meditations-devotions", "meditationsdevot00newmuoft", "meditations-and-devotions",
    "Meditations and Devotions", "John Henry Newman", 1893, "other",
    "Meditations and Devotions of the Late Cardinal Newman (New York and London: Longmans, "
    "Green, 1893, reprinted 1916), Internet Archive scan, OCR checked against the page images "
    "(1.2f)", notes=MEDITATIONS_NOTE)

BOOKS: tuple[Book, ...] = (MARMION_LIFE, MARMION_MYSTERIES, CONTRA_GENTILES_1, CONTRA_GENTILES_2,
                           CONTRA_GENTILES_3, MOEHLER_SYMBOLISM, FABER_GROWTH, FABER_ALL_FOR_JESUS,
                           SCHEEBEN_GLORIES, GERTRUDE_REVELATIONS, GERTRUDE_EXERCISES,
                           LALLEMANT_DOCTRINE, WILLIAM_GOLDEN_EPISTLE, AVILA_LETTERS,
                           ELIZABETH_PRAISE, VIANNEY_THOUGHTS, VIANNEY_SPIRIT,
                           KNOX_BELIEF, CHESTERTON_THING, BELLARMINE_ASCENT, LITTLE_FLOWERS,
                           FRANCIS_WRITINGS, CATHERINE_DIALOGUE, BRIDGET_REVELATIONS,
                           SCUPOLI_COMBAT, BONILLA_PEACE, FISHER_PSALMS,
                           NEWMAN_NORFOLK, NEWMAN_MIXED, NEWMAN_MEDITATIONS, CONTRA_GENTILES_4,
                           BELLARMINE_SEVEN_WORDS, BERNARD_SEASONS,
                           TERESA_EXCLAMATIONS, TERESA_CONCEPTIONS, TERESA_MAXIMS,
                           TERESA_POEMS, BONAVENTURE_HOLINESS, ALCANTARA_TREATISE,
                           MONTFORT_SECRET, ALACOQUE_LIFE, GROU_INTERIOR_SOULS,
                           PAUL_CROSS_FLOWERS, ANGELA_CONSOLATION, MARMION_MONK,
                           POULAIN_GRACES, BERNARD_PSALM_90)

# A note call: one to three figures set close after a word or its punctuation ("Son1”.",
# "light,2"). A figure the text means stands after a space ("chapter 3", "1. The"), or close
# after another figure or a reference's abbreviation ("3:16", "1,000", "q.23", "Ps.118"): those
# stay (`_NUMBERED`), and a book's fixes take off a call the print sets there.
_CALL = re.compile(r"(?<=[A-Za-zÀ-ÖØ-öø-ÿ.,;:!?'’\"”»)\]…])\d{1,3}(?=[\s.,;:!?'’\"”)\]—]|$)")
_NUMBERED = re.compile(
    r"(?:\d[.,:]|\b(?:A\.D|a|art|c|cap|ch|chap|d|dist|lect|lib|n|no|nn|p|pp|q|qu|v|vv|ver|vol"
    r"|Ps|Gen|Ex|Exod|Lev|Num|Deut|Jos|Judg|Reg|Par|Tob|Prov|Eccl|Eccles|Cant|Sap|Wis|Eccli"
    r"|Is|Isa|Jer|Lam|Bar|Ezech|Dan|Os|Mich|Hab|Zach|Mal|Mach|Matth?|Marc|Luc|Joan|Rom|Cor"
    r"|Gal|Eph|Ephes|Phil|Col|Thess|Tim|Tit|Hebr?|Jac|Petr?|Apoc|Serm|Ep|Epist|Tract|Hom|Op"
    r"|Dist|Sess)\.)$")


# A section sign the text means ("§ 5", "(see § xvi.;)") stands apart from the word before it and
# has its number after it; one set close after a word calls a note, and `strip_marks` takes it
# off with the other marks. A number in capitals counts only before a comma or a bracket, since
# "heaven. § I will give" calls a note. It stands in the text under this sign while they go.
_SECTION_SIGN = re.compile(r"(?<![^\s(—])§(?=\s?(?:\d|[ivxlc]+\b|[IVXLC]+[,)]))")
_HELD_SIGN = "\ue000"
# The "t" of a contraction ("don’t"), which `strip_marks` would take for a misread dagger, and
# the figure of a grade ("C3 men"), which `_CALL` would take for a note call. The grade's letter
# is never "A", "I" or "O": those are words, and a call can stand after them.
_CONTRACTION = re.compile(r"(?<=n)[’']t\b")
_HELD_CONTRACTION = "\ue001"
_GRADE = re.compile(r"\b[B-HJ-NP-Z]$")


def strip_calls(text: str) -> str:
    def call(m: re.Match) -> str:
        before = text[max(0, m.start() - 12):m.start()]
        return m.group() if _NUMBERED.search(before) or _GRADE.search(before) else ""

    clean = _SECTION_SIGN.sub(_HELD_SIGN, re.sub(r"[ ]{2,}", " ", _CALL.sub(call, text)))
    clean = strip_marks(_CONTRACTION.sub(_HELD_CONTRACTION, clean))
    return clean.replace(_HELD_SIGN, "§").replace(_HELD_CONTRACTION, "’t")


# Where a long chapter title may end: after a clause, never after "St." or an initial.
_CLAUSE_END = re.compile(r"(?:\s+—|[;:]|(?<=\w{3})\.)(?=\s)")


def clip_label(label: str) -> str:
    """A chapter label within the length limit, ending with a whole clause where the title has
    one late enough, or else with an ellipsis. The full title still stands at the chapter's head."""
    if len(label) <= LABEL_MAX_CHARS:
        return label
    head = label[:LABEL_MAX_CHARS]
    if ends := [m.start() for m in _CLAUSE_END.finditer(head) if m.start() >= 60]:
        return head[:ends[-1]].rstrip()
    if (comma := head.rfind(", ")) >= 90:
        return head[:comma] + "…"
    return head.rsplit(None, 1)[0].rstrip(" ,;:.—-") + "…"


_QUOTES = "\"“”«»"


def curl_quotes(text: str) -> str:
    """Double quotation marks set the way the book reads them: the print (and the OCR) uses
    one mark to open and to close, so each is read in order through the paragraph. A mark
    glued to the word after it opens; one glued to the word before it, or standing before a
    stop, closes; one set off by spaces opens where no quotation is open and otherwise
    closes. An opening mark is written “ and closed up to its word; a closing one ”.
    A quotation inside a quotation cannot be told from a new one: a book's fixes write its
    marks single. Where the print leaves out marks, the pairs can come out wrong and still
    balance, so a fix supplies the missing mark."""
    out: list[str] = []
    open_ = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch not in _QUOTES:
            out.append(ch)
            i += 1
            continue
        before = text[i - 1] if i else " "
        after = text[i + 1] if i + 1 < len(text) else " "
        loose_before = before in " —([\n‘'" or i == 0
        loose_after = after in " —)\n" or i + 1 == len(text)
        if loose_before and not loose_after:
            opens = after not in ",.;:?!)"
        elif not loose_before:
            # An opening mark the OCR closed up to the word before it ("say:” I live”"): no
            # quotation is open, and the paragraph's next mark closes one.
            rest = text[i + 1:]
            nxt = re.search(f"[{_QUOTES}]", rest)
            opens = (not open_ and after == " " and rest.lstrip()[:1].isalpha()
                     and nxt is not None and rest[nxt.start() - 1] not in " —(["
                     and (rest[nxt.end():nxt.end() + 1] or " ") in " \n,.;:?!)")
            if opens:
                out.append(" ")
        else:
            opens = not open_
        if opens:
            out.append("“")
            while i + 1 < len(text) and text[i + 1] == " ":
                i += 1
            open_ = True
        else:
            while out and out[-1] == " " and before == " ":
                out.pop()
            out.append("”")
            open_ = False
        i += 1
    return "".join(out)


def _text(para: str) -> str:
    """A paragraph as the reader shows it: note calls off, dashes and quotation marks set,
    and a printed row of dots kept as an ellipsis."""
    text = re.sub(r"[ ]*(?:\.[ ]?){4,}[ ]*", " … ", strip_calls(para))
    text = re.sub(r"[ ]*\.{2,3}(?!\.)", "…", text)
    text = re.sub(r"…[ ]*(?=[^\s”\")\],.;:?!])", "… ", text)
    text = re.sub(r"[ ]+—[ ]+", " — ", text)
    return "\n".join(curl_quotes(line) for line in text.split("\n"))


def read_book(book: Book, texts: dict[str, dict] | None = None) -> dict:
    """The book's text as one frozen text. Where it has parts, their passages follow the first
    volume's: each ID carries its work's name and each passage its scan, for its label.
    `texts` stands in for the frozen text of the works it names."""
    texts = texts or {}
    works = {w: texts.get(w) or read_text(w) for w in (book.work, *book.parts)}
    if not book.parts:
        return works[book.work]
    return {"work": book.work, "metadata": works[book.work]["metadata"], "passages": [
        {**p, "id": f"{w}/{p['id']}", "scan": data["metadata"]["scan_id"]}
        for w, data in works.items() for p in data["passages"]]}


def load_outline(work: str) -> list[dict]:
    with open(os.path.join(OUTLINE_DIR, f"{work}.json"), encoding="utf-8") as f:
        return json.load(f)


@dataclass
class _Section:
    key: str
    label: str
    short: str
    paragraphs: list[str] = field(default_factory=list)
    heads: dict[int, int] = field(default_factory=dict)   # paragraph index → level
    pages: list[str] = field(default_factory=list)
    scans: list[str] = field(default_factory=list)       # each paragraph's scan

    def add(self, para: _Para, text: str, level: int | None = None) -> None:
        if level:
            self.heads[len(self.paragraphs)] = level
        self.paragraphs.append(text)
        self.scans.append(para.scan)
        for page in para.pages:
            if page and page not in self.pages:
                self.pages.append(page)


def sections(book: Book, data: dict, outline: list[dict] | None = None,
             trace: list[tuple[_Para, str, str]] | None = None) -> list[_Section]:
    """The book's sections in order. `trace`, where given, gets each paragraph as the build
    sets it: (the paragraph read, its text, its role: text, heading or dropped)."""
    outline = outline if outline is not None else load_outline(book.outline or book.work)
    paras = read_paragraphs(data)
    trace = trace if trace is not None else []
    out: list[_Section] = []
    held: list[tuple[_Para, str, int]] = []   # a group's headings, for its first section
    i = k = 0
    while k < len(paras):
        entry = outline[i] if i < len(outline) else None
        printed = entry["paras"] if entry else []
        if entry and [p.text for p in paras[k:k + len(printed)]] == printed:
            shown = entry.get("show", printed)
            kind, level = entry["kind"], entry.get("level", 1)
            if kind not in ("drop", "skip", "group", "section", "head") or len(shown) != len(printed):
                raise ValueError(f"{book.title}: outline entry {i} ({printed!r}): unknown "
                                 "kind, or not one line shown for each printed")
            for para, text in zip(paras[k:k + len(printed)], shown):
                if kind in ("drop", "skip"):
                    trace.append((para, para.text, "dropped"))
                elif kind == "group":
                    held.append((para, text, level))
                    trace.append((para, text, "heading"))
                elif kind == "section":
                    if para is paras[k]:
                        out.append(_Section(entry["key"], entry["label"],
                                            entry.get("short", entry["label"])))
                        for p, t, lv in held:
                            out[-1].add(p, t, lv)
                        held.clear()
                    out[-1].add(para, text, level)
                    trace.append((para, text, "heading"))
                else:                                  # head
                    if not out or held:
                        raise ValueError(f"{book.title}: {text!r} outside a section")
                    out[-1].add(para, text, level)
                    trace.append((para, text, "heading"))
            k += len(printed)
            i += 1
            if kind == "skip":
                ends = outline[i]["paras"] if i < len(outline) else None
                while k < len(paras) and [p.text for p in paras[k:k + len(ends or "")]] != ends:
                    trace.append((paras[k], paras[k].text, "dropped"))
                    k += 1
            continue
        if not out or held:
            raise ValueError(f"{book.title}: text outside a section, or a heading out of "
                             f"place: {paras[k].text[:80]!r} (next heading {printed!r})")
        text = _text(paras[k].text)
        out[-1].add(paras[k], text)
        trace.append((paras[k], text, "text"))
        k += 1
    if i != len(outline) or held:
        raise ValueError(f"{book.title}: outline entry {i} of {len(outline)} not found: "
                         f"{outline[i]['paras'] if i < len(outline) else held!r}")
    if empty := [s.key for s in out if len(s.heads) == len(s.paragraphs)]:
        raise ValueError(f"{book.title}: sections with no text: {empty}")
    return out


def source_key(book: Book) -> str:
    return f"theologians/{book.scan}/{book.slug}"


def build_document(book: Book, data: dict | None = None,
                   outline: list[dict] | None = None) -> Document:
    data = data if data is not None else read_book(book)
    did = resolve_document_id(SOURCE, source_key(book), (SOURCE, book.slug))
    passages: list[Passage] = []
    for section in sections(book, data, outline):
        chapter_key = make_anchor(book.slug, *section.key.split("/"))
        heads = {clean_text(section.paragraphs[j]): lv for j, lv in section.heads.items()}
        kept = set(section.heads)
        for j, text in enumerate(section.paragraphs[:-1]):
            if book.epigraph and j - 1 in kept and re.match(book.epigraph, text):
                kept.add(j)
        pieces = _pieces(section.paragraphs, frozenset(kept),
                         re.compile(book.whole) if book.whole else None)
        label = clip_label(section.label)
        anchors = piece_anchors(chapter_key, pieces)
        for n, (anchor, (first, body)) in enumerate(zip(anchors, pieces), 1):
            content = "\n\n".join(clean_text(q) for q in body.split("\n\n"))
            marks = [mark(a, b, level=heads[content[a:b]])
                     for a, b in paragraphs(content) if content[a:b] in heads]
            passage = Passage(
                content=content,
                reference=piece_reference(f"{book.title}, {section.short}",
                                          None, None, n, len(pieces)),
                anchor=anchor, chapter_key=chapter_key, chapter_label=label,
                position=len(passages), unit_label=None,
                metadata=with_headings({"pages": section.pages}, marks),
                note=dict(book.section_notes).get(section.key))
            passages.append(label_passage(
                passage, section.scans[first] or data["metadata"]["scan_id"]))
    return Document(
        id=did, collection=SOURCE, title=book.title, author=book.author, year=book.year,
        metadata={"source": book.source, "source_key": source_key(book),
                  # The scan lies in `sources/theologians/`, beside this source key's folder.
                  "source_file": f"../theologians/{book.scan}/",
                  "url": f"https://archive.org/details/{book.scan}",
                  "genre": book.genre, "anchor_scheme": ANCHOR_SCHEME},
        passages=passages, translation=book.translation,
        date_display=book.date_display, notes=book.notes)


def reader_view(data: dict, passage_id: str) -> list[tuple[str, str]]:
    """A checked passage as the build sets it, for the check page (1.2f)."""
    view: list[tuple[str, str]] = []
    for book in (b for b in BOOKS if data["work"] in (b.work, *b.parts)):
        key, read = passage_id, data
        if book.parts:
            key, read = f"{data['work']}/{passage_id}", read_book(book, {data["work"]: data})
        trace: list[tuple[_Para, str, str]] = []
        sections(book, read, trace=trace)
        view = [(clean_text(text), role) for para, text, role in trace if para.from_passage(key)]
        if any(role != "dropped" for _, role in view):   # else it is the volume's other book's
            break
    return view


def build_documents() -> list[Document]:
    return [build_document(b) for b in BOOKS]
