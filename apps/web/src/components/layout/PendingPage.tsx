"use client";

import { createContext, useContext, useEffect, useOptimistic, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { DestinationPageSkeleton } from "@/components/common/PageSkeletons";
import { appMoves, bookMoves, type PendingPage } from "@/lib/pending-page";

/** As long as the thin line on a pressed control waits (.nav-pending): a page that is ready
 *  never flashes its loading screen. */
const PATIENCE_MS = 100;

/** The address a frame is drawn for, when it is not the one in the address bar. */
export const FrameAddress = createContext<string | null>(null);

export function useFramePathname(): string {
  const pathname = usePathname();
  return useContext(FrameAddress) ?? pathname;
}

/** The address of a page that was asked for and has not come, once it is late; null otherwise,
 *  and for a move within the page already open. */
export function useLatePage(): string | null {
  const pathname = usePathname();
  const [appPage, setAppPage] = useOptimistic<PendingPage | null>(null);
  const [bookPage, setBookPage] = useState<PendingPage | null>(null);
  const [late, setLate] = useState<PendingPage | null>(null);
  useEffect(() => appMoves.listen(setAppPage), [setAppPage]);
  useEffect(() => bookMoves.listen(setBookPage), []);

  const page = appPage ?? bookPage;
  useEffect(() => {
    if (!page) return;
    const timer = window.setTimeout(() => setLate(page), PATIENCE_MS);
    return () => window.clearTimeout(timer);
  }, [page]);

  if (!page || late !== page) return null;
  const { pathname: next, search } = new URL(page.href, window.location.href);
  return next === pathname ? null : next + search;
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
  const shown = href !== null && !standIn;

  // Nothing under the cover can be tabbed to or read out.
  useEffect(() => {
    if (!shown) return;
    const under = [...(cover.current?.parentElement?.children ?? [])]
      .filter((element) => element !== cover.current && element.tagName !== "HEADER" && !element.hasAttribute("inert"));
    under.forEach((element) => element.setAttribute("inert", ""));
    return () => under.forEach((element) => element.removeAttribute("inert"));
  }, [shown]);

  if (!shown) return null;
  const ownTop = drawsOwnTop(href);
  return (
    <div ref={cover} data-pending-page className={`fixed bottom-0 left-0 right-0 z-20 flex flex-col bg-brand-bg md:left-56 md:top-0 ${hasTopBar && !ownTop ? "top-[52px]" : "top-0"}`}>
      {!hasTopBar && !ownTop && topBar}
      <div className="flex min-h-0 flex-1 flex-col"><DestinationPageSkeleton href={href} /></div>
    </div>
  );
}

/** The reader draws the phone's top bar itself. */
export function drawsOwnTop(pathname: string): boolean {
  return pathname.startsWith("/reader/") || pathname.startsWith("/library/");
}
