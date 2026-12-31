import type { ContentsNode, DocumentInfo, TocEntry, TocResponse } from "@/lib/api";
import { formatAttribution, formatDate, formatTranslation } from "@/lib/attribution";
import { parseHeadings, passageBlocks } from "@/lib/passage-headings";
import { voiceCaption } from "@/lib/passageRole";
import { stripVerseMarkers } from "@/lib/verse-markers";
import { namedBible } from "@/lib/bible-translations";
import { bookPath, chapterPath, SITE_URL } from "./address";
import { chapterNames, cut } from "./chapter-names";
import type { PublicPassage } from "./source";

/** Titles, descriptions and structured data. Every word comes from the book's recorded
 *  facts or its own text; none is written for the page. */

/** Under this many characters a chapter keeps its page but stays out of Google. Below it
 *  most are a salutation, one line of a dialogue or the end of a sentence begun in the
 *  chapter before; from about here up they are whole short letters and entries. */
export const SHORT_CHAPTER = 200;

export function isShort(characters: number): boolean {
  return characters < SHORT_CHAPTER;
}

/** The Douay-Rheims stays out of Google (Carter, 31 Dec 2026): a second copy of the same
 *  books, on many well-known sites already. */
export function isSecondBible(document: DocumentInfo): boolean {
  return namedBible(document.collection, document.facts?.translation ?? document.translation) !== null;
}

/** Counted as the API counts them, by character rather than UTF-16 unit. */
export function characterCount(passages: Pick<PublicPassage, "content">[]): number {
  return passages.reduce((sum, passage) => sum + Array.from(passage.content).length, 0);
}

/** The author line, the date and the translation, each as the reader words it. */
export function bookFacts(document: DocumentInfo) {
  return {
    author: formatAttribution(document.author, document.facts),
    date: formatDate(document.facts, document.year),
    translation: formatTranslation(document.facts?.translation ?? document.translation),
  };
}

/** "City of God, by Augustine"; a Bible book is told by its translation. */
export function bookName(document: DocumentInfo): string {
  const { author, translation } = bookFacts(document);
  if (author) return `${document.title}, by ${author}`;
  // "(Douay-Rheims Bible, Challoner revision)": no brackets inside brackets.
  return document.collection === "bible" && translation
    ? `${document.title} (${translation.replace(/ \((.+)\)$/, ", $1")})` : document.title;
}

/** The chapter's label, told apart from another chapter of the book with the same one. */
export function chapterName(toc: Pick<TocResponse, "chapters">, chapter: TocEntry): string {
  const label = chapter.chapter_label.replace(/\s+/g, " ").trim();
  const same = toc.chapters.filter((entry) => entry.chapter_label === chapter.chapter_label);
  if (same.length < 2) return label;
  return `${label} (${toc.chapters.findIndex((e) => e.chapter_key === chapter.chapter_key) + 1})`;
}

export function bookTitle(document: DocumentInfo): string {
  return `${bookName(document)} | TheoCorpus`;
}

const quietly = (text: string) => text.replace(/[^\p{L}\p{N}]+/gu, " ").trim().toLowerCase();

/** The Bible chapter as readers write it: "Psalm 82", not "Psalms 82". */
const bibleChapter = (label: string) => label.replace(/^Psalms (?=\d)/, "Psalm ");

/** A chapter labelled with the book's own title: all of the book, or its nth section. */
function wholeBook(toc: Pick<TocResponse, "chapters" | "document">, chapter: TocEntry): string | null {
  if (quietly(chapter.chapter_label) !== quietly(toc.document.title)) return null;
  const count = toc.chapters.length;
  return count === 1 ? "Full Text"
    : `Section ${toc.chapters.findIndex((e) => e.chapter_key === chapter.chapter_key) + 1} of ${count}`;
}

/** The book and its author, but not twice the same name: "Council of Trent". */
function bookAndAuthor(document: DocumentInfo): string {
  const { author } = document;
  return author && quietly(document.title).includes(quietly(author)) ? document.title : bookName(document);
}

/** "The Eighth Precept, on Fasting | The Art of Dying Well". Google shows the site's name
 *  itself. A book called by one word ("Letters") is told by its author too. */
export function chapterTitle(toc: Pick<TocResponse, "chapters" | "document">, chapter: TocEntry): string {
  const { document } = toc;
  const { author, translation } = bookFacts(document);
  if (document.collection === "bible") return `${bibleChapter(chapter.chapter_label)}${translation ? ` | ${translation}` : ""}`;
  const whole = wholeBook(toc, chapter);
  if (whole) return `${document.title}: ${whole}${author ? ` | ${author}` : ""}`;
  const name = chapterNames(toc.chapters).get(chapter.chapter_key)?.name ?? chapter.chapter_label;
  return `${name} | ${/\s/.test(document.title.trim()) ? document.title : bookAndAuthor(document)}`;
}

export function bookDescription(toc: TocResponse): string {
  const { date, translation } = bookFacts(toc.document);
  const count = toc.chapters.length;
  const unit = toc.document.collection === "bible" ? "chapter" : "section";
  return [
    `${bookName(toc.document)}${date ? ` (${date})` : ""}.`,
    translation && toc.document.collection !== "bible"
      ? `${/^(translat|edited|anonymous|art and)/i.test(translation) ? "" : "Translation: "}${translation}.` : null,
    `Read it in full: ${count.toLocaleString("en-US")} ${unit}${count === 1 ? "" : "s"}.`,
  ].filter(Boolean).join(" ");
}

/** Whether `text` stops inside a quotation it opened. */
function insideQuotation(text: string): boolean {
  const count = (mark: string) => text.split(mark).length - 1;
  if (count("“") > count("”") || count("\"") % 2 === 1) return true;
  // Single marks look like apostrophes, so read them in order: an opening mark stands
  // before a word, a closing one after. "The saints’" may be a possessive, so it never
  // closes one; at worst the words are left out needlessly.
  let open = false;
  for (const { 0: mark, index } of text.matchAll(/[‘’']/g)) {
    const [before, after] = [text[index - 1] ?? " ", text[index + 1] ?? " "];
    if (mark === "‘" || (mark === "'" && /[\s([“"—–-]/.test(before) && /\S/.test(after))) open = true;
    else if (!/\p{L}/u.test(after) && !(before === "s" && /\s/.test(after))) open = false;
  }
  return open;
}

/**
 * The chapter's opening words, when they are surely its author's own, or null. In a search
 * result they stand under the author's name with no label, so there are none when
 * - the chapter holds a position stated to be refuted or a condemned writer's document,
 *   whose introduction can break off before the verdict (the Summa's "I answer that" is
 *   the author's own and is used);
 * - they begin with a quotation, or are cut inside one, so another's words would lose
 *   their quotation marks or what is said of them. (A Bible book is all one voice here.)
 * A quoted writer (the Catena Aurea) is named.
 */
export function openingWords(collection: string, passages: PublicPassage[]): string | null {
  const passage = collection === "summa"
    ? passages.find((p) => !p.voice && /^I answer/i.test(p.unit_label ?? "")) ?? (passages.some((p) => p.voice) ? null : passages[0])
    : passages.some((p) => voiceCaption(p)) ? null : passages.find((p) => !p.superseded_by);
  if (!passage) return null;
  const text = passageBlocks(passage.content, parseHeadings(passage.headings, passage.content))
    .filter((block) => block.kind === "paragraph").map((block) => block.text).join(" ");
  const words = stripVerseMarkers(text).replace(/\s+/g, " ").trim();
  const shown = cut(words, 150);
  if (!words || (collection !== "bible" && (/^[“"‘]/.test(words) || insideQuotation(shown)))) return null;
  return `${passage.passage_author ? `${passage.passage_author}: ` : ""}${shown.replace(/^[“"]+/, "")}`;
}

/** The Part of the Summa that holds the chapter: each Part numbers its questions anew. */
function partOf(toc: TocResponse, chapter: TocEntry): string | null {
  const parts = (toc.contents ?? []).filter((node) => node.kind === "part");
  const holds = (node: ContentsNode): boolean => node.chapter_key === chapter.chapter_key || node.children.some(holds);
  return parts.find(holds)?.label ?? null;
}

/** The book, its author and the chapter's number, then its opening words or its subject. */
export function chapterDescription(toc: TocResponse, chapter: TocEntry, passages: PublicPassage[]): string {
  const { document } = toc;
  const opening = openingWords(document.collection, passages);
  const naming = chapterNames(toc.chapters).get(chapter.chapter_key);
  const whole = wholeBook(toc, chapter);
  const { translation } = bookFacts(document);
  let place: string;
  if (document.collection === "bible") {
    place = `${bibleChapter(chapter.chapter_label)}${translation ? `, ${translation}` : ""}`;
  } else {
    const number = whole ? (toc.chapters.length > 1 ? whole : null)
      : [document.collection === "summa" ? partOf(toc, chapter) : null, naming?.place].filter(Boolean).join(", ");
    place = [bookAndAuthor(document), number && cut(number, 110)].filter(Boolean).join(", ").replace(/[.:]$/, "");
  }
  if (opening) return `${place}: “${opening}”`;
  const subject = whole ? null : naming?.subject;
  return subject ? `${place}: ${subject}${/[.?!…]$/.test(subject) ? "" : "."}` : `${place}.`;
}

/** What a chapter's server load decides about its page. */
export interface PageFacts {
  title: string;
  description: string;
  path: string;
  data: unknown;
  noindex: boolean;
}

// ── Structured data ─────────────────────────────────────────────────────────

const absolute = (path: string) => `${SITE_URL}${path}`;

function breadcrumbs(steps: [string, string][]) {
  return {
    "@type": "BreadcrumbList",
    itemListElement: steps.map(([name, path], index) => ({
      "@type": "ListItem", position: index + 1, name, item: absolute(path),
    })),
  };
}

/** The author as a person, unless the credit is a council, a church, several people or
 *  nobody known, or the attribution is disputed. */
function person(document: DocumentInfo) {
  const author = document.author?.trim();
  if (!author || document.facts?.certainty === "disputed") return undefined;
  if (/[,(]|^(anonymous|council|constitutions|church)\b/i.test(author)) return undefined;
  return { "@type": "Person", name: author };
}

function book(document: DocumentInfo) {
  return {
    "@type": "Book",
    "@id": absolute(bookPath(document)),
    name: document.title,
    url: absolute(bookPath(document)),
    author: person(document),
    bookEdition: bookFacts(document).translation ?? undefined,
    inLanguage: "en",
    isAccessibleForFree: true,
  };
}

export function bookData(toc: TocResponse) {
  const { document } = toc;
  return {
    "@context": "https://schema.org",
    "@graph": [book(document), breadcrumbs([["TheoCorpus", "/"], [document.title, bookPath(document)]])],
  };
}

export function chapterData(toc: TocResponse, chapter: TocEntry) {
  const { document } = toc;
  const path = chapterPath(document, chapter);
  const name = chapterName(toc, chapter);
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Chapter", "@id": absolute(path), url: absolute(path), name,
        position: toc.chapters.findIndex((e) => e.chapter_key === chapter.chapter_key) + 1,
        inLanguage: "en", isAccessibleForFree: true, isPartOf: book(document),
      },
      breadcrumbs([["TheoCorpus", "/"], [document.title, bookPath(document)], [name, path]]),
    ],
  };
}

/** JSON for a script element: "<" escaped, so no text can close it. */
export function jsonForScript(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
