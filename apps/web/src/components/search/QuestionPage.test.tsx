// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { QuestionPage } from "./QuestionPage";
import { GuestGateContext, type GuestGate } from "@/components/layout/guestGate";
import type { QuestionContent } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  getQuestion: vi.fn(),
  addBookmark: vi.fn(),
  recordQuestionVisit: vi.fn(),
  trackQuestionViewed: vi.fn(),
  trackQuestionSearchStarted: vi.fn(),
  trackPassageExpanded: vi.fn(),
  trackPassageSaved: vi.fn(),
  getGuestSessionToken: vi.fn(),
  app: { token: null as string | null, bookmarkIds: {}, setBookmarkForChunk: vi.fn(), refreshSearches: vi.fn() },
}));
vi.mock("next/link", () => import("@/test/next-link-mock"));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), prefetch: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/questions/why-pray-if-god-knows",
}));
vi.mock("@/components/layout/AppContext", () => ({ useAppContext: () => mocks.app }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/api")>(),
  getQuestion: mocks.getQuestion, addBookmark: mocks.addBookmark, recordQuestionVisit: mocks.recordQuestionVisit,
}));
vi.mock("@/lib/trial", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/trial")>(),
  getGuestSessionToken: mocks.getGuestSessionToken,
}));
vi.mock("@/lib/analytics", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/analytics")>(),
  trackQuestionViewed: mocks.trackQuestionViewed,
  trackQuestionSearchStarted: mocks.trackQuestionSearchStarted,
  trackPassageExpanded: mocks.trackPassageExpanded,
  trackPassageSaved: mocks.trackPassageSaved,
  trackDocumentOpened: vi.fn(), trackPassageCopied: vi.fn(),
  trackPassageUnsaved: vi.fn(), trackExplanationOpened: vi.fn(), trackExternalSourceOpened: vi.fn(),
}));

function passage(n: number, collection: string, reference: string, content: string, more = {}) {
  return {
    chunk_id: `00000000-0000-0000-0000-00000000000${n}`,
    content,
    source: {
      collection, document_title: "Doc", author: null, reference,
      document_id: `00000000-0000-0000-0000-00000000010${n}`, position: n, anchor: `a${n}`, ...more,
    },
    reranker_score: null,
    explanation: `Reason ${n}.`,
  };
}

const QUESTION: QuestionContent = {
  id: "why-pray",
  slug: "why-pray-if-god-knows",
  description: "Passages.",
  question: "Why do I need to pray if God already knows what I need?",
  results: [
    passage(1, "bible", "Matthew 5:38–48", "Love your enemies, and pray for those who persecute you."),
    passage(2, "church-fathers", "Homily VIII", "Shew mercy then, as men of merciful hearts."),
    passage(3, "catechism", "CCC 2736", "Are we convinced that we do not know how to pray?", {
      reader_access: "excerpt", source_url: "https://www.vatican.va/x.html", source_credit: "Permitted by the publisher.",
    }),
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

const FIRST = QUESTION.results[0].chunk_id;

function page(initialQuestion: QuestionContent | null) {
  return <QuestionPage slug={QUESTION.slug} initialQuestion={initialQuestion} />;
}
function asGuest(initialQuestion: QuestionContent | null = QUESTION, guestGate = gate()) {
  return render(<GuestGateContext.Provider value={guestGate}>{page(initialQuestion)}</GuestGateContext.Provider>);
}
function asReader() {
  mocks.app.token = "token-1";
  return render(page(QUESTION));
}

beforeEach(() => {
  localStorage.clear();
  window.history.replaceState(null, "", `/questions/${QUESTION.slug}`);
  mocks.app.token = null;
  mocks.recordQuestionVisit.mockResolvedValue(undefined);
  mocks.addBookmark.mockResolvedValue({ id: "bookmark-1", created_at: "" });
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("QuestionPage", () => {
  it("arrives with the question and every passage in its HTML, only the chosen one open", async () => {
    const html = renderToString(<GuestGateContext.Provider value={gate()}>{page(QUESTION)}</GuestGateContext.Provider>);
    for (const text of [QUESTION.question, ...QUESTION.results.map((result) => result.content)]) expect(html).toContain(text);

    asGuest();
    expect(mocks.getQuestion).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: QUESTION.question })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /^Expand result/ })).toHaveLength(2);
    expect(screen.getByText(/pray for those who persecute you/).closest("[hidden]")).toBeNull();
    expect(screen.getByText(/Shew mercy then/).closest("[hidden]")).toBeTruthy();
    expect(screen.queryByText(/%/)).toBeNull();
    expect(mocks.trackQuestionViewed).toHaveBeenCalledTimes(1);
    expect(mocks.trackQuestionViewed).toHaveBeenCalledWith({ questionId: "why-pray", passageCount: 3, isGuest: true });

    await userEvent.click(screen.getAllByRole("button", { name: /^Expand result/ })[0]);
    expect(screen.getByText(/Shew mercy then/).closest("[hidden]")).toBeNull();
    expect(mocks.trackPassageExpanded).toHaveBeenCalledWith(expect.objectContaining({ example: true, isGuest: true }));
  });

  it("shows each passage's reason as a search result does, closed again with its card", async () => {
    asGuest();
    expect(screen.queryByText("Reason 1.")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /why this is relevant/i }));
    expect(screen.getByText("Reason 1.")).toBeTruthy();
    const card = () => screen.getByRole("button", { name: /Matthew 5:38/ });
    await userEvent.click(card());
    await userEvent.click(card());
    expect(screen.queryByText("Reason 1.")).toBeNull();
  });

  it("keeps an excerpt-only passage out of Google's results, and links to its source", async () => {
    asGuest();
    expect(screen.getByText(/Are we convinced/).closest("[data-nosnippet]")).toBeTruthy();
    expect(screen.getByText(/pray for those who persecute you/).closest("[data-nosnippet]")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /CCC 2736/ }));
    expect(screen.getByText("Permitted by the publisher.")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Read the full text at the source/ }).getAttribute("href")).toBe("https://www.vatican.va/x.html");
    // Only Matthew's.
    expect(screen.getAllByRole("link", { name: "Open in Context" })).toHaveLength(1);
  });

  it("opens a passage in the reader so that Back returns to this page", () => {
    asGuest();
    const href = new URL(screen.getByRole("link", { name: "Open in Context" }).getAttribute("href")!, "http://x");
    expect(href.pathname).toBe("/reader/guest/00000000-0000-0000-0000-000000000101");
    expect([href.searchParams.get("from"), href.searchParams.get("question")]).toEqual(["question", QUESTION.slug]);
    cleanup();
    asReader();
    expect(screen.getByRole("link", { name: "Open in Context" }).getAttribute("href")).toMatch(/^\/reader\/00000000-0000-0000-0000-000000000101\?/);
  });

  it("starts no guest session, writes no history and keeps nothing in a guest's browser", () => {
    asGuest();
    expect(mocks.getGuestSessionToken).not.toHaveBeenCalled();
    expect(mocks.recordQuestionVisit).not.toHaveBeenCalled();
    expect(localStorage.length).toBe(0);
  });

  it("leads each visitor to their own search", async () => {
    asGuest();
    const guest = screen.getByRole("link", { name: "Try Your Own Search" });
    expect(guest.getAttribute("href")).toBe("/search/guest");
    await userEvent.click(guest);
    expect(mocks.trackQuestionSearchStarted).toHaveBeenCalledWith({ questionId: "why-pray", isGuest: true });
    cleanup();
    asReader();
    expect(screen.getByRole("link", { name: "Try Your Own Search" }).getAttribute("href")).toBe("/search");
  });

  it("asks a guest who saves for an account, with the way back to that passage", async () => {
    const guestGate = gate();
    asGuest(QUESTION, guestGate);
    await userEvent.click(screen.getByRole("button", { name: "Save passage" }));
    expect(guestGate.toggleSavedChunk).not.toHaveBeenCalled();
    expect(guestGate.requestSignup).toHaveBeenCalledWith("feature",
      `/signup?next=${encodeURIComponent(`/questions/${QUESTION.slug}?save=${FIRST}`)}`);
  });

  it("puts a signed-in reader's visit in their history once, though the session renews its token", async () => {
    const view = asReader();
    await waitFor(() => expect(mocks.app.refreshSearches).toHaveBeenCalledTimes(1));
    mocks.app.token = "token-2";
    view.rerender(page(QUESTION));
    expect(mocks.recordQuestionVisit.mock.calls).toEqual([["token-1", "why-pray"]]);
    // There is no search to rate a passage for.
    expect(screen.queryByRole("button", { name: "Mark as relevant" })).toBeNull();
  });

  it("does not count a page the browser is only running ahead of time", () => {
    Object.defineProperty(document, "prerendering", { value: true, configurable: true });
    try {
      asReader();
      expect(mocks.recordQuestionVisit).not.toHaveBeenCalled();
      expect(mocks.trackQuestionViewed).not.toHaveBeenCalled();
      document.dispatchEvent(new Event("prerenderingchange"));
      expect(mocks.recordQuestionVisit).toHaveBeenCalledTimes(1);
      expect(mocks.trackQuestionViewed).toHaveBeenCalledTimes(1);
    } finally {
      Reflect.deleteProperty(document, "prerendering");
    }
  });

  it("saves the passage a reader signed up to save, once", async () => {
    window.history.replaceState(null, "", `/questions/${QUESTION.slug}?save=${FIRST}`);
    asReader();
    expect(await screen.findByText("Saved to your passages")).toBeTruthy();
    expect(mocks.addBookmark.mock.calls).toEqual([["token-1", FIRST]]);
    expect(mocks.app.setBookmarkForChunk).toHaveBeenCalledWith(FIRST, "bookmark-1");
    expect(window.location.search).toBe("");
  });

  it("saves nothing that is not on the page, and nothing for a guest", () => {
    window.history.replaceState(null, "", `/questions/${QUESTION.slug}?save=99999999-9999-4999-8999-999999999999`);
    asReader();
    cleanup();
    mocks.app.token = null;
    window.history.replaceState(null, "", `/questions/${QUESTION.slug}?save=${FIRST}`);
    asGuest();
    expect(mocks.addBookmark).not.toHaveBeenCalled();
    expect(window.location.search).toBe("");
  });

  it("loads the page itself when the server could not", async () => {
    mocks.getQuestion.mockResolvedValue(QUESTION);
    asGuest(null);
    expect(await screen.findByRole("heading", { name: QUESTION.question })).toBeTruthy();
    expect(mocks.getQuestion).toHaveBeenCalledWith(QUESTION.slug, expect.any(AbortSignal));
  });

  it.each([["missing", null], ["failing", new Error("API error 503")]])(
    "says so when the page is %s, and still offers the visitor's own search",
    async (_, outcome) => {
      if (outcome instanceof Error) mocks.getQuestion.mockRejectedValue(outcome);
      else mocks.getQuestion.mockResolvedValue(outcome);
      asGuest(null);
      expect(await screen.findByText("This page is not available right now.")).toBeTruthy();
      expect(screen.getByRole("link", { name: "Try Your Own Search" }).getAttribute("href")).toBe("/search/guest");
      await waitFor(() =>
        expect(mocks.trackQuestionViewed).toHaveBeenCalledWith({ questionId: null, passageCount: 0, isGuest: true }),
      );
    },
  );
});
