import { appMoves } from "@/lib/pending-page";

// Next calls this as every move between pages begins: a link, router.push, Back.
export function onRouterTransitionStart(href: string): void {
  appMoves.tell({ href });
}
