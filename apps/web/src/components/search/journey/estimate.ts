import type { Counts, Lane, LaneKind } from "@/lib/search-progress";
import measured from "./estimates.json";

/**
 * What a typical search looks like, measured on 75 saved ones, so a funnel can set off before
 * its count is in and only its size need settle afterwards. Never shown as a number.
 */
export interface Estimate {
  /** When steps usually finish, in seconds. */
  readonly at: { readonly written: number; readonly found: number; readonly named: number; readonly rated: number; readonly results: number };
  /** Per collection. */
  readonly sent: number;
  /** In all. */
  readonly joined: number; readonly pool: number; readonly kept: number; readonly shown: number;
}
export interface ExpectedLane { readonly kind: LaneKind; readonly usual: number; readonly most: number }

/** Thousands of words in each collection, counted on 31 Dec 2026. Never shown: they only set
 *  the order and widths of the library bar, which can trail a growing library unnoticed. */
const WORDS = measured.words as Record<string, number>;
export const wordsIn = (key: string): number => (WORDS[key] ?? 400) * 1000;

const SIZES = measured.sizes as Record<string, Omit<Estimate, "pool">>;
const LANES = measured.lanes as Record<string, { usual: number[]; most: number[] }>;

export function estimateFor(collections: number): Estimate {
  const nearest = [1, 3, 9].reduce((a, b) => (Math.abs(b - collections) < Math.abs(a - collections) ? b : a));
  const usual = SIZES[String(nearest)];
  return { ...usual, pool: usual.sent * collections + usual.joined };
}

/** How many searches a collection gets is settled before the search starts: one by the
 *  question, one by keyword, and one for each sample passage written for it. The server says
 *  how many those are (`planned`) as it starts; until then, the usual number. */
export function expectedLanes(key: string, collections: number, planned?: Counts): ExpectedLane[] {
  const samples = planned?.[key] ?? (key === "bible" ? (collections === 1 ? 8 : 4) : key === "papal" ? 3 : 1);
  const { usual, most } = LANES[`${key}/${samples + 2}`]
    ?? { usual: Array<number>(samples + 2).fill(20), most: Array<number>(samples + 2).fill(35) };
  return usual.map((n, i) => ({
    kind: i === 0 ? "question" : i === usual.length - 1 ? "keyword" : "imagined", usual: n, most: most[i],
  }));
}

/** The real counts in the expected places. Were a search ever to have more sample passages
 *  than expected, the last place holds the rest; with fewer, places stay empty. */
export function countsInPlace(expected: readonly ExpectedLane[], real: readonly Lane[]): number[] {
  const samples = real.filter((l) => l.kind === "imagined").map((l) => l.count);
  const places = expected.length - 2;
  const of = (kind: LaneKind) => real.find((l) => l.kind === kind)?.count ?? 0;
  return expected.map(({ kind }, i) => {
    if (kind !== "imagined") return of(kind);
    return i < places ? samples[i - 1] ?? 0 : samples.slice(i - 1).reduce((a, b) => a + b, 0);
  });
}
