import type { Scene } from "./draw";
import { progress, type Plan } from "./schedule";

/** One short line for what is happening now, for screen readers; `searching` is the first.
 *  It changes three times in a search. */
export function captionFor({ layout, shown }: Scene, plan: Plan, time: number, searching: string): string {
  if (shown.real !== null && progress(plan, "pick", time) > 0.5) {
    if (shown.real === 0) return "No passages found";
    return shown.real === 1 ? "1 passage to read" : `${shown.real} passages to read`;
  }
  if (progress(plan, "gather", time) > 0.1) return "Comparing them side by side";
  if (progress(plan, "sift", time) > 0.05) {
    return layout.columns.length > 1 ? "Finding the best in each collection" : "Finding the best passages";
  }
  return searching;
}
