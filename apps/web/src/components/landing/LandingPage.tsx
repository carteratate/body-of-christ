import Link from "next/link";
import { BrandLogo } from "@/components/common/BrandLogo";

export function LandingPage({ href = "/search/guest" }: { href?: string }) {
  return (
    <div className="min-h-full bg-brand-bg flex flex-col items-center px-6 pt-8 pb-6 sm:pt-16">
      <div className="max-w-2xl w-full flex-1 flex flex-col justify-center">
        <BrandLogo className="mx-auto mb-4 h-20 w-20 sm:mb-6 sm:h-32 sm:w-32" />
        <h1 className="font-brand text-brand-accent font-semibold leading-tight mb-4 text-center sm:mb-6" style={{ fontSize: "clamp(2.5rem, 8vw, 5rem)" }}>
          TheoCorpus
        </h1>
        <p className="font-brand normal-case tracking-normal text-brand-primary leading-snug text-center text-balance mb-6 sm:mb-8" style={{ fontSize: "clamp(1.5rem, 4.5vw, 2.25rem)" }}>
          Explore two thousand years of Catholic thought.
        </p>
        <p className="text-brand-primary text-base leading-relaxed text-pretty mb-8 sm:mb-12">
          TheoCorpus uses AI to help you discover how the saints, theologians, and teachers of the Church have approached many of the same questions you ask today. Explore passages you might otherwise never have encountered, read them in context, and reflect on them for yourself.
        </p>
        <div className="flex justify-center">
          <Link href={href} className="font-brand inline-flex min-h-13 items-center justify-center bg-brand-accent text-brand-bg rounded-lg px-10 text-lg font-semibold hover:opacity-90 transition-opacity">
            <span className="brand-caps-trim">Get Started</span>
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
