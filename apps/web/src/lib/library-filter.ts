// The Library's search and collection, kept for the tab so they are still there on
// returning from a document, until the reader signs out.
// The guest Library keeps its own, so signing out never shows the account's search.
const KEYS = { account: "theocorpus-library-search", guest: "theocorpus-guest-library-search" };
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

export function clearLibraryFilter(): void {
  try { Object.values(KEYS).forEach((key) => sessionStorage.removeItem(key)); } catch { /* nothing was kept */ }
}
