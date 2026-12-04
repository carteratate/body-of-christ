# What else the corpus could hold: a sweep of every collection

Research, 29 November 2026, asked by Carter after the papal coverage plan
(`docs/corpus-cleanup/papal-coverage-plan.md`): find everything that would sensibly belong in any
collection and that the corpus neither holds nor plans. Nothing was built, vendored or published,
and no database was queried for this sweep.

Five read-only searches ran in parallel: a second pass on papal sources, and one each for Councils,
Roman Curia and Church law; the Fathers and the Middle Ages; theologians and spiritual writers from
1500; and the Bible and catechisms. Each compared its finds with `datapipeline/registry/works.json`,
the rights inventory's planned rows, the theologians candidates memo,
`corpus-expansion-candidates.md`, the scan-only memo, R1, R6, 5.0 and the 5.3 to 5.6c specs, and
lists only what none of them names.

What this file records is where each text is, its edition, translator and printing year, and the
rule questions it raises. It draws no legal conclusions. Where a printing after 1930 needs a
non-renewal search, the file says so and nothing more; the searches' results, where any were run,
are kept privately with the rest of the rights research, as the plan requires.

Marks: **V** verified in this sweep (the scan, file or page was seen; for Internet Archive items,
usually the item's metadata and often its OCR text), **I** inferred or from memory. Sizes are
measured where marked, otherwise estimated at about 350 words a printed page.

## Summary

- **There is a great deal to add.** Counting only texts with a usable
  English edition found this week, the candidates come to roughly **50 to 60 million words**,
  against about 10 million in the corpus now. A further 25 million or so sit behind scope decisions
  (the Catholic Encyclopedia, Butler's *Lives*, Guéranger's *Liturgical Year*, Brownson's *Works*),
  which decision 7 now recommends taking in.
- **Most of it is already typed or already on disk.** The largest single block, about 45 million
  characters of Augustine, Jerome, Hilary, Athanasius, John Damascene, Ephrem, Cassian and others,
  is CCEL ThML in the format the Fathers adapter already reads; two of those volumes (NPNF2 4 and
  13) are already vendored. Most of the rest is Internet Archive scans for the OCR tool (1.2f).
- **The gaps that matter most are Doctors of the Church.** The corpus has nothing at all from
  Jerome, Hilary, Cyril of Alexandria, Ephrem, John Damascene, Bede or Peter Canisius, and only
  fragments of Augustine and Athanasius, while public-domain English for each exists.
- **The Catechism names texts the corpus lacks.** Among them: 1 Clement chapter 61 (CCC 1900; the
  live ANF1 text stops short of it, V), Ambrose's *De Sacramentis* (cited 8 times), Augustine's
  Sermon on the Mount, Tractates on John and Expositions of the Psalms, Gregory's *Moralia*,
  Damascene's *Orthodox Faith*, Irenaeus's *Demonstration*, Newman's *Letter to the Duke of Norfolk*
  (CCC 1778) and *Discourses to Mixed Congregations*, and John of the Cross's *Maxims*.
- **Size is not a constraint (Carter, 29 November 2026).** TheoCorpus's point is to hold as much as
  can lawfully and faithfully be held. Qdrant is being scalar-quantized, about four times the
  vectors per GB of RAM, and later limits are met when they arrive. So the recommendations below
  take in everything that passes the inclusion rules, and the order of work, not a cap, is the
  question.
- **The papal second pass found a new kind of source:** digitised Catholic newspapers of the 1860s
  to 1900s printed papal letters in English within weeks, including five of the Pius IX documents
  held under ADR 0001.

## 1. Papal documents: the second pass

Added to the papal coverage plan's section 3 (sources beyond vatican.va).

**New sources**

| Source | Years | Access | Use |
|---|---|---|---|
| Catholic News Archive (Catholic Research Resources Alliance): *Catholic Telegraph* (Cincinnati, 1831–), *Northwestern Chronicle* (St Paul, 1866–), *Catholic Universe*, *The Monitor* (San Francisco), *Pittsburgh Catholic*, NCWC News Service and others | 1831–today | Firecrawl (plain curl is refused); `&f=XML` returns article OCR text | The best route for Pius IX's letters of the 1850s to 1870s, which these papers printed in English within weeks |
| Chronicling America (Library of Congress), including the Catholic *Morning Star and Catholic Messenger* (New Orleans, 1868–) | to 1963 | loc.gov JSON API | Slow, weak OCR; for texts printed in full in secular papers too |
| Dudley Wright, *Roman Catholicism and Freemasonry* (Rider, London, 1922) | 1922 | IA `romancatholicism0000dudl`, open | The anti-Masonic bulls of Clement XII, Benedict XIV, Pius VII and Leo XII in English |
| Priests of the Sacred Heart pamphlets (Hales Corners) | 1960s–70s | IA, Boston College collection | Reprints of *L'Osservatore Romano*'s English |
| Not reachable: Trove (needs a free API key, which would open Australia's Catholic papers from 1850), Google Books (no quota), Welsh Newspapers, *The Tablet*'s archive (subscription) | | | |

**Documents found**

| Document | Where | Printed | Evidence |
|---|---|---|---|
| Pius IX, *Ubi Nos* (1871), held under ADR 0001 | *Northwestern Chronicle*, 24 Jun 1871, p. 5 | 1871 | V, read in full |
| Pius IX, *Beneficia Dei* (1871), held | *Morning Star*, 26 Nov 1871, p. 3; *Northwestern Chronicle*, 8 Jul 1871 | 1871 | V (Morning Star); snippet |
| Pius IX, *Saepe Venerabiles Fratres* (1871), held | *Northwestern Chronicle*, 23 Sep 1871 | 1871 | snippet |
| Pius IX, *Quartus Supra* (1873), held | *Catholic Telegraph*, 10, 17, 24 Apr 1873 (serialised) | 1873 | snippet; completeness unchecked |
| Pius IX, *Omnem Sollicitudinem* (1874), held | *Catholic Telegraph*, 23 Jul 1874 | 1874 | snippet |
| Leo XII, *Quo Graviora* (1825), held | Wright 1922, ch. VII; a different translation from the held one | 1922 | V, compared paragraph by paragraph |
| Pius IX, *Incredibili* (1863), held | *Catholic Telegraph*, 11 Nov 1863 | 1863 | snippet; may be a report, not the text |
| Pius X, *Tra le Sollecitudini* (1903), with the letter to Cardinal Respighi | *The Monitor*, 30 Jan 1904 (all 29 sections, V); *Catholic Telegraph*, 21 Jan 1904 | 1904 | V |
| Leo XIII, *Orientalium Dignitas* (1894) | *Catholic Telegraph*, 3 Jan 1895 | 1895 | snippet; may be a summary |
| Paul VI, *Divinae Consortium Naturae* (1971) | Priests of the Sacred Heart pamphlet, from *L'Osservatore Romano*'s English, IA `paulvisapostolic00cath`; *The Pope Speaks* 16 (1971) | 1971 | V (pamphlet) |
| Paul VI, *Petrum et Paulum* (1967) | *The Pope Speaks* 12 (1967), pp. 136–143 (index only) | 1967 | index |

Not found in full: Pius X's *Notre Charge Apostolique* (1910) and Benedict XV's peace note (1917).
The held Pius IX letters of the 1840s and 1850s, and the Irish ones, are probably in the Irish press
and *The Tablet*, neither open. A trap for R8's list: Internet Archive's "Boyne Archives" items
(`AAS-…-boyne-english`) are recent machine translations catalogued under the source's year.

## 2. Councils

| Candidate | Date | Source | Size | Notes |
|---|---|---|---|---|
| Ancyra, Neocaesarea, Gangra, Antioch, Laodicea (canon 60 is a canon of Scripture) | 314–c.380 | Percival, NPNF2 vol. 14, **already vendored** (`sources/councils/npnf214.xml`) | about 51,000 words with Percival's notes | Not planned; 5.0 took only Serdica and the African code from Percival. Councils, marked regional |
| Quinisext (Trullo), 102 canons | 692 | the same | about 32,000 | Not planned. The Decision log already relies on its canon 2. Some canons the West never received, so it needs a label |
| Constantinople under Nectarius (394), Carthage under Cyprian (256) | | the same | about 3,000 | Carthage 256's rebaptism position was later rejected: a note |
| The canonical epistles (Dionysius, Peter of Alexandria, Gregory Thaumaturgus, Athanasius, Basil, Gregory of Nyssa and others) | | the same, `xvii` | about 15,000 | Church Fathers rather than Councils; check against Basil (5.6a) |
| Constance: *Haec Sancta*, *Frequens*, session 40's reform decree | 1415–17 | Thatcher and McNeal, *A Source Book for Mediaeval History* (Scribner, 1905), nos. 171–173; IA `cu31924027781024` (V, read) | about 1,500 | A partial fix for council gap G6, not in any repo document. The same book prints Nicholas II's 1059 election decree |
| Westminster provincial synods I–IV and their synodal letters | 1852–73 | Guy, *The Synods in English* (St Gregory's, Stratford-on-Avon, 1886); IA `synodsinenglishb00cathiala` (V) | about 165,000 OCR words | Decrees rearranged under Guy's headings: an identity and rule G question |
| US pastoral letters of the provincial and plenary councils (Baltimore 1829–49, Plenary I–III 1852–84, Carroll 1792, the 1919 pastoral) | 1792–1919 | Guilday, *The National Pastorals of the American Hierarchy* (NCWC, 1923); IA `nationalpastoral00cath` (V) | about 145,000 | English originals. Guilday's introductions go under rule G. The Baltimore decrees themselves are Latin only |
| Regional councils to 787 (Elvira, Arles, Orange, Toledo and others) | | Hefele, *History of the Councils*, English, 5 vols (T&T Clark, 1872–96); vol. 5 already vendored | large | Fuller than Deferrari for Elvira, but the English sits inside commentary and not every canon is translated (V on a sample) |
| Synod of Diamper | 1599 | Geddes, *History of the Church of Malabar* (1694); IA `historyofchurcho00gedd` | | Protestant translator, contested synod: a caution, or leave out |
| The Synod of Bishops' final documents and messages (2008–2019 on vatican.va; 2024 on synod.va) | | vatican.va (V) | about 100,000 | Councils marked "synod", or Roman Curia: decision 5 |

## 3. Roman Curia

vatican.va's dicastery pages hold about 300 English documents the corpus neither has nor plans (V,
counted per index page). As the councils search noted, the LEV basis speaks of the Magisterium and
of texts taken from vatican.va, so bodies other than the DDF, and texts hosted on christianunity.va
or synod.va, wait on the LEV letter, as 5.3b's Biblical Commission and social Compendium already do.

| Body | English documents not in or planned | The most important |
|---|---|---|
| DDF | about 20 teaching texts beyond 5.3a's 60 (of 159 not vendored; the rest are out by 5.3a's scope) | *Venite ad me* (22 Oct 2026, about 29,000 words, the newest major document); the 1989 Profession of Faith and Oath of Fidelity (5.3a's adapter skips it as preliminaries); instruction on prayers for healing (2000); the Rosmini note (2001), which pairs with Denzinger's Rosmini entries; *carnis resurrectionem* (1983); responses on sterilisation (1975); ARCIC observations (1982, 1988); the 1966 notification ending the Index; the letter on exorcism (1985). About 20 notifications on named theologians (Küng, Curran, Boff, Schillebeeckx, de Mello, Dupuis, Sobrino and others) were out by 5.3a's scope and are worth a fresh decision |
| International Theological Commission | 30 (1969–2026), about 500,000 words | All. Carter deferred them on 28 Nov until the LEV answers |
| Divine Worship | 41 listed | *Liturgiam Authenticam* (2001), the Homiletic Directory (2014), *Musicam Sacram* (1967), the letter on bread and wine (2017). The GIRM is ICEL, dropped |
| Catholic Education | 26 | *The Catholic School* (1977), *Religious Dimension of Education* (1988), *Educational Guidance in Human Love* (1983), *Male and Female He Created Them* (2019) |
| Clergy | 8 | *General Directory for Catechesis* (1997, about 69,000 words), *Directory on the Ministry and Life of Priests* (1994), *Ecclesiae de Mysterio* (1997) |
| Consecrated Life | about 13 | *Essential Elements* (1983), *Fraternal Life in Community* (1994), *Starting Afresh from Christ* (2002), *Cor Orans* (2018) |
| Family | 43 | *Charter of the Rights of the Family* (1983), *Truth and Meaning of Human Sexuality* (1995), *Vademecum for Confessors* (1997), *Family, Marriage and De Facto Unions* (2000) |
| Social Communications | 24 | *Communio et Progressio* (1971), *Aetatis Novae* (1992), the ethics documents of 1997–2002 |
| Culture; Interreligious Dialogue | about 15 | *Dialogue and Proclamation* (1991), the New Age document (2003), *Via Pulchritudinis* (2006) |
| Justice and Peace; Cor Unum; Migrants; Health Care | about 15 substantive | *Erga Migrantes Caritas Christi* (2004), *World Hunger* (1996), *Towards a Better Distribution of Land* (1998) |
| Bishops; Causes of Saints; Christian Unity; Academy for Life; Penitentiary; Legislative Texts | a few each | *Apostolorum Successores* (2004); the Ecumenical Directory (1993, on christianunity.va); the 2017 instruction on relics. The Academy for Life is not magisterial |

The Biblical Commission's major works (*The Interpretation of the Bible in the Church*, 1993) have
no English on vatican.va.

## 4. Church law

- **The Eastern code stays blocked** (5.8): vatican.va has it in Latin only, and the one English is
  a copyrighted edition; nothing found changes that.
- **The 1917 Code has no clean English canon text** before 1931. Woywod (1925) and Augustine
  (1918–22) paraphrase the canons inside commentaries, so they could come in only as commentary,
  and under rule F the 1917 Code could only be history anyway.
- **On vatican.va, not planned:** *Dignitas Connubii* (2005, about 30,000 words); the Legislative
  Texts declarations on Communion for the divorced and remarried (2000) and on formal defection
  (2006); the DDF's procedural norms (reserved delicts 2021, the abuse vademecum 2020 and 2022, the
  privilege of the faith 2001); *Liturgiam Authenticam* (also under Curia).
- **Older interpretations in English** (*Canon Law Digest* vol. 1, 1934; Woywod's *Canonical
  Decisions*, 1933) are post-1930 printings.
- **Concordats** (the Lateran Pacts, 1929; Worms, 1122, in Thatcher and McNeal) are international
  agreements rather than Church law proper: low priority.
- The 45 pieces of papal legislation are in the papal coverage plan, phase 3.

## 5. Church Fathers (to about 750)

**Doctors and texts the Catechism cites first.** Most are CCEL ThML (V, body text measured with
notes removed).

| Author: works | Edition | Source | Size | Notes |
|---|---|---|---|---|
| **Athanasius**: the rest of NPNF2 vol. 4 (Against the Heathen, Four Orations against the Arians, De Decretis, De Synodis, the Apologies, Arian History, **Life of Antony**, Festal Letters (CCC), other letters) | NPNF2 4, Robertson 1892 | `npnf204.xml`, **already vendored** | about 2.2M characters, about 950 passages | Only On the Incarnation is in. Eusebius's letter inside it waits on the Eusebius check (below) |
| **Ephrem**: Nisibene Hymns, Hymns on the Nativity and Epiphany, The Pearl, homilies; **Aphrahat**'s Demonstrations | NPNF2 13, Gwynn 1898 | `npnf213.xml`, **already vendored** | about 0.7–0.85M | 5.6a left them out; a Doctor with nothing in the corpus |
| Ephrem, more: Rhythms against the Scrutinizers; Burgess's *Select Metrical Hymns*; Mitchell's *Prose Refutations* | Library of the Fathers 41 (Morris, 1847); Burgess 1853; Mitchell 1912–21 | IA, Pearse | about 1,100 pp. | Mitchell is Syriac with English: English only |
| **Augustine**, NPNF1 vols. 1 and 4–8: Letters (CCC); anti-Manichaean works (Morals of the Catholic Church, Reply to Faustus: CCC); anti-Donatist works; anti-Pelagian works (Spirit and the Letter, Nature and Grace, Grace and Free Will, Predestination of the Saints: CCC); **Sermon on the Mount** (CCC ×6); Harmony of the Gospels; Sermons on the NT; **Tractates on John** (CCC ×6) and on 1 John; **Expositions of the Psalms** (CCC ×9) | NPNF1, 1886–88 | CCEL | about 15M characters | Rejected-voice marking for the long quotations of Faustus, Fortunatus, Petilian and Pelagius |
| **Jerome**: Letters (CCC), Lives of Paul, Hilarion and Malchus, On the Perpetual Virginity of Mary, Against Jovinian, Against Vigilantius, Against the Pelagians, Lives of Illustrious Men, Apology against Rufinus | NPNF2 6 and 3, 1892–93 | CCEL | about 2.7M | A Doctor with nothing in the corpus. His Commentary on Daniel (Archer, 1958) is a post-1930 printing |
| **Hilary**: On the Trinity, On the Councils, Psalm homilies | NPNF2 9, 1898–99 | CCEL | about 1.2M | A Doctor with nothing in |
| **John Damascene**: Exposition of the Orthodox Faith (CCC ×6); *On Holy Images* (CCC) with three Assumption sermons | NPNF2 9; Allies, 1898 | CCEL; IA `stjohndamasceneo00alliuoft` | 0.44M; 252 pp. | A Doctor with nothing in |
| **Clement of Rome**, 1 Clement complete | ANF 9, Keith 1896 | CCEL | 79K | The live ANF1 text lacks chapters about 57–63; **CCC 1900 cites ch. 61** (V) |
| **Tertullian**, ANF vol. 3 works of his Catholic years (On Prayer: CCC ×6; Apology: CCC ×3; On Baptism, On Repentance, Prescription against Heretics, On Patience and others) | ANF 3, 1885 | CCEL (not vendored) | about 0.9M for the core | Each needs R1's dating; the later works are likely out. *Passion of Perpetua and Felicity* (ANF 3) too |
| **Irenaeus**, *Demonstration of the Apostolic Preaching* (CCC ×4) | Robinson, SPCK 1920 | CCEL, IA | about 100 pp. | Strip Robinson's introduction |
| **Ambrose**, *De Sacramentis* (CCC ×8) | Thompson and Srawley, SPCK 1919 | IA | 160 pp. | The 1919 title says "by an unknown author": credit Ambrose as the Catechism does, with a certainty label |
| Ambrose, letters, complete (91) | Library of the Fathers 45, 1881 | IA, Pearse | 556 pp. | NPNF has a selection only |
| **Gregory the Great**: *Moralia on Job* (CCC ×3); *Dialogues* (CCC 1031) | Library of the Fathers 18, 21, 23, 31 (1844–50); the 1608 version, ed. Gardner 1911 | IA, Pearse | about 2,300 pp.; 380 pp. | |
| **Cyril of Alexandria**: Commentary on John (CCC); Commentary on Luke (CCC); *Five Tomes against Nestorius*, *That Christ is One* | Library of the Fathers 43, 47, 48 (1874–85); Payne Smith 1859 | IA, Pearse | about 2,800 pp. | A Doctor with nothing in. Nestorius quoted: mark the voice |
| **Benedict**, the Rule (CCC 347) | Hunter Blair 1906/1914, or the 1638 version (1875) | IA | small | CCEL's copy is Verheyen's 1949 edition: prefer a pre-1931 printing |
| **Basil**, Ascetic Works (CCC); Address to Young Men | Lowther Clarke, SPCK 1925; Padelford 1902 | IA, Pearse | 374 pp. | |
| **Chrysostom**, *Four Discourses on Lazarus* (CCC 2446) | Allen, 1869 | Pearse | small | Not in NPNF |
| **Gregory of Nyssa**, NPNF2 5 (Great Catechism: CCC; On the Holy Spirit; On Virginity; Making of Man; Soul and Resurrection; letters); Life of Macrina | NPNF2 5, 1892; Lowther Clarke 1916 | CCEL, Pearse | about 2.4M | |
| **John Cassian**, Institutes and Conferences (CCC); **Vincent of Lérins**, *Commonitory* | NPNF2 11, 1894 | CCEL | about 1.9M | |
| **Bede**, *Ecclesiastical History* | Sellar, 1907 | CCEL | about 0.74M | A Doctor with nothing in |

**Other Fathers.** Aristides' Apology, the Scillitan martyrs and other ANF 8–9 remains; Sulpicius
Severus (Life of Martin, Dialogues); Optatus against the Donatists (1917); Pacian's letters;
Possidius's Life of Augustine (1919); Palladius's *Lausiac History* (1918) and *Dialogue on
Chrysostom* (1921); Budge's *Paradise of the Holy Fathers* (1907); Pseudo-Macarius's *Fifty
Homilies* (1921); Egeria's *Pilgrimage* (1919); Sarapion's prayer book (1899); the *Didascalia*
(1903); Eugippius's Life of Severinus (1914); Salvian (1930); Gregory of Tours's *History of the
Franks* (Dalton 1927); Patrick's *Confession* (White 1918); Adomnán's *Life of Columba* (1874);
Boethius's *Theological Tractates* (Loeb 1918, English side); Eusebius, Socrates, Sozomen and
Theodoret's Church histories (NPNF2 1–3); Rufinus and Gennadius (NPNF2 3).

**Rule questions in these sources.**

- **Out already by the rules:** Origen's works in ANF 9, Tatian's *Diatessaron*, the Excerpts of
  Theodotus, the Gospel of Peter, the Pseudo-Isidorian decretals in ANF 8, the Clementine
  Recognitions and Homilies, Theodore of Mopsuestia, Nestorius, Theodoret's counter-statements to
  Cyril, *Barlaam and Josaphat* (rule C).
- **Need an R1 decision:** Eusebius (the letter to Constantia at Nicaea II; the Decision log already
  says he is checked before 5.6b), Rufinus (Anastasius's letter), Palladius, Pseudo-Macarius (the
  Messalian question), Jacob of Serugh, the compiler of Budge's *Paradise*, Isaac of Nineveh (the
  Catechism calls him "St Isaac"; his 1923 English was not found), and Tertullian's ANF 3 works by
  date.
- **No pre-1931 English found:** Peter Chrysologus (CCC ×4), Columbanus, Caesarius, Fulgentius,
  Maximus the Confessor, Ambrose on Luke, Gregory's Gospel homilies, Augustine's seasonal sermons,
  Guigo II's *Ladder* (CCC 2654). The Fathers of the Church and Ancient Christian Writers series
  (1946–63) are leads for non-renewal searches.

## 6. The Middle Ages (Theology & Spirituality)

| Author: work | Edition | Source | Size | Notes |
|---|---|---|---|---|
| **Bernard**, Advent and Christmas sermons including *Missus est* (CCC) | Washbourne 1909 | IA | 186 pp. | |
| Bernard, *Twelve Degrees of Humility and Pride*; Eales's *Life and Works* vols. 1–3 (letters) | SPCK 1929; Hodges 1889 | IA | 142 pp.; about 1,450 pp. | Vol. 4 (Canticle) already planned |
| **Aquinas**, *Apology for the Religious Orders*; *The Religious State* | Procter, 1902 | IA | 506 + 184 pp. | The Summa contra Gentiles is already planned |
| **Bonaventure**, *Holiness of Life* | Costello, Herder 1923 | IA | 154 pp. | |
| Tauler, *Sermons and Conferences* (a full year) | Elliott, Washington 1910 | IA | 822 pp. | Authenticity of single sermons (rule B) |
| Angela of Foligno, *Book of Divine Consolation* | Steegmann 1908 | IA | 322 pp. | Recorded by Brother Arnaldo: label |
| The *Cloud* author's other treatises | McCann, 1924 | IA | 474 pp. | Strip Baker's commentary |
| Ruusbroec, *Kingdom of the Lovers of God*; Rolle, *Form of Perfect Living*; Nicholas of Cusa, *Vision of God*; Mechthild of Hackeborn; the *Ancrene Riwle*; Thomas à Kempis's other works; Bernardine of Siena's sermons | 1853–1928 | IA | about 2,000 pp. | |
| Ramon Llull, *Book of the Lover and the Beloved*, *Blanquerna* | Peers 1923, 1926 | IA | 670 pp. | Rule A question: the 1376 condemnation |
| The *Golden Legend* | Caxton's text, ed. Ellis, 1900 | IA, 7 vols | about 2,500 pp. | Legendary content: a scope call |
| Aelfric's homilies, Prudentius's hymns, Neale's Eastern hymns | 1844–1905 | IA | | Low priority |

Still without public-domain English: Peter Damian, Albert, Gregory of Narek; Hildegard has a 1914
lead (Steele) not found online.

## 7. Theologians and spiritual writers, 1500 to today

About 150 works not in any list, most of them open Internet Archive scans (V for the item, not yet
for each title page).

**Doctors of the Church**

- **Teresa of Ávila:** *Minor Works* (Stanbrook, 1913); the *Relations* and *Maxims* (Lewis's text,
  1911).
- **John of the Cross:** the Instructions, Letters, Maxims and Poems in Lewis's vol. II (1864),
  already vendored for the four treatises; the Catechism cites the *Maxims*.
- **Francis de Sales:** *The Catholic Controversy*, *Letters to Persons in Religion*, *Mystical
  Explanation of the Canticle* (with Jane de Chantal's *Depositions*), from Mackey's *Library*
  (1886–1910); also Camus's *Spirit of St Francis de Sales* (credited to Camus).
- **Alphonsus Liguori:** *History of Heresies* (Mullock, 1847); Centenary vol. XVI, *Abridged
  Sermons* (an open scan R6 thought missing); the Sunday sermons (Duffy); the *Divine Office*
  commentary.
- **Robert Bellarmine:** *The Seven Words on the Cross* (1877); *De Laicis* (Fordham, 1928);
  *Commentary on the Psalms* (Dublin, 1866); *An Ample Declaration of the Christian Doctrine* (his
  catechism, 1604, EEBO-TCP keyed text).
- **Peter Canisius:** *A Sum of Christian Doctrine* (1592–96 or 1622; a title-page check needed).
- **John of Ávila:** *Audi, filia* (1620).
- **Newman:** the *Letter to the Duke of Norfolk* (CCC 1778) and *Letter to Pusey*; *Discourses to
  Mixed Congregations* (CCC); *Difficulties of Anglicans* I; *Present Position of Catholics*;
  *Sermons on Various Occasions*; *Meditations and Devotions*; *Office and Work of Universities*;
  *Historical Sketches* (each essay dated under rule A).
- **Thérèse:** *Thoughts* (1914–15, selections).
- **Lawrence of Brindisi:** no English found.

**Saints and spiritual classics, 1500–1930.** Luis of Granada (*Memorial*, *Of Prayer*); La Puente
(*Meditations*, 6 vols, 1852); Blosius (four Wilberforce translations); Peter of Alcántara
(*Golden Treatise*); Surin; Grou (three works); Lessius; Nieremberg (two); Drexel; Segneri; Bona;
Bourdaloue; Massillon; Claude de la Colombière; Margaret Mary's *Autobiography* (1930); Paul of the
Cross; Leonard of Port Maurice; de Montfort's *Secret of Mary*; Eymard; de La Salle; Francis
Xavier's letters (from Coleridge, letters only); Charles de Foucauld (1930); Marmion's *Christ the
Ideal of the Monk* and *Sponsa Verbi*; More's *Four Last Things*; Southwell; Campion's *Ten
Reasons*; Persons's *Christian Directory* (the Catholic editions); Lambertini's *Heroic Virtue*;
Scaramelli's *Directorium Asceticum*; Seton (from her reception); and the manuals of prayer and
mystical theology that would fill the gap Tanquerey's hold leaves: Poulain's *Graces of Interior
Prayer* (1910), Saudreau, Farges, Devine.

**Nineteenth- and twentieth-century writers.** Faber (six more works), Manning (three Catholic
works), Wiseman, Ullathorne, Hedley, Gibbons (*Faith of Our Fathers*), Brownson (*The Convert*),
Hecker, R. H. Benson, Knox (pre-1931), Chesterton (*Outline of Sanity*, *Resurrection of Rome*),
Belloc, Maritain (pre-1931 translations), Sheen (*Life of All Living*, 1929), Karl Adam, de la
Taille, Vonier (six works), Goodier, Bede Jarrett, Raoul Plus, Mercier, McNabb, Chapman, and the
poets Hopkins, Patmore and Thompson.

**Manuals and related works.** Hunter's *Outlines of Dogmatic Theology*; Wilhelm and Scannell
(after Scheeben); Slater's *Moral Theology*; Wilmers; Spirago and Clarke's *Catechism Explained*;
Devivier's and Schanz's apologetics; Gihr on the Mass; Tixeront's and Otten's histories of dogma;
Gaume; Deharbe; Goffine; Challoner's *Catholic Christian Instructed*; Fortescue on the Mass and on
the Eastern Churches (the only pre-1931 English on Eastern Catholics found); John A. Ryan on the
living wage; Donoso Cortés; de Maistre; Balmes; Mercier's and Rickaby's philosophy; Rosmini's
*Maxims* and *Origin of Ideas*.

**Rule questions:** Rosmini's *Five Wounds* (placed on the Index in 1849; whether the 2001 note
reaches it is unestablished); Hecker (named as the occasion of *Testem Benevolentiae*, not
condemned by name); Mary of Ágreda's *Mystical City* (an Index history); Emmerich's *Dolorous
Passion* (written by Brentano); translations by Anglican or Protestant translators (Grou's *Hidden
Life*, Bona, Lapide, Bourdaloue 1806), as R6 settled for the *Spiritual Combat*; convert dating for
Seton, Manning, Brownson, Hecker, Benson, Knox, Chesterton and Maritain. Already out: Lamennais,
Döllinger's *Janus*, Fleury's *Historical Catechism* (Index, 1728).

## 8. Bible and catechisms

**Bible.** WEB-C already has all 73 books, so the gap is a second translation, not coverage.

| Candidate | Edition | Source | Notes |
|---|---|---|---|
| **Douay-Rheims, Challoner revision** | Murphy, Baltimore, 1899 | eBible `engDRA`, clean USFM marked public domain, 73 books, 35,811 verses, about 890,000 words (V) | The only complete, typed second Catholic Bible. Needs book-name and Vulgate-psalm maps, and a translation filter so it does not double every Bible hit (PR #525 keeps the event for that) |
| Confraternity New Testament | CCD, 1941 | typed transcription online | A post-1930 printing: non-renewal search needed. The US standard 1941–70. Its notes are rule G |
| Kenrick's revision; Lingard's Gospels; the Westminster Version's pre-1931 fascicles | 1836–1915 | IA scans | Text only (notes are rule G) |
| Not usable | Knox, Spencer 1937, the CPDV (no Church approval) | | |

**Commentaries,** all for Theology & Spirituality with genre `commentary`, as the Catena Aurea is:
Cornelius à Lapide's *Great Commentary* (Mossman and Cobb, 1876–1908, 8 vols, about 2M words);
MacEvilly's expositions (1875–99); Callan's commentaries (1917–29); Maldonatus on Matthew (1888);
Bellarmine and Alphonsus on the Psalms; Knecht's *Practical Commentary* (1910); Rickaby's *Notes on
St Paul* (1898); and Haydock's commentary (1811–14; a typed 1859 text exists but needs checking
against a scan). Haydock raises a rule G question: it is a compiled commentary, but printed as notes
in a Bible edition.

**Catechisms.** The 5.5 spec named the Baltimore and Pius X catechisms out of scope; this sweep
found more, which makes it worth deciding as a class (decision 6):

- **Baltimore Catechism** Nos. 1–3 (1885, 1891) and Kinkead's *Explanation* (1891); the 1941
  revision (post-1930: non-renewal search needed).
- **Catechism of St Pius X**, Hagan's English (Dublin, 1910; Benziger 1928), the questions and
  answers only.
- Spirago and Clarke; Gaume's *Catechism of Perseverance* (1882–84, 4 vols); Deharbe (1863–1921);
  Butler (Ireland, 1775); the Douay Catechism (Turberville, 1649); Bellarmine's and Canisius's
  catechisms (Doctors); Bishop Hay; Gasparri's *Catholic Catechism* (1932, post-1930).
- Second translations of the Roman Catechism (Donovan 1829, Buckley 1852) add little.
- The *General Directory for Catechesis* (1997) belongs in Roman Curia.

**Reference works:** *Rome and the Study of Scripture* (the English counterpart of the *Enchiridion
Biblicum*, 1953–64 editions) overlaps the papal documents and Denzinger. The Catholic Encyclopedia
(1907–14) fits no collection today (decision 7).

## 9. Sizes

| Area | Candidates found | Words (rough) |
|---|---|---|
| Papal documents | the papal plan's 328, plus the printings in its section 3 and above | about 1.6M |
| Councils | regional councils, Constance, Westminster and US pastorals, synods | about 0.5M |
| Roman Curia and Church law | about 300 curial documents, the ITC, *Dignitas Connubii* and the procedural norms | about 2M |
| Church Fathers | CCEL volumes (about 45M characters) and the Internet Archive and Pearse texts | about 9M |
| Middle Ages | | about 2M |
| Theologians and spiritual writers | about 150 works | about 28M |
| Bible and catechisms | the Douay-Rheims, commentaries, catechisms | about 13–17M |
| **Total** | | **about 55–60M** |
| Behind scope decisions | the Catholic Encyclopedia (12–15M), Brownson's *Works* (about 5M), the *Liturgical Year* (about 3M), Butler's *Lives* (about 2.5M), Ágreda, the *Catholic Dictionary* | about 25M more |

For scale, the corpus is about 10M words in about 67,000 passages. At the corpus's averages, 55
million words is about 260,000 to 420,000 more passages. These figures are for planning batches
only; size is not a reason to leave anything out (Carter, 29 November 2026).

## Decisions

### Settled (Carter, 29 November 2026)

- **Size is not a constraint.** The aim is as much as possible; Qdrant is scalar-quantized (about
  four times the vectors per GB), and limits are dealt with when reached. Everything below that
  passes the inclusion rules is meant to come in; the lists are an order of work.

### For Carter

1. **Order of work.** Not a cap, only what goes first. **Recommended:**
   1. Texts already typed or already vendored that the Catechism cites: Athanasius and Ephrem from
      the vendored NPNF volumes, the full 1 Clement, Augustine's NPNF volumes, Jerome, Hilary,
      Damascene, Gregory of Nyssa, Cassian and Vincent of Lérins, Newman's two Catechism-cited
      works, John of the Cross's *Maxims*.
   2. Everything else on CCEL and Pearse (typed): the rest of NPNF and ANF that passes the rules,
      the Library of the Fathers volumes NPNF never reprinted, Bede, the Irenaeus *Demonstration*.
   3. The Douay-Rheims 1899, the Percival regional councils and Trullo, and the papal plan's phases.
   4. vatican.va curial documents as the LEV letter allows.
   5. Scans through the OCR tool, Doctors first (Cyril of Alexandria, de Sales, Alphonsus,
      Bellarmine, Canisius, Bernard, Gregory's *Moralia*), then the saints and spiritual classics,
      the manuals, the commentaries and the catechisms.
   Papal, Fathers and theologians work can run in parallel threads, as Phase 5 does now.
2. **Regional councils from Percival (already vendored): Ancyra, Neocaesarea, Gangra, Antioch,
   Laodicea and Trullo,** with Hefele's regional canons to 787, the Westminster synods and the US
   pastorals. **Recommended: all in**, in Councils marked regional, Trullo's non-received canons
   labelled.
3. **The Roman Curia beyond the DDF**, including the ITC and every dicastery's directories and
   instructions. **Recommended: add the question "does the basis cover the dicasteries' and
   commissions' documents on vatican.va?" to the LEV letter, and take all of them in as it allows;**
   add *Venite ad me* (DDF, October 2026) to the next Roman Curia PR now.
4. **The DDF's notifications on named theologians** (about 20: Küng, Curran, Boff, Schillebeeckx, de
   Mello, Dupuis, Sobrino and others), left out by 5.3a's scope. **Recommended: in**, in Roman Curia
   with a new genre `notification`. They are the Church's own judgments and answer "what did the
   Church say about X?".
5. **Synod of Bishops documents:** Councils marked "synod", or Roman Curia. **Recommended: Councils,
   marked synod.**
6. **Historical catechisms** (Baltimore, Pius X, Deharbe, Gaume, Butler, the Douay Catechism,
   Canisius, Bellarmine, Spirago). **Recommended: all in, in Catechism, each with a caution like the
   Roman Catechism's**; the 5.5 spec's "out of scope" line changes.
7. **Reference works.** Reconsidered now that size is no objection. **Recommended:**
   - The Catholic Encyclopedia (1907–14) and the *Catholic Dictionary* (1884) **in, as a new
     collection, "Reference"**, not ticked by default, so a reader asks for it. A new collection
     needs a key in `constants.py`, the web mirror, a colour token and a constraint migration (CLAUDE.md
     §15). Each article's contributor is checked under rule A as any author is; bibliographies are
     apparatus under rule G.
   - Butler's *Lives of the Saints* and the *Golden Legend* in Theology & Spirituality with a new genre
     `hagiography`, the *Golden Legend* labelled as legend.
   - Guéranger's *Liturgical Year* in Theology & Spirituality as `commentary`; the liturgical texts it
     quotes stay inside it as quotations.
   - Brownson's *Works*, essay by essay from his reception (rule A dating).
8. **A second Bible translation** (the Douay-Rheims 1899), and the Confraternity New Testament after
   its renewal search. **Recommended: yes, with a translation choice in search**, so readers who want
   the traditional Catholic English get it without doubling every result.
9. **Scope inside Theology & Spirituality.** **Recommended: philosophy (Mercier, Balmes, Rosmini),
   social teaching (Ryan), history and apologetics (Belloc, Fortescue, Tixeront, Hefele) and poetry
   (Hopkins, Patmore, Thompson, Southwell, Thérèse's poems as already planned) in, genre `poem` for
   verse; novels (Newman's, Benson's) out**, for the reason Dante is out: fiction read as a search
   result looks like teaching.
10. **Second translations of the same work** (the Roman Catechism's Donovan and Buckley, NPNF against
    the fuller Library of the Fathers texts). **Recommended: one translation per work in search, the
    most complete; another only where the first is abridged** (the Library of the Fathers' full
    Psalms over NPNF's condensed ones). The Bible is the one exception, with a translation choice.
11. **Rule A and B calls** in sections 5 and 7 (Eusebius, Rufinus, Palladius, Pseudo-Macarius,
    Llull, Rosmini's *Five Wounds*, Ágreda, Emmerich, the Protestant-translator cases). These go to
    R1's method one by one.
12. **Typed copies on sites that claim their own copyright** (ecatholic2000, New Advent,
    CatholicCulture): use them only to proofread OCR, as already decided. **Recommended: no change.**
13. **A free Trove API key** would open Australia's Catholic newspapers from 1850 for the held papal
    letters. **Recommended: yes**, if Carter registers for one.
14. **Speeches** stay deferred, as Carter asked. Size no longer argues against a full sweep, so all
    three options in the papal plan's section 2 are open when he takes it up.
