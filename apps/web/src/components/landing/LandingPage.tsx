import { GOLD_LIFT } from "@/lib/lift";
import Link from "next/link";
import { BrandLogo } from "@/components/common/BrandLogo";

/** The landing page's two actions (5B): the curated example first, then the visitor's
 *  own search, smaller and unfilled beneath it. */
export const EXAMPLE_HREF = "/guest/example";

export function LandingPage({ href = "/search/guest", exampleHref = EXAMPLE_HREF }: { href?: string; exampleHref?: string }) {
  return (
    <div className="min-h-full bg-brand-bg flex flex-col items-center px-6 pt-8 pb-6 sm:pt-16">
      <div className="max-w-2xl w-full flex-1 flex flex-col justify-center">
        <BrandLogo className="mx-auto mb-4 h-20 w-20 sm:mb-6 sm:h-32 sm:w-32" />
        <h1 className="font-brand text-brand-accent font-semibold leading-tight mb-8 text-center sm:mb-10" style={{ fontSize: "clamp(2.5rem, 8vw, 5rem)" }}>
          TheoCorpus
        </h1>
        <p className="text-brand-primary text-lg leading-relaxed text-center text-pretty mb-8 sm:mb-12">
          TheoCorpus uses AI to help connect you with how the saints, theologians, and teachers of the Church have approached many of the same questions you ask today. Explore passages you might otherwise never have encountered, read them in context, and reflect on them for yourself.
        </p>
        <div className="flex flex-col items-center gap-3">
          {/* Prefetched whole: the example's passages come with the page, so the tap opens it
              at once instead of waiting on the server (the page is dynamic, and a default
              prefetch stops at its loading screen). */}
          <Link href={exampleHref} prefetch className={`font-brand inline-flex min-h-13 items-center justify-center bg-brand-accent text-brand-bg rounded-lg px-10 text-lg font-semibold ${GOLD_LIFT} focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent focus-visible:ring-offset-2 focus-visible:ring-offset-brand-bg`}>
            <span className="brand-caps-trim">Try an Example</span>
          </Link>
          <Link href={href} className="inline-flex min-h-11 items-center justify-center rounded-md bg-transparent px-3 text-base text-brand-muted transition-colors hover:text-brand-accent focus-visible:text-brand-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent">
            Try your own search
          </Link>
        </div>
      </div>
      <footer className="mt-10 sm:mt-16 text-center text-xs text-brand-muted">
        <Link href="/privacy" className="hover:text-brand-accent">
          Privacy Policy
        </Link>
      </footer>
    </div>
  );
}
