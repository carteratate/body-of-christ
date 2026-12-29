import type { Scene } from "./draw";
import { wordsIn } from "./estimate";
import { progress, type Plan } from "./schedule";

function words(count: number): string {
  return count >= 950_000 ? `${(count / 1e6).toFixed(1)} million words` : `${Math.round(count / 1000)},000 words`;
}

/** One short line for what is happening now. It changes three times in a search. */
export function captionFor({ seen, layout, shown }: Scene, plan: Plan, time: number): string {
  if (shown.real !== null && progress(plan, "pick", time) > 0.5) {
    if (shown.real === 0) return "No passages found";
    return shown.real === 1 ? "1 passage to read" : `${shown.real} passages to read`;
  }
  if (progress(plan, "gather", time) > 0.1) return "Comparing them side by side";
  if (progress(plan, "sift", time) > 0.05) {
    return layout.columns.length > 1 ? "Finding the best in each collection" : "Finding the best passages";
  }
  return `Searching ${words(seen.started!.collections.reduce((total, key) => total + wordsIn(key), 0))}`;
}
