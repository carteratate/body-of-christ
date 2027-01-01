"use client";

import { createContext, useContext, useEffect, useOptimistic, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { DestinationPageSkeleton } from "@/components/common/PageSkeletons";
import { frameOf } from "./frames";
import { useHasSession } from "./useHasSession";
import { appMoves, bookMoves, type PendingPage } from "@/lib/pending-page";

/** As long as the thin line on a pressed control waits (.nav-pending): a page that is ready
 *  never flashes its loading screen. */
const PATIENCE_MS = 100;
/** Safari does not say that the reader stopped a load, so no loading screen outlasts this: the old
 *  page comes back, and the next still opens if it arrives. */
const GIVE_UP_MS = 10_000;

/** The address a frame is drawn for, when it is not the one in the address bar. */
export const FrameAddress = createContext<string | null>(null);

export function useFramePathname(): string {
  const pathname = usePathname();
  return useContext(FrameAddress) ?? pathname;
}

// Not in TypeScript's own list of what browsers have.
const navigationApi = () => (window as Window & { navigation?: EventTarget }).navigation;

/** Calls `stopped` with the address of a page load the reader has stopped. Next's own move never
 *  ends then, and the page it left is still here. */
function onStopped(stopped: (pathname: string) => void): () => void {
  const navigation = navigationApi();
  if (!navigation) return () => {};
  let loading = "";
  const begin = (event: Event) => { loading = new URL((event as Event & { destination: { url: string } }).destination.url).pathname; };
  const fail = () => stopped(loading);
  navigation.addEventListener("navigate", begin);
  navigation.addEventListener("navigateerror", fail);
  return () => {
    navigation.removeEventListener("navigate", begin);
    navigation.removeEventListener("navigateerror", fail);
  };
}

/** What sets a page apart: its path, and on the search page the saved search it shows. */
function identity({ pathname, searchParams }: URL): string {
  return pathname + (pathname === "/search" ? `?${searchParams.get("restore") ?? ""}` : "");
}

/** The address of a page that was asked for and has not come, once it is late; null otherwise,
 *  and for a move within the page already open. */
export function useLatePage(): string | null {
  const pathname = usePathname();
  const [appPage, setAppPage] = useOptimistic<PendingPage | null>(null);
  const [bookPage, setBookPage] = useState<PendingPage | null>(null);
  const [late, setLate] = useState<PendingPage | null>(null);
  const [dropped, setDropped] = useState<PendingPage | null>(null);
  useEffect(() => appMoves.listen(setAppPage), [setAppPage]);
  useEffect(() => bookMoves.listen(setBookPage), []);

  const asked = appPage ?? bookPage;
  const current = useRef(asked);
  useEffect(() => { current.current = asked; }, [asked]);
  useEffect(() => onStopped((address) => {
    const page = current.current;
    if (page && new URL(page.href, window.location.href).pathname === address) setDropped(page);
  }), []);
  const page = asked === dropped ? null : asked;
  // While a loading screen is up, another page's takes over from it without a gap.
  if (late && late !== page) setLate(page);
  useEffect(() => {
    if (!page) return;
    const timer = window.setTimeout(() => setLate(page), PATIENCE_MS);
    const giveUp = window.setTimeout(() => setDropped(page), GIVE_UP_MS);
    return () => { window.clearTimeout(timer); window.clearTimeout(giveUp); };
  }, [page]);

  if (!page || late !== page) return null;
  const next = new URL(page.href, window.location.href);
  return next.pathname === pathname && identity(next) === identity(new URL(page.from)) ? null : next.pathname + next.search;
}

/** Nothing under a cover can be tabbed to, pressed or read out. Put back as it was, with the
 *  keyboard where it was, if the cover goes and the page under it stays. */
export function useInertBelow(cover: React.RefObject<HTMLElement | null>, shown: boolean): void {
  useEffect(() => {
    if (!shown) return;
    const focused = document.activeElement;
    const parent = cover.current?.parentElement;
    const below = new Set<Element>();
    // The phone's top bar stays in use.
    const seal = () => [...(parent?.children ?? [])]
      .filter((element) => element !== cover.current && element.tagName !== "HEADER" && !element.hasAttribute("inert"))
      .forEach((element) => { element.setAttribute("inert", ""); below.add(element); });
    seal();
    // A page that arrives under the cover too.
    const arrivals = new MutationObserver(seal);
    if (parent) arrivals.observe(parent, { childList: true });
    return () => {
      arrivals.disconnect();
      below.forEach((element) => element.removeAttribute("inert"));
      if (focused instanceof HTMLElement && focused.isConnected && document.activeElement === document.body) focused.focus({ preventScroll: true });
    };
  }, [cover, shown]);
}

const COVER = "fixed bottom-0 left-0 right-0 flex flex-col bg-brand-bg md:left-56 md:top-0";

/** Over the page that is open, while it gets ready. */
export function PageCover({ children }: { children: React.ReactNode }) {
  const top = drawsOwnTop(useFramePathname()) ? "top-0" : "top-[52px]";
  const cover = useRef<HTMLDivElement>(null);
  useInertBelow(cover, true);
  return <div ref={cover} data-page-cover className={`z-10 ${COVER} ${top}`}>{children}</div>;
}

/**
 * The loading screen of the next page, over the old one, inside a frame both share. Without it
 * the old page would stay, as if nothing had been pressed, until the server answered. The old
 * page is only covered: it keeps its place and its state if the move comes to nothing.
 */
export function PendingPageCover({ hasTopBar, topBar }: {
  /** Whether the open page shows the phone's top bar. */
  hasTopBar: boolean;
  topBar: React.ReactNode;
}) {
  const href = useLatePage();
  const standIn = useContext(FrameAddress) !== null;
  const cover = useRef<HTMLDivElement>(null);
  const signedIn = useHasSession(false);
  // A page without a frame has its loading screen over the whole window (`PendingWholePage`).
  const shown = href !== null && !standIn && frameOf(href.split("?", 1)[0], signedIn) !== null;
  useInertBelow(cover, shown);

  if (!shown) return null;
  const ownTop = drawsOwnTop(href);
  return (
    <div ref={cover} data-page-cover className={`z-20 ${COVER} ${hasTopBar && !ownTop ? "top-[52px]" : "top-0"}`}>
      {!hasTopBar && !ownTop && topBar}
      <div className="flex min-h-0 flex-1 flex-col"><DestinationPageSkeleton href={href} /></div>
    </div>
  );
}

/** The reader draws the phone's top bar itself. */
export function drawsOwnTop(pathname: string): boolean {
  return pathname.startsWith("/reader/") || pathname.startsWith("/library/");
}
