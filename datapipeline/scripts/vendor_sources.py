"""Vendor the web-fetched corpus sources to local files for reproducible ingest.

Downloads the church-fathers / medieval / encyclicals / councils / canon-law / roman-curia raw sources into
``sources/<collection>/`` and writes a ``manifest.json`` per collection capturing
(title, author, year, url, file) for each document. The dual-pipeline adapters
then read these local files instead of hitting the network at ingest time
(design 2026-06-13-dual-datapipeline §7: re-acquire first, record provenance).

    cd datapipeline && python3 scripts/vendor_sources.py --collection medieval
    cd datapipeline && python3 scripts/vendor_sources.py --collection all

Idempotent: skips a file that already exists unless --force is given.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import sys
import time
import unicodedata

import httpx
from bs4 import BeautifulSoup

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SOURCES = os.path.join(_ROOT, "sources")

_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_DELAY = 0.7  # polite delay between requests (s)

_NON_SLUG = re.compile(r"[^a-z0-9]+")


def _slug(text: str) -> str:
    """Lower-case ASCII words joined by hyphens; an accented letter keeps its letter
    ("Allorché" -> "allorche")."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _NON_SLUG.sub("-", folded.strip().lower()).strip("-")


# ── Manifests (copied from the legacy ingest scripts) ────────────────────────

MEDIEVAL = [
    {"url": "https://ccel.org/ccel/a/anselm/basic_works.xml",
     "title": "Proslogium, Monologium, and Cur Deus Homo",
     "author": "Anselm", "year": 1099, "fix_author": True, "merge_short": False},
    {"url": "https://ccel.org/ccel/b/boethius/consolation.xml",
     "title": "Consolation of Philosophy",
     "author": "Boethius", "year": 524, "fix_author": False, "merge_short": False},
    {"url": "https://ccel.org/ccel/b/bernard/loving_god.xml",
     "title": "On Loving God",
     "author": "Bernard of Clairvaux", "year": 1128, "fix_author": False, "merge_short": False},
    {"url": "https://ccel.org/ccel/k/kempis/imitation.xml",
     "title": "Imitation of Christ",
     "author": "Thomas à Kempis", "year": 1441, "fix_author": False, "merge_short": True},
]


# Keep the historical local filenames because church_fathers.py uses them to identify
# the Confessions, Augustine's multi-work NPNF volumes and NPNF2-04, from which only On
# the Incarnation is built (1.8d). The URLs are the original CCEL ThML downloads, not
# converted reader HTML.
CHURCH_FATHERS = [
    {"url": "https://ccel.org/ccel/a/augustine/confess.xml",
     "file": "confessions.xml", "title": "Confessions of Saint Augustine"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf102.xml",
     "file": "city-of-god.xml", "title": "NPNF1-02: City of God and Christian Doctrine"},
    {"url": "https://ccel.org/ccel/s/schaff/anf01.xml",
     "file": "apostolic fathers.xml", "title": "ANF01: Apostolic Fathers"},
    {"url": "https://ccel.org/ccel/s/schaff/anf09.xml",
     "file": "anf09.xml",
     "title": "ANF09: The Epistles of Clement (complete text) and other writings"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf204.xml",
     "file": "npnf204.xml", "title": "NPNF2-04: Athanasius, Select Works and Letters"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf207.xml",
     "file": "npnf207.xml", "title": "NPNF2-07: Cyril of Jerusalem, Gregory Nazianzen"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf208.xml",
     "file": "npnf208.xml", "title": "NPNF2-08: Basil, Letters and Select Works"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf109.xml",
     "file": "npnf109.xml",
     "title": "NPNF1-09: Chrysostom, On the Priesthood, Ascetic Treatises, Select Homilies "
              "and Letters, Homilies on the Statues"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf110.xml",
     "file": "npnf110.xml", "title": "NPNF1-10: Chrysostom, Homilies on the Gospel of Saint Matthew"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf111.xml",
     "file": "npnf111.xml",
     "title": "NPNF1-11: Chrysostom, Homilies on the Acts of the Apostles and the Epistle to "
              "the Romans"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf112.xml",
     "file": "npnf112.xml",
     "title": "NPNF1-12: Chrysostom, Homilies on the Epistles of Paul to the Corinthians"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf113.xml",
     "file": "npnf113.xml",
     "title": "NPNF1-13: Chrysostom, Homilies on Galatians, Ephesians, Philippians, Colossians, "
              "Thessalonians, Timothy, Titus, and Philemon"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf101.xml",
     "file": "npnf101.xml",
     "title": "NPNF1-01: Augustine, Confessions and Letters"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf104.xml",
     "file": "npnf104.xml",
     "title": "NPNF1-04: Augustine, Anti-Manichaean and Anti-Donatist Writings"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf105.xml",
     "file": "npnf105.xml",
     "title": "NPNF1-05: Augustine, Anti-Pelagian Writings"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf106.xml",
     "file": "npnf106.xml",
     "title": "NPNF1-06: Augustine, Sermon on the Mount, Harmony of the Gospels, Homilies on the "
              "Gospels"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf107.xml",
     "file": "npnf107.xml",
     "title": "NPNF1-07: Augustine, Homilies on the Gospel of John, Homilies on the First "
              "Epistle of John, Soliloquies"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf108.xml",
     "file": "npnf108.xml",
     "title": "NPNF1-08: Augustine, Expositions on the Psalms"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf114.xml",
     "file": "npnf114.xml",
     "title": "NPNF1-14: Chrysostom, Homilies on the Gospel of St. John and the Epistle to the "
              "Hebrews"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf210.xml",
     "file": "npnf210.xml", "title": "NPNF2-10: Ambrose, Select Works and Letters"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf212.xml",
     "file": "npnf212.xml", "title": "NPNF2-12: Leo the Great, Gregory the Great"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf213.xml",
     "file": "npnf213.xml", "title": "NPNF2-13: Gregory the Great (II), Ephraim Syrus, Aphrahat"},
    {"url": "https://ccel.org/ccel/d/dionysius/works.xml",
     "file": "dionysius-works.xml", "title": "The Works of Dionysius the Areopagite (Parker)"},
    {"url": "https://ccel.org/ccel/s/schaff/npnf103.xml",
     "file": "on-the-holy-trinity.xml", "title": "NPNF1-03: On the Holy Trinity"},
    {"url": "https://ccel.org/ccel/s/schaff/anf02.xml",
     "file": "second-century.xml", "title": "ANF02: Fathers of the Second Century"},
    {"url": "https://ccel.org/ccel/s/schaff/anf04.xml",
     "file": "third-century.xml", "title": "ANF04: Fathers of the Third Century"},
    {"url": "https://ccel.org/ccel/s/schaff/anf05.xml",
     "file": "third-century-2.xml", "title": "ANF05: Fathers of the Third Century"},
    {"url": "https://ccel.org/ccel/s/schaff/anf06.xml",
     "file": "third-century-3.xml", "title": "ANF06: Fathers of the Third Century"},
    {"url": "https://ccel.org/ccel/s/schaff/anf07.xml",
     "file": "third-fourth-century.xml",
     "title": "ANF07: Fathers of the Third and Fourth Centuries"},
]

ENCYCLICALS = [
    # Pope Benedict XIV (1740–1758)
    ("Ubi Primum",                "Pope Benedict XIV",  1740, "https://www.papalencyclicals.net/ben14/b14ubipr.htm"),
    ("Quanta Cura",               "Pope Benedict XIV",  1741, "https://www.papalencyclicals.net/ben14/b14quant.htm"),
    ("Nimiam Licentiam",          "Pope Benedict XIV",  1743, "https://www.papalencyclicals.net/ben14/b14nimia.htm"),
    ("Vix Pervenit",              "Pope Benedict XIV",  1745, "https://www.papalencyclicals.net/ben14/b14vixpe.htm"),
    ("Magnae Nobis",              "Pope Benedict XIV",  1748, "https://www.papalencyclicals.net/ben14/b14magna.htm"),
    ("Annus Qui Hunc",            "Pope Benedict XIV",  1749, "https://www.papalencyclicals.net/ben14/annus-qui-hunc.htm"),
    ("Apostolica Constitutio",    "Pope Benedict XIV",  1749, "https://www.papalencyclicals.net/ben14/b14apost.htm"),
    ("Peregrinantes",             "Pope Benedict XIV",  1749, "https://www.papalencyclicals.net/ben14/b14pereg.htm"),
    ("A Quo Primum",              "Pope Benedict XIV",  1751, "https://www.papalencyclicals.net/ben14/b14aquo.htm"),
    ("Cum Religiosi",             "Pope Benedict XIV",  1754, "https://www.papalencyclicals.net/ben14/b14cumre.htm"),
    ("Quod Provinciale",          "Pope Benedict XIV",  1754, "https://www.papalencyclicals.net/ben14/b14quod.htm"),
    ("Allatae Sunt",              "Pope Benedict XIV",  1755, "https://www.papalencyclicals.net/ben14/b14allat.htm"),
    ("Ex Omnibus",                "Pope Benedict XIV",  1756, "https://www.papalencyclicals.net/ben14/b14exomn.htm"),
    ("Ex Quo",                    "Pope Benedict XIV",  1756, "https://www.papalencyclicals.net/ben14/b14exquo.htm"),
    # Pope Clement XIII (1758–1769)
    ("A Quo Die",                 "Pope Clement XIII",  1758, "https://www.papalencyclicals.net/clem13/c13aquod.htm"),
    ("Cum Primum",                "Pope Clement XIII",  1759, "https://www.papalencyclicals.net/clem13/c13cumpr.htm"),
    ("Appetente Sacro",           "Pope Clement XIII",  1759, "https://www.papalencyclicals.net/clem13/c13appet.htm"),
    ("In Dominico Agro",          "Pope Clement XIII",  1761, "https://www.papalencyclicals.net/clem13/c13indom.htm"),
    ("Christianae Reipublicae",   "Pope Clement XIII",  1766, "https://www.papalencyclicals.net/clem13/c13chris.htm"),
    ("Summa Quae",                "Pope Clement XIII",  1768, "https://www.papalencyclicals.net/clem13/c13summa.htm"),
    # Pope Clement XIV (1769–1774)
    ("Cum Summi",                         "Pope Clement XIV",  1769, "https://www.papalencyclicals.net/clem14/c14cumsu.htm"),
    ("Decet Quam Maxime",                 "Pope Clement XIV",  1769, "https://www.papalencyclicals.net/clem14/c14decet.htm"),
    ("Inscrutabili Divinae Sapientiae",   "Pope Clement XIV",  1769, "https://www.papalencyclicals.net/clem14/c14inscr.htm"),
    ("Salutis Nostrae",                   "Pope Clement XIV",  1774, "https://www.papalencyclicals.net/clem14/c14salut.htm"),
    # Pope Pius VI (1775–1799)
    ("Inscrutabile",              "Pope Pius VI",       1775, "https://www.papalencyclicals.net/pius06/p6inscru.htm"),
    ("Charitas",                  "Pope Pius VI",       1791, "https://www.papalencyclicals.net/pius06/p6charit.htm"),
    ("Ubi Lutetiam",              "Pope Pius VI",       1792, "https://www.papalencyclicals.net/pius06/p6ubilu-i.htm"),
    # Pope Pius VII (1800–1823)
    ("Diu Satis",                 "Pope Pius VII",      1800, "https://www.papalencyclicals.net/pius07/p7diusat.htm"),
    # Pope Leo XII (1823–1829)
    ("Ubi Primum",                "Pope Leo XII",       1824, "https://www.papalencyclicals.net/leo12/l12ubipr.htm"),
    ("Quod Hoc Ineunte",          "Pope Leo XII",       1824, "https://www.papalencyclicals.net/leo12/l12quodh.htm"),
    ("Charitate Christi",         "Pope Leo XII",       1825, "https://www.papalencyclicals.net/leo12/l12chari.htm"),
    ("Quo Graviora",              "Pope Leo XII",       1826, "https://www.papalencyclicals.net/leo12/l12quogr.htm"),
    # Pope Pius VIII (1829–1830)
    ("Traditi Humilitati",        "Pope Pius VIII",     1829, "https://www.papalencyclicals.net/pius08/p8tradit.htm"),
    # Pope Gregory XVI (1831–1846)
    ("Mirari Vos",                "Pope Gregory XVI",   1832, "https://www.papalencyclicals.net/greg16/g16mirar.htm"),
    ("Cum Primum",                "Pope Gregory XVI",   1832, "https://www.papalencyclicals.net/greg16/g16cumpr.htm"),
    ("Summo Iugiter Studio",      "Pope Gregory XVI",   1832, "https://www.papalencyclicals.net/greg16/g16summo.htm"),
    ("Quo Graviora",              "Pope Gregory XVI",   1833, "https://www.papalencyclicals.net/greg16/g16quogr.htm"),
    ("Singulari Nos",             "Pope Gregory XVI",   1834, "https://www.papalencyclicals.net/greg16/g16singu.htm"),
    ("Commissum Divinitus",       "Pope Gregory XVI",   1835, "https://www.papalencyclicals.net/greg16/g16commi.htm"),
    ("In Supremo Apostolatus",    "Pope Gregory XVI",   1839, "https://www.papalencyclicals.net/greg16/g16sup.htm"),
    ("Probe Nostis",              "Pope Gregory XVI",   1840, "https://www.papalencyclicals.net/greg16/g16probe.htm"),
    ("Quas Vestro",               "Pope Gregory XVI",   1841, "https://www.papalencyclicals.net/greg16/g16quasv.htm"),
    ("Inter Praecipuas",          "Pope Gregory XVI",   1844, "https://www.papalencyclicals.net/greg16/g16inter.htm"),
    # Pope Pius IX (1846–1878)
    ("Qui Pluribus",              "Pope Pius IX",       1846, "https://www.papalencyclicals.net/pius09/p9quiplu.htm"),
    ("Praedecessores Nostros",    "Pope Pius IX",       1847, "https://www.papalencyclicals.net/pius09/p9praede.htm"),
    ("Ubi Primum",                "Pope Pius IX",       1847, "https://www.papalencyclicals.net/pius09/p9ubipr1.htm"),
    ("Nostis Et Nobiscum",        "Pope Pius IX",       1849, "https://www.papalencyclicals.net/pius09/p9nostis.htm"),
    ("Ubi Primum",                "Pope Pius IX",       1849, "https://www.papalencyclicals.net/pius09/p9ubipr2.htm"),
    ("Exultavit Cor Nostrum",     "Pope Pius IX",       1851, "https://www.papalencyclicals.net/pius09/p9exulta.htm"),
    ("Nemo Certe Ignorat",        "Pope Pius IX",       1852, "https://www.papalencyclicals.net/pius09/p9nemoce.htm"),
    ("Probe Noscitis Venerabiles","Pope Pius IX",       1852, "https://www.papalencyclicals.net/pius09/p9proben.htm"),
    ("Inter Multiplices",         "Pope Pius IX",       1853, "https://www.papalencyclicals.net/pius09/p9interm.htm"),
    ("Apostolicae Nostrae Caritatis","Pope Pius IX",    1854, "https://www.papalencyclicals.net/pius09/p9aposto.htm"),
    ("Ineffabilis Deus",          "Pope Pius IX",       1854, "https://www.papalencyclicals.net/pius09/p9ineff.htm"),
    ("Neminem Vestrum",           "Pope Pius IX",       1854, "https://www.papalencyclicals.net/pius09/p9nemini.htm"),
    ("Optime Noscitis",           "Pope Pius IX",       1854, "https://www.papalencyclicals.net/pius09/p9optim1.htm"),
    ("Optime Noscitis",           "Pope Pius IX",       1855, "https://www.papalencyclicals.net/pius09/p9optim2.htm"),
    ("Singulari Quidem",          "Pope Pius IX",       1856, "https://www.papalencyclicals.net/pius09/p9singul.htm"),
    ("Amantissimi Redemptoris",   "Pope Pius IX",       1858, "https://www.papalencyclicals.net/pius09/p9amant1.htm"),
    ("Cum Nuper",                 "Pope Pius IX",       1858, "https://www.papalencyclicals.net/pius09/p9cumnup.htm"),
    ("Cum Sancta Mater Ecclesia", "Pope Pius IX",       1858, "https://www.papalencyclicals.net/pius09/p9cumsan.htm"),
    ("Qui Nuper",                 "Pope Pius IX",       1859, "https://www.papalencyclicals.net/pius09/p9quinup.htm"),
    ("Nullis Certe Verbis",       "Pope Pius IX",       1860, "https://www.papalencyclicals.net/pius09/p9nullis.htm"),
    ("Amantissimus",              "Pope Pius IX",       1862, "https://www.papalencyclicals.net/pius09/p9amant2.htm"),
    ("Incredibili",               "Pope Pius IX",       1863, "https://www.papalencyclicals.net/pius09/p9incred.htm"),
    ("Quanto Conficiamur Moerore","Pope Pius IX",       1863, "https://www.papalencyclicals.net/pius09/p9quanto.htm"),
    ("Maximae Quidem",            "Pope Pius IX",       1864, "https://www.papalencyclicals.net/pius09/p9maxima.htm"),
    ("Quanta Cura",               "Pope Pius IX",       1864, "https://www.papalencyclicals.net/pius09/p9quanta.htm"),
    ("Syllabus of Errors",        "Pope Pius IX",       1864, "https://www.papalencyclicals.net/pius09/p9syll.htm"),
    ("Meridionali Americae",      "Pope Pius IX",       1865, "https://www.papalencyclicals.net/pius09/p9meridi.htm"),
    ("Levate",                    "Pope Pius IX",       1867, "https://www.papalencyclicals.net/pius09/p9levate.htm"),
    ("Respicientes",              "Pope Pius IX",       1870, "https://www.papalencyclicals.net/pius09/p9respic.htm"),
    ("Beneficia Dei",             "Pope Pius IX",       1871, "https://www.papalencyclicals.net/pius09/p9benefi.htm"),
    ("Saepe Venerabiles Fratres", "Pope Pius IX",       1871, "https://www.papalencyclicals.net/pius09/p9saepev.htm"),
    ("Ubi Nos",                   "Pope Pius IX",       1871, "https://www.papalencyclicals.net/pius09/p9ubinos.htm"),
    ("Quae In Patriarchatu",      "Pope Pius IX",       1872, "https://www.papalencyclicals.net/pius09/p9quaein.htm"),
    ("Etsi Multa",                "Pope Pius IX",       1873, "https://www.papalencyclicals.net/pius09/p9etsimu.htm"),
    ("Quartus Supra",             "Pope Pius IX",       1873, "https://www.papalencyclicals.net/pius09/p9quartu.htm"),
    ("Gravibus Ecclesiae",        "Pope Pius IX",       1874, "https://www.papalencyclicals.net/pius09/p9gravib.htm"),
    ("Omnem Sollicitudinem",      "Pope Pius IX",       1874, "https://www.papalencyclicals.net/pius09/p9omnems.htm"),
    ("Vix Dum A Nobis",           "Pope Pius IX",       1874, "https://www.papalencyclicals.net/pius09/p9vixdum.htm"),
    ("Graves Ac Diuturnae",       "Pope Pius IX",       1875, "https://www.papalencyclicals.net/pius09/p9graves.htm"),
    ("Quod Nunquam",              "Pope Pius IX",       1875, "https://www.papalencyclicals.net/pius09/p9quodnu.htm"),
    # Pope Leo XIII (1878–1903)
    ("Aeterni Patris",            "Pope Leo XIII",      1879, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_04081879_aeterni-patris.html"),
    ("Immortale Dei",             "Pope Leo XIII",     1885, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01111885_immortale-dei.html"),
    ("Libertas",                  "Pope Leo XIII",     1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_20061888_libertas.html"),
    ("Rerum Novarum",             "Pope Leo XIII",     1891, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_15051891_rerum-novarum.html"),
    ("Providentissimus Deus",     "Pope Leo XIII",     1893, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_18111893_providentissimus-deus.html"),
    ("Divinum Illud Munus",       "Pope Leo XIII",     1897, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_09051897_divinum-illud-munus.html"),
    ("Mirae Caritatis",           "Pope Leo XIII",     1902, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_28051902_mirae-caritatis.html"),
    ("Inscrutabili Dei Consilio", "Pope Leo XIII",     1878, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_21041878_inscrutabili-dei-consilio.html"),
    ("Quod Apostolici Muneris",   "Pope Leo XIII",     1878, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_28121878_quod-apostolici-muneris.html"),
    ("Arcanum Divinae",           "Pope Leo XIII",     1880, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_10021880_arcanum.html"),
    ("Diuturnum",                 "Pope Leo XIII",     1881, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_29061881_diuturnum.html"),
    ("Humanum Genus",             "Pope Leo XIII",     1884, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_18840420_humanum-genus.html"),
    ("In Plurimis",               "Pope Leo XIII",     1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_05051888_in-plurimis.html"),
    ("Quamquam Pluries",          "Pope Leo XIII",     1889, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_15081889_quamquam-pluries.html"),
    ("Sapientiae Christianae",    "Pope Leo XIII",     1890, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_10011890_sapientiae-christianae.html"),
    ("Pastoralis Officii",        "Pope Leo XIII",     1891, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_12091891_pastoralis-officii.html"),
    ("Octobri Mense",             "Pope Leo XIII",     1891, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_22091891_octobri-mense.html"),
    ("Satis Cognitum",            "Pope Leo XIII",     1896, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_29061896_satis-cognitum.html"),
    ("Annum Sacrum",              "Pope Leo XIII",     1899, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_25051899_annum-sacrum.html"),
    ("Graves de Communi Re",      "Pope Leo XIII",     1901, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_18011901_graves-de-communi-re.html"),
    # Papal coverage plan, phase 2 (Pope Leo XIII)
    ("Grande Munus",               "Pope Leo XIII",    1880, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_30091880_grande-munus.html"),
    ("Sancta Dei Civitas",         "Pope Leo XIII",    1880, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_03121880_sancta-dei-civitas.html"),
    ("Licet Multa",                "Pope Leo XIII",    1881, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_03081881_licet-multa.html"),
    ("Etsi Nos",                   "Pope Leo XIII",    1882, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_15021882_etsi-nos.html"),
    ("Auspicato Concessum",        "Pope Leo XIII",    1882, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_17091882_auspicato-concessum.html"),
    ("Cum Multa",                  "Pope Leo XIII",    1882, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08121882_cum-multa.html"),
    ("Supremi Apostolatus Officio","Pope Leo XIII",    1883, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01091883_supremi-apostolatus-officio.html"),
    ("Nobilissima Gallorum Gens",  "Pope Leo XIII",    1884, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08021884_nobilissima-gallorum-gens.html"),
    ("Superiore Anno",             "Pope Leo XIII",    1884, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_30081884_superiore-anno.html"),
    ("Spectata Fides",             "Pope Leo XIII",    1885, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_27111885_spectata-fides.html"),
    ("Quod Auctoritate",           "Pope Leo XIII",    1885, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_22121885_quod-auctoritate.html"),
    ("Iampridem (January 6, 1886)","Pope Leo XIII",    1886, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_06011886_iampridem.html"),
    ("Quod Multum",                "Pope Leo XIII",    1886, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_22081886_quod-multum.html"),
    ("Pergrata",                   "Pope Leo XIII",    1886, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_14091886_pergrata.html"),
    ("Vi è Ben Noto",              "Pope Leo XIII",    1887, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_20091887_vi-e-ben-noto.html"),
    ("Officio Sanctissimo",        "Pope Leo XIII",    1887, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_22121887_officio-sanctissimo.html"),
    ("Quod Anniversarius",         "Pope Leo XIII",    1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01041888_quod-anniversarius.html"),
    ("Saepe Nos",                  "Pope Leo XIII",    1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_24061888_saepe-nos.html"),
    ("Paterna Caritas",            "Pope Leo XIII",    1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_25071888_paterna-caritas.html"),
    ("Quam Aerumnosa",             "Pope Leo XIII",    1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_10121888_quam-aerumnosa.html"),
    ("Etsi Cunctas",               "Pope Leo XIII",    1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_21121888_etsi-cunctas.html"),
    ("Exeunte Iam Anno",           "Pope Leo XIII",    1888, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_25121888_exeunte-iam-anno.html"),
    ("Magni Nobis",                "Pope Leo XIII",    1889, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_07031889_magni-nobis.html"),
    ("Dall'alto dell'Apostolico Seggio","Pope Leo XIII",    1890, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_18901015_apostolico-seggio.html"),
    ("Catholicae Ecclesiae",       "Pope Leo XIII",    1890, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_20111890_catholicae-ecclesiae.html"),
    ("In Ipso",                    "Pope Leo XIII",    1891, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_03031891_in-ipso.html"),
    ("Pastoralis vigilantiae",     "Pope Leo XIII",    1891, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_18910625_pastoralis.html"),
    ("Au Milieu Des Sollicitudes", "Pope Leo XIII",    1892, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_16021892_au-milieu-des-sollicitudes.html"),
    ("Quarto Abeunte Saeculo",     "Pope Leo XIII",    1892, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_16071892_quarto-abeunte-saeculo.html"),
    ("Magnae Dei Matris",          "Pope Leo XIII",    1892, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08091892_magnae-dei-matris.html"),
    ("Custodi di quella Fede",     "Pope Leo XIII",    1892, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08121892_custodi-di-quella-fede.html"),
    ("Ad Extremas",                "Pope Leo XIII",    1893, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_24061893_ad-extremas.html"),
    ("Constanti Hungarorum",       "Pope Leo XIII",    1893, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_02091893_constanti-hungarorum.html"),
    ("Laetitiae Sanctae",          "Pope Leo XIII",    1893, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08091893_laetitiae-sanctae.html"),
    ("Non Mediocri",               "Pope Leo XIII",    1893, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_25101893_non-mediocri.html"),
    ("Caritatis (March 19, 1894)", "Pope Leo XIII",    1894, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_19031894_caritatis.html"),
    ("Inter Graves",               "Pope Leo XIII",    1894, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01051894_inter-graves.html"),
    ("Litteras a Vobis",           "Pope Leo XIII",    1894, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_02071894_litteras-a-vobis.html"),
    ("Iucunda Semper Expectatione","Pope Leo XIII",    1894, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08091894_iucunda-semper-expectatione.html"),
    ("Christi Nomen",              "Pope Leo XIII",    1894, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_24121894_christi-nomen.html"),
    ("Longinqua",                  "Pope Leo XIII",    1895, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_06011895_longinqua.html"),
    ("Permoti Nos",                "Pope Leo XIII",    1895, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_10071895_permoti-nos.html"),
    ("Adiutricem",                 "Pope Leo XIII",    1895, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_05091895_adiutricem.html"),
    ("Insignes",                   "Pope Leo XIII",    1896, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01051896_insignes.html"),
    ("Fidentem piumque animum",    "Pope Leo XIII",    1896, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_20091896_fidentem-piumque-animum.html"),
    ("Militantis Ecclesiae",       "Pope Leo XIII",    1897, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01081897_militantis-ecclesiae.html"),
    ("Augustissimae Virginis Mariae","Pope Leo XIII",    1897, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_12091897_augustissimae-virginis-mariae.html"),
    ("Affari Vos",                 "Pope Leo XIII",    1897, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08121897_affari-vos.html"),
    ("Caritatis Studium",          "Pope Leo XIII",    1898, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_25071898_caritatis-studium.html"),
    ("Spesse Volte",               "Pope Leo XIII",    1898, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_05081898_spesse-volte.html"),
    ("Quam Religiosa",             "Pope Leo XIII",    1898, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_16081898_quam-religiosa.html"),
    ("Diuturni Temporis",          "Pope Leo XIII",    1898, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_05091898_diuturni-temporis.html"),
    ("Quum Diuturnum",             "Pope Leo XIII",    1898, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_25121898_quum-diuturnum.html"),
    ("Depuis le Jour",             "Pope Leo XIII",    1899, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08091899_depuis-le-jour.html"),
    ("Paternae",                   "Pope Leo XIII",    1899, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_18091899_paternae.html"),
    ("Omnibus Compertum",          "Pope Leo XIII",    1900, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_21071900_omnibus-compertum.html"),
    ("Tametsi Futura Prospicientibus","Pope Leo XIII",    1900, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_01111900_tametsi-futura-prospicientibus.html"),
    ("Gravissimas",                "Pope Leo XIII",    1901, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_16051901_gravissimas.html"),
    ("Reputantibus",               "Pope Leo XIII",    1901, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_20081901_reputantibus.html"),
    ("Urbanitatis Veteris",        "Pope Leo XIII",    1901, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_20111901_urbanitatis-veteris.html"),
    ("In Amplissimo",              "Pope Leo XIII",    1902, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_15041902_in-amplissimo.html"),
    ("Quod Votis",                 "Pope Leo XIII",    1902, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_30041902_quod-votis.html"),
    ("Quae Ad Nos",                "Pope Leo XIII",    1902, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_22111902_quae-ad-nos.html"),
    ("Fin dal Principio",          "Pope Leo XIII",    1902, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_08121902_fin-dal-principio.html"),
    ("Dum Multa",                  "Pope Leo XIII",    1902, "https://www.vatican.va/content/leo-xiii/en/encyclicals/documents/hf_l-xiii_enc_24121902_dum-multa.html"),
    # Pope Pius X (1903–1914)
    ("Pascendi Dominici Gregis",  "Pope Pius X",       1907, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_19070908_pascendi-dominici-gregis.html"),
    ("E Supremi",                 "Pope Pius X",       1903, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_04101903_e-supremi.html"),
    ("Ad Diem Illum Laetissimum", "Pope Pius X",       1904, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_02021904_ad-diem-illum-laetissimum.html"),
    ("Acerbo Nimis",              "Pope Pius X",       1905, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_15041905_acerbo-nimis.html"),
    ("Vehementer Nos",            "Pope Pius X",       1906, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_11021906_vehementer-nos.html"),
    ("Communium Rerum",           "Pope Pius X",       1909, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_21041909_communium-rerum.html"),
    # Papal coverage plan, phase 2 (Pope Pius X)
    ("Iucunda Sane",               "Pope Pius X",      1904, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_12031904_iucunda-sane.html"),
    ("Il Fermo Proposito",         "Pope Pius X",      1905, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_11061905_il-fermo-proposito.html"),
    ("Tribus Circiter",            "Pope Pius X",      1906, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_05041906_tribus-circiter.html"),
    ("Pieni L'Animo",              "Pope Pius X",      1906, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_28071906_pieni-l-animo.html"),
    ("Gravissimo Officii Munere",  "Pope Pius X",      1906, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_10081906_gravissimo-officii-munere.html"),
    ("Une Fois Encore",            "Pope Pius X",      1907, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_06011907_une-fois-encore.html"),
    ("Editae Saepe",               "Pope Pius X",      1910, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_26051910_editae-saepe.html"),
    ("Iamdudum",                   "Pope Pius X",      1911, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_24051911_iamdudum.html"),
    ("Lacrimabili Statu",          "Pope Pius X",      1912, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_07061912_lacrimabili-statu.html"),
    ("Singulari quadam",           "Pope Pius X",      1912, "https://www.vatican.va/content/pius-x/en/encyclicals/documents/hf_p-x_enc_24091912_singulari-quadam.html"),
    # Pope Benedict XV (1914–1922)
    ("Spiritus Paraclitus",       "Pope Benedict XV",  1920, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_15091920_spiritus-paraclitus.html"),
    ("Ad Beatissimi Apostolorum", "Pope Benedict XV",  1914, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_01111914_ad-beatissimi-apostolorum.html"),
    ("Pacem, Dei Munus Pulcherrimum","Pope Benedict XV",  1920, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_23051920_pacem-dei-munus-pulcherrimum.html"),
    # Papal coverage plan, phase 2 (Pope Benedict XV)
    ("Humani Generis Redemptionem","Pope Benedict XV", 1917, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_15061917_humani-generis-redemptionem.html"),
    ("Quod Iam Diu",               "Pope Benedict XV", 1918, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_01121918_quod-iam-diu.html"),
    ("In Hac Tanta",               "Pope Benedict XV", 1919, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_14051919_in-hac-tanta.html"),
    ("Paterno Iam Diu",            "Pope Benedict XV", 1919, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_24111919_paterno-iam-diu.html"),
    ("Principi Apostolorum Petro", "Pope Benedict XV", 1920, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_05101920_principi-apostolorum-petro.html"),
    ("Annus Iam Plenus",           "Pope Benedict XV", 1920, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_01121920_annus-iam-plenus.html"),
    ("Sacra Propediem",            "Pope Benedict XV", 1921, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_06011921_sacra-propediem.html"),
    ("In Praeclara Summorum",      "Pope Benedict XV", 1921, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_30041921_in-praeclara-summorum.html"),
    ("Fausto Appetente Die",       "Pope Benedict XV", 1921, "https://www.vatican.va/content/benedict-xv/en/encyclicals/documents/hf_ben-xv_enc_29061921_fausto-appetente-die.html"),
    # Pope Pius XI (1922–1939)
    ("Quas Primas",               "Pope Pius XI",      1925, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_11121925_quas-primas.html"),
    ("Casti Connubii",            "Pope Pius XI",      1930, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19301231_casti-connubii.html"),
    ("Quadragesimo Anno",         "Pope Pius XI",      1931, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19310515_quadragesimo-anno.html"),
    ("Mit Brennender Sorge",      "Pope Pius XI",      1937, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_14031937_mit-brennender-sorge.html"),
    ("Divini Redemptoris",        "Pope Pius XI",      1937, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19370319_divini-redemptoris.html"),
    ("Ubi Arcano Dei Consilio",   "Pope Pius XI",      1922, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19221223_ubi-arcano-dei-consilio.html"),
    ("Rerum Ecclesiae",           "Pope Pius XI",      1926, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_28021926_rerum-ecclesiae.html"),
    ("Mortalium Animos",          "Pope Pius XI",      1928, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19280106_mortalium-animos.html"),
    ("Miserentissimus Redemptor", "Pope Pius XI",      1928, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19280508_miserentissimus-redemptor.html"),
    ("Divini Illius Magistri",    "Pope Pius XI",      1929, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_31121929_divini-illius-magistri.html"),
    ("Non Abbiamo Bisogno",       "Pope Pius XI",      1931, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_29061931_non-abbiamo-bisogno.html"),
    ("Ad Catholici Sacerdotii",   "Pope Pius XI",      1935, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19351220_ad-catholici-sacerdotii.html"),
    ("Firmissimam Constantiam",   "Pope Pius XI",      1937, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19370328_firmissimam-constantiam.html"),
    # Papal coverage plan, phase 2 (Pope Pius XI)
    ("Rerum Omnium Perturbationem","Pope Pius XI",     1923, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_26011923_rerum-omnium-perturbationem.html"),
    ("Maximam Gravissimamque",     "Pope Pius XI",     1924, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_18011924_maximam-gravissimamque.html"),
    ("Rite Expiatis",              "Pope Pius XI",     1926, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_30041926_rite-expiatis.html"),
    ("Iniquis Afflictisque",       "Pope Pius XI",     1926, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_18111926_iniquis-afflictisque.html"),
    ("Mens Nostra",                "Pope Pius XI",     1929, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_19291220_mens-nostra.html"),
    ("Nova Impendet",              "Pope Pius XI",     1931, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_02101931_nova-impendet.html"),
    ("Caritate Christi Compulsi",  "Pope Pius XI",     1932, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_03051932_caritate-christi-compulsi.html"),
    ("Acerba Animi",               "Pope Pius XI",     1932, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_29091932_acerba-animi.html"),
    ("Dilectissima Nobis",         "Pope Pius XI",     1933, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_03061933_dilectissima-nobis.html"),
    ("Vigilanti Cura",             "Pope Pius XI",     1936, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_29061936_vigilanti-cura.html"),
    ("Ingravescentibus Malis",     "Pope Pius XI",     1937, "https://www.vatican.va/content/pius-xi/en/encyclicals/documents/hf_p-xi_enc_29091937_ingravescentibus-malis.html"),
    # Pope Pius XII (1939–1958)
    ("Mystici Corporis Christi",  "Pope Pius XII",     1943, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_29061943_mystici-corporis-christi.html"),
    ("Divino Afflante Spiritu",   "Pope Pius XII",     1943, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_30091943_divino-afflante-spiritu.html"),
    ("Mediator Dei",              "Pope Pius XII",     1947, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_20111947_mediator-dei.html"),
    ("Humani Generis",            "Pope Pius XII",     1950, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_12081950_humani-generis.html"),
    ("Munificentissimus Deus",    "Pope Pius XII",     1950, "https://www.vatican.va/content/pius-xii/en/apost_constitutions/documents/hf_p-xii_apc_19501101_munificentissimus-deus.html"),
    ("Summi Pontificatus",        "Pope Pius XII",     1939, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_20101939_summi-pontificatus.html"),
    ("Sertum Laetitiae",          "Pope Pius XII",     1939, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_01111939_sertum-laetitiae.html"),
    ("Evangelii Praecones",       "Pope Pius XII",     1951, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_02061951_evangelii-praecones.html"),
    ("Fulgens Corona",            "Pope Pius XII",     1953, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_08091953_fulgens-corona.html"),
    ("Sacra Virginitas",          "Pope Pius XII",     1954, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_25031954_sacra-virginitas.html"),
    ("Ad Caeli Reginam",          "Pope Pius XII",     1954, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_11101954_ad-caeli-reginam.html"),
    ("Haurietis Aquas",           "Pope Pius XII",     1956, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_15051956_haurietis-aquas.html"),
    ("Fidei Donum",               "Pope Pius XII",     1957, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_21041957_fidei-donum.html"),
    ("Miranda Prorsus",           "Pope Pius XII",     1957, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_08091957_miranda-prorsus.html"),
    # Papal coverage plan, phase 2 (Pope Pius XII)
    ("Saeculo Exeunte Octavo",     "Pope Pius XII",    1940, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_13061940_saeculo-exeunte-octavo.html"),
    ("Orientalis Ecclesiae",       "Pope Pius XII",    1944, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_09041944_orientalis-ecclesiae.html"),
    ("Communium Interpretes Dolorum","Pope Pius XII",    1945, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_15041945_communium-interpretes-dolorum.html"),
    ("Orientales Omnes Ecclesias", "Pope Pius XII",    1945, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_23121945_orientales-omnes-ecclesias.html"),
    ("Quemadmodum",                "Pope Pius XII",    1946, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_06011946_quemadmodum.html"),
    ("Deiparae Virginis Mariae",   "Pope Pius XII",    1946, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_01051946_deiparae-virginis-mariae.html"),
    ("Fulgens Radiatur",           "Pope Pius XII",    1947, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_21031947_fulgens-radiatur.html"),
    ("Optatissima Pax",            "Pope Pius XII",    1947, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_18121947_optatissima-pax.html"),
    ("Auspicia Quaedam",           "Pope Pius XII",    1948, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_01051948_auspicia-quaedam.html"),
    ("In Multiplicibus Curis",     "Pope Pius XII",    1948, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_24101948_in-multiplicibus-curis.html"),
    ("Redemptoris Nostri Cruciatus","Pope Pius XII",    1949, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_15041949_redemptoris-nostri-cruciatus.html"),
    ("Anni Sacri",                 "Pope Pius XII",    1950, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_12031950_anni-sacri.html"),
    ("Summi Maeroris",             "Pope Pius XII",    1950, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_19071950_summi-maeroris.html"),
    ("Mirabile Illud",             "Pope Pius XII",    1950, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_06121950_mirabile-illud.html"),
    ("Sempiternus Rex Christus",   "Pope Pius XII",    1951, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_08091951_sempiternus-rex-christus.html"),
    ("Ingruentium Malorum",        "Pope Pius XII",    1951, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_15091951_ingruentium-malorum.html"),
    ("Doctor Mellifluus",          "Pope Pius XII",    1953, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_24051953_doctor-mellifluus.html"),
    ("Ecclesiae Fastos",           "Pope Pius XII",    1954, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_05061954_ecclesiae-fastos.html"),
    ("Ad Sinarum Gentem",          "Pope Pius XII",    1954, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_07101954_ad-sinarum-gentem.html"),
    ("Musicae Sacrae",             "Pope Pius XII",    1955, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_25121955_musicae-sacrae.html"),
    ("Luctuosissimi Eventus",      "Pope Pius XII",    1956, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_28101956_luctuosissimi-eventus.html"),
    ("Laetamur Admodum",           "Pope Pius XII",    1956, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_01111956_laetamur-admodum.html"),
    ("Datis Nuperrime",            "Pope Pius XII",    1956, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_05111956_datis-nuperrime.html"),
    ("Invicti Athletae",           "Pope Pius XII",    1957, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_16051957_invicti-athletae.html"),
    ("Le Pèlerinage de Lourdes",   "Pope Pius XII",    1957, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_02071957_le-pelerinage-de-lourdes.html"),
    ("Ad Apostolorum Principis",   "Pope Pius XII",    1958, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_29061958_ad-apostolorum-principis.html"),
    ("Meminisse Iuvat",            "Pope Pius XII",    1958, "https://www.vatican.va/content/pius-xii/en/encyclicals/documents/hf_p-xii_enc_14071958_meminisse-iuvat.html"),
    # Pope John XXIII (1958–1963)
    ("Mater et Magistra",         "Pope John XXIII",   1961, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_15051961_mater.html"),
    ("Pacem in Terris",           "Pope John XXIII",   1963, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_11041963_pacem.html"),
    # Papal coverage plan, phase 2 (Pope John XXIII)
    ("Ad Petri Cathedram",         "Pope John XXIII",  1959, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_29061959_ad-petri.html"),
    ("Sacerdotii Nostri Primordia","Pope John XXIII",  1959, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_19590801_sacerdotii.html"),
    ("Grata Recordatio",           "Pope John XXIII",  1959, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_26091959_grata-recordatio.html"),
    ("Princeps Pastorum",          "Pope John XXIII",  1959, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_28111959_princeps.html"),
    ("Aeterna Dei Sapientia",      "Pope John XXIII",  1961, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_11111961_aeterna-dei.html"),
    ("Paenitentiam Agere",         "Pope John XXIII",  1962, "https://www.vatican.va/content/john-xxiii/en/encyclicals/documents/hf_j-xxiii_enc_01071962_paenitentiam.html"),
    # Pope Paul VI (1963–1978)
    ("Ecclesiam Suam",            "Pope Paul VI",      1964, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_06081964_ecclesiam.html"),
    ("Mysterium Fidei",           "Pope Paul VI",      1965, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_03091965_mysterium.html"),
    ("Populorum Progressio",      "Pope Paul VI",      1967, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_26031967_populorum.html"),
    ("Humanae Vitae",             "Pope Paul VI",      1968, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_25071968_humanae-vitae.html"),
    ("Evangelii Nuntiandi",       "Pope Paul VI",      1975, "https://www.vatican.va/content/paul-vi/en/apost_exhortations/documents/hf_p-vi_exh_19751208_evangelii-nuntiandi.html"),
    ("Christi Matri",             "Pope Paul VI",      1966, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_15091966_christi-matri.html"),
    # Papal coverage plan, phase 2 (Pope Paul VI)
    ("Mense Maio",                 "Pope Paul VI",     1965, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_29041965_mense-maio.html"),
    ("Sacerdotalis Caelibatus",    "Pope Paul VI",     1967, "https://www.vatican.va/content/paul-vi/en/encyclicals/documents/hf_p-vi_enc_24061967_sacerdotalis.html"),
    # Pope John Paul II (1978–2005)
    ("Redemptor Hominis",         "Pope John Paul II", 1979, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_04031979_redemptor-hominis.html"),
    ("Dives in Misericordia",     "Pope John Paul II", 1980, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_30111980_dives-in-misericordia.html"),
    ("Laborem Exercens",          "Pope John Paul II", 1981, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_14091981_laborem-exercens.html"),
    ("Dominum et Vivificantem",   "Pope John Paul II", 1986, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_18051986_dominum-et-vivificantem.html"),
    ("Redemptoris Mater",         "Pope John Paul II", 1987, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_25031987_redemptoris-mater.html"),
    ("Sollicitudo Rei Socialis",  "Pope John Paul II", 1987, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_30121987_sollicitudo-rei-socialis.html"),
    ("Redemptoris Missio",        "Pope John Paul II", 1990, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_07121990_redemptoris-missio.html"),
    ("Centesimus Annus",          "Pope John Paul II", 1991, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_01051991_centesimus-annus.html"),
    ("Veritatis Splendor",        "Pope John Paul II", 1993, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_06081993_veritatis-splendor.html"),
    ("Evangelium Vitae",          "Pope John Paul II", 1995, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_25031995_evangelium-vitae.html"),
    ("Ut Unum Sint",              "Pope John Paul II", 1995, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_25051995_ut-unum-sint.html"),
    ("Fides et Ratio",            "Pope John Paul II", 1998, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_14091998_fides-et-ratio.html"),
    ("Ecclesia de Eucharistia",   "Pope John Paul II", 2003, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_20030417_eccl-de-euch.html"),
    ("Slavorum Apostoli",         "Pope John Paul II", 1985, "https://www.vatican.va/content/john-paul-ii/en/encyclicals/documents/hf_jp-ii_enc_19850602_slavorum-apostoli.html"),
    # Pope Benedict XVI (2005–2013)
    ("Deus Caritas Est",          "Pope Benedict XVI", 2005, "http://www.vatican.va/holy_father/benedict_xvi/encyclicals/documents/hf_ben-xvi_enc_20051225_deus-caritas-est_en.html"),
    ("Spe Salvi",                 "Pope Benedict XVI", 2007, "http://www.vatican.va/holy_father/benedict_xvi/encyclicals/documents/hf_ben-xvi_enc_20071130_spe-salvi_en.html"),
    ("Caritas in Veritate",       "Pope Benedict XVI", 2009, "http://www.vatican.va/holy_father/benedict_xvi/encyclicals/documents/hf_ben-xvi_enc_20090629_caritas-in-veritate_en.html"),
    # Pope Francis (2013–2025)
    ("Lumen Fidei",               "Pope Francis",      2013, "https://www.vatican.va/content/francesco/en/encyclicals/documents/papa-francesco_20130629_enciclica-lumen-fidei.html"),
    ("Evangelii Gaudium",         "Pope Francis",      2013, "https://www.vatican.va/content/francesco/en/apost_exhortations/documents/papa-francesco_esortazione-ap_20131124_evangelii-gaudium.html"),
    ("Laudato Si",                "Pope Francis",      2015, "https://www.vatican.va/content/francesco/en/encyclicals/documents/papa-francesco_20150524_enciclica-laudato-si.html"),
    ("Fratelli Tutti",            "Pope Francis",      2020, "https://www.vatican.va/content/francesco/en/encyclicals/documents/papa-francesco_20201003_enciclica-fratelli-tutti.html"),
    ("Dilexit Nos",               "Pope Francis",      2024, "https://www.vatican.va/content/francesco/en/encyclicals/documents/20241024-enciclica-dilexit-nos.html"),
    # Pope Leo XIV (2025–present)
    ("Magnifica Humanitas",       "Pope Leo XIV",      2026, "https://www.vatican.va/content/leo-xiv/en/encyclicals/documents/20260515-magnifica-humanitas.html"),
]

COUNCILS = [
    ("Council of Nicaea",                  325,  "https://www.papalencyclicals.net/councils/ecum01.htm"),
    ("First Council of Constantinople",    381,  "https://www.papalencyclicals.net/councils/ecum02.htm"),
    ("Council of Ephesus",                 431,  "https://www.papalencyclicals.net/councils/ecum03.htm"),
    ("Council of Chalcedon",               451,  "https://www.papalencyclicals.net/councils/ecum04.htm"),
    ("Second Council of Constantinople",   553,  "https://www.papalencyclicals.net/councils/ecum05.htm"),
    ("Third Council of Constantinople",    681,  "https://www.papalencyclicals.net/councils/ecum06.htm"),
    ("Second Council of Nicaea",           787,  "https://www.papalencyclicals.net/councils/ecum07.htm"),
    ("Fourth Council of Constantinople",   870,  "https://www.papalencyclicals.net/councils/ecum08.htm"),
    ("First Lateran Council",              1123, "https://www.papalencyclicals.net/councils/ecum09.htm"),
    ("Second Lateran Council",             1139, "https://www.papalencyclicals.net/councils/ecum10.htm"),
    ("Third Lateran Council",              1179, "https://www.papalencyclicals.net/councils/ecum11.htm"),
    ("Fourth Lateran Council",             1215, "https://www.papalencyclicals.net/councils/ecum12-2.htm"),
    ("First Council of Lyons",             1245, "https://www.papalencyclicals.net/councils/ecum13.htm"),
    ("Second Council of Lyons",            1274, "https://www.papalencyclicals.net/councils/ecum14.htm"),
    ("Council of Vienne",                  1311, "https://www.papalencyclicals.net/councils/ecum15.htm"),
    ("Council of Constance",               1418, "https://www.papalencyclicals.net/councils/ecum16.htm"),
    ("Council of Basel-Ferrara-Florence",  1445, "https://www.papalencyclicals.net/councils/ecum17.htm"),
    ("Fifth Lateran Council",              1517, "https://www.papalencyclicals.net/councils/ecum18.htm"),
    ("Council of Trent",                   1563, "https://www.papalencyclicals.net/councils/trent/the-complete-text.htm"),
    ("First Vatican Council",              1870, "https://www.papalencyclicals.net/councils/ecum20.htm"),
]

VATICAN_II = [
    ("Dei Verbum",              "constitution", 1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19651118_dei-verbum_en.html"),
    ("Lumen Gentium",           "constitution", 1964, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19641121_lumen-gentium_en.html"),
    ("Sacrosanctum Concilium",  "constitution", 1963, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19631204_sacrosanctum-concilium_en.html"),
    ("Gaudium et Spes",         "constitution", 1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19651207_gaudium-et-spes_en.html"),
    ("Ad Gentes",               "decree",       1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651207_ad-gentes_en.html"),
    ("Presbyterorum Ordinis",   "decree",       1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651207_presbyterorum-ordinis_en.html"),
    ("Apostolicam Actuositatem","decree",       1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651118_apostolicam-actuositatem_en.html"),
    ("Optatam Totius",          "decree",       1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651028_optatam-totius_en.html"),
    ("Perfectae Caritatis",     "decree",       1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651028_perfectae-caritatis_en.html"),
    ("Christus Dominus",        "decree",       1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651028_christus-dominus_en.html"),
    ("Unitatis Redintegratio",  "decree",       1964, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19641121_unitatis-redintegratio_en.html"),
    ("Orientalium Ecclesiarum", "decree",       1964, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19641121_orientalium-ecclesiarum_en.html"),
    ("Inter Mirifica",          "decree",       1963, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19631204_inter-mirifica_en.html"),
    ("Gravissimum Educationis", "declaration",  1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decl_19651028_gravissimum-educationis_en.html"),
    ("Nostra Aetate",           "declaration",  1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decl_19651028_nostra-aetate_en.html"),
    ("Dignitatis Humanae",      "declaration",  1965, "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decl_19651207_dignitatis-humanae_en.html"),
    # Paul VI's brief closing the council, the council's last act (papal coverage plan, phase 1).
    ("In Spiritu Sancto (closing of the council)", "brief", 1965, "https://www.vatican.va/content/paul-vi/en/apost_letters/documents/hf_p-vi_apl_19651208_in-spiritu-sancto.html"),
    # The council's last days (papal coverage plan, phase 1; Carter, 29 Nov 2026): the joint
    # declaration read in its last public session, and its closing messages of 8 December
    # 1965, which vatican.va files under Paul VI's speeches, one page each (VATICAN_II_PARTS).
    ("Joint Catholic–Orthodox Declaration", "joint declaration", 1965, "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651207_common-declaration.html"),
    ("Closing Messages of the Council", "messages", 1965, "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-padri.html"),
]
# A Vatican II text that is not the council's own decree, by its title: its author.
VATICAN_II_AUTHORS = {
    "In Spiritu Sancto (closing of the council)": "Pope Paul VI",
    "Joint Catholic–Orthodox Declaration": "Pope Paul VI and Patriarch Athenagoras I",
}
# A Vatican II text in several pages, by its title: each page's label and URL, in the order
# they were read; the first is the entry's own page. The closing messages open with Paul
# VI's address to the council fathers, which introduced them.
VATICAN_II_PARTS = {
    "Closing Messages of the Council": [
        ("To the Council Fathers", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-padri.html"),
        ("To Rulers", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-governanti.html"),
        ("To Men of Thought and Science", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-intelletuali.html"),
        ("To Artists", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-artisti.html"),
        ("To Women", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-donne.html"),
        ("To the Workers", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-lavoratori.html"),
        ("To the Poor, the Sick and the Suffering", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-poveri.html"),
        ("To the Young", "https://www.vatican.va/content/paul-vi/en/speeches/1965/documents/hf_p-vi_spe_19651208_epilogo-concilio-giovani.html"),
    ],
}

_CANON_INDEX = "http://www.vatican.va/archive/cod-iuris-canonici/cic_index_en.html"
_CANON_BASE = "http://www.vatican.va"


def _client() -> httpx.Client:
    return httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": _UA})


def _fetch(client: httpx.Client, url: str) -> bytes | None:
    try:
        r = client.get(url)
        r.raise_for_status()
        return r.content
    except httpx.HTTPError as exc:
        print(f"  WARNING: failed {url}: {exc}", file=sys.stderr)
        return None


def _save(coll_dir: str, filename: str, data: bytes, force: bool) -> bool:
    path = os.path.join(coll_dir, filename)
    if os.path.exists(path) and not force:
        print(f"  skip (exists): {filename}")
        return True
    with open(path, "wb") as f:
        f.write(data)
    print(f"  saved: {filename} ({len(data):,} bytes)")
    return True


def vendor_medieval(force: bool) -> None:
    d = os.path.join(_SOURCES, "medieval")
    os.makedirs(d, exist_ok=True)
    manifest = []
    with _client() as client:
        for w in MEDIEVAL:
            fname = _slug(w["title"]) + ".xml"
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, w["url"])
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append({**w, "file": fname})
    _write_manifest(d, manifest)


def vendor_church_fathers(force: bool) -> None:
    d = os.path.join(_SOURCES, "church-fathers")
    os.makedirs(d, exist_ok=True)
    manifest_path = os.path.join(d, "manifest.json")
    previous = {}
    if os.path.exists(manifest_path):
        previous = {
            entry.get("file"): entry
            for entry in json.load(open(manifest_path, encoding="utf-8"))
        }
    manifest = []
    with _client() as client:
        for work in CHURCH_FATHERS:
            fname = work["file"]
            source_unchanged = previous.get(fname, {}).get("url") == work["url"]
            if not (os.path.exists(os.path.join(d, fname)) and not force
                    and source_unchanged):
                data = _fetch(client, work["url"])
                if data is None:
                    continue
                _save(d, fname, data, force or not source_unchanged)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append(work)
    _write_manifest(d, manifest)


@functools.cache
def _papal_labels() -> dict:
    sys.path.insert(0, _ROOT)
    import papal_genres

    return papal_genres.load()


def _papal_entry(coll_dir: str, title: str, author: str, year: int, url: str, slug: str,
                 fname: str) -> dict:
    """A papal manifest entry with its genre and form from the tracked papal_genres.csv
    (1.3b), so a re-vendor keeps them. A document with no row there stops the vendor."""
    collection = os.path.basename(coll_dir)
    labels = _papal_labels().get(slug)
    if labels is None or labels.collection != collection:
        raise SystemExit(f"papal_genres.csv has no row for {collection}/{slug}; add one, "
                         "citing the document's heading, before vendoring it")
    entry = {"title": title, "author": author, "year": year, "url": url, "slug": slug,
             "file": fname, "genre": labels.genre}
    if labels.form:
        entry["form"] = labels.form
    return entry


# Documents whose source moved from papalencyclicals.net to vatican.va's English (1.3c).
# `<slug>.html` stays the papalencyclicals.net file, vendored but unread, so the vatican.va
# page keeps its own file name.
_MOVED_TO_VATICAN = frozenset({
    "immortale-dei", "libertas", "rerum-novarum", "providentissimus-deus",
    "divinum-illud-munus", "mirae-caritatis", "pascendi-dominici-gregis",
    "spiritus-paraclitus", "quas-primas", "casti-connubii", "quadragesimo-anno",
    "mit-brennender-sorge", "divini-redemptoris", "mystici-corporis-christi",
    "divino-afflante-spiritu", "mediator-dei", "humani-generis", "munificentissimus-deus",
    "mater-et-magistra", "pacem-in-terris", "ecclesiam-suam", "mysterium-fidei",
    "humanae-vitae",
})


def _papal_file_name(slug: str, url: str) -> str:
    if url.endswith(".pdf"):
        return slug + ".pdf"        # a text published only as a PDF (5.4's Amoris Laetitia)
    if slug in _MOVED_TO_VATICAN:
        if "://www.vatican.va/" not in url:
            raise SystemExit(f"{slug}: 1.3c takes its text from vatican.va, not {url}")
        return url.rsplit("/", 1)[1]
    return slug + ".html"


def vendor_encyclicals(force: bool) -> None:
    d = os.path.join(_SOURCES, "encyclicals")
    os.makedirs(d, exist_ok=True)
    manifest = []
    seen_slugs: set[str] = set()
    with _client() as client:
        for title, author, year, url in ENCYCLICALS:
            base_slug = _slug(title)
            slug = base_slug if base_slug not in seen_slugs else f"{base_slug}-{year}"
            seen_slugs.add(slug)
            fname = _papal_file_name(slug, url)
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append(_papal_entry(d, title, author, year, url, slug, fname))
    _write_manifest(d, manifest)


APOSTOLIC_EXHORTATIONS = [
    # Pope Pius X
    ("Haerent Animo",               "Pope Pius X",       1908, "https://www.papalencyclicals.net/pius10/p10haer.htm"),
    # Pope Benedict XV (papal coverage plan, phase 2)
    ("Allorché fummo chiamati",    "Pope Benedict XV", 1915, "https://www.vatican.va/content/benedict-xv/en/apost_exhortations/documents/hf_ben-xv_exh_19150728_fummo-chiamati.html"),
    # Pope Pius XII
    ("Menti Nostrae",               "Pope Pius XII",     1950, "https://www.papalencyclicals.net/pius12/p12clerg.htm"),
    # Pope Pius XII (papal coverage plan, phase 2)
    ("The Ideal Film",             "Pope Pius XII",    1955, "https://www.vatican.va/content/pius-xii/en/apost_exhortations/documents/hf_p-xii_exh_25101955_ideal-film.html"),
    # Pope Paul VI
    ("Signum Magnum",               "Pope Paul VI",      1967, "https://www.vatican.va/content/paul-vi/en/apost_exhortations/documents/hf_p-vi_exh_19670513_signum-magnum.html"),
    ("Evangelica Testificatio",     "Pope Paul VI",      1971, "https://www.vatican.va/content/paul-vi/en/apost_exhortations/documents/hf_p-vi_exh_19710629_evangelica-testificatio.html"),
    ("Marialis Cultus",             "Pope Paul VI",      1974, "https://www.vatican.va/content/paul-vi/en/apost_exhortations/documents/hf_p-vi_exh_19740202_marialis-cultus.html"),
    ("Gaudete in Domino",           "Pope Paul VI",      1975, "https://www.vatican.va/content/paul-vi/en/apost_exhortations/documents/hf_p-vi_exh_19750509_gaudete-in-domino.html"),
    # Pope John Paul II
    ("Catechesi Tradendae",         "Pope John Paul II", 1979, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_16101979_catechesi-tradendae.html"),
    ("Familiaris Consortio",        "Pope John Paul II", 1981, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_19811122_familiaris-consortio.html"),
    ("Redemptionis Donum",          "Pope John Paul II", 1984, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_25031984_redemptionis-donum.html"),
    ("Reconciliatio et Paenitentia","Pope John Paul II", 1984, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_02121984_reconciliatio-et-paenitentia.html"),
    ("Christifideles Laici",        "Pope John Paul II", 1988, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_30121988_christifideles-laici.html"),
    ("Redemptoris Custos",          "Pope John Paul II", 1989, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_15081989_redemptoris-custos.html"),
    ("Pastores Dabo Vobis",         "Pope John Paul II", 1992, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_25031992_pastores-dabo-vobis.html"),
    ("Ecclesia in Africa",          "Pope John Paul II", 1995, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_14091995_ecclesia-in-africa.html"),
    ("Vita Consecrata",             "Pope John Paul II", 1996, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_25031996_vita-consecrata.html"),
    ("Ecclesia in America",         "Pope John Paul II", 1999, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_22011999_ecclesia-in-america.html"),
    ("Ecclesia in Asia",            "Pope John Paul II", 1999, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_06111999_ecclesia-in-asia.html"),
    ("Ecclesia in Oceania",         "Pope John Paul II", 2001, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_20011122_ecclesia-in-oceania.html"),
    ("Ecclesia in Europa",          "Pope John Paul II", 2003, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_20030628_ecclesia-in-europa.html"),
    ("Pastores Gregis",             "Pope John Paul II", 2003, "https://www.vatican.va/content/john-paul-ii/en/apost_exhortations/documents/hf_jp-ii_exh_20031016_pastores-gregis.html"),
    # Pope Benedict XVI
    ("Sacramentum Caritatis",       "Pope Benedict XVI", 2007, "https://www.vatican.va/content/benedict-xvi/en/apost_exhortations/documents/hf_ben-xvi_exh_20070222_sacramentum-caritatis.html"),
    ("Verbum Domini",               "Pope Benedict XVI", 2010, "https://www.vatican.va/content/benedict-xvi/en/apost_exhortations/documents/hf_ben-xvi_exh_20100930_verbum-domini.html"),
    ("Africae Munus",               "Pope Benedict XVI", 2011, "https://www.vatican.va/content/benedict-xvi/en/apost_exhortations/documents/hf_ben-xvi_exh_20111119_africae-munus.html"),
    ("Ecclesia in Medio Oriente",   "Pope Benedict XVI", 2012, "https://www.vatican.va/content/benedict-xvi/en/apost_exhortations/documents/hf_ben-xvi_exh_20120914_ecclesia-in-medio-oriente.html"),
    # Pope Francis. Amoris Laetitia's English is published only as a PDF (5.4, R6).
    ("Amoris Laetitia",             "Pope Francis",      2016, "https://www.vatican.va/content/dam/francesco/pdf/apost_exhortations/documents/papa-francesco_esortazione-ap_20160319_amoris-laetitia_en.pdf"),
    ("Gaudete et Exsultate",        "Pope Francis",      2018, "https://www.vatican.va/content/francesco/en/apost_exhortations/documents/papa-francesco_esortazione-ap_20180319_gaudete-et-exsultate.html"),
    ("Christus Vivit",              "Pope Francis",      2019, "https://www.vatican.va/content/francesco/en/apost_exhortations/documents/papa-francesco_esortazione-ap_20190325_christus-vivit.html"),
    ("Querida Amazonia",            "Pope Francis",      2020, "https://www.vatican.va/content/francesco/en/apost_exhortations/documents/papa-francesco_esortazione-ap_20200202_querida-amazonia.html"),
    ("Laudate Deum",                "Pope Francis",      2023, "https://www.vatican.va/content/francesco/en/apost_exhortations/documents/20231004-laudate-deum.html"),
    ("C'est la confiance",          "Pope Francis",      2023, "https://www.vatican.va/content/francesco/en/apost_exhortations/documents/20231015-santateresa-delbambinogesu.html"),
    # Pope Leo XIV
    ("Dilexi te",                   "Pope Leo XIV",      2025, "https://www.vatican.va/content/leo-xiv/en/apost_exhortations/documents/20251004-dilexi-te.html"),
]


def vendor_apostolic_exhortations(force: bool) -> None:
    d = os.path.join(_SOURCES, "apostolic-exhortations")
    os.makedirs(d, exist_ok=True)
    manifest = []
    seen_slugs: set[str] = set()
    with _client() as client:
        for title, author, year, url in APOSTOLIC_EXHORTATIONS:
            base_slug = _slug(title)
            slug = base_slug if base_slug not in seen_slugs else f"{base_slug}-{year}"
            seen_slugs.add(slug)
            fname = _papal_file_name(slug, url)
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append(_papal_entry(d, title, author, year, url, slug, fname))
    _write_manifest(d, manifest)


PAPAL_DOCUMENTS = [
    # Historical Papal Bulls
    ("Unam Sanctam",               "Pope Boniface VIII",  1302, "https://www.papalencyclicals.net/bon08/b8unam.htm"),
    ("Exsurge Domine",             "Pope Leo X",          1520, "https://www.papalencyclicals.net/leo10/l10exdom.htm"),
    ("Sublimis Deus",              "Pope Paul III",       1537, "https://www.papalencyclicals.net/paul03/p3subli.htm"),
    # Apostolic letters and constitutions — Benedict XV
    ("Maximum Illud",             "Pope Benedict XV",  1919, "https://www.vatican.va/content/benedict-xv/en/apost_letters/documents/hf_ben-xv_apl_19191130_maximum-illud.html"),
    # Apostolic letters, constitutions and motu proprios — Paul VI
    ("Summi Dei Verbum",          "Pope Paul VI",      1963, "https://www.vatican.va/content/paul-vi/en/apost_letters/documents/hf_p-vi_apl_19631104_summi-dei-verbum.html"),
    ("Paenitemini",               "Pope Paul VI",      1966, "https://www.vatican.va/content/paul-vi/en/apost_constitutions/documents/hf_p-vi_apc_19660217_paenitemini.html"),
    ("Indulgentiarum Doctrina",   "Pope Paul VI",      1967, "https://www.vatican.va/content/paul-vi/en/apost_constitutions/documents/hf_p-vi_apc_01011967_indulgentiarum-doctrina.html"),
    ("Solemni Hac Liturgia (Credo of the People of God)","Pope Paul VI",      1968, "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19680630_credo.html"),
    ("Octogesima Adveniens",      "Pope Paul VI",      1971, "https://www.vatican.va/content/paul-vi/en/apost_letters/documents/hf_p-vi_apl_19710514_octogesima-adveniens.html"),
    # Apostolic Letters — John Paul II
    ("Salvifici Doloris",          "Pope John Paul II",   1984, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1984/documents/hf_jp-ii_apl_11021984_salvifici-doloris.html"),
    ("Mulieris Dignitatem",        "Pope John Paul II",   1988, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1988/documents/hf_jp-ii_apl_15081988_mulieris-dignitatem.html"),
    ("Ordinatio Sacerdotalis",     "Pope John Paul II",   1994, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1994/documents/hf_jp-ii_apl_19940522_ordinatio-sacerdotalis.html"),
    ("Tertio Millennio Adveniente","Pope John Paul II",   1994, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1994/documents/hf_jp-ii_apl_19941110_tertio-millennio-adveniente.html"),
    ("Orientale Lumen",            "Pope John Paul II",   1995, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1995/documents/hf_jp-ii_apl_19950502_orientale-lumen.html"),
    ("Dies Domini",                "Pope John Paul II",   1998, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1998/documents/hf_jp-ii_apl_05071998_dies-domini.html"),
    ("Novo Millennio Ineunte",     "Pope John Paul II",   2001, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2001/documents/hf_jp-ii_apl_20010106_novo-millennio-ineunte.html"),
    ("Rosarium Virginis Mariae",   "Pope John Paul II",   2002, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2002/documents/hf_jp-ii_apl_20021016_rosarium-virginis-mariae.html"),
    ("Vicesimus Quintus Annus",   "Pope John Paul II", 1988, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1988/documents/hf_jp-ii_apl_19881204_vicesimus-quintus-annus.html"),
    ("Apostolos Suos",            "Pope John Paul II", 1998, "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_22071998_apostolos-suos.html"),
    ("Incarnationis Mysterium",   "Pope John Paul II", 1998, "https://www.vatican.va/content/john-paul-ii/en/bulls/documents/hf_jp-ii_doc_19981129_bolla-incarnationis-mysterium.html"),
    # Apostolic Letters — Benedict XVI
    ("Ubicumque et Semper",        "Pope Benedict XVI",   2010, "https://www.vatican.va/content/benedict-xvi/en/apost_letters/documents/hf_ben-xvi_apl_20100921_ubicumque-et-semper.html"),
    ("Porta Fidei",                "Pope Benedict XVI",   2011, "https://www.vatican.va/content/benedict-xvi/en/motu_proprio/documents/hf_ben-xvi_motu-proprio_20111011_porta-fidei.html"),
    # Apostolic Letters — Francis
    ("Misericordia et Misera",     "Pope Francis",        2016, "https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco-lettera-ap_20161120_misericordia-et-misera.html"),
    ("Patris Corde",               "Pope Francis",        2020, "https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco-lettera-ap_20201208_patris-corde.html"),
    ("Misericordiae Vultus",      "Pope Francis",      2015, "https://www.vatican.va/content/francesco/en/bulls/documents/papa-francesco_bolla_20150411_misericordiae-vultus.html"),
    ("Desiderio Desideravi",      "Pope Francis",      2022, "https://www.vatican.va/content/francesco/en/apost_letters/documents/20220629-lettera-ap-desiderio-desideravi.html"),
    # Apostolic Letters — Leo XIV
    ("In Unitate Fidei",          "Pope Leo XIV",      2025, "https://www.vatican.va/content/leo-xiv/en/apost_letters/documents/20251123-in-unitate-fidei.html"),
    # Papal coverage plan, phase 2: apostolic letters, constitutions and motu proprios,
    # Paul VI to Leo XIV. Vultum Dei Quaerere, whose English is only a PDF that loses its
    # small capitals' letters, follows in its own PR.
    ("Multiformis Sapientia Dei",  "Pope Paul VI",     1970, "https://www.vatican.va/content/paul-vi/en/apost_letters/documents/hf_p-vi_apl_19700927_multiformis-sapientia.html"),
    ("Amoris Officio",             "Pope Paul VI",     1971, "https://www.vatican.va/content/paul-vi/en/apost_letters/documents/hf_p-vi_apl_19710715_amoris-officio.html"),
    ("Scripturarum Thesaurus",     "Pope John Paul II",1979, "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/hf_jp-ii_apc_19790425_scripturarum-thesaurus.html"),
    ("Rutilans Agmen",             "Pope John Paul II",1979, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1979/documents/hf_jp-ii_apl_08051979_rutilans-agmen.html"),
    ("A Concilio Constantinopolitano I","Pope John Paul II",1981, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1981/documents/hf_jp-ii_apl_25031981_a-concilio-constantinopolitano-i.html"),
    ("Dilecti Amici",              "Pope John Paul II",1985, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1985/documents/hf_jp-ii_apl_31031985_dilecti-amici.html"),
    ("Augustinum Hipponensem",     "Pope John Paul II",1986, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1986/documents/hf_jp-ii_apl_26081986_augustinum-hipponensem.html"),
    ("Sescentesima Anniversaria",  "Pope John Paul II",1987, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1987/documents/hf_jp-ii_apl_05061987_sescentesima-anniversaria.html"),
    ("Duodecimum Saeculum","Pope John Paul II",1987, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1987/documents/hf_jp-ii_apl_19871204_duodecim-saeculum.html"),
    ("Letter to All Consecrated Persons for the Marian Year","Pope John Paul II",1988, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1988/documents/hf_jp-ii_apl_19880522_litterae-encyclicae.html"),
    ("Fidei Depositum",            "Pope John Paul II",1992, "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/hf_jp-ii_apc_19921011_fidei-depositum.html"),
    ("Apostolic Letter for the Fourth Centenary of the Union of Brest","Pope John Paul II",1995, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1995/documents/hf_jp-ii_apl_19951112_iv-cent-union-brest.html"),
    ("Apostolic Letter for the 350th Anniversary of the Union of Uzhorod","Pope John Paul II",1996, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1996/documents/hf_jp-ii_apl_19960418_union-uzhorod.html"),
    ("Laetamur Magnopere",         "Pope John Paul II",1997, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1997/documents/hf_jp-ii_apl_15081997_laetamur.html"),
    ("Divini Amoris Scientia",     "Pope John Paul II",1997, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/1997/documents/hf_jp-ii_apl_19101997_divini-amoris.html"),
    ("Spes Aedificandi",           "Pope John Paul II",1999, "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_01101999_co-patronesses-europe.html"),
    ("Apostolic Letter for the Third Centenary of the Union of the Greek-Catholic Church of Romania","Pope John Paul II",2000, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2000/documents/hf_jp-ii_apl_20000720_unione-romania-roma.html"),
    ("E Sancti Thomae Mori",       "Pope John Paul II",2000, "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_20001031_thomas-more.html"),
    ("Apostolic Letter for the 1700th Anniversary of the Baptism of the Armenian People","Pope John Paul II",2001, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2001/documents/hf_jp-ii_apl_20010217_battesimo-armenia.html"),
    ("Apostolic Letter to the Catholic People of Hungary for the Conclusion of the Hungarian Millennium","Pope John Paul II",2001, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2001/documents/hf_jp-ii_apl_20010725_millennio-hungarico.html"),
    ("Spiritus et Sponsa",         "Pope John Paul II",2003, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2003/documents/hf_jp-ii_apl_20031204_spiritus-et-sponsa.html"),
    ("Mane Nobiscum Domine",       "Pope John Paul II",2004, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2004/documents/hf_jp-ii_apl_20041008_mane-nobiscum-domine.html"),
    ("The Rapid Development",      "Pope John Paul II",2005, "https://www.vatican.va/content/john-paul-ii/en/apost_letters/2005/documents/hf_jp-ii_apl_20050124_il-rapido-sviluppo.html"),
    ("Apostolic Letter on the Seventh Centenary of the Death of Blessed John Duns Scotus","Pope Benedict XVI",2008, "https://www.vatican.va/content/benedict-xvi/en/apost_letters/documents/hf_ben-xvi_apl_20081028_duns-scoto.html"),
    ("Apostolic Letter Proclaiming Saint John of Avila a Doctor of the Church","Pope Benedict XVI",2012, "https://www.vatican.va/content/benedict-xvi/en/apost_letters/documents/hf_ben-xvi_apl_20121007_giovanni-avila.html"),
    ("Apostolic Letter to All Consecrated People for the Year of Consecrated Life","Pope Francis",     2014, "https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco_lettera-ap_20141121_lettera-consacrati.html"),
    ("Vultum Dei Quaerere",        "Pope Francis",     2016, "https://www.vatican.va/content/dam/francesco/pdf/apost_constitutions/documents/papa-francesco_costituzione-ap_20160629_vultum-dei-quaerere_en.pdf"),
    ("Aperuit Illis",              "Pope Francis",     2019, "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20190930_aperuit-illis.html"),
    ("Admirabile Signum",          "Pope Francis",     2019, "https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco-lettera-ap_20191201_admirabile-signum.html"),
    ("Scripturae Sacrae Affectus", "Pope Francis",     2020, "https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco-lettera-ap_20200930_scripturae-sacrae-affectus.html"),
    ("Candor Lucis Aeternae",      "Pope Francis",     2021, "https://www.vatican.va/content/francesco/en/apost_letters/documents/papa-francesco-lettera-ap_20210325_centenario-dante.html"),
    ("Totum Amoris Est",           "Pope Francis",     2022, "https://www.vatican.va/content/francesco/en/apost_letters/documents/20221228-totum-amoris-est.html"),
    ("Sublimitas et Miseria Hominis","Pope Francis",     2023, "https://www.vatican.va/content/francesco/en/apost_letters/documents/20230619-sublimitas-et-miseria-hominis.html"),
    ("Spes Non Confundit",         "Pope Francis",     2024, "https://www.vatican.va/content/francesco/en/bulls/documents/20240509_spes-non-confundit_bolla-giubileo2025.html"),
    ("Drawing New Maps of Hope",   "Pope Leo XIV",     2025, "https://www.vatican.va/content/leo-xiv/en/apost_letters/documents/20251027-disegnare-nuove-mappe.html"),
    ("A Fidelity That Generates the Future","Pope Leo XIV",     2025, "https://www.vatican.va/content/leo-xiv/en/apost_letters/documents/20251208-una-fedelta.html"),
    ("Apostolic Letter on the Importance of Archaeology","Pope Leo XIV",     2025, "https://www.vatican.va/content/leo-xiv/en/apost_letters/documents/20251211-nel-centenario-piac.html"),
]


def vendor_papal_documents(force: bool) -> None:
    d = os.path.join(_SOURCES, "papal-documents")
    os.makedirs(d, exist_ok=True)
    manifest = []
    seen_slugs: set[str] = set()
    with _client() as client:
        for title, author, year, url in PAPAL_DOCUMENTS:
            base_slug = _slug(title)
            slug = base_slug if base_slug not in seen_slugs else f"{base_slug}-{year}"
            seen_slugs.add(slug)
            fname = _papal_file_name(slug, url)
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append(_papal_entry(d, title, author, year, url, slug, fname))
    _write_manifest(d, manifest)


# Doctrinal documents of the Dicastery for the Doctrine of the Faith (the Congregation
# for the Doctrine of the Faith before 5 June 2022). A curated teaching subset. Left out:
# rulings on individual theologians, judgments on particular alleged apparitions and the
# Fatima dossier, procedural and penal norms, and press material. The 2024 general norms
# for discerning alleged supernatural phenomena are kept because they state how the
# Church judges such claims. The issuer is the name printed at publication; genre is the
# document's own designation.
_DDF = "https://www.vatican.va/roman_curia/congregations/cfaith/documents/"
_SCDF = "Sacred Congregation for the Doctrine of the Faith"
_CDF = "Congregation for the Doctrine of the Faith"
_DDFN = "Dicastery for the Doctrine of the Faith"
_CCDDS = "https://www.vatican.va/roman_curia/congregations/ccdds/documents/"
_CDWDS = "Congregation for Divine Worship and the Discipline of the Sacraments"

ROMAN_CURIA = [
    # (title, issuer, year, genre, url)
    ("Cum Oecumenicum Concilium", _SCDF, 1966, "Letter", _DDF + "rc_con_cfaith_doc_19660724_epistula_en.html"),
    ("Mysterium Filii Dei", _SCDF, 1972, "Declaration", _DDF + "rc_con_cfaith_doc_19720221_mysterium-filii-dei_en.html"),
    ("Mysterium Ecclesiae", _SCDF, 1973, "Declaration", _DDF + "rc_con_cfaith_doc_19730705_mysterium-ecclesiae_en.html"),
    ("Declaration on Procured Abortion", _SCDF, 1974, "Declaration", _DDF + "rc_con_cfaith_doc_19741118_declaration-abortion_en.html"),
    ("Christian Faith and Demonology", _SCDF, 1975, "Study", _DDF + "rc_con_cfaith_doc_19750626_fede-cristiana-demonologia_en.html"),
    ("Persona Humana", _SCDF, 1975, "Declaration", _DDF + "rc_con_cfaith_doc_19751229_persona-humana_en.html"),
    ("Inter Insigniores", _SCDF, 1976, "Declaration", _DDF + "rc_con_cfaith_doc_19761015_inter-insigniores_en.html"),
    ("Recentiores Episcoporum Synodi", _SCDF, 1979, "Letter", _DDF + "rc_con_cfaith_doc_19790517_escatologia_en.html"),
    ("Iura et Bona", _SCDF, 1980, "Declaration", _DDF + "rc_con_cfaith_doc_19800505_eutanasia_en.html"),
    ("Pastoralis Actio", _SCDF, 1980, "Instruction", _DDF + "rc_con_cfaith_doc_19801020_pastoralis_actio_en.html"),
    ("Sacerdotium Ministeriale", _SCDF, 1983, "Letter", _DDF + "rc_con_cfaith_doc_19830806_sacerdotium-ministeriale_en.html"),
    ("Declaration on Masonic Associations", _SCDF, 1983, "Declaration", _DDF + "rc_con_cfaith_doc_19831126_declaration-masonic_en.html"),
    ("Libertatis Nuntius", _SCDF, 1984, "Instruction", _DDF + "rc_con_cfaith_doc_19840806_theology-liberation_en.html"),
    ("Libertatis Conscientia", _SCDF, 1986, "Instruction", _DDF + "rc_con_cfaith_doc_19860322_freedom-liberation_en.html"),
    ("Homosexualitatis Problema", _SCDF, 1986, "Letter", _DDF + "rc_con_cfaith_doc_19861001_homosexual-persons_en.html"),
    ("Donum Vitae", _SCDF, 1987, "Instruction", _DDF + "rc_con_cfaith_doc_19870222_respect-for-human-life_en.html"),
    ("Orationis Formas", _CDF, 1989, "Letter", _DDF + "rc_con_cfaith_doc_19891015_meditazione-cristiana_en.html"),
    ("Donum Veritatis", _CDF, 1990, "Instruction", _DDF + "rc_con_cfaith_doc_19900524_theologian-vocation_en.html"),
    ("Communionis Notio", _CDF, 1992, "Letter", _DDF + "rc_con_cfaith_doc_28051992_communionis-notio_en.html"),
    ("Considerations on Legislative Proposals on the Non-Discrimination of Homosexual Persons", _CDF, 1992, "Considerations", _DDF + "rc_con_cfaith_doc_19920724_homosexual-persons_en.html"),
    ("Responses on Uterine Isolation", _CDF, 1994, "Responses", _DDF + "rc_con_cfaith_doc_31071994_uterine-isolation_en.html"),
    ("Annus Internationalis Familiae", _CDF, 1994, "Letter", _DDF + "rc_con_cfaith_doc_14091994_rec-holy-comm-by-divorced_en.html"),
    ("Responsum ad Dubium on Ordinatio Sacerdotalis", _CDF, 1995, "Responsum", _DDF + "rc_con_cfaith_doc_19951028_dubium-ordinatio-sac_en.html"),
    ("Doctrinal Commentary on the Concluding Formula of the Professio Fidei", _CDF, 1998, "Doctrinal Commentary", _DDF + "rc_con_cfaith_doc_1998_professio-fidei_en.html"),
    ("The Primacy of the Successor of Peter in the Mystery of the Church", _CDF, 1998, "Considerations", _DDF + "rc_con_cfaith_doc_19981031_primato-successore-pietro_en.html"),
    ("Note on the Expression Sister Churches", _CDF, 2000, "Note", _DDF + "rc_con_cfaith_doc_20000630_chiese-sorelle_en.html"),
    ("Dominus Iesus", _CDF, 2000, "Declaration", _DDF + "rc_con_cfaith_doc_20000806_dominus-iesus_en.html"),
    ("Response on the Validity of Baptism Conferred by the Church of Jesus Christ of Latter-day Saints", _CDF, 2001, "Response", _DDF + "rc_con_cfaith_doc_20010605_battesimo_mormoni_en.html"),
    ("Doctrinal Note on the Participation of Catholics in Political Life", _CDF, 2002, "Doctrinal Note", _DDF + "rc_con_cfaith_doc_20021124_politica_en.html"),
    ("Considerations Regarding Proposals to Give Legal Recognition to Unions Between Homosexual Persons", _CDF, 2003, "Considerations", _DDF + "rc_con_cfaith_doc_20030731_homosexual-unions_en.html"),
    ("Letter on the Collaboration of Men and Women in the Church and in the World", _CDF, 2004, "Letter", _DDF + "rc_con_cfaith_doc_20040731_collaboration_en.html"),
    ("Note on the Minister of the Sacrament of the Anointing of the Sick", _CDF, 2005, "Note", _DDF + "rc_con_cfaith_doc_20050211_unzione-infermi_en.html"),
    ("Responses to Some Questions Regarding Certain Aspects of the Doctrine on the Church", _CDF, 2007, "Responses", _DDF + "rc_con_cfaith_doc_20070629_responsa-quaestiones_en.html"),
    ("Responses on Artificial Nutrition and Hydration", _CDF, 2007, "Responses", _DDF + "rc_con_cfaith_doc_20070801_risposte-usa_en.html"),
    ("Doctrinal Note on Some Aspects of Evangelization", _CDF, 2007, "Doctrinal Note", _DDF + "rc_con_cfaith_doc_20071203_nota-evangelizzazione_en.html"),
    ("Response on the Validity of Baptism", _CDF, 2008, "Response", _DDF + "rc_con_cfaith_doc_20080201_validity-baptism_en.html"),
    ("Dignitas Personae", _CDF, 2008, "Instruction", _DDF + "rc_con_cfaith_doc_20081208_dignitas-personae_en.html"),
    ("Clarification on Procured Abortion", _CDF, 2009, "Clarification", _DDF + "rc_con_cfaith_doc_20090711_aborto-procurato_en.html"),
    ("Iuvenescit Ecclesia", _CDF, 2016, "Letter", _DDF + "rc_con_cfaith_doc_20160516_iuvenescit-ecclesia_en.html"),
    ("Ad Resurgendum cum Christo", _CDF, 2016, "Instruction", _DDF + "rc_con_cfaith_doc_20160815_ad-resurgendum-cum-christo_en.html"),
    ("Oeconomicae et Pecuniariae Quaestiones", _CDF, 2018, "Considerations", _DDF + "rc_con_cfaith_doc_20180106_oeconomicae-et-pecuniariae_en.html"),
    ("Placuit Deo", _CDF, 2018, "Letter", _DDF + "rc_con_cfaith_doc_20180222_placuit-deo_en.html"),
    ("Letter to the Bishops on the Revision of Catechism 2267 on the Death Penalty", _CDF, 2018, "Letter", _DDF + "rc_con_cfaith_doc_20180801_lettera-vescovi-penadimorte_en.html"),
    ("Doctrinal Note on the Modification of the Sacramental Formula of Baptism", _CDF, 2020, "Doctrinal Note", _DDF + "rc_cdf_doc_20200624_responsum-nota-battesimo_en.html"),
    ("Samaritanus Bonus", _CDF, 2020, "Letter", _DDF + "rc_con_cfaith_doc_20200714_samaritanus-bonus_en.html"),
    ("Note on the Morality of Using Some Anti-Covid-19 Vaccines", _CDF, 2020, "Note", _DDF + "rc_con_cfaith_doc_20201221_nota-vaccini-anticovid_en.html"),
    ("Responsum to a Dubium Regarding the Blessing of the Unions of Persons of the Same Sex", _CDF, 2021, "Responsum", _DDF + "rc_con_cfaith_doc_20210222_responsum-dubium-unioni_en.html"),
    ("Responses of the Holy Father to the Dubia of Two Cardinals", _DDFN, 2023, "Responses", "https://www.vatican.va/roman_curia/congregations/cfaith/documents/rc_con_cfaith_risposta-dubia-2023_en.html"),
    ("Responses to Cardinal Duka on the Eucharist for the Divorced in a New Union", _DDFN, 2023, "Responses", _DDF + "rc_con_cfaith_pro_20230925_risposte-card-duka_en.html"),
    ("Responses to Bishop Negri on Baptism and Marriage for Transgender and Homosexual Persons", _DDFN, 2023, "Responses", _DDF + "rc_ddf_20231031-documento-mons-negri_en.html"),
    ("Response to Bishop Cortes on Catholic Membership in Freemasonry", _DDFN, 2023, "Response", _DDF + "rc_ddf_doc_20231113_richiesta-cortes-massoneria_en.html"),
    ("Response to Cardinal Zuppi on the Preservation of the Ashes of the Deceased", _DDFN, 2023, "Response", _DDF + "rc_ddf_doc_20231209_risposta-card-zuppi-ceneri_en.html"),
    ("Fiducia Supplicans", _DDFN, 2023, "Declaration", _DDF + "rc_ddf_doc_20231218_fiducia-supplicans_en.html"),
    ("Gestis Verbisque", _DDFN, 2024, "Note", _DDF + "rc_ddf_doc_20240202_gestis-verbisque_en.html"),
    ("Dignitas Infinita", _DDFN, 2024, "Declaration", _DDF + "rc_ddf_doc_20240402_dignitas-infinita_en.html"),
    ("Norms for Proceeding in the Discernment of Alleged Supernatural Phenomena", _DDFN, 2024, "Norms", _DDF + "rc_ddf_doc_20240517_norme-fenomeni-soprannaturali_en.html"),
    ("Antiqua et Nova", _DDFN, 2025, "Note", _DDF + "rc_ddf_doc_20250128_antiqua-et-nova_en.html"),
    ("Mater Populi Fidelis", _DDFN, 2025, "Doctrinal Note", _DDF + "rc_ddf_doc_20251104_mater-populi-fidelis_en.html"),
    ("Una Caro", _DDFN, 2025, "Doctrinal Note", _DDF + "rc_ddf_doc_20251125_una-caro_en.html"),
    ("A Journey of Hope", _DDFN, 2026, "Doctrinal Note", _DDF + "rc_ddf_doc_20260916_nota-cammino-speranza_en.html"),
    # 5.3b: the worship congregation's liturgical norms, in the Holy See's own English
    # (neither page names an ICEL translation; 5.2).
    ("Redemptionis Sacramentum", _CDWDS, 2004, "Instruction", _CCDDS + "rc_con_ccdds_doc_20040423_redemptionis-sacramentum_en.html"),
    ("Directory on Popular Piety and the Liturgy", _CDWDS, 2001, "Directory", _CCDDS + "rc_con_ccdds_doc_20020513_vers-direttorio_en.html"),
    # 5.3a, further DDF teaching texts (Carter, 5 Dec 2026): Venite ad me and the 34 other
    # English teaching documents in the office's complete list that the scope above lets
    # in, from the 2026-11-29 expansion sweep (section 3). Appended, so the 62 above keep
    # their order.
    ("Venite ad Me", _DDFN, 2026, "Considerations", _DDF + "rc_ddf_doc_20261022_venite-ad-me_en.html"),
    ("Profession of Faith and Oath of Fidelity", _CDF, 1989, "Profession of Faith", _DDF + "rc_con_cfaith_doc_19880701_professio-fidei_en.html"),
    ("Instruction on Prayers for Healing", _CDF, 2000, "Instruction", _DDF + "rc_con_cfaith_doc_20001123_istruzione_en.html"),
    ("Note on the Force of the Doctrinal Decrees Concerning the Thought and Work of Fr Antonio Rosmini Serbati", _CDF, 2001, "Note", _DDF + "rc_con_cfaith_doc_20010701_rosmini_en.html"),
    ("Decisions on the Translation of Carnis Resurrectionem in the Apostles' Creed", _SCDF, 1983, "Decisions", _DDF + "rc_con_cfaith_doc_19831214_carnis-resurrectionem_en.html"),
    ("Responses on Sterilization in Catholic Hospitals", _SCDF, 1975, "Responses", _DDF + "rc_con_cfaith_doc_19750313_quaecumque-sterilizatio_en.html"),
    ("Observations on the Final Report of ARCIC", _SCDF, 1982, "Observations", _DDF + "rc_con_cfaith_doc_19820327_animadversiones_en.html"),
    ("Letter to Bishop Alan Clark on the Final Report of ARCIC", _SCDF, 1982, "Letter", _DDF + "rc_con_cfaith_doc_19820327_arcic_en.html"),
    ("Observations on Salvation and the Church of ARCIC II", _CDF, 1988, "Observations", _DDF + "rc_con_cfaith_doc_19881118_chiesa-salvezza_en.html"),
    ("Notification on the Abolition of the Index of Books", _SCDF, 1966, "Notification", _DDF + "rc_con_cfaith_doc_19660614_de-indicis-libr-prohib_en.html"),
    ("Decree on Canons 1399 and 2318 No Longer in Force", _SCDF, 1966, "Decree", _DDF + "rc_con_cfaith_doc_19661115_decretum_en.html"),
    ("Letter to Ordinaries on the Norms for Exorcism", _SCDF, 1985, "Letter", _DDF + "rc_con_cfaith_doc_19850924_exorcism_en.html"),
    ("The Moral Norm of Humanae Vitae and Pastoral Duty", _CDF, 1989, "Note", _DDF + "rc_con_cfaith_doc_19890216_norma-morale_en.html"),
    ("Sacramentum Paenitentiae", _SCDF, 1972, "Norms", _DDF + "rc_con_cfaith_doc_19720616_sacramentum-paenitentiae_en.html"),
    ("Response on General Absolution", _SCDF, 1978, "Response", _DDF + "rc_con_cfaith_doc_19780120_assoluzione-generale_en.html"),
    ("Cum de Fragmentis", _SCDF, 1972, "Declaration", _DDF + "rc_con_cfaith_doc_19720502_de-fragmentis-eucharisticis_en.html"),
    ("Letter on the Indissolubility of Marriage", _SCDF, 1973, "Letter", _DDF + "rc_con_cfaith_doc_19730411_indissolubilitate-matrimonii_en.html"),
    ("Declaration on the Approval of Translations of the Sacramental Formulas", _SCDF, 1974, "Declaration", _DDF + "rc_con_cfaith_doc_19740125_instauratio-liturgica_en.html"),
    ("Decree on the Public Celebration of Mass for Other Christians Who Have Died", _SCDF, 1976, "Decree", _DDF + "rc_con_cfaith_doc_19760611_aliis-christianis-defunctis_en.html"),
    ("Decree on Cases in Which Impotence Renders Marriage Null", _SCDF, 1977, "Decree", _DDF + "rc_con_cfaith_doc_19770513_impotentia_en.html"),
    ("Declaration on the Status of Catholics Becoming Freemasons", _SCDF, 1981, "Declaration", _DDF + "rc_con_cfaith_doc_19810217_massoni_en.html"),
    ("Responses on Communion by Intinction and under the Species of Wine Alone", _SCDF, 1982, "Responses", _DDF + "rc_con_cfaith_doc_19821029_per-intinctionem_en.html"),
    ("Letter on the Cremation of Amputated Members and Foetuses", _SCDF, 1967, "Letter", _DDF + "rc_con_cfaith_doc_19670307_dubia-prop-foetus_en.html"),
    ("Notification on the Validity of Baptism Conferred by the Christian Community", _CDF, 1991, "Notification", _DDF + "rc_con_cfaith_doc_19910309_bapt-christian-community_en.html"),
    ("Notification on the Validity of Baptism Conferred in The New Church", _CDF, 1992, "Notification", _DDF + "rc_con_cfaith_doc_19921120_bapt-new-church_en.html"),
    ("Concerning the Reply on the Teaching Contained in Ordinatio Sacerdotalis", _CDF, 1995, "Commentary", _DDF + "rc_con_cfaith_doc_19951028_commento-dubium-ordinatio-sac_en.html"),
    ("Circular Letter on Low-Gluten Altar Breads and Mustum", _CDF, 2003, "Letter", _DDF + "rc_con_cfaith_doc_20030724_pane-senza-glutine_en.html"),
    ("Commentary on the Responses Regarding Certain Aspects of the Doctrine on the Church", _CDF, 2007, "Commentary", _DDF + "rc_con_cfaith_doc_20070629_commento-responsa_en.html"),
    ("Commentary on the Responses on Artificial Nutrition and Hydration", _CDF, 2007, "Commentary", _DDF + "rc_con_cfaith_doc_20070801_nota-commento_en.html"),
    ("Note on the Banalization of Sexuality", _CDF, 2010, "Note", _DDF + "rc_con_cfaith_doc_20101221_luce-del-mondo_en.html"),
    ("Note with Pastoral Recommendations for the Year of Faith", _CDF, 2012, "Note", _DDF + "rc_con_cfaith_doc_20120106_nota-anno-fede_en.html"),
    ("Article of Commentary on the Responsum ad Dubium on Blessings", _CDF, 2021, "Commentary", _DDF + "rc_con_cfaith_doc_20210222_articolo-responsum-dubium-unioni_en.html"),
    ("Letter on Eucharistic Communion for Single Mothers", _DDFN, 2023, "Letter", _DDF + "rc_ddf_doc_20231213_risposta-madri-single_en.html"),
    ("Instruction on Social Communication and the Doctrine of the Faith", _CDF, 1992, "Instruction", _DDF + "rc_con_cfaith_doc_19920330_istruzione-pccs_en.html"),
    ("Letter to the Brothers of Charity on Patients in Psychiatric Hospitals", _CDF, 2020, "Letter", _DDF + "rc_con_cfaith_doc_20200330_lettera-fratellidellacarita-belgio_en.html"),
]


def vendor_roman_curia(force: bool) -> None:
    d = os.path.join(_SOURCES, "roman-curia")
    os.makedirs(d, exist_ok=True)
    manifest = []
    seen_slugs: set[str] = set()
    with _client() as client:
        for title, issuer, year, genre, url in ROMAN_CURIA:
            base_slug = _slug(title)
            slug = base_slug if base_slug not in seen_slugs else f"{base_slug}-{year}"
            seen_slugs.add(slug)
            fname = slug + ".html"
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append({"title": title, "author": issuer, "year": year, "genre": genre,
                             "url": url, "slug": slug, "file": fname})
    _write_manifest(d, manifest)


# The papal coverage plan's phase 3 (docs/corpus-cleanup/papal-coverage-plan.md, section 1's
# "Legislation for Church law"): the popes' laws since 1947 with English on vatican.va,
# published in Church law (`ingest/papal_law.py`) from `sources/papal-law/`, a directory that
# is no collection's. Ecclesiae Sanctae (1966) is not here yet: its four sets of norms each
# number their own parts, which the reader needs set out by hand first.
LEGISLATION = [
    # (title, author, year, genre, url)
    ("Provida Mater Ecclesia", "Pope Pius XII", 1947, "apostolic-constitution",
     "https://www.vatican.va/content/pius-xii/en/apost_constitutions/documents/hf_p-xii_apc_19470202_provida-mater-ecclesia.html"),
    ("Primo Feliciter", "Pope Pius XII", 1948, "motu-proprio",
     "https://www.vatican.va/content/pius-xii/en/motu_proprio/documents/hf_p-xii_motu-proprio_19480312_primo-feliciter.html"),
    ("Sacram Liturgiam", "Pope Paul VI", 1964, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19640125_sacram-liturgiam.html"),
    ("Apostolica Sollicitudo", "Pope Paul VI", 1965, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19650915_apostolica-sollicitudo.html"),
    ("Ecclesiae Sanctae", "Pope Paul VI", 1966, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19660806_ecclesiae-sanctae.html"),
    ("Sacrum Diaconatus Ordinem", "Pope Paul VI", 1967, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19670618_sacrum-diaconatus.html"),
    ("Mysterii Paschalis", "Pope Paul VI", 1969, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19690214_mysterii-paschalis.html"),
    ("Missale Romanum", "Pope Paul VI", 1969, "apostolic-constitution",
     "https://www.vatican.va/content/paul-vi/en/apost_constitutions/documents/hf_p-vi_apc_19690403_missale-romanum.html"),
    ("Matrimonia Mixta", "Pope Paul VI", 1970, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19700331_matrimonia-mixta.html"),
    ("Causas Matrimoniales", "Pope Paul VI", 1971, "motu-proprio",
     "https://www.vatican.va/content/paul-vi/en/motu_proprio/documents/hf_p-vi_motu-proprio_19710328_causas-matrimoniales.html"),
    ("Sacram Unctionem Infirmorum", "Pope Paul VI", 1972, "apostolic-constitution",
     "https://www.vatican.va/content/paul-vi/en/apost_constitutions/documents/hf_p-vi_apc_19721130_sacram-unctionem.html"),
    ("Sapientia Christiana", "Pope John Paul II", 1979, "apostolic-constitution",
     "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/hf_jp-ii_apc_15041979_sapientia-christiana.html"),
    ("Divinus Perfectionis Magister", "Pope John Paul II", 1983, "apostolic-constitution",
     "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/hf_jp-ii_apc_25011983_divinus-perfectionis-magister.html"),
    ("Pastor Bonus", "Pope John Paul II", 1988, "apostolic-constitution",
     "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/hf_jp-ii_apc_19880628_pastor-bonus.html"),
    ("Ecclesia Dei", "Pope John Paul II", 1988, "motu-proprio",
     "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_02071988_ecclesia-dei.html"),
    ("Ex Corde Ecclesiae", "Pope John Paul II", 1990, "apostolic-constitution",
     "https://www.vatican.va/content/john-paul-ii/en/apost_constitutions/documents/hf_jp-ii_apc_15081990_ex-corde-ecclesiae.html"),
    ("Stella Maris", "Pope John Paul II", 1997, "motu-proprio",
     "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_17031999_stella-maris.html"),
    ("Ad Tuendam Fidem", "Pope John Paul II", 1998, "motu-proprio",
     "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_30061998_ad-tuendam-fidem.html"),
    ("Sacramentorum Sanctitatis Tutela", "Pope John Paul II", 2001, "motu-proprio",
     "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_20020110_sacramentorum-sanctitatis-tutela.html"),
    ("Misericordia Dei", "Pope John Paul II", 2002, "motu-proprio",
     "https://www.vatican.va/content/john-paul-ii/en/motu_proprio/documents/hf_jp-ii_motu-proprio_20020502_misericordia-dei.html"),
    ("Summorum Pontificum", "Pope Benedict XVI", 2007, "motu-proprio",
     "https://www.vatican.va/content/benedict-xvi/en/motu_proprio/documents/hf_ben-xvi_motu-proprio_20070707_summorum-pontificum.html"),
    ("Antiqua Ordinatione", "Pope Benedict XVI", 2008, "motu-proprio",
     "https://www.vatican.va/content/benedict-xvi/en/apost_letters/documents/hf_ben-xvi_apl_20080621_antiqua-ordinatione.html"),
    ("Omnium in Mentem", "Pope Benedict XVI", 2009, "motu-proprio",
     "https://www.vatican.va/content/benedict-xvi/en/apost_letters/documents/hf_ben-xvi_apl_20091026_codex-iuris-canonici.html"),
    ("Anglicanorum Coetibus", "Pope Benedict XVI", 2009, "apostolic-constitution",
     "https://www.vatican.va/content/benedict-xvi/en/apost_constitutions/documents/hf_ben-xvi_apc_20091104_anglicanorum-coetibus.html"),
    ("Quaerit Semper", "Pope Benedict XVI", 2011, "motu-proprio",
     "https://www.vatican.va/content/benedict-xvi/en/motu_proprio/documents/hf_ben-xvi_motu-proprio_20110830_quaerit-semper.html"),
    ("Intima Ecclesiae Natura", "Pope Benedict XVI", 2012, "motu-proprio",
     "https://www.vatican.va/content/benedict-xvi/en/motu_proprio/documents/hf_ben-xvi_motu-proprio_20121111_caritas.html"),
    ("Mitis et Misericors Iesus", "Pope Francis", 2015, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio_20150815_mitis-et-misericors-iesus.html"),
    ("Mitis Iudex Dominus Iesus", "Pope Francis", 2015, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio_20150815_mitis-iudex-dominus-iesus.html"),
    ("As a Loving Mother", "Pope Francis", 2016, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio_20160604_come-una-madre-amorevole.html"),
    ("Maiorem Hac Dilectionem", "Pope Francis", 2017, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio_20170711_maiorem-hac-dilectionem.html"),
    ("Magnum Principium", "Pope Francis", 2017, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio_20170903_magnum-principium.html"),
    ("Veritatis Gaudium", "Pope Francis", 2017, "apostolic-constitution",
     "https://www.vatican.va/content/francesco/en/apost_constitutions/documents/papa-francesco_costituzione-ap_20171208_veritatis-gaudium.html"),
    ("Learn to Take Your Leave", "Pope Francis", 2018, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20180212_imparare-a-congedarsi.html"),
    ("Episcopalis Communio", "Pope Francis", 2018, "apostolic-constitution",
     "https://www.vatican.va/content/francesco/en/apost_constitutions/documents/papa-francesco_costituzione-ap_20180915_episcopalis-communio.html"),
    ("Communis Vita", "Pope Francis", 2019, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20190319_communis-vita.html"),
    ("Vos Estis Lux Mundi (2019)", "Pope Francis", 2019, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20190507_vos-estis-lux-mundi.html"),
    ("Authenticum Charismatis", "Pope Francis", 2020, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20201101_authenticum-charismatis.html"),
    ("Spiritus Domini", "Pope Francis", 2021, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20210110_spiritus-domini.html"),
    ("Antiquum Ministerium", "Pope Francis", 2021, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/papa-francesco-motu-proprio-20210510_antiquum-ministerium.html"),
    ("Pascite Gregem Dei", "Pope Francis", 2021, "apostolic-constitution",
     "https://www.vatican.va/content/francesco/en/apost_constitutions/documents/papa-francesco_costituzione-ap_20210523_pascite-gregem-dei.html"),
    ("Traditionis Custodes", "Pope Francis", 2021, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/20210716-motu-proprio-traditionis-custodes.html"),
    ("Competentias Quasdam Decernere", "Pope Francis", 2022, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/20220211-motu-proprio-assegnare-alcune-competenze.html"),
    ("Praedicate Evangelium", "Pope Francis", 2022, "apostolic-constitution",
     "https://www.vatican.va/content/francesco/en/apost_constitutions/documents/20220319-costituzione-ap-praedicate-evangelium.html"),
    ("Ad Charisma Tuendum", "Pope Francis", 2022, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/20220714-motu-proprio-ad-charisma-tuendum.html"),
    ("Vos Estis Lux Mundi", "Pope Francis", 2023, "motu-proprio",
     "https://www.vatican.va/content/francesco/en/motu_proprio/documents/20230325-motu-proprio-vos-estis-lux-mundi-aggiornato.html"),
]


def vendor_papal_law(force: bool) -> None:
    d = os.path.join(_SOURCES, "papal-law")
    os.makedirs(d, exist_ok=True)
    manifest = []
    with _client() as client:
        for title, author, year, genre, url in LEGISLATION:
            slug = _slug(title)
            fname = slug + ".html"
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    raise SystemExit(f"{url}: not fetched; nothing written")
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append({"title": title, "author": author, "year": year, "genre": genre,
                             "url": url, "slug": slug, "file": fname})
    _write_manifest(d, manifest)


def _vatican_ii_pages(title: str, url: str) -> list[tuple[str, str]]:
    """The files and URLs of a Vatican II text: its own page, then any further parts."""
    fname = f"vat2-{_slug(title)}.html"
    if title not in VATICAN_II_PARTS:
        return [(fname, url)]
    return [(fname if k == 0 else f"vat2-{_slug(title)}-{_slug(label)}.html", part_url)
            for k, (label, part_url) in enumerate(VATICAN_II_PARTS[title])]


def vendor_councils(force: bool) -> None:
    d = os.path.join(_SOURCES, "councils")
    os.makedirs(d, exist_ok=True)
    manifest = []
    with _client() as client:
        for n, (title, year, url) in enumerate(COUNCILS, start=1):
            fname = f"ecum-{n:02d}-{_slug(title)}.html"
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append({"council": title, "document": title, "year": year,
                             "council_number": n, "group": "ecumenical-1-20",
                             "url": url, "file": fname})
        # The texts of the council's last days (VATICAN_II_AUTHORS, VATICAN_II_PARTS) come
        # whole or not at all: every page they need is fetched before any is saved.
        pages = {}
        for title, _, _, url in VATICAN_II:
            if title in VATICAN_II_AUTHORS or title in VATICAN_II_PARTS:
                for fname, page_url in _vatican_ii_pages(title, url):
                    if force or not os.path.exists(os.path.join(d, fname)):
                        pages[fname] = _fetch(client, page_url)
                        time.sleep(_DELAY)
        failed = sorted(f for f, data in pages.items() if data is None)
        if failed:
            raise SystemExit(f"failed to download {', '.join(failed)}; no manifest written")
        for fname, data in pages.items():
            _save(d, fname, data, force)
        for title, doctype, year, url in VATICAN_II:
            fname = f"vat2-{_slug(title)}.html"
            if fname in pages or (os.path.exists(os.path.join(d, fname)) and not force):
                print(f"  have: {fname}")
            else:
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            entry = {"council": "Second Vatican Council", "document": title,
                     "document_type": doctype, "year": year,
                     "group": "vatican-ii", "url": url, "file": fname}
            if title in VATICAN_II_AUTHORS:
                entry["author"] = VATICAN_II_AUTHORS[title]
            if title in VATICAN_II_PARTS:
                entry["parts"] = [{"label": label, "url": page_url, "file": f}
                                  for (label, _), (f, page_url)
                                  in zip(VATICAN_II_PARTS[title], _vatican_ii_pages(title, url))]
            manifest.append(entry)
    _write_manifest(d, manifest)


def _discover_canon_pages(index_html: bytes) -> list[str]:
    soup = BeautifulSoup(index_html, "lxml")
    hrefs = [a["href"] for a in soup.find_all("a", href=True)
             if "cic_lib" in a["href"] and "_en.html" in a["href"]]
    seen, out = set(), []
    for href in hrefs:
        url = href.split("#")[0]
        abs_url = url if url.startswith("http") else _CANON_BASE + url
        if abs_url not in seen:
            seen.add(abs_url)
            out.append(abs_url)
    return out


def vendor_canon_law(force: bool) -> None:
    d = os.path.join(_SOURCES, "canon-law")
    os.makedirs(d, exist_ok=True)
    manifest = []
    with _client() as client:
        index = _fetch(client, _CANON_INDEX)
        if index is None:
            print("  ABORT: could not fetch canon-law index", file=sys.stderr)
            return
        _save(d, "cic_index_en.html", index, force)
        # Listed so `--verify` can check it too. It is the page every other entry is
        # discovered FROM, so silent drift here changes which canons get vendored at all.
        # `parsed: False` marks it as provenance rather than content — `canon_law.py`
        # never reads it.
        manifest.append({"url": _CANON_INDEX, "file": "cic_index_en.html", "parsed": False})
        pages = _discover_canon_pages(index)
        # Distinct FILES, not urls: the index links one page under both http and https,
        # which dedup keyed on the url keeps but which map to a single filename.
        distinct = len({u.rsplit("/", 1)[-1] for u in pages})
        print(f"  discovered {distinct} canon pages ({len(pages)} links)")
        time.sleep(_DELAY)
        for url in pages:
            fname = url.rsplit("/", 1)[-1]
            if not (os.path.exists(os.path.join(d, fname)) and not force):
                data = _fetch(client, url)
                if data is None:
                    continue
                _save(d, fname, data, force)
                time.sleep(_DELAY)
            else:
                print(f"  skip (exists): {fname}")
            manifest.append({"url": url, "file": fname})
        _vendor_canon_overrides(client, d, force)
    _write_manifest(d, manifest, name="pages.json")


def _vendor_canon_overrides(client: httpx.Client, coll_dir: str, force: bool) -> None:
    """overrides.json (1.5b): the L'Osservatore Romano English of the De concordia inter
    Codices canons, from the EWTN reprint, and the tracked index that pins each text by
    hash. The page itself is not kept; its sha256 is recorded with every override."""
    sys.path.insert(0, _ROOT)
    from datetime import date

    from ingest import canon_overrides

    if os.path.exists(canon_overrides.OVERRIDES) and not force:
        print("  skip (exists): overrides.json")
        return
    page = _fetch(client, canon_overrides.EWTN_URL)
    if page is None:
        print("  ABORT: could not fetch the De concordia reprint", file=sys.stderr)
        return
    rows = canon_overrides.build_overrides(page, date.today().isoformat())
    canon_overrides.write(rows)
    print(f"  saved: overrides.json ({len(rows)} overrides) and canon_overrides_index.csv")


def _stamp(coll_dir: str, entry: dict) -> dict:
    """Add sha256 + byte length for the entry's file, if it is on disk.

    Without this a manifest records only where a file came from, never what arrived. The
    two collections vendored so far could be validated by diffing a rebuild against a
    populated database — `church-fathers` has neither local sources nor rows, so when it
    is vendored a hash is the only thing that could distinguish a faithful download from
    a drifted or truncated one.
    """
    if entry.get("parts"):      # a text in several pages: each page's own hash
        entry = {**entry, "parts": [_stamp(coll_dir, p) for p in entry["parts"]]}
    path = os.path.join(coll_dir, entry.get("file", ""))
    if not entry.get("file") or not os.path.exists(path):
        return entry
    data = open(path, "rb").read()
    return {**entry, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def _write_manifest(coll_dir: str, manifest: list, name: str = "manifest.json") -> None:
    stamped = [_stamp(coll_dir, e) for e in manifest]
    with open(os.path.join(coll_dir, name), "w", encoding="utf-8") as f:
        json.dump(stamped, f, ensure_ascii=False, indent=2)
    hashed = sum(1 for e in stamped if "sha256" in e)
    print(f"  manifest: {name} ({len(stamped)} entries, {hashed} hashed)")
    _update_source_lock(os.path.basename(coll_dir))


def _update_source_lock(collection: str) -> None:
    """Re-hash this collection into the tracked source_lock.json, so a re-vendor and its
    lock change land in the same step."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import source_lock
    from datetime import date

    entries = source_lock.write(source_lock.SOURCES, source_lock.LOCK_PATH,
                                source_lock.registered_collections(), collection,
                                date.today().isoformat(), fetched=True)
    locked = sum(1 for e in entries if e["collection"] == collection)
    print(f"  source_lock.json: {locked} entries for {collection}")


def verify_manifest(coll_dir: str, name: str = "manifest.json") -> list[str]:
    """Re-hash every file a manifest names; return one message per mismatch.

    Answers the question the manifest alone cannot: is what is on disk still what was
    fetched? Entries written before hashing was added are reported as unverifiable
    rather than silently passing.
    """
    path = os.path.join(coll_dir, name)
    if not os.path.exists(path):
        return [f"{name}: missing"]
    problems: list[str] = []
    entries = json.load(open(path, encoding="utf-8"))
    # A text in several pages names its other pages in `parts` (the first is its own).
    entries = entries + [p for e in entries for p in e.get("parts", [])
                         if p.get("file") != e.get("file")]
    for entry in entries:
        fname = entry.get("file")
        if not fname:
            continue
        fpath = os.path.join(coll_dir, fname)
        if not os.path.exists(fpath):
            problems.append(f"{fname}: in manifest, missing on disk")
        elif "sha256" not in entry:
            problems.append(f"{fname}: no recorded hash — cannot verify")
        elif hashlib.sha256(open(fpath, "rb").read()).hexdigest() != entry["sha256"]:
            problems.append(f"{fname}: content differs from the manifest hash")
    on_disk = {f for f in os.listdir(coll_dir) if not f.endswith(".json")}
    named = {e.get("file") for e in entries}
    for extra in sorted(on_disk - named):
        problems.append(f"{extra}: on disk, absent from the manifest")
    return problems


VENDORS = {
    "church-fathers": vendor_church_fathers,
    "medieval": vendor_medieval,
    "encyclicals": vendor_encyclicals,
    "apostolic-exhortations": vendor_apostolic_exhortations,
    "papal-documents": vendor_papal_documents,
    "roman-curia": vendor_roman_curia,
    "papal-law": vendor_papal_law,
    "councils": vendor_councils,
    "canon-law": vendor_canon_law,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--collection", required=True, choices=list(VENDORS) + ["all"])
    ap.add_argument("--verify", action="store_true",
                    help="re-hash the files a manifest names and report drift, without "
                         "fetching anything")
    ap.add_argument("--force", action="store_true", help="re-download even if file exists")
    a = ap.parse_args()
    targets = list(VENDORS) if a.collection == "all" else [a.collection]
    if a.verify:
        failures = 0
        for c in targets:
            coll_dir = os.path.join(_SOURCES, c)
            name = "pages.json" if c == "canon-law" else "manifest.json"
            print(f"== {c} ==")
            problems = verify_manifest(coll_dir, name)
            for problem in problems:
                print(f"  ✗ {problem}")
            if problems:
                failures += 1
            else:
                print("  ok")
        raise SystemExit(1 if failures else 0)
    for c in targets:
        print(f"== {c} ==")
        VENDORS[c](a.force)


if __name__ == "__main__":
    main()
