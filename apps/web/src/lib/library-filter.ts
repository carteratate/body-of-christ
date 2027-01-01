// The Library's search and collection, kept for the tab so they are still there on
// returning from a document, until the reader signs out.
// The guest Library keeps its own, so signing out never shows the account's search.
const KEYS = { account: "theocorpus-library-search", guest: "theocorpus-guest-library-search" };
const OWNER_KEY = "theocorpus-library-search-owner";
const keyFor = (isGuest: boolean) => isGuest ? KEYS.guest : KEYS.account;

export interface LibraryFilter { query: string; collection: string }

export function readLibraryFilter(isGuest: boolean): LibraryFilter | null {
  if (typeof window === "undefined") return null;
  try {
    const parsed: unknown = JSON.parse(sessionStorage.getItem(keyFor(isGuest)) ?? "null");
    if (!parsed || typeof parsed !== "object") return null;
    const { query, collection } = parsed as Record<string, unknown>;
    return typeof query === "string" && typeof collection === "string" ? { query, collection } : null;
  } catch {
    return null;
  }
}

export function keepLibraryFilter(isGuest: boolean, search: LibraryFilter): void {
  try {
    if (search.query || search.collection !== "all") sessionStorage.setItem(keyFor(isGuest), JSON.stringify(search));
    else sessionStorage.removeItem(keyFor(isGuest));
  } catch {
    // Storage unavailable: the search still works, it just is not kept.
  }
}

/** Forgets the account's search when this tab last belonged to another account, whose session
 *  ended without a sign-out. Called before the Library is shown. */
export function claimLibraryFilter(userId: string): void {
  try {
    const owner = sessionStorage.getItem(OWNER_KEY);
    if (owner && owner !== userId) sessionStorage.removeItem(KEYS.account);
    sessionStorage.setItem(OWNER_KEY, userId);
  } catch { /* nothing was kept */ }
}

export function clearLibraryFilter(): void {
  try { Object.values(KEYS).forEach((key) => sessionStorage.removeItem(key)); } catch { /* nothing was kept */ }
}
