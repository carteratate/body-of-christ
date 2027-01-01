// @vitest-environment jsdom
import { cleanup, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useReaderAhead } from "./useReaderAhead";

const router = vi.hoisted(() => ({ prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("./whenIdle", () => ({ whenIdle: (run: () => void) => { run(); return () => {}; } }));

afterEach(() => { cleanup(); vi.restoreAllMocks(); router.prefetch.mockClear(); });

it("fetches the reader once the page is ready, and again only for someone using it", () => {
  let now = 1000;
  vi.spyOn(performance, "now").mockImplementation(() => now);
  const { rerender, unmount } = renderHook(({ ready }) => useReaderAhead(ready, false), { initialProps: { ready: false } });
  expect(router.prefetch).not.toHaveBeenCalled();
  rerender({ ready: true });
  expect(router.prefetch.mock.calls.map(([href]) => href)).toEqual(["/reader/any"]);
  window.dispatchEvent(new Event("scroll"));
  now += 31_000;
  expect(router.prefetch).toHaveBeenCalledTimes(1);
  window.dispatchEvent(new Event("scroll"));
  window.dispatchEvent(new Event("pointerdown"));
  expect(router.prefetch).toHaveBeenCalledTimes(2);
  unmount();
  now += 31_000;
  window.dispatchEvent(new Event("scroll"));
  expect(router.prefetch).toHaveBeenCalledTimes(2);
});
