# OCR gate: Morals on the Book of Job, by S. Gregory the Great, Vol. I, Parts I and II, A Library of Fathers of the Holy Catholic Church (Oxford: John Henry Parker; London: J. G. F. and J. Rivington, 1844), pp. 1–621

**Result: PASS**

- Work `lf-gregory-moralia-1`; scan [`moralsonbookofj01greg`](https://archive.org/details/moralsonbookofj01greg), pp. 1–621 (621 pages); layout `single-column`.
- 726 passages, 254,951 words of body text; 83 note blocks kept apart.

## 1. Unrecognized-word rate

| | Words | Unrecognized | Rate |
|---|---|---|---|
| This work (body text after correction) | 254,149 | 1,709 | 0.67% |
| Baseline: `councils/npnf214.xml` | 3,904 | 53 | 1.36% |

Limit: baseline + 1 point = 2.36%. **Within the limit.** Word list `ocr/data/en_words.txt` plus 0 names from the work's config.

## 2. Clean-up

- Text from the typed transcription (lectionary, 12 files), compared word by word with the OCR below. Disagreements settled from the page images: 329 tracked fixes, 477 read as the transcription.

- Page numbers read in the furniture agree with the page map on 513 of 515 pages.
- Furniture removed: page number 7, running head 513, side note 2269, signature 25, speck 48.
- Words broken at a line end: 219; joined 107, kept with the hyphen 112.

## 3. Model correction

Not run.

Passages: pending 726.
**Rejected (over the 2% word-change limit or paragraphs changed): 0**; their cleaned text is kept.


## 4. Person's check against the page images

Seed **619662166**, drawn 2026-12-14: 10 of 726 passages (rule: 25%, at least 5, at most 10, per work). Any wording change fails the work.

| Passage | Page | Scan | Result | Differences | Checked |
|---|---|---|---|---|---|
| `0013` | pp. 19–20 | [image](https://archive.org/details/moralsonbookofj01greg/page/n36/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0122` | p. 104 | [image](https://archive.org/details/moralsonbookofj01greg/page/n121/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0143` | pp. 121–123 | [image](https://archive.org/details/moralsonbookofj01greg/page/n138/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0188` | pp. 156–157 | [image](https://archive.org/details/moralsonbookofj01greg/page/n173/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0247` | p. 206 | [image](https://archive.org/details/moralsonbookofj01greg/page/n223/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0434` | p. 370 | [image](https://archive.org/details/moralsonbookofj01greg/page/n387/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0459` | pp. 391–393 | [image](https://archive.org/details/moralsonbookofj01greg/page/n408/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0477` | pp. 408–409 | [image](https://archive.org/details/moralsonbookofj01greg/page/n425/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0574` | pp. 491–493 | [image](https://archive.org/details/moralsonbookofj01greg/page/n508/mode/1up) | matches | — | Carter, 2026-12-14 |
| `0721` | p. 615 | [image](https://archive.org/details/moralsonbookofj01greg/page/n632/mode/1up) | matches | — | Carter, 2026-12-14 |
