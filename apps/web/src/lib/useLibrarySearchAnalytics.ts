"use client";

import { useEffect, useRef, useState } from "react";
import { useGuestGate } from "@/components/layout/guestGate";
import { trackLibrarySearched } from "@/lib/analytics";

const SETTLE_MS = 1500;

/**
 * One `library_searched` per Library visit, once the reader has typed a search and
 * paused. A search restored from this tab's storage on arrival does not count, and
 * nothing of the search itself is sent: only whether it found documents.
 */
export function useLibrarySearchAnalytics(query: string, resultCount: number) {
  const isGuest = useGuestGate() !== null;
  const [initialQuery] = useState(query);
  const sent = useRef(false);
  const typed = query.trim().length > 0 && query !== initialQuery;
  const hasResults = resultCount > 0;
  useEffect(() => {
    if (sent.current || !typed) return;
    const timer = window.setTimeout(() => {
      sent.current = true;
      trackLibrarySearched({ hasResults, isGuest });
    }, SETTLE_MS);
    return () => window.clearTimeout(timer);
  }, [hasResults, isGuest, typed, query]);
}
