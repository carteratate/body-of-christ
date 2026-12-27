import { describe, expect, it } from "vitest";
import { compareLists, inCell, range, signed, swings, verdict, weakest } from "./selection";
import type { SelectionCandidate, SelectionReport } from "./types";

const cand = (id: string, grade: number | null, rank: number, fit: boolean, shown?: number): SelectionCandidate => ({
  passage_id: id,
  grade,
  note: {},
  collection: "summa",
  cohere: { rank: 9 - rank, score: 0.5, fit: true },
  rankings: { production: { rank, score: 0.5, fit } },
  work: "w",
  same_chapter: [],
  setups: { B: shown ? { shown } : { fate: "quota_cap", held_by: [] } },
});

describe("final selection", () => {
  it("names what happened to every passage between two lists", () => {
    expect(Object.fromEntries(compareLists(["a", "b", "c", "d"], ["a", "c", "b", "e"]))).toEqual({
      a: "same",
      c: "up",
      b: "down",
      e: "added",
      d: "removed",
    });
  });

  it("lists the passages a cell counts, in that step's order", () => {
    const all = [cand("x", 4, 3, true, 1), cand("y", 4, 1, false), cand("z", null, 2, true, 2)];
    const arm = { arm_id: "B", ranking: "production" };
    const ids = (r: Parameters<typeof inCell>[2], c: Parameters<typeof inCell>[3]) =>
      inCell(all, arm, r, c).map((x) => x.passage_id);
    expect(ids("4", "available")).toEqual(["y", "x"]);
    expect(ids("4", "passed")).toEqual(["x"]);
    expect(ids("all", "shown")).toEqual(["x", "z"]);
    expect(ids("ungraded", "available")).toEqual(["z"]);
    expect(inCell(all, { arm_id: "B", ranking: "cohere" }, "4", "available").map((x) => x.passage_id)).toEqual(["x", "y"]);
  });

  it("picks the last of the lowest-graded cards", () => {
    const g: Record<string, number> = { a: 2, b: 1, c: 1, d: 3 };
    expect(weakest(["a", "b", "c"], ["a", "b", "d", "c"], (i) => g[i])).toBe("c");
    expect(weakest([], ["a"], (i) => g[i])).toBeNull();
  });

  it("never calls a difference real on few questions or a range that reaches 0", () => {
    expect(verdict(0, null, null)).toBe("none");
    expect(verdict(5, [1, 2], [1, 2])).toBe("few");
    expect(verdict(30, [-1, 2], [-2, 3])).toBe("unclear");
    expect(verdict(30, [0, 2], [-1, 3])).toBe("unclear");
    expect(verdict(30, [0.1, 2], [-1, 3])).toBe("likely");
    expect(verdict(30, [-3, -1], [-4, -0.5])).toBe("clear");
  });

  it("compares a score only with the same score", () => {
    const row = (id: string, a: object, b: object) => ({ case_id: id, question: id, profile: "open", scores: { a, b } });
    const report = {
      questions: [
        row("half", { Q: 85, base: 65 }, { Q: null, base: 66 }),
        row("both", { Q: 80, base: 60 }, { Q: 84, base: 70 }),
      ],
    } as unknown as SelectionReport;
    expect(swings(report, "a", "b").map((x) => [x.case_id, x.by, x.whole])).toEqual([
      ["both", 4, true],
      ["half", 1, false],
    ]);
  });

  it("signs numbers without a signed zero", () => {
    expect([signed(1.25), signed(-1), signed(-0.01), signed(null)]).toEqual(["+1.3", "−1.0", "0.0", "—"]);
    expect(range([-1, 2])).toBe("−1.0 to +2.0");
  });
});
