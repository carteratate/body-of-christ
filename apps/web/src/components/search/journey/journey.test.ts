import { describe, expect, it } from "vitest";
import type { SearchStep } from "@/lib/search-progress";
import { arrivedBy } from "./events";
import { countsInPlace } from "./estimate";
import { layoutFor, threadAt, radius } from "./layout";
import { LATE, flowOf, speck } from "./funnels";
import { ENDING, edge, pictureTime, planFor, progress, revealAt, type StageName } from "./schedule";
import saved from "./preview/searches.json";

const SEARCHES = saved as unknown as { key: string; events: SearchStep[] }[];
const all = (events: SearchStep[]) => arrivedBy(events, Infinity);

describe("the reader never waits for the animation", () => {
  it.each(SEARCHES)("$key: every movement is over ENDING seconds after the results", ({ events }) => {
    for (const squeeze of [1, 0.25, 0.02]) {
      const plan = planFor(all(events.map((e) => ({ ...e, at: e.at * squeeze }))));
      const results = events.at(-1)!.at * squeeze;
      expect(revealAt(plan)).toBeCloseTo(results + ENDING);
      const end = pictureTime(plan, results + ENDING);
      for (const stage of Object.values(plan.stages)) expect(end).toBeGreaterThanOrEqual(stage!.end! - 1e-6);
    }
  });

  it.each(SEARCHES)("$key: nothing jumps or goes backwards, whenever a step arrives", ({ events }) => {
    const names: StageName[] = ["open", "quick", "keyword", "rise", "named", "sift", "gather", "weigh", "pick", "line",
      ...Object.keys(all(events).written).map((sample) => `rise:${sample}` as const)];
    const step = 1 / 60;
    const last = events.at(-1)!.at;
    const were = names.map(() => 0);
    for (let now = 0; now < last; now += step) {
      const plan = planFor(arrivedBy(events, now));
      names.forEach((name, i) => {
        const p = progress(plan, name, pictureTime(plan, now));
        expect(p).toBeGreaterThanOrEqual(were[i] - 1e-6);
        expect(p - were[i]).toBeLessThan(0.05);
        were[i] = p;
      });
    }
  });

  it.each(SEARCHES)("$key: each sample passage's search lands in its own time, and all before the next step", ({ events }) => {
    const seen = all(events);
    const plan = planFor(seen);
    const samples = Object.entries(seen.written);
    expect(samples.length).toBe(Object.values(seen.found!.collections).flat().filter((l) => l.kind === "imagined").length);
    for (const [sample, at] of samples) {
      const stage = plan.stages[`rise:${sample}`]!;
      expect(stage.end!).toBeGreaterThan(at);
      expect(stage.end!).toBeLessThanOrEqual(plan.stages.rise!.end! + 1e-6);
    }
    if (samples.length > 3) expect(new Set(samples.map(([sample]) => plan.stages[`rise:${sample}`]!.end)).size).toBeGreaterThan(2);
  });

  it("a step the search never reported is over once the one after it is", () => {
    const [{ events }] = SEARCHES;
    const pooled = events.find((e) => e.type === "pooled")!.at;
    const { stages } = planFor(arrivedBy(events.filter((e) => !["keyword", "found", "scored", "named"].includes(e.type)), pooled));
    for (const name of ["keyword", "rise", "sift", "named"] as const) expect(stages[name]!.arrived).toBe(pooled);
  });

  it("a server that reports nothing still gets its results shown on time", () => {
    const { events } = SEARCHES[0];
    const plan = planFor(all(events.filter((e) => e.type === "started" || e.type === "results")));
    expect(revealAt(plan)).toBeCloseTo(events.at(-1)!.at + ENDING);
  });

  it("a step that never finishes never lands", () => {
    const plan = planFor(arrivedBy(SEARCHES[0].events, 1));
    expect(progress(plan, "rise", 60)).toBeLessThan(0.91);
    expect(plan.stages.sift).toBeUndefined();
  });
});

describe("the counts", () => {
  it.each(SEARCHES)("$key: parts add up, and each step is no larger than the last", ({ events }) => {
    const seen = all(events);
    const read = (key: string) => seen.found!.collections[key].reduce((total, lane) => total + lane.count, 0);
    for (const [key, sent] of Object.entries(seen.scored!.sent)) expect(sent).toBeLessThanOrEqual(read(key));
    const sent = Object.values(seen.scored!.sent).reduce((a, b) => a + b, 0);
    expect(sent + seen.pooled!.joined).toBe(seen.pooled!.total);
    expect(seen.rated!.kept).toBeLessThanOrEqual(seen.pooled!.total);
    expect(seen.results!.count).toBeLessThanOrEqual(seen.rated!.kept);
  });
});

describe("the layout", () => {
  const sizes = [[360, 400], [390, 550], [620, 290], [1060, 760], [1900, 1000]];
  it.each(SEARCHES)("$key: fits, keeps the library's order, and overlaps nothing", ({ events }) => {
    for (const [width, height] of sizes) for (const logo of [false, true]) {
      const layout = layoutFor({ width, height }, { width: 300, height: 60 }, all(events).started!.collections, { widths: "gentle", words: true, logo })!;
      const bySize = [...layout.columns].sort((a, b) => b.words - a.words);
      bySize.slice(1).forEach((c, i) => expect(c.bar.width).toBeLessThan(bySize[i].bar.width));
      const lanes = layout.columns.flatMap((c) => {
        const counts = countsInPlace(c.lanes, all(events).found!.collections[c.key]);
        expect(counts.reduce((a, b) => a + b, 0)).toBe(all(events).found!.collections[c.key].reduce((total, lane) => total + lane.count, 0));
        return c.lanes.map((l, i) => ({ ...l, r: radius(layout.unit, counts[i]) }));
      });
      lanes.forEach((a, i) => {
        // The gold thread is clear of every collection.
        for (let t = 0; t <= 1; t += 0.02) {
          const p = threadAt(layout.named, t);
          expect(Math.hypot(a.x - p.x, a.y - p.y)).toBeGreaterThan(a.r + 3);
        }
        expect(a.x + a.r).toBeLessThanOrEqual(width);
        expect(a.y + a.r).toBeLessThan(layout.barY);
        for (const b of lanes.slice(i + 1)) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(a.r + b.r - 0.5);
      });
      expect(layout.columns[0].bar.x).toBeGreaterThan(layout.named.foot.x + 4);
      expect(layout.columns[0].sift - radius(layout.unit, 25)).toBeGreaterThan(layout.named.x + 4);
      const { pool, kept, shown } = layout.gold;
      expect(layout.siftY).toBeGreaterThan(pool);
      expect(pool).toBeGreaterThan(kept);
      expect(kept).toBeGreaterThan(shown);
      expect(shown - radius(layout.unit, 20)).toBeGreaterThan(layout.logo ? layout.logo.top + layout.logo.height : 0);
    }
  });
});

describe("window light", () => {
  it("has one set behind the light, which only gains speed once its step is done and is in soon after", () => {
    const wrong = new Set<string>();
    for (const { key, events } of SEARCHES) {
      const plan = planFor(all(events));
      for (const [name, stage] of Object.entries(plan.stages).map(([name, stage]) => [name, stage!] as const)) for (const rim of [0, 0.45]) for (let n = 0; n < 12; n++) {
        const known = stage.arrived! - stage.start, landed = stage.end! - stage.start;
        const climb = (age: number) => progress(plan, name as StageName, stage.start + age);
        const flow = flowOf(climb, known, landed, rim);
        let before: ReturnType<typeof speck> = null;
        let speed = 0;
        let bursts = 0;
        for (let age = 0; age < landed + 3; age += 1 / 60) {
          const height = climb(age);
          const s = speck(n, 12, 3, height, age, flow);
          if (s) {
            if (s.up >= height) wrong.add(`${key} ${name}: ahead of the light`);
            if (age >= landed + LATE) wrong.add(`${key} ${name}: late`);
            const now = before ? s.up - before.up : 0;
            if (now < 0 || (age > flow.begin + 2 / 60 && now < speed - 1e-9)) wrong.add(`${key} ${name}: slows down`);
            speed = now;
            if (!before) bursts++;
          }
          // Nothing blinks in or out.
          // The last stretch is under the bubble.
          if ((s ?? before ?? { up: 0 }).up < 0.9 && Math.abs((s?.shown ?? 0) - (before?.shown ?? 0)) >= 0.35) wrong.add(`${key} ${name}: blinks`);
          before = s;
        }
        if (bursts !== 1) wrong.add(`${key} ${name}: ${bursts} bursts`);
      }
    }
    expect([...wrong]).toEqual([]);
  });
});

describe("the gold border", () => {
  it("stays dark until the last funnel is at the top", () => {
    for (const search of SEARCHES) {
      const plan = planFor(all(search.events));
      for (let time = plan.stages.line!.start; time <= plan.done!.end; time += 0.01) {
        if (edge(plan, time) > 0) expect(progress(plan, "line", time)).toBeGreaterThan(0.95);
      }
      expect(edge(plan, plan.done!.end)).toBe(1);
    }
  });
});
