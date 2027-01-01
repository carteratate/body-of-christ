// @vitest-environment node
import { readdirSync } from "node:fs";
import type { GetServerSidePropsContext } from "next";
import { AppRouterContext, type AppRouterInstance } from "next/dist/shared/lib/app-router-context.shared-runtime";
import { PathnameContext, SearchParamsContext } from "next/dist/shared/lib/hooks-client-context.shared-runtime";
import { createElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import nextConfig, { NOINDEX_PATHS } from "../../../next.config";
import { GET as robots } from "@/app/robots.txt/route";
import { GET as sitemapIndex } from "@/app/sitemap.xml/route";
import { GET as sitemapFile } from "@/app/sitemaps/[file]/route";
import BookPage, { getServerSideProps as bookPage } from "@/pages/library/[book]/index";
import ChapterPage, { getServerSideProps as chapterPage } from "@/pages/library/[book]/[...chapter]";
import { ChapterLinks, getChapterLinks } from "@/components/public-library/ChapterLinks";
import { GuestShell } from "@/components/layout/GuestShell";
import { openingWords } from "./describe";
import type { TocResponse } from "@/lib/api";
import { bookTitle, chapterDescription, chapterTitle } from "./describe";
import { forgetQuestions } from "@/lib/question-server";
import { forgetLibrary } from "./source";

vi.mock("./sitemap-books", () => ({ CHAPTERS_IN_SITEMAP: "all" }));

// ── A small library behind a stand-in API ───────────────────────────────────

const OPEN = "11111111-aaaa-5aaa-8aaa-000000000001";
const MOVED_INTO = "22222222-aaaa-5aaa-8aaa-000000000002";
const EXCERPT = "33333333-aaaa-5aaa-8aaa-000000000003";
const FULL_NOT_OPEN = "44444444-aaaa-5aaa-8aaa-000000000004";
const SECRET = "Veritatis Splendor";

const document = (id: string, title: string, more = {}) => ({
  id, title, collection: "church-fathers", author: "Ambrose", year: 390, translation: null, metadata: null,
  chunk_count: 3, reader_access: "full", facts: { source_credit: "Translated by A. Nun (1900)" }, works: [], ...more,
});
const passage = (key: string, n: number, content: string, more = {}) => ({
  id: `${key}-${n}`, anchor: `${key}/p${n}`, chapter_key: key, chapter_label: "", unit_label: null, reference: null,
  content, headings: [], footnotes: [], ...more,
});
const LONG = "It is good to pray at every hour, and to give thanks. ".repeat(6).trim();

type Api = { library: unknown; books: Record<string, { document: ReturnType<typeof document>; chapters: [string, string, ReturnType<typeof passage>[]][]; held?: unknown[]; moved?: Record<string, [string, string]> }> };
let api: Api;
let down: (path: string) => boolean;
let calls: string[];

function answer(path: string): Response {
  if (path === "/v1/questions") return Response.json((api as { questions?: object }).questions ?? {}, { status: "questions" in api ? 200 : 503 });
  if (down(path)) return new Response("{}", { status: 503 });
  const url = new URL(path, "http://api");
  if (url.pathname === "/v1/library") return Response.json(api.library);
  const [, id, what] = /^\/v1\/documents\/([^/]+)\/(.+)$/.exec(url.pathname) ?? [];
  const book = api.books[id];
  if (!book) return Response.json({ detail: "gone" }, { status: 410 });
  if (what === "toc") {
    return Response.json({
      document: book.document, contents: null, held_texts: book.held ?? [],
      chapters: book.chapters.map(([chapter_key, chapter_label]) => ({ chapter_key, chapter_label })),
    });
  }
  if (what === "chapter-sizes") {
    return Response.json({ document_id: id, chapters: book.chapters.map(([chapter_key, , passages]) => ({
      chapter_key, characters: passages.reduce((sum, p) => sum + p.content.length, 0) })) });
  }
  const asked = url.searchParams.get("chapter") ?? url.searchParams.get("anchor")!;
  const chapterOf = (bookId: string, key: string, redirected = false) => {
    const found = api.books[bookId]?.chapters.find(([k]) => k === key);
    const keys = api.books[bookId]?.chapters.map(([k]) => k) ?? [];
    const at = keys.indexOf(key);
    return found && Response.json({ document: api.books[bookId].document, chapter_key: key, chapter_label: found[1],
      passages: found[2], prev_chapter_key: keys[at - 1] ?? null, next_chapter_key: keys[at + 1] ?? null, highlight_anchor: null,
      redirected_from: redirected ? { document_id: id, chapter_key: asked } : null });
  };
  const moved = book.moved?.[`${url.searchParams.has("anchor") ? "anchor:" : ""}${asked}`];
  return (moved ? chapterOf(...moved, true) : undefined)
    // The API answers an unknown anchor with the first chapter, as if nothing were wrong.
    ?? chapterOf(id, url.searchParams.has("anchor") ? book.chapters[0][0] : asked)
    ?? Response.json({ detail: "Chapter not found" }, { status: 404 });
}

beforeEach(() => {
  forgetLibrary();
  down = () => false;
  calls = [];
  const listed = (id: string, title: string, more: object) => ({
    ...document(id, title), reader_access: "full", source_url: null, open_to_guests: true, ...more });
  api = {
    library: { sources: [
      listed(OPEN, "On Prayer", {}),
      listed(MOVED_INTO, "On Thanksgiving", {}),
      listed(EXCERPT, SECRET, { reader_access: "excerpt", open_to_guests: false, source_url: "https://www.vatican.va/x.html" }),
      listed(FULL_NOT_OPEN, "Permitted Work", { open_to_guests: false }),
    ] },
    books: {
      [OPEN]: {
        document: document(OPEN, "On Prayer"),
        chapters: [
          ["i.i", "Chapter 1", [passage("i.i", 1, LONG), passage("i.i", 2, "It would seem that prayer is idle.", { voice: "rejected", unit_label: "Objection 1" })]],
          ["i.ii", "Chapter 2", [passage("i.ii", 1, "A short word.")]],
          ["prayer/evening", "Evening", [passage("prayer/evening", 1, LONG)]],
        ],
        held: [{ key: "h", label: "Letter 4", heading: "To Marcellina", after_anchor: "i.i/p1", after_chapter_key: "i.i", url: "https://www.vatican.va/held.html" }],
        moved: { "old/one": [OPEN, "i.i"], "anchor:old/two": [MOVED_INTO, "t"], "old/secret": [EXCERPT, "s"] },
      },
      [MOVED_INTO]: { document: document(MOVED_INTO, "On Thanksgiving"), chapters: [["t", "Thanks", [passage("t", 1, LONG)]]] },
      // The API would answer for these too, so only the rule keeps them out.
      [EXCERPT]: { document: document(EXCERPT, SECRET, { reader_access: "excerpt" }), chapters: [["s", "Secret", [passage("s", 1, LONG)]]] },
      [FULL_NOT_OPEN]: { document: document(FULL_NOT_OPEN, "Permitted Work"), chapters: [["p", "One", [passage("p", 1, LONG)]]] },
    },
  };
  process.env.API_URL = "http://api";
  vi.stubGlobal("fetch", vi.fn(async (url: string) => { calls.push(url.slice("http://api".length)); return answer(url.slice("http://api".length)); }));
});
afterEach(() => { vi.unstubAllGlobals(); delete process.env.API_URL; });

interface Got { status: number; html: string; cache: string; robots?: string; moved?: string; props?: Record<string, unknown> }

const router = { push() {}, replace() {}, prefetch() {}, back() {}, forward() {}, refresh() {} } as unknown as AppRouterInstance;

/** The whole page as `_app` and `_document` write it: the guest frame, the page, and the
 *  list of chapters after it. */
function draw(Page: unknown, props: Record<string, unknown>, path: string, res: unknown): string {
  const page = createElement(Page as never, props);
  const within = (children: ReactNode) => createElement(AppRouterContext.Provider, { value: router },
    createElement(PathnameContext.Provider, { value: path },
      createElement(SearchParamsContext.Provider, { value: new URLSearchParams() }, children)));
  return renderToStaticMarkup(within("problem" in props ? page : createElement(GuestShell, null, page)))
    + renderToStaticMarkup(createElement(ChapterLinks, { links: getChapterLinks(res as never) }));
}

/** Asks for an address as the server does, and draws what it answers. */
async function get(path: string, url = path): Promise<Got> {
  if (path.endsWith(".xml") || path.endsWith(".txt")) {
    const file = path.split("/").pop()!;
    const response = path === "/robots.txt" ? robots() : path === "/sitemap.xml" ? await sitemapIndex()
      : await sitemapFile(new Request("http://x"), { params: Promise.resolve({ file }) });
    return { status: response.status, html: await response.text(), cache: response.headers.get("cache-control") ?? "" };
  }
  const headers: Record<string, string> = {};
  const res = { statusCode: 200, setHeader: (name: string, value: string) => { headers[name] = value; } };
  const [, , book, ...chapter] = path.split("/").map(decodeURIComponent);
  const context = { req: { url }, res, params: { book, chapter } } as unknown as GetServerSidePropsContext;
  const [load, Page] = chapter.length ? [chapterPage, ChapterPage] as const : [bookPage, BookPage] as const;
  const result = await load(context as never);
  if ("redirect" in result) return { status: (result.redirect as { statusCode: number }).statusCode, html: "", cache: headers["Cache-Control"], moved: result.redirect.destination };
  const props = await (result as { props: Record<string, unknown> }).props;
  return { status: res.statusCode, html: draw(Page, props, path, res), cache: headers["Cache-Control"], robots: headers["X-Robots-Tag"], props };
}

const BOOK = "/library/on-prayer-11111111";
const CHAPTER = `${BOOK}/chapter-1~i.i`;
const LISTS = ["/sitemap.xml", "/sitemaps/books.xml", "/sitemaps/chapters-11111111.xml"];
const PAGES = [BOOK, CHAPTER, ...LISTS];

describe("only open documents exist", () => {
  it.each([
    ["excerpt-only", "33333333", "s"], ["full text but not open", "44444444", "p"],
    ["retired", "55555555", "i.i"], ["unknown", "99999999", "i.i"],
  ])("a document that is %s is a plain 404", async (_, id, key) => {
    for (const path of [`/library/veritatis-splendor-${id}`, `/library/${id}`, `/library/x-${id}/${key}`, `/sitemaps/chapters-${id}.xml`]) {
      const got = await get(path);
      expect([path, got.status, got.cache]).toEqual([path, 404, "no-store"]);
      expect(got.html).not.toMatch(new RegExp(`${SECRET}|Permitted|${id}`, "i"));
      expect(JSON.stringify(got.props ?? {})).not.toContain(SECRET);
    }
    // It was refused by the Library's answer, without asking for the document.
    expect(calls.filter((path) => path !== "/v1/library")).toEqual([]);
  });

  it("names none of them on any page or in any sitemap", async () => {
    for (const path of [...PAGES, "/robots.txt"]) {
      const { status, html, props } = await get(path);
      expect([path, status]).toEqual([path, 200]);
      // The props hold the title, description and structured data, and are sent in the page.
      expect(html + JSON.stringify(props ?? {}), path).not.toMatch(/Veritatis|Permitted Work|33333333|44444444|vatican\.va/i);
    }
  });

  it("lists exactly the open ones in the sitemap, and no page that lists the others", async () => {
    const { html } = await get("/sitemaps/books.xml");
    expect([...html.matchAll(/<loc>([^<]*)/g)].map((m) => m[1])).toEqual([
      "https://theo-corpus.com/", `https://theo-corpus.com${BOOK}`, "https://theo-corpus.com/library/on-thanksgiving-22222222"]);
    expect(await nextConfig.redirects!()).toContainEqual({ source: "/library", destination: "/guest/sources", permanent: false });
  });

  it("leaves the Douay-Rheims out of the sitemap, books and chapters, though its pages open", async () => {
    (api.library as { sources: { id: string; translation: string | null }[] }).sources.find((s) => s.id === OPEN)!.translation = "DRA";
    for (const list of ["/sitemap.xml", "/sitemaps/books.xml"]) {
      const { html } = await get(list);
      expect(html).toContain("22222222");
      expect(html).not.toContain("11111111");
    }
    expect((await get("/sitemaps/chapters-11111111.xml")).status).toBe(404);
    expect((await get(BOOK)).status).toBe(200);
  });

  it("lists the question pages, and says it cannot when the API does not answer", async () => {
    forgetQuestions();
    (api as { questions?: unknown }).questions = { questions: [{ slug: "why-pray" }] };
    expect((await get("/sitemap.xml")).html).toContain("https://theo-corpus.com/sitemaps/questions.xml");
    expect((await get("/sitemaps/questions.xml")).html).toContain("<loc>https://theo-corpus.com/questions/why-pray</loc>");
    forgetQuestions();
    delete (api as { questions?: unknown }).questions;
    expect((await get("/sitemaps/questions.xml")).status).toBe(503);
  });

  it("drops a document as soon as the Library's copy has expired", async () => {
    vi.useFakeTimers();
    try {
      expect((await get(CHAPTER)).status).toBe(200);
      (api.library as { sources: { id: string; open_to_guests: boolean }[] }).sources.find((s) => s.id === OPEN)!.open_to_guests = false;
      vi.advanceTimersByTime(5 * 60 * 1000 + 1);
      expect((await get(CHAPTER)).status).toBe(404);
      expect((await get("/sitemaps/books.xml")).html).not.toContain("11111111");
    } finally { vi.useRealTimers(); }
  });

  it("believes the document's own answer when it closed after the Library was read", async () => {
    api.books[OPEN].document.reader_access = "excerpt";
    expect((await get(BOOK)).status).toBe(404);
    expect((await get(CHAPTER)).status).toBe(404);
  });

  it("puts the page's data, which its links fetch, under the same rule", async () => {
    expect(await get(BOOK, "/_next/data/build/library/on-prayer-11111111.json")).toMatchObject({ status: 200, robots: "noindex" });
    expect((await get(BOOK)).robots).toBeUndefined();
    for (const [id, key] of [["33333333", "s"], ["44444444", "p"]]) {
      for (const path of [`/library/x-${id}`, `/library/x-${id}/${key}`]) {
        const got = await get(path, `/_next/data/build${path}.json`);
        expect(got).toMatchObject({ status: 404, cache: "no-store", props: { problem: "missing" } });
        expect(Object.keys(got.props!)).toEqual(["problem"]);
      }
    }
    api.library = null;
    forgetLibrary();
    expect(await get(BOOK, "/_next/data/build/library/on-prayer-11111111.json")).toMatchObject({ status: 503, cache: "no-store" });
  });

  it("keeps a page under an hour, copies included", async () => {
    for (const path of PAGES) {
      const seconds = Number(/s-maxage=(\d+)$/.exec((await get(path)).cache)![1]);
      expect(seconds + 5 * 60 + 60).toBeLessThan(3600);
    }
  });
});

describe("when the API cannot say", () => {
  const FAULTS: [string, () => void][] = [
    ["is down", () => { down = () => true; }],
    ["cannot be reached", () => { vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed"))); }],
    ["has no address", () => { delete process.env.API_URL; }],
    ["sends something else", () => { api.library = { detail: "?" }; }],
    ["does not say what is open", () => { api.library = { sources: [{ id: OPEN, title: "On Prayer", reader_access: "full" }] }; }],
  ];
  it.each(FAULTS)("answers 503, never cached, when it %s", async (_, fault) => {
    fault();
    for (const path of PAGES) {
      const got = await get(path);
      expect([path, got.status, got.cache]).toEqual([path, 503, "no-store"]);
      expect(got.html).not.toContain("On Prayer");
    }
  });

  it("answers 503 when only the book or chapter cannot be read", async () => {
    down = (path) => path !== "/v1/library";
    expect((await get(BOOK)).status).toBe(503);
    down = (path) => path.includes("/reader");
    expect((await get(CHAPTER)).status).toBe(503);
  });

  it("sends its own 503 before the server gives up on a slow page", async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(fetch).mockImplementation(() => new Promise(() => {}));
      const got = get(`${BOOK}/old/one`);
      await vi.advanceTimersByTimeAsync(55_000);
      expect(await got).toMatchObject({ status: 503, cache: "no-store" });
    } finally { vi.useRealTimers(); }
  });

  it("does not remember the failure, or serve an expired copy through one", async () => {
    vi.useFakeTimers();
    try {
      down = () => true;
      expect((await get(BOOK)).status).toBe(503);
      down = () => false;
      expect((await get(BOOK)).status).toBe(200);
      vi.advanceTimersByTime(5 * 60 * 1000 + 1);
      down = () => true;
      expect((await get(BOOK)).status).toBe(503);
    } finally { vi.useRealTimers(); }
  });
});

describe("addresses", () => {
  it("redirects an old title or label to the current address", async () => {
    expect(await get("/library/an-older-title-11111111")).toMatchObject({ status: 308, moved: BOOK });
    expect(await get("/library/an-older-title-11111111/old-label~i.i")).toMatchObject({ status: 308, moved: CHAPTER });
    expect(await get(`${BOOK}/i.i`)).toMatchObject({ status: 308, moved: CHAPTER });
    expect((await get(`${BOOK}/prayer/evening`)).status).toBe(200);
  });

  it("follows a moved chapter where the API knows its place, only into an open document", async () => {
    expect(await get(`${BOOK}/old/one`)).toMatchObject({ status: 308, moved: CHAPTER });
    expect(await get(`${BOOK}/chapter-9~old/two`)).toMatchObject({ status: 308, moved: "/library/on-thanksgiving-22222222/thanks~t" });
    expect((await get(`${BOOK}/old/secret`)).status).toBe(404);
    expect((await get(`${BOOK}/old/unknown`)).status).toBe(404);
    expect((await get(`${BOOK}/%00`)).status).toBe(404);
  });
});

describe("a chapter page", () => {
  it("has the whole text in order, says who is speaking, and links to no other site", async () => {
    const { html } = await get(CHAPTER);
    expect(html).toContain(LONG);
    expect(html).toMatch(/Objection 1<\/span> · a position the document rejects.*data-voice="rejected".*It would seem/);
    expect(html).toContain("Letter 4: To Marcellina — not on TheoCorpus at present.");
    expect(html).toContain("Translated by A. Nun (1900)");
    expect(html.indexOf(LONG)).toBeLessThan(html.indexOf("It would seem"));
    expect(html).not.toMatch(/href="https?:/);
    expect(html).toContain(`href="${BOOK}/chapter-2~i.ii"`);
  });

  it("describes itself with its opening words only when they are surely the author's", async () => {
    const PLAIN = "On Prayer, by Ambrose, Chapter 1.";
    const condemned = `The holy Synod declares and defines this opinion: "Any tyrant can lawfully and meritoriously be killed ${"by any subject ".repeat(12)}" is erroneous.`;
    const cases: [string, ReturnType<typeof passage>[]][] = [
      [`On Prayer, by Ambrose, Chapter 1: “It is good to pray at every hour, and to give thanks. `, [passage("i.i", 1, LONG)]],
      // A chapter that holds a rejected position, wherever it stands in it.
      [PLAIN, [passage("i.i", 1, LONG), passage("i.i", 2, "It would seem.", { voice: "rejected" })]],
      [PLAIN, [passage("i.i", 1, "Arius wrote thus.", { voice: "condemned" })]],
      // Constance, session 15: the verdict comes after the cut.
      [PLAIN, [passage("i.i", 1, condemned)]],
      // Athanasius reporting the Arians: quoted in single marks, answered after the cut.
      [PLAIN, [passage("i.i", 1, `And the mockeries he utters are such as these: ‘God was not always a Father;’ but ‘once God was alone, ${"and not yet a Father, ".repeat(9)}’ which is false.`)]],
      [PLAIN, [passage("i.i", 1, `Against the saints’ faith they say: ‘God was not always a Father, ${"but once was alone, ".repeat(9)}’ wrongly.`)]],
      [PLAIN, [passage("i.i", 1, `He says, 'God was not always a Father, ${"but once was alone, ".repeat(9)}' and is wrong.`)]],
      [`On Prayer, by Ambrose, Chapter 1: “God’s servants say ‘Amen’ and don't`, [passage("i.i", 1, `God’s servants say ‘Amen’ and don't cease. ${LONG}`)]],
      [PLAIN, [passage("i.i", 1, `“${LONG}” So says Pelagius, wrongly.`)]],
    ];
    for (const [expected, passages] of cases) {
      api.books[OPEN].chapters[0][2] = passages;
      const { description } = (await get(CHAPTER)).props!.meta as { description: string };
      if (expected === PLAIN) expect(description).toBe(PLAIN);
      else expect(description.startsWith(expected), description).toBe(true);
    }
  });

  it("describes a Summa article by its answer", () => {
    const article = [passage("a", 1, "It would seem not.", { voice: "rejected", unit_label: "Objection 1" }),
      passage("a", 2, "On the contrary, it is written.", { unit_label: "On the contrary" }),
      passage("a", 3, "I answer that, it is so.", { unit_label: "I answer that" })];
    expect(openingWords("summa", article)).toBe("I answer that, it is so.");
    expect(openingWords("summa", article.slice(0, 2))).toBeNull();
  });

  it("keeps the Douay-Rheims's pages out of Google", async () => {
    const { document: book } = api.books[OPEN];
    Object.assign(book, { collection: "bible", translation: "DRA", facts: { ...book.facts, translation: "DRA" } });
    for (const path of [BOOK, CHAPTER]) expect((await get(path)).props!.meta).toMatchObject({ noindex: true });
    Object.assign(book, { translation: "WEB-C", facts: { ...book.facts, translation: "WEB-C" } });
    forgetLibrary();
    for (const path of [BOOK, CHAPTER]) expect((await get(path)).props!.meta).toMatchObject({ noindex: false });
  });

  it("stays out of Google when very short, and works all the same", async () => {
    const short = await get(`${BOOK}/chapter-2~i.ii`);
    expect(short).toMatchObject({ status: 200, props: { meta: { noindex: true } } });
    expect((await get(CHAPTER)).props!.meta).toMatchObject({ noindex: false });
    const { html } = await get("/sitemaps/chapters-11111111.xml");
    expect(html).toContain(CHAPTER);
    expect(html).not.toContain("i.ii");
  });
});

describe("a contents tree", () => {
  it("is linked in full, once, and kept out of the page's own data", async () => {
    const keys = Array.from({ length: 200 }, (_, i) => `part-one/question-${Math.floor(i / 10) + 1}/article-${i % 10 + 1}`);
    const node = (key: string, kind: string, chapter_key: string, children: unknown[] = []) => ({
      key, kind, label: key, short_label: key, chapter_key, anchor: null, range_label: null, children });
    const questions = Array.from({ length: 20 }, (_, q) => node(`Q${q}`, "question", keys[q * 10],
      keys.slice(q * 10, q * 10 + 10).map((key) => node(`node:${key}`, "article", key))));
    api.books[OPEN].chapters = keys.map((key) => [key, `Of ${key}`, [passage(key, 1, LONG)]]);
    const fetched = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (url, init) => {
      const response = await fetched(url as string, init);
      if (!String(url).endsWith("/toc")) return response;
      return Response.json({ ...await response.json(), contents: [node("P", "part", keys[0], [node("T", "treatise", keys[0], questions)])] });
    });
    const { html, props } = await get(BOOK);
    for (const key of keys) expect(html).toContain(`href="${BOOK}/${key}"`);
    expect(html).toContain("1 part · 1 treatise · 20 questions · 200 articles");
    const data = JSON.stringify(props);
    expect(data).not.toContain(keys[15]);
    expect(data.length).toBeLessThan(4000);
    // A chapter page carries its own place, not the whole contents.
    const chapter = await get(`${BOOK}/${keys[15]}`);
    expect(chapter.html).toContain("16 of 200");
    expect(JSON.stringify(chapter.props)).not.toContain(keys[30]);
  });
});

describe("a chapter's name in Google", () => {
  const toc = (title: string, labels: string[], more = {}): TocResponse => ({
    document: { ...document("x", title, more), metadata: null } as TocResponse["document"],
    chapters: labels.map((chapter_label, i) => ({ chapter_key: `k${i}`, chapter_label })),
  });
  const titles = (book: TocResponse) => book.chapters.map((chapter) => chapterTitle(book, chapter));
  it.each<[string, string[], string[], object?]>([
    ["The Art of Dying Well", ["Chapter VIII: The Eighth Precept, on Fasting"], ["The Eighth Precept, on Fasting | The Art of Dying Well"]],
    ["Morals on the Book of Job", ["Book I", "Book II"], ["Book I | Morals on the Book of Job", "Book II | Morals on the Book of Job"]],
    // The same subject twice keeps its numbers.
    ["On the Trinity", ["Book I · Chapter 1. Of God", "Book II · Chapter 4. Of God", "Book II · Chapter 5. Of Man"],
      ["Chapter 1. Of God | On the Trinity", "Chapter 4. Of God | On the Trinity", "Of Man | On the Trinity"]],
    ["On the Trinity", ["Chapter 1. Of God", "Chapter 1. Of God"], ["Chapter 1. Of God (1) | On the Trinity", "Chapter 1. Of God (2) | On the Trinity"]],
    ["Summa Theologiae", ["Question 1 - Sacred Doctrine (TWO ARTICLES) — Prologue", "Question 1 - Sacred Doctrine (TWO ARTICLES) — Article 1 - Whether it is a science?"],
      ["Sacred Doctrine — Prologue | Summa Theologiae", "Whether it is a science? | Summa Theologiae"]],
    ["Letters", ["Letter IX · To Maximus the Philosopher", "Letter X · To a Widow"],
      ["Letter to Maximus the Philosopher | Letters, by Ambrose", "Letter to a Widow | Letters, by Ambrose"]],
    // Not a subject: a verse range, or the end of a phrase.
    ["Tractates on John", ["Tractate LV · Chapter XIII. 1–5", "Tractate CXX · Chapter XIX. 31–42, and XX. 1-9", "Chapter 37, section 72"], ["Tractate LV · Chapter XIII. 1–5 | Tractates on John", "Tractate CXX · Chapter XIX. 31–42, and XX. 1-9 | Tractates on John", "Chapter 37, section 72 | Tractates on John"]],
    ["Levate", ["Levate"], ["Levate: Full Text | Ambrose"]],
    ["Cum Summi", ["Preamble", "Cum Summi"], ["Preamble | Cum Summi", "Cum Summi: Section 2 of 2 | Ambrose"]],
    ["Psalms", ["Psalms 82"], ["Psalm 82 | Some Bible"], { collection: "bible", author: null, translation: "Some Bible" }],
  ])("%s: %j", (title, labels, expected, more) => {
    expect(titles(toc(title, labels, more))).toEqual(expected);
  });

  it("puts the book, author and number first in the description, and repeats no name", () => {
    const say = (book: TocResponse, content = "Fasting is a good work.") => chapterDescription(book, book.chapters[0], [passage("k0", 1, content) as never]);
    expect(say(toc("The Art of Dying Well", ["Chapter VIII: The Eighth Precept, on Fasting"]))).toBe("The Art of Dying Well, by Ambrose, Chapter VIII: “Fasting is a good work.”");
    expect(say(toc("The Art of Dying Well", ["Chapter VIII: The Eighth Precept, on Fasting"]), "“Quoted.” So he says.")).toBe("The Art of Dying Well, by Ambrose, Chapter VIII: The Eighth Precept, on Fasting.");
    expect(say(toc("Council of Trent", ["Session 7: Canons"], { author: "Council of Trent" }))).toBe("Council of Trent, Session 7: “Fasting is a good work.”");
    expect(say(toc("Levate", ["Levate"]))).toBe("Levate, by Ambrose: “Fasting is a good work.”");
    expect(say(toc("Levate", ["Levate"]), "“Quoted.”")).toBe("Levate, by Ambrose.");
  });
});

it("says nothing of its own about a document that has no page", async () => {
  Object.assign(api.books[OPEN].document, {
    metadata: { url: "https://www.vatican.va/meta.html" },
    overview_notes: [{ kind: "authority", text: `An old edition; for current teaching see the ${SECRET}.` }, { kind: "authority", text: `See ${SECRET}.` }],
    facts: { superseded_by: EXCERPT, superseded_note: `Kept as history. ${SECRET} replaced it.` },
  });
  for (const path of [BOOK, CHAPTER]) {
    const { html, props } = await get(path);
    // The reader shows a book's notes on its overview.
    if (path === BOOK) expect(html).toContain("An old edition.");
    // The props too: Next also serves them on their own, as the page's data.
    expect(html + JSON.stringify(props)).not.toMatch(new RegExp(`${SECRET}|${EXCERPT}|vatican`));
  }
});

it("asks for a decision on every new page of the app", () => {
  // A page is kept out of Google unless it is named here as showing no document.
  const LISTED = ["/", "/login", "/signup", "/update-password", "/privacy", "/questions/[slug]", "/questions/[slug]/signed-in"];
  const pages = (readdirSync(new URL("../../app", import.meta.url), { recursive: true }) as string[])
    .filter((file) => /(^|\/)page\.tsx$/.test(file)).map((file) => `/${file.replace(/\/?page\.tsx$/, "")}`);
  expect(pages).toContain("/search");
  expect(pages.filter((page) => !LISTED.includes(page)
    && !NOINDEX_PATHS.some((path) => page === path || page.startsWith(`${path}/`)))).toEqual([]);
});

it("keeps every page that can show an excerpt-only document out of Google, and fetchable", async () => {
  const rules = await nextConfig.headers!();
  for (const path of ["/guest", "/search", "/reader", "/sources", "/about", "/v1"]) {
    expect(NOINDEX_PATHS).toContain(path);
    expect(rules).toContainEqual({ source: `${path}/:path*`, headers: [{ key: "X-Robots-Tag", value: "noindex" }] });
  }
  expect(NOINDEX_PATHS.some((path) => path.startsWith("/library"))).toBe(false);
  expect((await get("/robots.txt")).html).not.toContain("Disallow");
});

it("names a Bible book and chapter by its translation, each its own", () => {
  const titles = (translation: string, label: string) => {
    const psalms = document(OPEN, "Psalms", { collection: "bible", author: null, translation, facts: null }) as unknown as TocResponse["document"];
    const entry = { chapter_key: "p", chapter_label: label } as TocResponse["chapters"][number];
    return [bookTitle(psalms), chapterTitle({ document: psalms, chapters: [entry] }, entry)];
  };
  expect(titles("WEB-C", "Psalms 23")).toEqual([
    "Psalms (World English Bible, Catholic Edition) | TheoCorpus", "Psalm 23 | World English Bible, Catholic Edition"]);
  expect(titles("DRA", "Psalms 22 (23)")).toEqual([
    "Psalms (Douay-Rheims Bible, Challoner revision) | TheoCorpus", "Psalm 22 (23) | Douay-Rheims Bible (Challoner revision)"]);
});
