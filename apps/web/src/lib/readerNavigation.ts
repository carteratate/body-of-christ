import { EXAMPLE_QUESTION_SLUG, questionPath, questionSlugOf } from "./questions";
import { isUuid } from "./uuid";

/** Where the reader was opened from. */
export type ReaderOrigin = "search" | "saved" | "library" | "history" | "question";

/** What the reader's Back names for each origin ("Back to …"). One table for the
 *  chapter view and the overview, so an origin cannot be known to one and not the other. */
export const READER_BACK_TARGET: Record<ReaderOrigin, string> = {
  search: "Search",
  saved: "Saved Passages",
  library: "Library",
  history: "Search History",
  question: "Question",
};

/** The reader's `from` param as an origin; anything else is the Library. `example` is a
 *  question page's name from when there was only one. */
export function parseReaderOrigin(param: string | null): ReaderOrigin {
  if (param === "example") return "question";
  return param !== null && Object.hasOwn(READER_BACK_TARGET, param) ? param as ReaderOrigin : "library";
}

/** The question page a reader opened from one goes back to: its `question` param. */
export function readerQuestionPath(param: string | null): string {
  return questionPath(param && questionSlugOf(questionPath(param)) ? param : EXAMPLE_QUESTION_SLUG);
}

const STORAGE_PREFIX = "theocorpus-reader-return:";
const MAX_AGE_MS = 2 * 60 * 60 * 1000;

interface ReturnMarker {
  origin: ReaderOrigin;
  createdAt: number;
}

/**
 * A fresh return key, or null if the browser can't make one (the reader then
 * takes its deterministic fallback). Create it once per link, not per click, so
 * the link's href is stable and is exactly the URL its prefetch warmed.
 */
export function newReaderReturnKey(): string | null {
  try {
    return crypto.randomUUID();
  } catch {
    return null;
  }
}

/**
 * Record that this tab is about to enter the reader through `key`. Call it only
 * for a same-tab navigation (a Link's onNavigate): a new tab must not inherit
 * a marker, or its Back would call router.back() with no history behind it.
 */
export function markReaderReturn(key: string | null, origin: ReaderOrigin): void {
  if (!isReaderReturnKey(key)) return;
  try {
    const marker: ReturnMarker = { origin, createdAt: Date.now() };
    sessionStorage.setItem(`${STORAGE_PREFIX}${key}`, JSON.stringify(marker));
  } catch {
    // Storage unavailable: the reader falls back to its in-app destination.
  }
}

/** The guest search page, in the development preview when `preview`. */
export function guestSearchHref(preview: boolean): string {
  return preview ? "/search/guest?preview=1" : "/search/guest";
}

/** The reader URL for an entry point; params in a fixed order so hrefs are stable. */
export function readerHref({
  docId,
  origin,
  returnKey,
  anchor,
  chapter,
  question,
  guest = false,
  guideBack = false,
  preview = false,
}: {
  docId: string;
  origin: ReaderOrigin;
  returnKey: string | null;
  anchor?: string | null;
  chapter?: string | null;
  /** The slug of the question page it is opened from (`origin: "question"`). */
  question?: string | null;
  guest?: boolean;
  guideBack?: boolean;
  preview?: boolean;
}): string {
  const params = new URLSearchParams({ from: origin });
  if (question) params.set("question", question);
  if (returnKey) params.set("returnKey", returnKey);
  if (anchor) params.set("anchor", anchor);
  else if (chapter) params.set("chapter", chapter);
  if (guest && guideBack) params.set("guideBack", "1");
  if (guest && preview) params.set("preview", "1");
  return `${guest ? "/reader/guest" : "/reader"}/${encodeURIComponent(docId)}?${params.toString()}`;
}

/**
 * Where a moved document or passage is now (2.4a), as a reader URL that keeps how
 * the reader was entered (`from`, `returnKey`, a guest's preview and guide flags).
 */
export function movedReaderHref(redirect: { document_id: string; anchor?: string | null; chapter_key?: string | null }, {
  origin, question, returnKey, isGuest, guideBack, preview,
}: {
  origin: ReaderOrigin;
  question: string | null;
  returnKey: string | null;
  isGuest: boolean;
  guideBack: boolean;
  preview: boolean;
}): string {
  return readerHref({
    docId: redirect.document_id,
    origin,
    question,
    returnKey: isReaderReturnKey(returnKey) ? returnKey : null,
    anchor: redirect.anchor,
    chapter: redirect.chapter_key,
    guest: isGuest,
    guideBack,
    preview,
  });
}

export function isReaderReturnKey(value: string | null): value is string {
  return value !== null && isUuid(value);
}

function validMarker(raw: string | null, origin: ReaderOrigin): boolean {
  if (!raw) return false;
  try {
    const marker = JSON.parse(raw) as Partial<ReturnMarker>;
    return marker.origin === origin
      && typeof marker.createdAt === "number"
      && marker.createdAt <= Date.now() + 60_000
      && Date.now() - marker.createdAt <= MAX_AGE_MS;
  } catch {
    return false;
  }
}

/** Whether Back would return through history, without using the marker up. */
export function hasReaderReturnMarker(key: string | null, origin: ReaderOrigin): boolean {
  if (!isReaderReturnKey(key)) return false;
  try {
    return validMarker(sessionStorage.getItem(`${STORAGE_PREFIX}${key}`), origin);
  } catch {
    return false;
  }
}

/**
 * Consume a same-tab marker created immediately before entering Reader.
 * A copied or deep-linked Reader URL has no matching marker, so callers use a
 * deterministic in-app fallback instead of trusting arbitrary browser history.
 */
export function consumeReaderReturnKey(key: string | null, origin: ReaderOrigin): boolean {
  if (!isReaderReturnKey(key)) return false;
  const storageKey = `${STORAGE_PREFIX}${key}`;
  try {
    const raw = sessionStorage.getItem(storageKey);
    sessionStorage.removeItem(storageKey);
    return validMarker(raw, origin);
  } catch {
    return false;
  }
}

/** The collection a document's reader sections are worded for. The Catechism collection's
 *  paragraph-range wording belongs to the Catechism of the Catholic Church; its other works
 *  (the Roman Catechism, 5.5) have plain sections. */
export function readerSectionCollection(document: { collection: string; title: string }): string {
  return document.collection === "catechism" && document.title !== "Catechism of the Catholic Church"
    ? ""
    : document.collection;
}
