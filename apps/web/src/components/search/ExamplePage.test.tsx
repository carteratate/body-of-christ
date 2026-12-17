// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ExamplePage } from "./ExamplePage";
import { GuestGateContext, type GuestGate } from "@/components/layout/guestGate";
import type { CuratedExample } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  getCuratedExample: vi.fn(),
  trackExampleViewed: vi.fn(),
  trackExampleSearchStarted: vi.fn(),
  trackPassageExpanded: vi.fn(),
  getGuestSessionToken: vi.fn(),
}));
vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/guest/example",
}));
vi.mock("@/components/layout/AppShell", () => ({
  useAppContext: () => ({ bookmarkIds: {}, setBookmarkForChunk: vi.fn() }),
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  getCuratedExample: mocks.getCuratedExample,
}));
vi.mock("@/lib/trial", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/trial")>(),
  getGuestSessionToken: mocks.getGuestSessionToken,
}));
vi.mock("@/lib/analytics", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/analytics")>(),
  trackExampleViewed: mocks.trackExampleViewed,
  trackExampleSearchStarted: mocks.trackExampleSearchStarted,
  trackPassageExpanded: mocks.trackPassageExpanded,
  trackDocumentOpened: vi.fn(), trackPassageCopied: vi.fn(), trackPassageSaved: vi.fn(),
  trackPassageUnsaved: vi.fn(), trackExplanationOpened: vi.fn(), trackExternalSourceOpened: vi.fn(),
}));

function passage(n: number, collection: string, reference: string, content: string) {
  return {
    chunk_id: `00000000-0000-0000-0000-00000000000${n}`,
    content,
    source: {
      collection, document_title: "Doc", author: null, reference,
      document_id: `00000000-0000-0000-0000-00000000010${n}`, position: n, anchor: `a${n}`,
    },
    reranker_score: null,
    explanation: null,
  };
}

const EXAMPLE: CuratedExample = {
  slug: "why-pray",
  question: "Why do I need to pray if God already knows what I need?",
  label: "Example",
  results: [
    passage(1, "bible", "Matthew 5:38–48", "Love your enemies, and pray for those who persecute you."),
    passage(2, "church-fathers", "Homily VIII", "Shew mercy then, as men of merciful hearts."),
    passage(3, "summa", "Summa Theologiae II-II, q. 25, a. 8, co.: Whether", "I answer that, love of one's enemies."),
  ],
  expanded_chunk_id: "00000000-0000-0000-0000-000000000001",
};

function gate(): GuestGate {
  return {
    requestSignup: vi.fn(), searchCount: 0, recordCompletedSearch: vi.fn(), savedChunkIds: [],
    toggleSavedChunk: vi.fn(() => true), pastSearches: [], openPastSearch: vi.fn(),
    requestedSearchKey: null, clearRequestedSearch: vi.fn(),
  };
}

beforeEach(() => localStorage.clear());
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("ExamplePage", () => {
  it("shows the question and one real result card per passage, the chosen one open", async () => {
    mocks.getCuratedExample.mockResolvedValue(EXAMPLE);
    render(<ExamplePage />);

    expect(await screen.findByRole("heading", { name: EXAMPLE.question })).toBeTruthy();
    expect(screen.getByText(/not a live search result/)).toBeTruthy();
    // Matthew opens with the page; the other two are closed cards.
    expect(screen.getByText(/pray for those who persecute you/)).toBeTruthy();
    expect(screen.queryByText(/Shew mercy then/)).toBeNull();
    expect(screen.getAllByRole("button", { expanded: false })).toHaveLength(2);
    // No relevance score and no AI explanation on an example.
    expect(screen.queryByText(/%/)).toBeNull();
    expect(screen.queryByText(/why this is relevant/i)).toBeNull();
    expect(mocks.getCuratedExample).toHaveBeenCalledWith("why-pray", expect.any(AbortSignal));
    expect(mocks.trackExampleViewed).toHaveBeenCalledWith({ slug: "why-pray", available: true, passageCount: 3 });

    await userEvent.click(screen.getAllByRole("button", { expanded: false })[0]);
    expect(screen.getByText(/Shew mercy then/)).toBeTruthy();
    expect(mocks.trackPassageExpanded).toHaveBeenCalledWith(expect.objectContaining({ example: true, isGuest: true }));
  });

  it("shows a server-rendered example at once, without loading it again", () => {
    render(<ExamplePage initialExample={EXAMPLE} />);
    expect(screen.getByRole("heading", { name: EXAMPLE.question })).toBeTruthy();
    expect(screen.getByText(/pray for those who persecute you/)).toBeTruthy();
    expect(mocks.getCuratedExample).not.toHaveBeenCalled();
    expect(mocks.trackExampleViewed).toHaveBeenCalledTimes(1);
    expect(mocks.trackExampleViewed).toHaveBeenCalledWith({ slug: "why-pray", available: true, passageCount: 3 });
  });

  it("opens a passage in the reader so that Back returns to the example", () => {
    render(<ExamplePage initialExample={EXAMPLE} />);
    const href = screen.getByRole("link", { name: "Open in Context" }).getAttribute("href")!;
    expect(href.startsWith("/reader/guest/00000000-0000-0000-0000-000000000101?")).toBe(true);
    expect(new URL(href, "http://x").searchParams.get("from")).toBe("example");
  });

  it("starts no guest session and keeps nothing in the browser", async () => {
    mocks.getCuratedExample.mockResolvedValue(EXAMPLE);
    render(<ExamplePage />);
    await screen.findByRole("heading", { name: EXAMPLE.question });
    expect(mocks.getGuestSessionToken).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
  });

  it("offers the visitor's own search, counted apart from a search", async () => {
    mocks.getCuratedExample.mockResolvedValue(EXAMPLE);
    render(<ExamplePage />);
    const action = await screen.findByRole("link", { name: "Try Your Own Search" });
    expect(action.getAttribute("href")).toBe("/search/guest");
    await userEvent.click(action);
    expect(mocks.trackExampleSearchStarted).toHaveBeenCalledWith("why-pray");
  });

  it("asks for an account instead of saving an example's passage for a trial", async () => {
    mocks.getCuratedExample.mockResolvedValue(EXAMPLE);
    const guestGate = gate();
    render(<GuestGateContext.Provider value={guestGate}><ExamplePage /></GuestGateContext.Provider>);
    await userEvent.click(await screen.findByRole("button", { name: "Save passage" }));
    expect(guestGate.toggleSavedChunk).not.toHaveBeenCalled();
    expect(guestGate.requestSignup).toHaveBeenCalledWith("feature");
  });

  it.each([["missing", null], ["failing", new Error("API error 503")]])(
    "says so when the example is %s, and still offers the visitor's own search",
    async (_, outcome) => {
      if (outcome instanceof Error) mocks.getCuratedExample.mockRejectedValue(outcome);
      else mocks.getCuratedExample.mockResolvedValue(outcome);
      render(<ExamplePage />);
      expect(await screen.findByText("This example is not available right now.")).toBeTruthy();
      expect(screen.getByRole("link", { name: "Try Your Own Search" }).getAttribute("href")).toBe("/search/guest");
      expect(mocks.trackExampleViewed).toHaveBeenCalledWith({ slug: "why-pray", available: false, passageCount: 0 });
    },
  );
});
