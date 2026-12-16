import { capture, type AnalyticsAudience } from "@/lib/analytics";
import type { SearchExperience, SearchExperienceSnapshot, SearchRequest } from "./types";

/**
 * Turns the runtime's snapshots into the search funnel's events, once per run:
 * `search_started` when a submitted search begins, `search_completed` or
 * `search_failed` when it ends, and `search_results_revealed` when its passages are
 * shown. It watches snapshots rather than commands, so a restored search (History,
 * `?restore=`, a guest's reloaded results) or a page returning to a held run is never
 * counted as a new search: only a run first seen while preparing or searching is.
 */
export interface SearchAnalyticsOptions {
  readonly audience: AnalyticsAudience;
  /** For guests, the trial search this would be (1 for the first). */
  readonly guestSearchNumber?: () => number | null;
  readonly now?: () => number;
}

interface TrackedRun {
  readonly startedAt: number;
  readonly guestSearchNumber: number | undefined;
  readonly request: SearchRequest;
  ended: boolean;
  revealed: boolean;
}

const ERROR_TYPES = new Set(["rate_limit", "auth_error", "network_error", "server_error"]);

function errorType(code: string | null) {
  return (code && ERROR_TYPES.has(code) ? code : "other") as "rate_limit" | "auth_error" | "network_error" | "server_error" | "other";
}

function requestFacts(request: SearchRequest) {
  return {
    quota: request.quota as 3 | 4 | 5 | 10,
    focused: request.quota === 10,
    collection_count: request.collections.length,
  };
}

export function observeSearchAnalytics(
  experience: Pick<SearchExperience, "read" | "subscribe">,
  options: SearchAnalyticsOptions,
): () => void {
  const now = options.now ?? Date.now;
  const runs = new Map<number, TrackedRun | null>();
  const audience = options.audience;
  // Whatever the runtime holds when we start watching was begun before: not counted.
  runs.set(experience.read().runId, null);

  const observe = (snapshot: SearchExperienceSnapshot) => {
    if (snapshot.status === "active-search") {
      let run = runs.get(snapshot.runId);
      if (run === undefined) {
        const fresh = snapshot.transport.status === "preparing" || snapshot.transport.status === "searching";
        run = fresh
          ? {
              startedAt: now(),
              guestSearchNumber: audience === "guest" ? options.guestSearchNumber?.() ?? undefined : undefined,
              request: snapshot.request,
              ended: false,
              revealed: false,
            }
          : null;
        runs.set(snapshot.runId, run);
        if (run) {
          capture("search_started", {
            audience,
            ...requestFacts(run.request),
            collections: run.request.collections,
            narrowed: Object.keys(run.request.scopes ?? {}).length > 0,
            guest_search_number: run.guestSearchNumber,
          });
        }
      }
      if (!run) return;
      const transport = snapshot.transport;
      if (!run.ended && transport.status === "complete") {
        run.ended = true;
        capture("search_completed", {
          audience,
          ...requestFacts(run.request),
          outcome: transport.outcome,
          result_count: transport.resultCount,
          wait_ms: now() - run.startedAt,
          guest_search_number: run.guestSearchNumber,
        });
      } else if (!run.ended && transport.status === "ranked-ready" && transport.completionFailure) {
        run.ended = true;
        capture("search_failed", {
          audience,
          error_type: errorType(transport.completionFailure.code),
          after_results: true,
          guest_search_number: run.guestSearchNumber,
        });
      }
      if (!run.revealed && snapshot.presentation.status === "revealed") {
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
    if (snapshot.status === "failure" && snapshot.failure.kind === "search") {
      const run = runs.get(snapshot.runId);
      if (!run || run.ended) return;
      run.ended = true;
      capture("search_failed", {
        audience,
        error_type: errorType(snapshot.failure.code),
        after_results: false,
        guest_search_number: run.guestSearchNumber,
      });
    }
  };

  return experience.subscribe(() => {
    try {
      observe(experience.read());
    } catch {
      // Analytics must never break a search.
    }
  });
}
