import { describe, expect, it } from "vitest";
import { PRESETS } from "./plain";
import type { WeightRow } from "./types";
import { changes, comparable, presetOf, scaled, standings, totalOf, type Weights } from "./weights";

const w = (R: number, Y: number, P: number, C: number, H: number): Weights => ({ R, Y, P, C, H });
const row = (id: string, parts: Record<string, Weights>): WeightRow => ({
  case_id: id,
  question: id,
  family: id,
  parts,
  preferences: {},
});

describe("weights", () => {
  it("scales any weights to the whole and keeps their proportions", () => {
    expect(scaled(w(30, 25, 20, 15, 10))).toEqual(PRESETS.original.weights);
    const s = scaled(w(1, 1, 1, 0, 0), 100, 0);
    expect(totalOf(s)).toBe(100);
    expect([s.R, s.Y, s.P].sort()).toEqual([33, 33, 34]);
    expect(scaled(w(0, 0, 0, 0, 0))).toEqual(w(0, 0, 0, 0, 0));
  });

  it("knows a named weighting whatever it adds up to", () => {
    expect(presetOf(w(40, 30, 30, 50, 50))).toBe("reader");
    expect(presetOf(w(1, 0, 0, 0, 0))).toBeNull();
    expect(presetOf(w(0, 0, 0, 0, 0))).toBeNull();
  });

  it("orders setups by score, and their points add up to it", () => {
    const rows = [row("a", { X: w(100, 0, 0, 0, 0), Z: w(0, 0, 0, 0, 100) })];
    expect(standings(rows, ["X", "Z"], PRESETS.original.weights).map((s) => [s.arm, s.score])).toEqual([
      ["X", 30],
      ["Z", 10],
    ]);
    const [first] = standings(rows, ["X", "Z"], w(0, 0, 0, 0, 1));
    expect([first.arm, first.place, first.points.H]).toEqual(["Z", 1, 100]);
  });

  it("leaves out a question some setup has no grades for", () => {
    const rows = [row("a", { X: w(1, 1, 1, 1, 1) }), row("b", { X: w(1, 1, 1, 1, 1), Z: w(1, 1, 1, 1, 1) })];
    expect(comparable(rows, ["X", "Z"]).map((r) => r.case_id)).toEqual(["b"]);
  });

  it("shows a question's change beside the official one", () => {
    const [c] = changes([row("a", { X: w(0, 0, 0, 100, 0), Z: w(100, 0, 0, 0, 0) })], "X", "Z", w(0, 0, 0, 1, 0));
    expect(c.by).toBe(-100);
    expect(c.official).toBeCloseTo(15);
  });
});
