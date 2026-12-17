/**
 * The pure rules behind analytics privacy, with no PostHog import, so the middleware
 * and the auth callback can use them too. See `lib/analytics.ts`.
 */

// ── Paths ─────────────────────────────────────────────────────────────────────

// Every page the app has. Any other path is reported as "/other", so nothing typed
// into an address bar (an email, a search) can reach analytics through a URL.
const KNOWN_PATHS = new Set([
  "/", "/about", "/about/sources", "/auth/callback", "/bookmarks", "/chat", "/discover",
  "/feedback", "/guest/about", "/guest/about/sources", "/guest/feedback", "/guest/sources",
  "/history", "/login", "/onboarding-preview", "/privacy", "/search", "/search/guest",
  "/settings", "/signup", "/sources", "/update-password",
]);

/** A URL's route template: a known page's path, a reader page without its document, or "/other". */
export function analyticsPath(url: string): string {
  let pathname: string;
  try {
    pathname = new URL(url, "https://theo-corpus.com").pathname;
  } catch {
    return "/other";
  }
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (KNOWN_PATHS.has(path)) return path;
  if (/^\/reader\/guest\/[^/]+$/.test(path)) return "/reader/guest/[id]";
  if (/^\/reader\/[^/]+$/.test(path) && path !== "/reader/guest") return "/reader/[id]";
  return "/other";
}

// ── Link markers: internal traffic and campaigns ──────────────────────────────

// Campaign slugs: lowercase letters, digits and hyphens, at most 40 characters, with at
// least one letter (so a bare number, which could be a phone or account number, never
// passes). Carter picks the actual slugs later; the pattern is the allowlist.
const CAMPAIGN_SLUG = /^(?=.*[a-z])[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;

// Values that look like an identifier rather than a campaign name are refused, so a
// document or account ID pasted into `?ref=` never becomes a property on every event:
// a UUID, an 8+ character run of hex letters and digits that contains a digit, or 5+
// digits in a row (a 4-digit year, as in `parish-2026`, is fine).
const UUID = /[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}/;
const HEX_ID = /[0-9a-f]{8,}/g;
const LONG_NUMBER = /\d{5,}/;

function looksLikeId(slug: string): boolean {
  if (UUID.test(slug) || LONG_NUMBER.test(slug)) return true;
  return (slug.match(HEX_ID) ?? []).some((run) => /\d/.test(run));
}

export function campaignSlug(value: string | null): string | null {
  if (value === null) return null;
  const slug = value.trim().toLowerCase();
  return CAMPAIGN_SLUG.test(slug) && !looksLikeId(slug) ? slug : null;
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
 * The markers a server redirect carries to its target, validated: `internal` (0 or 1)
 * and an allowlisted campaign as `ref`. Nothing else from the original URL.
 */
export function carriedLinkMarkers(search: string): [string, string][] {
  const markers = readLinkMarkers(search);
  const carried: [string, string][] = [];
  if (markers.internal !== null) carried.push(["internal", markers.internal ? "1" : "0"]);
  if (markers.campaign) carried.push(["ref", markers.campaign]);
  return carried;
}

// ── New accounts ──────────────────────────────────────────────────────────────

/**
 * The auth callback sets this short-lived cookie when it has just confirmed a new
 * account (an email confirmation link, or a Google sign-in that created the account).
 * Its value is the method only; the browser sends `signup_completed` and deletes it.
 */
export const SIGNUP_COOKIE = "tc_signup_completed";
/** This browser's record of the account whose signup it counted: a one-way hash of the
 *  account id, read only by the auth callback and never sent to analytics. */
export const SIGNUP_SEEN_COOKIE = "tc_signup_seen";
export type SignupMethod = "email" | "google";

const CONFIRMATION_WINDOW_MS = 10 * 60 * 1000;
const FIRST_SIGN_IN_MS = 60 * 1000;

function time(stamp: string | null | undefined): number {
  return stamp ? Date.parse(stamp) : NaN;
}

/**
 * Which new-account signup, if any, a callback's freshly exchanged session confirms.
 * Each sign-in moves `last_sign_in_at` forward, so it sits next to the moment the
 * account was made only on the account's first sign-in: `created_at` for Google, the
 * confirmation (`email_confirmed_at`) for email. A returning sign-in, however soon
 * after signing up, is never counted again.
 */
export function confirmedSignupMethod(
  user: {
    created_at?: string | null;
    email_confirmed_at?: string | null;
    last_sign_in_at?: string | null;
  } | null | undefined,
  flow: string | null,
  now = Date.now(),
): SignupMethod | null {
  if (!user) return null;
  const lastSignIn = time(user.last_sign_in_at);
  const firstSignInAfter = (stamp: string | null | undefined) => {
    const made = time(stamp);
    return Number.isFinite(made) && Number.isFinite(lastSignIn)
      && lastSignIn >= made - 1000 && lastSignIn - made <= FIRST_SIGN_IN_MS;
  };
  if (flow === "google") return firstSignInAfter(user.created_at) ? "google" : null;
  // Email: the confirmation link just followed confirmed the address and signed in.
  const confirmed = time(user.email_confirmed_at);
  return Number.isFinite(confirmed) && Math.abs(now - confirmed) <= CONFIRMATION_WINDOW_MS
    && firstSignInAfter(user.email_confirmed_at)
    ? "email"
    : null;
}

/** Whether a guest claim moved the trial into the account. A repeat claim (a second tab)
 *  imports no searches. Saved passages are not counted: the API reports the ids the client
 *  sent, not the ones it inserted, and every saved passage came from a trial search. */
export function claimMovedWork(claim: { searches_imported?: number | null; passages_saved?: number | null }): boolean {
  return (claim.searches_imported ?? 0) > 0;
}
