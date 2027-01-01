"use client";

import { usePathname } from "next/navigation";
import { GuestShell } from "./GuestShell";
import { AppShell } from "./LazyAppShell";
import { useHasSession } from "./useHasSession";
import { questionSlugOf } from "@/lib/questions";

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

export function AuthenticatedRouteShell({ hasSession = false, children }: {
  /** Whether the page's request carried a session cookie. */
  hasSession?: boolean;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const signedIn = useHasSession(hasSession);
  // One address for everyone, in the reader's own frame.
  if (questionSlugOf(pathname)) return signedIn ? <AppShell>{children}</AppShell> : <GuestShell>{children}</GuestShell>;

  const isGuestRoute = isRoute(pathname, "/search/guest") || isRoute(pathname, "/reader/guest") || isRoute(pathname, "/guest");
  const isAuthenticatedRoute = !isGuestRoute && AUTHENTICATED_ROUTES.some((route) => isRoute(pathname, route));

  if (isGuestRoute) return <GuestShell>{children}</GuestShell>;
  return isAuthenticatedRoute ? <AppShell>{children}</AppShell> : children;
}
