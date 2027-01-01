"use client";

import { startTransition, useEffect, useState } from "react";
import { usePathname, useSelectedLayoutSegments } from "next/navigation";
import { GuestShell } from "./GuestShell";
import { AppShell } from "./LazyAppShell";
import { useHasSession } from "./useHasSession";
import { questionSlugOf, SIGNED_IN_SEGMENT } from "@/lib/questions";
import { keepTheme } from "@/lib/theme-cookie";

/** Routes drawn inside AppShell. route-coverage.test.ts fails until a new page is classified. */
export const AUTHENTICATED_ROUTES = [
  "/search",
  "/bookmarks",
  "/history",
  "/sources",
  "/discover",
  "/settings",
  "/feedback",
  "/about",
  "/reader",
  "/chat",
];

function isRoute(pathname: string, route: string) {
  return pathname === route || pathname.startsWith(`${route}/`);
}

export function AuthenticatedRouteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  // The middleware sends a request with a session cookie to a question page's signed-in twin,
  // whose own address a server may see here.
  const segments = useSelectedLayoutSegments();
  const signedInTwin = segments?.includes(SIGNED_IN_SEGMENT) ?? false;
  const signedIn = useHasSession(signedInTwin);
  useEffect(keepTheme, []);
  // One "Page not found" is made for every address, so it arrives without a frame. The first
  // render must match it; the frame for this address follows at once.
  const [started, setStarted] = useState(false);
  useEffect(() => startTransition(() => setStarted(true)), []);
  if (!started && segments?.includes("/_not-found")) return children;
  // One address for everyone, in the reader's own frame.
  if (signedInTwin || questionSlugOf(pathname)) return signedIn ? <AppShell>{children}</AppShell> : <GuestShell>{children}</GuestShell>;

  const isGuestRoute = isRoute(pathname, "/search/guest") || isRoute(pathname, "/reader/guest") || isRoute(pathname, "/guest");
  const isAuthenticatedRoute = !isGuestRoute && AUTHENTICATED_ROUTES.some((route) => isRoute(pathname, route));

  if (isGuestRoute) return <GuestShell>{children}</GuestShell>;
  return isAuthenticatedRoute ? <AppShell>{children}</AppShell> : children;
}
