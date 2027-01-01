// @vitest-environment jsdom

import { startTransition } from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { appMoves, bookMoves } from "@/lib/pending-page";
import { PendingPageCover } from "./PendingPage";
import { PendingWholePage } from "./StandInFrame";

vi.mock("next/navigation", () => ({
  usePathname: () => "/search",
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: () => {}, prefetch: () => {} }),
}));

const page = (hasTopBar = true) => <main><div data-testid="old">Old page</div><PendingPageCover hasTopBar={hasTopBar} topBar={<p>Top bar</p>} /></main>;
const cover = () => document.querySelector("[data-pending-page]");
const late = () => act(async () => { await vi.advanceTimersByTimeAsync(110); });

/** A move as Next's router makes it: told inside a transition that lasts until the page is here. */
function move(href: string) {
  let arrive = () => {};
  const here = new Promise<void>((resolve) => { arrive = resolve; });
  act(() => startTransition(async () => { appMoves.tell({ href }); await here; }));
  return () => act(async () => { arrive(); await here; });
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: () => {}, removeEventListener: () => {} }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("the loading screen between pages", () => {
  it("covers the old page with the next one's loading cards once it is late, and goes when it is here", async () => {
    render(page());
    const arrive = move("/sources");
    expect(cover()).toBeNull();
    await late();
    expect(screen.getByRole("heading", { name: "Library" })).toBeTruthy();
    expect(cover()!.querySelector(".animate-pulse")).toBeTruthy();
    expect(screen.getByTestId("old").hasAttribute("inert")).toBe(true);
    await arrive();
    expect(cover()).toBeNull();
    expect(screen.getByTestId("old").hasAttribute("inert")).toBe(false);
  });

  it("never shows for a page that is ready, or for a move within the page", async () => {
    render(page());
    const quick = move("/sources");
    await quick();
    await late();
    expect(cover()).toBeNull();
    const within = move("/search?restore=x#top");
    await late();
    expect(cover()).toBeNull();
    await within();
  });

  it("turns to the last page asked for", async () => {
    render(page());
    const first = move("/sources");
    await late();
    const second = move("/history");
    await late();
    expect(screen.getByRole("heading", { name: "Search History" })).toBeTruthy();
    await first();
    await second();
    expect(cover()).toBeNull();
  });

  it("draws the chapter's loading screen for a passage, and the top bar when leaving the reader", async () => {
    render(page(false));
    const open = move("/settings");
    await late();
    expect(screen.getByText("Top bar")).toBeTruthy();
    await open();
    const read = move("/reader/x?chapter=1");
    await late();
    expect(screen.queryByText("Top bar")).toBeNull();
    await read();
  });

  it("covers the whole window only where a page stands alone", async () => {
    render(<PendingWholePage framed />);
    act(() => bookMoves.tell({ href: "/sources" }));
    await late();
    expect(cover()).toBeNull();
    act(() => bookMoves.tell({ href: "/login" }));
    await late();
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
    act(() => bookMoves.tell(null));
    expect(cover()).toBeNull();
  });

  it("puts a framed page's loading screen in its frame", async () => {
    render(<PendingWholePage framed={false} />);
    act(() => bookMoves.tell({ href: "/guest/about" }));
    await late();
    expect(screen.getByRole("heading", { name: "About" })).toBeTruthy();
    expect(screen.getByLabelText("Primary navigation")).toBeTruthy();
    act(() => bookMoves.tell(null));
  });
});
