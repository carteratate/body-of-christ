import type { AttachedContext, CollectionOutcome } from "@/lib/search-stream";
import { classifySearchErrorCode } from "./failure";
import type {
  ActiveSearchSnapshot,
  GuestContinuitySnapshot,
  Passage,
  SearchExperience,
  SearchExperienceCommand,
  SearchExperiencePorts,
  SearchExperienceSnapshot,
  SearchCompletionFailure,
  SearchFailure,
  SearchRequest,
  SearchTransportCallbacks,
  SavedSearchResult,
} from "./types";

interface ActiveRun {
  readonly id: number;
  readonly controller: AbortController;
  readonly request: SearchRequest | null;
  readonly restoreId: string | null;
  readonly pendingEntryId: string | null;
  bufferedPassages: Passage[];
  bufferedExplanations: Record<string, string>;
  terminal: boolean;
  revealed: boolean;
  guestCompletionRecorded: boolean;
  pendingCleared: boolean;
}

const EMPTY_OUTCOMES = Object.freeze({}) as Readonly<Record<string, CollectionOutcome>>;

function deepFreeze<T>(value: T): T {
  if (typeof value !== "object" || value === null) return value;
  Object.values(value).forEach((nested) => deepFreeze(nested));
  return Object.isFrozen(value) ? value : Object.freeze(value);
}

/** A unique id for a guest search, so two tabs never name theirs alike. */
function randomId(): string {
  try {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  } catch {}
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`;
}

function freezeRequest(request: SearchRequest): SearchRequest {
  return Object.freeze({
    query: request.query.trim(),
    collections: Object.freeze([...request.collections]),
    translation: request.translation,
    quota: request.quota,
    ...(request.scopes ? { scopes: deepFreeze(structuredClone(request.scopes)) } : {}),
  });
}

function freezePassage(passage: Passage): Passage {
  const context: AttachedContext | null = passage.context
    ? {
        relation: passage.context.relation,
        parts: passage.context.parts.map((part) => Object.freeze({ ...part })),
      }
    : null;
  if (context) {
    Object.freeze(context.parts);
    Object.freeze(context);
  }
  return Object.freeze({
    ...passage,
    source: {
      ...passage.source,
      facts: passage.source.facts == null
        ? passage.source.facts
        : structuredClone(passage.source.facts),
    },
    context,
  });
}

function freezeOutcomes(
  outcomes: Record<string, CollectionOutcome>,
): Readonly<Record<string, CollectionOutcome>> {
  return Object.freeze({ ...outcomes });
}

function validatePorts(ports: SearchExperiencePorts): void {
  const unchecked = ports as SearchExperiencePorts & {
    readonly credentials?: unknown;
    readonly savedSearch?: unknown;
    readonly pendingHistory?: unknown;
    readonly ids?: unknown;
    readonly guestAccess?: unknown;
    readonly guestContinuity?: unknown;
    readonly time?: unknown;
  };
  if (ports.audience.kind === "authenticated") {
    if (!unchecked.credentials) {
      throw new Error("Authenticated search experience requires a credential port.");
    }
    if (unchecked.guestAccess || unchecked.guestContinuity || unchecked.time) {
      throw new Error("Authenticated search experience cannot use guest capabilities.");
    }
    return;
  }
  if (unchecked.credentials || unchecked.savedSearch || unchecked.pendingHistory || unchecked.ids) {
    throw new Error("Guest search experience cannot use authenticated capabilities.");
  }
}

function isValidRequest(request: SearchRequest): boolean {
  return request.query.trim().length > 0
    && request.collections.length > 0
    && request.translation.length > 0
    && Number.isInteger(request.quota)
    && request.quota > 0;
}

export function createSearchExperience(ports: SearchExperiencePorts): SearchExperience {
  validatePorts(ports);

  const listeners = new Set<() => void>();
  let generation = 0;
  let userId: string | null = null;
  let disposed = false;
  let run: ActiveRun | null = null;
  let preparedPendingEntryId: string | null = null;
  let guestVisibleCollections: readonly string[] = Object.freeze([]);
  let snapshot: SearchExperienceSnapshot = deepFreeze({
    status: "idle",
    runId: generation,
    canRetry: false,
  });

  // Which guest search the snapshot shows, so each save updates its own entry.
  let guestSearch: {
    readonly key: string;
    readonly startedAt: number;
    readonly session?: string;
  } | null = null;

  /** A revealed snapshot of a guest search kept in this browser, or null if unusable. */
  const guestSnapshot = (
    continuity: GuestContinuitySnapshot,
    runId: number,
  ): ActiveSearchSnapshot | null => {
    if (!isValidRequest(continuity.request)) return null;
    const request = freezeRequest(continuity.request);
    const passages = Object.freeze(continuity.passages.map(freezePassage));
    const transport = continuity.outcome === null
      ? {
          status: "ranked-ready" as const,
          resultCount: passages.length,
          completionFailure: null,
        }
      : {
          status: "complete" as const,
          searchId: continuity.searchId,
          resultCount: passages.length,
          outcome: continuity.outcome,
          collectionOutcomes: freezeOutcomes({ ...continuity.collectionOutcomes }),
          persisted: true,
          deliveryOutcome: continuity.deliveryOutcome ?? null,
        };
    guestVisibleCollections = Object.freeze([
      ...(continuity.visibleCollections ?? continuity.request.collections),
    ]);
    const startedAt = continuity.startedAt ?? continuity.savedAt;
    guestSearch = {
      key: continuity.key ?? `guest-${startedAt}`,
      startedAt,
      ...(continuity.session ? { session: continuity.session } : {}),
    };
    return {
      status: "active-search",
      runId,
      audience: "guest",
      request,
      transport,
      presentation: { status: "revealed", filtersReady: true },
      passages,
      saveWarning: null,
      canRetry: false,
    };
  };

  if (ports.audience.kind === "guest" && ports.guestContinuity?.restore) {
    try {
      const continuity = ports.guestContinuity.restore();
      const restored = continuity ? guestSnapshot(continuity, generation) : null;
      if (restored) snapshot = deepFreeze(restored);
    } catch {
      // Invalid or unavailable same-tab continuity starts as a fresh search page.
    }
  }

  const emit = (next: SearchExperienceSnapshot) => {
    snapshot = deepFreeze(next);
    listeners.forEach((listener) => listener());
  };

  const bestEffort = (effect: () => void | Promise<void>) => {
    try {
      void Promise.resolve(effect()).catch(() => undefined);
    } catch {
      // Secondary adapters must never change the lifecycle outcome.
    }
  };

  const isCurrent = (runId: number) => run?.id === runId && generation === runId;

  const clearPending = (ownedRun: ActiveRun) => {
    if (ownedRun.pendingCleared || !ownedRun.pendingEntryId || !ports.pendingHistory) return;
    ownedRun.pendingCleared = true;
    bestEffort(() => ports.pendingHistory!.clear(ownedRun.pendingEntryId!));
  };

  const clearPreparedPending = () => {
    if (!preparedPendingEntryId || !ports.pendingHistory) return;
    const entryId = preparedPendingEntryId;
    preparedPendingEntryId = null;
    bestEffort(() => ports.pendingHistory!.clear(entryId));
  };

  const allocatePendingEntry = () => {
    try {
      return ports.ids?.pendingEntry() ?? `search-${generation + 1}`;
    } catch {
      return `search-${generation + 1}`;
    }
  };

  const preparePending = () => {
    if (ports.audience.kind !== "authenticated" || !ports.pendingHistory
      || preparedPendingEntryId || run) return;
    const entryId = allocatePendingEntry();
    preparedPendingEntryId = entryId;
    bestEffort(() => ports.pendingHistory!.begin(entryId, "New Search"));
  };

  const abortCurrent = () => {
    if (!run) return;
    const ownedRun = run;
    run = null;
    ownedRun.controller.abort();
    clearPending(ownedRun);
  };

  const nextRun = (
    request: SearchRequest | null,
    restoreId: string | null,
    pendingEntryId: string | null,
  ): ActiveRun => {
    abortCurrent();
    generation += 1;
    const next: ActiveRun = {
      id: generation,
      controller: new AbortController(),
      request,
      restoreId,
      pendingEntryId,
      bufferedPassages: [],
      bufferedExplanations: {},
      terminal: false,
      revealed: false,
      guestCompletionRecorded: false,
      pendingCleared: false,
    };
    run = next;
    return next;
  };

  const activeSnapshot = (runId: number): ActiveSearchSnapshot => {
    if (!isCurrent(runId) || snapshot.status !== "active-search") {
      throw new Error("Search adapter emitted an event outside its active run.");
    }
    return snapshot;
  };

  const exposeBufferedPassages = (ownedRun: ActiveRun): readonly Passage[] =>
    Object.freeze(ownedRun.bufferedPassages.map((passage) => freezePassage({
      ...passage,
      explanation: ownedRun.bufferedExplanations[passage.chunk_id] ?? passage.explanation,
    })));

  /** The guest search on screen, as browser storage keeps it. */
  const guestContinuityOf = (current: ActiveSearchSnapshot): GuestContinuitySnapshot => {
    const complete = current.transport.status === "complete" ? current.transport : null;
    const savedAt = ports.time?.now() ?? Date.now();
    return Object.freeze({
      ...(guestSearch ?? { key: `guest-${savedAt}`, startedAt: savedAt }),
      savedAt,
      request: current.request,
      searchId: complete?.searchId ?? null,
      passages: current.passages,
      outcome: complete?.outcome ?? null,
      collectionOutcomes: complete?.collectionOutcomes ?? EMPTY_OUTCOMES,
      deliveryOutcome: complete?.deliveryOutcome ?? null,
      visibleCollections: guestVisibleCollections,
    });
  };

  const saveGuestContinuity = (current: ActiveSearchSnapshot) => {
    if (ports.audience.kind !== "guest" || !ports.guestContinuity
      || current.presentation.status === "animating") return;
    bestEffort(() => ports.guestContinuity!.save(guestContinuityOf(current)));
  };

  const recordGuestCompletion = (
    ownedRun: ActiveRun,
    resultCount: number,
    trialSearchesUsed?: number,
  ) => {
    if (ports.audience.kind !== "guest" || ownedRun.guestCompletionRecorded) return;
    ownedRun.guestCompletionRecorded = true;
    if (ports.guestAccess) {
      bestEffort(() => (trialSearchesUsed === undefined
        ? ports.guestAccess!.recordCompletedSearch(resultCount)
        : ports.guestAccess!.recordCompletedSearch(resultCount, trialSearchesUsed)));
    }
  };

  const failSearch = (
    ownedRun: ActiveRun,
    failure: SearchFailure,
    retryable = true,
  ) => {
    if (!isCurrent(ownedRun.id)) return;
    ownedRun.terminal = true;
    clearPending(ownedRun);
    const request = ownedRun.request;
    emit({
      status: "failure",
      runId: ownedRun.id,
      request,
      restoreId: ownedRun.restoreId,
      failure,
      canRetry: retryable,
    });
    if (request && ports.analytics) {
      bestEffort(() => ports.analytics!.searchFailed({
        audience: ports.audience.kind,
        request,
        code: failure.code,
      }));
    }
  };

  const preserveGuestCompletionFailure = (
    ownedRun: ActiveRun,
    current: ActiveSearchSnapshot,
    failure: SearchCompletionFailure,
  ): boolean => {
    if (ports.audience.kind !== "guest" || current.transport.status !== "ranked-ready") {
      return false;
    }
    ownedRun.terminal = true;
    clearPending(ownedRun);
    const next: ActiveSearchSnapshot = {
      ...current,
      transport: { ...current.transport, completionFailure: failure },
    };
    emit(next);
    if (ports.analytics && ownedRun.request) {
      bestEffort(() => ports.analytics!.searchFailed({
        audience: "guest",
        request: ownedRun.request!,
        code: failure.code,
      }));
    }
    saveGuestContinuity(next);
    return true;
  };

  const transportCallbacks = (ownedRun: ActiveRun): SearchTransportCallbacks => ({
    onStatus(phase) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      if (ownedRun.terminal) throw new Error("Status cannot arrive after a terminal search event.");
      if (current.transport.status !== "preparing" && current.transport.status !== "searching") {
        throw new Error("Status cannot arrive after ranked results are ready.");
      }
      if (current.transport.status === "searching"
        && current.transport.phase === "ranking"
        && phase === "searching") {
        throw new Error("Search status cannot move backward from ranking to searching.");
      }
      emit({ ...current, transport: { status: "searching", phase } });
    },
    onPassage(passage) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      if (ownedRun.terminal) throw new Error("Passages cannot arrive after a terminal search event.");
      if (current.transport.status === "ranked-ready") {
        throw new Error("Passages cannot arrive after ranked results are ready.");
      }
      ownedRun.bufferedPassages.push(freezePassage({ ...passage, explanation: null }));
    },
    onPassagesReady(resultCount, trialSearchesUsed) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      if (ports.audience.kind !== "guest") {
        throw new Error("Only the guest adapter may emit results-ready.");
      }
      if (ownedRun.terminal) throw new Error("Results-ready cannot arrive after completion.");
      if (current.transport.status === "ranked-ready") {
        throw new Error("A guest search cannot become results-ready twice.");
      }
      emit({
        ...current,
        transport: { status: "ranked-ready", resultCount, completionFailure: null },
        presentation: current.presentation.status === "animating"
          ? { ...current.presentation, resultsReady: true }
          : current.presentation,
      });
      recordGuestCompletion(ownedRun, resultCount, trialSearchesUsed);
    },
    onExplanationDelta(passageId, delta) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      ownedRun.bufferedExplanations[passageId] = (ownedRun.bufferedExplanations[passageId] ?? "") + delta;
      if (!ownedRun.revealed) return;
      const passages = Object.freeze(current.passages.map((passage) =>
        passage.chunk_id === passageId
          ? freezePassage({ ...passage, explanation: (passage.explanation ?? "") + delta })
          : passage
      ));
      const next = { ...current, passages };
      emit(next);
      saveGuestContinuity(next);
    },
    onDone(searchId, resultCount, outcome, collectionOutcomes, persisted, deliveryOutcome) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      if (ownedRun.terminal) throw new Error("A search run cannot complete twice.");
      ownedRun.terminal = true;
      clearPending(ownedRun);
      const transport = {
        status: "complete" as const,
        searchId,
        resultCount,
        outcome,
        collectionOutcomes: freezeOutcomes(collectionOutcomes),
        persisted,
        deliveryOutcome: deliveryOutcome ?? null,
      };
      const next: ActiveSearchSnapshot = {
        ...current,
        transport,
        presentation: current.presentation.status === "animating"
          ? { ...current.presentation, resultsReady: true }
          : current.presentation,
        saveWarning: ports.audience.kind === "authenticated" && !persisted
          ? "Results are available now, but search history could not be saved. They will not be restorable after you leave this page."
          : null,
      };
      emit(next);
      if (ports.audience.kind === "authenticated" && searchId && ports.pendingHistory) {
        bestEffort(() => ports.pendingHistory!.refresh());
      }
      recordGuestCompletion(ownedRun, resultCount);
      const completedRequest = ownedRun.request;
      if (ports.analytics && completedRequest) {
        bestEffort(() => ports.analytics!.searchCompleted({
          audience: ports.audience.kind,
          request: completedRequest,
          resultCount,
          outcome,
        }));
      }
      saveGuestContinuity(next);
    },
    onError(message, code, stage, collectionOutcomes) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      if (ownedRun.terminal) throw new Error("An error cannot follow a terminal search event.");
      if (ports.audience.kind === "guest" && message === "trial_exhausted") {
        ownedRun.terminal = true;
        if (ports.guestAccess) bestEffort(() => ports.guestAccess!.requestSignup("limit"));
        resetToIdle();
        return;
      }
      const failure = {
        kind: "search",
        message,
        code: code ?? classifySearchErrorCode(message),
        stage: stage ?? null,
        collectionOutcomes: freezeOutcomes(collectionOutcomes ?? {}),
        rateLimit: null,
      } as const;
      if (preserveGuestCompletionFailure(ownedRun, current, failure)) return;
      failSearch(ownedRun, failure);
    },
    onRateLimit(retryAfter, type) {
      if (!isCurrent(ownedRun.id)) return;
      const current = activeSnapshot(ownedRun.id);
      if (ownedRun.terminal) throw new Error("A rate limit cannot follow a terminal search event.");
      const failure = {
        kind: "search",
        message: type === "daily"
          ? "You have reached today’s search limit."
          : "Too many searches were submitted in a short period.",
        code: "rate_limit",
        stage: "rate_limit",
        collectionOutcomes: EMPTY_OUTCOMES,
        rateLimit: Object.freeze({
          type,
          retryAfter: type === "daily" ? null : (retryAfter ?? 60),
          open: true,
        }),
      } as const;
      if (preserveGuestCompletionFailure(ownedRun, current, failure)) return;
      failSearch(ownedRun, failure);
    },
  });

  /**
   * Once a completed run's stream has ended, an explanation that never arrived
   * (the server skipped or failed it, or the connection dropped after done)
   * never will. Show it as absent: null means "still streaming", and a held
   * runtime would otherwise keep that skeleton on screen indefinitely.
   */
  const settleExplanations = (ownedRun: ActiveRun) => {
    if (!isCurrent(ownedRun.id) || !ownedRun.terminal) return;
    for (const passage of ownedRun.bufferedPassages) {
      ownedRun.bufferedExplanations[passage.chunk_id] ??= "";
    }
    if (!ownedRun.revealed || snapshot.status !== "active-search") return;
    const current = snapshot;
    if (!current.passages.some((passage) => passage.explanation === null)) return;
    const next: ActiveSearchSnapshot = {
      ...current,
      passages: Object.freeze(current.passages.map((passage) =>
        passage.explanation === null ? freezePassage({ ...passage, explanation: "" }) : passage)),
    };
    emit(next);
    saveGuestContinuity(next);
  };

  const resetToIdle = () => {
    abortCurrent();
    clearPreparedPending();
    generation += 1;
    emit({ status: "idle", runId: generation, canRetry: false });
  };

  const emitPreparingSearch = (ownedRun: ActiveRun, request: SearchRequest) => {
    emit({
      status: "active-search",
      runId: ownedRun.id,
      audience: ports.audience.kind,
      request,
      transport: { status: "preparing" },
      presentation: { status: "animating", filtersReady: false, resultsReady: false },
      passages: Object.freeze([]),
      saveWarning: null,
      canRetry: false,
    });
  };

  const startSearch = (requestInput: SearchRequest) => {
    if (!isValidRequest(requestInput)) return;
    const request = freezeRequest(requestInput);
    if (ports.audience.kind === "guest" && ports.guestAccess) {
      let canSearch: boolean;
      try {
        canSearch = ports.guestAccess.canSearch();
      } catch (error: unknown) {
        const ownedRun = nextRun(request, null, null);
        emitPreparingSearch(ownedRun, request);
        const message = error instanceof Error ? error.message : "Guest access could not be checked.";
        failSearch(ownedRun, {
          kind: "search",
          message,
          code: classifySearchErrorCode(message),
          stage: "guest_access",
          collectionOutcomes: EMPTY_OUTCOMES,
          rateLimit: null,
        });
        return;
      }
      if (!canSearch) {
        bestEffort(() => ports.guestAccess!.requestSignup("limit"));
        return;
      }
    }

    const pendingEntryId = ports.pendingHistory
      ? preparedPendingEntryId ?? allocatePendingEntry()
      : null;
    preparedPendingEntryId = null;
    const ownedRun = nextRun(request, null, pendingEntryId);
    if (ports.audience.kind === "guest" && ports.guestContinuity) {
      guestVisibleCollections = Object.freeze([...request.collections]);
      let startedAt: number;
      try {
        startedAt = ports.time?.now() ?? Date.now();
      } catch {
        startedAt = Date.now();
      }
      let session: string | null = null;
      try {
        session = ports.guestContinuity.session?.() ?? null;
      } catch {}
      guestSearch = {
        key: `guest-${randomId()}`,
        startedAt,
        // Saves of this search go only to the guest session that ran it.
        ...(session ? { session } : {}),
      };
      bestEffort(() => ports.guestContinuity!.clear());
    }
    if (pendingEntryId && ports.pendingHistory) {
      bestEffort(() => ports.pendingHistory!.begin(pendingEntryId, request.query));
    }
    emitPreparingSearch(ownedRun, request);

    const callbacks = transportCallbacks(ownedRun);
    const audience = ports.audience;
    const rejectSearch = (error: unknown) => {
      settleExplanations(ownedRun);
      if (!isCurrent(ownedRun.id) || ownedRun.controller.signal.aborted || ownedRun.terminal) return;
      const message = error instanceof Error ? error.message : "Search failed";
      callbacks.onError(message, classifySearchErrorCode(message), "connection");
    };
    try {
      const search = audience.kind === "authenticated"
        ? (() => {
          const credential = ports.credentials!.current();
          if (!credential) {
            callbacks.onError("Authentication is required.", "auth_error", "authentication");
            return Promise.resolve();
          }
          return audience.search(credential, request, callbacks, ownedRun.controller.signal);
        })
        : (() => audience.search(request, callbacks, ownedRun.controller.signal));
      void Promise.resolve(search()).then(() => settleExplanations(ownedRun), rejectSearch);
    } catch (error: unknown) {
      rejectSearch(error);
    }
  };

  const startRestore = (searchIdInput: string, retrying = false) => {
    // Saved-search ids are UUIDs, which the API returns in lower case; match
    // that so a hand-typed upper-case id is not restored twice.
    const searchId = searchIdInput.trim().toLowerCase();
    if (!searchId || ports.audience.kind !== "authenticated" || !ports.savedSearch) return;
    // A failed restore is not "held": a route asking for that id again (the reader
    // clicking it in History once more) gets a fresh attempt.
    if (!retrying && run?.restoreId === searchId && snapshot.status !== "failure") return;
    // The route names the search this runtime already holds (the page writes
    // `?restore=` once a live search is saved): adopt it rather than abort the
    // run, whose explanations may still be streaming.
    if (!retrying && snapshot.status === "active-search"
      && snapshot.transport.status === "complete"
      && snapshot.transport.searchId === searchId) return;
    clearPreparedPending();
    const ownedRun = nextRun(null, searchId, null);
    emit({
      status: "restoring",
      runId: ownedRun.id,
      searchId,
      canRetry: false,
    });
    let credential: string | null;
    try {
      credential = ports.credentials.current();
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : "Authentication could not be checked.";
      failSearch(ownedRun, {
        kind: "restore",
        message,
        code: classifySearchErrorCode(message),
        stage: "authentication",
        collectionOutcomes: EMPTY_OUTCOMES,
        rateLimit: null,
      }, false);
      return;
    }
    if (!credential) {
      failSearch(ownedRun, {
        kind: "restore",
        message: "Authentication is required.",
        code: "auth_error",
        stage: "authentication",
        collectionOutcomes: EMPTY_OUTCOMES,
        rateLimit: null,
      }, false);
      return;
    }
    const failRestoration = (error: unknown) => {
      if (!isCurrent(ownedRun.id) || ownedRun.controller.signal.aborted) return;
      let classified;
      try {
        classified = ports.savedSearch!.classifyFailure?.(error);
      } catch {
        classified = undefined;
      }
      const message = classified?.message
        ?? (error instanceof Error ? error.message : "Saved search could not be loaded.");
      failSearch(ownedRun, {
        kind: "restore",
        message,
        code: classified?.code ?? classifySearchErrorCode(message),
        stage: classified?.stage ?? "restore",
        collectionOutcomes: EMPTY_OUTCOMES,
        rateLimit: null,
      }, classified?.retryable ?? true);
    };
    let restoration: Promise<SavedSearchResult>;
    try {
      restoration = ports.savedSearch.restore(credential, searchId, ownedRun.controller.signal);
    } catch (error: unknown) {
      failRestoration(error);
      return;
    }
    void Promise.resolve(restoration).then((result) => {
      if (!isCurrent(ownedRun.id)) return;
      emit({
        status: "restored-passages",
        runId: ownedRun.id,
        searchId: result.searchId,
        request: freezeRequest(result.request),
        passages: Object.freeze(result.passages.map(freezePassage)),
        warning: result.warning,
        outcome: result.outcome ?? null,
        collectionOutcomes: freezeOutcomes(result.collectionOutcomes ?? {}),
        deliveryOutcome: result.deliveryOutcome ?? null,
        originalResultCount: result.originalResultCount ?? null,
        historicalOutcomeUnknown: result.historicalOutcomeUnknown ?? false,
        canRetry: false,
      });
    }).catch((error: unknown) => {
      failRestoration(error);
    });
  };

  /**
   * Show an earlier guest search kept in this browser. Nothing is sent to the API, so
   * no trial search is spent. Like New Search, it leaves any search in progress.
   */
  const openGuestSearch = (key: string) => {
    if (ports.audience.kind !== "guest" || !ports.guestContinuity?.find) return;
    // Already on screen: leave it, and any explanations still arriving for it.
    if (snapshot.status === "active-search" && guestSearch?.key === key) return;
    let continuity: GuestContinuitySnapshot | null;
    try {
      continuity = ports.guestContinuity.find(key);
    } catch {
      return;
    }
    if (!continuity || !isValidRequest(continuity.request)) return;
    abortCurrent();
    generation += 1;
    const opened = guestSnapshot({ ...continuity, key }, generation);
    if (!opened) return;
    emit(opened);
    saveGuestContinuity(opened);
  };

  const retry = () => {
    if (snapshot.status !== "failure" || !snapshot.canRetry) return;
    if (snapshot.request) startSearch(snapshot.request);
    else if (snapshot.restoreId) startRestore(snapshot.restoreId, true);
  };

  const animation = (command: Extract<SearchExperienceCommand, { type: "animation" }>) => {
    if (!isCurrent(command.runId) || snapshot.status !== "active-search" || !run) return;
    const current = snapshot;
    if (command.milestone === "filters-ready") {
      if (current.presentation.status !== "animating" || current.presentation.filtersReady) {
        throw new Error("Filters-ready must occur once while the search animation is running.");
      }
      emit({ ...current, presentation: { ...current.presentation, filtersReady: true } });
      return;
    }
    if (command.milestone === "ready-to-reveal") {
      if (current.presentation.status !== "animating") {
        throw new Error("Ready-to-reveal must occur while the search animation is running.");
      }
      if (!current.presentation.resultsReady) {
        throw new Error("Ready-to-reveal cannot occur before ranked results are ready.");
      }
      run.revealed = true;
      const next: ActiveSearchSnapshot = {
        ...current,
        passages: exposeBufferedPassages(run),
        presentation: { status: "fading", filtersReady: true },
      };
      emit(next);
      saveGuestContinuity(next);
      return;
    }
    if (current.presentation.status !== "fading") {
      throw new Error("Fade-complete must occur while the search animation is fading.");
    }
    emit({ ...current, presentation: { status: "revealed", filtersReady: true } });
  };

  /**
   * A page rendering this runtime again (it outlives the page, which unmounts on
   * every trip to the reader) mounts a fresh LoadingAnimation that replays from
   * its start. Reveal results that are already ready instead of replaying, and
   * rewind an unfinished animation so its milestones can arrive again.
   */
  const resumePresentation = () => {
    if (snapshot.status !== "active-search" || !run || !isCurrent(snapshot.runId)) return;
    const current = snapshot;
    const presentation = current.presentation;
    if (presentation.status === "revealed") return;
    if (presentation.status === "fading" || presentation.resultsReady) {
      run.revealed = true;
      const next: ActiveSearchSnapshot = {
        ...current,
        passages: exposeBufferedPassages(run),
        presentation: { status: "revealed", filtersReady: true },
      };
      emit(next);
      saveGuestContinuity(next);
      return;
    }
    if (!presentation.filtersReady) return;
    emit({
      ...current,
      presentation: { status: "animating", filtersReady: false, resultsReady: false },
    });
  };

  const queuedCommands: SearchExperienceCommand[] = [];
  let dispatching = false;

  const dispatch = (command: SearchExperienceCommand) => {
    switch (command.type) {
      case "prepare-pending-history": preparePending(); break;
      case "leave-restore":
        if (snapshot.status === "restoring"
          || snapshot.status === "restored-passages"
          || (snapshot.status === "failure" && snapshot.failure.kind === "restore")) {
          resetToIdle();
        }
        break;
      case "submit": startSearch(command.request); break;
      case "restore": startRestore(command.searchId); break;
      case "retry": retry(); break;
      case "animation": animation(command); break;
      case "resume-presentation": resumePresentation(); break;
      // The page left but the runtime stays (AppShell holds it). An unused "New
      // Search" placeholder would otherwise sit in History as a fake In progress
      // row; the page prepares a fresh one when it mounts again.
      case "detach-page": if (!run) clearPreparedPending(); break;
      case "dismiss-rate-limit": {
        if (snapshot.status === "failure" && snapshot.failure.rateLimit?.open) {
          const rateLimit = Object.freeze({ ...snapshot.failure.rateLimit, open: false });
          emit({ ...snapshot, failure: { ...snapshot.failure, rateLimit } });
          break;
        }
        if (snapshot.status === "active-search"
          && snapshot.transport.status === "ranked-ready"
          && snapshot.transport.completionFailure?.rateLimit?.open) {
          const completionFailure = {
            ...snapshot.transport.completionFailure,
            rateLimit: Object.freeze({
              ...snapshot.transport.completionFailure.rateLimit,
              open: false,
            }),
          };
          emit({
            ...snapshot,
            transport: { ...snapshot.transport, completionFailure },
          });
        }
        break;
      }
      case "guest-visible-collections-changed":
        if (ports.audience.kind !== "guest") break;
        guestVisibleCollections = Object.freeze([...command.collections]);
        if (snapshot.status === "active-search") saveGuestContinuity(snapshot);
        break;
      case "open-guest-search": openGuestSearch(command.key); break;
      case "cancel": resetToIdle(); break;
      case "reset":
        resetToIdle();
        if (ports.audience.kind === "guest" && ports.guestContinuity) {
          bestEffort(() => ports.guestContinuity!.clear());
        }
        preparePending();
        break;
      case "identity-changed":
        if (command.userId !== userId) {
          userId = command.userId;
          resetToIdle();
        }
        break;
      case "credentials-changed":
        if (ports.audience.kind === "authenticated"
          && snapshot.status === "restoring"
          && run?.restoreId) {
          startRestore(run.restoreId, true);
        }
        break;
      case "dispose":
        abortCurrent();
        clearPreparedPending();
        generation += 1;
        disposed = true;
        listeners.clear();
        snapshot = deepFreeze({ status: "idle", runId: generation, canRetry: false });
        break;
    }
  };

  const send = (command: SearchExperienceCommand) => {
    if (disposed) return;
    if (dispatching) {
      queuedCommands.push(command);
      return;
    }
    dispatching = true;
    try {
      let next: SearchExperienceCommand | undefined = command;
      while (next && !disposed) {
        dispatch(next);
        next = queuedCommands.shift();
      }
      if (disposed) queuedCommands.length = 0;
    } catch (error: unknown) {
      queuedCommands.length = 0;
      throw error;
    } finally {
      dispatching = false;
    }
  };

  return Object.freeze({
    read: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    send,
  });
}
