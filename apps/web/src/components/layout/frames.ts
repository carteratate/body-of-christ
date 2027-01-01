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

/** Routes drawn inside GuestShell. */
export const GUEST_ROUTES = ["/search/guest", "/reader/guest", "/guest", "/library"];

function isRoute(pathname: string, route: string) {
  return pathname === route || pathname.startsWith(`${route}/`);
}

/** The frame an address is drawn in, or null for a page that stands alone. */
export function frameOf(pathname: string, signedIn: boolean): "account" | "guest" | null {
  if (questionSlugOf(pathname)) return signedIn ? "account" : "guest";
  if (GUEST_ROUTES.some((route) => isRoute(pathname, route))) return "guest";
  return AUTHENTICATED_ROUTES.some((route) => isRoute(pathname, route)) ? "account" : null;
}
