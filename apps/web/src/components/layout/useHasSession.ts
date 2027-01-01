"use client";

import { useSyncExternalStore } from "react";
import { isSessionCookie } from "@/lib/session-cookie";

function sessionCookies(): string {
  return document.cookie.split("; ").filter((part) => isSessionCookie(part.split("=", 1)[0])).join("; ");
}

// The cookies that turned out to hold no working session, and who is told.
let refused = "";
const listeners = new Set<() => void>();

/** Draw a page open to everyone as a guest's from here on: whatever session cookies this
 *  browser has, they hold no session. */
export function refuseSession(): void {
  refused = sessionCookies();
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** Whether this browser holds a session that has not turned out to be dead. */
export function hasSession(): boolean {
  const cookies = sessionCookies();
  return cookies !== "" && cookies !== refused;
}

/** Whether to draw a page open to everyone as a signed-in reader's. The cookie decides, so
 *  the right frame is there from the first render, on the server too (`onServer`); AppShell
 *  corrects it if the session does not work. */
export function useHasSession(onServer: boolean): boolean {
  return useSyncExternalStore(subscribe, hasSession, () => onServer);
}
