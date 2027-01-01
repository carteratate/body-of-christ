"use client";

import { startTransition, useEffect, useState } from "react";
import { usePathname, useSelectedLayoutSegments } from "next/navigation";
import { GuestShell } from "./GuestShell";
import { AppShell } from "./LazyAppShell";
import { frameOf } from "./frames";
import { MissingPage } from "./MissingPage";
import { PendingWholePage } from "./StandInFrame";
import { useHasSession } from "./useHasSession";
import { SIGNED_IN_SEGMENT } from "@/lib/questions";
import { keepTheme } from "@/lib/theme-cookie";

export function AuthenticatedRouteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  // The middleware sends a request with a session cookie to a question page's signed-in twin,
  // whose own address a server may see here.
  const segments = useSelectedLayoutSegments();
  const signedInTwin = segments?.includes(SIGNED_IN_SEGMENT) ?? false;
  const signedIn = useHasSession(signedInTwin);
  useEffect(keepTheme, []);
  // One "Page not found" is made for every address, and the first render must match it.
  const missing = segments?.includes("/_not-found") ?? false;
  const [started, setStarted] = useState(false);
  useEffect(() => startTransition(() => setStarted(true)), []);
  if (!started && missing) return <MissingPage>{children}</MissingPage>;

  // A question page has one address for everyone, in the reader's own frame.
  const frame = signedInTwin ? (signedIn ? "account" : "guest") : frameOf(pathname, signedIn);
  return (
    <>
      {frame === "account" ? <AppShell missing={missing}>{children}</AppShell> : frame === "guest" ? <GuestShell>{children}</GuestShell> : children}
      <PendingWholePage framed={frame !== null} />
    </>
  );
}
