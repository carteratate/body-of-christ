import { describe, expect, it } from "vitest";
import { num } from "./format";

describe("format", () => {
  it("shows a missing number as a dash, never as zero", () => {
    expect(num(null)).toBe("—");
    expect(num(undefined)).toBe("—");
    expect(num(0)).toBe("0.0");
  });
});
