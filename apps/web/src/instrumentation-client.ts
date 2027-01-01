import { checkMove } from "@/lib/audience";
import { appMoves } from "@/lib/pending-page";

// Next calls this as every move between pages begins: a link, router.push, Back.
export function onRouterTransitionStart(href: string, type: string): void {
  checkMove(href, type);
  appMoves.tell({ href, from: window.location.href });
}
