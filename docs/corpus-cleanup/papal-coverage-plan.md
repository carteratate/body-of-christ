# Papal documents: a coverage plan

Proposal, 28 November 2026; revised 29 November 2026 after Carter agreed it (section 6). Phase 1
(51 papal documents and *In Spiritu Sancto*) is built on `feat/papal-sweep-1` (December 2026)
and not yet published; the later phases are not built. It answers a reader's report that three sources they cited are missing from Papal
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
  million words), **44 are legislation**, which goes in Church law, **1 is a council text** and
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
  English: about 19 million words, more than the whole corpus today. Whether any come in is
  deferred to a later decision (section 2); size is not a constraint on it (section 6).
- **A correction to the Denzinger research.** 5.0 counted 18 Denzinger documents of Leo XIII to
  Pius XI as "whole English on vatican.va". Today 13 are; 5 are not (*Apostolicae Curae*, *Testem
  Benevolentiae*, *Studiorum Ducem*, *Infinita Dei Misericordia*, *Divini Cultus*). Those fall back
  to Deferrari's extracts under the decided rows for now; older printings of all five were found
  (section 3).
- **Other places hold English vatican.va lacks.** *The Catholic Mind* (scanned 1915–1961 on the
  Internet Archive), Benziger's 1903 Leo XIII collection, other Catholic periodicals, the Pontifical
  Academies' sites, UNESCO and the UN hold English for nearly every papal text vatican.va has only
  in Latin or Italian, *Exsul Familia* and the UNESCO address included. About a dozen were printed
  before 1931 (section 3).
- **Plan:** a first sweep of 51 papal documents (all 13 Denzinger documents with English, *Summi
  Pontificatus*, the *Credo of the People of God*, and the documents the citation test finds most),
  with Vatican II's closing brief *In Spiritu Sancto*, the council's closing messages and the
  Catholic–Orthodox declaration of 1965 added to Councils; then the other 170 teaching
  documents; then the legislation in Church law; then the texts vatican.va lacks in English, from
  old printings, one OCR work each. Two checks stop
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
| Legislation | 40 + Mitis Iudex | 194,000 | Church law (settled) |
| Papal liturgical acts (*Missale Romanum*, *Sacram Unctionem Infirmorum*, *Sacram Liturgiam*, *Mysterii Paschalis*) | 4 | 6,000 | Church law (settled) |
| Council text (Paul VI's brief closing Vatican II, *In Spiritu Sancto*) | 1 | 450 | Councils, as Vatican II's seventeenth document (phase 1) |
| Administrative acts | 62 | 53,000 | Out (settled) |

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
| No English on vatican.va, original before 1931 | 5 of Denzinger's documents (above), 5 Pius XI encyclicals (*Studiorum Ducem*, *Ecclesiam Dei*, *Rerum Orientalium*, *Quinquagesimo ante Anno*, *Ad Salutem*), Leo XIII's apostolic letters | Rule E: not added unless a public-domain English printing is found (pre-1931, or "Public domain by non-renewal"). Denzinger's five also have Deferrari's extracts ("Fuller texts over Deferrari's extracts (5.0)"). Printings found for all of these (section 3). |
| No English on vatican.va, original 1931 or later | *Exsul Familia*, *Sacramentum Ordinis*, *Veterum Sapientia*, *Lux Veritatis*, *Orientales Ecclesias* and others in the held list (section 5); printings found for most (section 3) | Rule E: held. A translation needs permission or a non-renewal search; added to the permission round. |

### Legislation for Church law

Today Church law holds the 1983 Code and *Universi Dominici Gregis* with its history (5.4). These
44 make or change universal law. "History" means rule F applies: the superseded text is stored
unsearchable, linked to what replaced it, as 5.4 did for UDG's 1996 text.

| Pope | Year | Document | Note |
|---|---|---|---|
| Pius XII | 1947 | *Provida Mater Ecclesia* (secular institutes) | |
| Pius XII | 1948 | *Primo Feliciter* (secular institutes) | |
| Paul VI | 1964 | *Sacram Liturgiam* | liturgical |
| Paul VI | 1965 | *Apostolica Sollicitudo* (Synod of Bishops) | history: replaced by *Episcopalis Communio* (2018) |
| Paul VI | 1966 | *Ecclesiae Sanctae* (norms for the council's decrees) | history: its norms held by way of experiment until the 1983 Code |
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
| John Paul II | 1997 | *Stella Maris* | |
| John Paul II | 1998 | *Ad Tuendam Fidem* (adds canons) | |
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

### Not in English on vatican.va

Rule E keeps these out until a cleared English exists. The ones worth chasing (section 3 says where English was found):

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

What stands out:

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

### The options

**Deferred (Carter, 29 November 2026):** whether speeches and similar texts come in, and how many,
is decided later. No number is set. The options, for that decision:

| | A. Leave them out | B. A curated list | C. A full sweep |
|---|---|---|---|
| What comes in | Nothing | A named list, its size and rule to be set when Carter decides. Candidates the research found: the UN and other international addresses, Regensburg (2006), the Bundestag (2011), Westminster Hall (2010), the Collège des Bernardins (2008), the World Day of Peace messages, John Paul II's teaching letters, and speeches the citation test finds cited more than once | All 16,400 texts with English on vatican.va |
| Size | – | Set by the list | About 19 million words, about 85,000–90,000 passages, more than the whole corpus today |
| What a reader gets | "Where did John Paul II say that at the UN?" stays unanswered | The texts on the list are findable and openable | Everything with English, but searches about teaching would surface audiences and greetings unless filtered |

Whichever is chosen, the UNESCO address waits for an English text with a basis (section 3), and the
citation test keeps reporting cited speeches so the decision has evidence when it is made.

### If they come in: where they go and how they show

A proposal for when the decision is made, not a decision now.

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
cards are unchanged. The About page's "What's in TheoCorpus" section would say what the speeches are.

## 3. Beyond vatican.va: other places that hold papal texts

Asked by Carter on 29 November 2026. Two read-only searches: the Internet Archive (its full-text
search API, and grepping the OCR text of open items), and other websites (curl, site APIs and web
search). Nothing was downloaded into the repo. This section records where texts are and when and by
whom they were printed; whether each may be used is settled per text by the existing routes
(section 1, "Rights routes"), with any analysis kept private.

### What it changes

- **vatican.va's lists are complete; its English is not.** Wikipedia's per-pope encyclical lists
  match vatican.va's (Leo XIII to Pius XII). What other places add is English for documents
  vatican.va has only in Latin or Italian, and a few documents vatican.va does not list at all (Pius
  X's *Notre Charge Apostolique*, 1910; Pius XII's motu proprio *Sacram Communionem*, 1957).
- **Old printings fill most of the no-English gaps before 1931.** *The Catholic Mind* (America
  Press), whose issues from 1915 to 1961 are scanned with open text on the Internet Archive, printed
  the encyclicals vatican.va lacks in English, often naming the translation ("Translated for the
  N.C.W.C. News Service by …", "Reprinted from the London *Tablet*"). With *The Great Encyclical
  Letters of Pope Leo XIII* (Benziger, 1903) it covers all five Denzinger documents section 1 found
  without English, and all five Pius XI encyclicals of section 1, in printings before 1931.
- **Printings after 1930 exist for almost everything else**, including the reader's *Exsul Familia*
  (only its norms before 1962, and in full only in Tessarolo's 1962 book) and the UNESCO address
  (the *UNESCO Courier* of June 1980 prints it in English). Those need a non-renewal search or
  permission, as today's rows say.
- **Holy See bodies other than vatican.va publish official English.** The Pontifical Academy of
  Social Sciences has the only English of *Socialium Scientiarum* (cited three times in the citation
  test); the Pontifical Academy of Sciences publishes *Papal Addresses to the Pontifical Academy of
  Sciences 1917–2002* (about 85 addresses, with a named translator for Pius XI's). The LEV row speaks
  of texts taken from vatican.va, so whether it reaches these sites is a question for the LEV rights
  office (the LEV question, section 6).
- **The big websites are one source chain.** papalencyclicals.net, EWTN's library and
  CatholicCulture.org share texts from CRNET, which papalencyclicals.net says were mostly scanned
  from Carlen's *The Papal Encyclicals 1740–1981*, and they rarely name a translator. They are good
  pointers (they hold English for about 40 papal texts vatican.va has none for) but each text must be
  traced to a printing first, as the row "Older papal translations: trace first" already requires.

### The texts with no English on vatican.va, and where English was found

"Printed" is the earliest printing found; "checked" means the text was confirmed in the scan's OCR,
"snippet" that only a search snippet of a borrow-only book was seen, "index" that only a periodical
index entry was.

| Text | Year | Earliest English found | Printed | Evidence |
|---|---|---|---|---|
| Leo XIII, *Apostolicae Curae* | 1896 | *Great Encyclical Letters of Pope Leo XIII* (Benziger), p. 392 | 1903 | checked |
| Leo XIII, *Testem Benevolentiae* | 1899 | the same, p. 441 (also on Wikisource from it) | 1903 | checked |
| Pius XI, *Studiorum Ducem* | 1923 | *Catholic Mind*, 22 Aug 1923; also Ryan, *The Encyclicals of Pius XI* (Herder) | 1923, 1927 | checked |
| Pius XI, *Ecclesiam Dei* | 1923 | *Catholic Mind*, 22 Dec 1923; Ryan 1927; Bell, *Documents on Christian Unity* (OUP) | 1923 | checked |
| Pius XI, *Infinita Dei Misericordia* | 1924 | *Catholic Mind*, 8 Jul 1924, from the *Tablet* | 1924 | checked |
| Pius XI, *Rerum Orientalium* | 1928 | *Catholic Mind*, 22 Nov 1928, from the *Tablet* | 1928 | checked |
| Pius XI, *Divini Cultus* | 1928 | *Catholic Mind*, 22 May 1929, from the Dublin *Irish Catholic* | 1929 | checked |
| Pius XI, *Quinquagesimo ante Anno* | 1929 | *Catholic Mind*, 8 Mar 1930, NCWC News Service translation | 1930 | checked |
| Pius XI, *Ad Salutem* | 1930 | *Catholic Mind*, 8 Sep 1930; NCWC pamphlet 1930 | 1930 | checked |
| Pius XI, *Lux Veritatis* | 1931 | *Catholic Mind*, 8 Feb 1932; NCWC pamphlet | 1932 | checked |
| Pius XII, *Un'ora grave* (peace appeal) | 1939 | British Blue Book (Cmd. 6106, 1939); Rankin, *The Pope Speaks* (Harcourt, 1940); NCWC, *Principles for Peace* (1943) | 1939 | checked |
| Pius XII, Christmas message | 1942 | *Catholic Mind*, Jan 1943; NCWC pamphlet 1942 | 1942 | checked |
| Pius XII, *Sacramentum Ordinis* | 1947 | *Australasian Catholic Record*, Jul 1948 | 1948 | checked |
| Pius XII, address to Catholic physicians | 1949 | *Catholic Mind*, Apr 1950 | 1950 | checked |
| Pius XII, address to midwives | 1951 | *Catholic Mind*, Jan 1952 | 1952 | checked |
| Pius XII, *Exsul Familia* | 1952 | Its norms (Title II) only: *Australasian Catholic Record*, Jan 1953. In full: Tessarolo, *The Church's Magna Charta for Migrants* (1962), also as a PDF from the Australian bishops' migrant office. A 1956 note says no approved English yet existed | 1953 (part), 1962 | checked (1953), snippet (1962) |
| Pius XII, *Orientales Ecclesias* | 1952 | *Catholic Mind*, Apr 1953 | 1953 | checked |
| Pius XII, *Christus Dominus* | 1953 | *Catholic Mind*, Mar 1953 | 1953 | checked |
| John XXIII, *Veterum Sapientia* | 1962 | *American Ecclesiastical Review*, Apr 1962; *Canon Law Digest* vol. 5 (1963) | 1962 | index, snippet |
| John XXIII, *Gaudet Mater Ecclesia* (opening of Vatican II) | 1962 | *Star of the East*, Aug 1963; also a recent translation by Joseph Komonchak | 1963 | checked |
| John Paul II, address to UNESCO | 1980 | *UNESCO Courier*, Jun 1980, pp. 9–16; *L'Osservatore Romano* English, 23 Jun 1980; St Paul Editions 1980 | 1980 | checked (Courier) |
| John Paul II, *Socialium Scientiarum* | 1994 | The Pontifical Academy of Social Sciences' own site (pass.va) | – | checked |
| Pius XII, address to the Pontifical Academy of Sciences (30 Nov 1941) | 1941 | The Academy's *Papal Addresses … 1917–2002* (2003) and its site | 2003 | checked |
| Paul VI, *Petrum et Paulum* | 1967 | Not found; probably *The Pope Speaks* vol. 12, whose 1962+ issues are not scanned | – | – |
| Paul VI, *Divinae Consortium Naturae* (Confirmation; cited by the Catechism) | 1971 | Not searched yet | – | – |

### Sources, ranked by use

| Source | What it holds | Open text? | Use |
|---|---|---|---|
| *The Catholic Mind* (Internet Archive, `pub_catholic-mind`) | English of most papal documents, 1915–1961, 24 issues a year to 1942; each issue's first page names the document and the translation's source | Yes (`sim_catholic-mind_*` OCR text) | The main source for 1915–1961 gaps; pre-1931 issues for the public-domain route |
| *Great Encyclical Letters of Pope Leo XIII* (Benziger, 1903) | Leo XIII's major letters, including two vatican.va lacks in English | Yes (`greatencyclicall00cathuoft`) | Leo XIII gaps; a second text to check vatican.va's Leo XIII English against |
| *American Ecclesiastical Review* (1889–1961), *Australasian Catholic Record* (1941–61, its "Official Documents" section), *American Catholic Quarterly Review* (1876–1924) | English of constitutions and decrees *The Catholic Mind* skipped (*Sacramentum Ordinis*) | Yes | Constitutions and legal texts |
| Pontifical Academies of Sciences and of Social Sciences (pas.va, pass.va) | Official English of papal addresses to them, 1917–2020s, and *Socialium Scientiarum* | Yes | Holy See English vatican.va lacks; the LEV question, section 6 |
| UNESCO's library (unesdoc) and UN verbatim records (docs.un.org) | Official English of the addresses to those bodies (UNESCO 1980; the UN 1965, 1979, 1995, which vatican.va also has) | Yes | The UNESCO address; a check on the UN texts |
| *The Pope Speaks* (1954–61 scanned), NCWC pamphlets, Ryan (1927), Rankin (1940), *Principles for Peace* (1943), the Solesmes *Papal Teachings* volumes, *Canon Law Digest* | English of encyclicals and addresses | Some open, many borrow-only | Pius XI and Pius XII; addresses if speeches come in |
| Dicastery for Promoting Christian Unity, *Information Service* (1967–2024, PDFs) | English of papal ecumenical addresses | Yes | Only if speeches come in |
| papalencyclicals.net, EWTN library, CatholicCulture.org, New Advent | Wide coverage, one inherited source chain, translators rarely named | Yes | Pointers only; trace each text to a printing |
| Holy See Press Office bulletin, Vatican News, Zenit | Recent texts; every Francis and Leo XIV item sampled was also on vatican.va in English | Yes | Little gain |
| Carlen, *Guide to the Encyclicals* (1939) and *Dictionary of Papal Pronouncements* (1958) | Catalogues of where each document's English was printed | Borrow-only | Finding printings; a reference for the completeness check |
| *Acta Apostolicae Sedis* (1909–) and *Acta Sanctae Sedis* (1865–1908), as PDFs on vatican.va | Every official act, in its original language | Yes | The full list of acts for the completeness check, beyond vatican.va's per-pope pages |

HathiTrust refuses curl but has full-view copies of some of these (*Principles for Peace*, the 1939
Blue Book). Project Gutenberg holds nothing useful here.

### A second pass (29 November 2026)

A second search, recorded in `docs/research/2026-11-29-corpus-expansion-sweep.md` section 1, found
digitised Catholic newspapers (the Catholic News Archive's *Catholic Telegraph*, *Northwestern
Chronicle* and *Monitor*, and Chronicling America's *Morning Star*) that printed papal letters in
English within weeks. Five of the Pius IX letters held under ADR 0001 (*Ubi Nos*, *Beneficia Dei*,
*Saepe Venerabiles Fratres*, *Quartus Supra*, *Omnem Sollicitudinem*) are there in 1871–74
printings, Leo XII's *Quo Graviora* in a 1922 book, and Pius X's *Tra le Sollecitudini* in a 1904
paper. *Divinae Consortium Naturae* and *Petrum et Paulum* turned up in 1967 and 1971 printings.
These join phase 4's list; the held letters would leave ADR 0001's retirement once each passes its
checks.

### How a printing becomes a corpus text

The precedent exists: *Haerent Animo* and *Menti Nostrae* are already in the corpus from Internet
Archive printings. A printed text is a scan, so it goes through the OCR tool and gate (1.2f, D9) one
work at a time, as 5.6c does, not through the vatican.va adapter. Each needs a rights row naming the
printing (its date and publisher), and rule G still removes the periodical's own introductions and
notes.

## 4. Stopping this happening again

### A completeness check against vatican.va's indexes

- **What it is:** a script, `datapipeline/checks/papal_coverage.py`, that reads the index pages
  above per pope and per section (the method of section 1; about 15 minutes, read-only) and writes a
  snapshot, `datapipeline/registry/papal_index_snapshot.json`. A second pass reads the annual
  indexes of the *Acta Apostolicae Sedis* (section 3) for acts the per-pope pages do not list.
- **A decisions file**, `datapipeline/registry/papal_coverage.json`, gives every index entry one
  status: `in-corpus` (with its work ID), `planned` (with its PR or phase), `held` (with the reason:
  no English, printing to trace, awaiting permission), `church-law`, `councils`, or `out` (with the
  reason: administrative, beatification, diocese erection). The 2,500 Latin-only diocese erections
  and beatification letters get their status from rules (section and title pattern), not one by one.
  A `held` entry names the printing section 3 found, if any.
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
- **Reading list:** the Compendium of the Social Doctrine of the Church; the Catechism's footnotes
  (which cite by abbreviation, so the test reads the Catechism's own list of abbreviations);
  Denzinger's entries from 1878 (from 5.0's map); the footnotes of every papal and DDF document in
  the corpus, so the list grows as the corpus does.
- **Output:** a table per run (cited source, kind, citing documents, English on vatican.va, status in
  `papal_coverage.json`), kept as a report in the batch's PR description. A cited document with
  English and no status fails the check; cited speeches are listed as evidence for the deferred
  decision on speeches, and do not fail it.
- **The pilot already ran** (section 1's numbers): 125 papal documents cited, 52 missing. The
  extraction is footnote-pattern matching ("John Paul II, Encyclical Letter *X*, 12: AAS …"), with an
  unresolved list for a human (18 citations in the pilot, mostly spelling variants such as
  "Sollecitudo"). A first pass over the Catechism's footnotes, by full names only, found Paul VI's
  *Credo of the People of God* cited 14 times (now in phase 1) and *Divinae Consortium Naturae*
  (no English on vatican.va; held).

## 5. Phased plan

Sizes use the live Papal documents' average of 211 words a passage. Embeddings are OpenAI
`text-embedding-3-large`, about $0.13 a million tokens. Qdrant grows about 6 KB of vector a
passage, held twice during a publish.

| Phase | What | Documents | Words | Passages | Embeddings | Qdrant per copy |
|---|---|---|---|---|---|---|
| 1 | The first sweep (below): 51 papal documents and three Vatican II closing texts | 54 | 393,000 | 1,560–1,870 | about $0.07 | about 10 MB |
| 2 | The other teaching documents | 170 | 636,000 | 2,600–3,000 | about $0.11 | about 17 MB |
| 3 | Legislation, in Church law | 45 | 200,000 | 1,000–2,000 | about $0.04 | 6–12 MB |
| 4 | Printed English for texts vatican.va lacks (section 3), one OCR work each | about 12 before 1931, more as rights clear | about 80,000 for the twelve | 350–400 | under $0.02 | about 2 MB |

All four add about 5,800 passages (Papal documents grows from 9,076 to about 13,000). Size is not
a constraint (section 6): Qdrant is being scalar-quantized. Speeches are not in these numbers.

**Work per phase.** Phases 1 to 3 use the existing vatican.va path: vendor the pages
(`scripts/vendor_sources.py`, `PAPAL_DOCUMENTS`), one `papal_genres.csv` row each with evidence,
frozen IDs in `works.json`, one `rights_inventory.json` row each on the LEV basis, the coverage
checks, and the excerpt-only reader. The PDF-only *Vultum Dei Quaerere* reuses `ingest/papal_pdf.py`.
Legislation needs the Church law adapter (`ingest/universal_law.py`) extended, and history documents
linked with `superseded_by` as for UDG. Phase 4 uses the OCR path of section 3, and is the slowest
per word.

### Phase 1: the first sweep

Picked for: **reader** (cited by the reader who reported the gap), **Denzinger** (the 13 of 5.0's
fuller texts that have English, and the post-1930 ones vatican.va has in English, which the row
"Denzinger entries issued after 1930" says come in whole), **cited** (the citation test, the
Catechism included), and **standard** (a reference work on its subject that the test's reading list
happens not to cite). Approved by Carter on 29 November 2026 with the plan; the *Credo* was added the
same day, when the Catechism's footnotes were read.

**Built (3 December 2026; build only, not published).** The 51 papal documents and *In Spiritu
Sancto*, 52 documents and 2,294 passages, registered by
`datapipeline/scripts/papal_coverage_registry.py`. As built:

- The 39 encyclicals are vendored under `sources/encyclicals/`, the other 12 under
  `sources/papal-documents/`, each with its `papal_genres.csv` row citing its evidence (the page's
  heading, or, for *Fidei Donum* and *Slavorum Apostoli*, whose headings name no genre, vatican.va's
  filing under Encyclicals); the two jubilee bulls are `apostolic-letter`, form `bull`, as
  Peregrinantes and Quod Hoc Ineunte are.
  The *Credo*'s title is "Solemni Hac Liturgia (Credo of the People of God)".
- The parser fixes these pages needed also correct 31 documents already published, which
  republish with them; no existing passage ID or anchor changes. 21 regain the greeting printed
  under a capitals masthead (*Redemptor Hominis*, *Centesimus Annus*, *Veritatis Splendor*, *Fides
  et Ratio*, *Marialis Cultus* and 15 others as a new preamble passage, *Dominum et Vivificantem*
  on its existing one). 10 lose note callers printed after a straight closing quote ("the
  truth'(132)", *Reconciliatio et Paenitentia*; *Humanae Vitae*, *Mysterium Fidei* and others). 2
  have words a caller had joined parted ("Gregory of Nyssa praise", *Aeterni Patris*), and 2 get
  back years printed in parentheses ("the Council of Ephesus (431)", *Redemptoris Mater*), since a
  page with no caller "(N)" under 100 prints none. A bull's address set in capitals ("JOHN PAUL
  BISHOP SERVANT OF THE SERVANTS OF GOD …") is its preamble (*Incarnationis Mysterium*,
  *Misericordiae Vultus*).
- *Miranda Prorsus* and *Paenitemini* number no paragraph (the numbers they print open parts or
  norms), so they build unnumbered and cite by chapter (`UNNUMBERED` in `ingest/papal_common.py`).
- *Indulgentiarum Doctrina*'s twenty norms ("n. 1—" to "n. 20—") are units of their own under a
  "Norms" chapter, cited "Norm 1" to "Norm 20" (`_NORMS_FROM`); its transitional norms and dating
  are its conclusion.
- *In Spiritu Sancto* is the seventeenth Vatican II entry in `VATICAN_II`, with its author from
  `VATICAN_II_AUTHORS` ("Pope Paul VI"); the council's closing messages and the joint declaration
  (section 6) are in their own PR (below).
- Checks changed for pages these documents brought: a sentence ends at a bracketed note caller after
  its stop (`checks/coverage.py`); notes that open "1)" or after a rule of underscores are notes
  (`ingest/papal_common.py`, `checks/source_text.py`); R9 does not read a pope's signature as a
  heading, and R12 allows "Q." before a Summa question number (`health_patterns.json`). Apart
  from the corrections above, every document already in the corpus builds as before.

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
| Paul VI | 1968 | *Solemni Hac Liturgia* (the *Credo of the People of God*) | motu proprio | cited (the Catechism, 14 times) | 3,853 |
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

### Phase 1 also: Vatican II's closing texts, in Councils

*In Spiritu Sancto* (8 December 1965), Paul VI's apostolic brief closing the council, goes into
Councils with the sixteen Vatican II documents (Carter, 29 November 2026), not into Papal documents:

- **Where:** the `VATICAN_II` list in `datapipeline/scripts/vendor_sources.py`, as its seventeenth
  entry, from vatican.va's English page
  (`content/paul-vi/en/apost_letters/documents/hf_p-vi_apl_19651208_in-spiritu-sancto.html`, about
  450 words, four paragraphs), the council's last act (8 December 1965, a day after *Gaudium et
  Spes*). The Library lists it with the other 1965 documents by title, as it lists them all.
- **How it is labelled:** council "Second Vatican Council", year 1965, document type `brief`, but
  author "Pope Paul VI", because the brief is the pope's act closing the council, not a conciliar
  decree. Its manifest entry carries that author, and `build_papal_page` in `ingest/councils.py`
  builds an entry with an author through the papal parser, as the vatican.va papal page it is,
  keeping the council's metadata and the ID and anchors a Vatican II page takes.
  Title "In Spiritu Sancto (closing of the council)". It shares the other Vatican II documents' credit and
  status; its row alone also records the LEV excerpt basis, as the Decision log row "LEV texts from
  vatican.va" asks of every such row.
- **Size:** with the two texts below, three documents and about 4,000 words; they ride with phase
  1's batch, which then stages Councils as well as Papal documents.

Two other texts of the council's last days, with English on vatican.va, come in with it (Carter,
29 November 2026; section 6), as two more Councils documents after the brief:

- **The council's closing messages** (8 December 1965): eight short messages "to rulers", "to men of
  thought and science", "to artists", "to women", "to the workers", "to the poor, the sick and the
  suffering", "to the young" and to the council fathers, read at the closing ceremony in the
  council's name. vatican.va files them under Paul VI's speeches. One document, "Closing messages of
  the council", one section per message, author "Second Vatican Council".
- **The Joint Catholic–Orthodox Declaration** of Paul VI and Patriarch Athenagoras (7 December
  1965), lifting the excommunications of 1054, read in the council's last public session. Author
  "Pope Paul VI and Patriarch Athenagoras I", labelled a joint declaration.
- **Built (5 December 2026; build only, not published)** on `feat/vat2-closing-texts`, their own PR
  after #564: "Closing Messages of the Council" (8 passages, one chapter per message) and "Joint
  Catholic–Orthodox Declaration" (5 passages, §1 to §5), each at 100% coverage. vatican.va prints
  each message as its own page, titled "Address of Pope Paul VI to …"; the document reads all
  eight (`VATICAN_II_PARTS` in `scripts/vendor_sources.py`, `build_parts` in
  `ingest/councils.py`) in the order of the ceremony: Paul VI's address to the council fathers,
  which introduced the messages, first. Each chapter links to its own page, and the coverage check
  measures every page against the document (`metadata.source_files`). The declaration is read
  like the brief, through the papal parser; the editor's lead-in "Following is the text of …" is
  not text. Its issuer is its two authors.
- Not on vatican.va in English: John XXIII's opening address *Gaudet Mater Ecclesia* (11 October
  1962); a 1963 printing exists (section 3). *Lumen Gentium*'s Preliminary Note of Explanation is
  already in the corpus inside *Lumen Gentium*.

### Phase 2: the rest

The other 170 teaching documents in the CSV (phase `2`), split into two PRs by era (Leo XIII to
Pius XI, about 100; Pius XII to Leo XIV, about 70) so each batch stays reviewable. Most are short
encyclicals to one country's bishops (Leo XIII wrote 78 that the corpus lacks), John Paul II's
anniversary letters, and Francis's and Leo XIV's apostolic letters on saints and councils.

**Built: the first PR, Leo XIII to Pius XI (5 December 2026; build only, not published)** on
`feat/papal-sweep-2`, after the closing texts' PR. 96 documents, 1,715 passages, registered by
`scripts/papal_coverage_registry.py` (`PHASE_2_ENCYCLICALS`, `PHASE_2_EXHORTATIONS`) as item
`papal-coverage-2`, each from vatican.va's English on the LEV basis:

- 65 of Leo XIII, 10 of Pius X, 10 of Benedict XV and 11 of Pius XI: 95 encyclicals under
  `sources/encyclicals/`, and Benedict XV's apostolic exhortation to the peoples at war
  (*Allorché fummo chiamati*, 1915) under `sources/apostolic-exhortations/`. Each has its
  `papal_genres.csv` row citing the page heading. *Editae Saepe* is an encyclical by its heading
  (the inventory had a motu proprio); *In Hac Tanta* has no form, since every vatican.va page
  (English, Latin, Italian) calls it an encyclical letter and the bull of that day is *Sedis Huius*.
- What the pages needed: the coverage check ends a sentence at a closing quotation mark after its
  stop; an address that opens an unnumbered page is its preamble (*Quae Ad Nos*), keeping its
  count so no anchor moves; Latin signatures ("BENEDICTUS PP. XV") close the text; *Sacra
  Propediem*'s §2, printed "1.", and *Ad Extremas*' §10, whose number and opening words the page
  lost, are numbered as the run leaves them; *Maximam Gravissimamque*'s address, misprinted "T o",
  is its preamble; *Allorché*'s page note ("*AAS 7 (1915) …") is not text, and its address in
  capitals ("TO THE PEOPLES NOW AT WAR AND TO THEIR RULERS") is its preamble, taking no number. Slugs fold accents.
- Published documents corrected with them: *Ubicumque et Semper* regains its closing signature
  ("BENEDICTUS PP. XVI"); and the address an older capitals masthead carries ("ENCYCLICAL OF POPE
  PIUS XI ON … TO OUR VENERABLE BRETHREN, THE PATRIARCHS, …") is the preamble, as printed, in 7
  published encyclicals (*Quas Primas*, *Casti Connubii*, *Quadragesimo Anno*, *Mit Brennender
  Sorge*, *Divini Redemptoris*, *Mystici Corporis Christi*, *Mediator Dei*) and 18 of phase 1's,
  besides the new pages. No published anchor or ID moves.
- vatican.va's pages of 37 of the 96 lost the space at line ends ("thedeparture",
  "OurPontificate"): `papal_spaces.json` lists 861 joins, each read by hand, Latin, names and
  archaic forms ("taketh", "seest") left as printed.
- A heading printed after the greeting and before an unprinted §1 opens that section (*Grande
  Munus*, *Custodi di Quella Fede*), where the page has further sections.
- Rule E flags seven runs in four documents, all quotations or titles, kept as printed (Carter,
  5 December 2026; Decision log "Quotations in the second papal sweep").

**Built: the second PR, Pius XII to Leo XIV (5 December 2026; build only, not published)** on
`feat/papal-sweep-3`, after the first. 72 documents, 2,231 passages, registered as item
`papal-coverage-2b` (`PHASE_2B_*` in `scripts/papal_coverage_registry.py`), from vatican.va's
English on the LEV basis:

- 35 encyclicals (Pius XII, John XXIII, Paul VI); Pius XII's two exhortations to the cinema world
  (*The Ideal Film*); and 36 apostolic letters, constitutions and motu proprios of Paul VI to Leo
  XIV, among them *Fidei Depositum* and *Laetamur Magnopere*, which the Catechism document does not
  print. Where vatican.va's listing gives only a description, the title names the letter
  ("Apostolic Letter for the Fourth Centenary of the Union of Brest").
- Not here: *Operosam Diem* (1996), whose English address serves the Italian text; and *Vultum Dei
  Quaerere* (2016), whose English is only a PDF whose text layer loses its small capitals' letters
  (its headings), which follows in its own PR, as *Amoris Laetitia* did.
- **Built: *Vultum Dei Quaerere*, its own PR (6 December 2026; build only, not published)** on
  `feat/papal-vdq`, stacked on *Ecclesiae Sanctae*'s PR: 1 document and 53 passages in Papal
  documents, item `papal-coverage-2c`, with the LEV rights row. The plan files it here, not in
  Church law: section 1's legislation table does not list it.
  - **The reading:** `ingest/papal_pdf.py` reads vatican.va's PDF of the Vatican Press booklet,
    with its own `Layout`.
  - **Its headings:** the text layer loses letters of the seven set in small capitals ("teem, rai e
    and thank gi ing for con ecrated life"). They are restored as the page images print them
    (`Layout.restored`, each required to occur once), with the "God" of No. 1's small-capital
    opening.
  - **Its paragraphs:** an "Art. N" or "§ N." line opens a paragraph (`Layout.opens`).
  - **Its articles:** its 37 numbered paragraphs are followed by "Conclusion and Regulations" in
    14 articles, read as the laws' articles are (`papal_common.WITH_ARTICLES`). The sentence
    leading into them ("I decree and establish the following.") opens their chapter with its
    heading. Its dating line joins Art. 14, as a papal document's joins its last unit.
  - **Source links:** a PDF holds no page text to place a fragment in, so its links stay plain
    (all 53 recorded in `source_link_misses.json`).
  - **The PDF reader's fixes, and *Amoris Laetitia*:** a body line ending in a broken word that
    the text layer runs into the note below it is its own line again (`_another_line`), and a
    line running on past a broken word is measured by its first and last printed lines
    (`first_baseline`; `Layout.short` for this booklet's tight right margin). These repair
    *Amoris Laetitia*, already published, in exactly three places, which republish with this
    PR's batch: Nos. 54 and 157 regain a printed line, and No. 150 loses a note's text that
    had leaked in. No other document changes.
  - **Coverage:** the source checks do not read a PDF. `tests/test_papal_pdf.py` checks that every
    paragraph of the reading reaches a passage, word for word.
- What the pages needed: inline markup around a whole letter's paragraphs is a container
  (*Laetamur Magnopere*); a sentence set in capitals is text, in the parser and the coverage
  check; a capitals masthead is a heading at any length, and on an unnumbered page is no text,
  its intitulation the preamble; a dating line dates ("From Rome to Bethlehem" is a heading,
  "From Castel Gandolfo, …" a dating line); "To my …" is an address; a page numbering from 2 whose
  address is in its masthead has its first paragraph as §1; on a page that numbers no paragraph,
  a rule followed by "(1)" starts the notes; *Drawing New Maps of Hope*'s masthead lines, in
  ordinary case, are no text; an address in capitals under an unnumbered page's masthead is its
  preamble, taking no number (the letter on Duns Scotus, and phase 2's *Allorché fummo chiamati*,
  which regains its address with it); an address too short to stand alone opens §1 (*Dilecti
  Amici*'s "Dear Friends,"); a bull's address in capitals under its intitulation, and "My dear
  brothers in the Episcopate,", are preambles (*Spes Non Confundit*, *A Concilio
  Constantinopolitano I*); "Rome, Saint John Lateran, …" dates, with the pope's name under it
  (*Totum Amoris Est*, *Sublimitas et Miseria Hominis*); a spaced caller "( 6 )" and the site's
  credits under the signature are no text (*Aeterna Dei Sapientia*). *The Ideal Film* (two
  addresses, its topics numbered "1. -" inside each) is read as a page that numbers no
  paragraph, each address its chapter; the letter for the Year of Consecrated Life, whose three
  divisions each number from 1, cites "I, §1" to "III, §5". No published document changes.
- *Sacerdotii Nostri Primordia* prints no "26.": its §26 runs on inside §25 after "(26)", read as a
  caller, so the build numbers §25 then §27, as the page does.
- Rule E flags ten runs in six documents, all titles and quotations, kept as printed (Carter,
  5 December 2026; Decision log "Quotations in the third papal sweep").

### Phase 3: legislation in Church law

The 45 texts of section 1's table (44 rows, *Mitis Iudex* sharing one), in Church law (Carter, 29
November 2026), with Paul VI's four liturgical acts. Replaced texts are stored as history.

**Built (5 December 2026; build only, not published)** on `feat/papal-law`, after phase 2b. 44
documents, 1,737 passages, registered as item `papal-coverage-3` (`scripts/papal_coverage_registry.py`
reads `ingest/papal_law.py`'s manifest), each from vatican.va's English on the LEV basis, its rights
row a papal document's:

- The pages are vendored in `sources/papal-law/` (`LEGISLATION` in `scripts/vendor_sources.py`), a
  directory that is no collection's, as `sources/theologians/` is; the documents are Church law's,
  built after *Universi Dominici Gregis* (`publication.SOURCE_BUILDS["church-law"]`). Section 1's
  table names 45 texts: all but *Ecclesiae Sanctae* (1966) are here. Its three sets of norms, for four of the council's
  decrees, each number from 1 again, so it follows in its own PR (built below).
- Each page is read by the papal parser with `articles` (`papal_common.tokens`): the introduction
  as any papal document's, then one passage per article, cited as the law cites it ("Art. 12",
  "Can. 1671", "Art. V" where the articles are Roman numerals: "V", "V. …", "V . …" or "Art. V -",
  as in *Apostolica Sollicitudo*, *Causas Matrimoniales*, *Stella Maris* and *Provida Mater
  Ecclesia*), under the law's own headings; an article's number set apart in a centred line is
  read (*Quaerit Semper*), and "Article 126 of the Apostolic Constitution …" is a reference. What the pages needed: an article run on inside
  the paragraph before it is split off (*Summorum Pontificum*'s Art. 1 and 3); an article a law
  quotes to amend it ("Art. 1:", *Maiorem Hac Dilectionem*) stays in the amending article; an
  article printing only its number holds its title and text (*Episcopalis Communio*); an article's
  title over the canons it groups is a heading (*Mitis Iudex Dominus Iesus*), but one over its own
  text is the article (*Vos Estis Lux Mundi*); provisions numbered "1)" are cited "No. 1", under
  their parts (*Divinus Perfectionis Magister*); an article's list after its colon stays in it,
  numbered headings and all (*Veritatis Gaudium*'s Norms, Art. 61); a closing ends at the Pope's
  name, so what follows it opens its own chapter (*Mitis Iudex*'s procedural rules), and begins
  after each instrument's last article: what follows that article before its dating line, but
  for what continues it (a "§ 2.", a numbered or lettered item, a quotation, an article it
  amends, the list after its colon, a title-only article's text), is the closing (Carter, 6
  Dec 2026). The check `structure.law_closing` flags a closing holding a numbered paragraph
  or more than 1,500 characters, so a real last article cannot vanish into it. Two cases the
  rule reads as closing text: *Apostolica Sollicitudo*'s last sentence of Art. XII ("Both the
  General Secretary and the Special Secretaries …"), printed as a plain paragraph like the
  formula after it, and the *Mitis* letters' transitional provision after their canons. Known
  limits for laws added later, none printed by these 44, each an xfail test in
  `tests/test_papal_common.py` (`test_limit_*`; Carter, 6 Dec 2026): a title-only article whose
  title ends in a citation ("Art. 3 — Applications (can. 45)"); a bulleted list after an
  article's colon, past its first item; an amended canon printed "Can. 838:" after the last
  article, and a closing clause opening "Article 3 of this letter …"; several double line
  breaks in one paragraph; a list after a colon running into a printed Conclusion; and a
  second instrument's prose after the first's signature. A
  law enacting one canon is read for it (*Magnum Principium*'s Can. 838); a heading continued on
  a line "AND THEIR EQUIVALENTS" is one heading (*Vos Estis Lux Mundi*, 2019); a second series of
  articles is named for its instrument (*Veritatis Gaudium*'s "Norms of Application, Art. 1"); a
  printed index is no text (*Praedicate Evangelium*, *Pastor Bonus*), and the preamble's parts, each
  numbering from 1, are cited "I, §1" and "II, §1"; the notes printed after the Pope's signature
  (*Antiqua Ordinatione*), the translator's note (*Pastor Bonus*) and the line naming the issue of
  *L'Osservatore Romano* are no text. The coverage check reads the same index, notes and note lines
  as no text, and the note-caller rule no longer reads "Art. 12" or "CAN. 838" as a caller.
- History (rule F, D5): *Apostolica Sollicitudo*, *Causas Matrimoniales*, *Sapientia Christiana*,
  *Pastor Bonus*, *Summorum Pontificum* and *Vos Estis Lux Mundi* (2019) point at the law that
  replaced each; *Ecclesia Dei* (its commission suppressed in 2019) and *Sacramentorum Sanctitatis
  Tutela* (2001; its norms revised in 2010 and 2021) have no successor in the corpus. Their passages
  are unsearchable (`papal_law.HISTORY`).
- Church law's coverage is 99.92% (every page at 97.98% or more; *Ad Tuendam Fidem* and *Traditionis
  Custodes* lose only their long titles; *Magnum Principium* the 70 characters of the sentence
  that runs on into its canon). No published document changes.
- Rule E flags six runs in six documents, kept as printed (Carter, 5 December 2026; Decision log
  "Foreign text in the popes' laws"): five quotations and titles, and *Authenticum Charismatis*'
  canon 579, printed only in Latin, the law the letter enacts.

**Built: *Ecclesiae Sanctae*, its own PR (6 December 2026; build only, not published)** on
`feat/papal-law-es`, stacked on phase 4's second PR. Paul VI's motu proprio of 1966 implementing
four of the council's decrees: 1 document and 115 passages in Church law, registered as item
`papal-coverage-3b` with a rights row on the LEV vatican.va basis, as the other laws have.

- **History (rule F):** the letter gives its norms "by way of experiment, that is until the new
  Code of Canon Law is promulgated", so since 1983 they are history. Every passage is unsearchable,
  with a note and no successor, as *Ecclesia Dei*'s is (`papal_law.HISTORY`).

- **Its structure:** the letter, then three sets of norms. Set I covers *Christus Dominus* and
  *Presbyterorum Ordinis* (1–43), set II *Perfectae Caritatis* (1–44, in two Parts), and set III
  *Ad Gentes* (1–24). Each set numbers from 1, so the norms are cited "I, §1" to "III, §24".
  This is the reading by division that *the Year of Consecrated Life*'s letter already uses
  (`papal_common._PARTED`), not the articles mode. It needed three generalisations:
  - **No greeting:** the letter has none, so after its masthead its paragraphs, dating line and
    signature are one preface. Before, the dating line was lost.
  - **What counts as a set:** a heading "II. …" in capitals opens a set only where its norms
    number from 1 again. Set II's subsections, such as "III. Mortification (NOS. 5 AND 12 OF THE
    DECREE …)", stay its chapters.
  - **Prefaces:** a set's introduction of several paragraphs is one preface.
- **Its headings:** a heading in bold capitals followed by the bracketed decree it implements,
  not in bold ("THE POWER OF DIOCESAN BISHOPS (No. 8 of The Decree Christus Dominus)"), is a
  heading and a chapter, its citation's case notwithstanding (`_bold_head_cited`,
  `_shouting_head`). The note-caller rule R12 reads "NO. 16" in capitals as a reference.
- **No other document changes:** every papal, Church law, councils and Roman Curia passage's
  label and text is unchanged by these rules.
- **Coverage:** 99.63%. The four decree titles in its masthead are not text.
- **Source links:** 4 of its 115 passages share a fragment with another and keep the plain URL.

### Phase 4: printed English for texts vatican.va lacks

From section 3's table, the twelve whose English was printed before 1931 first: *Apostolicae
Curae*, *Testem Benevolentiae*, *Studiorum Ducem*, *Ecclesiam Dei*, *Infinita Dei Misericordia*,
*Rerum Orientalium*, *Divini Cultus*, *Quinquagesimo ante Anno*, *Ad Salutem*, and any Leo XIII
apostolic letters the 1903 *Great Encyclical Letters* prints that vatican.va lacks in English (to
count). For the five Denzinger documents among them, the whole printed text replaces Deferrari's
extracts under the row "Fuller texts over Deferrari's extracts (5.0)". The printings after 1930 wait
for the non-renewal searches or permission (settled, section 6).

**Built: the first PR, Benziger's Leo XIII (6 December 2026; build only, not published)** on
`feat/papal-printings-1`. *The Great Encyclical Letters of Pope Leo XIII* (New York: Benziger,
1903; Internet Archive `greatencyclicall00cathuoft`) prints 30 texts. 20 have English on
vatican.va. Of the 10 that have none, the 8 letters come in here: 8 documents and 199 passages in
Papal documents, registered as item `papal-coverage-4`. Neither *Apostolicae Curae* nor *Testem
Benevolentiae* had a Deferrari extract to replace.

| Document | Year | Kind (vatican.va) | The book's title, pages | Passages |
|---|---|---|---|---|
| *Praeclara Gratulationis Publicae* | 1894 | apostolic letter | The Reunion of Christendom, pp. 303–319 | 43 |
| *Amantissimae Voluntatis* | 1895 | apostolic letter | To the English People, pp. 336–349 | 20 |
| *Apostolicae Curae* | 1896 | apostolic letter, issued as a bull | Anglican Orders, pp. 392–406 | 21 |
| *Testem Benevolentiae* | 1899 | letter | True and False Americanism in Religion, pp. 441–453 | 16 |
| *Au Milieu des Consolations* | 1900 | letter | The Religious Congregations in France, I, pp. 495–504 | 25 |
| *En Tout Temps* | 1901 | letter | The same, II, pp. 504–512 | 16 |
| *Vigesimo Quinto Anno* | 1902 | apostolic letter | Review of His Pontificate, pp. 554–580 | 45 |
| *Vigilantiae Studiique* | 1902 | apostolic letter, issued as a brief | The Holy Scriptures; The Biblical Commission, pp. 537–543 | 13 |

- **How they are built:** each letter is one OCR work, `ocr/works/benziger-1903-<letter>.json`. Each
  went through four steps:
  - the clean-up;
  - Sonnet correction ($0.97 for all eight);
  - an Opus proofread of every passage against the page images (177 fixes, `*.fixes.json`);
  - Carter's sampled check: 45 passages (6, 5, 5, 5, 5, 5, 9 and 5), all matching, approved in chat
    on 6 Dec 2026. Every work's gate passes.

  The frozen text is built as a printed-only document from `ingest/papal_printings.json`, as *Inter
  Cunctas* is. The printing numbers no paragraphs, so the units are its paragraphs in order
  (`numbered: false`). *Amantissimae Voluntatis*' closing prayer and its two heading lines make one
  unit.
- **Left out:** the book's own titles, the dates it prints under them, and its footnotes. Also the two subheads it sets in
  *Au Milieu des Consolations*, "Origin and Object" and "Services to Civil Society": the French
  original on vatican.va has neither (rule G). The book also omits each letter's address and dating
  line. Each document's notes name what its printing omits, as an extract's do.
- **The printing's misprints stay** as printed: "fevor" (*Apostolicae Curae*, p. 405), "rather too
  be wished for" (*Praeclara*, p. 319), "devasted" (*Amantissimae*, p. 338), "unforseen" (*En Tout
  Temps*, p. 509).
- **Rights:** each row is `pd-us-pre-1931` and names the printing (copyright 1903). The credit line
  is "Translation from The Great Encyclical Letters of Pope Leo XIII (Benziger, 1903)".
- **Not in this PR:** the book's two other texts without vatican.va English (Carter, 6 Dec 2026).
  - *Officiorum ac Munerum* (1897), the law of the Index, which the 1917 Code replaced, goes into
    Church law as history (rule F) in a later PR, from this book's printing (pp. 407–421). Church
    law cannot build from a scan yet, so that PR adds the path.
  - *Quae Mari Sinico* (1902) stays out: it reorders the Church in the Philippines, mostly by
    erecting dioceses, so it is an administrative act ("out: administrative", section 6).

**Built: the second PR, *Officiorum ac Munerum* in Church law (6 December 2026; build only, not
published)** on `feat/papal-law-printing`, stacked on the first. Leo XIII's constitution on the
prohibition and censorship of books (1897), from the same book, pp. 407–421: 1 document and 53
passages in Church law, registered as item `papal-coverage-4b`.

- **History (rule F):** the 1917 Code of Canon Law replaced its General Decrees. Every passage is
  unsearchable, with a note but no successor, since the corpus holds no 1917 Code
  (`papal_law.HISTORY`).
- **The text:** one OCR work, `ocr/works/benziger-1903-officiorum-ac-munerum.json`. Correction
  cost $0.12, and an Opus proofread made 39 fixes, 19 of them joining headings the clean-up had
  split. Carter's sampled check: 5 passages, all matching (7 December 2026); the gate passes.
- **How Church law builds from a scan:** `papal_law.printed` lists the laws read from a printing,
  each with its units in `ingest/papal_printings.json` under `papal-law/<slug>`. Since no
  manifest lists them, its title, author, year and genre are there too. `papal_law.build_document`
  builds one through `papal_printings.build_printed` into Church law. Two unit kinds were added
  for it:
  - `closing`: the constitution's clauses after decree 49, cited "Conclusion", as phase 3's laws'
    are;
  - `"+"` continuing a preface or a closing, so the ten paragraphs of the introduction are one
    unit.
- **As built:**
  - the introduction (3 passages);
  - the General Decrees 1 to 49, cited §1 to §49, each under its chapter: Article I's ten and
    Article II's five. Each chapter is labelled as printed, its division word in title case
    ("Chapter III. Of Vernacular Versions of Holy Scripture."; `_SHOUTED_DIVISION`, which changes
    no other document's label);
  - the closing, which Benziger prints after the decrees.
- **Notes:** like the letters', its notes name the opening and dating line the printing omits.
- **Rights:** `pd-us-pre-1931` on the printing, its row filed under Church law.

### Held for the permission round

Add to the round Carter already plans for Carlen's translations and Tanner's council gaps (ADR
0001, Decision log "Council gaps: permission"), unless a non-renewal search clears a printing first:

| Text | Year | English found (section 3) | What is needed |
|---|---|---|---|
| Pius XII, *Exsul Familia Nazarethana* | 1952 | Norms only, 1953; whole text, Tessarolo 1962 | Permission for the 1962 translation, or a search of the 1953 printing for the norms only (the reader's source) |
| Pius XII, *Sacramentum Ordinis* | 1947 | *Australasian Catholic Record*, 1948 | A non-renewal search or permission (a Denzinger entry) |
| John XXIII, *Veterum Sapientia* | 1962 | *American Ecclesiastical Review*, 1962 | The same |
| Pius XII, *Christus Dominus* | 1953 | *Catholic Mind*, 1953 | The same |
| Pius XI, *Lux Veritatis* | 1931 | *Catholic Mind*, 1932 | The same |
| Pius XII, *Orientales Ecclesias* | 1952 | *Catholic Mind*, 1953 | The same |
| Paul VI, *Divinae Consortium Naturae* | 1971 | Not searched yet | Find a printing first |
| John Paul II, *Socialium Scientiarum* | 1994 | The Pontifical Academy of Social Sciences' site | The LEV question (the LEV question, section 6) |
| John Paul II, address to UNESCO | 1980 | *UNESCO Courier*, Jun 1980; *L'Osservatore Romano* English | Only if speeches come in: UNESCO's permission for the Courier text, or the LEV question for *L'Osservatore Romano*'s |
| Pius XII, *Un'ora grave* (1939), Christmas message (1942), addresses to physicians (1949) and midwives (1951) | | Printings of 1939–1952 (section 3) | Only if speeches come in |
| Pius XII's and Paul VI's exhortations listed in section 1 | | Not searched | Lower priority |

### Fit with the publish queue

Batch 5 is publishing now; batch 6 is #530–#533. The proposal:

- **Batch 7: phase 1** (Papal documents, and Councils for *In Spiritu Sancto*). One addition PR, then
  the batch's lock PR; the council's closing messages and the joint declaration follow in their own
  PR, in the same batch if ready. It also carries the first runs of both checks, so the coverage file starts
  with phase 1's documents marked `in-corpus` and everything else `planned`, `held` or `out`.
- **Batches 8 and 9: phase 2**, one era each.
- **Phase 3** goes in a later batch with Church law, after the adapter work.
- **Phase 4** one OCR work at a time, in whichever batch each is ready for, as 5.6c's works go.

Each addition PR is built and reviewed in its own thread, like 5.6b's. None needs a new schema.

## 6. Decisions

### Settled (Carter, 29 November 2026)

Carter agreed the plan on 29 November 2026, with two changes: no number is set for speeches, and the
Vatican II closing brief goes into Councils.

- **Papal legislation goes in Church law**, current text searchable and replaced texts as history,
  with Paul VI's four liturgical acts; *Apostolos Suos*, *Indulgentiarum Doctrina* and *Paenitemini*
  stay in Papal documents.
- **The 62 administrative acts stay out**, recorded as "out: administrative" in the coverage file.
- **The first sweep is the list in section 5**, with the *Credo of the People of God* added after the
  Catechism's footnotes were read.
- **The permission round** takes the held texts in section 5, and the LEV rights office is asked
  whether TheoCorpus may use the English *L'Osservatore Romano* printed for papal texts vatican.va
  has only in other languages.
- **The five Denzinger documents without English on vatican.va** use Deferrari's extracts for now,
  the decided fallback. Section 3 found an older printing of each; they come in by phase 4 (settled below).
- **Size is not a constraint.** The aim is as much as possible; Qdrant is scalar-quantized (about
  four times the vectors per GB), and limits are met when reached. Phase 2 follows phase 1 without a
  capacity check.
- **The checks** run before every papal publish, and the completeness check also monthly.
- **The council's closing texts** go into Councils beside *In Spiritu Sancto*: the eight closing
  messages of 8 December 1965, and the Joint Catholic–Orthodox Declaration of 7 December 1965,
  labelled as a joint declaration of Paul VI and Patriarch Athenagoras (Carter, 29 November 2026).
- **Printed English from old periodicals and books comes in**, the printings before 1931 first, one
  OCR work each (phase 4; Carter, 29 November 2026).
- **The LEV letter also asks** whether the vatican.va basis covers the Pontifical Academies' and
  dicasteries' own sites (Carter, 29 November 2026).
- **Printings after 1930 get non-renewal searches first**, recorded in each rights row as the row
  "Public domain by non-renewal" requires; permission is asked only where a search does not clear
  one (Carter, 29 November 2026).

### Open

1. **Speeches and similar texts** (deferred by Carter). Whether they come in at all, and if so how
   many and by what rule; the options are in section 2. No recommendation is made until Carter takes
   it up; the citation test keeps collecting the evidence.
2. **Where speeches would go**, if they come in: as new kinds inside Papal documents ("Address",
   "Homily", "Message") with "not a teaching document" in the opened card, or a new collection.
   Section 2's proposal is inside Papal documents. Decided with 1.
