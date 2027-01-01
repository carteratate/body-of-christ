# R11. The wording of CCEL's other books against the printed editions

1 January 2027. R10 found about a thousand slips in the site's Summa, all from CCEL's digital copy. Carter then asked for the other books taken from CCEL to be checked and put right the same way.

## What was wrong

The same kinds of slip as in the Summa: a word mistyped or misread into another real word ("impossible" for "impassible", "be" for "he", "thou shall" for "thou shalt"), a small word dropped, a line skipped. There was also a kind R10 did not meet: whole stretches of a page missing, most of them in Chrysostom's Homilies on Matthew, where the text ran straight on from one half of a broken sentence to another.

## How they were compared

1. 66 source files (about 17.9 million words) were aligned word by word with archive.org scans of the same printed edition, two or more where they exist, with `scripts/compare_print.py`. Places in text the site does not show (editors' introductions, indexes) were set aside.
2. AI readers (Opus) judged every remaining place, about 12,500: our slip, a scan's misreading, or a difference that is no slip. About 3,900 were judged slips.
3. 144 of those were not: an accented letter (Gaïnas, coöperate) that the comparison had dropped. 75 were already put right by the book's own adapter. An editor's deliberate modern words (Rolle's "smoke" for "reek"; "spoke" for "spake") were kept.
4. Every slip that changes the sense, every doubtful one, and every one that could not be written plainly was settled from a photograph of the printed page: 1,512 places, 1,344 corrected and 168 left. The rest, plain typing slips on which two scans agree, follow the scan's text. A fresh AI reader then read all 2,184 of those corrected sentences and turned down or sent on 51, and another read all 1,344 page-settled ones again, opening the page for 700: one was wrong, and is right now.
5. A second search looked for print that our copy holds nowhere, between two words that stand side by side in ours. Of 840 places 27 were lost text, and one of those the book's adapter already restores; the rest were footnotes and headings. The other 26, about 10,400 words, were copied from the page images and compared with a second scan (the Life of Catherine of Genoa has one scan only).

The result is `ingest/print_wording/`, one file for each source: 3,487 corrections, each with the printed volume and the page image it rests on. They are made as the source is read (`ingest/print_wording.py`), so the vendored files stay as they came. No human has checked them.

## Limits

- No scan of our translation was found for The Imitation of Christ or Boethius's Consolation. They stay in the backlog.
- Francis de Sales's Love of God, the Life of Catherine of Genoa and Thérèse's poems were compared with one scan only, so scan misreadings were harder to tell from slips.
- Where a place held a citation or a word the scans spell unlike any other in the library, the comparison set it aside. Slips in names and in references are likelier to remain.
- The scans of the Cloud of Unknowing, the Story of a Soul and The Everlasting Man are partly of other printings. Our words were kept wherever they read well.
- Two paragraphs of the longer Ignatian letters and two editors' lines hold slips too. The site leaves those paragraphs out, so they stay as they are.
- 148 other copied sources (encyclicals, councils, Gutenberg's books) have still not been compared with print; `checks/print_comparison.json` lists them.
- Footnotes were not compared.
