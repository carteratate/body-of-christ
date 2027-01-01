"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import type { PrefetchKind } from "next/dist/client/components/router-reducer/router-reducer-types";
import { whenIdle } from "./whenIdle";

/** Stands for a document: its page is the reader without one. */
const ANY_BOOK = "any";
const RENEW_MS = 30_000;

/**
 * Fetches the reader's page and code once a page has settled. From that one address the router
 * learns what every book's opens, so a tap on any book shows the loading screen at once, and
 * then waits for the book alone. The loading screen is app/reader/loading.tsx and not inside
 * `[docId]`, where the router would keep one for each document.
 */
export function useReaderAhead(ready: boolean, guest: boolean): void {
  const router = useRouter();
  useEffect(() => {
    if (!ready) return;
    let asked = 0;
    const ask = () => {
      asked = performance.now();
      router.prefetch(`${guest ? "/reader/guest" : "/reader"}/${ANY_BOOK}`, {
        // With its code: without this, only as far as the loading screen.
        kind: "full" as PrefetchKind.FULL,
      });
    };
    // The router drops it after five minutes, and sends nothing while it has it. Renewed only
    // for a reader who is using the page, not for a tab left open.
    const renew = () => { if (asked && performance.now() - asked > RENEW_MS) ask(); };
    const cancel = whenIdle(ask, 2000, 500);
    const signs = ["scroll", "pointermove", "pointerdown", "keydown"];
    for (const sign of signs) window.addEventListener(sign, renew, { capture: true, passive: true });
    return () => {
      cancel();
      for (const sign of signs) window.removeEventListener(sign, renew, { capture: true });
    };
  }, [guest, ready, router]);
}
