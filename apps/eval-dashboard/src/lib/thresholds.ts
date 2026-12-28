import type { ThresholdQuestionSetup, ThresholdSetup } from "./types";

// The threshold study's own logic, kept apart from what it draws. Nothing here names a model.

export const at2 = (t: number) => t.toFixed(2);

/** Where a threshold sits on the grid: the nearest entry. */
export function place(grid: number[], t: number): number {
  let best = 0;
  grid.forEach((g, i) => {
    if (Math.abs(g - t) < Math.abs(grid[best] - t)) best = i;
  });
  return best;
}

/** The list a setup shows at a threshold: the last step that starts at or below it. */
export function listAt(s: ThresholdQuestionSetup, t: number) {
  return s.steps.reduce((now, x) => (x.from <= t + 1e-9 ? x : now), s.steps[0]);
}

export type Moved = { gained: number[]; lost: number[]; kept: number };

/** What moving one setup's threshold does to its list. */
export function moved(s: ThresholdQuestionSetup, from: number, to: number): Moved {
  const [a, b] = [listAt(s, from).shown, listAt(s, to).shown];
  return { gained: b.filter((i) => !a.includes(i)), lost: a.filter((i) => !b.includes(i)), kept: b.filter((i) => a.includes(i)).length };
}

/** The series colour of the n-th setup. It follows the setup, not its rank. */
export const colour = (n: number) => `var(--s${(n % 8) + 1})`;

/** A tidy range for the values drawn, with a little air. */
export function extent(curves: (number | null)[][]): [number, number] {
  const v = curves.flat().filter((x): x is number => x !== null);
  if (!v.length) return [0, 1];
  const [lo, hi] = [Math.min(...v), Math.max(...v)];
  const pad = (hi - lo) * 0.06 || 1;
  return [Math.max(0, lo - pad), hi + pad];
}

/** Setups whose good ranges all hold one threshold: that stretch, or null when there is none. */
export function shared(setups: ThresholdSetup[]): [number, number] | null {
  const lo = Math.max(...setups.map((s) => s.choice.level[0]));
  const hi = Math.min(...setups.map((s) => s.choice.level[1]));
  return setups.length && lo <= hi ? [lo, hi] : null;
}

/** The fates the site's rules record, in words. */
export const FATE: Record<string, string> = {
  score_floor: "scored below the threshold",
  quota_cap: "its collection was full",
  source_cap: "its work already had its share",
  near_duplicate: "nearly the same as a passage shown",
};
export const fateText = (f: string) => FATE[f] ?? f.replaceAll("_", " ");
