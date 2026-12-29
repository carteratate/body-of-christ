import Head from "next/head";
import { useEffect, type ReactNode } from "react";
import { SITE_URL } from "@/lib/public-library/address";
import { jsonForScript, type PageFacts } from "@/lib/public-library/describe";

/** What Google and a shared link read about a page of the library. Draws nothing. */
export function LibraryPage({ meta, type, readerPath, children }: {
  meta: PageFacts;
  type: "book" | "article";
  /** The same place in the app's reader, for a visitor who is signed in. */
  readerPath: string;
  children: ReactNode;
}) {
  const url = SITE_URL + meta.path;
  // The page is one cached copy for everyone, so it is drawn as a guest's. A browser that
  // holds a session (not the cookie an unfinished sign-in leaves) goes on to the reader's own address; the middleware checks the session
  // there and leaves anyone whose session has ended in the guest reader.
  useEffect(() => {
    if (/(?:^|; )sb-[^=]*-auth-token(?:\.\d+)?=/.test(document.cookie)) window.location.replace(readerPath);
  }, [readerPath]);
  return (
    <>
      <Head>
        <title>{meta.title}</title>
        <meta name="description" content={meta.description} />
        <link rel="canonical" href={url} />
        {meta.noindex && <meta name="robots" content="noindex, follow" />}
        <meta property="og:site_name" content="TheoCorpus" />
        <meta property="og:type" content={type} />
        <meta property="og:title" content={meta.title} />
        <meta property="og:description" content={meta.description} />
        <meta property="og:url" content={url} />
        <meta property="og:image" content={`${SITE_URL}/icons/theocorpus-512.png`} />
        <meta name="twitter:card" content="summary" />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonForScript(meta.data) }} />
      </Head>
      {children}
    </>
  );
}
