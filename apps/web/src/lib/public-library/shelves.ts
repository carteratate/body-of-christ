import { formatAttribution, formatDate } from "@/lib/attribution";
import { bookRank } from "@/lib/bible-order";
import { COLLECTIONS } from "@/lib/collections";
import { bookPath } from "./address";
import type { OpenBook } from "./source";

/** The browsing page's contents: the open books by collection, then by author. */
export interface Shelf {
  key: string;
  label: string;
  color: string;
  count: number;
  authors: { name: string | null; books: { path: string; title: string; detail: string | null }[] }[];
}

const byName = new Intl.Collator("en").compare;
/** A name to sort by: "Pseudo-Justin" beside Justin, a pope under his own name. */
const sortName = (name: string) => name.replace(/^(Pseudo-|Pope )/, "");

function shelfOf(key: string, label: string, color: string, books: OpenBook[]): Shelf {
  const groups = new Map<string | null, OpenBook[]>();
  for (const book of books) {
    const author = formatAttribution(book.author, book.facts);
    groups.set(author, [...(groups.get(author) ?? []), book]);
  }
  const authors = [...groups].sort(([a], [b]) => (
    a === null || b === null ? Number(b === null) - Number(a === null) : byName(sortName(a), sortName(b)) || byName(a, b)
  ));
  return {
    key, label, color, count: books.length,
    authors: authors.map(([name, own]) => ({
      name,
      books: own.toSorted((a, b) => (
        key === "bible" ? bookRank(a.title) - bookRank(b.title)
          : key === "councils" ? (a.year ?? 0) - (b.year ?? 0) || byName(a.title, b.title)
            : byName(a.title, b.title)
      )).map((book) => ({ path: bookPath(book), title: book.title, detail: formatDate(book.facts, book.year) })),
    })),
  };
}

export function shelves(books: OpenBook[]): Shelf[] {
  const known = COLLECTIONS.map(({ key, label, color }) => (
    shelfOf(key, label, color, books.filter((book) => book.collection === key))
  ));
  // A collection the site does not know yet is still listed, so no open book is left out.
  const keys = new Set(COLLECTIONS.map(({ key }) => key));
  const others = shelfOf("other", "Other", "var(--color-brand-accent)", books.filter((book) => !keys.has(book.collection)));
  return [...known, others].filter((shelf) => shelf.count > 0);
}
