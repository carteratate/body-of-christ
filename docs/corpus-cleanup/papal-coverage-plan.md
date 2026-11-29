# Papal documents: a coverage plan

Proposal, 28 November 2026. Nothing here has been built, vendored or published, and no lock entry
was added. It answers a reader's report that three sources they cited are missing from Papal
documents: Pius XII's *Exsul Familia Nazarethana* (1952), Pius XII's *Summi Pontificatus* (1939)
and John Paul II's address to UNESCO (2 June 1980).

The full inventory behind it is `papal-coverage-inventory.csv` in this folder: one row for every
document with English on vatican.va that the corpus lacks, with its proposed genre, collection,
phase, size, English URL and rights route.

Rights routes below only name existing Decision log rows. Rights analysis stays private, as the
plan's "Current state" requires.

## Summary

- **The collection is a hand-picked list, and it shows.** From Leo XIII to Leo XIV the live corpus
  holds 91 papal documents. vatican.va publishes English for **328 more** in the five kinds we
  already include (encyclical, apostolic exhortation, apostolic constitution, motu proprio,
  apostolic letter) and the jubilee bulls. **221 of them are teaching documents** (about 1.0
  million words), **44 are legislation** that may belong in Church law, **1 is a council text** and
  **62 are administrative** acts (Vatican City finance, statutes, appointments, beatifications) that
  should stay out.
- **The gap is worst before John Paul II.** Leo XIII has 7 of his 85 English encyclicals in the
  corpus, Pius XI 5 of 25, Pius XII 4 of 40, Benedict XV none of 10. John Paul II's encyclicals and
  exhortations are nearly complete; Francis's motu proprios and everyone's apostolic letters are not.
- **Of the three missing sources, only one can come in on today's rules.** *Summi Pontificatus* has
  English on vatican.va. *Exsul Familia* has only Latin there. The UNESCO address has German,
  Spanish, French, Italian and Portuguese, **but no English**, so it is blocked by rule E whatever is
  decided about speeches.
- **A citation test finds the same gap from the other side.** The papal documents cited in the
  Compendium of the Social Doctrine, *Dignitas Infinita* and the footnotes of the 68 live papal
  documents since 1960 name 125 distinct papal documents. **52 of them (42%) are not in the
  corpus**, 40 of those with English on vatican.va. The most cited is *Octogesima Adveniens*
  (Paul VI, 1971), cited by 9 of those documents.
- **Speeches are a different order of size.** vatican.va lists about 31,800 speeches, homilies,
  messages, audiences, letters and Angelus addresses from Leo XIII to Leo XIV, 16,400 of them in
  English: about 19 million words, more than the whole corpus today. A full sweep does not fit the
  free Qdrant cluster. The recommendation is a curated list of about 120.
- **A correction to the Denzinger research.** 5.0 counted 18 Denzinger documents of Leo XIII to
  Pius XI as "whole English on vatican.va". Today 13 are; 5 are not (*Apostolicae Curae*, *Testem
  Benevolentiae*, *Studiorum Ducem*, *Infinita Dei Misericordia*, *Divini Cultus*). Those fall back
  to Deferrari's extracts under the decided rows, unless an older public-domain English is found.
- **Plan:** a first sweep of 50 documents (all 13 Denzinger documents with English, *Summi
  Pontificatus*, and the documents the citation test finds most), then the other 171 teaching
  documents, then the legislation if Church law takes it, then the curated speeches. Two checks stop
  it happening again: a completeness check against vatican.va's indexes, and the citation test,
  both run before every papal publish.

## 1. What's missing in the kinds we already include

### Method

- **vatican.va's own indexes, read-only.** For each pope from Leo XIII to Leo XIV, the index pages
  `https://www.vatican.va/content/<pope>/<lang>/<section>.index.html` and every year and month page
  under them, for `encyclicals`, `apost_exhortations`, `apost_constitutions`, `motu_proprio`,
  `apost_letters`, `bulls` and `briefs`, in English, Italian and Latin (the English index leaves out
  some Latin-only documents). 3,707 English, 3,779 Italian and 3,633 Latin index entries, merged by
  pope, date and title into 2,923 documents. Each entry records which languages vatican.va offers.
- **Every English candidate was fetched once** to confirm the page holds English text and to count
  its words (page text, footnotes included). Of the 329 English index entries (one document is listed twice, as *Firmissimam Constantiam* and *Nos es muy conocida*), 326 hold English text; *Vultum Dei Quaerere* offers
  English only as a PDF, as *Amoris Laetitia* did; two Francis beatification letters are empty pages.
- **The live corpus, read-only.** `documents` for `papal`, `church-law` and `roman-curia`, read
  through `datapipeline/.venv` in a `READ ONLY` transaction. 126 live papal documents (91 of them
  1878 or later) and 52 retired (the Carlen-only documents of ADR 0001, all before 1878). Matched to
  the index by vatican.va file name, then by title and year.
- **Not covered:** popes before Leo XIII (the 1.3d sweep's ground), and vatican.va's `letters`,
  `speeches` and similar sections, which section 2 sizes separately.

### Counts, Leo XIII to Leo XIV

Each cell is **in corpus / English on vatican.va but missing / no English on vatican.va**. The last
column is mostly diocese erections and beatification letters in Latin, which rule E and their
content both keep out.

| Pope | Encyclicals | Exhortations | Constitutions | Motu proprios | Apostolic letters | Bulls |
|---|---|---|---|---|---|---|
| Leo XIII | 7 / 78 / 0 | – | 0 / 0 / 8 | 0 / 0 / 10 | 0 / 0 / 29 | 0 / 0 / 1 |
| Pius X | 1 / 15 / 0 | 1 / 0 / 0 | 0 / 0 / 10 | 0 / 0 / 36 | 0 / 0 / 52 | – |
| Benedict XV | 0 / 10 / 0 | 0 / 1 / 2 | – | 0 / 0 / 11 | 1 / 1 / 21 | 0 / 1 / 2 |
| Pius XI | 5 / 20 / 8 | – | 0 / 0 / 10 | 0 / 0 / 13 | 0 / 0 / 62 | 0 / 0 / 1 |
| Pius XII | 4 / 36 / 1 | 1 / 1 / 6 | 1 / 1 / 40 | 0 / 1 / 10 | 0 / 0 / 40 | – |
| John XXIII | 2 / 6 / 0 | 0 / 0 / 3 | 0 / 0 / 38 | 0 / 1 / 13 | 0 / 0 / 85 | – |
| Paul VI | 3 / 2 / 0 | 5 / 0 / 7 | 1 / 5 / 216 | 0 / 7 / 26 | 0 / 7 / 260 | – |
| John Paul I | – | – | – | – | 0 / 0 / 2 | – |
| John Paul II | 13 / 1 / 0 | 12 / 0 / 1 | 3 / 6 / 421 | 0 / 11 / 16 | 8 / 20 / 776 | 0 / 1 / 1 |
| Benedict XVI | 3 / 0 / 0 | 4 / 0 / 0 | 0 / 1 / 109 | 2 / 8 / 1 | 1 / 10 / 33 | – |
| Francis | 4 / 0 / 0 | 7 / 0 / 0 | 0 / 5 / 36 | 0 / 47 / 16 | 2 / 18 / 37 | 0 / 2 / 0 |
| Leo XIV | 1 / 0 / 0 | 1 / 0 / 0 | 0 / 0 / 7 | 0 / 2 / 7 | 0 / 4 / 0 | – |

vatican.va files some documents under two sections (a Francis motu proprio under both
`motu_proprio` and `apost_letters`); each is counted once, under its first section. Cells were
counted before the hand classification below, so they include the administrative acts.

### What the 328 are

| Kind | Documents | Words (approx.) | Proposed place |
|---|---|---|---|
| Teaching documents | 221 | 1,024,000 | Papal documents |
| Legislation | 40 + Mitis Iudex | 194,000 | Church law (decision 3) |
| Papal liturgical acts (*Missale Romanum*, *Sacram Unctionem Infirmorum*, *Sacram Liturgiam*, *Mysterii Paschalis*) | 4 | 6,000 | Church law or Papal documents (decision 3) |
| Council text (Paul VI's concluding decree of Vatican II, *In Spiritu Sancto*) | 1 | 450 | Councils, with Vatican II |
| Administrative acts | 62 | 53,000 | Out (decision 4) |

Words are page text, so passages will be a little fewer than the words suggest. Three teaching
documents touch other collections and are flagged in the CSV: *Fidei Depositum* and *Laetamur
Magnopere* promulgate the Catechism and its Latin edition, and Benedict XVI's motu proprio approving
the Compendium is its front matter; each needs a check that the Catechism collection does not hold
it already.

**Genres.** Each row's proposed genre is vatican.va's section, except that anything titled "motu
proprio" is `motu-proprio` and the two Francis jubilee bulls and *Incarnationis Mysterium* are
`apostolic-letter` with form `bull`. Every one still needs its `papal_genres.csv` row with evidence
(1.3b) before it is vendored; the CSV's genre is the starting point, not that evidence.

### Rights routes

Every route is an existing Decision log row; nothing new is proposed.

| Situation | Documents | Route |
|---|---|---|
| English on vatican.va | all 328 in the CSV | "LEV texts from vatican.va": excerpt-only with links to the passage on vatican.va until each passes its coverage checks, then the full reader. |
| No English on vatican.va, original before 1931 | 5 of Denzinger's documents (above), 5 Pius XI encyclicals (*Studiorum Ducem*, *Ecclesiam Dei*, *Rerum Orientalium*, *Quinquagesimo ante Anno*, *Ad Salutem*), Leo XIII's apostolic letters | Rule E: not added unless a public-domain English printing is found (pre-1931, or "Public domain by non-renewal"). Denzinger's five also have Deferrari's extracts ("Fuller texts over Deferrari's extracts (5.0)"). Lead to check: *The Great Encyclical Letters of Pope Leo XIII* (Benziger, 1903). |
| No English on vatican.va, original 1931 or later | *Exsul Familia*, *Sacramentum Ordinis*, *Veterum Sapientia*, *Lux Veritatis*, *Orientales Ecclesias* and others in the held list (section 4) | Rule E: held. A translation needs permission or a non-renewal search; added to the permission round. |

### Legislation that may belong in Church law

Today Church law holds the 1983 Code and *Universi Dominici Gregis* with its history (5.4). These
44 make or change universal law. "History" means rule F applies: the superseded text is stored
unsearchable, linked to what replaced it, as 5.4 did for UDG's 1996 text.

| Pope | Year | Document | Note |
|---|---|---|---|
| Pius XII | 1947 | *Provida Mater Ecclesia* (secular institutes) | |
| Pius XII | 1948 | *Primo Feliciter* (secular institutes) | |
| Paul VI | 1964 | *Sacram Liturgiam* | liturgical |
| Paul VI | 1965 | *Apostolica Sollicitudo* (Synod of Bishops) | history: replaced by *Episcopalis Communio* (2018) |
| Paul VI | 1966 | *Ecclesiae Sanctae* (norms for the council's decrees) | |
| Paul VI | 1967 | *Sacrum Diaconatus Ordinem* | |
| Paul VI | 1969 | *Missale Romanum* | liturgical |
| Paul VI | 1969 | *Mysterii Paschalis* (calendar) | liturgical |
| Paul VI | 1970 | *Matrimonia Mixta* | |
| Paul VI | 1971 | *Causas Matrimoniales* | history: replaced by *Mitis Iudex* (2015) |
| Paul VI | 1972 | *Sacram Unctionem Infirmorum* | liturgical |
| John Paul II | 1979 | *Sapientia Christiana* | history: replaced by *Veritatis Gaudium* (2017) |
| John Paul II | 1983 | *Divinus Perfectionis Magister* (causes of saints) | |
| John Paul II | 1988 | *Pastor Bonus* | history: replaced by *Praedicate Evangelium* (2022) |
| John Paul II | 1988 | *Ecclesia Dei* | history: abrogated |
| John Paul II | 1990 | *Ex Corde Ecclesiae* | teaching with general norms |
| John Paul II | 1998 | *Ad Tuendam Fidem* (adds canons) | |
| John Paul II | 1999 | *Stella Maris* | |
| John Paul II | 2001 | *Sacramentorum Sanctitatis Tutela* | history: its norms were revised in 2010 and 2021 |
| John Paul II | 2002 | *Misericordia Dei* | |
| Benedict XVI | 2007 | *Summorum Pontificum* | history: abrogated by *Traditionis Custodes* (2021) |
| Benedict XVI | 2008 | *Antiqua Ordinatione* (Apostolic Signatura) | |
| Benedict XVI | 2009 | *Anglicanorum Coetibus* | |
| Benedict XVI | 2009 | *Omnium in Mentem* (amends canons) | |
| Benedict XVI | 2011 | *Quaerit Semper* | |
| Benedict XVI | 2012 | *Intima Ecclesiae Natura* | |
| Francis | 2015 | *Mitis Iudex Dominus Iesus* and *Mitis et Misericors Iesus* | marriage nullity, Latin and Eastern codes |
| Francis | 2016 | *As a Loving Mother* | |
| Francis | 2017 | *Veritatis Gaudium* | |
| Francis | 2017 | *Magnum Principium* (amends can. 838) | |
| Francis | 2017 | *Maiorem Hac Dilectionem* | |
| Francis | 2018 | *Episcopalis Communio* | |
| Francis | 2018 | *Learn to Take Your Leave* | |
| Francis | 2019 | *Communis Vita* | |
| Francis | 2019 | *Vos Estis Lux Mundi* | history: replaced by the 2023 text |
| Francis | 2020 | *Authenticum Charismatis* (amends can. 579) | |
| Francis | 2021 | *Spiritus Domini* (amends can. 230) | |
| Francis | 2021 | *Antiquum Ministerium* | |
| Francis | 2021 | *Traditionis Custodes* | |
| Francis | 2021 | *Pascite Gregem Dei* (reforms Book VI) | |
| Francis | 2022 | *Praedicate Evangelium* | |
| Francis | 2022 | *Competentias Quasdam Decernere* | |
| Francis | 2022 | *Ad Charisma Tuendum* | |
| Francis | 2023 | *Vos Estis Lux Mundi* (definitive) | |

Kept in Papal documents although they carry norms: *Apostolos Suos*, *Indulgentiarum Doctrina* and
*Paenitemini*, whose doctrinal part is what readers cite.

### Not in English anywhere on vatican.va

Rule E keeps these out until a cleared English exists. The ones worth chasing:

- **Encyclicals:** Pius XI's *Studiorum Ducem* (1923), *Ecclesiam Dei* (1923), *Rerum Orientalium*
  (1928), *Quinquagesimo ante Anno* (1929), *Ad Salutem* (1930) and *Lux Veritatis* (1931); Pius
  XII's *Orientales Ecclesias* (1952).
- **Exhortations:** Pius XII's *Asperis Commoti* (1939), *In Auspicando* (1948), *Conflictatio
  Bonorum* (1949) and *Sollemnibus Documentis* (1949); John XXIII's *Sacrae Laudis* (1962); Paul VI's
  *Petrum et Paulum* (1967), *Recurrens Mensis October* (1969), *Quinque iam Anni* (1970), *Nobis in
  Animo* (1974) and *Paterna cum Benevolentia* (1974).
- **Constitutions and motu proprios:** *Exsul Familia* (1952), *Sacramentum Ordinis* (1947), Pius
  XII's *Christus Dominus* (1953, the Eucharistic fast), *Veterum Sapientia* (1962), John Paul II's
  *Socialium Scientiarum* (1994; cited three times in the citation test) and *Sacri Canones* (1990,
  the Eastern code; 5.8).

## 2. Speeches, homilies, messages and the like

### How much there is

From vatican.va's index pages for every pope from Leo XIII to Leo XIV (English index, every year
and month page). Each cell is **with English / all**.

| Pope | Speeches | Homilies | Messages | Audiences | Letters | Angelus |
|---|---|---|---|---|---|---|
| Leo XIII to Pius XI | 0 / 102 | 0 / 6 | – | – | 1 / 408 | – |
| Pius XII | 160 / 462 | 0 / 1 | 1 / 8 | 0 / 43 | 14 / 20 | – |
| John XXIII | 17 / 87 | 0 / 47 | 4 / 43 | 0 / 17 | 1 / 114 | 0 / 7 |
| Paul VI | 685 / 2,543 | 27 / 403 | 66 / 131 | 0 / 703 | 45 / 374 | 0 / 788 |
| John Paul I | 8 / 9 | 2 / 2 | 1 / 3 | 4 / 4 | 2 / 4 | 4 / 5 |
| John Paul II | 4,153 / 9,345 | 739 / 2,260 | 493 / 728 | 438 / 1,175 | 333 / 1,039 | 549 / 1,471 |
| Benedict XVI | 1,479 / 1,481 | 350 / 350 | 188 / 199 | 347 / 347 | 148 / 276 | 455 / 455 |
| Francis | 2,176 / 2,400 | 550 / 581 | 737 / 844 | 526 / 526 | 173 / 351 | 688 / 689 |
| Leo XIV | 427 / 457 | 118 / 125 | 119 / 126 | 72 / 72 | 22 / 45 | 86 / 86 |
| **Total** | **9,105 / 16,886** | **1,786 / 3,775** | **1,609 / 2,082** | **1,387 / 2,887** | **739 / 2,631** | **1,782 / 3,501** |

**16,400 with English of 31,800.** A sample of 80 English pages averaged 1,150 words (speeches
1,300, homilies 1,400, messages 700, Angelus 570), so the English is about 19 million words.

What stands out for a curated list:

- **Much of the most-cited pre-1978 material has no English on vatican.va.** Pius XII's 1939 peace
  appeal *Un'ora grave*, his Christmas message of 1942 and his 1949 address to Catholic physicians
  (a Denzinger entry) are Italian, French or Spanish only; his Christmas message of 1944 has English.
  John Paul II's UNESCO address has none.
- **The Theology of the Body has English for 52 of its 257 audiences (1979–84).** A partial cycle
  would mislead, so it is not proposed.
- **The `letters` section holds teaching letters** that readers cite like documents: John Paul II's
  *Dominicae Cenae* (1980), Letter to Families *Gratissimam Sane* (1994), Letter to Women (1995),
  Letter to Artists and Letter to the Elderly (1999), and his Holy Thursday letters to priests. All
  have English. They are genre `letter`, which already exists.
- **World Day of Peace messages:** 59 (1968–2026), all with English.

### What the citation test says about them

The same 70 documents cite **639 distinct speeches, messages, homilies, audiences and letters**:
290 addresses, 204 messages, 90 homilies, 29 letters, 26 audiences. The tail is long: **619 are
cited once**. The repeats are the obvious ones: Paul VI at the United Nations (4 October 1965, 4
citing documents), John Paul II at the United Nations (2 October 1979, 4; 5 October 1995, 2), Pius
XII's 1939 peace appeal (3), John Paul II at Puebla (28 January 1979, 2) and at UNESCO (2), Benedict
XVI at the Collège des Bernardins (12 September 2008, 2), Francis to the popular movements (28
October 2014, 2) and his World Day of Peace message for 2015 (2).

So a curated list catches the texts people quote again and again, and only a sweep catches the
tail.

### The three options

| | A. Leave them out | B. A curated list (recommended) | C. A full sweep |
|---|---|---|---|
| What comes in | Nothing | About 120 named texts with English on vatican.va: the UN and other international addresses, Regensburg (2006), the Bundestag (2011), Westminster Hall (2010) and the Collège des Bernardins (2008), the 59 World Day of Peace messages, John Paul II's teaching letters, the closing messages of Vatican II, and every speech the citation test finds cited twice or more | All 16,400 English texts |
| Size | – | About 140,000 words, 600–700 passages | About 19 million words, about 85,000–90,000 passages, more than the whole corpus today |
| Cost | – | Under $0.05 of embeddings; about 4 MB of Qdrant per copy | About $3 of embeddings; about 520 MB of Qdrant per copy. **Does not fit the free cluster** (1 GiB RAM, two copies during a publish) |
| What a reader gets | "Where did John Paul II say that at the UN?" stays unanswered | The famous addresses are findable and openable; obscure ones are not | Everything with English, but searches about teaching would surface audiences and greetings unless filtered |
| The UNESCO address | Missing | Still missing: no English on vatican.va (permission round) | Still missing, for the same reason |

**Recommendation: B**, with the list written down before any vendoring (inclusion: cited twice or
more by the citation test, or named in the list Carter approves), and a rule that it grows only
through the citation test. C can be reconsidered only after the Qdrant plan changes.

### Where they go and how they show

**Papal documents, with new genres**, not a new collection:

- New genres in `registry/genres.py` and a `corpus_genres` row each: `address`, `homily`,
  `message` (World Day messages and radio messages), and `general-audience` if any are taken.
  Letters use the existing `letter`. A migration adds the rows; nothing else in the schema changes.
- The genre filter (5.1a) already narrows Papal documents by kind, so a reader can leave addresses
  out, and the listwise reranker already receives each passage's genre.
- A new collection would be a tenth checkbox and would take its own guaranteed slot in every search
  that includes it (5.1c), pushing an address into results beside the encyclical that says the same
  thing better. Inside Papal documents an address competes with the encyclicals for the same seats
  and wins only when it is the better passage.

**On the card**, following the rule that the collapsed header stays author and reference only:

```
Collapsed:   Pope John Paul II · Address to the United Nations General Assembly, 2 Oct 1979, 7
Opened:      Address · not a teaching document
             [passage text]
             Pope John Paul II, Address to the 34th General Assembly of the United Nations,
             New York, 2 October 1979
```

The kind label ("Address", "Homily", "Message") goes where the genre label goes today, in the opened
card and the reader overview, with the short note "not a teaching document" beside it. Collapsed
cards are unchanged. The About page's "What's in TheoCorpus" section says what the speeches are and
why they are fewer.

## 3. Stopping this happening again

### A completeness check against vatican.va's indexes

- **What it is:** a script, `datapipeline/checks/papal_coverage.py`, that reads the index pages
  above per pope and per section (the method of section 1; about 15 minutes, read-only) and writes a
  snapshot, `datapipeline/registry/papal_index_snapshot.json`.
- **A decisions file**, `datapipeline/registry/papal_coverage.json`, gives every index entry one
  status: `in-corpus` (with its work ID), `planned` (with its PR or phase), `held` (with the reason:
  no English, awaiting permission, post-1930 original), `church-law`, `councils`, or `out` (with the
  reason: administrative, beatification, diocese erection). The 2,500 Latin-only diocese erections
  and beatification letters get their status from rules (section and title pattern), not one by one.
- **The check fails when an index entry has no status**, or when a status points at a work ID that
  is not in `works.json`. It runs per pope and per genre, so a report reads "Pius XII, encyclicals:
  40 of 41 decided, 1 new".
- **When:** locally before every papal publish (it is a batch-preparation step) and once a month, so
  Leo XIV's new documents are decided as they appear. CI checks only the file's consistency
  (statuses valid, IDs exist), since vatican.va is not reachable from CI and a network test would
  turn PRs red for reasons outside them.

### A citation test

- **What it is:** `datapipeline/checks/citation_test.py` reads the footnotes of a fixed reading list
  and lists every papal source cited that the corpus lacks, ranked by how many documents cite it.
- **Reading list:** the Compendium of the Social Doctrine of the Church; the Catechism's footnotes;
  Denzinger's entries from 1878 (from 5.0's map); the footnotes of every papal and DDF document in
  the corpus, so the list grows as the corpus does.
- **Output:** a table per run (cited source, kind, citing documents, English on vatican.va, status in
  `papal_coverage.json`), kept as a report in the batch's PR description. A cited document with
  English and no status fails the check; a cited speech is listed for Carter's decision under option
  B.
- **The pilot already ran** (section 1's numbers): 125 papal documents cited, 52 missing. The
  extraction is footnote-pattern matching ("John Paul II, Encyclical Letter *X*, 12: AAS …"), with an
  unresolved list for a human (18 citations in the pilot, mostly spelling variants such as
  "Sollecitudo").

## 4. Phased plan

Sizes use the live Papal documents' average of 211 words a passage. Embeddings are OpenAI
`text-embedding-3-large`, about $0.13 a million tokens. Qdrant grows about 6 KB of vector a
passage, held twice during a publish.

| Phase | What | Documents | Words | Passages | Embeddings | Qdrant per copy |
|---|---|---|---|---|---|---|
| 1 | Top 50 (below) | 50 | 385,000 | 1,500–1,800 | about $0.07 | about 10 MB |
| 2 | The other teaching documents | 171 | 640,000 | 2,600–3,000 | about $0.11 | about 17 MB |
| 3 | Legislation, if Church law takes it | 44 | 200,000 | 1,000–2,000 | about $0.04 | 6–12 MB |
| 4 | Curated speeches (option B) | about 120 | 140,000 | 600–700 | under $0.05 | about 4 MB |

All four together add about 6,000 passages (Papal documents grows from 9,076 to about 13,500) and
about 35 MB per Qdrant copy, 70 MB at a publish's peak. The cluster holds about 67,000 passages now
(about 400 MB per copy), so this fits, but it adds to the other Phase 5 additions on the same 1 GiB.
Measure after phase 1 and decide before phase 2 (decision 8).

**Work per phase** is the existing papal path: vendor the vatican.va pages (`scripts/vendor_sources.py`,
`PAPAL_DOCUMENTS`), one `papal_genres.csv` row each with evidence, frozen IDs in `works.json`, one
`rights_inventory.json` row each on the LEV basis, the coverage checks, and the excerpt-only reader.
Long vatican.va pages with footnotes are what the adapter already reads; the PDF-only *Vultum Dei
Quaerere* reuses `ingest/papal_pdf.py`. Legislation needs the Church law adapter
(`ingest/universal_law.py`) extended, and history documents linked with `superseded_by` as for UDG.

### Phase 1: the first 50

Picked for: **reader** (cited by the reader who reported the gap), **Denzinger** (the 13 of 5.0's
fuller texts that have English, and the post-1930 ones vatican.va has in English, which the row
"Denzinger entries issued after 1930" says come in whole), **cited** (the citation test), and
**standard** (a reference work on its subject that the test's reading list happens not to cite).

| Pope | Year | Document | Genre | Why | Words |
|---|---|---|---|---|---|
| Leo XIII | 1878 | *Inscrutabili Dei Consilio* | encyclical | standard | 4,484 |
| Leo XIII | 1878 | *Quod Apostolici Muneris* | encyclical | Denzinger, cited | 3,931 |
| Leo XIII | 1880 | *Arcanum Divinae* | encyclical | Denzinger | 9,384 |
| Leo XIII | 1881 | *Diuturnum* | encyclical | Denzinger, cited | 5,582 |
| Leo XIII | 1884 | *Humanum Genus* | encyclical | Denzinger | 8,526 |
| Leo XIII | 1888 | *In Plurimis* | encyclical | cited | 7,155 |
| Leo XIII | 1889 | *Quamquam Pluries* | encyclical | cited | 2,450 |
| Leo XIII | 1890 | *Sapientiae Christianae* | encyclical | Denzinger, cited | 9,801 |
| Leo XIII | 1891 | *Pastoralis Officii* | encyclical | Denzinger | 1,570 |
| Leo XIII | 1891 | *Octobri Mense* | encyclical | Denzinger, cited | 4,525 |
| Leo XIII | 1896 | *Satis Cognitum* | encyclical | Denzinger | 14,787 |
| Leo XIII | 1899 | *Annum Sacrum* | encyclical | cited | 2,587 |
| Leo XIII | 1901 | *Graves de Communi Re* | encyclical | cited | 5,483 |
| Pius X | 1903 | *E Supremi* | encyclical | standard | 4,662 |
| Pius X | 1904 | *Ad Diem Illum Laetissimum* | encyclical | Denzinger | 6,268 |
| Pius X | 1905 | *Acerbo Nimis* | encyclical | standard | 4,757 |
| Pius X | 1906 | *Vehementer Nos* | encyclical | Denzinger | 5,252 |
| Pius X | 1909 | *Communium Rerum* | encyclical | Denzinger | 11,662 |
| Benedict XV | 1914 | *Ad Beatissimi Apostolorum* | encyclical | standard | 6,546 |
| Benedict XV | 1919 | *Maximum Illud* | apostolic letter | standard | 7,344 |
| Benedict XV | 1920 | *Pacem, Dei Munus Pulcherrimum* | encyclical | cited | 3,350 |
| Pius XI | 1922 | *Ubi Arcano Dei Consilio* | encyclical | Denzinger, cited | 11,557 |
| Pius XI | 1926 | *Rerum Ecclesiae* | encyclical | cited | 8,255 |
| Pius XI | 1928 | *Mortalium Animos* | encyclical | standard | 4,683 |
| Pius XI | 1928 | *Miserentissimus Redemptor* | encyclical | cited | 6,055 |
| Pius XI | 1929 | *Divini Illius Magistri* | encyclical | Denzinger | 14,927 |
| Pius XI | 1931 | *Non Abbiamo Bisogno* | encyclical | cited | 10,645 |
| Pius XI | 1935 | *Ad Catholici Sacerdotii* | encyclical | Denzinger, cited | 15,480 |
| Pius XI | 1937 | *Firmissimam Constantiam* | encyclical | Denzinger | 5,060 |
| Pius XII | 1939 | ***Summi Pontificatus*** | encyclical | reader, Denzinger, cited | 12,601 |
| Pius XII | 1939 | *Sertum Laetitiae* | encyclical | cited | 5,246 |
| Pius XII | 1951 | *Evangelii Praecones* | encyclical | cited | 9,589 |
| Pius XII | 1953 | *Fulgens Corona* | encyclical | standard | 5,277 |
| Pius XII | 1954 | *Sacra Virginitas* | encyclical | cited | 11,187 |
| Pius XII | 1954 | *Ad Caeli Reginam* | encyclical | standard | 5,619 |
| Pius XII | 1956 | *Haurietis Aquas* | encyclical | cited | 16,698 |
| Pius XII | 1957 | *Fidei Donum* | encyclical | cited | 7,742 |
| Pius XII | 1957 | *Miranda Prorsus* | encyclical | standard | 13,473 |
| Paul VI | 1963 | *Summi Dei Verbum* | apostolic letter | cited | 6,654 |
| Paul VI | 1966 | *Paenitemini* | apostolic constitution | standard | 4,517 |
| Paul VI | 1966 | *Christi Matri* | encyclical | cited | 1,788 |
| Paul VI | 1967 | *Indulgentiarum Doctrina* | apostolic constitution | cited | 6,452 |
| Paul VI | 1971 | *Octogesima Adveniens* | apostolic letter | cited (9 documents) | 11,423 |
| John Paul II | 1985 | *Slavorum Apostoli* | encyclical | cited | 11,130 |
| John Paul II | 1988 | *Vicesimus Quintus Annus* | apostolic letter | cited | 7,148 |
| John Paul II | 1998 | *Apostolos Suos* | motu proprio | cited | 7,445 |
| John Paul II | 1998 | *Incarnationis Mysterium* | apostolic letter, form bull | cited | 8,011 |
| Francis | 2015 | *Misericordiae Vultus* | apostolic letter, form bull | cited | 9,609 |
| Francis | 2022 | *Desiderio Desideravi* | apostolic letter | standard | 11,469 |
| Leo XIV | 2025 | *In Unitate Fidei* | apostolic letter | standard | 5,014 |

*Slavorum Apostoli* is John Paul II's only encyclical the corpus lacks. Close runners-up for phase 2's
front: *Tametsi Futura*, *Longinqua*, *Il Fermo Proposito*, *Humani Generis Redemptionem*, *Caritate
Christi Compulsi*, *Vigilanti Cura*, *Musicae Sacrae*, *Orientales Omnes Ecclesias* and *Dilecti
Amici*.

### Phase 2: the rest

The other 171 teaching documents in the CSV (phase `2`), split into two PRs by era (Leo XIII to
Pius XI, about 100; Pius XII to Leo XIV, about 70) so each batch stays reviewable. Most are short
encyclicals to one country's bishops (Leo XIII wrote 78 that the corpus lacks), John Paul II's
anniversary letters, and Francis's and Leo XIV's apostolic letters on saints and councils.

### Held for the permission round

Add to the round Carter already plans for Carlen's translations and Tanner's council gaps (ADR
0001, Decision log "Council gaps: permission"):

| Text | Year | What vatican.va has | What is needed |
|---|---|---|---|
| Pius XII, *Exsul Familia Nazarethana* | 1952 | Latin | Permission for an English translation (the reader's source) |
| Pius XII, *Sacramentum Ordinis* | 1947 | Latin | An English to trace, then permission or a non-renewal search (a Denzinger entry) |
| John XXIII, *Veterum Sapientia* | 1962 | Latin, Spanish | The same |
| Pius XII, *Christus Dominus* | 1953 | not in English | The same |
| Pius XI, *Lux Veritatis* | 1931 | Italian, Latin | The same |
| Pius XII, *Orientales Ecclesias* | 1952 | Italian, Latin, Portuguese | The same |
| John Paul II, *Socialium Scientiarum* | 1994 | not in English | The same (cited 3 times) |
| John Paul II, Address to UNESCO | 1980 | German, Spanish, French, Italian, Portuguese | An English text with a basis. One question to the LEV rights office covers it and every other papal text whose English is printed by *L'Osservatore Romano* but not on vatican.va (decision 6) |
| Pius XII, *Un'ora grave* (1939), Christmas message (1942), address to Catholic physicians (1949) | | Italian, French, Spanish | The same; only if option B is chosen |
| Pius XII's exhortations and Paul VI's listed in section 1 | | Italian, Latin | Lower priority; ask only if the round has room |

Pre-1931 texts without English on vatican.va (the five Denzinger documents, five Pius XI
encyclicals) need no permission: a public-domain printing is searched first, and Deferrari's extracts
cover Denzinger's numbers meanwhile.

### Fit with the publish queue

Batch 5 is publishing now; batch 6 is #530–#533. The proposal:

- **Batch 7: phase 1** (Papal documents only). One addition PR, then the batch's lock PR. It also
  carries the first runs of both checks, so the coverage file starts with phase 1's 50 marked
  `in-corpus` and everything else `planned`, `held` or `out`.
- **Batches 8 and 9: phase 2**, one era each.
- **Phase 3** goes in a later batch with Church law, after the adapter work, and only if decision 3
  says Church law.
- **Phase 4** after decision 1, in any batch once its genres' migration is applied.

Each addition PR is built and reviewed in its own thread, like 5.6b's; none needs a new schema
except phase 4's genre rows.

## 5. Decisions for Carter

1. **Speeches and similar texts.** Leave them out (readers can't find the UN addresses or Regensburg);
   a curated list of about 120 (the famous ones and every one cited twice, about 700 passages); or
   everything with English (16,400 texts, more than the corpus today, and too big for the free
   Qdrant cluster). **Recommended: the curated list.**
2. **Where speeches go.** As new kinds inside Papal documents ("Address", "Homily", "Message"), which
   the existing kind filter can leave out, with "not a teaching document" in the opened card; or a
   new collection with its own checkbox and its own guaranteed slot in every search that includes it.
   **Recommended: inside Papal documents**, with the card note as mocked up in section 2.
3. **Papal legislation.** The 44 texts that make or change universal law (*Praedicate Evangelium*,
   *Vos Estis Lux Mundi*, *Mitis Iudex*, *Traditionis Custodes*, *Anglicanorum Coetibus* and the rest)
   either go in Church law, where the current text is searchable and replaced texts are kept as
   history, or in Papal documents beside the encyclicals. **Recommended: Church law**, with Paul VI's
   four liturgical acts there too; *Apostolos Suos*, *Indulgentiarum Doctrina* and *Paenitemini* stay
   in Papal documents for their teaching.
4. **Administrative acts.** The 62 Vatican City laws, statutes, appointments and beatification
   letters stay out, recorded as "out: administrative" so the completeness check stops asking.
   **Recommended: out.**
5. **The first 50.** Approve the list in section 4, or swap any of them for the runners-up.
   **Recommended: approve as listed.**
6. **The permission round.** Add the held texts in section 4, and ask the LEV rights office one
   question: may TheoCorpus use the English that *L'Osservatore Romano* printed for papal texts
   vatican.va has only in other languages (the UNESCO address is one). **Recommended: yes, both.**
7. **Five Denzinger documents without English on vatican.va.** Use Deferrari's extracts for now, as
   the decided fallback, and search for an older public-domain English (Leo XIII's 1903 collected
   encyclicals first). **Recommended: yes.**
8. **Qdrant room.** Phases 1 to 4 add about 70 MB at a publish's peak to a free cluster that already
   holds about 800 MB at that moment, alongside the rest of Phase 5. Measure after phase 1, then
   either keep going on the free cluster or move to a paid plan or quantized vectors before phase 2.
   **Recommended: measure after phase 1, then decide.**
9. **When the checks run.** Before every papal publish and once a month (completeness), and before
   every papal publish (citation test). **Recommended: as stated.**
