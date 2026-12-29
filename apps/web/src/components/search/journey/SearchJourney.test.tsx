// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SearchStep } from "@/lib/search-progress";
import { ENDING, FADE } from "./schedule";
import { SearchJourney } from "./SearchJourney";

const STARTED: SearchStep = { type: "started", at: 0, collections: ["bible", "summa"] };

describe("SearchJourney milestones", () => {
  let frame: FrameRequestCallback | null = null;
  beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => { frame = callback; return 1; });
    vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    vi.stubGlobal("cancelAnimationFrame", () => { frame = null; });
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  // The results are uncovered by this component, so it must not depend on being able to draw.
  it.each([
    ["cannot draw at all", null],
    ["fails as it draws", { setTransform() { throw new Error("no canvas"); } }],
  ])("uncovers the results in a browser that %s, once each and only when they are in", (_, context) => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as never);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1000);
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(700);
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    let now = 0;
    const said: string[] = [];
    const props = {
      clock: () => now, onFiltersReady: () => said.push("filters"),
      onReadyToShow: () => said.push("ready"), onFadeComplete: () => said.push("faded"),
    };
    const at = (time: number) => { now = time; frame!(0); };
    const view = render(<SearchJourney {...props} events={[STARTED]} />);
    at(0); at(5); at(90);
    expect(said).toEqual(["filters"]);
    view.rerender(<SearchJourney {...props} events={[STARTED, { type: "results", at: 90, count: 4 }]} />);
    at(90 + ENDING - 0.1);
    expect(said).toEqual(["filters"]);
    at(90 + ENDING);
    expect(said).toEqual(["filters", "ready"]);
    at(90 + ENDING + FADE + 0.01); at(100);
    expect(said).toEqual(["filters", "ready", "faded"]);
    expect(error.mock.calls.length).toBe(context ? 1 : 0);
  });
});
