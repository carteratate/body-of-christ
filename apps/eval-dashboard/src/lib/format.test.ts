import { describe, expect, it } from "vitest";
import { DEFAULT_EXPLORE, exploreQuery, isDefault, ms, num } from "./format";

describe("format", () => {
  it("shows a missing number as a dash, never as zero", () => {
    expect(num(null)).toBe("—");
    expect(num(undefined)).toBe("—");
    expect(num(0)).toBe("0.0");
  });

  it("formats milliseconds", () => {
    expect(ms(4150)).toBe("4.15 s");
    expect(ms(310)).toBe("310 ms");
  });

  it("knows the default profile and builds its query", () => {
    expect(isDefault(DEFAULT_EXPLORE)).toBe(true);
    expect(isDefault({ ...DEFAULT_EXPLORE, signal: "position" })).toBe(false);
    const q = new URLSearchParams(exploreQuery(DEFAULT_EXPLORE));
    expect(q.get("R")).toBe("0.3");
    expect(q.get("signal")).toBe("original");
  });
});
