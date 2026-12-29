import type { ServerResponse } from "node:http";

/**
 * A link to every chapter of a book, for Google: the page itself draws the first thirty,
 * or the closed Parts of the Summa, and the rest when a reader opens them. The document
 * writes the list after the page and hands it over on the response, because anything in
 * the page's own props is sent twice, and the Summa's 3,740 links fit only once in the
 * 2 MB Google reads.
 */
const KEY = Symbol.for("theocorpus.chapterLinks");

export interface ChapterLink { path: string; name: string }

export function setChapterLinks(res: ServerResponse, links: ChapterLink[]): void {
  (res as unknown as Record<symbol, ChapterLink[]>)[KEY] = links;
}

export function getChapterLinks(res: ServerResponse | undefined): ChapterLink[] {
  return (res as unknown as Record<symbol, ChapterLink[] | undefined> | undefined)?.[KEY] ?? [];
}

export function ChapterLinks({ links }: { links: ChapterLink[] }) {
  if (links.length === 0) return null;
  return <nav hidden aria-label="All chapters">{links.map((link) => <a key={link.path} href={link.path}>{link.name}</a>)}</nav>;
}
