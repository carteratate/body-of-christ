import type {
  ChunkResult,
  CollectionOutcome,
  DeliveryOutcome,
  SearchOutcome,
} from "@/lib/search-stream";
import type { ScopeSelection } from "@/lib/collection-scopes";

export type Audience = "authenticated" | "guest";

/** Domain-facing view of the existing transport payload; no duplicate shape. */
export type Passage = Readonly<ChunkResult>;

export interface SearchRequest {
  readonly query: string;
  readonly collections: readonly string[];
  readonly translation: string;
  readonly quota: number;
  /** Genre and issuer selections (5.1a); absent when no collection is narrowed. */
  readonly scopes?: Readonly<Record<string, ScopeSelection>>;
}

export type SearchPhase = "searching" | "ranking";

export interface SearchRateLimit {
  readonly type: "per_minute" | "daily";
  readonly retryAfter: number | null;
  readonly open: boolean;
}

interface SearchFailureDetails {
  readonly message: string;
  readonly code: string | null;
  readonly stage: string | null;
  readonly collectionOutcomes: Readonly<Record<string, CollectionOutcome>>;
  readonly rateLimit: SearchRateLimit | null;
}

export type SearchCompletionFailure = SearchFailureDetails;

export type SearchTransportState =
  | { readonly status: "preparing" }
  | { readonly status: "searching"; readonly phase: SearchPhase }
  | {
      readonly status: "ranked-ready";
      readonly resultCount: number;
      readonly completionFailure: SearchCompletionFailure | null;
    }
  | {
      readonly status: "complete";
      readonly searchId: string | null;
      readonly resultCount: number;
      readonly outcome: SearchOutcome;
      readonly collectionOutcomes: Readonly<Record<string, CollectionOutcome>>;
      readonly persisted: boolean;
      readonly deliveryOutcome: DeliveryOutcome | null;
    };

export type SearchPresentationState =
  | {
      readonly status: "animating";
      readonly filtersReady: boolean;
      readonly resultsReady: boolean;
    }
  | { readonly status: "fading"; readonly filtersReady: true }
  | { readonly status: "revealed"; readonly filtersReady: true };

interface SnapshotCapabilities {
  readonly canRetry: boolean;
}

export interface IdleSnapshot extends SnapshotCapabilities {
  readonly status: "idle";
  readonly runId: number;
  readonly canRetry: false;
}

export interface RestoringSnapshot extends SnapshotCapabilities {
  readonly status: "restoring";
  readonly runId: number;
  readonly searchId: string;
  readonly canRetry: false;
}

export interface ActiveSearchSnapshot extends SnapshotCapabilities {
  readonly status: "active-search";
  readonly runId: number;
  readonly audience: Audience;
  readonly request: SearchRequest;
  readonly transport: SearchTransportState;
  readonly presentation: SearchPresentationState;
  /** Passages are empty until the owning animation reaches ready-to-reveal. */
  readonly passages: readonly Passage[];
  readonly saveWarning: string | null;
  readonly canRetry: false;
}

export interface RestoredPassagesSnapshot extends SnapshotCapabilities {
  readonly status: "restored-passages";
  readonly runId: number;
  readonly searchId: string;
  readonly request: SearchRequest;
  readonly passages: readonly Passage[];
  readonly warning: string | null;
  readonly outcome: SearchOutcome | null;
  readonly collectionOutcomes: Readonly<Record<string, CollectionOutcome>>;
  readonly deliveryOutcome: DeliveryOutcome | null;
  readonly originalResultCount: number | null;
  readonly historicalOutcomeUnknown: boolean;
  readonly canRetry: false;
}

export interface SearchFailure extends SearchFailureDetails {
  readonly kind: "search" | "restore";
}

export interface FailureSnapshot extends SnapshotCapabilities {
  readonly status: "failure";
  readonly runId: number;
  readonly request: SearchRequest | null;
  readonly restoreId: string | null;
  readonly failure: SearchFailure;
  readonly canRetry: boolean;
}

export type SearchExperienceSnapshot =
  | IdleSnapshot
  | RestoringSnapshot
  | ActiveSearchSnapshot
  | RestoredPassagesSnapshot
  | FailureSnapshot;

export type AnimationMilestone =
  | "filters-ready"
  | "ready-to-reveal"
  | "fade-complete";

export type SearchExperienceCommand =
  | { readonly type: "submit"; readonly request: SearchRequest }
  | { readonly type: "prepare-pending-history" }
  | { readonly type: "leave-restore" }
  | { readonly type: "restore"; readonly searchId: string }
  | { readonly type: "retry" }
  | { readonly type: "animation"; readonly runId: number; readonly milestone: AnimationMilestone }
  /** A page is rendering this runtime again after unmounting; see runtime.ts. */
  | { readonly type: "resume-presentation" }
  /** The page rendering this held runtime unmounted; see runtime.ts. */
  | { readonly type: "detach-page" }
  | { readonly type: "dismiss-rate-limit" }
  | { readonly type: "guest-visible-collections-changed"; readonly collections: readonly string[] }
  /** Show one of this browser's earlier guest searches again (no search is spent). */
  | { readonly type: "open-guest-search"; readonly key: string }
  | { readonly type: "cancel" }
  | { readonly type: "reset" }
  | { readonly type: "identity-changed"; readonly userId: string | null }
  | { readonly type: "credentials-changed" }
  | { readonly type: "dispose" };

export interface SearchTransportCallbacks {
  readonly onStatus: (phase: SearchPhase) => void;
  readonly onPassage: (passage: Passage) => void;
  readonly onPassagesReady: (resultCount: number, trialSearchesUsed?: number) => void;
  readonly onExplanationDelta: (passageId: string, delta: string) => void;
  readonly onDone: (
    searchId: string | null,
    resultCount: number,
    outcome: SearchOutcome,
    collectionOutcomes: Record<string, CollectionOutcome>,
    persisted: boolean,
    deliveryOutcome?: DeliveryOutcome,
  ) => void;
  readonly onError: (
    message: string,
    code?: string,
    stage?: string,
    collectionOutcomes?: Record<string, CollectionOutcome>,
  ) => void;
  readonly onRateLimit: (
    retryAfter: number | null,
    type: "per_minute" | "daily",
  ) => void;
}

export type AudienceAdapter =
  | {
      readonly kind: "authenticated";
      readonly search: (
        credential: string,
        request: SearchRequest,
        callbacks: SearchTransportCallbacks,
        signal: AbortSignal,
      ) => Promise<void>;
    }
  | {
      readonly kind: "guest";
      readonly search: (
        request: SearchRequest,
        callbacks: SearchTransportCallbacks,
        signal: AbortSignal,
      ) => Promise<void>;
    };

export interface SavedSearchResult {
  readonly searchId: string;
  readonly request: SearchRequest;
  readonly passages: readonly Passage[];
  readonly warning: string | null;
  readonly outcome?: SearchOutcome | null;
  readonly collectionOutcomes?: Record<string, CollectionOutcome>;
  readonly deliveryOutcome?: DeliveryOutcome | null;
  readonly originalResultCount?: number | null;
  readonly historicalOutcomeUnknown?: boolean;
}

export interface SavedSearchFailure {
  readonly message: string;
  readonly code: string;
  readonly stage: string;
  readonly retryable: boolean;
}

interface SharedSearchExperiencePorts {
  readonly analytics?: {
    readonly searchCompleted: (event: SearchCompletedEvent) => void | Promise<void>;
    readonly searchFailed: (event: SearchFailedEvent) => void | Promise<void>;
  };
}

export interface AuthenticatedSearchExperiencePorts extends SharedSearchExperiencePorts {
  readonly audience: Extract<AudienceAdapter, { readonly kind: "authenticated" }>;
  readonly credentials: { readonly current: () => string | null };
  readonly savedSearch?: {
    readonly restore: (
      credential: string,
      searchId: string,
      signal: AbortSignal,
    ) => Promise<SavedSearchResult>;
    readonly classifyFailure?: (error: unknown) => SavedSearchFailure;
  };
  readonly pendingHistory?: {
    readonly begin: (entryId: string, query: string) => void | Promise<void>;
    readonly clear: (entryId: string) => void | Promise<void>;
    readonly refresh: () => void | Promise<void>;
  };
  readonly ids?: { readonly pendingEntry: () => string };
  readonly guestAccess?: never;
  readonly guestContinuity?: never;
  readonly time?: never;
}

export interface GuestSearchExperiencePorts extends SharedSearchExperiencePorts {
  readonly audience: Extract<AudienceAdapter, { readonly kind: "guest" }>;
  readonly guestAccess?: {
    readonly canSearch: () => boolean;
    readonly requestSignup: (reason: "limit") => void | Promise<void>;
    /** `trialSearchesUsed`: the API's count of the session's searches, when it sent one. */
    readonly recordCompletedSearch: (
      resultCount: number,
      trialSearchesUsed?: number,
    ) => void | Promise<void>;
  };
  readonly guestContinuity?: {
    readonly restore?: () => GuestContinuitySnapshot | null;
    /** The guest session a search submitted now belongs to (its tag), if any. */
    readonly session?: () => string | null;
    /** An earlier guest search kept in this browser, by its `key`. */
    readonly find?: (key: string) => GuestContinuitySnapshot | null;
    readonly save: (snapshot: GuestContinuitySnapshot) => void | Promise<void>;
    readonly clear: () => void | Promise<void>;
  };
  readonly time?: { readonly now: () => number };
  readonly credentials?: never;
  readonly savedSearch?: never;
  readonly pendingHistory?: never;
  readonly ids?: never;
}

export type SearchExperiencePorts =
  | AuthenticatedSearchExperiencePorts
  | GuestSearchExperiencePorts;

export interface GuestContinuitySnapshot {
  /** Names one guest search across saves, so a browser can keep several. Absent in a
   *  snapshot saved before guests had three searches. */
  readonly key?: string;
  /** When the search was submitted; absent in older snapshots. */
  readonly startedAt?: number;
  /** The guest session that ran it (`guestContinuity.session`); saves for another
   *  session are dropped. */
  readonly session?: string;
  readonly savedAt: number;
  readonly request: SearchRequest;
  readonly searchId: string | null;
  readonly passages: readonly Passage[];
  readonly outcome: SearchOutcome | null;
  readonly collectionOutcomes: Readonly<Record<string, CollectionOutcome>>;
  readonly deliveryOutcome?: DeliveryOutcome | null;
  readonly visibleCollections?: readonly string[];
}

export interface SearchCompletedEvent {
  readonly audience: Audience;
  readonly request: SearchRequest;
  readonly resultCount: number;
  readonly outcome: SearchOutcome;
}

export interface SearchFailedEvent {
  readonly audience: Audience;
  readonly request: SearchRequest;
  readonly code: string | null;
}

export interface SearchExperience {
  readonly read: () => SearchExperienceSnapshot;
  readonly subscribe: (listener: () => void) => () => void;
  readonly send: (command: SearchExperienceCommand) => void;
}
