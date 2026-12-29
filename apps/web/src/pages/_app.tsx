import type { AppProps } from "next/app";
import Head from "next/head";
import { Geist, Judson } from "next/font/google";
import "@/app/globals.css";

// The public book pages (`pages/library`). Everything else is in `app/`; see
// `lib/public-library/serve.ts` for why these are not.
const judson = Judson({ subsets: ["latin"], weight: ["400"] });
const geist = Geist({ subsets: ["latin"] });

const FONTS = `:root{--font-judson:${judson.style.fontFamily};--font-geist-sans:${geist.style.fontFamily};--reader-font-size:16px}html body{background-color:var(--color-brand-bg);height:auto}`;

export default function PublicPagesApp({ Component, pageProps }: AppProps) {
  return (
    <>
      <Head>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <style dangerouslySetInnerHTML={{ __html: FONTS }} />
      </Head>
      <Component {...pageProps} />
    </>
  );
}
