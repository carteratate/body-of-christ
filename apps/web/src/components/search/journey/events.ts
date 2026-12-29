import type { SearchStep } from "@/lib/search-progress";

type StepType = SearchStep["type"];
type StepOf<T extends StepType> = Extract<SearchStep, { type: T }>;

/** The steps that have arrived, by type. Nothing downstream can see a later one. `written`:
 *  when each sample passage was, by `sampleKey`. */
export type Arrived = { readonly [T in Exclude<StepType, "written">]?: StepOf<T> } & { readonly written: Readonly<Record<string, number>> };
export const sampleKey = (collection: string, sample: number) => `${collection}/${sample}`;

export function arrivedBy(events: readonly SearchStep[], now: number): Arrived {
  const seen: Partial<Record<StepType, SearchStep>> = {};
  const written: Record<string, number> = {};
  for (const event of events) {
    if (event.at > now) continue;
    if (event.type === "written") written[sampleKey(event.collection, event.sample)] = event.at;
    else seen[event.type] = event;
  }
  return { ...seen, written } as Arrived;
}
