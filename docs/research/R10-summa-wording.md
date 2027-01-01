# R10. The Summa's wording against the printed edition

1 January 2027. Carter asked for it after a reader reported that II-II q.83 a.2 ad 2 says "not Divine disposition, we may change the Divine disposition" where Aquinas says "not that we may change the Divine disposition".

## What was wrong

The site's Summa comes from CCEL's digital copy of the English Dominican translation. The copy has the slips of a typist and of text recognition: a word mistyped into another real word, a line skipped because the same word stood in the next one, a line copied twice or into the paragraph beside it. R7 (October 2026) compared the copy's structure with the Latin (questions, articles, objections, replies), and so could not see a sentence that was present but garbled. New Advent's copy has most of the same slips. The printed volumes have the right words.

## How it was compared

1. Every paragraph of `sources/summa/summa.xml` was aligned word by word with the scan text of the printed volumes: two scans of the Burns Oates & Washbourne volumes where archive.org has them, and the 1947 Benziger edition's first volume. `scripts/compare_print.py` is the general form of this comparison.
2. A place counted when our words differed from the print and the scans agreed with each other. Spelling, punctuation, citation style and the scans' own misreadings were set aside. This first pass also set aside places that differed only in a small word (to, is, of, the).
3. AI readers (Opus) judged each remaining place: our slip, a later revision of the translation, or a misread scan. 1,004 places were judged to be our slips.
4. Each was written as a correction with the volume and page image it rests on. Where a slip changed the sense or was doubtful in any way, a reader looked at the photograph of the page. The others, plain typing slips (a lost "be", "form" for "from"), follow the scan's text.
5. 12 proposals were dropped: our words were right, or were the later revised wording. Some of the rest shared one correction. That left 983.
6. Two fresh readers (Opus) read all 983 and checked 135 against the photographs. They found three corrections with a new mistake in them, one that did not follow the print, one citing the wrong page, and 15 with a second slip beside them; all were put right.
7. Because one of them showed that the first pass had set small words aside, those places were compared again. Where our sentence was broken, or two scans and a third edition agreed against it, the small word was restored: 132 more, and one lost clause (II-II q.164 a.1 ad 8). Differences that read well either way were left.

The result is `ingest/summa_wording.json`: 1,116 corrections in 1,049 paragraphs, 426 of them read from the page image and 690 from the scan's text. About 250 mend a slip that changed or hid the meaning. No human has checked them. A third fresh reader read the 133 later ones and checked 43 against the photographs: one was put right.

## What it changes

- 1,027 of 27,730 passages read differently. Every passage keeps its anchor and ID, so saved links still open.
- One long answer (I q.69 a.1), with its lost words back, is now over the passage limit and becomes two passages.
- None of the passages on the question pages changes.

## Limits

- Where every scan is unreadable, or the scans disagree, a slip was not seen.
- Slips of a small word that leave a sentence reading well are likelier to remain.
- A place where the printed edition itself misprints is left as it was.
- The Supplement and the appendices have fewer scans, so small slips there are likelier to remain.
- Later wording that makes sense was kept even where the printed volume differs.

## Keeping it from happening again

`tests/test_print_comparison.py` refuses a source copied from a website until it is recorded in `checks/print_comparison.json` as compared with its print. The 214 older sources not yet compared are listed there as a backlog that may only shrink.
