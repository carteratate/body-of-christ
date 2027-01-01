// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { ReaderChapter, TocResponse } from "@/lib/api";
import { __resetClientCachesForTests } from "@/lib/client-cache";
import BookPage from "@/pages/library/[book]/index";
import ChapterPage from "@/pages/library/[book]/[...chapter]";
import { topOfTree } from "@/components/reader/DocumentOverview";

// The public pages in the browser: their links, and the address and title that follow.
const api = vi.hoisted(() => ({ getReaderChapter: vi.fn(), getToc: vi.fn() }));
const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), prefetch: vi.fn(), back: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...await original<typeof import("@/lib/api")>(), ...api }));
vi.mock("@/lib/trial", async (original) => ({ ...await original<typeof import("@/lib/trial")>(), getGuestSessionToken: () => "guest" }));
vi.mock("next/navigation", () => ({ useRouter: () => router, useSearchParams: () => new URLSearchParams(), usePathname: () => "/library/x" }));
vi.mock("next/head", () => ({ default: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/layout/AppContext", () => ({ useAppContext: () => ({ token: null, mobileNavigationOpen: false, openMobileNavigation: vi.fn() }) }));

const ID = "11111111-aaaa-5aaa-8aaa-000000000001";
const BOOK = "/library/on-prayer-11111111";
const document_ = { id: ID, title: "On Prayer", collection: "church-fathers", author: "Ambrose", year: 390, metadata: null, chunk_count: 3 };
const chapters = [["i.i", "Chapter 1. Of Morning"], ["i.ii", "Chapter 2. Of Noon"], ["i.iii", "Chapter 3. Of Evening"]]
  .map(([chapter_key, chapter_label]) => ({ chapter_key, chapter_label }));
const chapter = (key: string): ReaderChapter => {
  const at = chapters.findIndex((c) => c.chapter_key === key);
  return {
    document: document_, ...chapters[at], highlight_anchor: null,
    prev_chapter_key: chapters[at - 1]?.chapter_key ?? null, next_chapter_key: chapters[at + 1]?.chapter_key ?? null,
    passages: [{ id: key, anchor: key, chapter_key: key, content: `Text of ${key}.`, headings: [], official_latin_url: "https://www.vatican.va/latin.html" } as never],
  };
};
const PATHS = { one: `${BOOK}/chapter-1-of-morning~i.i`, two: `${BOOK}/chapter-2-of-noon~i.ii`, three: `${BOOK}/chapter-3-of-evening~i.iii` };
const link = (name: string) => screen.getByRole("link", { name });

function openChapter() {
  window.history.replaceState({ __N: true, key: "k", url: PATHS.two, as: PATHS.two }, "", PATHS.two);
  return render(<ChapterPage
    reader={{ chapter: { ...chapter("i.ii"), passages: chapter("i.ii").passages.map((p) => ({ ...p, official_latin_url: null })) },
      neighbours: [chapters[0], chapters[2]], place: { index: 1, total: 3 }, heldTexts: [] }}
    meta={{ title: "Of Noon | On Prayer", description: "d", path: PATHS.two, data: {}, noindex: false }}
  />);
}

beforeEach(() => {
  __resetClientCachesForTests();
  vi.clearAllMocks();
  Element.prototype.scrollTo = vi.fn() as never;
  api.getToc.mockResolvedValue({ document: document_, chapters, held_texts: [] });
  api.getReaderChapter.mockImplementation(async (_t: string, _d: string, { chapter: key }: { chapter: string }) => chapter(key));
});
afterEach(cleanup);

it("makes Previous, Next and the book's button links to their addresses", async () => {
  openChapter();
  const check = () => {
    expect(link("Previous").getAttribute("href")).toBe(PATHS.one);
    expect(link("Next").getAttribute("href")).toBe(PATHS.three);
    expect(link("Back to On Prayer").getAttribute("href")).toBe(BOOK);
    expect(screen.getByText(/2 of 3/)).toBeTruthy();
  };
  check(); // as the page arrives,
  await act(async () => {});
  expect(api.getToc).toHaveBeenCalled();
  check(); // and once the contents have loaded
  // A click for a new tab is the browser's.
  const modified = fireEvent.click(link("Next"), { ctrlKey: true });
  expect(modified).toBe(true);
  expect(api.getReaderChapter).not.toHaveBeenCalledWith(expect.anything(), expect.anything(), expect.objectContaining({ signal: undefined, chapter: "i.i" }));
  expect(window.location.pathname).toBe(PATHS.two);
});

it("keeps an unfinished sign-in on the page", async () => {
  document.cookie = "sb-x-auth-token-code-verifier=1";
  const { container } = openChapter();
  await act(async () => {});
  expect(container.querySelector("section[data-chapter-key]")).toBeTruthy();
  expect(window.location.pathname).toBe(PATHS.two);
});

it("follows Next with the address and title, in the same history entry", async () => {
  openChapter();
  await act(async () => {});
  const entries = window.history.length;
  expect(fireEvent.click(link("Next"))).toBe(false);
  await waitFor(() => expect(window.location.pathname).toBe(PATHS.three));
  expect(document.title).toBe("Of Evening | On Prayer");
  expect(document.querySelector("link[rel=canonical]")!.getAttribute("href")).toBe(`https://theo-corpus.com${PATHS.three}`);
  // The router's record of the entry stays whole, so Back and Forward open this chapter.
  expect(window.history.state).toEqual({ __N: true, key: "k", url: PATHS.three, as: PATHS.three });
  expect(window.history.length).toBe(entries);
  expect(router.push).not.toHaveBeenCalled();
  expect(document.querySelector('a[href*="vatican"]')).toBeNull();
  fireEvent.click(link("Previous"));
  await waitFor(() => expect(window.location.pathname).toBe(PATHS.two));
  expect(document.title).toBe("Of Noon | On Prayer");
});

it("follows scrolling into the next chapter and back", async () => {
  const { container } = openChapter();
  await act(async () => {});
  const scroller = container.querySelector<HTMLDivElement>(".reader-content")!;
  fireEvent.scroll(scroller);
  await waitFor(() => expect(screen.getByText("Text of i.iii.")).toBeTruthy());
  const [second, third] = container.querySelectorAll<HTMLElement>("section[data-chapter-key]");
  second.getBoundingClientRect = () => ({ top: -900 }) as DOMRect;
  third.getBoundingClientRect = () => ({ top: 10 }) as DOMRect;
  fireEvent.scroll(scroller);
  await waitFor(() => expect(window.location.pathname).toBe(PATHS.three));
  third.getBoundingClientRect = () => ({ top: 500 }) as DOMRect;
  fireEvent.scroll(scroller);
  await waitFor(() => expect(window.location.pathname).toBe(PATHS.two));
});

it("opens a tree at its top and fills it in, with another try when that fails", async () => {
  const node = (key: string, chapter_key: string, children: unknown[] = []) => ({
    key, kind: "part", label: key, short_label: key, chapter_key, anchor: null, range_label: null, children });
  const contents = [node("Part One", "i.i", [node("Treatise", "i.i", [node("Morning", "i.i"), node("Noon", "i.ii")])])] as unknown as NonNullable<TocResponse["contents"]>;
  api.getToc.mockRejectedValueOnce(new Error("offline")).mockRejectedValueOnce(new Error("offline")).mockResolvedValue({ document: document_, chapters, contents });
  render(<BookPage overview={{ toc: { document: document_, chapters: chapters.slice(0, 1), contents: topOfTree(contents) }, treeSummary: "1 part" }}
    meta={{ title: "t", description: "d", path: BOOK, data: {}, noindex: false }} />);
  fireEvent.click(screen.getByText("Part One"));
  fireEvent.click(screen.getByText("Treatise"));
  fireEvent.click(await screen.findByText("Couldn't load. Try again"));
  fireEvent.click(await screen.findByText("Noon"));
  expect(router.push).toHaveBeenCalledExactlyOnceWith(PATHS.two);
});
