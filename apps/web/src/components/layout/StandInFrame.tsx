"use client";

import { frameOf } from "./frames";
import { GuestShell } from "./GuestShell";
import { FrameAddress, useLatePage } from "./PendingPage";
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
  const href = useLatePage();
  const signedIn = useHasSession(false);
  if (href === null) return null;
  const pathname = href.split("?", 1)[0];
  const frame = frameOf(pathname, signedIn);
  if (framed && frame) return null;
  const screen = <DestinationPageSkeleton href={href} />;
  return (
    <div data-pending-page className="fixed inset-0 z-50 overflow-y-auto bg-brand-bg">
      {frame ? <StandInFrame frame={frame} address={pathname}>{screen}</StandInFrame> : screen}
    </div>
  );
}
