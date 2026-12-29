import { getCollectionMeta } from "@/lib/collections";
import type { Scene } from "./draw";
import { words } from "./draw";
import { progress, type BeatName, type Plan } from "./schedule";

const COUNT = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
const many = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;

export interface Caption {
  readonly main: string;
  readonly detail: string;
  /** Show what the three kinds of bubble mean, in place of the detail. */
  readonly legend?: boolean;
}

/** One line for what is happening now, in words for someone who knows nothing of search. */
export function captionFor(scene: Scene, plan: Plan, time: number, showNamed: boolean): Caption {
  const { totals, seen, counted } = scene;
  const begun = (name: BeatName, by = 0.25) => progress(plan, name, time) > by;
  const n = counted.columns.length;
  if (begun("pick")) return { main: many(totals.shown, "passage to read", "passages to read"), detail: "" };
  if (begun("shortlist")) return {
    main: "Choosing the most worthwhile",
    detail: totals.reads < totals.kept ? `Reading the best ${totals.reads} together` : `Reading all ${totals.reads} together`,
  };
  if (begun("weigh")) return totals.kept < totals.pool
    ? { main: `${totals.kept} could help`, detail: `The other ${totals.pool - totals.kept} are set aside` }
    : { main: `All ${totals.kept} could help`, detail: "" };
  if (begun("gather")) return {
    main: `Weighing ${totals.pool} passages side by side`,
    detail: showNamed && totals.joined ? `${totals.joined} of them named from memory by the AI` : "Each is read against your question",
  };
  if (begun("sift")) return {
    main: n > 1 ? "Each collection offers its best" : "Keeping the best",
    detail: `${totals.sent} of the ${totals.read} most promising go on`,
  };
  if (begun("swell")) return { main: `${totals.found} passages found`, detail: "", legend: true };
  if (begun("climb", 0.05)) return { main: "Searching by meaning and by keyword", detail: "", legend: true };
  if (begun("split", 0.05)) return { main: "Searching by meaning and by keyword", detail: "", legend: true };
  if (time > 2.4) return { main: "Imagining what a helpful passage would say", detail: "Then looking for real ones like it" };
  const total = seen.started!.collections.reduce((t, c) => t + c.words, 0);
  const first = getCollectionMeta(counted.columns[0].key)?.label ?? "one collection";
  return {
    main: "Opening the library",
    detail: `${words(total)} in ${n === 1 ? first : `${COUNT[n] ?? n} collections`}`,
  };
}
