import { describe, expect, it } from "vitest";
import sample from "./contract/models.json";
import { AXES, PROBLEM, plotted, ranked, tradeoff } from "./models";
import type { ModelRow } from "./types";

const row = (key: string, q: number | null, seconds: number | null, cost: number | null, more: Partial<ModelRow> = {}) =>
  ({
    ...(sample.models.models[0] as unknown as ModelRow), key, title: key.toUpperCase(), kind: "measured",
    profiles: { original: q, balanced: q, reader: q }, scores: { Q: q, base: q },
    speed: { ...(sample.models.models[0].speed as ModelRow["speed"]), median: seconds },
    cost: { ...(sample.models.models[0].cost as unknown as ModelRow["cost"]), per_answer_usd: cost }, ...more,
  }) as ModelRow;

describe("models", () => {
  it("marks the best trade-offs on the two measures shown, and drops a model without a number", () => {
    const got = plotted([row("a", 80, 10, 1), row("b", 79, 12, 0.1), row("c", 85, 20, 3), row("d", 90, null, 1)], "seconds", "original");
    expect(got.map((p) => [p.m.key, p.frontier])).toEqual([["a", true], ["b", false], ["c", true]]);
    expect(plotted([row("a", 80, 10, 1), row("b", 79, 12, 0.1)], "step_cost", "original").every((p) => p.frontier)).toBe(true);
  });
  it("keeps both of two equal models", () => {
    expect(plotted([row("a", 80, 10, 1), row("b", 80, 10, 1)], "seconds", "original").every((p) => p.frontier)).toBe(true);
  });
  it("puts the best score first and a missing one last", () => {
    expect(ranked([row("x", null, 1, 1), row("a", 70, 1, 1), row("b", 80, 1, 1)]).map((m) => m.key)).toEqual(["b", "a", "x"]);
  });
  it("says in words who beats a model", () => {
    const t = (k: string) => k;
    expect(tradeoff(row("a", 1, 1, 1, { beaten_by: ["b", "c"] }), t)).toContain("b and c");
    expect(tradeoff(row("a", 1, 1, 1, { beaten_by: [] }), t)).toBe("yes");
    expect(tradeoff(row("a", 1, 1, 1, { beaten_by: null }), t)).toContain("not enough");
    expect(tradeoff(row("a", 1, 1, 1, { kind: "saved", beaten_by: null }), t)).toContain("earlier");
  });
  it("has a value to draw for every axis, and words for every failure in the sample", () => {
    const m = sample.models.models[0] as unknown as ModelRow;
    for (const [k, a] of Object.entries(AXES)) if (k !== "slow") expect(typeof a.get(m), k).toBe("number");
    for (const x of sample.models.models) for (const k of Object.keys(x.reliability.kinds)) expect(PROBLEM[k], k).toBeTruthy();
  });
});
