"use client";

import { useRef } from "react";
import { frameOf } from "./frames";
import { GuestShell } from "./GuestShell";
import { FrameAddress, useInertBelow, useLatePage } from "./PendingPage";
import { ShellFrame } from "./ShellFrame";
import { Sidebar } from "./Sidebar";
import { useHasSession } from "./useHasSession";
import { useMobileNavigationDrawer } from "./useMobileNavigationDrawer";
import { DestinationPageSkeleton } from "@/components/common/PageSkeletons";

/** A page's frame before the page itself: it looks the same and its links work, but it loads
 *  no account. */
export function StandInFrame({ frame, address, children }: {
  frame: "account" | "guest";
  address: string;
  children: React.ReactNode;
}) {
  const menu = useMobileNavigationDrawer();
  return (
    <FrameAddress.Provider value={address}>
      {frame === "guest" ? <GuestShell>{children}</GuestShell> : <ShellFrame Sidebar={Sidebar} menu={menu}>{children}</ShellFrame>}
    </FrameAddress.Provider>
  );
}

/** The next page's loading screen over the whole window, where the page being left or the one
 *  coming stands alone, without a frame. Between two framed pages `PendingPageCover` draws it. */
export function PendingWholePage({ framed }: { framed: boolean }) {
  const asked = useLatePage();
  const signedIn = useHasSession(false);
  const cover = useRef<HTMLDivElement>(null);
  // The landing page sends a signed-in reader on.
  const href = asked && signedIn && /^\/(\?|$)/.test(asked) ? "/search" : asked;
  const pathname = href?.split("?", 1)[0] ?? "";
  const frame = frameOf(pathname, signedIn);
  const shown = href !== null && !(framed && frame);
  useInertBelow(cover, shown);
  if (!shown) return null;
  const screen = <DestinationPageSkeleton href={href} />;
  return (
    <div ref={cover} data-page-cover className="fixed inset-0 z-50 overflow-y-auto bg-brand-bg">
      <p role="status" className="sr-only">Loading…</p>
      {/* Only to look at: what it would open belongs to the page that is coming. */}
      <div inert className="h-full">{frame ? <StandInFrame frame={frame} address={pathname}>{screen}</StandInFrame> : screen}</div>
    </div>
  );
}
