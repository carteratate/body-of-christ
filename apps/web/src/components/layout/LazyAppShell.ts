"use client";

import dynamic from "next/dynamic";

const RELOADED = "theocorpus-frame-reload";

/** Notes the reload, or that all is well again. False if there was one already, or it cannot be
 *  noted: then there must not be another. */
function note(value: "1" | null): boolean {
  try {
    if (!value) sessionStorage.removeItem(RELOADED);
    else if (sessionStorage.getItem(RELOADED)) return false;
    else sessionStorage.setItem(RELOADED, value);
    return true;
  } catch {
    return false;
  }
}

/** The signed-in frame's code. A download that fails is tried again, and then the page is loaded
 *  again, once: after a release the old files are gone and only a new page names the new ones. */
async function load() {
  try {
    const shell = await import("./AppShell").catch(() => new Promise<void>((resolve) => { setTimeout(resolve, 400); }).then(() => import("./AppShell")));
    note(null);
    return shell.AppShell;
  } catch (error) {
    if (navigator.onLine && note("1")) {
      window.location.reload();
      return new Promise<never>(() => {});
    }
    throw error;
  }
}

// AppShell as its own download: it holds the sign-in library, which a guest's pages never use.
export const AppShell = dynamic(load);

/** Fetch it before it is drawn. Here, beside the other import: one written elsewhere compiles
 *  to different files, which the frame would then not use. */
export function warmAppShell(): void {
  void import("./AppShell").catch(() => undefined);
}
