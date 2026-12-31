"use client";

import { useSyncExternalStore } from "react";
import { subscribeNever } from "./useHydrated";

/** Whether the address carries `preview=1`, which the development previews pass along. Not
 *  `useSearchParams`: a page whose frame reads that cannot be made ahead of time. */
export function usePreviewParam(): boolean {
  return useSyncExternalStore(subscribeNever, () => new URLSearchParams(window.location.search).get("preview") === "1", () => false);
}
