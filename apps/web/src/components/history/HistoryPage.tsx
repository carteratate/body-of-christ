"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useAppContext } from "@/components/layout/AppContext";
import { Toast, useToast } from "@/components/common";
import { getSearchHistoryPage, type SearchSummaryV2 } from "@/lib/api";
import { HistorySearchRow } from "./HistorySearchRow";
import { groupSearchesByLocalDate } from "./historyGroups";
import { useSearchDeletion } from "./useSearchDeletion";
import { useRestorePrefetch } from "./useRestorePrefetch";
import { SearchField } from "@/components/common/SearchField";
import { HistoryRowsSkeleton, HistorySkeleton } from "@/components/common/PageSkeletons";

// AppShell loads the first page before any page renders, so on a full load of
// /history its list is moments old; refreshing it again would repeat the request.
const SEED_FRESH_MS = 10_000;

export function HistoryPage() {
  const {
    token,
    pendingSearch,
    activeSearchId,
    removeSearch,
    searches: shellSearches,
    searchHistoryCursor,
    searchHistoryLoadedAt,
  } = useAppContext();
  const seeded = searchHistoryLoadedAt !== null;
  // Arriving from elsewhere in the app, AppShell already holds the first page:
  // show it at once and refresh it in the background instead of a skeleton.
  const [searches, setSearches] = useState<SearchSummaryV2[]>(() => (seeded ? shellSearches : []));
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [nextCursor, setNextCursor] = useState<string | null>(() => (seeded ? searchHistoryCursor : null));
  const [loading, setLoading] = useState(!seeded);
  // Once the page has shown, later loads replace only its results: taking the search
  // box away mid-word would lose its focus and close a phone's keyboard.
  const [opened, setOpened] = useState(seeded);
  const [refreshing, setRefreshing] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const [revealedId, setRevealedId] = useState<string | null>(null);
  const { toast, showToast } = useToast();
  const requestGeneration = useRef(0);
  const appliedQueryRef = useRef("");
  // The query whose results are on screen; null while none are.
  const shownQueryRef = useRef<string | null>(seeded ? "" : null);
  const seedLoadedAtRef = useRef(searchHistoryLoadedAt);
  // When AppShell's list last loaded, and that list; see the merge effect below.
  const lastShellLoadRef = useRef(searchHistoryLoadedAt);
  const shellSearchesRef = useRef(shellSearches);
  // Searches deleted here while a refresh was in flight; its response predates
  // the delete and must not bring them back.
  const deletedIdsRef = useRef(new Set<string>());
  // Requests read the token through a ref so a routine token refresh does not
  // reload the page.
  const tokenRef = useRef(token);
  const signedIn = Boolean(token);
  const prefetch = useRestorePrefetch();

  useEffect(() => { tokenRef.current = token; }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => setAppliedQuery(query.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    appliedQueryRef.current = appliedQuery;
  }, [appliedQuery]);

  useEffect(() => {
    const requestToken = tokenRef.current;
    if (!signedIn || !requestToken) return;
    const seedLoadedAt = seedLoadedAtRef.current;
    seedLoadedAtRef.current = null;
    if (seedLoadedAt !== null && !appliedQuery && reloadKey === 0 && Date.now() - seedLoadedAt < SEED_FRESH_MS) return;
    const generation = ++requestGeneration.current;
    const requestedAt = Date.now();
    let alive = true;
    // Results already showing for this query stay up while they are refreshed;
    // a failed refresh keeps them rather than replacing them with an error.
    const background = shownQueryRef.current === appliedQuery;
    if (background) setRefreshing(true);
    else setLoading(true);
    setLoadingMore(false);
    setError(false);
    getSearchHistoryPage(requestToken, { query: appliedQuery || undefined })
      .then((page) => {
        if (!alive || generation !== requestGeneration.current) return;
        let next = page.searches.filter((search) => !deletedIdsRef.current.has(search.id));
        // AppShell may have reloaded after this request went out (a search
        // finished meanwhile). Its newer rows outrank this older response.
        if (!appliedQuery && (lastShellLoadRef.current ?? 0) > requestedAt) {
          const known = new Set(next.map((search) => search.id));
          const newest = next.length > 0 ? Date.parse(next[0].created_at) : -Infinity;
          const newer = shellSearchesRef.current.filter((search) =>
            !known.has(search.id)
            && !deletedIdsRef.current.has(search.id)
            && Date.parse(search.created_at) > newest);
          next = [...newer, ...next];
        }
        setSearches(next);
        setNextCursor(page.next_cursor);
        shownQueryRef.current = appliedQuery;
      })
      .catch(() => {
        if (!alive || generation !== requestGeneration.current || background) return;
        shownQueryRef.current = null;
        setError(true);
      })
      .finally(() => {
        if (!alive || generation !== requestGeneration.current) return;
        setLoading(false);
        setOpened(true);
        setRefreshing(false);
      });
    return () => { alive = false; };
  }, [signedIn, appliedQuery, reloadKey]);

  // A search can now finish while this page is open (it keeps running after the
  // search page unmounts). AppShell reloads its first page when one does; add
  // the rows that are new to this list, so the finished search and its Current
  // marker appear without a revisit. Older pages loaded here are kept. The
  // refresh above reads these refs, so a response it sent before that reload
  // cannot drop the new rows again.
  useEffect(() => {
    shellSearchesRef.current = shellSearches;
  }, [shellSearches]);
  useEffect(() => {
    if (!searchHistoryLoadedAt || searchHistoryLoadedAt === lastShellLoadRef.current) return;
    lastShellLoadRef.current = searchHistoryLoadedAt;
    if (appliedQueryRef.current || shownQueryRef.current !== "") return;
    setSearches((current) => {
      const known = new Set(current.map((search) => search.id));
      const fresh = shellSearches.filter((search) =>
        !known.has(search.id) && !deletedIdsRef.current.has(search.id));
      return fresh.length > 0 ? [...fresh, ...current] : current;
    });
  }, [searchHistoryLoadedAt, shellSearches]);

  useEffect(() => {
    if (!revealedId) return;
    function closeOutside(event: PointerEvent) {
      const row = (event.target as Element | null)?.closest?.("[data-history-row]");
      if (row?.getAttribute("data-history-row") !== revealedId) setRevealedId(null);
    }
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [revealedId]);

  function removeLocally(id: string) {
    deletedIdsRef.current.add(id);
    setRevealedId(null);
    setSearches((current) => current.filter((search) => search.id !== id));
  }

  function restoreLocally(search: SearchSummaryV2, index: number) {
    deletedIdsRef.current.delete(search.id);
    const currentQuery = appliedQueryRef.current.toLocaleLowerCase();
    if (currentQuery && !search.query.toLocaleLowerCase().includes(currentQuery)) {
      setReloadKey((key) => key + 1);
      return;
    }
    setSearches((current) => {
      if (current.some((item) => item.id === search.id)) return current;
      const next = [...current];
      next.splice(Math.min(index, next.length), 0, search);
      return next;
    });
  }

  const { deletingId, deleteById } = useSearchDeletion({
    searches,
    removeLocally,
    restoreLocally,
    // The page row is removed optimistically above. Once the API confirms the
    // deletion, update AppShell's sidebar cache in place instead of invalidating
    // this page and replacing it with a full loading skeleton.
    onSuccess: removeSearch,
    showToast,
    focusAfterRemove: (index) => {
      requestAnimationFrame(() => {
        const rows = document.querySelectorAll<HTMLElement>("#history-results [data-history-row] a");
        rows[Math.min(index, rows.length - 1)]?.focus();
        if (rows.length === 0) document.getElementById("history-search-input")?.focus();
      });
    },
    focusAfterRestore: (id) => {
      requestAnimationFrame(() => {
        const row = Array.from(document.querySelectorAll<HTMLElement>("#history-results [data-history-row]"))
          .find((item) => item.dataset.historyRow === id);
        row?.querySelector<HTMLElement>("a")?.focus();
      });
    },
  });

  async function loadMore() {
    // A refresh in flight would replace the list with its first page; continue
    // from its cursor once it lands rather than racing it.
    if (!token || !nextCursor || loadingMore || refreshing) return;
    const generation = requestGeneration.current;
    const queryAtRequest = appliedQueryRef.current;
    setLoadingMore(true);
    try {
      const page = await getSearchHistoryPage(token, {
        cursor: nextCursor,
        query: queryAtRequest || undefined,
      });
      if (generation !== requestGeneration.current || queryAtRequest !== appliedQueryRef.current) return;
      setSearches((current) => {
        const existing = new Set(current.map((search) => search.id));
        return [...current, ...page.searches.filter((search) => !existing.has(search.id))];
      });
      setNextCursor(page.next_cursor);
    } catch {
      if (generation === requestGeneration.current) showToast("Couldn't load more history.", "error");
    } finally {
      if (generation === requestGeneration.current) setLoadingMore(false);
    }
  }

  // The same functions from one render to the next, for the memoized rows.
  const closeRevealed = useCallback(() => setRevealedId(null), []);
  const deleteByIdRef = useRef(deleteById);
  useEffect(() => { deleteByIdRef.current = deleteById; });
  const deleteRow = useCallback((id: string) => void deleteByIdRef.current(id), []);

  const groups = useMemo(() => groupSearchesByLocalDate(searches), [searches]);

  if (!opened) return <HistorySkeleton />;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl px-4 py-5 sm:px-6 sm:py-7">
        <div className="mb-5">
          <h1 className="text-2xl font-semibold text-brand-primary">Search History</h1>
          <p className="mt-1 text-sm text-brand-muted">Return to previous questions and their sources.</p>
        </div>

        <SearchField
          id="history-search-input"
          className="mb-6"
          label="Search your history"
          value={query}
          onChange={setQuery}
          placeholder="Search your history"
        />

        {pendingSearch && !appliedQuery && (
          <section className="mb-6" aria-labelledby="history-in-progress">
            <h2 id="history-in-progress" className="mb-2 text-xs font-semibold uppercase tracking-widest text-brand-muted">In progress</h2>
            <div className="rounded-md bg-brand-surface px-3 py-3 text-sm text-brand-accent">{pendingSearch.query}</div>
          </section>
        )}

        {loading && <HistoryRowsSkeleton />}
        {!loading && error && (
          <div className="py-12 text-center">
            <p className="mb-3 text-sm text-brand-muted">Your history couldn&apos;t be loaded.</p>
            <button onClick={() => setReloadKey((key) => key + 1)} className="text-sm text-brand-accent hover:underline">Try again</button>
          </div>
        )}
        {!loading && !error && groups.length === 0 && (
          <p className="py-12 text-center text-sm text-brand-muted">
            {appliedQuery ? "No searches match that phrase." : "Your completed searches will appear here."}
          </p>
        )}

        <div id="history-results">
        {!loading && !error && groups.map((group) => (
          <section key={group.label} className="mb-7" aria-labelledby={`history-${group.label.toLowerCase()}`}>
            <h2 id={`history-${group.label.toLowerCase()}`} className="mb-2 text-xs font-semibold uppercase tracking-widest text-brand-muted">{group.label}</h2>
            <div className="space-y-2">
              {group.searches.map((search) => (
                <HistorySearchRow
                  key={search.id}
                  search={search}
                  active={search.id === activeSearchId}
                  revealed={revealedId === search.id}
                  deleting={deletingId === search.id}
                  showDate={group.showDate}
                  onIntent={prefetch.schedule}
                  onIntentEnd={prefetch.cancel}
                  onReveal={setRevealedId}
                  onClose={closeRevealed}
                  onDelete={deleteRow}
                />
              ))}
            </div>
          </section>
        ))}
        </div>

        {!loading && !error && nextCursor && (
          <div className="pb-8 text-center">
            <button
              type="button"
              onClick={() => void loadMore()}
              disabled={loadingMore || refreshing}
              className="rounded-md border border-brand-accent px-4 py-2 text-sm text-brand-accent transition-colors hover:bg-brand-accent hover:text-brand-bg disabled:opacity-50"
            >
              {loadingMore ? "Loading…" : "Load older searches"}
            </button>
          </div>
        )}
      </div>
      {toast.visible && <Toast message={toast.message} type={toast.type} />}
    </div>
  );
}
