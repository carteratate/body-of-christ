// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import {
  clearGuestSession,
  getGuestSearchCount,
  GUEST_SEARCH_LIMIT,
  guestSearchesLeftLabel,
  markGuestSearchCompleted,
  markGuestSearchesExhausted,
  peekGuestSessionTag,
} from "@/lib/trial";
import { createSearchExperience } from "./runtime";
import type { GuestContinuitySnapshot, SearchTransportCallbacks } from "./types";
import {
  findGuestSearch,
  guestSearchDocumentIds,
  guestSearchSummaries,
  readGuestSearch,
  readGuestSearches,
  saveGuestSearch,
} from "./useSearchPageExperience";

const DAY = 24 * 60 * 60 * 1000;
const TOKEN = "guest-session-token-with-at-least-32-chars";
const PREFIX = "theocorpus-guest-search:";
const CURRENT = "theocorpus-guest-current-results";

function search(
  key: string,
  documentId: string,
  { startedAt = Date.now(), complete = true }: { startedAt?: number; complete?: boolean } = {},
): GuestContinuitySnapshot {
  return {
    key,
    startedAt,
    savedAt: startedAt,
    request: { query: `query ${key}`, collections: ["bible"], translation: "WEB-C", quota: 3 },
    searchId: null,
    passages: [{
      chunk_id: `chunk-${key}`,
      content: "text",
      reranker_score: 1,
      explanation: null,
      source: { collection: "bible", document_title: "Romans", author: "Paul", document_id: documentId },
    } as never],
    outcome: complete ? "success" : null,
    collectionOutcomes: complete ? { bible: "results" } : {},
    visibleCollections: ["bible"],
  };
}

const keptKeys = () => Object.keys(localStorage).filter((name) => name.startsWith(PREFIX)).sort();

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  localStorage.setItem("tc_guest_session", TOKEN);
});
afterEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

describe("guest search count", () => {
  it("allows three trial searches and counts what is left", () => {
    expect(GUEST_SEARCH_LIMIT).toBe(3);
    expect(guestSearchesLeftLabel(0)).toBe("3 of 3 trial searches left");
    markGuestSearchCompleted();
    markGuestSearchCompleted();
    expect(guestSearchesLeftLabel(getGuestSearchCount())).toBe("1 of 3 trial searches left");
    markGuestSearchCompleted();
    markGuestSearchCompleted();
    expect(getGuestSearchCount()).toBe(3);
    expect(guestSearchesLeftLabel(3)).toBe("No trial searches left");
  });

  it("takes the API's count of searches, which includes one this tab left before its results", () => {
    expect(markGuestSearchCompleted(2)).toBe(2);
    // The first search finishes after the second and reports a smaller count: the
    // count neither falls nor adds one on top of the API's.
    expect(markGuestSearchCompleted(1)).toBe(2);
    // Without the API's count, this browser adds the search itself.
    expect(markGuestSearchCompleted()).toBe(3);
  });

  it("is set to the limit only when the API says the session is spent", () => {
    markGuestSearchCompleted();
    expect(markGuestSearchesExhausted()).toBe(3);
    expect(getGuestSearchCount()).toBe(3);
  });
});

describe("guest searches kept in this browser", () => {
  it("names the session by a tag, not its token", () => {
    const tag = peekGuestSessionTag();
    expect(tag).toMatch(/^[0-9a-f]{16}$/);
    expect(tag).not.toContain(TOKEN);
    localStorage.setItem("tc_guest_session", `${TOKEN}-other`);
    expect(peekGuestSessionTag()).not.toBe(tag);
    localStorage.removeItem("tc_guest_session");
    expect(peekGuestSessionTag()).toBeNull();
  });

  it("keeps each completed search under its own key and lists their documents", () => {
    saveGuestSearch(search("a", "doc-a", { startedAt: Date.now() - 2000 }));
    saveGuestSearch(search("b", "doc-b", { startedAt: Date.now() - 1000 }));
    const renamed = search("a", "doc-a", { startedAt: Date.now() - 2000 });
    saveGuestSearch({ ...renamed, request: { ...renamed.request, query: "renamed" } });

    expect(keptKeys()).toEqual([`${PREFIX}a`, `${PREFIX}b`]);
    expect(guestSearchSummaries().map((s) => [s.key, s.query])).toEqual([["a", "renamed"], ["b", "query b"]]);
    expect([...guestSearchDocumentIds()].sort()).toEqual(["doc-a", "doc-b"]);
    expect(JSON.parse(sessionStorage.getItem(CURRENT)!)).toMatchObject({ key: "a", session: peekGuestSessionTag() });
  });

  it("does not let two tabs' saves drop each other's searches", () => {
    // Tab 1 and tab 2 save at once: neither rewrites a shared list.
    saveGuestSearch(search("tab-1", "doc-1"));
    sessionStorage.clear();
    saveGuestSearch(search("tab-2", "doc-2"));
    expect(guestSearchSummaries().map((s) => s.key).sort()).toEqual(["tab-1", "tab-2"]);
  });

  it("lists a search once its results are shown, and its completion updates the same entry", () => {
    saveGuestSearch(search("running", "doc-running", { complete: false }));
    expect(keptKeys()).toEqual([`${PREFIX}running`]);
    expect(readGuestSearch()?.continuity.key).toBe("running");
    // The API already opens its documents, so the Library does too.
    expect(guestSearchDocumentIds().has("doc-running")).toBe(true);

    saveGuestSearch(search("running", "doc-running"));
    expect(keptKeys()).toEqual([`${PREFIX}running`]);
    expect(findGuestSearch("running")?.outcome).toBe("success");
  });

  it("drops expired searches when read, the tab's copy included, and the oldest past five", () => {
    localStorage.setItem(`${PREFIX}old`, JSON.stringify({
      session: peekGuestSessionTag(), key: "old", startedAt: Date.now() - 31 * DAY, savedAt: Date.now(),
      query: "old", passages: search("old", "doc-old").passages, searchId: null, collections: ["bible"],
      translation: "WEB-C", quota: 3, visibleCollections: ["bible"], outcome: "success", collectionOutcomes: {},
    }));
    expect(readGuestSearches()).toEqual([]);
    expect(keptKeys()).toEqual([]);

    // Reopened just before day 30: the tab's two-hour copy does not outlive the cutoff.
    sessionStorage.setItem(CURRENT, JSON.stringify({
      session: peekGuestSessionTag(), key: "late", startedAt: Date.now() - 31 * DAY, savedAt: Date.now(),
      query: "late", passages: search("late", "doc-late").passages, searchId: null, collections: ["bible"],
      translation: "WEB-C", quota: 3, visibleCollections: ["bible"], outcome: "success", collectionOutcomes: {},
    }));
    expect(readGuestSearch()).toBeNull();
    expect(guestSearchDocumentIds().has("doc-late")).toBe(false);

    for (const key of ["1", "2", "3", "4", "5", "6"]) {
      saveGuestSearch(search(key, `doc-${key}`, { startedAt: Date.now() - 10_000 + Number(key) }));
    }
    expect(guestSearchSummaries().map((s) => s.key)).toEqual(["2", "3", "4", "5", "6"]);
  });

  it("shows and writes nothing for another guest session, or after the session is claimed", () => {
    saveGuestSearch(search("mine", "doc-mine"));
    localStorage.setItem("tc_guest_session", `${TOKEN}-replaced`);
    expect(readGuestSearches()).toEqual([]);
    expect(readGuestSearch()).toBeNull();
    // The other session's copies are discarded, not kept for later.
    expect(keptKeys()).toEqual([]);
    expect(sessionStorage.getItem(CURRENT)).toBeNull();

    localStorage.setItem("tc_guest_session", TOKEN);
    saveGuestSearch(search("claimed", "doc-claimed"));
    clearGuestSession();
    expect(keptKeys()).toEqual([]);
    // A tab still showing the claimed search saves again (a filter change): nothing returns.
    saveGuestSearch(search("claimed", "doc-claimed"));
    expect(keptKeys()).toEqual([]);
    expect(sessionStorage.getItem(CURRENT)).toBeNull();
    expect(guestSearchDocumentIds().size).toBe(0);
  });

  it("writes a search only under the guest session that ran it", () => {
    const ranBy = peekGuestSessionTag()!;
    // The tab outlived a claim, and a new guest token has appeared since.
    localStorage.setItem("tc_guest_session", `${TOKEN}-new`);
    saveGuestSearch({ ...search("old-run", "doc-old"), session: ranBy });
    expect(keptKeys()).toEqual([]);
    expect(sessionStorage.getItem(CURRENT)).toBeNull();

    saveGuestSearch({ ...search("new-run", "doc-new"), session: peekGuestSessionTag()! });
    expect(keptKeys()).toEqual([`${PREFIX}new-run`]);
  });

  it("includes a complete search saved before the list existed, and finds it by its derived key", () => {
    const savedAt = Date.now();
    sessionStorage.setItem(CURRENT, JSON.stringify({
      savedAt, query: "legacy", passages: search("x", "doc-legacy").passages, searchId: null,
      collections: ["bible"], translation: "WEB-C", quota: 3, visibleCollections: ["bible"],
      outcome: "success", collectionOutcomes: {},
    }));
    expect(guestSearchSummaries()).toEqual([{ key: `guest-${savedAt}`, query: "legacy", startedAt: savedAt }]);
    const found = findGuestSearch(`guest-${savedAt}`);
    // An explanation that never arrived shows as absent, not as still streaming.
    expect(found?.passages[0].explanation).toBe("");
    expect(findGuestSearch("missing")).toBeNull();
  });

  function guestRuntime() {
    const runs: SearchTransportCallbacks[] = [];
    const runtime = createSearchExperience({
      audience: { kind: "guest", async search(_request, callbacks) { runs.push(callbacks); } },
      guestContinuity: {
        session: () => peekGuestSessionTag(),
        find: findGuestSearch,
        save: saveGuestSearch,
        clear: () => sessionStorage.removeItem(CURRENT),
      },
    });
    /** Submit a search and show its results, its explanations still arriving. */
    const showResults = (query: string, ids: string[]) => {
      runtime.send({
        type: "submit",
        request: { query, collections: ["bible"], translation: "WEB-C", quota: 3 },
      });
      const runId = runtime.read().runId;
      const run = runs[runs.length - 1];
      for (const id of ids) {
        run.onPassage({
          chunk_id: id, content: "text", reranker_score: 1, explanation: null,
          source: { collection: "bible", document_title: "John", author: "John", document_id: `doc-${id}` },
        } as never);
      }
      run.onPassagesReady(ids.length);
      runtime.send({ type: "animation", runId, milestone: "ready-to-reveal" });
      return run;
    };
    return { runtime, showResults };
  }

  it("keeps a search left for a new one while its explanations were still arriving", () => {
    const { runtime, showResults } = guestRuntime();
    const first = showResults("first", ["f1"]);
    first.onExplanationDelta("f1", "Partial");
    showResults("second", ["s1"]);

    expect(runtime.read()).toMatchObject({ request: { query: "second" } });
    const summaries = guestSearchSummaries();
    expect(summaries.map((s) => s.query)).toEqual(["first", "second"]);
    expect(findGuestSearch(summaries[0].key)!.passages.map((p) => p.explanation)).toEqual(["Partial"]);
    expect([...guestSearchDocumentIds()].sort()).toEqual(["doc-f1", "doc-s1"]);
  });

  it("keeps one entry per search when it completes after its results were shown", () => {
    const { showResults } = guestRuntime();
    const run = showResults("only", ["o1"]);
    run.onExplanationDelta("o1", "Done");
    run.onDone(null, 1, "success", { bible: "results" }, true);
    expect(keptKeys()).toHaveLength(1);
    expect(guestSearchSummaries().map((s) => s.query)).toEqual(["only"]);
    expect(findGuestSearch(guestSearchSummaries()[0].key)?.outcome).toBe("success");
  });

  it("keeps a search left for an earlier one while its explanations were still arriving", () => {
    saveGuestSearch(search("earlier", "doc-earlier", { startedAt: Date.now() - 60_000 }));
    const runs: SearchTransportCallbacks[] = [];
    const runtime = createSearchExperience({
      audience: { kind: "guest", async search(_request, callbacks) { runs.push(callbacks); } },
      guestContinuity: {
        session: () => peekGuestSessionTag(),
        find: findGuestSearch,
        save: saveGuestSearch,
        clear: () => sessionStorage.removeItem(CURRENT),
      },
    });
    runtime.send({
      type: "submit",
      request: { query: "streaming", collections: ["bible"], translation: "WEB-C", quota: 3 },
    });
    const runId = runtime.read().runId;
    for (const id of ["a", "b"]) {
      runs[0].onPassage({
        chunk_id: `live-${id}`, content: "text", reranker_score: 1, explanation: null,
        source: { collection: "bible", document_title: "John", author: "John", document_id: `doc-live-${id}` },
      } as never);
    }
    runs[0].onPassagesReady(2);
    runtime.send({ type: "animation", runId, milestone: "ready-to-reveal" });
    runs[0].onExplanationDelta("live-a", "Half an explanation");
    // Kept from the moment its results were shown.
    expect(guestSearchSummaries().map((s) => s.query)).toEqual(["query earlier", "streaming"]);

    runtime.send({ type: "open-guest-search", key: "earlier" });

    expect(runtime.read()).toMatchObject({ status: "active-search", request: { query: "query earlier" } });
    const summaries = guestSearchSummaries();
    expect(summaries.map((s) => s.query)).toEqual(["query earlier", "streaming"]);
    const left = findGuestSearch(summaries[1].key)!;
    expect(left.passages.map((p) => p.explanation)).toEqual(["Half an explanation", ""]);
    // Its documents still open in the guest Library.
    expect([...guestSearchDocumentIds()].sort()).toEqual(["doc-earlier", "doc-live-a", "doc-live-b"]);
    // And it reopens in turn.
    runtime.send({ type: "open-guest-search", key: summaries[1].key });
    expect(runtime.read()).toMatchObject({ request: { query: "streaming" } });
  });
});
