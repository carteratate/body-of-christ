"use client";

import { startTransition, useEffect, useState } from "react";
import { whenIdle } from "./whenIdle";

// After a tap on a link the list waits this long before growing again. React finishes every
// transition together, so rows still being added would hold back the page the tap opens.
const REST_MS = 2000;

/**
 * How many of a long list's rows to draw now: `first` at once, then `step` more each time
 * the browser is idle, until all `total` are there. The list ends up whole, so finding in
 * the page, printing and scrolling to the end work as if it had been drawn in one go; only
 * the wait before the first rows is gone. It never shrinks: give it the size of the whole
 * list, not of a filtered one, so that no filter takes away a row someone is using.
 */
export function useGrowingCount(total: number, { first, step }: { first: number; step: number }): number {
  const [count, setCount] = useState(first);
  useEffect(() => {
    if (count >= total) return;
    const grow = () => whenIdle(() => startTransition(() => setCount(count + step)), 200, 16);
    let cancel = grow();
    // A link followed by the keyboard clicks too. Scrolling, tabbing and typing want more rows.
    const rest = (event: MouseEvent) => {
      if (!(event.target instanceof Element) || !event.target.closest("a[href], aside button")) return;
      cancel();
      const timer = setTimeout(() => { cancel = grow(); }, REST_MS);
      cancel = () => clearTimeout(timer);
    };
    window.addEventListener("click", rest, true);
    return () => {
      cancel();
      window.removeEventListener("click", rest, true);
    };
  }, [count, step, total]);
  return count;
}
