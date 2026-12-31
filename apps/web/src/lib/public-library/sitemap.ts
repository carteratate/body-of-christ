import { DOUAY_RHEIMS } from "@/lib/bible-translations";
import { questionSlugs } from "@/lib/question-server";
import { questionPath } from "@/lib/questions";
import { bookPath, chapterPath, shortId, SITE_URL } from "./address";
import { isShort } from "./describe";
import { CHAPTERS_IN_SITEMAP } from "./sitemap-books";
import { bookContents, chapterSizes, LibraryUnavailable, openBooks, PAGE_SECONDS, type OpenBook } from "./source";

/** The sitemap: an index, one file of book pages, one of question pages, and one file of chapters per book. */

const NAMESPACE = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"';
const escapeXml = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function urlset(paths: string[]): string {
  const urls = paths.map((path) => `<url><loc>${escapeXml(SITE_URL + path)}</loc></url>`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset ${NAMESPACE}>\n${urls.join("\n")}\n</urlset>\n`;
}

/** The open books Google is told of: not the Douay-Rheims, a second copy of the same 73
 *  books on well-known sites already (Carter, 31 Dec 2026). */
const listedBooks = async () => (await openBooks()).filter((book) => book.translation !== DOUAY_RHEIMS);

const listsChapters = (book: OpenBook) => CHAPTERS_IN_SITEMAP === "all" || CHAPTERS_IN_SITEMAP.has(book.id);

export async function sitemapIndex(): Promise<string> {
  const files = ["books", "questions", ...(await listedBooks()).filter(listsChapters).map((book) => `chapters-${shortId(book.id)}`)];
  const entries = files.map((file) => `<sitemap><loc>${SITE_URL}/sitemaps/${file}.xml</loc></sitemap>`);
  return `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex ${NAMESPACE}>\n${entries.join("\n")}\n</sitemapindex>\n`;
}

/** One file of the index, or null when there is no such file. */
export async function sitemapFile(name: string): Promise<string | null> {
  if (name === "questions.xml") {
    const slugs = await questionSlugs();
    if (!slugs) throw new LibraryUnavailable("the question pages could not be listed");
    return urlset(slugs.map(questionPath));
  }
  const books = await listedBooks();
  if (name === "books.xml") return urlset(["/", ...books.map(bookPath)]);
  const id = /^chapters-([0-9a-f]{8})\.xml$/.exec(name)?.[1];
  const named = books.filter((book) => shortId(book.id) === id && listsChapters(book));
  if (named.length === 0) return null;
  const paths: string[] = [];
  for (const book of named) {
    const [toc, sizes] = await Promise.all([bookContents(book), chapterSizes(book)]);
    if (!toc || !sizes) return null;
    for (const chapter of toc.chapters) {
      if (!isShort(sizes.get(chapter.chapter_key) ?? 0)) paths.push(chapterPath(toc.document, chapter));
    }
  }
  return urlset(paths);
}

/** The XML as a response: 404 for null, and 503, kept by no cache, when the API cannot say. */
export async function sitemapResponse(load: () => Promise<string | null>): Promise<Response> {
  const plain = { "content-type": "text/plain; charset=utf-8" };
  try {
    const xml = await load();
    if (xml === null) return new Response("Not found", { status: 404, headers: { ...plain, "cache-control": "no-store" } });
    return new Response(xml, { headers: {
      "content-type": "application/xml; charset=utf-8",
      "cache-control": `public, max-age=0, s-maxage=${PAGE_SECONDS}`,
    } });
  } catch (error) {
    if (!(error instanceof LibraryUnavailable)) console.error("sitemap failed", error);
    return new Response("Temporarily unavailable", {
      status: 503, headers: { ...plain, "cache-control": "no-store", "retry-after": "300" },
    });
  }
}
