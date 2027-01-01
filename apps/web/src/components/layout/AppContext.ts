"use client";

// What the signed-in frame shares with the pages inside it. Apart from AppShell, so that a
// page guests also open can read it without loading the account code.

import { createContext, useContext, type Dispatch, type SetStateAction } from "react";
import type { Preferences, SearchPreferenceDraft, SearchSummaryV2, SourceDocument } from "@/lib/api";
import type { SearchDefaultPhase } from "@/lib/useSearchDefaults";
import type { SearchExperienceSlot } from "@/lib/search-experience/useSearchPageExperience";

export interface AppContextValue {
  token: string | null;
  userId: string | null;
  ready: boolean;
  preferences: Preferences | null;
  /** Merge what you changed into the current value; a whole server answer can be older
   *  than a search default still being saved. */
  setPreferences: Dispatch<SetStateAction<Preferences | null>>;
  /** Save the account's search defaults (lib/useSearchDefaults.ts): in `preferences` at
   *  once, then to the server in order, whichever page is open. */
  saveSearchDefault: (defaults: SearchPreferenceDraft) => void;
  searchDefaultPhase: SearchDefaultPhase;
  preferencesError: boolean;
  // Real DB-backed search history
  searches: SearchSummaryV2[];
  /** Cursor for the page after `searches`, so History can continue from it. */
  searchHistoryCursor: string | null;
  /** When `searches` last loaded from the server; null until the first page arrives,
   *  and 0 while a reload is in flight so readers treat the list as stale. */
  searchHistoryLoadedAt: number | null;
  refreshSearches: () => void;
  removeSearch: (id: string) => void;
  // Separate pending slot — never conflicts with the DB list
  pendingSearch: { id: string; query: string } | null;
  setPendingSearch: (id: string, query: string) => void;
  clearPendingSearch: (expectedId: string) => void;
  /** The saved search the search page holds (History's "Current"). Derived from
   *  the search runtime's snapshot by `currentSearchId`; only that sets it. */
  activeSearchId: string | null;
  setActiveSearchId: (id: string | null) => void;
  /** Holds the signed-in search runtime so a search outlives trips away from
   *  /search (the reader, History). Absent outside AppShell. */
  searchExperienceSlot?: SearchExperienceSlot | null;
  searchKey: number;
  newSearch: () => void;
  // The Library's list: fetched when the Library is opened or about to be, then kept
  sources: SourceDocument[];
  sourcesLoading: boolean;
  sourcesReady: boolean;
  sourcesError: boolean;
  reloadSources: () => void;
  /** Load the Library's list before it is opened, on a sign that it will be. */
  warmSources?: () => void;
  bookmarkIds: Record<string, string>;
  setBookmarkForChunk: (chunkId: string, bookmarkId: string | null) => void;
  mobileNavigationOpen: boolean;
  openMobileNavigation: (triggerId?: string) => void;
}

export const AppContext = createContext<AppContextValue>({
  token: null,
  userId: null,
  ready: false,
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
  searchKey: 0,
  newSearch: () => {},
  sources: [],
  sourcesLoading: false,
  sourcesReady: false,
  sourcesError: false,
  reloadSources: () => {},
  bookmarkIds: {},
  setBookmarkForChunk: () => {},
  mobileNavigationOpen: false,
  openMobileNavigation: () => {},
});

export function useAppContext() {
  return useContext(AppContext);
}
