"use client";

import NotFound from "@/app/not-found";
import { AUTHENTICATED_ROUTES, GUEST_ROUTES } from "./frames";
import { StandInFrame } from "./StandInFrame";

// Picks, before the first paint, which copy of the message below is shown: the same choice as
// `frameOf`, which the server cannot make because one page answers for every address.
const SCRIPT = `(function(p){function u(r){return p===r||p.indexOf(r+"/")===0}
var f=/^\\/questions\\/[a-z0-9]+(-[a-z0-9]+)*$/.test(p)?(/(^|; )sb-[^=]*-auth-token(\\.\\d+)?=[^;]/.test(document.cookie)?"account":"guest"):${JSON.stringify(GUEST_ROUTES)}.some(u)?"guest":${JSON.stringify(AUTHENTICATED_ROUTES)}.some(u)?"account":"";
if(f)document.documentElement.setAttribute("data-missing",f+(u("/reader")?" reader":""))})(location.pathname)`;

/** "Page not found" as it first arrives, for any address: alone, and in each frame, so that the
 *  message and its frame show together and nothing moves when the page comes to life. */
export function MissingPage({ children }: { children: React.ReactNode }) {
  return (
    <>
      <script dangerouslySetInnerHTML={{ __html: SCRIPT }} />
      {/* The page itself, for what it puts in the head. Shown, it would come after its own loading
          screen, which cannot know the address either. */}
      <div hidden>{children}</div>
      <div className="missing-alone h-full"><NotFound /></div>
      {(["account", "guest"] as const).map((frame) => (
        <div key={frame} className={`missing-${frame} hidden h-full`}>
          <StandInFrame frame={frame} address="/"><NotFound /></StandInFrame>
        </div>
      ))}
    </>
  );
}
