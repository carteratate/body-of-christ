import type { DocumentInfo, TocEntry, TocResponse } from "@/lib/api";
import { formatAttribution, formatDate, formatTranslation } from "@/lib/attribution";
import { parseHeadings, passageBlocks } from "@/lib/passage-headings";
import { voiceCaption } from "@/lib/passageRole";
import { stripVerseMarkers } from "@/lib/verse-markers";
import { bookPath, chapterPath, LIBRARY_PATH, SITE_URL } from "./address";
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
  return document.collection === "bible" && translation ? `${document.title} (${translation})` : document.title;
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

export function chapterTitle(toc: TocResponse, chapter: TocEntry): string {
  const name = chapterName(toc, chapter);
  return name === toc.document.title
    ? `${name}: full text${toc.document.author ? `, by ${toc.document.author}` : ""} | TheoCorpus`
    : `${name} | ${bookName(toc.document)} | TheoCorpus`;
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

function cut(text: string, limit: number): string {
  if (text.length <= limit) return text;
  const short = text.slice(0, limit + 1);
  return `${short.slice(0, Math.max(short.lastIndexOf(" "), 1)).replace(/[\s,;:.—–-]+$/u, "")}…`;
}

/** Whether `text` stops inside a quotation it opened. */
function insideQuotation(text: string): boolean {
  const count = (mark: string) => text.split(mark).length - 1;
  return count("“") > count("”") || count("\"") % 2 === 1;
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

export function chapterDescription(toc: TocResponse, chapter: TocEntry, passages: PublicPassage[]): string {
  const opening = openingWords(toc.document.collection, passages);
  const name = cut(chapterName(toc, chapter), 110);
  const place = `${name}${/[.?!…]$/.test(name) ? "" : "."} ${bookName(toc.document)}.`;
  return opening ? `“${opening}” ${place}` : place;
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
    "@graph": [book(document), breadcrumbs([["Library", LIBRARY_PATH], [document.title, bookPath(document)]])],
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
      breadcrumbs([["Library", LIBRARY_PATH], [document.title, bookPath(document)], [name, path]]),
    ],
  };
}

/** JSON for a script element: "<" escaped, so no text can close it. */
export function jsonForScript(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c");
}
