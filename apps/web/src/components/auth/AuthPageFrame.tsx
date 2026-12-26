import Link from "next/link";
import { BrandLogo } from "@/components/common/BrandLogo";

/** The logo, heading, card and privacy link shared by the sign-in and sign-up pages. */
export function AuthPageFrame({ subtitle, className = "", children }: {
  subtitle: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={`flex min-h-full items-center justify-center bg-brand-bg px-4 ${className}`}>
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <BrandLogo className="mx-auto mb-4 h-24 w-24" />
          <h1 className="font-brand text-3xl font-semibold text-brand-accent">TheoCorpus</h1>
          <p className="mt-2 text-sm text-brand-muted">{subtitle}</p>
        </div>
        <div className="rounded-xl border border-brand-surface bg-brand-surface p-6">{children}</div>
        <p className="mt-4 text-center text-xs text-brand-muted">
          <Link href="/privacy" className="hover:text-brand-accent">
            Privacy Policy
          </Link>
        </p>
      </div>
    </div>
  );
}
