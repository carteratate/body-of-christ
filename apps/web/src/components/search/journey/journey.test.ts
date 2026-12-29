import { describe, expect, it } from "vitest";
import { arrivedBy, sum, tally, type JourneyEvent } from "./events";
import { layoutFor, radius } from "./layout";
import { ENDING, pictureTime, planFor, revealAt } from "./schedule";
import saved from "./preview/searches.json";

const SEARCHES = saved as unknown as { key: string; events: JourneyEvent[] }[];
const all = (events: JourneyEvent[]) => arrivedBy(events, Infinity);

describe("the reader never waits for the animation", () => {
  it.each(SEARCHES)("$key: every beat is over ENDING seconds after the results", ({ events }) => {
    for (const squeeze of [1, 0.25, 0.02]) {
      const plan = planFor(all(events.map((e) => ({ ...e, at: e.at * squeeze }))));
      const results = events.at(-1)!.at * squeeze;
      expect(revealAt(plan)).toBeCloseTo(results + ENDING);
      const end = pictureTime(plan, results + ENDING);
      for (const beat of Object.values(plan.beats)) expect(end).toBeGreaterThanOrEqual(beat.start + beat.length - 1e-6);
    }
  });

  it("a late step never moves a part that has already begun", () => {
    const { events } = SEARCHES[0];
    const whole = planFor(all(events)).beats;
    for (const { at } of events) {
      for (const [name, beat] of Object.entries(planFor(arrivedBy(events, at)).beats)) {
        expect(whole[name as keyof typeof whole]).toEqual(beat);
      }
    }
  });
});

describe("the counts", () => {
  it.each(SEARCHES)("$key: parts add up, and each step is no larger than the last", ({ events }) => {
    const seen = all(events);
    const shown = tally(seen.results!.shown);
    for (const [key, c] of Object.entries(seen.found!.collections)) {
      const pool = (seen.scored!.sent[key] ?? 0) + (seen.pooled!.joined[key] ?? 0);
      expect(c.lanes.reduce((t, l) => t + l.count, 0)).toBe(c.read);
      expect(c.read).toBeLessThanOrEqual(c.found);
      expect(seen.scored!.sent[key]).toBeLessThanOrEqual(c.read);
      expect(seen.rated!.kept[key] ?? 0).toBeLessThanOrEqual(pool);
      expect(shown[key] ?? 0).toBeLessThanOrEqual(seen.shortlisted!.reads[key] ?? 0);
    }
    expect(sum(seen.scored!.sent) + sum(seen.pooled!.joined)).toBe(seen.pooled!.total);
  });
});

describe("the layout", () => {
  const sizes = [[360, 400], [390, 550], [620, 290], [1060, 760], [1900, 1000]];
  it.each(SEARCHES)("$key: fits, keeps the library's order, and overlaps nothing", ({ events }) => {
    for (const [width, height] of sizes) {
      const layout = layoutFor({ width, height }, { width: 300, height: 60 }, all(events), { widths: "gentle", labels: true })!;
      const bySize = [...layout.columns].sort((a, b) => b.words - a.words);
      bySize.slice(1).forEach((c, i) => expect(c.bar.width).toBeLessThan(bySize[i].bar.width));
      const lanes = layout.columns.flatMap((c) => c.lanes.counted).map((l) => ({ ...l, r: radius(layout.unit, l.count) }));
      lanes.forEach((a, i) => {
        expect(a.x - a.r).toBeGreaterThanOrEqual(0);
        expect(a.x + a.r).toBeLessThanOrEqual(width);
        expect(a.y + a.r).toBeLessThan(layout.barY);
        for (const b of lanes.slice(i + 1)) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(a.r + b.r - 0.5);
      });
      const { pool, kept, shown } = layout.gold;
      expect(layout.siftY).toBeGreaterThan(pool);
      expect(pool).toBeGreaterThan(kept);
      expect(kept).toBeGreaterThan(shown);
      expect(shown).toBeGreaterThan(0);
    }
  });
});
