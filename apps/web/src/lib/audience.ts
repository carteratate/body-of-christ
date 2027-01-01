import { frameOf } from "@/components/layout/frames";
import { hasSession, refuseSession } from "@/components/layout/useHasSession";

/** Whether the middleware would send this visitor elsewhere from `pathname`. It answers by who
 *  is signed in, but a page fetched ahead opens from this tab's memory without asking it. */
export function isForSomeoneElse(pathname: string, signedIn: boolean): boolean {
  // Settings and the Source Guide find out for themselves (AppShell).
  if (!signedIn) return frameOf(pathname, false) === "account" && pathname !== "/settings" && pathname !== "/discover";
  if (pathname.startsWith("/library/")) return false;
  return pathname === "/" || pathname === "/login" || pathname === "/signup" || frameOf(pathname, true) === "guest";
}

let askFor: string | null = null;

/** Told of each move as it begins. Back and Forward show what this tab showed before. */
export function checkMove(href: string, type: string): void {
  const { pathname } = new URL(href, window.location.href);
  askFor = type !== "traverse" && isForSomeoneElse(pathname, hasSession()) ? pathname : null;
}

/** The address last moved to, if the server must be asked who it is for. */
export function addressToAskFor(): string | null {
  return askFor;
}

const ASKED = "theocorpus-asked-for";

/** Load this page again, for the middleware to answer. */
export function askAgain(): void {
  try { sessionStorage.setItem(ASKED, window.location.pathname); } catch { /* then a dead cookie asks each time */ }
  window.location.reload();
}

/** After that: still a guest's page, so the cookies here are no session, and are not asked about
 *  again. */
export function settleAudience(): void {
  try {
    const asked = sessionStorage.getItem(ASKED);
    sessionStorage.removeItem(ASKED);
    if (asked === window.location.pathname && hasSession() && isForSomeoneElse(asked, true)) refuseSession();
  } catch { /* nothing was noted */ }
}
