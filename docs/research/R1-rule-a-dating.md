# R1. Rule A dating and Church-act check

Research for corpus-cleanup item R1 (`docs/corpus-cleanup/P0-checks-identity-research.md`, GitHub issue #144), which blocks 3.1, 3.2 (for the Refutation of All Heresies), 5.6a and 5.6b. Done 4 to 5 October 2026. No production store was queried. The corpus figures come from a master build of the `church-fathers`, `medieval` and `summa` adapters against the vendored sources (135 documents); the other seven collections are Scripture or magisterial texts, which rule A does not cover.

Outcomes the plan already decided are recorded here, not re-argued. Anything that would change a Decision log outcome, and every chronology choice Carter must approve, is under "For Carter" at the end.

## Result in brief

- **Plan's rule A rows reproduced exactly.** Origen 932, Tertullian 192, Novatian 79 + 16, Tatian 44, Arnobius 392 and Alexander of Lycopolis 27 passages, 1,682 in all, match the master build. Tertullian's To His Wife and On the Apparel of Women pass on the named chronology.
- **Three findings would remove more, and are left for Carter.** Hippolytus (the Refutation, 377 passages, plus 115 undatable passages in "Extant Works"), Gregory Thaumaturgus's Panegyric to Origen (37) and Lactantius's Phoenix (4). The Catena Aurea's quotations from Origen and from the Opus imperfectum ("Pseudo-Chrys.") also go to Carter.
- **The six open Index questions are answered.** The Pensées were never on the Index; only Voltaire's annotated edition was (1789). The Provincial Letters were prohibited by Holy Office decree of 6 September 1657. Theologia Germanica's Latin translation by Castellio was prohibited in 1621, and the entry is gone from the 1900 Index. Tyrrell was deprived of the sacraments with his case reserved to the Holy See, 22 October 1907. The Tridentine Index prohibited the Praise of Folly and four other Erasmus titles. No reconciliation of Ockham is documented.
- **No new Church act was found against any corpus author or any candidate the plan keeps.**

## Keying of `datapipeline/registry/rule_a_R1.json`

2.1's `work_id` does not exist yet. On 4 Oct 2026 Carter decided that the file is keyed as follows.

- **Corpus works** by the frozen document ID a master build emits (`document_id`). This part is Carter's choice.
- **Container sub-works (proposed by R1, pending Carter: For Carter item 10).** Container documents whose works get different outcomes also have one sub-entry per ThML work div, keyed by `document_id` plus that `div_id` (Treatises Attributed to Cyprian, Hippolytus's Extant Works, Gregory Thaumaturgus's Acknowledged Writings, Fragments of Lactantius). Every div in those four containers, editorial ones included, has an entry with its passage count; the counts sum to each document's total.
- **Planned candidate works** by `{"author", "title"}` (Carter's choice).

Each entry holds exactly 2.1's `rule_a` object. How the keys are carried into `works.json` is left to the item that merges the file (3.1, or 2.1 if R1 finishes first); this file does not prescribe it.

The file has 216 entries: 135 corpus documents, 39 container sub-works and 42 candidate works. `decision` is `include` for 148, `exclude` for 36 and `null` for 32. A null is one of two things: one of the five container documents, which carry no document-level decision because every work in them has its own sub-entry (Treatises Attributed to Cyprian, Hippolytus's Extant Works, Acknowledged Writings, Fragments of Lactantius, plus the Refutation, a single work held for Carter); or a named "For Carter" item (22 Hippolytus works, the Panegyric, the Phoenix, Theologia Germanica, the Catena's Pseudo-Chrysostom and Theophylact quotations). Editorial divs inside containers (elucidations, a translator's introduction, a general note) are marked `include` for rule A with a basis saying rule G removes them. A null `communion_start` on an `applies: false` entry means the author is presumed in communion.

Two notes on the shape:

- `church_acts[].date` must be ISO, so acts known only to the year use January 1 (Novatian's synod, `0251-01-01`). The `act` text says the day is unknown.
- `communion_start`, `communion_end` and `work_date` are free text where the sources give only a range ("about 207-213"), because 2.1 does not fix their format. 2.1's validator checks ISO dates only for acts.

## Method and sources

**Chronologies.**
- Patristic authors: J. Quasten, *Patrology*, vol. II, *The Ante-Nicene Literature after Irenaeus* (Newman Press, 1953). It is the only standard patrology reachable. It was read through the Internet Archive's search-inside service on item [`patrology0000joha_r2b2`](https://archive.org/details/patrology0000joha_r2b2), whose metadata misdates it 1853. Printed page = scan leaf minus 16, checked against the table of contents (leaf 13) and section heads.
- Modern converts: the conversion or reception date from a biography or the Holy See, and the first-edition date of each work.

**Church acts.** These were searched for every author:
1. *Index librorum prohibitorum* of Pius IX, Rome 1877, which lists all books proscribed up to 1876 ([archive.org](https://archive.org/details/index-librorum-prohibitorum-catholic), OCR text).
2. The Leonine Index, Rome 1900, in its 1901 printing, the base of every later edition to 1948 ([archive.org](https://archive.org/details/indexlibrorumpro0000unse), OCR text).
3. Spot checks in the 1664 Index of Alexander VII ([archive.org](https://archive.org/details/index_librorum_prohibitorum_1664-alexandri_vii)) and the 1841 Index of Gregory XVI ([archive.org](https://archive.org/details/bub_gb_7MPk71j1YEIC)).
4. The DDF's index of doctrinal documents and notifications ([vatican.va](https://www.vatican.va/roman_curia/congregations/cfaith/doc_doc_index.htm), read 5 Oct 2026). Its notifications concern authors after 1966, Faustina Kowalska (1978) and Rosmini (2001). None names another author in this file.

Every author's name, and the Latin or vernacular forms of it, was searched in the OCR texts of items 1 and 2, and each hit was read in context.

**Not reached.**
- The 1948 Index. The archive.org copies of 1938, 1940 and 1948 are lending-only, and their text files return 401 or 500.
- De Bujanda's *Index des livres interdits*, which is not online.
- Statements about the 1948 Index rest on the Leonine Index plus the fact that later editions only added to it. They are marked as such.

## 1. Author list and classification

The classes are: `born` (born in communion), `presumed` (anonymous, pseudonymous or no biography checked; rule A's presumption), `convert-no-pre` (convert-no-pre-baptism-writing), `convert-pre` (convert-with-possible-pre-baptism-writing), `later-break` and `break-return` (break-and-return). One citation is given per classification.

### 1a. Corpus authors (church-fathers, medieval, summa)

| Author (corpus label) | Class | Citation |
|---|---|---|
| Clement of Rome | born / presumed | No evidence of conversion; rule A presumption |
| Mathetes (Diognetus) | presumed | Anonymous (plan, "Labels") |
| Polycarp; Martyrdom of Polycarp | born / presumed | Irenaeus, *Against Heresies* 3.3.4 ([New Advent](https://www.newadvent.org/fathers/0103303.htm)) |
| Ignatius (genuine letters) | presumed | Rule B/C labels are 3.2's job; rule A presumption |
| Barnabas (Pseudo-) | presumed | Pseudonymous (plan, "Labels") |
| Papias | presumed | Rule A presumption |
| Justin Martyr | convert-no-pre | Converted about 130 (*Dialogue* 2-8); earliest extant work the First Apology, about 150-155 |
| Irenaeus | born | Hearer of Polycarp (*Against Heresies* 3.3.4); Doctor 2022 |
| Augustine | convert-pre | Baptized at Easter 387 (*Confessions* 9.6). The corpus holds no Cassiciacum work. City of God, On Christian Doctrine, the Confessions and the NPNF I/3 doctrinal and moral treatises (On the Trinity, Enchiridion, On Catechising, Faith and the Creed, Faith of Things Not Seen, On Continence, Good of Marriage, Holy Virginity, Widowhood, On Lying, Against Lying, Work of Monks, Patience, Care for the Dead) all date from 393 to 427. Checked by listing every chapter label in the two treatise documents. |
| Athanasius | born | Rule A presumption |
| Hermas | presumed | Rule A presumption |
| Tatian | later-break | Irenaeus, *Against Heresies* 1.28.1. Decided: out |
| Theophilus | convert-no-pre | *To Autolycus* 1.14 |
| Athenagoras | convert-no-pre | Quasten I (not opened); Plea about 177. Rule A outcome unaffected: no pre-conversion work exists |
| Clement of Alexandria | convert-no-pre | Quasten II p. 5 (leaf 21): pagan-born; all extant works are Christian. Decided: stays |
| Hippolytus | break-return | Quasten II p. 163 (leaf 179): first antipope, martyred 235; p. 165 (leaf 181): urged his followers to reconcile. **For Carter** |
| Cyprian | convert-no-pre | Baptized about 246 (Pontius, *Life* 2-3; Quasten II, Cyprian section, page not recorded) |
| Caius | presumed | Rule A presumption |
| Novatian | later-break (condemned by name) | Eusebius, *Church History* 6.43. Decided: out |
| "Appendix" (Against Novatian; On Re-baptism) | presumed | Anonymous |
| Gregory Thaumaturgus | convert-pre | Quasten II pp. 123-124 (leaf 139): pagan-born, converted at Caesarea 233-238, given the name Gregory at baptism (date unknown). **For Carter** (Panegyric) |
| Dionysius of Alexandria | born / presumed | Conversion tradition not verified; no outcome turns on it |
| Julius Africanus; Anatolius; Alexander of Cappadocia; Theognostus; Pierius; Theonas; Phileas; Pamphilus; Malchion | presumed | Rule A presumption |
| Archelaus (Hegemonius) | presumed | Plan, "Labels" |
| Alexander of Lycopolis | non-Christian | van Oort 2012. Decided: out |
| Peter of Alexandria; Alexander of Alexandria; Methodius | born / presumed | Rule A presumption |
| Arnobius | convert-pre | Quasten II p. 384 (leaf 400): wrote Against the Pagans to convince the bishop, before reception (Jerome, *Chronicle*). Decided: out |
| Tertullian | later-break (also a convert, with no pre-conversion work extant) | Benedict XVI, [audience of 30 May 2007](https://www.vatican.va/content/benedict-xvi/en/audiences/2007/documents/hf_ben-xvi_aud_20070530.html). Per work, section 2 |
| Minucius Felix | convert-no-pre | *Octavius* 1; Quasten II p. 155 (leaf 171) |
| Commodian | convert-no-pre | His *Instructions*, preface (conversion from paganism). Decided: stays |
| Origen | born; condemned by name | Constantinople II, anathema 11. Decided: out |
| Lactantius | convert-pre | Quasten II pp. 392-395 (leaves 408-411): his first work, the lost *Symposium*, predates his conversion; earliest extant work 303-304. Phoenix **for Carter** |
| Asterius Urbanus | presumed | Anonymous anti-Montanist |
| Victorinus of Pettau | born / presumed | Rule A presumption. Decided: stays |
| Didache; Apostolic Constitutions | presumed | Anonymous; rule B handles the Constitutions |
| Anselm; Bernard; Thomas à Kempis; Thomas Aquinas | born | Rule A presumption (no conversion; all religious from youth) |
| Boethius | born | Rule A presumption. Decided: moves to the Fathers |

Corpus totals: 4 converts with possible pre-baptism writing (Augustine, Gregory Thaumaturgus, Arnobius, Lactantius); 7 converts with no pre-baptism work (Justin, Theophilus, Athenagoras, Clement, Cyprian, Minucius, Commodian; Tertullian, also a convert, is counted under later-break); 3 later-break (Tatian, Novatian, Tertullian); Origen is born in communion and condemned by name; 1 break-and-return (Hippolytus); 1 non-Christian (Alexander of Lycopolis). The rest are born in communion or presumed.

### 1b. Candidate authors (candidates memo, plan's collection table, Catena Aurea sources)

| Author | Class | Citation |
|---|---|---|
| John Henry Newman | convert-pre (also Doctor, 2025) | Received 9 Oct 1845 (*Apologia*, ch. 5, [Gutenberg 22088](https://www.gutenberg.org/ebooks/22088)). Parochial and Plain Sermons out (decided); Apologia 1864, Grammar of Assent 1870, Idea of a University 1852-73, Gerontius 1865 in; Development in its 1878 edition (decided) |
| G. K. Chesterton | convert-pre | Received 30 July 1922 ([Seton Hall Chesterton Institute](https://wsou.shu.edu/chesterton/biographical-note.html)). Orthodoxy (1908) out (decided); Everlasting Man 1925, St Francis 1923, Catholic Church and Conversion 1926, The Thing 1929 in |
| Ronald Knox | convert-pre | Received 1917 ([knoxbible.com](https://knoxbible.com/about_ronald_knox.html); the day was not verified). Belief of Catholics (1927) in |
| F. W. Faber | convert-pre | Received at Northampton, November 1845 ([CE, "Frederick William Faber"](https://www.newadvent.org/cathen/05740c.htm)). All for Jesus 1853, Growth in Holiness 1854 in |
| Edith Stein | convert-pre | Baptized 1 Jan 1922 ([Vatican biography](https://www.vatican.va/news_services/liturgy/saints/ns_lit_doc_19981011_edith_stein_en.html)). Works before then out (decided) |
| Jacques Maritain | convert-pre | Baptized 11 June 1906 ([Notre Dame Maritain Center](https://maritain.nd.edu/about/about-jacques-maritain/)). Candidate titles are 1920s, in |
| Dietrich von Hildebrand | convert-pre | Received Holy Saturday, 11 April 1914 ([Alice von Hildebrand, EWTN](https://www.ewtn.com/catholicism/library/on-the-legacy-of-he-beloved-husband-5539)). Candidates later, in (rights: List B) |
| Augustine Baker (*Holy Wisdom* / *Sancta Sophia*, compiled by Serenus Cressy) | convert-no-pre | Received at Oxford before joining the Benedictines at Padua in 1605; wrote his ascetical treatises at Cambrai from 1624 ([CE, "David Augustine Baker"](https://www.catholic.com/encyclopedia/david-augustine-baker)) |
| Ambrose, Basil, Gregory Nazianzen, John Chrysostom (5.6a) | convert-no-pre, except that Basil's and Gregory Nazianzen's earliest letters need dating if letters are chosen | Baptized as adults, from Christian families (catechumens until then). **Unverified here**; 5.6a must date any letter collection per work from Quasten vol. III |
| Cyril of Jerusalem, Leo, Gregory the Great, Bede, Isidore, John Damascene; Pseudo-Dionysius (5.6a) | born / presumed | Rule A presumption |
| Gregory of Narek | Armenian Church, passes as Doctor (limit 2) | [Apostolic letter, 12 April 2015](https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco_lettera-ap_2015412_gregorius-narecensis-doctor-ecclesiae.html) |
| Teresa of Avila, John of the Cross, Francis de Sales, Catherine of Siena, Thérèse, Alphonsus, Bonaventure, Albert, Anthony, Peter Damian, Hildegard, John of Avila, Canisius, Bellarmine, Lawrence of Brindisi, Bernard, Anselm | born (Doctors; limit 2 applies anyway) | Doctors table in the candidates memo, §2.1 |
| Ignatius of Loyola, Francis of Assisi, Clare, Gertrude, Bridget, Catherine of Genoa, Thomas More, John Fisher, John Vianney, Elizabeth of the Trinity, Louis de Montfort, Faustina | born (saints) | Candidates memo §2.1 (CE and vatican.va links) |
| Julian of Norwich, Hilton, Rolle, *Cloud* author, Ruusbroec, Tauler, Suso, Mechthild, William of St Thierry, Hugh and Richard of St Victor, Aelred, Peter Lombard, Duns Scotus, Guigo, Gerson, Luis of Granada, Scupoli, Caussade, Brother Lawrence, Lallemant, Alphonsus Rodriguez, Challoner, Marmion, Tanquerey, Scheeben, Nieremberg, Möhler, Pohle, Arthur Preuss, Koch, Karl Adam, Gilson, Sheen, Vonier, Garrigou-Lagrange, Guardini, Escrivá, Ratzinger, Balthasar, de Lubac | presumed | Rule A presumption; no biography checked for conversion. Challoner (a convert as a boy) and Arthur Preuss (son of a convert) are **unverified**; their candidate works are adult works, so no outcome turns on it |
| *Little Flowers*, *Mirror of Perfection*, *Theologia Germanica*, Pseudo-Bonaventure, Pseudo-Albert (*On Cleaving to God*) | presumed (anonymous); rule B/C labels by 3.2 | Rule A presumption |
| Pascal | born | Decided: Pensées in, Provincial Letters out (section 3) |
| Eckhart, Abelard, Fénelon, Guyon, Molinos, Jansen, Quesnel, Teilhard, Rosmini, Erasmus, Joachim of Fiore | born (outcome set by the Church acts in section 3) | Candidates memo §4 (CE, papal and DDF sources) |
| Lamennais | later-break (refused reconciliation; buried without rites) | Candidates memo §4 ([1911 Britannica](https://en.wikisource.org/wiki/1911_Encyclop%C3%A6dia_Britannica/Lamennais,_Hugues_F%C3%A9licit%C3%A9_Robert_de)); acts in section 3 |
| Loisy | later-break (excommunicated 1908) | Section 3; limit 1 excludes every work |
| Tyrrell | convert (received 1879) and later-break (1907) | Section 3; limit 1 excludes every work |
| William of Ockham | later-break (excommunicated 1328, no reconciliation documented) | Section 3 |
| Thomas Merton (convert, baptized 1938), C. S. Lewis, Dante | not candidates | Plan and memo: out of scope or decided out |
| Henry Edward Manning; Orestes Brownson | not candidates | Manning appears only as author of a preface (rule G removes it); Brownson is not on the list |
| Catena Aurea sources (5.6b), Matthew and Mark | see "For Carter" | Label counts in section 5 |

The classes the dating method covers (convert-pre, later-break, break-return) hold 19 authors across the corpus and the candidates, 21 if 5.6a takes Basil's and Gregory Nazianzen's early letters: corpus, Augustine, Gregory Thaumaturgus, Arnobius, Lactantius, Tatian, Novatian, Tertullian and Hippolytus (8); candidates, Newman, Chesterton, Knox, Faber, Stein, Maritain, von Hildebrand, Lamennais, Loisy, Tyrrell and Ockham (11). For the last four, Church acts decide the outcome before any dating. That matches the Decision log's estimate of about 20.

## 2. Dated authors: chronology, communion dates and per-work results

### Tertullian (later-break)

- **Chronology:** Quasten II, pp. 290-319, cross-checked against Barnes, *Tertullian* (1971; 2nd ed. 1985). Barnes could not be opened (see "Could not verify"), so the cross-check uses the disagreement Quasten himself reports.
- **Communion:** convert before about 197; all extant works are Christian. **Break:** Quasten puts the "definite break" before about 213 (p. 318, leaf 334: Concerning Ecstasy was written after it, about 213). He calls the period from about 207 "semi-Montanistic". The break date is itself disputed (about 207 to about 213), so any work in that window falls on a disputed side.

| Work (passages) | Date (Quasten) | Result |
|---|---|---|
| To His Wife (22) | 200-206, written as a Catholic (p. 302) | **include** |
| On the Apparel of Women (28) | after De oratione (198-200); Quasten says Montanist ideas are completely absent (pp. 294-295) | **include** |
| On Exhortation to Chastity (21) | 204-212; he finds no evidence that Tertullian had yet left the Church (p. 305) | exclude: other chronologies class it Montanist, so sources disagree |
| On the Veiling of Virgins (26) | before the formal break at Carthage, but with Montanist appeals (pp. 306-307) | exclude: as above |
| De Fuga in Persecutione (17) | 212, Montanist point of view (p. 310) | exclude |
| On Monogamy (29) | about 217, after he joined the Montanists (p. 305) | exclude |
| On Fasting (29) | Montanist, against the "psychici" (p. 312) | exclude |
| On Modesty (55) | Montanist; against a bishop's edict, often taken as Callistus's (pp. 312-314) | exclude |
| On the Pallium (15) | no date recovered from Quasten; dates proposed in the literature range widely | exclude: not datable (the Decision log names it) |

Total excluded: 192, as the plan says. Quasten alone would also admit Exhortation to Chastity and Veiling of Virgins, and perhaps De Fuga, because he places the break later than the others do. Rule A's "standard sources don't disagree" condition keeps them out (see "For Carter", item 4).

### Hippolytus (break-return): see "For Carter", item 1

- **Chronology:** Quasten II, pp. 163-207.
- **Communion:** born in communion. In schism from the election of Callistus (217) to his deportation with Pontian in 235. Reconciled before death: the Liberian Catalogue and Damasus's epigram, via Quasten p. 165 and the rule-1 memo §7(f).

| Work (passages) | Date | Rule A as written |
|---|---|---|
| Refutation of All Heresies (377) | after 222, since it narrates Callistus's episcopate of 217-222 (Quasten pp. 166-169); "220s" (Litwa, via [BMCR 2016.12.05](https://bmcr.brynmawr.edu/2016/2016.12.05/)) | exclude |
| Christ and Antichrist (26) | about 200 (p. 170) | include |
| On Daniel, fragments (29) | about 204 (p. 171) | include |
| Against Plato, on the Universe (3) | before 225 (p. 196) | exclude (straddles 217) |
| Against Noetus (17) | Quasten reports that it may be the end of the early Syntagma, of Zephyrinus's time (199-217), but hedges ("perhaps"; p. 180) | exclude (not shown before 217) |
| Other exegetical fragments, doubtful Pentateuch fragments, Against the Jews, Against Beron and Helix, Theophany, homily and other fragments (95) | undated, or doubtful attribution | exclude (undatable) |
| Elucidation (1) | editor's text | rule G, not rule A |
| Appendix of dubious and spurious pieces (57) | not Hippolytus's | rule A presumption (anonymous); rules B and C by 3.2 |

### Gregory Thaumaturgus (convert-pre): see "For Carter", item 2

- **Chronology:** Quasten II, pp. 123-128.
- **Communion:** converted at Caesarea during 233-238; baptism undated. The CE ([Leclercq](https://www.newadvent.org/cathen/07015a.htm)) gives 231-238/239 and also gives no baptism date.
- The Panegyric to Origen (Argument I-XIX, 37 passages) was delivered on leaving Caesarea in 238. Rule A as written: exclude, because no source places it after baptism.
- The Declaration of Faith, the Metaphrase of Ecclesiastes and the Canonical Epistle (32 passages) are episcopal works from after about 240: include.
- The plan's corrections section counts the Argument passages as 38; the master build has 37, with 3 Elucidations alongside.

### Lactantius (convert-pre)

- **Chronology:** Quasten II, pp. 392-410.
- **Communion:** converted at Nicomedia about 300; baptism undated. The plan settles that he wrote his prose works as a baptized Christian.
- On the Workmanship of God (303-304, his earliest extant work), the Divine Institutes, On the Anger of God (313-314) and On the Deaths of the Persecutors: **include**.
- The Phoenix (4): **For Carter**, item 3. Quasten (pp. 403-404) discusses its Christian symbolism but gives no date, and the studies he lists question the attribution.
- The Poem on the Passion (2): a doubtful attribution, include. If it is not his, it is an anonymous Christian poem.

### Augustine (convert-pre)

No pre-baptism work is in the corpus (section 1a). All include.

### Arnobius, Tatian, Novatian (decided)

- **Arnobius:** written before his reception (Jerome, *Chronicle*; Quasten p. 384). Exclude 392.
- **Tatian:** break after Justin's death, about 172; the Address's date is disputed. Exclude 44.
- **Novatian:** condemned by name in 251, so every work is excluded, including the two treatises inside "Treatises Attributed to Cyprian" (I, On the Public Shows, `div iv.vii.ii`, 8; III, On Chastity, `iv.vii.iv`, 8). Exclude 79 + 16.

### Modern converts

- **Newman:** received 9 Oct 1845. Apologia 1864, Grammar of Assent 1870, Idea of a University 1852-73 and Gerontius 1865 are after his reception: include. Development is taken in the 1878 revision (decided). Parochial and Plain Sermons (1834-43): exclude (decided).
- **Chesterton:** received 30 July 1922. Orthodoxy (1908): exclude (decided). St Francis 1923, Everlasting Man 1925, Catholic Church and Conversion 1926 and The Thing 1929 (UK edition): include.
- **Knox** (1917; Belief of Catholics 1927), **Faber** (Nov 1845; 1853, 1854), **Maritain** (1906; 1920s titles) and **von Hildebrand** (1914; later works): all candidate works are later than their reception. Include.
- **Stein:** baptized 1 Jan 1922. Exclude earlier works (decided).

## 3. Church-act search, per author

Sources searched for every author are listed under "Method". "None found" means no entry for the author or the work in the 1877 or 1900 Index and no DDF notification. The 1948 Index and De Bujanda were not reached.

### Acts found

| Author / work | Act | Effect | Citation |
|---|---|---|---|
| Origen | Constantinople II, anathema 11 (553) | condemn | [NPNF2 14](https://www.newadvent.org/fathers/3812.htm) |
| Novatian | Roman synod under Cornelius (251) | condemn | [Eusebius, *HE* 6.43](https://www.newadvent.org/fathers/250106.htm) |
| Pascal, *Les Provinciales* | Holy Office, Thursday 6 Sept 1657 (Leonine Index, s.v. "Montalte, Louis de"; also "Lettre … écrite à un provincial"). The Italian version with Nicole's notes: Holy Office, 3 March 1762 | prohibit | [Leonine Index](https://archive.org/details/indexlibrorumpro0000unse); [1877 Index](https://archive.org/details/index-librorum-prohibitorum-catholic) |
| Pascal, *Pensées* | Only "Pensées de Pascal, avec les notes de M. de Voltaire" (Geneva 1778): decree of 18 Sept 1789. The Pensées themselves were never listed | prohibit (that edition only) | same, s.v. "Pascal, Blaise" and "Pensées de Pascal" |
| *Theologia Germanica* | The Latin translation "ex germanico translatus studio Ioannis Theophili" (Sebastian Castellio; Antwerp, Plantin 1558), and the variant "Theologia mystica" by the same translator: decree of 16 March 1621. The 1664 Index also cites an earlier Roman decree, illegible in the OCR. Still in the 1841 and 1877 Indexes; **absent from the Leonine Index of 1900**, whose "Theologey (teutsche) in 100 Capiteln" (decrees of 1612 and 1616) is a different book, Berthold of Chiemsee's *Tewtsche Theologey*. The original German text was never listed by that name | prohibit (one Latin translation) | [1841 Index](https://archive.org/details/bub_gb_7MPk71j1YEIC), s.v. "Theologia germanica"; [1664 Index](https://archive.org/details/index_librorum_prohibitorum_1664-alexandri_vii); [Leonine Index](https://archive.org/details/indexlibrorumpro0000unse) |
| George Tyrrell | 22 Oct 1907. Bishop Amigo of Southwark wrote that Tyrrell's case had been laid before Pius X, and the answer was privation of the sacraments with the case reserved to the Holy See. Amigo then told the press it was not an excommunication but a prohibition from the sacraments. Tyrrell himself called it an excommunication, universal and not diocesan. The *Concise Oxford Dictionary of World Religions* calls it "minor excommunication". Refused Catholic burial, 1909 | condemn (papal; communicated by the local bishop) | M. D. Petre, *Autobiography and Life of George Tyrrell*, vol. 2 (1912), pp. 341-343, [archive.org](https://archive.org/details/a611438902tyrruoft); NCE via [Encyclopedia.com](https://www.encyclopedia.com/environment/encyclopedias-almanacs-transcripts-and-maps/tyrrell-george) |
| Alfred Loisy | Holy Office, 7 March 1908, excommunication *vitandus* | condemn | NCE via [Encyclopedia.com](https://www.encyclopedia.com/humanities/encyclopedias-almanacs-transcripts-and-maps/loisy-alfred-1857-1940) |
| Teilhard de Chardin | Holy Office monitum, 30 June 1962 (AAS 54 [1962] 526); communiqué of July 1981 | warn | EWTN text of the monitum and the 1981 statement, [archived copy](http://web.archive.org/web/20250917144035/https://www.ewtn.com/catholicism/library/monitum-on-the-writings-of-fr-teilhard-de-chardin-sj-2144) (the live page now returns 404); official text in [AAS 54 (1962)](https://www.vatican.va/archive/aas/documents/AAS-54-1962-ocr.pdf), p. 526, not opened |
| Rosmini | Holy Office, *Post obitum* (14 Dec 1887); CDF note of 1 July 2001 | condemn, then lift | [vatican.va](https://www.vatican.va/roman_curia/congregations/cfaith/documents/rc_con_cfaith_doc_20010701_rosmini_en.html) |
| Faustina Kowalska | Holy Office notification (1959); S. C. Doctrine of the Faith, 15 April 1978 | prohibit, then lift | [vatican.va](https://www.vatican.va/roman_curia/congregations/cfaith/documents/rc_con_cfaith_doc_19780415_kowalska_en.html) |
| Fénelon, *Explication des maximes des saints* | Brief of Innocent XII, 12 March 1699 | condemn | Leonine Index, s.v. "Fénélon" |
| Molinos, *Opera omnia* | Holy Office, 28 Aug 1687; bull of Innocent XI, 20 Nov 1687 (*Caelestis Pastor*) | prohibit, condemn | Leonine Index, s.v. "Molinos" |
| Guyon, *Moyen court* | Holy Office, 3 May 1689 (year read from damaged OCR) | prohibit | Leonine Index, s.v. "Moyen court" |
| Jansen, *Augustinus* | Holy Office, 1 Aug 1641; bull of Urban VIII, 6 March 1642 (*In eminenti*) | prohibit, condemn | Leonine Index, s.v. "Iansenius, Cornelius" |
| Quesnel, *Réflexions morales* | Brief of Clement XI, 13 July 1708; bull *Unigenitus*, 8 Sept 1713 | condemn | Leonine Index, s.v. "Quesnel" |
| Lamennais, *Paroles d'un croyant* | Gregory XVI, *Singulari nos*, 25 June 1834 | condemn | Leonine Index; [text](https://www.papalencyclicals.net/greg16/g16singu.htm) |
| Erasmus | The Tridentine Index (1564), as carried in the 1877 Index: Colloquia, Moriae encomium (Praise of Folly), Lingua, Christiani matrimonii institutio and De interdicto esu carnium prohibited; the Adagia unless in Manutius's edition; the Italian paraphrase of Matthew; works on religion "donec expurgentur". The 1559 Pauline Index's first-class listing of all his works is reported widely but was not checked. **No Erasmus entry in the Leonine Index.** That omission does not lift the prohibition: Leo XIII's *Officiorum ac munerum* (1897), General Decrees art. 1, printed in the Leonine Index's front matter, keeps every book condemned by popes or ecumenical councils before 1600 condemned even when the new Index does not list it | prohibit | [1877 Index](https://archive.org/details/index-librorum-prohibitorum-catholic), s.v. "Erasmus Desider." |
| William of Ockham | Excommunicated 6 June 1328 for leaving Avignon without leave (John XXII). **No reconciliation documented.** Wadding read Clement VI's letter *Petitio pro parte tua* (8 June 1349), absolving a "Guilelmus de Anglia", as Ockham's reconciliation. G. Gál's article ("William of Ockham Died 'Impenitent' in April 1347", *Franciscan Studies* 42, 1982, 90-95; record at [PhilPapers](https://philpapers.org/rec/GLWOO)) is reported to show that the letter concerns another friar and that Ockham died in April 1347. This rests on the article's title and on summaries of it; R1 did not read the article | condemn, never lifted | [SEP, "William of Ockham"](https://plato.stanford.edu/entries/ockham/) (rev. 2024) |
| Meister Eckhart | John XXII, *In agro dominico*, 27 March 1329: 28 articles, the bull naming him | condemn | [CE](https://www.newadvent.org/cathen/05274a.htm); not in the Index lists |
| Peter Abelard | Innocent II's rescript after Sens (1140 or 1141) imposed silence on him by name | condemn | [CE](https://www.newadvent.org/cathen/01036b.htm) |
| Joachim of Fiore | Lateran IV (1215), canon 2 | condemn (one treatise) | [CE](https://www.newadvent.org/cathen/08406c.htm) |

### Index entries that do not touch a candidate work

- **Thomas à Kempis:** only Castellio's Latin version *De imitando Christo* is listed (Leonine Index, s.v. "Thomas Kempisius"; decree date OCR-damaged, read as 1723). The corpus uses the Bruce English edition, so it is not affected.
- **Tauler:** the hit is an Italian novena citing him (Holy Office, 5 Feb 1688), not his work.
- **Gerson:** the hit is Le Noble's *L'Esprit de Gerson* (1704), not his work.
- **Nieremberg:** the hit is his *Vida de s. Ignacio* (donec corrigatur, 1642), not the work Scheeben adapted.
- **Others:** the hits on Bellarmine, Möhler, Liguori and Rosmini are books about them or against them.

### None found

No act or Index entry was found for:

- every other corpus author in section 1a, including Clement of Alexandria, Lactantius, Commodian, Victorinus, Cyprian, Hippolytus and Gregory Thaumaturgus (rule-1 memo §8 agrees);
- every other candidate in section 1b, including Newman, Chesterton, Knox, Faber, Stein, Maritain, von Hildebrand, Marmion, Tanquerey, Scheeben, Möhler, Garrigou-Lagrange, Caussade, Scupoli, Lallemant, Luis of Granada, Brother Lawrence, Montfort, Suso, Ruusbroec and Julian;
- the Opus imperfectum in Matthaeum. Benedict XIV's *Sollicita ac provida* (1753), printed at the front of the Leonine Index, quotes it approvingly.

## 4. Passage counts against the plan's table

| Plan row | Plan | Master build | Note |
|---|---|---|---|
| Origen, 3 works | 932 | 932 (De Principiis 262, Letter to Gregory 4, Against Celsus 666) | match |
| Tertullian, 7 of 9 | 192 | 192 | match; To His Wife (22) and Apparel (28) confirmed in |
| Novatian, 2 works + Treatises I and III | 79 + 16 | 79 + 16 | match |
| Tatian | 44 | 44 | match |
| Arnobius | 392 | 392 | match |
| Alexander of Lycopolis | 27 | 27 | match |
| **Rule A total** | 1,682 | 1,682 | |
| *Not in the plan: For Carter* | | Refutation 377; other Hippolytus 115; Panegyric 37; Phoenix 4 | 533 more if Carter applies rule A as written |

## 5. For Carter

Each item has a recommendation. **Carter accepted every recommendation on 5 Oct 2026**; `rule_a_R1.json` records the resulting decisions, and the plan's Decision log has the rows.

1. **Hippolytus.** He was in schism from 217 until about 235, is not a Doctor and was never condemned. Rule A as written removes the Refutation (377) and 115 undated passages of "Extant Works", 492 in all, and keeps Christ and Antichrist (26) and On Daniel (29). The Refutation's authorship is also disputed; if it is not his, its author led a Roman schismatic group (Litwa), so the outcome is the same.
   - **Recommendation:** apply the rule as written, which keeps the method's single standard. 3.2 then labels the Refutation only if Carter keeps it.
   - The alternative is to treat a schismatic later reconciled and venerated as a saint like a Doctor. That would be a new limit to rule A.
2. **Gregory Thaumaturgus, Panegyric to Origen (37).** Delivered in 238 after his conversion, but no source dates his baptism.
   - **Recommendation:** exclude, as the method directs ("errors fall toward exclusion"). Keep the 32 episcopal-period passages.
3. **Lactantius, The Phoenix (4).** Its date relative to his conversion is not established, and the attribution is questioned.
   - **Recommendation:** exclude. The Decision log's "Lactantius stays" concerns the author; the dating method still applies per work.
4. **Chronology choices.**
   - **Tertullian:** Quasten (1953) puts the break about 212-213, Barnes and others about 207. **Recommendation:** name Quasten as the registry chronology, the only one read, and keep the "sources disagree" exclusions (Exhortation to Chastity, Veiling of Virgins, De Fuga), giving 192.
   - **Hippolytus, Gregory Thaumaturgus and Lactantius:** **recommendation:** Quasten vol. II.
   - **Modern converts:** **recommendation:** the date of reception plus the first edition, as recorded.
5. **Catena Aurea, Pseudo-Chrysostom quotations** (5.6b). The Oxford translation that the candidates memo lists (CCEL `catena1` and `catena2`) already labels them "Pseudo-Chrys.": 439 quotations in Matthew and 109 in Mark by paragraph-label count. Luke and John were not counted (scans only). The source is the Opus imperfectum in Matthaeum, by an Arian bishop or priest of the second or third quarter of the fifth century, from the Latin-Greek border region (J. van Banning, CCSL 87B, *Praefatio*, 1988, [Brepols](https://www.brepols.net/products/IS-9782503008752-1)). No Church act names it.
   - **Rule B:** R1 found no statement that the work's own text names Chrysostom; the attribution is the manuscripts' and the Catena's. Not checked against the CCSL text. So B probably does not remove it.
   - **Rule A:** the author was outside communion, an Arian, and the presumption for unknown authors does not cover a known Arian.
   - **Recommendation:** exclude these quotations. If Carter keeps them, label them "Pseudo-Chrysostom (Opus imperfectum, an Arian commentary)".
6. **Catena Aurea, Origen quotations** (new). The Catena quotes Origen 308 times in Matthew, 11 in Mark (label count), plus 18 "Pseudo-Origen". Each quotation is attributed to the Father quoted (Decision log), and limit 1 excludes every work of Origen's.
   - **Recommendation:** exclude the Origen quotations under limit 1. "Pseudo-Origen" quotations need an authorship check in 5.6b.
7. **Catena Aurea, other sources** (new, for 5.6b):
   - **Theophylact of Ohrid** (365 in Mark), a Byzantine archbishop writing after 1054. No act names him. The plan's Gregory of Narek limit implies that churches not in communion fail rule A. **Recommendation:** treat Theophylact as not in communion and exclude, unless Carter reads the presumption to cover him.
   - **Josephus** (1 in Matthew), non-Christian: exclude.
   - **"Euseb."** (4), Eusebius of Caesarea: no act condemning him by name was checked. 5.6b should check Nicaea II's treatment of him before ingesting.
8. **Theologia Germanica.** Only Castellio's Latin translation was prohibited (1621), and the entry is absent from the 1900 Index. An English translation from the German (for example Winkworth, 1854) is not the prohibited text. **Recommendation:** rule A does not bar it. It stays out today only because nobody has proposed it (memo: "exclude unless researched").
9. **Authors named in a condemnation of their propositions** (Eckhart, Abelard). Limit 1 excludes "every work" when an act condemned the author by name. John XXII's bull names Eckhart while condemning his articles; Innocent II's rescript names Abelard and imposes silence on him.
   - **Recommendation:** read these as condemnations of named authors, which excludes all their works. That matches the memo's recommendations, and neither is a live candidate.
   - **Joachim of Fiore is different.** Lateran IV, canon 2, condemned one treatise of his, not the author, and he had submitted all his writings to the Holy See in 1200 ([CE](https://www.newadvent.org/cathen/08406c.htm)). Limit 1 by name is doubtful for him. His exclusion stands on the candidates memo's grounds (no usable English) and on the condemned treatise itself.
   - Fénelon (whose brief condemns one book and who submitted) stays limited to that book, as decided.
10. **Rule A key format.** The container sub-entries (`document_id` plus `div_id`) go one step beyond Carter's 4 Oct choice, because Novatian's treatises, Hippolytus and the Panegyric sit inside container documents. **Recommendation:** accept them.

## Could not verify

- **The 1948 Index** (lending-only on archive.org) and **De Bujanda's Index volumes**. Statements on the 1948 Index rest on the Leonine Index (1900).
- **Barnes, *Tertullian*** (1971/1985), and the ODCC, CPG and Altaner. Barnes is on archive.org (`tertullianhistor0000barn`, `tertullianhistor0000timo`) but lending-only, and its search-inside service returned 403 on 5 Oct 2026. So the exclusions of Exhortation to Chastity and Veiling of Virgins rest on Quasten's own report of a Montanist-leaning period and of other views, not on a second chronology R1 read.
- **Exact days:**
  - Knox's reception (year only).
  - Abelard's rescript (1140 or 1141).
  - The Kempis-Castellio decree year (OCR).
  - The Faustina 1959 notification (cited from the 1978 document).
- **Quasten page numbers** are derived from scan leaves (offset 16, checked at three section heads), not from page images.
- **Conversion facts:** Challoner, Arthur Preuss, Dionysius of Alexandria, and the baptism dates of Basil and Gregory Nazianzen. 5.6a must date any early letters.
- **Catena counts** are paragraph-label counts in the CCEL ThML files (Matthew and Mark only). Luke and John exist only as scans.

## Addendum (3.1, 15 Nov 2026): Cyprian's correspondents (C-02)

3.1's research step, by this file's method: Quasten vol. II through the Internet Archive's search-inside service (same item and leaf offset), and the Church-act sources above. Each of the 16 letters by others in "The Epistles of Cyprian" (`aaf1a0e4`) has a sub-entry in `rule_a_R1.json`, keyed by its ThML div; ANF's numbering is given with the Oxford number the source prints.

| Letter | Sender | Result | Basis |
|---|---|---|---|
| XXX (Oxford 30) | the Roman clergy, written by Novatian | exclude | Cyprian, Epistle LI (Oxford 55); Quasten p. 213. Decided in the plan |
| XXIX (Oxford 36) | the Roman presbyters and deacons, composed by Novatian | exclude | Quasten p. 213: Novatian composed it, "as contents and style prove" |
| XXV (Oxford 31) | the Roman confessors Moyses, Maximus, Nicostratus and others | exclude | Quasten p. 226: B. Melin showed it is "most probably also of Novatian's pen"; errors fall toward exclusion |
| LXXIV (Oxford 75) | Firmilian of Caesarea | include | Stephen's letter naming Firmilian threatened excommunication (Eusebius, Church History 7.5.4; Quasten p. 237); no source shows it carried out, peace returned under Sixtus II, and Firmilian sat at the synods of Antioch until 268 (Quasten p. 128) |
| XLIX (Oxford 53) | Maximus, Urbanus, Sidonius and Macharius | include | Written after their return from Novatian's schism in 251 (Cornelius, Epistle XLV); the synod of 251 named Novatian only |
| II (Oxford 8) | the Roman clergy | include | Counted by Quasten (p. 365) among the presbytery's letters, apart from Novatian's |
| XLV, XLVII (Oxford 49, 50) | Pope Cornelius | include | Pope and martyr (Quasten p. 236) |
| XVI, XVIII, XX, XXI, XXXVIII, LXXVII, LXXVIII, LXXIX (Oxford 23, 24, 21, 22, 42, 77, 78, 79) | the Carthaginian confessors, Caldonius, Celerinus, Lucian, Caldonius and his colleagues, the bishops in the mines | include | Presumed in communion; no Church act names any of them |

Carter approved every result on 15 Nov 2026 (Decision log "Cyprian's correspondents under rule A (3.1, C-02)"). No new Church act was found.

## Addendum (5.6a, 23 Nov 2026): Basil (NPNF2-08)

5.6a's research step for Basil's three works in NPNF2-08 (*On the Holy Spirit*, the *Hexaemeron*, the letters), by this file's method, with two sources this file did not use before:

- **Quasten, vol. III in English, in its Spanish edition:** *Patrología* II, *La edad de oro de la literatura patrística griega* (BAC, 1978), Internet Archive item [`QUASTENPatrologaII`](https://archive.org/details/QUASTENPatrologaII), read through the search-inside service. Every English copy of vol. III on the Internet Archive is lending-only, and its search-inside returned 403 (23 Nov 2026). The scan is two pages a leaf; printed page = 2 × leaf − 8 (left) or − 7 (right), checked at leaf 119, which prints p. 231, the page Quasten's own cross-reference to *De Spiritu Sancto* names.
- **Fedwick (1981):** P. J. Fedwick, "A Chronology of the Life and Works of Basil of Caesarea" and "The Works of Basil of Caesarea" (its list of Dubia and Spuria, which follows CPG 2900), in Fedwick, ed., *Basil of Caesarea: Christian, Humanist, Ascetic* (Toronto, 1981), read in the transcription at [uecf.net](https://www.uecf.net/books/basil-of-caesarea-symposium/), chapters 6 and 7. The CPG itself was not reachable.

**Rule A.** Basil was baptized as an adult, from a Christian family: Quasten (pp. 224-225) puts the baptism before his journey to the monks, Fedwick's chronology ("357 (or 358)") after it and after Letter 1. That difference decides nothing, because Basil is a Doctor of the Church and limit 2 passes a Doctor's works whatever their date. (This file's table above listed him for dating; limit 2 makes that unnecessary.) What rule A leaves out of his volume is the work of other writers:

| Work or letters | Result | Basis |
|---|---|---|
| *On the Holy Spirit*, the *Hexaemeron*, every letter of Basil's (Letter 1 and his letters to Libanius included) | include | Limit 2 (Doctor). Dates for the facts: *On the Holy Spirit* about 375 (Quasten p. 231); the *Hexaemeron* before 370 (pp. 238-239) |
| Letters 336, 338, 340, 341, 343, 345, 346, 349, 352, 354, 355, 357, 358 (Libanius to Basil) | exclude | Libanius was "un pagano declarado" (Quasten p. 245): not a Christian |
| Letter 347 (printed as Libanius to Basil) | exclude | the sophist Stagirius's letter to Gregory of Nyssa (Pasquali 26; Silvas, *Gregory of Nyssa: The Letters*, 2007, who calls him possibly not a Christian); errors fall toward exclusion (Carter, 7 Dec 2026) |
| Letters 39 and 40 (Julian to Basil) | exclude | In the name of the emperor Julian, who had abandoned the faith (the testimony of the Fathers). Quasten (p. 248) calls the Julian correspondence (39 to 41, 360) spurious; errors fall toward exclusion. **For Carter** |
| Letter 8, to the Caesareans | include (Carter's decision) | By Evagrius Ponticus (Bousset, Melcher; Quasten p. 247; Fedwick, Spuria), whom the Second Council of Nicaea's definition condemns by name ("the mythical speculations of Origen, Evagrius and Didymus", vendored `councils/ecum-07-second-council-of-nicaea.html`). Limit 1 would leave it out; Carter kept it on 24 Nov 2026, credited to Evagrius with a note (Decision log "Basil's Letter 8 (5.6a)") |
| Every other letter | include | Basil's (limit 2), or another writer's presumed in communion |

**Rule H (labels).** Quasten pp. 244-249 and Fedwick's Spuria agree on each:

| Letters | Credited to | Certainty |
|---|---|---|
| 10, 38 (CPG 3196), 189 | Gregory of Nyssa | disputed |
| 16 (an extract of his *Against Eunomius*) | Gregory of Nyssa | genuine |
| 348 and 342 (printed as Basil to Libanius: Gregory's Letter 27, to Stagirius, and the first part of his Letter 28; Pasquali; Maas 1912, Quasten p. 315; Silvas 2007) | Gregory of Nyssa | genuine (Carter, 7 Dec 2026) |
| 47 (about Basil; the Benedictines give it to Gregory's father, in his son's hand), 169, 170, 171 | Gregory of Nazianzus (Fedwick) | disputed |
| 167 (Gregory's Letter 66) | retired as a duplicate: Gregory's own copy is built from NPNF2-07 (Decision log, 24 Nov 2026) | |
| 187 ("Antipater to Basil") | Antipater, governor of Cappadocia | genuine |
| 335, 337, 339, 344 (Fedwick's Dubia; Quasten counts 335 to 346 authentic) | Basil | disputed |
| 41 to 45, 50, 81, 197 §2 (Cavallin), 350, 351, 353, 356, 359, 366 (extracts of Clement's *Stromata*) | Pseudo-Basil | pseudonymous (rule B keeps them: no source names their writers heretics) |
| 360, on images | Pseudo-Basil | pseudonymous; spurious (Quasten), but the Second Council of Nicaea quoted it, so rule D keeps it |

Letters 166 and 321 are Gregory of Nazianzus's too (Fedwick), and Letters 361 to 365 (the Apollinarius correspondence and the letter to Theodosius) are disputed or spurious, but NPNF2-08 prints none of their text, so nothing is built. Quasten (p. 247) reports Schäfer's doubts on Letters 53 and 54 as one scholar's; they stay Basil's.

5.6a records these decisions in its removal entries (rm-11501 to rm-11551, rm-11522 to rm-11531 retired), in `attributions.BASIL_LETTER_LABELS` and in each work's `rule_a` in works.json, not in `rule_a_R1.json`, which 3.1's `rule_removals.py` reads as its own complete list.

## Addendum (5.6a, 24 Nov 2026): Cyril of Jerusalem and Gregory of Nazianzus (NPNF2-07)

By the method of the Basil addendum above (Quasten's vol. III in its Spanish edition, `QUASTENPatrologaII`, search-inside; printed page = 2 × leaf − 8 or − 7).

**Rule A.** Cyril of Jerusalem (Doctor, 1882) and Gregory of Nazianzus (Doctor, 1568) pass by limit 2, so none of their works is dated for rule A. NPNF2-07 prints no letter or work by anyone else: the 23 letters of its "Correspondence with Saint Basil" division are Gregory's to Basil and others (Letter XLI written in his father's name, still his own).

**Rule H.**

| Work | Credited to | Certainty | Basis |
|---|---|---|---|
| Procatechesis and Lectures 1 to 18 | Cyril of Jerusalem | genuine | "todos aceptan unánimemente como auténticas las catequesis prebautismales" (Quasten p. 406) |
| Mystagogical Lectures (19 to 23) | Cyril of Jerusalem | disputed | Codex Monac. gr. 394 gives them to Cyril's successor John (386-417); Schermann, Swaans, Richard and Telfer follow it; Cross and others argue a common author; Quasten (p. 407): neither the manuscripts nor the cross-references settle it. The Catechism cites them as Cyril's ("St. Cyril of Jerusalem, Catech. myst."), which rule H follows first |
| Select Orations (24) and Select Letters (96 with text) | Gregory of Nazianzus | genuine | Quasten's account of the orations (pp. 264-271) and letters (pp. 272-275) raises no doubt of authorship (a search of those leaves for "auténtic", "espuri" and "dudos" finds none); Letters LXV and LXVI, "sometimes attributed to Basil" (the editor), are Basil's 166 and 167, which Fedwick gives to Gregory (Basil addendum) |

Dates for the facts: the lectures "347 or 348" (Quasten p. 404); the orations and letters span Gregory's life and carry none.

## Addendum (5.6a, 26 Nov 2026): Leo and Gregory the Great (NPNF2-12, NPNF2-13)

**Rule A.** Leo the Great (Doctor, 1754) and Gregory the Great (Doctor, 1298) pass by limit 2. Their collections keep letters by others, each judged for itself:

| Letter | Writer | Decision | Basis |
|---|---|---|---|
| Leo, Letter XXI | Eutyches | leaves (limit 1) | Condemned by name: Second Council of Constantinople (553), anathema 11, the act cited for Origen |
| Leo, Letter LII | Theodoret of Cyrus | stays | Never condemned by name: Constantinople II condemned his writings against Cyril (anathema 13), not him, and Chalcedon received him. His communion changed: he held out against the Union of 433 and joined it once he was no longer asked to condemn Nestorius explicitly (Quasten, Patrología II, p. 597). This letter is his appeal to Leo from the Robber Synod's deposition in 449, which Leo annulled (ibid.; p. 605 takes his Letters 113, 116 and 145 as written in 449), so it was written in communion |
| Leo, Letters XXII, XXVI (Flavian of Constantinople), LVI (Galla Placidia), LXVIII (Ceretius, Salonius and Veranus), XCVIII (Council of Chalcedon), CI (Anatolius of Constantinople) | as named | stay | Bishops, a council and an empress in communion with Leo when they wrote, as his replies show; none condemned by name |
| Gregory, Register II, 54 (Licinianus of Cartagena); III, 57 (John of Ravenna); IX, 127 (Columbanus); XIV, 16 (Felix of Messana) | as named | stay | Bishops and an abbot in communion; none condemned by name |
| Gregory, Register IX, 61 | Recared | stays | A convert from Arianism, received in 587 and with his Church at Toledo in 589; the letter dates from about 598-9 (Barmby's notes to IX, 61 and IX, 122), after his reception |

**Rule H.** From the translators' notes (copied to `editorial_judgments` first):

| Work | Credited to | Certainty | Basis |
|---|---|---|---|
| Leo's Letters, Sermons; Gregory's Pastoral Rule and Register | Leo; Gregory | genuine | CPL 1656, 1657, 1712 and 1714. Feltoe rejects Quesnel's doubt about Letter XVII; the bracketed words his notes doubt inside Sermons XXXIII, LXVII and LXXII stay in their brackets |
| Register XIV, 17, to Felix of Messana | Pseudo-Gregory the Great | pseudonymous | "Open to grave suspicion … an unskilful imitation of his style"; Jaffé lists it among the spurious (Barmby's note) |
| Register IX, 61, Recared to Gregory | Recared | disputed | "The genuineness of this letter is considered doubtful. It may have been a forgery founded on Epistle CXXII." (Barmby) |
| Register XIII, 8 and 9, privileges for Brunhild's foundations at Autun | Gregory the Great | disputed | "The genuineness, or at any rate the freedom from interpolation, of all these three Epistles is disputed. The Benedictine Editors … defend their authenticity." (Barmby, under XIII, 10, which NPNF2-13 prints only as a pointer) |
| Register XI, 64, the Book of Answers to Augustine of Canterbury | Gregory the Great | genuine | Barmby prefers Bede's copy and finds internal evidence of authenticity in the Preface. The request for Saint Sixtus's relics and its grant, absent from Bede and the Lucca manuscript, "may be regarded as an interpolation": its passage carries that caution |

The works carry no dates: as Doctors, neither is dated for rule A, and the letters and sermons span their pontificates.

## Addendum (5.6a, 28 Nov 2026): Ambrose (NPNF2-10)

Quasten's Latin volume is read in its Spanish edition (*Patrología* III, BAC 1981, ed. Angelo Di Berardino; archive.org `QUASTENPatrologiaIII`, full text).

**Rule A.** Ambrose (Doctor, 1298) passes by limit 2. Of what NPNF2-10 prints by others, the Memorial of Symmachus (the prefect's plea for the Altar of Victory, which Letter XVIII answers) leaves: its author was not a Christian.

**Rule H.** Every work the volume prints is Ambrose's, genuine:

| Work | Quasten (Spanish III) | Date given |
|---|---|---|
| De officiis ministrorum | p. 192 | proposals run from 377 (Baronius) to 391 (the Maurists) |
| De virginibus, De viduis | pp. 193-194 | 377; 377 to 378 |
| De fide ad Gratianum | p. 196 | books I and II 377 to 378, III to V by 380 |
| De Spiritu sancto | p. 197 | finished 381 |
| De mysteriis | p. 199 | about 390; "Faller y Botte han demostrado la autenticidad ambrosiana del escrito" |
| De paenitentia | p. 201 | 384 to 394 |
| De excessu fratris | p. 202 | 378 |
| Sermo contra Auxentium, letters | p. 204 | 386; of the 91 letters only Ep. 23 is held not genuine, and NPNF2-10 does not print it |
**The other writers in the *Letters* of 1881 (5.6a, 27 Dec 2026).** All are included. The Emperor Gratian writes as a Catholic to Ambrose about the faith (379). The Council of Aquileia (3 September 381), whose Proceedings and Letters IX to XII the volume prints, is a Catholic council. Siricius is a pope (384 to 399). The author of the letter on Bonosus (391 or 392) is unknown and writes as a Catholic bishop: presumed in communion.

## Addendum (5.6a, 28 Nov 2026): Pseudo-Dionysius (Parker's translation)

**Rule A.** The author is unknown, writing at the close of the fifth century under the name of Dionysius the Areopagite ("the first appearance of the pseudo-epigraphical writings cannot be placed earlier than the latter half, in fact at the close, of the fifth century", Catholic Encyclopedia, "Dionysius the Pseudo-Areopagite"). Unknown authors are presumed in communion (Decision log "Unknown authors"), and the corpus is a received work (rule D).

**Rule H.**

| Work | Credited to | Certainty | Basis |
|---|---|---|---|
| Divine Names, Mystic Theology, the two Hierarchies, Letters I to X | Pseudo-Dionysius | pseudonymous | "The writings themselves form a collection of four treatises and ten letters" (Catholic Encyclopedia) |
| Letter XI, to Apollophanes | Pseudo-Dionysius | pseudonymous, noted as a later forgery | "An eleventh letter to Apollophanes, given in Migne, P.G., III, 1119, is a medieval forgery based on the seventh letter" (ibid.). No source at hand dates it after 750, so rule C does not apply, and its writer is no known heretic (rule B keeps it) |

## Addendum (5.6a, 28 Nov 2026): Chrysostom (NPNF1-09)

Quasten's volume on the Greek Fathers after Nicaea is read in its Spanish edition (*Patrología* II, BAC 1978; archive.org `QUASTENPatrologaII`, full text), chapter "San Juan Crisóstomo", pp. 470-525.

**Rule A.** John Chrysostom (Doctor, 1568) passes by limit 2. The one other writer the volume prints, Pope Innocent I (two letters in the correspondence with Rome), wrote in communion and stays, credited to him.

**Rule H.** Every work the volume prints under Chrysostom's name is his, genuine (Innocent I's two letters are credited to Innocent):

| Work | Quasten (Spanish II) | Date given |
|---|---|---|
| De sacerdotio | pp. 509-511 | none in the work; Socrates puts it in his diaconate (381 to 386), and Jerome had read it by 392 |
| Paraeneses ad Theodorum lapsum | p. 515 | "while he was still an anchorite"; no year |
| Ad viduam iuniorem | p. 516 | about 380 |
| Panegyrics of Ignatius and Babylas | p. 507 | none |
| Catecheses ad illuminandos | p. 502 | probably Lent 388 |
| De statuis | p. 508 | 387 |
| In Eutropium, two homilies | p. 509 | 399 |
| Quod nemo laeditur nisi a se ipso | p. 520 | 405 or 406, in his second exile |
| Letters to Olympias; to Innocent | p. 522 | from exile (404 to 407); the first to Innocent after Easter 404, the second late 406 |

The three homilies on the power of demons, *Concerning Lowliness of Mind* and the single homilies on the paralytic, to those absent from the assembly and against publishing the errors of the brethren are not dated by Quasten, and none is doubted.

Quasten's list of spurious writings (p. 523) reports Holl's proof that *In paralyticum in die mediae Pentecostes* (PG 61,777-782) is Amphilochius of Iconium's and that *In illud: Pater si possibile est* (PG 61,751-756) is compiled from one of his homilies, and gives Stephens's NPNF1-09 translations as their English. The volume's two homilies are not those. Its "Father if it be possible" homily is the one printed with the subtitle "and against Marcionists and Manichæans; also, that we ought not to rush into danger", and its paralytic is the one "let down through the roof: and concerning the equality of the divine Father and the Son", where Holl's is a homily for mid-Pentecost. Quasten names neither of the volume's homilies as doubtful, so both stay genuine. Carter agreed on 29 Nov 2026 (Decision log). (The PG columns of the volume's two were not checked: NPNF1-09 does not print them.)

## Addendum (5.6a, 29 Nov 2026): Chrysostom (NPNF1-10)

**Rule A.** Chrysostom's homilies on Matthew alone; limit 2 passes them.

**Rule H.** Quasten (Spanish II, p. 485): the ninety homilies are the oldest complete patristic commentary on the first Gospel, preached at Antioch "con toda probabilidad el año 390", and nowhere doubted. Genuine, c. 390.

## Addendum (5.6a, 29 Nov 2026): Chrysostom (NPNF1-11)

**Rule A.** Chrysostom's homilies alone; limit 2 passes them.

**Rule H.** Quasten (Spanish II): the fifty-five homilies on Acts, the only complete commentary on Acts surviving from the first ten centuries, date from his third year at Constantinople, 400, by his own account (p. 489); the thirty-two on Romans, his most finished work, were preached at Antioch, between 381 and 398 (p. 491). Neither is doubted. Genuine.

## Addendum (5.6a, 3 Dec 2026): Chrysostom (NPNF1-12)

**Rule A.** Chrysostom's homilies alone; limit 2 passes them.

**Rule H.** Quasten (Spanish II, p. 495): the forty-four homilies on First Corinthians, among the best of his teaching, were preached at Antioch (Hom. 21,6 says so), and those on Second Corinthians in the same city (Hom. 26,5 calls Constantinople "there"); the exact date cannot be fixed. Hom. 7 on First Corinthians refers to his commentary on Matthew, and Hom. 27 to that on John. Neither series is doubted. Genuine. (Quasten gives thirty-three homilies on Second Corinthians; the volume, like Migne, prints thirty.)
## Addendum (5.6a, 4 Dec 2026): Athanasius (NPNF2-04)

Quasten's volume on the Greek Fathers after Nicaea, in its Spanish edition (*Patrología* II, BAC 1978; archive.org `QUASTENPatrologaII`, its OCR text read 3 Dec 2026), chapter "San Atanasio", pp. 23-70.

**Rule A.** Athanasius (Doctor, 1568) passes by limit 2. His works quote many documents by others; each is credited to its writer and judged for itself (Carter, 3 Dec 2026, Decision log "Documents quoted in Athanasius's works (5.6a)"):

| Writer | Where quoted | Result | Basis |
|---|---|---|---|
| Pope Julius I; the Councils of Alexandria (338), Sardica, Ariminum (its letter, decree and reply to Constantius) and Jerusalem (346); Alexander of Thessalonica, Hosius, Eusebius of Vercelli, Asterius of Petra, Paulinus of Antioch, Theognostus, Dionysius of Alexandria, Dionysius of Rome; the clergy and people of Alexandria and the Mareotis, the bishops of Egypt, Count Dionysius, Flavius Hemerius | Defence against the Arians, De Decretis, De Synodis, History of the Arians, the Tome | stay, credited | in communion, or presumed so |
| Ischyras, Arsenius, Pinnes, Meletius's schedule; Ursacius and Valens's two letters | Defence against the Arians, History of the Arians | stay, credited | Ischyras's confession, Arsenius's submission and Meletius's schedule were written as the act of reconciliation, and Ursacius and Valens's letters at their recantation (347), when Julius received them; Pinnes's letter was written in the schism, which was never condemned by name (Nicaea received its clergy). all four kept, credited (Carter, 5 Dec 2026, Decision log "The Meletian documents in Athanasius's Defence (5.6a)") |
| Constantine, Constantine II, Constantius, Jovian | Defence, Apology to Constantius, History, De Synodis, Letter LVI | stay, credited | Carter's decision of 3 Dec 2026 (Decision log "Emperors' letters in Athanasius's works (5.6a)"); Constantine and Constantius were baptized only on their deathbeds |
| Arius (the Thalia, his letter to Alexander); Asterius the Sophist; the creeds of the Arian councils (Jerusalem 335, Antioch 341 and 344, Sirmium 351, 357 and 359, Seleucia 359, Constantinople 360) and Theophronius's | De Synodis, Discourse I, Defence | stay, rejected voice | quoted to be refuted; Arius condemned at Nicaea |
| The Arians' petitions to Jovian (an anonymous record) | appendix to Letter LVI | stays, rejected voice | the record's own reply: Jovian dismisses them |
| Patricius and Aetius, an Anomoean exposition (4th century; no source dates it) | Historia Acephala | stays, rejected voice | the chronicle quotes it after condemning its teaching; Aetius was deposed at Constantinople (360) |
| Origen | De Decretis 27 | cut, with a note | quoted in support; condemned by name, Second Council of Constantinople, anathema 11 |
| Eusebius of Caesarea, letter to his church on Nicaea | a work of its own in NPNF2-04 | leaves | Nicaea II, Session VI, calls him a patron of Arius's heresy, as for his Catena quotations (Carter, 3 Dec 2026) |
| The two letters to Lucifer of Cagliari | Letters L and LI | leave | "Saltet ha demostrado que ambas misivas son falsificaciones de un luciferiano" (p. 70): a member of Lucifer's schism (Carter, 4 Dec 2026) |

The Deposition of Arius (Alexander of Alexandria's encyclical, p. 19) leaves as a duplicate of the ANF vol. 6 copy the corpus holds (Carter, 4 Dec 2026).

**Rule H.**

| Work | Quasten | Credited to | Date given |
|---|---|---|---|
| Against the Heathen | p. 29: with On the Incarnation, "hacia el año 318" | Athanasius, genuine | c. 318 |
| Statement of Faith | p. 34, among the spurious dogmatic writings; Schwartz proposes Eustathius of Antioch, Scheidweiler Marcellus of Ancyra | Pseudo-Athanasius, pseudonymous | none |
| Encyclical Letter | p. 60 | Athanasius | 339 |
| Defence against the Arians | p. 38 | Athanasius | c. 357 |
| De Decretis; Defence of Dionysius | pp. 65-66 | Athanasius | c. 350 to 351; none |
| Life of Antony | p. 43 | Athanasius | c. 357 |
| Circular to the Bishops of Egypt and Libya | p. 61 | Athanasius | 356 to 357 |
| Apology to Constantius; Defence of His Flight; History of the Arians | p. 40 | Athanasius | 357; 357; 358 |
| Discourses I to III | pp. 30-31 | Athanasius | c. 358 |
| Discourse IV | p. 31: "no cabe considerar a Atanasio como autor de este discurso" | Pseudo-Athanasius, pseudonymous | none |
| De Synodis | p. 66 | Athanasius | 359 |
| Tome to the Antiochenes; Letter to the Africans | pp. 59-60 | Athanasius, in the synods' names | 362; 369 |
| Festal Letters | pp. 56-59 | Athanasius | 329 to 373 |
| Letters to the Mareotis and to Alexandria from Sardica (XLVI, XLVII) | p. 69: Hefele doubts them, Schwartz and others hold them genuine | Athanasius, disputed | none |
| Historia Acephala; the Festal Index | p. 25: a partial translation of a fourth-century Alexandrian chronicle; the Syriac collection's introduction | Anonymous | none |

Robertson's own judgments, from introductions the build does not read, are copied into the works' `editorial_judgments`: the Statement of Faith genuine (overridden by Quasten), the Life of Antony "the balance of qualified opinion is on the side of the Athanasian authorship", and Discourse IV "stands on a footing of its own".

## Addendum (5.6b, 3 Dec 2026): Bernard's Letters (Eales, 1904)

**Rule A.** Bernard (Doctor, 1830) passes by limit 2. The one letter Eales prints by another writer, Letter XXXIV, is Hildebert of Lavardin's to Bernard: bishop of Le Mans from 1096 and archbishop of Tours from 1125 until his death in 1133, who defended the Church's rights against Louis VI ([Catholic Encyclopedia, "Hildebert of Lavardin"](https://www.newadvent.org/cathen/07350b.htm)). His hesitation to acknowledge Innocent II, which Letter XXXVI answers, was not a schism: no Church act names him. It stays, credited to him as its work's author.

## Addendum (5.6a part 2, 6 Dec 2026): Hilary of Poitiers and John of Damascus (NPNF2-09)

Sources: Quasten vol. IV (ed. Di Berardino), read in the Spanish edition, *Patrología* III (BAC 1981; archive.org `QUASTENPatrologiaIII`, search-inside), Hilary, pp. 46-59 and 94; Sanday's preface and Watson's introduction in the volume; Schaff-Herzog for John of Damascus.

**Rule A.** Hilary is a Doctor (Pius IX, 1851) and John of Damascus a Doctor (Leo XIII, 1890): limit 2 passes both. Quasten doubts none of the four works (the three homilies are among those Jerome lists; only the homilies on the titles of Psalms 9 and 91 are doubted, and the volume has neither).

**The creeds Hilary quotes (Carter, 6 Dec 2026).** Each is credited to its council:

| Document | Where | Hilary | Result |
|---|---|---|---|
| The Blasphemy, Sirmium 357 | De Synodis §11 | condemns | credited, rejected voice |
| Ancyra 358, twelve anathemas | §§12 to 25, each followed by his comment | explains as orthodox | credited, note "Quoted and defended by Hilary; not a creed the Church adopted." |
| Antioch 341 (the Dedication Creed) | §§29 and 30 | defends | credited, the same note |
| Philippopolis 343 (the Eastern bishops at Sardica) | §34 | defends | cut under rule A with a card note: the Council of Sardica deposed and anathematised their leaders by name (its encyclical, in Athanasius's Defence 49) |
| Sirmium 351, against Photinus | §38, and its anathemas again in §§39 to 61 | commends | credited, the same note |
| Nicaea 325 | §84 | approves | credited |
| Arius's letter to Alexander | De Trinitate IV 12 and 13, VI 5 and 6 | condemns | credited, rejected voice |

The caption Hilary sets over the Blasphemy names Hosius and Potamius; the volume's note says Hosius was forced to sign, and the title is given without names.

**Dates.** Quasten: De Trinitate written in exile, c. 356 to 360 (pp. 46-49); De Synodis early 359 (pp. 50-51); the Homilies on the Psalms after his return, c. 361 to 367 (pp. 56-59). The Exposition, the third part of the Fount of Knowledge, dedicated to Cosmas of Maiuma (bishop from about 743), before John's death about 754.

## Addendum (5.6a part 2, 7 Dec 2026): Gregory of Nyssa (NPNF2-05)

Sources: Quasten vol. III, read in the Spanish edition, *Patrología* II (BAC 1978; archive.org `QUASTENPatrologaII`), Gregory of Nyssa, pp. 282-331; the 1893 printing's Contents of Volume V (archive.org `niceneandpostnic05unknuoft`), which names each work's translator; Silvas, *Gregory of Nyssa: The Letters* (Brill, 2007), for the Pasquali numbers.

**Rule A.** Gregory was in communion when he wrote every work here: bishop of Nyssa from 372, deposed by an Arian synod in 376 and restored in 378, at the Council of Constantinople in 381, named by Theodosius's edict of 30 July 381 a standard of orthodoxy, and cited as an authority by Constantinople II and Pope Agatho. No council or pope condemned him or these works; Quasten (pp. 323-324) treats his apokatastasis as an error of speculation, not a condemned teaching. The other writers: Peter of Sebaste (his reply before Against Eunomius) and Basil (quoted), in communion; Eunomius, condemned by name at Constantinople II (553, anathema 11; Constantinople I's canon 1 names the Eunomians), whose whole paragraphs Gregory quotes to refute carry the rejected voice.

**Authenticity.** Quasten doubts none: On the Holy Trinity, to Eustathius, is Gregory's (Mercati; p. 289), Basil's Letter 189 being its shorter version; On the Faith is genuine but lacks its opening and close; On Pilgrimages and On Infants' Early Deaths, once doubted, are accepted; no letter here is rejected (the letter to Flavian, once Nazianzen's, is now agreed to be Nyssa's).

**Dates.** Quasten: Against Eunomius I c. 380, Books III to XII 381-383, Book II (the Refutation of Eunomius's Confession) 383 (p. 286); the Answer to Eunomius' Second Book c. 380-381 (p. 286); Not Three Gods probably 390, often dated 375 (p. 288); On Virginity 370-371 (p. 300); On the Making of Man 379 (pp. 293, 308); On the Soul and the Resurrection 379-380 (p. 290); the Great Catechism c. 385 (p. 291); Meletius 381 (p. 310); On the Baptism of Christ probably 383 (p. 308); On Pilgrimages c. 383 (p. 314). The volume's own table for the rest: On the Holy Spirit 377, To Eustathius 380, To Simplicius 375, On Infants 395.

## Addendum (5.6a, 4 Dec 2026): Chrysostom (NPNF1-13)

**Rule A.** Chrysostom's commentary and homilies alone; limit 2 passes them.

**Rule H.** Quasten (Spanish II, pp. 496 to 500): the commentary on Galatians, once a series of homilies, at Antioch after those on Corinthians (p. 496); the twenty-four on Ephesians at Antioch (p. 497); the fifteen on Philippians from the Constantinople years, against Baur's Antioch (p. 497); the twelve on Colossians at Constantinople in 399, just after Eutropius's fall (p. 498); the eleven on First and five on Second Thessalonians at Constantinople (p. 499); the eighteen on First and ten on Second Timothy, six on Titus and three on Philemon at Antioch (p. 500). None is doubted. Genuine.

## Addendum (5.6a, 4 Dec 2026): Chrysostom (NPNF1-14)

**Rule A.** Chrysostom's homilies alone; limit 2 passes them.

**Rule H.** Quasten (Spanish II): the eighty-eight homilies on John, shorter and more polemical than those on Matthew, "probablemente hacia el año 391", at Antioch (p. 488); the thirty-four on Hebrews in his last year at Constantinople, 403 to 404, published after his death from the shorthand notes of Constantine, a priest of Antioch (p. 500). Neither is doubted. Genuine.

## Addendum (5.6a part 2, 5 Dec 2026): Ephrem and Aphrahat (NPNF2-13)

Quasten does not treat the Syriac writers (his Spanish vol. II names Ephrem only in passing), so the sources are S. P. Brock's entries "Ephrem" and "Aphrahaṭ" in the *Gorgias Encyclopedic Dictionary of the Syriac Heritage* (2011, gedsh.bethmardutho.org), his *St. Ephrem: A Brief Guide to the Main Editions and Translations* (rev. 2012, syri.ac/brock/ephrem), and Beck's CSCO editions as Brock reports them. Gwynn's own dissertation and preface doubt none of the works (rule G: the edition's judgments first).

**Rule A.**

| Writer | Result | Basis |
|---|---|---|
| Ephrem the Syrian | include, every work | a Doctor of the Church (Benedict XV, *Principi Apostolorum Petro*, 5 Oct 1920, §22): limit 2 |
| Aphrahat | include | the Demonstrations date themselves: I to X 336/7, XI to XXII 343/4 (GEDSH). The Persian Church was then in communion; it declared its independence of Western bishops in 424 and took the Christology called Nestorian in 486. No council or pope names him; the Indexes were not searched for him this time (archive.org's search-inside returned nothing even for control terms on 5 Dec 2026, and their text was not downloaded without Carter's approval; his works were first printed in 1869). The 1907 *Catholic Encyclopedia* ("Aphraates") treats him as an orthodox witness. Presumed in communion. Not "bishop": Brock calls the later claim baseless |
| The inquirer whose letter precedes the Demonstrations | include, credited Anonymous | unknown writer, presumed in communion (Carter, 5 Dec 2026) |

**Rule H (Carter, 5 Dec 2026, accepting the recommendations).**

| Work | Label | Basis |
|---|---|---|
| Nisibene Hymns, Hymns on the Nativity, The Pearl (*De Fide* 81 to 87), Homily on Our Lord | genuine | GEDSH lists each among the genuine works; Burkitt (1901) likewise |
| Hymns for the Epiphany I to XII | disputed | Beck, their editor, holds only a few genuine (*Brief Guide*); Brock: "probably not by Ephrem, but nevertheless early"; Rouwhorst (*VC* 66, 2012) argues an older core is his |
| Hymns for the Epiphany XIII to XV | Pseudo-Ephrem | Beck's dialogue poems (*Soghyatha*) 6, 5 and 4: "None of these hymns is likely to be genuine Ephrem" (*Brief Guide*) |
| Homily On the Sinful Woman | disputed | Beck holds only its core genuine (GEDSH, *Brief Guide*) |
| Homily On Admonition and Repentance | disputed | no modern verdict; absent from GEDSH's and Burkitt's lists of genuine works |

Dates: Nisibene Hymns 350 to 373 (I to XXI 350 to 363, Gwynn after Bickell); The Pearl 363 to 373 (Edessa; *Brief Guide*, Chronology); Demonstrations as dated above. No other Church act found.

## Addendum (5.6a, 5 Dec 2026): Augustine (NPNF1-01)

**Rule A.** Augustine is a Doctor; limit 2 passes his letters, the earliest (386, before his baptism) included. The letters to him his collection keeps were checked writer by writer, from the letters themselves (NPNF1-01):

- Christians writing in communion, credited to them (Carter, 5 Dec 2026): Nebridius (Letters V, VI, VIII; baptized before his death, Confessions IX.3), Paulinus of Nola with his wife Therasia (XXV, XXX), Jerome (ten letters), Publicola (XLVI, cases of conscience "if a Christian…"), Dioscorus (CXVII; Augustine's reply, CXVIII, says Dioscorus places "in Christian doctrine alone" his hope of salvation), the tribune Marcellinus (CXXXVI), Evodius of Uzalis (CLVIII, CLXIII), and the emperors Honorius and Theodosius II's rescript against Pelagius and Caelestius (CCI).
- Pagans, left out: Maximus of Madaura (XVI), who defends the city's gods against "the arch-martyr Namphanio (oh horror!)"; Nectarius of Calama (XC, CIII), pleading for the town after its pagan festival's riot against the church, whom Augustine's XCI and CIV answer as a pagan; and Volusianus (CXXXV), who asks for answers to steady "my hesitating acceptance" of Christian teaching and was baptized only when dying, in 437 (the Life of Melania).

**Rule H.** No letter the volume translates is doubted. Letter LXXXVIII is the Catholic clergy of Hippo's, which Augustine is held to have written for them; it stays his. Genuine.

## Addendum (5.6a, 6 Dec 2026): Augustine (NPNF1-04)

**Rule A.** Augustine is a Doctor; limit 2 passes his works. The opponents his replies print to answer them are left out by rule A as writers (Faustus and Fortunatus, Manichaean teachers; Mani, the sect's founder; Petilian, Donatist bishop of Cirta). They stay only as the texts Augustine answers, credited to them, with the rejected voice (Decision log, "Opponents Augustine quotes at length", 5 Dec 2026). The bishops of the Council of Carthage (256), Cyprian among them, were in communion; their sentences on rebaptism carry the rejected voice because the Church did not follow them ("Cyprian and the Seventh Council of Carthage in On Baptism").

**Rule H.** Quasten III (Spanish, ed. Di Berardino, pp. 452-458) lists all ten works as Augustine's; none is doubted. Genuine.

## Addendum (5.6a, 7 Dec 2026): Augustine (NPNF1-05)

**Rule A.** Augustine is a Doctor; limit 2 passes his works. The Pelagians his replies quote to answer them (Pelagius and Caelestius, condemned by Pope Zosimus's Tractoria in 418, and Julian of Eclanum and the bishops of his letter to Thessalonica, deposed for refusing to subscribe it) are left out by rule A as writers. Their words stay only as the texts Augustine answers, credited to them, with the rejected voice (Decision log, "Opponents Augustine quotes at length", 5 Dec 2026, and "Opponents' quotations in NPNF1-05", 7 Dec 2026). Vincentius Victor, a layman in communion whose books on the soul Augustine corrects, is credited the same way ("Vincentius Victor in On the Soul and Its Origin", Carter, 7 Dec 2026).

**Rule H.** Quasten III (Spanish, ed. Di Berardino, pp. 460-467) lists all thirteen works as Augustine's; none is doubted. Genuine.

## Addendum (5.6a, 7 Dec 2026): Augustine (NPNF1-06)

**Rule A.** Augustine is a Doctor; limit 2 passes his works. The one excluded writer the volume quotes at length by name, Maximinus, the Arian bishop whom Sermon XC (Ben. 140) answers, stays only as the words Augustine answers, credited to him, with the rejected voice. The objections the volume reports without a writer's name, and the pagan authors Augustine quotes as witnesses (Cicero, Sallust, Virgil), stay his (Decision log, "Opponents quoted in NPNF1-06", 7 Dec 2026).

**Rule H.** Quasten III (Spanish, ed. Di Berardino, pp. 450, 451 and 475) lists the Sermon on the Mount and the Harmony of the Gospels as Augustine's; the ninety-seven sermons are the Benedictines' genuine sermons 51 to 147 on the New Testament. Genuine.

## Addendum (5.6a, 7 Dec 2026): Augustine (NPNF1-07)

**Rule A.** Augustine is a Doctor; limit 2 passes his works. No writer outside the Church is quoted at length by name in the Tractates on John, the homilies on 1 John or the Soliloquies; Arius, Photinus and Sabellius appear only in one-line paraphrases he answers, and the longer objections are unnamed, which stay his (Decision log, "Opponents quoted in NPNF1-06").

**Rule H.** Quasten III (Spanish, ed. Di Berardino, pp. 425, 472 and 473) lists all three works as Augustine's; none is doubted. Genuine.

## Addendum (5.6a, 7 Dec 2026): Augustine (NPNF1-08)

**Rule A.** Augustine is a Doctor; limit 2 passes his works. The Expositions quote no writer outside the Church at length by name. The Donatist council's sentence on the Maximianists (on Psalm LV) is Scripture the council applied (Romans iii. 15-17), unnamed in Augustine's text, and stays his, as Scripture an opponent quotes does; the longer objections are unnamed (Decision log, "Opponents quoted in NPNF1-06").

**Rule H.** Quasten III (Spanish, ed. Di Berardino, p. 474) lists the Enarrationes in Psalmos as Augustine's. Genuine.

## Addendum (5.6b, 4 Dec 2026): Anselm's Devotions (Webb, 1903) and Gaunilo

Webb translated from Gerberon's edition as Migne reprints it (PL 158; his introduction), which prints under Anselm's name meditations and prayers that are not his. F. S. Schmitt's critical edition (*S. Anselmi Opera omnia*, vol. III, 1946, after Wilmart's *Auteurs spirituels*, 1932) admits 19 prayers and 3 meditations; its apparatus gives each one's Gerberon number ("prius N"). Read on archive.org: Webb's volume (`devotionofsant00anseuoft`) and Schmitt vols. III to V (`sanselmicantuari03anse`, `04anse`, `05anse`).

**Rule H.** Anselm's: the Proslogion; Meditation II, "Terret me vita mea" (Schmitt Meditatio 1, prius II, vol. III p. 76); Meditation IV, "Anima christiana, anima de gravi morte resuscitata" (Meditatio 3, prius XI, p. 84); Prayer III, for friends (Oratio 18, prius XXIII, p. 71); Prayer IV, for enemies (Oratio 19, prius XXIV, p. 73); and the five letters (Epp. 13, 51, 264, 413, 414). Not Anselm's, absent from Schmitt: Meditation I, on the dignity and misery of human nature (Gerberon Med. I); Meditation III, against despair (Gerberon Med. VI); Prayer I, of praise and thanksgiving (Gerberon Or. XII); Prayer II, to the Holy Spirit (Gerberon Or. XIV, possibly John of Fécamp, unverified). Their authors are not established here; Wilmart's chapter on the meditations gathered under Anselm's name (*Auteurs spirituels*, pp. 173 ff.) and Benedicta Ward's introduction (1973) would settle them.

**Rule A.** Anselm (Doctor, 1720) passes by limit 2. Gaunilo, a Benedictine monk of Marmoutier near Tours in the eleventh century, wrote *Pro insipiente* against the Proslogion ([Britannica, "Gaunilo"](https://www.britannica.com/biography/Gaunilo)); no source read records a condemnation, excommunication or schism. He stays, under his own name.

## Addendum (5.6b, 4 Dec 2026): Henry Suso, the Little Book of Eternal Wisdom and the Life

**Rule H.** Both works are Suso's. The *Little Book of Eternal Wisdom* (*Büchlein der ewigen Weisheit*, about 1328–30) is his own; the 1910 volume sets before it Walter Hilton's "Parable of the Pilgrim" from the *Scale of Perfection* in Augustine Baker's abridgement, credited to Hilton as its own work, and its foreword is C. H. McKenna's and its translator's note anonymous (both left out). The *Life* (the *Vita*, the first book of the *Exemplar*, which Suso put together about 1361–62, a few years before his death in 1366) is written in the third person about "the Servitor"; it rests partly on notes his spiritual daughter Elsbeth Stagel, a Dominican nun of Töss, took of his conversations, which he says he found and revised. How much of the text is hers is disputed; the book itself and the critical tradition present it as Suso's redaction, so it is credited to him, with the dispute in the document's note (Catholic Encyclopedia, "Blessed Henry Suso"; the research for this PR, 4 Dec 2026).

**Rule A.** Suso was suspected in his lifetime for defending Meister Eckhart, and lost his lectorship after the Dominican chapter of 1330, but no Church act condemned either work, and neither was on the Index. Gregory XVI confirmed his cult in 1831. Hilton is already in the corpus (his *Scale* and *Treatise*). Nothing applies.

## Addendum (5.6b, 4 Dec 2026): Catherine of Genoa's Life and Doctrine (New York, 1907)

**Rule H.** The 1907 volume translates the *Vita e dottrina* tradition (Genoa, 1551). The Life was compiled after her death from the memoirs of her confessor Cattaneo Marabotto and her disciple Ettore Vernazza, and given its final shape by others, probably Battista Vernazza (von Hügel, *The Mystical Element of Religion*, 1908, as summarised by EBSCO Research Starters; Catholic Encyclopedia, "St. Catherine of Genoa", newadvent.org/cathen/03446b.htm; F. D'Alpa, *Caterina da Genova e i suoi biografi*, vol. 1, p. 13). The Spiritual Dialogue is not hers: von Hügel holds it the work of Battista Vernazza, c. 1547–50, a judgment the 1946 Sheed & Ward edition accepts (EWTN reprint, ewtn.com/catholicism/library/treatise-on-purgatory-9820); Bonzi (1960–62, as D'Alpa reports, p. 25) held its first part older. The Treatise on Purgatory is her teaching as her disciples recorded it; its authorship "has never been disputed" (EWTN), though its wording is not hers verbatim (D'Alpa, p. 18). Not confirmed: Groeschel's introduction to the Paulist volume (1979).

**Rule A.** The Holy Office examined her writings and found in them doctrine enough to prove her sanctity (Catholic Encyclopedia); she was beatified in 1675 and canonised in 1737. D'Alpa (p. 65) reports the works in the Spanish (1575, 1583–84) and Portuguese (1581) Indexes, never the Roman; the Holy Office's approval supersedes them. Nothing applies.

## Addendum (5.6b, 4 Dec 2026): John Tauler, The Inner Way (Hutton, 1901)

**Rule H.** Hutton's contents marks where each of his thirty-six sermons was first printed: Leipzig, 1498, the first edition, printed from Strasbourg manuscripts said to be contemporary with Tauler; Basle, 1521; or Cologne, 1543, whose editor, Peter Canisius (Noviomagus), added sermons found chiefly at St Gertrude's in Cologne (archive.org, innerwaybeingthi00tauluoft, contents; Hutton's introduction, "The Versions of Tauler's Sermons"). Modern scholarship (Vetter's edition, 1910, from the manuscripts) accepts the 1498 sermons as Tauler's: II, III, X, XI, XIV, XVI to XXV, XXXV, XXXVI, and the three Instructions on confession (Vetter 58 to 60). Of the others, Sermon V is Meister Eckhart's (DW Pr. 4), VII contains an Eckhart fragment, IX and XIII are Cologne additions of uncertain authorship, and I, IV, VI, VIII, XII, XV and XXVI to XXXIV, first printed at Basle, are pseudo-Tauler. Only the 1498 sermons and the Instructions are built (Carter, 4 Dec 2026).

**Rule A.** Tauler was a Dominican, never censured; the Holy Office's decree of 5 Feb 1688 concerns an Italian novena citing him, not his work (see the hit above). Nothing applies to the sermons built. Eckhart, whose propositions John XXII condemned (In agro dominico, 1329), is not built.

## Addendum (5.6b, 5 Dec 2026): John of Ruusbroec, The Adornment of the Spiritual Marriage, The Sparkling Stone, The Book of Supreme Truth

**Rule H.** All three are Ruusbroec's, in the Flemish of his own manuscripts (the Groenendaal codices), and none is doubted: the *Adornment* (*Die geestelike brulocht*, about 1335), *The Sparkling Stone* (*Vanden blinkenden steen*) and *The Book of Supreme Truth* (*Boecsken der verclaringhe*, also called the *Samuel*), which he wrote late in life to explain passages of the *Adornment* that had been misread. Underhill's introduction (1916) gives the same account.

**Rule A.** Jean Gerson criticised the third book of the *Adornment* (about 1400) as tending to pantheism; Jan van Schoonhoven, a canon of Groenendaal, defended it, and no Church act followed. Ruusbroec's works were never on the Index. Pius X confirmed his cult (beatification) in 1908. Nothing applies.

## Addendum (5.6b, 5 Dec 2026): Richard Rolle, The Fire of Love and The Mending of Life; The Cell of Self-Knowledge

**Rule H, Rolle.** *Incendium Amoris* (about 1343) and *Emendatio Vitae* (about 1348-1349) are Rolle's, in Misyn's English of 1434-1435, as Comper's edition shows from the manuscripts (Corpus Christi College, Oxford, 236; Additional 37790). The Office of Rolle printed before them, its Legenda and Miracles, was written by the nuns of Hampole about 1380-1383, in the hope of his canonization; it is about him, not by him, and is left out.

**Rule A, Rolle.** Rolle was never condemned; the office prepared for him was never authorised, and he was never canonized, but no Church act touches his works. Lollard writers later interpolated his English Psalter, a work not built here. Nothing applies.

**Rule H, the Cell.** Gardner's introduction (1910): Benjamin is an English version of Richard of Saint Victor's *Benjamin Minor*, "certainly prior to Walter Hilton" (Horstman), with a close of the translator's own, and is ascribed with the Epistle of Prayer, the Epistle of Discretion and the treatise of discerning of spirits to the author of *The Cloud of Unknowing*, with whose works they travel in the manuscripts; the Doctrines are Catherine of Siena's sayings (she died in 1380) as Raymond of Capua's *Life* (finished 1395) gives them, by way of Caxton; the Song of Angels is Walter Hilton's (died 1396). The third treatise, extracts from the book of Margery Kempe printed by Wynkyn de Worde, is left out as the spec says.

**Rule A, the Cell.** Catherine of Siena is a Doctor; Hilton, Richard of Saint Victor and the Cloud's author have no censure on record (Hilton and the Cloud are already in the corpus). Nothing applies.

## Addendum (5.6b, 5 Dec 2026): Mechthild of Magdeburg, The Flowing Light of the Godhead (Bevan's selections)

**Rule H.** *Das fließende Licht der Gottheit* is Mechthild's own, written about 1250 to 1282, its first six books as a Beguine at Magdeburg and the seventh at Helfta, gathered by her confessor Henry of Halle; it survives in Henry of Nördlingen's Alemannic version (Einsiedeln, Codex 277) and an earlier Latin translation. Bevan's titles are the book's chapter titles, as she says. Only her translated extracts are built; her own chapters about Mechthild are hers.

**Rule A.** Mechthild was never condemned; her book drew criticism in her lifetime, which she records, but no Church act. She died at Helfta about 1282 (some date her death to 1294); she is venerated as a saint without formal canonization. Nothing applies.

## Addendum (5.6b, 5 Dec 2026): Benson's Paradoxes of Catholicism (1913)

**Rule H.** The sermons are Robert Hugh Benson's own, preached in England, in New York in Lent 1912 and as a course in S. Silvestro in Capite, Rome, in Lent 1913, as his preface (Easter 1913) says; the book prints them "in a much abbreviated form".

**Rule A.** Benson, an Anglican clergyman, was received into the Catholic Church in September 1903 and ordained priest in 1904; the sermons are of 1912–1913, in his Catholic years, and he died in 1914. No Church act concerns the book. Nothing applies.

## Addendum (5.6b, 5 Dec 2026): Manning's The Grounds of Faith (1852; the ninth edition)

**Rule H.** The four lectures are Manning's own, given and published in 1852; the file is a later printing, the ninth edition, whose title page names him "Second Cardinal Archbishop of Westminster" (so after his creation as cardinal in 1875). CCEL's header gives "London: James Burns (1843)", the date of his Anglican sermons, which CCEL also holds; the text is the Catholic lectures.

**Rule A.** Manning was received into the Catholic Church on 6 April 1851, so the lectures fall in his Catholic years. He was Archbishop of Westminster from 1865 and a cardinal from 1875; no Church act concerns this work. His Anglican sermons (CCEL `manning_henry/sermons01` to `sermons04`, 1843 to 1850) are before his reception and are not built. Nothing applies.

## Addendum (5.6b, 5 Dec 2026): Benson's Lourdes (1914)

**Rule H.** The account is Robert Hugh Benson's own, of a visit to Lourdes in August 1908, written for the *Ave Maria* and reprinted as a book in 1914 with his preface (Lent 1914).

**Rule A.** Benson was received into the Catholic Church in September 1903; the visit and the book fall in his Catholic years, and the book carries a nihil obstat and an imprimatur (Southwark, 15 May 1914). No Church act concerns it. Nothing applies.

## Addendum (5.6b, 5 Dec 2026): Gibbons's The Faith of Our Fathers (1876; the 1917 edition)

**Rule H.** The book is James Gibbons's own, first published in December 1876, when he was Bishop of Richmond (the first preface is dated Richmond, 21 November 1876); he revised and enlarged it through its editions, and the file is the ninety-third (John Murphy, Baltimore, 1917), with his prefaces of 1879, 1895 and 1917.

**Rule A.** Gibbons was a Catholic all his life; he was Archbishop of Baltimore from 1877 and a cardinal from 1886. No Church act concerns the book. Leo XIII's letter *Testem Benevolentiae* (1899), addressed to him, concerns the opinions called "Americanism", not this work. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Rickaby's Moral Philosophy (1892; the fourth edition, 1918)

**Rule H.** The manual is Joseph Rickaby's own, a volume of the Stonyhurst Philosophical Series (first edition 1892; his prefaces of 1905 and 1918).

**Rule A.** Rickaby (1845–1932), an English Jesuit, was a Catholic all his life; the book carries the Society's and the diocese's nihil obstat, imprimi potest and imprimatur, and no Church act concerns it. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Belloc's Europe and the Faith (1920)

**Rule H.** The book is Hilaire Belloc's own (1920), his essay on the Faith as the soul of European history; the introduction states its thesis in the first person.

**Rule A.** Belloc was a Catholic from birth; no Church act concerns the book. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Campion's Ten Reasons (Rationes Decem, 1581), in Rickaby's English (1910)

**Rule H.** The *Rationes Decem* are St Edmund Campion's own, printed secretly at Stonor Park in 1581 and left in the benches of St Mary's, Oxford, at the Commencement of 27 June 1581, as Pollen's introduction to this edition relates. Rickaby's translation is the fifth into English (Pollen's note).

**Rule A.** Campion was martyred at Tyburn on 1 December 1581; he was beatified in 1886 and canonised in 1970 among the Forty Martyrs of England and Wales. No Church act concerns the book. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Belloc's The Catholic Church and History (1926)

**Rule H.** The book is Hilaire Belloc's own, a volume of the Calvert Series he edited (Macmillan, 1926); its editor's preface is "from the same pen".

**Rule A.** Belloc was a Catholic from birth; the book carries a nihil obstat and an imprimatur (New York, 16 September 1926), and no Church act concerns it. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Bede Jarrett's The Abiding Presence of the Holy Ghost in the Soul (1918)

**Rule H.** The chapters and preface are Bede Jarrett's own (preface dated New York, 11 February 1918); the encyclical the book prints first is Leo XIII's and is not built from this file.

**Rule A.** Jarrett (1881–1934), an English Dominican, was a Catholic all his life; the book carries the Order's nihil obstats and an imprimatur (New York, 21 March 1918), and no Church act concerns it. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Balmes's Protestantism and Catholicity Compared (1842–1844; the Baltimore edition, 1851)

**Rule H.** The book is Jaime Balmes's own, written in Spanish (*El protestantismo comparado con el catolicismo*, 1842–1844) and published in French at the same time; the English is Hanford and Kershaw's translation from the French (1849), revised for John Murphy's Baltimore edition (1851).

**Rule A.** Balmes (1810–1848), a Spanish priest, was a Catholic all his life. He submitted the book to ecclesiastical authority before publishing it, as its closing declaration says, and no Church act concerns it. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Poems of Gerard Manley Hopkins (Bridges's edition, 1918)

**Rule H.** The poems are Hopkins's own, first published after his death by Robert Bridges, who arranged them and numbered them 1 to 74 (the Project Gutenberg transcription stops at 72; 73 and 74 are added from the 1918 edition's scan); his notes give each poem's source and, where he knew it, its date.

**Rule A.** Hopkins (1844–1889) was received into the Church by Newman on 21 October 1866, while an undergraduate at Balliol, and entered the Society of Jesus in 1868. On the chronology of Bridges's notes, four poems were written before then, or cannot be shown to be written after it: the Early Poems, No. 1 (For a Picture of St. Dorothea), No. 2 (Heaven-Haven) and No. 3 (The Habit of Perfection, its first autograph dated 18 and 19 January 1866), and No. 52 (Summa, "a contemporary autograph … written when he was still an undergraduate"), "all dating about 1866". Hopkins himself burned what he had written before he became a Jesuit, Bridges reports. Only No. 3's first draft is dated before the reception; No. 1 is "(in 1866?)", No. 2 undated, and an undergraduate's year ran to the summer of 1867. The build leaves the four out under rule A, as Carter decided on 6 Dec 2026 (NEEDS-CARTER); the poems of 1876 to 1889 (Nos. 4 to 51, the Deutschland begun in the winter of 1875) and the unfinished poems and fragments (53 to 72) are from his life as a Catholic and a Jesuit. Of the fragments, Bridges dates 54, 58, 59, 64, 65 and 69 from 1876 to 1889; the undated ones (53, 55 to 57, 60 to 63, 66, 68 and 70 to 72) he places among the drafts of those years, some on the same sheets as dated poems (No. 71 with a draft of No. 45, No. 56 with 44 to 47), and none is among the undergraduate poems he lists. The papers left at his death (H) alone would not date them: Nos. 1 and 2 are among them too. No Church act concerns them.

## Addendum (5.6a part 2, 5 Dec 2026): Jerome (NPNF2-06)

Sources: Quasten vol. IV (ed. Di Berardino), read in the Spanish edition, *Patrología* III (BAC 1981; archive.org `QUASTENPatrologiaIII`, search-inside), pp. 270-295; Fremantle's prolegomena and headnotes in the volume; NPNF2-03 for Anastasius's letter on Rufinus.

**Rule A.** Jerome is a Doctor (Boniface VIII, 1298): limit 2. The writers whose letters the volume translates:

| Writer | Result | Basis |
|---|---|---|
| Damasus I, Anastasius I, Innocent I; Epiphanius of Salamis; Augustine; Pammachius and Oceanus | include, credited | in communion when they wrote |
| Theophilus of Alexandria (Letters LXXXVII, LXXXIX, XC, CXIII) | include, credited | never condemned; Letter CXIII kept (Carter, 5 Dec 2026) |
| Rufinus of Aquileia (Letter LXXX, his preface to the First Principles, 398) | include, credited | reconciled with Jerome in 397; Anastasius's letter to John of Jerusalem (401, NPNF2-03, pp. 432-433) is a private remark, his formal sentence names nobody, no synod tried him, and Chromatius, Paulinus of Nola and Gaudentius stayed in communion with him until 410 (Quasten pp. 292-293) (Carter, 5 Dec 2026) |
| Letters CXLVIII to CL (Pelagius to Celantia; On the Jewish Festivals; Procopius) | not built | only Fremantle's summaries; apocryphal (Quasten pp. 282-283, Fremantle p. 295) |

**Opponents quoted (Carter, 5 Dec 2026).** Jovinian (condemned by Pope Siricius, 390, and Ambrose's synod at Milan), Helvidius, Origen (Constantinople II, 553): the whole paragraphs predominantly in their words are credited to them in the rejected voice. Pelagius and Vigilantius are quoted only inside Jerome's sentences (no whole paragraph), which stay his. John of Jerusalem, in communion, is credited without the mark. The dialogue speakers Jerome wrote are not marked. Theophrastus and Seneca, quoted in support (Against Jovinianus I 47, 49), are cut with a note: not Christians.

**Dates.** Quasten: Life of Paulus 375-379, Hilarion 386-390, Malchus 390 (pp. 278-279); Against the Luciferians 382 or a little before, Against John of Jerusalem 397 (pp. 280-281); Against Vigilantius 406, Against the Pelagians 415 (pp. 282-283). Fremantle where Quasten gives none: Against Helvidius c. 383 (p. 334), Against Jovinianus 393 (p. 346). No Church act against Jerome or the writers kept.

## Addendum (5.6b, 6 Dec 2026): Francis Thompson's Poems (1893), Sister Songs (1895), New Poems (1897) and Selected Poems (1908)

**Rule H.** The poems are Thompson's own. Of Selected Poems, edited by Wilfrid Meynell after his death, only the six poems first collected there are built; The Kingdom of God was found among his papers when he died, as Meynell's note says.

**Rule A.** Thompson (1859–1907) was a Catholic all his life, and no Church act concerns his poems. Nothing applies.

## Addendum (5.6b, 6 Dec 2026): Coventry Patmore's The Unknown Eros (third edition, 1890) and Principle in Art (1889)

**Rule H.** Both books are Patmore's own: the odes of The Unknown Eros (1877), with Amelia and the other poems in the same verse he added to its third edition, and the essays of Principle in Art, printed in the *St. James's Gazette* and one in the *Fortnightly Review* and collected in 1889.

**Rule A.** Patmore (1823–1896) was received into the Church in Rome in 1864 (Gosse, *Coventry Patmore*, 1905). The nine odes he printed privately in April 1868, five of which stand in Book I of The Unknown Eros and four in Book II (Champneys, *Memoirs and Correspondence*, p. 243), are dated 1868 as Champneys dates them: Gosse's guess that some were written from his first wife's death (1862) rests, as he says, on no record of their dates, and Carter decided on 6 Dec 2026 to keep all nine (Decision log "Patmore's odes of 1868 (5.6b)"). The other odes are later; Amelia was written "in four days at the beginning of 1878" (Gosse), and Gosse counts "some seventeen odes, also subsequent to the Unknown Eros of 1877". Patmore's 1890 preface says the edition adds "all the other poems I have written" in that verse, which he took up in the odes. The essays of Principle in Art were written for the papers in the 1880s; "Architectural Styles" restates, as it now stands, principles he had first set out some thirty years before. The poet's Angel in the House, before his reception, is not built. No Church act concerns either book. Nothing applies.

## Addendum (5.6b, 7 Dec 2026): Balmes's Fundamental Philosophy (1846; Brownson's translation, 1856)

**Rule H.** The work is Jaime Balmes's own, written in Spanish (*Filosofía fundamental*, Barcelona, 1846); the English is Henry F. Brownson's translation from the Spanish (New York, D. & J. Sadlier, 1856, two volumes), published with an introduction by his father, Orestes A. Brownson, which the build leaves out as an editor's matter.

**Rule A.** Balmes (1810–1848), a Spanish priest, was a Catholic all his life, and no Church act concerns the work. Nothing applies.
## Addendum (5.6a part 2, 7 Dec 2026): Vincent of Lérins and John Cassian (NPNF2-11)

Sources: Quasten vol. IV (ed. Di Berardino), read in the Spanish edition, *Patrología* III (BAC 1981; archive.org `QUASTENPatrologiaIII`), John Cassian, pp. 615-628, and Vincent of Lérins, pp. 662-668; the volume's title pages (Heurtley for Vincent, Gibson for Cassian).

**Rule A.** Neither is a Doctor; both were in communion when they wrote, and no council or pope condemned either by name or any of these works.

| Writer and work | Result | Basis |
|---|---|---|
| John Cassian: Institutes, Conferences, On the Incarnation (c. 420 to 430) | include | priest at Marseilles, ordained deacon by Chrysostom; "venerated as a saint at once in East and West" (p. 616). The Gelasian Decree lists his works among the *apocrypha* (p. 620, probably for Conference XIII and his teaching on lying), but rule A does not count it. The Second Council of Orange (529, confirmed by Boniface II) condemned propositions on grace and names no writer or work. Quasten (pp. 626-627) calls the label "semi-Pelagianism" a seventeenth-century one, "poco acierto", and Cassian's view a "mitigated Augustinianism", unhappy in its wording: in Conference XIII he says God inspires the first good will (XIII 3) and also speaks of a beginning of good will that God then helps (XIII 8, 11) |
| Vincent of Lérins: the Commonitory (434) | include | priest of Lérins, died before 450 (p. 663). The reading of the Commonitory as aimed at Augustine (Vossius 1618, Noris 1673) is not a condemnation; Quasten reports it answered (Madoz's discovery of Vincent's *Excerpta* from Augustine; Griffe; O'Connor showed the *Objectiones Vincentianae* are not his, pp. 667-668). Vatican I's *Dei Filius* took its last sentence from chapter 23 (p. 668) |
| Ambrose, *On the Christian Faith* III, quoted in Commonitory, Chapter V (one paragraph, 93.6% his words) | include, credited | a Doctor |
| Leporius, his recantation to the bishops of Gaul (c. 418), quoted in On the Incarnation I.5 (one paragraph, 86% his words) | include, credited | written after his reconciliation in Africa |
| Augustine, on God born of men and his Letter to Volusianus, quoted in On the Incarnation VII.27 (one paragraph, 69% his words; Rufinus's sentence before it, 9%, stays in the paragraph) | include, credited | a Doctor |

Pope Sixtus III's words in Commonitory XXXII are 55.5% of their paragraph inside quotation marks, but 48% without Vincent's aside within them, and the paragraph ends with his comment: it stays Vincent's. Celestine's (36%) and Cyril's (41%) paragraphs and the other Fathers in On the Incarnation VII 24 to 30 are under half (Augustine's paragraph in 27, at 69%, is credited to him above; his quotation of the Letter to Volusianus runs unclosed to the paragraph's end). Nestorius is quoted in On the Incarnation only inside Cassian's sentences, which stay his; no whole paragraph is mostly his words. The Conferences' abbots are Cassian's speakers and are not marked.

**Authenticity.** Quasten doubts none of the four works. Castor's letter to Cassian (PL 49, 53-54) is not authentic but is not in the volume; the *Objectiones Vincentianae* are lost and not his.

**Dates.** Quasten: the Institutes before the Conferences, both between 420 and 430 (p. 616), so the Institutes before the Conferences' first part, which followed Castor's death in 425 or 426: between 420 and 426; the Conferences' first part after Castor's death in 425 or 426, the second finished in 427, the third 428-429 (p. 619); On the Incarnation 430 (p. 621); the Commonitory 434 (p. 663).
## Addendum (5.6a, 7 Dec 2026): Aristides and the Scillitan martyrs (ANF IX)

Sources: Quasten vol. I, read in the Spanish edition, *Patrología* I (BAC 1961; archive.org `QUASTENPatrologaI`), Aristides of Athens, pp. 192-195, and the Acts of the Scillitan martyrs, p. 180.

**Rule A.** Aristides: "a man faithful in the profession of our religion" (Eusebius, HE IV 3, 3), an Athenian philosopher who addressed his Apology to Hadrian; no council or pope names him. The Scillitan Acts: the official record of the trial at Carthage, on 17 July 180, of Speratus and his companions (six tried; the sentence names twelve, all executed), the oldest dated Latin document of the African Church; an unknown recorder, presumed in communion. Include both.

**Texts.** The Apology survives complete only in the Syriac (translated about 350; the Sinai manuscript of the sixth or seventh century), and in Greek as reworked into the romance of Barlaam and Joasaph, which Dölger gives to John Damascene (Quasten p. 193); papyrus fragments of the original Greek cover chapters 5-6 and 15-16. The Syriac is built; the Barlaam Greek is not (one copy; provisional, 7 Dec 2026).

## Addendum (5.6a part 2, 7 Dec 2026): Sulpicius Severus (NPNF2-11)

Sources: Quasten vol. IV (ed. Di Berardino), read in the Spanish edition, *Patrología* III (BAC 1981; archive.org `QUASTENPatrologiaIII`), Sulpicius Severus, pp. 654-661, and Pelagius's works, pp. 561-563 (after G. Greshake, *Gnade als konkrete Freiheit*, Mainz 1972, pp. 311-312); Roberts's account in the volume.

**Rule A.** Sulpicius was born about 360, baptized perhaps about 389, and died between 420 and 425 (Quasten pp. 654-655): an adult convert, every surviving work written after his baptism (the Life of Martin 397, the letters 397-398, the Chronicle not finished before 404, the Dialogues after the Life). Gennadius (De vir. ill. 19) reports that late in life he kept silence as penance for having supported heretics (Roberts: the Pelagians); Quasten calls the report impossible to check, doubted by historians and apparently legendary, and no council or pope names him. Include.

| Work | Result | Basis |
|---|---|---|
| The Life of St. Martin, the three letters, the Dialogues, the Sacred History (Chronicle) | include, genuine | Quasten pp. 655-661 |
| Doubtful Letters III to VII (to Paul the bishop twice, to an unknown person twice, to Salvius) | include, as Pseudo-Sulpicius Severus, pseudonymous | spurious (Halm; Quasten p. 655: "otras siete cartas que le atribuye J. Clericus son espurias"); unknown writers, presumed in communion |
| Doubtful Letter II, to Claudia, on virginity (Halm, CSEL 1, 224-250) | exclude (limit 1) | Pelagius's: "Epistula de virginitate: CSEL 1, 224-250" among his certain works (Quasten pp. 562-563, after Greshake; so Plinval) |
| Doubtful Letter I, to Claudia, on the Last Judgment (CSEL 1, 219-223) | exclude (limit 1) | among the writings close to Pelagius: "Epistula ad Claudiam: CSEL 1, 219-233 [sic]" (Quasten p. 563, after Greshake) |

Pelagius and Caelestius were condemned by name by Pope Zosimus's *Epistula tractoria* (418). Carter decided on 7 Dec 2026 that any of the seven letters scholarship gives to Pelagius or his circle leaves, the rest labelled Pseudo-Sulpicius.
## Addendum (5.6a, 8 Dec 2026): Tertullian (ANF III)

Sources: Quasten vol. II, read in the Spanish edition, *Patrología* I (BAC 1961; archive.org `QUASTENPatrologaI`), Tertullian, pp. 546-616, and the Passion of Perpetua and Felicitas, pp. 179-181. Method: R1's for Tertullian (section 2): Quasten's chronology; a work stays only when written before his turn to Montanism, which Quasten puts about 207 (p. 546: "Hacia el año 207 pasó…"); one he does not date is excluded, as *On the Pallium* was.

| Work | Quasten's date | Result |
|---|---|---|
| Ad Nationes; Apology; The Soul's Testimony | 197 | include |
| Ad Martyras; De Spectaculis | 197 (or 202) | include |
| The Prescription Against Heretics | about 200, "en las mejores relaciones con la Iglesia católica" | include |
| Against Hermogenes | 200 | include |
| On Baptism; On Prayer | 198 to 200 | include |
| On Patience | 200 to 203 | include |
| On Repentance | 203 (the eruption of Vesuvius it mentions) | include |
| The Passion of Perpetua and Felicitas | 7 March 203; editor unknown, perhaps Tertullian | include, Anonymous |
| Against All Heresies (appended to the Prescription) | not Tertullian's; a summary of Hippolytus's Syntagma | include, Pseudo-Tertullian |
| The fragment on the execrable gods (after Ad Nationes) | not Tertullian's ("la diferencia de estilo") | include, Pseudo-Tertullian |
| Against Marcion | Book I 207; the whole about 212, with Montanist passages | exclude |
| On Idolatry; De Corona | 211 | exclude |
| To Scapula; Scorpiace; Against Praxeas | 212; 213; about 213 | exclude |
| On the Flesh of Christ; On the Resurrection of the Flesh | 210 to 212 | exclude |
| A Treatise on the Soul | after 203, about 210 to 213 | exclude |
| Against the Jews | not dated (chapters 9-14 an extract of Against Marcion by a compiler who later apostatized, Quispel) | exclude: not datable |
| Against the Valentinians | not dated | exclude: not datable |

## Files

- `datapipeline/registry/rule_a_R1.json`: 216 entries, as described above, and 16 more for Cyprian's correspondents since 3.1 (232).
- Build used: master adapters at `9f3e19e`, vendored sources from the main checkout (not committed).

## Addendum (5.6a, 8 Dec 2026): Bede (Ecclesiastical History, Sellar 1907)

Sources: Sellar's introduction and Bede's own last chapter (V 24) in the volume.

**Rule A.** Bede is a Doctor (Leo XIII, 1899): limit 2 passes his works. The History is his and finished in 731, as he says in V 24. The Continuation printed after its closing prayer is annals continued by a later hand; the editor's note over it reports Plummer's view that the entries for 731 to 734 may be Bede's own. It is left out with that note (provisional, NEEDS-CARTER).
## Addendum (5.6a, 8 Dec 2026): Jerome, Gennadius and Pope Anastasius I (NPNF2-03)

Sources: Quasten vol. IV, read in the Spanish edition, *Patrología* III (BAC 1981): Jerome's *De viris illustribus* compiled in 393 (pp. 268-269), the three books *Contra Rufinum* of 401 and 402 (pp. 282-283), Gennadius writing between 477 and 494 (pp. 307-308); the volume's notes.

**Rule A.** Jerome is a Doctor: limit 2 passes both works. Gennadius of Marseilles is named in no Church act and is presumed in communion. Anastasius I wrote as pope (399 to 401). Theodoret's History, Dialogues and Letters and Rufinus's works, also in the volume, wait for Carter's rule A call on both writers and are not built. Carter's call (9 Dec 2026, Decision log "Rule A: Rufinus, Socrates, Sozomen and Theodoret (5.6a)"): Rufinus's works before 401 are built; Theodoret's History, Eranistes and Letters 1 to 150 are built, his Counter-statements to Cyril's anathemas and the Ephesus dossier (letters 151 to 182) are not.

## Addendum (5.6a, 9 Dec 2026): Rufinus (NPNF2-03)

Sources: Quasten vol. IV, read in the Spanish edition, *Patrología* III (BAC 1981), Rufinus, pp. 291-298; Pope Anastasius I's letter to John of Jerusalem (401), printed in the volume.

**Rule A (Carter, 9 Dec 2026).** Anastasius wrote of Rufinus in 401 that "he is so completely separate from all part or lot with us, that I neither know nor wish to know either what he is doing or where he is living… it is for him to consider where he may obtain absolution": a pope separating him from communion by name (limit 1). R1's method: communion_end 401, and only his works written before it are kept. Quasten's dates: the translation of Pamphilus's Apology and De adulteratione 397-398, the De principiis 398, the Apology to Anastasius 400, the Commentary on the Creed 400 (p. 299), the Sentences of Sextus before 401 (p. 297) (kept); the Apology against Jerome and Origen's homilies on Psalms 36-38 401, the History of Eusebius 402-403, the Recognitions 406, Romans about 406, the Benedictions 408, Numbers about 410 (left out). NPNF's editor dates the Creed and the Sextus about 407–409 and 407 (his "307" is a misprint) and the Benedictions 398; R1's method follows Quasten, and the spec records the disagreement for Carter.
