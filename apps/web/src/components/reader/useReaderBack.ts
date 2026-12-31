"use client";

import { useCallback, useEffect } from "react";
import { useRouter } from "next/navigation";
import { usePendingNavigation } from "@/components/common/NavPending";
import { consumeReaderReturnKey, guestSearchHref, hasReaderReturnMarker, readerQuestionPath, type ReaderOrigin } from "@/lib/readerNavigation";

const FALLBACK: Record<Exclude<ReaderOrigin, "question">, string> = {
  saved: "/bookmarks",
  history: "/history",
  search: "/search",
  library: "/sources",
};

/**
 * The reader's Back, shared by the overview and the chapter view. A tab that
 * entered through an in-app link pops its history (instant, from the router
 * cache). Otherwise Back opens a fixed page — a server round trip — so that page
 * is prefetched as soon as the reader mounts, and `pending` drives the cue
 * while it loads.
 */
export function useReaderBack({ isGuest, origin, question, returnKey, preview }: {
  isGuest: boolean;
  origin: ReaderOrigin;
  /** The slug of the question page it was opened from. */
  question: string | null;
  returnKey: string | null;
  preview: boolean;
}) {
  const router = useRouter();
  const { pending, push } = usePendingNavigation();
  // Everyone returns to the question page they came from, and a guest otherwise to guest
  // search or the public Library.
  const fallback = origin === "question" ? readerQuestionPath(question)
    : isGuest ? (origin === "library" ? "/guest/sources" : guestSearchHref(preview))
      : FALLBACK[origin];

  // A guest returns by history only to the public Library or the question they came from.
  const guestPushes = isGuest && origin !== "library" && origin !== "question";

  useEffect(() => {
    if (guestPushes || !hasReaderReturnMarker(returnKey, origin)) router.prefetch(fallback);
  }, [fallback, guestPushes, origin, returnKey, router]);

  const goBack = useCallback(() => {
    if (guestPushes) {
      consumeReaderReturnKey(returnKey, origin);
      push(fallback);
      return;
    }
    if (consumeReaderReturnKey(returnKey, origin)) router.back();
    else push(fallback);
  }, [fallback, guestPushes, origin, push, returnKey, router]);

  return { goBack, pending };
}
