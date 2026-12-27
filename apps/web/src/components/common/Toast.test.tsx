// @vitest-environment jsdom

import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useToast } from "./Toast";

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("gives a second message its own three seconds, even when it repeats the first", () => {
  const { result } = renderHook(() => useToast());

  act(() => result.current.showToast("Copied"));
  act(() => vi.advanceTimersByTime(2_500));
  act(() => result.current.showToast("Copied"));
  act(() => vi.advanceTimersByTime(2_999));
  expect(result.current.toast.visible).toBe(true);

  act(() => vi.advanceTimersByTime(1));
  expect(result.current.toast.visible).toBe(false);
});
