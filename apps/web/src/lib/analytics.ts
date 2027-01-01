"use client";

import type posthogSlim from "posthog-js/dist/module.slim";
import { ALL_COLLECTION_KEYS, canonicalCollectionKey } from "@/lib/collections";
import {
  analyticsPath,
  campaignSlug,
  readLinkMarkers,
  SIGNUP_COOKIE,
  type LinkMarkers,
  type SignupMethod,
} from "@/lib/analytics-rules";

export { analyticsPath, campaignSlug, readLinkMarkers } from "@/lib/analytics-rules";

/**
 * Product analytics: the one module that talks to PostHog.
 *
 * Privacy rules (Carter, 16 Dec 2026; sprint WS4):
 * - Never `identify`. Events stay on PostHog's anonymous browser ID and are never
 *   linked to an account; signups and guest claims are events on that ID.
 * - Every event and every property is declared in `EVENTS` below. A property is a
 *   value from a closed set (collection keys, outcome codes, surfaces), a
 *   flag, or a bounded count. Anything else is dropped before it is sent, so query
 *   text, passage text, notes, document IDs, emails, tokens and URLs cannot leave.
 * - Analytics never block or break the app: capture is synchronous, never awaited,
 *   and every call is wrapped so a failing or absent PostHog changes nothing.
 * - PostHog's code is fetched only once the page has loaded, in its slim build: the
 *   features it leaves out (replay, surveys, autocapture) are off in `analyticsConfig`.
 *   Events before then wait in `waiting`, with their own time and page.
 * - Nothing is sent without `NEXT_PUBLIC_POSTHOG_KEY` (unset in development and in
 *   Vercel previews) or from a development build.
 */

type PostHog = typeof posthogSlim;

// ── Property specs ────────────────────────────────────────────────────────────

type Spec =
  | { readonly kind: "oneOf"; readonly values: readonly (string | number)[] }
  | { readonly kind: "flag" }
  | { readonly kind: "count"; readonly max: number }
  | { readonly kind: "question" }
  | { readonly kind: "collection" }
  | { readonly kind: "collections" };

const oneOf = <const T extends readonly (string | number)[]>(values: T) => ({ kind: "oneOf", values }) as const;
const flag = { kind: "flag" } as const;
const count = (max: number) => ({ kind: "count", max }) as const;
const question = { kind: "question" } as const;
const collection = { kind: "collection" } as const;
const collections = { kind: "collections" } as const;

const AUDIENCE = oneOf(["guest", "signed_in"]);
const RANK = count(100);
const DURATION_MS = count(10 * 60 * 1000);
const SEARCH_NUMBER = count(1000);
const SIGNUP_REASON = oneOf(["limit", "library", "saved", "history", "feature"]);
// The IDs of the question pages the API has served to this browser, so a new page needs no
// change here. An ID names a fixed question, never anything a visitor typed.
const servedQuestions = new Set<string>();
const QUESTION_ID = /^[a-z0-9-]{1,40}$/;

/** Every event the app sends, with the only properties it may carry. */
export const EVENTS = {
  // Search funnel. "Started" is a submitted search, never a restored one.
  search_started: {
    audience: AUDIENCE, collections, collection_count: count(20),
    narrowed: flag, guest_search_number: SEARCH_NUMBER,
  },
  search_completed: {
    audience: AUDIENCE, outcome: oneOf(["success", "degraded_success", "no_candidates"]),
    result_count: RANK, collection_count: count(20),
    wait_ms: DURATION_MS, guest_search_number: SEARCH_NUMBER,
  },
  search_failed: {
    audience: AUDIENCE,
    error_type: oneOf(["rate_limit", "auth_error", "network_error", "server_error", "trial_exhausted", "other"]),
    after_results: flag, guest_search_number: SEARCH_NUMBER,
  },
  search_results_revealed: {
    audience: AUDIENCE, result_count: RANK, wait_ms: DURATION_MS, guest_search_number: SEARCH_NUMBER,
  },
  suggested_query_clicked: { audience: AUDIENCE, suggestion_index: count(100) },

  // Passage engagement. `example` marks a card of a question page, not a search.
  passage_expanded: { audience: AUDIENCE, collection, rank: RANK, example: flag },
  explanation_opened: { audience: AUDIENCE, example: flag },
  passage_copied: { audience: AUDIENCE, collection, example: flag },
  passage_saved: { audience: AUDIENCE, collection, rank: RANK, example: flag },
  passage_unsaved: { audience: AUDIENCE, collection, example: flag },
  document_opened: {
    audience: AUDIENCE, collection, surface: oneOf(["chunk_card", "saved"]),
    example: flag,
  },

  // Question pages: the page, never a search. `slug` is the question's ID, and the names
  // are from when there was one page, the example, so its numbers carry on. `available` is
  // false when the API had nothing to show and the page offered a search instead.
  example_viewed: { audience: AUDIENCE, slug: question, available: flag, passage_count: count(100) },
  example_search_started: { audience: AUDIENCE, slug: question },
  external_source_opened: { audience: AUDIENCE, surface: oneOf(["result_card", "reader_notice"]), example: flag },

  // Library.
  library_searched: { audience: AUDIENCE, has_results: flag },

  // Account conversion.
  signup_prompt_shown: { reason: SIGNUP_REASON },
  signup_prompt_clicked: { reason: SIGNUP_REASON },
  signup_completed: { method: oneOf(["email", "google"]) },
  guest_claim_succeeded: {},
  guest_claim_failed: { reason: oneOf(["auth_required", "ownership_conflict", "failed"]) },

  // Controls and navigation.
  collection_toggled: { collection, enabled: flag },
  navigation_selected: {
    destination: oneOf([
      "/search", "/sources", "/bookmarks", "/history", "/settings", "/about", "/feedback", "/discover",
      "/guest/about", "/guest/feedback", "/guest/sources", "/search/guest", "/login", "/signup", "/privacy",
    ]),
    surface: oneOf(["mobile_drawer", "desktop_sidebar", "mobile_header"]),
  },
  history_restored: { surface: oneOf(["sidebar", "history_page"]) },
  search_deleted: { surface: oneOf(["sidebar", "history_page"]) },
  feedback_submitted: {
    category: oneOf(["bug", "content", "feature", "general"]),
    origin: oneOf(["navigation", "search_result", "search_error", "reader"]),
  },
  rate_limit_hit: { limit_type: oneOf(["per_minute", "daily"]) },
  error_occurred: {
    page: oneOf(["route", "unknown"]),
    error_type: oneOf(["render_error"]),
  },
} as const satisfies Record<string, Record<string, Spec>>;

export type AnalyticsEvent = keyof typeof EVENTS;

type ValueOf<S> =
  S extends { kind: "oneOf"; values: readonly (infer V)[] } ? V
  : S extends { kind: "flag" } ? boolean
  : S extends { kind: "count" } ? number
  : S extends { kind: "question" } ? string
  : S extends { kind: "collection" } ? string
  : S extends { kind: "collections" } ? readonly string[]
  : never;

export type EventProperties<E extends AnalyticsEvent> = {
  readonly [K in keyof (typeof EVENTS)[E]]?: ValueOf<(typeof EVENTS)[E][K]>;
};

export type AnalyticsAudience = "guest" | "signed_in";

function knownCollection(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const key = canonicalCollectionKey(value);
  return ALL_COLLECTION_KEYS.includes(key) ? key : null;
}

function sanitizeValue(spec: Spec, value: unknown): unknown {
  switch (spec.kind) {
    case "oneOf":
      return (spec.values as readonly unknown[]).includes(value) ? value : undefined;
    case "flag":
      return typeof value === "boolean" ? value : undefined;
    case "count":
      return typeof value === "number" && Number.isFinite(value) && value >= 0
        ? Math.min(Math.round(value), spec.max)
        : undefined;
    case "question":
      return typeof value === "string" && servedQuestions.has(value) ? value : undefined;
    case "collection":
      return knownCollection(value) ?? undefined;
    case "collections": {
      if (!Array.isArray(value)) return undefined;
      return [...new Set(value.map(knownCollection).filter((key): key is string => key !== null))].sort();
    }
  }
}

/**
 * The properties an event may send: declared keys only, each value inside its closed
 * set. Returns null for an undeclared event, which is then not sent at all.
 */
export function sanitizeEventProperties(event: string, properties: Record<string, unknown> = {}): Record<string, unknown> | null {
  if (!Object.hasOwn(EVENTS, event)) return null;
  const specs = EVENTS[event as AnalyticsEvent] as Record<string, Spec>;
  const sanitized: Record<string, unknown> = {};
  for (const [key, spec] of Object.entries(specs)) {
    if (!Object.hasOwn(properties, key)) continue;
    const value = sanitizeValue(spec, properties[key]);
    if (value !== undefined) sanitized[key] = value;
  }
  return sanitized;
}

// ── The outgoing allowlist ───────────────────────────────────────────────────

// The SDK fields an anonymous event needs for ingestion and for web-analytics reports.
// Everything else PostHog adds (referrer URLs, titles, search-engine keywords, ad and
// campaign parameters, timezone, the raw user agent, person properties) is dropped.
const SDK_PROPERTIES = new Set([
  "token", "distinct_id", "$device_id", "$session_id", "$window_id", "$pageview_id",
  "$insert_id", "$time", "$lib", "$lib_version", "$is_identified", "$process_person_profile",
  "$browser", "$browser_version", "$os", "$os_version", "$device_type",
  "$screen_height", "$screen_width", "$viewport_height", "$viewport_width",
  "$host", "$referring_domain", "$session_entry_referring_domain",
]);
// Paths, reduced to route templates (`analyticsPath`).
const PATH_PROPERTIES = new Set(["$current_url", "$pathname", "$session_entry_pathname"]);

function allowedEvent(event: string) {
  return event === "$pageview" || Object.hasOwn(EVENTS, event);
}

/** One outgoing property bag, reduced to what the allowlist names. */
export function allowlistProperties(event: string, properties: Record<string, unknown>): Record<string, unknown> {
  const kept = sanitizeEventProperties(event, properties) ?? {};
  for (const [key, value] of Object.entries(properties)) {
    if (SDK_PROPERTIES.has(key)) {
      if (["string", "number", "boolean"].includes(typeof value)) kept[key] = value;
    } else if (PATH_PROPERTIES.has(key)) {
      if (typeof value === "string") kept[key] = analyticsPath(value);
    } else if (key === "internal" && typeof value === "boolean") {
      // Ours, on every event: see `applyLinkMarkers`.
      kept.internal = value;
    } else if (key === "campaign" && typeof value === "string" && campaignSlug(value) === value) {
      kept.campaign = value;
    }
  }
  return kept;
}

type CaptureResultLike = {
  event?: string;
  properties?: Record<string, unknown>;
  $set?: unknown;
  $set_once?: unknown;
};

/**
 * PostHog's last hook before an event leaves. Only declared events and `$pageview`
 * pass, carrying only allowlisted properties; no person properties at all.
 */
export function beforeSend<T extends CaptureResultLike | null>(result: T): T | null {
  if (!result) return result;
  const event = result.event ?? "";
  if (!allowedEvent(event)) return null;
  result.properties = allowlistProperties(event, result.properties ?? {});
  delete result.$set;
  delete result.$set_once;
  return result;
}

// ── Link markers and new accounts ─────────────────────────────────────────────

/**
 * `?internal=1` marks this browser internal for good (a persisted super property,
 * `internal: true`, on every later event); `?internal=0` clears it. Every other browser
 * carries `internal: false`. The first accepted campaign is kept for the browser
 * (`campaign`, register_once). Attribution is passive: read from the link only, never
 * asked for. The markers leave the address bar before PostHog starts, so no event,
 * not even PostHog's own session-entry fields, sees them.
 */
function consumeLinkMarkers(): LinkMarkers {
  const markers = readLinkMarkers(window.location.search);
  if (markers.changed) {
    const { pathname, hash } = window.location;
    // Keeps Next's history state, so the router does not treat it as a navigation.
    window.history.replaceState(window.history.state, "", `${pathname}${markers.remainingSearch}${hash}`);
  }
  const kept = keptMarkers();
  const all = { ...markers, internal: markers.internal ?? kept.internal, campaign: kept.campaign ?? markers.campaign };
  if (markers.changed) keepMarkers(all);
  return all;
}

// The address loses its markers before PostHog is there to store them. Until it is, they are
// kept for the tab, so a page left early hands them to the next.
const KEPT_MARKERS_KEY = "tc_link_markers";

function keepMarkers({ internal, campaign }: LinkMarkers) {
  try {
    window.sessionStorage.setItem(KEPT_MARKERS_KEY, JSON.stringify({ internal, campaign }));
  } catch {
    // Storage is off: this page load still has them.
  }
}

function keptMarkers(): Pick<LinkMarkers, "internal" | "campaign"> {
  try {
    const { internal, campaign } = JSON.parse(window.sessionStorage.getItem(KEPT_MARKERS_KEY) ?? "{}");
    return {
      internal: typeof internal === "boolean" ? internal : null,
      campaign: typeof campaign === "string" && campaignSlug(campaign) === campaign ? campaign : null,
    };
  } catch {
    return { internal: null, campaign: null };
  }
}

function applyLinkMarkers(posthog: PostHog, markers: LinkMarkers) {
  if (markers.internal !== null) posthog.register({ internal: markers.internal });
  posthog.register_once({ internal: false });
  if (markers.campaign) posthog.register_once({ campaign: markers.campaign });
  try {
    window.sessionStorage.removeItem(KEPT_MARKERS_KEY);
  } catch {
    // Storage is off, so nothing was kept.
  }
}

/** The method the auth callback left for a just-confirmed new account. The cookie stays
 *  until PostHog has the event (`forgetSignupCookie`). */
function readSignupCookie(): SignupMethod | null {
  const match = document.cookie.split("; ").find((part) => part.startsWith(`${SIGNUP_COOKIE}=`));
  if (!match) return null;
  const value = match.slice(SIGNUP_COOKIE.length + 1);
  if (value === "email" || value === "google") return value;
  forgetSignupCookie();
  return null;
}

function forgetSignupCookie() {
  document.cookie = `${SIGNUP_COOKIE}=; Max-Age=0; Path=/; SameSite=Lax`;
}

// ── PostHog setup and capture ─────────────────────────────────────────────────

export function analyticsKey(): string | null {
  if (typeof window === "undefined") return null;
  if (process.env.NODE_ENV === "development") return null;
  return process.env.NEXT_PUBLIC_POSTHOG_KEY || null;
}

let initialized = false;
let sdk: PostHog | null = null;
/** Events from before PostHog's code arrived, oldest first. */
let waiting: { event: string; properties: Record<string, unknown>; at: Date }[] = [];
const MOST_WAITING = 100;

/** The PostHog configuration: every automatic capture off, the allowlist last. */
export function analyticsConfig() {
  return {
    api_host: process.env.NEXT_PUBLIC_POSTHOG_HOST ?? "https://us.i.posthog.com",
    person_profiles: "identified_only",
    capture_pageview: false,
    capture_pageleave: false,
    autocapture: false,
    rageclick: false,
    capture_dead_clicks: false,
    capture_heatmaps: false,
    capture_exceptions: false,
    capture_performance: false,
    disable_session_recording: true,
    disable_surveys: true,
    // Neither is stored, so no `$initial_person_info` (full landing URL and referrer)
    // is written to the cookie. The referring host still reaches events through the
    // session-entry fields, which `guardPersistedState` reduces to a host and a path.
    save_campaign_params: false,
    save_referrer: false,
    // No feature flags. The /flags request is not an event, so `beforeSend` never sees
    // it, and it would carry the full landing URL and referrer as person properties.
    advanced_disable_flags: true,
    before_send: beforeSend,
  } as const;
}

// What PostHog keeps in its first-party cookie and localStorage. Older builds (with
// save_referrer on) stored the full landing URL and referrer under these keys.
// It also stores the search terms of a search-engine referrer (`ph_keyword`) in
// sessionStorage on every capture, whatever the configuration says.
const STORED_URL_KEYS = ["$initial_person_info", "$initial_referrer_info", "$initial_campaign_params", "ph_keyword", "$search_engine"];
const URL_WRITERS = ["update_search_keyword", "update_campaign_params", "update_referrer_info"];
const SESSION_PROPS_KEY = "$client_session_props";

interface StoredState {
  props: Record<string, unknown>;
  [writer: string]: unknown;
  register: (props: Record<string, unknown>) => void;
  unregister: (key: string) => void;
}

function referrerOrigin(referrer: unknown): unknown {
  if (typeof referrer !== "string" || !/^https?:/i.test(referrer)) return referrer;
  try {
    return new URL(referrer).origin;
  } catch {
    return "$direct";
  }
}

// The page this visit opened on, until PostHog has started. It starts after the page has
// loaded, when the reader may have moved on, and would name that page as the session's first.
let landing: string | null = null;

function startedOnThisPage(state: StoredState): boolean {
  const started = (state.props.$sesid as unknown[] | undefined)?.[2];
  return typeof started === "number" && started >= Math.floor(performance.timeOrigin);
}

/** Rewrites the stored state so it holds no full URL or referrer. Keeps the anonymous IDs. */
function scrubStoredState(state: StoredState | undefined) {
  if (!state) return;
  for (const key of STORED_URL_KEYS) {
    if (Object.hasOwn(state.props, key)) state.unregister(key);
  }
  const session = state.props[SESSION_PROPS_KEY] as { props?: Record<string, unknown> } | undefined;
  const entry = session?.props;
  if (entry && ("r" in entry || "u" in entry)) {
    const origin = typeof window === "undefined" ? "" : window.location.origin;
    const scrubbed = {
      r: referrerOrigin(entry.r),
      u: typeof entry.u !== "string" ? undefined
        : `${origin}${landing !== null && startedOnThisPage(state) ? landing : analyticsPath(entry.u)}`,
    };
    if (scrubbed.r !== entry.r || scrubbed.u !== entry.u) {
      state.register({ [SESSION_PROPS_KEY]: { ...session, props: scrubbed } });
    }
  }
}

/**
 * PostHog stores each session's entry URL and referrer (`$client_session_props`) in its
 * cookie and localStorage, outside `before_send`, and has no option to stop it. They are
 * rewritten to the referrer's origin and the route template now, and again whenever a
 * new session starts. Stale `$initial_*` keys from older builds are removed.
 */
export function guardPersistedState(instance: PostHog) {
  const internals = instance as unknown as { persistence?: StoredState; sessionPersistence?: StoredState };
  // Stop the writers that copy the referrer's search terms and URL into storage.
  for (const state of [internals.persistence, internals.sessionPersistence]) {
    for (const writer of URL_WRITERS) {
      try {
        if (state && typeof state[writer] === "function") state[writer] = () => {};
      } catch {
        // Analytics must never break the page.
      }
    }
  }
  const scrub = () => {
    try {
      scrubStoredState(internals.persistence);
      scrubStoredState(internals.sessionPersistence);
    } catch {
      // Analytics must never break the page.
    }
  };
  scrub();
  try {
    instance.onSessionId(() => scrub());
  } catch {
    // Analytics must never break the page.
  }
}

/** Resolves once the page and what it needs have loaded. */
function pageLoaded(): Promise<void> {
  if (document.readyState === "complete") return Promise.resolve();
  return new Promise((resolve) => window.addEventListener("load", () => resolve(), { once: true }));
}

async function startPostHog(key: string, markers: LinkMarkers, signup: boolean) {
  try {
    await pageLoaded();
    const { default: posthog } = await import("posthog-js/dist/module.slim");
    posthog.init(key, analyticsConfig());
    guardPersistedState(posthog);
    applyLinkMarkers(posthog, markers);
    sdk = posthog;
  } catch {
    // Analytics must never break the page.
  }
  const events = waiting;
  waiting = [];
  for (const { event, properties, at } of events) {
    try {
      sdk?.capture(event, properties, { timestamp: at });
    } catch {
      // Analytics must never break the page.
    }
  }
  landing = null;
  if (sdk && signup) forgetSignupCookie();
}

/** Starts PostHog once, if a key is configured. Safe to call any number of times. What the
 *  address bar and the cookie hold is read now; the code itself follows the page. */
export function initAnalytics(): boolean {
  if (initialized) return true;
  const key = analyticsKey();
  if (!key) return false;
  try {
    const markers = consumeLinkMarkers();
    const signup = readSignupCookie();
    initialized = true;
    landing = analyticsPath(window.location.pathname);
    void startPostHog(key, markers, signup !== null);
    if (signup) capture("signup_completed", { method: signup });
  } catch {
    // Analytics must never break the page.
  }
  return initialized;
}

/** To PostHog, or to wait for it with the page it happened on, which may have changed. */
function send(event: string, properties: Record<string, unknown>) {
  if (sdk) {
    sdk.capture(event, properties);
    return;
  }
  if (waiting.length >= MOST_WAITING) return;
  const page = analyticsPath(window.location.pathname);
  waiting.push({ event, at: new Date(), properties: { $current_url: page, $pathname: page, ...properties } });
}

/** Sends one declared event with its sanitized properties. Never throws, never blocks. */
export function capture<E extends AnalyticsEvent>(event: E, properties?: EventProperties<E>): void {
  try {
    if (!initAnalytics()) return;
    const sanitized = sanitizeEventProperties(event, properties as Record<string, unknown> | undefined);
    if (sanitized === null) return;
    send(event, sanitized);
  } catch {
    // Analytics must never break the page.
  }
}

/** A path-only pageview; the provider sends one per route change. */
export function capturePageview(pathname: string): void {
  try {
    if (!initAnalytics()) return;
    send("$pageview", { $current_url: analyticsPath(pathname) });
  } catch {
    // Analytics must never break the page.
  }
}

/** Test hook: lets a test start PostHog again. */
export function resetAnalyticsForTests() {
  initialized = false;
  sdk = null;
  waiting = [];
}

// ── Helpers the components call ──────────────────────────────────────────────

export function audienceOf(isGuest: boolean): AnalyticsAudience {
  return isGuest ? "guest" : "signed_in";
}

export function trackDocumentOpened(params: {
  collection: string;
  source: "chunk_card" | "saved";
  isGuest?: boolean;
  example?: boolean;
}) {
  capture("document_opened", {
    audience: audienceOf(params.isGuest ?? false), collection: params.collection, surface: params.source,
    ...(params.example ? { example: true } : {}),
  });
}

export function trackPassageSaved(params: { collection: string; rank: number; isGuest: boolean; example?: boolean }) {
  capture("passage_saved", {
    audience: audienceOf(params.isGuest), collection: params.collection, rank: params.rank,
    ...(params.example ? { example: true } : {}),
  });
}

export function trackPassageUnsaved(params: { collection: string; isGuest: boolean; example?: boolean }) {
  capture("passage_unsaved", {
    audience: audienceOf(params.isGuest), collection: params.collection,
    ...(params.example ? { example: true } : {}),
  });
}

export function trackPassageExpanded(params: { collection: string; rank: number; isGuest: boolean; example?: boolean }) {
  capture("passage_expanded", {
    audience: audienceOf(params.isGuest), collection: params.collection, rank: params.rank,
    ...(params.example ? { example: true } : {}),
  });
}

export function trackPassageCopied(params: { collection: string; isGuest: boolean; example?: boolean }) {
  capture("passage_copied", {
    audience: audienceOf(params.isGuest), collection: params.collection,
    ...(params.example ? { example: true } : {}),
  });
}

/** A question page was opened; `questionId` is null when it had nothing to show. */
export function trackQuestionViewed(params: { questionId: string | null; passageCount: number; isGuest: boolean }) {
  if (params.questionId && QUESTION_ID.test(params.questionId)) servedQuestions.add(params.questionId);
  capture("example_viewed", {
    audience: audienceOf(params.isGuest), ...(params.questionId ? { slug: params.questionId } : {}),
    available: params.questionId !== null, passage_count: params.passageCount,
  });
}

export function trackQuestionSearchStarted(params: { questionId: string | null; isGuest: boolean }) {
  capture("example_search_started", {
    audience: audienceOf(params.isGuest), ...(params.questionId ? { slug: params.questionId } : {}),
  });
}

export function trackExplanationOpened(params: { isGuest: boolean; example?: boolean }) {
  capture("explanation_opened", {
    audience: audienceOf(params.isGuest), ...(params.example ? { example: true } : {}),
  });
}

export function trackExternalSourceOpened(params: { surface: "result_card" | "reader_notice"; isGuest: boolean; example?: boolean }) {
  capture("external_source_opened", {
    audience: audienceOf(params.isGuest), surface: params.surface, ...(params.example ? { example: true } : {}),
  });
}

export function trackCollectionToggled(params: {
  collection: string;
  enabled: boolean;
}) {
  capture("collection_toggled", {
    collection: params.collection,
    enabled: params.enabled,
  });
}

export function trackRateLimitHit(params: { limitType: "per_minute" | "daily" }) {
  capture("rate_limit_hit", { limit_type: params.limitType });
}

export function trackErrorOccurred(params: { page: "route" | "unknown" }) {
  capture("error_occurred", { page: params.page, error_type: "render_error" });
}

/** The chip's position in the suggestion list; the question itself is never sent. */
export function trackSuggestedQueryClicked(params: { suggestionIndex: number; isGuest: boolean }) {
  capture("suggested_query_clicked", { audience: audienceOf(params.isGuest), suggestion_index: params.suggestionIndex });
}

type Destination = EventProperties<"navigation_selected">["destination"];

export function trackNavigationSelected(params: { destination: string; surface: "mobile_drawer" | "desktop_sidebar" | "mobile_header" }) {
  capture("navigation_selected", { destination: params.destination as Destination, surface: params.surface });
}

export function trackHistoryRestored(params: { surface: "sidebar" | "history_page" }) {
  capture("history_restored", params);
}

export function trackSearchDeleted(params: { surface: "sidebar" | "history_page" }) {
  capture("search_deleted", params);
}

export function trackFeedbackSubmitted(params: Required<EventProperties<"feedback_submitted">>) {
  capture("feedback_submitted", params);
}

export type SignupReason = NonNullable<EventProperties<"signup_prompt_shown">["reason"]>;

export function trackSignupPromptShown(reason: SignupReason) {
  capture("signup_prompt_shown", { reason });
}

export function trackSignupPromptClicked(reason: SignupReason) {
  capture("signup_prompt_clicked", { reason });
}

/** A signup that signed in at once (an email signup with confirmation off). */
export function trackSignupCompleted(method: SignupMethod) {
  capture("signup_completed", { method });
}

export function trackGuestClaim(result: "succeeded" | "auth_required" | "ownership_conflict" | "failed") {
  if (result === "succeeded") capture("guest_claim_succeeded", {});
  else capture("guest_claim_failed", { reason: result });
}

export function trackLibrarySearched(params: { hasResults: boolean; isGuest: boolean }) {
  capture("library_searched", { audience: audienceOf(params.isGuest), has_results: params.hasResults });
}
