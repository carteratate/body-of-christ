// apps/web/src/components/layout/GuestShell.tsx
"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { usePathname } from "next/navigation";
import { AppContext, type AppContextValue } from "./AppContext";
import { Sidebar } from "./Sidebar";
import { ShellFrame } from "./ShellFrame";
import { GuestGateContext, type GuestGate } from "./guestGate";
import { GUEST_LIBRARY_PATH } from "@/lib/guest-library";
import { GuestSignupModal } from "@/components/common";
import { useMobileNavigationDrawer } from "./useMobileNavigationDrawer";
import {
  getGuestSavedChunkIds, getGuestSearchCount, markGuestSearchCompleted, markGuestSearchesExhausted,
  toggleGuestSavedChunk,
} from "@/lib/trial";
import {
  guestSearchSummaries, subscribeGuestSearches, type GuestSearchSummary,
} from "@/lib/search-experience/useSearchPageExperience";
import type { SignupReason } from "@/lib/analytics";
import { useReaderAhead } from "@/lib/useReaderAhead";
import { getPublicLibrary, type SourceDocument } from "@/lib/api";

export function GuestShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [searchKey, setSearchKey] = useState(0);
  const menu = useMobileNavigationDrawer();
  const closeMobileNav = menu.close;
  const [showSignup, setShowSignup] = useState(false);
  const [signupReason, setSignupReason] = useState<SignupReason>("feature");
  const [signupHref, setSignupHref] = useState<string>();
  const [searchCount, setSearchCount] = useState(0);
  const [savedChunkIds, setSavedChunkIds] = useState<string[]>([]);
  const [pastSearches, setPastSearches] = useState<GuestSearchSummary[]>([]);
  const [requestedSearchKey, setRequestedSearchKey] = useState<string | null>(null);
  // The public catalogue, loaded only when the Library is opened: the search page
  // never needs it.
  const [sources, setSources] = useState<SourceDocument[]>([]);
  const [sourcesStatus, setSourcesStatus] = useState<"idle" | "loading" | "ready" | "error">("idle");
  useReaderAhead(true, true);
  const onLibrary = pathname === GUEST_LIBRARY_PATH;
  const loadSources = useCallback(() => {
    setSourcesStatus("loading");
    getPublicLibrary()
      .then((items) => {
        setSources(items);
        setSourcesStatus("ready");
      })
      .catch(() => setSourcesStatus("error"));
  }, []);
  useEffect(() => {
    if (onLibrary && sourcesStatus === "idle") queueMicrotask(loadSources);
  }, [loadSources, onLibrary, sourcesStatus]);

  useEffect(() => {
    const reload = () => {
      setSearchCount(getGuestSearchCount());
      setSavedChunkIds(getGuestSavedChunkIds());
      setPastSearches(guestSearchSummaries());
    };
    queueMicrotask(reload);
    // Another tab of this browser may search, save a passage, or move the session into
    // an account (which clears it here too).
    return subscribeGuestSearches(reload);
  }, []);

  // Gated navigation opens a dismissible signup explanation. Also dismiss the
  // mobile drawer so the modal isn't stacked behind it.
  const requestSignup = useCallback((reason: SignupReason = "feature", href?: string) => {
    closeMobileNav();
    // "limit" comes only when this browser's count is already at the limit or the API
    // answered trial_exhausted, which is final for the session (a network's daily cap
    // or a search still running arrive as rate limits instead).
    if (reason === "limit") setSearchCount(markGuestSearchesExhausted());
    setSignupReason(reason);
    setSignupHref(href);
    setShowSignup(true);
  }, [closeMobileNav]);

  const recordCompletedSearch = useCallback(
    (trialSearchesUsed?: number) => setSearchCount(markGuestSearchCompleted(trialSearchesUsed)),
    [],
  );
  const toggleSaved = useCallback((chunkId: string) => {
    const isSaved = toggleGuestSavedChunk(chunkId);
    setSavedChunkIds(getGuestSavedChunkIds());
    return isSaved;
  }, []);
  const openPastSearch = useCallback((key: string) => {
    closeMobileNav();
    setRequestedSearchKey(key);
  }, [closeMobileNav]);
  const clearRequestedSearch = useCallback(() => setRequestedSearchKey(null), []);
  const guestGate = useMemo<GuestGate>(() => ({
    requestSignup,
    searchCount,
    recordCompletedSearch,
    savedChunkIds,
    toggleSavedChunk: toggleSaved,
    pastSearches,
    openPastSearch,
    requestedSearchKey,
    clearRequestedSearch,
  }), [
    clearRequestedSearch, openPastSearch, pastSearches, recordCompletedSearch, requestSignup,
    requestedSearchKey, savedChunkIds, searchCount, toggleSaved,
  ]);

  const newSearch = useCallback(() => {
    setSearchKey((k) => k + 1);
  }, []);

  const value: AppContextValue = {
        token: null,
        userId: null,
    ready: true,
    preferences: null,
    setPreferences: () => {},
    saveSearchDefault: () => {},
    searchDefaultPhase: null,
    preferencesError: false,
    searches: [],
    searchHistoryCursor: null,
    searchHistoryLoadedAt: null,
    refreshSearches: () => {},
    removeSearch: () => {},
    pendingSearch: null,
    setPendingSearch: () => {},
    clearPendingSearch: () => {},
    activeSearchId: null,
    setActiveSearchId: () => {},
    searchKey,
    newSearch,
    sources,
    sourcesLoading: sourcesStatus === "loading" || (onLibrary && sourcesStatus === "idle"),
    sourcesReady: sourcesStatus === "ready" || sourcesStatus === "error" || !onLibrary,
    sourcesError: sourcesStatus === "error",
    reloadSources: loadSources,
    bookmarkIds: {},
    setBookmarkForChunk: () => {},
    mobileNavigationOpen: menu.open,
    openMobileNavigation: menu.openMenu,
  };

  return (
    <AppContext.Provider value={value}>
      <GuestGateContext.Provider value={guestGate}>
        <ShellFrame Sidebar={Sidebar} menu={menu}>{children}</ShellFrame>
        <GuestSignupModal isOpen={showSignup} reason={signupReason} href={signupHref} onDismiss={() => setShowSignup(false)} />
      </GuestGateContext.Provider>
    </AppContext.Provider>
  );
}
