// @vitest-environment jsdom

import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useGrowingCount } from "./useGrowingCount";

const list = (total: number) => renderHook(({ size }) => useGrowingCount(size, 10), { initialProps: { size: total } });
const nextFrame = () => act(() => { vi.advanceTimersByTime(40); });
const press = (init: KeyboardEventInit) => act(() => { window.dispatchEvent(new KeyboardEvent("keydown", init)); });

beforeEach(() => { vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "requestAnimationFrame", "cancelAnimationFrame"] }); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("useGrowingCount", () => {
  it("draws the first rows with the page, and every other right after", () => {
    const { result } = list(1000);
    expect(result.current).toBe(10);
    nextFrame();
    expect(result.current).toBe(1000);
  });

  it("grows with a list that arrives later, and never shrinks", () => {
    const { result, rerender } = list(4);
    rerender({ size: 25 });
    nextFrame();
    expect(result.current).toBe(25);
    rerender({ size: 3 });
    nextFrame();
    expect(result.current).toBe(25);
  });

  it.each([{ key: "f", ctrlKey: true }, { key: "f", metaKey: true }, { key: "End" }])("is whole at once for %o", (key) => {
    const { result } = list(1000);
    press({ key: "f" });
    expect(result.current).toBe(10);
    press(key);
    expect(result.current).toBe(1000);
  });
});
