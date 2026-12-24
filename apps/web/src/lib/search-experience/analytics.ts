import { capture, type AnalyticsAudience } from "@/lib/analytics";
import type { SearchExperience, SearchExperienceSnapshot, SearchRequest } from "./types";

/**
 * Turns the runtime's snapshots into the search funnel's events, once per run:
 * `search_started` when a submitted search begins, `search_completed` or
 * `search_failed` when its stream ends, and `search_results_revealed` when passages
 * are shown. A guest's passages can be shown before the stream ends (`results_ready`
 * comes before `done`), so the reveal is the first-use milestone, not completion.
 *
 * It watches snapshots rather than commands, so a restored search (History,
 * `?restore=`, a guest's reloaded results) or a page returning to a held run is never
 * counted as a new search: only a run first seen while preparing or searching is.
 * Only the current run's derived facts are kept, never its request.
 */
export interface SearchAnalyticsOptions {
  readonly audience: AnalyticsAudience;
  /** For guests, the trial search this would be (1 for the first). */
  readonly guestSearchNumber?: () => number | null;
  readonly now?: () => number;
}

export interface SearchAnalyticsObserver {
  /** A guest search may have been refused for the used-up trial; see the method. */
  readonly trialExhausted: () => void;
  readonly stop: () => void;
}

interface CurrentRun {
  readonly runId: number;
  readonly startedAt: number;
  readonly guestSearchNumber: number | undefined;
  readonly quota: 3 | 4 | 5 | 10;
  readonly focused: boolean;
  readonly collectionCount: number;
  ended: boolean;
  revealed: boolean;
}

type ErrorType = "rate_limit" | "auth_error" | "network_error" | "server_error" | "other";
const ERROR_TYPES = new Set(["rate_limit", "auth_error", "network_error", "server_error"]);

function errorType(code: string | null): ErrorType {
  return (code && ERROR_TYPES.has(code) ? code : "other") as ErrorType;
}

export function observeSearchAnalytics(
  experience: Pick<SearchExperience, "read" | "subscribe">,
  options: SearchAnalyticsOptions,
): SearchAnalyticsObserver {
  const now = options.now ?? Date.now;
  const audience = options.audience;
  // Run IDs only grow. Whatever the runtime holds when we start watching was begun
  // before: not counted.
  let highestSeen = experience.read().runId;
  let current: CurrentRun | null = null;

  const start = (runId: number, request: SearchRequest): CurrentRun => {
    const run: CurrentRun = {
      runId,
      startedAt: now(),
      guestSearchNumber: audience === "guest" ? options.guestSearchNumber?.() ?? undefined : undefined,
      quota: request.quota as CurrentRun["quota"],
      focused: request.quota === 10,
      collectionCount: request.collections.length,
      ended: false,
      revealed: false,
    };
    capture("search_started", {
      audience,
      quota: run.quota,
      focused: run.focused,
      collection_count: run.collectionCount,
      collections: request.collections,
      narrowed: Object.keys(request.scopes ?? {}).length > 0,
      guest_search_number: run.guestSearchNumber,
    });
    return run;
  };

  const fail = (run: CurrentRun, type: ErrorType | "trial_exhausted", afterResults: boolean) => {
    run.ended = true;
    capture("search_failed", {
      audience,
      error_type: type,
      after_results: afterResults,
      guest_search_number: run.guestSearchNumber,
    });
  };

  const observe = (snapshot: SearchExperienceSnapshot) => {
    if (snapshot.runId > highestSeen) {
      highestSeen = snapshot.runId;
      current = snapshot.status === "active-search"
        && (snapshot.transport.status === "preparing" || snapshot.transport.status === "searching")
        ? start(snapshot.runId, snapshot.request)
        : null;
    }
    const run = current;
    if (!run || run.runId !== snapshot.runId) return;

    if (snapshot.status === "active-search") {
      const transport = snapshot.transport;
      if (!run.ended && transport.status === "complete") {
        run.ended = true;
        capture("search_completed", {
          audience,
          quota: run.quota,
          focused: run.focused,
          collection_count: run.collectionCount,
          outcome: transport.outcome,
          result_count: transport.resultCount,
          wait_ms: now() - run.startedAt,
          guest_search_number: run.guestSearchNumber,
        });
      } else if (!run.ended && transport.status === "ranked-ready" && transport.completionFailure) {
        fail(run, errorType(transport.completionFailure.code), true);
      }
      // At the first presentation of passages: they are on screen and clickable from
      // the start of the fade. An empty search reveals nothing.
      if (!run.revealed && snapshot.presentation.status !== "animating" && snapshot.passages.length > 0) {
        run.revealed = true;
        capture("search_results_revealed", {
          audience,
          result_count: snapshot.passages.length,
          wait_ms: now() - run.startedAt,
          guest_search_number: run.guestSearchNumber,
        });
      }
      return;
    }
    if (snapshot.status === "failure" && snapshot.failure.kind === "search" && !run.ended) {
      fail(run, errorType(snapshot.failure.code), false);
    }
  };

  const stop = experience.subscribe(() => {
    try {
      observe(experience.read());
    } catch {
      // Analytics must never break a search.
    }
  });

  return {
    trialExhausted() {
      try {
        // Only the server's rejection: it arrives while the run is still preparing or
        // searching. A submit the browser blocks itself comes after the last permitted
        // search has its results, and that search is not a failure.
        const run = current;
        const snapshot = experience.read();
        const awaitingServer = snapshot.status === "active-search"
          && (snapshot.transport.status === "preparing" || snapshot.transport.status === "searching");
        if (run && !run.ended && run.runId === snapshot.runId && awaitingServer) fail(run, "trial_exhausted", false);
      } catch {
        // Analytics must never break a search.
      }
    },
    stop,
  };
}
