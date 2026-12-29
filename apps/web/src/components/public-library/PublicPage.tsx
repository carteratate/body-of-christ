import Head from "next/head";
import Link from "next/link";
import type { ReactNode } from "react";
import { BrandLogo } from "@/components/common/BrandLogo";
import { GOLD_LIFT } from "@/lib/lift";
import { LIBRARY_PATH, SITE_URL } from "@/lib/public-library/address";
import { jsonForScript } from "@/lib/public-library/describe";
import type { Problem } from "@/lib/public-library/serve";

const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent";
export const TEXT_LINK = `rounded text-brand-accent underline-offset-2 hover:underline ${FOCUS}`;
/** `TEXT_LINK` for every link of a long list, written once on the list: a class on each of
 *  the Summa's 3,700 links would double a page Google reads only the first 2 MB of. */
export const LINK_LIST = "[&_a]:rounded [&_a]:text-brand-accent [&_a]:underline-offset-2 [&_a:hover]:underline [&_a:focus-visible]:outline-2 [&_a:focus-visible]:outline-brand-accent";
export const OUTLINE_BUTTON = `inline-flex min-h-11 items-center justify-center rounded-md border border-brand-accent px-4 py-2 text-center text-sm font-medium text-brand-accent transition-colors hover:bg-brand-accent hover:text-brand-bg ${FOCUS}`;
export const GOLD_BUTTON = `inline-flex min-h-11 items-center justify-center rounded-md bg-brand-accent px-4 py-2 text-center text-sm font-semibold text-brand-bg ${GOLD_LIFT} ${FOCUS} focus-visible:ring-offset-2 focus-visible:ring-offset-brand-bg`;

/** Where a visitor starts a search; the middleware sends a signed-in one to their own. */
const SEARCH_PATH = "/search/guest";

/** What Google and a shared link read about a page. */
export interface PageMeta {
  title: string;
  description: string;
  path: string;
  type: "website" | "book" | "article";
  /** Keep the page out of Google: a very short chapter. */
  noindex?: boolean;
  data?: unknown;
}

function MetaTags({ meta }: { meta: PageMeta }) {
  const url = SITE_URL + meta.path;
  const image = `${SITE_URL}/icons/theocorpus-512.png`;
  return (
    <Head>
      <title>{meta.title}</title>
      <meta name="description" content={meta.description} />
      <link rel="canonical" href={url} />
      {meta.noindex && <meta name="robots" content="noindex, follow" />}
      <meta property="og:site_name" content="TheoCorpus" />
      <meta property="og:type" content={meta.type} />
      <meta property="og:title" content={meta.title} />
      <meta property="og:description" content={meta.description} />
      <meta property="og:url" content={url} />
      <meta property="og:image" content={image} />
      <meta name="twitter:card" content="summary" />
      {meta.data !== undefined && (
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonForScript(meta.data) }} />
      )}
    </Head>
  );
}

function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col bg-brand-bg text-brand-primary">
      <header className="border-b border-brand-bg bg-brand-surface">
        <div className="mx-auto flex min-h-[52px] w-full max-w-3xl items-center gap-4 px-4 sm:px-6">
          <Link href="/" prefetch={false} className={`flex min-w-0 items-center gap-2 rounded ${FOCUS}`}>
            <BrandLogo className="h-8 w-8" />
            <span className="font-brand text-lg text-brand-accent max-[359px]:sr-only">TheoCorpus</span>
          </Link>
          <nav aria-label="Main" className="ml-auto flex items-center gap-4 text-sm">
            <Link href={LIBRARY_PATH} prefetch={false} className={TEXT_LINK}>Books</Link>
            <Link href={SEARCH_PATH} prefetch={false} className={TEXT_LINK}>Search</Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full min-w-0 max-w-3xl flex-1 px-4 py-6 sm:px-6 sm:py-8">{children}</main>
      <footer className="border-t border-brand-surface px-4 py-6 text-center text-xs text-brand-muted">
        <Link href={LIBRARY_PATH} prefetch={false} className={TEXT_LINK}>All books</Link>
        {" · "}
        <Link href="/privacy" prefetch={false} className={TEXT_LINK}>Privacy Policy</Link>
      </footer>
    </div>
  );
}

export function PublicPage({ meta, children }: { meta: PageMeta; children: ReactNode }) {
  return <><MetaTags meta={meta} /><Frame>{children}</Frame></>;
}

/** An invitation to search, on every book and chapter page. */
export function SearchInvitation() {
  return (
    <aside className="mt-10 rounded-lg border border-brand-muted/20 bg-brand-surface p-5 text-center">
      <p className="text-sm text-brand-primary">Ask a question and find passages like these across the whole corpus.</p>
      <Link href={SEARCH_PATH} prefetch={false} className={`mt-4 ${GOLD_BUTTON}`}>Search TheoCorpus</Link>
    </aside>
  );
}

/** A 404 or 503. It never says which document was asked for, or that there is one. */
export function ProblemPage({ problem }: Problem) {
  const missing = problem === "missing";
  return (
    <>
      <Head>
        <title>{missing ? "Page not found | TheoCorpus" : "Temporarily unavailable | TheoCorpus"}</title>
        <meta name="robots" content="noindex" />
      </Head>
      <Frame>
        <div className="mx-auto max-w-md py-12 text-center">
          <h1 className="font-brand text-2xl">{missing ? "Page not found" : "Temporarily unavailable"}</h1>
          <p className="mt-3 text-sm leading-6 text-brand-muted">
            {missing
              ? "The page may have moved, or the link may be out of date."
              : "This page can't be loaded right now. Please try again in a few minutes."}
          </p>
          <Link href={LIBRARY_PATH} prefetch={false} className={`mt-6 ${OUTLINE_BUTTON}`}>All books</Link>
        </div>
      </Frame>
    </>
  );
}
