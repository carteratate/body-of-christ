/**
 * Addresses of the public book pages: readable, and permanent.
 *
 *   /library/<title>-<first 8 hex digits of the document ID>
 *   /library/<that>/<chapter key>                 when the key reads as words
 *   /library/<that>/<chapter label>~<chapter key> when it does not ("ii.ii.lviii")
 *
 * Only the ID digits and the chapter key identify a page. The words around them are for
 * readers: when a title or label changes, the old address still works and redirects.
 */
export const SITE_URL = "https://theo-corpus.com";
export const LIBRARY_PATH = "/library";

const MAX_SLUG = 60;
/** Never in a chapter key, so whatever follows the first one is the key. */
const KEY_MARK = "~";

/** "St. Thérèse’s Letters" → "st-thereses-letters", cut at a word. */
export function slugify(text: string): string {
  const slug = text.normalize("NFKD").replace(/[\p{M}'’‘]/gu, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  if (slug.length <= MAX_SLUG) return slug;
  const cut = slug.slice(0, MAX_SLUG + 1);
  return cut.slice(0, cut.lastIndexOf("-") > 0 ? cut.lastIndexOf("-") : MAX_SLUG);
}

export function shortId(documentId: string): string {
  return documentId.slice(0, 8).toLowerCase();
}

export function bookPath(book: { id: string; title: string }): string {
  const slug = slugify(book.title);
  return `${LIBRARY_PATH}/${slug ? `${slug}-` : ""}${shortId(book.id)}`;
}

/** The ID digits at the end of a book's address segment, or null when it has none. */
export function idFromSegment(segment: string): string | null {
  return /(?:^|-)([0-9a-f]{8})$/.exec(segment)?.[1] ?? null;
}

/** The book an address names, among the open ones only. Two sharing their first digits
 *  (none do) are told apart by title, or by neither. */
export function findBook<T extends { id: string; title: string }>(books: T[], segment: string): T | null {
  const id = idFromSegment(segment);
  if (!id) return null;
  const matches = books.filter((book) => shortId(book.id) === id);
  if (matches.length === 1) return matches[0];
  return matches.find((book) => bookPath(book) === `${LIBRARY_PATH}/${segment}`) ?? null;
}

const NOT_WORDS = /^(?:[ivxlcdm]+|after|from|part)$/;

/** Whether a chapter key says something to a reader: "isaiah/19", not "iv.iii/after-p3". */
export function isReadableKey(key: string): boolean {
  return key.toLowerCase().split(/[^a-z]+/).some((word) => word.length >= 4 && !NOT_WORDS.test(word));
}

export function chapterPath(
  book: { id: string; title: string },
  chapter: { chapter_key: string; chapter_label: string },
): string {
  const label = isReadableKey(chapter.chapter_key) ? "" : slugify(chapter.chapter_label);
  const key = chapter.chapter_key.split("/").map(encodeURIComponent).join("/");
  return `${bookPath(book)}/${label ? `${label}${KEY_MARK}` : ""}${key}`;
}

/** The chapter key in the (decoded) address segments after the book's. */
export function keyFromSegments(segments: string[]): string {
  const rest = segments.join("/");
  return rest.slice(rest.indexOf(KEY_MARK) + 1);
}
