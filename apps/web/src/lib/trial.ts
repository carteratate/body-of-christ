import type { GuestPreferenceDraft } from "./api";
import {
  createSearchDraft,
  DEFAULT_GUEST_SEARCH_PREFERENCES,
  type SearchDraftInitial,
} from "./search-draft";

const TOKEN_KEY = "tc_guest_session";
const COUNT_KEY = "tc_guest_search_count";
const SAVED_KEY = "tc_guest_saved_chunks";
/** The sessionStorage key holding this tab's current guest search. */
export const CURRENT_RESULTS_KEY = "theocorpus-guest-current-results";
/** Prefix of the keys that keep this browser's completed guest searches, one key each,
 *  so a guest can open them again. */
export const GUEST_SEARCH_PREFIX = "theocorpus-guest-search:";
const PREFERENCES_KEY = "tc_guest_preferences:v1";
export const GUEST_SEARCH_LIMIT = 3;

export function getGuestPreferenceDraft(): GuestPreferenceDraft {
  if (typeof window === "undefined") return { ...DEFAULT_GUEST_SEARCH_PREFERENCES };
  try {
    const value = JSON.parse(window.localStorage.getItem(PREFERENCES_KEY) ?? "null") as unknown;
    const initial = value !== null && typeof value === "object" && !Array.isArray(value)
      ? value as SearchDraftInitial
      : {};
    return createSearchDraft(initial).preferences!;
  } catch {
    return { ...DEFAULT_GUEST_SEARCH_PREFERENCES, default_collections: [...DEFAULT_GUEST_SEARCH_PREFERENCES.default_collections] };
  }
}

export function saveGuestPreferenceDraft(preferences: GuestPreferenceDraft): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(PREFERENCES_KEY, JSON.stringify(preferences));
  } catch {}
}

export function clearGuestPreferenceDraft(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(PREFERENCES_KEY);
  } catch {}
}

function encodeToken(bytes: Uint8Array): string {
  let binary = "";
  bytes.forEach((value) => { binary += String.fromCharCode(value); });
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export function getGuestSessionToken(): string {
  if (typeof window === "undefined") return "";
  const existing = window.localStorage.getItem(TOKEN_KEY);
  if (existing && existing.length >= 32) return existing;
  const bytes = new Uint8Array(32);
  window.crypto.getRandomValues(bytes);
  const token = encodeToken(bytes);
  window.localStorage.setItem(TOKEN_KEY, token);
  return token;
}

export function peekGuestSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  const token = window.localStorage.getItem(TOKEN_KEY);
  return token && token.length >= 32 ? token : null;
}

/**
 * A short tag naming the current guest session, stored with each kept search so a
 * search is shown only to the session that ran it. A hash, not the token: the token is
 * the guest's credential and is kept only where it already is. Null without a session.
 */
export function peekGuestSessionTag(): string | null {
  const token = peekGuestSessionToken();
  if (!token) return null;
  // Two FNV-1a passes with different offsets: a label, not a secret.
  let a = 0x811c9dc5;
  let b = 0x01000193 ^ 0x5bd1e995;
  for (let i = 0; i < token.length; i += 1) {
    const c = token.charCodeAt(i);
    a = Math.imul(a ^ c, 0x01000193) >>> 0;
    b = Math.imul(b ^ c, 0x01000193) >>> 0;
  }
  return a.toString(16).padStart(8, "0") + b.toString(16).padStart(8, "0");
}

export function getGuestSearchCount(): number {
  if (typeof window === "undefined") return 0;
  const value = Number.parseInt(window.localStorage.getItem(COUNT_KEY) ?? "0", 10);
  return Number.isFinite(value) ? Math.max(0, Math.min(GUEST_SEARCH_LIMIT, value)) : 0;
}

/** A search's results are ready. `serverCount`, when the API sent one, is the session's
 *  searches it has counted, a search this tab left before its results included: the
 *  count becomes the larger of it and the count so far, so searches finishing out of
 *  order never push it past what the API counted. Without one, add this search. The API
 *  alone decides whether another search may run. */
export function markGuestSearchCompleted(serverCount?: number): number {
  if (typeof window === "undefined") return 0;
  const local = getGuestSearchCount();
  const count = Math.min(GUEST_SEARCH_LIMIT, serverCount === undefined ? local + 1 : Math.max(local, serverCount));
  window.localStorage.setItem(COUNT_KEY, String(count));
  return count;
}

/** The server refused a search as over the trial: this browser has none left, whatever
 *  it counted (another tab may have spent them). */
export function markGuestSearchesExhausted(): number {
  if (typeof window === "undefined") return GUEST_SEARCH_LIMIT;
  try {
    window.localStorage.setItem(COUNT_KEY, String(GUEST_SEARCH_LIMIT));
  } catch {}
  return GUEST_SEARCH_LIMIT;
}

export function getGuestSavedChunkIds(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const value = JSON.parse(window.localStorage.getItem(SAVED_KEY) ?? "[]");
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string").slice(0, 100) : [];
  } catch {
    return [];
  }
}

export function toggleGuestSavedChunk(chunkId: string): boolean {
  const saved = new Set(getGuestSavedChunkIds());
  if (saved.has(chunkId)) saved.delete(chunkId);
  else saved.add(chunkId);
  window.localStorage.setItem(SAVED_KEY, JSON.stringify([...saved].slice(0, 100)));
  return saved.has(chunkId);
}

/** The localStorage names of this browser's kept guest searches. */
export function storedSearchKeys(): string[] {
  const keys: string[] = [];
  try {
    for (let i = 0; i < localStorage.length; i += 1) {
      const name = localStorage.key(i);
      if (name?.startsWith(GUEST_SEARCH_PREFIX)) keys.push(name);
    }
  } catch {}
  return keys;
}

export function clearGuestSession(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(COUNT_KEY);
    window.localStorage.removeItem(SAVED_KEY);
  } catch {}
  try {
    storedSearchKeys().forEach((name) => window.localStorage.removeItem(name));
  } catch {}
  clearGuestPreferenceDraft();
  try {
    window.sessionStorage.removeItem(CURRENT_RESULTS_KEY);
  } catch {}
}

/** "2 of 3 searches left", for a guest who has completed `used` searches. */
export function guestSearchesLeftLabel(used: number): string {
  const left = Math.max(0, GUEST_SEARCH_LIMIT - used);
  return left === 0
    ? "No trial searches left"
    : `${left} of ${GUEST_SEARCH_LIMIT} trial searches left`;
}
