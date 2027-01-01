import Router from "next/router";
import { bookMoves } from "./pending-page";

/** Tell of every move from a public book page. The router's own events leave out a move to the
 *  rest of the site, which loads a new document, so its two calls are watched as well. */
export function announceBookMoves(): void {
  const router = Router.router;
  if (!router) return;
  const start = (href: string) => bookMoves.tell({ href, from: window.location.href });
  const end = () => bookMoves.tell(null);
  for (const method of ["push", "replace"] as const) {
    const go = router[method].bind(router);
    router[method] = (url, as, options) => {
      const href = as ?? url;
      if (typeof href === "string" && !options?.shallow) start(href);
      return go(url, as, options);
    };
  }
  Router.events.on("routeChangeStart", (href: string, { shallow }: { shallow: boolean }) => { if (!shallow) start(href); });
  Router.events.on("routeChangeComplete", end);
  Router.events.on("routeChangeError", end);
  Router.events.on("hashChangeComplete", end);
  // Back to a page the browser kept whole, from the one that was loading when it was left.
  window.addEventListener("pageshow", (event) => { if (event.persisted) end(); });
}
