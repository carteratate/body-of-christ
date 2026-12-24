"use client";

import { GOLD_LIFT } from "@/lib/lift";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { DestinationPageSkeleton } from "./PageSkeletons";

const PAGE_NAMES: Array<[string, string]> = [
  ["/guest/feedback", "Feedback"],
  ["/guest/sources", "Library"],
  ["/guest/about/sources", "Sources"],
  ["/guest/about", "About TheoCorpus"],
  ["/sources", "Library"],
  ["/bookmarks", "Saved Passages"],
  ["/history", "Search History"],
  ["/discover", "Source Guide"],
  ["/settings", "Settings"],
  ["/feedback", "Feedback"],
  ["/about/sources", "Sources"],
  ["/about", "About TheoCorpus"],
  ["/reader", "Document"],
  ["/signup", "Create Account"],
  ["/login", "Sign In"],
  ["/update-password", "Password Reset"],
  ["/search", "Search"],
];

function pageName(pathname: string): string {
  return PAGE_NAMES.find(([prefix]) => pathname.startsWith(prefix))?.[1] ?? "TheoCorpus";
}

export function PageLoadingState() {
  return <DestinationPageSkeleton />;
}

export function PageErrorState({ reset }: { reset: () => void }) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const name = pageName(pathname);
  const isGuest = pathname.startsWith("/search/guest") || pathname.startsWith("/reader/guest") || pathname.startsWith("/guest/");
  const isPublic = pathname === "/" || pathname === "/login" || pathname === "/signup" || pathname === "/update-password" || pathname === "/onboarding-preview";
  const recoveryHref = isGuest
    ? pathname === "/guest/about" || pathname === "/guest/about/sources" || pathname === "/guest/feedback"
      ? pathname
      : searchParams.get("preview") === "1" ? "/search/guest?preview=1" : "/search/guest"
    : isPublic ? "/" : "/search";
  const recoveryLabel = isGuest ? "Back to Guest Search" : isPublic ? "Back to TheoCorpus" : "Go to Search";

  return (
    <div className="flex min-h-full flex-1 items-center justify-center bg-brand-bg px-4 text-brand-primary">
      <div className="w-full max-w-md rounded-xl border border-brand-muted/20 bg-brand-surface p-6 text-center">
        <h1 className="font-brand text-xl font-semibold">We couldn&apos;t open {name}</h1>
        <p className="mt-3 text-sm leading-6 text-brand-muted">
          TheoCorpus couldn&apos;t load this page. Try again, or use the link below to continue.
        </p>
        <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
          <button
            type="button"
            onClick={reset}
            className={`rounded-md bg-brand-accent px-4 py-2 text-sm font-semibold text-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${GOLD_LIFT}`}
          >
            Try again
          </button>
          <Link
            href={recoveryHref}
            className="rounded-md border border-brand-muted/30 px-4 py-2 text-sm font-medium text-brand-primary hover:border-brand-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
          >
            {recoveryLabel}
          </Link>
        </div>
      </div>
    </div>
  );
}
