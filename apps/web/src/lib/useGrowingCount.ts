"use client";

import { startTransition, useEffect, useState } from "react";

/**
 * How many of a long list's rows to draw now: `first` with the page, and all `total` as soon as
 * those are on the screen. The rest is drawn in the background, in one go, so the whole list is
 * there no later than if it had been drawn at once; a key that needs it (Find, End) does not
 * wait. It never shrinks: give it the size of the whole list, not of a filtered one, so that no
 * filter takes away a row someone is using.
 */
export function useGrowingCount(total: number, first: number): number {
  const [count, setCount] = useState(first);
  useEffect(() => {
    if (count >= total) return;
    // After the frame that shows the first rows.
    let timer: ReturnType<typeof setTimeout> | undefined;
    const frame = requestAnimationFrame(() => { timer = setTimeout(() => startTransition(() => setCount(total))); });
    const now = (event: KeyboardEvent) => {
      if (event.key === "End" || ((event.ctrlKey || event.metaKey) && /^(f|g|a|p|ArrowDown)$/i.test(event.key))) setCount(total);
    };
    window.addEventListener("keydown", now, true);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
      window.removeEventListener("keydown", now, true);
    };
  }, [count, total]);
  return count;
}
