/** Runs `visit` once the page is really open: a browser may run a page ahead of time, in
 *  case it is wanted, and that is not a visit. Returns a cancel. */
export function whenVisited(visit: () => void): () => void {
  if (!(document as Document & { prerendering?: boolean }).prerendering) {
    visit();
    return () => {};
  }
  document.addEventListener("prerenderingchange", visit, { once: true });
  return () => document.removeEventListener("prerenderingchange", visit);
}
