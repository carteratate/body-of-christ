"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { createClient, leaveEndedSession } from "@/lib/supabase/client";
import { mustDecideOnPassword } from "@/lib/supabase/password-question";
import { ApiStatusError, claimGuestSession, getBookmarkIds, getPreferences, getSearchHistoryPage, getSources, GuestClaimHttpError, type Preferences, type SearchSummaryV2, type SourceDocument } from "@/lib/api";
import { clearGuestSession, getGuestPreferenceDraft, getGuestSavedChunkIds, peekGuestSessionToken } from "@/lib/trial";
import { clearFeedbackContext } from "@/lib/feedbackContext";
import { claimLibraryFilter, clearLibraryFilter } from "@/lib/library-filter";
import { trackGuestClaim } from "@/lib/analytics";
import { whenIdle } from "@/lib/whenIdle";
import { claimMovedWork } from "@/lib/analytics-rules";
import { useSearchDefaults } from "@/lib/useSearchDefaults";
import { parseResultCardStyle, setResultCardStyle } from "@/lib/result-card-style";
import { writeThemeCookie } from "@/lib/theme-cookie";
import { questionSlugOf } from "@/lib/questions";
import { prefetchSavedSearchResults } from "@/lib/saved-search-cache";
import { useReaderAhead } from "@/lib/useReaderAhead";
import { isUuid } from "@/lib/uuid";
import { AppContext } from "./AppContext";
import { PageCover } from "./PendingPage";
import { ShellFrame } from "./ShellFrame";
import { Sidebar } from "./Sidebar";
import { hasSession, refuseSession } from "./useHasSession";
import { useMobileNavigationDrawer } from "./useMobileNavigationDrawer";
import { DestinationPageSkeleton, PasswordResetSkeleton } from "@/components/common/PageSkeletons";
import { PageErrorState } from "@/components/common/PageStates";
import {
  createSearchExperienceSlot,
  disposeSearchExperienceSlot,
  setSearchExperienceSlotToken,
  resetSearchExperienceSlot,
} from "@/lib/search-experience/useSearchPageExperience";

const PasswordQuestion = dynamic(() => import("@/components/auth/PasswordQuestion").then((m) => m.PasswordQuestion), {
  loading: () => <PasswordResetSkeleton />,
});

async function inTime<T>(answer: Promise<T>, timeoutMs = 5000): Promise<T> {
  let timeoutId: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      answer,
      new Promise<never>((_, reject) => {
        timeoutId = setTimeout(() => reject(new Error("Session check timed out")), timeoutMs);
      }),
    ]);
  } finally {
    if (timeoutId !== undefined) clearTimeout(timeoutId);
  }
}

const getSessionWithTimeout = (client: ReturnType<typeof createClient>) => inTime(client.auth.getSession());

/** Take a visitor without a session out of this frame. A question page and the Library are
 *  public, so there they go on as a guest; every other page asks them to sign in. */
function leaveSignedOut(): void {
  if (questionSlugOf(window.location.pathname)) refuseSession();
  else window.location.replace(window.location.pathname === "/sources" ? "/guest/sources" : "/login");
}

export function AppShell({ missing = false, children }: {
  /** The page is "Page not found", which waits for nothing. */
  missing?: boolean;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [token, setToken] = useState<string | null>(null);
  const [userId, setUserId] = useState<string | null>(null);
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const { phase: searchDefaultPhase, save: saveSearchDefault, stop: stopSearchDefaults } = useSearchDefaults(token, setPreferences);
  const [preferencesError, setPreferencesError] = useState(false);
  const [searches, setSearches] = useState<SearchSummaryV2[]>([]);
  const [searchHistoryCursor, setSearchHistoryCursor] = useState<string | null>(null);
  const [searchHistoryLoadedAt, setSearchHistoryLoadedAt] = useState<number | null>(null);
  const [pendingSearch, setPendingSearchState] = useState<{ id: string; query: string } | null>(null);
  const [activeSearchId, setActiveSearchId] = useState<string | null>(null);
  const [searchKey, setSearchKey] = useState(0);
  const [searchExperienceSlot] = useState(createSearchExperienceSlot);
  useEffect(() => { setSearchExperienceSlotToken(searchExperienceSlot, token); }, [searchExperienceSlot, token]);
  useEffect(() => () => disposeSearchExperienceSlot(searchExperienceSlot), [searchExperienceSlot]);
  // Who is signed in is settled, and any trial activity has moved or its retry is showing.
  const [ready, setReady] = useState(false);
  // Their preferences and first page of history have loaded too, or failed to.
  const [accountLoaded, setAccountLoaded] = useState(false);
  const [authResolutionError, setAuthResolutionError] = useState(false);
  // The address of an account whose owner has yet to say whether its password is theirs.
  const [passwordQuestion, setPasswordQuestion] = useState<string | null>(null);
  const [sources, setSources] = useState<SourceDocument[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [sourcesReady, setSourcesReady] = useState(false);
  const [sourcesError, setSourcesError] = useState(false);
  const [bookmarkIds, setBookmarkIds] = useState<Record<string, string>>({});
  const [guestTransferStatus, setGuestTransferStatus] = useState<"idle" | "transferring" | "failed" | "auth-required" | "auth-renewal-failed" | "ownership-conflict">("idle");
  // A claim that ends short of success, once per attempt (success is counted where it happens).
  useEffect(() => {
    if (guestTransferStatus === "failed") trackGuestClaim("failed");
    else if (guestTransferStatus === "auth-required") trackGuestClaim("auth_required");
    else if (guestTransferStatus === "ownership-conflict") trackGuestClaim("ownership_conflict");
  }, [guestTransferStatus]);
  const guestTransferPromiseRef = useRef<Promise<boolean> | null>(null);
  const guestTransferAbortRef = useRef<AbortController | null>(null);
  const searchHistoryRequestGeneration = useRef(0);
  // A page of history requested before a deletion can still hold the deleted search.
  const deletedSearchIdsRef = useRef(new Set<string>());
  const userResourceGeneration = useRef(0);
  const sourcesRequestGeneration = useRef(0);
  const authUserIdRef = useRef<string | null>(null);
  const authRecoveryTargetRef = useRef<string | null>(null);

  const menu = useMobileNavigationDrawer();

  /** Sign out here and go to `target`, which `onAuthStateChange` reads too. */
  function signOutTo(target: string) {
    authRecoveryTargetRef.current = target;
    void createClient().auth.signOut({ scope: "local" })
      .then(({ error }) => {
        if (error) {
          authRecoveryTargetRef.current = null;
          setGuestTransferStatus("auth-renewal-failed");
          return;
        }
        window.location.replace(target);
      })
      .catch(() => {
        authRecoveryTargetRef.current = null;
        setGuestTransferStatus("auth-renewal-failed");
      });
  }

  function newSearch() {
    setSearchKey((k) => k + 1);
    resetSearchExperienceSlot(searchExperienceSlot);
  }

  const reloadSources = useCallback((tok?: string) => {
    const t = tok ?? token;
    if (!t) return;
    const generation = userResourceGeneration.current;
    const requestGeneration = ++sourcesRequestGeneration.current;
    setSourcesLoading(true);
    setSourcesReady(false);
    setSourcesError(false);
    getSources(t)
      .then((items) => {
        if (generation === userResourceGeneration.current && requestGeneration === sourcesRequestGeneration.current) setSources(items);
      })
      .catch(() => {
        if (generation === userResourceGeneration.current && requestGeneration === sourcesRequestGeneration.current) setSourcesError(true);
      })
      .finally(() => {
        if (generation === userResourceGeneration.current && requestGeneration === sourcesRequestGeneration.current) {
          setSourcesLoading(false);
          setSourcesReady(true);
        }
      });
  }, [token]);
  const sourcesAsked = useRef(false);
  const askForSources = useCallback((tok: string | null) => {
    if (sourcesAsked.current || !tok) return;
    sourcesAsked.current = true;
    reloadSources(tok);
  }, [reloadSources]);
  const warmSources = useCallback(() => askForSources(token), [askForSources, token]);
  const askForSourcesRef = useRef(askForSources);
  useEffect(() => { askForSourcesRef.current = askForSources; }, [askForSources]);

  const loadSearchHistory = useCallback(async (requestToken: string) => {
    const generation = ++searchHistoryRequestGeneration.current;
    setSearchHistoryLoadedAt((loadedAt) => (loadedAt === null ? null : 0));
    try {
      const page = await getSearchHistoryPage(requestToken);
      if (generation !== searchHistoryRequestGeneration.current) return;
      setSearches(page.searches.filter((search) => !deletedSearchIdsRef.current.has(search.id)));
      setSearchHistoryCursor(page.next_cursor);
      setSearchHistoryLoadedAt(Date.now());
    } catch {
      // History is non-critical; retain the last known local state.
    }
  }, []);

  // Reads the token at call time: the held search runtime keeps this callback
  // past the search page's unmount and calls it when a search finishes, possibly
  // after Supabase has rotated the token.
  const refreshSearches = useCallback(() => {
    // The slot's token is set in an effect, so fall back to this render's on the
    // commit that first provides one.
    const current = searchExperienceSlot.token ?? token;
    if (current) void loadSearchHistory(current);
  }, [loadSearchHistory, searchExperienceSlot, token]);

  const removeSearch = useCallback((id: string) => {
    deletedSearchIdsRef.current.add(id);
    setSearches((prev) => prev.filter((s) => s.id !== id));
  }, []);

  const setPendingSearch = useCallback((id: string, query: string) => {
    setPendingSearchState({ id, query });
  }, []);

  const clearPendingSearch = useCallback((expectedId: string) => {
    // A stale run must not clear the row of the run that replaced it.
    setPendingSearchState((current) => (current?.id === expectedId ? null : current));
  }, []);

  const setBookmarkForChunk = useCallback((chunkId: string, bookmarkId: string | null) => {
    setBookmarkIds((prev) => {
      if (bookmarkId) return { ...prev, [chunkId]: bookmarkId };
      const next = { ...prev };
      delete next[chunkId];
      return next;
    });
  }, []);

  const transferGuestActivity = useCallback((accessToken: string): Promise<boolean> => {
    const guestToken = peekGuestSessionToken();
    if (!guestToken) {
      setGuestTransferStatus("idle");
      return Promise.resolve(true);
    }
    if (guestTransferPromiseRef.current) return guestTransferPromiseRef.current;
    const transferController = new AbortController();
    const initiatingGeneration = userResourceGeneration.current;
    const initiatingUserId = authUserIdRef.current;
    guestTransferAbortRef.current = transferController;
    const transfer = (async () => {
      setGuestTransferStatus("transferring");
      const delays = [0, 1000, 3000];
      let claimAccessToken = accessToken;
      let refreshedTokenRetried = false;
      let skipDelay = false;
      const stillOwnsTransfer = () => (
        !transferController.signal.aborted
        && initiatingGeneration === userResourceGeneration.current
        && initiatingUserId === authUserIdRef.current
      );
      for (let attempt = 0; attempt < delays.length; attempt += 1) {
        if (!skipDelay && delays[attempt] > 0) {
          const delayCompleted = await new Promise<boolean>((resolve) => {
            const timer = window.setTimeout(() => {
              transferController.signal.removeEventListener("abort", cancelDelay);
              resolve(true);
            }, delays[attempt]);
            const cancelDelay = () => {
              window.clearTimeout(timer);
              resolve(false);
            };
            transferController.signal.addEventListener("abort", cancelDelay, { once: true });
          });
          if (!delayCompleted || !stillOwnsTransfer()) return false;
        }
        skipDelay = false;
        const claimController = new AbortController();
        const cancelClaim = () => claimController.abort();
        transferController.signal.addEventListener("abort", cancelClaim, { once: true });
        const claimTimeout = window.setTimeout(() => claimController.abort(), 5000);
        try {
          const claim = await claimGuestSession(
            claimAccessToken,
            guestToken,
            getGuestSavedChunkIds(),
            getGuestPreferenceDraft(),
            claimController.signal,
          );
          if (!stillOwnsTransfer()) return false;
          if (!claim.preferences) {
            setGuestTransferStatus("failed");
            return false;
          }
          setPreferences(claim.preferences);
          clearGuestSession();
          setGuestTransferStatus("idle");
          // Only a claim that moved trial work; a repeat (a second tab) moves none.
          if (claimMovedWork(claim)) trackGuestClaim("succeeded");
          return true;
        } catch (error) {
          if (!stillOwnsTransfer()) return false;
          // A 409 means the final streamed explanations are still being persisted;
          // transient network/5xx failures use the same bounded background retry.
          if (error instanceof GuestClaimHttpError) {
            if (error.status === 401 || error.status === 403) {
              let latestAccessToken: string | null;
              try {
                const { data, error: sessionError } = await getSessionWithTimeout(createClient());
                if (sessionError) throw sessionError;
                if (data.session?.user.id !== initiatingUserId) {
                  transferController.abort();
                  return false;
                }
                latestAccessToken = data.session?.access_token ?? null;
              } catch {
                if (stillOwnsTransfer()) setGuestTransferStatus("failed");
                return false;
              }
              if (!stillOwnsTransfer()) return false;
              if (
                !refreshedTokenRetried
                && latestAccessToken
                && latestAccessToken !== claimAccessToken
              ) {
                // A request begun just before Supabase refreshed the session may
                // legitimately reject the old token. Retry the claim once with the
                // replacement token before treating the session as expired.
                refreshedTokenRetried = true;
                claimAccessToken = latestAccessToken;
                attempt -= 1;
                skipDelay = true;
                continue;
              }

              if (latestAccessToken && latestAccessToken !== claimAccessToken) {
                // The one retry is spent, and the session has a newer token still: the
                // claim failed, but the sign-in has not expired.
                setGuestTransferStatus("failed");
                return false;
              }

              // A claim failure must never automatically destroy a session that
              // Supabase could refresh immediately after this check. Preserve the
              // guest activity and let the user explicitly renew authentication.
              setGuestTransferStatus("auth-required");
              return false;
            }
            const retryable = (
              (error.status === 409 && error.message === "Guest search is still completing")
              || error.status === 429
              || error.status >= 500
            );
            if (!retryable) {
              setGuestTransferStatus(
                error.status === 409
                  && error.message === "This trial activity was already transferred to another account."
                  ? "ownership-conflict"
                  : "failed",
              );
              return false;
            }
          }
        } finally {
          window.clearTimeout(claimTimeout);
          transferController.signal.removeEventListener("abort", cancelClaim);
        }
      }
      if (stillOwnsTransfer()) setGuestTransferStatus("failed");
      return false;
    })();
    guestTransferPromiseRef.current = transfer;
    void transfer.finally(() => {
      if (guestTransferPromiseRef.current === transfer) guestTransferPromiseRef.current = null;
      if (guestTransferAbortRef.current === transferController) guestTransferAbortRef.current = null;
    });
    return transfer;
  }, []);

  useEffect(() => {
    const supabase = createClient();

    getSessionWithTimeout(supabase).then(async (checked) => {
      // Asked before anything of the reader's goes into the account. What this browser keeps
      // of the account can be an hour old, and the answer given elsewhere since.
      if (mustDecideOnPassword(checked.data.session)) {
        checked = await inTime(leaveEndedSession(supabase).then(() => supabase.auth.getSession())).catch(() => checked);
      }
      const { data, error } = checked;
      if (error) throw error;
      if (data.session && mustDecideOnPassword(data.session)) {
        setPasswordQuestion(data.session.user.email ?? "");
        return;
      }
      const initialUserId = data.session?.user.id ?? null;
      authUserIdRef.current = initialUserId;
      if (initialUserId) claimLibraryFilter(initialUserId);
      setUserId(initialUserId);
      const t = data.session?.access_token ?? null;
      setToken(t);
      if (t) {
        setAuthResolutionError(false);
        const generation = userResourceGeneration.current;
        const transfer = transferGuestActivity(t);
        let effectiveToken = t;
        const restorePrefetch = new AbortController();
        const critical = transfer.then(async () => {
          const { data: current, error: sessionError } = await getSessionWithTimeout(supabase);
          // Another account signed in meanwhile: this page is being left, so it shows nothing.
          if (generation !== userResourceGeneration.current) return;
          if (sessionError) throw sessionError;
          const currentToken = current.session?.access_token ?? null;
          if (!currentToken) throw new Error("Authenticated session is no longer available");
          effectiveToken = currentToken;
          setToken(currentToken);
          // The account is settled: a page that needs nothing more shows now, beside these.
          setReady(true);
          // The passages already saved, so that a page does not offer to save them again.
          getBookmarkIds(currentToken)
            .then((ids) => { if (generation === userResourceGeneration.current) setBookmarkIds(ids); })
            .catch(() => {});
          // A saved search opened by its address: its results load beside the account too,
          // and the search page's own restore picks them up.
          const { pathname: path, search } = window.location;
          if (path === "/sources") askForSourcesRef.current(currentToken);
          const restore = path === "/search" ? new URLSearchParams(search).get("restore") : null;
          if (restore && isUuid(restore)) prefetchSavedSearchResults(currentToken, restore, restorePrefetch.signal);
          await Promise.allSettled([
            getPreferences(currentToken)
              // Any already here are newer: the transfer's own, perhaps changed since in Settings.
              .then((value) => { if (generation === userResourceGeneration.current) setPreferences((now) => now ?? value); })
              .catch((error) => {
                if (generation === userResourceGeneration.current) setPreferencesError(true);
                if (error instanceof ApiStatusError && error.status === 401) void leaveEndedSession(supabase).catch(() => {});
              }),
            loadSearchHistory(currentToken),
          ]);
        }).catch(() => {
          if (generation === userResourceGeneration.current) setAuthResolutionError(true);
        });
        critical.finally(() => {
          // By then the search page has joined the request, or needs none. Held longer, a
          // stalled one would never be cancelled, and each "Try again" would only join it.
          window.setTimeout(() => restorePrefetch.abort(), 5000);
          if (generation !== userResourceGeneration.current) return;
          const warmCaches = () => {
            if (generation !== userResourceGeneration.current) return;
            askForSourcesRef.current(effectiveToken);
          };
          whenIdle(warmCaches, 1500, 0);
          // Also after a failure, which shows in place of the page.
          setReady(true);
          setAccountLoaded(true);
        });
      } else {
        leaveSignedOut();
      }
    }).catch(() => {
      setAuthResolutionError(true);
      setReady(true);
      setAccountLoaded(true);
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, session) => {
      // Supabase could not renew the session, and its cookies are still here: the check above
      // has offered to try again, and nobody has signed out.
      if (event === "INITIAL_SESSION" && !session && hasSession()) return;
      const nextUserId = session?.user.id ?? null;
      if (authUserIdRef.current !== null && authUserIdRef.current !== nextUserId) {
        guestTransferAbortRef.current?.abort();
        guestTransferPromiseRef.current = null;
        clearFeedbackContext();
        clearLibraryFilter();
        userResourceGeneration.current += 1;
        searchHistoryRequestGeneration.current += 1;
        stopSearchDefaults();
        setToken(null);
        setUserId(null);
        setPreferences(null);
        setPreferencesError(false);
        setSearches([]);
        setSearchHistoryCursor(null);
        setSearchHistoryLoadedAt(null);
        setPendingSearchState(null);
        disposeSearchExperienceSlot(searchExperienceSlot);
        setActiveSearchId(null);
        setSources([]);
        setSourcesLoading(false);
        setSourcesReady(false);
        setSourcesError(false);
        setBookmarkIds({});
        authUserIdRef.current = nextUserId;
        const recoveryTarget = authRecoveryTargetRef.current;
        authRecoveryTargetRef.current = null;
        const target = nextUserId ? "/search" : recoveryTarget;
        if (target) window.location.replace(target);
        else leaveSignedOut();
        return;
      }
      authUserIdRef.current = nextUserId;
      setUserId(nextUserId);
      const t = session?.access_token ?? null;
      setToken(t);
      if (event === "SIGNED_OUT" || !session) {
        clearFeedbackContext();
        if (event === "SIGNED_OUT") clearLibraryFilter();
        const recoveryTarget = authRecoveryTargetRef.current;
        authRecoveryTargetRef.current = null;
        if (recoveryTarget) window.location.replace(recoveryTarget);
        else leaveSignedOut();
      }
    });

    return () => {
      guestTransferAbortRef.current?.abort();
      guestTransferPromiseRef.current = null;
      subscription.unsubscribe();
    };
  }, [loadSearchHistory, searchExperienceSlot, stopSearchDefaults, transferGuestActivity]);

  const onLibrary = pathname === "/sources";
  useEffect(() => {
    if (ready && onLibrary) queueMicrotask(warmSources);
  }, [onLibrary, ready, warmSources]);

  // Search starts from the account's defaults and names a restored search from its history;
  // History starts from the first page loaded here. Every other page asks for its own.
  const needsAccount = pathname === "/search" || pathname === "/history";
  const showPage = missing || (ready && (accountLoaded || !needsAccount));
  // The page loads meanwhile, under its loading screen: shown first, it would change theme or card
  // style before the reader's eyes in a browser that does not know the account's yet.
  const settling = showPage && !missing && !accountLoaded && !preferences && !preferencesError;
  useReaderAhead(showPage && !settling, false);

  // The account's theme, whichever device chose it, and the cookie copy the page's
  // first script reads (lib/theme-cookie.ts), so this browser's next page load starts in it.
  useEffect(() => {
    const theme = preferences?.theme;
    if (!theme) return;
    document.documentElement.setAttribute("data-theme", theme);
    writeThemeCookie(theme);
  }, [preferences?.theme]);

  // The account's result card style is what the cards read (lib/result-card-style.ts).
  // An API without the field leaves this browser's last choice alone.
  useEffect(() => {
    const cardStyle = preferences?.result_card_style;
    if (!cardStyle) return;
    setResultCardStyle(parseResultCardStyle(cardStyle));
  }, [preferences?.result_card_style]);

  if (passwordQuestion !== null) {
    return (
      <PasswordQuestion email={passwordQuestion}
        onAnswered={async () => {
          // With the answer in it. If this fails, the next page load asks for it again.
          await leaveEndedSession(createClient()).catch(() => {});
          window.location.reload();
        }}
        onSignOut={() => signOutTo("/login")} />
    );
  }

  return (
    <AppContext.Provider value={{
      token, userId, ready, preferences, setPreferences, saveSearchDefault, searchDefaultPhase, preferencesError,
      searches, searchHistoryCursor, searchHistoryLoadedAt, refreshSearches, removeSearch,
      pendingSearch, setPendingSearch, clearPendingSearch,
      activeSearchId, setActiveSearchId, searchExperienceSlot,
      searchKey, newSearch,
      sources, sourcesLoading, sourcesReady, sourcesError, reloadSources, warmSources,
      bookmarkIds, setBookmarkForChunk,
      mobileNavigationOpen: menu.open,
      openMobileNavigation: menu.openMenu,
    }}>
      <ShellFrame Sidebar={Sidebar} menu={menu} banner={guestTransferStatus !== "idle" && (
        <div role="status" className={`flex items-center justify-center gap-3 border-b px-4 py-2 text-sm ${guestTransferStatus !== "transferring" ? "border-brand-danger/30 bg-brand-danger/10 text-brand-primary" : "border-brand-accent/30 bg-brand-accent/10 text-brand-muted"}`}>
          <span>
            {guestTransferStatus === "auth-renewal-failed"
              ? "We couldn't reopen sign-in. Your trial activity is still safe in this browser."
              : guestTransferStatus === "ownership-conflict"
                ? "This trial activity was already added to another account. Sign in with that account to view it; the browser copy has not been deleted."
              : guestTransferStatus === "auth-required"
              ? "Your session needs to be renewed before your trial activity can transfer. It is still safe in this browser."
              : guestTransferStatus === "failed"
              ? "Your trial activity has not transferred yet. It is still safe in this browser."
              : "Adding your trial searches and saved passages to your account…"}
          </span>
          {guestTransferStatus === "failed" && token && (
            <button
              type="button"
              onClick={() => {
                void transferGuestActivity(token).then((transferred) => {
                  if (!transferred) return;
                  // The History and Saved Passages screens own their displayed
                  // lists. Reload the current destination after a manual retry
                  // so those screens fetch the newly transferred records too.
                  window.location.reload();
                });
              }}
              className="shrink-0 font-semibold text-brand-accent hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              Retry transfer
            </button>
          )}
          {(guestTransferStatus === "auth-required" || guestTransferStatus === "auth-renewal-failed") && (
            <button
              type="button"
              onClick={() => signOutTo("/login?reason=session-expired")}
              className="shrink-0 font-semibold text-brand-accent hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              Sign in again
            </button>
          )}
          {guestTransferStatus === "ownership-conflict" && (
            <button
              type="button"
              onClick={() => signOutTo("/login?reason=trial-other-account")}
              className="shrink-0 font-semibold text-brand-accent hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
            >
              Switch account
            </button>
          )}
        </div>
      )}>
        {!showPage ? (
          <DestinationPageSkeleton />
        ) : authResolutionError ? (
          <PageErrorState reset={() => window.location.reload()} />
        ) : (
          children
        )}
        {settling && <PageCover><DestinationPageSkeleton /></PageCover>}
      </ShellFrame>
    </AppContext.Provider>
  );
}
