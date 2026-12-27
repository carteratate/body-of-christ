import { describe, expect, it } from "vitest";
import { band, bar, groupReasons, keptLine, lanes, limitText, partHelp, partName, problemText, percent, scaleOf, slices, WIDTH } from "./funnel";
import type { FunnelCounts, FunnelPart } from "./types";

const grades = { "4": 0, "3": 0, "2": 0, "1": 0, "0": 0, unjudged: 0 };
const part = (key: string, came_in: number, out: number, added = 0): FunnelPart => ({
  key,
  stages: [],
  came_in,
  out,
  cut: came_in + added - out,
  added,
  out_grades: grades,
  cut_grades: grades,
  reasons: [],
});
const path = (key: string, out: number) => ({ ...part(key, out, out), only_here: 0 });
const f: FunnelCounts = {
  found: 12,
  paths: [path("path:query", 7), path("path:fts", 6), path("path:hyde", 8)],
  parts: [part("merge", 12, 12), part("shortlist", 12, 10), part("shown", 10, 0)],
};

describe("the funnel's geometry", () => {
  it("never draws a smaller count wider, nor anything as wide as the whole collection", () => {
    const scale = scaleOf([f]);
    expect(scale).toBe(21);
    const ws = f.parts.map((p) => bar(p.out, scale).w);
    expect(ws[0]).toBeGreaterThan(ws[1]);
    expect(ws[2]).toBe(0);
    expect(bar(scale, scale).w).toBeLessThan(WIDTH);
  });
  it("keeps the searches inside the drawing, apart from each other", () => {
    const l = lanes(f.paths, scaleOf([f]));
    expect(l[0].x).toBeGreaterThanOrEqual(-1e-9);
    expect(l[2].x + l[2].w).toBeLessThanOrEqual(WIDTH + 1e-9);
    expect(l[1].x).toBeGreaterThan(l[0].x + l[0].w);
  });
  it("shows one passage of a thousand, and nothing for none", () => {
    expect(bar(1, 1000).w).toBeGreaterThan(1);
    expect(bar(0, 1000).w).toBe(0);
  });
  it("fills a bar exactly with its grades", () => {
    const at = { x: 10, w: 40 };
    const s = slices(at, { ...grades, "4": 1, "2": 2, unjudged: 1 });
    expect(s.map((x) => x.grade)).toEqual(["4", "2", "unjudged"]);
    expect(s[2].x + s[2].w).toBeCloseTo(50);
  });
  it("joins two bars edge to edge", () => {
    expect(band({ x: 0, w: 100 }, { x: 25, w: 50 }, 20)).toBe("0,0 100,0 75,20 25,20");
  });
});

describe("the funnel's words", () => {
  it("never rounds a loss away", () => {
    expect(percent(16, 31462)).toBe("0.05%");
    expect(percent(999, 1000)).toBe("99%");
    expect(percent(0, 5)).toBe("0%");
    expect(percent(3, 0)).toBe("—");
  });
  it("says what happened at a part", () => {
    expect(keptLine(part("cohere", 10, 8))).toBe("80% kept");
    expect(keptLine(part("cohere", 10, 10))).toBe("all kept");
    expect(keptLine(part("limits", 0, 1, 1))).toBe("1 added");
    expect(keptLine(part("limits", 5, 4, 1))).toBe("1 added, 2 cut");
    expect(keptLine(part("ai", 0, 0))).toBe("nothing left");
  });
  it("counts cuts made for one reason together, and invents none", () => {
    const cut = (reason: string | null, count: number, decision = "dropped") => ({ stage: "s", decision, reason, count });
    expect(
      groupReasons([
        cut("rank 4 in church-fathers is past the collection trim of 3", 1),
        cut("Cohere rank 5 in church-fathers is past the seat trim of 3", 1),
        cut(null, 5, "unrecorded"),
        cut("beyond_seats", 1),
      ]),
    ).toEqual([
      { text: "no reason recorded", stage: "s", count: 5 },
      { text: "past the top 3 of its collection", stage: "s", count: 2 },
      { text: "past the top few of its collection", stage: "s", count: 1 },
    ]);
  });
  it("calls a number a limit only where it is one, and says of what", () => {
    expect(limitText("collection_trim", [5])).toBeNull();
    expect(limitText("quota_cap", [3])).toContain("per collection");
  });
  it("explains the last limits by what the setup leaves them to do", () => {
    expect(partHelp("limits", ["cohere", "limits"])).toContain("too low a score");
    expect(partHelp("limits", ["ai", "limits"])).not.toContain("too low a score");
    expect(partHelp("cohere", ["cohere", "limits"])).not.toContain("best few");
  });
  it("flags a failed search only where it failed", () => {
    const p = [{ part: "path:query", collections: ["summa"] }];
    expect(problemText(p, "path:query", "summa")).toContain("failed");
    expect(problemText(p, "path:query", "bible")).toBeNull();
    expect(problemText(p, "path:query", null)).toContain("in Summa");
    expect(problemText(p, "path:fts", "summa")).toBeNull();
  });
  it("names every search", () => {
    expect(partName("path:hyde")).toBe("Sample-answer search (HyDE)");
    expect(partName("path:citations")).toBe("AI-named passages");
  });
});
