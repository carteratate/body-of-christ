# Corpus Sources & Provenance

Status of each collection's source material and its publication to both stores
(`publish.py`; see "Publishing a collection" below).

Rows are sources (`publication.SOURCE_BUILDS`). Since 5.1b.3 the three papal sources
publish together as `papal`, `canon-law` as `church-law`, and `medieval` as
`theologians`, except Boethius, who publishes with `church-fathers` (README, "Source
data").

| Source | Source files | Re-published (both stores) | Notes |
|---|---|---|---|
| **bible** | local `sources/bible/eng-web-c_usfm/` (+ pericope JSON) | ✅ | WEB-C; passage = pericope clamped to chapter |
| **bible** (Douay-Rheims) | local `sources/bible/engDRA_usfm/`, eBible.org's `engDRA` (Challoner's revision, American edition of 1899) | not yet | `ingest/douay_rheims.py`; the misread text mended by `bible_douay_corrections.csv`, each row confirmed against Project Gutenberg eBook 1581 and printed scans; one passage for the verses of each WEB-C passage, linked to it by `metadata.parallel` (`bible_douay_verses.csv` pairs every verse of both); no vectors |
| **catechism** | structure: local `sources/catechism/ccc.json` (nossbigg/catechism-ccc-json, vatican.va's English); words and footnotes: local `sources/catechism/us-edition/ccc-us.json`, the US edition from Catholic Cross Reference's Catechism search, built once by `scripts/fetch_us_catechism.py` (#279), then corrected to the USCCB's current online book by the reviewed table `ingest/catechism_corrections.json` (each entry checked against the page image) | ✅ | three-tier chunking; TOC fragments dropped; US text aligned by paragraph number (`ingest/catechism_us.py`); footnotes in `metadata.footnotes` |
| **catechism** (Compendium) | local `sources/catechism/compendium-ccc.html`, the Compendium of the Catechism's English page on vatican.va (5.5) | not yet | `ingest/catechism_compendium.py`; one passage per question (598) with its answer; the CCC paragraph numbers under each question in `metadata.ccc_references`; the motu proprio, introduction, appendix and texts between sections left out |
| **catechism** (Roman Catechism) | McHugh and Callan's 1923 translation, Internet Archive scan `sources/catechism/catechismofcounc0000jose/` (`_djvu.xml`, page map), read through 1.2f's OCR tool into the tracked `ocr/texts/mchugh-callan-roman-catechism.json`; Fordham's transcription (`sources/catechism/fordham-romancat.html`) only checks it (5.5) | not yet | `ingest/roman_catechism.py`; one passage per translators' section, their headings as labels; notes, introduction and appendices left out |
| **catechism** (Baltimore Catechism No. 3) | Kinkead's edition of 1921, Internet Archive scan `sources/catechism/baltimore-catechism-no.-3-kinkead-1921/` (`_djvu.xml`, page map), read through the OCR tool into the tracked `ocr/texts/kinkead-baltimore-catechism-3.json` (5.6c) | not yet | `ingest/baltimore_catechism.py`; whole questions with their answers, several to a passage, by lesson |
| **catechism** (Catechism of Pius X) | John Hagan's English (1911) of the 1905 Compendium of Christian Doctrine, printed in pieces in *A Compendium of Catechetical Instruction* (1928), Internet Archive scans `sources/catechism/compendiumofcate0001revm_202603/`, `compendiumofcate0002revm_20260323_0047/`, `compendiumofcate0003revm/` and `compendiumofcate0004revm/` (`_djvu.xml`, page map), read through the OCR tool into the tracked `ocr/texts/hagan-pius-x-catechism-1.json` to `-4.json` (5.6c) | not yet | `ingest/pius_x_catechism.py`; whole questions with their answers, several to a passage, by the printed headings; the instructions between them left out |
| **church-fathers** | local `sources/church-fathers/*.xml` (vendored CCEL ANF/NPNF ThML) | ✅ | one document per (father, work) (128); book-structured works (City of God, etc.) flattened to `Book N · Chapter M` |
| **summa** | local `sources/summa/summa.xml` (ThML) | ✅ | one passage per article part; apparatus expanded |
| **encyclicals** | local `sources/encyclicals/*.html` (vendored from papalencyclicals.net / vatican.va) | ✅ | one doc per encyclical (131); one passage per §; section or §-bucket chapters; footnotes stripped |
| **apostolic-exhortations** | local `sources/apostolic-exhortations/*.html` (vendored from vatican.va) | ✅ | one document per exhortation (31); numbered-paragraph passages; Amoris Laetitia read from vatican.va's PDF (`ingest/papal_pdf.py`, 5.4) |
| **papal-documents** | local `sources/papal-documents/*.html` (vendored from vatican.va) | ✅ | one document per papal text (15, with Ubicumque et Semper from 5.4); numbered-paragraph passages |
| **church-law** | local `sources/church-law/`: Universi Dominici Gregis as amended in 2013 (vatican.va HTML), its 1996 original (vatican.va PDF) and Normas Nonnullas (vatican.va HTML), 5.4 | not yet | `ingest/universal_law.py`; one passage per number; the 1996 text and Normas Nonnullas are history, `searchable = false` |
| **canon-law** | local `sources/canon-law/*.html` (vendored from vatican.va) | ✅ | single doc; one passage per canon (1,747); Book by canon-range; Book/Title/Chapter chapters (233) |
| **councils** | local `sources/councils/*.html` (vendored from papalencyclicals.net / vatican.va) | ✅ | one doc per council / Vatican II document (36); canon + §-paragraph passages |
| **medieval** | local `sources/medieval/*.xml` (vendored from ccel.org ThML) | ✅ | one doc per (author, work) (6), and from 5.6b the Appendix of Anselm's file as Gaunilo's In Behalf of the Fool with Anselm's reply (two works); reuses the church-fathers ThML builder |
| **medieval** (5.6b) | local `sources/theologians/*.xml` (CCEL ThML, R6's downloads), one `ingest.theologians.WORKS` entry each | not yet | `ingest/theologians.py`; Teresa's Interior Castle (Stanbrook 1921) and Life with the Relations (Lewis 1904); Francis de Sales's Introduction to the Devout Life (Rivingtons 1876) and Treatise on the Love of God (Mackey, about 1884); Julian of Norwich's Revelations of Divine Love (Warrack 1901); Thérèse's Story of a Soul with her letters, counsels and prayers (Taylor 1912); Ignatius's Spiritual Exercises (Mullan 1914) and Autobiography with da Câmara's preface (O'Conor 1900); Bernard's Letters (Eales 1904); Anselm's Devotions (Webb 1903, without the Proslogion, four pieces credited to Pseudo-Anselm); Henry Suso's Little Book of Eternal Wisdom (Burns Oates & Washbourne, about 1910, with Walter Hilton's Parable of the Pilgrim set before it, each a work) and Life by Himself (Knox 1865); Catherine of Genoa's Life and Doctrine (New York 1907, its Life, Dialogue and Treatise on Purgatory as works); from Project Gutenberg text (`ingest/gutenberg_text.py`), Alphonsus's Glories of Mary (Dunigan 1852, eBook 72411) and Brother Lawrence's Practice of the Presence of God (Revell, about 1895, eBook 13871), Caussade's Abandonment in Ramière's edition (McMahon 1887, eBook 52057), Francis de Sales's Maxims and Counsels (McMahon 1884, eBook 73661), Chesterton's St. Francis of Assisi (1923, eBook 63084) and The Catholic Church and Conversion (1926, eBook 76305), and Catherine of Siena's Letters in Vida Scudder's selection (1905, eBook 7403, her commentary left out); Newman's Apologia pro Vita Sua (Longmans 1890, eBook 22088), Essay on the Development of Christian Doctrine (the 1878 text, eBook 35110), Idea of a University (eBook 24526) and Grammar of Assent (Burns, Oates 1874, eBook 34022); the Cloud of Unknowing (Underhill, 2nd ed. 1922) and Walter Hilton's Scale of Perfection (Cressy's text, 1901 printing) and Treatise Written to a Devout Man (1901); Pascal's Pensées (Trotter, Harvard Classics 1910) and Chesterton's The Everlasting Man (1925); Aquinas's Catena Aurea on Matthew and Mark (Oxford translation, 1842), each quotation attributed to its Father (`ingest/catena.py`, `passage_author`); editors' matter left out per work; the works' printed headings in the text, marked (`metadata.headings`); Newman's Lectures on the History of the Turks, the first work of Historical Sketches I (Longmans 1908, eBook 21859; the rest of the volume unread, `NoteStyle.stop`); Newman's Dream of Gerontius in Egan's edition (Longmans 1903, the 1910 printing, eBook 48927; the poem read as verse, `verse=True`); Tauler's sermons of the Leipzig edition of 1498 in Hutton's The Inner Way (Methuen 1901), the other sermons left out; Ruusbroec's Adornment of the Spiritual Marriage, Sparkling Stone and Book of Supreme Truth (Wynschenk Dom, ed. Underhill, 1916; each a work); Rolle's Fire of Love and Mending of Life (Misyn's English, modernized by Comper 1914) and The Cell of Self-Knowledge (Gardner 1910, six of Pepwell's seven treatises, each a work credited to its writer); Mechthild's Flowing Light of the Godhead in Frances Bevan's selections (Nisbet 1896, eBook 35811; her own chapters left out, the verse read as verse, `verse=2`); Benson's Paradoxes of Catholicism (1913, eBook 16309); Manning's The Grounds of Faith (the ninth edition, after 1875; CCEL ThML); Benson's Lourdes (Herder and Manresa Press 1914, eBook 18729); Gibbons's The Faith of Our Fathers (the ninety-third edition, Murphy 1917, eBook 27435; Chapter V's table in columns read column by column, `columns`); Rickaby's Moral Philosophy (the fourth edition, 1918, eBook 8103); Belloc's Europe and the Faith (1920, eBook 8442; its notes printed inside its paragraphs, `NoteStyle.embedded`); Campion's Ten Reasons in Rickaby's English (eBook 13133; the Latin and the editor's introduction unread, `NoteStyle.begin`); Belloc's The Catholic Church and History (Macmillan 1926, eBook 78085); Jarrett's The Abiding Presence of the Holy Ghost in the Soul (1918, eBook 34855; Leo XIII's encyclical in it left out); Balmes's Protestantism and Catholicity Compared (Hanford and Kershaw's translation as revised for Murphy's Baltimore edition, 1851, eBook 50436; the transcriber's callers left out, `NoteStyle.marks`); Hopkins's Poems in Bridges's edition (Milford 1918, eBook 22403; read as verse after the Early Poems' heading, `verse` naming it); Francis Thompson's Poems (1909 printing, eBook 1469), Sister Songs (1908 printing, eBook 1731) and New Poems (third edition, 1907, eBook 1471), and the eight poems first collected in Selected Poems (1908, eBook 41215), read as verse; Coventry Patmore's The Unknown Eros (third edition, Bell 1890, eBook 13672) and Principle in Art (Bell 1889, eBook 57192); Hopkins's Poems in Bridges's edition (Milford 1918, eBook 22403; read as verse after the Early Poems' heading, `verse` naming it; Nos. 73 and 74, which the transcription lacks, from Wikisource's proofread pages of the 1918 scan, `supplement`); Balmes's Fundamental Philosophy (Henry F. Brownson's translation from the Spanish, Sadlier 1856, eBooks 48149 and 49244, a document a volume; his notes to the Books built as chapters) |
| **medieval** (5.6c) | `sources/theologians/<IA item>/` scans, through the OCR tool's frozen text `ocr/texts/<work>.json` | ✅ | John of the Cross, Lewis 1864: one doc per treatise; the *Ascent of Mount Carmel* (220 passages) |
| **roman-curia** | local `sources/roman-curia/*.html` with `manifest.json` (vendored from vatican.va by `scripts/vendor_sources.py --collection roman-curia`) | 5.3a ✅ | the Dicastery for the Doctrine of the Faith's doctrinal documents, 1966–2026 (60; 5.3a, and 35 more built in Dec 2026, Venite ad me among them), and the worship congregation's Redemptionis Sacramentum and Directory on Popular Piety (5.3b); real paragraph numbers kept, unnumbered text grouped by section; headings marked in the text (#445); endnotes, title blocks and signatures left out; the Professio Fidei commentary page's opening texts left out |

**Vendoring:** web-sourced collections are vendored to `sources/<collection>/`
(gitignored, with a `manifest.json` recording provenance) via
`scripts/vendor_sources.py`; adapters read these local files, not the network.
Re-acquire with `python3 scripts/vendor_sources.py --collection all`.

**Document counts** in the table are what the `publication.py` adapter emits, not the
number of source files — one file can yield several documents (the medieval
`proslogium-monologium-and-cur-deus-homo.xml` produces three). Verified 2026-09-17.
Re-check without touching either store:

```bash
python3 -c "from publication import SOURCE_BUILDS as B; d=B['encyclicals'](); print(len(d))"
```

**Adapters read `manifest.json`, not the directory**, so a vendored file that no
manifest entry references is never published. The exception is church-fathers:
`ingest/church_fathers.build_all()` builds every `*.xml` in `sources/church-fathers/`
except `summa.xml`, whatever its manifest says. Every vendored file, published or not, is
pinned by hash in the tracked `source_lock.json`; its `role` says which files an adapter
reads (`adapter-input`, `adapter-auxiliary`) and which are on disk but unpublished
(`vendored-unregistered`, each with a `note` giving the reason). Check the vendored
files against it with `python3 scripts/source_lock.py --verify`; after a deliberate
change, rewrite it with `--write` (`vendor_sources.py` does this itself for the
collection it vendors). The edition and rights status of each published work are in
`rights_inventory.json`.

Approved downloads that no PR has ingested yet wait in `sources/_incoming/<path>` (locked with role `vendored-unregistered`), where `<path>` is the file's final place under `sources/` (R6's "Vendored as" column). No adapter reads `_incoming/`. The ingesting PR moves the file unchanged to `sources/<path>` and runs `python3 scripts/source_lock.py --write`, which keeps the file's download date and URL because its hash matches the `_incoming/` entry. Carter chose this on 5 Oct 2026 because the church-fathers adapter builds every `*.xml` in its folder, so a file dropped there early would be published ahead of its PR.

## Publishing a collection

Each entry in `publication.py`'s `SOURCE_ADAPTERS` registry (by published collection;
`SOURCE_BUILDS` holds the same by source) returns a `list[Document]`
of clean `Passage`s with anchors, chapter keys, and source-specific cleaning. To check
one without writing anything:

```bash
python3 run_collection.py --collection <name> --dry-run
```

To publish, use `publish.py` (item 2.2w):

1. `stage` builds the collection into the `staging` schema and a new Qdrant collection.
2. `report` compares it with live.
3. `apply` moves it into live in one transaction that never deletes a row, then switches
   the alias `chunks_live`.
4. `cleanup` drops the staging tables once the apply is checked.

`rollback` undoes an applied publish within its window, and is the only rollback path.
Passage IDs come from the passage registry, so a passage keeps its ID when its text is
fixed and its anchor rebuilt, and a removed passage is retired with a tombstone, never
deleted. See README.md, "Publish one collection".

The publish lock (`PUBLISH_LOCK.json`, item 0.4) refuses every live step unless a
reviewed PR has listed the collection, release and step; pass `--release <release>`.
Local rehearsals, with both the database and Qdrant on this machine, are exempt.

Vendored adapters read the local files under `sources/<collection>/`, not the network.
Re-acquire the raw sources with
`python3 scripts/vendor_sources.py --collection all` if they are missing.
