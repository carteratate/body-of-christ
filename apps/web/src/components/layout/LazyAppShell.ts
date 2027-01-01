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

type GetFrame = () => Promise<typeof import("./AppShell")>;
let getFrame: GetFrame;

/** The signed-in frame's code. A download that fails is tried again, and then the page is loaded
 *  again, once: after a release the old files are gone and only a new page names the new ones. */
async function load(get: GetFrame) {
  try {
    const shell = await get().catch(() => new Promise<void>((resolve) => { setTimeout(resolve, 400); }).then(get));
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

function loaderOf(get: GetFrame) {
  getFrame = get;
  return () => load(get);
}

// AppShell as its own download: it holds the sign-in library, which a guest's pages never use.
// The import is written inside dynamic() so that Next names its files in the HTML of each page
// drawn in this frame, and they arrive beside the page's own code instead of after it has run.
export const AppShell = dynamic(loaderOf(() => import("./AppShell")));

/** Fetch it before it is drawn. By the same import: a second one compiles to different files,
 *  which the frame would then not use. */
export function warmAppShell(): void {
  void getFrame().catch(() => undefined);
}
