import { describe, expect, it } from "vitest";
import { extent, listAt, moved, place, shared } from "./thresholds";
import type { ThresholdQuestionSetup, ThresholdSetup } from "./types";

const step = (from: number, shown: number[]) => ({ from, shown, guaranteed: [], why: {} });
const setup: ThresholdQuestionSetup = {
  cutoff: 0.3,
  points: [],
  lost: {},
  steps: [step(0, [0, 1, 2]), step(0.21, [0, 1]), step(0.6, [0, 3])],
};

describe("the threshold study's logic", () => {
  it("reads the list in force at a threshold, up to the next change", () => {
    expect(listAt(setup, 0.2).shown).toEqual([0, 1, 2]);
    expect(listAt(setup, 0.21).shown).toEqual([0, 1]);
    expect(listAt(setup, 0.59).shown).toEqual([0, 1]);
    expect(listAt(setup, 0.95).shown).toEqual([0, 3]);
  });
  it("names what a move gains and loses, both ways", () => {
    expect(moved(setup, 0.3, 0.6)).toEqual({ gained: [3], lost: [1], kept: 1 });
    expect(moved(setup, 0.6, 0.3)).toEqual({ gained: [1], lost: [3], kept: 1 });
    expect(moved(setup, 0.3, 0.4)).toEqual({ gained: [], lost: [], kept: 2 });
  });
  it("finds the threshold every setup is content with, if any", () => {
    const of = (level: number[]) => ({ choice: { level } }) as unknown as ThresholdSetup;
    expect(shared([of([0.4, 0.6]), of([0.3, 0.5])])).toEqual([0.4, 0.5]);
    expect(shared([of([0.5, 0.6]), of([0.3, 0.4])])).toBeNull();
  });
  it("keeps missing values out of the chart's range", () => {
    expect(extent([[null, 10], [20]])).toEqual([9.4, 20.6]);
    expect(extent([[null]])).toEqual([0, 1]);
    expect(place([0, 0.01, 0.02], 0.012)).toBe(1);
  });
});
