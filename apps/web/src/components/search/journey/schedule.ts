import { sampleKey, type Arrived } from "./events";
import { estimateFor, expectedLanes } from "./estimate";

/**
 * When each part of the picture moves. There is one slow movement at a time. Each sets off
 * for where it usually ends, slows as its usual time passes, and lands only once its step has
 * really finished. When the results arrive, whatever is still to play is squeezed into
 * `ENDING` seconds: the longest a reader ever waits for the animation.
 */
export const ENDING = 1.7;
export const FADE = 0.5;
/** How long the gold border takes to light, once the last funnel has touched the top. */
const EDGE = 0.4;

export type StageName = "open" | "quick" | "keyword" | "rise" | "named" | "sift" | "gather" | "weigh" | "pick" | "line"
  /** The search by one sample passage, by `sampleKey`. `rise` is all of them together. */
  | `rise:${string}`;
export interface Stage {
  readonly start: number;
  /** When it usually lands. */
  readonly expected: number;
  /** When its step really finished, once it has. */
  readonly arrived: number | null;
  /** When it lands, known once its step has finished. */
  readonly end: number | null;
}
export interface Plan {
  readonly stages: { readonly [S in StageName]?: Stage };
  /** Set once the results are in: when, and when the picture has finished, in picture time. */
  readonly done: { readonly arrived: number; readonly end: number } | null;
}

export function planFor(seen: Arrived): Plan {
  const stages: { [S in StageName]?: Stage } = {};
  if (!seen.started) return { stages, done: null };
  const usual = estimateFor(seen.started.collections.length).at;
  // A search of one collection is quicker throughout, so its movements are too.
  const pace = Math.min(1, Math.max(0.75, usual.results / 15.9));
  const last = seen.results?.at ?? null;
  // A step that was never reported is over once the one after it is.
  const pooled = seen.pooled?.at ?? last;
  const scored = seen.scored?.at ?? pooled;
  const found = seen.found?.at ?? scored;

  const add = (name: StageName, start: number | null | undefined, expected: number, arrived: number | null, least: number, finish: number) => {
    if (start === null || start === undefined) return null;
    const end = arrived === null ? null
      : arrived <= start ? start + least * pace : Math.max(start + least * pace, arrived + finish);
    stages[name] = { start, expected: Math.max(expected, start + least * pace * 0.6), arrived, end };
    return end;
  };
  const before = (end: number | null, by: number) => (end === null ? null : end - by);

  add("open", 0, 0, 0, 1.9, 0);
  const begin = 1.4 * pace;
  // All of a collection's searches set off together. Those that need no sample passage are
  // back soon; the ones that do (`rise`) take as long as the writing does. The search by the
  // question reports nothing of its own, so it simply takes its usual quick time.
  add("quick", begin, 0, begin, 3.0, 0);
  const keyword = add("keyword", begin, 2.2, seen.keyword?.at ?? found, 3.0, 1.0);
  const slow = add("rise", begin, usual.found, found, 4.2, 1.3 * pace);
  // Each lands once its own passage is written and has had the usual time to be searched by, or
  // when every search is known to be done.
  const searching = usual.found - usual.written;
  for (const key of seen.started.collections) {
    const samples = expectedLanes(key, seen.started.collections.length, seen.planned?.samples).length - 2;
    for (let i = 0; i < samples; i++) {
      const name = sampleKey(key, i);
      const written = seen.written[name];
      const searched = written === undefined ? found : Math.min(written + searching, found ?? Infinity);
      add(`rise:${name}`, begin, usual.found, searched, 3.2, 1.3 * pace);
    }
  }
  const risen = keyword === null || slow === null ? null : Math.max(keyword, slow);
  // The search waits only so long for the named passages, then goes on without them.
  const names = seen.named && pooled !== null ? Math.min(seen.named.at, pooled) : seen.named?.at ?? pooled;
  const named = add("named", begin, usual.named, names, 4.2, 1.0 * pace);
  const sifted = add("sift", before(risen, 0.15), 0, scored, 1.9, 0.9);
  // The gold thread joins with the rest, so both must have landed.
  const both = sifted === null || named === null ? null : Math.max(sifted - 0.2, named - 0.1);
  const gathered = add("gather", both, 0, pooled, 1.9, 0.9);
  // The two long waits, Luna's and Terra's, get the two longest movements.
  const weighed = add("weigh", before(gathered, 0.2), usual.rated, seen.rated?.at ?? last, 3.2, 1.0);
  const picked = add("pick", before(weighed, 0.45), usual.results, last, 1.2, 0.5);
  const drawn = add("line", before(picked, 0.06), 0, last, 0.95, 0);

  return { stages, done: last === null || drawn === null ? null : { arrived: last, end: drawn + EDGE - 0.1 } };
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

/** Before its step is known to be done: about 70% of the way at the usual time, then ever
 *  slower, never past 90%. */
function creep({ start, expected }: Stage, time: number): number {
  const u = Math.max(0, (time - start) / (expected - start));
  return 0.9 * (1 - Math.exp(-((1.3 * u) ** 1.5)));
}

/** How far a movement has got, 0 to 1. */
export function progress(plan: Plan, name: StageName, time: number): number {
  const stage = plan.stages[name];
  if (!stage || time <= stage.start) return 0;
  const { start, arrived, end } = stage;
  if (arrived !== null && arrived <= start) return smooth((time - start) / (end! - start));
  if (arrived === null || time <= arrived) return creep(stage, time);
  // From wherever it was, at the speed it was going, to a gentle landing.
  const length = end! - arrived;
  const from = creep(stage, arrived);
  const speed = Math.min((from - creep(stage, arrived - 0.02)) / 0.02, (3 * (1 - from)) / length);
  const q = clamp((time - arrived) / length);
  return (2 * q ** 3 - 3 * q ** 2 + 1) * from + (q ** 3 - 2 * q ** 2 + q) * length * speed + (3 * q ** 2 - 2 * q ** 3);
}

/** The gold border: dark until the last funnel reaches it. */
export function edge(plan: Plan, time: number): number {
  return plan.done ? smooth((time - (plan.done.end - EDGE)) / EDGE) : 0;
}

/** How far a size has moved from the usual to the real one. */
export function settled(plan: Plan, name: StageName, time: number): number {
  const stage = plan.stages[name];
  if (!stage || stage.arrived === null) return 0;
  if (stage.arrived <= stage.start) return time > stage.start ? 1 : 0;
  return smooth((time - stage.arrived) / (stage.end! - stage.arrived));
}
