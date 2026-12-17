import { afterEach, describe, expect, it, vi } from "vitest";

import { observeSearchAnalytics } from "./analytics";
import type { ActiveSearchSnapshot, SearchExperienceSnapshot, SearchRequest } from "./types";

const capture = vi.hoisted(() => vi.fn());
vi.mock("@/lib/analytics", () => ({ capture }));

afterEach(() => vi.clearAllMocks());

const REQUEST: SearchRequest = {
  query: "Why does God allow suffering?",
  collections: ["summa", "catechism"],
  translation: "rsvce",
  quota: 4,
};

function fakeExperience(initial: SearchExperienceSnapshot) {
  let snapshot = initial;
  const listeners = new Set<() => void>();
  return {
    read: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    emit(next: SearchExperienceSnapshot) {
      snapshot = next;
      listeners.forEach((listener) => listener());
    },
  };
}

const idle = (runId = 0): SearchExperienceSnapshot => ({ status: "idle", runId, canRetry: false });

function active(runId: number, overrides: Partial<ActiveSearchSnapshot> = {}): SearchExperienceSnapshot {
  return {
    status: "active-search",
    runId,
    audience: "guest",
    request: REQUEST,
    transport: { status: "preparing" },
    presentation: { status: "animating", filtersReady: false, resultsReady: false },
    passages: [],
    saveWarning: null,
    canRetry: false,
    ...overrides,
  };
}

const complete = {
  status: "complete", searchId: null, resultCount: 8, outcome: "success",
  collectionOutcomes: {}, persisted: true, deliveryOutcome: null,
} as const;

function events() {
  return capture.mock.calls.map(([name]) => name);
}

describe("search funnel events", () => {
  it("sends started, completed and revealed once each for a submitted search", () => {
    let clock = 1_000;
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "guest", guestSearchNumber: () => 2, now: () => clock });

    experience.emit(active(1));
    experience.emit(active(1, { transport: { status: "searching", phase: "searching" } }));
    clock = 9_000;
    experience.emit(active(1, { transport: complete }));
    experience.emit(active(1, { transport: complete }));
    clock = 12_000;
    const revealed = active(1, {
      transport: complete,
      presentation: { status: "revealed", filtersReady: true },
      passages: new Array(8).fill({}) as never,
    });
    experience.emit(revealed);
    experience.emit(revealed);

    expect(events()).toEqual(["search_started", "search_completed", "search_results_revealed"]);
    expect(capture).toHaveBeenNthCalledWith(1, "search_started", {
      audience: "guest", quota: 4, focused: false, collection_count: 2,
      collections: ["summa", "catechism"], narrowed: false, guest_search_number: 2,
    });
    expect(capture).toHaveBeenNthCalledWith(2, "search_completed", expect.objectContaining({
      outcome: "success", result_count: 8, wait_ms: 8_000, guest_search_number: 2,
    }));
    expect(capture).toHaveBeenNthCalledWith(3, "search_results_revealed", expect.objectContaining({
      result_count: 8, wait_ms: 11_000,
    }));
    // The query text is never handed to analytics.
    expect(JSON.stringify(capture.mock.calls)).not.toContain("suffering");
  });

  it("does not count a search the runtime already held, or a restored one", () => {
    const experience = fakeExperience(active(3, { transport: complete, presentation: { status: "revealed", filtersReady: true } }));
    observeSearchAnalytics(experience, { audience: "signed_in" });
    experience.emit(active(3, { transport: complete, presentation: { status: "revealed", filtersReady: true } }));
    experience.emit({ status: "restoring", runId: 4, searchId: "s", canRetry: false });
    // A guest's reloaded results arrive complete under a new run.
    experience.emit(active(5, { transport: complete, presentation: { status: "revealed", filtersReady: true } }));
    expect(capture).not.toHaveBeenCalled();
  });

  it("sends a failure once, with its code reduced to a known type", () => {
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "signed_in" });
    experience.emit(active(1));
    const failure: SearchExperienceSnapshot = {
      status: "failure", runId: 1, request: REQUEST, restoreId: null, canRetry: true,
      failure: { kind: "search", message: "Upstream said: private detail", code: "weird_code", stage: null, collectionOutcomes: {}, rateLimit: null },
    };
    experience.emit(failure);
    experience.emit(failure);
    expect(events()).toEqual(["search_started", "search_failed"]);
    expect(capture).toHaveBeenLastCalledWith("search_failed", { audience: "signed_in", error_type: "other", after_results: false, guest_search_number: undefined });
  });

  it("reports a guest completion failure after results as a failure after results", () => {
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "guest", guestSearchNumber: () => 1 });
    experience.emit(active(1));
    const failed = active(1, {
      transport: {
        status: "ranked-ready", resultCount: 3,
        completionFailure: { message: "x", code: "network_error", stage: null, collectionOutcomes: {}, rateLimit: null },
      },
    });
    experience.emit(failed);
    experience.emit(failed);
    expect(events()).toEqual(["search_started", "search_failed"]);
    expect(capture).toHaveBeenLastCalledWith("search_failed", expect.objectContaining({ error_type: "network_error", after_results: true }));
  });

  it("counts each new submitted run", () => {
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "guest", guestSearchNumber: () => 1 });
    experience.emit(active(1));
    experience.emit(active(2));
    expect(events()).toEqual(["search_started", "search_started"]);
  });
  it("reveals before the stream is done, as a guest's results_ready allows", () => {
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "guest", guestSearchNumber: () => 1 });
    experience.emit(active(1));
    const ranked = { status: "ranked-ready", resultCount: 3, completionFailure: null } as const;
    experience.emit(active(1, {
      transport: ranked,
      presentation: { status: "revealed", filtersReady: true },
      passages: new Array(3).fill({}) as never,
    }));
    experience.emit(active(1, {
      transport: { ...complete, resultCount: 3 },
      presentation: { status: "revealed", filtersReady: true },
      passages: new Array(3).fill({}) as never,
    }));
    expect(events()).toEqual(["search_started", "search_results_revealed", "search_completed"]);
  });

  it("counts the reveal once, when the fade starts showing passages", () => {
    let clock = 0;
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "guest", now: () => clock });
    experience.emit(active(1));
    clock = 4_000;
    const shown = { passages: new Array(2).fill({}) as never, transport: { ...complete, resultCount: 2 } };
    experience.emit(active(1, { ...shown, presentation: { status: "fading", filtersReady: true } }));
    clock = 5_500;
    experience.emit(active(1, { ...shown, presentation: { status: "revealed", filtersReady: true } }));
    expect(events()).toEqual(["search_started", "search_completed", "search_results_revealed"]);
    expect(capture).toHaveBeenLastCalledWith("search_results_revealed", expect.objectContaining({ wait_ms: 4_000 }));
  });

  it("does not report a reveal when no passages are shown", () => {
    const experience = fakeExperience(idle());
    observeSearchAnalytics(experience, { audience: "guest" });
    experience.emit(active(1));
    experience.emit(active(1, {
      transport: { ...complete, resultCount: 0, outcome: "no_candidates" },
      presentation: { status: "revealed", filtersReady: true },
    }));
    expect(events()).toEqual(["search_started", "search_completed"]);
  });

  it("ends a search the server refused for the used-up trial with one failure", () => {
    const experience = fakeExperience(idle());
    const observer = observeSearchAnalytics(experience, { audience: "guest", guestSearchNumber: () => 3 });
    experience.emit(active(1, { transport: { status: "searching", phase: "searching" } }));
    observer.trialExhausted();
    experience.emit(idle(2));
    observer.trialExhausted();
    expect(events()).toEqual(["search_started", "search_failed"]);
    expect(capture).toHaveBeenLastCalledWith("search_failed", {
      audience: "guest", error_type: "trial_exhausted", after_results: false, guest_search_number: 3,
    });
  });

  it("does not fail a search still streaming explanations when a later submit is blocked locally", () => {
    const experience = fakeExperience(idle());
    const observer = observeSearchAnalytics(experience, { audience: "guest", guestSearchNumber: () => 3 });
    experience.emit(active(1));
    const ranked = active(1, {
      transport: { status: "ranked-ready", resultCount: 3, completionFailure: null },
      presentation: { status: "revealed", filtersReady: true },
      passages: new Array(3).fill({}) as never,
    });
    experience.emit(ranked);
    observer.trialExhausted();
    experience.emit(active(1, {
      transport: { ...complete, resultCount: 3 },
      presentation: { status: "revealed", filtersReady: true },
      passages: new Array(3).fill({}) as never,
    }));
    expect(events()).toEqual(["search_started", "search_results_revealed", "search_completed"]);
  });

  it("does not report a failure when the trial is already used up before a search starts", () => {
    const experience = fakeExperience(idle());
    const observer = observeSearchAnalytics(experience, { audience: "guest" });
    experience.emit(active(1));
    experience.emit(active(1, { transport: complete }));
    observer.trialExhausted();
    expect(events()).toEqual(["search_started", "search_completed"]);
  });
});
