// @vitest-environment jsdom

import { StrictMode } from "react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SearchPage } from "./SearchPage";
import { SearchRestoreHttpError, type ChunkResult, type SearchStreamCallbacks } from "@/lib/api";
import { __resetClientCachesForTests } from "@/lib/client-cache";
import { prefetchSavedSearchResults } from "@/lib/saved-search-cache";
import {
  disposeSearchExperienceSlot,
  resetSearchExperienceSlot,
  type SearchExperienceSlot,
} from "@/lib/search-experience/useSearchPageExperience";

const testState = vi.hoisted(() => ({
  params: "restore=11111111-1111-4111-8111-111111111111",
  token: "token" as string | null,
  userId: "user-a" as string | null,
  searchKey: 0,
  slot: null as SearchExperienceSlot | null,
  preferences: {
    default_collections: ["bible"],
    preferred_translation: "CPDV",
    default_quota: 4,
    last_standard_quota: 4 as 3 | 4 | 5,
    theme: "dark" as const,
  },
}));

const apiMocks = vi.hoisted(() => ({
  getSearchResults: vi.fn(),
  streamGuestSearch: vi.fn(),
  streamSearch: vi.fn(),
  updatePreferences: vi.fn().mockImplementation(async (_token, value) => ({ ...value, theme: "dark" })),
}));

const appMocks = vi.hoisted(() => ({
  setPreferences: vi.fn(),
  setActiveSearchId: vi.fn(),
  setPendingSearch: vi.fn(),
  clearPendingSearch: vi.fn(),
  refreshSearches: vi.fn(),
}));

const navigationMocks = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
const animationMocks = vi.hoisted(() => ({ onFiltersReady: null as null | (() => void) }));
const analyticsMocks = vi.hoisted(() => ({
  collectionToggled: vi.fn(),
  quotaChanged: vi.fn(),
}));
const guestGateMocks = vi.hoisted(() => ({
  searchCount: 0,
  requestSignup: vi.fn(),
  recordCompletedSearch: vi.fn(),
  requestedSearchKey: null as string | null,
  clearRequestedSearch: vi.fn(),
}));
const trialMocks = vi.hoisted(() => ({
  preferenceDraft: {
    preferred_translation: "CPDV",
    default_collections: ["bible", "catechism", "church-fathers", "summa", "councils", "encyclicals"],
    default_quota: 3,
    last_standard_quota: 3 as 3 | 4 | 5,
  },
  savePreferenceDraft: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => navigationMocks,
  useSearchParams: () => new URLSearchParams(testState.params),
}));

vi.mock("@/lib/trial", () => ({
  getGuestSessionToken: () => "guest-session-token-with-at-least-32-chars",
  getGuestPreferenceDraft: () => trialMocks.preferenceDraft,
  saveGuestPreferenceDraft: trialMocks.savePreferenceDraft,
  GUEST_SEARCH_LIMIT: 3,
  guestSearchesLeftLabel: (used: number) => `${3 - used} of 3 trial searches left`,
  GUEST_SEARCH_PREFIX: "theocorpus-guest-search:",
  peekGuestSessionTag: () => "test-session",
}));

vi.mock("@/components/layout/AppShell", () => ({
  useAppContext: () => ({
    token: testState.token,
    userId: testState.userId,
    preferences: testState.preferences,
    setPreferences: appMocks.setPreferences,
    searchKey: testState.searchKey,
    searches: [{
      id: "11111111-1111-4111-8111-111111111111",
      query: "Restored query",
      filters: { collections: ["bible"] },
      result_count: 0,
      created_at: "2026-08-08T00:00:00Z",
    }],
    setActiveSearchId: appMocks.setActiveSearchId,
    setPendingSearch: appMocks.setPendingSearch,
    clearPendingSearch: appMocks.clearPendingSearch,
    refreshSearches: appMocks.refreshSearches,
    searchExperienceSlot: testState.slot,
  }),
}));

vi.mock("@/components/layout/guestGate", () => ({
  useGuestGate: () => guestGateMocks,
}));

vi.mock("@/lib/analytics", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/analytics")>(),
  trackCollectionToggled: analyticsMocks.collectionToggled,
  trackQuotaChanged: analyticsMocks.quotaChanged,
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getSearchResults: apiMocks.getSearchResults,
    streamGuestSearch: apiMocks.streamGuestSearch,
    streamSearch: apiMocks.streamSearch,
    updatePreferences: apiMocks.updatePreferences,
  };
});

vi.mock("./BottomBar", () => ({
  BottomBar: ({ isSearchActive, activeCollections, submittedCollections, quota, searchValue, onSearchChange, onSearch, onToggleCollection, onQuotaChange, onToggleVisible }: {
    isSearchActive: boolean;
    activeCollections: string[];
    submittedCollections: string[];
    quota: number;
    searchValue: string;
    onSearchChange: (value: string) => void;
    onSearch: () => void;
    onToggleCollection: (collection: string) => void;
    onQuotaChange: (quota: number) => void;
    onToggleVisible: (collection: string) => void;
  }) => (
    <div
      data-testid="bottom-bar"
      data-active={String(isSearchActive)}
      data-collections={activeCollections.join(",")}
      data-filter-collections={submittedCollections.join(",")}
      data-quota={String(quota)}
    >
      <input aria-label="Search passages" value={searchValue} onChange={(event) => onSearchChange(event.target.value)} />
      <button onClick={onSearch}>Search</button>
      <button onClick={() => onToggleCollection("catechism")}>Toggle Catechism source</button>
      <button onClick={() => onQuotaChange(5)}>Select five passages</button>
      <button onClick={() => onQuotaChange(10)}>Select ten passages</button>
      <button onClick={() => onToggleVisible("bible")}>Toggle Bible visibility</button>
    </div>
  ),
}));
vi.mock("./EmptyState", () => ({ EmptyState: () => <div>Empty search</div> }));
vi.mock("./SearchResults", () => ({
  SearchResults: ({ results, loading, isRestoring, visibleCollections, outcome, collectionOutcomes, submittedQuota, deliveryOutcome, reportedResultCount, historicalOutcomeUnknown }: {
    results: Array<{ content: string; explanation: string | null; source: { collection: string } }>;
    loading: boolean;
    isRestoring: boolean;
    visibleCollections: string[];
    outcome: string | null;
    collectionOutcomes: Record<string, string>;
    submittedQuota: number | null;
    deliveryOutcome: string | null;
    reportedResultCount: number | null;
    historicalOutcomeUnknown: boolean;
  }) => (
    <div data-testid="search-results" data-visible-collections={visibleCollections.join(",")}
      data-outcome={outcome ?? ""} data-collection-outcomes={JSON.stringify(collectionOutcomes)}
      data-submitted-quota={submittedQuota ?? ""} data-delivery-outcome={deliveryOutcome ?? ""}
      data-reported-count={reportedResultCount ?? ""} data-historical-outcome-unknown={historicalOutcomeUnknown}>
      {loading && isRestoring ? "Restoring" : "Restored results"}
      {results
        .filter((passage) => visibleCollections.includes(passage.source.collection))
        .map((passage) => (
          <div key={passage.content} data-explanation={passage.explanation ?? "streaming"}>
            {passage.content} — {passage.explanation}
          </div>
        ))}
    </div>
  ),
}));
vi.mock("./LoadingAnimation", () => ({
  LoadingAnimation: ({ isQueryDone, onFiltersReady, onReadyToShow, onFadeComplete }: {
    isQueryDone: boolean;
    onFiltersReady: () => void;
    onReadyToShow: () => void;
    onFadeComplete: () => void;
  }) => {
    animationMocks.onFiltersReady = onFiltersReady;
    return (
      <div data-testid="loading-animation" data-query-done={String(isQueryDone)}>
        <button onClick={onFiltersReady}>Animation filters ready</button>
        <button onClick={onReadyToShow}>Animation ready</button>
        <button onClick={onFadeComplete}>Animation faded</button>
      </div>
    );
  },
}));

const restored = (query: string) => ({
  search_id: "11111111-1111-4111-8111-111111111111",
  query,
  filters: { collections: ["bible"], translation: "WEB-C", quota: 5 },
  results: [],
  restore_status: "complete" as const,
  expected_result_count: 0,
});

const streamedPassage: ChunkResult = {
  chunk_id: "passage-1",
  content: "Grace perfects nature.",
  source: {
    collection: "bible",
    document_title: "Romans",
    author: null,
    reference: "Romans 5:20",
    document_id: "document-1",
    position: 1,
  },
  reranker_score: 0.9,
  explanation: null,
  context: null,
};

afterEach(() => {
  cleanup();
  if (testState.slot) disposeSearchExperienceSlot(testState.slot);
  testState.slot = null;
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
  vi.clearAllMocks();
  __resetClientCachesForTests();
  apiMocks.getSearchResults.mockReset();
  apiMocks.streamGuestSearch.mockReset();
  apiMocks.streamSearch.mockReset();
  apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
    callbacks.onDone("22222222-2222-4222-8222-222222222222", 1, "success", { bible: "results" }, true);
  });
  testState.params = "restore=11111111-1111-4111-8111-111111111111";
  testState.token = "token";
  testState.userId = "user-a";
  testState.searchKey = 0;
  testState.preferences = {
    default_collections: ["bible"],
    preferred_translation: "CPDV",
    default_quota: 4,
    last_standard_quota: 4,
    theme: "dark",
  };
  trialMocks.preferenceDraft = {
    preferred_translation: "CPDV",
    default_collections: ["bible", "catechism", "church-fathers", "summa", "councils", "encyclicals"],
    default_quota: 3,
    last_standard_quota: 3,
  };
  guestGateMocks.searchCount = 0;
  guestGateMocks.requestedSearchKey = null;
  animationMocks.onFiltersReady = null;
  sessionStorage.clear();
  Object.keys(localStorage).filter((k) => k.startsWith("theocorpus-guest-search:"))
    .forEach((k) => localStorage.removeItem(k));
});

describe("SearchPage restore lifecycle", () => {
  it("restores from results a History hover already fetched", async () => {
    apiMocks.getSearchResults.mockResolvedValue(restored("Prefetched search"));
    prefetchSavedSearchResults("token", "11111111-1111-4111-8111-111111111111", new AbortController().signal);
    await waitFor(() => expect(apiMocks.getSearchResults).toHaveBeenCalledTimes(1));
    await act(async () => { await Promise.resolve(); });

    render(<SearchPage />);

    expect(await screen.findByText("Prefetched search")).toBeTruthy();
    expect(apiMocks.getSearchResults).toHaveBeenCalledTimes(1);
  });

  it("restores degraded search and collection notices from saved metadata", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Partially degraded search"),
      filters: { collections: ["bible", "catechism"], translation: "CPDV", quota: 5 },
      results: [streamedPassage],
      expected_result_count: 1,
      outcome: "degraded_success",
      collection_outcomes: {
        bible: "results",
        catechism: "retrieval_failed",
      },
    });

    render(<SearchPage />);

    expect(await screen.findByText("Partially degraded search")).toBeTruthy();
    const results = screen.getByTestId("search-results");
    expect(results.dataset.outcome).toBe("degraded_success");
    expect(JSON.parse(results.dataset.collectionOutcomes ?? "{}")).toEqual({
      bible: "results",
      catechism: "retrieval_failed",
    });
    expect(apiMocks.updatePreferences).not.toHaveBeenCalled();
  });

  it.each([
    ["success", "results", [streamedPassage]],
    ["no_candidates", "no_candidates", []],
  ] as const)(
    "restores a saved %s terminal outcome",
    async (outcome, collectionOutcome, results) => {
      apiMocks.getSearchResults.mockResolvedValue({
        ...restored(`Saved ${outcome} search`),
        results: [...results],
        expected_result_count: results.length,
        outcome,
        collection_outcomes: { bible: collectionOutcome },
      });

      render(<SearchPage />);

      expect(await screen.findByText(`Saved ${outcome} search`)).toBeTruthy();
      const restoredResults = screen.getByTestId("search-results");
      expect(restoredResults.dataset.outcome).toBe(outcome);
      expect(JSON.parse(restoredResults.dataset.collectionOutcomes ?? "{}")).toEqual({
        bible: collectionOutcome,
      });
    },
  );

  it("restores a focused fallback without changing today's search preference", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Saved focused search"),
      filters: { collections: ["bible"], translation: "CPDV", quota: 10 },
      results: [streamedPassage],
      expected_result_count: 1,
      delivery_outcome: "minimum_floor",
    });

    render(<SearchPage />);

    expect(await screen.findByText("Saved focused search")).toBeTruthy();
    expect(screen.getByTestId("search-results").dataset.submittedQuota).toBe("10");
    expect(screen.getByTestId("search-results").dataset.deliveryOutcome).toBe("minimum_floor");
    expect(screen.getByTestId("bottom-bar").dataset.collections).toBe("bible");
    expect(apiMocks.updatePreferences).not.toHaveBeenCalled();
  });

  it("marks an older focused search as reason-unknown without changing the current draft", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Older focused search"),
      filters: { collections: ["bible"], translation: "CPDV", quota: 10 },
      results: [streamedPassage],
      expected_result_count: 1,
    });

    render(<SearchPage />);

    expect(await screen.findByText("Older focused search")).toBeTruthy();
    expect(screen.getByTestId("search-results").dataset.historicalOutcomeUnknown).toBe("true");
    expect(screen.getByTestId("search-results").dataset.reportedCount).toBe("1");
    expect(apiMocks.updatePreferences).not.toHaveBeenCalled();
  });

  it("records focused eligibility and selection without query text", () => {
    testState.params = "";
    testState.preferences = {
      default_collections: ["bible"],
      preferred_translation: "CPDV",
      default_quota: 5,
      last_standard_quota: 5,
      theme: "dark",
    };
    render(<SearchPage />);

    fireEvent.click(screen.getByText("Select ten passages"));

    expect(analyticsMocks.quotaChanged).toHaveBeenCalledWith({
      from: 5,
      to: 10,
      focusedEligible: true,
      focusedSelected: true,
    });
    expect(analyticsMocks.quotaChanged.mock.calls[0][0]).not.toHaveProperty("query");
  });

  it("restores the standard quota when a second collection is selected", () => {
    testState.params = "";
    testState.preferences = {
      default_collections: ["bible"],
      preferred_translation: "CPDV",
      default_quota: 10,
      last_standard_quota: 5,
      theme: "dark",
    };
    render(<SearchPage />);

    fireEvent.click(screen.getByText("Toggle Catechism source"));

    expect(screen.getByTestId("bottom-bar").dataset.quota).toBe("5");
    expect(analyticsMocks.collectionToggled).toHaveBeenCalledWith({
      collection: "catechism",
      enabled: true,
      focusedEligible: false,
      focusedSelected: false,
    });
  });

  it("restores a valid focused preference into a new authenticated search", () => {
    testState.params = "";
    testState.preferences = {
      default_collections: ["bible"],
      preferred_translation: "CPDV",
      default_quota: 10,
      last_standard_quota: 5,
      theme: "dark",
    };

    render(<SearchPage />);

    expect(screen.getByTestId("bottom-bar").dataset.quota).toBe("10");
  });

  it("lets a guest use the same quota workflow and saves the guest draft", async () => {
    testState.params = "";
    render(<SearchPage isGuest />);

    fireEvent.click(screen.getByText("Select five passages"));

    expect(screen.getByTestId("bottom-bar").dataset.quota).toBe("5");
    await waitFor(() => expect(trialMocks.savePreferenceDraft).toHaveBeenCalledWith(
      expect.objectContaining({ default_quota: 5, last_standard_quota: 5 }),
    ));
  });

  it("keeps immediate preference writes active after Strict Mode effect replay", async () => {
    testState.params = "";
    render(<StrictMode><SearchPage /></StrictMode>);
    apiMocks.updatePreferences.mockClear();

    fireEvent.click(screen.getByText("Toggle Catechism source"));

    await waitFor(() => expect(apiMocks.updatePreferences).toHaveBeenCalledOnce());
    expect(apiMocks.updatePreferences.mock.calls[0][1]).toEqual(expect.objectContaining({
      default_collections: ["bible", "catechism"],
      default_quota: 4,
      last_standard_quota: 4,
    }));
  });

  it("selects the persisted collection and shows its Passages after restoration", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("What is Christian hope?"),
      filters: { collections: ["summa"], translation: "WEB-C", quota: 4 },
      results: [{
        ...streamedPassage,
        chunk_id: "summa-passage",
        content: "Hope is a theological virtue.",
        source: {
          ...streamedPassage.source,
          collection: "summa",
          document_title: "Summa Theologica",
          reference: "II-II, q. 17",
        },
      }],
      expected_result_count: 1,
    });

    render(<SearchPage />);

    expect(await screen.findByText("What is Christian hope?")).toBeTruthy();
    expect(screen.getByTestId("bottom-bar").dataset.filterCollections).toBe("summa");
    expect(screen.getByTestId("bottom-bar").dataset.collections).toBe("bible");
    expect(screen.getByTestId("search-results").dataset.visibleCollections).toBe("summa");
    expect(apiMocks.updatePreferences).not.toHaveBeenCalled();
    expect(screen.getByText(/Hope is a theological virtue/)).toBeTruthy();
  });

  it("survives Strict Mode effect replay instead of remaining on the skeleton", async () => {
    apiMocks.getSearchResults.mockResolvedValue(restored("Strict restore"));

    render(<StrictMode><SearchPage /></StrictMode>);

    expect(await screen.findByText("Strict restore")).toBeTruthy();
    expect(screen.queryByText("Restoring")).toBeNull();
  });

  it("settles restore state when the restore parameter disappears", async () => {
    apiMocks.getSearchResults.mockImplementation((_token, _id, signal: AbortSignal) =>
      new Promise((_resolve, reject) => signal.addEventListener(
        "abort",
        () => reject(new DOMException("Aborted", "AbortError")),
        { once: true },
      )),
    );
    const view = render(<SearchPage />);
    expect(await screen.findByText("Restoring")).toBeTruthy();

    testState.params = "";
    view.rerender(<SearchPage />);

    expect(await screen.findByText("Empty search")).toBeTruthy();
    expect(screen.queryByText("Restoring")).toBeNull();
  });

  it("clears the prior search UI when a replacement restore fails", async () => {
    apiMocks.getSearchResults
      .mockResolvedValueOnce(restored("First restored query"))
      .mockRejectedValueOnce(new SearchRestoreHttpError(503, "Temporarily unavailable"));
    const view = render(<SearchPage />);
    expect(await screen.findByText("First restored query")).toBeTruthy();

    testState.params = "restore=22222222-2222-4222-8222-222222222222";
    view.rerender(<SearchPage />);

    expect(await screen.findByText("This saved search couldn’t be loaded")).toBeTruthy();
    expect(screen.queryByText("First restored query")).toBeNull();
    expect(screen.getByTestId("bottom-bar").dataset.active).toBe("false");
    expect(appMocks.setActiveSearchId).toHaveBeenLastCalledWith(null);
  });

  it("retries a temporary restore failure", async () => {
    apiMocks.getSearchResults
      .mockRejectedValueOnce(new SearchRestoreHttpError(504, "Timed out"))
      .mockResolvedValueOnce(restored("Recovered query"));
    render(<SearchPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Retry saved search" }));

    expect(await screen.findByText("Recovered query")).toBeTruthy();
    await waitFor(() => expect(apiMocks.getSearchResults).toHaveBeenCalledTimes(2));
  });

  it("rejects a malformed saved-search route without calling the API", async () => {
    testState.params = "restore=not-a-search-id";
    render(<SearchPage />);

    expect(await screen.findByText("Saved search not found")).toBeTruthy();
    expect(apiMocks.getSearchResults).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Retry saved search" })).toBeNull();
  });

  it("keeps available Passages usable when part of a saved search is unavailable", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Partially restored query"),
      results: [streamedPassage],
      restore_status: "results_unavailable",
      expected_result_count: 3,
    });
    render(<SearchPage />);

    expect(await screen.findByText(/Grace perfects nature/)).toBeTruthy();
    expect(screen.getByText(
      "This saved search originally had 3 Passages, but only 1 remain available.",
    )).toBeTruthy();
  });

  it("counts a removed Passage as present: no unavailable notice (2.4b)", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Restore with a removal"),
      results: [streamedPassage, {
        ...streamedPassage,
        chunk_id: "passage-2",
        content: "",
        status: "removed",
        tombstone: {
          entity: "passage", rule: "G", reason_code: "note-split-off",
          public_reason: "This card was a footnote to the document's text, not the text itself.",
          retired_at: "2026-12-01T00:00:00Z", title: "Pastores Gregis",
        },
      }],
      restore_status: "complete",
      expected_result_count: 2,
    });
    render(<SearchPage />);

    expect(await screen.findByText(/Grace perfects nature/)).toBeTruthy();
    // Both reach the results list (the card itself is covered in ChunkCard.corpus.test).
    expect(screen.getByTestId("search-results").querySelectorAll("[data-explanation]")).toHaveLength(2);
    expect(screen.queryByText(/remain available/)).toBeNull();
    expect(screen.queryByText("Saved results are no longer available")).toBeNull();
  });

  it("shows restore unavailable when no saved Passages remain", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Unavailable restored query"),
      results: [],
      restore_status: "results_unavailable",
      expected_result_count: 3,
    });
    render(<SearchPage />);

    expect(await screen.findByText("Saved results are no longer available")).toBeTruthy();
    expect(screen.queryByTestId("search-results")).toBeNull();
    expect(screen.queryByRole("button", { name: "Retry saved search" })).toBeNull();
  });

  it("preserves a completed restore across same-user access-token rotation", async () => {
    apiMocks.getSearchResults.mockResolvedValue(restored("Stable restored query"));
    const view = render(<SearchPage />);
    expect(await screen.findByText("Stable restored query")).toBeTruthy();

    testState.token = "refreshed-token";
    view.rerender(<SearchPage />);

    expect(screen.getByText("Stable restored query")).toBeTruthy();
    expect(screen.queryByText("Restoring")).toBeNull();
    expect(apiMocks.getSearchResults).toHaveBeenCalledTimes(1);
  });

  it("reauthorizes an in-flight restore after same-user access-token rotation", async () => {
    apiMocks.getSearchResults
      .mockImplementationOnce((_token, _id, signal: AbortSignal) =>
        new Promise((_resolve, reject) => signal.addEventListener(
          "abort",
          () => reject(new DOMException("Aborted", "AbortError")),
          { once: true },
        )),
      )
      .mockResolvedValueOnce(restored("Restored with rotated token"));
    const view = render(<SearchPage />);
    await waitFor(() => expect(apiMocks.getSearchResults).toHaveBeenCalledOnce());

    testState.token = "refreshed-token";
    view.rerender(<SearchPage />);

    expect(await screen.findByText("Restored with rotated token")).toBeTruthy();
    expect(apiMocks.getSearchResults.mock.calls.map((call) => call[0])).toEqual([
      "token",
      "refreshed-token",
    ]);
  });

  it("clears and reauthorizes a restore when the authenticated user changes", async () => {
    apiMocks.getSearchResults
      .mockResolvedValueOnce(restored("First user's query"))
      .mockResolvedValueOnce(restored("Second user's query"));
    const view = render(<SearchPage />);
    expect(await screen.findByText("First user's query")).toBeTruthy();

    testState.token = "different-user-token";
    testState.userId = "user-b";
    view.rerender(<SearchPage />);

    expect(await screen.findByText("Second user's query")).toBeTruthy();
    expect(screen.queryByText("First user's query")).toBeNull();
    expect(apiMocks.getSearchResults).toHaveBeenCalledTimes(2);
  });

  it("does not reuse a completed restore after logout", async () => {
    apiMocks.getSearchResults.mockResolvedValue(restored("Private restored query"));
    const view = render(<SearchPage />);
    expect(await screen.findByText("Private restored query")).toBeTruthy();

    testState.token = null;
    testState.userId = null;
    view.rerender(<SearchPage />);

    expect(screen.queryByText("Private restored query")).toBeNull();
    expect(screen.getByText("Empty search")).toBeTruthy();
  });

  it("does not restart the old restore while New Search navigation settles", async () => {
    apiMocks.getSearchResults.mockResolvedValue(restored("Restored query"));
    const view = render(<SearchPage />);
    expect(await screen.findByText("Restored query")).toBeTruthy();

    testState.searchKey += 1;
    view.rerender(<SearchPage />);

    await waitFor(() => {
      expect(appMocks.setPendingSearch.mock.calls.at(-1)?.[1]).toBe("New Search");
    });
    expect(apiMocks.getSearchResults).toHaveBeenCalledOnce();

    testState.params = "";
    view.rerender(<SearchPage />);
    expect(apiMocks.getSearchResults).toHaveBeenCalledOnce();
  });

});

describe("SearchPage animation-gated stream reveal", () => {
  it("ignores a filters-ready milestone from a replaced animation", async () => {
    testState.params = "";
    const streamCallbacks: SearchStreamCallbacks[] = [];
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks.push(callbacks);
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "first" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    const staleFiltersReady = animationMocks.onFiltersReady!;

    act(() => streamCallbacks[0].onError("First search failed", "server_error", "retrieval"));
    fireEvent.click(await screen.findByRole("button", { name: "Retry search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledTimes(2));
    expect(screen.getByTestId("bottom-bar").dataset.active).toBe("false");

    act(() => staleFiltersReady());
    expect(screen.getByTestId("bottom-bar").dataset.active).toBe("false");

    act(() => animationMocks.onFiltersReady!());
    expect(screen.getByTestId("bottom-bar").dataset.active).toBe("true");
  });

  it("clears the authenticated pending History entry when a search fails", async () => {
    testState.params = "";
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    const placeholderEntry = appMocks.setPendingSearch.mock.calls.find((call) => call[1] === "New Search");
    const submittedEntry = appMocks.setPendingSearch.mock.calls.find((call) => call[1] === "grace");
    expect(submittedEntry?.[0]).toBe(placeholderEntry?.[0]);
    appMocks.clearPendingSearch.mockClear();

    act(() => streamCallbacks.onError("Retrieval failed", "retrieval_failed", "retrieval"));

    expect(await screen.findByText("We couldn't complete this search")).toBeTruthy();
    expect(screen.queryByText("Retrieval failed")).toBeNull();
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
  });

  it("retries the frozen authenticated request with the current access token", async () => {
    testState.params = "";
    const streamCallbacks: SearchStreamCallbacks[] = [];
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks.push(callbacks);
    });
    const view = render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "original query" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    act(() => streamCallbacks[0].onError("Network unavailable", "network_error", "connection"));
    await screen.findByRole("button", { name: "Retry search" });

    testState.token = "rotated-token";
    view.rerender(<SearchPage />);
    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "changed draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Retry search" }));

    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledTimes(2));
    expect(apiMocks.streamSearch.mock.calls[1].slice(0, 4)).toEqual([
      "rotated-token",
      "original query",
      { collections: ["bible"], translation: "WEB-C" },
      4,
    ]);
  });

  it("aborts and clears the owning authenticated run when identity changes", async () => {
    testState.params = "";
    let streamSignal!: AbortSignal;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, _callbacks, signal) => {
      streamSignal = signal!;
    });
    const view = render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    appMocks.clearPendingSearch.mockClear();

    testState.token = "different-user-token";
    testState.userId = "user-b";
    view.rerender(<SearchPage />);

    expect(streamSignal.aborted).toBe(true);
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    expect(screen.queryByTestId("loading-animation")).toBeNull();
  });

  it("cancels the authenticated runtime before starting a saved-search restore", async () => {
    testState.params = "";
    let streamSignal!: AbortSignal;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, _callbacks, signal) => {
      streamSignal = signal!;
    });
    const view = render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    appMocks.clearPendingSearch.mockClear();

    apiMocks.getSearchResults.mockResolvedValue(restored("Restored after cancellation"));
    testState.params = "restore=11111111-1111-4111-8111-111111111111";
    view.rerender(<SearchPage />);

    expect(streamSignal.aborted).toBe(true);
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    expect(await screen.findByText("Restored after cancellation")).toBeTruthy();
  });

  it("clears a rate-limited authenticated run before presenting the modal", async () => {
    testState.params = "";
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    appMocks.clearPendingSearch.mockClear();

    act(() => streamCallbacks.onRateLimit(25, "per_minute"));

    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    expect(await screen.findByRole("dialog", { name: "Search Limit Reached" })).toBeTruthy();
  });

  it("keeps a replacement pending entry when stale callbacks clean up the older run", async () => {
    testState.params = "";
    const streamCallbacks: SearchStreamCallbacks[] = [];
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks.push(callbacks);
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "first" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    appMocks.clearPendingSearch.mockClear();

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "second" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledTimes(2));
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    const firstEntry = appMocks.setPendingSearch.mock.calls.find((call) => call[1] === "first");
    const secondEntry = appMocks.setPendingSearch.mock.calls.find((call) => call[1] === "second");
    expect(secondEntry?.[0]).not.toBe(firstEntry?.[0]);

    act(() => streamCallbacks[0].onError("stale failure"));
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    act(() => streamCallbacks[1].onError("current failure"));
    expect(appMocks.clearPendingSearch).toHaveBeenCalledTimes(2);
  });

  it("clears pending History before refreshing and activates the persisted search", async () => {
    testState.params = "";
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    appMocks.clearPendingSearch.mockClear();
    appMocks.refreshSearches.mockClear();
    appMocks.setActiveSearchId.mockClear();

    act(() => streamCallbacks.onDone("persisted-search", 0, "no_candidates", {}, true));

    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    expect(appMocks.refreshSearches).toHaveBeenCalledOnce();
    expect(appMocks.clearPendingSearch.mock.invocationCallOrder[0])
      .toBeLessThan(appMocks.refreshSearches.mock.invocationCallOrder[0]);
    await waitFor(() => expect(appMocks.setActiveSearchId).toHaveBeenCalledWith("persisted-search"));
  });

  it("names the saved live search in the URL without a router sync", async () => {
    // Next marks its own entries with __NA; a write that keeps it is one Next's
    // patched replaceState passes through without dispatching a router restore.
    window.history.replaceState({ __NA: true, tree: "search-tree" }, "", "/search?restore=11111111-1111-4111-8111-111111111111");
    apiMocks.getSearchResults.mockResolvedValue(restored("Older search"));
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage />);
    await screen.findByText("Older search");
    expect(window.location.search).toBe("?restore=11111111-1111-4111-8111-111111111111");

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(window.location.search).toBe("");
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());

    act(() => streamCallbacks.onDone("persisted-search", 0, "no_candidates", {}, true));
    expect(window.location.pathname + window.location.search).toBe("/search?restore=persisted-search");
    expect(window.history.state).toEqual({ __NA: true, tree: "search-tree" });
  });

  it("leaves the previous entry's search in its URL when New Search resets", async () => {
    testState.params = "";
    testState.slot = { current: null, token: null };
    window.history.replaceState(null, "", "/search");
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      callbacks.onDone("persisted-search", 0, "no_candidates", {}, true);
    });
    const view = render(<SearchPage />);
    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(window.location.search).toBe("?restore=persisted-search"));

    // AppShell.newSearch resets the runtime before the sidebar's push to bare
    // /search lands; that push makes the new entry, so this one must keep its id.
    act(() => resetSearchExperienceSlot(testState.slot!));
    testState.searchKey += 1;
    view.rerender(<SearchPage />);
    expect(window.location.search).toBe("?restore=persisted-search");
    expect(screen.getByText("Empty search")).toBeTruthy();
  });

  it("keeps a held restored search when the page is reached at bare /search", async () => {
    testState.slot = { current: null, token: null };
    window.history.replaceState(null, "", "/search?restore=11111111-1111-4111-8111-111111111111");
    apiMocks.getSearchResults.mockResolvedValue(restored("Restored query"));
    const first = render(<SearchPage />);
    await screen.findByText("Restored query");
    first.unmount();

    // The reader's fallback, a Bookmarks link and the not-found page all push bare /search.
    testState.params = "";
    window.history.replaceState(null, "", "/search");
    render(<SearchPage />);
    expect(await screen.findByText("Restored query")).toBeTruthy();
    expect(window.location.search).toBe("?restore=11111111-1111-4111-8111-111111111111");
    expect(apiMocks.getSearchResults).toHaveBeenCalledOnce();
  });

  it("keeps the reader's result filter when returning to a held search", async () => {
    testState.slot = { current: null, token: null };
    window.history.replaceState(null, "", "/search?restore=11111111-1111-4111-8111-111111111111");
    apiMocks.getSearchResults.mockResolvedValue(restored("Restored query"));
    const first = render(<SearchPage />);
    await screen.findByText("Restored query");
    expect(screen.getByTestId("search-results").getAttribute("data-visible-collections")).toBe("bible");
    fireEvent.click(screen.getByRole("button", { name: "Toggle Bible visibility" }));
    expect(screen.getByTestId("search-results").getAttribute("data-visible-collections")).toBe("");
    first.unmount();

    render(<SearchPage />);
    await screen.findByText("Restored query");
    expect(screen.getByTestId("search-results").getAttribute("data-visible-collections")).toBe("");
  });

  it("removes its unused New Search placeholder when the page is left idle", async () => {
    testState.params = "";
    testState.slot = { current: null, token: null };
    window.history.replaceState(null, "", "/search");
    const view = render(<SearchPage />);
    await waitFor(() => expect(appMocks.setPendingSearch).toHaveBeenCalledWith(expect.any(String), "New Search"));
    const placeholder = appMocks.setPendingSearch.mock.calls[0][0];

    view.unmount();
    expect(appMocks.clearPendingSearch).toHaveBeenCalledWith(placeholder);
  });

  it("leaves the URL bare for a search that was not saved", async () => {
    testState.params = "";
    window.history.replaceState(null, "", "/search");
    const replaceState = vi.spyOn(window.history, "replaceState");
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage />);
    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    act(() => streamCallbacks.onDone(null, 0, "no_candidates", {}, false));
    expect(replaceState).not.toHaveBeenCalled();
  });

  it("keeps a search, and its streaming explanations, across a trip to the reader", async () => {
    testState.params = "";
    testState.slot = { current: null, token: null };
    window.history.replaceState(null, "", "/search");
    let streamCallbacks!: SearchStreamCallbacks;
    let streamSignal!: AbortSignal;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks, signal) => {
      streamCallbacks = callbacks;
      streamSignal = signal!;
    });
    const first = render(<SearchPage />);
    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    act(() => {
      streamCallbacks.onChunk(streamedPassage);
      streamCallbacks.onDone("persisted-search", 1, "success", { bible: "results" }, true);
    });
    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    fireEvent.click(screen.getByRole("button", { name: "Animation faded" }));
    expect(window.location.search).toBe("?restore=persisted-search");

    // Opening the reader unmounts the page; the stream keeps going.
    first.unmount();
    await act(async () => { await Promise.resolve(); });
    expect(streamSignal.aborted).toBe(false);
    act(() => streamCallbacks.onExplanationDelta("passage-1", "Because grace heals."));

    // Back to Search: the URL names the search, and the held runtime shows it.
    testState.params = "restore=persisted-search";
    render(<SearchPage />);
    expect(await screen.findByText("Grace perfects nature. — Because grace heals.")).toBeTruthy();
    expect(screen.queryByTestId("loading-animation")).toBeNull();
    expect(apiMocks.getSearchResults).not.toHaveBeenCalled();
    expect(appMocks.setActiveSearchId).toHaveBeenLastCalledWith("persisted-search");
  });

  it("hides explanations a saved search never received instead of showing them as streaming", async () => {
    apiMocks.getSearchResults.mockResolvedValue({
      ...restored("Restored query"),
      results: [streamedPassage],
      expected_result_count: 1,
    });
    render(<SearchPage />);
    const card = await screen.findByText(/Grace perfects nature/);
    expect(card.getAttribute("data-explanation")).toBe("");
  });

  it("cancels the owning run and creates a fresh placeholder on New Search", async () => {
    testState.params = "";
    let streamSignal!: AbortSignal;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, _callbacks, signal) => {
      streamSignal = signal!;
    });
    const view = render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    const submittedEntry = appMocks.setPendingSearch.mock.calls.find((call) => call[1] === "grace");
    appMocks.clearPendingSearch.mockClear();

    testState.searchKey += 1;
    view.rerender(<SearchPage />);

    await waitFor(() => expect(streamSignal.aborted).toBe(true));
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
    const newestPlaceholder = appMocks.setPendingSearch.mock.calls.at(-1);
    expect(newestPlaceholder?.[1]).toBe("New Search");
    expect(newestPlaceholder?.[0]).not.toBe(submittedEntry?.[0]);
  });

  it("clears the owning pending entry when the page is disposed", async () => {
    testState.params = "";
    let streamSignal!: AbortSignal;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, _callbacks, signal) => {
      streamSignal = signal!;
    });
    const view = render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    appMocks.clearPendingSearch.mockClear();

    view.unmount();

    await waitFor(() => expect(streamSignal.aborted).toBe(true));
    expect(appMocks.clearPendingSearch).toHaveBeenCalledOnce();
  });

  it("does not let a disposed page clear the next page's pending History entry", async () => {
    testState.params = "";
    let pendingEntryId: string | null = null;
    appMocks.setPendingSearch.mockImplementation((entryId: string) => {
      pendingEntryId = entryId;
    });
    appMocks.clearPendingSearch.mockImplementation((expectedEntryId?: string) => {
      if (!expectedEntryId || pendingEntryId === expectedEntryId) pendingEntryId = null;
    });
    const firstPage = render(<SearchPage />);
    await waitFor(() => expect(appMocks.setPendingSearch).toHaveBeenCalledOnce());

    firstPage.unmount();
    render(<SearchPage />);
    await waitFor(() => expect(appMocks.setPendingSearch).toHaveBeenCalledTimes(2));
    const replacementEntryId = appMocks.setPendingSearch.mock.calls[1][0];

    await act(async () => { await Promise.resolve(); });

    expect(pendingEntryId).toBe(replacementEntryId);
    expect(appMocks.clearPendingSearch).toHaveBeenCalledWith(expect.any(String));
  });

  it("buffers fast authenticated completion until reveal and keeps the overlay through its fade", async () => {
    testState.params = "";
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
      callbacks.onChunk(streamedPassage);
      callbacks.onExplanationDelta(streamedPassage.chunk_id, "Before reveal.");
      callbacks.onDone("search-1", 1, "success", { bible: "results" }, true);
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    expect(screen.getByTestId("loading-animation").dataset.queryDone).toBe("true");
    expect(screen.queryByText(/Grace perfects nature/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    expect(await screen.findByText("Grace perfects nature. — Before reveal.")).toBeTruthy();
    expect(screen.getByTestId("loading-animation")).toBeTruthy();
    act(() => streamCallbacks.onExplanationDelta(streamedPassage.chunk_id, " After reveal."));
    expect(await screen.findByText("Grace perfects nature. — Before reveal. After reveal.")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Animation faded" }));
    expect(screen.queryByTestId("loading-animation")).toBeNull();
  });

  it("keeps unpersisted authenticated Passages usable with the History warning", async () => {
    testState.params = "";
    apiMocks.streamSearch.mockImplementation(async (_token, _query, _filters, _quota, callbacks) => {
      callbacks.onChunk(streamedPassage);
      callbacks.onDone(null, 1, "degraded", { bible: "results_degraded" }, false);
    });
    render(<SearchPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamSearch).toHaveBeenCalledOnce());
    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));

    expect(await screen.findByText(/Grace perfects nature/)).toBeTruthy();
    expect(screen.getByText("Results are available now, but search history could not be saved. They will not be restorable after you leave this page.")).toBeTruthy();
  });

  it("buffers guest results-ready output until reveal and keeps the overlay through its fade", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
      callbacks.onChunk(streamedPassage);
      callbacks.onExplanationDelta(streamedPassage.chunk_id, "Before reveal.");
      callbacks.onResultsReady?.(1);
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    expect(screen.getByTestId("loading-animation").dataset.queryDone).toBe("true");
    expect(screen.queryByText(/Grace perfects nature/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    expect(await screen.findByText("Grace perfects nature. — Before reveal.")).toBeTruthy();
    expect(screen.getByTestId("loading-animation")).toBeTruthy();
    expect(JSON.parse(sessionStorage.getItem("theocorpus-guest-current-results") ?? "null"))
      .toMatchObject({ query: "grace", passages: [{ explanation: "Before reveal." }] });

    act(() => streamCallbacks.onExplanationDelta(streamedPassage.chunk_id, " After reveal."));
    expect(await screen.findByText("Grace perfects nature. — Before reveal. After reveal.")).toBeTruthy();
    expect(JSON.parse(sessionStorage.getItem("theocorpus-guest-current-results") ?? "null"))
      .toMatchObject({ passages: [{ explanation: "Before reveal. After reveal." }] });

    fireEvent.click(screen.getByRole("button", { name: "Animation faded" }));
    expect(screen.queryByTestId("loading-animation")).toBeNull();
  });

  it("keeps revealed guest Passages when final completion fails", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
      callbacks.onChunk(streamedPassage);
      callbacks.onResultsReady?.(1);
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    expect(await screen.findByText(/Grace perfects nature/)).toBeTruthy();

    act(() => streamCallbacks.onError("Transfer finalization failed", "transfer_failed", "transfer"));

    expect(screen.getByText(/Grace perfects nature/)).toBeTruthy();
    expect(screen.queryByText("Passage retrieval failed")).toBeNull();
    expect(screen.queryByText("Transfer finalization failed")).toBeNull();
    expect(screen.getByText("Some passages may be missing. Try the search again if you need a complete set.")).toBeTruthy();
  });

  it("keeps revealed guest Passages visible under a late rate-limit modal", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
      callbacks.onChunk(streamedPassage);
      callbacks.onResultsReady?.(1);
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    act(() => streamCallbacks.onRateLimit(20, "per_minute"));

    expect(screen.getByText(/Grace perfects nature/)).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "One moment" })).toBeTruthy();
  });

  it("records one guest trial use at results readiness and not again at done", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    expect(apiMocks.streamGuestSearch.mock.calls[0].slice(0, 4)).toEqual([
      "guest-session-token-with-at-least-32-chars",
      "grace",
      {
        collections: ["bible", "catechism", "church-fathers", "summa", "councils", "papal"],
        translation: "WEB-C",
      },
      3,
    ]);

    act(() => streamCallbacks.onResultsReady?.(1));
    expect(guestGateMocks.recordCompletedSearch).toHaveBeenCalledOnce();
    act(() => streamCallbacks.onDone(null, 1, "success", { bible: "results" }, true));
    expect(guestGateMocks.recordCompletedSearch).toHaveBeenCalledOnce();
  });

  it("opens signup when the server reports an exhausted guest trial", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    act(() => streamCallbacks.onError("trial_exhausted", "rate_limit", "rate_limit"));

    expect(guestGateMocks.requestSignup).toHaveBeenCalledWith("limit");
    expect(screen.queryByTestId("loading-animation")).toBeNull();
    expect(screen.getByText("Empty search")).toBeTruthy();
  });

  it("rejects an exhausted guest trial before opening a stream", () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    guestGateMocks.searchCount = 3;
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    expect(apiMocks.streamGuestSearch).not.toHaveBeenCalled();
    expect(guestGateMocks.requestSignup).toHaveBeenCalledWith("limit");
  });

  it("keeps revealed guest results when a later submit reaches the local trial limit", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
      callbacks.onChunk(streamedPassage);
      callbacks.onResultsReady?.(1);
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    expect(await screen.findByText(/Grace perfects nature/)).toBeTruthy();

    guestGateMocks.searchCount = 3;
    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "another" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce();
    expect(guestGateMocks.requestSignup).toHaveBeenCalledWith("limit");
    expect(screen.getByText(/Grace perfects nature/)).toBeTruthy();
    expect(streamCallbacks).toBeTruthy();
  });

  it("ignores guest callbacks after a replacement search takes ownership", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    const callbacks: SearchStreamCallbacks[] = [];
    const signals: AbortSignal[] = [];
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, streamCallbacks, signal) => {
      callbacks.push(streamCallbacks);
      signals.push(signal!);
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "first" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "second" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledTimes(2));

    expect(signals[0].aborted).toBe(true);
    act(() => callbacks[0].onError("stale failure", "server_error", "retrieval"));
    expect(screen.queryByText("We couldn't complete this search")).toBeNull();
    act(() => callbacks[1].onError("current failure", "server_error", "retrieval"));
    expect(screen.getByText("We couldn't complete this search")).toBeTruthy();
    expect(screen.queryByText("current failure")).toBeNull();
  });

  it("retries the frozen guest request after a rate limit", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    const callbacks: SearchStreamCallbacks[] = [];
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, streamCallbacks) => {
      callbacks.push(streamCallbacks);
    });
    render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "original" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    act(() => callbacks[0].onRateLimit(5, "per_minute"));
    expect(await screen.findByRole("dialog", { name: "One moment" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry search" }));

    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledTimes(2));
    expect(apiMocks.streamGuestSearch.mock.calls[1][1]).toBe("original");
  });

  it("aborts the guest stream when the page is disposed", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let signal!: AbortSignal;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, _callbacks, streamSignal) => {
      signal = streamSignal!;
    });
    const view = render(<SearchPage isGuest />);

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    view.unmount();

    await waitFor(() => expect(signal.aborted).toBe(true));
  });

  it("restores, saves, and clears the compatible guest Reader snapshot", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    sessionStorage.setItem("theocorpus-guest-current-results", JSON.stringify({
      savedAt: Date.now(),
      query: "restored guest query",
      results: [streamedPassage],
      searchId: "guest-search",
      collections: ["bible", "catechism"],
      translation: "CPDV",
      quota: 3,
      visibleCollections: ["bible"],
      outcome: "success",
      collectionOutcomes: { bible: "results" },
    }));
    const view = render(<SearchPage isGuest />);

    expect(screen.getByText("restored guest query")).toBeTruthy();
    expect(screen.getByText(/Grace perfects nature/)).toBeTruthy();
    expect(screen.getByTestId("search-results").dataset.visibleCollections).toBe("bible");
    fireEvent.click(screen.getByRole("button", { name: "Toggle Bible visibility" }));
    expect(JSON.parse(sessionStorage.getItem("theocorpus-guest-current-results") ?? "null"))
      .toMatchObject({ visibleCollections: [] });

    testState.searchKey += 1;
    view.rerender(<SearchPage isGuest />);
    await waitFor(() => expect(sessionStorage.getItem("theocorpus-guest-current-results")).toBeNull());
    expect(screen.getByText("Empty search")).toBeTruthy();
  });

  it("keeps each shown guest search in this browser and opens an earlier one without searching", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    let streamCallbacks!: SearchStreamCallbacks;
    apiMocks.streamGuestSearch.mockImplementation(async (_session, _query, _filters, _quota, callbacks) => {
      streamCallbacks = callbacks;
      callbacks.onChunk(streamedPassage);
      callbacks.onResultsReady?.(1, 2);
    });
    const view = render(<SearchPage isGuest />);
    expect(screen.getByText("3 of 3 trial searches left")).toBeTruthy();

    fireEvent.change(screen.getByRole("textbox", { name: "Search passages" }), { target: { value: "grace" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce());
    // The API's count of the session's searches reaches the shell.
    expect(guestGateMocks.recordCompletedSearch).toHaveBeenCalledWith(2);
    fireEvent.click(screen.getByRole("button", { name: "Animation ready" }));
    // Reading results is not interrupted by the count.
    expect(screen.queryByText(/trial searches left/)).toBeNull();
    const keptKeys = () => Object.keys(localStorage).filter((k) => k.startsWith("theocorpus-guest-search:"));
    // Kept as soon as its results are shown; completing it updates the same entry.
    expect(keptKeys()).toHaveLength(1);
    act(() => streamCallbacks.onDone(null, 1, "success", { bible: "results" }, true));

    expect(keptKeys()).toHaveLength(1);
    const kept = JSON.parse(localStorage.getItem(keptKeys()[0])!);
    expect(kept).toMatchObject({ query: "grace", outcome: "success", session: "test-session" });

    localStorage.setItem("theocorpus-guest-search:guest-earlier", JSON.stringify({
      session: "test-session",
      key: "guest-earlier",
      startedAt: Date.now() - 60_000,
      savedAt: Date.now() - 50_000,
      query: "an earlier guest search",
      passages: [{ ...streamedPassage, explanation: null }],
      searchId: null,
      collections: ["bible"],
      translation: "WEB-C",
      quota: 3,
      visibleCollections: ["bible"],
      outcome: "success",
      collectionOutcomes: { bible: "results" },
      deliveryOutcome: null,
    }));
    guestGateMocks.requestedSearchKey = "guest-earlier";
    view.rerender(<SearchPage isGuest />);

    expect(await screen.findByText("an earlier guest search")).toBeTruthy();
    expect(guestGateMocks.clearRequestedSearch).toHaveBeenCalled();
    expect(apiMocks.streamGuestSearch).toHaveBeenCalledOnce();
    expect(JSON.parse(sessionStorage.getItem("theocorpus-guest-current-results") ?? "null"))
      .toMatchObject({ key: "guest-earlier", query: "an earlier guest search" });
  });

  it("restores a guest focused fallback reason from browser session storage", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    sessionStorage.setItem("theocorpus-guest-current-results", JSON.stringify({
      savedAt: Date.now(),
      query: "guest focused search",
      results: [streamedPassage],
      searchId: null,
      collections: ["bible"],
      translation: "CPDV",
      quota: 10,
      visibleCollections: ["bible"],
      outcome: "success",
      collectionOutcomes: { bible: "results" },
      deliveryOutcome: "minimum_floor",
    }));

    render(<SearchPage isGuest />);

    expect(screen.getByText("guest focused search")).toBeTruthy();
    expect(screen.getByTestId("search-results").dataset.submittedQuota).toBe("10");
    expect(screen.getByTestId("search-results").dataset.deliveryOutcome).toBe("minimum_floor");
  });

  it("hydrates the guest page on the server's defaults, then shows the saved choice and search (#287)", async () => {
    testState.params = "";
    testState.token = null;
    testState.userId = null;
    // The server cannot see browser storage: it renders the defaults and no search.
    const serverHtml = renderToString(<SearchPage isGuest />);
    expect(serverHtml).toContain("Empty search");

    trialMocks.preferenceDraft = {
      preferred_translation: "CPDV",
      default_collections: ["catechism"],
      default_quota: 3,
      last_standard_quota: 3,
    };
    sessionStorage.setItem("theocorpus-guest-current-results", JSON.stringify({
      savedAt: Date.now(),
      query: "restored guest query",
      results: [streamedPassage],
      searchId: "guest-search",
      collections: ["bible"],
      translation: "CPDV",
      quota: 3,
      visibleCollections: ["bible"],
      outcome: "success",
      collectionOutcomes: { bible: "results" },
    }));
    const container = document.createElement("div");
    container.innerHTML = serverHtml;
    document.body.appendChild(container);
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const recoverableErrors: unknown[] = [];

    const root = await act(async () => hydrateRoot(container, <SearchPage isGuest />, {
      onRecoverableError: (error) => { recoverableErrors.push(error); },
    }));

    try {
      expect(recoverableErrors).toEqual([]);
      expect(consoleError).not.toHaveBeenCalled();
      expect(screen.getByTestId("bottom-bar").dataset.collections).toBe("catechism");
      expect(screen.getByText("restored guest query")).toBeTruthy();
      expect(screen.getByText(/Grace perfects nature/)).toBeTruthy();
    } finally {
      consoleError.mockRestore();
      act(() => root.unmount());
      container.remove();
    }
  });
});
