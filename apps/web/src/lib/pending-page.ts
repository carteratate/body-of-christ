/** A page that has been asked for and is not here yet. A new object for each ask. */
export interface PendingPage {
  href: string;
  /** The address it was asked for from. */
  from: string;
}

type Listener = (page: PendingPage | null) => void;

function channel() {
  const listeners = new Set<Listener>();
  return {
    tell: (page: PendingPage | null) => listeners.forEach((listener) => listener(page)),
    listen: (listener: Listener) => { listeners.add(listener); return () => { listeners.delete(listener); }; },
  };
}

/** Moves made by the app's router (`instrumentation-client.ts`). Told inside the router's own
 *  transition, so a listener keeps the page with `useOptimistic`: React lets it go when the
 *  move is over, however it ends. */
export const appMoves = channel();

/** Moves from a public book page, whose router says itself when each is over (null). */
export const bookMoves = channel();
