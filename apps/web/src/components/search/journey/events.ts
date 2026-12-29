/**
 * What the search animation is told, one step at a time. The mock-up replays these from
 * saved searches; a server could send the same ones as each step finishes. Every count is
 * of distinct passages, so parts may be added up.
 */
export type LaneKind = "question" | "imagined" | "keyword";
export type Counts = Readonly<Record<string, number>>;

export interface FoundInCollection {
  /** Distinct passages this collection's searches found. */
  readonly found: number;
  /** How many of them go on to be read. */
  readonly read: number;
  /** `read`, split by search. A passage several searches found belongs to one of them. */
  readonly lanes: readonly { readonly kind: LaneKind; readonly count: number }[];
}

type Step =
  | { type: "started"; collections: readonly { key: string; words: number }[] }
  | { type: "keyword"; finds: Counts }
  /** How many sample passages were written for each collection. */
  | { type: "imagined"; answers: Counts }
  /** One sample passage is written, so the search by it can start: the first for its
   *  collection is 0. They are written side by side, and each takes its own time. */
  | { type: "written"; collection: string; sample: number }
  | { type: "meaning" }
  | { type: "found"; collections: Readonly<Record<string, FoundInCollection>> }
  /** Cohere has read each collection's list: how many each sends on. */
  | { type: "scored"; sent: Counts }
  /** Terra has named passages from memory. */
  | { type: "named"; named: number }
  /** Everything Luna will rate. `joined`: named passages that Cohere had not sent. */
  | { type: "pooled"; total: number; joined: Counts }
  | { type: "rated"; kept: Counts }
  /** What Terra reads before choosing. */
  | { type: "shortlisted"; reads: Counts }
  /** The collection of each passage shown, in order. */
  | { type: "results"; shown: readonly string[] };

/** `at`: seconds since the search began. */
export type JourneyEvent = Step & { readonly at: number };
export type EventType = JourneyEvent["type"];
type EventOf<T extends EventType> = Extract<JourneyEvent, { type: T }>;

/** The events that have arrived, by type. Nothing downstream can see a later one. `written`:
 *  when each sample passage was, by `sampleKey`. */
export type Arrived = { readonly [T in Exclude<EventType, "written">]?: EventOf<T> } & { readonly written: Readonly<Record<string, number>> };
export const sampleKey = (collection: string, sample: number) => `${collection}/${sample}`;

export function arrivedBy(events: readonly JourneyEvent[], now: number): Arrived {
  const seen: Partial<Record<EventType, JourneyEvent>> = {};
  const written: Record<string, number> = {};
  for (const event of events) {
    if (event.at > now) continue;
    if (event.type === "written") written[sampleKey(event.collection, event.sample)] = event.at;
    else seen[event.type] = event;
  }
  return { ...seen, written } as Arrived;
}

export const sum = (counts: Counts): number =>
  Object.values(counts).reduce((total, n) => total + n, 0);

export function tally(keys: readonly string[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const key of keys) counts[key] = (counts[key] ?? 0) + 1;
  return counts;
}
