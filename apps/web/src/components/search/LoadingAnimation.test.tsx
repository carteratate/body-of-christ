// @vitest-environment jsdom

import { act, cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LoadingAnimation } from "./LoadingAnimation";

const baseProps = {
  collections: ["bible"],
  onFiltersReady: vi.fn(),
  onReadyToShow: vi.fn(),
  onFadeComplete: vi.fn(),
};

describe("LoadingAnimation presentation milestones", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
    document.documentElement.removeAttribute("data-theme");
    vi.useRealTimers();
  });

  it("shows the dark Classical Serif cathedral in the center node", () => {
    const view = render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted={false}
        isQueryDone={false}
      />,
    );

    const logo = view.container.querySelector("image[data-query-logo]");
    expect(logo?.getAttribute("href")).toBe("/query-logo-classical-serif-dark.png");
    expect(logo?.getAttribute("clip-path")).not.toBeNull();
    expect(logo?.getAttribute("aria-hidden")).toBe("true");
    expect(view.queryByText("TC")).toBeNull();
  });

  it("tells a screen reader what is running until the results appear", () => {
    const props = { ...baseProps, collections: ["bible", "papal"], retrievalStarted: true };
    const view = render(<LoadingAnimation {...props} isQueryDone={false} />);
    const status = view.getByRole("status");
    expect(status.textContent).toBe("Searching in Bible, Papal documents…");

    view.rerender(<LoadingAnimation {...props} ranking isQueryDone={false} />);
    expect(status.textContent).toBe("Refining the top matches in Bible, Papal documents…");

    act(() => vi.advanceTimersByTime(30_000));
    view.rerender(<LoadingAnimation {...props} isQueryDone />);
    act(() => vi.advanceTimersByTime(200));
    expect(status.textContent).toBe("");
  });

  it("keeps its distinct winners through the result-reveal choreography", () => {
    const view = render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted
        isQueryDone={false}
      />,
    );

    act(() => vi.advanceTimersByTime(30_000));
    view.rerender(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted
        isQueryDone
      />,
    );
    act(() => vi.advanceTimersByTime(200));
    expect(baseProps.onReadyToShow).toHaveBeenCalledOnce();

    const winners = [...view.container.querySelectorAll("circle[data-winner='true']")];
    expect(winners).toHaveLength(5);
    expect(new Set(winners.map((winner) => winner.getAttribute("data-chunk-id"))).size).toBe(5);
  });

  it("shows the light Classical Serif cathedral in the center node", () => {
    document.documentElement.setAttribute("data-theme", "light");

    const view = render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted={false}
        isQueryDone={false}
      />,
    );

    const logo = view.container.querySelector("image[data-query-logo]");
    expect(logo?.getAttribute("href")).toBe("/query-logo-classical-serif-light.png");
    expect(view.queryByText("TC")).toBeNull();
  });

  it("updates the cathedral when the active theme changes", async () => {
    const view = render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted={false}
        isQueryDone={false}
      />,
    );

    const logo = view.container.querySelector("image[data-query-logo]");
    expect(logo?.getAttribute("href")).toBe("/query-logo-classical-serif-dark.png");

    await act(async () => {
      document.documentElement.setAttribute("data-theme", "light");
      await Promise.resolve();
    });

    expect(logo?.getAttribute("href")).toBe("/query-logo-classical-serif-light.png");
  });

  it("follows its container when the window is resized", () => {
    const size = vi.spyOn(HTMLElement.prototype, "getBoundingClientRect");
    size.mockReturnValue({ width: 390, height: 700 } as DOMRect);
    const view = render(<LoadingAnimation {...baseProps} retrievalStarted={false} isQueryDone={false} />);
    const svg = view.container.querySelector("svg")!;
    expect(svg.getAttribute("viewBox")).toBe("0 0 390 700");

    size.mockReturnValue({ width: 800, height: 300 } as DOMRect);
    act(() => { window.dispatchEvent(new Event("resize")); });
    expect(svg.getAttribute("viewBox")).toBe("0 0 800 300");
    size.mockRestore();
  });

  it("announces filters-ready at exactly 3.2 seconds", () => {
    render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted={false}
        isQueryDone={false}
      />,
    );

    act(() => vi.advanceTimersByTime(3_199));
    expect(baseProps.onFiltersReady).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1));
    expect(baseProps.onFiltersReady).toHaveBeenCalledOnce();
  });

  it("stretches at the retrieval gate until retrieval starts", () => {
    const view = render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted={false}
        isQueryDone
      />,
    );

    act(() => vi.advanceTimersByTime(30_000));
    expect(baseProps.onReadyToShow).not.toHaveBeenCalled();

    view.rerender(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted
        isQueryDone
      />,
    );
    act(() => vi.advanceTimersByTime(10_049));
    expect(baseProps.onReadyToShow).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1));
    expect(baseProps.onReadyToShow).toHaveBeenCalledOnce();
  });

  it("stretches at result readiness, then reveals beneath the complete fade", () => {
    const view = render(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted
        isQueryDone={false}
      />,
    );
    const overlay = view.container.firstElementChild as HTMLElement;

    act(() => vi.advanceTimersByTime(30_000));
    expect(baseProps.onReadyToShow).not.toHaveBeenCalled();
    expect(overlay.style.opacity).toBe("1");

    view.rerender(
      <LoadingAnimation
        {...baseProps}
        retrievalStarted
        isQueryDone
      />,
    );
    act(() => vi.advanceTimersByTime(199));
    expect(baseProps.onReadyToShow).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1));
    expect(baseProps.onReadyToShow).toHaveBeenCalledOnce();
    expect(overlay.style.opacity).toBe("0");
    expect(baseProps.onFadeComplete).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1_499));
    expect(baseProps.onFadeComplete).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1));
    expect(baseProps.onFadeComplete).toHaveBeenCalledOnce();
  });
});
