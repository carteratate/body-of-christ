import type { ReaderChapter, SourceDocument, TocResponse } from "@/lib/api";
import type { Footnote } from "@/lib/footnotes";

/**
 * What the public book pages, their sitemaps and the browsing page read, on the server.
 *
 * The rule: a document has a page only while GET /v1/library says `open_to_guests: true`.
 * The other documents are shown in excerpt, and for Google they must not exist. So
 * `openBooks` is the only way to a document here, it never answers from an expired copy,
 * and anything short of a clear answer throws `LibraryUnavailable`, which every caller
 * turns into a 503 that no cache keeps. There is no other list.
 */
export class LibraryUnavailable extends Error {}

/** An open document, as the Library lists it. */
export type OpenBook = SourceDocument & { open_to_guests: true };

export type PublicPassage = ReaderChapter["passages"][number] & { footnotes?: Footnote[] | null };
export type PublicChapter = Omit<ReaderChapter, "passages"> & { passages: PublicPassage[] };

/** How long the CDN keeps a page. With the copies below (5 minutes) and the API's own
 *  (1 minute), a document that closes is gone in under an hour. */
export const PAGE_SECONDS = 45 * 60;
const COPY_MS = 5 * 60 * 1000;
const TIMEOUT_MS = 10_000;

// A crawler can ask for thousands of pages at once. One server instance keeps this many
// API requests running and this many waiting; past that it answers 503, "try later".
const MAX_RUNNING = 6;
const MAX_WAITING = 60;
let running = 0;
const waiting: (() => void)[] = [];

async function takeTurn(): Promise<void> {
  if (running < MAX_RUNNING) {
    running += 1;
    return;
  }
  if (waiting.length >= MAX_WAITING) throw new LibraryUnavailable("busy");
  // `endTurn` hands its place straight over, so `running` stays as it is.
  await new Promise<void>((resolve) => waiting.push(resolve));
}

function endTurn(): void {
  const next = waiting.shift();
  if (next) next();
  else running -= 1;
}

/** The API's JSON; null when it says the thing is not there (or not readable). */
async function read<T>(path: string): Promise<T | null> {
  const apiUrl = process.env.API_URL;
  if (!apiUrl) throw new LibraryUnavailable("no API address");
  const headers: Record<string, string> = {};
  if (process.env.INTERNAL_API_SECRET) headers["x-internal-secret"] = process.env.INTERNAL_API_SECRET;
  await takeTurn();
  try {
    const res = await fetch(`${apiUrl}${path}`, {
      headers, cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    // 403: no longer readable; 410: removed. A 401 is not an answer about the document.
    if (res.status === 403 || res.status === 404 || res.status === 410) return null;
    if (!res.ok) throw new LibraryUnavailable(`API answered ${res.status}`);
    return await res.json() as T;
  } catch (error) {
    if (error instanceof LibraryUnavailable) throw error;
    throw new LibraryUnavailable(error instanceof Error ? error.name : "failed");
  } finally {
    endTurn();
  }
}

/** Remembers `load`'s results for `COPY_MS`, the newest `size` of them, and shares one
 *  request between callers. Never remembers a failure or a "not there". */
function remembered<T>(size: number, load: (key: string) => Promise<T | null>) {
  const copies = new Map<string, { at: number; value: Promise<T | null> }>();
  return {
    clear: () => copies.clear(),
    get(key: string): Promise<T | null> {
      const copy = copies.get(key);
      if (copy && Date.now() - copy.at < COPY_MS) return copy.value;
      const entry = { at: Date.now(), value: load(key) };
      copies.delete(key);
      copies.set(key, entry);
      const forget = () => { if (copies.get(key) === entry) copies.delete(key); };
      entry.value.then((value) => { if (value === null) forget(); }, forget);
      if (copies.size > size) copies.delete(copies.keys().next().value!);
      return entry.value;
    },
  };
}

function isOpen(document: SourceDocument): document is OpenBook {
  return document.open_to_guests === true && document.reader_access === "full";
}

const library = remembered<OpenBook[]>(1, async () => {
  const body = await read<{ sources?: unknown }>("/v1/library");
  if (!Array.isArray(body?.sources)) throw new LibraryUnavailable("no library in the answer");
  const books = (body.sources as SourceDocument[]).filter(isOpen);
  // No open document at all is a fault, not a Library that closed.
  if (books.length === 0) throw new LibraryUnavailable("no open document in the answer");
  return books;
});

/** Every document that may have a page. Throws when that cannot be known. */
export async function openBooks(): Promise<OpenBook[]> {
  const books = await library.get("");
  if (!books) throw new LibraryUnavailable("no library");
  return books;
}

const documentPath = (book: OpenBook) => `/v1/documents/${encodeURIComponent(book.id)}`;

function sameOpenDocument(book: OpenBook, document: { id: string; reader_access?: string } | undefined): boolean {
  return document?.id === book.id && document.reader_access === "full";
}

const contents = remembered<TocResponse>(12, (path) => read<TocResponse>(path));

/** The book's facts and chapters; null when the API no longer opens it. */
export async function bookContents(book: OpenBook): Promise<TocResponse | null> {
  const toc = await contents.get(`${documentPath(book)}/toc`);
  return toc && sameOpenDocument(book, toc.document) && toc.chapters.length > 0 ? toc : null;
}

/** A chapter in the book's current contents; null when it cannot be read. */
export async function bookChapter(book: OpenBook, key: string): Promise<PublicChapter | null> {
  const chapter = await read<PublicChapter>(
    `${documentPath(book)}/reader?footnotes=true&chapter=${encodeURIComponent(key)}`);
  return chapter && sameOpenDocument(book, chapter.document) && chapter.chapter_key === key ? chapter : null;
}

/**
 * Where a chapter that is no longer in the contents went, or null when the API does not
 * know. A publish that changes chapter keys may record where each chapter went, or only
 * where each passage went (issue #549); a chapter's key is usually also its first
 * passage's anchor, so the second question is asked with the same words.
 */
export async function movedChapter(book: OpenBook, key: string): Promise<{ documentId: string; chapterKey: string } | null> {
  const place = (chapter: PublicChapter) => ({ documentId: chapter.document.id, chapterKey: chapter.chapter_key });
  const byChapter = await read<PublicChapter>(`${documentPath(book)}/reader?chapter=${encodeURIComponent(key)}`);
  if (byChapter) return place(byChapter);
  const byAnchor = await read<PublicChapter>(`${documentPath(book)}/reader?anchor=${encodeURIComponent(key)}`);
  // For an anchor it does not know, the API answers with the document's first chapter.
  const found = byAnchor && (byAnchor.redirected_from || byAnchor.passages.some((p) => p.anchor === key));
  return found ? place(byAnchor) : null;
}

/** Each chapter's length in characters; null when the API no longer opens the book. */
export async function chapterSizes(book: OpenBook): Promise<Map<string, number> | null> {
  const sizes = await read<{ document_id: string; chapters: { chapter_key: string; characters: number }[] }>(
    `${documentPath(book)}/chapter-sizes`);
  return sizes?.document_id === book.id
    ? new Map(sizes.chapters.map((c) => [c.chapter_key, c.characters])) : null;
}

/** For tests: forget every copy. */
export function forgetLibrary(): void {
  library.clear();
  contents.clear();
}
