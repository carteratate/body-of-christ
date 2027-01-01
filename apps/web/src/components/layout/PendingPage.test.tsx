// @vitest-environment jsdom

import { startTransition } from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { appMoves, bookMoves } from "@/lib/pending-page";
import { PageCover, PendingPageCover } from "./PendingPage";
import { PendingWholePage } from "./StandInFrame";

vi.mock("next/navigation", () => ({
  usePathname: () => "/search",
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: () => {}, prefetch: () => {} }),
}));

const page = (hasTopBar = true) => <main><div data-testid="old">Old page</div><PendingPageCover hasTopBar={hasTopBar} topBar={<p>Top bar</p>} /></main>;
const from = "http://localhost:3000/search";
const cover = () => document.querySelector("[data-page-cover]");
const late = () => act(async () => { await vi.advanceTimersByTimeAsync(110); });

/** A move as Next's router makes it: told inside a transition that lasts until the page is here. */
function move(href: string) {
  let arrive = () => {};
  const here = new Promise<void>((resolve) => { arrive = resolve; });
  act(() => startTransition(async () => { appMoves.tell({ href, from }); await here; }));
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
    const within = move("/search?q=x#top");
    await late();
    expect(cover()).toBeNull();
    await within();
  });

  it("turns at once to the last page asked for", async () => {
    render(page());
    const first = move("/sources");
    await late();
    const second = move("/history");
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

  it("gives the old page back when the reader stops the load", async () => {
    const navigation = new EventTarget();
    vi.stubGlobal("navigation", navigation);
    const load = (url: string) => navigation.dispatchEvent(Object.assign(new Event("navigate"), { destination: { url: `http://localhost${url}` } }));
    render(page());
    act(() => bookMoves.tell({ href: "/sources", from }));
    load("/sources");
    await late();
    act(() => bookMoves.tell({ href: "/history", from }));
    act(() => { navigation.dispatchEvent(new Event("navigateerror")); }); // the first, given up for the second
    expect(cover()).toBeTruthy();
    load("/history");
    act(() => { navigation.dispatchEvent(new Event("navigateerror")); });
    expect(cover()).toBeNull();
    expect(screen.getByTestId("old").hasAttribute("inert")).toBe(false);
    act(() => bookMoves.tell(null));
  });

  it("gives the old page back in the end where a stopped load goes untold", async () => {
    render(page());
    act(() => bookMoves.tell({ href: "/sources", from }));
    await late();
    expect(cover()).toBeTruthy();
    await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
    expect(cover()).toBeNull();
    act(() => bookMoves.tell(null));
  });

  it("keeps the keyboard out of a page that arrives under it", async () => {
    const under = (loaded: boolean) => <main>{loaded ? <section data-testid="new" /> : <div />}<PageCover>Cards</PageCover></main>;
    const view = render(under(false));
    view.rerender(under(true));
    await act(async () => {});
    expect(screen.getByTestId("new").hasAttribute("inert")).toBe(true);
    view.rerender(<main><section data-testid="new" /></main>);
    expect(screen.getByTestId("new").hasAttribute("inert")).toBe(false);
  });

  it("counts another saved search as another page", async () => {
    render(page());
    act(() => bookMoves.tell({ href: "/search", from: `${from}?restore=x` }));
    await late();
    expect(cover()).toBeTruthy();
    act(() => bookMoves.tell(null));
  });

  it("covers the whole window only where a page stands alone", async () => {
    render(<PendingWholePage framed />);
    act(() => bookMoves.tell({ href: "/sources", from }));
    await late();
    expect(cover()).toBeNull();
    act(() => bookMoves.tell({ href: "/login", from }));
    await late();
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
    act(() => bookMoves.tell(null));
    expect(cover()).toBeNull();
  });

  it("puts a framed page's loading screen in its frame", async () => {
    render(<PendingWholePage framed={false} />);
    act(() => bookMoves.tell({ href: "/guest/about", from }));
    await late();
    expect(screen.getByRole("heading", { name: "About" })).toBeTruthy();
    expect(screen.getByLabelText("Primary navigation")).toBeTruthy();
    act(() => bookMoves.tell(null));
  });
});
