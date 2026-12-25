import { useSyncExternalStore } from "react";

/** Subscribes to nothing, for a value that differs only between server and browser. */
export const subscribeNever = () => () => {};

/** False in the server render and during hydration, true once the browser has the page. */
export function useHydrated() {
  return useSyncExternalStore(subscribeNever, () => true, () => false);
}
