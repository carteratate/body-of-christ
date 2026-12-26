/** Run `callback` once the browser is idle, within `timeout` ms, or after `fallbackDelay` ms
 *  in a browser without requestIdleCallback. Returns the cancel. */
export function whenIdle(callback: () => void, timeout: number, fallbackDelay: number): () => void {
  if (typeof window.requestIdleCallback === "function") {
    const id = window.requestIdleCallback(callback, { timeout });
    return () => window.cancelIdleCallback(id);
  }
  const id = setTimeout(callback, fallbackDelay);
  return () => clearTimeout(id);
}
