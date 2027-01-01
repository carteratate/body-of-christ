"use client";

import dynamic from "next/dynamic";

// AppShell as its own download: it holds the sign-in library, which a guest's pages never use.
export const AppShell = dynamic(() => import("./AppShell").then((module) => module.AppShell));

/** Fetch it before it is drawn. Here, beside the other import: one written elsewhere compiles
 *  to different files, which the frame would then not use. */
export function warmAppShell(): void {
  void import("./AppShell").catch(() => undefined);
}
