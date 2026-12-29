import type { Arrived } from "./events";

/**
 * When each part of the picture moves. A part starts when its step has really finished and
 * the part before it has had time to be seen, so quick steps play into the slow waits. When
 * the results arrive, whatever is still to play is squeezed into `ENDING` seconds: that is
 * the longest a reader ever waits for the animation.
 */
export const ENDING = 0.9;
export const FADE = 0.5;

export interface Beat { readonly start: number; readonly length: number }
export type BeatName =
  | "grow" | "keyword" | "split" | "climb" | "swell" | "sift" | "gather" | "gild"
  | "weigh" | "shortlist" | "pick" | "line";
export interface Plan {
  readonly beats: { readonly [B in BeatName]?: Beat };
  /** Set once the results are in: when, and when the picture has finished, in picture time. */
  readonly done: { readonly arrived: number; readonly end: number } | null;
}

export function planFor(seen: Arrived): Plan {
  const beats: { [B in BeatName]?: Beat } = { grow: { start: 0, length: 1.3 } };
  let ready = 1.0; // when the part before has been seen
  const add = (name: BeatName, arrived: number, length: number, seenAfter: number) => {
    const start = Math.max(arrived, ready);
    beats[name] = { start, length };
    ready = start + seenAfter;
  };

  // Keyword search runs beside the others, so it neither waits for them nor holds them up.
  if (seen.keyword) beats.keyword = { start: Math.max(seen.keyword.at, 1.0), length: 1.0 };
  if (seen.imagined) add("split", seen.imagined.at, 0.6, 0.35);
  if (seen.meaning) add("climb", seen.meaning.at, 1.3, 0.85);
  if (seen.found) {
    if (beats.keyword) ready = Math.max(ready, beats.keyword.start + 0.7);
    add("swell", seen.found.at, 0.7, 0.85);
  }
  if (seen.scored) add("sift", seen.scored.at, 1.4, 1.3);
  if (seen.pooled) {
    add("gather", seen.pooled.at, 1.3, 0.85);
    add("gild", 0, 0.9, 0.8);
  }
  if (seen.rated) add("weigh", seen.rated.at, 1.0, 0.8);
  if (seen.shortlisted) add("shortlist", seen.shortlisted.at, 0.6, 0.35);

  if (!seen.results) return { beats, done: null };
  const arrived = seen.results.at;
  add("pick", arrived, 0.45, 0.38);
  add("line", 0, 0.37, 0.37 + 0.15);
  return { beats, done: { arrived, end: ready } };
}

/** Real seconds to picture time: the same until the results arrive, then faster if needed. */
export function pictureTime(plan: Plan, now: number): number {
  if (!plan.done || now <= plan.done.arrived) return now;
  const { arrived, end } = plan.done;
  return arrived + ((now - arrived) / ENDING) * (end - arrived);
}

/** When the results are uncovered, in real seconds. Null until they arrive. */
export const revealAt = (plan: Plan): number | null =>
  plan.done ? plan.done.arrived + ENDING : null;

const clamp = (value: number) => Math.min(1, Math.max(0, value));
export const smooth = (p: number) => { const t = clamp(p); return t * t * (3 - 2 * t); };

/** How far a part has got, 0 to 1. `lag` (0 to 1) starts one member of a group later. */
export function progress(plan: Plan, name: BeatName, time: number, lag = 0): number {
  const beat = plan.beats[name];
  if (!beat) return 0;
  const own = lag === 0 ? beat.length : beat.length * 0.7;
  return smooth((time - beat.start - lag * beat.length * 0.3) / own);
}
