// @vitest-environment jsdom

import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useGrowingCount } from "./useGrowingCount";

const idle = vi.hoisted(() => ({ run: null as null | (() => void) }));
vi.mock("./whenIdle", () => ({
  whenIdle: (run: () => void) => {
    idle.run = run;
    return () => { if (idle.run === run) idle.run = null; };
  },
}));

const grow = () => act(() => { const run = idle.run; idle.run = null; run?.(); });
const list = (total: number) => renderHook(({ size }) => useGrowingCount(size, { first: 10, step: 20 }), { initialProps: { size: total } });
const click = (html: string) => {
  document.body.innerHTML = html;
  act(() => { document.body.querySelector("b")!.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
};

beforeEach(() => { idle.run = null; });
afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("useGrowingCount", () => {
  it("draws the first rows at once and ends with every row", () => {
    const { result } = list(45);
    const seen = [result.current];
    while (idle.run) { grow(); seen.push(result.current); }
    expect(seen).toEqual([10, 30, 50]);
  });

  it("asks for nothing more for a short list, and grows with one that arrives later", () => {
    const { result, rerender } = list(4);
    expect(idle.run).toBeNull();
    rerender({ size: 25 });
    grow();
    expect(result.current).toBe(30);
    rerender({ size: 3 });
    expect(result.current).toBe(30);
  });

  it("rests after a link is followed, so that the page it opens comes first", () => {
    vi.useFakeTimers();
    const { result } = list(45);
    click('<a href="/history"><b>History</b></a>');
    expect(idle.run).toBeNull();
    act(() => { vi.advanceTimersByTime(2000); });
    grow();
    expect(result.current).toBe(30);
  });

  it("goes on through scrolling, tabbing, typing and other taps", () => {
    list(45);
    act(() => { window.dispatchEvent(new KeyboardEvent("keydown", { key: "PageDown" })); });
    click("<button><b>Add a note</b></button>");
    expect(idle.run).not.toBeNull();
  });
});
