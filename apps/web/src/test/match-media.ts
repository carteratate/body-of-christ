import { vi } from "vitest";

/** Answers every media query with `matches`. Undo it with `vi.unstubAllGlobals()`. */
export function stubMatchMedia(matches: boolean) {
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
}
