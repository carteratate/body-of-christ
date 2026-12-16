"use client";

import posthog from "posthog-js";
import { ALL_COLLECTION_KEYS, canonicalCollectionKey } from "@/lib/collections";

/**
 * Product analytics: the one module that talks to PostHog.
 *
 * Privacy rules (Carter, 16 Dec 2026; sprint WS4):
 * - Never `identify`. Events stay on PostHog's anonymous browser ID and are never
 *   linked to an account; signups and guest claims are events on that ID.
 * - Every event and every property is declared in `EVENTS` below. A property is a
 *   value from a closed set (collection keys, quotas, outcome codes, surfaces), a
 *   flag, or a bounded count. Anything else is dropped before it is sent, so query
 *   text, passage text, notes, document IDs, emails, tokens and URLs cannot leave.
 * - Analytics never block or break the app: capture is synchronous, never awaited,
 *   and every call is wrapped so a failing or absent PostHog changes nothing.
 * - Nothing is sent without `NEXT_PUBLIC_POSTHOG_KEY` (unset in development and in
 *   Vercel previews) or from a development build.
 */

// ── Property specs ────────────────────────────────────────────────────────────

type Spec =
  | { readonly kind: "oneOf"; readonly values: readonly (string | number)[] }
  | { readonly kind: "flag" }
  | { readonly kind: "count"; readonly max: number }
  | { readonly kind: "collection" }
  | { readonly kind: "collections" };

const oneOf = <const T extends readonly (string | number)[]>(values: T) => ({ kind: "oneOf", values }) as const;
const flag = { kind: "flag" } as const;
const count = (max: number) => ({ kind: "count", max }) as const;
const collection = { kind: "collection" } as const;
const collections = { kind: "collections" } as const;

const AUDIENCE = oneOf(["guest", "signed_in"]);
const QUOTA = oneOf([3, 4, 5, 10]);
const RANK = count(100);
const DURATION_MS = count(10 * 60 * 1000);
const SEARCH_NUMBER = count(1000);
const SIGNUP_REASON = oneOf(["limit", "library", "saved", "history", "notes", "feature"]);

/** Every event the app sends, with the only properties it may carry. */
export const EVENTS = {
  // Search funnel. "Started" is a submitted search, never a restored one.
  search_started: {
    audience: AUDIENCE, collections, collection_count: count(20), quota: QUOTA,
    focused: flag, narrowed: flag, guest_search_number: SEARCH_NUMBER,
  },
  search_completed: {
    audience: AUDIENCE, outcome: oneOf(["success", "degraded_success", "no_candidates"]),
    result_count: RANK, quota: QUOTA, focused: flag, collection_count: count(20),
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

  // Passage engagement.
  passage_expanded: { audience: AUDIENCE, collection, rank: RANK },
  explanation_opened: { audience: AUDIENCE },
  passage_copied: { audience: AUDIENCE, collection },
  passage_saved: { audience: AUDIENCE, collection, rank: RANK },
  passage_unsaved: { audience: AUDIENCE, collection },
  document_opened: {
    audience: AUDIENCE, collection, surface: oneOf(["chunk_card", "saved", "reader_nav", "library"]),
  },
  external_source_opened: { audience: AUDIENCE, surface: oneOf(["result_card", "reader_notice"]) },

  // Library.
  library_searched: { audience: AUDIENCE, has_results: flag },

  // Account conversion.
  signup_prompt_shown: { reason: SIGNUP_REASON },
  signup_prompt_clicked: { reason: SIGNUP_REASON },
  signup_completed: { method: oneOf(["email", "google", "other"]) },
  guest_claim_succeeded: {},
  guest_claim_failed: { reason: oneOf(["auth_required", "ownership_conflict", "failed"]) },

  // Controls and navigation.
  collection_toggled: { collection, enabled: flag, focused_eligible: flag, focused_selected: flag },
  quota_changed: { from: QUOTA, to: QUOTA, focused_eligible: flag, focused_selected: flag },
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
    page: oneOf(["search", "route", "unknown"]),
    error_type: oneOf(["auth_error", "network_error", "server_error", "render_error"]),
  },
} as const satisfies Record<string, Record<string, Spec>>;

export type AnalyticsEvent = keyof typeof EVENTS;

type ValueOf<S> =
  S extends { kind: "oneOf"; values: readonly (infer V)[] } ? V
  : S extends { kind: "flag" } ? boolean
  : S extends { kind: "count" } ? number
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

// ── What PostHog adds on its own ──────────────────────────────────────────────

const UUID_SEGMENT = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const NUMERIC_SEGMENT = /^\d+$/;

/** A URL's path with its IDs replaced, so a pageview never records which document was read. */
export function analyticsPath(url: string): string | null {
  try {
    const base = typeof window === "undefined" ? "https://theo-corpus.com" : window.location.origin;
    const { pathname } = new URL(url, base);
    return pathname
      .split("/")
      .map((segment) => (UUID_SEGMENT.test(segment) || NUMERIC_SEGMENT.test(segment) ? "[id]" : segment))
      .join("/");
  } catch {
    return null;
  }
}

// Any URL or path PostHog records ($current_url, $pathname, $session_entry_url,
// $initial_current_url, ...) is reduced to an ID-free path. Full referrer URLs
// ($referrer, $initial_referrer, $session_entry_referrer) can carry another site's
// query string and are dropped; only the referring host (*_referring_domain) is kept,
// as the answer to "where do visitors come from". A page title can name the document
// being read.
const URL_PROPERTY = /(^\$?|_)(url|pathname)$/i;
const REFERRER_PROPERTY = /referrer$/i;
const DROPPED_PROPERTIES = ["title", "$title", "$initial_title"];
// Ad-click and campaign parameters PostHog would otherwise copy from the URL. The
// only campaign kept is our own allowlisted `campaign` super property.
const CAMPAIGN_PROPERTY = /^(\$initial_|\$session_entry_)?(utm_|gclid|gad_source|gclsrc|dclid|gbraid|wbraid|fbclid|msclkid|twclid|li_fat_id|mc_cid|igshid|ttclid|rdt_cid|epik|qclid|sccid|irclid|_kx)/i;

/** Strips what PostHog adds itself: URLs become an ID-free path; referrer URLs, titles and ad parameters go. */
export function sanitizeAnalyticsProperties(properties: Record<string, unknown>): Record<string, unknown> {
  const sanitized = { ...properties };
  for (const key of Object.keys(sanitized)) {
    if (REFERRER_PROPERTY.test(key) || CAMPAIGN_PROPERTY.test(key) || DROPPED_PROPERTIES.includes(key)) {
      delete sanitized[key];
    } else if (URL_PROPERTY.test(key)) {
      const value = sanitized[key];
      const path = typeof value === "string" ? analyticsPath(value) : null;
      if (path === null) delete sanitized[key];
      else sanitized[key] = path;
    }
  }
  return sanitized;
}

type CaptureResultLike = {
  properties?: Record<string, unknown>;
  $set?: Record<string, unknown>;
  $set_once?: Record<string, unknown>;
};

/** PostHog's last hook before an event leaves: applies the sanitizer to every property bag. */
export function beforeSend<T extends CaptureResultLike | null>(result: T): T {
  if (!result) return result;
  if (result.properties) result.properties = sanitizeAnalyticsProperties(result.properties);
  if (result.$set) result.$set = sanitizeAnalyticsProperties(result.$set);
  if (result.$set_once) result.$set_once = sanitizeAnalyticsProperties(result.$set_once);
  return result;
}

// ── Link markers: internal traffic and campaigns ──────────────────────────────

// Campaign slugs: lowercase letters, digits and hyphens, at most 40 characters, with at
// least one letter (so a bare number, which could be a phone or account number, never
// passes). Carter picks the actual slugs later; the pattern is the allowlist.
const CAMPAIGN_SLUG = /^(?=.*[a-z])[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;

export function campaignSlug(value: string | null): string | null {
  if (value === null) return null;
  const slug = value.trim().toLowerCase();
  return CAMPAIGN_SLUG.test(slug) ? slug : null;
}

export interface LinkMarkers {
  /** true for `?internal=1`, false for `?internal=0`, null when absent. */
  readonly internal: boolean | null;
  /** The allowlisted value of `ref`, else of `utm_campaign`. */
  readonly campaign: string | null;
  /** The search string without `internal`, `ref` and `utm_*`. */
  readonly remainingSearch: string;
  readonly changed: boolean;
}

export function readLinkMarkers(search: string): LinkMarkers {
  const params = new URLSearchParams(search);
  const internalValue = params.get("internal");
  const internal = internalValue === "1" ? true : internalValue === "0" ? false : null;
  const campaign = campaignSlug(params.get("ref")) ?? campaignSlug(params.get("utm_campaign"));
  let changed = false;
  for (const key of [...new Set(params.keys())]) {
    if (key === "internal" || key === "ref" || key.toLowerCase().startsWith("utm_")) {
      params.delete(key);
      changed = true;
    }
  }
  const remaining = params.toString();
  return { internal, campaign, remainingSearch: remaining ? `?${remaining}` : "", changed };
}

/**
 * `?internal=1` marks this browser internal for good (a persisted super property,
 * `internal: true`, on every later event); `?internal=0` clears it. Every other browser
 * carries `internal: false`. The first accepted campaign is kept for the browser
 * (`campaign`, register_once). Attribution is passive: read from the link only, never
 * asked for. The markers then leave the address bar.
 */
function applyLinkMarkers() {
  const markers = readLinkMarkers(window.location.search);
  if (markers.internal !== null) posthog.register({ internal: markers.internal });
  posthog.register_once({ internal: false });
  if (markers.campaign) posthog.register_once({ campaign: markers.campaign });
  if (markers.changed) {
    const { pathname, hash } = window.location;
    // Keeps Next's history state, so the router does not treat it as a navigation.
    window.history.replaceState(window.history.state, "", `${pathname}${markers.remainingSearch}${hash}`);
  }
}

// ── PostHog setup and capture ─────────────────────────────────────────────────

export function analyticsKey(): string | null {
  if (typeof window === "undefined") return null;
  if (process.env.NODE_ENV === "development") return null;
  return process.env.NEXT_PUBLIC_POSTHOG_KEY || null;
}

let initialized = false;

/** Starts PostHog once, if a key is configured. Safe to call any number of times. */
export function initAnalytics(): boolean {
  if (initialized) return true;
  const key = analyticsKey();
  if (!key) return false;
  try {
    posthog.init(key, {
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
      save_campaign_params: false,
      before_send: beforeSend,
    });
    initialized = true;
    applyLinkMarkers();
  } catch {
    // Analytics must never break the page.
  }
  return initialized;
}

/** Sends one declared event with its sanitized properties. Never throws, never blocks. */
export function capture<E extends AnalyticsEvent>(event: E, properties?: EventProperties<E>): void {
  try {
    if (!initAnalytics()) return;
    const sanitized = sanitizeEventProperties(event, properties as Record<string, unknown> | undefined);
    if (sanitized === null) return;
    posthog.capture(event, sanitized);
  } catch {
    // Analytics must never break the page.
  }
}

/** A path-only pageview; the provider sends one per route change. */
export function capturePageview(pathname: string): void {
  try {
    if (!initAnalytics()) return;
    const path = analyticsPath(pathname);
    if (path !== null) posthog.capture("$pageview", { $current_url: path });
  } catch {
    // Analytics must never break the page.
  }
}

/** Test hook: lets a test start PostHog again. */
export function resetAnalyticsForTests() {
  initialized = false;
}

// ── Helpers the components call ──────────────────────────────────────────────

export function audienceOf(isGuest: boolean): AnalyticsAudience {
  return isGuest ? "guest" : "signed_in";
}

export function trackDocumentOpened(params: {
  collection: string;
  source: "chunk_card" | "reader_nav" | "saved" | "library";
  isGuest?: boolean;
}) {
  capture("document_opened", { audience: audienceOf(params.isGuest ?? false), collection: params.collection, surface: params.source });
}

export function trackPassageSaved(params: { collection: string; rank: number; isGuest: boolean }) {
  capture("passage_saved", { audience: audienceOf(params.isGuest), collection: params.collection, rank: params.rank });
}

export function trackPassageUnsaved(params: { collection: string; isGuest: boolean }) {
  capture("passage_unsaved", { audience: audienceOf(params.isGuest), collection: params.collection });
}

export function trackPassageExpanded(params: { collection: string; rank: number; isGuest: boolean }) {
  capture("passage_expanded", { audience: audienceOf(params.isGuest), collection: params.collection, rank: params.rank });
}

export function trackPassageCopied(params: { collection: string; isGuest: boolean }) {
  capture("passage_copied", { audience: audienceOf(params.isGuest), collection: params.collection });
}

export function trackExplanationOpened(params: { isGuest: boolean }) {
  capture("explanation_opened", { audience: audienceOf(params.isGuest) });
}

export function trackExternalSourceOpened(params: { surface: "result_card" | "reader_notice"; isGuest: boolean }) {
  capture("external_source_opened", { audience: audienceOf(params.isGuest), surface: params.surface });
}

export function trackCollectionToggled(params: {
  collection: string;
  enabled: boolean;
  focusedEligible: boolean;
  focusedSelected: boolean;
}) {
  capture("collection_toggled", {
    collection: params.collection,
    enabled: params.enabled,
    focused_eligible: params.focusedEligible,
    focused_selected: params.focusedSelected,
  });
}

type Quota = EventProperties<"quota_changed">["from"];

export function trackQuotaChanged(params: {
  from: number;
  to: number;
  focusedEligible: boolean;
  focusedSelected: boolean;
}) {
  capture("quota_changed", {
    from: params.from as Quota,
    to: params.to as Quota,
    focused_eligible: params.focusedEligible,
    focused_selected: params.focusedSelected,
  });
}

export function trackRateLimitHit(params: { limitType: "per_minute" | "daily" }) {
  capture("rate_limit_hit", { limit_type: params.limitType });
}

export function trackErrorOccurred(params: {
  page: "search" | "route" | "unknown";
  errorType: "auth_error" | "network_error" | "server_error" | "render_error";
}) {
  capture("error_occurred", { page: params.page, error_type: params.errorType });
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

export function trackFeedbackSubmitted(params: {
  category: "bug" | "content" | "feature" | "general";
  origin: "navigation" | "search_result" | "search_error" | "reader";
}) {
  capture("feedback_submitted", params);
}

type SignupReason = "limit" | "library" | "saved" | "history" | "notes" | "feature";

export function trackSignupPromptShown(reason: SignupReason) {
  capture("signup_prompt_shown", { reason });
}

export function trackSignupPromptClicked(reason: SignupReason) {
  capture("signup_prompt_clicked", { reason });
}

const SIGNUP_RECENT_MS = 30 * 60 * 1000;
const SIGNUP_SENT_PREFIX = "tc_analytics_signup_sent:";

/**
 * Counts a new account the first time this browser sees it signed in, if it was
 * created in the last half hour: one `signup_completed` per account, by email (after
 * the confirmation link) or by Google. The account's ID is only a local once-key in
 * this browser's storage; it is never sent.
 */
export function noteSignedInUser(user: {
  id: string;
  created_at?: string;
  app_metadata?: { provider?: string };
} | null | undefined, now = Date.now()) {
  try {
    if (!user?.created_at || !analyticsKey()) return;
    const created = Date.parse(user.created_at);
    if (!Number.isFinite(created) || now - created > SIGNUP_RECENT_MS || created - now > 60_000) return;
    const onceKey = `${SIGNUP_SENT_PREFIX}${user.id}`;
    if (window.localStorage.getItem(onceKey)) return;
    window.localStorage.setItem(onceKey, "1");
    const provider = user.app_metadata?.provider;
    capture("signup_completed", { method: provider === "email" || provider === "google" ? provider : "other" });
  } catch {
    // Analytics must never break the page.
  }
}

export function trackGuestClaim(result: "succeeded" | "auth_required" | "ownership_conflict" | "failed") {
  if (result === "succeeded") capture("guest_claim_succeeded", {});
  else capture("guest_claim_failed", { reason: result });
}

export function trackLibrarySearched(params: { hasResults: boolean; isGuest: boolean }) {
  capture("library_searched", { audience: audienceOf(params.isGuest), has_results: params.hasResults });
}
