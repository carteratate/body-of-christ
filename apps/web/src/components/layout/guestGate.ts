"use client";

import { createContext, useContext } from "react";
import type { SignupReason } from "@/lib/analytics";
import type { GuestSearchSummary } from "@/lib/search-experience/useSearchPageExperience";

/**
 * Guest-only signup gate. Provided by GuestShell; null under the authed AppShell.
 * When present, navigation actions (New Search, nav links) should call
 * `requestSignup()` to open the signup modal instead of navigating.
 */
export interface GuestGate {
  /** `href` is where signing up starts, when it has somewhere to come back to. */
  requestSignup: (reason?: SignupReason, href?: string) => void;
  searchCount: number;
  /** A search's results are ready; `trialSearchesUsed` is the API's count, if sent. */
  recordCompletedSearch: (trialSearchesUsed?: number) => void;
  savedChunkIds: string[];
  toggleSavedChunk: (chunkId: string) => boolean;
  /** This browser's guest searches, oldest first; each opens again for free. */
  pastSearches: readonly GuestSearchSummary[];
  /** Ask the search page to show one of `pastSearches`. */
  openPastSearch: (key: string) => void;
  /** The past search asked for and not yet shown; the search page clears it. */
  requestedSearchKey: string | null;
  clearRequestedSearch: () => void;
}

export const GuestGateContext = createContext<GuestGate | null>(null);

/** Returns the guest gate when rendered inside GuestShell, otherwise null. */
export function useGuestGate(): GuestGate | null {
  return useContext(GuestGateContext);
}
