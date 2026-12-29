import { isRecord } from "./json";

/**
 * What a running search tells the search animation, one step at a time, as each finishes
 * (services/api/app/rag/progress.py). Every count is of distinct passages, so parts may be
 * added up. It is only for the picture: a report that is missing or malformed is left out,
 * and never fails a search.
 */
export type LaneKind = "question" | "imagined" | "keyword";
export type Counts = Readonly<Record<string, number>>;
export interface Lane { readonly kind: LaneKind; readonly count: number }

export type SearchProgress =
  /** How many sample passages will be written for each collection. */
  | { readonly type: "planned"; readonly samples: Counts }
  /** One sample passage is written, so the search by it can start: the first for its
   *  collection is 0. They are written side by side, and each takes its own time. */
  | { readonly type: "written"; readonly collection: string; readonly sample: number }
  | { readonly type: "keyword" }
  /** The passages each collection's searches found that go on to be read, split by search. A
   *  passage several searches found belongs to one of them. */
  | { readonly type: "found"; readonly collections: Readonly<Record<string, readonly Lane[]>> }
  /** Cohere has read each collection's list: how many each sends on. */
  | { readonly type: "scored"; readonly sent: Counts }
  /** The passages named from memory are found. */
  | { readonly type: "named" }
  /** Everything Luna will rate. `joined`: named passages that Cohere had not sent. */
  | { readonly type: "pooled"; readonly total: number; readonly joined: number }
  | { readonly type: "rated"; readonly kept: number };

/** The browser adds the first and last. `at`: seconds since the search began. */
export type SearchStep = (
  | { readonly type: "started"; readonly collections: readonly string[] }
  | SearchProgress
  | { readonly type: "results"; readonly count: number }
) & { readonly at: number };

/** Seconds since `startedAt`, the clock every step is timed by. */
export const secondsSince = (startedAt: number): number => (Date.now() - startedAt) / 1000;

const isCount = (value: unknown): value is number =>
  typeof value === "number" && Number.isInteger(value) && value >= 0;

function counts(value: unknown): Counts | null {
  return isRecord(value) && Object.values(value).every(isCount) ? value as Counts : null;
}

function lanes(value: unknown): Lane[] | null {
  if (!Array.isArray(value)) return null;
  const read = value.flatMap((lane: unknown): Lane[] => {
    if (!isRecord(lane) || !isCount(lane.count)) return [];
    const { kind, count } = lane;
    return kind === "question" || kind === "imagined" || kind === "keyword" ? [{ kind, count }] : [];
  });
  return read.length === value.length ? read : null;
}

/** One report, or null for anything this page does not know. */
export function parseSearchProgress(value: unknown): SearchProgress | null {
  if (!isRecord(value)) return null;
  switch (value.kind) {
    case "keyword": case "named": return { type: value.kind };
    case "planned": {
      const samples = counts(value.samples);
      return samples && { type: "planned", samples };
    }
    case "written":
      return typeof value.collection === "string" && isCount(value.sample)
        ? { type: "written", collection: value.collection, sample: value.sample } : null;
    case "found": {
      if (!isRecord(value.collections)) return null;
      const read = Object.entries(value.collections).map(([key, found]) => [key, lanes(found)] as const);
      return read.every(([, found]) => found)
        ? { type: "found", collections: Object.fromEntries(read) as Record<string, Lane[]> } : null;
    }
    case "scored": {
      const sent = counts(value.sent);
      return sent && { type: "scored", sent };
    }
    case "pooled":
      return isCount(value.total) && isCount(value.joined)
        ? { type: "pooled", total: value.total, joined: value.joined } : null;
    case "rated": return isCount(value.kept) ? { type: "rated", kept: value.kept } : null;
    default: return null;
  }
}
