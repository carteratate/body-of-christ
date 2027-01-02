import {
  consumeSearchStream,
  type ChunkResult,
  type CollectionOutcome,
  type PassageVoice,
  type SearchOutcome,
  type SearchStreamCallbacks,
  type TextSource,
  type TextStatus,
} from "./search-stream";
import { excerptSourceUrl, READER_RESTRICTED_CODE, type ReaderAccess } from "./reader-access";
import type { Footnote } from "./footnotes";
import type { ScopeSelection } from "./collection-scopes";
import type { DocumentFacts, WorkInfo } from "./attribution";
import { withAbort } from "./with-abort";
import { withRestoreTimeout } from "./restore-timeout";
import { takeEarlyAnswer } from "./early-answers";
import type { ResultCardStyle } from "./result-card-style";
import {
  parseRedirect,
  parseTombstone,
  type PassageStatus,
  type Redirect,
  type RedirectedFrom,
  type Tombstone,
} from "./corpus-lifecycle";

export {
  type AttachedContext,
  type ChunkResult,
  type ChunkSource,
  type CollectionOutcome,
  type DeliveryOutcome,
  type PassageVoice,
  type SearchOutcome,
  type SearchStreamCallbacks,
  type TextSource,
  type TextStatus,
} from "./search-stream";

const API_URL = "";

/** `fetch` for a signed-in GET, which the page's head script may have made already. */
async function askEarly(path: string, token: string, init: RequestInit): Promise<Response> {
  const early = takeEarlyAnswer(path, token);
  const res = early && await withAbort(early, init.signal);
  // A refusal that asking again would not change is an answer. After any other failure the page
  // asks for itself, as it would have.
  return res && (res.ok || [403, 404, 410, 429].includes(res.status)) ? res : fetch(path, init);
}

export class ApiStatusError extends Error {
  constructor(readonly status: number) {
    super(`API error ${status}`);
  }
}

/** A signed-in JSON call whose every failure status is the same "API error". Endpoints
 *  that read a status or an error body make their own request. */
async function authedJson<T>(
  token: string,
  path: string,
  { method, body, signal }: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const ask = method ? fetch : (url: string, init: RequestInit) => askEarly(url, token, init);
  const res = await ask(`${API_URL}${path}`, {
    ...(method ? { method } : {}),
    headers: {
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      Authorization: `Bearer ${token}`,
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    ...(signal ? { signal } : {}),
  });
  if (!res.ok) throw new ApiStatusError(res.status);
  return res.json() as Promise<T>;
}

// ── V2 Search ──────────────────────────────────────────────────────────────

export interface SearchFilters {
  collections: string[];
  translation?: string;
  /** Per collection, the genres and issuers (5.1a) or documents (the work filter)
   * searched; absent is everything. */
  scopes?: Record<string, ScopeSelection>;
}

function reportSearchHttpFailure(status: number, callbacks: SearchStreamCallbacks): void {
  if (status === 401 || status === 403) {
    callbacks.onError(
      "Your session has expired. Sign in again to continue.",
      "auth_error",
      "authentication",
    );
    return;
  }
  if (status === 422) {
    callbacks.onError(
      "This search couldn't be submitted. Check the question and selected sources.",
      "invalid_request",
      "validation",
    );
    return;
  }
  callbacks.onError(
    "We couldn't complete this search. Try again.",
    "server_error",
    "server",
  );
}

export interface SearchSummaryV2 {
  id: string;
  query: string;
  filters: Record<string, unknown> | null;
  result_count: number | null;
  created_at: string;
  /** Set when the entry is a question page: its address. */
  question_slug?: string | null;
}

export interface SearchHistoryPage {
  searches: SearchSummaryV2[];
  next_cursor: string | null;
}

export interface SearchResultsResponse {
  search_id: string;
  query: string;
  filters: Record<string, unknown> | null;
  results: ChunkResult[];
  restore_status: "complete" | "results_unavailable";
  expected_result_count: number;
  delivery_outcome?: "complete" | "underfilled" | "minimum_floor" | null;
  outcome?: SearchOutcome | null;
  collection_outcomes?: Record<string, CollectionOutcome> | null;
}

// ── V2 Documents ───────────────────────────────────────────────────────────

export interface DocumentInfo {
  id: string;
  collection: string;
  title: string;
  author: string | null;
  year: number | null;
  translation?: string | null;
  metadata: Record<string, unknown> | null;
  chunk_count: number;
  /** Issue #265: "excerpt" documents have no reader; link to `source_url`. */
  reader_access?: ReaderAccess;
  source_url?: string | null;
  /** Corpus cleanup 2.4a: date, attribution, notes and credit, and the works inside
   *  the document with their own attribution. Absent from an older API. */
  facts?: DocumentFacts | null;
  works?: WorkInfo[];
  /** Corpus cleanup 4.3: how many texts of this document are read online instead. */
  held_count?: number;
  /** Corpus cleanup 4.4: the document-wide notes, shown in place of the facts' notes.
   *  Absent or null for a document no 4.4 publish has written. */
  overview_notes?: unknown;
}

export interface ReaderPassage {
  id: string;
  anchor: string;
  chapter_key: string;
  chapter_label: string;
  unit_label: string | null;
  reference: string | null;
  content: string;
  /** Corpus cleanup 2.4a; all optional. */
  language?: string | null;
  note?: string | null;
  work_key?: string | null;
  passage_author?: string | null;
  /** See ChunkSource.voice (corpus cleanup 2.4d). */
  voice?: PassageVoice | null;
  /** See PassageTextLabels (corpus cleanup 2.4f). */
  text_source?: TextSource | null;
  text_status?: TextStatus | null;
  official_latin_url?: string | null;
  /** Set only on a history passage: the ID of the current passage that replaced it. */
  superseded_by?: string | null;
  /** Headings marked inside the passage (issue #445); checked by `parseHeadings`. */
  headings?: unknown;
}

export interface ReaderChapter {
  document: DocumentInfo;
  chapter_key: string;
  chapter_label: string;
  passages: ReaderPassage[];
  prev_chapter_key: string | null;
  next_chapter_key: string | null;
  highlight_anchor: string | null;
  /** What the request named when the API followed a redirect from it (2.4a);
   *  `document` is then where it moved to, which may be another document. */
  redirected_from?: RedirectedFrom | null;
}

export interface TocEntry {
  chapter_key: string;
  chapter_label: string;
}

/** One heading of a document's contents tree (issue #250). Opening it loads
 *  `chapter_key` and, when set, scrolls to the passage `anchor`. */
export interface ContentsNode {
  key: string;
  kind: string;
  label: string;
  short_label: string;
  chapter_key: string;
  anchor: string | null;
  range_label: string | null;
  children: ContentsNode[];
}

/** A text of the document that is not on TheoCorpus at present (corpus cleanup 4.3):
 *  shown in its place with its heading and a link to read it online, never with text.
 *  It follows the passage `after_anchor`; both keys are null for one that comes first. */
export interface HeldText {
  key: string;
  label: string;
  heading: string;
  after_anchor: string | null;
  after_chapter_key: string | null;
  url: string;
}

export interface TocResponse {
  document: DocumentInfo;
  chapters: TocEntry[];
  /** The tree's roots; null or absent when the document has no current tree. */
  contents?: ContentsNode[] | null;
  /** Set when `contents` holds only the top of a long tree: how many nodes of each kind the
   *  whole tree has, and the nodes sent without their children. */
  contents_cut?: { counts: Record<string, number>; keys: string[] } | null;
  /** In reading order; absent from an older API, empty when the document holds none. */
  held_texts?: HeldText[];
}

// ── V2 Bookmarks ───────────────────────────────────────────────────────────

export interface BookmarkChunkInfo {
  content: string;
  source: {
    collection: string;
    document_title: string;
    author: string | null;
    reference: string | null;
    document_id: string;
    anchor: string | null;
    chapter_key: string | null;
    /** See ChunkSource.unit_label — a bookmarked Summa objection is a position
     *  Aquinas states in order to refute, and a bookmark is the longest-lived
     *  surface in the product. */
    unit_label?: string | null;
    /** See ChunkSource.reader_access (issue #265). */
    reader_access?: ReaderAccess | null;
    source_url?: string | null;
    source_credit?: string | null;
    /** See ChunkSource.facts (corpus cleanup 2.4a). */
    facts?: DocumentFacts | null;
    language?: string | null;
    passage_note?: string | null;
    passage_author?: string | null;
    /** See ChunkSource.voice (corpus cleanup 2.4d). */
    voice?: PassageVoice | null;
    /** See PassageTextLabels (corpus cleanup 2.4f). */
    text_source?: TextSource | null;
    text_status?: TextStatus | null;
    official_latin_url?: string | null;
    /** See ChunkSource.card (corpus cleanup 4.4); decoded by `parsePassageCard`. */
    card?: unknown;
  };
  /** See ChunkResult.footnotes (issue #279). */
  footnotes?: Footnote[];
  /** See ChunkResult.headings (issue #445); checked by `parseHeadings` where shown. */
  headings?: unknown;
}

export interface Bookmark {
  id: string;
  chunk_id: string;
  created_at: string;
  note: string | null;
  chunk: BookmarkChunkInfo | null;
  /** See ChunkResult.status (2.4a). The note is kept in every state. */
  status?: PassageStatus;
  tombstone?: Tombstone | null;
  redirect?: Redirect | null;
}

// ── V2 Preferences ─────────────────────────────────────────────────────────

export interface Preferences {
  preferred_translation: string;
  default_collections: string[];
  /** Stored from when readers chose an amount per collection; nothing here reads them. */
  default_quota?: number;
  last_standard_quota?: number;
  theme: "dark" | "light";
  /** Null after a guest claim that created the account's settings: this browser's own choice stands (lib/result-card-style.ts). */
  result_card_style?: ResultCardStyle | null;
}

export type SearchPreferenceDraft = Pick<
  Preferences,
  "preferred_translation" | "default_collections"
>;
export type GuestPreferenceDraft = SearchPreferenceDraft;

export async function streamSearch(
  token: string,
  query: string,
  filters: SearchFilters,
  callbacks: SearchStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/v1/search`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ query, filters }),
      signal,
    });
  } catch (err) {
    if ((err as DOMException).name === "AbortError") return;
    throw err;
  }

  if (!res.ok) {
    if (res.status === 429) {
      const retryAfter = res.headers.get("Retry-After");
      const body = await res.json().catch(() => ({})) as { detail?: unknown };
      const detail = typeof body.detail === "string" ? body.detail : "";
      const limitType = detail.toLowerCase().includes("daily") ? "daily" : "per_minute";
      callbacks.onRateLimit(retryAfter ? parseInt(retryAfter, 10) : null, limitType);
      return;
    }
    reportSearchHttpFailure(res.status, callbacks);
    return;
  }

  await consumeSearchStream(res.body!, callbacks, signal);
}

export async function streamGuestSearch(
  sessionToken: string,
  query: string,
  filters: SearchFilters,
  callbacks: SearchStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/v1/search/guest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, filters, session_token: sessionToken }),
      signal,
    });
  } catch (err) {
    if ((err as DOMException).name === "AbortError") return;
    throw err;
  }

  if (!res.ok) {
    if (res.status === 429) {
      const body = await res.json().catch(() => ({})) as { detail?: string };
      // Only trial_exhausted is final for the session. A network's daily cap
      // (guest_ip_limit) and a search still running that may be refunded
      // (trial_pending) pass, so they are rate limits, not the end of the trial.
      if ((body.detail ?? "") === "trial_exhausted") {
        callbacks.onError("trial_exhausted");
        return;
      }
      callbacks.onRateLimit(null, body.detail === "guest_ip_limit" ? "daily" : "per_minute");
      return;
    }
    reportSearchHttpFailure(res.status, callbacks);
    return;
  }

  await consumeSearchStream(res.body!, callbacks, signal);
}

export class GuestClaimHttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "GuestClaimHttpError";
  }
}

export async function claimGuestSession(
  token: string,
  sessionToken: string,
  savedChunkIds: string[],
  preferences?: GuestPreferenceDraft,
  signal?: AbortSignal,
): Promise<{ searches_imported: number; passages_saved: number; preferences: Preferences | null }> {
  const res = await fetch(`${API_URL}/v1/guest/claim`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({
      session_token: sessionToken,
      saved_chunk_ids: savedChunkIds,
      // An API from before the amount selector went refuses preferences without these two.
      preferences: preferences && { ...preferences, default_quota: 3, last_standard_quota: 3 },
    }),
    signal,
  });
  if (!res.ok) {
    let message = `API error ${res.status}`;
    try {
      const body = await res.json() as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {}
    throw new GuestClaimHttpError(res.status, message);
  }
  return res.json();
}

export async function getSearchHistoryPage(
  token: string,
  options: { cursor?: string; limit?: number; query?: string } = {},
): Promise<SearchHistoryPage> {
  const params = new URLSearchParams();
  if (options.cursor) params.set("cursor", options.cursor);
  if (options.limit) params.set("limit", String(options.limit));
  if (options.query?.trim()) params.set("q", options.query.trim());
  const query = params.toString();
  const data = await authedJson<SearchHistoryPage>(token, `/v1/searches${query ? `?${query}` : ""}`);
  return { searches: data.searches, next_cursor: data.next_cursor ?? null };
}

export async function deleteSearch(token: string, searchId: string): Promise<void> {
  const res = await fetch(`${API_URL}/v1/searches/${searchId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  // Deletion is intentionally idempotent on the client. The same history row
  // can be visible in both the desktop sidebar and the full History page.
  if (res.status === 404) return;
  if (!res.ok) throw new Error(`API error ${res.status}`);
}

export class SearchRestoreHttpError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = "SearchRestoreHttpError";
  }
}

export async function getSearchResults(
  token: string,
  searchId: string,
  signal?: AbortSignal,
  timeoutMs = 10_000,
): Promise<SearchResultsResponse> {
  return withRestoreTimeout(signal, timeoutMs, async (requestSignal) => {
    const res = await askEarly(`${API_URL}/v1/searches/${searchId}/results`, token, {
      headers: { Authorization: `Bearer ${token}` },
      signal: requestSignal,
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({})) as { detail?: unknown };
      const detail = typeof body.detail === "string" ? body.detail : `API error ${res.status}`;
      throw new SearchRestoreHttpError(res.status, detail);
    }
    return await res.json() as SearchResultsResponse;
  });
}

function readerHeaders(token: string, guestToken?: string): HeadersInit {
  return guestToken
    ? { "x-theocorpus-guest-token": guestToken }
    : { Authorization: `Bearer ${token}` };
}

/** The API refused an excerpt-only document's full text (issue #265). */
export class ReaderRestrictedError extends Error {
  constructor(readonly sourceUrl: string | null) {
    super("Reader restricted");
    this.name = "ReaderRestrictedError";
  }
}

/** The document or passage the reader asked for was removed (2.4a): 410 with its
 *  tombstone, which the reader shows in place of the text. */
export class ReaderRemovedError extends Error {
  constructor(readonly tombstone: Tombstone) {
    super("Reader removed");
    this.name = "ReaderRemovedError";
  }
}

/** The document or passage the reader asked for moved (2.4a): 404 with where to. */
export class ReaderMovedError extends Error {
  constructor(readonly redirect: Redirect) {
    super("Reader moved");
    this.name = "ReaderMovedError";
  }
}

async function throwReaderFailure(res: Response): Promise<never> {
  if (res.status === 410 || res.status === 404) {
    const body = await res.clone().json().catch(() => null) as Record<string, unknown> | null;
    if (res.status === 410 && body?.detail === "removed") {
      const tombstone = parseTombstone(body.tombstone);
      if (tombstone) throw new ReaderRemovedError(tombstone);
    }
    if (res.status === 404 && body?.detail === "moved") {
      const redirect = parseRedirect(body.redirect);
      if (redirect) throw new ReaderMovedError(redirect);
    }
  }
  if (res.status === 403) {
    const body = await res.json().catch(() => null) as { detail?: unknown } | null;
    const detail = body?.detail as { code?: unknown; source_url?: unknown } | undefined;
    if (detail && detail.code === READER_RESTRICTED_CODE) {
      throw new ReaderRestrictedError(excerptSourceUrl({ reader_access: "excerpt", source_url: detail.source_url as string | null }));
    }
  }
  throw new Error(`API error ${res.status}`);
}

/** `contents: "top"` leaves out the lower levels of a very long contents tree. */
export async function getToc(
  token: string, docId: string, signal?: AbortSignal, guestToken?: string, contents: "all" | "top" = "all",
): Promise<TocResponse> {
  const res = await askEarly(`${API_URL}/v1/documents/${docId}/toc${contents === "top" ? "?contents=top" : ""}`, token, {
    headers: readerHeaders(token, guestToken),
    signal,
  });
  if (!res.ok) await throwReaderFailure(res);
  return res.json() as Promise<TocResponse>;
}

export async function getReaderChapter(
  token: string,
  docId: string,
  opts: { anchor?: string; chapter?: string; signal?: AbortSignal; guestToken?: string },
): Promise<ReaderChapter> {
  const params = new URLSearchParams();
  if (opts.anchor) params.set("anchor", opts.anchor);
  if (opts.chapter) params.set("chapter", opts.chapter);
  const qs = params.toString();
  const res = await askEarly(`${API_URL}/v1/documents/${docId}/reader${qs ? `?${qs}` : ""}`, token, {
    headers: readerHeaders(token, opts.guestToken),
    signal: opts.signal,
  });
  if (!res.ok) await throwReaderFailure(res);
  return res.json() as Promise<ReaderChapter>;
}

// ── Reading progress ───────────────────────────────────────────────────────

export interface ReadingProgress {
  document_id: string;
  chapter_key: string;
  chapter_label: string;
  anchor: string | null;
  updated_at: string;
  collection: string;
  document_title: string;
  author: string | null;
  translation?: string | null;
  /** "removed" (with the tombstone) only on the single-document GET (2.4a). */
  status?: "current" | "removed";
  tombstone?: Tombstone | null;
}

export async function listReadingProgress(token: string, limit = 6, signal?: AbortSignal): Promise<ReadingProgress[]> {
  const data = await authedJson<{ items: ReadingProgress[] }>(token, `/v1/reading-progress?limit=${limit}`, { signal });
  return data.items;
}

export async function getReadingProgress(
  token: string,
  docId: string,
  signal?: AbortSignal,
): Promise<ReadingProgress | null> {
  const res = await askEarly(`${API_URL}/v1/reading-progress/${docId}`, token, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json() as Promise<ReadingProgress>;
}

export async function putReadingProgress(
  token: string,
  docId: string,
  chapterKey: string,
  anchor?: string | null,
): Promise<ReadingProgress> {
  return authedJson(token, `/v1/reading-progress/${docId}`, {
    method: "PUT",
    body: { chapter_key: chapterKey, anchor: anchor ?? null },
  });
}

// ── Product feedback ───────────────────────────────────────────────────────

export type ProductFeedbackCategory = "bug" | "content" | "feature" | "general";

export interface ProductFeedbackInput {
  category: ProductFeedbackCategory;
  message: string;
  contact_allowed: boolean;
  route?: string;
  viewport_width?: number;
  viewport_height?: number;
  search_id?: string;
  chunk_id?: string;
  document_id?: string;
  error_code?: "auth_error" | "invalid_request" | "network_error" | "rate_limit" | "restore_not_found" | "restore_unavailable" | "server_error" | "stream_interrupted" | "unknown";
}

export async function submitProductFeedback(
  token: string | null,
  input: ProductFeedbackInput,
): Promise<{ feedback_id: string }> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_URL}/v1/product-feedback`, {
    method: "POST",
    headers,
    body: JSON.stringify(input),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({})) as { detail?: string };
    throw new Error(body.detail ?? `API error ${res.status}`);
  }
  return res.json() as Promise<{ feedback_id: string }>;
}

const BOOKMARKS_CACHE_TTL_MS = 30_000;
const BOOKMARK_REQUEST_TIMEOUT_MS = 10_000;
const bookmarkMutations = new Map<string, Set<Promise<unknown>>>();

/** Identifies the signed-in user behind a token, so caches survive token refreshes. */
export function userScope(token: string): string {
  try {
    const payload = token.split(".")[1];
    if (!payload) return `token:${token}`;
    const normalized = payload.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
    const subject = (JSON.parse(atob(padded)) as { sub?: unknown }).sub;
    return typeof subject === "string" && subject ? `user:${subject}` : `token:${token}`;
  } catch {
    return `token:${token}`;
  }
}

async function fetchBookmarkEndpoint(url: string, { early, ...init }: RequestInit & { early?: string } = {}): Promise<Response> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), BOOKMARK_REQUEST_TIMEOUT_MS);
  try {
    const request = { ...init, signal: controller.signal };
    return await (early ? askEarly(url, early, request) : fetch(url, request));
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error("Bookmark request timed out. Please try again.");
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function trackBookmarkMutation<T>(token: string, mutation: Promise<T>): Promise<T> {
  const scope = userScope(token);
  let active = bookmarkMutations.get(scope);
  if (!active) {
    active = new Set();
    bookmarkMutations.set(scope, active);
  }
  active.add(mutation);
  bookmarkChanges += 1;
  const cleanup = () => {
    active.delete(mutation);
    if (active.size === 0) bookmarkMutations.delete(scope);
    invalidateBookmarksCache(token);
  };
  void mutation.then(cleanup, cleanup);
  return mutation;
}

export async function getBookmarks(token: string, forceRefresh = false): Promise<Bookmark[]> {
  const scope = userScope(token);
  const activeMutations = bookmarkMutations.get(scope);
  if (activeMutations?.size) {
    await Promise.allSettled([...activeMutations]);
    return getBookmarks(token, forceRefresh);
  }
  if (bookmarksCacheScope !== scope || forceRefresh) {
    invalidateBookmarksCache();
    bookmarksCacheScope = scope;
  }
  if (bookmarksCache && Date.now() - bookmarksCacheUpdatedAt < BOOKMARKS_CACHE_TTL_MS) return bookmarksCache;
  if (bookmarksRequest && bookmarksRequestScope === scope) return bookmarksRequest;
  const generation = bookmarksCacheGeneration;
  const request = fetchBookmarks(token).then((bookmarks) => {
    if (bookmarksCacheScope === scope && bookmarksCacheGeneration !== generation) {
      if (bookmarksRequest === request) {
        bookmarksRequest = null;
        bookmarksRequestScope = null;
      }
      return getBookmarks(token);
    }
    if (bookmarksCacheScope === scope) {
      bookmarksCache = bookmarks;
      bookmarksCacheUpdatedAt = Date.now();
    }
    return bookmarks;
  });
  bookmarksRequest = request;
  bookmarksRequestScope = scope;
  try {
    return await request;
  } finally {
    if (bookmarksRequest === request) {
      bookmarksRequest = null;
      bookmarksRequestScope = null;
    }
  }
}

/** Which passages are saved: bookmark IDs by passage ID, without the passages. */
export async function getBookmarkIds(token: string): Promise<Record<string, string>> {
  const active = bookmarkMutations.get(userScope(token));
  if (active?.size) {
    await Promise.allSettled([...active]);
    return getBookmarkIds(token);
  }
  const changes = bookmarkChanges;
  const res = await fetchBookmarkEndpoint(`${API_URL}/v1/bookmarks/ids`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  // An API from before this endpoint: only its changes by bookmark ID match the address.
  if (res.status === 404 || res.status === 405) {
    return Object.fromEntries((await getBookmarks(token)).map((b) => [b.chunk_id, b.id]));
  }
  if (!res.ok) throw new Error(`API error ${res.status}`);
  const { bookmarks } = await res.json() as { bookmarks: { id: string; chunk_id: string }[] };
  // A passage saved or removed meanwhile may be missing from this answer.
  if (changes !== bookmarkChanges) return getBookmarkIds(token);
  return Object.fromEntries(bookmarks.map((b) => [b.chunk_id, b.id]));
}

/** Counts saves and removals as they start. */
let bookmarkChanges = 0;
let bookmarksCache: Bookmark[] | null = null;
let bookmarksRequest: Promise<Bookmark[]> | null = null;
let bookmarksCacheScope: string | null = null;
let bookmarksRequestScope: string | null = null;
let bookmarksCacheGeneration = 0;
let bookmarksCacheUpdatedAt = 0;

async function fetchBookmarks(token: string): Promise<Bookmark[]> {
  const res = await fetchBookmarkEndpoint(`${API_URL}/v1/bookmarks`, {
    early: token,
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  const data = await res.json() as { bookmarks: Bookmark[] };
  return data.bookmarks;
}

export function invalidateBookmarksCache(token?: string): void {
  if (token && bookmarksCacheScope !== userScope(token)) return;
  bookmarksCache = null;
  bookmarksCacheUpdatedAt = 0;
  bookmarksRequest = null;
  bookmarksRequestScope = null;
  bookmarksCacheGeneration += 1;
}

/** The account keeps as many passages as it can; the message says so, in the API's words. */
export class SavedPassagesFullError extends Error {}

/** What to tell a reader whose save did not go through. */
export function saveFailureMessage(error: unknown): string {
  return error instanceof SavedPassagesFullError ? error.message : "Couldn't save. Try again.";
}

export async function addBookmark(token: string, chunkId: string): Promise<{ id: string; created_at: string }> {
  invalidateBookmarksCache(token);
  return trackBookmarkMutation(token, (async () => {
    const res = await fetchBookmarkEndpoint(`${API_URL}/v1/bookmarks`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ chunk_id: chunkId }),
    });
    if (res.status === 409) {
      const { detail } = await res.json().catch(() => ({})) as { detail?: unknown };
      if (typeof detail === "string") throw new SavedPassagesFullError(detail);
    }
    if (!res.ok) throw new Error(`API error ${res.status}`);
    return res.json() as Promise<{ id: string; chunk_id: string; created_at: string }>;
  })());
}

export async function removeBookmark(token: string, bookmarkId: string): Promise<void> {
  invalidateBookmarksCache(token);
  return trackBookmarkMutation(token, (async () => {
    const res = await fetchBookmarkEndpoint(`${API_URL}/v1/bookmarks/${bookmarkId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error(`API error ${res.status}`);
  })());
}

export async function updateBookmarkNote(
  token: string,
  bookmarkId: string,
  note: string | null,
): Promise<void> {
  invalidateBookmarksCache(token);
  return trackBookmarkMutation(token, (async () => {
    const res = await fetchBookmarkEndpoint(`${API_URL}/v1/bookmarks/${bookmarkId}`, {
      method: "PATCH",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ note }),
    });
    if (!res.ok) throw new Error(`Failed to update note: ${res.status}`);
  })());
}

export async function submitLabel(
  token: string,
  chunkId: string,
  label: "up" | "down",
  searchId: string,
): Promise<void> {
  const res = await fetch(`${API_URL}/v1/labels`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ chunk_id: chunkId, label, search_id: searchId }),
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
}

export class WrongPasswordError extends Error {}

/** Decide, once, about a password the account had before its first sign-in with Google:
 *  keep it by entering it, or remove it. */
export async function decideOnPassword(token: string, decision: { action: "keep"; password: string } | { action: "remove" }): Promise<void> {
  const res = await fetch(`${API_URL}/v1/account/password`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify(decision),
  });
  if (res.status === 403) throw new WrongPasswordError();
  // Removed from another device, which ended this session: loading the page again shows that.
  if (res.status === 401) return;
  if (!res.ok) throw new Error(`API error ${res.status}`);
}

export async function getPreferences(token: string): Promise<Preferences> {
  return authedJson(token, "/v1/preferences");
}

export async function updatePreferences(token: string, update: Partial<Preferences>): Promise<Preferences> {
  return authedJson(token, "/v1/preferences", { method: "PUT", body: update });
}

// ── V2 Sources ─────────────────────────────────────────────────────────────

export interface SourceDocument {
  id: string;
  collection: string;
  title: string;
  author: string | null;
  year: number | null;
  translation: string | null;
  metadata: Record<string, unknown> | null;
  chunk_count: number;
  /** Issue #265: an "excerpt" document is listed but links to `source_url`. */
  reader_access?: ReaderAccess;
  source_url?: string | null;
  /** Corpus cleanup 2.4b reads these when the API sends them; /sources does not yet. */
  facts?: DocumentFacts | null;
  /** Corpus cleanup 4.3: how many texts of this document are read online instead. */
  held_count?: number;
  /** Public /library only: a visitor without an account may open it in the reader
   *  (public domain and full text). The API enforces the same rule on every read. */
  open_to_guests?: boolean;
  /** See DocumentInfo.overview_notes (4.4). The row of an excerpt-only document, whose
   *  overview answers 403, shows them. */
  overview_notes?: unknown;
}

export async function getSources(token: string): Promise<SourceDocument[]> {
  if (sourcesCache) return sourcesCache;
  if (sourcesRequest) return sourcesRequest;
  sourcesRequest = fetchSources(token);
  try {
    sourcesCache = await sourcesRequest;
    return sourcesCache;
  } finally {
    sourcesRequest = null;
  }
}

let sourcesCache: SourceDocument[] | null = null;
let sourcesRequest: Promise<SourceDocument[]> | null = null;

/** Without the metadata no page reads; an older API sends it all. */
const SOURCES_PATH = "/v1/sources?metadata=library";

async function fetchSources(token: string): Promise<SourceDocument[]> {
  const data = await authedJson<{ sources: SourceDocument[] }>(token, SOURCES_PATH);
  return data.sources;
}

let publicLibraryCache: SourceDocument[] | null = null;
let publicLibraryRequest: Promise<SourceDocument[]> | null = null;

/**
 * The Library's catalogue for a visitor without an account (`GET /v1/library`, a
 * narrower contract than /v1/sources). Fetched once a page load, and only by the
 * guest Library page.
 */
export async function getPublicLibrary(): Promise<SourceDocument[]> {
  if (publicLibraryCache) return publicLibraryCache;
  if (!publicLibraryRequest) {
    publicLibraryRequest = (async () => {
      const page = globalThis as typeof globalThis & { __guestLibrary?: Promise<Response | undefined> };
      const early = page.__guestLibrary;
      delete page.__guestLibrary; // once: a retry asks again
      const res = await early ?? await fetch(`${API_URL}/v1/library`);
      if (!res.ok) throw new Error(`API error ${res.status}`);
      const data = await res.json() as { sources: SourceDocument[] };
      return data.sources;
    })();
  }
  try {
    const sources = await publicLibraryRequest;
    // An empty list is not kept, so the Library's "Try again" asks again.
    if (sources.length > 0) publicLibraryCache = sources;
    return sources;
  } finally {
    publicLibraryRequest = null;
  }
}

/** The Bible translations a search can use now (`GET /v1/bible-translations`, public). */
export async function getBibleTranslations(): Promise<string[]> {
  const res = await fetch(`${API_URL}/v1/bible-translations`);
  if (!res.ok) throw new Error(`API error ${res.status}`);
  const data = await res.json() as { translations?: unknown };
  if (!Array.isArray(data.translations)) throw new Error("API error: no translations");
  return data.translations.filter((code): code is string => typeof code === "string");
}

// ── V2 Evaluate (Custom Source Scores) ────────────────────────────────────

export class EvaluateRateLimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EvaluateRateLimitError";
  }
}

export interface CollectionScore {
  collection: string;
  score: number;
}

export interface EvaluateResponse {
  query: string;
  remaining: number;
  scores: CollectionScore[];
}

export async function evaluateCollections(
  token: string,
  query: string,
): Promise<EvaluateResponse> {
  const res = await fetch(`${API_URL}/v1/evaluate`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) {
    if (res.status === 429) {
      throw new EvaluateRateLimitError("Daily evaluation limit reached");
    }
    const error = await res.json().catch(() => ({}));
    throw new Error(
      (error as { detail?: string }).detail ?? `API error ${res.status}`,
    );
  }
  return res.json() as Promise<EvaluateResponse>;
}

interface ExplainCallbacks {
  onExplanation: (collection: string, explanation: string) => void;
  onDone: () => void;
  onError: (message: string) => void;
}

export async function streamExplanations(
  token: string,
  query: string,
  scores: CollectionScore[],
  callbacks: ExplainCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/v1/evaluate/explain`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ query, scores }),
      signal,
    });
  } catch {
    if (signal?.aborted) return;
    callbacks.onError("Explanation stream failed");
    return;
  }

  if (!res.ok || !res.body) {
    callbacks.onError("Explanation stream failed");
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";

      for (const part of parts) {
        const lines = part.trim().split("\n");
        let event = "";
        let data = "";
        for (const line of lines) {
          if (line.startsWith("event: ")) event = line.slice(7).trim();
          if (line.startsWith("data: ")) data = line.slice(6).trim();
        }
        if (event === "explanation" && data) {
          try {
            const parsed = JSON.parse(data) as { collection: string; explanation: string };
            callbacks.onExplanation(parsed.collection, parsed.explanation);
          } catch { /* malformed line — skip */ }
        } else if (event === "done") {
          callbacks.onDone();
          return;
        } else if (event === "error" && data) {
          try {
            const parsed = JSON.parse(data) as { message?: string };
            callbacks.onError(parsed.message ?? "Explanation failed");
          } catch {
            callbacks.onError("Explanation failed");
          }
          return;
        }
      }
    }
    callbacks.onDone();
  } catch {
    if (signal?.aborted) return;
    callbacks.onError("Explanation stream interrupted");
  }
}

// ── Question pages ────────────────────────────────────────────────────────

/** A question page: a question, the passages chosen for it, read live from the corpus by
 *  the API, and each one's reason as its `explanation`. No scores: it is not a search. */
export interface QuestionContent {
  /** Permanent, unlike the address; analytics and history name the question by it. */
  id: string;
  slug: string;
  question: string;
  description: string;
  results: ChunkResult[];
  /** The passage the page opens with, if any. */
  expanded_chunk_id: string | null;
}

/** The page's content, or null when the API has none under this address (404). Other
 *  failures throw. Public. */
export async function getQuestion(slug: string, signal?: AbortSignal): Promise<QuestionContent | null> {
  const res = await fetch(`${API_URL}/v1/examples/${encodeURIComponent(slug)}`, { signal });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return await res.json() as QuestionContent;
}

/** Put the page in the reader's search history. Safe to repeat: a question has one entry. */
export async function recordQuestionVisit(token: string, questionId: string): Promise<void> {
  const res = await fetch(`${API_URL}/v1/questions/${encodeURIComponent(questionId)}/visit`, {
    method: "POST", headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
}
